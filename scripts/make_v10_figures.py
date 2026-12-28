#!/usr/bin/env python3
"""Stage 5: Redraw publication-grade 300-DPI figures directly from saved Stage 3/4/V9 JSONs."""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
FIG_DIR = ROOT / "results" / "figures_v10"
FIG_DIR.mkdir(parents=True, exist_ok=True)

plt.rcParams.update({
    "font.family": "DejaVu Serif",
    "font.size": 9.5,
    "axes.titlesize": 10.5,
    "axes.labelsize": 9.5,
    "axes.spines.top": False,
    "axes.spines.right": False,
})


def load(rel: str) -> dict:
    with open(ROOT / rel) as f:
        return json.load(f)


def fig1_regime_decomposition(s4: dict) -> None:
    rs = s4["regime_summary"]
    order = ["within_lab_same_ext", "same_lab_cross_ext", "cross_lab_same_ext", "cross_lab_cross_ext"]
    labels = ["Within-Lab\nSame Extractor\n(n=18)", "Same-Lab\nCross Extractor\n(n=36)",
              "Cross-Lab\nSame Extractor\n(n=36)", "Cross-Lab\nCross Extractor\n(n=72)"]
    mcc = [rs[k]["mean_mcc"] for k in order]
    mcc_lo = [rs[k]["mean_mcc"] - rs[k]["mcc_transfer_boot_ci95"][0] for k in order]
    mcc_hi = [rs[k]["mcc_transfer_boot_ci95"][1] - rs[k]["mean_mcc"] for k in order]
    roc = [rs[k]["mean_roc_auc"] for k in order]
    roc_lo = [rs[k]["mean_roc_auc"] - rs[k]["roc_transfer_boot_ci95"][0] for k in order]
    roc_hi = [rs[k]["roc_transfer_boot_ci95"][1] - rs[k]["mean_roc_auc"] for k in order]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9.5, 4.0))
    x = np.arange(len(order))
    colors = ["#1b5e20", "#ef6c00", "#c62828", "#6a1b9a"]

    ax1.bar(x, mcc, yerr=[mcc_lo, mcc_hi], color=colors, capsize=4, edgecolor="black", linewidth=0.6)
    ax1.axhline(0.0, color="black", linewidth=0.8)
    ax1.set_xticks(x)
    ax1.set_xticklabels(labels, fontsize=8.2)
    ax1.set_ylabel("Mean MCC (95% Transfer-Boot CI)")
    ax1.set_ylim(-0.32, 1.02)
    ax1.set_title("(a) MCC Across Extractor & Lab Regimes")
    for xi, v, lo_e, hi_e in zip(x, mcc, mcc_lo, mcc_hi):
        if v >= 0:
            ax1.text(xi, v + hi_e + 0.03, f"{v:+.3f}", ha="center", va="bottom", fontsize=8, fontweight="bold")
        else:
            ax1.text(xi, v - lo_e - 0.03, f"{v:+.3f}", ha="center", va="top", fontsize=8, fontweight="bold")
    ax1.set_ylim(-0.34, 1.05)

    ax2.bar(x, roc, yerr=[roc_lo, roc_hi], color=colors, capsize=4, edgecolor="black", linewidth=0.6)
    ax2.axhline(0.5, color="#555555", linestyle="--", linewidth=0.9, label="Chance (0.50)")
    ax2.set_xticks(x)
    ax2.set_xticklabels(labels, fontsize=8.2)
    ax2.set_ylabel("Mean ROC-AUC (95% Transfer-Boot CI)")
    ax2.set_ylim(0.0, 1.08)
    ax2.set_title("(b) ROC-AUC Across Extractor & Lab Regimes")
    ax2.legend(frameon=False, fontsize=8)
    for xi, v, hi_e in zip(x, roc, roc_hi):
        ax2.text(xi, v + hi_e + 0.025, f"{v:.3f}", ha="center", va="bottom", fontsize=8, fontweight="bold")
    ax2.set_ylim(0.0, 1.12)

    fig.suptitle("Isolating Flow-Extractor vs. Capture-Lab Effects on Identical Raw PCAPs", fontweight="bold", y=1.01)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig1_extractor_vs_lab.png", dpi=300, bbox_inches="tight")
    fig.savefig(FIG_DIR / "fig1_extractor_vs_lab.pdf", bbox_inches="tight")
    plt.close(fig)


