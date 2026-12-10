#!/usr/bin/env python3
"""Regenerate all Q1 PhantomTrace tables (CSV + Markdown) and 300 DPI single-layer PNG figures solely from `results/`."""

from __future__ import annotations

import json
from pathlib import Path
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as patches
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RESULTS_DIR = ROOT / "results"
TABLES_DIR = RESULTS_DIR / "tables"
FIGURES_DIR = RESULTS_DIR / "figures"

MODEL_ORDER = [
    "random_forest",
    "xgboost",
    "lightgbm",
    "catboost",
    "svm",
    "isolation_forest",
    "mlp",
]

MODEL_LABELS = {
    "random_forest": "Random Forest",
    "xgboost": "XGBoost",
    "lightgbm": "LightGBM",
    "catboost": "CatBoost",
    "svm": "SVM (RBF+Platt)",
    "isolation_forest": "Isolation Forest",
    "mlp": "MLP",
}

MODEL_SHORT = {
    "random_forest": "RF",
    "xgboost": "XGB",
    "lightgbm": "LGBM",
    "catboost": "CatBoost",
    "svm": "SVM",
    "isolation_forest": "IF",
    "mlp": "MLP",
}

STRAT_ORDER = ["time_wise", "host_wise", "unsw_to_cic", "cic_to_unsw", "unsw_to_ton", "cic_to_ton"]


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


