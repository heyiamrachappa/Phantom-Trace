#!/usr/bin/env python3
"""Run duplicate & leakage audits (Table 12), cap sensitivity (Tables 13-14), and controlled prevalence (Table 15)."""

import json
import sys
import time
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.utils import shuffle

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.features import FEATURES_11
from src.loaders import load_split
from src.metrics import all_positive_reference, compute_classification_metrics
from src.models import FIXED_MODEL_CONFIGS, MODELS, SEEDS, fit_tuned_model, predict_scores, scale_split_features
from src.splitters import audit_duplicates_and_leakage, limit_duplicates

METRICS_DIR = ROOT / "results" / "metrics"
STRATEGIES = ["time_wise", "unsw_to_cic", "cic_to_unsw", "pcap_wise", "host_wise"]
CAP_STRATEGIES = ["unsw_to_cic", "time_wise", "cic_to_unsw"]
CAP_LEVELS = [1, 2, 5, 10, None]


def _eval_subset(train_df: pd.DataFrame, val_df: pd.DataFrame, test_df: pd.DataFrame, model_name: str, use_grid: bool = False) -> dict:
    needs_scaling = FIXED_MODEL_CONFIGS[model_name]["needs_scaling"]
    y_tr = train_df["label"].values
    y_va = val_df["label"].values
    y_te = test_df["label"].values

    if needs_scaling:
        X_tr, X_va, X_te, _ = scale_split_features(train_df, val_df, test_df, FEATURES_11)
    else:
        X_tr, X_va, X_te = train_df[FEATURES_11], val_df[FEATURES_11], test_df[FEATURES_11]

    seed_runs = []
    for seed in SEEDS:
        clf, _, _, _ = fit_tuned_model(
            model_name, X_tr, y_tr, X_va, y_va, seed, use_grid_search=use_grid, if_threshold_mode="val_best"
        )
        preds, probs, raw = predict_scores(clf, model_name, X_te)
        seed_runs.append(compute_classification_metrics(y_te, preds, probs, raw))

    def _agg(k: str) -> dict:
        vals = [r[k] for r in seed_runs if r[k] is not None]
        return {"mean": round(float(np.mean(vals)), 4), "std": round(float(np.std(vals, ddof=1)), 4) if len(vals) > 1 else 0.0}

    return {
        "f1": _agg("f1"),
        "mcc": _agg("mcc"),
        "balanced_accuracy": _agg("balanced_accuracy"),
        "roc_auc": _agg("roc_auc"),
        "pr_auc": _agg("pr_auc"),
        "ppr": _agg("ppr"),
    }


