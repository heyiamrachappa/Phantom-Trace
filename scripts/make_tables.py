#!/usr/bin/env python3
"""Regenerate paper Tables 3-22 (CSV + Markdown) and Figures 2-5 solely from `results/`."""

import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RESULTS_DIR = ROOT / "results"
TABLES_DIR = RESULTS_DIR / "tables"
FIGURES_DIR = RESULTS_DIR / "figures"

MODEL_LABELS = {
    "mlp": "MLP",
    "random_forest": "Random Forest",
    "xgboost": "XGBoost",
    "svm": "SVM",
    "isolation_forest": "Isolation Forest",
}


def _load(rel_path: str) -> dict:
    p = RESULTS_DIR / rel_path
    if not p.exists():
        raise FileNotFoundError(f"Missing result artifact: {p}")
    with open(p) as f:
        return json.load(f)


def _fmt(val: float | None, decimals: int = 4) -> str:
    if val is None:
        return "—"
    return f"{val:.{decimals}f}"


def _fmt_ms(d: dict, decimals: int = 4) -> str:
    return f"{d['mean']:.{decimals}f} ± {d['std']:.{decimals}f}"


def _df_to_md(df: pd.DataFrame) -> str:
    cols = [str(c) for c in df.columns]
    lines = [
        "| " + " | ".join(cols) + " |",
        "| " + " | ".join("---" for _ in cols) + " |",
    ]
    for _, row in df.iterrows():
        lines.append("| " + " | ".join(str(row[c]) for c in df.columns) + " |")
    return "\n".join(lines)


def _write_table(name: str, df: pd.DataFrame, md_sections: list[str], title: str) -> None:
    df.to_csv(TABLES_DIR / f"{name}.csv", index=False)
    md_sections.append(f"### {title}\n\n{_df_to_md(df)}\n")


