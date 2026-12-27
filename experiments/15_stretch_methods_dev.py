#!/usr/bin/env python3
"""Stretch Goal (Part 1 - Development on Existing Data Only):
Develops and freezes two strictly label-free domain adaptation methods to diagnose
why cross-exporter transfer stays poor (mean MCC ~ 0.1):

Method 1 (Rank-ECDF CORAL):
  Maps source (train, val) into source-ECDF uniform ranks and target (adapt, eval)
  into target_adapt-ECDF uniform ranks BEFORE strictly inductive CORAL alignment
  via src.adaptation.run_inductive_adaptor("coral", ...). Removes exporter
  unit/header-offset monotonic distortions without touching target labels or +Q.

Method 2 (Rank-ECDF CORAL + Unsupervised 2-GMM Cutoff):
  Applies Method 1 representation alignment, then fits a 2-component Gaussian Mixture
  Model on unlabeled target_adapt predicted probabilities to set a label-free decision
  cutoff (falling back to p >= 0.50 if separation |mu1 - mu0| < 0.15 or std < 0.03).
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
from sklearn.mixture import GaussianMixture
from sklearn.model_selection import train_test_split

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.adaptation import run_inductive_adaptor
from src.features import FEATURES_5_CORE
from src.loaders import load_split
from src.metrics import compute_classification_metrics, eval_at_threshold
from src.models import DETERMINISTIC_MODELS

RESULTS_DIR = ROOT / "results"
ADAPT_COHORTS = [
    "time_wise", "cic_to_unsw", "unsw_to_cic", "cic17_to_cic18",
    "unsw_to_ton", "cic_to_ton", "dos_cic_to_unsw",
    "cic17_to_hikari21", "unsw_to_hikari21", "hikari_21_to_22_longitudinal",
]
MODELS = ["random_forest", "xgboost", "lightgbm", "catboost", "svm", "mlp"]
SEEDS = [42, 7, 13]


def _ecdf_rank(x_ref: np.ndarray, x_q: np.ndarray) -> np.ndarray:
    s = np.sort(x_ref)
    return np.searchsorted(s, x_q, side="right") / max(1, len(s))


def transform_rank_ecdf(X_ref: np.ndarray, X_q: np.ndarray) -> np.ndarray:
    return np.column_stack([_ecdf_rank(X_ref[:, j], X_q[:, j]) for j in range(X_ref.shape[1])])


def gmm_cutoff(probs_adapt: np.ndarray, min_sep: float = 0.15) -> float:
    p = np.clip(np.asarray(probs_adapt, dtype=np.float64), 1e-6, 1.0 - 1e-6)
    if np.std(p) < 0.03:
        return 0.50
    gmm = GaussianMixture(n_components=2, random_state=42, max_iter=100).fit(p.reshape(-1, 1))
    means = np.sort(gmm.means_.ravel())
    if abs(means[1] - means[0]) < min_sep:
        return 0.50
    return float(0.5 * (means[0] + means[1]))


def main() -> None:
    t0 = time.time()
    cells = []
    for cohort in ADAPT_COHORTS:
        df_tr = load_split(cohort, "train")
        df_va = load_split(cohort, "val")
        df_te = load_split(cohort, "test")

        idx = np.arange(len(df_te))
        y_all = df_te["label"].to_numpy(dtype=int)
        a_idx, e_idx = train_test_split(idx, test_size=0.5, stratify=y_all, random_state=42)

        X_tr = df_tr[FEATURES_5_CORE].to_numpy(dtype=np.float64)
        y_tr = df_tr["label"].to_numpy(dtype=int)
        X_va = df_va[FEATURES_5_CORE].to_numpy(dtype=np.float64)
        y_va = df_va["label"].to_numpy(dtype=int)
        X_a = df_te.iloc[a_idx][FEATURES_5_CORE].to_numpy(dtype=np.float64)
        X_e = df_te.iloc[e_idx][FEATURES_5_CORE].to_numpy(dtype=np.float64)
        y_e = y_all[e_idx]

        R_tr = transform_rank_ecdf(X_tr, X_tr)
        R_va = transform_rank_ecdf(X_tr, X_va)
        R_a = transform_rank_ecdf(X_a, X_a)
        R_e = transform_rank_ecdf(X_a, X_e)

        for mname in MODELS:
            slist = [SEEDS[0]] if mname in DETERMINISTIC_MODELS else SEEDS
            m_none, m_coral, m_m1, m_m2 = [], [], [], []
            for s in slist:
                yp_n, ypr_n, raw_n, _, _, _ = run_inductive_adaptor(
                    "none", mname, X_tr, y_tr, X_va, y_va, X_a, X_e, seed=s
                )
                yp_c, ypr_c, raw_c, _, _, _ = run_inductive_adaptor(
                    "coral", mname, X_tr, y_tr, X_va, y_va, X_a, X_e, seed=s
                )
                yp_r, ypr_r, raw_r, _, _, ypr_ra = run_inductive_adaptor(
                    "coral", mname, R_tr, y_tr, R_va, y_va, R_a, R_e, seed=s
                )
                m_none.append(compute_classification_metrics(y_e, yp_n, ypr_n, raw_score=raw_n))
                m_coral.append(compute_classification_metrics(y_e, yp_c, ypr_c, raw_score=raw_c))
                m_m1.append(compute_classification_metrics(y_e, yp_r, ypr_r, raw_score=raw_r))
                th_gmm = gmm_cutoff(ypr_ra)
                m_m2.append(eval_at_threshold(y_e, ypr_r, th_gmm))

            for label, arr in [
                ("none", m_none),
                ("coral", m_coral),
                ("rank_ecdf_coral", m_m1),
                ("rank_ecdf_coral_gmm", m_m2),
            ]:
                mean_mcc = float(np.mean([x["mcc"] for x in arr]))
                mean_fpr = float(np.mean([x["fpr"] for x in arr]))
                cells.append({
                    "cohort": cohort,
                    "model": mname,
                    "method": label,
                    "mcc": round(mean_mcc, 4),
                    "fpr": round(mean_fpr, 4),
                    "cat_fail": bool(mean_mcc < -0.10 or mean_fpr > 0.35),
                })

    summary = {}
    for meth in ["none", "coral", "rank_ecdf_coral", "rank_ecdf_coral_gmm"]:
        sub = [c for c in cells if c["method"] == meth]
        summary[meth] = {
            "n_cells": len(sub),
            "mean_mcc": round(float(np.mean([c["mcc"] for c in sub])), 4),
            "mean_fpr": round(float(np.mean([c["fpr"] for c in sub])), 4),
            "cat_fail_count": sum(1 for c in sub if c["cat_fail"]),
            "cat_fail_pct": round(100.0 * sum(1 for c in sub if c["cat_fail"]) / len(sub), 2),
        }

    out = {"summary": summary, "cells": cells, "runtime_s": round(time.time() - t0, 1)}
    out_path = RESULTS_DIR / "calibration" / "v9_stretch_dev_existing.json"
    with open(out_path, "w") as f:
        json.dump(out, f, indent=2)
    print(f"Saved {out_path} in {out['runtime_s']}s")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