def fig2_single_variable_ablations(s4: dict) -> None:
    keys = ["byte_payload", "byte_frame", "dir_unidir", "dedup_true", "fin_split_true",
            "idle_60s", "idle_120s", "iat_exact", "keep_syn_retx"]
    nice = ["Byte: IP→Payload", "Byte: IP→Frame (+14B)", "Direction: Bidir→Unidir",
            "Deduplicate Flows", "TCP FIN-Split", "Idle Timeout: 30→60s",
            "Idle Timeout: 30→120s", "IAT: dur/pkts→Exact", "Keep SYN Retransmits"]
    y = np.arange(len(keys))
    h = 0.36

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9.8, 4.4), sharey=True)
    for ax, lab, title in [
        (ax1, "lab1_ctu_iot23", "(a) CTU Prague IoT-23 (Real PCAPs)"),
        (ax2, "lab2_farmflow", "(b) Polytechnic of Leiria Farm-Flow (Real PCAPs)"),
    ]:
        ab = s4["single_variable_ablations"][lab]["ablations"]
        xgb = [ab[k]["xgboost"]["delta_mcc_vs_ext_a"] for k in keys]
        rf = [ab[k]["random_forest"]["delta_mcc_vs_ext_a"] for k in keys]
        ax.barh(y - h / 2, xgb, h, color="#1565c0", label="XGBoost", edgecolor="black", linewidth=0.5)
        ax.barh(y + h / 2, rf, h, color="#2e7d32", label="Random Forest", edgecolor="black", linewidth=0.5)
        ax.axvline(0.0, color="black", linewidth=0.8)
        ax.set_xlabel("ΔMCC vs. ext_a_zeek_ip Baseline")
        ax.set_title(title)
        ax.invert_yaxis()
    ax1.set_yticks(y)
    ax1.set_yticklabels(nice, fontsize=8.5)
    ax2.legend(loc="upper left", frameon=False, fontsize=8.5)
    fig.suptitle("Single-Variable Extractor Ablations on Identical Raw Captures", fontweight="bold", y=1.01)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig2_single_var_ablations.png", dpi=300, bbox_inches="tight")
    fig.savefig(FIG_DIR / "fig2_single_var_ablations.pdf", bbox_inches="tight")
    plt.close(fig)


def fig3_small_label_vs_unlabeled(s4: dict) -> None:
    audit = s4["small_labeled_sample_audit"]
    unl = audit["unlabeled_aurocs"]
    sl = audit["small_labeled_target_sample"]

    labels = ["MMD\n(unlabeled)", "rank-W1\n(unlabeled)", "PSRI-PF\n(unlabeled)", "KS\n(unlabeled)",
              "k=10\nlabeled", "k=25\nlabeled", "k=50\nlabeled", "k=100\nlabeled"]
    vals = [unl["mmd"], unl["r_w1"], unl["psri_pf"], unl["ks"],
            sl["k_10"]["mean_auroc"], sl["k_25"]["mean_auroc"], sl["k_50"]["mean_auroc"], sl["k_100"]["mean_auroc"]]
    errs = [0, 0, 0, 0,
            sl["k_10"]["std_auroc"], sl["k_25"]["std_auroc"], sl["k_50"]["std_auroc"], sl["k_100"]["std_auroc"]]
    colors = ["#9e9e9e", "#9e9e9e", "#78909c", "#607d8b", "#ef6c00", "#e65100", "#2e7d32", "#1b5e20"]

    fig, ax = plt.subplots(figsize=(8.6, 4.0))
    x = np.arange(len(labels))
    ax.bar(x, vals, yerr=errs, color=colors, capsize=4, edgecolor="black", linewidth=0.6)
    ax.axhline(0.5, color="#555555", linestyle="--", linewidth=0.9, label="Chance (0.50)")
    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=8.3)
    ax.set_ylim(0.0, 1.08)
    ax.set_ylabel("Failure-Detection AUROC (MCC < 0.20)")
    ax.set_title(f"Unlabeled Shift Indices vs. Small Labeled Target Samples (n={audit['n_cross_lab_cells']} Cross-Lab Cells)")
    ax.legend(frameon=False, fontsize=8.5, loc="upper left")
    for xi, v, e in zip(x, vals, errs):
        ax.text(xi, v + e + 0.025, f"{v:.3f}", ha="center", va="bottom", fontsize=8, fontweight="bold")

    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig3_small_label_vs_unlabeled.png", dpi=300, bbox_inches="tight")
    fig.savefig(FIG_DIR / "fig3_small_label_vs_unlabeled.pdf", bbox_inches="tight")
    plt.close(fig)


def fig4_low_prevalence_alerts(s4: dict) -> None:
    lp = s4["low_prevalence_false_alerts"]
    prevs = [0.001, 0.01, 0.05, 0.10]
    p_lbls = ["0.1%", "1%", "5%", "10%"]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9.2, 3.8))
    for k, label, col, mk in [
        ("lab1_ctu_iot23->lab2_farmflow", "IoT-23 → Farm-Flow (XGB)", "#c62828", "o"),
        ("lab2_farmflow->lab1_ctu_iot23", "Farm-Flow → IoT-23 (XGB)", "#1565c0", "s"),
    ]:
        d = lp.get(k, {})
        if not d:
            continue
        alerts = [d[f"prev_{p}"]["alerts_per_10k"] for p in prevs]
        prec = [d[f"prev_{p}"]["precision"] for p in prevs]
        ax1.plot(p_lbls, alerts, marker=mk, color=col, linewidth=2.0, label=label)
        ax2.plot(p_lbls, prec, marker=mk, color=col, linewidth=2.0, label=label)

    ax1.set_ylabel("Alerts per 10,000 Flows")
    ax1.set_xlabel("Target Attack Prevalence")
    ax1.set_title("(a) SOC Alert Volume (ext_a_zeek_ip)")
    ax1.legend(frameon=False, fontsize=8)
    ax2.set_ylabel("Precision")
    ax2.set_xlabel("Target Attack Prevalence")
    ax2.set_ylim(-0.02, 1.02)
    ax2.set_title("(b) Alert Precision at Realistic Base Rates")
    fig.suptitle("Operational False-Alert Burden on Cross-Lab Transfers (20 Draws)", fontweight="bold", y=1.01)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig4_low_prevalence_alerts.png", dpi=300, bbox_inches="tight")
    fig.savefig(FIG_DIR / "fig4_low_prevalence_alerts.pdf", bbox_inches="tight")
    plt.close(fig)


