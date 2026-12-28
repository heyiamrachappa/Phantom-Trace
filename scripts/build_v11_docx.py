#!/usr/bin/env python3
import json
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[1]
FIG_DIR = ROOT / "results" / "figures_v11"


def jload(rel: str) -> dict:
    with open(ROOT / rel) as f:
        return json.load(f)


def set_cell_shading(cell, fill_hex: str) -> None:
    shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>')
    cell._tc.get_or_add_tcPr().append(shading)


def add_styled_table(doc: Document, headers: list[str], rows: list[list[str]], col_widths=None, font_sz: float = 7.8):
    tbl = doc.add_table(rows=1 + len(rows), cols=len(headers))
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    hdr_row = tbl.rows[0]
    for i, h in enumerate(headers):
        cell = hdr_row.cells[i]
        set_cell_shading(cell, "1B365D")
        p = cell.paragraphs[0]
        p.paragraph_format.space_before = Pt(2.5)
        p.paragraph_format.space_after = Pt(2.5)
        r = p.add_run(h)
        r.bold = True
        r.font.name = "DejaVu Serif"
        r.font.size = Pt(font_sz)
        r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
    for ridx, row_vals in enumerate(rows):
        row = tbl.rows[1 + ridx]
        fill = "F2F5F9" if ridx % 2 == 1 else "FFFFFF"
        for cidx, val in enumerate(row_vals):
            cell = row.cells[cidx]
            set_cell_shading(cell, fill)
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(1.8)
            p.paragraph_format.space_after = Pt(1.8)
            r = p.add_run(str(val))
            r.font.name = "DejaVu Serif"
            r.font.size = Pt(font_sz - 0.2)
    if col_widths:
        for row in tbl.rows:
            for i, w in enumerate(col_widths):
                row.cells[i].width = Inches(w)
    doc.add_paragraph("")
    return tbl


def init_doc(title_short: str) -> Document:
    doc = Document()
    for sec in doc.sections:
        sec.top_margin = Inches(0.8)
        sec.bottom_margin = Inches(0.8)
        sec.left_margin = Inches(0.75)
        sec.right_margin = Inches(0.75)
        hdr = sec.header.paragraphs[0]
        hdr.text = title_short
        hdr.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        for run in hdr.runs:
            run.font.name = "DejaVu Serif"
            run.font.size = Pt(7.8)
            run.font.color.rgb = RGBColor(0x66, 0x66, 0x66)
        ftr = sec.footer.paragraphs[0]
        ftr.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r1 = ftr.add_run("Page ")
        fld = OxmlElement("w:fldSimple")
        fld.set(qn("w:instr"), "PAGE")
        ftr._p.append(fld)
        r1.font.name = "DejaVu Serif"
        r1.font.size = Pt(8.2)
    normal = doc.styles["Normal"]
    normal.font.name = "DejaVu Serif"
    normal.font.size = Pt(9.8)
    normal.paragraph_format.line_spacing = 1.15
    normal.paragraph_format.space_after = Pt(4.5)
    return doc


def add_h(doc: Document, text: str, level: int = 1):
    h = doc.add_heading(text, level=level)
    for r in h.runs:
        r.font.name = "DejaVu Serif"
        r.font.color.rgb = RGBColor(0x1B, 0x36, 0x5D)
        r.font.size = Pt(13.0 if level == 1 else 10.6)
    h.paragraph_format.space_before = Pt(9 if level == 1 else 6)
    h.paragraph_format.space_after = Pt(3)
    return h


def add_p(doc: Document, text: str, bold_prefix: str | None = None):
    p = doc.add_paragraph()
    if bold_prefix:
        rb = p.add_run(bold_prefix)
        rb.bold = True
        rb.font.name = "DejaVu Serif"
        rb.font.size = Pt(9.8)
    r = p.add_run(text)
    r.font.name = "DejaVu Serif"
    r.font.size = Pt(9.8)
    return p


def add_fig(doc: Document, fname: str, caption: str, width_in: float = 6.7):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run().add_picture(str(FIG_DIR / fname), width=Inches(width_in))
    cp = doc.add_paragraph()
    cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = cp.add_run(caption)
    r.italic = True
    r.font.name = "DejaVu Serif"
    r.font.size = Pt(8.2)
    r.font.color.rgb = RGBColor(0x44, 0x44, 0x44)


