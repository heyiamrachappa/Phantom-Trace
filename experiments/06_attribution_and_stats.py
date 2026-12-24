#!/usr/bin/env python3
"""E8 & Unified Statistics: Kish N_eff, Worst-IP tails, Hierarchical/Cluster Bootstrap CIs,
Deduplicated McNemar Tests (5_core & 11_si), IP Wilcoxon, Feature Shift, & Importance Stability.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.metrics import roc_auc_score

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.features import FEATURES_11, FEATURES_5_CORE
from src.loaders import load_split
from src.metrics import (
    feature_shift_diagnostics,
    kish_effective_sample_size,
    mcnemar_test,
    pooled_multiseed_bootstrap_cis,
)
from src.models import DETERMINISTIC_MODELS, MODELS, SEEDS, fit_unified_model, needs_scaling, predict_unified, scale_features
from src.stats import holm_bonferroni, paired_cluster_wilcoxon, paired_cluster_wilcoxon_split, worst_cluster_performance

RESULTS_DIR = ROOT / "results"
PRED_DIR = RESULTS_DIR / "predictions"

STAT_COHORTS = [
    "time_wise", "time_wise_ip_disjoint", "host_wise", "host_wise_balanced",
    "unsw_to_cic", "cic_to_unsw", "cic17_to_cic18", "unsw_to_ton",
    "hikari_21_to_22_longitudinal", "cic17_to_hikari21", "unsw_to_hikari21", "hikari21_to_cic17", "lodo_to_hikari21",
]
PAIRWISE_COMPARISONS = [
    ("random_forest", "xgboost"),
    ("xgboost", "catboost"),
    ("catboost", "svm"),
    ("catboost", "ft_transformer"),
    ("xgboost", "isolation_forest"),
    ("catboost", "mlp"),
]


def main() -> None:
    t0 = time.time()
    out = {
        "cluster_audits": {},
        "bootstrap_cis_95": {},
        "dedup_bootstrap_cis_95": {},
        "dedup_mcnemar_pairwise": {},
        "host_wilcoxon": {},
        "host_wilcoxon_split": {},
        "worst_cluster_tails": {},
        "feature_shift_diagnostics": {},
        "probability_collapse_diagnostics": {},
    }

    for cohort in STAT_COHORTS:
        pdir = PRED_DIR / cohort / "5_core"
        if not pdir.exists():
            continue
        df_te = load_split(cohort, "test")
        y_te = df_te["label"].to_numpy(dtype=int)

        id_path = ROOT / "splits" / cohort / "test_ids.parquet"
        cluster_ids = None
        if id_path.exists():
            idd = pd.read_parquet(id_path)
            if "IPV4_SRC_ADDR" in idd.columns:
                cluster_ids = idd["IPV4_SRC_ADDR"].astype(str).to_numpy()
            elif "Src IP" in idd.columns:
                cluster_ids = idd["Src IP"].astype(str).to_numpy()

        # Deduplication masks under BOTH 5_core & 11_si
        uniq_5_idx = df_te.drop_duplicates(subset=FEATURES_5_CORE, keep="first").index.to_numpy()
        uniq_11_idx = df_te.drop_duplicates(subset=FEATURES_11, keep="first").index.to_numpy()

        # Pattern-hash buckets for pattern-cluster bootstrap when IPs are unavailable (unsw_to_cic, cic17_to_cic18)
        pattern_ids = pd.util.hash_pandas_object(df_te[FEATURES_5_CORE], index=False).to_numpy() if cluster_ids is None else cluster_ids

        out["cluster_audits"][cohort] = {
            "n_total": int(len(df_te)),
            "n_unique_5core": int(len(uniq_5_idx)),
            "n_unique_11si": int(len(uniq_11_idx)),
            "ip_cluster_stats": kish_effective_sample_size(cluster_ids) if cluster_ids is not None else None,
            "pattern_cluster_stats": kish_effective_sample_size(pattern_ids),
        }

        out["bootstrap_cis_95"][cohort] = {}
        out["dedup_bootstrap_cis_95"][cohort] = {}
        out["worst_cluster_tails"][cohort] = {}

        preds_seed42 = {}
        for mname in MODELS:
            slist = [SEEDS[0]] if mname in DETERMINISTIC_MODELS else SEEDS
            preds = []
            for s in slist:
                dfp = pd.read_parquet(pdir / f"{mname}_seed{s}.parquet")
                preds.append(dfp["y_pred"].to_numpy(dtype=int))
            preds_seed42[mname] = preds[0]

            # IP cluster bootstrap where IPs exist; stratified flow bootstrap elsewhere
            ci_main = pooled_multiseed_bootstrap_cis(
                y_te, preds, n_boot=1000, cluster_ids=cluster_ids, seed=42
            )
            ci_dedup = pooled_multiseed_bootstrap_cis(
                y_te[uniq_5_idx], [p[uniq_5_idx] for p in preds], n_boot=1000, cluster_ids=None, seed=42
            )
            out["bootstrap_cis_95"][cohort][mname] = ci_main
            out["dedup_bootstrap_cis_95"][cohort][mname] = ci_dedup
            if cluster_ids is not None:
                out["worst_cluster_tails"][cohort][mname] = worst_cluster_performance(y_te, preds[0], cluster_ids)

        # Deduplicated McNemar + Holm-Bonferroni
        raw_p_5, raw_p_11 = [], []
        pair_keys = []
        res_5, res_11 = {}, {}
        for ma, mb in PAIRWISE_COMPARISONS:
            pk = f"{ma}_vs_{mb}"
            pair_keys.append(pk)
            r5 = mcnemar_test(y_te[uniq_5_idx], preds_seed42[ma][uniq_5_idx], preds_seed42[mb][uniq_5_idx])
            r5["n_unique"] = int(len(uniq_5_idx))
            r11 = mcnemar_test(y_te[uniq_11_idx], preds_seed42[ma][uniq_11_idx], preds_seed42[mb][uniq_11_idx])
            r11["n_unique"] = int(len(uniq_11_idx))
            res_5[pk] = r5
            res_11[pk] = r11
            raw_p_5.append(r5["p_value"])
            raw_p_11.append(r11["p_value"])

        adj5 = holm_bonferroni(raw_p_5)
        adj11 = holm_bonferroni(raw_p_11)
        for pk, p5, p11 in zip(pair_keys, adj5, adj11):
            res_5[pk]["p_holm"] = p5
            res_5[pk]["significant_005"] = p5 < 0.05
            res_11[pk]["p_holm"] = p11
            res_11[pk]["significant_005"] = p11 < 0.05
        out["dedup_mcnemar_pairwise"][cohort] = {"5_core_dedup": res_5, "11_si_dedup": res_11}

        if cluster_ids is not None:
            pw_list, pvals_w = [], []
            w_res, w_split = {}, {}
            for ma, mb in PAIRWISE_COMPARISONS:
                pk = f"{ma}_vs_{mb}"
                w = paired_cluster_wilcoxon(y_te, preds_seed42[ma], preds_seed42[mb], cluster_ids)
                w_res[pk] = w
                w_split[pk] = paired_cluster_wilcoxon_split(y_te, preds_seed42[ma], preds_seed42[mb], cluster_ids)
                pw_list.append(pk)
                pvals_w.append(w["p_value"])
            for pk, ph in zip(pw_list, holm_bonferroni(pvals_w)):
                w_res[pk]["p_holm"] = ph
                w_res[pk]["significant_005"] = ph < 0.05
            out["host_wilcoxon"][cohort] = w_res
            out["host_wilcoxon_split"][cohort] = w_split

        print(f"Completed stats for cohort: {cohort}")

    # Feature shift & MLP probability collapse diagnostics (including independent Keio HIKARI-2021/2022)
    for direction in ["unsw_to_cic", "cic_to_unsw", "cic17_to_cic18", "unsw_to_ton", "cic17_to_hikari21", "hikari_21_to_22_longitudinal"]:
        df_tr = load_split(direction, "train")
        df_te = load_split(direction, "test")
        out["feature_shift_diagnostics"][direction] = feature_shift_diagnostics(
            df_tr[FEATURES_11].to_numpy(), df_te[FEATURES_11].to_numpy(), FEATURES_11
        )
        out["probability_collapse_diagnostics"][direction] = {}
        for sch in ["5_core", "11_si"]:
            pfile = PRED_DIR / direction / sch / f"mlp_seed{SEEDS[0]}.parquet"
            if pfile.exists():
                probs = pd.read_parquet(pfile)["y_prob"].to_numpy()
                qs = np.quantile(probs, [0.05, 0.25, 0.50, 0.75, 0.95])
                out["probability_collapse_diagnostics"][direction][sch] = {
                    "p05": float(qs[0]), "p25": float(qs[1]), "p50": float(qs[2]),
                    "p75": float(qs[3]), "p95": float(qs[4]),
                    "frac_below_1e-6": float(np.mean(probs < 1e-6)),
                    "frac_below_1e-12": float(np.mean(probs < 1e-12)),
                }

    out_path = RESULTS_DIR / "metrics" / "v4_statistics_and_shift.json"
    with open(out_path, "w") as f:
        json.dump(out, f, indent=2)

    # E8: Cross-Domain Feature Attribution Stability (XGBoost & MLP across Recon cohorts)
    imp_out = {"per_cohort": {}, "cross_cohort_rank_corr": {}}
    rng = np.random.default_rng(42)
    imp_cohorts = ["time_wise", "host_wise_balanced", "unsw_to_cic", "cic_to_unsw", "cic17_to_cic18", "unsw_to_ton", "cic17_to_hikari21", "hikari_21_to_22_longitudinal"]
    vectors_xgb, vectors_mlp = {}, {}
    for cohort in imp_cohorts:
        df_tr = load_split(cohort, "train")
        df_va = load_split(cohort, "val")
        df_te = load_split(cohort, "test")
        # Subsample up to 40,000 test rows deterministically for quick 5-repeat permutation attribution
        sub_i = rng.choice(len(df_te), size=min(40000, len(df_te)), replace=False)
        df_sub = df_te.iloc[sub_i]

        Xtr = df_tr[FEATURES_5_CORE].to_numpy()
        ytr = df_tr["label"].to_numpy()
        Xva = df_va[FEATURES_5_CORE].to_numpy()
        yva = df_va["label"].to_numpy()
        Xte = df_sub[FEATURES_5_CORE].to_numpy()
        yte = df_sub["label"].to_numpy()
        Xtr_s, Xva_s, Xte_s, _ = scale_features(Xtr, Xva, Xte)

        imp_out["per_cohort"][cohort] = {}
        for mname, Xtr_in, Xva_in, Xte_in in [
            ("xgboost", Xtr, Xva, Xte),
            ("catboost", Xtr, Xva, Xte),
            ("mlp", Xtr_s, Xva_s, Xte_s),
        ]:
            clf, _ = fit_unified_model(mname, Xtr_in, ytr, Xva_in, yva, seed=42)
            _, base_p, _ = predict_unified(clf, mname, Xte_in)
            base_roc = float(roc_auc_score(yte, base_p))

            tgains = None
            if hasattr(clf, "feature_importances_"):
                raw_g = np.asarray(clf.feature_importances_, dtype=np.float64)
                tgains = raw_g / max(raw_g.sum(), 1e-12)

            rows_f = []
            vec_perm = []
            for j, fname in enumerate(FEATURES_5_CORE):
                drops = []
                X_perm = Xte_in.copy()
                for _ in range(5):
                    X_perm[:, j] = rng.permutation(Xte_in[:, j])
                    _, pp, _ = predict_unified(clf, mname, X_perm)
                    drops.append(base_roc - float(roc_auc_score(yte, pp)))
                mean_d = float(np.mean(drops))
                vec_perm.append(mean_d)
                rows_f.append({
                    "feature": fname,
                    "perm_roc_mean": round(mean_d, 5),
                    "perm_roc_std": round(float(np.std(drops)), 5),
                    "tree_gain_norm": round(float(tgains[j]), 4) if tgains is not None else None,
                })
            imp_out["per_cohort"][cohort][mname] = sorted(rows_f, key=lambda d: d["perm_roc_mean"], reverse=True)
            if mname == "xgboost":
                vectors_xgb[cohort] = vec_perm
            elif mname == "mlp":
                vectors_mlp[cohort] = vec_perm

    # Compute pairwise Spearman correlations of feature importance vectors vs time_wise baseline
    for model_tag, vecs in [("xgboost", vectors_xgb), ("mlp", vectors_mlp)]:
        imp_out["cross_cohort_rank_corr"][model_tag] = {}
        ref_v = vecs["time_wise"]
        for c in imp_cohorts:
            if c != "time_wise":
                rho, p = spearmanr(ref_v, vecs[c])
                imp_out["cross_cohort_rank_corr"][model_tag][f"time_wise_vs_{c}"] = {
                    "spearman_rho": round(float(rho), 4),
                    "p_value": round(float(p), 4),
                }

    imp_path = RESULTS_DIR / "shap" / "v4_importance.json"
    imp_path.parent.mkdir(parents=True, exist_ok=True)
    with open(imp_path, "w") as f:
        json.dump(imp_out, f, indent=2)
    print(f"Saved stats + E8 attribution stability ({time.time() - t0:.1f}s)")


if __name__ == "__main__":
    main()
