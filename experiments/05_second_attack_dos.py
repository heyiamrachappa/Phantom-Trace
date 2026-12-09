#!/usr/bin/env python3
"""Second Attack Family Evaluation: Cross-Dataset DoS/DDoS across UNSW-NB15, CIC-IDS-2017, and NF-ToN-IoT-v2."""

import json
import sys
import time
from pathlib import Path
import numpy as np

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

OUT_PATH = ROOT / "results" / "metrics" / "dos_cross_dataset.json"


def _eval_dos(name: str, tr, va, te, feats: list[str]) -> dict:
    y_tr, y_va, y_te = tr["label"].values, va["label"].values, te["label"].values
    out = {}
    for m in MODELS:
        if needs_scaling(m):
            X_tr, X_va, X_te, _ = scale_features(tr[feats], va[feats], te[feats])
        else:
            X_tr, X_va, X_te = tr[feats].values, va[feats].values, te[feats].values

        if m in DETERMINISTIC_MODELS:
            clf, _ = fit_unified_model(m, X_tr, y_tr, X_va, y_va, SEEDS[0])
            preds, probs, raw = predict_unified(clf, m, X_te)
            seed_runs = [compute_classification_metrics(y_te, preds, probs, raw)] * len(SEEDS)
        else:
            seed_runs = []
            for s in SEEDS:
                clf, _ = fit_unified_model(m, X_tr, y_tr, X_va, y_va, s)
                preds, probs, raw = predict_unified(clf, m, X_te)
                seed_runs.append(compute_classification_metrics(y_te, preds, probs, raw))

        out[m] = {
            k: {
                "mean": round(float(np.mean([r[k] for r in seed_runs if r[k] is not None])), 4),
                "std": round(float(np.std([r[k] for r in seed_runs if r[k] is not None], ddof=1)), 4),
            }
            for k in ["f1", "mcc", "balanced_accuracy", "roc_auc", "pr_auc", "fpr", "ppr"]
        }
        print(f"  [{name:<18}] {m:<16}: F1={out[m]['f1']['mean']:.4f}, MCC={out[m]['mcc']['mean']:.4f}, BA={out[m]['balanced_accuracy']['mean']:.4f}, ROC={out[m]['roc_auc']['mean']:.4f}")
    return out


def main() -> None:
    t0 = time.time()
    ton_dos = load_mapped("ton_iot_dos_si")

    u2c_tr, u2c_va, u2c_te = load_split("dos_unsw_to_cic", "train"), load_split("dos_unsw_to_cic", "val"), load_split("dos_unsw_to_cic", "test")
    c2u_tr, c2u_va, c2u_te = load_split("dos_cic_to_unsw", "train"), load_split("dos_cic_to_unsw", "val"), load_split("dos_cic_to_unsw", "test")

    pairs = [
        ("dos_unsw_to_cic", u2c_tr, u2c_va, u2c_te),
        ("dos_cic_to_unsw", c2u_tr, c2u_va, c2u_te),
        ("dos_unsw_to_ton", u2c_tr, u2c_va, ton_dos),
        ("dos_cic_to_ton", c2u_tr, c2u_va, ton_dos),
    ]

    summary = {"all_positive_reference": {}, "results": {}}
    for pname, tr, va, te in pairs:
        summary["all_positive_reference"][pname] = all_positive_reference(te["label"].values)
        summary["results"][pname] = {}
        for sc_name, feats in [("5_core", FEATURES_5_CORE), ("11_si", FEATURES_11)]:
            print(f"\n=== {pname} | {sc_name} (prev={te['label'].mean():.4f}) ===")
            summary["results"][pname][sc_name] = _eval_dos(f"{pname}/{sc_name}", tr, va, te, feats)

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_PATH, "w") as f:
        json.dump(summary, f, indent=2)
    print(f"\nSaved DoS cross-dataset benchmark -> {OUT_PATH} ({time.time() - t0:.1f}s)")


if __name__ == "__main__":
    main()