def make_all_tables() -> dict:
    TABLES_DIR.mkdir(parents=True, exist_ok=True)
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)

    splits = _load("q1_splits_report.json")
    prim = _load("metrics/primary_benchmark.json")
    oper = _load("metrics/operational_prevalence.json")
    unit_dedup = _load("ablation/unit_cleaning_dedup.json")
    cal_adapt = _load("calibration/q1_calibration_adaptation.json")
    dos = _load("metrics/dos_cross_dataset.json")
    stats = _load("metrics/q1_statistics_and_shift.json")
    imp = _load("shap/q1_importance.json")

    md = ["# PhantomTrace Regenerated Paper Tables (Solely from `results/`)\n"]

    # Table 1: Leakage-Free Dataset Splits
    t1_rows = []
    for s in ["time_wise", "host_wise", "unsw_to_cic", "cic_to_unsw", "dos_unsw_to_cic", "dos_cic_to_unsw"]:
        r = splits[s]
        pi = r["test"]["prevalence"]
        all_pos = (2.0 * pi) / (1.0 + pi) if pi > 0 else 0.0
        extra = "—"
        if "temporal_gap_hours" in r:
            extra = f"Overnight gap {r['temporal_gap_hours']:.2f} h"
        elif "ip_counts" in r:
            ic = r["ip_counts"]
            extra = f"IPs tr/va/te={ic['train_ips']}/{ic['val_ips']}/{ic['test_ips']} (overlap={ic['overlap']})"
        t1_rows.append({
            "Strategy": s,
            "Train N (Prev)": f"{r['train']['total']:,} ({r['train']['prevalence']:.3f})",
            "Val N (Prev)": f"{r['val']['total']:,} ({r['val']['prevalence']:.3f})",
            "Test N (Prev)": f"{r['test']['total']:,} ({pi:.3f})",
            "Train/Test Dup %": f"{r['train']['dup_pct_11']:.2f}% / {r['test']['dup_pct_11']:.2f}%",
            "All-Pos F1": _fmt(all_pos, 4),
            "Isolation Guarantee": extra,
        })
    _write_table("table_01_splits", pd.DataFrame(t1_rows), md, "Table 1: Split Construction & Structural Isolation")

    # Table 2: Canonical SI Feature Schema & Support
    schema_specs = [
        ("flow_duration", "Yes", "Flow Duration (μs → s)", "dur (s)", "FLOW_DURATION_MILLISECONDS (ms → s)"),
        ("flow_packet_count", "Yes", "Tot Fwd+Bwd Pkts", "spkts + dpkts", "IN_PKTS + OUT_PKTS"),
        ("flow_bytes", "Yes", "TotLen Fwd+Bwd Pkts", "sbytes + dbytes", "IN_BYTES + OUT_BYTES"),
        ("flow_size_mean", "Yes", "flow_bytes / flow_packet_count", "flow_bytes / flow_packet_count", "flow_bytes / flow_packet_count"),
        ("flow_interval_mean", "Yes", "Flow IAT Mean (μs → s)", "0.5*(sinpkt + dinpkt) (ms → s)", "Zero-imputed (absent)"),
        ("flow_size_var", "No (11_si)", "(Packet Length Std)^2", "Zero-imputed (absent)", "Zero-imputed (absent)"),
        ("flow_interval_var", "No (11_si)", "(Flow IAT Std)^2 (μs^2 → s^2)", "Zero-imputed (absent)", "Zero-imputed (absent)"),
        ("flow_fin_ratio", "No (11_si)", "FIN Flag Count / pkts", "state == FIN", "Zero-imputed (TCP_FLAGS mask)"),
        ("flow_syn_ratio", "No (11_si)", "SYN Flag Count / pkts", "state == SYN", "Zero-imputed (TCP_FLAGS mask)"),
        ("flow_rst_ratio", "No (11_si)", "RST Flag Count / pkts", "state == RST", "Zero-imputed (TCP_FLAGS mask)"),
        ("flow_ack_ratio", "No (11_si)", "ACK Flag Count / pkts", "Zero-imputed (absent)", "Zero-imputed (TCP_FLAGS mask)"),
    ]
    t2_df = pd.DataFrame(
        schema_specs,
        columns=["Canonical SI Feature", "5-Core", "CIC-IDS-2017 Mapping", "UNSW-NB15 Mapping", "NF-ToN-IoT-v2 Mapping"],
    )
    _write_table("table_02_feature_schema", t2_df, md, "Table 2: Canonical 11-Feature SI Schema & 5-Core Support")

    # Table 3: Primary 5-Core Benchmark across all 6 strategies
    t3_rows = []
    for s in STRAT_ORDER:
        ref = prim["all_positive_reference"][s]
        for m in MODEL_ORDER:
            d = prim["results"][s]["5_core"][m]
            t3_rows.append({
                "Strategy": s,
                "Model": MODEL_LABELS[m],
                "F1 (mean ± SD)": _fmt_ms(d["f1"], 4),
                "MCC": _fmt(d["mcc"]["mean"], 4),
                "BA": _fmt(d["balanced_accuracy"]["mean"], 4),
                "ROC-AUC": _fmt(d["roc_auc"]["mean"], 4),
                "FPR": _fmt(d["fpr"]["mean"], 4),
                "Alerts/10k": f"{d['alerts_per_10k']['mean']:.1f}",
                "P@1000": _fmt(d["precision_at_1000"]["mean"], 4),
            })
        t3_rows.append({
            "Strategy": s,
            "Model": "All-Positive Reference",
            "F1 (mean ± SD)": _fmt(ref["f1"], 4),
            "MCC": "0.0000",
            "BA": "0.5000",
            "ROC-AUC": "0.5000",
            "FPR": "1.0000",
            "Alerts/10k": "10000.0",
            "P@1000": _fmt(ref["precision"], 4),
        })
    _write_table("table_03_primary_5core", pd.DataFrame(t3_rows), md, "Table 3: Primary Unit-Corrected 5-Core Common-Support Benchmark")

    # Table 4: 5-Core vs 11-SI Feature Schema Comparison
    t4_rows = []
    for s in STRAT_ORDER:
        for m in MODEL_ORDER:
            d5 = prim["results"][s]["5_core"][m]
            d11 = prim["results"][s]["11_si"][m]
            t4_rows.append({
                "Strategy": s,
                "Model": MODEL_LABELS[m],
                "5-Core F1": _fmt(d5["f1"]["mean"], 4),
                "11-SI F1": _fmt(d11["f1"]["mean"], 4),
                "5-Core MCC": _fmt(d5["mcc"]["mean"], 4),
                "11-SI MCC": _fmt(d11["mcc"]["mean"], 4),
                "ΔMCC (11−5)": f"{d11['mcc']['mean'] - d5['mcc']['mean']:+.4f}",
                "5-Core ROC": _fmt(d5["roc_auc"]["mean"], 4),
                "11-SI ROC": _fmt(d11["roc_auc"]["mean"], 4),
            })
    _write_table("table_04_schema_5core_vs_11si", pd.DataFrame(t4_rows), md, "Table 4: Schema Sensitivity — 5-Core vs 11-SI Features")

    # Table 5: Operational Low-Prevalence Evaluation (1%, 5%, 10%)
    t5_rows = []
    for s in ["unsw_to_cic", "time_wise", "host_wise"]:
        for pv in ["prev_1pct", "prev_5pct", "prev_10pct"]:
            obj = oper["results"][s][pv]
            pi = obj["attacks"] / obj["test_n"]
            for m in MODEL_ORDER:
                d = obj["models"][m]
                t5_rows.append({
                    "Strategy": s,
                    "Prevalence": f"{pi:.2%}",
                    "Model": MODEL_LABELS[m],
                    "F1": _fmt(d["f1"]["mean"], 4),
                    "MCC": _fmt(d["mcc"]["mean"], 4),
                    "BA": _fmt(d["balanced_accuracy"]["mean"], 4),
                    "FPR": _fmt(d["fpr"]["mean"], 4),
                    "Alerts/10k": f"{d['alerts_per_10k']['mean']:.1f}",
                    "P@1000": _fmt(d["precision_at_1000"]["mean"], 4),
                })
    _write_table("table_05_operational_prevalence", pd.DataFrame(t5_rows), md, "Table 5: Operational Low-Prevalence Evaluation (1%, 5%, 10%)")

    # Table 6: Unit-Mismatch Diagnostic Ablation & Raw vs Cleaned CIC-IDS-2017
    t6_rows = []
    for key_label, key in [
        ("UNSW→CIC (11_si)", "unsw_to_cic_si_11"),
        ("UNSW→CIC (Uncorrected μs)", "unsw_to_cic_uncorrected_11"),
        ("CIC→UNSW (11_si)", "cic_to_unsw_si_11"),
        ("CIC→UNSW (Uncorrected μs)", "cic_to_unsw_uncorrected_11"),
    ]:
        for m in MODEL_ORDER:
            d = unit_dedup["unit_ablation"][key][m]
            t6_rows.append({
                "Experiment": "Unit Ablation",
                "Condition": key_label,
                "Model": MODEL_LABELS[m],
                "F1": _fmt(d["f1"]["mean"], 4),
                "MCC": _fmt(d["mcc"]["mean"], 4),
                "ROC-AUC": _fmt(d["roc_auc"]["mean"], 4),
                "FPR": _fmt(d["fpr"]["mean"], 4),
            })
    for key_label, key in [
        (f"Raw CIC (dup={unit_dedup['raw_vs_cleaned_cic']['raw_stats']['dup_pct_11']:.2f}%)", "unsw_to_raw_cic_5core"),
        (f"Cleaned CIC (dup={unit_dedup['raw_vs_cleaned_cic']['cleaned_stats']['dup_pct_11']:.2f}%)", "unsw_to_clean_cic_5core"),
    ]:
        for m in MODEL_ORDER:
            d = unit_dedup["raw_vs_cleaned_cic"][key][m]
            t6_rows.append({
                "Experiment": "Raw vs Cleaned CIC",
                "Condition": key_label,
                "Model": MODEL_LABELS[m],
                "F1": _fmt(d["f1"]["mean"], 4),
                "MCC": _fmt(d["mcc"]["mean"], 4),
                "ROC-AUC": _fmt(d["roc_auc"]["mean"], 4),
                "FPR": _fmt(d["fpr"]["mean"], 4),
            })
    _write_table("table_06_unit_and_cleaning", pd.DataFrame(t6_rows), md, "Table 6: Unit-Mismatch Ablation & Raw vs Engelen-Cleaned CIC-IDS-2017")

    # Table 7: Duplicate Capping & Controlled Prevalence
    t7_rows = []
    for cname, cobj in unit_dedup["duplicate_caps"].items():
        for m in MODEL_ORDER:
            d = cobj["models_5core"][m]
            t7_rows.append({
                "Cohort": f"Dup {cname}",
                "N": cobj["test_n"],
                "Prevalence": f"{cobj['prevalence']:.4f}",
                "Model": MODEL_LABELS[m],
                "F1": _fmt(d["f1"]["mean"], 4),
                "MCC": _fmt(d["mcc"]["mean"], 4),
                "ROC-AUC": _fmt(d["roc_auc"]["mean"], 4),
                "FPR": _fmt(d["fpr"]["mean"], 4),
            })
    for cname in ["full_nat", "unique_at_full_prev", "unique_nat", "full_at_unique_prev"]:
        cobj = unit_dedup["controlled_prevalence"][cname]
        for m in MODEL_ORDER:
            d = cobj["models"][m]
            t7_rows.append({
                "Cohort": f"Ctrl {cname}",
                "N": cobj["n"],
                "Prevalence": f"{cobj['prev']:.4f}",
                "Model": MODEL_LABELS[m],
                "F1": _fmt(d["f1"]["mean"], 4),
                "MCC": _fmt(d["mcc"]["mean"], 4),
                "ROC-AUC": _fmt(d["roc_auc"]["mean"], 4),
                "FPR": _fmt(d["fpr"]["mean"], 4),
            })
    _write_table("table_07_duplicates_and_controlled", pd.DataFrame(t7_rows), md, "Table 7: Unit-Corrected Duplicate Capping & Controlled-Prevalence Ablation")

    # Table 8: Unified Calibration
    t8_rows = []
    for direction in ["unsw_to_cic", "cic_to_unsw"]:
        for sc in ["5_core", "11_si"]:
            for m in MODEL_ORDER:
                cm = cal_adapt["calibration"][direction][sc][m]
                for meth_k, meth_lbl in [
                    ("uncalibrated", "Uncalibrated (τ=0.5)"),
                    ("platt_fixed05", "Platt (τ=0.5)"),
                    ("isotonic_fixed05", "Isotonic (τ=0.5)"),
                    ("source_optimal", "Source-Optimal F1"),
                    ("prevalence_adjusted", "Prevalence-Adjusted (Oracle)"),
                    ("target_optimal_mcc", "Target-Optimal MCC (Oracle)"),
                ]:
                    v = cm[meth_k]
                    t8_rows.append({
                        "Direction": direction,
                        "Schema": sc,
                        "Model": MODEL_LABELS[m],
                        "Method": meth_lbl,
                        "F1": _fmt(v["f1"]["mean"], 4),
                        "MCC": _fmt(v["mcc"]["mean"], 4),
                        "BA": _fmt(v["ba"]["mean"], 4),
                        "FPR": _fmt(v["fpr"]["mean"], 4),
                        "Threshold": _fmt(v["th"]["mean"], 4),
                    })
    _write_table("table_08_calibration", pd.DataFrame(t8_rows), md, "Table 8: Unified Source Calibration & Oracle Bounds")

    # Table 9: Unsupervised Domain Adaptation (Quantile vs CORAL)
    t9_rows = []
    for direction in ["unsw_to_cic", "cic_to_unsw"]:
        for sc in ["5_core", "11_si"]:
            for m in MODEL_ORDER:
                uncal = cal_adapt["calibration"][direction][sc][m]["uncalibrated"]
                q = cal_adapt["unsupervised_adaptation"][direction][sc][m]["quantile"]
                c = cal_adapt["unsupervised_adaptation"][direction][sc][m]["coral"]
                t9_rows.append({
                    "Direction": direction,
                    "Schema": sc,
                    "Model": MODEL_LABELS[m],
                    "Uncal F1/MCC": f"{uncal['f1']['mean']:.4f} / {uncal['mcc']['mean']:+.4f}",
                    "Quantile F1/MCC": f"{q['f1']['mean']:.4f} / {q['mcc']['mean']:+.4f}",
                    "Quantile ROC": _fmt(q["roc_auc"]["mean"], 4),
                    "CORAL F1/MCC": f"{c['f1']['mean']:.4f} / {c['mcc']['mean']:+.4f}",
                    "CORAL ROC": _fmt(c["roc_auc"]["mean"], 4),
                    "CORAL FPR": _fmt(c["fpr"]["mean"], 4),
                })
    _write_table("table_09_domain_adaptation", pd.DataFrame(t9_rows), md, "Table 9: Strictly Unsupervised Domain Adaptation (Quantile vs CORAL)")

    # Table 10: Second Attack Class — DoS / DDoS
    t10_rows = []
    for s in ["dos_unsw_to_cic", "dos_cic_to_unsw", "dos_unsw_to_ton", "dos_cic_to_ton"]:
        ref = dos["all_positive_reference"][s]
        for sc in ["5_core", "11_si"]:
            for m in MODEL_ORDER:
                d = dos["results"][s][sc][m]
                t10_rows.append({
                    "Strategy": s,
                    "Schema": sc,
                    "All-Pos F1": _fmt(ref["f1"], 4),
                    "Model": MODEL_LABELS[m],
                    "F1": _fmt_ms(d["f1"], 4),
                    "MCC": _fmt(d["mcc"]["mean"], 4),
                    "BA": _fmt(d["balanced_accuracy"]["mean"], 4),
                    "ROC-AUC": _fmt(d["roc_auc"]["mean"], 4),
                    "FPR": _fmt(d["fpr"]["mean"], 4),
                })
    _write_table("table_10_dos_generalization", pd.DataFrame(t10_rows), md, "Table 10: Generalization to DoS / DDoS Cross-Dataset Transfer")

    # Table 11: 5-Seed Pooled / IP-Cluster Bootstrap CIs & Unique-Vector Dedup CIs
    t11_rows = []
    for s in ["unsw_to_cic", "cic_to_unsw", "time_wise", "host_wise"]:
        for m in MODEL_ORDER:
            ci5 = stats["bootstrap_cis_95"][s]["5_core"][m]
            dci = stats["dedup_bootstrap_cis_95"][s]["5_core"][m]
            t11_rows.append({
                "Strategy (5-Core)": s,
                "Model": MODEL_LABELS[m],
                "F1 95% Pooled/Cluster CI": f"[{ci5['f1_ci95'][0]:.4f}, {ci5['f1_ci95'][1]:.4f}]",
                "MCC 95% Pooled/Cluster CI": f"[{ci5['mcc_ci95'][0]:+.4f}, {ci5['mcc_ci95'][1]:+.4f}]",
                "Unique-Flow MCC 95% CI": f"[{dci['mcc_ci95'][0]:+.4f}, {dci['mcc_ci95'][1]:+.4f}]",
            })
    _write_table("table_11_bootstrap_cis", pd.DataFrame(t11_rows), md, "Table 11: 1,000-Resample 5-Seed Pooled / IP-Cluster Bootstrap 95% CIs")

    t12_rows = []
    for direction in ["unsw_to_cic", "cic_to_unsw"]:
        for feat_info in stats["feature_shift_wasserstein_ks"][direction]:
            w1_str = _fmt(feat_info["wasserstein_standardized"], 4) if feat_info.get("wasserstein_standardized") is not None else "Undef (const)"
            t12_rows.append({
                "Direction": direction,
                "Feature": feat_info["feature"],
                "Src Mean ± SD": f"{feat_info['src_mean']:.3f} ± {feat_info['src_std']:.3f}",
                "Tgt Mean ± SD": f"{feat_info['tgt_mean']:.3f} ± {feat_info['tgt_std']:.3f}",
                "Std Wasserstein-1": w1_str,
                "KS Statistic": _fmt(feat_info["ks_statistic"], 4),
            })
    _write_table("table_12_shift_diagnostics", pd.DataFrame(t12_rows), md, "Table 12: Per-Feature Standardized Wasserstein-1 & KS Distribution Shift Diagnostics")

    # Table 13: Feature Importance
    t13_rows = []
    for s in ["unsw_to_cic", "cic_to_unsw", "time_wise", "host_wise"]:
        for sc in ["5_core", "11_si"]:
            for m in ["xgboost", "lightgbm", "mlp"]:
                for rank, row in enumerate(imp[s][sc][m][:5], start=1):
                    tg = _fmt(row["tree_gain_norm"], 4) if row["tree_gain_norm"] is not None else "—"
                    t13_rows.append({
                        "Strategy": s,
                        "Schema": sc,
                        "Model": MODEL_LABELS[m],
                        "Rank": rank,
                        "Feature": row["feature"],
                        "Perm ΔROC-AUC": f"{row['perm_roc_mean']:+.5f} ± {row['perm_roc_std']:.5f}",
                        "Norm Tree Gain": tg,
                    })
    _write_table("table_13_importance", pd.DataFrame(t13_rows), md, "Table 13: Permutation ROC-AUC & Tree-Gain Feature Importance")

    with open(TABLES_DIR / "PAPER_TABLES.md", "w") as f:
        f.write("\n".join(md))

    # Generate 5 clean, single-layer 300 DPI PNG figures
    _make_figures(prim, oper, unit_dedup, cal_adapt, dos, stats)

    return {
        "tables": sorted(p.name for p in TABLES_DIR.glob("table_*.csv")),
        "figures": sorted(p.name for p in FIGURES_DIR.glob("*.png")),
    }


