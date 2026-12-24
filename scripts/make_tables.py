#!/usr/bin/env python3
"""Regenerate all PhantomTrace V5 Paper Tables (CSV + Markdown) dynamically from results/."""

from __future__ import annotations

import json
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RESULTS_DIR = ROOT / "results"
TABLES_DIR = RESULTS_DIR / "tables"

MODEL_ORDER = [
    "random_forest",
    "xgboost",
    "lightgbm",
    "catboost",
    "svm",
    "isolation_forest",
    "mlp",
    "autoencoder",
    "ft_transformer",
]

MODEL_LABELS = {
    "random_forest": "Random Forest",
    "xgboost": "XGBoost",
    "lightgbm": "LightGBM",
    "catboost": "CatBoost",
    "svm": "SVM (RBF+Platt)",
    "isolation_forest": "Isolation Forest",
    "mlp": "MLP",
    "autoencoder": "Autoencoder",
    "ft_transformer": "FT-Transformer",
}


def _load(rel: str) -> dict:
    p = RESULTS_DIR / rel
    if not p.exists():
        raise FileNotFoundError(f"Missing artifact: {p}")
    with open(p) as f:
        return json.load(f)


def _fmt(v: float | None, dec: int = 4) -> str:
    if v is None:
        return "—"
    return f"{v:.{dec}f}"


def _fmt_ms(d: dict, dec: int = 4, is_det: bool = False) -> str:
    if d.get("mean") is None:
        return "—"
    if is_det:
        return f"{d['mean']:.{dec}f} (det.)"
    return f"{d['mean']:.{dec}f} ± {d['std']:.{dec}f}"


def _df_to_md(df: pd.DataFrame) -> str:
    cols = [str(c) for c in df.columns]
    lines = ["| " + " | ".join(cols) + " |", "| " + " | ".join("---" for _ in cols) + " |"]
    for _, row in df.iterrows():
        lines.append("| " + " | ".join(str(row[c]) for c in df.columns) + " |")
    return "\n".join(lines)


def _write_table(name: str, df: pd.DataFrame, md_sections: list[str], title: str) -> None:
    df.to_csv(TABLES_DIR / f"{name}.csv", index=False)
    md_sections.append(f"### {title}\n\n{_df_to_md(df)}\n")