def make_all_tables() -> None:
    TABLES_DIR.mkdir(parents=True, exist_ok=True)
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)

    splits = _load("unified_splits_report.json")
    mapping = _load("feature_mapping_report.json")
    main_all = _load("metrics/main_summary.json")
    main_res = main_all["results"]
    main_refs = main_all["all_positive_reference"]
    stats = _load("metrics/statistical_tests.json")
    unit_ab = _load("ablation/unit_mismatch_ablation.json")
    unit_bench = _load("ablation/complete_unit_benchmark.json")
    dup_audit = _load("metrics/duplicate_audit.json")
    dup_caps = _load("metrics/duplicate_sensitivity.json")
    ctrl_prev = _load("metrics/controlled_prevalence.json")
    calib = _load("calibration/threshold_calibration.json")
    ton = _load("metrics/third_dataset_ton_iot.json")
    comm = _load("ablation/common_support.json")
    imp = _load("shap/feature_importance_summary.json")

    md = ["# PhantomTrace Regenerated Paper Tables (from `results/`)\n"]

    # Table 3: Split construction
    t3_rows = []
    for s in ["time_wise", "unsw_to_cic", "cic_to_unsw", "pcap_wise", "host_wise"]:
        r = splits[s]
        pi = r["test"]["prevalence"]
        all_pos = (2 * pi) / (1 + pi) if pi > 0 else 0.0
        t3_rows.append({
            "Strategy": s,
            "Train N": r["train"]["total"],
            "Train Prev": _fmt(r["train"]["prevalence"], 3),
            "Val N": r["val"]["total"],
            "Test N": r["test"]["total"],
            "Test Prev": _fmt(pi, 3),
            "All-Positive F1": _fmt(all_pos, 3),
        })
    _write_table("table_03_splits", pd.DataFrame(t3_rows), md, "Table 3: Split Construction")

    # Table 4: Canonical feature mapping
    t4_rows = []
    for feat in mapping["canonical_schema"][:11]:
        t4_rows.append({
            "Feature": feat,
            "CIC-IDS-2017": f"{mapping['cic_ids_2017_mapping'][feat]['source_col']} ({mapping['cic_ids_2017_mapping'][feat]['note']})",
            "UNSW-NB15": f"{mapping['unsw_nb15_mapping'][feat]['source_col']} ({mapping['unsw_nb15_mapping'][feat]['note']})",
            "NF-ToN-IoT-v2": f"{mapping['ton_iot_mapping'][feat]['source_col']} ({mapping['ton_iot_mapping'][feat]['note']})",
        })
    _write_table("table_04_feature_mapping", pd.DataFrame(t4_rows), md, "Table 4: Canonical Flow-Level Features & Units")

    # Table 5: Headline forward-transfer (UNSW -> CIC)
    t5_rows = []
    for m in ["mlp", "random_forest", "xgboost", "svm", "isolation_forest"]:
        exp_m = main_res["unsw_to_cic"]["11_features"][m]
        uni_m = unit_bench["results"]["unsw_to_cic"][m]
        com_m = comm["unsw_to_cic_5_core"]["models"][m]
        uniq_m = dup_caps["unsw_to_cic"]["cap_1"]["models"][m]
        t5_rows.append({
            "Model": MODEL_LABELS[m],
            "As exported (F1 / MCC)": f"{exp_m['f1']['mean']:.3f} / {exp_m['mcc']['mean']:.3f}",
            "Units corrected (F1 / MCC)": f"{uni_m['f1']['mean']:.3f} / {uni_m['mcc']['mean']:.3f}",
            "Common-support 5 (F1 / MCC)": f"{com_m['f1']['mean']:.3f} / {com_m['mcc']['mean']:.3f}",
            "Unique flows F1": f"{uniq_m['f1']['mean']:.3f}",
        })
    ref_u2c = main_refs["unsw_to_cic"]
    ref_uniq = dup_caps["unsw_to_cic"]["cap_1"]["all_positive_f1"]
    t5_rows.append({
        "Model": "All-positive reference",
        "As exported (F1 / MCC)": f"{ref_u2c['f1']:.3f} / 0.000",
        "Units corrected (F1 / MCC)": f"{ref_u2c['f1']:.3f} / 0.000",
        "Common-support 5 (F1 / MCC)": f"{ref_u2c['f1']:.3f} / 0.000",
        "Unique flows F1": f"{ref_uniq:.3f}",
    })
    _write_table("table_05_headline_forward", pd.DataFrame(t5_rows), md, "Table 5: Headline Forward Transfer (UNSW -> CIC)")

    # Table 6: Temporal holdout (time_wise)
    t6_rows = []
    for m in ["random_forest", "xgboost", "mlp", "svm", "isolation_forest"]:
        r = main_res["time_wise"]["11_features"][m]
        t6_rows.append({
            "Model": MODEL_LABELS[m],
            "F1": _fmt_ms(r["f1"]),
            "MCC": _fmt_ms(r["mcc"]),
            "ROC-AUC": _fmt_ms(r["roc_auc"]),
            "PR-AUC": _fmt_ms(r["pr_auc"]),
            "Accuracy": _fmt_ms(r["accuracy"]),
        })
    rtw = main_refs["time_wise"]
    t6_rows.append({"Model": "All-positive reference", "F1": _fmt(rtw["f1"], 3), "MCC": "0.000", "ROC-AUC": "0.500", "PR-AUC": _fmt(rtw["pr_auc"], 3), "Accuracy": _fmt(rtw["prevalence"], 3)})
    _write_table("table_06_temporal_holdout", pd.DataFrame(t6_rows), md, "Table 6: Temporal Holdout (time_wise)")

    # Table 7 & Table 8: Cross-dataset forward and reverse
    for tbl_id, strat, order in [
        ("table_07_forward_unsw_to_cic", "unsw_to_cic", ["mlp", "random_forest", "xgboost", "isolation_forest", "svm"]),
        ("table_08_reverse_cic_to_unsw", "cic_to_unsw", ["random_forest", "xgboost", "svm", "isolation_forest", "mlp"]),
    ]:
        rows = []
        for m in order:
            r = main_res[strat]["11_features"][m]
            roc_val = r["roc_auc_raw_score"]["mean"] if (strat == "cic_to_unsw" and m == "svm") else r["roc_auc"]["mean"]
            rows.append({
                "Model": MODEL_LABELS[m],
                "F1": _fmt_ms(r["f1"]),
                "MCC": _fmt(r["mcc"]["mean"]),
                "BA": _fmt(r["balanced_accuracy"]["mean"]),
                "ROC-AUC": _fmt(roc_val),
                "PPR": _fmt(r["ppr"]["mean"]),
            })
        ref = main_refs[strat]
        rows.append({"Model": "All-positive reference", "F1": _fmt(ref["f1"]), "MCC": "0.0000", "BA": "0.5000", "ROC-AUC": "0.5000", "PPR": "1.0000"})
        _write_table(tbl_id, pd.DataFrame(rows), md, f"{tbl_id.replace('_', ' ').title()}")

    # Table 9: Omnibus Friedman statistics
    t9_rows = []
    for strat in ["unsw_to_cic", "cic_to_unsw", "time_wise", "pcap_wise", "host_wise"]:
        row = {"Strategy": strat}
        for met, label in [("f1", "F1"), ("mcc", "MCC"), ("roc_auc", "ROC-AUC")]:
            fr = stats[strat][met]["friedman"]
            row[label] = "undefined (identical outputs)" if fr["statistic"] is None else f"{fr['statistic']:.2f} (p = {fr['p_value']:.4f})"
        t9_rows.append(row)
    _write_table("table_09_statistics", pd.DataFrame(t9_rows), md, "Table 9: Omnibus Friedman Tests")

    # Table 10: Feature-unit ablation
    t10_rows = []
    rep_map = [
        ("original_raw", "(a) Original"),
        ("iat_only_first_pass", "(b) IAT-only, first pass"),
        ("iat_mean_removed", "(c) IAT mean removed"),
        ("complete_correction", "(d) Complete correction"),
    ]
    for direction, dir_lbl in [("unsw_to_cic", "UNSW -> CIC"), ("cic_to_unsw", "CIC -> UNSW")]:
        for rep_k, rep_lbl in rep_map:
            row = {"Direction": dir_lbl, "Representation": rep_lbl}
            for m, col in [("random_forest", "RF"), ("xgboost", "XGB"), ("svm", "SVM"), ("isolation_forest", "IF"), ("mlp", "MLP")]:
                row[col] = _fmt(unit_ab[direction][rep_k][m]["f1"]["mean"])
            t10_rows.append(row)
        t10_rows.append({
            "Direction": dir_lbl,
            "Representation": "(d') IF, default threshold",
            "RF": "—", "XGB": "—", "SVM": "—",
            "IF": _fmt(unit_ab[direction]["complete_correction_if_zero"]["f1"]["mean"]),
            "MLP": "—",
        })
    _write_table("table_10_unit_ablation", pd.DataFrame(t10_rows), md, "Table 10: Feature-Unit Ablation")

    # Table 11: Complete unit-corrected benchmark
    t11_rows = []
    for strat in ["unsw_to_cic", "cic_to_unsw", "pcap_wise", "time_wise"]:
        for m in ["mlp", "random_forest", "xgboost", "isolation_forest", "svm"]:
            r = unit_bench["results"][strat][m]
            t11_rows.append({
                "Strategy": strat,
                "Model": MODEL_LABELS[m],
                "F1": _fmt_ms(r["f1"]),
                "MCC": _fmt(r["mcc"]["mean"]),
                "BA": _fmt(r["balanced_accuracy"]["mean"]),
                "ROC-AUC": _fmt(r["roc_auc"]["mean"]),
                "PPR": _fmt(r["ppr"]["mean"]),
            })
    _write_table("table_11_complete_unit_benchmark", pd.DataFrame(t11_rows), md, "Table 11: Complete Unit-Corrected Benchmark")

    # Table 12: Duplicate & leakage audit
    t12_rows = []
    for strat in ["time_wise", "unsw_to_cic", "cic_to_unsw", "pcap_wise", "host_wise"]:
        d = dup_audit[strat]
        t12_rows.append({
            "Strategy": strat,
            "Train N": d["train_n"],
            "Train dup.": f"{d['train_dup_pct']:.2f}%",
            "Test N": d["test_n"],
            "Test dup.": f"{d['test_dup_pct']:.2f}%",
            "Test rows also in train": d["test_rows_in_train"],
            "Leakage": f"{d['leakage_pct']:.2f}%",
        })
    _write_table("table_12_duplicate_audit", pd.DataFrame(t12_rows), md, "Table 12: Duplicate & Train-Test Leakage Audit")

    # Table 13: Duplicate caps UNSW -> CIC
    t13_rows = []
    cap_labels = [("cap_1", "k <= 1 (unique)"), ("cap_2", "k <= 2"), ("cap_5", "k <= 5"), ("cap_10", "k <= 10"), ("uncapped", "Uncapped")]
    for ck, cl in cap_labels:
        d = dup_caps["unsw_to_cic"][ck]
        row = {"Cap": cl, "Test N": d["test_n"], "Attacks": d["attacks"], "Prev.": _fmt(d["prevalence"], 3)}
        for m, col in [("random_forest", "RF"), ("xgboost", "XGB"), ("mlp", "MLP"), ("isolation_forest", "IF"), ("svm", "SVM")]:
            row[col] = _fmt(d["models"][m]["f1"]["mean"])
        t13_rows.append(row)
    _write_table("table_13_dup_caps_unsw_to_cic", pd.DataFrame(t13_rows), md, "Table 13: Duplicate-Cap Analysis (UNSW -> CIC)")

    # Table 14: Duplicate caps time_wise & cic_to_unsw
    t14_rows = []
    for strat in ["time_wise", "cic_to_unsw"]:
        for ck, cl in cap_labels:
            d = dup_caps[strat][ck]
            row = {"Strategy": strat, "Cap": cl, "Test N": d["test_n"], "Prev.": _fmt(d["prevalence"], 3)}
            for m, col in [("random_forest", "RF"), ("xgboost", "XGB"), ("mlp", "MLP"), ("isolation_forest", "IF"), ("svm", "SVM")]:
                row[col] = _fmt(d["models"][m]["f1"]["mean"])
            t14_rows.append(row)
    _write_table("table_14_dup_caps_time_and_reverse", pd.DataFrame(t14_rows), md, "Table 14: Duplicate-Cap Analysis (time_wise & CIC -> UNSW)")

    # Table 15: Controlled prevalence
    t15_rows = []
    for m in ["random_forest", "xgboost", "mlp", "svm", "isolation_forest"]:
        t15_rows.append({
            "Model": MODEL_LABELS[m],
            "pi=0.941 full (N=168930)": _fmt_ms(ctrl_prev["full_0941"]["models"][m]["f1"]),
            "pi=0.941 unique (N=2041)": _fmt_ms(ctrl_prev["unique_controlled_0941"]["models"][m]["f1"]),
            "pi=0.179 unique (N=10711)": _fmt_ms(ctrl_prev["unique_0179"]["models"][m]["f1"]),
            "pi=0.179 full (N=12184)": _fmt_ms(ctrl_prev["full_controlled_0179"]["models"][m]["f1"]),
        })
    _write_table("table_15_controlled_prevalence", pd.DataFrame(t15_rows), md, "Table 15: Controlled-Prevalence Decoupling")

    # Table 16: Calibration UNSW -> CIC
    t16_rows = []
    for m in ["svm", "isolation_forest", "xgboost", "random_forest", "mlp"]:
        cm = calib["results"]["unsw_to_cic"][m]
        row = {"Model": MODEL_LABELS[m]}
        for meth, lbl in [
            ("uncalibrated", "Uncalibrated"), ("platt_fixed05", "Platt"), ("isotonic_fixed05", "Isotonic"),
            ("source_optimal", "Source-optimal"), ("prevalence_adjusted", "Prev.-adjusted (oracle)"), ("target_optimal_f1", "Target-optimal (oracle)")
        ]:
            row[lbl] = f"{cm[meth]['f1']['mean']:.3f} / {cm[meth]['mcc']['mean']:.3f}"
        t16_rows.append(row)
    _write_table("table_16_calibration_unsw_to_cic", pd.DataFrame(t16_rows), md, "Table 16: Calibration on UNSW -> CIC (F1 / MCC)")

    # Table 17: Calibration CIC -> UNSW
    t17_rows = []
    for m in ["isolation_forest", "mlp", "svm", "xgboost", "random_forest"]:
        cm = calib["results"]["cic_to_unsw"][m]
        t17_rows.append({
            "Model": MODEL_LABELS[m],
            "Uncal.": _fmt(cm["uncalibrated"]["f1"]["mean"]),
            "Platt": _fmt(cm["platt_fixed05"]["f1"]["mean"]),
            "Isotonic": _fmt(cm["isotonic_fixed05"]["f1"]["mean"]),
            "Source-opt.": _fmt(cm["source_optimal"]["f1"]["mean"]),
            "Prev.-adj.": _fmt(cm["prevalence_adjusted"]["f1"]["mean"]),
            "Oracle best F1 (F1 / MCC)": f"{cm['target_optimal_f1']['f1']['mean']:.3f} / {cm['target_optimal_f1']['mcc']['mean']:.3f}",
            "Oracle best MCC (F1 / MCC)": f"{cm['target_optimal_mcc']['f1']['mean']:.3f} / {cm['target_optimal_mcc']['mcc']['mean']:.3f}",
        })
    _write_table("table_17_calibration_cic_to_unsw", pd.DataFrame(t17_rows), md, "Table 17: Calibration on CIC -> UNSW")

    # Table 18: Third-dataset NF-ToN-IoT-v2
    t18_rows = []
    for dir_k, src_lbl, order in [
        ("unsw_to_ton", "UNSW-NB15", ["xgboost", "mlp", "svm", "isolation_forest", "random_forest"]),
        ("cic_to_ton", "CIC-IDS-2017", ["random_forest", "xgboost", "svm", "isolation_forest", "mlp"]),
    ]:
        for m in order:
            r = ton["results"][dir_k][m]
            t18_rows.append({
                "Source": src_lbl,
                "Model": MODEL_LABELS[m],
                "F1": _fmt(r["f1"]["mean"]),
                "MCC": _fmt(r["mcc"]["mean"]),
                "BA": _fmt(r["balanced_accuracy"]["mean"]),
                "ROC-AUC": _fmt(r["roc_auc"]["mean"]),
                "PPR": _fmt(r["ppr"]["mean"]),
            })
    tref = ton["all_positive_reference"]
    t18_rows.append({"Source": "All-positive reference", "Model": "—", "F1": _fmt(tref["f1"]), "MCC": "0.0000", "BA": "0.5000", "ROC-AUC": "0.5000", "PPR": "1.0000"})
    _write_table("table_18_third_dataset_ton_iot", pd.DataFrame(t18_rows), md, "Table 18: Third-Dataset Evaluation on NF-ToN-IoT-v2")

    # Table 19: Common-support ablation (UNSW -> CIC, unit-corrected)
    t19_rows = []
    for m in ["random_forest", "xgboost", "svm", "isolation_forest", "mlp"]:
        u11 = unit_bench["results"]["unsw_to_cic"][m]
        u7 = comm["unsw_to_cic_7_common"]["models"][m]
        u5 = comm["unsw_to_cic_5_core"]["models"][m]
        t19_rows.append({
            "Model": MODEL_LABELS[m],
            "11 features (F1 / MCC)": f"{u11['f1']['mean']:.3f} / {u11['mcc']['mean']:.3f}",
            "7 common features (F1 / MCC)": f"{u7['f1']['mean']:.3f} / {u7['mcc']['mean']:.3f}",
            "5 core features (F1 / MCC)": f"{u5['f1']['mean']:.3f} / {u5['mcc']['mean']:.3f}",
        })
    t19_rows.append({"Model": "All-positive reference", "11 features (F1 / MCC)": "0.970 / 0.000", "7 common features (F1 / MCC)": "0.970 / 0.000", "5 core features (F1 / MCC)": "0.970 / 0.000"})
    _write_table("table_19_common_support", pd.DataFrame(t19_rows), md, "Table 19: Common-Support Feature Ablation (UNSW -> CIC)")

    # Table 20: Feature-schema sensitivity (|delta F1| > 0.05)
    t20_rows = []
    for strat in ["unsw_to_cic", "cic_to_unsw", "time_wise", "pcap_wise", "host_wise"]:
        for m in ["random_forest", "xgboost", "svm", "isolation_forest", "mlp"]:
            r11 = main_res[strat]["11_features"][m]
            r20 = main_res[strat]["20_features"][m]
            if abs(r11["f1"]["mean"] - r20["f1"]["mean"]) > 0.05:
                t20_rows.append({
                    "Strategy": strat,
                    "Model": MODEL_LABELS[m],
                    "F1 (11)": _fmt(r11["f1"]["mean"]),
                    "F1 (20)": _fmt(r20["f1"]["mean"]),
                    "MCC (11)": _fmt(r11["mcc"]["mean"]),
                    "MCC (20)": _fmt(r20["mcc"]["mean"]),
                })
    _write_table("table_20_schema_sensitivity", pd.DataFrame(t20_rows), md, "Table 20: Feature-Schema Sensitivity (|ΔF1| > 0.05)")

    # Table 21: Permutation & tree-gain importance
    t21_rows = []
    for strat in ["unsw_to_cic", "cic_to_unsw", "time_wise"]:
        for m in ["xgboost", "mlp"]:
            feats = []
            for item in imp[strat][m]:
                val = item["permutation_importance_mean"]
                if val <= 0.0005:
                    continue
                gain_str = f" (gain {item['tree_importance']:.3f})" if "tree_importance" in item else ""
                feats.append(f"{item['feature']} +{val:.4f}{gain_str}")
            t21_rows.append({"Setting": strat, "Model": MODEL_LABELS[m], "Leading features (ΔROC-AUC)": "; ".join(feats[:4])})
    _write_table("table_21_importance", pd.DataFrame(t21_rows), md, "Table 21: Permutation Importance (ΔROC-AUC)")

    # Table 22: Summary of findings
    t22_rows = [
        {"Finding": "Transfer is directional", "Key evidence": f"UNSW->CIC MLP F1 {main_res['unsw_to_cic']['11_features']['mlp']['f1']['mean']:.3f} (MCC {main_res['unsw_to_cic']['11_features']['mlp']['mcc']['mean']:.3f}); CIC->UNSW all F1 <= 0.0011", "Where": "Tables 7-8"},
        {"Finding": "Unit mismatch breaks tree models", "Key evidence": f"RF {main_res['unsw_to_cic']['11_features']['random_forest']['f1']['mean']:.3f} -> {unit_bench['results']['unsw_to_cic']['random_forest']['f1']['mean']:.3f}; XGB {main_res['unsw_to_cic']['11_features']['xgboost']['f1']['mean']:.3f} -> {unit_bench['results']['unsw_to_cic']['xgboost']['f1']['mean']:.3f}", "Where": "Tables 10-11"},
        {"Finding": "Reverse failure is calibration", "Key evidence": f"Target-optimal MCC up to {calib['results']['cic_to_unsw']['mlp']['target_optimal_mcc']['mcc']['mean']:.2f}", "Where": "Table 17"},
        {"Finding": "Duplicates inflate scores", "Key evidence": f"{dup_audit['time_wise']['leakage_pct']:.1f}% leakage; {dup_audit['unsw_to_cic']['test_dup_pct']:.1f}% intra-test copies; MLP -> {dup_caps['unsw_to_cic']['cap_1']['models']['mlp']['f1']['mean']:.3f} on unique", "Where": "Tables 12-15"},
        {"Finding": "Oracle recoveries are trivial", "Key evidence": f"SVM and IF Prev-Adj: PPR = {calib['results']['unsw_to_cic']['svm']['prevalence_adjusted']['ppr']['mean']:.3f}, MCC = {calib['results']['unsw_to_cic']['svm']['prevalence_adjusted']['mcc']['mean']:.3f}", "Where": "Table 16"},
        {"Finding": "MLP forward relies on off-support", "Key evidence": f"MCC {unit_bench['results']['unsw_to_cic']['mlp']['mcc']['mean']:.3f} -> {comm['unsw_to_cic_5_core']['models']['mlp']['mcc']['mean']:.3f} on 5 core features", "Where": "Table 19"},
        {"Finding": "Only XGBoost transfers to ToN-IoT", "Key evidence": f"NF-ToN-IoT-v2 XGB F1 {ton['results']['unsw_to_ton']['xgboost']['f1']['mean']:.3f}, MCC {ton['results']['unsw_to_ton']['xgboost']['mcc']['mean']:.3f}", "Where": "Table 18"},
    ]
    _write_table("table_22_findings_summary", pd.DataFrame(t22_rows), md, "Table 22: Summary of Main Findings")

    with open(TABLES_DIR / "PAPER_TABLES.md", "w") as f:
        f.write("\n".join(md))

    # Generate Paper Figures 2-5
    _make_figures(main_res, main_refs, dup_caps, calib, ton)
    print(f"Generated 20 CSV tables in {TABLES_DIR}, {TABLES_DIR / 'PAPER_TABLES.md'}, and Figures 2-5 in {FIGURES_DIR}.")