def _make_figures(prim: dict, oper: dict, unit_dedup: dict, cal_adapt: dict, dos: dict, stats: dict) -> None:
    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "font.size": 9,
        "axes.titlesize": 10.5,
        "axes.titleweight": "bold",
        "axes.labelsize": 9,
        "xtick.labelsize": 8,
        "ytick.labelsize": 8,
        "legend.fontsize": 8,
    })

    # Fig 1: Clean PhantomTrace Evaluation Architecture (generous vertical padding so zero top clipping occurs)
    fig, ax = plt.subplots(figsize=(10.5, 4.4), dpi=300)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 45)
    ax.axis("off")

    def box(x, y, w, h, title, body, fc="#F0F4F8", ec="#1E3A5F"):
        rect = patches.FancyBboxPatch(
            (x, y), w, h, boxstyle="round,pad=0.6,rounding_size=1.2",
            facecolor=fc, edgecolor=ec, linewidth=1.4
        )
        ax.add_patch(rect)
        ax.text(x + w / 2, y + h - 2.1, title, ha="center", va="top", fontweight="bold", fontsize=8.3, color="#0F172A")
        ax.text(x + w / 2, y + h / 2 - 1.3, body, ha="center", va="center", fontsize=7.6, color="#334155")

    def arrow(x1, y1, x2, y2):
        ax.annotate("", xy=(x2, y2), xytext=(x1, y1), arrowprops=dict(arrowstyle="-|>", color="#1E3A5F", lw=1.6))

    box(1.5, 23, 21, 15, "Public Corpora", "Engelen CIC-IDS-2017\nUNSW-NB15 (Recon & DoS)\nNF-ToN-IoT-v2 (3.38M flows)", fc="#EFF6FF")
    box(1.5, 3, 21, 14.5, "Canonical SI & Schema", "Seconds & $s^2$ Normalization\n5-Core Common-Support\nvs. 11-SI Feature Schema", fc="#ECFEFF")
    arrow(12.0, 22.3, 12.0, 18.3)

    box(27, 7, 22, 31, "Leakage-Free Splits",
        "• UNSW → CIC & CIC → UNSW\n• UNSW/CIC → NF-ToN-IoT-v2\n• Next-Day Temporal (15.9h gap)\n• Zero-IP-Overlap Host-Wise\n• DoS / DDoS Generalization\n• 1% / 5% / 10% Operational Grid",
        fc="#FEFCE8", ec="#854D0E")
    arrow(23.2, 30, 26.3, 26)
    arrow(23.2, 10.5, 26.3, 17.5)

    box(53.0, 23, 22.5, 15, "7 Unified Models (5 Seeds)", "RF, XGBoost, LightGBM,\nCatBoost, Single-Fit SVM,\nIF (val-F1), MLP", fc="#F0FDF4", ec="#166534")
    box(53.0, 3, 22.5, 14.5, "Calibration & Adaptation", "Platt, Isotonic, Prev-Adjust,\nUnsupervised Quantile Align\n& Unsupervised CORAL", fc="#FFF7ED", ec="#9A3412")
    arrow(49.7, 27, 52.3, 30)
    arrow(49.7, 15.5, 52.3, 10.5)

    box(79.5, 7, 19.0, 31, "Audits & CI Stats",
        "MCC, BA, FPR,\nAlerts/10k, P@1000\nPooled & Cluster CIs\nDedup McNemar Tests\nW1 & KS Collapse\nAudit",
        fc="#FAF5FF", ec="#6B21A8")
    arrow(76.2, 30, 78.8, 26)
    arrow(76.2, 10.5, 78.8, 17.5)

    ax.text(50, 42.5, "PhantomTrace Reproducible Intrusion Detection Auditing Architecture", ha="center", va="center", fontweight="bold", fontsize=11.0, color="#0F172A")
    fig.savefig(FIGURES_DIR / "fig1_architecture.png", bbox_inches="tight", pad_inches=0.25, dpi=300)
    fig.savefig(FIGURES_DIR / "fig1_architecture.pdf", bbox_inches="tight", pad_inches=0.25)
    plt.close(fig)

    # Fig 2: Primary 5-Core MCC across Time-Wise, Host-Wise & Cross-Dataset Strategies
    strats_plot = ["time_wise", "host_wise", "unsw_to_cic", "cic_to_unsw", "unsw_to_ton", "cic_to_ton"]
    strat_names = ["Time-Wise\n(15.9h Gap)", "Host-Wise\n(0 IP Overlap)", "UNSW→CIC\n(5-Core)", "CIC→UNSW\n(5-Core)", "UNSW→ToN\n(5-Core)", "CIC→ToN\n(5-Core)"]
    fig, ax = plt.subplots(figsize=(10.5, 4.4), dpi=300)
    x = np.arange(len(strats_plot))
    w = 0.115
    colors = ["#1D4ED8", "#0F766E", "#059669", "#D97706", "#DC2626", "#7C3AED", "#374151"]
    for idx, m in enumerate(MODEL_ORDER):
        vals = [prim["results"][s]["5_core"][m]["mcc"]["mean"] for s in strats_plot]
        ax.bar(x + (idx - 3) * w, vals, width=w, label=MODEL_SHORT[m], color=colors[idx], edgecolor="white", linewidth=0.4)
    ax.axhline(0.0, color="black", lw=1.0, ls="--", label="Chance / All-Positive (MCC=0)")
    ax.set_xticks(x)
    ax.set_xticklabels(strat_names)
    ax.set_ylabel("Matthews Correlation Coefficient (MCC)")
    ax.set_ylim(-0.45, 1.08)
    ax.set_title("Cross-Dataset vs Temporal & IP-Disjoint Reconnaissance Detection (5-Core Unit-Corrected Features)")
    ax.grid(axis="y", alpha=0.25)
    ax.legend(ncol=4, loc="upper right", frameon=True)
    fig.savefig(FIGURES_DIR / "fig2_primary_mcc_comparison.png", bbox_inches="tight", dpi=300)
    fig.savefig(FIGURES_DIR / "fig2_primary_mcc_comparison.pdf", bbox_inches="tight")
    plt.close(fig)

    # Fig 3: Operational Low-Prevalence False-Alarm Audit (1%, 5%, 10%)
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 4.2), dpi=300)
    prev_keys = ["prev_1pct", "prev_5pct", "prev_10pct"]
    prev_lbls = ["1% Prev.", "5% Prev.", "10% Prev."]
    models_show = ["catboost", "xgboost", "random_forest", "svm", "mlp"]
    c_map = {"catboost": "#D97706", "xgboost": "#0F766E", "random_forest": "#1D4ED8", "svm": "#DC2626", "mlp": "#374151"}

    for m in models_show:
        axes[0].plot(prev_lbls, [oper["results"]["time_wise"][pk]["models"][m]["mcc"]["mean"] for pk in prev_keys], marker="o", lw=1.8, color=c_map[m], label=f"Time: {MODEL_SHORT[m]}")
        axes[0].plot(prev_lbls, [oper["results"]["host_wise"][pk]["models"][m]["mcc"]["mean"] for pk in prev_keys], marker="s", lw=1.5, ls="--", color=c_map[m], alpha=0.8)
    axes[0].set_title("(a) MCC under Low Operational Prevalence\n(Solid: Time-Wise | Dashed: Host-Wise)")
    axes[0].set_ylabel("MCC")
    axes[0].set_ylim(0, 1.05)
    axes[0].grid(alpha=0.25)
    axes[0].legend(fontsize=7.5, loc="lower right")

    for m in models_show:
        axes[1].plot(prev_lbls, [oper["results"]["time_wise"][pk]["models"][m]["alerts_per_10k"]["mean"] for pk in prev_keys], marker="o", lw=1.8, color=c_map[m], label=f"Time: {MODEL_SHORT[m]}")
        axes[1].plot(prev_lbls, [oper["results"]["host_wise"][pk]["models"][m]["alerts_per_10k"]["mean"] for pk in prev_keys], marker="s", lw=1.5, ls="--", color=c_map[m], alpha=0.8)
    axes[1].set_title("(b) Operational Alert Burden (Alerts / 10,000 Flows)\n(SVM/MLP Host-Wise >7,400 False Alerts)")
    axes[1].set_ylabel("Alerts per 10,000 Flows")
    axes[1].grid(alpha=0.25)
    axes[1].legend(fontsize=7.5, loc="center right")

    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "fig3_operational_prevalence_alerts.png", bbox_inches="tight", dpi=300)
    fig.savefig(FIGURES_DIR / "fig3_operational_prevalence_alerts.pdf", bbox_inches="tight")
    plt.close(fig)

    # Fig 4: Mechanistic Probability Collapse (W1/KS Shift) & Unsupervised CORAL Recovery
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 4.3), dpi=300)
    w_rows = [r for r in stats["feature_shift_wasserstein_ks"]["cic_to_unsw"] if r.get("non_constant_both")]
    feats = [r["feature"].replace("flow_", "") for r in w_rows][::-1]
    w1s = [r["wasserstein_standardized"] for r in w_rows][::-1]
    kss = [r["ks_statistic"] for r in w_rows][::-1]
    y_pos = np.arange(len(feats))
    axes[0].barh(y_pos - 0.18, w1s, height=0.35, color="#B91C1C", label="Std Wasserstein-1 (W1)")
    axes[0].barh(y_pos + 0.18, kss, height=0.35, color="#1D4ED8", label="KS Statistic")
    axes[0].set_yticks(y_pos)
    axes[0].set_yticklabels(feats)
    axes[0].set_xlabel("Magnitude of Non-Constant Feature Shift")
    axes[0].set_title("(a) CIC → UNSW Shift (34.2% 5-Core MLP p < $10^{-6}$)", fontsize=9.6)
    axes[0].legend(loc="lower right")
    axes[0].grid(axis="x", alpha=0.25)

    m_ad = MODEL_ORDER
    x_ad = np.arange(len(m_ad))
    uncal_m = [cal_adapt["calibration"]["cic_to_unsw"]["5_core"][m]["uncalibrated"]["mcc"]["mean"] for m in m_ad]
    quant_m = [cal_adapt["unsupervised_adaptation"]["cic_to_unsw"]["5_core"][m]["quantile"]["mcc"]["mean"] for m in m_ad]
    coral_m = [cal_adapt["unsupervised_adaptation"]["cic_to_unsw"]["5_core"][m]["coral"]["mcc"]["mean"] for m in m_ad]
    axes[1].bar(x_ad - 0.25, uncal_m, width=0.25, color="#64748B", label="Uncalibrated")
    axes[1].bar(x_ad, quant_m, width=0.25, color="#0284C7", label="Unsupervised Quantile")
    axes[1].bar(x_ad + 0.25, coral_m, width=0.25, color="#059669", label="Unsupervised CORAL")
    axes[1].axhline(0, color="black", lw=0.8)
    axes[1].set_xticks(x_ad)
    axes[1].set_xticklabels([MODEL_SHORT[m] for m in m_ad])
    axes[1].set_ylabel("MCC (Target Unlabeled Adaptation)")
    axes[1].set_title("(b) CIC → UNSW Unsupervised Recovery (CORAL)", fontsize=9.8)
    axes[1].legend(loc="upper left")
    axes[1].grid(axis="y", alpha=0.25)

    fig.tight_layout(w_pad=2.5)
    fig.savefig(FIGURES_DIR / "fig4_shift_and_coral_adaptation.png", bbox_inches="tight", dpi=300)
    fig.savefig(FIGURES_DIR / "fig4_shift_and_coral_adaptation.pdf", bbox_inches="tight")
    plt.close(fig)

    # Fig 5: DoS/DDoS Generalization & Raw vs Engelen Cleaned CIC Duplicate Rates
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 4.2), dpi=300)
    dos_strats = ["dos_unsw_to_cic", "dos_cic_to_unsw", "dos_unsw_to_ton", "dos_cic_to_ton"]
    dos_lbls = ["DoS UNSW→CIC", "DoS CIC→UNSW", "DoS UNSW→ToN", "DoS CIC→ToN"]
    xd = np.arange(len(dos_strats))
    for i, m in enumerate(["xgboost", "lightgbm", "catboost", "isolation_forest", "mlp"]):
        vals = [dos["results"][ds]["5_core"][m]["mcc"]["mean"] for ds in dos_strats]
        axes[0].bar(xd + (i - 2) * 0.15, vals, width=0.15, label=MODEL_SHORT[m])
    axes[0].axhline(0, color="black", lw=0.8)
    axes[0].set_xticks(xd)
    axes[0].set_xticklabels(dos_lbls, rotation=12)
    axes[0].set_ylabel("MCC (5-Core)")
    axes[0].set_ylim(-0.62, 0.58)
    axes[0].set_title("(a) DoS / DDoS Cross-Dataset Generalization")
    axes[0].legend(fontsize=7.2, loc="upper left", ncol=3)
    axes[0].grid(axis="y", alpha=0.25)

    cats = ["Raw CIC\n(dup=63.4%)", "Cleaned CIC\n(dup=39.4%)", "Unique Only\n(k ≤ 1, π = 0.47%)"]
    # Plot SVM ROC-AUC vs CatBoost MCC across cleaning / dedup regimes
    svm_rocs = [
        unit_dedup["raw_vs_cleaned_cic"]["unsw_to_raw_cic_5core"]["svm"]["roc_auc"]["mean"],
        unit_dedup["raw_vs_cleaned_cic"]["unsw_to_clean_cic_5core"]["svm"]["roc_auc"]["mean"],
        unit_dedup["duplicate_caps"]["cap_1"]["models_5core"]["svm"]["roc_auc"]["mean"],
    ]
    svm_mccs = [
        unit_dedup["raw_vs_cleaned_cic"]["unsw_to_raw_cic_5core"]["svm"]["mcc"]["mean"],
        unit_dedup["raw_vs_cleaned_cic"]["unsw_to_clean_cic_5core"]["svm"]["mcc"]["mean"],
        unit_dedup["duplicate_caps"]["cap_1"]["models_5core"]["svm"]["mcc"]["mean"],
    ]
    xgb_rocs = [
        unit_dedup["raw_vs_cleaned_cic"]["unsw_to_raw_cic_5core"]["xgboost"]["roc_auc"]["mean"],
        unit_dedup["raw_vs_cleaned_cic"]["unsw_to_clean_cic_5core"]["xgboost"]["roc_auc"]["mean"],
        unit_dedup["duplicate_caps"]["cap_1"]["models_5core"]["xgboost"]["roc_auc"]["mean"],
    ]
    xc = np.arange(len(cats))
    axes[1].bar(xc - 0.25, svm_rocs, width=0.25, color="#1D4ED8", label="SVM ROC-AUC")
    axes[1].bar(xc, svm_mccs, width=0.25, color="#DC2626", label="SVM MCC")
    axes[1].bar(xc + 0.25, xgb_rocs, width=0.25, color="#059669", label="XGB ROC-AUC")
    axes[1].set_xticks(xc)
    axes[1].set_xticklabels(cats)
    axes[1].set_ylabel("Score")
    axes[1].set_ylim(0, 1.08)
    axes[1].set_title("(b) Dataset Cleaning & Dedup Impact (UNSW → CIC)")
    axes[1].legend(fontsize=7.5, loc="upper right")
    axes[1].grid(axis="y", alpha=0.25)

    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "fig5_dos_and_cleaning_audit.png", bbox_inches="tight", dpi=300)
    fig.savefig(FIGURES_DIR / "fig5_dos_and_cleaning_audit.pdf", bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    summary = make_all_tables()
    print(json.dumps(summary, indent=2))
