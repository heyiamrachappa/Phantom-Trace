#!/usr/bin/env python3
"""Permutation Feature Importance (Delta ROC-AUC) & Tree Gain across Unit-Corrected Q1 Splits."""

import json
import sys
import warnings
from pathlib import Path
import numpy as np
from sklearn.inspection import permutation_importance

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.features import FEATURES_11, FEATURES_5_CORE
from src.loaders import load_split
from src.models import fit_unified_model, needs_scaling, scale_features

OUT_PATH = ROOT / "results" / "shap" / "q1_importance.json"
STRATEGIES = ["unsw_to_cic", "cic_to_unsw", "time_wise", "host_wise"]


def main() -> None:
    out = {}
    for strat in STRATEGIES:
        out[strat] = {}
        tr, va, te = load_split(strat, "train"), load_split(strat, "val"), load_split(strat, "test")
        te_sub = te.sample(n=min(4000, len(te)), random_state=42)
        y_tr, y_va, y_te = tr["label"].values, va["label"].values, te_sub["label"].values

        for sc_name, feats in [("5_core", FEATURES_5_CORE), ("11_si", FEATURES_11)]:
            out[strat][sc_name] = {}
            for m in ["xgboost", "lightgbm", "random_forest", "mlp"]:
                if needs_scaling(m):
                    X_tr, X_va, X_te, _ = scale_features(tr[feats], va[feats], te_sub[feats])
                else:
                    X_tr, X_va, X_te = tr[feats].values, va[feats].values, te_sub[feats].values

                clf, _ = fit_unified_model(m, X_tr, y_tr, X_va, y_va, seed=42)
                perm = permutation_importance(clf, X_te, y_te, scoring="roc_auc", n_repeats=5, random_state=42, n_jobs=-1)
                gains = getattr(clf, "feature_importances_", None)
                if gains is not None and np.sum(gains) > 0:
                    gains = gains / np.sum(gains)

                idx_order = np.argsort(perm.importances_mean)[::-1]
                out[strat][sc_name][m] = [
                    {
                        "feature": feats[i],
                        "perm_roc_mean": round(float(perm.importances_mean[i]), 5),
                        "perm_roc_std": round(float(perm.importances_std[i]), 5),
                        "tree_gain_norm": round(float(gains[i]), 4) if gains is not None else None,
                    }
                    for i in idx_order
                ]
            top_x = out[strat][sc_name]["xgboost"][0]
            top_m = out[strat][sc_name]["mlp"][0]
            print(f"  [{strat:<12} | {sc_name:<6}] XGB top: {top_x['feature']} ({top_x['perm_roc_mean']:+.4f}) | MLP top: {top_m['feature']} ({top_m['perm_roc_mean']:+.4f})")

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_PATH, "w") as f:
        json.dump(out, f, indent=2)
    print(f"\nSaved feature importance -> {OUT_PATH}")


if __name__ == "__main__":
    main()
