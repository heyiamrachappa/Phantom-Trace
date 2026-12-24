#!/usr/bin/env python3
"""E6: Multi-draw (20 MC draws) operational prevalence (0.1%, 1%, 5%, 10%), fixed-FPR, and calibration audit."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.metrics import all_positive_reference, compute_classification_metrics
from src.models import DETERMINISTIC_MODELS, MODELS, SEEDS

RESULTS_DIR = ROOT / "results"
PRED_DIR = RESULTS_DIR / "predictions"

COHORTS = ["time_wise", "time_wise_ip_disjoint", "host_wise_balanced", "cic17_to_cic18", "unsw_to_cic", "cic_to_unsw"]
PREVALENCES = [0.001, 0.01, 0.05, 0.10]
N_MC_DRAWS = 20
TARGET_SAMPLE_N = 25000


def _sample_at_prevalence(y_true: np.ndarray, target_prev: float, rng: np.random.Generator) -> np.ndarray:
    pos_idx = np.where(y_true == 1)[0]
    neg_idx = np.where(y_true == 0)[0]
    n_tot = min(TARGET_SAMPLE_N, len(neg_idx) + len(pos_idx))
    n_pos = max(5, int(round(target_prev * n_tot)))
    n_neg = max(50, n_tot - n_pos)
    if n_pos > len(pos_idx):
        n_pos = len(pos_idx)
        n_neg = min(len(neg_idx), int(round(n_pos * (1.0 - target_prev) / target_prev)))
    if n_neg > len(neg_idx):
        n_neg = len(neg_idx)
    p_draw = rng.choice(pos_idx, size=n_pos, replace=False)
    n_draw = rng.choice(neg_idx, size=n_neg, replace=False)
    idx = np.concatenate([p_draw, n_draw])
    rng.shuffle(idx)
    return idx


def _fixed_fpr_recall(y_true: np.ndarray, y_prob: np.ndarray, val_true: np.ndarray, val_prob: np.ndarray, target_fpr: float = 0.01) -> dict:
    """Set threshold cleanly on SOURCE validation benign flows at target_fpr (0% target leakage)."""
    neg_scores = val_prob[val_true == 0]
    th = float(np.quantile(neg_scores, 1.0 - target_fpr)) if len(neg_scores) > 0 else 0.5
    preds = (y_prob >= th).astype(int)
    pos = max(1, int(np.sum(y_true == 1)))
    neg = max(1, int(np.sum(y_true == 0)))
    tp = int(np.sum((preds == 1) & (y_true == 1)))
    fp = int(np.sum((preds == 1) & (y_true == 0)))
    return {
        "th": round(th, 4),
        "recall_at_src_1pct_fpr": round(tp / pos, 4),
        "realized_tgt_fpr": round(fp / neg, 4),
        "alerts_per_10k": round(10000.0 * float(np.mean(preds)), 1),
    }


def main() -> None:
    t0 = time.time()
    out = {"prevalences": PREVALENCES, "n_mc_draws": N_MC_DRAWS, "results": {}, "all_positive_reference": {}}

    for cohort in COHORTS:
        pdir = PRED_DIR / cohort / "5_core"
        if not pdir.exists():
            continue
        val_df = pd.read_parquet(pdir / "_val_truth.parquet")
        y_va = val_df["y_true"].to_numpy(dtype=int)

        # Load test truth from first seed file
        first_p = pd.read_parquet(pdir / f"random_forest_seed{SEEDS[0]}.parquet")
        y_te = first_p["y_true"].to_numpy(dtype=int)

        # Generate 20 deterministic stratified indices per prevalence
        draws_by_prev = {}
        out["all_positive_reference"][cohort] = {}
        for prev in PREVALENCES:
            rng = np.random.default_rng(42 + int(round(prev * 10000)))
            draws_by_prev[prev] = [_sample_at_prevalence(y_te, prev, rng) for _ in range(N_MC_DRAWS)]
            ref = all_positive_reference(y_te[draws_by_prev[prev][0]])
            out["all_positive_reference"][cohort][f"prev_{prev}"] = ref

        out["results"][cohort] = {}
        for prev in PREVALENCES:
            pkey = f"prev_{prev}"
            idxs = draws_by_prev[prev]
            n_samp = len(idxs[0])
            n_att = int(np.sum(y_te[idxs[0]] == 1))
            out["results"][cohort][pkey] = {"test_n": n_samp, "attacks": n_att, "models": {}}

            for model_name in MODELS:
                seed_list = [SEEDS[0]] if model_name in DETERMINISTIC_MODELS else SEEDS
                # Average metrics across (seed x MC draw) AND record fixed-FPR diagnostic on first MC draw/all draws
                f1s, mccs, fprs, a10ks, p1ks, briers, eces, fpr1_rec, fpr1_real = [], [], [], [], [], [], [], [], []
                val_p = pd.read_parquet(pdir / f"{model_name}_val_seed{SEEDS[0]}.parquet")["y_prob"].to_numpy()
                for s in seed_list:
                    dfp = pd.read_parquet(pdir / f"{model_name}_seed{s}.parquet")
                    yp = dfp["y_prob"].to_numpy()
                    yh = dfp["y_pred"].to_numpy()
                    for idx in idxs:
                        m = compute_classification_metrics(y_te[idx], yh[idx], yp[idx])
                        f1s.append(m["f1"])
                        mccs.append(m["mcc"])
                        fprs.append(m["fpr"])
                        a10ks.append(m["alerts_per_10k"])
                        p1ks.append(m["precision_at_1000"])
                        briers.append(m["brier"])
                        eces.append(m["ece"])
                        ff = _fixed_fpr_recall(y_te[idx], yp[idx], y_va, val_p, target_fpr=0.01)
                        fpr1_rec.append(ff["recall_at_src_1pct_fpr"])
                        fpr1_real.append(ff["realized_tgt_fpr"])

                def _ci_stat(arr):
                    return {
                        "mean": round(float(np.mean(arr)), 4),
                        "std": round(float(np.std(arr)), 4),
                        "ci95": [round(float(np.percentile(arr, 2.5)), 4), round(float(np.percentile(arr, 97.5)), 4)],
                    }

                out["results"][cohort][pkey]["models"][model_name] = {
                    "f1": _ci_stat(f1s),
                    "mcc": _ci_stat(mccs),
                    "fpr": _ci_stat(fprs),
                    "alerts_per_10k": _ci_stat(a10ks),
                    "precision_at_1000": _ci_stat(p1ks),
                    "brier": _ci_stat(briers),
                    "ece": _ci_stat(eces),
                    "fixed_src_1pct_fpr_recall": _ci_stat(fpr1_rec),
                    "fixed_src_1pct_fpr_realized_fpr": _ci_stat(fpr1_real),
                }
        print(f"Completed 20-draw operational audit: {cohort}")

    out_path = RESULTS_DIR / "metrics" / "operational_prevalence.json"
    with open(out_path, "w") as f:
        json.dump(out, f, indent=2)
    print(f"Saved E6 operational prevalence -> {out_path} ({time.time() - t0:.1f}s)")


if __name__ == "__main__":
    main()
