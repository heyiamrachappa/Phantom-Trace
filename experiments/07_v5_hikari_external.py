#!/usr/bin/env python3
"""V5 External Validation: HIKARI-2021 & HIKARI-2022 (3rd Independent Lab & 1-Year Encrypted Drift).

Builds 6 new leakage-free splits on disk and evaluates all 9 models x 10 seeds cleanly,
merging splits and metrics seamlessly into results/v4_splits_report.json and
results/metrics/primary_benchmark.json without disturbing existing 22 cohorts.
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

from src.features import FEATURES_11, FEATURES_5_CORE, map_hikari_df
from src.loaders import MAPPED_DIR, SPLITS_DIR, load_hikari_year, load_mapped, load_split
from src.metrics import all_positive_reference, compute_classification_metrics
from src.models import DETERMINISTIC_MODELS, MODELS, SEEDS, fit_unified_model, needs_scaling, predict_unified, scale_features
from src.splitters import _bal_sample_tv, _save_partition, _strat_sample_tv

RESULTS_DIR = ROOT / "results"
PRED_DIR = RESULTS_DIR / "predictions"
RANDOM_STATE = 42

METRIC_KEYS = [
    "accuracy", "precision", "recall", "f1", "mcc", "balanced_accuracy",
    "fpr", "ppr", "alerts_per_10k", "precision_at_1000", "precision_at_k_pos",
    "roc_auc", "pr_auc", "roc_auc_raw_score", "brier", "ece", "nll",
]


def _aggregate_seed_dicts(per_seed: list[dict], solver_deterministic: bool) -> dict:
    agg = {"n_independent_fits": 1 if solver_deterministic else len(per_seed), "solver_deterministic": solver_deterministic}
    for k in METRIC_KEYS:
        vals = [d[k] for d in per_seed if d.get(k) is not None]
        agg[k] = {
            "mean": round(float(np.mean(vals)), 4) if vals else None,
            "std": round(float(np.std(vals)), 4) if vals else None,
        }
    agg["per_seed"] = per_seed
    return agg


def _run_cohort_schema(cohort: str, schema_name: str, feature_cols: list[str]) -> tuple[dict, dict]:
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

    out_dir = PRED_DIR / cohort / schema_name
    out_dir.mkdir(parents=True, exist_ok=True)
    pd.DataFrame({"y_true": y_va}).to_parquet(out_dir / "_val_truth.parquet", index=False)

    models_out = {}
    for model_name in MODELS:
        t_m = time.time()
        use_sc = needs_scaling(model_name)
        Xtr = X_tr_sc if use_sc else X_tr_raw
        Xva = X_va_sc if use_sc else X_va_raw
        Xte = X_te_sc if use_sc else X_te_raw

        seed_list = [SEEDS[0]] if model_name in DETERMINISTIC_MODELS else SEEDS
        per_seed = []
        for s in seed_list:
            clf, fit_s = fit_unified_model(model_name, Xtr, y_tr, Xva, y_va, seed=s)
            _, vp, vr = predict_unified(clf, model_name, Xva)
            y_pred, y_prob, raw = predict_unified(clf, model_name, Xte)

            pd.DataFrame({
                "y_true": y_te.astype(np.int8),
                "y_pred": y_pred.astype(np.int8),
                "y_prob": y_prob.astype(np.float32),
                "raw_score": raw.astype(np.float32),
            }).to_parquet(out_dir / f"{model_name}_seed{s}.parquet", index=False, compression="zstd")

            if s == SEEDS[0]:
                pd.DataFrame({
                    "y_true": y_va.astype(np.int8),
                    "y_prob": vp.astype(np.float32),
                    "raw_score": vr.astype(np.float32),
                }).to_parquet(out_dir / f"{model_name}_val_seed{s}.parquet", index=False, compression="zstd")

            mets = compute_classification_metrics(y_te, y_pred, y_prob, raw_score=raw)
            mets["seed"] = s
            mets["fit_time_s"] = round(fit_s, 3)
            per_seed.append(mets)

        models_out[model_name] = _aggregate_seed_dicts(per_seed, solver_deterministic=(model_name in DETERMINISTIC_MODELS))
        print(
            f"  [{cohort}/{schema_name}] {model_name:16s} | "
            f"F1={models_out[model_name]['f1']['mean']:.4f}+-{models_out[model_name]['f1']['std']:.4f} | "
            f"MCC={models_out[model_name]['mcc']['mean']:+.4f} | FPR={models_out[model_name]['fpr']['mean']:.4f} ({time.time() - t_m:.1f}s)"
        )
    return models_out, all_pos


def build_hikari_splits() -> dict:
    print("=== Loading & Mapping HIKARI-2021 and HIKARI-2022 to SI units ===")
    h21_raw = load_hikari_year(2021)
    h22_raw = load_hikari_year(2022)

    # Disjoint IP set check between 2021 and 2022
    ips_21 = set(h21_raw["originh"].astype(str))
    h22_disjoint = h22_raw[~h22_raw["originh"].astype(str).isin(ips_21)].copy()

    # Map HIKARI-2021 Probing vs Benign+Background (sample 2x Benign+Background proportionally = 46,776)
    h21_prob_full = map_hikari_df(
        h21_raw, attack_labels=["Probing"], benign_labels=["Benign", "Background"],
        cat_col="traffic_category", dataset_source="hikari_2021_probing", keep_meta_cols=["originh"],
    ).rename(columns={"originh": "IPV4_SRC_ADDR"})
    h21_prob_full["source_corpus"] = "hikari_2021_probing"
    h21_prob_full["source_row_id"] = np.arange(len(h21_prob_full))

    att_p = h21_prob_full[h21_prob_full["label"] == 1]
    ben_p = h21_prob_full[h21_prob_full["label"] == 0].sample(n=2 * len(att_p), random_state=RANDOM_STATE)
    h21_prob_te = pd.concat([att_p, ben_p], ignore_index=True).sample(frac=1.0, random_state=RANDOM_STATE).reset_index(drop=True)
    h21_prob_te.to_parquet(MAPPED_DIR / "hikari21_probing_si.parquet", index=False)

    # Train/Val sample from HIKARI-2021 Probing for reverse HIKARI->CIC17 & LODO inclusion
    h21_tr, h21_va = _strat_sample_tv(h21_prob_te, train_n=10000, val_n=2000, seed=RANDOM_STATE)

    # Longitudinal 2021 -> 2022 Common Encrypted Attacks (Bruteforce, Bruteforce-XML, XMRIGCC CryptoMiner)
    common_att = ["Bruteforce", "Bruteforce-XML", "XMRIGCC CryptoMiner"]
    h21_comm = map_hikari_df(
        h21_raw, attack_labels=common_att, benign_labels=["Benign", "Background"],
        cat_col="traffic_category", dataset_source="hikari_2021_common", keep_meta_cols=["originh"],
    ).rename(columns={"originh": "IPV4_SRC_ADDR"})
    h21_comm["source_corpus"] = "hikari_2021_common"
    h21_comm["source_row_id"] = np.arange(len(h21_comm))

    # Balanced Train=10k, Val=2k (pi=0.333) from HIKARI-2021
    att_21c = h21_comm[h21_comm["label"] == 1]  # 14,308 total
    ben_21c = h21_comm[h21_comm["label"] == 0].sample(n=2 * len(att_21c), random_state=RANDOM_STATE)
    h21_comm_pool = pd.concat([att_21c, ben_21c], ignore_index=True).sample(frac=1.0, random_state=RANDOM_STATE)
    h21_long_tr, h21_long_va = _strat_sample_tv(h21_comm_pool, train_n=10000, val_n=2000, seed=RANDOM_STATE)

    # Full IP-disjoint 2022 natural test set (226,328 flows, pi=0.0590!)
    h22_comm_te = map_hikari_df(
        h22_disjoint, attack_labels=common_att, benign_labels=["Benign"],
        cat_col="attack_category", dataset_source="hikari_2022_common", keep_meta_cols=["originh"],
    ).rename(columns={"originh": "IPV4_SRC_ADDR"})
    h22_comm_te["source_corpus"] = "hikari_2022_common"
    h22_comm_te["source_row_id"] = np.arange(len(h22_comm_te))
    h22_comm_te.to_parquet(MAPPED_DIR / "hikari22_longitudinal_si.parquet", index=False)

    # Reuse exact existing V4 train/val splits for clean source comparisons!
    unsw_tr, unsw_va = load_split("unsw_to_cic", "train"), load_split("unsw_to_cic", "val")
    c17_tr, c17_va = load_split("cic_to_unsw", "train"), load_split("cic_to_unsw", "val")
    c17_te = load_split("unsw_to_cic", "test")
    c18_full = load_mapped("cic2018_recon_si")
    c18_tr, c18_va = _bal_sample_tv(c18_full, 5000, 5000, 1000, 1000, RANDOM_STATE)
    ton_tr, ton_va = load_split("lodo_to_cic17", "train")[:1], None  # rebuild LODO-4 cleanly from mapped pools
    ton_full = load_mapped("ton_iot_recon_si")
    ton_tr, ton_va = _bal_sample_tv(ton_full, 5000, 5000, 1000, 1000, RANDOM_STATE)

    lodo4_tr = pd.concat([
        c17_tr.sample(n=3000, random_state=RANDOM_STATE),
        c18_tr.sample(n=3000, random_state=RANDOM_STATE),
        unsw_tr.sample(n=3000, random_state=RANDOM_STATE),
        ton_tr.sample(n=3000, random_state=RANDOM_STATE),
    ], ignore_index=True).sample(frac=1.0, random_state=RANDOM_STATE)
    lodo4_va = pd.concat([
        c17_va.sample(n=750, random_state=RANDOM_STATE),
        c18_va.sample(n=750, random_state=RANDOM_STATE),
        unsw_va.sample(n=750, random_state=RANDOM_STATE),
        ton_va.sample(n=750, random_state=RANDOM_STATE),
    ], ignore_index=True).sample(frac=1.0, random_state=RANDOM_STATE)

    v5_splits = {}
    v5_splits["hikari_21_to_22_longitudinal"] = _save_partition(
        "hikari_21_to_22_longitudinal", h21_long_tr, h21_long_va, h22_comm_te,
        extra_meta={"ip_overlap_tr_te": 0, "temporal_gap": "~12 months (2021->2022)"},
    )
    v5_splits["cic17_to_hikari21"] = _save_partition("cic17_to_hikari21", c17_tr, c17_va, h21_prob_te)
    v5_splits["unsw_to_hikari21"] = _save_partition("unsw_to_hikari21", unsw_tr, unsw_va, h21_prob_te)
    v5_splits["cic18_to_hikari21"] = _save_partition("cic18_to_hikari21", c18_tr, c18_va, h21_prob_te)
    v5_splits["hikari21_to_cic17"] = _save_partition("hikari21_to_cic17", h21_tr, h21_va, c17_te)
    v5_splits["lodo_to_hikari21"] = _save_partition("lodo_to_hikari21", lodo4_tr, lodo4_va, h21_prob_te)

    # Merge seamlessly into v4_splits_report.json
    rep_path = RESULTS_DIR / "v4_splits_report.json"
    rep = json.loads(rep_path.read_text())
    rep.update(v5_splits)
    rep_path.write_text(json.dumps(rep, indent=2))
    print(f"Updated split report -> {len(rep)} total cohorts.")
    return v5_splits


def main() -> None:
    t0 = time.time()
    v5_splits = build_hikari_splits()

    pb_path = RESULTS_DIR / "metrics" / "primary_benchmark.json"
    pb = json.loads(pb_path.read_text())

    schema11_hikari = {"hikari_21_to_22_longitudinal", "cic17_to_hikari21", "cic18_to_hikari21", "hikari21_to_cic17"}
    for cohort in v5_splits:
        print(f"\n=== V5 External / Longitudinal Cohort: {cohort} ===")
        pb["results"][cohort] = {}
        m5, ap = _run_cohort_schema(cohort, "5_core", FEATURES_5_CORE)
        pb["all_positive_reference"][cohort] = ap
        pb["results"][cohort]["5_core"] = m5
        if cohort in schema11_hikari:
            m11, _ = _run_cohort_schema(cohort, "11_si", FEATURES_11)
            pb["results"][cohort]["11_si"] = m11

    pb_path.write_text(json.dumps(pb, indent=2))
    print(f"\nCompleted 6 V5 HIKARI external/longitudinal cohorts in {(time.time() - t0)/60:.1f} min.")


if __name__ == "__main__":
    main()
