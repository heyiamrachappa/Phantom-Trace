#!/usr/bin/env python3
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "results" / "figures_v11"
OUT_DIR.mkdir(parents=True, exist_ok=True)

NAVY = "#1B365D"
TEAL = "#2A9D8F"
CORAL = "#C0392B"
AMBER = "#D97706"
SLATE = "#64748B"

plt.rcParams.update({
    "font.family": "DejaVu Serif",
    "font.size": 9.5,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.grid": True,
    "grid.alpha": 0.25,
    "grid.linestyle": "--",
})


def jload(rel: str) -> dict:
    with open(ROOT / rel) as f:
        return json.load(f)


def make_fig1(study: dict) -> None:
    cats = ["within_lab", "same_lab_cross_tool", "cross_lab_same_tool", "cross_lab_cross_tool"]
    labels = ["Within-Lab\n(same tool, n=45)", "Same-Lab\n(cross-tool, n=180)", "Cross-Lab\n(same tool, n=90)", "Cross-Lab\n(cross-tool, n=360)"]
    x = np.arange(len(cats))
    w = 0.36

    raw_m = [study["modes"]["raw"]["aggregates"][c]["mcc_mean"] for c in cats]
    raw_lo = [raw_m[i] - study["modes"]["raw"]["aggregates"][c]["mcc_ci95"][0] for i, c in enumerate(cats)]
    raw_hi = [study["modes"]["raw"]["aggregates"][c]["mcc_ci95"][1] - raw_m[i] for i, c in enumerate(cats)]
    raw_cf = [study["modes"]["raw"]["aggregates"][c]["catastrophic_fail_rate"] * 100 for c in cats]

    ded_m = [study["modes"]["dedup"]["aggregates"][c]["mcc_mean"] for c in cats]
    ded_lo = [ded_m[i] - study["modes"]["dedup"]["aggregates"][c]["mcc_ci95"][0] for i, c in enumerate(cats)]
    ded_hi = [study["modes"]["dedup"]["aggregates"][c]["mcc_ci95"][1] - ded_m[i] for i, c in enumerate(cats)]
    ded_cf = [study["modes"]["dedup"]["aggregates"][c]["catastrophic_fail_rate"] * 100 for c in cats]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.2, 4.1), gridspec_kw={"width_ratios": [1.35, 1.0]})

    ax1.bar(x - w / 2, raw_m, w, yerr=[raw_lo, raw_hi], capsize=3, color=SLATE, alpha=0.88, label="Raw (with duplicates)")
    ax1.bar(x + w / 2, ded_m, w, yerr=[ded_lo, ded_hi], capsize=3, color=NAVY, alpha=0.95, label="Strict pre-split dedup (0% overlap)")
    ax1.axhline(0, color="#222", lw=0.8)
    ax1.set_xticks(x)
    ax1.set_xticklabels(labels, fontsize=8.3)
    ax1.set_ylabel("Mean MCC (95% bootstrap CI)")
    ax1.set_ylim(-0.38, 1.08)
    ax1.set_title("(a) Mean MCC: Raw vs. Pre-Split Dedup", fontweight="bold", fontsize=10)
    ax1.legend(loc="upper right", fontsize=8, frameon=True)
    for i in range(len(cats)):
        va_r = "bottom" if raw_m[i] >= 0 else "top"
        off_r = 0.03 if raw_m[i] >= 0 else -0.04
        ax1.text(x[i] - w / 2, raw_m[i] + off_r + (raw_hi[i] if raw_m[i] >= 0 else -raw_lo[i]), f"{raw_m[i]:+.2f}", ha="center", va=va_r, fontsize=7.2, color="#333")
        va_d = "bottom" if ded_m[i] >= 0 else "top"
        off_d = 0.03 if ded_m[i] >= 0 else -0.04
        ax1.text(x[i] + w / 2, ded_m[i] + off_d + (ded_hi[i] if ded_m[i] >= 0 else -ded_lo[i]), f"{ded_m[i]:+.2f}", ha="center", va=va_d, fontsize=7.2, color=NAVY, fontweight="bold")

    ax2.bar(x - w / 2, raw_cf, w, color=SLATE, alpha=0.85, label="Raw")
    ax2.bar(x + w / 2, ded_cf, w, color=CORAL, alpha=0.90, label="Dedup")
    ax2.set_xticks(x)
    ax2.set_xticklabels(["Within", "Same-Lab\nX-Tool", "Cross-Lab\nSame-Tool", "Cross-Lab\nX-Tool"], fontsize=8.3)
    ax2.set_ylabel("Catastrophic Failure Rate (%)")
    ax2.set_ylim(0, 76)
    ax2.set_title("(b) Catastrophic Failures (MCC < -0.10 or FPR > 0.35)", fontweight="bold", fontsize=9.5)
    ax2.legend(loc="upper left", fontsize=8, frameon=True)
    for i in range(len(cats)):
        ax2.text(x[i] - w / 2, raw_cf[i] + 1.5, f"{raw_cf[i]:.1f}%", ha="center", fontsize=7.0, color="#333")
        ax2.text(x[i] + w / 2, ded_cf[i] + 1.5, f"{ded_cf[i]:.1f}%", ha="center", fontsize=7.0, color=CORAL, fontweight="bold")

    fig.tight_layout()
    fig.savefig(OUT_DIR / "fig1_v11_raw_vs_dedup.png", dpi=300)
    fig.savefig(OUT_DIR / "fig1_v11_raw_vs_dedup.pdf")
    plt.close(fig)


