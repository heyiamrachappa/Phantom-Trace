#!/usr/bin/env python3
"""Tasks 1 & 3: Frozen External Validation on CTU Prague IoT-23 & Paired Bootstrap PSRI-PF Comparison.

Follows configs/external_validation_protocol.yaml verbatim:
- Zero tuning of features, thresholds, weights, or models on target/test labels.
- Uses all 9 locked models and 10 seeds (deterministic SVM fit once per cohort).
- Tests transfers FROM existing source corpora (CIC-IDS-2017, CSE-CIC-IDS2018,
  UNSW-NB15, NF-ToN-IoT-v2, HIKARI-2021) INTO CTU Prague Stratosphere Lab IoT-23
  (new capture lab NOT in the existing paper).
- Runs 2,000-resample paired bootstrap (seed=42, alpha=0.05) comparing PSRI-PF against
  baseline_mmd, r_w1, baseline_ks, baseline_c2st, and psri_orig separately on:
    (a) Existing data (N_obs=351, N_dir=28 deduplicated 5-core, unseen_hikari_72)
    (b) External CTU Prague IoT-23 data
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score
from sklearn.utils import resample

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.features import FEATURES_5_CORE, FEATURES_11
from src.loaders import load_split
from src.metrics import compute_classification_metrics
from src.models import (
    DETERMINISTIC_MODELS,
    MODELS,
    SEEDS,
    fit_unified_model,
    needs_scaling,
    predict_unified,
    scale_features,
)
from src.psri import compute_psri_data_profile

RESULTS_DIR = ROOT / "results"
MAPPED_DIR = ROOT / "data" / "mapped"

SOURCE_COHORTS = {
    "cic17": "cic_to_unsw",
    "cic18": "cic18_to_hikari21",
    "unsw": "unsw_to_cic",
    "ton": "host_wise_balanced",
    "hikari21": "hikari_21_to_22_longitudinal",
}

TARGETS_IOT23 = {
    "iot23_cap1": ("iot23_recon_cap1_ip_si.parquet", 200000, "recon"),
    "iot23_cap3": ("iot23_recon_cap3_ip_si.parquet", None, "recon"),
    "iot23_cap34_dos": ("iot23_dos_cap34_ip_si.parquet", None, "dos"),
}

BASELINES = ["baseline_mmd", "r_w1", "baseline_ks", "baseline_c2st", "psri_orig"]
N_BOOT = 2000
BOOT_SEED = 42


def _subsample_target(df: pd.DataFrame, max_n: int | None, seed: int = 42) -> pd.DataFrame:
    if max_n is None or len(df) <= max_n:
        return df.reset_index(drop=True)
    return df.sample(n=max_n, random_state=seed).reset_index(drop=True)


def paired_bootstrap_delta_auroc(
    y_true: np.ndarray,
    score_a: np.ndarray,
    score_b: np.ndarray,
    n_boot: int = N_BOOT,
    seed: int = BOOT_SEED,
) -> dict:
    y = np.asarray(y_true, dtype=int)
    a = np.asarray(score_a, dtype=np.float64)
    b = np.asarray(score_b, dtype=np.float64)
    mask = np.isfinite(a) & np.isfinite(b)
    y, a, b = y[mask], a[mask], b[mask]
    n = len(y)
    n_fail = int(np.sum(y == 1))
    n_pass = int(np.sum(y == 0))
    if n_fail < 1 or n_pass < 1:
        return {
            "n_obs": n, "n_fail": n_fail, "n_pass": n_pass,
            "auroc_a": None, "auroc_b": None, "delta_auroc": None,
            "ci95": [None, None], "p_two_sided": None, "verdict": "insufficient_classes",
        }

    auc_a = float(roc_auc_score(y, a))
    auc_b = float(roc_auc_score(y, b))
    delta = auc_a - auc_b

    rng = np.random.default_rng(seed)
    idx_pos = np.where(y == 1)[0]
    idx_neg = np.where(y == 0)[0]
    deltas = np.empty(n_boot, dtype=np.float64)
    for i in range(n_boot):
        bp = rng.choice(idx_pos, size=len(idx_pos), replace=True)
        bn = rng.choice(idx_neg, size=len(idx_neg), replace=True)
        idx = np.concatenate([bp, bn])
        deltas[i] = roc_auc_score(y[idx], a[idx]) - roc_auc_score(y[idx], b[idx])

    lo, hi = np.percentile(deltas, [2.5, 97.5])
    p_pos = float(np.mean(deltas <= 0.0))
    p_neg = float(np.mean(deltas >= 0.0))
    p_two = float(min(1.0, 2.0 * min(p_pos, p_neg)))

    if lo > 0.0 and delta > 0.0:
        verdict = "psri_pf_superior"
    elif hi < 0.0 and delta < 0.0:
        verdict = "psri_pf_inferior"
    else:
        verdict = "no_significant_difference"

    return {
        "n_obs": n,
        "n_fail": n_fail,
        "n_pass": n_pass,
        "auroc_psri_pf": round(auc_a, 4),
        "auroc_baseline": round(auc_b, 4),
        "delta_auroc": round(delta, 4),
        "ci95": [round(float(lo), 4), round(float(hi), 4)],
        "p_two_sided": round(p_two, 4),
        "verdict": verdict,
    }


def run_paired_suite(df: pd.DataFrame, pf_col: str = "psri_pf", y_col: str = "failed_mcc_lt_02") -> dict:
    y = df[y_col].to_numpy(dtype=int)
    pf = df[pf_col].to_numpy(dtype=np.float64)
    out = {}
    for b in BASELINES:
        if b in df.columns:
            out[b] = paired_bootstrap_delta_auroc(y, pf, df[b].to_numpy(dtype=np.float64))
    return out


def compute_existing_paired_bootstrap() -> dict:
    with open(RESULTS_DIR / "metrics" / "psri_loco_validation.json") as f:
        pl = json.load(f)
    rows = pl["per_observation_rows"]
    df = pd.DataFrame(rows)
    df["psri_pf"] = 1.0 - (1.0 - df["r_schema"]) * (1.0 - df["r_w1"]) * (1.0 - df["r_ood"])
    df["psri_orig"] = df["psri_shift_nor"]

    df_dedup = (
        df[df["schema"] == "5_core"]
        .groupby("cohort", as_index=False)
        .agg({
            "target_mcc": "mean",
            "psri_pf": "first",
            "psri_orig": "first",
            "baseline_mmd": "first",
            "r_w1": "first",
            "baseline_ks": "first",
            "baseline_c2st": "first",
        })
    )
    df_dedup["failed_mcc_lt_02"] = (df_dedup["target_mcc"] < 0.20).astype(int)

    df_hk = df[df["target_domain"].isin(["hikari21", "hikari22"])].copy()

    return {
        "n_boot": N_BOOT,
        "seed": BOOT_SEED,
        "pooled_351": run_paired_suite(df),
        "dedup_5core_directions_28": run_paired_suite(df_dedup),
        "unseen_hikari_72": run_paired_suite(df_hk),
    }


def main() -> None:
    t0 = time.time()
    print("=== Task 3a: Paired Bootstrap on Existing Data ===")
    existing_paired = compute_existing_paired_bootstrap()
    for subset, res in existing_paired.items():
        if not isinstance(res, dict):
            continue
        print(f"\n  [{subset}]")
        for b, v in res.items():
            print(f"    PSRI_PF vs {b:14s}: {v['auroc_psri_pf']:.4f} vs {v['auroc_baseline']:.4f} | Δ={v['delta_auroc']:+.4f} CI{v['ci95']} p={v['p_two_sided']} -> {v['verdict']}")

    print("\n=== Task 1: External Validation on CTU Prague IoT-23 (Frozen Protocol) ===")
    target_dfs = {}
    for tname, (fname, max_n, _) in TARGETS_IOT23.items():
        raw_df = pd.read_parquet(MAPPED_DIR / fname)
        target_dfs[tname] = _subsample_target(raw_df, max_n, seed=42)
        print(f"  Loaded {tname}: n={len(target_dfs[tname]):,}, prev={target_dfs[tname]['label'].mean():.4f}, src_ips={target_dfs[tname]['src_ip'].nunique()}")

    obs_rows = []
    cohort_summary = {}

    for sname, src_cohort in SOURCE_COHORTS.items():
        df_tr = load_split(src_cohort, "train")
        df_va = load_split(src_cohort, "val")
        y_tr = df_tr["label"].to_numpy(dtype=int)
        y_va = df_va["label"].to_numpy(dtype=int)

        for tname, df_te in target_dfs.items():
            cohort_key = f"{sname}_to_{tname}"
            y_te = df_te["label"].to_numpy(dtype=int)
            src_ips = df_te["src_ip"].to_numpy()
            schemas = [("5_core", FEATURES_5_CORE)]
            if sname in ("cic17", "cic18", "hikari21"):
                schemas.append(("11_si", FEATURES_11))

            for schema_name, feat_cols in schemas:
                sc_key = f"{cohort_key}__{schema_name}"
                psri_data = compute_psri_data_profile(
                    df_tr, df_te, feat_cols, cluster_ids_target=src_ips, seed=42
                )
                X_tr_raw = df_tr[feat_cols].to_numpy(dtype=np.float64)
                X_va_raw = df_va[feat_cols].to_numpy(dtype=np.float64)
                X_te_raw = df_te[feat_cols].to_numpy(dtype=np.float64)

                print(f"  Running {sc_key} (PSRI_PF={psri_data['r_data_nor_pf']:.4f}, MMD={psri_data['baseline_mmd']:.4f}, r_supp={psri_data['r_supp']:.4f})")
                cohort_summary[sc_key] = {
                    "source": sname,
                    "source_split_cohort": src_cohort,
                    "target": tname,
                    "schema": schema_name,
                    "n_train": len(df_tr),
                    "n_test": len(df_te),
                    "target_prev": round(float(y_te.mean()), 4),
                    "psri_data": psri_data,
                    "models": {},
                }

                for mname in MODELS:
                    slist = [SEEDS[0]] if mname in DETERMINISTIC_MODELS else SEEDS
                    m_mccs, m_fprs, m_f1s, m_rocs = [], [], [], []
                    if needs_scaling(mname):
                        Xtr, Xva, Xte, _ = scale_features(X_tr_raw, X_va_raw, X_te_raw)
                    else:
                        Xtr, Xva, Xte = X_tr_raw, X_va_raw, X_te_raw

                    for s in slist:
                        obj, _ = fit_unified_model(mname, Xtr, y_tr, Xva, y_va, seed=s)
                        yp, ypr, raw = predict_unified(obj, mname, Xte)
                        mets = compute_classification_metrics(y_te, yp, ypr, raw_score=raw)
                        m_mccs.append(mets["mcc"])
                        m_fprs.append(mets["fpr"])
                        m_f1s.append(mets["f1"])
                        m_rocs.append(mets["roc_auc"])

                    mean_mcc = float(np.mean(m_mccs))
                    mean_fpr = float(np.mean(m_fprs))
                    mean_f1 = float(np.mean(m_f1s))
                    mean_roc = float(np.mean(m_rocs))
                    failed_pred = int(mean_mcc < 0.20)
                    failed_deploy = int(mean_mcc < -0.10 or mean_fpr > 0.35)

                    cohort_summary[sc_key]["models"][mname] = {
                        "mcc": {"mean": round(mean_mcc, 4), "std": round(float(np.std(m_mccs)), 4)},
                        "fpr": {"mean": round(mean_fpr, 4), "std": round(float(np.std(m_fprs)), 4)},
                        "f1": {"mean": round(mean_f1, 4), "std": round(float(np.std(m_f1s)), 4)},
                        "roc_auc": {"mean": round(mean_roc, 4), "std": round(float(np.std(m_rocs)), 4)},
                        "failed_mcc_lt_02": failed_pred,
                        "failed_deploy": failed_deploy,
                    }

                    obs_rows.append({
                        "cohort": cohort_key,
                        "source": sname,
                        "target": tname,
                        "schema": schema_name,
                        "model": mname,
                        "target_mcc": round(mean_mcc, 4),
                        "target_fpr": round(mean_fpr, 4),
                        "target_f1": round(mean_f1, 4),
                        "target_roc_auc": round(mean_roc, 4),
                        "failed_mcc_lt_02": failed_pred,
                        "failed_deploy": failed_deploy,
                        "r_schema": psri_data["r_schema"],
                        "r_supp": psri_data["r_supp"],
                        "r_w1": psri_data["r_w1"],
                        "r_ood": psri_data["r_ood"],
                        "psri_pf": psri_data["r_data_nor_pf"],
                        "psri_orig": psri_data["r_data_nor"],
                        "baseline_mmd": psri_data["baseline_mmd"],
                        "baseline_ks": psri_data["baseline_ks"],
                        "baseline_c2st": psri_data["baseline_c2st"],
                    })

    df_ext = pd.DataFrame(obs_rows)
    df_ext_5c_dir = (
        df_ext[df_ext["schema"] == "5_core"]
        .groupby("cohort", as_index=False)
        .agg({
            "target_mcc": "mean",
            "psri_pf": "first",
            "psri_orig": "first",
            "baseline_mmd": "first",
            "r_w1": "first",
            "baseline_ks": "first",
            "baseline_c2st": "first",
        })
    )
    df_ext_5c_dir["failed_mcc_lt_02"] = (df_ext_5c_dir["target_mcc"] < 0.20).astype(int)

    ext_paired_all = run_paired_suite(df_ext)
    ext_paired_5c = run_paired_suite(df_ext[df_ext["schema"] == "5_core"])
    ext_paired_dir = run_paired_suite(df_ext_5c_dir)

    print("\n=== External IoT-23 Paired Bootstrap Results ===")
    for label, res in [("all_obs", ext_paired_all), ("5_core_obs", ext_paired_5c), ("5_core_directions", ext_paired_dir)]:
        print(f"\n  [{label}]")
        for b, v in res.items():
            print(f"    PSRI_PF vs {b:14s}: {v.get('auroc_psri_pf')} vs {v.get('auroc_baseline')} | Δ={v.get('delta_auroc')} CI{v.get('ci95')} -> {v.get('verdict')}")

    ext_out = {
        "protocol_ref": "configs/external_validation_protocol.yaml",
        "external_lab": "CTU Prague Stratosphere Lab (Aposemat IoT-23, PCAP re-extracted)",
        "targets": {k: {"file": v[0], "n_eval": len(target_dfs[k]), "type": v[2]} for k, v in TARGETS_IOT23.items()},
        "n_observations": len(obs_rows),
        "n_failures_mcc_lt_02": int(df_ext["failed_mcc_lt_02"].sum()),
        "n_failures_deploy": int(df_ext["failed_deploy"].sum()),
        "paired_bootstrap": {
            "all_obs": ext_paired_all,
            "5_core_obs": ext_paired_5c,
            "5_core_directions": ext_paired_dir,
        },
        "cohort_summary": cohort_summary,
        "per_observation_rows": obs_rows,
        "runtime_s": round(time.time() - t0, 1),
    }

    with open(RESULTS_DIR / "metrics" / "v9_external_iot23_validation.json", "w") as f:
        json.dump(ext_out, f, indent=2)
    with open(RESULTS_DIR / "metrics" / "v9_paired_bootstrap_psri.json", "w") as f:
        json.dump({"existing_data": existing_paired, "external_iot23": ext_out["paired_bootstrap"]}, f, indent=2)

    print(f"\nSaved v9_external_iot23_validation.json & v9_paired_bootstrap_psri.json in {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