def build_main_paper() -> None:
    ext = jload("results/v11/v11_real_tool_extraction_summary.json")
    val = jload("results/v11/v11_python_validator_check.json")
    study = jload("results/v11/v11_real_tools_study_results.json")
    abl = jload("results/v11/v11_python_single_var_ablations.json")
    rev = jload("results/v11/v11_reversal_diagnosis.json")
    unsw = jload("results/v11/v11_unsw_iat_fix_comparison.json")

    raw_a = study["modes"]["raw"]["aggregates"]
    ded_a = study["modes"]["dedup"]["aggregates"]
    ds_r = study["disjoint_small_label_audit"]["raw_summary"]["detectors"]
    ds_d = study["disjoint_small_label_audit"]["dedup_summary"]["detectors"]

    doc = init_doc("PhantomTrace V11: Real-Tool Flow Extraction, Deduplication & Disjoint Safety Audits")

    tp = doc.add_paragraph()
    tp.paragraph_format.space_before = Pt(3)
    tp.paragraph_format.space_after = Pt(5)
    tr = tp.add_run(
        "Isolating Real Flow-Exporter Choices, Deduplication, and Capture-Lab Shift "
        "in Cross-Network Intrusion Detection"
    )
    tr.bold = True
    tr.font.name = "DejaVu Serif"
    tr.font.size = Pt(16.0)
    tr.font.color.rgb = RGBColor(0x1B, 0x36, 0x5D)

    add_p(
        doc,
        "Rachappa R. Janakatti [ORCID: PENDING], [CONFIRM CO-AUTHOR SPELLING: Sushmita / Sushmitha; "
        "email: sushmithamk/sushithamk — confirm], [Guide / Co-Author — confirm] | "
        "Department of Computer Science and Engineering, BMS College of Engineering, Bengaluru, India | "
        "Target Journal: Computer Networks (Elsevier) — Research Article",
    )

    add_h(doc, "Highlights", level=1)
    highlights = [
        "Real tools on identical PCAPs drop mean MCC by 0.28 raw and 0.20 deduplicated.",
        "CICFlowMeter 0.5.0 double-counts pkt 1; NFStream 6.6.0 truncates sub-ms flows.",
        "Global pre-split deduplication flips cross-lab MCC from -0.18 to +0.03.",
        "Labeling 10 disjoint target flows hits 0.86 AUROC vs 0.47-0.52 unlabeled.",
        "Class-size inversions across 3 real labs flip all 5 core feature directions.",
    ]
    for hl in highlights:
        assert len(hl) <= 85, f"Highlight exceeds 85 chars ({len(hl)}): {hl}"
        p = doc.add_paragraph(style="List Bullet")
        r = p.add_run(hl)
        r.font.name = "DejaVu Serif"
        r.font.size = Pt(9.4)

    add_h(doc, "Abstract", level=1)
    add_p(
        doc,
        "Supervised network intrusion detection systems (NIDS) achieve high scores within a single benchmark "
        "yet fail sharply when deployed across independent capture networks. Existing cross-dataset audits "
        "conflate genuine traffic shift with controllable flow-exporter defects, byte-accounting definitions, "
        "and duplicate-row leakage. We evaluate three version-pinned real-world flow extractors—Zeek 7.0.5 "
        "(IP and payload bytes), NFStream 6.6.0 (L2 frame and IP bytes), and CICFlowMeter 0.5.0—on identical "
        "raw packet captures from three independent real-world laboratories across three continents: CTU Prague "
        "IoT-23 (Czechia), Polytechnic of Leiria Farm-Flow (Portugal), and Arizona State University DAPT-2020 "
        "(USA). Every experiment (675 lab×tool×model cells across Random Forest, XGBoost, and Logistic "
        "Regression, 5 seeds each) is reported both raw and with strict global pre-split deduplication "
        "(verified 0.0% cross-split 5-core overlap). Switching the real extractor alone reduces mean Matthews "
        f"Correlation Coefficient (MCC) from {raw_a['within_lab']['mcc_mean']:+.4f} to "
        f"{raw_a['same_lab_cross_tool']['mcc_mean']:+.4f} (raw) and from "
        f"{ded_a['within_lab']['mcc_mean']:+.4f} to {ded_a['same_lab_cross_tool']['mcc_mean']:+.4f} "
        f"(deduplicated). Cross-lab transfer collapses even with identical tools ({raw_a['cross_lab_same_tool']['mcc_mean']:+.4f} "
        f"raw; {ded_a['cross_lab_same_tool']['mcc_mean']:+.4f} deduplicated), driven by benign/attack "
        "class-size inversions that flip up to 5/5 core feature directions. Across 900 capture-disjoint and "
        "time-disjoint audit rows, unlabeled shift indices sit near chance (0.45–0.53 AUROC raw; 0.47–0.52 "
        f"dedup), whereas labeling just k=10 disjoint target flows achieves {ds_r['labeled_k10']['auroc']:.4f} "
        f"(raw) and {ds_d['labeled_k10']['auroc']:.4f} (dedup) failure-detection AUROC. We also document and "
        "correct a 2.142× UNSW-NB15 inter-arrival-time mapping bug (57/77 rerun cells shifted by |ΔMCC| ≥ 0.02) "
        "and previously unreported upstream defects in CICFlowMeter 0.5.0 and NFStream 6.6.0.",
    )
    add_p(
        doc,
        "Network intrusion detection; Flow extraction; Cross-dataset generalization; Zeek; NFStream; CICFlowMeter; Deduplication; Operational safety",
        bold_prefix="Keywords: ",
    )

    add_h(doc, "1. Introduction", level=1)
    add_p(
        doc,
        "Machine learning network intrusion detection systems (NIDS) routinely achieve high in-distribution "
        "metrics on public benchmarks [1, 2], yet degrade catastrophically across networks [3, 4]. Prior audits "
        "identify temporal leakage, sampling bias, duplicate rows, and base-rate neglect [5–8], while newer "
        "exporter-focused work highlights systematic CICFlowMeter flaws and feature-table artifacts [9–12]. "
        "However, comparing legacy CSV datasets still mixes three separate factors: (1) real flow-exporter "
        "implementations (including silent truncation and packet-counting bugs), (2) duplicate feature tuples "
        "leaking across train, validation, test, and audit splits, and (3) genuine semantic shift between "
        "independent capture labs.",
    )
    add_p(
        doc,
        "This paper addresses one focused research question: on identical raw PCAPs from three independent "
        "real-world labs, how do real version-pinned flow extractors and strict pre-split deduplication alter "
        "cross-network transfer, what causes large negative MCC reversals, and can a tiny disjoint labeled "
        "target sample detect unsafe deployment better than unlabeled shift metrics? Our three contributions are: "
        "(C1) an empirical audit of three real pinned tools (Zeek 7.0.5, NFStream 6.6.0, CICFlowMeter 0.5.0) "
        "plus an invariant-verified UNSW-NB15 mapping bug fix; "
        "(C2) a 675-cell cross-lab/cross-tool evaluation reported both raw and with verified zero-overlap "
        "pre-split deduplication, paired with validated Python single-setting ablations and reversal diagnostics; "
        "and (C3) a capture- and time-disjoint small-label safety audit across 900 transfer-partition-model rows "
        "showing that 10 labeled target flows decisively outperform four unlabeled shift detectors.",
    )

    add_h(doc, "2. Corpora, Real Pinned Tools, and Experimental Protocol", level=1)
    add_p(
        doc,
        "Real-World Capture Labs: We evaluate three independent real-world raw-PCAP laboratories spanning "
        "three continents and distinct operational environments: "
        "(1) CTU Prague IoT-23 (Czechia) [13], Captures 1-1 and 3-1 (PartOfAHorizontalPortScan vs. benign, "
        "labels joined from conn.log.labeled via canonical 5-tuple, ambiguous keys dropped); "
        "(2) Polytechnic of Leiria Farm-Flow (Portugal) [14], using exclusively the four continuous "
        "*_original.pcap captures from 08_2022 and 09_2022 (fixing an earlier pipeline bug that mixed 5 s "
        "chunks with aggregate files); and "
        "(3) Arizona State University DAPT-2020 (USA) [15], day1_edge.pcap (Monday benign baseline) and "
        "day2_edge.pcap (Tuesday Reconnaissance). Zeek http.log confirms attack sources 206.207.50.50 "
        "(gobuster/3.0.1, Nikto/2.1.6, sqlmap/1.2.7#stable) and 184.98.36.245 (Nmap Scripting Engine on "
        "ports 9000/9001/9002/80), neither appearing on Monday; ambiguous external IPs (209.147.138.*) are "
        "excluded. A previously inspected candidate, Kitsune OS Scan (Ben-Gurion University), was rejected "
        "because Zeek yielded only 51 non-attacker flows (6 unique benign 5-tuples) despite 1,697,851 aligned "
        "packet labels. An earlier Stage 4 synthetic sanity testbed (data/synthetic/) has been deleted and "
        "removed from all V11 claims.",
    )

    t1_rows = []
    lab_pretty = {
        "lab1_ctu_iot23": "CTU IoT-23 (CZ)",
        "lab2_farmflow": "Farm-Flow (PT)",
        "lab3_dapt2020_asu": "DAPT-2020 (US)",
    }
    for lab in ("lab1_ctu_iot23", "lab2_farmflow", "lab3_dapt2020_asu"):
        for t in ("zeek_7_0_5_ip", "zeek_7_0_5_payload", "nfstream_6_6_0_frame", "nfstream_6_6_0_ip", "cicflowmeter_0_5_0"):
            info = ext["labs"][lab]["tools"][t]
            ov = study["modes"]["raw"]["split_stats"][f"{lab}__{t}"]["cross_split_5core_overlap"]["test_rows_seen_in_train_pct"]
            t1_rows.append([
                lab_pretty[lab], t, f"{info['n_flows']:,}",
                f"{info['n_benign']:,} / {info['n_attack']:,}",
                f"{info['n_unique_5core']:,} ({info['pct_unique_5core']:.1f}%)",
                f"{ov:.2f}%",
            ])
    add_styled_table(
        doc,
        ["Lab", "Real Tool Output", "Flows", "Benign / Attack", "Unique 5-Core (%)", "Raw tr→te ov."],
        t1_rows,
        col_widths=[1.1, 1.55, 0.85, 1.25, 1.3, 0.85],
        font_sz=7.4,
    )

    add_p(
        doc,
        "Pinned Real Tools & Upstream Defects Uncovered: Table 2 validates our pure-Python ablation extractor "
        "(src/pcap_extractors.py) against all three real tools on 08_2022_PortScan.pcap. Three consequential "
        "real-world tool quirks emerged directly from this validation: "
        "(i) Python cicflowmeter==0.5.0 double-counts the first packet of every flow (both Flow.__init__ and "
        "FlowSession.process invoke add_packet; exact_match_pct = 0.0%, median ratio 0.500× vs. Zeek/NFStream "
        "on packets and bytes), outputs L2 frame length len(packet) rather than L4 payload, crashes on "
        "expired-reverse flows in unused get_min_forward_header_bytes() (guarded via safe_min returning 0; "
        "0 hits across all 3 labs), fails CLI parsing when --fields is omitted, and uses a wall-clock GC "
        "thread in offline AsyncSniffer mode (bypassed via direct FlowSession.process + flush_flows and a "
        "verified bit-for-bit identical O(log N) min-heap). We intentionally did NOT alter its packet-1 "
        "double-count so results reflect the real published tool. "
        "(ii) NFStream 6.6.0 [12] defaults to accounting_mode=0 (L2 frame bytes; accounting_mode=1 yields exact "
        "IP bytes) and truncates bidirectional_duration_ms to integer milliseconds, dropping duration/IAT "
        "Spearman ρ vs. Zeek 7.0.5 to 0.402 and collapsing 42.5% of distinct DAPT-2020 flows into duplicate "
        "5-core tuples (Table 1). "
        "(iii) Zeek 7.0.5 (Docker digest sha256:e91c0376...) preserves microsecond durations and exports both "
        "IP-layer and L4-payload bytes simultaneously.",
    )
    t2_rows = []
    for c in val["python_vs_real_tools"]:
        fb = c["features"]["flow_bytes"]
        fp = c["features"]["flow_packet_count"]
        fd = c["features"]["flow_duration"]
        fi = c["features"]["flow_interval_mean"]
        t2_rows.append([
            c["pair"].replace("python_vs_", "Py vs "),
            f"{c['matched_1to1_5tuples']:,}",
            f"{fb['spearman_rho']:.4f} ({fb['exact_match_pct']:.1f}%)",
            f"{fp['spearman_rho']:.4f} ({fp['exact_match_pct']:.1f}%)",
            f"{fd['spearman_rho']:.4f} ({fd['exact_match_pct']:.1f}%)",
            f"{fi['spearman_rho']:.4f} ({fi['exact_match_pct']:.1f}%)",
        ])
    add_styled_table(
        doc,
        ["Validation Pair (08_2022_PortScan)", "Matched", "Bytes ρ (Exact)", "Pkts ρ (Exact)", "Dur ρ (Exact)", "IAT ρ (Exact)"],
        t2_rows,
        col_widths=[1.85, 0.65, 1.15, 1.1, 1.1, 1.1],
        font_sz=7.2,
    )

    add_p(
        doc,
        "Canonical Features, Models & Pre-Split Deduplication: All evaluations share the 5-core SI feature "
        "set (flow_duration, flow_packet_count, flow_bytes, flow_size_mean, flow_interval_mean) across "
        "Random Forest [2], XGBoost [16], and standardized class-balanced Logistic Regression (5 seeds: "
        "42, 7, 13, 99, 2024). In deduplicated mode, conflicting-label exact 5-core tuples are removed first, "
        "exact duplicates are dropped globally BEFORE splitting into train/val/test (60/15/25, capped at "
        "8k/2k/15k), and assertions verify zero shared 5-core tuples across every split pair.",
    )

    add_h(doc, "3. Results: Real-Tool Matrix, Deduplication, and Ablations", level=1)
    t3_rows = []
    for c, lbl in [
        ("within_lab", "Within-lab (same tool)"),
        ("same_lab_cross_tool", "Same-lab cross-tool"),
        ("cross_lab_same_tool", "Cross-lab same-tool"),
        ("cross_lab_cross_tool", "Cross-lab cross-tool"),
    ]:
        ra, da = raw_a[c], ded_a[c]
        t3_rows.append([
            lbl, str(ra["n_cells"]),
            f"{ra['mcc_mean']:+.4f} [{ra['mcc_ci95'][0]:+.3f}, {ra['mcc_ci95'][1]:+.3f}]",
            f"{ra['catastrophic_fail_rate']*100:.1f}%",
            f"{da['mcc_mean']:+.4f} [{da['mcc_ci95'][0]:+.3f}, {da['mcc_ci95'][1]:+.3f}]",
            f"{da['catastrophic_fail_rate']*100:.1f}%",
        ])
    add_styled_table(
        doc,
        ["Transfer Regime", "n", "Raw MCC [95% CI]", "Raw CatFail", "Dedup MCC [95% CI]", "Dedup CatFail"],
        t3_rows,
        col_widths=[1.55, 0.4, 1.65, 0.8, 1.65, 0.85],
        font_sz=7.6,
    )
    add_fig(doc, "fig1_v11_raw_vs_dedup.png", "Figure 1. Mean MCC with 95% bootstrap CIs (a) and catastrophic failure rate (b) across 675 real-tool cells, comparing raw splits against strict global pre-split deduplication.")

    add_p(
        doc,
        "Three core findings stand out from Table 3 and Figure 1. First, changing only the real flow exporter "
        "on identical raw PCAPs drops mean MCC by "
        f"{raw_a['same_lab_cross_tool']['mcc_mean'] - raw_a['within_lab']['mcc_mean']:+.4f} (raw) and "
        f"{ded_a['same_lab_cross_tool']['mcc_mean'] - ded_a['within_lab']['mcc_mean']:+.4f} (dedup), "
        "doubling deduplicated catastrophic failures from 13.3% to 27.2%. Second, capture-lab shift dominates "
        "and standardizing the exporter does NOT rescue cross-lab transfer: cross-lab same-tool matches or "
        "trails cross-lab cross-tool in both raw (-0.1756 vs. -0.1338) and dedup (+0.0276 vs. +0.0408) modes. "
        "Third, deduplication changes the scientific conclusion: raw template repetition inflates both within-lab "
        "performance (+0.8707 → +0.7261) and cross-lab reversal magnitude (-0.1756 → +0.0276), while exposing "
        "13.3% within-lab catastrophic failures previously hidden by 79%–98% train→test row overlap.",
    )

    t4_rows = []
    for k in ("dir_unidir", "byte_payload", "byte_frame", "fin_split_true", "keep_syn_retx", "iat_exact", "idle_60s", "idle_120s"):
        rr, dr = abl["results"]["raw"][k], abl["results"]["dedup"][k]
        t4_rows.append([
            k,
            f"{rr['same_lab_mean_delta_mcc']:+.4f}", f"{dr['same_lab_mean_delta_mcc']:+.4f}",
            f"{rr['cross_lab_mean_delta_mcc']:+.4f}", f"{dr['cross_lab_mean_delta_mcc']:+.4f}",
        ])
    add_styled_table(
        doc,
        ["Single-Setting Ablation (Python, validated)", "Raw Same-Lab ΔMCC", "Dedup Same-Lab ΔMCC", "Raw Cross-Lab ΔMCC", "Dedup Cross-Lab ΔMCC"],
        t4_rows,
        col_widths=[2.3, 1.15, 1.15, 1.15, 1.15],
    )
    add_fig(doc, "fig2_v11_single_var_ablations.png", "Figure 2. Single-setting ablations using validated src/pcap_extractors.py across 3 clean real labs (400k pkt cap for Labs 1–2). Deduplication elevates flow directionality (unidir: -0.4111 same-lab) above byte definition.")

    add_h(doc, "4. Disjoint Small-Label Safety Audit & Low-Prevalence Alerts", level=1)
    add_p(
        doc,
        "To eliminate all leakage between target auditing and evaluation, D_label and D_eval share zero captures "
        "(CTU IoT-23: Cap 1-1 vs. 3-1; Farm-Flow: 08_2022 vs. 09_2022), zero time overlap (DAPT-2020: strict "
        "chronological split at median attack timestamp 1563330577), and zero duplicate 5-core tuples in dedup "
        "mode (pre-dedup cross-capture overlap was 57.0%–57.1% on IoT-23, 69.0%–86.4% on Farm-Flow, and "
        "5.7%–9.2% on DAPT-2020). Across n=900 real-tool transfer×partition×model rows, all four unlabeled "
        "shift indices—including MMD [17], Kolmogorov-Smirnov, rank-Wasserstein, and our prior-free PSRI-PF "
        "index—perform near random chance (0.2831–0.5322 raw; 0.4723–0.5205 dedup). In contrast, scoring "
        "the frozen source model on just k=10 disjoint labeled target flows (20 random draws inside D_label) "
        f"achieves {ds_r['labeled_k10']['auroc']:.4f} raw and {ds_d['labeled_k10']['auroc']:.4f} dedup AUROC "
        "(+0.34 to +0.39 AUROC above every unlabeled baseline; Table 5 and Figure 3).",
    )
    t5_rows = []
    for k, lbl in [
        ("labeled_k10", "Labeled target k=10"),
        ("labeled_k25", "Labeled target k=25"),
        ("labeled_k50", "Labeled target k=50"),
        ("labeled_k100", "Labeled target k=100"),
        ("mmd", "MMD (unlabeled)"),
        ("ks_mean", "KS mean (unlabeled)"),
        ("rank_w1_mean", "Rank-W1 (unlabeled)"),
        ("psri_pf", "PSRI-PF (unlabeled)"),
    ]:
        r_v, d_v = ds_r[k], ds_d[k]
        tpr_s = f"{d_v['tpr_at_0.5']*100:.1f}% / {d_v['fpr_at_0.5']*100:.1f}%" if "tpr_at_0.5" in d_v else "—"
        t5_rows.append([lbl, f"{r_v['auroc']:.4f}", f"{d_v['auroc']:.4f}", tpr_s])
    add_styled_table(
        doc,
        ["Unsafe-Deployment Detector (n=900)", "Raw AUROC (562 unsafe)", "Dedup AUROC (453 unsafe)", "Dedup TPR / FPR @0.5"],
        t5_rows,
        col_widths=[2.3, 1.5, 1.6, 1.5],
    )
    add_fig(doc, "fig3_v11_disjoint_audit.png", "Figure 3. Failure-detection AUROC under strict capture-disjoint (IoT-23, Farm-Flow) and chronological time-disjoint (DAPT-2020) splits. Just k=10 labeled flows dominate all unlabeled shift detectors.")

    lp_d = study["modes"]["dedup"]["low_prevalence_zeek_ip_rf"]
    lp_rows = []
    for k, pretty in [
        ("lab1_ctu_iot23_to_lab2_farmflow", "IoT-23 → Farm-Flow"),
        ("lab1_ctu_iot23_to_lab3_dapt2020_asu", "IoT-23 → DAPT-2020"),
        ("lab2_farmflow_to_lab1_ctu_iot23", "Farm-Flow → IoT-23"),
        ("lab2_farmflow_to_lab3_dapt2020_asu", "Farm-Flow → DAPT-2020"),
        ("lab3_dapt2020_asu_to_lab1_ctu_iot23", "DAPT-2020 → IoT-23"),
        ("lab3_dapt2020_asu_to_lab2_farmflow", "DAPT-2020 → Farm-Flow"),
    ]:
        if k in lp_d:
            v1 = lp_d[k]["0.010"]
            v5 = lp_d[k]["0.050"]
            lp_rows.append([pretty, f"{v1['precision_mean']:.3f}", f"{v1['false_alerts_per_10k']:.0f}", f"{v5['precision_mean']:.3f}", f"{v5['false_alerts_per_10k']:.0f}"])
    add_styled_table(
        doc,
        ["Dedup Zeek-IP (RF)", "Prec @1%", "FP/10k @1%", "Prec @5%", "FP/10k @5%"],
        lp_rows,
        col_widths=[2.2, 1.15, 1.15, 1.15, 1.15],
    )

    add_h(doc, "5. Explaining Large MCC Reversals & UNSW IAT Bug Fix", level=1)
    add_p(
        doc,
        "Large negative MCC values (down to -0.8758 raw and -0.6702 dedup) are NOT code errors: feature "
        "diagnostics (results/v11/v11_reversal_diagnosis.json, 90 records) prove genuine benign/attack "
        "class-size semantic inversions compounded by byte-definition shifts. In CTU IoT-23, attacks are "
        "multi-packet TCP retries (larger/longer than background UDP), whereas in Farm-Flow, benign traffic "
        "is long-lived MQTT while attacks are 1–2 packet SYN scans. In DAPT-2020, attacks are HTTP web recon "
        "(larger/longer than DNS benign). Consequently, single-feature directional ROC-AUCs flip across labs "
        "(Figure 4a), driving models to assign higher attack probability to benign target flows (Table 7). "
        "Separately, fixing the UNSW-NB15 flow_interval_mean mapping bug (median iat/(dur/pkts) 2.142× → 1.059×) "
        f"shifts {unsw['summary']['n_changed_ge_0_02']}/{unsw['summary']['n_cohort_model_cells']} rerun cells "
        f"by |ΔMCC| ≥ 0.02 (mean |ΔMCC|={unsw['summary']['mean_abs_delta_mcc']:.4f}, max={unsw['summary']['max_abs_delta_mcc']:.4f}; "
        "Figure 4b, full table in Supplement S3).",
    )
    t7_rows = [
        ("[raw] IoT-23 (NF frame) → Farm-Flow (CFM)", "-0.8063", "0.005", "5/5", "p0=1.00 vs p1=0.25 (FPR 96.6%)"),
        ("[raw] DAPT-2020 (Zeek IP) → Farm-Flow (Zeek pay)", "-0.8758", "0.079", "3/5", "p0=0.76 vs p1=0.48 (FPR 91.1%)"),
        ("[dedup] IoT-23 (NF frame) → Farm-Flow (Zeek IP)", "-0.6702", "0.114", "2/5", "p0=0.93 vs p1=0.02 (FPR 94.3%)"),
        ("[raw] Farm-Flow (Zeek pay) → IoT-23 (Zeek IP)", "-0.3788", "0.337", "2/5 (+6.42σ)", "p0=p1=0.996 (FPR 95.2%)"),
    ]
    add_styled_table(
        doc,
        ["Example Reversal (RF seed 42)", "MCC", "ROC", "Flipped Feats", "Predicted Prob. & FPR"],
        t7_rows,
        col_widths=[2.55, 0.7, 0.6, 0.95, 2.1],
        font_sz=7.4,
    )
    add_fig(doc, "fig4_v11_reversals_and_unsw.png", "Figure 4. (a) Single-feature directional ROC-AUCs across the three real labs (Zeek IP, dedup) showing class-size inversion of Farm-Flow vs. IoT-23 and DAPT-2020. (b) Top 12 |ΔMCC| changes after fixing the UNSW-NB15 2.142× IAT bug.")

    add_h(doc, "6. Protocol Timestamps, Negative Results & Limitations", level=1)
    add_p(
        doc,
        "Pre-Registration & STOP-Gate Transparency: Every protocol YAML was committed strictly before its "
        "results commit (git timestamps +0530): external_validation_protocol.yaml (d5c0cb9, 2026-12-27 19:56:36) "
        "preceded V9 Tasks 1–5; stage3_pilot_protocol.yaml (e97b328, 09:28:11) preceded Stage 3 (09:31:21); "
        "stage4_full_study_protocol.yaml (c941790, 09:31:21) preceded Stage 4 (09:36:48); v11_real_tools_protocol.yaml "
        "(c3d42b7, 09:55:30) and v11_lab3_amendment.yaml (d65247b, 10:22:49) preceded V11 real-tool evaluation. "
        "The Stage 1 STOP gate waited for explicit user approval; Stages 2, 3, and 4 STOP gates ran continuously "
        "under the user's blanket instruction to proceed through all stages. "
        "Negative Results: Our earlier PSRI-PF index does not outperform MMD on existing, HIKARI-2021, external "
        "IoT-23, or the V11 3-lab disjoint audit (Supplement S1–S2). "
        "Limitations: (1) CICFlowMeter 0.5.0 reflects the Python package, which differs from the Java implementation "
        "(notably pkt-1 double-counting and L2 frame bytes). (2) All three real labs cover reconnaissance/scanning "
        "vs. benign; DoS/DDoS/botnet C&C raw-PCAP multi-tool replication remains future work. (3) The UNSW rerun "
        "covered 7/9 models (autoencoder and ft_transformer excluded due to CPU runtime). (4) Pre-existing file "
        "data/synthetic/ was removed from git tracking on V11 and plays no role in any claim.",
    )

    add_h(doc, "7. Conclusion", level=1)
    add_p(
        doc,
        "Across three independent real-world capture labs and three real, version-pinned flow extractors, "
        "controllable exporter choices, silent tool defects, and duplicate feature rows substantially distort "
        "both in-distribution and cross-lab NIDS results. Standardizing the exporter alone does not fix "
        "cross-network transfer because underlying benign/attack traffic semantics invert across labs. "
        "Unlabeled distribution-shift metrics fail to flag unsafe deployment, whereas labeling just 10 disjoint "
        "target flows achieves 0.7888–0.8613 failure-detection AUROC. Future benchmarks should release raw PCAPs, "
        "pin extractor versions and byte/precision semantics, enforce global pre-split deduplication, and run "
        "small disjoint labeled target audits prior to deployment.",
    )

    add_h(doc, "CRediT Authorship Contribution Statement", level=1)
    add_p(doc, "Rachappa R. Janakatti: Conceptualization, Methodology, Software, Investigation, Formal analysis, Data curation, Writing – original draft, Writing – review & editing. [Co-authors: confirm spelling and roles prior to submission.]")
    add_h(doc, "Declaration of Competing Interest", level=1)
    add_p(doc, "The authors declare no known competing financial interests or personal relationships that could have appeared to influence this work.")
    add_h(doc, "Data and Code Availability", level=1)
    add_p(doc, "All code, frozen protocols (configs/), invariant tests (tests/), pinned environments (requirements.txt, requirements-tools.txt), JSON results (results/v11/), and figure/DOCX builders reside on branch v11-fixes-and-real-tools of https://github.com/heyiamrachappa/Phantom-Trace. Raw public corpora are cited from their official distributors.")
    add_h(doc, "Declaration of Generative AI and AI-Assisted Technologies", level=1)
    add_p(
        doc,
        "During the preparation of this work the authors used Anthropic Claude and Google Gemini (via Antigravity) "
        "for code auditing, experimental scripting, statistical verification, and manuscript drafting/editing. "
        "The authors reviewed and edited all content and take full responsibility for the published article. "
        "All experiments were executed on local hardware and trace directly to saved result files.",
    )

    add_h(doc, "References", level=1)
    refs = [
        "[1] I. Sharafaldin, A.H. Lashkari, A.A. Ghorbani, Toward generating a new intrusion detection dataset and intrusion traffic characterization, Proc. ICISSP, 2018, pp. 108–116. https://doi.org/10.5220/0006639801080116.",
        "[2] L. Breiman, Random forests, Machine Learning 45 (1) (2001) 5–32. https://doi.org/10.1023/A:1010933404324.",
        "[3] R. Sommer, V. Paxson, Outside the closed world: On using machine learning for network intrusion detection, Proc. IEEE S&P, 2010, pp. 305–316. https://doi.org/10.1109/SP.2010.25.",
        "[4] G. Apruzzese, L. Pajola, M. Conti, The cross-evaluation of machine learning-based network intrusion detection systems, IEEE Trans. Netw. Serv. Manag. 19 (4) (2022) 5152–5169. https://doi.org/10.1109/TNSM.2022.3157344.",
        "[5] D. Arp, E. Quiring, F. Pendlebury, A. Warnecke, F. Pierazzi, C. Wressnegger, L. Cavallaro, K. Rieck, Dos and don'ts of machine learning in computer security, Proc. USENIX Security, 2022, pp. 3971–3988.",
        "[6] F. Pendlebury, F. Pierazzi, R. Jordaney, J. Kinder, L. Cavallaro, TESSERACT: Eliminating experimental bias in malware classification across space and time, Proc. USENIX Security, 2019, pp. 729–746.",
        "[7] R. Flood, G. Engelen, D. Aspinall, L. Desmet, Bad design smells in benchmark NIDS datasets, Proc. IEEE EuroS&P, 2024, pp. 658–675. https://doi.org/10.1109/EuroSP60621.2024.00042.",
        "[8] L. Kish, Survey Sampling, John Wiley & Sons, New York, 1965.",
        "[9] G. Engelen, V. Rimmer, W. Joosen, Troubleshooting an intrusion detection dataset: The CICIDS2017 case study, Proc. IEEE SPW, 2021, pp. 7–12. https://doi.org/10.1109/SPW53761.2021.00009.",
        "[10] D. Pinto, J. Vitorino, E. Maia, I. Amorim, I. Praca, Flow exporter impact on intelligent intrusion detection systems, Proc. ICISSP, 2025. https://doi.org/10.5220/0013131900003899.",
        "[11] P. Pietikainen, flowlint: Auditing network intrusion detection datasets from the feature table alone, arXiv:2612.12931, 2026.",
        "[12] Z. Aouini, A. Pekar, NFStream: A flexible network data analysis framework, Comput. Netw. 204 (2022) 108719. https://doi.org/10.1016/j.comnet.2021.108719.",
        "[13] S. Garcia, A. Parmisano, M.J. Erquiaga, IoT-23: A labeled dataset with malicious and benign IoT network traffic, Zenodo, 2020. https://doi.org/10.5281/zenodo.4743746.",
        "[14] R. Ferreira, I. Bispo, C. Rabadao, L. Santos, R.L.C. Costa, Farm-flow dataset: Intrusion detection in smart agriculture based on network flows, Comput. Electr. Eng. 121 (2025) 109892. https://doi.org/10.1016/j.compeleceng.2024.109892.",
        "[15] S. Myneni, A. Chowdhary, A. Sabur, S. Sengupta, G. Agrawal, D. Huang, M. Kang, DAPT 2020 — Constructing a benchmark dataset for advanced persistent threats, Proc. MLHat 2020, Springer CCIS 1271, 2020, pp. 138–163. https://doi.org/10.1007/978-3-030-59621-7_8.",
        "[16] T. Chen, C. Guestrin, XGBoost: A scalable tree boosting system, Proc. ACM KDD, 2016, pp. 785–794. https://doi.org/10.1145/2939672.2939785.",
        "[17] A. Gretton, K.M. Borgwardt, M.J. Rasch, B. Scholkopf, A. Smola, A kernel two-sample test, J. Mach. Learn. Res. 13 (2012) 723–773.",
    ]
    for ref in refs:
        p = doc.add_paragraph(ref)
        p.paragraph_format.space_after = Pt(1.8)
        for r in p.runs:
            r.font.name = "DejaVu Serif"
            r.font.size = Pt(8.2)

    out = ROOT / "PhantomTrace_V11_Main.docx"
    doc.save(out)
    print(f"Saved {out}")