def fig5_psri_and_adaptation_negative(mp: dict, pb: dict) -> None:
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9.4, 3.9))

    # Left: PSRI-PF vs MMD paired bootstrap delta AUROC (Supplement figure)
    sets = [
        ("Pooled (n=351)", pb["existing_data"]["pooled_351"]["baseline_mmd"]),
        ("Dedup 28 dir", pb["existing_data"]["dedup_5core_directions_28"]["baseline_mmd"]),
        ("HIKARI (n=72)", pb["existing_data"]["unseen_hikari_72"]["baseline_mmd"]),
        ("IoT-23 all (n=216)", pb["external_iot23"]["all_obs"]["baseline_mmd"]),
        ("IoT-23 5c (n=135)", pb["external_iot23"]["5_core_obs"]["baseline_mmd"]),
    ]
    y = np.arange(len(sets))
    deltas = [s[1]["delta_auroc"] for s in sets]
    lo = [s[1]["delta_auroc"] - s[1]["ci95"][0] for s in sets]
    hi = [s[1]["ci95"][1] - s[1]["delta_auroc"] for s in sets]
    ax1.errorbar(deltas, y, xerr=[lo, hi], fmt="o", color="#37474f", ecolor="#37474f", capsize=4, markersize=6)
    ax1.axvline(0.0, color="#c62828", linestyle="--", linewidth=1.0)
    ax1.set_yticks(y)
    ax1.set_yticklabels([s[0] for s in sets], fontsize=8.3)
    ax1.set_xlabel("ΔAUROC = AUROC(PSRI-PF) − AUROC(MMD)")
    ax1.set_title("(a) Paired Bootstrap: PSRI-PF vs. MMD")
    ax1.invert_yaxis()

    # Right: Multi-partition adaptation 1,500 cells catastrophic failure %
    ps = mp["policy_summary"]
    pols = ["none", "coral", "mmd_gated", "psri_pf_coral", "psri_pf_abstain"]
    plbl = ["None\n(100%)", "CORAL\n(100%)", "MMD-Gated\n(100%)", "PSRI-PF\n+CORAL (90%)", "PSRI-PF\nAbstain (80%)"]
    cf = [ps[p]["catastrophic_failure_pct_accepted"] for p in pols]
    cf_lo = [ps[p]["catastrophic_failure_pct_accepted"] - ps[p]["cat_fail_pct_cohort_ci95"][0] for p in pols]
    cf_hi = [ps[p]["cat_fail_pct_cohort_ci95"][1] - ps[p]["catastrophic_failure_pct_accepted"] for p in pols]
    x = np.arange(len(pols))
    ax2.bar(x, cf, yerr=[cf_lo, cf_hi], color=["#9e9e9e", "#1565c0", "#2e7d32", "#ef6c00", "#6a1b9a"],
            capsize=4, edgecolor="black", linewidth=0.6)
    ax2.set_xticks(x)
    ax2.set_xticklabels(plbl, fontsize=7.6)
    ax2.set_ylabel("Catastrophic Failure % (Accepted)")
    ax2.set_ylim(0, 82)
    ax2.set_title("(b) 5-Partition × 5-Seed Adaptation (1,500 Cells)")
    for xi, v in zip(x, cf):
        ax2.text(xi, v + 2.0, f"{v:.1f}%", ha="center", va="bottom", fontsize=7.8, fontweight="bold")

    fig.suptitle("Supplement Diagnostics: PSRI-PF Negative Results & Multi-Partition Adaptation", fontweight="bold", y=1.01)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig5_supplement_psri_adaptation.png", dpi=300, bbox_inches="tight")
    fig.savefig(FIG_DIR / "fig5_supplement_psri_adaptation.pdf", bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    s4 = load("results/stage4/stage4_full_study_results.json")
    mp = load("results/calibration/v9_multi_partition_adaptation.json")
    pb = load("results/metrics/v9_paired_bootstrap_psri.json")
    fig1_regime_decomposition(s4)
    fig2_single_variable_ablations(s4)
    fig3_small_label_vs_unlabeled(s4)
    fig4_low_prevalence_alerts(s4)
    fig5_psri_and_adaptation_negative(mp, pb)
    print("Generated 5 figures (PNG + PDF) in", FIG_DIR)


if __name__ == "__main__":
    main()
