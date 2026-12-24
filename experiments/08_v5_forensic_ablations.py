"""Category-A Forensic Ablation & Integrity Verification Suite for PhantomTrace V5.

Preserves all original V5 outputs while computing exact, non-leaky diagnostics:
  A1. CORAL vs Quantile-Matching (+Q) Decomposition & Prior-Free PSRI Gating Portfolio
      across all 10 adaptation cohorts x 6 models x 5 seeds (60 cells).
  A2. NF-ToN-IoT-v2 uint32 Duration Wraparound (2^32/1000 - d ms) Unwrap Diagnostic
      on within-ToN (host_wise_balanced) and cross-dataset ToN cohorts (all 9 models x 10 seeds).
  A3. Exact 6-fold LOTDO table, Prior-Free PSRI vs PSRI-Orig component correlations,
      and 28-cohort exact train-test duplicate-flow overlap rates.
"""
from __future__ import annotations

import json
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import yaml
from scipy.stats import spearmanr
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.model_selection import train_test_split

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.adaptation import run_inductive_adaptor
from src.features import FEATURES_5_CORE
from src.loaders import load_split
from src.metrics import compute_classification_metrics
from src.models import fit_unified_model, needs_scaling, predict_unified, scale_features
from src.psri import compute_psri_data_profile, compute_psri_model_score_shift, recommend_psri_action

ADAPT_COHORTS = [
    "time_wise",
    "cic_to_unsw",
    "unsw_to_cic",
    "cic17_to_cic18",
    "unsw_to_ton",
    "cic_to_ton",
    "dos_cic_to_unsw",
    "cic17_to_hikari21",
    "unsw_to_hikari21",
    "hikari_21_to_22_longitudinal",
]
ADAPT_MODELS = ["random_forest", "xgboost", "lightgbm", "catboost", "svm", "mlp"]
ADAPT_SEEDS = [42, 7, 13, 99, 2024]

TON_COHORTS_RECON = ["unsw_to_ton", "cic_to_ton", "lodo_to_ton", "host_wise_balanced"]
TON_COHORTS_DOS = ["dos_unsw_to_ton", "dos_cic_to_ton"]
TON_BOTH_SIDES = {"host_wise", "host_wise_balanced"}


def _split_target_inductive(df_te: pd.DataFrame, seed: int = 42) -> tuple[np.ndarray, np.ndarray]:
    idx = np.arange(len(df_te))
    y = df_te["label"].to_numpy(dtype=int)
    a_idx, e_idx = train_test_split(idx, test_size=0.5, stratify=y, random_state=seed)
    return a_idx, e_idx


def _agg(rows: list[dict], keys: list[str]) -> dict:
    out = {}
    for k in keys:
        vals = [float(r[k]) for r in rows]
        out[k] = {"mean": round(float(np.mean(vals)), 4), "std": round(float(np.std(vals)), 4)}
    return out


def _is_catastrophic(mcc: float, fpr: float) -> bool:
    return bool(mcc < -0.10 or fpr > 0.35)


def _portfolio_stats(cells: list[dict]) -> dict:
    n_total = len(cells)
    accepted = [c for c in cells if not c.get("abstained", False)]
    n_acc = len(accepted)
    n_abs = n_total - n_acc
    cov_pct = round(100.0 * n_acc / n_total, 1) if n_total else 0.0
    if n_acc == 0:
        return {
            "n_model_cohorts": n_total,
            "coverage_pct": 0.0,
            "n_abstained": n_total,
            "accepted_mean_mcc": 0.0,
            "accepted_mean_fpr": 0.0,
            "accepted_mean_alerts_10k": 0.0,
            "accepted_mean_ece": 0.0,
            "overall_risk_adjusted_mcc": 0.0,
            "catastrophic_failure_events": 0,
            "catastrophic_failure_pct_accepted": 0.0,
        }
    mccs = [float(c["mcc"]["mean"]) for c in accepted]
    fprs = [float(c["fpr"]["mean"]) for c in accepted]
    alerts = [float(c["alerts_per_10k"]["mean"]) for c in accepted]
    eces = [float(c["ece"]["mean"]) for c in accepted]
    cat_n = sum(1 for m, f in zip(mccs, fprs) if _is_catastrophic(m, f))
    return {
        "n_model_cohorts": n_total,
        "coverage_pct": cov_pct,
        "n_abstained": n_abs,
        "accepted_mean_mcc": round(float(np.mean(mccs)), 4),
        "accepted_mean_fpr": round(float(np.mean(fprs)), 4),
        "accepted_mean_alerts_10k": round(float(np.mean(alerts)), 1),
        "accepted_mean_ece": round(float(np.mean(eces)), 4),
        "overall_risk_adjusted_mcc": round(float(np.sum(mccs) / n_total), 4),
        "catastrophic_failure_events": int(cat_n),
        "catastrophic_failure_pct_accepted": round(100.0 * cat_n / n_acc, 1),
    }