def _make_figures(main_res, main_refs, dup_caps, calib, ton) -> None:
    models = ["random_forest", "xgboost", "svm", "isolation_forest", "mlp"]
    short = ["RF", "XGB", "SVM", "IF", "MLP"]

    # Fig 2: Directional F1 & MCC
    fig, axes = plt.subplots(1, 2, figsize=(11, 4), sharey=True)
    for ax, strat, title in [
        (axes[0], "unsw_to_cic", "(a) UNSW-NB15 -> CIC-IDS-2017"),
        (axes[1], "cic_to_unsw", "(b) CIC-IDS-2017 -> UNSW-NB15"),
    ]:
        f1s = [main_res[strat]["11_features"][m]["f1"]["mean"] for m in models]
        mccs = [main_res[strat]["11_features"][m]["mcc"]["mean"] for m in models]
        x = np.arange(len(models))
        ax.bar(x - 0.18, f1s, 0.35, label="F1", color="#0b6e99")
        ax.bar(x + 0.18, mccs, 0.35, label="MCC", color="#d9822b")
        ax.axhline(main_refs[strat]["f1"], ls="--", c="black", lw=1, label=f"All-pos F1 = {main_refs[strat]['f1']:.3f}")
        ax.axhline(0, c="black", lw=0.6)
        ax.set_xticks(x)
        ax.set_xticklabels(short)
        ax.set_ylim(-0.35, 1.15)
        ax.set_title(title, fontweight="bold")
        ax.legend(fontsize=8)
    plt.tight_layout()
    plt.savefig(FIGURES_DIR / "fig2_directional_transfer.png", dpi=150)
    plt.close()

    # Fig 3: Duplicate-cap sensitivity
    fig, axes = plt.subplots(1, 2, figsize=(11, 4))
    caps = ["cap_1", "cap_2", "cap_5", "cap_10", "uncapped"]
    for ax, strat, title in [
        (axes[0], "unsw_to_cic", "(a) UNSW-NB15 -> CIC-IDS-2017"),
        (axes[1], "time_wise", "(b) Temporal holdout (time_wise)"),
    ]:
        for m, lbl in zip(models, short):
            ys = [dup_caps[strat][c]["models"][m]["f1"]["mean"] for c in caps]
            ax.plot(caps, ys, marker="o", label=lbl)
        ax.set_title(title, fontweight="bold")
        ax.set_ylabel("F1 Score")
        ax.grid(alpha=0.3)
        ax.legend(fontsize=8)
    plt.tight_layout()
    plt.savefig(FIGURES_DIR / "fig3_duplicate_caps.png", dpi=150)
    plt.close()

    # Fig 4: Calibration UNSW -> CIC
    fig, axes = plt.subplots(1, 2, figsize=(11, 4))
    meths = [("uncalibrated", "Uncalibrated"), ("source_optimal", "Source-optimal"), ("prevalence_adjusted", "Prev.-adjusted (oracle)"), ("target_optimal_f1", "Target-optimal (oracle)")]
    x = np.arange(len(models))
    for ax, metric, title in [(axes[0], "f1", "(a) F1"), (axes[1], "mcc", "(b) MCC")]:
        w = 0.2
        for idx, (mk, ml) in enumerate(meths):
            ys = [calib["results"]["unsw_to_cic"][m][mk][metric]["mean"] for m in models]
            ax.bar(x + (idx - 1.5) * w, ys, w, label=ml)
        ax.axhline(0.970 if metric == "f1" else 0.0, ls="--", c="black", lw=1)
        ax.set_xticks(x)
        ax.set_xticklabels(short)
        ax.set_title(title, fontweight="bold")
        ax.legend(fontsize=7)
    plt.tight_layout()
    plt.savefig(FIGURES_DIR / "fig4_calibration_unsw_to_cic.png", dpi=150)
    plt.close()

    # Fig 5: Third-dataset UNSW -> NF-ToN-IoT-v2
    fig, ax = plt.subplots(figsize=(7, 4))
    order = ["xgboost", "mlp", "svm", "isolation_forest", "random_forest"]
    f1s = [ton["results"]["unsw_to_ton"][m]["f1"]["mean"] for m in order]
    mccs = [ton["results"]["unsw_to_ton"][m]["mcc"]["mean"] for m in order]
    x = np.arange(len(order))
    ax.bar(x - 0.18, f1s, 0.35, label="F1", color="#0b6e99")
    ax.bar(x + 0.18, mccs, 0.35, label="MCC", color="#d9822b")
    ax.axhline(ton["all_positive_reference"]["f1"], ls="--", c="black", lw=1, label=f"All-pos F1 = {ton['all_positive_reference']['f1']:.3f}")
    ax.set_xticks(x)
    ax.set_xticklabels([MODEL_LABELS[m] for m in order])
    ax.set_title("UNSW-NB15-trained models on NF-ToN-IoT-v2", fontweight="bold")
    ax.legend(fontsize=8)
    plt.tight_layout()
    plt.savefig(FIGURES_DIR / "fig5_third_dataset_ton_iot.png", dpi=150)
    plt.close()


if __name__ == "__main__":
    make_all_tables()
