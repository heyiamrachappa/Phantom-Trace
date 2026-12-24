#!/usr/bin/env python3
"""E4: Strictly Inductive 8-Method Domain Adaptation & Calibration Benchmark.

Evaluates: none, standard, robust, quantile, coral, dann, sinkhorn_ot, and psri_gated.
Splits target strictly 50/50 into unlabeled target_adapt (for fitting adaptors/scalers)
and held-out target_eval (never touched during unsupervised alignment). Also audits source-matched
quantile post-CORAL score thresholding and source-only vs oracle diagnostic bounds.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import train_test_split

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.adaptation import run_inductive_adaptor
from src.features import FEATURES_5_CORE
from src.loaders import load_split
from src.metrics import (
    all_positive_reference,
    bayesian_prevalence_adjust,
    compute_classification_metrics,
    eval_at_threshold,
    exact_threshold_search,
)
from src.models import DETERMINISTIC_MODELS, SEEDS, fit_unified_model, needs_scaling, predict_unified, scale_features
from src.psri import compute_psri_data_profile, compute_psri_model_score_shift, recommend_psri_action

RESULTS_DIR = ROOT / "results"
ADAPT_COHORTS = [
    "time_wise", "cic_to_unsw", "unsw_to_cic", "cic17_to_cic18",
    "unsw_to_ton", "cic_to_ton", "dos_cic_to_unsw",
    "cic17_to_hikari21", "unsw_to_hikari21", "hikari_21_to_22_longitudinal",
]
ADAPT_METHODS = ["none", "standard", "robust", "quantile", "coral", "dann", "sinkhorn_ot"]
ADAPT_MODELS = ["random_forest", "xgboost", "lightgbm", "catboost", "svm", "mlp"]
# Representative seeds for heavy OT/DANN grid across 7 cohorts x 7 adaptors while keeping statistical variance
ADAPT_SEEDS = [42, 7, 13, 99, 2024]


def _split_target_inductive(df_te: pd.DataFrame, seed: int = 42) -> tuple[np.ndarray, np.ndarray]:
    idx = np.arange(len(df_te))
    y = df_te["label"].to_numpy(dtype=int)
    a_idx, e_idx = train_test_split(idx, test_size=0.5, stratify=y, random_state=seed)
    return a_idx, e_idx


def _agg_dicts(per_seed: list[dict], keys: list[str]) -> dict:
    res = {}
    for k in keys:
        vals = [d[k] for d in per_seed if d.get(k) is not None]
        res[k] = {
            "mean": round(float(np.mean(vals)), 4) if vals else None,
            "std": round(float(np.std(vals)), 4) if vals else None,
        }
    return res


def main() -> None:
    t0 = time.time()
    out = {"seeds": ADAPT_SEEDS, "all_positive_reference": {}, "inductive_adaptation": {}, "calibration_bounds": {}}
    mkeys = ["f1", "mcc", "balanced_accuracy", "roc_auc", "pr_auc", "fpr", "alerts_per_10k", "ece", "brier"]

    for cohort in ADAPT_COHORTS:
        print(f"\n=== E4 Adaptation Cohort: {cohort} ===")
        df_tr = load_split(cohort, "train")
        df_va = load_split(cohort, "val")
        df_te = load_split(cohort, "test")

        a_idx, e_idx = _split_target_inductive(df_te, seed=42)
        df_t_adapt = df_te.iloc[a_idx].reset_index(drop=True)
        df_t_eval = df_te.iloc[e_idx].reset_index(drop=True)

        X_tr = df_tr[FEATURES_5_CORE].to_numpy(dtype=np.float64)
        y_tr = df_tr["label"].to_numpy(dtype=int)
        X_va = df_va[FEATURES_5_CORE].to_numpy(dtype=np.float64)
        y_va = df_va["label"].to_numpy(dtype=int)
        X_t_adapt = df_t_adapt[FEATURES_5_CORE].to_numpy(dtype=np.float64)
        X_t_eval = df_t_eval[FEATURES_5_CORE].to_numpy(dtype=np.float64)
        y_t_eval = df_t_eval["label"].to_numpy(dtype=int)

        out["all_positive_reference"][cohort] = all_positive_reference(y_t_eval)
        psri_data = compute_psri_data_profile(df_tr, df_t_adapt, FEATURES_5_CORE)

        cohort_adapt = {"psri_data_summary": psri_data, "methods": {}}
        for method in ADAPT_METHODS:
            cohort_adapt["methods"][method] = {}
            models_for_m = ["mlp"] if method == "dann" else ADAPT_MODELS
            for mname in models_for_m:
                slist = [ADAPT_SEEDS[0]] if mname in DETERMINISTIC_MODELS else ADAPT_SEEDS
                per_seed, post_q_seed = [], []
                for s in slist:
                    yp_eval, ypr_eval, raw_eval, ypr_val, yp_val, ypr_adapt = run_inductive_adaptor(
                        method, mname, X_tr, y_tr, X_va, y_va, X_t_adapt, X_t_eval, seed=s
                    )
                    mets = compute_classification_metrics(y_t_eval, yp_eval, ypr_eval, raw_score=raw_eval)
                    per_seed.append(mets)

                    # Test strictly inductive post-CORAL score quantile calibration fitted ONLY on target_adapt probs!
                    if method == "coral":
                        q_val_cut = float(np.mean(ypr_val >= 0.5))
                        if 0.0 < q_val_cut < 1.0:
                            q_th = float(np.quantile(ypr_adapt, 1.0 - q_val_cut))
                            post_q_seed.append(eval_at_threshold(y_t_eval, ypr_eval, q_th))
                        else:
                            post_q_seed.append(eval_at_threshold(y_t_eval, ypr_eval, 0.5))

                cohort_adapt["methods"][method][mname] = _agg_dicts(per_seed, mkeys)
                if method == "coral" and post_q_seed:
                    cohort_adapt["methods"][method][mname]["post_coral_quantile_matched"] = _agg_dicts(
                        post_q_seed, ["f1", "mcc", "ba", "fpr", "alerts_per_10k", "ece", "brier"]
                    )

        # PSRI-Gated v2 (3-way Deploy / CORAL+Q / Abstain) vs Scalar MMD-Gated baseline!
        cohort_adapt["methods"]["psri_gated"] = {}
        cohort_adapt["methods"]["mmd_gated"] = {}
        for mname in ADAPT_MODELS:
            _, _, _, ypr_val_none, yp_val_none, ypr_adapt_none = run_inductive_adaptor(
                "none", mname, X_tr, y_tr, X_va, y_va, X_t_adapt, X_t_eval[:10], seed=42
            )
            psri_sc = compute_psri_model_score_shift(ypr_val_none, yp_val_none, ypr_adapt_none, (ypr_adapt_none >= 0.5).astype(int))
            action = recommend_psri_action(psri_data, psri_sc)

            if action == "abstain":
                chosen_stats = {
                    "f1": {"mean": 0.0, "std": 0.0},
                    "mcc": {"mean": 0.0, "std": 0.0},
                    "balanced_accuracy": {"mean": 0.5, "std": 0.0},
                    "roc_auc": cohort_adapt["methods"]["none"][mname]["roc_auc"],
                    "pr_auc": cohort_adapt["methods"]["none"][mname]["pr_auc"],
                    "fpr": {"mean": 0.0, "std": 0.0},
                    "alerts_per_10k": {"mean": 0.0, "std": 0.0},
                    "ece": {"mean": 0.0, "std": 0.0},
                    "brier": {"mean": 0.0, "std": 0.0},
                    "abstained": True,
                    "gated_action": action,
                    "selected_method": "abstain",
                }
            elif action in ("adapt_coral_q", "mask_to_common_support"):
                c_raw = cohort_adapt["methods"]["coral"][mname]
                qd = c_raw["post_coral_quantile_matched"]
                chosen_stats = {
                    "f1": qd["f1"],
                    "mcc": qd["mcc"],
                    "balanced_accuracy": qd["ba"],
                    "roc_auc": c_raw["roc_auc"],
                    "pr_auc": c_raw["pr_auc"],
                    "fpr": qd["fpr"],
                    "alerts_per_10k": qd["alerts_per_10k"],
                    "ece": qd["ece"],
                    "brier": qd["brier"],
                    "abstained": False,
                    "gated_action": action,
                    "selected_method": "coral+Q",
                }
            else:
                chosen_stats = dict(cohort_adapt["methods"]["none"][mname])
                chosen_stats["abstained"] = False
                chosen_stats["gated_action"] = action
                chosen_stats["selected_method"] = "none"
            cohort_adapt["methods"]["psri_gated"][mname] = chosen_stats

            # Scalar MMD baseline: lacks schema/support truncation gate -> adapt if MMD >= 0.35 else none
            mmd_adapt = psri_data["baseline_mmd"] >= 0.35
            if mmd_adapt:
                c_raw = cohort_adapt["methods"]["coral"][mname]
                qd = c_raw["post_coral_quantile_matched"]
                m_stats = {
                    "f1": qd["f1"], "mcc": qd["mcc"], "balanced_accuracy": qd["ba"],
                    "roc_auc": c_raw["roc_auc"], "pr_auc": c_raw["pr_auc"],
                    "fpr": qd["fpr"], "alerts_per_10k": qd["alerts_per_10k"],
                    "ece": qd["ece"], "brier": qd["brier"],
                    "abstained": False, "selected_method": "coral+Q (MMD>=0.35)",
                }
            else:
                m_stats = dict(cohort_adapt["methods"]["none"][mname])
                m_stats["abstained"] = False
                m_stats["selected_method"] = "none (MMD<0.35)"
            cohort_adapt["methods"]["mmd_gated"][mname] = m_stats

        out["inductive_adaptation"][cohort] = cohort_adapt
        print(f"  Completed adaptors for {cohort} (PSRI={psri_data['r_data_nor']:.3f}, MMD={psri_data['baseline_mmd']:.3f})")

        # Source calibration & oracle upper bounds cleanly separated for core transfers + HIKARI
        if cohort in ("cic_to_unsw", "unsw_to_cic", "cic17_to_cic18", "hikari_21_to_22_longitudinal", "cic17_to_hikari21"):
            cal_c = {}
            pi_s = float(np.mean(y_tr))
            pi_t = float(np.mean(y_t_eval))
            for mname in ADAPT_MODELS:
                slist = [ADAPT_SEEDS[0]] if mname in DETERMINISTIC_MODELS else ADAPT_SEEDS
                Xtr_u, Xva_u, Xte_u = scale_features(X_tr, X_va, X_t_eval)[:3] if needs_scaling(mname) else (X_tr, X_va, X_t_eval)
                uncal_l, platt_l, iso_l, prev_l, or_mcc_l = [], [], [], [], []
                for s in slist:
                    clf, _ = fit_unified_model(mname, Xtr_u, y_tr, Xva_u, y_va, seed=s)
                    _, pv, _ = predict_unified(clf, mname, Xva_u)
                    pt_pred, pt, _ = predict_unified(clf, mname, Xte_u)
                    uncal_l.append(eval_at_threshold(y_t_eval, pt, 0.5))

                    lr_cal = LogisticRegression(solver="lbfgs", C=1.0).fit(pv.reshape(-1, 1), y_va)
                    pt_platt = lr_cal.predict_proba(pt.reshape(-1, 1))[:, 1]
                    platt_l.append(eval_at_threshold(y_t_eval, pt_platt, 0.5))

                    iso = IsotonicRegression(out_of_bounds="clip").fit(pv, y_va)
                    pt_iso = iso.predict(pt)
                    iso_l.append(eval_at_threshold(y_t_eval, pt_iso, 0.5))

                    pt_prev = bayesian_prevalence_adjust(pt, pi_s, pi_t)
                    prev_l.append(eval_at_threshold(y_t_eval, pt_prev, 0.5))
                    or_mcc_l.append(exact_threshold_search(y_t_eval, pt)["best_mcc"])

                ck = ["f1", "mcc", "fpr", "ece", "brier"]
                cal_c[mname] = {
                    "uncalibrated": _agg_dicts(uncal_l, ck),
                    "platt_source": _agg_dicts(platt_l, ck),
                    "isotonic_source": _agg_dicts(iso_l, ck),
                    "prevalence_adjusted_oracle": _agg_dicts(prev_l, ck),
                    "target_optimal_oracle": _agg_dicts(or_mcc_l, ["f1", "mcc", "fpr", "ppr", "th"]),
                }
            out["calibration_bounds"][cohort] = cal_c

    # Portfolio Policy Summary across ALL 10 cohorts (comparing Always-None, Always-CORAL+Q, MMD-Gated, PSRI-Gated v2)
    policy_summary = {}
    for pol in ["none", "coral", "coral+Q", "sinkhorn_ot", "mmd_gated", "psri_gated"]:
        all_mccs, acc_mccs, acc_fprs, acc_a10k, cat_fails = [], [], [], [], 0
        n_abstain, n_total_mc = 0, 0
        for cohort, cdata in out["inductive_adaptation"].items():
            for mname in ADAPT_MODELS:
                n_total_mc += 1
                if pol == "coral+Q":
                    qd = cdata["methods"]["coral"][mname]["post_coral_quantile_matched"]
                    mcc_v, fpr_v, a10_v, abst = qd["mcc"]["mean"], qd["fpr"]["mean"], qd["alerts_per_10k"]["mean"], False
                else:
                    d = cdata["methods"][pol][mname]
                    mcc_v, fpr_v, a10_v = d["mcc"]["mean"], d["fpr"]["mean"], d["alerts_per_10k"]["mean"]
                    abst = bool(d.get("abstained", False))
                if abst:
                    n_abstain += 1
                    all_mccs.append(0.0)
                else:
                    all_mccs.append(mcc_v)
                    acc_mccs.append(mcc_v)
                    acc_fprs.append(fpr_v)
                    acc_a10k.append(a10_v)
                    if mcc_v < -0.10 or fpr_v > 0.35:
                        cat_fails += 1
        policy_summary[pol] = {
            "n_model_cohorts": n_total_mc,
            "coverage_pct": round(100.0 * (n_total_mc - n_abstain) / max(1, n_total_mc), 2),
            "n_abstained": n_abstain,
            "accepted_mean_mcc": round(float(np.mean(acc_mccs)), 4) if acc_mccs else 0.0,
            "accepted_mean_fpr": round(float(np.mean(acc_fprs)), 4) if acc_fprs else 0.0,
            "accepted_mean_alerts_10k": round(float(np.mean(acc_a10k)), 1) if acc_a10k else 0.0,
            "overall_risk_adjusted_mcc": round(float(np.mean(all_mccs)), 4),
            "catastrophic_failure_events": cat_fails,
        }
    out["policy_portfolio_summary"] = policy_summary

    out_path = RESULTS_DIR / "calibration" / "v4_calibration_adaptation.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w") as f:
        json.dump(out, f, indent=2)
    print(f"\nSaved E4 adaptation & calibration benchmark -> {out_path} ({(time.time() - t0)/60:.1f} min)")


if __name__ == "__main__":
    main()