def part_a1_adaptation_decomposition() -> dict:
    print("\n=== [A1] Running CORAL vs +Q Decomposition & Prior-Free PSRI Gating Audit ===", flush=True)
    with open(ROOT / "results/calibration/v4_calibration_adaptation.json") as f:
        ca_saved = json.load(f)
    ia_saved = ca_saved["inductive_adaptation"]

    metric_keys = ["f1", "mcc", "balanced_accuracy", "roc_auc", "pr_auc", "fpr", "alerts_per_10k", "ece", "brier"]
    cohort_results: dict[str, dict] = {}
    portfolio_cells: dict[str, list[dict]] = {
        k: []
        for k in [
            "none",
            "none+Q",
            "coral",
            "coral+Q",
            "sinkhorn_ot",
            "mmd_gated",
            "psri_orig_gated",
            "psri_pf_gated",
            "psri_pf_coral_only",
            "psri_pf_abstain_only",
        ]
    }

    for coh in ADAPT_COHORTS:
        print(f"  [A1] {coh}", flush=True)
        df_tr = load_split(coh, "train")
        df_va = load_split(coh, "val")
        df_te = load_split(coh, "test")
        a_idx, e_idx = _split_target_inductive(df_te, seed=42)
        df_ta = df_te.iloc[a_idx].reset_index(drop=True)
        df_tev = df_te.iloc[e_idx].reset_index(drop=True)

        X_tr = df_tr[FEATURES_5_CORE].to_numpy(dtype=float)
        y_tr = df_tr["label"].to_numpy(dtype=int)
        X_va = df_va[FEATURES_5_CORE].to_numpy(dtype=float)
        y_va = df_va["label"].to_numpy(dtype=int)
        X_ta = df_ta[FEATURES_5_CORE].to_numpy(dtype=float)
        X_tev = df_tev[FEATURES_5_CORE].to_numpy(dtype=float)
        y_tev = df_tev["label"].to_numpy(dtype=int)

        psri_saved = ia_saved[coh]["psri_data_summary"]
        r_schema = float(psri_saved["r_schema"])
        r_w1 = float(psri_saved["r_w1"])
        r_ood = float(psri_saved["r_ood"])
        r_pf = float(1.0 - (1.0 - r_schema) * (1.0 - r_w1) * (1.0 - r_ood))
        psri_pf_dict = {
            "r_schema": r_schema,
            "r_supp": 0.0,
            "r_w1": r_w1,
            "r_ood": r_ood,
            "r_data_nor": r_pf,
        }

        coh_entry = {
            "psri_data_summary": {
                "r_schema": r_schema,
                "r_supp": float(psri_saved["r_supp"]),
                "r_w1": r_w1,
                "r_ood": r_ood,
                "r_data_nor_orig": float(psri_saved["r_data_nor"]),
                "r_data_nor_pf": round(r_pf, 4),
                "baseline_mmd": float(psri_saved["baseline_mmd"]),
            },
            "models": {},
        }

        for mdl in ADAPT_MODELS:
            rows_none, rows_none_q, rows_coral, rows_coral_q = [], [], [], []
            rows_pf_gated, rows_pf_coral, rows_pf_abs = [], [], []
            acts_pf_gated, acts_pf_coral, acts_pf_abs = [], [], []

            for seed in ADAPT_SEEDS:
                # None & None+Q
                yt_p_n, yt_pr_n, _, yv_pr_n, yv_p_n, ya_pr_n = run_inductive_adaptor(
                    "none", mdl, X_tr, y_tr, X_va, y_va, X_ta, X_tev, seed=seed
                )
                m_none = compute_classification_metrics(y_tev, yt_p_n, yt_pr_n)
                q_n = float(np.clip(1.0 - float(np.mean(yv_p_n)), 0.0, 1.0))
                tau_n = float(np.quantile(ya_pr_n, q_n))
                pred_nq = (yt_pr_n >= tau_n).astype(int)
                m_none_q = compute_classification_metrics(y_tev, pred_nq, yt_pr_n)

                # CORAL & CORAL+Q
                yt_p_c, yt_pr_c, _, yv_pr_c, yv_p_c, ya_pr_c = run_inductive_adaptor(
                    "coral", mdl, X_tr, y_tr, X_va, y_va, X_ta, X_tev, seed=seed
                )
                m_coral = compute_classification_metrics(y_tev, yt_p_c, yt_pr_c)
                q_c = float(np.clip(1.0 - float(np.mean(yv_p_c)), 0.0, 1.0))
                tau_c = float(np.quantile(ya_pr_c, q_c))
                pred_cq = (yt_pr_c >= tau_c).astype(int)
                m_coral_q = compute_classification_metrics(y_tev, pred_cq, yt_pr_c)

                rows_none.append(m_none)
                rows_none_q.append(m_none_q)
                rows_coral.append(m_coral)
                rows_coral_q.append(m_coral_q)

                psri_score = compute_psri_model_score_shift(
                    yv_pr_n, yv_p_n, ya_pr_n, (ya_pr_n >= 0.5).astype(int)
                )
                act_pf = recommend_psri_action(psri_pf_dict, psri_score)
                acts_pf_gated.append(act_pf)
                if act_pf == "abstain":
                    rows_pf_gated.append({"abstained": True})
                    rows_pf_coral.append({"abstained": True})
                    acts_pf_coral.append("abstain")
                elif act_pf == "deploy_direct":
                    rows_pf_gated.append({"abstained": False, **m_none})
                    rows_pf_coral.append({"abstained": False, **m_none})
                    acts_pf_coral.append("deploy_direct")
                else:
                    rows_pf_gated.append({"abstained": False, **m_coral_q})
                    rows_pf_coral.append({"abstained": False, **m_coral})
                    acts_pf_coral.append("adapt_coral_only")

                # Conservative 2-action deploy-or-abstain rule
                if r_pf >= 0.85 or r_ood >= 0.35:
                    acts_pf_abs.append("abstain")
                    rows_pf_abs.append({"abstained": True})
                else:
                    acts_pf_abs.append("deploy_direct")
                    rows_pf_abs.append({"abstained": False, **m_none})

            d_none = {**_agg(rows_none, metric_keys), "abstained": False}
            d_none_q = {**_agg(rows_none_q, metric_keys), "abstained": False}
            d_coral = {**_agg(rows_coral, metric_keys), "abstained": False}
            d_coral_q = {**_agg(rows_coral_q, metric_keys), "abstained": False}

            def _summarise_gated(rlist, alist):
                if all(r.get("abstained", False) for r in rlist):
                    return {"abstained": True, "gated_action": alist[0]}
                valid = [r for r in rlist if not r.get("abstained", False)]
                return {"abstained": False, "gated_action": alist[0], **_agg(valid, metric_keys)}

            d_pf_gated = _summarise_gated(rows_pf_gated, acts_pf_gated)
            d_pf_coral = _summarise_gated(rows_pf_coral, acts_pf_coral)
            d_pf_abs = _summarise_gated(rows_pf_abs, acts_pf_abs)

            d_sink = ia_saved[coh]["methods"]["sinkhorn_ot"][mdl]
            d_mmd = ia_saved[coh]["methods"]["mmd_gated"][mdl]
            d_pg_orig = ia_saved[coh]["methods"]["psri_gated"][mdl]

            coh_entry["models"][mdl] = {
                "none": d_none,
                "none+Q": d_none_q,
                "coral": d_coral,
                "coral+Q": d_coral_q,
                "psri_pf_gated": d_pf_gated,
                "psri_pf_coral_only": d_pf_coral,
                "psri_pf_abstain_only": d_pf_abs,
                "psri_orig_gated": d_pg_orig,
                "mmd_gated": d_mmd,
            }

            portfolio_cells["none"].append(d_none)
            portfolio_cells["none+Q"].append(d_none_q)
            portfolio_cells["coral"].append(d_coral)
            portfolio_cells["coral+Q"].append(d_coral_q)
            portfolio_cells["sinkhorn_ot"].append(d_sink)
            portfolio_cells["mmd_gated"].append(d_mmd)
            portfolio_cells["psri_orig_gated"].append(d_pg_orig)
            portfolio_cells["psri_pf_gated"].append(d_pf_gated)
            portfolio_cells["psri_pf_coral_only"].append(d_pf_coral)
            portfolio_cells["psri_pf_abstain_only"].append(d_pf_abs)

        cohort_results[coh] = coh_entry

    portfolio_summary = {k: _portfolio_stats(v) for k, v in portfolio_cells.items()}

    # Per-cohort 6-model averages for Table 9c decomposition
    cohort_avg_decomposition = {}
    for coh, cdata in cohort_results.items():
        cohort_avg_decomposition[coh] = {}
        for mkey in ["none", "none+Q", "coral", "coral+Q"]:
            sub = [cdata["models"][m][mkey] for m in ADAPT_MODELS]
            cohort_avg_decomposition[coh][mkey] = {
                "mcc": round(float(np.mean([s["mcc"]["mean"] for s in sub])), 4),
                "roc_auc": round(float(np.mean([s["roc_auc"]["mean"] for s in sub])), 4),
                "fpr": round(float(np.mean([s["fpr"]["mean"] for s in sub])), 4),
                "alerts_per_10k": round(float(np.mean([s["alerts_per_10k"]["mean"] for s in sub])), 1),
                "ece": round(float(np.mean([s["ece"]["mean"] for s in sub])), 4),
            }

    return {
        "cohort_results": cohort_results,
        "cohort_avg_decomposition": cohort_avg_decomposition,
        "portfolio_summary": portfolio_summary,
    }


