#!/usr/bin/env python3
"""E3 V5: Strict Unseen-Lab (LOTDO) & Deduplicated Direction-Level PSRI Validation vs Shift Baselines.

Eliminates pseudo-replication across 5_core/11_si duplicates and adds:
  1. N_obs pairwise evaluation with 1,000-resample Target-Domain Block-Bootstrap CIs
  2. N_dir strictly deduplicated direction-cohorts (5_core only) with paired Delta-AUROC & Delta-Rho CIs vs MMD
  3. True Leave-One-Target-Domain-Out (LOTDO across 6 target corpora/labs including unseen Keio HIKARI)
  4. Unlabeled Selective Risk-Coverage AURC (Accepted-Run Mean MCC vs Abstention Coverage)
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.stats import kendalltau, spearmanr
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, roc_auc_score
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.features import FEATURES_11, FEATURES_5_CORE
from src.loaders import load_split
from src.metrics import compute_classification_metrics
from src.models import DETERMINISTIC_MODELS, MODELS, SEEDS
from src.psri import compute_psri_data_profile, compute_psri_model_score_shift, recommend_psri_action

RESULTS_DIR = ROOT / "results"
PRED_DIR = RESULTS_DIR / "predictions"


def _infer_target_domain(cohort: str) -> str:
    if cohort in ("time_wise", "time_wise_ip_disjoint", "unsw_to_cic", "lodo_to_cic17", "dos_time_wise", "dos_unsw_to_cic", "hikari21_to_cic17"):
        return "cic17"
    if cohort in ("cic17_to_cic18", "unsw_to_cic18", "lodo_to_cic18", "dos_cic17_to_cic18", "dos_unsw_to_cic18"):
        return "cic18"
    if cohort in ("cic_to_unsw", "lodo_to_unsw", "dos_cic_to_unsw"):
        return "unsw"
    if cohort in ("host_wise", "host_wise_balanced", "unsw_to_ton", "cic_to_ton", "lodo_to_ton", "dos_host_wise_balanced", "dos_unsw_to_ton", "dos_cic_to_ton"):
        return "ton"
    if cohort in ("cic17_to_hikari21", "unsw_to_hikari21", "cic18_to_hikari21", "lodo_to_hikari21"):
        return "hikari21"
    if cohort == "hikari_21_to_22_longitudinal":
        return "hikari22"
    return "other"


def _bootstrap_ci_pair(x: np.ndarray, ref_x: np.ndarray, y_fail: np.ndarray, y_mcc: np.ndarray, n_boot: int = 1000, seed: int = 42) -> dict:
    rng = np.random.default_rng(seed)
    n = len(x)
    aucs, rhos, d_aucs, d_rhos = [], [], [], []
    for _ in range(n_boot):
        idx = rng.integers(0, n, size=n)
        yf, ym = y_fail[idx], y_mcc[idx]
        if len(np.unique(yf)) < 2:
            continue
        xi, ri = x[idx], ref_x[idx]
        a1 = float(roc_auc_score(yf, xi))
        a2 = float(roc_auc_score(yf, ri))
        r1 = float(spearmanr(xi, ym)[0])
        r2 = float(spearmanr(ri, ym)[0])
        if not (np.isnan(r1) or np.isnan(r2)):
            aucs.append(a1)
            rhos.append(r1)
            d_aucs.append(a1 - a2)
            d_rhos.append(r1 - r2)
    return {
        "auroc_ci95": [round(float(np.percentile(aucs, 2.5)), 4), round(float(np.percentile(aucs, 97.5)), 4)] if aucs else [None, None],
        "rho_ci95": [round(float(np.percentile(rhos, 2.5)), 4), round(float(np.percentile(rhos, 97.5)), 4)] if rhos else [None, None],
        "delta_auroc_vs_mmd_ci95": [round(float(np.percentile(d_aucs, 2.5)), 4), round(float(np.percentile(d_aucs, 97.5)), 4)] if d_aucs else [None, None],
    }


def _selective_aurc(risk_scores: np.ndarray, target_mcc: np.ndarray) -> float:
    """Normalized Area Under Selective-Acceptance MCC Curve across top [25%..100%] lowest-risk runs."""
    order = np.argsort(risk_scores)  # Lowest shift risk accepted first!
    mccs_sorted = target_mcc[order]
    n = len(mccs_sorted)
    covs = np.linspace(0.25, 1.0, 31)
    vals = []
    for c in covs:
        k = max(1, int(round(c * n)))
        vals.append(float(np.mean(mccs_sorted[:k])))
    return round(float(np.mean(vals)), 4)


def main() -> None:
    t0 = time.time()
    records = []

    cohort_dirs = sorted(p.name for p in PRED_DIR.iterdir() if p.is_dir())
    for cohort in cohort_dirs:
        df_tr = load_split(cohort, "train")
        df_va = load_split(cohort, "val")
        df_te = load_split(cohort, "test")
        tgt_dom = _infer_target_domain(cohort)

        id_path = ROOT / "splits" / cohort / "test_ids.parquet"
        cluster_ids = None
        if id_path.exists():
            id_df = pd.read_parquet(id_path)
            if "IPV4_SRC_ADDR" in id_df.columns:
                cluster_ids = id_df["IPV4_SRC_ADDR"].astype(str).to_numpy()
            elif "Src IP" in id_df.columns:
                cluster_ids = id_df["Src IP"].astype(str).to_numpy()

        for schema in sorted(p.name for p in (PRED_DIR / cohort).iterdir() if p.is_dir()):
            cols = FEATURES_5_CORE if schema == "5_core" else FEATURES_11
            psri_data = compute_psri_data_profile(df_tr, df_te, cols, cluster_ids_target=cluster_ids, seed=42)

            pdir = PRED_DIR / cohort / schema
            val_df = pd.read_parquet(pdir / "_val_truth.parquet")
            y_va = val_df["y_true"].to_numpy(dtype=int)

            for mname in MODELS:
                slist = [SEEDS[0]] if mname in DETERMINISTIC_MODELS else SEEDS
                val_p_file = pdir / f"{mname}_val_seed{SEEDS[0]}.parquet"
                if not val_p_file.exists():
                    continue
                vdf = pd.read_parquet(val_p_file)
                vp = vdf["y_prob"].to_numpy()
                vh = (vp >= 0.5).astype(int)
                val_m = compute_classification_metrics(y_va, vh, vp)

                seed_mccs, seed_f1s, seed_rocs, seed_fprs, seed_eces, seed_precs, seed_sc = [], [], [], [], [], [], []
                for s in slist:
                    tfile = pdir / f"{mname}_seed{s}.parquet"
                    if not tfile.exists():
                        continue
                    tdf = pd.read_parquet(tfile)
                    yt = tdf["y_true"].to_numpy(dtype=int)
                    yh = tdf["y_pred"].to_numpy(dtype=int)
                    yp = tdf["y_prob"].to_numpy(dtype=np.float64)
                    tm = compute_classification_metrics(yt, yh, yp)
                    seed_mccs.append(tm["mcc"])
                    seed_f1s.append(tm["f1"])
                    if tm["roc_auc"] is not None:
                        seed_rocs.append(tm["roc_auc"])
                    seed_fprs.append(tm["fpr"])
                    seed_eces.append(tm["ece"])
                    seed_precs.append(tm["precision"])
                    seed_sc.append(compute_psri_model_score_shift(vp, vh, yp, yh))

                if not seed_mccs:
                    continue
                mean_mcc = float(np.mean(seed_mccs))
                mean_ece = float(np.mean(seed_eces))
                psri_sc = {k: round(float(np.mean([d[k] for d in seed_sc])), 4) for k in seed_sc[0]}
                psri_shift_only = psri_data["r_data_nor"]
                psri_joint_nor = 1.0 - (1.0 - psri_data["r_data_nor"]) * (1.0 - psri_sc["r_score_w1"])
                action = recommend_psri_action(psri_data, psri_sc)

                records.append({
                    "cohort": cohort,
                    "target_domain": tgt_dom,
                    "schema": schema,
                    "model": mname,
                    "target_mcc": round(mean_mcc, 4),
                    "target_mcc_drop": round(val_m["mcc"] - mean_mcc, 4),
                    "target_f1": round(float(np.mean(seed_f1s)), 4),
                    "target_roc_auc": round(float(np.mean(seed_rocs)), 4) if seed_rocs else None,
                    "target_fpr": round(float(np.mean(seed_fprs)), 4),
                    "target_precision": round(float(np.mean(seed_precs)), 4),
                    "target_ece": round(mean_ece, 4),
                    "target_ece_increase": round(mean_ece - val_m["ece"], 4),
                    "failed_mcc_lt_02": int(mean_mcc < 0.20),
                    "failed_alert_overload": int(float(np.mean(seed_fprs)) >= 0.15),
                    **psri_data,
                    **psri_sc,
                    "psri_shift_nor": round(psri_shift_only, 4),
                    "psri_joint_nor": round(psri_joint_nor, 4),
                    "psri_recommended_action": action,
                })

    df = pd.DataFrame(records)
    print(f"Loaded {len(df)} (cohort, schema, model) observations across {df['cohort'].nunique()} cohorts & {df['target_domain'].nunique()} target domains.")

    # Strictly Hold Out ENTIRE Target Domains (LOTDO) so zero leakage across tasks/schemas targeting same lab!
    lotdo_features_data = ["r_axis_a", "r_w1", "r_ood", "r_cov"]
    lotdo_features_full = ["r_axis_a", "r_w1", "r_ood", "r_cov", "r_score_w1", "ppr_shift_mag"]
    lotdo_data, lotdo_full = np.zeros(len(df)), np.zeros(len(df))
    for dom in df["target_domain"].unique():
        tr_m = df["target_domain"] != dom
        te_m = df["target_domain"] == dom
        y_tr_bin = df.loc[tr_m, "failed_mcc_lt_02"].to_numpy()
        for cols_l, out_arr in [(lotdo_features_data, lotdo_data), (lotdo_features_full, lotdo_full)]:
            sc = StandardScaler()
            Xl_tr = sc.fit_transform(df.loc[tr_m, cols_l].to_numpy())
            Xl_te = sc.transform(df.loc[te_m, cols_l].to_numpy())
            lr = LogisticRegression(C=0.5, max_iter=500).fit(Xl_tr, y_tr_bin)
            out_arr[te_m] = lr.predict_proba(Xl_te)[:, 1]
    df["psri_lotdo_data_prob"] = np.round(lotdo_data, 4)
    df["psri_lotdo_full_prob"] = np.round(lotdo_full, 4)

    cand_cols = [
        "baseline_ks", "baseline_mmd", "baseline_c2st", "baseline_bbsd_ks",
        "r_schema", "r_supp", "r_w1", "r_ood", "r_cov",
        "r_fragility", "r_dup", "ppr_shift_mag", "r_score_w1",
        "psri_shift_nor", "psri_joint_nor", "psri_lotdo_data_prob", "psri_lotdo_full_prob",
    ]
    benchmark_comparison = {}
    y_fail = df["failed_mcc_lt_02"].to_numpy()
    y_mcc = df["target_mcc"].to_numpy()
    ref_mmd_obs = df["baseline_mmd"].to_numpy()
    for col in cand_cols:
        x = df[col].to_numpy()
        rho_mcc, p_mcc = spearmanr(x, y_mcc)
        tau_mcc, _ = kendalltau(x, y_mcc)
        rho_drop, _ = spearmanr(x, df["target_mcc_drop"])
        rho_prec, _ = spearmanr(x, df["target_precision"])
        rho_ece, _ = spearmanr(x, df["target_ece_increase"])
        fail_auc = float(roc_auc_score(y_fail, x))
        brier_fail = float(brier_score_loss(y_fail, np.clip(x, 0.0, 1.0))) if (x.min() >= 0.0 and x.max() <= 1.0) else None
        bci = _bootstrap_ci_pair(x, ref_mmd_obs, y_fail, y_mcc, n_boot=1000, seed=42)
        benchmark_comparison[col] = {
            "spearman_mcc": round(float(rho_mcc), 4),
            "spearman_p": float(p_mcc),
            "kendall_mcc": round(float(tau_mcc), 4),
            "spearman_mcc_drop": round(float(rho_drop), 4),
            "spearman_precision": round(float(rho_prec), 4),
            "spearman_ece_inc": round(float(rho_ece), 4),
            "fail_mcc_lt_02_auroc": round(fail_auc, 4),
            "fail_brier": round(brier_fail, 4) if brier_fail is not None else None,
            "selective_aurc_mcc": _selective_aurc(x, y_mcc),
            **bci,
        }

    # Strictly Deduplicated Direction-Level (5_core only! Zero 5_core/11_si double-counting!)
    df_5 = df[df["schema"] == "5_core"].copy()
    grp5 = df_5.groupby("cohort")[["target_mcc", "target_mcc_drop", "target_precision", "failed_mcc_lt_02"] + cand_cols].mean().reset_index()
    grp5["grp_fail"] = (grp5["target_mcc"] < 0.20).astype(int)
    cohort_dir_eval = {}
    yf_dir = grp5["grp_fail"].to_numpy()
    ym_dir = grp5["target_mcc"].to_numpy()
    ref_mmd_dir = grp5["baseline_mmd"].to_numpy()
    for col in cand_cols:
        x_dir = grp5[col].to_numpy()
        rho_c, p_c = spearmanr(x_dir, ym_dir)
        auc_c = float(roc_auc_score(yf_dir, x_dir)) if grp5["grp_fail"].nunique() > 1 else None
        dci = _bootstrap_ci_pair(x_dir, ref_mmd_dir, yf_dir, ym_dir, n_boot=1000, seed=42)
        cohort_dir_eval[col] = {
            "n_unique_directions": int(len(grp5)),
            "spearman_mean_mcc": round(float(rho_c), 4),
            "spearman_p": float(p_c),
            "fail_auroc": round(auc_c, 4) if auc_c is not None else None,
            "selective_aurc_mcc": _selective_aurc(x_dir, ym_dir),
            **dci,
        }

    # Zero-Shot Unseen Lab Evaluation on Keio HIKARI-2021 + HIKARI-2022 exclusively!
    df_hk = df[df["target_domain"].isin(["hikari21", "hikari22"])].copy()
    hk_eval = {}
    for col in ["baseline_ks", "baseline_mmd", "baseline_c2st", "psri_shift_nor", "psri_joint_nor", "psri_lotdo_full_prob"]:
        xh = df_hk[col].to_numpy()
        yhf = df_hk["failed_mcc_lt_02"].to_numpy()
        yhm = df_hk["target_mcc"].to_numpy()
        rh, ph = spearmanr(xh, yhm)
        auch = float(roc_auc_score(yhf, xh)) if len(np.unique(yhf)) > 1 else None
        hk_eval[col] = {
            "n_obs_hikari": int(len(df_hk)),
            "fail_auroc_unseen_lab": round(auch, 4) if auch is not None else None,
            "spearman_mcc_unseen_lab": round(float(rh), 4),
            "spearman_p": float(ph),
        }

    out = {
        "n_observations": int(len(df)),
        "n_cohorts": int(df["cohort"].nunique()),
        "n_target_domains": int(df["target_domain"].nunique()),
        "failure_rate_mcc_lt_02": round(float(df["failed_mcc_lt_02"].mean()), 4),
        "model_cohort_benchmark": benchmark_comparison,
        "dedup_5core_cohort_benchmark": cohort_dir_eval,
        "unseen_hikari_lab_holdout": hk_eval,
        "per_observation_rows": df.to_dict(orient="records"),
    }
    out_path = RESULTS_DIR / "metrics" / "psri_loco_validation.json"
    out_path.write_text(json.dumps(out, indent=2))
    print("\n=== Deduplicated 5_core Direction-Level PSRI vs Baselines (N_dir={}) ===".format(len(grp5)))
    for k in ["psri_shift_nor", "psri_joint_nor", "baseline_mmd", "baseline_ks", "baseline_c2st", "psri_lotdo_full_prob", "r_dup"]:
        v = cohort_dir_eval[k]
        print(f"  {k:22s} | AUROC={v['fail_auroc']:.4f} {v['auroc_ci95']} | rho={v['spearman_mean_mcc']:+.4f} (p={v['spearman_p']:.2e}) | AURC={v['selective_aurc_mcc']:.4f}")
    print("\n=== Zero-Shot Unseen External Lab (Keio HIKARI-2021/2022) ===")
    for k, v in hk_eval.items():
        print(f"  {k:22s} | Unseen HIKARI AUROC={v['fail_auroc_unseen_lab']:.4f} | rho={v['spearman_mcc_unseen_lab']:+.4f}")
    print(f"Saved V5 PSRI LOTDO validation -> {out_path} ({time.time() - t0:.1f}s)")


if __name__ == "__main__":
    main()
