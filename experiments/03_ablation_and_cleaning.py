#!/usr/bin/env python3
"""Diagnostic Ablations: (A) Unit Mismatch, (B) Raw vs Cleaned CIC-IDS-2017, (C) Duplicate Caps & Prevalence."""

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

OUT_PATH = ROOT / "results" / "ablation" / "unit_cleaning_dedup.json"


def _eval_df(tr, va, te, feats: list[str]) -> dict:
    y_tr, y_va, y_te = tr["label"].values, va["label"].values, te["label"].values
    out = {}
    for m in MODELS:
        if needs_scaling(m):
            X_tr, X_va, X_te, _ = scale_features(tr[feats], va[feats], te[feats])
        else:
            X_tr, X_va, X_te = tr[feats].values, va[feats].values, te[feats].values

        seed_runs = []
        if m in DETERMINISTIC_MODELS:
            clf, _ = fit_unified_model(m, X_tr, y_tr, X_va, y_va, SEEDS[0])
            preds, probs, raw = predict_unified(clf, m, X_te)
            seed_runs = [compute_classification_metrics(y_te, preds, probs, raw)] * len(SEEDS)
        else:
            for s in SEEDS:
                clf, _ = fit_unified_model(m, X_tr, y_tr, X_va, y_va, s)
                preds, probs, raw = predict_unified(clf, m, X_te)
                seed_runs.append(compute_classification_metrics(y_te, preds, probs, raw))

        out[m] = {
            k: {
                "mean": round(float(np.mean([r[k] for r in seed_runs if r[k] is not None])), 4),
                "std": round(float(np.std([r[k] for r in seed_runs if r[k] is not None], ddof=1)), 4),
            }
            for k in ["f1", "mcc", "balanced_accuracy", "roc_auc", "fpr", "ppr"]
        }
    return out


def _uncorrect_units(df: pd.DataFrame, corpus: str) -> pd.DataFrame:
    d = df.copy()
    if corpus == "cic":
        d["flow_interval_mean"] = d["flow_interval_mean"] * 1e6
        d["flow_interval_var"] = d["flow_interval_var"] * 1e12
    elif corpus == "unsw":
        d["flow_interval_mean"] = d["flow_interval_mean"] * 1000.0
    return d


