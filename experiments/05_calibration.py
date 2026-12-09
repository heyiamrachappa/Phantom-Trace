#!/usr/bin/env python3
"""Run post-hoc calibration and exact unique-score threshold analyses (Tables 16-17)."""

import json
import sys
import time
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.features import FEATURES_11
from src.loaders import load_split
from src.metrics import (
    all_positive_reference,
    bayesian_prevalence_adjust,
    eval_at_threshold,
    exact_threshold_search,
)
from src.models import FIXED_MODEL_CONFIGS, MODELS, SEEDS, fit_tuned_model, predict_scores, scale_split_features

CALIB_DIR = ROOT / "results" / "calibration"
DIRECTIONS = ["unsw_to_cic", "cic_to_unsw"]
METHODS = [
    "uncalibrated",
    "platt_fixed05",
    "isotonic_fixed05",
    "source_optimal",
    "prevalence_adjusted",
    "target_optimal_f1",
    "target_optimal_mcc",
]


def _run_case(direction: str, model_name: str, seed: int) -> dict:
    tr = load_split(direction, "train")
    va = load_split(direction, "val")
    te = load_split(direction, "test")

    y_tr = tr["label"].values
    y_va = va["label"].values
    y_te = te["label"].values

    needs_scaling = FIXED_MODEL_CONFIGS[model_name]["needs_scaling"]
    if needs_scaling:
        X_tr, X_va, X_te, _ = scale_split_features(tr, va, te, FEATURES_11)
    else:
        X_tr, X_va, X_te = tr[FEATURES_11], va[FEATURES_11], te[FEATURES_11]

    # IF baseline uses validation median score as logistic center (matching calibration Table 17)
    clf, _, _, _ = fit_tuned_model(
        model_name, X_tr, y_tr, X_va, y_va, seed, use_grid_search=False, if_threshold_mode="val_median"
    )
    _, val_probs, _ = predict_scores(clf, model_name, X_va)
    _, test_probs, _ = predict_scores(clf, model_name, X_te)

    pi_source = float(np.mean(y_va))
    pi_target = float(np.mean(y_te))

    # 1. Uncalibrated (fixed 0.5)
    m_uncal = eval_at_threshold(y_te, test_probs, 0.5)
    m_uncal["roc_auc"] = float(roc_auc_score(y_te, test_probs))

    # 2. Platt scaling (source validation)
    platt = LogisticRegression(solver="lbfgs", C=1.0)
    platt.fit(val_probs.reshape(-1, 1), y_va)
    platt_probs = platt.predict_proba(test_probs.reshape(-1, 1))[:, 1]
    m_platt = eval_at_threshold(y_te, platt_probs, 0.5)

    # 3. Isotonic regression (source validation)
    iso = IsotonicRegression(y_min=0.0, y_max=1.0, out_of_bounds="clip")
    iso.fit(val_probs, y_va)
    iso_probs = iso.predict(test_probs)
    m_iso = eval_at_threshold(y_te, iso_probs, 0.5)

    # 4. Source-optimal threshold over all unique validation scores
    va_opt = exact_threshold_search(y_va, val_probs)["best_f1"]
    m_src_opt = eval_at_threshold(y_te, test_probs, va_opt["th"])

    # 5. Prevalence-adjusted oracle (Saerens et al. 2002)
    prev_probs = bayesian_prevalence_adjust(test_probs, pi_source, pi_target)
    m_prev_adj = eval_at_threshold(y_te, prev_probs, 0.5)

    # 6 & 7. Target-optimal oracle thresholds (best F1 and best MCC across all unique target scores)
    te_opt = exact_threshold_search(y_te, test_probs)

    return {
        "direction": direction,
        "model": model_name,
        "seed": seed,
        "source_prevalence": pi_source,
        "target_prevalence": pi_target,
        "uncalibrated": m_uncal,
        "platt_fixed05": m_platt,
        "isotonic_fixed05": m_iso,
        "source_optimal": m_src_opt,
        "prevalence_adjusted": m_prev_adj,
        "target_optimal_f1": te_opt["best_f1"],
        "target_optimal_mcc": te_opt["best_mcc"],
    }


def main() -> None:
    CALIB_DIR.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    all_runs = []
    summary = {"all_positive_reference": {}, "results": {}}

    for direction in DIRECTIONS:
        print(f"\n=== Calibration: {direction} ===")
        te = load_split(direction, "test")
        summary["all_positive_reference"][direction] = all_positive_reference(te["label"].values)
        summary["results"][direction] = {}

        for m in MODELS:
            tm = time.time()
            runs = [_run_case(direction, m, s) for s in SEEDS]
            all_runs.extend(runs)
            summary["results"][direction][m] = {}
            for meth in METHODS:
                summary["results"][direction][m][meth] = {}
                for k in ["f1", "mcc", "ba", "ppr", "th", "precision", "recall"]:
                    vals = [r[meth][k] for r in runs]
                    summary["results"][direction][m][meth][k] = {
                        "mean": round(float(np.mean(vals)), 4),
                        "std": round(float(np.std(vals, ddof=1)), 4) if len(vals) > 1 else 0.0,
                    }
            uncal = summary["results"][direction][m]["uncalibrated"]["f1"]["mean"]
            platt = summary["results"][direction][m]["platt_fixed05"]["f1"]["mean"]
            iso = summary["results"][direction][m]["isotonic_fixed05"]["f1"]["mean"]
            src = summary["results"][direction][m]["source_optimal"]["f1"]["mean"]
            prev = summary["results"][direction][m]["prevalence_adjusted"]["f1"]["mean"]
            or_f1 = summary["results"][direction][m]["target_optimal_f1"]["f1"]["mean"]
            or_mcc = summary["results"][direction][m]["target_optimal_mcc"]["mcc"]["mean"]
            print(f"  {m:<16}: Uncal={uncal:.4f} | Platt={platt:.4f} | Iso={iso:.4f} | Src={src:.4f} | Prev={prev:.4f} | OracleF1={or_f1:.4f} | OracleMCC={or_mcc:.4f} ({time.time() - tm:.1f}s)")

    flat_rows = []
    for r in all_runs:
        row = {"direction": r["direction"], "model": r["model"], "seed": r["seed"]}
        for meth in METHODS:
            for k, v in r[meth].items():
                row[f"{meth}_{k}"] = v
        flat_rows.append(row)

    pd.DataFrame(flat_rows).to_csv(CALIB_DIR / "threshold_calibration.csv", index=False)
    with open(CALIB_DIR / "threshold_calibration.json", "w") as f:
        json.dump(summary, f, indent=2)
    print(f"\nSaved calibration summary in {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
