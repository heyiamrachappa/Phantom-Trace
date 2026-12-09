#!/usr/bin/env python3
"""Compute permutation (Delta ROC-AUC) and tree-gain feature importance (Table 21)."""

import json
import sys
import warnings
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.inspection import permutation_importance
from sklearn.neural_network import MLPClassifier
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.features import FEATURES_11
from src.loaders import load_split

SHAP_DIR = ROOT / "results" / "shap"
STRATEGIES = ["unsw_to_cic", "cic_to_unsw", "time_wise"]


def main() -> None:
    SHAP_DIR.mkdir(parents=True, exist_ok=True)
    summary_data = {}

    for strat in STRATEGIES:
        print(f"\n=== Feature Importance: {strat} ===")
        train_df = load_split(strat, "train")
        test_df = load_split(strat, "test")

        X_train = train_df[FEATURES_11]
        y_train = train_df["label"].values

        sample_size = min(2000, len(test_df))
        test_sample = test_df.sample(n=sample_size, random_state=42)
        X_test = test_sample[FEATURES_11]
        y_test = test_sample["label"].values

        scaler = StandardScaler()
        X_tr_sc = scaler.fit_transform(X_train)
        X_te_sc = scaler.transform(X_test)

        rf = RandomForestClassifier(n_estimators=100, random_state=42, class_weight="balanced", n_jobs=-1)
        rf.fit(X_train, y_train)
        rf_perm = permutation_importance(rf, X_test, y_test, scoring="roc_auc", n_repeats=5, random_state=42, n_jobs=-1)

        xgb = XGBClassifier(max_depth=5, learning_rate=0.1, objective="binary:logistic", eval_metric="logloss", random_state=42, n_jobs=-1)
        xgb.fit(X_train, y_train)
        xgb_perm = permutation_importance(xgb, X_test, y_test, scoring="roc_auc", n_repeats=5, random_state=42, n_jobs=-1)

        mlp = MLPClassifier(hidden_layer_sizes=(100,), max_iter=200, random_state=42)
        mlp.fit(X_tr_sc, y_train)
        mlp_perm = permutation_importance(mlp, X_te_sc, y_test, scoring="roc_auc", n_repeats=5, random_state=42, n_jobs=-1)

        models_res = {
            "random_forest": {"tree_imp": rf.feature_importances_, "perm": rf_perm},
            "xgboost": {"tree_imp": xgb.feature_importances_, "perm": xgb_perm},
            "mlp": {"tree_imp": None, "perm": mlp_perm},
        }

        strat_summary = {}
        for m_name, res in models_res.items():
            perm_mean = res["perm"].importances_mean
            perm_std = res["perm"].importances_std
            tree_imp = res["tree_imp"]
            indices = np.argsort(perm_mean)[::-1]
            ranking = []
            for idx in indices:
                item = {
                    "feature": FEATURES_11[idx],
                    "permutation_importance_mean": round(float(perm_mean[idx]), 6),
                    "permutation_importance_std": round(float(perm_std[idx]), 6),
                }
                if tree_imp is not None:
                    item["tree_importance"] = round(float(tree_imp[idx]), 6)
                ranking.append(item)
            strat_summary[m_name] = ranking

            with open(SHAP_DIR / f"{strat}_{m_name}_importance.json", "w") as f:
                json.dump({"strategy": strat, "model": m_name, "ranking": ranking}, f, indent=2)

            top_str = ", ".join(f"{r['feature']}={r['permutation_importance_mean']:+.4f}" for r in ranking[:3])
            print(f"  {m_name:<14}: {top_str}")

        summary_data[strat] = strat_summary

    with open(SHAP_DIR / "feature_importance_summary.json", "w") as f:
        json.dump(summary_data, f, indent=2)

    fig, axes = plt.subplots(1, 3, figsize=(16, 5), sharey=True)
    for i, strat in enumerate(STRATEGIES):
        ax = axes[i]
        rank = summary_data[strat]["xgboost"]
        feats = [r["feature"] for r in rank][::-1]
        vals = [r["permutation_importance_mean"] for r in rank][::-1]
        ax.barh(np.arange(len(feats)), vals, color="#1f77b4", alpha=0.85)
        if i == 0:
            ax.set_yticks(np.arange(len(feats)))
            ax.set_yticklabels(feats)
        ax.set_xlabel("Permutation Importance (Delta ROC-AUC)")
        ax.set_title(strat)
        ax.grid(axis="x", linestyle="--", alpha=0.4)
    plt.suptitle("XGBoost Permutation Importance Across Evaluation Strategies", fontweight="bold")
    plt.tight_layout()
    plt.savefig(SHAP_DIR / "overall_feature_importance_comparison.png", dpi=150)
    plt.close()


if __name__ == "__main__":
    main()
