#!/usr/bin/env python3
"""Primary Q1 Benchmark: 7 models x 5 seeds across unit-corrected 11-feature & 5-core schemas."""

from collections import defaultdict
import json
import sys
import time
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.features import FEATURES_11, FEATURES_5_CORE
from src.loaders import load_mapped, load_split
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
METRICS_PATH = RESULTS_DIR / "metrics" / "primary_benchmark.json"

MAIN_STRATEGIES = ["unsw_to_cic", "cic_to_unsw", "time_wise", "host_wise"]
SCHEMAS = {"5_core": FEATURES_5_CORE, "11_si": FEATURES_11}


def _save_preds(strategy: str, schema: str, model: str, seed: int, y_te, preds, probs, raw) -> None:
    d = PRED_DIR / strategy / schema
    d.mkdir(parents=True, exist_ok=True)
    pd.DataFrame({
        "y_true": y_te.astype(np.int8),
        "y_pred": preds.astype(np.int8),
        "y_prob": probs.astype(np.float32),
        "raw_score": raw.astype(np.float32),
    }).to_parquet(d / f"{model}_seed{seed}.parquet", index=False, compression="zstd")


def _run_pair(strategy: str, schema_name: str, feats: list[str], tr_df, va_df, te_df) -> dict:
    y_tr = tr_df["label"].values
    y_va = va_df["label"].values
    y_te = te_df["label"].values

    out = {}
    for m in MODELS:
        t0 = time.time()
        if needs_scaling(m):
            X_tr, X_va, X_te, _ = scale_features(tr_df[feats], va_df[feats], te_df[feats])
        else:
            X_tr = tr_df[feats].values
            X_va = va_df[feats].values
            X_te = te_df[feats].values

        seed_runs = []
        if m in DETERMINISTIC_MODELS:
            clf, _ = fit_unified_model(m, X_tr, y_tr, X_va, y_va, SEEDS[0])
            preds, probs, raw = predict_unified(clf, m, X_te)
            mets = compute_classification_metrics(y_te, preds, probs, raw)
            for s in SEEDS:
                _save_preds(strategy, schema_name, m, s, y_te, preds, probs, raw)
                seed_runs.append(mets)
        else:
            for s in SEEDS:
                clf, _ = fit_unified_model(m, X_tr, y_tr, X_va, y_va, s)
                preds, probs, raw = predict_unified(clf, m, X_te)
                _save_preds(strategy, schema_name, m, s, y_te, preds, probs, raw)
                seed_runs.append(compute_classification_metrics(y_te, preds, probs, raw))

        agg = {}
        for k in ["f1", "mcc", "balanced_accuracy", "fpr", "alerts_per_10k", "precision_at_1000", "roc_auc", "pr_auc", "ppr"]:
            vals = [r[k] for r in seed_runs if r[k] is not None]
            agg[k] = {
                "mean": round(float(np.mean(vals)), 4),
                "std": round(float(np.std(vals, ddof=1)), 4) if len(vals) > 1 else 0.0,
            }
        out[m] = agg
        print(f"  [{strategy:<12} | {schema_name:<6}] {m:<16}: F1={agg['f1']['mean']:.4f}±{agg['f1']['std']:.4f}, "
              f"MCC={agg['mcc']['mean']:.4f}, BA={agg['balanced_accuracy']['mean']:.4f}, "
              f"ROC={agg['roc_auc']['mean']:.4f}, FPR={agg['fpr']['mean']:.4f} ({time.time() - t0:.1f}s)")
    return out


def main() -> None:
    t0 = time.time()
    summary = {"all_positive_reference": {}, "results": {}}

    for strat in MAIN_STRATEGIES:
        tr = load_split(strat, "train")
        va = load_split(strat, "val")
        te = load_split(strat, "test")
        summary["all_positive_reference"][strat] = all_positive_reference(te["label"].values)
        summary["results"][strat] = {}
        for sc_name, feats in SCHEMAS.items():
            summary["results"][strat][sc_name] = _run_pair(strat, sc_name, feats, tr, va, te)

    # Third-dataset generalization: UNSW->NF-ToN-IoT-v2 and CIC->NF-ToN-IoT-v2
    ton_df = load_mapped("ton_iot_recon_si")
    for strat_src, target_name in [("unsw_to_cic", "unsw_to_ton"), ("cic_to_unsw", "cic_to_ton")]:
        tr = load_split(strat_src, "train")
        va = load_split(strat_src, "val")
        summary["all_positive_reference"][target_name] = all_positive_reference(ton_df["label"].values)
        summary["results"][target_name] = {}
        for sc_name, feats in SCHEMAS.items():
            summary["results"][target_name][sc_name] = _run_pair(target_name, sc_name, feats, tr, va, ton_df)

    METRICS_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(METRICS_PATH, "w") as f:
        json.dump(summary, f, indent=2)
    print(f"\nSaved primary Q1 benchmark -> {METRICS_PATH} ({time.time() - t0:.1f}s)")


if __name__ == "__main__":
    main()