def main() -> None:
    t0 = time.time()
    report = {}

    # A. Unit-Mismatch Diagnostic Ablation (Raw Exported ms/us vs SI seconds)
    print("=== [A] Unit-Mismatch Diagnostic Ablation (UNSW <-> CIC, Cleaned) ===")
    u2c_tr, u2c_va, u2c_te = load_split("unsw_to_cic", "train"), load_split("unsw_to_cic", "val"), load_split("unsw_to_cic", "test")
    c2u_tr, c2u_va, c2u_te = load_split("cic_to_unsw", "train"), load_split("cic_to_unsw", "val"), load_split("cic_to_unsw", "test")

    report["unit_ablation"] = {
        "unsw_to_cic_si_11": _eval_df(u2c_tr, u2c_va, u2c_te, FEATURES_11),
        "unsw_to_cic_uncorrected_11": _eval_df(_uncorrect_units(u2c_tr, "unsw"), _uncorrect_units(u2c_va, "unsw"), _uncorrect_units(u2c_te, "cic"), FEATURES_11),
        "cic_to_unsw_si_11": _eval_df(c2u_tr, c2u_va, c2u_te, FEATURES_11),
        "cic_to_unsw_uncorrected_11": _eval_df(_uncorrect_units(c2u_tr, "cic"), _uncorrect_units(c2u_va, "cic"), _uncorrect_units(c2u_te, "unsw"), FEATURES_11),
    }

    # B. Engelen et al. Raw CIC-IDS-2017 vs Cleaned CICIDS2017_improved Comparison
    print("\n=== [B] Raw CIC-IDS-2017 vs Engelen et al. Cleaned CIC-IDS-2017 ===")
    raw_cic = load_mapped("cic_raw_friday_portscan_si")
    clean_cic = u2c_te  # full cleaned Friday Portscan (447,610)
    raw_dup_pct = round(100.0 * float(raw_cic[FEATURES_11].duplicated().mean()), 2)
    clean_dup_pct = round(100.0 * float(clean_cic[FEATURES_11].duplicated().mean()), 2)
    report["raw_vs_cleaned_cic"] = {
        "raw_stats": {"total": int(len(raw_cic)), "attacks": int(raw_cic["label"].sum()), "prevalence": round(float(raw_cic["label"].mean()), 4), "dup_pct_11": raw_dup_pct},
        "cleaned_stats": {"total": int(len(clean_cic)), "attacks": int(clean_cic["label"].sum()), "prevalence": round(float(clean_cic["label"].mean()), 4), "dup_pct_11": clean_dup_pct},
        "unsw_to_raw_cic_5core": _eval_df(u2c_tr, u2c_va, raw_cic, FEATURES_5_CORE),
        "unsw_to_clean_cic_5core": _eval_df(u2c_tr, u2c_va, clean_cic, FEATURES_5_CORE),
        "unsw_to_raw_cic_11si": _eval_df(u2c_tr, u2c_va, raw_cic, FEATURES_11),
        "unsw_to_clean_cic_11si": _eval_df(u2c_tr, u2c_va, clean_cic, FEATURES_11),
    }
    print(f"  Raw CIC dup%={raw_dup_pct}% (prev={report['raw_vs_cleaned_cic']['raw_stats']['prevalence']}) | Clean CIC dup%={clean_dup_pct}% (prev={report['raw_vs_cleaned_cic']['cleaned_stats']['prevalence']})")

    # C. Unit-Corrected Duplicate Caps & Controlled Prevalence on Cleaned CIC
    print("\n=== [C] Unit-Corrected Duplicate Sensitivity & Controlled Prevalence ===")
    dup_caps = {}
    for cap in [1, 2, 5, 10, None]:
        k = f"cap_{cap}" if cap is not None else "uncapped"
        te_sub = clean_cic.groupby(FEATURES_5_CORE, sort=False).head(cap).reset_index(drop=True) if cap else clean_cic
        dup_caps[k] = {
            "test_n": int(len(te_sub)),
            "attacks": int(te_sub["label"].sum()),
            "prevalence": round(float(te_sub["label"].mean()), 4),
            "all_pos_f1": round(all_positive_reference(te_sub["label"].values)["f1"], 4),
            "models_5core": _eval_df(u2c_tr, u2c_va, te_sub, FEATURES_5_CORE),
        }
        print(f"  {k:<8}: N={len(te_sub):>6}, prev={te_sub['label'].mean():.4f} | XGB F1={dup_caps[k]['models_5core']['xgboost']['f1']['mean']:.4f}, LGBM F1={dup_caps[k]['models_5core']['lightgbm']['f1']['mean']:.4f}")

    # Controlled prevalence matching unique prevalence vs full prevalence
    te_unique = clean_cic.groupby(FEATURES_5_CORE, sort=False).head(1).reset_index(drop=True)
    p_uniq = float(te_unique["label"].mean())
    p_full = float(clean_cic["label"].mean())

    # Subsample unique benign to match full prevalence (p_full)
    u_att = te_unique[te_unique["label"] == 1]
    u_ben_n = int(round(len(u_att) * (1.0 - p_full) / p_full))
    te_uniq_at_full_p = pd.concat([u_att, te_unique[te_unique["label"] == 0].sample(n=min(u_ben_n, int((te_unique["label"] == 0).sum())), random_state=42)]).sample(frac=1.0, random_state=42)

    # Subsample full attacks to match unique prevalence (p_uniq)
    f_ben = clean_cic[clean_cic["label"] == 0]
    f_att_n = int(round(len(f_ben) * p_uniq / (1.0 - p_uniq)))
    te_full_at_uniq_p = pd.concat([clean_cic[clean_cic["label"] == 1].sample(n=min(f_att_n, int(clean_cic["label"].sum())), random_state=42), f_ben]).sample(frac=1.0, random_state=42)

    report["duplicate_caps"] = dup_caps
    report["controlled_prevalence"] = {
        "full_nat": {"n": len(clean_cic), "prev": round(p_full, 4), "models": dup_caps["uncapped"]["models_5core"]},
        "unique_at_full_prev": {"n": len(te_uniq_at_full_p), "prev": round(float(te_uniq_at_full_p["label"].mean()), 4), "models": _eval_df(u2c_tr, u2c_va, te_uniq_at_full_p, FEATURES_5_CORE)},
        "unique_nat": {"n": len(te_unique), "prev": round(p_uniq, 4), "models": dup_caps["cap_1"]["models_5core"]},
        "full_at_unique_prev": {"n": len(te_full_at_uniq_p), "prev": round(float(te_full_at_uniq_p["label"].mean()), 4), "models": _eval_df(u2c_tr, u2c_va, te_full_at_uniq_p, FEATURES_5_CORE)},
    }

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_PATH, "w") as f:
        json.dump(report, f, indent=2)
    print(f"\nSaved unit, raw-vs-clean, and duplicate ablations -> {OUT_PATH} ({time.time() - t0:.1f}s)")


if __name__ == "__main__":
    main()
