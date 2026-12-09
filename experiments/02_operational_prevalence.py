#!/usr/bin/env python3
"""Evaluate models at realistic low operational attack prevalences (1%, 5%, 10%)."""

import json
import sys
import time
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.features import FEATURES_5_CORE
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

METRICS_PATH = ROOT / "results" / "metrics" / "operational_prevalence.json"
PREVALENCES = [0.01, 0.05, 0.10]
EVAL_STRATS = ["unsw_to_cic", "time_wise", "host_wise"]


def _sample_at_prevalence(te_df: pd.DataFrame, prev: float, seed: int = 42) -> pd.DataFrame:
    ben = te_df[te_df["label"] == 0]
    att = te_df[te_df["label"] == 1]
    n_ben = len(ben)
    n_att_needed = max(1, int(round(n_ben * prev / (1.0 - prev))))
    if n_att_needed <= len(att):
        att_sub = att.sample(n=n_att_needed, random_state=seed)
        ben_sub = ben
    else:
        att_sub = att
        n_ben_needed = int(round(len(att) * (1.0 - prev) / prev))
        ben_sub = ben.sample(n=n_ben_needed, random_state=seed)
    return pd.concat([ben_sub, att_sub]).sample(frac=1.0, random_state=seed).reset_index(drop=True)


def main() -> None:
    t0 = time.time()
    out = {"all_positive_reference": {}, "results": {}}

    for strat in EVAL_STRATS:
        tr = load_split(strat, "train")
        va = load_split(strat, "val")
        te_full = load_split(strat, "test")

        # Train once per model & seed on source split, then evaluate across 1%, 5%, 10% target prevalence
        out["results"][strat] = {}
        out["all_positive_reference"][strat] = {}
        fitted = {}
        scalers = {}

        for m in MODELS:
            if needs_scaling(m):
                X_tr, X_va, _, sc = scale_features(tr[FEATURES_5_CORE], va[FEATURES_5_CORE], va[FEATURES_5_CORE])
                scalers[m] = sc
            else:
                X_tr = tr[FEATURES_5_CORE].values
                X_va = va[FEATURES_5_CORE].values
                scalers[m] = None

            y_tr, y_va = tr["label"].values, va["label"].values
            if m in DETERMINISTIC_MODELS:
                clf, _ = fit_unified_model(m, X_tr, y_tr, X_va, y_va, SEEDS[0])
                fitted[m] = [clf] * len(SEEDS)
            else:
                fitted[m] = [fit_unified_model(m, X_tr, y_tr, X_va, y_va, s)[0] for s in SEEDS]

        for prev in PREVALENCES:
            p_key = f"prev_{int(round(prev * 100))}pct"
            te_sub = _sample_at_prevalence(te_full, prev)
            y_te = te_sub["label"].values
            out["all_positive_reference"][strat][p_key] = all_positive_reference(y_te)
            out["results"][strat][p_key] = {"test_n": int(len(te_sub)), "attacks": int(y_te.sum()), "models": {}}

            print(f"\n--- {strat} | {p_key} (N={len(te_sub):,}, attacks={int(y_te.sum()):,}, prev={y_te.mean():.4f}) ---")
            for m in MODELS:
                X_te = scalers[m].transform(te_sub[FEATURES_5_CORE].values) if scalers[m] is not None else te_sub[FEATURES_5_CORE].values
                seed_runs = []
                if m in DETERMINISTIC_MODELS:
                    preds, probs, raw = predict_unified(fitted[m][0], m, X_te)
                    mets = compute_classification_metrics(y_te, preds, probs, raw)
                    seed_runs = [mets] * len(SEEDS)
                else:
                    for clf in fitted[m]:
                        preds, probs, raw = predict_unified(clf, m, X_te)
                        seed_runs.append(compute_classification_metrics(y_te, preds, probs, raw))

                agg = {}
                for k in ["f1", "mcc", "balanced_accuracy", "fpr", "alerts_per_10k", "precision_at_1000", "precision_at_k_pos", "pr_auc", "ppr"]:
                    vals = [r[k] for r in seed_runs if r[k] is not None]
                    agg[k] = {"mean": round(float(np.mean(vals)), 4), "std": round(float(np.std(vals, ddof=1)), 4)}
                out["results"][strat][p_key]["models"][m] = agg
                print(f"  {m:<16}: F1={agg['f1']['mean']:.4f}, MCC={agg['mcc']['mean']:.4f}, FPR={agg['fpr']['mean']:.4f}, Alerts/10k={agg['alerts_per_10k']['mean']:.1f}, P@1k={agg['precision_at_1000']['mean']:.4f}")

    METRICS_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(METRICS_PATH, "w") as f:
        json.dump(out, f, indent=2)
    print(f"\nSaved operational prevalence results -> {METRICS_PATH} ({time.time() - t0:.1f}s)")


if __name__ == "__main__":
    main()
