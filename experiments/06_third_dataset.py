#!/usr/bin/env python3
"""Evaluate UNSW- and CIC-trained models on NF-ToN-IoT-v2 third dataset (Table 18)."""

import json
import sys
import time
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.features import FEATURES_11
from src.loaders import load_mapped_ton_iot, load_split
from src.metrics import all_positive_reference, compute_classification_metrics
from src.models import FIXED_MODEL_CONFIGS, MODELS, SEEDS, fit_tuned_model, predict_scores, scale_split_features

METRICS_DIR = ROOT / "results" / "metrics"


def main() -> None:
    METRICS_DIR.mkdir(parents=True, exist_ok=True)
    t0 = time.time()

    ton_df = load_mapped_ton_iot()
    y_ton = ton_df["label"].values
    ref = all_positive_reference(y_ton)
    print(f"Loaded NF-ToN-IoT-v2: N={len(ton_df):,}, prev={ref['prevalence']:.4f}, all-pos F1={ref['f1']:.4f}")

    sources = [
        ("unsw_to_ton", load_split("unsw_to_cic", "train"), load_split("unsw_to_cic", "val")),
        ("cic_to_ton", load_split("cic_to_unsw", "train"), load_split("cic_to_unsw", "val")),
    ]

    detailed = []
    summary = {"all_positive_reference": ref, "results": {}}

    for dir_name, tr_df, va_df in sources:
        print(f"\n--- Direction: {dir_name} ---")
        summary["results"][dir_name] = {}
        y_tr = tr_df["label"].values
        y_va = va_df["label"].values

        for m in MODELS:
            tm = time.time()
            needs_scaling = FIXED_MODEL_CONFIGS[m]["needs_scaling"]
            if needs_scaling:
                X_tr, X_va, X_te, _ = scale_split_features(tr_df, va_df, ton_df, FEATURES_11)
            else:
                X_tr, X_va, X_te = tr_df[FEATURES_11], va_df[FEATURES_11], ton_df[FEATURES_11]

            seed_runs = []
            for seed in SEEDS:
                # evaluate_third_dataset.py used contamination='auto' for Isolation Forest
                contam = "auto" if m == "isolation_forest" else None
                clf, _, _, _ = fit_tuned_model(
                    m, X_tr, y_tr, X_va, y_va, seed, use_grid_search=False,
                    if_threshold_mode="val_best", if_contamination=contam,
                )
                preds, probs, raw = predict_scores(clf, m, X_te)
                mets = compute_classification_metrics(y_ton, preds, probs, raw)
                seed_runs.append(mets)
                detailed.append({"direction": dir_name, "model": m, "seed": seed, **{k: v for k, v in mets.items() if k != "confusion_matrix"}})

            summary["results"][dir_name][m] = {}
            for k in ["f1", "mcc", "balanced_accuracy", "roc_auc", "pr_auc", "ppr"]:
                vals = [r[k] for r in seed_runs if r[k] is not None]
                summary["results"][dir_name][m][k] = {
                    "mean": round(float(np.mean(vals)), 4),
                    "std": round(float(np.std(vals, ddof=1)), 4) if len(vals) > 1 else 0.0,
                }
            res_m = summary["results"][dir_name][m]
            print(f"  {m:<16}: F1={res_m['f1']['mean']:.4f}±{res_m['f1']['std']:.4f}, MCC={res_m['mcc']['mean']:.4f}, BA={res_m['balanced_accuracy']['mean']:.4f}, ROC={res_m['roc_auc']['mean']:.4f}, PPR={res_m['ppr']['mean']:.4f} ({time.time() - tm:.1f}s)")

    pd.DataFrame(detailed).to_csv(METRICS_DIR / "third_dataset_ton_iot.csv", index=False)
    with open(METRICS_DIR / "third_dataset_ton_iot.json", "w") as f:
        json.dump(summary, f, indent=2)
    print(f"\nSaved NF-ToN-IoT-v2 results in {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