def make_fig2(abl: dict) -> None:
    keys = ["dir_unidir", "byte_payload", "fin_split_true", "byte_frame", "keep_syn_retx", "iat_exact", "idle_60s", "idle_120s"]
    pretty = ["Direction:\nUnidir", "Byte def:\nPayload", "TCP FIN\nsplit", "Byte def:\nL2 Frame", "Keep SYN\nretx", "Exact packet\nIAT", "Idle timeout:\n60 s", "Idle timeout:\n120 s"]
    y = np.arange(len(keys))
    h = 0.35

    r_same = [abl["results"]["raw"][k]["same_lab_mean_delta_mcc"] for k in keys]
    d_same = [abl["results"]["dedup"][k]["same_lab_mean_delta_mcc"] for k in keys]
    r_x = [abl["results"]["raw"][k]["cross_lab_mean_delta_mcc"] for k in keys]
    d_x = [abl["results"]["dedup"][k]["cross_lab_mean_delta_mcc"] for k in keys]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9.8, 4.3), sharey=True)
    ax1.barh(y + h / 2, r_same, h, color=SLATE, alpha=0.85, label="Raw")
    ax1.barh(y - h / 2, d_same, h, color=NAVY, alpha=0.95, label="Dedup")
    ax1.axvline(0, color="#222", lw=0.8)
    ax1.set_yticks(y)
    ax1.set_yticklabels(pretty, fontsize=8.5)
    ax1.invert_yaxis()
    ax1.set_xlabel("Mean ΔMCC vs. Zeek-IP baseline")
    ax1.set_xlim(-0.68, 0.16)
    ax1.set_title("(a) Same-Lab Single-Setting Impact", fontweight="bold", fontsize=10)
    ax1.legend(loc="lower left", fontsize=8)

    ax2.barh(y + h / 2, r_x, h, color=SLATE, alpha=0.85, label="Raw")
    ax2.barh(y - h / 2, d_x, h, color=TEAL, alpha=0.95, label="Dedup")
    ax2.axvline(0, color="#222", lw=0.8)
    ax2.set_xlabel("Mean ΔMCC vs. Zeek-IP baseline")
    ax2.set_xlim(-0.22, 0.20)
    ax2.set_title("(b) Cross-Lab Single-Setting Impact", fontweight="bold", fontsize=10)
    ax2.legend(loc="lower left", fontsize=8)

    fig.tight_layout()
    fig.savefig(OUT_DIR / "fig2_v11_single_var_ablations.png", dpi=300)
    fig.savefig(OUT_DIR / "fig2_v11_single_var_ablations.pdf")
    plt.close(fig)


