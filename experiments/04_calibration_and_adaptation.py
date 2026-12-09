#!/usr/bin/env python3
"""Post-hoc Calibration (Unique-Score Grid) & Unsupervised Domain Adaptation (Quantile & CORAL) on Unit-Corrected Data."""

import json
import sys
import time
from pathlib import Path
import numpy as np
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.features import (
    FEATURES_11,
    FEATURES_5_CORE,
    align_unlabeled_coral,
    align_unlabeled_quantile,
)
from src.loaders import load_split
from src.metrics import (
    all_positive_reference,
    bayesian_prevalence_adjust,
    eval_at_threshold,
    exact_threshold_search,
)
from src.models import (
    DETERMINISTIC_MODELS,
    MODELS,
    SEEDS,
    fit_unified_model,
    needs_scaling,
    predict_unified,
    scale_features,
)

OUT_PATH = ROOT / "results" / "calibration" / "q1_calibration_adaptation.json"
METHODS = [
    "uncalibrated",
    "platt_fixed05",
    "isotonic_fixed05",
    "source_optimal",
    "prevalence_adjusted",
    "target_optimal_f1",
    "target_optimal_mcc",
]


def _eval_calibration(direction: str, feats: list[str], model_name: str, seed: int) -> dict:
    tr, va, te = load_split(direction, "train"), load_split(direction, "val"), load_split(direction, "test")
    y_tr, y_va, y_te = tr["label"].values, va["label"].values, te["label"].values
    if needs_scaling(model_name):
        X_tr, X_va, X_te, _ = scale_features(tr[feats], va[feats], te[feats])
    else:
        X_tr, X_va, X_te = tr[feats].values, va[feats].values, te[feats].values

    clf, _ = fit_unified_model(model_name, X_tr, y_tr, X_va, y_va, seed)
    _, val_probs, _ = predict_unified(clf, model_name, X_va)
    _, test_probs, _ = predict_unified(clf, model_name, X_te)

    pi_s, pi_t = float(np.mean(y_va)), float(np.mean(y_te))

    m_uncal = eval_at_threshold(y_te, test_probs, 0.5)
    m_uncal["roc_auc"] = float(roc_auc_score(y_te, test_probs))

    platt = LogisticRegression(solver="lbfgs", C=1.0).fit(val_probs.reshape(-1, 1), y_va)
    m_platt = eval_at_threshold(y_te, platt.predict_proba(test_probs.reshape(-1, 1))[:, 1], 0.5)

    iso = IsotonicRegression(y_min=0.0, y_max=1.0, out_of_bounds="clip").fit(val_probs, y_va)
    m_iso = eval_at_threshold(y_te, iso.predict(test_probs), 0.5)

    va_opt = exact_threshold_search(y_va, val_probs)["best_f1"]
    m_src = eval_at_threshold(y_te, test_probs, va_opt["th"])

    m_prev = eval_at_threshold(y_te, bayesian_prevalence_adjust(test_probs, pi_s, pi_t), 0.5)
    te_opt = exact_threshold_search(y_te, test_probs)

    return {
        "uncalibrated": m_uncal,
        "platt_fixed05": m_platt,
        "isotonic_fixed05": m_iso,
        "source_optimal": m_src,
        "prevalence_adjusted": m_prev,
        "target_optimal_f1": te_opt["best_f1"],
        "target_optimal_mcc": te_opt["best_mcc"],
    }