def main() -> None:
    METRICS_DIR.mkdir(parents=True, exist_ok=True)
    t0 = time.time()

    # 1. Table 12: Exact-copy duplicate & train-test leakage audit + time_wise leak-free N=914 evaluation
    print("=== [1/3] Duplicate & Train-Test Leakage Audit (Table 12) ===")
    dup_audit = {}
    for strat in STRATEGIES:
        tr = load_split(strat, "train")
        va = load_split(strat, "val")
        te = load_split(strat, "test")
        info = audit_duplicates_and_leakage(tr, te, FEATURES_11)
        mask_overlap = info.pop("clean_mask")
        dup_audit[strat] = info
        print(f"  {strat:<12}: train_dup={info['train_dup_pct']:5.2f}%, test_dup={info['test_dup_pct']:5.2f}%, overlap={info['test_rows_in_train']:>4} ({info['leakage_pct']:5.2f}%)")

        if strat == "time_wise":
            clean_te = te.loc[~mask_overlap].reset_index(drop=True)
            clean_res = {}
            for m in MODELS:
                clean_res[m] = _eval_subset(tr, va, clean_te, m, use_grid=False)
            dup_audit["time_wise_leak_free_subset"] = {
                "test_n": int(len(clean_te)),
                "attacks": int((clean_te["label"] == 1).sum()),
                "benign": int((clean_te["label"] == 0).sum()),
                "prevalence": round(float(clean_te["label"].mean()), 4),
                "models": clean_res,
            }
            print(f"    -> time_wise leak-free subset (N={len(clean_te)}, attacks={int((clean_te['label']==1).sum())}): "
                  f"RF F1={clean_res['random_forest']['f1']['mean']:.4f}, XGB F1={clean_res['xgboost']['f1']['mean']:.4f}, MLP F1={clean_res['mlp']['f1']['mean']:.4f}")

    # 2. Tables 13-14: Duplicate-cap sensitivity on unsw_to_cic, time_wise, cic_to_unsw
    print("\n=== [2/3] Duplicate-Cap Sensitivity (Tables 13-14) ===")
    cap_summary = {}
    cap_rows = []
    for strat in CAP_STRATEGIES:
        cap_summary[strat] = {}
        tr = load_split(strat, "train")
        va = load_split(strat, "val")
        te_full = load_split(strat, "test")

        for cap in CAP_LEVELS:
            cap_key = f"cap_{cap}" if cap is not None else "uncapped"
            te_sub = limit_duplicates(te_full, FEATURES_11, cap)
            n_tot = int(len(te_sub))
            n_att = int((te_sub["label"] == 1).sum())
            ref = all_positive_reference(te_sub["label"].values)
            cap_summary[strat][cap_key] = {
                "test_n": n_tot,
                "attacks": n_att,
                "benign": n_tot - n_att,
                "prevalence": round(n_att / n_tot, 4),
                "all_positive_f1": round(ref["f1"], 4),
                "models": {},
            }
            print(f"  [{strat} | {cap_key:<8}] N={n_tot:>6}, attacks={n_att:>6}, prev={n_att/n_tot:.4f}")
            for m in MODELS:
                res = _eval_subset(tr, va, te_sub, m, use_grid=False)
                cap_summary[strat][cap_key]["models"][m] = res
                cap_rows.append({
                    "strategy": strat,
                    "cap_level": cap_key,
                    "test_n": n_tot,
                    "attacks": n_att,
                    "prevalence": round(n_att / n_tot, 4),
                    "model": m,
                    "f1_mean": res["f1"]["mean"],
                    "f1_std": res["f1"]["std"],
                    "mcc_mean": res["mcc"]["mean"],
                    "roc_auc_mean": res["roc_auc"]["mean"],
                })

    # 3. Table 15: Controlled-prevalence decoupling on unsw_to_cic
    print("\n=== [3/3] Controlled-Prevalence Decoupling (Table 15) ===")
    u2c_tr = load_split("unsw_to_cic", "train")
    u2c_va = load_split("unsw_to_cic", "val")
    u2c_te_full = load_split("unsw_to_cic", "test")
    u2c_te_unique = limit_duplicates(u2c_te_full, FEATURES_11, 1)

    # pi = 0.941 matched on unique: keep all 1,921 unique attacks + sample 120 unique benign -> N = 2,041
    uniq_att = u2c_te_unique[u2c_te_unique["label"] == 1]
    uniq_ben_sample = u2c_te_unique[u2c_te_unique["label"] == 0].sample(n=120, random_state=42)
    te_unique_0941 = shuffle(pd.concat([uniq_att, uniq_ben_sample]), random_state=42).reset_index(drop=True)

    # pi = 0.179 matched on full: keep all 10,000 benign + sample 2,184 attacks from full -> N = 12,184
    full_ben = u2c_te_full[u2c_te_full["label"] == 0]
    full_att_sample = u2c_te_full[u2c_te_full["label"] == 1].sample(n=2184, random_state=42)
    te_full_0179 = shuffle(pd.concat([full_att_sample, full_ben]), random_state=42).reset_index(drop=True)

    controlled = {
        "full_0941": {"test_n": len(u2c_te_full), "prevalence": round(float(u2c_te_full["label"].mean()), 4), "models": {}},
        "unique_controlled_0941": {"test_n": len(te_unique_0941), "prevalence": round(float(te_unique_0941["label"].mean()), 4), "models": {}},
        "unique_0179": {"test_n": len(u2c_te_unique), "prevalence": round(float(u2c_te_unique["label"].mean()), 4), "models": {}},
        "full_controlled_0179": {"test_n": len(te_full_0179), "prevalence": round(float(te_full_0179["label"].mean()), 4), "models": {}},
    }
    for m in MODELS:
        controlled["full_0941"]["models"][m] = cap_summary["unsw_to_cic"]["uncapped"]["models"][m]
        controlled["unique_0179"]["models"][m] = cap_summary["unsw_to_cic"]["cap_1"]["models"][m]
        controlled["unique_controlled_0941"]["models"][m] = _eval_subset(u2c_tr, u2c_va, te_unique_0941, m, use_grid=False)
        controlled["full_controlled_0179"]["models"][m] = _eval_subset(u2c_tr, u2c_va, te_full_0179, m, use_grid=False)
        print(f"  {m:<16}: unique@0.941 F1={controlled['unique_controlled_0941']['models'][m]['f1']['mean']:.4f} | full@0.179 F1={controlled['full_controlled_0179']['models'][m]['f1']['mean']:.4f}")

    with open(METRICS_DIR / "duplicate_audit.json", "w") as f:
        json.dump(dup_audit, f, indent=2)
    with open(METRICS_DIR / "duplicate_sensitivity.json", "w") as f:
        json.dump(cap_summary, f, indent=2)
    pd.DataFrame(cap_rows).to_csv(METRICS_DIR / "duplicate_sensitivity.csv", index=False)
    with open(METRICS_DIR / "controlled_prevalence.json", "w") as f:
        json.dump(controlled, f, indent=2)

    print(f"\nSaved duplicate audit, cap sensitivity, and controlled prevalence in {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