def make_fig3(study: dict) -> None:
    rs = study["disjoint_small_label_audit"]["raw_summary"]["detectors"]
    ds = study["disjoint_small_label_audit"]["dedup_summary"]["detectors"]
    order = ["psri_pf", "mmd", "rank_w1_mean", "ks_mean", "labeled_k10", "labeled_k25", "labeled_k50", "labeled_k100"]
    labels = ["PSRI-PF\n(unlab.)", "MMD\n(unlab.)", "Rank-W1\n(unlab.)", "KS mean\n(unlab.)", "Labeled\nk=10", "Labeled\nk=25", "Labeled\nk=50", "Labeled\nk=100"]
    x = np.arange(len(order))
    w = 0.36
    rv = [rs[k]["auroc"] for k in order]
    dv = [ds[k]["auroc"] for k in order]

    fig, ax = plt.subplots(figsize=(8.6, 4.0))
    ax.bar(x - w / 2, rv, w, color=SLATE, alpha=0.85, label="Raw (n=900, 562 unsafe)")
    ax.bar(x + w / 2, dv, w, color=[CORAL] * 4 + [TEAL] * 4, alpha=0.92, label="Dedup (n=900, 453 unsafe; 0% overlap)")
    ax.axhline(0.5, color="#333", lw=1.0, ls=":", label="Random chance (0.50)")
    ax.axvline(3.5, color="#888", lw=0.9, ls="--")
    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=8.4)
    ax.set_ylabel("Failure-Detection AUROC")
    ax.set_ylim(0.2, 1.0)
    ax.set_title("Capture- & Time-Disjoint Unsafe-Deployment Detection (3 Real Labs × 5 Real Tools)", fontweight="bold", fontsize=10)
    for i in range(len(order)):
        bb = dict(boxstyle="square,pad=0.08", facecolor="white", edgecolor="none", alpha=0.88)
        ax.text(x[i] - w / 2, rv[i] + 0.012, f"{rv[i]:.2f}", ha="center", fontsize=7.0, color="#333", bbox=bb)
        ax.text(x[i] + w / 2, dv[i] + 0.012, f"{dv[i]:.2f}", ha="center", fontsize=7.0, color="#111", fontweight="bold", bbox=bb)
    ax.legend(loc="upper left", fontsize=8, frameon=True)
    fig.tight_layout()
    fig.savefig(OUT_DIR / "fig3_v11_disjoint_audit.png", dpi=300)
    fig.savefig(OUT_DIR / "fig3_v11_disjoint_audit.pdf")
    plt.close(fig)


def make_fig4(rev: dict, unsw: dict) -> None:
    def _find(pair_str):
        for d in rev["diagnoses"]:
            if d["pair"] == pair_str:
                return d
        return None

    d_iot_ff = _find("[dedup] lab1_ctu_iot23__zeek_7_0_5_ip -> lab2_farmflow__zeek_7_0_5_ip")
    d_dapt_ff = _find("[dedup] lab3_dapt2020_asu__zeek_7_0_5_ip -> lab2_farmflow__zeek_7_0_5_ip")
    feats = ["flow_duration", "flow_packet_count", "flow_bytes", "flow_size_mean", "flow_interval_mean"]
    fpretty = ["Duration", "Packets", "Bytes", "Mean\nPkt Size", "Mean\nIAT"]
    x = np.arange(len(feats))
    w = 0.25

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.2, 4.1), gridspec_kw={"width_ratios": [1.05, 1.2]})
    if d_iot_ff and d_dapt_ff:
        a_iot = [d_iot_ff["features"][f]["source"]["single_feat_auc"] for f in feats]
        a_ff = [d_iot_ff["features"][f]["target"]["single_feat_auc"] for f in feats]
        a_dapt = [d_dapt_ff["features"][f]["source"]["single_feat_auc"] for f in feats]
        ax1.bar(x - w, a_iot, w, color=NAVY, label="CTU IoT-23")
        ax1.bar(x, a_dapt, w, color=TEAL, label="DAPT-2020")
        ax1.bar(x + w, a_ff, w, color=CORAL, label="Farm-Flow")
        ax1.axhline(0.5, color="#333", lw=0.9, ls=":")
        ax1.set_xticks(x)
        ax1.set_xticklabels(fpretty, fontsize=8.3)
        ax1.set_ylabel("Single-Feature ROC-AUC (attack = 1)")
        ax1.set_ylim(0, 1.05)
        ax1.set_title("(a) Direction Flip Across Real Labs (Zeek IP, dedup)", fontweight="bold", fontsize=9.6)
        ax1.legend(loc="upper right", fontsize=7.8)

    ch = unsw["summary"]["changed_ge_0_02"]
    top = sorted(ch, key=lambda r: abs(r["delta_mcc"]), reverse=True)[:12]
    lbls = [f"{r['cohort'].replace('__5_core',' (5c)').replace('__11_si',' (11s)').replace('dos_','DoS ')} · {r['model']}" for r in top]
    vals = [r["delta_mcc"] for r in top]
    cols = [TEAL if v >= 0 else CORAL for v in vals]
    yy = np.arange(len(top))
    ax2.barh(yy, vals, color=cols, alpha=0.9)
    ax2.axvline(0, color="#222", lw=0.8)
    ax2.set_yticks(yy)
    ax2.set_yticklabels(lbls, fontsize=7.3)
    ax2.invert_yaxis()
    ax2.set_xlabel("ΔMCC (Fixed UNSW IAT 1.06× − Old Bug 2.14×)")
    ax2.set_title("(b) Top 12 UNSW IAT-Fix Shifts (57/77 cells |Δ|≥0.02)", fontweight="bold", fontsize=9.5)
    for i, v in enumerate(vals):
        ax2.text(v + (0.015 if v >= 0 else -0.015), i, f"{v:+.2f}", va="center", ha="left" if v >= 0 else "right", fontsize=6.9)
    ax2.set_xlim(-0.55, 0.52)

    fig.tight_layout()
    fig.savefig(OUT_DIR / "fig4_v11_reversals_and_unsw.png", dpi=300)
    fig.savefig(OUT_DIR / "fig4_v11_reversals_and_unsw.pdf")
    plt.close(fig)