def _eval_unsupervised_adapt(direction: str, feats: list[str], model_name: str, seed: int, adapt: str) -> dict:
    tr, va, te = load_split(direction, "train"), load_split(direction, "val"), load_split(direction, "test")
    y_tr, y_va, y_te = tr["label"].values, va["label"].values, te["label"].values
    X_tr_raw, X_va_raw, X_te_raw = tr[feats].values, va[feats].values, te[feats].values

    if adapt == "quantile":
        X_tr, X_va, X_te = align_unlabeled_quantile(X_tr_raw, X_va_raw, X_te_raw, seed=42)
    elif adapt == "coral":
        X_tr, X_va, X_te = align_unlabeled_coral(X_tr_raw, X_va_raw, X_te_raw, reg=1.0)
    else:
        raise ValueError(adapt)

    clf, _ = fit_unified_model(model_name, X_tr, y_tr, X_va, y_va, seed)
    preds, probs, _ = predict_unified(clf, model_name, X_te)
    res = eval_at_threshold(y_te, probs, 0.5)
    res["roc_auc"] = float(roc_auc_score(y_te, probs))
    return res


def main() -> None:
    t0 = time.time()
    out = {"all_positive_reference": {}, "calibration": {}, "unsupervised_adaptation": {}}

    for direction in ["unsw_to_cic", "cic_to_unsw"]:
        te = load_split(direction, "test")
        out["all_positive_reference"][direction] = all_positive_reference(te["label"].values)
        out["calibration"][direction] = {}
        out["unsupervised_adaptation"][direction] = {}

        for sc_name, feats in [("5_core", FEATURES_5_CORE), ("11_si", FEATURES_11)]:
            print(f"\n=== Calibration & Adaptation: {direction} | {sc_name} ===")
            out["calibration"][direction][sc_name] = {}
            out["unsupervised_adaptation"][direction][sc_name] = {}

            for m in MODELS:
                tm = time.time()
                if m in DETERMINISTIC_MODELS:
                    cal_runs = [_eval_calibration(direction, feats, m, SEEDS[0])] * len(SEEDS)
                    q_runs = [_eval_unsupervised_adapt(direction, feats, m, SEEDS[0], "quantile")] * len(SEEDS)
                    c_runs = [_eval_unsupervised_adapt(direction, feats, m, SEEDS[0], "coral")] * len(SEEDS)
                else:
                    cal_runs = [_eval_calibration(direction, feats, m, s) for s in SEEDS]
                    q_runs = [_eval_unsupervised_adapt(direction, feats, m, s, "quantile") for s in SEEDS]
                    c_runs = [_eval_unsupervised_adapt(direction, feats, m, s, "coral") for s in SEEDS]

                out["calibration"][direction][sc_name][m] = {}
                for meth in METHODS:
                    out["calibration"][direction][sc_name][m][meth] = {
                        k: {
                            "mean": round(float(np.mean([r[meth][k] for r in cal_runs])), 4),
                            "std": round(float(np.std([r[meth][k] for r in cal_runs], ddof=1)), 4),
                        }
                        for k in ["f1", "mcc", "ba", "fpr", "ppr", "th"]
                    }

                out["unsupervised_adaptation"][direction][sc_name][m] = {}
                for aname, aruns in [("quantile", q_runs), ("coral", c_runs)]:
                    out["unsupervised_adaptation"][direction][sc_name][m][aname] = {
                        k: {
                            "mean": round(float(np.mean([r[k] for r in aruns])), 4),
                            "std": round(float(np.std([r[k] for r in aruns], ddof=1)), 4),
                        }
                        for k in ["f1", "mcc", "ba", "fpr", "ppr", "roc_auc"]
                    }

                uncal = out["calibration"][direction][sc_name][m]["uncalibrated"]["mcc"]["mean"]
                coral = out["unsupervised_adaptation"][direction][sc_name][m]["coral"]["mcc"]["mean"]
                or_mcc = out["calibration"][direction][sc_name][m]["target_optimal_mcc"]["mcc"]["mean"]
                print(f"  {m:<16}: Uncal MCC={uncal:+.4f} | Oracle MCC={or_mcc:+.4f} | CORAL MCC={coral:+.4f} ({time.time() - tm:.1f}s)")

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_PATH, "w") as f:
        json.dump(out, f, indent=2)
    print(f"\nSaved calibration & domain adaptation -> {OUT_PATH} ({time.time() - t0:.1f}s)")


if __name__ == "__main__":
    main()