def make_all_tables() -> list[str]:
    TABLES_DIR.mkdir(parents=True, exist_ok=True)
    splits = _load("v4_splits_report.json")
    prim = _load("metrics/primary_benchmark.json")
    dos = _load("metrics/dos_cross_dataset.json")
    oper = _load("metrics/operational_prevalence.json")
    unit_dedup = _load("ablation/unit_cleaning_dedup.json")
    cal_adapt = _load("calibration/v4_calibration_adaptation.json")
    psri = _load("metrics/psri_loco_validation.json")
    stats = _load("metrics/v4_statistics_and_shift.json")
    imp = _load("shap/v4_importance.json")
    forensic = _load("ablation/v5_forensic_ablations.json") if (RESULTS_DIR / "ablation/v5_forensic_ablations.json").exists() else {}

    md = ["# PhantomTrace Regenerated Paper Tables (Derived from `results/`)\n"]

    # Table 1: All 28 Split Configurations with Actual IPs, Kish N_eff, Dup% & Train-Test Overlap
    ov_map = forensic.get("a3_lotdo_and_psri_diagnostics", {}).get("split_duplicate_overlap_28", {})
    t1_rows = []
    for cname, r in splits.items():
        te = r["test"]
        tr = r["train"]
        pi = te["prevalence"]
        all_pos = (2.0 * pi) / (1.0 + pi) if pi > 0 else 0.0
        cs = te.get("cluster_stats", {})
        neff = f"{cs['kish_n_eff']:.2f} ({cs['n_clusters']} IPs)" if cs else "N/A (no IP)"
        iso = (
            f"Gap {r['temporal_gap_hours']}h; IP ovlp={r['ip_overlap_tr_te']}" if "temporal_gap_hours" in r
            else f"0 IP overlap ({r['ip_counts']['train_ips']}/{r['ip_counts']['val_ips']}/{r['ip_counts']['test_ips']} IPs)" if "ip_counts" in r
            else "Wed→Fri gap (CIC DoS)" if cname == "dos_time_wise"
            else "LODO (3→1)" if cname.startswith("lodo_")
            else "LODO (4→Keio)" if cname == "lodo_to_hikari21"
            else "Cross-corpus"
        )
        t1_rows.append({
            "Cohort": cname,
            "Train N (π)": f"{tr['total']:,} ({tr['prevalence']:.3f})",
            "Val N (π)": f"{r['val']['total']:,} ({r['val']['prevalence']:.3f})",
            "Test N (π)": f"{te['total']:,} ({pi:.3f})",
            "Dup% (Tr/Te)": f"{tr['dup_pct_11']:.1f}% / {te['dup_pct_11']:.1f}%",
            "Te∈Tr% (5c)": f"{ov_map[cname]['test_in_train_exact_overlap_pct_5core']:.1f}%" if cname in ov_map else "—",
            "Test Kish N_eff": neff,
            "All-Pos F1": _fmt(all_pos, 4),
            "Isolation Structure": iso,
        })
    _write_table("table_01_splits", pd.DataFrame(t1_rows), md, "Table 1: Complete 28-Cohort V5 Split, HIKARI & Cluster Integrity Audit")

    # Table 2: Canonical SI Feature Mapping across all 5 Public Corpora (observed empirically)
    schema_specs = [
        ("flow_duration", "Yes", "Flow Duration × 10^-6", "Flow Duration × 10^-6", "dur (s) [97.5%]", "FLOW_DURATION_MS × 10^-3 [6.9% wrap; 93.1% 0]", "s / Timedelta [92.3% / 87.5%]"),
        ("flow_packet_count", "Yes", "Tot Fwd+Bwd Pkts", "Tot Fwd+Bwd Pkts", "spkts + dpkts [100%]", "IN_PKTS + OUT_PKTS [100%]", "fwd+bwd_pkts [100% / 100%]"),
        ("flow_bytes", "Yes", "TotLen Fwd+Bwd [62.2%]", "TotLen Fwd+Bwd [69.4%]", "sbytes + dbytes [100%]", "IN_BYTES + OUT_BYTES [100%]", "fwd+bwd_len [88.0% / 41.1%]"),
        ("flow_size_mean", "Yes", "Pkt Len Mean [62.2%]", "Pkt Len Mean [69.4%]", "bytes / pkts [100%]", "bytes / pkts [100%]", "pkt_size_mean [88.0% / 41.1%]"),
        ("flow_interval_mean", "Yes", "Flow IAT Mean × 10^-6", "Flow IAT Mean × 10^-6", "0.5(sint+dint)×10^-3 [99.7%]", "Derived: dur/pkts [6.9%]", "flow_iat.avg×10^-6 [92.3% / 87.5%]"),
        ("flow_size_var", "No", "Pkt Len Var [59.9%]", "Pkt Len Var [68.2%]", "0.0 (absent)", "0.0 (absent)", "pkt_size_std^2 [80.7% / 33.9%]"),
        ("flow_interval_var", "No", "(IAT Std × 10^-6)^2", "(IAT Std × 10^-6)^2", "0.0 (absent)", "0.0 (absent)", "(flow_iat.std×10^-6)^2 [74.8% / 73.4%]"),
        ("flow_fin_ratio", "No", "FIN / pkts [18.6%]", "FIN / pkts [0.6%]", "0.0 (absent)", "0.0 (aggregate mask)", "FIN/pkts [54.3% / 64.7%]"),
        ("flow_syn_ratio", "No", "SYN / pkts [55.3%]", "SYN / pkts [6.5%]", "1[state∈{SYN..}]=0%", "0.0 (aggregate mask)", "SYN/pkts [66.1% / 91.7%]"),
        ("flow_rst_ratio", "No", "RST / pkts [40.8%]", "RST / pkts [19.9%]", "1[state∈{RST..}] [0.05%]", "0.0 (aggregate mask)", "RST/pkts [54.9% / 18.1%]"),
        ("flow_ack_ratio", "No", "ACK / pkts [57.7%]", "ACK / pkts [20.7%]", "0.0 (absent)", "0.0 (aggregate mask)", "ACK/pkts [63.6% / 80.4%]"),
    ]
    _write_table(
        "table_02_schema",
        pd.DataFrame(schema_specs, columns=["Feature", "5-Core", "CIC-IDS-2017", "CSE-CIC-IDS2018", "UNSW-NB15", "NF-ToN-IoT-v2", "HIKARI-21 / HIKARI-22"]),
        md,
        "Table 2: Canonical 11-Feature SI Schema & Empirical Support Across All 5 Public Corpora",
    )

    # Table 3: Primary 5-Core Benchmark across Recon + Controls + LODO (mean +- SD over 10 seeds)
    t3_rows = []
    for cohort, sdict in prim["results"].items():
        ref = prim["all_positive_reference"][cohort]
        for m in MODEL_ORDER:
            d = sdict["5_core"][m]
            t3_rows.append({
                "Cohort": cohort,
                "Model": MODEL_LABELS[m],
                "F1 (mean ± SD)": _fmt_ms(d["f1"], 4, is_det=d.get("solver_deterministic", False)),
                "MCC": _fmt(d["mcc"]["mean"], 4),
                "BA": _fmt(d["balanced_accuracy"]["mean"], 4),
                "ROC-AUC": _fmt(d["roc_auc"]["mean"], 4),
                "PR-AUC": _fmt(d["pr_auc"]["mean"], 4),
                "FPR": _fmt(d["fpr"]["mean"], 4),
                "ECE": _fmt(d["ece"]["mean"], 4),
            })
        t3_rows.append({
            "Cohort": cohort, "Model": "All-Positive Ref", "F1 (mean ± SD)": _fmt(ref["f1"], 4),
            "MCC": "0.0000", "BA": "0.5000", "ROC-AUC": "0.5000", "PR-AUC": _fmt(ref["pr_auc"], 4), "FPR": "1.0000", "ECE": "—",
        })
    _write_table("table_03_recon_and_lodo", pd.DataFrame(t3_rows), md, "Table 3: Unified Benchmark Across All 20 Reconnaissance, Temporal/Host, HIKARI & LODO Cohorts (5_core)")

    # Table 4: Schema Sensitivity (5_core vs 11_si)
    t4_rows = []
    for cohort, sdict in prim["results"].items():
        if "11_si" not in sdict:
            continue
        for m in MODEL_ORDER:
            d5, d11 = sdict["5_core"][m], sdict["11_si"][m]
            t4_rows.append({
                "Cohort": cohort,
                "Model": MODEL_LABELS[m],
                "5-Core F1": _fmt(d5["f1"]["mean"], 4),
                "11-SI F1": _fmt(d11["f1"]["mean"], 4),
                "5-Core MCC": _fmt(d5["mcc"]["mean"], 4),
                "11-SI MCC": _fmt(d11["mcc"]["mean"], 4),
                "ΔMCC": f"{d11['mcc']['mean'] - d5['mcc']['mean']:+.4f}",
                "5-Core ROC": _fmt(d5["roc_auc"]["mean"], 4),
                "11-SI ROC": _fmt(d11["roc_auc"]["mean"], 4),
            })
    _write_table("table_04_schema_sensitivity", pd.DataFrame(t4_rows), md, "Table 4: Common-Support 5-Core vs Zero-Imputed 11-SI Schema Sensitivity")

    # Table 5: Cluster Audits, Worst-IP Tails, CIs & Dedup McNemar
    t5_rows = []
    for cohort, cis in stats["bootstrap_cis_95"].items():
        ca = stats["cluster_audits"][cohort]
        neff = ca["ip_cluster_stats"]["kish_n_eff"] if ca["ip_cluster_stats"] else ca["pattern_cluster_stats"]["kish_n_eff"]
        for m in MODEL_ORDER:
            if m not in cis:
                continue
            ci = cis[m]
            dci = stats["dedup_bootstrap_cis_95"][cohort][m]
            wt = stats["worst_cluster_tails"].get(cohort, {}).get(m, {})
            t5_rows.append({
                "Cohort": cohort,
                "N_eff": neff,
                "Model": MODEL_LABELS[m],
                "Cluster/Flow MCC 95% CI": f"[{ci['mcc_ci95'][0]:+.4f}, {ci['mcc_ci95'][1]:+.4f}]",
                "Unique-5Core MCC 95% CI": f"[{dci['mcc_ci95'][0]:+.4f}, {dci['mcc_ci95'][1]:+.4f}]",
                "Worst-IP Recall": _fmt(wt.get("worst_cluster_recall"), 4),
                "Worst-IP FPR": _fmt(wt.get("worst_cluster_fpr"), 4),
            })
    _write_table("table_05_cluster_and_uncertainty", pd.DataFrame(t5_rows), md, "Table 5: Cluster-Aware Bootstrap CIs, Deduplicated CIs & Worst-IP Tails")

    t5b_rows = []
    for cohort, mdic in stats["dedup_mcnemar_pairwise"].items():
        for pair, r5 in mdic["5_core_dedup"].items():
            w = stats["host_wilcoxon"].get(cohort, {}).get(pair)
            ws = stats.get("host_wilcoxon_split", {}).get(cohort, {}).get(pair, {})
            wb = ws.get("benign_ip_fpr", {})
            wa = ws.get("attack_ip_recall", {})
            wstr = f"W={w['wilcoxon_stat']:.1f} (p={w['p_holm']:.2e})" if w else "N/A"
            wb_str = f"n={wb['n_clusters']} (p={wb['p_value']:.2e})" if wb.get("p_value") is not None else f"n={wb.get('n_clusters', 0)}"
            wa_str = f"n={wa['n_clusters']} (p={wa['p_value']:.2e})" if wa.get("p_value") is not None else f"n={wa.get('n_clusters', 0)}"
            t5b_rows.append({
                "Cohort": cohort,
                "Model Pair": pair,
                "Uniq 5-Core": r5["n_unique"],
                "Dedup χ²": f"{r5['chi2']:.2f}",
                "p_Holm": f"{r5['p_holm']:.2e}",
                "Sig (0.05)": str(r5["significant_005"]),
                "Cluster Wilcoxon": wstr,
                "Benign-IP FPR Wilc": wb_str,
                "Attack-IP Rec Wilc": wa_str,
            })
    _write_table("table_05b_mcnemar_wilcoxon", pd.DataFrame(t5b_rows), md, "Table 5b: Deduplicated Holm-McNemar & Split Benign/Attack Cluster Wilcoxon Tests")

    # Table 6: Operational 20-Draw Low Prevalence (0.1%..10%) & Fixed-FPR Recall
    t6_rows = []
    for cohort, pdict in oper["results"].items():
        for pk, obj in pdict.items():
            for m in MODEL_ORDER:
                d = obj["models"][m]
                t6_rows.append({
                    "Cohort": cohort,
                    "Prev": pk.replace("prev_", ""),
                    "Model": MODEL_LABELS[m],
                    "F1 (mean±SD)": f"{d['f1']['mean']:.4f} ± {d['f1']['std']:.4f}",
                    "MCC": _fmt(d["mcc"]["mean"], 4),
                    "FPR": _fmt(d["fpr"]["mean"], 4),
                    "Alerts/10k": f"{d['alerts_per_10k']['mean']:.1f}",
                    "P@1000": _fmt(d["precision_at_1000"]["mean"], 4),
                    "Rec@Src1%FPR": _fmt(d["fixed_src_1pct_fpr_recall"]["mean"], 4),
                    "ECE": _fmt(d["ece"]["mean"], 4),
                })
    _write_table("table_06_operational_20draw", pd.DataFrame(t6_rows), md, "Table 6: 20-Draw Operational Low-Prevalence Evaluation (0.1%–10%), Fixed-FPR Recall & ECE")

    # Table 7: DoS / DDoS Parity Benchmark
    t7_rows = []
    for cohort, sdict in dos["results"].items():
        ref = dos["all_positive_reference"][cohort]
        for m in MODEL_ORDER:
            d = sdict["5_core"][m]
            t7_rows.append({
                "Cohort": cohort,
                "All-Pos F1": _fmt(ref["f1"], 4),
                "Model": MODEL_LABELS[m],
                "F1 (mean ± SD)": _fmt_ms(d["f1"], 4, is_det=d.get("solver_deterministic", False)),
                "MCC": _fmt(d["mcc"]["mean"], 4),
                "BA": _fmt(d["balanced_accuracy"]["mean"], 4),
                "ROC-AUC": _fmt(d["roc_auc"]["mean"], 4),
                "FPR": _fmt(d["fpr"]["mean"], 4),
                "ECE": _fmt(d["ece"]["mean"], 4),
            })
    _write_table("table_07_dos_parity", pd.DataFrame(t7_rows), md, "Table 7: Unified 10-Seed DoS / DDoS Intra-Dataset & Cross-Dataset Generalization")

    # Table 8: PSRI LOTDO & Deduplicated Direction-Level Validation vs Baselines
    t8_rows = []
    cb = psri.get("dedup_5core_cohort_benchmark", psri.get("cohort_level_benchmark", {}))
    for det, mvals in sorted(psri["model_cohort_benchmark"].items(), key=lambda kv: kv[1]["fail_mcc_lt_02_auroc"], reverse=True):
        cvals = cb[det]
        t8_rows.append({
            "Shift Predictor / Baseline": det,
            "Obs AUROC (N_obs)": f"{mvals['fail_mcc_lt_02_auroc']:.4f} {mvals.get('auroc_ci95','')}",
            "ρ(Target MCC)": f"{mvals['spearman_mcc']:+.4f}",
            "ρ(MCC Drop)": f"{mvals['spearman_mcc_drop']:+.4f}",
            "ρ(ECE Increase)": f"{mvals['spearman_ece_inc']:+.4f}",
            "Dir AUROC (N_dir)": f"{cvals['fail_auroc']:.4f} {cvals.get('auroc_ci95','')}",
            "Dir ρ(Mean MCC)": f"{cvals['spearman_mean_mcc']:+.4f}",
            "AUSUC-MCC": _fmt(cvals.get("selective_aurc_mcc"), 4),
        })
    if "a3_lotdo_and_psri_diagnostics" in forensic:
        a3_ded = forensic["a3_lotdo_and_psri_diagnostics"]["lotdo_and_subset_auroc"]["dedup_cohorts_28"]["psri_pf_nor"]
        a3_pool = forensic["a3_lotdo_and_psri_diagnostics"]["lotdo_and_subset_auroc"]["pooled_351"]["psri_pf_nor"]
        t8_rows.insert(0, {
            "Shift Predictor / Baseline": "psri_pf_nor (prior-free)",
            "Obs AUROC (N_obs)": f"{a3_pool['auroc']:.4f} {a3_pool['ci95']}",
            "ρ(Target MCC)": f"{a3_pool['spearman_mcc']:+.4f}",
            "ρ(MCC Drop)": "—",
            "ρ(ECE Increase)": "—",
            "Dir AUROC (N_dir)": f"{a3_ded['auroc']:.4f} {a3_ded['ci95']}",
            "Dir ρ(Mean MCC)": f"{a3_ded['spearman_mcc']:+.4f}",
            "AUSUC-MCC": "—",
        })
    _write_table("table_08_psri_loco", pd.DataFrame(t8_rows), md, "Table 8: Deduplicated Direction-Level & Pooled PSRI Validation (incl. Prior-Free PSRI-PF)")

    if "a3_lotdo_and_psri_diagnostics" in forensic:
        lotdo_subs = forensic["a3_lotdo_and_psri_diagnostics"]["lotdo_and_subset_auroc"]
        t8b_rows = []
        sub_order = [
            "pooled_351", "dedup_cohorts_28", "non_hikari_279", "unseen_hikari_72",
            "lotdo_fold_cic17", "lotdo_fold_cic18", "lotdo_fold_ton", "lotdo_fold_unsw",
            "lotdo_fold_hikari21", "lotdo_fold_hikari22",
        ]
        for sn in sub_order:
            sdict = lotdo_subs[sn]
            meta = sdict["psri_pf_nor"]
            for mkey in ["psri_pf_nor", "psri_shift_nor", "psri_joint_nor", "baseline_mmd", "r_w1", "r_ood"]:
                v = sdict[mkey]
                t8b_rows.append({
                    "Subset / LOTDO Fold": sn,
                    "N (Fail/Pass)": f"{meta['n_obs']} ({meta['n_fail']}/{meta['n_pass']})",
                    "Predictor": mkey,
                    "AUROC": _fmt(v["auroc"], 4),
                    "95% Boot CI": f"[{v['ci95'][0]:.4f}, {v['ci95'][1]:.4f}]" if v["ci95"] else "Degenerate (<2)",
                    "AUPRC": _fmt(v["auprc"], 4),
                    "Spearman ρ(MCC)": f"{v['spearman_mcc']:+.4f}",
                })
        _write_table("table_08b_lotdo_per_fold", pd.DataFrame(t8b_rows), md, "Table 8b: Complete 6-Fold LOTDO Breakdown & Prior-Free PSRI Comparison")

    # Table 9: 8-Method Strictly Inductive Domain Adaptation & Calibration Trade-Offs
    t9_rows = []
    for cohort, cobj in cal_adapt["inductive_adaptation"].items():
        ref = cal_adapt["all_positive_reference"][cohort]
        for meth, mdict in cobj["methods"].items():
            for m, d in mdict.items():
                t9_rows.append({
                    "Cohort (AllPos F1)": f"{cohort} ({ref['f1']:.3f})",
                    "Method": meth,
                    "Model": MODEL_LABELS[m],
                    "MCC": f"{d['mcc']['mean']:+.4f}",
                    "F1": _fmt(d["f1"]["mean"], 4),
                    "ROC-AUC": _fmt(d["roc_auc"]["mean"], 4),
                    "FPR": _fmt(d["fpr"]["mean"], 4),
                    "Alerts/10k": f"{d['alerts_per_10k']['mean']:.1f}",
                    "ECE": _fmt(d["ece"]["mean"], 4),
                    "Extra": d.get("selected_method", "—"),
                })
                if meth == "coral" and "post_coral_quantile_matched" in d:
                    pq = d["post_coral_quantile_matched"]
                    t9_rows.append({
                        "Cohort (AllPos F1)": f"{cohort} ({ref['f1']:.3f})",
                        "Method": "coral+q_thresh",
                        "Model": MODEL_LABELS[m],
                        "MCC": f"{pq['mcc']['mean']:+.4f}",
                        "F1": _fmt(pq["f1"]["mean"], 4),
                        "ROC-AUC": _fmt(d["roc_auc"]["mean"], 4),
                        "FPR": _fmt(pq["fpr"]["mean"], 4),
                        "Alerts/10k": f"{pq['alerts_per_10k']['mean']:.1f}",
                        "ECE": _fmt(pq["ece"]["mean"], 4),
                        "Extra": "val-rank cutoff on target_adapt",
                    })
    _write_table("table_09_adaptation_8way", pd.DataFrame(t9_rows), md, "Table 9: Strictly Inductive Domain Adaptation & 3-Way PSRI Gating")

    if "a1_adaptation_decomposition" in forensic:
        pol_src = forensic["a1_adaptation_decomposition"]["portfolio_summary"]
        pol_rows = [{"Policy": k, **v} for k, v in pol_src.items()]
        _write_table("table_09b_policy_portfolio", pd.DataFrame(pol_rows), md, "Table 9b: 10-Policy 60-Cell Inductive Portfolio Utility (Incl. +Q Decomposition & Prior-Free PSRI)")
        cad = forensic["a1_adaptation_decomposition"]["cohort_avg_decomposition"]
        t9c_rows = []
        for coh, mdict in cad.items():
            for mk in ["none", "none+Q", "coral", "coral+Q"]:
                mv = mdict[mk]
                t9c_rows.append({
                    "Cohort": coh,
                    "Method": mk,
                    "6-Model Mean MCC": f"{mv['mcc']:+.4f}",
                    "Mean ROC-AUC": _fmt(mv["roc_auc"], 4),
                    "Mean FPR": _fmt(mv["fpr"], 4),
                    "Mean Alerts/10k": f"{mv['alerts_per_10k']:.1f}",
                    "Mean ECE": _fmt(mv["ece"], 4),
                })
        _write_table("table_09c_coral_decomposition", pd.DataFrame(t9c_rows), md, "Table 9c: Cohort-Level Adaptation Decomposition (None vs +Q Threshold vs CORAL vs CORAL+Q)")
    elif "policy_portfolio_summary" in cal_adapt:
        pol_rows = [{"Policy": k, **v} for k, v in cal_adapt["policy_portfolio_summary"].items()]
        _write_table("table_09b_policy_portfolio", pd.DataFrame(pol_rows), md, "Table 9b: Inductive Policy Portfolio Utility (Accept / CORAL+Q / Abstain)")

    # Table 10: Ablations (Raw vs Cleaned CIC, Units, k-Caps, 20-Draw Counterfactuals)
    t10_rows = []
    for cond_k, cond_lbl in [
        ("unsw_to_clean_cic_5core", f"Cleaned CIC (dup={unit_dedup['raw_vs_cleaned_cic']['cleaned_stats']['dup_pct_11si']:.2f}%)"),
        ("unsw_to_raw_cic_5core", f"Raw CIC (dup={unit_dedup['raw_vs_cleaned_cic']['raw_stats']['dup_pct_11si']:.2f}%)"),
    ]:
        for m, d in unit_dedup["raw_vs_cleaned_cic"][cond_k].items():
            t10_rows.append({"Audit": "Cleaning", "Condition": cond_lbl, "Model": MODEL_LABELS.get(m, m), "F1": _fmt(d["f1"]["mean"], 4), "MCC": f"{d['mcc']['mean']:+.4f}", "ROC": _fmt(d["roc_auc"]["mean"], 4), "FPR": _fmt(d["fpr"]["mean"], 4)})
    for uk, ulbl in [
        ("unsw_to_cic_si_11", "UNSW→CIC (11_si)"), ("unsw_to_cic_uncorrected_11", "UNSW→CIC (Uncorr. μs)"),
        ("cic_to_unsw_si_11", "CIC→UNSW (11_si)"), ("cic_to_unsw_uncorrected_11", "CIC→UNSW (Uncorr. μs)"),
    ]:
        for m, d in unit_dedup["unit_ablation"][uk].items():
            t10_rows.append({"Audit": "Units", "Condition": ulbl, "Model": MODEL_LABELS.get(m, m), "F1": _fmt(d["f1"]["mean"], 4), "MCC": f"{d['mcc']['mean']:+.4f}", "ROC": _fmt(d["roc_auc"]["mean"], 4), "FPR": _fmt(d["fpr"]["mean"], 4)})
    for cname, cobj in unit_dedup["controlled_prevalence"]["cells"].items():
        for m, d in cobj["models"].items():
            t10_rows.append({"Audit": "20-Draw 2x2", "Condition": f"{cname} (N={cobj['test_n']:,}, π={cobj['prevalence']:.4f})", "Model": MODEL_LABELS.get(m, m), "F1": f"{d['f1']['mean']:.4f}±{d['f1']['std']:.4f}", "MCC": f"{d['mcc']['mean']:+.4f}", "ROC": _fmt(d["roc_auc"]["mean"], 4), "FPR": _fmt(d["fpr"]["mean"], 4)})
    _write_table("table_10_ablations_synthesis", pd.DataFrame(t10_rows), md, "Table 10: Cleaning, Unit-Mismatch, and 20-Draw Prevalence-Duplicate Factorization")

    if "a2_ton_uint32_unwrap" in forensic:
        t10b_rows = []
        for coh, cobj in forensic["a2_ton_uint32_unwrap"].items():
            for m in MODEL_ORDER:
                mv = cobj["models"][m]
                r, u = mv["as_published"], mv["uint32_unwrapped"]
                t10b_rows.append({
                    "Cohort": coh,
                    "Unwrap Scope": "Both Sides" if cobj["unwrapped_both_sides"] else "Target Only",
                    "Model": MODEL_LABELS[m],
                    "Raw MCC": f"{r['mcc_mean']:+.4f}",
                    "Unwrapped MCC": f"{u['mcc_mean']:+.4f}",
                    "ΔMCC": f"{mv['delta_mcc']:+.4f}",
                    "Raw ROC-AUC": _fmt(r["roc_auc_mean"], 4),
                    "Unwrapped ROC-AUC": _fmt(u["roc_auc_mean"], 4),
                    "ΔROC-AUC": f"{mv['delta_roc_auc']:+.4f}",
                })
        _write_table("table_10b_ton_unwrap", pd.DataFrame(t10b_rows), md, "Table 10b: NF-ToN-IoT-v2 uint32 Duration Wraparound Unwrap Diagnostic (5_core, 10 Seeds)")

    # Table 11: Scale-Free Feature Shift & Cross-Cohort Importance Stability
    t11_rows = []
    for direction, flist in stats["feature_shift_diagnostics"].items():
        for r in flist[:6]:
            t11_rows.append({
                "Direction": direction,
                "Feature": r["feature"],
                "Src Mean ± SD": f"{r['src_mean']:.2f} ± {r['src_std']:.2f}",
                "Tgt Mean ± SD": f"{r['tgt_mean']:.2f} ± {r['tgt_std']:.2f}",
                "ECDF W1": _fmt(r["ecdf_w1"], 4),
                "OOD Tail": _fmt(r["ood_tail"], 4),
                "KS Stat": _fmt(r["ks_statistic"], 4),
                "Legacy Std W1": _fmt(r["wasserstein_standardized"], 4) if r["wasserstein_standardized"] is not None else "Undef (const)",
            })
    _write_table("table_11_shift_and_attribution", pd.DataFrame(t11_rows), md, "Table 11: Scale-Free Distribution Shift Diagnostics (ECDF-W1, OOD Tail, KS)")

    with open(TABLES_DIR / "PAPER_TABLES_V5.md", "w") as f:
        f.write("\n".join(md))

    return sorted(p.name for p in TABLES_DIR.glob("table_*.csv"))


if __name__ == "__main__":
    files = make_all_tables()
    print(f"Generated {len(files)} V5 tables -> {TABLES_DIR}")