def build_supplement() -> None:
    pb = jload("results/metrics/v9_paired_bootstrap_psri.json")
    mp = jload("results/calibration/v9_multi_partition_adaptation.json")
    unsw = jload("results/v11/v11_unsw_iat_fix_comparison.json")
    t5 = jload("results/ablation/v9_log1p_and_dos_cluster_cis.json")

    doc = init_doc("PhantomTrace V11 Supplementary Material: Negative Results, UNSW Fix & Extended Audits")
    tp = doc.add_paragraph()
    r = tp.add_run("Supplementary Material (V11): Negative Results, PSRI-PF Audit, Adaptation & UNSW Fix")
    r.bold = True; r.font.name = "DejaVu Serif"; r.font.size = Pt(14.0); r.font.color.rgb = RGBColor(0x1B, 0x36, 0x5D)

    add_h(doc, "S1. Paired Bootstrap: PSRI-PF vs. MMD (Negative Result)", level=1)
    s1_rows = []
    for grp, src in [
        ("Existing Pooled (n=351)", pb["existing_data"]["pooled_351"]),
        ("Existing Dedup 28 Dir", pb["existing_data"]["dedup_5core_directions_28"]),
        ("Existing Unseen HIKARI (n=72)", pb["existing_data"]["unseen_hikari_72"]),
        ("External IoT-23 All (n=216)", pb["external_iot23"]["all_obs"]),
        ("External IoT-23 5-Core (n=135)", pb["external_iot23"]["5_core_obs"]),
        ("External IoT-23 5c Dir (n=15)", pb["external_iot23"]["5_core_directions"]),
    ]:
        m = src["baseline_mmd"]
        s1_rows.append([grp, f"{m['auroc_psri_pf']:.4f}", f"{m['auroc_baseline']:.4f}", f"{m['delta_auroc']:+.4f}", f"[{m['ci95'][0]:+.4f}, {m['ci95'][1]:+.4f}]", m["verdict"]])
    add_styled_table(doc, ["Subset", "PSRI-PF", "MMD", "ΔAUROC", "95% Paired CI", "Verdict"], s1_rows, col_widths=[1.9, 0.75, 0.75, 0.8, 1.35, 1.25])

    add_h(doc, "S2. Multi-Partition Adaptation (5 Partitions × 5 Model Seeds, 1,500 Cells)", level=1)
    ps = mp["policy_summary"]
    s2_rows = [
        [p, f"{ps[p]['coverage_pct']:.1f}%", f"{ps[p]['accepted_mean_mcc']:+.4f} [{ps[p]['accepted_mcc_cohort_ci95'][0]:+.4f}, {ps[p]['accepted_mcc_cohort_ci95'][1]:+.4f}]", f"{ps[p]['accepted_mean_fpr']:.4f}", f"{ps[p]['catastrophic_failure_pct_accepted']:.2f}%"]
        for p in ("none", "coral", "mmd_gated", "psri_pf_coral", "psri_pf_abstain")
    ]
    add_styled_table(doc, ["Policy", "Cov.", "Accepted MCC [95% CI]", "FPR", "CatFail %"], s2_rows, col_widths=[1.4, 0.7, 2.5, 0.9, 1.0])
    add_fig(doc, "fig5_v11_supplement_psri_adaptation.png", "Figure S1. Paired bootstrap PSRI-PF vs. MMD (a) and 1,500-cell multi-partition adaptation catastrophic failure rates (b).")

    add_h(doc, "S3. UNSW flow_interval_mean Fix: Top 20 Changed Cells (57/77 |ΔMCC| ≥ 0.02)", level=1)
    add_p(doc, f"Invariant check median iat/(dur/pkts): OLD = 2.142× → NEW = 1.059×. Across {unsw['summary']['n_cohort_model_cells']} cells (9 UNSW cohorts × 7 CPU models): mean |ΔMCC| = {unsw['summary']['mean_abs_delta_mcc']:.4f}, max = {unsw['summary']['max_abs_delta_mcc']:.4f}, mean |ΔROC| = {unsw['summary']['mean_abs_delta_roc_auc']:.4f}, max = {unsw['summary']['max_abs_delta_roc_auc']:.4f}.")
    top20 = sorted(unsw["summary"]["changed_ge_0_02"], key=lambda r: abs(r["delta_mcc"]), reverse=True)[:20]
    add_styled_table(
        doc,
        ["Cohort", "Model", "Old MCC", "New MCC", "ΔMCC", "ΔROC"],
        [[r["cohort"], r["model"], f"{r['old_mcc']:+.4f}", f"{r['new_mcc']:+.4f}", f"{r['delta_mcc']:+.4f}", f"{r['delta_roc']:+.4f}"] for r in top20],
        col_widths=[2.3, 1.15, 0.8, 0.8, 0.8, 0.8],
        font_sz=7.4,
    )

    add_h(doc, "S4. Task 4 Byte Ablation & Task 5 log1p / DoS Cluster CIs", level=1)
    l1 = t5["log1p_baseline"]["summary_5core"]
    dc = t5["dos_cluster_cis"]
    add_p(doc, f"Exact PCAP IoT-23 byte ablation (72 cells) and 40 B/pkt header-offset estimates (36 cells) are stored verbatim in results/ablation/v9_byte_definition_ablation.json. Task 5 log1p scaling baseline ({l1['n_cells_5core']} 5-core cells): mean MCC {l1['mean_mcc_log1p_5core']:+.4f} vs. baseline {l1['mean_mcc_baseline_5core']:+.4f} (Δ={l1['mean_delta_mcc_all']:+.4f}; trees {l1['mean_delta_mcc_trees']:+.4f}, SVM/MLP {l1['mean_delta_mcc_svm_mlp']:+.4f}). Stratified IP-cluster CIs computed for {dc['n_dos_cohorts_with_src_ip']}/{dc['n_dos_cohorts_total']} DoS cohorts with source IPs.")

    out = ROOT / "PhantomTrace_V11_Supplementary.docx"
    doc.save(out)
    print(f"Saved {out}")


if __name__ == "__main__":
    build_main_paper()
    build_supplement()