def _unwrap_ton_df(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    fd = out["flow_duration"].to_numpy(dtype=float)
    pk = out["flow_packet_count"].to_numpy(dtype=float)
    wrapped = fd >= 2000.0
    fd_clean = np.where(wrapped, np.maximum(0.0, 4294.967 - fd), fd)
    out["flow_duration"] = fd_clean
    out["flow_interval_mean"] = np.where(pk > 0, fd_clean / pk, 0.0)
    return out


def part_a2_ton_uint32_unwrap() -> dict:
    print("\n=== [A2] Running NF-ToN-IoT-v2 uint32 Duration Unwrap Diagnostic ===", flush=True)
    with open(ROOT / "configs/benchmark.yaml") as f:
        cfg = yaml.safe_load(f)
    seeds = cfg["seeds"]
    models = cfg["models"]

    with open(ROOT / "results/metrics/primary_benchmark.json") as f:
        pb = json.load(f)
    with open(ROOT / "results/metrics/dos_cross_dataset.json") as f:
        dos_b = json.load(f)

    out_cohorts = {}
    all_ton = TON_COHORTS_RECON + TON_COHORTS_DOS
    mkeys = ["f1", "mcc", "balanced_accuracy", "roc_auc", "pr_auc", "fpr", "alerts_per_10k"]

    for coh in all_ton:
        print(f"  [A2] {coh}", flush=True)
        df_tr = load_split(coh, "train")
        df_va = load_split(coh, "val")
        df_te = load_split(coh, "test")

        # Raw PSRI check
        p_raw = compute_psri_data_profile(df_tr, df_te, FEATURES_5_CORE)
        r_pf_raw = 1.0 - (1.0 - p_raw["r_schema"]) * (1.0 - p_raw["r_w1"]) * (1.0 - p_raw["r_ood"])

        if coh in TON_BOTH_SIDES:
            df_tr_u = _unwrap_ton_df(df_tr)
            df_va_u = _unwrap_ton_df(df_va)
            df_te_u = _unwrap_ton_df(df_te)
        else:
            df_tr_u, df_va_u = df_tr, df_va
            df_te_u = _unwrap_ton_df(df_te)

        p_unw = compute_psri_data_profile(df_tr_u, df_te_u, FEATURES_5_CORE)
        r_pf_unw = 1.0 - (1.0 - p_unw["r_schema"]) * (1.0 - p_unw["r_w1"]) * (1.0 - p_unw["r_ood"])

        X_tr = df_tr_u[FEATURES_5_CORE].to_numpy(dtype=float)
        y_tr = df_tr_u["label"].to_numpy(dtype=int)
        X_va = df_va_u[FEATURES_5_CORE].to_numpy(dtype=float)
        y_va = df_va_u["label"].to_numpy(dtype=int)
        X_te = df_te_u[FEATURES_5_CORE].to_numpy(dtype=float)
        y_te = df_te_u["label"].to_numpy(dtype=int)

        saved_src = (
            pb["results"][coh]["5_core"] if coh in pb["results"] else dos_b["results"][coh]["5_core"]
        )

        mdl_out = {}
        for mdl in models:
            is_det = mdl == "svm"
            per_seed_rows = []
            if needs_scaling(mdl):
                Xtr_s, Xva_s, Xte_s, _ = scale_features(X_tr, X_va, X_te)
            else:
                Xtr_s, Xva_s, Xte_s = X_tr, X_va, X_te

            if is_det:
                fit_m, _ = fit_unified_model(mdl, Xtr_s, y_tr, Xva_s, y_va, seed=seeds[0])
                yp, ypr, _ = predict_unified(fit_m, mdl, Xte_s)
                res_det = compute_classification_metrics(y_te, yp, ypr)
                per_seed_rows = [res_det for _ in seeds]
            else:
                for s in seeds:
                    fit_m, _ = fit_unified_model(mdl, Xtr_s, y_tr, Xva_s, y_va, seed=s)
                    yp, ypr, _ = predict_unified(fit_m, mdl, Xte_s)
                    per_seed_rows.append(compute_classification_metrics(y_te, yp, ypr))

            unw_agg = _agg(per_seed_rows, mkeys)
            raw_saved = saved_src[mdl]
            mdl_out[mdl] = {
                "as_published": {
                    "mcc_mean": raw_saved["mcc"]["mean"],
                    "mcc_std": raw_saved["mcc"]["std"],
                    "f1_mean": raw_saved["f1"]["mean"],
                    "roc_auc_mean": raw_saved["roc_auc"]["mean"],
                    "fpr_mean": raw_saved["fpr"]["mean"],
                    "alerts_10k_mean": raw_saved["alerts_per_10k"]["mean"],
                },
                "uint32_unwrapped": {
                    "mcc_mean": unw_agg["mcc"]["mean"],
                    "mcc_std": unw_agg["mcc"]["std"],
                    "f1_mean": unw_agg["f1"]["mean"],
                    "roc_auc_mean": unw_agg["roc_auc"]["mean"],
                    "fpr_mean": unw_agg["fpr"]["mean"],
                    "alerts_10k_mean": unw_agg["alerts_per_10k"]["mean"],
                },
                "delta_mcc": round(unw_agg["mcc"]["mean"] - raw_saved["mcc"]["mean"], 4),
                "delta_roc_auc": round(unw_agg["roc_auc"]["mean"] - raw_saved["roc_auc"]["mean"], 4),
            }

        out_cohorts[coh] = {
            "unwrapped_both_sides": coh in TON_BOTH_SIDES,
            "n_test": int(len(df_te)),
            "wrapped_frac_test": round(float((df_te["flow_duration"].to_numpy(dtype=float) >= 2000.0).mean()), 4),
            "zero_frac_test": round(float((df_te["flow_duration"].to_numpy(dtype=float) == 0.0).mean()), 4),
            "psri_raw_vs_unwrapped": {
                "r_w1_raw": float(p_raw["r_w1"]),
                "r_w1_unwrapped": float(p_unw["r_w1"]),
                "r_ood_raw": float(p_raw["r_ood"]),
                "r_ood_unwrapped": float(p_unw["r_ood"]),
                "psri_pf_raw": round(float(r_pf_raw), 4),
                "psri_pf_unwrapped": round(float(r_pf_unw), 4),
            },
            "models": mdl_out,
        }

    return out_cohorts


def _stratified_boot_auroc_ci(y_true: np.ndarray, y_score: np.ndarray, n_boot: int = 2000, seed: int = 42) -> tuple[float, float, float]:
    auc = float(roc_auc_score(y_true, y_score))
    pos_idx = np.where(y_true == 1)[0]
    neg_idx = np.where(y_true == 0)[0]
    if len(pos_idx) < 2 or len(neg_idx) < 2:
        return auc, float("nan"), float("nan")
    rng = np.random.default_rng(seed)
    boots = []
    for _ in range(n_boot):
        pi = rng.choice(pos_idx, size=len(pos_idx), replace=True)
        ni = rng.choice(neg_idx, size=len(neg_idx), replace=True)
        idx = np.concatenate([pi, ni])
        boots.append(float(roc_auc_score(y_true[idx], y_score[idx])))
    return auc, float(np.quantile(boots, 0.025)), float(np.quantile(boots, 0.975))


def _eval_score_metrics(df_sub: pd.DataFrame, col: str) -> dict:
    y = df_sub["failed_mcc_lt_02"].to_numpy(dtype=int)
    s = df_sub[col].to_numpy(dtype=float)
    mccs = df_sub["target_mcc"].to_numpy(dtype=float)
    rho, pval = spearmanr(s, mccs)
    rho = 0.0 if np.isnan(rho) else float(rho)
    pval = 1.0 if np.isnan(pval) else float(pval)
    if len(np.unique(y)) < 2:
        return {
            "n_obs": int(len(y)),
            "n_fail": int(y.sum()),
            "n_pass": int((1 - y).sum()),
            "auroc": None,
            "ci95": None,
            "auprc": None,
            "spearman_mcc": round(rho, 4),
            "spearman_p": round(pval, 6),
        }
    auc, lo, hi = _stratified_boot_auroc_ci(y, s)
    ap = float(average_precision_score(y, s))
    return {
        "n_obs": int(len(y)),
        "n_fail": int(y.sum()),
        "n_pass": int((1 - y).sum()),
        "auroc": round(auc, 4),
        "ci95": None if np.isnan(lo) else [round(lo, 4), round(hi, 4)],
        "auprc": round(ap, 4),
        "spearman_mcc": round(rho, 4),
        "spearman_p": round(pval, 6),
    }


def part_a3_lotdo_and_psri_diagnostics() -> dict:
    print("\n=== [A3] Computing 6-Fold LOTDO, Prior-Free PSRI Ablations, & Overlap Rates ===", flush=True)
    with open(ROOT / "results/metrics/psri_loco_validation.json") as f:
        pl = json.load(f)
    df = pd.DataFrame(pl["per_observation_rows"])
    df["psri_pf_nor"] = 1.0 - (1.0 - df["r_schema"]) * (1.0 - df["r_w1"]) * (1.0 - df["r_ood"])
    df["psri_pf_joint"] = 1.0 - (1.0 - df["psri_pf_nor"]) * (1.0 - df["r_score_w1"])
    df["psri_mean_pf"] = (df["r_schema"] + df["r_w1"] + df["r_ood"]) / 3.0
    df["psri_max_pf"] = np.maximum.reduce([df["r_schema"], df["r_w1"], df["r_ood"]])
    df["psri_ood_plus_w1"] = 1.0 - (1.0 - df["r_w1"]) * (1.0 - df["r_ood"])

    # Out-of-fold LOTDO logistic predictions (data-only original vs data-only prior-free)
    for col_tag, feats in [
        ("lotdo_orig_data_prob", ["r_schema", "r_supp", "r_w1", "r_ood", "r_cov"]),
        ("lotdo_pf_data_prob", ["r_schema", "r_w1", "r_ood"]),
    ]:
        oof = np.zeros(len(df), dtype=float)
        for dom in sorted(df["target_domain"].unique()):
            tr_mask = (df["target_domain"] != dom).to_numpy()
            te_mask = (df["target_domain"] == dom).to_numpy()
            clf = LogisticRegression(C=1.0, max_iter=1000, random_state=42)
            clf.fit(df.loc[tr_mask, feats].to_numpy(), df.loc[tr_mask, "failed_mcc_lt_02"].to_numpy())
            oof[te_mask] = clf.predict_proba(df.loc[te_mask, feats].to_numpy())[:, 1]
        df[col_tag] = oof

    # Deduplicated 5_core cohort averages (N=28)
    df_ded = df[df["schema"] == "5_core"].groupby("cohort", as_index=False).mean(numeric_only=True)
    df_ded["failed_mcc_lt_02"] = (df_ded["target_mcc"] < 0.20).astype(int)

    score_cols = [
        "psri_shift_nor",
        "psri_pf_nor",
        "psri_joint_nor",
        "psri_pf_joint",
        "psri_mean_pf",
        "psri_max_pf",
        "psri_ood_plus_w1",
        "r_w1",
        "r_ood",
        "r_supp",
        "baseline_mmd",
        "baseline_ks",
        "baseline_c2st",
        "lotdo_orig_data_prob",
        "lotdo_pf_data_prob",
    ]

    subsets = {
        "pooled_351": df,
        "dedup_cohorts_28": df_ded,
        "unseen_hikari_72": df[df["target_domain"].isin(["hikari21", "hikari22"])],
        "non_hikari_279": df[~df["target_domain"].isin(["hikari21", "hikari22"])],
    }
    for dom in ["cic17", "cic18", "ton", "unsw", "hikari21", "hikari22"]:
        subsets[f"lotdo_fold_{dom}"] = df[df["target_domain"] == dom]

    lotdo_summary = {}
    for sname, sdf in subsets.items():
        lotdo_summary[sname] = {col: _eval_score_metrics(sdf, col) for col in score_cols}

    # Component Spearman correlation matrix on pooled (N=351) and dedup (N=28)
    corr_cols = [
        "r_schema",
        "r_supp",
        "r_w1",
        "r_ood",
        "r_cov",
        "r_score_w1",
        "ppr_shift_mag",
        "baseline_mmd",
        "baseline_ks",
        "psri_shift_nor",
        "psri_pf_nor",
    ]
    corr_pooled = df[corr_cols].corr(method="spearman").round(4).to_dict()
    corr_dedup = df_ded[corr_cols].corr(method="spearman").round(4).to_dict()

    # Exact duplicate & train-test overlap audit across all 28 cohorts
    overlap_audit = {}
    splits_dir = ROOT / "splits"
    for coh_dir in sorted(p for p in splits_dir.iterdir() if p.is_dir()):
        coh = coh_dir.name
        df_tr = pd.read_parquet(coh_dir / "train.parquet")
        df_te = pd.read_parquet(coh_dir / "test.parquet")
        tr_r = df_tr[FEATURES_5_CORE].round(6)
        te_r = df_te[FEATURES_5_CORE].round(6)
        tr_h = pd.util.hash_pandas_object(tr_r, index=False).to_numpy()
        te_h = pd.util.hash_pandas_object(te_r, index=False).to_numpy()
        tr_set = set(tr_h.tolist())
        te_in_tr = float(np.mean([h in tr_set for h in te_h])) if len(te_h) else 0.0
        tr_dup = float(1.0 - len(tr_set) / max(len(tr_h), 1))
        te_dup = float(1.0 - len(set(te_h.tolist())) / max(len(te_h), 1))
        overlap_audit[coh] = {
            "n_train": int(len(df_tr)),
            "n_test": int(len(df_te)),
            "train_prev": round(float(df_tr["label"].mean()), 4),
            "test_prev": round(float(df_te["label"].mean()), 4),
            "train_exact_dup_pct_5core": round(100.0 * tr_dup, 2),
            "test_exact_dup_pct_5core": round(100.0 * te_dup, 2),
            "test_in_train_exact_overlap_pct_5core": round(100.0 * te_in_tr, 2),
        }

    return {
        "lotdo_and_subset_auroc": lotdo_summary,
        "component_spearman_pooled_351": corr_pooled,
        "component_spearman_dedup_28": corr_dedup,
        "split_duplicate_overlap_28": overlap_audit,
    }


def main():
    out = {
        "a1_adaptation_decomposition": part_a1_adaptation_decomposition(),
        "a2_ton_uint32_unwrap": part_a2_ton_uint32_unwrap(),
        "a3_lotdo_and_psri_diagnostics": part_a3_lotdo_and_psri_diagnostics(),
    }
    out_path = ROOT / "results/ablation/v5_forensic_ablations.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w") as f:
        json.dump(out, f, indent=2)
    print(f"\n[DONE] Saved complete forensic ablations to {out_path}", flush=True)
    print("\nPortfolio Summary (60 cells):", json.dumps(out["a1_adaptation_decomposition"]["portfolio_summary"], indent=2))


if __name__ == "__main__":
    main()
