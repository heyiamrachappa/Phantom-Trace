#!/usr/bin/env python3
"""Task 5: log1p feature-scaling baseline and stratified IP-cluster CIs for DoS/DDoS cohorts."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.features import FEATURES_11, FEATURES_5_CORE
from src.loaders import load_split
from src.metrics import (
    compute_classification_metrics,
    kish_effective_sample_size,
    pooled_multiseed_bootstrap_cis,
)
from src.models import (
    DETERMINISTIC_MODELS,
    MODELS,
    SEEDS,
    fit_unified_model,
    needs_scaling,
    predict_unified,
)
from src.stats import paired_cluster_wilcoxon_split, worst_cluster_performance

RESULTS_DIR = ROOT / "results"
PRED_DIR = RESULTS_DIR / "predictions"
OUT_PATH = RESULTS_DIR / "ablation" / "v9_log1p_and_dos_cluster_cis.json"

DOS_COHORTS_ALL = [
    "dos_time_wise",
    "dos_host_wise_balanced",
    "dos_unsw_to_cic",
    "dos_cic_to_unsw",
    "dos_unsw_to_ton",
    "dos_cic_to_ton",
    "dos_cic17_to_cic18",
    "dos_unsw_to_cic18",
]

LOG1P_COHORTS = [
    "time_wise",
    "host_wise_balanced",
    "unsw_to_cic",
    "cic_to_unsw",
    "cic17_to_cic18",
    "unsw_to_ton",
    "cic_to_ton",
    "dos_cic_to_unsw",
    "cic17_to_hikari21",
    "unsw_to_hikari21",
    "hikari_21_to_22_longitudinal",
]
LOG1P_MODELS = ["random_forest", "xgboost", "lightgbm", "catboost", "svm", "mlp"]
LOG1P_SEEDS = [42, 7, 13, 99, 2024]
LOG1P_11SI_COHORTS = ["unsw_to_cic", "hikari_21_to_22_longitudinal"]


def _agg(rows: list[dict], keys: list[str]) -> dict:
    out = {}
    for k in keys:
        vals = [float(r[k]) for r in rows if r.get(k) is not None]
        out[k] = {
            "mean": round(float(np.mean(vals)), 4) if vals else None,
            "std": round(float(np.std(vals)), 4) if vals else None,
        }
    return out


def _transform_log1p(
    X_tr: np.ndarray, X_va: np.ndarray, X_te: np.ndarray, apply_standard: bool
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    l_tr = np.log1p(np.maximum(0.0, np.asarray(X_tr, dtype=np.float64)))
    l_va = np.log1p(np.maximum(0.0, np.asarray(X_va, dtype=np.float64)))
    l_te = np.log1p(np.maximum(0.0, np.asarray(X_te, dtype=np.float64)))
    if apply_standard:
        sc = StandardScaler()
        return sc.fit_transform(l_tr), sc.transform(l_va), sc.transform(l_te)
    return l_tr, l_va, l_te


def run_dos_cluster_cis() -> dict:
    print("=== Task 5B: Stratified IP-Cluster CIs for DoS/DDoS Cohorts ===", flush=True)
    with open(RESULTS_DIR / "metrics" / "dos_cross_dataset.json") as f:
        dos_metrics = json.load(f)["results"]

    cluster_audits = {}
    bootstrap_cis = {}
    dedup_bootstrap_cis = {}
    worst_tails = {}
    split_wilcoxon = {}
    cohorts_without_ip = []

    for cohort in DOS_COHORTS_ALL:
        id_path = ROOT / "splits" / cohort / "test_ids.parquet"
        if not id_path.exists():
            cohorts_without_ip.append({"cohort": cohort, "reason": "missing test_ids.parquet"})
            continue
        idd = pd.read_parquet(id_path)
        ip_col = None
        if "IPV4_SRC_ADDR" in idd.columns:
            ip_col = "IPV4_SRC_ADDR"
        elif "Src IP" in idd.columns:
            ip_col = "Src IP"
        if ip_col is None:
            cohorts_without_ip.append({"cohort": cohort, "reason": "no source IP column in raw dataset"})
            continue

        cluster_ids = idd[ip_col].astype(str).to_numpy()
        df_te = load_split(cohort, "test")
        y_te = df_te["label"].to_numpy(dtype=int)
        uniq_5_idx = df_te.drop_duplicates(subset=FEATURES_5_CORE, keep="first").index.to_numpy()

        k_all = kish_effective_sample_size(cluster_ids)
        k_att = kish_effective_sample_size(cluster_ids[y_te == 1])
        k_ben = kish_effective_sample_size(cluster_ids[y_te == 0])
        cluster_audits[cohort] = {
            "ip_column": ip_col,
            "all": k_all,
            "attacker": k_att,
            "benign": k_ben,
            "n_unique_5core_flows": int(len(uniq_5_idx)),
            "dup_pct_5core": round(100.0 * (1.0 - len(uniq_5_idx) / max(1, len(df_te))), 2),
        }
        print(
            f"  {cohort}: ip_col={ip_col}, n_ips={k_all['n_clusters']} (att={k_att['n_clusters']}, ben={k_ben['n_clusters']}), "
            f"Kish_N_eff={k_all['kish_n_eff']}",
            flush=True,
        )

        pdir = PRED_DIR / cohort / "5_core"
        bootstrap_cis[cohort] = {}
        dedup_bootstrap_cis[cohort] = {}
        worst_tails[cohort] = {}
        preds_s42 = {}

        for mname in MODELS:
            slist = [SEEDS[0]] if mname in DETERMINISTIC_MODELS else SEEDS
            pred_list = []
            for s in slist:
                pp = pdir / f"{mname}_seed{s}.parquet"
                if pp.exists():
                    pred_list.append(pd.read_parquet(pp)["y_pred"].to_numpy(dtype=int))
                    if s == SEEDS[0]:
                        preds_s42[mname] = pred_list[-1]
            if not pred_list:
                continue

            ci_full = pooled_multiseed_bootstrap_cis(
                y_te, pred_list, cluster_ids=cluster_ids, n_boot=1000, seed=42
            )
            pt_ref = dos_metrics.get(cohort, {}).get("5_core", {}).get(mname, {})
            bootstrap_cis[cohort][mname] = {
                "n_seeds": len(pred_list),
                "mcc_mean": pt_ref.get("mcc", {}).get("mean"),
                "f1_mean": pt_ref.get("f1", {}).get("mean"),
                "fpr_mean": pt_ref.get("fpr", {}).get("mean"),
                **ci_full,
            }

            dedup_preds = [p[uniq_5_idx] for p in pred_list]
            ci_dedup = pooled_multiseed_bootstrap_cis(
                y_te[uniq_5_idx], dedup_preds, cluster_ids=None, n_boot=1000, seed=42
            )
            dedup_bootstrap_cis[cohort][mname] = ci_dedup

            if mname in preds_s42:
                worst_tails[cohort][mname] = worst_cluster_performance(y_te, preds_s42[mname], cluster_ids)

        split_wilcoxon[cohort] = {}
        for ma, mb in [("random_forest", "xgboost"), ("xgboost", "catboost"), ("xgboost", "isolation_forest")]:
            if ma in preds_s42 and mb in preds_s42:
                split_wilcoxon[cohort][f"{ma}_vs_{mb}"] = paired_cluster_wilcoxon_split(
                    y_te, preds_s42[ma], preds_s42[mb], cluster_ids
                )

    return {
        "n_dos_cohorts_total": len(DOS_COHORTS_ALL),
        "n_dos_cohorts_with_src_ip": len(cluster_audits),
        "cohorts_without_src_ip": cohorts_without_ip,
        "cluster_audits": cluster_audits,
        "stratified_ip_bootstrap_cis_95": bootstrap_cis,
        "dedup_5core_flow_bootstrap_cis_95": dedup_bootstrap_cis,
        "worst_cluster_tails_seed42": worst_tails,
        "split_ip_wilcoxon_seed42": split_wilcoxon,
    }


def run_log1p_baseline() -> dict:
    print("\n=== Task 5A: log1p Feature-Scaling Baseline (5_core + selected 11_si) ===", flush=True)
    with open(RESULTS_DIR / "metrics" / "primary_benchmark.json") as f:
        pb = json.load(f)["results"]
    with open(RESULTS_DIR / "metrics" / "dos_cross_dataset.json") as f:
        dos_pb = json.load(f)["results"]

    mkeys = ["f1", "mcc", "balanced_accuracy", "roc_auc", "pr_auc", "fpr", "alerts_per_10k", "ece", "brier"]
    neg_count_check = {}
    results_5c = {}
    results_11si = {}

    for cohort in LOG1P_COHORTS:
        print(f"  log1p 5_core: {cohort}", flush=True)
        df_tr = load_split(cohort, "train")
        df_va = load_split(cohort, "val")
        df_te = load_split(cohort, "test")

        X_tr_raw = df_tr[FEATURES_5_CORE].to_numpy(dtype=np.float64)
        X_va_raw = df_va[FEATURES_5_CORE].to_numpy(dtype=np.float64)
        X_te_raw = df_te[FEATURES_5_CORE].to_numpy(dtype=np.float64)
        y_tr = df_tr["label"].to_numpy(dtype=int)
        y_va = df_va["label"].to_numpy(dtype=int)
        y_te = df_te["label"].to_numpy(dtype=int)

        neg_count_check[cohort] = {
            "train_neg_values": int(np.sum(X_tr_raw < 0)),
            "val_neg_values": int(np.sum(X_va_raw < 0)),
            "test_neg_values": int(np.sum(X_te_raw < 0)),
        }

        Xtr_plain, Xva_plain, Xte_plain = _transform_log1p(X_tr_raw, X_va_raw, X_te_raw, apply_standard=False)
        Xtr_std, Xva_std, Xte_std = _transform_log1p(X_tr_raw, X_va_raw, X_te_raw, apply_standard=True)

        ref_src = dos_pb if cohort.startswith("dos_") else pb
        results_5c[cohort] = {}
        for mname in LOG1P_MODELS:
            slist = [LOG1P_SEEDS[0]] if mname in DETERMINISTIC_MODELS else LOG1P_SEEDS
            use_std = needs_scaling(mname)
            Xs, Xv, Xt = (Xtr_std, Xva_std, Xte_std) if use_std else (Xtr_plain, Xva_plain, Xte_plain)
            per_seed = []
            for s in slist:
                clf, _ = fit_unified_model(mname, Xs, y_tr, Xv, y_va, seed=s)
                yp, ypr, raw = predict_unified(clf, mname, Xt)
                per_seed.append(compute_classification_metrics(y_te, yp, ypr, raw_score=raw))
            agg = _agg(per_seed, mkeys)
            base_m = ref_src.get(cohort, {}).get("5_core", {}).get(mname, {})
            base_mcc = base_m.get("mcc", {}).get("mean")
            base_roc = base_m.get("roc_auc", {}).get("mean")
            base_fpr = base_m.get("fpr", {}).get("mean")
            agg["preprocessing"] = "log1p+StandardScaler(train)" if use_std else "log1p"
            agg["baseline_mcc_10seed"] = base_mcc
            agg["delta_mcc_vs_baseline"] = round(agg["mcc"]["mean"] - base_mcc, 4) if base_mcc is not None else None
            agg["baseline_roc_auc_10seed"] = base_roc
            agg["delta_roc_auc_vs_baseline"] = round(agg["roc_auc"]["mean"] - base_roc, 4) if base_roc is not None else None
            agg["baseline_fpr_10seed"] = base_fpr
            results_5c[cohort][mname] = agg

    for cohort in LOG1P_11SI_COHORTS:
        print(f"  log1p 11_si: {cohort}", flush=True)
        df_tr = load_split(cohort, "train")
        df_va = load_split(cohort, "val")
        df_te = load_split(cohort, "test")
        X_tr_raw = df_tr[FEATURES_11].to_numpy(dtype=np.float64)
        X_va_raw = df_va[FEATURES_11].to_numpy(dtype=np.float64)
        X_te_raw = df_te[FEATURES_11].to_numpy(dtype=np.float64)
        y_tr = df_tr["label"].to_numpy(dtype=int)
        y_va = df_va["label"].to_numpy(dtype=int)
        y_te = df_te["label"].to_numpy(dtype=int)

        Xtr_plain, Xva_plain, Xte_plain = _transform_log1p(X_tr_raw, X_va_raw, X_te_raw, apply_standard=False)
        Xtr_std, Xva_std, Xte_std = _transform_log1p(X_tr_raw, X_va_raw, X_te_raw, apply_standard=True)
        results_11si[cohort] = {}
        for mname in LOG1P_MODELS:
            slist = [LOG1P_SEEDS[0]] if mname in DETERMINISTIC_MODELS else LOG1P_SEEDS
            use_std = needs_scaling(mname)
            Xs, Xv, Xt = (Xtr_std, Xva_std, Xte_std) if use_std else (Xtr_plain, Xva_plain, Xte_plain)
            per_seed = []
            for s in slist:
                clf, _ = fit_unified_model(mname, Xs, y_tr, Xv, y_va, seed=s)
                yp, ypr, raw = predict_unified(clf, mname, Xt)
                per_seed.append(compute_classification_metrics(y_te, yp, ypr, raw_score=raw))
            agg = _agg(per_seed, mkeys)
            base_m = pb.get(cohort, {}).get("11_si", {}).get(mname, {})
            base_mcc = base_m.get("mcc", {}).get("mean")
            base_roc = base_m.get("roc_auc", {}).get("mean")
            agg["preprocessing"] = "log1p+StandardScaler(train)" if use_std else "log1p"
            agg["baseline_mcc_10seed"] = base_mcc
            agg["delta_mcc_vs_baseline"] = round(agg["mcc"]["mean"] - base_mcc, 4) if base_mcc is not None else None
            agg["baseline_roc_auc_10seed"] = base_roc
            agg["delta_roc_auc_vs_baseline"] = round(agg["roc_auc"]["mean"] - base_roc, 4) if base_roc is not None else None
            results_11si[cohort][mname] = agg

    deltas_all = []
    deltas_svm_mlp = []
    deltas_trees = []
    for coh, mdict in results_5c.items():
        for m, v in mdict.items():
            d = v["delta_mcc_vs_baseline"]
            if d is not None:
                deltas_all.append(d)
                if m in ("svm", "mlp"):
                    deltas_svm_mlp.append(d)
                else:
                    deltas_trees.append(d)

    summary = {
        "n_cells_5core": len(deltas_all),
        "mean_mcc_log1p_5core": round(float(np.mean([results_5c[c][m]["mcc"]["mean"] for c in results_5c for m in results_5c[c]])), 4),
        "mean_mcc_baseline_5core": round(float(np.mean([results_5c[c][m]["baseline_mcc_10seed"] for c in results_5c for m in results_5c[c]])), 4),
        "mean_delta_mcc_all": round(float(np.mean(deltas_all)), 4),
        "mean_delta_mcc_trees": round(float(np.mean(deltas_trees)), 4),
        "mean_delta_mcc_svm_mlp": round(float(np.mean(deltas_svm_mlp)), 4),
        "median_delta_mcc_all": round(float(np.median(deltas_all)), 4),
        "n_improved_gt_005": int(sum(1 for d in deltas_all if d > 0.05)),
        "n_worsened_lt_m005": int(sum(1 for d in deltas_all if d < -0.05)),
    }

    return {
        "seeds": LOG1P_SEEDS,
        "models": LOG1P_MODELS,
        "cohorts_5core": LOG1P_COHORTS,
        "cohorts_11si": LOG1P_11SI_COHORTS,
        "negative_value_check": neg_count_check,
        "summary_5core": summary,
        "results_5core": results_5c,
        "results_11si": results_11si,
    }


def main() -> None:
    t0 = time.time()
    out = {
        "task": "Task 5: log1p scaling baseline and DoS/DDoS stratified IP-cluster CIs",
        "dos_cluster_cis": run_dos_cluster_cis(),
        "log1p_baseline": run_log1p_baseline(),
        "runtime_s": round(time.time() - t0, 1),
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_PATH, "w") as f:
        json.dump(out, f, indent=2)
    print(f"\nSaved {OUT_PATH} in {out['runtime_s']}s")
    print("log1p summary:", json.dumps(out["log1p_baseline"]["summary_5core"], indent=2))


if __name__ == "__main__":
    main()
