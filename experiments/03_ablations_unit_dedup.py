#!/usr/bin/env python3
"""E7: Cleaning (Raw vs Cleaned CIC), SI Unit Ablation, k-Cap Duplicates, & 20-Draw Prevalence-Control Factorization."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.features import FEATURES_11, FEATURES_5_CORE, map_cic_df, map_unsw_df
from src.loaders import load_cic_improved_day, load_mapped, load_split, load_unsw_full
from src.metrics import all_positive_reference, compute_classification_metrics
from src.models import DETERMINISTIC_MODELS, MODELS, SEEDS, fit_unified_model, needs_scaling, predict_unified, scale_features

RESULTS_DIR = ROOT / "results"
PRED_DIR = RESULTS_DIR / "predictions"
CAPS = [1, 2, 5, 10, None]
N_CF_DRAWS = 20


def _eval_models_on_df(X_tr_raw, y_tr, X_va_raw, y_va, X_te_raw, y_te, subset_models=None):
    models_to_run = subset_models or ["random_forest", "xgboost", "lightgbm", "catboost", "svm", "isolation_forest", "mlp"]
    X_tr_sc, X_va_sc, X_te_sc, _ = scale_features(X_tr_raw, X_va_raw, X_te_raw)
    res = {}
    for m in models_to_run:
        use_sc = needs_scaling(m)
        Xtr, Xva, Xte = (X_tr_sc, X_va_sc, X_te_sc) if use_sc else (X_tr_raw, X_va_raw, X_te_raw)
        seed_list = [SEEDS[0]] if m in DETERMINISTIC_MODELS else SEEDS
        per_seed = []
        for s in seed_list:
            clf, _ = fit_unified_model(m, Xtr, y_tr, Xva, y_va, seed=s)
            yp, ypr, raw = predict_unified(clf, m, Xte)
            per_seed.append(compute_classification_metrics(y_te, yp, ypr, raw_score=raw))
        res[m] = {
            k: {"mean": round(float(np.mean([d[k] for d in per_seed if d[k] is not None])), 4),
                "std": round(float(np.std([d[k] for d in per_seed if d[k] is not None])), 4)}
            for k in ["f1", "mcc", "balanced_accuracy", "roc_auc", "pr_auc", "fpr", "ece", "brier"]
        }
    return res


def _dedup_cap(df: pd.DataFrame, subset_cols: list[str], k: int | None) -> pd.DataFrame:
    if k is None:
        return df
    return df.groupby(subset_cols, sort=False, group_keys=False).head(k).reset_index(drop=True)


def main() -> None:
    t0 = time.time()
    out: dict = {"seeds": SEEDS, "n_counterfactual_draws": N_CF_DRAWS}

    # 1. Raw vs Cleaned CIC (UNSW -> Raw vs Cleaned CIC on 5_core) & Deduplication Schema Audit (5_core vs 11_si)
    unsw_tr = load_split("unsw_to_cic", "train")
    unsw_va = load_split("unsw_to_cic", "val")
    clean_cic = load_mapped("cic_improved_friday_portscan_si")
    raw_cic = load_mapped("cic_raw_friday_portscan_si")

    out["raw_vs_cleaned_cic"] = {
        "raw_stats": {
            "n": int(len(raw_cic)),
            "prevalence": round(float(raw_cic["label"].mean()), 4),
            "dup_pct_5core": round(100.0 * float(raw_cic[FEATURES_5_CORE].duplicated().mean()), 2),
            "dup_pct_11si": round(100.0 * float(raw_cic[FEATURES_11].duplicated().mean()), 2),
        },
        "cleaned_stats": {
            "n": int(len(clean_cic)),
            "prevalence": round(float(clean_cic["label"].mean()), 4),
            "dup_pct_5core": round(100.0 * float(clean_cic[FEATURES_5_CORE].duplicated().mean()), 2),
            "dup_pct_11si": round(100.0 * float(clean_cic[FEATURES_11].duplicated().mean()), 2),
        },
        "unsw_to_clean_cic_5core": _eval_models_on_df(
            unsw_tr[FEATURES_5_CORE].to_numpy(), unsw_tr["label"].to_numpy(),
            unsw_va[FEATURES_5_CORE].to_numpy(), unsw_va["label"].to_numpy(),
            clean_cic[FEATURES_5_CORE].to_numpy(), clean_cic["label"].to_numpy(),
        ),
        "unsw_to_raw_cic_5core": _eval_models_on_df(
            unsw_tr[FEATURES_5_CORE].to_numpy(), unsw_tr["label"].to_numpy(),
            unsw_va[FEATURES_5_CORE].to_numpy(), unsw_va["label"].to_numpy(),
            raw_cic[FEATURES_5_CORE].to_numpy(), raw_cic["label"].to_numpy(),
        ),
    }
    print("Completed 1/4: Raw vs Cleaned CIC audit.")

    # 2. SI vs Uncorrected Units Ablation (11 features across UNSW<->CIC)
    unsw_raw_df = load_unsw_full()
    unsw_rec_raw = map_unsw_df(unsw_raw_df, attack_cat_target="Reconnaissance", benign_ratio=2, random_state=42, unit_mode="raw_exported")
    fri_raw_df = load_cic_improved_day("friday", usecols=[
        "Flow Duration", "Total Fwd Packet", "Total Bwd packets",
        "Total Length of Fwd Packet", "Total Length of Bwd Packet",
        "Packet Length Mean", "Packet Length Variance", "Flow IAT Mean", "Flow IAT Std",
        "SYN Flag Count", "ACK Flag Count", "RST Flag Count", "FIN Flag Count", "Label",
    ])
    cic_rec_raw_units = map_cic_df(fri_raw_df, ["Portscan"], "cic2017_uncorrected", unit_mode="raw_exported")
    # Build identical index splits in uncorrected units
    from sklearn.model_selection import train_test_split
    u_tv, _ = train_test_split(unsw_rec_raw, train_size=12000, stratify=unsw_rec_raw["label"], random_state=42)
    u_tr_raw, u_va_raw = train_test_split(u_tv, test_size=2000, stratify=u_tv["label"], random_state=42)
    c_bal_raw = pd.concat([
        cic_rec_raw_units[cic_rec_raw_units["label"] == 1].sample(n=6000, random_state=42),
        cic_rec_raw_units[cic_rec_raw_units["label"] == 0].sample(n=6000, random_state=42),
    ]).sample(frac=1.0, random_state=42)
    c_tr_raw, c_va_raw = train_test_split(c_bal_raw, test_size=2000, stratify=c_bal_raw["label"], random_state=42)

    ab_models = ["random_forest", "xgboost", "svm", "isolation_forest", "mlp"]
    cic_tr_si = load_split("cic_to_unsw", "train")
    cic_va_si = load_split("cic_to_unsw", "val")
    unsw_si_full = load_mapped("unsw_recon_si")

    out["unit_ablation"] = {
        "unsw_to_cic_si_11": _eval_models_on_df(
            unsw_tr[FEATURES_11].to_numpy(), unsw_tr["label"].to_numpy(),
            unsw_va[FEATURES_11].to_numpy(), unsw_va["label"].to_numpy(),
            clean_cic[FEATURES_11].to_numpy(), clean_cic["label"].to_numpy(), ab_models,
        ),
        "unsw_to_cic_uncorrected_11": _eval_models_on_df(
            u_tr_raw[FEATURES_11].to_numpy(), u_tr_raw["label"].to_numpy(),
            u_va_raw[FEATURES_11].to_numpy(), u_va_raw["label"].to_numpy(),
            cic_rec_raw_units[FEATURES_11].to_numpy(), cic_rec_raw_units["label"].to_numpy(), ab_models,
        ),
        "cic_to_unsw_si_11": _eval_models_on_df(
            cic_tr_si[FEATURES_11].to_numpy(), cic_tr_si["label"].to_numpy(),
            cic_va_si[FEATURES_11].to_numpy(), cic_va_si["label"].to_numpy(),
            unsw_si_full[FEATURES_11].to_numpy(), unsw_si_full["label"].to_numpy(), ab_models,
        ),
        "cic_to_unsw_uncorrected_11": _eval_models_on_df(
            c_tr_raw[FEATURES_11].to_numpy(), c_tr_raw["label"].to_numpy(),
            c_va_raw[FEATURES_11].to_numpy(), c_va_raw["label"].to_numpy(),
            unsw_rec_raw[FEATURES_11].to_numpy(), unsw_rec_raw["label"].to_numpy(), ab_models,
        ),
    }
    print("Completed 2/4: Unit ablation.")

    # 3. Duplicate Capping Sensitivity (k=1,2,5,10,uncapped) using saved 5_core predictions on unsw_to_cic
    # Fast exact mask slicing on pre-saved prediction Parquets!
    te_u2c = load_split("unsw_to_cic", "test").reset_index(drop=True)
    pdir = PRED_DIR / "unsw_to_cic" / "5_core"
    cap_out = {}
    for k in CAPS:
        key = f"cap_{k}" if k is not None else "uncapped"
        if k is None:
            idx = np.arange(len(te_u2c))
        else:
            idx = te_u2c.groupby(FEATURES_5_CORE, sort=False).head(k).index.to_numpy()
        y_sub = te_u2c.iloc[idx]["label"].to_numpy()
        cap_entry = {
            "test_n": int(len(idx)),
            "attacks": int(y_sub.sum()),
            "prevalence": round(float(y_sub.mean()), 4),
            "all_pos_f1": round(all_positive_reference(y_sub)["f1"], 4),
            "models_5core": {},
        }
        for m in ab_models:
            slist = [SEEDS[0]] if m in DETERMINISTIC_MODELS else SEEDS
            ms = []
            for s in slist:
                dfp = pd.read_parquet(pdir / f"{m}_seed{s}.parquet")
                ms.append(compute_classification_metrics(y_sub, dfp["y_pred"].to_numpy()[idx], dfp["y_prob"].to_numpy()[idx]))
            cap_entry["models_5core"][m] = {
                mk: {"mean": round(float(np.mean([d[mk] for d in ms if d[mk] is not None])), 4),
                     "std": round(float(np.std([d[mk] for d in ms if d[mk] is not None])), 4)}
                for mk in ["f1", "mcc", "roc_auc", "fpr"]
            }
        cap_out[key] = cap_entry
    out["duplicate_caps"] = cap_out
    print("Completed 3/4: Duplicate caps.")

    # 4. 20-Draw Controlled 2x2 Prevalence-Duplicate Factorization (fixes single-draw artifact & arithmetic!)
    uniq_idx = te_u2c.groupby(FEATURES_5_CORE, sort=False).head(1).index.to_numpy()
    uniq_df = te_u2c.iloc[uniq_idx]
    pi_full = float(te_u2c["label"].mean())
    pi_uniq = float(uniq_df["label"].mean())

    pos_u = np.where(uniq_df["label"].to_numpy() == 1)[0]
    neg_u = np.where(uniq_df["label"].to_numpy() == 0)[0]
    pos_f = np.where(te_u2c["label"].to_numpy() == 1)[0]
    neg_f = np.where(te_u2c["label"].to_numpy() == 0)[0]

    cf_models = ["random_forest", "xgboost", "svm", "mlp"]
    cf_cells = {"full_nat": [], "unique_nat": [], "unique_at_full_prev": [], "full_at_unique_prev": []}

    # Exact fixed cells (no subsampling randomness) + 20 MC draws for subsampled cells
    n_neg_at_fullp = int(round(len(pos_u) * (1.0 - pi_full) / pi_full))
    n_pos_at_uniqp = int(round(len(neg_f) * pi_uniq / (1.0 - pi_uniq)))

    cf_summary = {
        "n_unique_5core": int(len(uniq_idx)),
        "n_unique_11si": int(len(te_u2c.drop_duplicates(subset=FEATURES_11))),
        "pi_full": round(pi_full, 4),
        "pi_unique_5core": round(pi_uniq, 4),
        "cells": {},
    }

    for cell in ["full_nat", "unique_nat", "unique_at_full_prev", "full_at_unique_prev"]:
        cell_res = {"models": {}}
        rng = np.random.default_rng(100 + hash(cell) % 1000)
        if cell == "full_nat":
            draw_idxs = [np.arange(len(te_u2c))]
        elif cell == "unique_nat":
            draw_idxs = [uniq_idx]
        elif cell == "unique_at_full_prev":
            draw_idxs = [np.concatenate([uniq_idx[pos_u], uniq_idx[rng.choice(neg_u, size=min(len(neg_u), n_neg_at_fullp), replace=False)]]) for _ in range(N_CF_DRAWS)]
        else:
            draw_idxs = [np.concatenate([rng.choice(pos_f, size=min(len(pos_f), n_pos_at_uniqp), replace=False), neg_f]) for _ in range(N_CF_DRAWS)]

        y_ref = te_u2c["label"].to_numpy()[draw_idxs[0]]
        cell_res["test_n"] = int(len(y_ref))
        cell_res["prevalence"] = round(float(y_ref.mean()), 4)
        for m in cf_models:
            slist = [SEEDS[0]] if m in DETERMINISTIC_MODELS else SEEDS
            vals = []
            for s in slist:
                dfp = pd.read_parquet(pdir / f"{m}_seed{s}.parquet")
                yt = dfp["y_true"].to_numpy()
                yh = dfp["y_pred"].to_numpy()
                yp = dfp["y_prob"].to_numpy()
                for idxs in draw_idxs:
                    vals.append(compute_classification_metrics(yt[idxs], yh[idxs], yp[idxs]))
            cell_res["models"][m] = {
                mk: {"mean": round(float(np.mean([d[mk] for d in vals if d[mk] is not None])), 4),
                     "std": round(float(np.std([d[mk] for d in vals if d[mk] is not None])), 4)}
                for mk in ["f1", "mcc", "roc_auc", "fpr"]
            }
        cf_summary["cells"][cell] = cell_res

    # Precompute exact matched-prevalence SVM ROC inflation deltas cleanly!
    sc = cf_summary["cells"]
    svm_roc_full = sc["full_nat"]["models"]["svm"]["roc_auc"]["mean"]
    svm_roc_uniq_fullp = sc["unique_at_full_prev"]["models"]["svm"]["roc_auc"]["mean"]
    svm_roc_uniq = sc["unique_nat"]["models"]["svm"]["roc_auc"]["mean"]
    svm_roc_full_uniqp = sc["full_at_unique_prev"]["models"]["svm"]["roc_auc"]["mean"]
    cf_summary["svm_duplicate_roc_inflation_matched_fullp"] = round(svm_roc_full - svm_roc_uniq_fullp, 4)
    cf_summary["svm_duplicate_roc_inflation_matched_uniqp"] = round(svm_roc_full_uniqp - svm_roc_uniq, 4)

    out["controlled_prevalence"] = cf_summary
    out_path = RESULTS_DIR / "ablation" / "unit_cleaning_dedup.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w") as f:
        json.dump(out, f, indent=2)
    print(f"Saved E7 ablation/cleaning/dedup -> {out_path} ({time.time() - t0:.1f}s)")


if __name__ == "__main__":
    main()