def make_fig5(pb: dict, mp: dict) -> None:
    groups = [
        ("Existing\nPooled (351)", pb["existing_data"]["pooled_351"]["baseline_mmd"]),
        ("Existing\n28 Dir.", pb["existing_data"]["dedup_5core_directions_28"]["baseline_mmd"]),
        ("Unseen\nHIKARI (72)", pb["existing_data"]["unseen_hikari_72"]["baseline_mmd"]),
        ("IoT-23\nAll (216)", pb["external_iot23"]["all_obs"]["baseline_mmd"]),
        ("IoT-23\n5-Core (135)", pb["external_iot23"]["5_core_obs"]["baseline_mmd"]),
        ("IoT-23\n5c Dir (15)", pb["external_iot23"]["5_core_directions"]["baseline_mmd"]),
    ]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9.8, 3.9))
    y = np.arange(len(groups))
    ds = [g[1]["delta_auroc"] for g in groups]
    los = [ds[i] - g[1]["ci95"][0] for i, g in enumerate(groups)]
    his = [g[1]["ci95"][1] - ds[i] for i, g in enumerate(groups)]
    ax1.errorbar(ds, y, xerr=[los, his], fmt="o", color=NAVY, capsize=4, markersize=6)
    ax1.axvline(0, color=CORAL, ls="--", lw=1.0)
    ax1.set_yticks(y)
    ax1.set_yticklabels([g[0] for g in groups], fontsize=8.1)
    ax1.invert_yaxis()
    ax1.set_xlabel("Paired ΔAUROC (PSRI-PF − MMD, 95% CI)")
    ax1.set_title("(a) PSRI-PF vs. MMD (Negative Result)", fontweight="bold", fontsize=9.8)

    pols = ["none", "coral", "mmd_gated", "psri_pf_coral", "psri_pf_abstain"]
    plbls = ["No adapt", "CORAL", "MMD-gated", "PSRI-PF\n+CORAL", "PSRI-PF\nabstain"]
    cfs = [mp["policy_summary"][p]["catastrophic_failure_pct_accepted"] for p in pols]
    covs = [mp["policy_summary"][p]["coverage_pct"] for p in pols]
    xx = np.arange(len(pols))
    ax2.bar(xx, cfs, color=[SLATE, TEAL, AMBER, NAVY, CORAL], alpha=0.92)
    ax2.set_xticks(xx)
    ax2.set_xticklabels(plbls, fontsize=8.0)
    ax2.set_ylabel("Catastrophic Failure % (Accepted)")
    ax2.set_ylim(0, 48)
    ax2.set_title("(b) 1,500-Cell Adaptation Benchmark", fontweight="bold", fontsize=9.8)
    for i, (cf, cv) in enumerate(zip(cfs, covs)):
        ax2.text(xx[i], cf + 1.0, f"{cf:.1f}%\n({cv:.0f}% cov)", ha="center", fontsize=6.9)

    fig.tight_layout()
    fig.savefig(OUT_DIR / "fig5_v11_supplement_psri_adaptation.png", dpi=300)
    fig.savefig(OUT_DIR / "fig5_v11_supplement_psri_adaptation.pdf")
    plt.close(fig)


def main():
    study = jload("results/v11/v11_real_tools_study_results.json")
    abl = jload("results/v11/v11_python_single_var_ablations.json")
    rev = jload("results/v11/v11_reversal_diagnosis.json")
    unsw = jload("results/v11/v11_unsw_iat_fix_comparison.json")
    pb = jload("results/metrics/v9_paired_bootstrap_psri.json")
    mp = jload("results/calibration/v9_multi_partition_adaptation.json")
    make_fig1(study)
    make_fig2(abl)
    make_fig3(study)
    make_fig4(rev, unsw)
    make_fig5(pb, mp)
    print("Generated 5 V11 figures in", OUT_DIR)


if __name__ == "__main__":
    main()
