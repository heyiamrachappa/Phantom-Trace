#!/usr/bin/env python3
"""E1, E2 & E5: Unified V4 Benchmark across 22 Recon, LODO, Temporal/Host-Balanced & DoS Cohorts.

Evaluates 9 model families over 10 true independent seeds (with solver-deterministic RBF-SVM
executed once per split without cloning). Saves compact compressed predictions and metrics JSONs.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.features import FEATURES_11, FEATURES_5_CORE
from src.loaders import load_split
from src.metrics import all_positive_reference, compute_classification_metrics
from src.models import (
    DETERMINISTIC_MODELS,
    MODELS,
    SEEDS,
    fit_unified_model,
    needs_scaling,
    predict_unified,
    scale_features,
)

RESULTS_DIR = ROOT / "results"
PRED_DIR = RESULTS_DIR / "predictions"

RECON_COHORTS = [
    "time_wise",
    "time_wise_ip_disjoint",
    "host_wise",
    "host_wise_balanced",
    "unsw_to_cic",
    "cic_to_unsw",
    "unsw_to_ton",
    "cic_to_ton",
    "cic17_to_cic18",
    "unsw_to_cic18",
    "lodo_to_cic17",
    "lodo_to_unsw",
    "lodo_to_ton",
    "lodo_to_cic18",
]

DOS_COHORTS = [
    "dos_time_wise",
    "dos_host_wise_balanced",
    "dos_unsw_to_cic",
    "dos_cic_to_unsw",
    "dos_unsw_to_ton",
    "dos_cic_to_ton",
    "dos_cic17_to_cic18",
    "dos_unsw_to_cic18",
]

SCHEMA_11_COHORTS = {
    "time_wise",
    "host_wise_balanced",
    "unsw_to_cic",
    "cic_to_unsw",
    "unsw_to_ton",
    "cic_to_ton",
    "cic17_to_cic18",
}

METRIC_KEYS = [
    "accuracy", "precision", "recall", "f1", "mcc", "balanced_accuracy",
    "fpr", "ppr", "alerts_per_10k", "precision_at_1000", "precision_at_k_pos",
    "roc_auc", "pr_auc", "roc_auc_raw_score", "brier", "ece", "nll",
]


def _aggregate_seed_dicts(per_seed: list[dict], solver_deterministic: bool) -> dict:
    agg = {"n_independent_fits": 1 if solver_deterministic else len(per_seed), "solver_deterministic": solver_deterministic}
    for k in METRIC_KEYS:
        vals = [d[k] for d in per_seed if d.get(k) is not None]
        if vals:
            agg[k] = {
                "mean": round(float(np.mean(vals)), 4),
                "std": round(float(np.std(vals)), 4),
            }
        else:
            agg[k] = {"mean": None, "std": None}
    agg["per_seed"] = per_seed
    return agg


def _run_cohort_schema(cohort: str, schema_name: str, feature_cols: list[str], pred_root: Path) -> tuple[dict, dict]:
    df_tr = load_split(cohort, "train")
    df_va = load_split(cohort, "val")
    df_te = load_split(cohort, "test")

    X_tr_raw = df_tr[feature_cols].to_numpy(dtype=np.float64)
    y_tr = df_tr["label"].to_numpy(dtype=int)
    X_va_raw = df_va[feature_cols].to_numpy(dtype=np.float64)
    y_va = df_va["label"].to_numpy(dtype=int)
    X_te_raw = df_te[feature_cols].to_numpy(dtype=np.float64)
    y_te = df_te["label"].to_numpy(dtype=int)

    X_tr_sc, X_va_sc, X_te_sc, _ = scale_features(X_tr_raw, X_va_raw, X_te_raw)
    all_pos = all_positive_reference(y_te)

    out_dir = pred_root / cohort / schema_name
    out_dir.mkdir(parents=True, exist_ok=True)
    # Save validation ground truth once for calibration/PSRI score audits
    pd.DataFrame({"y_true": y_va}).to_parquet(out_dir / "_val_truth.parquet", index=False)

    models_out = {}
    for model_name in MODELS:
        t_m = time.time()
        use_sc = needs_scaling(model_name)
        Xtr = X_tr_sc if use_sc else X_tr_raw
        Xva = X_va_sc if use_sc else X_va_raw
        Xte = X_te_sc if use_sc else X_te_raw

        seed_list = [SEEDS[0]] if model_name in DETERMINISTIC_MODELS else SEEDS
        per_seed_metrics = []
        for s in seed_list:
            pred_path = out_dir / f"{model_name}_seed{s}.parquet"
            val_path = out_dir / f"{model_name}_val_seed{s}.parquet"
            clf, fit_s = fit_unified_model(model_name, Xtr, y_tr, Xva, y_va, seed=s)
            _, vp, vr = predict_unified(clf, model_name, Xva)
            y_pred, y_prob, raw = predict_unified(clf, model_name, Xte)

            pd.DataFrame({
                "y_true": y_te.astype(np.int8),
                "y_pred": y_pred.astype(np.int8),
                "y_prob": y_prob.astype(np.float32),
                "raw_score": raw.astype(np.float32),
            }).to_parquet(pred_path, index=False, compression="zstd")

            if s == SEEDS[0]:
                pd.DataFrame({
                    "y_true": y_va.astype(np.int8),
                    "y_prob": vp.astype(np.float32),
                    "raw_score": vr.astype(np.float32),
                }).to_parquet(val_path, index=False, compression="zstd")

            mets = compute_classification_metrics(y_te, y_pred, y_prob, raw_score=raw)
            mets["seed"] = s
            mets["fit_time_s"] = round(fit_s, 3)
            per_seed_metrics.append(mets)

        models_out[model_name] = _aggregate_seed_dicts(per_seed_metrics, solver_deterministic=(model_name in DETERMINISTIC_MODELS))
        print(
            f"  [{cohort}/{schema_name}] {model_name:16s} | "
            f"F1={models_out[model_name]['f1']['mean']:.4f}+-{models_out[model_name]['f1']['std']:.4f} | "
            f"MCC={models_out[model_name]['mcc']['mean']:+.4f} | FPR={models_out[model_name]['fpr']['mean']:.4f} | "
            f"ECE={models_out[model_name]['ece']['mean']:.4f} ({time.time() - t_m:.1f}s)"
        )
    return models_out, all_pos


def main() -> None:
    t0 = time.time()
    (RESULTS_DIR / "metrics").mkdir(parents=True, exist_ok=True)
    PRED_DIR.mkdir(parents=True, exist_ok=True)

    recon_out = {"seeds": SEEDS, "all_positive_reference": {}, "results": {}}
    for cohort in RECON_COHORTS:
        print(f"\n=== Recon Cohort: {cohort} ===")
        recon_out["results"][cohort] = {}
        m5, ap = _run_cohort_schema(cohort, "5_core", FEATURES_5_CORE, PRED_DIR)
        recon_out["all_positive_reference"][cohort] = ap
        recon_out["results"][cohort]["5_core"] = m5
        if cohort in SCHEMA_11_COHORTS:
            m11, _ = _run_cohort_schema(cohort, "11_si", FEATURES_11, PRED_DIR)
            recon_out["results"][cohort]["11_si"] = m11

    with open(RESULTS_DIR / "metrics" / "primary_benchmark.json", "w") as f:
        json.dump(recon_out, f, indent=2)

    dos_out = {"seeds": SEEDS, "all_positive_reference": {}, "results": {}}
    for cohort in DOS_COHORTS:
        print(f"\n=== DoS Cohort: {cohort} ===")
        m5, ap = _run_cohort_schema(cohort, "5_core", FEATURES_5_CORE, PRED_DIR)
        dos_out["all_positive_reference"][cohort] = ap
        dos_out["results"][cohort] = {"5_core": m5}
        if cohort in SCHEMA_11_COHORTS:
            m11, _ = _run_cohort_schema(cohort, "11_si", FEATURES_11, PRED_DIR)
            dos_out["results"][cohort]["11_si"] = m11

    with open(RESULTS_DIR / "metrics" / "dos_cross_dataset.json", "w") as f:
        json.dump(dos_out, f, indent=2)

    print(f"\nCompleted full E1/E2/E5 V4 benchmark in {(time.time() - t0)/60:.1f} min.")


if __name__ == "__main__":
    main()
