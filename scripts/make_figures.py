#!/usr/bin/env python3
"""Generate all 8 publication-grade 300-DPI figures for PhantomTrace V5 from results/ JSONs."""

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
FIGS_DIR = RESULTS_DIR / "figures"

MODEL_SHORT = {
    "random_forest": "RF",
    "xgboost": "XGB",
    "lightgbm": "LGBM",
    "catboost": "CatB",
    "svm": "SVM",
    "isolation_forest": "IF",
    "mlp": "MLP",
    "autoencoder": "AE",
    "ft_transformer": "FT-T",
}
MODELS_ALL = list(MODEL_SHORT.keys())


def _load(rel: str) -> dict:
    with open(RESULTS_DIR / rel) as f:
        return json.load(f)


def make_all_figures() -> list[str]:
    FIGS_DIR.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "font.size": 8.5,
        "axes.titlesize": 10.0,
        "axes.titleweight": "bold",
        "axes.labelsize": 8.8,
        "xtick.labelsize": 7.8,
        "ytick.labelsize": 7.8,
        "legend.fontsize": 7.5,
    })

    splits = _load("v4_splits_report.json")
    prim = _load("metrics/primary_benchmark.json")
    dos = _load("metrics/dos_cross_dataset.json")
    oper = _load("metrics/operational_prevalence.json")
    psri = _load("metrics/psri_loco_validation.json")
    cal_adapt = _load("calibration/v4_calibration_adaptation.json")
    stats = _load("metrics/v4_statistics_and_shift.json")
    unit_dedup = _load("ablation/unit_cleaning_dedup.json")
    imp = _load("shap/v4_importance.json")
    forensic = _load("ablation/v5_forensic_ablations.json") if (RESULTS_DIR / "ablation/v5_forensic_ablations.json").exists() else {}

    # 1. Architecture & PSRI Decision Workflow (with generous padding -> 0 clipping)
    fig, ax = plt.subplots(figsize=(11.0, 4.8), dpi=300)
    ax.set_xlim(0, 100)
    ax.set_ylim(-1, 48)
    ax.axis("off")

    def box(x, y, w, h, title, body, fc="#F0F4F8", ec="#1E3A5F"):
        ax.add_patch(patches.FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.6,rounding_size=1.2", facecolor=fc, edgecolor=ec, lw=1.4))
        ax.text(x + w / 2, y + h - 1.6, title, ha="center", va="top", fontweight="bold", fontsize=8.3, color="#0F172A")
        ax.text(x + w / 2, y + h / 2 - 1.4, body, ha="center", va="center", fontsize=7.3, color="#334155")

    def arrow(x1, y1, x2, y2):
        ax.annotate("", xy=(x2, y2), xytext=(x1, y1), arrowprops=dict(arrowstyle="-|>", color="#1E3A5F", lw=1.5))

    box(1.5, 24, 21, 16, "5 Corpora (6 Releases)", "CIC-IDS-2017 (Cleaned+Raw)\nCSE-CIC-IDS2018 & UNSW-NB15\nNF-ToN-IoT-v2 & HIKARI-21/22", fc="#EFF6FF")
    box(1.5, 2.5, 21, 16, "SI Schema & Splits", "SI Seconds/s² + Schema Check\n28 Temporal, IP-Balanced,\nHIKARI, Cross-Corpus & LODO", fc="#ECFEFF")
    arrow(12.0, 23.3, 12.0, 19.2)

    box(26.5, 6, 22, 32, "9 Models (10 Seeds)",
        "RF, XGB, LGBM, CatBoost,\nSVM (RBF+Platt), IF, MLP,\nAutoencoder & FT-Transformer\n\nStrictly Inductive Splits\n(50/50 target_adapt/eval)",
        fc="#F0FDF4", ec="#166534")
    arrow(23.2, 31, 25.8, 26)
    arrow(23.2, 10.5, 25.8, 18)

    box(52.5, 6, 23, 32, "Label-Free PSRI Profile",
        "Axis A: Schema Gap (r_schema)\nAxis B: Rank ECDF-W1 & OOD\nAxis C: Dup & Kish N_eff Flag\nAxis D: Signed Score Shift\n\n3 Execution Outcomes:\nDeploy / Adapt / Abstain",
        fc="#FEFCE8", ec="#854D0E")
    arrow(49.2, 22, 51.8, 22)

    box(79.5, 6, 19, 32, "Audits & LOTDO Stats",
        "Stratified Cluster CIs\nBenign/Attack IP Wilcoxon\nAlerts/10k & P@1000\n20-Draw Low-Prevalence\n6-Fold LOTDO & AUSUC",
        fc="#FAF5FF", ec="#6B21A8")
    arrow(76.2, 22, 78.8, 22)

    ax.text(50, 44.8, "PhantomTrace: Shift-Risk Prediction, Cluster Auditing, and Gated Adaptation Architecture",
            ha="center", va="center", fontweight="bold", fontsize=10.4, color="#0F172A")
    fig.savefig(FIGS_DIR / "fig1_architecture.png", bbox_inches="tight", pad_inches=0.35, dpi=300)
    fig.savefig(FIGS_DIR / "fig1_architecture.pdf", bbox_inches="tight", pad_inches=0.35)
    plt.close(fig)

    # 2. Cross-Corpus, HIKARI & LODO Transfer Heatmap Matrix (Recon/Ext 5_core across 20 cohorts x 9 models)
    COHORT_LABELS = {
        "time_wise": "Time-Wise",
        "time_wise_ip_disjoint": "Time-Wise (0-IP)",
        "host_wise": "Host-Wise",
        "host_wise_balanced": "Host-Bal",
        "unsw_to_cic": "UNSW→CIC",
        "cic_to_unsw": "CIC→UNSW",
        "unsw_to_ton": "UNSW→ToN",
        "cic_to_ton": "CIC→ToN",
        "cic17_to_cic18": "CIC17→CIC18",
        "unsw_to_cic18": "UNSW→CIC18",
        "lodo_to_cic17": "LODO→CIC17",
        "lodo_to_unsw": "LODO→UNSW",
        "lodo_to_ton": "LODO→ToN",
        "lodo_to_cic18": "LODO→CIC18",
        "hikari_21_to_22_longitudinal": "HIKARI-21→22",
        "cic17_to_hikari21": "CIC17→HK21",
        "unsw_to_hikari21": "UNSW→HK21",
        "cic18_to_hikari21": "CIC18→HK21",
        "hikari21_to_cic17": "HK21→CIC17",
        "lodo_to_hikari21": "LODO→HK21",
    }
    cohorts_h = list(prim["results"].keys())
    mat = np.array([[prim["results"][c]["5_core"][m]["mcc"]["mean"] for m in MODELS_ALL] for c in cohorts_h])
    fig, ax = plt.subplots(figsize=(10.6, 7.6), dpi=300)
    im = ax.imshow(mat, cmap="RdYlGn", vmin=-0.4, vmax=1.0, aspect="auto")
    ax.set_xticks(np.arange(len(MODELS_ALL)))
    ax.set_xticklabels([MODEL_SHORT[m] for m in MODELS_ALL])
    ax.set_yticks(np.arange(len(cohorts_h)))
    ax.set_yticklabels([COHORT_LABELS.get(c, c) for c in cohorts_h], fontsize=7.5)
    for i in range(mat.shape[0]):
        for j in range(mat.shape[1]):
            v = mat[i, j]
            col = "white" if v < -0.15 or v > 0.78 else "black"
            ax.text(j, i, f"{v:+.2f}", ha="center", va="center", fontsize=6.8, color=col, fontweight="bold")
    cbar = fig.colorbar(im, ax=ax, shrink=0.88)
    cbar.set_label("Mean MCC (10 Seeds, 5-Core)")
    ax.set_title("Generalization Heatmap Across 20 Temporal, IP-Balanced, HIKARI-21/22, Cross-Corpus & LODO Cohorts (5-Core)")
    fig.tight_layout()
    fig.savefig(FIGS_DIR / "fig2_transfer_heatmap.png", bbox_inches="tight", dpi=300)
    fig.savefig(FIGS_DIR / "fig2_transfer_heatmap.pdf", bbox_inches="tight")
    plt.close(fig)

    # 3. Scale-Free Feature Shift & Probability Saturation Diagnostics
    fig, axes = plt.subplots(1, 2, figsize=(11.0, 4.3), dpi=300)
    dirs = ["cic_to_unsw", "unsw_to_cic", "cic17_to_cic18", "unsw_to_ton", "cic17_to_hikari21", "hikari_21_to_22_longitudinal"]
    dlbls = ["CIC17→UNSW", "UNSW→CIC17", "CIC17→18", "UNSW→ToN", "CIC17→HK21", "HK21→22"]
    obs_df = pd.DataFrame(psri["per_observation_rows"])
    obs_5 = obs_df[obs_df["schema"] == "5_core"].groupby("cohort")[["r_w1", "r_ood", "r_supp"]].mean()
    xd = np.arange(len(dirs))
    axes[0].bar(xd - 0.25, [obs_5.loc[d, "r_w1"] for d in dirs], width=0.25, color="#1D4ED8", label="Rank ECDF-W1")
    axes[0].bar(xd, [obs_5.loc[d, "r_ood"] for d in dirs], width=0.25, color="#DC2626", label="OOD Tail Fraction")
    axes[0].bar(xd + 0.25, [obs_5.loc[d, "r_supp"] for d in dirs], width=0.25, color="#D97706", label="Support Gap")
    axes[0].set_xticks(xd)
    axes[0].set_xticklabels(dlbls, rotation=16, fontsize=7.3)
    axes[0].set_ylim(0, 1.05)
    axes[0].set_ylabel("Bounded Shift Magnitude [0, 1]")
    axes[0].set_title("(a) Scale-Free Feature Shift Components (5-Core)")
    axes[0].legend(loc="upper left", fontsize=7.2)
    axes[0].grid(axis="y", alpha=0.25)

    pdirs = ["cic_to_unsw", "unsw_to_cic", "cic17_to_cic18", "unsw_to_ton", "cic17_to_hikari21", "hikari_21_to_22_longitudinal"]
    s5 = [stats["probability_collapse_diagnostics"].get(d, {}).get("5_core", {}).get("frac_below_1e-6", 0.0) * 100 for d in pdirs]
    s11 = [stats["probability_collapse_diagnostics"].get(d, {}).get("11_si", {}).get("frac_below_1e-6", 0.0) * 100 for d in pdirs]
    axes[1].bar(xd - 0.18, s5, width=0.35, color="#0F766E", label="5-Core (Shared Support)")
    axes[1].bar(xd + 0.18, s11, width=0.35, color="#7C3AED", label="11-SI (Full/Imputed)")
    axes[1].set_xticks(xd)
    axes[1].set_xticklabels(dlbls, rotation=16, fontsize=7.3)
    axes[1].set_ylim(0, 70)
    axes[1].set_ylabel("% MLP Probabilities < 10⁻⁶")
    axes[1].set_title("(b) Schema-Specific Extreme Probability Saturation")
    axes[1].legend(loc="upper left", ncol=2, fontsize=7.3)
    axes[1].grid(axis="y", alpha=0.25)
    fig.tight_layout()
    fig.savefig(FIGS_DIR / "fig3_shift_and_saturation.png", bbox_inches="tight", dpi=300)
    fig.savefig(FIGS_DIR / "fig3_shift_and_saturation.pdf", bbox_inches="tight")
    plt.close(fig)

    # 4. PSRI Empirical Predictive Power (Scatter vs MCC & Benchmark Bar Comparison)
    fig, axes = plt.subplots(1, 2, figsize=(10.8, 4.2), dpi=300)
    colors_fam = {"random_forest": "#1D4ED8", "xgboost": "#1D4ED8", "lightgbm": "#1D4ED8", "catboost": "#1D4ED8",
                  "svm": "#DC2626", "mlp": "#059669", "ft_transformer": "#059669", "isolation_forest": "#7C3AED", "autoencoder": "#7C3AED"}
    fam_lbls = {"xgboost": "Tree Ensembles", "svm": "RBF SVM", "ft_transformer": "Neural (MLP / FT-T)", "isolation_forest": "Anomaly (IF / AE)"}
    for m in MODELS_ALL:
        sub = obs_df[obs_df["model"] == m]
        axes[0].scatter(sub["psri_shift_nor"], sub["target_mcc"], alpha=0.72, s=26, color=colors_fam[m], label=fam_lbls.get(m))
    axes[0].axhline(0.20, color="#94A3B8", ls="--", lw=1.0, label="Failure Cutoff (MCC=0.2)")
    axes[0].set_xlabel("PSRI Data-Shift Index (Strictly Unlabeled)")
    axes[0].set_ylabel("Observed Target MCC")
    axes[0].set_title(f"(a) PSRI-Shift vs Target MCC (N={len(obs_df)} Runs)")
    axes[0].grid(alpha=0.25)
    axes[0].legend(loc="upper right", fontsize=7.0, framealpha=0.94)

    comp_keys = ["baseline_ks", "baseline_mmd", "baseline_c2st", "r_w1", "r_ood", "psri_shift_nor", "psri_joint_nor", "psri_pf_nor", "psri_lotdo_full_prob"]
    comp_lbls = ["KS", "MMD", "C2ST", "ECDF-W1", "OOD-Tail", "PSRI-Orig", "PSRI-Joint", "PSRI-PF", "LOTDO-Full"]
    mb = psri["dedup_5core_cohort_benchmark"]
    a3_ded = forensic.get("a3_lotdo_and_psri_diagnostics", {}).get("lotdo_and_subset_auroc", {}).get("dedup_cohorts_28", {})
    aucs = [
        a3_ded["psri_pf_nor"]["auroc"] if (k == "psri_pf_nor" and "psri_pf_nor" in a3_ded) else mb[k]["fail_auroc"]
        for k in comp_keys
    ]
    rhos = [
        abs(a3_ded["psri_pf_nor"]["spearman_mcc"]) if (k == "psri_pf_nor" and "psri_pf_nor" in a3_ded) else abs(mb[k]["spearman_mean_mcc"])
        for k in comp_keys
    ]
    xk = np.arange(len(comp_keys))
    axes[1].bar(xk - 0.18, aucs, width=0.35, color="#1E3A5F", label="Fail AUROC (28 Directions)")
    axes[1].bar(xk + 0.18, rhos, width=0.35, color="#0284C7", label="|Spearman ρ| w/ MCC")
    axes[1].set_xticks(xk)
    axes[1].set_xticklabels(comp_lbls, rotation=24, fontsize=7.3)
    axes[1].set_ylim(0.30, 1.18)
    axes[1].set_title("(b) Deduplicated Direction Benchmark (5-Core, 28 Directions)")
    axes[1].legend(loc="upper center", ncol=2, fontsize=7.8, framealpha=0.94)
    axes[1].grid(axis="y", alpha=0.25)
    fig.tight_layout()
    fig.savefig(FIGS_DIR / "fig4_psri_validation.png", bbox_inches="tight", dpi=300)
    fig.savefig(FIGS_DIR / "fig4_psri_validation.pdf", bbox_inches="tight")
    plt.close(fig)

    # 5. Host Skew ($N_eff$) & Cluster-Balanced CI Comparison
    fig, axes = plt.subplots(1, 2, figsize=(10.8, 4.2), dpi=300)
    for cname, col, lbl in [("host_wise", "#DC2626", f"Natural host_wise (N_eff={splits['host_wise']['test']['cluster_stats']['kish_n_eff']})"),
                            ("host_wise_balanced", "#059669", f"Balanced host_wise (N_eff={splits['host_wise_balanced']['test']['cluster_stats']['kish_n_eff']})")]:
        ids = pd.read_parquet(ROOT / "splits" / cname / "test_ids.parquet")["IPV4_SRC_ADDR"].value_counts().to_numpy()
        cum_flows = np.cumsum(ids) / np.sum(ids)
        pct_ips = np.linspace(0, 100, len(cum_flows))
        axes[0].plot(pct_ips, cum_flows * 100, lw=2.0, color=col, label=lbl)
    axes[0].plot([0, 100], [0, 100], ls=":", color="gray", label="Uniform IP Volume")
    axes[0].set_xlabel("% Ranked Test Source IPs (Highest Volume First)")
    axes[0].set_ylabel("Cumulative % of Test Flows")
    axes[0].set_title("(a) IP Volume Concentration in NF-ToN-IoT-v2")
    axes[0].legend(loc="lower right")
    axes[0].grid(alpha=0.25)

    ci_mods = ["random_forest", "xgboost", "catboost", "svm", "mlp", "ft_transformer"]
    ym = np.arange(len(ci_mods))
    for offset, cname, col, lbl in [(-0.15, "host_wise", "#DC2626", "Natural host_wise"), (0.15, "host_wise_balanced", "#059669", "Balanced IP-Capped")]:
        means = [prim["results"][cname]["5_core"][m]["mcc"]["mean"] for m in ci_mods]
        los = [m_val - stats["bootstrap_cis_95"][cname][m]["mcc_ci95"][0] for m_val, m in zip(means, ci_mods)]
        his = [stats["bootstrap_cis_95"][cname][m]["mcc_ci95"][1] - m_val for m_val, m in zip(means, ci_mods)]
        axes[1].errorbar(means, ym + offset, xerr=[los, his], fmt="o", color=col, capsize=3.5, lw=1.6, label=lbl)
    axes[1].set_yticks(ym)
    axes[1].set_yticklabels([MODEL_SHORT[m] for m in ci_mods])
    axes[1].axvline(0, color="black", lw=0.8)
    axes[1].set_xlabel("MCC (with 95% IP-Cluster Bootstrap CI)")
    axes[1].set_title("(b) Cluster Uncertainty: Skewed vs Balanced IPs")
    axes[1].legend(loc="lower left", fontsize=7.8, framealpha=0.94)
    axes[1].grid(axis="x", alpha=0.25)
    fig.tight_layout()
    fig.savefig(FIGS_DIR / "fig5_host_skew_and_cis.png", bbox_inches="tight", dpi=300)
    fig.savefig(FIGS_DIR / "fig5_host_skew_and_cis.pdf", bbox_inches="tight")
    plt.close(fig)

    # 6. Inductive CORAL/+Q Decomposition & 60-Cell Policy Portfolio Trade-Off
    fig, axes = plt.subplots(1, 2, figsize=(11.2, 4.4), dpi=300)
    if "a1_adaptation_decomposition" in forensic:
        cad = forensic["a1_adaptation_decomposition"]["cohort_avg_decomposition"]
        dcohs = ["unsw_to_cic", "cic_to_unsw", "cic17_to_cic18", "hikari_21_to_22_longitudinal"]
        dlbls_d = ["UNSW→CIC", "CIC→UNSW", "CIC17→18", "HIKARI 21→22"]
        xd_a = np.arange(len(dcohs))
        for j, (mk, col, lbl) in enumerate([
            ("none", "#64748B", "None (p≥0.5)"),
            ("none+Q", "#F59E0B", "None+Q (Thresh Only)"),
            ("coral", "#2563EB", "CORAL (Align Only)"),
            ("coral+Q", "#DC2626", "CORAL+Q (Align+Thresh)"),
        ]):
            vals = [cad[c][mk]["mcc"] for c in dcohs]
            axes[0].bar(xd_a + (j - 1.5) * 0.19, vals, width=0.19, color=col, label=lbl)
        axes[0].axhline(0, color="black", lw=0.8)
        axes[0].set_xticks(xd_a)
        axes[0].set_xticklabels(dlbls_d, fontsize=7.6)
        axes[0].set_ylim(-0.28, 0.86)
        axes[0].set_ylabel("6-Model Mean MCC (Target Eval)")
        axes[0].set_title("(a) CORAL Alignment vs Quantile-Shift Decomposition")
        axes[0].legend(fontsize=6.8, loc="upper left", ncol=2, framealpha=0.95)
        axes[0].grid(axis="y", alpha=0.25)

        ps = forensic["a1_adaptation_decomposition"]["portfolio_summary"]
        pol_plot = [
            ("none", "None", "#64748B", (-52, -4)),
            ("none+Q", "None+Q", "#F59E0B", (-55, 8)),
            ("coral", "CORAL", "#2563EB", (10, -10)),
            ("coral+Q", "CORAL+Q", "#DC2626", (-60, -14)),
            ("mmd_gated", "MMD-Gate", "#7C3AED", (-56, 8)),
            ("psri_orig_gated", "PSRI-Orig Gate", "#EA580C", (10, -8)),
            ("psri_pf_coral_only", "PSRI-PF+CORAL", "#059669", (10, 14)),
            ("psri_pf_abstain_only", "PSRI-PF Abstain", "#0F766E", (-66, 18)),
        ]
        for pk, plbl, col, off in pol_plot:
            row = ps[pk]
            x = row["accepted_mean_fpr"] * 100.0
            y = row["accepted_mean_mcc"]
            sz = 35 + row["catastrophic_failure_events"] * 4.5
            axes[1].scatter(x, y, s=sz, color=col, alpha=0.85, edgecolors="#0F172A", lw=0.7)
            axes[1].annotate(
                f"{plbl}\n({row['catastrophic_failure_events']}/{int(round(row['coverage_pct']*0.6))} fail)",
                xy=(x, y), xytext=off, textcoords="offset points", fontsize=6.5, color="#0F172A", fontweight="bold",
                arrowprops=dict(arrowstyle="-", color="#64748B", lw=0.6, shrinkA=0, shrinkB=4),
            )
        axes[1].axhline(0, color="black", lw=0.7, ls=":")
        axes[1].set_xlim(1, 63)
        axes[1].set_ylim(-0.02, 0.205)
        axes[1].set_xlabel("Accepted Mean FPR (%) on Held-Out Target")
        axes[1].set_ylabel("Accepted Mean MCC (60-Cell Portfolio)")
        axes[1].set_title("(b) 60-Cell Portfolio Trade-Off (Bubble Area ∝ Failures)")
        axes[1].grid(alpha=0.25)
    fig.tight_layout()
    fig.savefig(FIGS_DIR / "fig6_adaptation_pareto.png", bbox_inches="tight", dpi=300)
    fig.savefig(FIGS_DIR / "fig6_adaptation_pareto.pdf", bbox_inches="tight")
    plt.close(fig)

    # 7. Operational Low-Prevalence Curves (20-Draw Alerts/10k & Fixed-FPR Recall across 0.1%-10%)
    fig, axes = plt.subplots(1, 2, figsize=(10.8, 4.2), dpi=300)
    pkeys = ["prev_0.001", "prev_0.01", "prev_0.05", "prev_0.1"]
    plbls = ["0.1%", "1%", "5%", "10%"]
    for c_key, ls, m_key, col, lbl in [
        ("time_wise", "-", "catboost", "#059669", "Time-Wise CatBoost"),
        ("host_wise_balanced", "--", "catboost", "#1D4ED8", "Host-Bal CatBoost"),
        ("host_wise_balanced", ":", "svm", "#DC2626", "Host-Bal SVM"),
        ("cic17_to_cic18", "-.", "xgboost", "#D97706", "CIC17→18 XGBoost"),
    ]:
        if c_key not in oper["results"]:
            continue
        mccs = [oper["results"][c_key][pk]["models"][m_key]["mcc"]["mean"] for pk in pkeys]
        a10k = [oper["results"][c_key][pk]["models"][m_key]["alerts_per_10k"]["mean"] for pk in pkeys]
        axes[0].plot(plbls, mccs, ls=ls, marker="o", lw=1.8, color=col, label=lbl)
        axes[1].plot(plbls, a10k, ls=ls, marker="o", lw=1.8, color=col, label=lbl)
    axes[0].set_title("(a) 20-Draw Mean MCC vs Prevalence (0.1%–10%)")
    axes[0].set_ylabel("MCC")
    axes[0].grid(alpha=0.25)
    axes[1].set_title("(b) Alert Volume per 10,000 Flows (SOC Load)")
    axes[1].set_ylabel("Alerts per 10,000 Flows")
    axes[1].grid(alpha=0.25)
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", ncol=4, fontsize=8.2, frameon=True, bbox_to_anchor=(0.5, -0.02))
    fig.tight_layout(rect=[0, 0.06, 1, 1])
    fig.savefig(FIGS_DIR / "fig7_operational_prevalence_v4.png", bbox_inches="tight", dpi=300)
    fig.savefig(FIGS_DIR / "fig7_operational_prevalence_v4.pdf", bbox_inches="tight")
    plt.close(fig)

    # 8. DoS Parity + 20-Draw Cleaning/Dedup Ablation + Cross-Cohort Importance Rank Shift
    fig, axes = plt.subplots(1, 2, figsize=(10.8, 4.2), dpi=300)
    dos_show = ["dos_time_wise", "dos_host_wise_balanced", "dos_unsw_to_cic", "dos_cic_to_unsw", "dos_unsw_to_ton", "dos_cic17_to_cic18"]
    dos_lbls = ["DoS Time-Wise", "DoS Host-Bal", "DoS UNSW→CIC", "DoS CIC→UNSW", "DoS UNSW→ToN", "DoS CIC17→18"]
    xd2 = np.arange(len(dos_show))
    for i, m in enumerate(["xgboost", "catboost", "isolation_forest", "mlp", "ft_transformer"]):
        axes[0].bar(xd2 + (i - 2) * 0.15, [dos["results"][dc]["5_core"][m]["mcc"]["mean"] for dc in dos_show], width=0.15, label=MODEL_SHORT[m])
    axes[0].axhline(0, color="black", lw=0.8)
    axes[0].set_xticks(xd2)
    axes[0].set_xticklabels(dos_lbls, rotation=15)
    axes[0].set_ylim(-0.46, 1.15)
    axes[0].set_ylabel("Mean MCC (10 Seeds)")
    axes[0].set_title("(a) DoS / DDoS Intra-Corpus & Cross-Corpus Generalization")
    axes[0].legend(ncol=3, fontsize=7.0, loc="upper right", framealpha=0.94)
    axes[0].grid(axis="y", alpha=0.25)

    # Panel B: Cross-cohort XGBoost vs MLP importance rank correlation relative to time_wise
    ic = ["host_wise_balanced", "unsw_to_cic", "cic_to_unsw", "cic17_to_cic18", "unsw_to_ton", "cic17_to_hikari21", "hikari_21_to_22_longitudinal"]
    ic_l = ["Host-Bal", "UNSW→CIC", "CIC→UNSW", "CIC17→18", "UNSW→ToN", "CIC17→HK21", "HK21→22"]
    xi = np.arange(len(ic))
    rho_x = [imp["cross_cohort_rank_corr"]["xgboost"][f"time_wise_vs_{c}"]["spearman_rho"] for c in ic]
    rho_m = [imp["cross_cohort_rank_corr"]["mlp"][f"time_wise_vs_{c}"]["spearman_rho"] for c in ic]
    axes[1].bar(xi - 0.18, rho_x, width=0.35, color="#1D4ED8", label="XGBoost Rank Corr")
    axes[1].bar(xi + 0.18, rho_m, width=0.35, color="#DC2626", label="MLP Rank Corr")
    axes[1].axhline(0, color="black", lw=0.8)
    axes[1].set_xticks(xi)
    axes[1].set_xticklabels(ic_l, rotation=20, fontsize=7.0)
    axes[1].set_ylim(-1.05, 1.05)
    axes[1].set_ylabel("Spearman ρ vs. Time-Wise Attribution")
    axes[1].set_title("(b) Cross-Domain Feature Attribution Stability")
    axes[1].legend(loc="lower left")
    axes[1].grid(axis="y", alpha=0.25)
    fig.tight_layout()
    fig.savefig(FIGS_DIR / "fig8_dos_and_attribution.png", bbox_inches="tight", dpi=300)
    fig.savefig(FIGS_DIR / "fig8_dos_and_attribution.pdf", bbox_inches="tight")
    plt.close(fig)

    return sorted(p.name for p in FIGS_DIR.glob("*.png"))


if __name__ == "__main__":
    figs = make_all_figures()
    print(f"Generated {len(figs)} V5 figures -> {FIGS_DIR}")
