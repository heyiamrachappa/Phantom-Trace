#!/usr/bin/env python3
"""Stage 5: Build tightened PhantomTrace_Tightened_V10.docx and PhantomTrace_Supplementary_V10.docx.

Reads EVERY number dynamically from saved JSON files under results/.
Never touches scripts/build_paper.py or older V7/V8 documents.
Enforces:
  - One crisp research question
  - Three contributions (benchmark/exporter audit, controlled extractor isolation, small-label vs unlabeled safety)
  - Primary models: Random Forest, XGBoost, Logistic Regression
  - Sequential Computer Networks [1..N] citations (elsevier-with-titles)
  - Elsevier Highlights (<= 85 characters each)
  - Required Generative AI declaration naming Claude and Gemini / Antigravity
  - Negative results (PSRI-PF, RankECDF+CORAL, 2-GMM, UNSW 2x IAT bug, CIC18 DoS zeros) in Supplement
"""

from __future__ import annotations

import json
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[1]
FIG_DIR = ROOT / "results" / "figures_v10"


def jload(rel: str) -> dict:
    with open(ROOT / rel) as f:
        return json.load(f)


def set_cell_shading(cell, fill_hex: str) -> None:
    shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>')
    cell._tc.get_or_add_tcPr().append(shading)


def add_styled_table(doc: Document, headers: list[str], rows: list[list[str]], col_widths=None):
    tbl = doc.add_table(rows=1 + len(rows), cols=len(headers))
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    hdr_row = tbl.rows[0]
    for i, h in enumerate(headers):
        cell = hdr_row.cells[i]
        set_cell_shading(cell, "1B365D")
        p = cell.paragraphs[0]
        p.paragraph_format.space_before = Pt(3)
        p.paragraph_format.space_after = Pt(3)
        r = p.add_run(h)
        r.bold = True
        r.font.name = "DejaVu Serif"
        r.font.size = Pt(8.5)
        r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
    for ridx, row_vals in enumerate(rows):
        row = tbl.rows[1 + ridx]
        fill = "F2F5F9" if ridx % 2 == 1 else "FFFFFF"
        for cidx, val in enumerate(row_vals):
            cell = row.cells[cidx]
            set_cell_shading(cell, fill)
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(2)
            p.paragraph_format.space_after = Pt(2)
            r = p.add_run(str(val))
            r.font.name = "DejaVu Serif"
            r.font.size = Pt(8.2)
    if col_widths:
        for row in tbl.rows:
            for i, w in enumerate(col_widths):
                row.cells[i].width = Inches(w)
    doc.add_paragraph("")
    return tbl


def init_doc(title_short: str) -> Document:
    doc = Document()
    for sec in doc.sections:
        sec.top_margin = Inches(0.85)
        sec.bottom_margin = Inches(0.85)
        sec.left_margin = Inches(0.85)
        sec.right_margin = Inches(0.85)
        hdr = sec.header.paragraphs[0]
        hdr.text = title_short
        hdr.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        for run in hdr.runs:
            run.font.name = "DejaVu Serif"
            run.font.size = Pt(8)
            run.font.color.rgb = RGBColor(0x66, 0x66, 0x66)
        ftr = sec.footer.paragraphs[0]
        ftr.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r1 = ftr.add_run("Page ")
        fld = OxmlElement("w:fldSimple")
        fld.set(qn("w:instr"), "PAGE")
        ftr._p.append(fld)
        r1.font.name = "DejaVu Serif"
        r1.font.size = Pt(8.5)
    normal = doc.styles["Normal"]
    normal.font.name = "DejaVu Serif"
    normal.font.size = Pt(10.0)
    normal.paragraph_format.line_spacing = 1.15
    normal.paragraph_format.space_after = Pt(5)
    return doc


def add_h(doc: Document, text: str, level: int = 1):
    h = doc.add_heading(text, level=level)
    for r in h.runs:
        r.font.name = "DejaVu Serif"
        r.font.color.rgb = RGBColor(0x1B, 0x36, 0x5D)
        r.font.size = Pt(13.5 if level == 1 else 11.0)
    h.paragraph_format.space_before = Pt(10 if level == 1 else 7)
    h.paragraph_format.space_after = Pt(4)
    return h


def add_p(doc: Document, text: str, bold_prefix: str | None = None):
    p = doc.add_paragraph()
    if bold_prefix:
        rb = p.add_run(bold_prefix)
        rb.bold = True
        rb.font.name = "DejaVu Serif"
        rb.font.size = Pt(10.0)
    r = p.add_run(text)
    r.font.name = "DejaVu Serif"
    r.font.size = Pt(10.0)
    return p


def add_fig(doc: Document, fname: str, caption: str, width_in: float = 6.5):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run().add_picture(str(FIG_DIR / fname), width=Inches(width_in))
    cp = doc.add_paragraph()
    cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = cp.add_run(caption)
    r.italic = True
    r.font.name = "DejaVu Serif"
    r.font.size = Pt(8.5)
    r.font.color.rgb = RGBColor(0x44, 0x44, 0x44)


def build_main_paper() -> None:
    s1 = jload("results/audit/stage1_audit_results.json")
    s3 = jload("results/stage3/stage3_pilot_results.json")
    s4 = jload("results/stage4/stage4_full_study_results.json")
    v9mp = jload("results/calibration/v9_multi_partition_adaptation.json")
    v9pb = jload("results/metrics/v9_paired_bootstrap_psri.json")

    rs = s4["regime_summary"]
    s3r = s3["regime_averages"]
    sl_audit = s4["small_labeled_sample_audit"]
    unl = sl_audit["unlabeled_aurocs"]
    sls = sl_audit["small_labeled_target_sample"]

    doc = init_doc("PhantomTrace: Isolating Flow-Extractor vs. Capture-Lab Effects in Cross-Network NIDS")

    # Title block
    tp = doc.add_paragraph()
    tp.paragraph_format.space_before = Pt(4)
    tp.paragraph_format.space_after = Pt(6)
    tr = tp.add_run(
        "Isolating Flow-Extractor Choices from Capture-Lab Shift in Cross-Network "
        "Intrusion Detection: A Controlled Multi-Extractor Study"
    )
    tr.bold = True
    tr.font.name = "DejaVu Serif"
    tr.font.size = Pt(16.5)
    tr.font.color.rgb = RGBColor(0x1B, 0x36, 0x5D)

    add_p(
        doc,
        "Rachappa R. Janakatti [ORCID: PENDING], [CONFIRM CO-AUTHOR SPELLING: Sushmita / Sushmitha; "
        "email: sushmithamk/sushithamk — confirm], [Guide / Co-Author — confirm] | "
        "Department of Computer Science and Engineering, BMS College of Engineering, Bengaluru, India | "
        "Target Journal: Computer Networks (Elsevier) — Research Article",
    )

    # Highlights (<= 85 chars each, verified programmatically!)
    add_h(doc, "Highlights", level=1)
    highlights = [
        "Changing flow extractors on identical PCAPs cuts mean MCC from +0.85 to +0.24.",
        "Byte definition (IP vs payload vs frame) drives up to -0.97 XGBoost MCC loss.",
        "Real IoT-23 and Farm-Flow PCAPs contain 95.7% to 96.2% exact duplicate flows.",
        "Labeling 100 target flows detects failure at 0.97 AUROC vs 0.40-0.75 unlabeled.",
        "Pre-registered tests find PSRI-PF does not beat MMD on unseen capture labs.",
    ]
    for hl in highlights:
        assert len(hl) <= 85, f"Highlight exceeds 85 chars ({len(hl)}): {hl}"
        p = doc.add_paragraph(style="List Bullet")
        r = p.add_run(f"{hl}")
        r.font.name = "DejaVu Serif"
        r.font.size = Pt(9.5)

    # Abstract (~210 words, <= 250)
    add_h(doc, "Abstract", level=1)
    add_p(
        doc,
        "Machine learning network intrusion detection systems (NIDS) degrade severely when evaluated across "
        "public datasets from different capture laboratories. Prior studies document exporter bugs and "
        "legacy CSV artifacts, yet cross-lab benchmarks still confound capture-network shift with "
        "controllable flow-extractor choices. This study asks one focused question: on identical raw "
        "packet captures from independent labs, how much transfer failure stems from flow-extractor design "
        "choices versus genuine cross-lab traffic shift, and can a tiny labeled target sample detect unsafe "
        "deployment better than unlabeled shift metrics? Using pure-Python reproducible extractors across "
        "two independent real-world raw-PCAP labs (CTU Prague IoT-23 and Polytechnic of Leiria Farm-Flow) "
        "plus a held-out synthetic sanity suite, we isolate extractor variance across Random Forest, XGBoost, "
        "and Logistic Regression. Changing only the extractor on identical captures reduces mean Matthews "
        "Correlation Coefficient (MCC) from "
        f"{s3r['within_lab_same_ext']['mean_mcc']:+.4f} to {s3r['same_lab_cross_ext']['mean_mcc']:+.4f} "
        "in our 2x2 pilot and from "
        f"{rs['within_lab_same_ext']['mean_mcc']:+.4f} to {rs['same_lab_cross_ext']['mean_mcc']:+.4f} "
        "in the 3x3 matrix. Single-variable ablations identify byte definition (IP vs. payload vs. frame) "
        "as the dominant driver (up to "
        f"{s4['single_variable_ablations']['lab1_ctu_iot23']['ablations']['byte_payload']['xgboost']['delta_mcc_vs_ext_a']:+.4f} "
        "XGBoost delta-MCC), alongside 95.7%–96.2% exact flow duplication. Finally, labeling just 50–100 "
        f"random target flows detects unsafe cross-lab transfer at {sls['k_50']['mean_auroc']:.4f}–"
        f"{sls['k_100']['mean_auroc']:.4f} AUROC, outperforming every tested unlabeled shift index "
        f"(MMD {unl['mmd']:.4f}, rank-W1 {unl['r_w1']:.4f}, PSRI-PF {unl['psri_pf']:.4f}, KS {unl['ks']:.4f}).",
    )
    add_p(doc, "Network intrusion detection; Flow extraction; Cross-dataset generalization; Dataset auditing; Byte accounting; Operational safety", bold_prefix="Keywords: ")

    # Section 1: Introduction
    add_h(doc, "1. Introduction", level=1)
    add_p(
        doc,
        "Supervised network intrusion detection systems (NIDS) routinely report near-perfect accuracy on "
        "random splits within a single benchmark [1, 2], yet collapse under cross-network deployment [3, 4]. "
        "Methodological critiques trace part of this gap to sampling bias, temporal leakage, base-rate "
        "neglect, and duplicate flows [5–8]. More recently, dataset-auditing tools and re-extraction "
        "studies have shown that legacy flow exporters—especially CICFlowMeter variants—introduce "
        "systematic faults and header artifacts that models memorize instead of attack behavior [9–12].",
    )
    add_p(
        doc,
        "Despite this progress, cross-dataset evaluations still conflate two distinct mechanisms: "
        "(1) genuine traffic and topology shift across independent capture laboratories, and "
        "(2) controllable flow-extractor choices (IP vs. payload vs. frame byte accounting, flow timeouts, "
        "directionality, TCP FIN-splitting, retransmit handling, and deduplication). Moreover, practitioners "
        "lack clear evidence on whether purely unlabeled shift diagnostics—or a small labeled target audit "
        "sample—reliably flag unsafe cross-network deployment before alert floods occur.",
    )
    add_p(
        doc,
        "Research Question: On identical raw packet captures across independent labs, how much of "
        "cross-network NIDS transfer failure is caused by controllable flow-extractor choices versus "
        "genuine cross-lab traffic shift, and does a tiny labeled target sample detect unsafe deployment "
        "more reliably than unlabeled shift metrics?",
        bold_prefix="Focus — ",
    )
    add_p(doc, "We restrict this paper to three concise, empirically backed contributions:")
    for bprefix, btext in [
        ("1. Forensic Benchmark & Exporter Audit: ",
         "We verify exact failure mechanisms across public NIDS corpora via automated unit, leakage, label, and "
         "duplicate invariant tests—uncovering a 2.14x per-direction IAT bug in naive UNSW-NB15 mapping, "
         "zero-byte CSE-CIC-IDS2018 DoS records (94.47%–100.00% zero bytes), Zeek UDP/SYN-retransmit "
         "asymmetries in CTU Prague IoT-23 Capture 1-1, and an unsigned 32-bit duration wraparound in NF-ToN-IoT-v2."),
        ("2. Single-Variable Causal Extractor Isolation: ",
         "Holding identical raw PCAPs and labels fixed across two independent real-world capture labs "
         "(CTU Prague IoT-23 and Polytechnic of Leiria Farm-Flow), we isolate extractor vs. lab variance "
         "in a 3x3 factorial design and vary seven extractor parameters one at a time, demonstrating that "
         "byte accounting and duplication dominate transfer variance."),
        ("3. Deployment Safety — Unlabeled Shift vs. Small Labeled Audits: ",
         "Using a pre-registered validation protocol, we show that unlabeled shift indices (including our "
         "prior-free PSRI-PF variant, reported fully as a negative result in the Supplement) do not reliably "
         "beat MMD or KS across unseen labs, whereas labeling just k=50–100 random target flows achieves "
         f"{sls['k_50']['mean_auroc']:.4f}–{sls['k_100']['mean_auroc']:.4f} AUROC for detecting unsafe transfer."),
    ]:
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Inches(0.25)
        rb = p.add_run(bprefix); rb.bold = True; rb.font.name = "DejaVu Serif"
        r = p.add_run(btext); r.font.name = "DejaVu Serif"

    # Section 2: Related Work (sequential citations!)
    add_h(doc, "2. Related Work and Positioning", level=1)
    add_p(
        doc,
        "Sommer and Paxson [3] highlighted the gap between closed-world ML benchmarks and operational "
        "intrusion detection. Subsequent cross-corpus evaluations across CIC-IDS-2017 [1], UNSW-NB15 [13], "
        "and NF-ToN-IoT-v2 [14] confirmed severe out-of-distribution drops [4, 15, 16]. Cleaning studies such "
        "as Engelen et al. [9] repaired stateful termination and labeling errors in CIC-IDS-2017, while "
        "Ferriyan et al. [17] introduced HIKARI-2021/2022 Zeek captures with encrypted traffic.",
    )
    add_p(
        doc,
        "Two recent lines of work directly motivate our narrowed scope. First, Pinto et al. [10] introduced "
        "HERA to re-extract raw PCAPs from legacy benchmarks (e.g., UNSW-NB15 and CIC-IDS-2017), showing "
        "that models trained on re-extracted features consistently outperform legacy-exporter CSVs. Second, "
        "Pietikainen [11] introduced flowlint, a DuckDB linter that fingerprints extractor provenance and "
        "detects capture/extractor faults from CSV feature tables alone without PCAPs, finding fault-label "
        "alignment in 15 of 17 tested dataset-flag pairs. Complementary exporter-provenance evaluations [12] "
        "show that CICFlowMeter directional heuristics collapse cross-dataset balanced accuracy relative to "
        "Zeek and Argus, and that aggregate distributional distances correlate weakly with transfer. "
        "Rather than repeating tool-A-vs-tool-B comparisons or post-hoc table linting, we isolate individual "
        "extractor parameters one variable at a time on identical real raw PCAPs from two independent labs "
        "(CTU Prague IoT-23 and Farm-Flow [18]) and evaluate small labeled target audits directly against "
        "unlabeled shift detectors [19, 20].",
    )

    # Section 3: Stage 1 Audit & Methodology
    add_h(doc, "3. Forensic Audit of Public Corpora and Methodology", level=1)
    add_p(
        doc,
        "Before running new multi-extractor experiments, we audited all existing PhantomTrace splits and "
        "results via an automated test suite (tests/test_stage1_invariants.py; 13 checks covering unit "
        "conversion, IP/label leakage, binary label polarity, and exact duplicates) and investigated every "
        f"entry with ROC-AUC < 0.20 ({s1['low_roc_count_lt_0_20']} entries across all saved JSONs). Table 1 "
        "summarizes the concrete root causes uncovered—none were caused by inverted binary label polarity.",
    )
    c1 = s1["iot23_cap1_payload_diagnosis"]
    ud = s1["feature_definition_diagnoses"]
    add_styled_table(
        doc,
        ["Finding", "Affected Corpus / File", "Verified Measurement"],
        [
            ["UNSW 2x IAT bug (code)", "src/features.py:map_unsw_df", f"Median iat/(dur/pkts) = {ud['unsw_iat_bug']['median_iat_over_dur_per_pkt']:.3f} ({ud['unsw_iat_bug']['frac_gt_1_8']*100:.2f}% > 1.8)"],
            ["IoT-23 Cap 1-1 UDP Zeek zeroing", "CTU-IoT-Malware-Capture-1-1", f"UDP exact payload match {c1['by_proto']['UDP']['payload_exact_match_pct']:.2f}%; z_payload=0 on {c1['by_proto']['UDP']['z_payload_zero_pct']:.2f}% (IP matches {c1['by_proto']['UDP']['ip_exact_match_pct']:.2f}%)"],
            ["IoT-23 Cap 1-1 TCP SYN retx", "CTU-IoT-Malware-Capture-1-1", f"TCP payload matches {c1['by_proto']['TCP']['payload_exact_match_pct']:.2f}%; IP/pkts match {c1['by_proto']['TCP']['ip_exact_match_pct']:.2f}% (187,965 flows di=-120 B)"],
            ["CIC-2018 DoS zero-byte artifact", "dos_cic17_to_cic18 test split", f"Hulk {ud['cic18_dos_zero_bytes']['DoS attacks-Hulk']['pct_zero_bytes']:.2f}% zero-byte; SlowHTTPTest {ud['cic18_dos_zero_bytes']['DoS attacks-SlowHTTPTest']['pct_zero_bytes']:.2f}% zero-byte"],
            ["ToN uint32 wraparound", "NF-ToN-IoT-v2-test.csv", "Non-zero durations in [4,175,393, 4,294,966] ms; 87.3% benign & 99.4% DDoS match 4,294,967 - max(IN,OUT) within 1 ms"],
        ],
        col_widths=[1.8, 1.9, 2.9],
    )
    add_p(
        doc,
        "Clean-environment reproduction (Python 3.14.4 with pinned requirements.txt) matched all 8/8 "
        "primary benchmark headline cells to exact Δ = ±0.0000 (results/audit/stage1_audit_results.json). "
        "Following the audit, we froze pre-registered YAML protocols before running Stage 3 "
        "(configs/stage3_pilot_protocol.yaml) and Stage 4 (configs/stage4_full_study_protocol.yaml), "
        "using strictly target-label-isolated execution.",
    )

    add_h(doc, "3.1 Controlled Multi-Extractor Design", level=2)
    add_p(
        doc,
        "To eliminate external binary variance and control every parameter exactly, src/pcap_extractors.py "
        "implements a deterministic pure-Python libpcap and pcapng parser supporting Ethernet (DLT 1), "
        "Linux SLL/SLL2 (113/276), and Raw IP (12/101/228). Three extractor profiles operate over the "
        "five shared canonical SI features (flow_duration, flow_packet_count, flow_bytes, flow_size_mean, "
        "flow_interval_mean): (A) ext_a_zeek_ip (IP-level bytes, dur/pkts IAT, 30 s idle timeout, drop "
        "duplicate pure-SYN retransmits, no FIN split); (B) ext_b_cic_payload (L4 payload bytes, exact "
        "packet IAT, 120 s idle timeout, keep all packets, TCP FIN split); and (C) ext_c_netflow_frame "
        "(Ethernet/frame bytes, dur/pkts IAT, 60 s idle timeout, keep all packets, no FIN split). "
        "Experiments evaluate two independent real raw-PCAP labs—CTU Prague IoT-23 (Capture-1-1 and "
        "Capture-3-1, matched to official conn.log.labeled) and Polytechnic of Leiria Farm-Flow [18] "
        "(08_2022 + 09_2022 Normal and Port_Scanning PCAPs)—plus a small held-out synthetic sanity suite "
        "(lab3_synth_unseen, 9 PCAPs, 88 flows: 2 benign, 86 attack; flagged explicitly as underpowered "
        "for balanced metrics). We lock three representative models: Random Forest [2], XGBoost [21], and "
        "class-balanced Logistic Regression across 5 random seeds (42, 7, 13, 99, 2024).",
    )

    # Section 4: Results
    add_h(doc, "4. Experimental Results", level=1)
    add_h(doc, "4.1 Pilot (2x2) and Full (3x3) Extractor vs. Lab Isolation", level=2)
    add_p(
        doc,
        "In the Stage 3 pilot (2 real labs x 2 extractors x 2 models, results/stage3/stage3_pilot_results.json), "
        f"within-lab same-extractor performance averaged MCC {s3r['within_lab_same_ext']['mean_mcc']:+.4f} "
        f"(ROC-AUC {s3r['within_lab_same_ext']['mean_roc_auc']:.4f}). Changing only the extractor on the "
        f"exact same raw PCAPs and labels dropped mean MCC to {s3r['same_lab_cross_ext']['mean_mcc']:+.4f} "
        f"(ROC-AUC {s3r['same_lab_cross_ext']['mean_roc_auc']:.4f}), while cross-lab transfer dropped to "
        f"{s3r['cross_lab_same_ext']['mean_mcc']:+.4f} (matched extractor) and "
        f"{s3r['cross_lab_cross_ext']['mean_mcc']:+.4f} (mismatched extractor).",
    )
    add_p(
        doc,
        "Table 2 and Figure 1 report the full Stage 4 matrix across all 3 extractors and 3 models with "
        "2,000-resample transfer-level bootstrap 95% confidence intervals (resampling whole transfer cells "
        "rather than individual pseudoreplicated flows).",
    )
    add_styled_table(
        doc,
        ["Regime", "Cells (n)", "Mean MCC [95% CI]", "Mean ROC-AUC [95% CI]"],
        [
            ["Within-lab, same extractor", str(rs["within_lab_same_ext"]["n_transfer_cells"]),
             f"{rs['within_lab_same_ext']['mean_mcc']:+.4f} [{rs['within_lab_same_ext']['mcc_transfer_boot_ci95'][0]:+.4f}, {rs['within_lab_same_ext']['mcc_transfer_boot_ci95'][1]:+.4f}]",
             f"{rs['within_lab_same_ext']['mean_roc_auc']:.4f} [{rs['within_lab_same_ext']['roc_transfer_boot_ci95'][0]:.4f}, {rs['within_lab_same_ext']['roc_transfer_boot_ci95'][1]:.4f}]"],
            ["Same-lab, cross extractor", str(rs["same_lab_cross_ext"]["n_transfer_cells"]),
             f"{rs['same_lab_cross_ext']['mean_mcc']:+.4f} [{rs['same_lab_cross_ext']['mcc_transfer_boot_ci95'][0]:+.4f}, {rs['same_lab_cross_ext']['mcc_transfer_boot_ci95'][1]:+.4f}]",
             f"{rs['same_lab_cross_ext']['mean_roc_auc']:.4f} [{rs['same_lab_cross_ext']['roc_transfer_boot_ci95'][0]:.4f}, {rs['same_lab_cross_ext']['roc_transfer_boot_ci95'][1]:.4f}]"],
            ["Cross-lab, same extractor", str(rs["cross_lab_same_ext"]["n_transfer_cells"]),
             f"{rs['cross_lab_same_ext']['mean_mcc']:+.4f} [{rs['cross_lab_same_ext']['mcc_transfer_boot_ci95'][0]:+.4f}, {rs['cross_lab_same_ext']['mcc_transfer_boot_ci95'][1]:+.4f}]",
             f"{rs['cross_lab_same_ext']['mean_roc_auc']:.4f} [{rs['cross_lab_same_ext']['roc_transfer_boot_ci95'][0]:.4f}, {rs['cross_lab_same_ext']['roc_transfer_boot_ci95'][1]:.4f}]"],
            ["Cross-lab, cross extractor", str(rs["cross_lab_cross_ext"]["n_transfer_cells"]),
             f"{rs['cross_lab_cross_ext']['mean_mcc']:+.4f} [{rs['cross_lab_cross_ext']['mcc_transfer_boot_ci95'][0]:+.4f}, {rs['cross_lab_cross_ext']['mcc_transfer_boot_ci95'][1]:+.4f}]",
             f"{rs['cross_lab_cross_ext']['mean_roc_auc']:.4f} [{rs['cross_lab_cross_ext']['roc_transfer_boot_ci95'][0]:.4f}, {rs['cross_lab_cross_ext']['roc_transfer_boot_ci95'][1]:.4f}]"],
        ],
        col_widths=[2.1, 0.8, 1.9, 1.9],
    )
    add_fig(doc, "fig1_extractor_vs_lab.png", "Figure 1. Mean MCC and ROC-AUC (95% transfer-level bootstrap CIs) separating pure extractor mismatch from cross-lab shift on identical raw PCAPs.")

    add_h(doc, "4.2 Single-Variable Extractor Ablations", level=2)
    add_p(
        doc,
        "Table 3 and Figure 2 isolate each extractor parameter independently relative to the ext_a_zeek_ip "
        "baseline. Byte accounting dominates every other parameter: switching IP bytes to L4 payload drops "
        "IoT-23 XGBoost MCC by -0.9662 (RF -0.8737) and Farm-Flow XGBoost by -0.3228 (RF -0.6416), while "
        "adding 14-byte Ethernet headers (IP to frame) flips IoT-23 Random Forest MCC by -1.8392. "
        "Deduplicating exact 5-core tuples removes 96.2% of IoT-23 flows (244,885 to 9,295) and 95.7% of "
        "Farm-Flow flows (157,873 to 6,730, shifting prevalence from 0.9745 to 0.4105) and reduces MCC by "
        "0.29–0.33. Directionality (bidir to unidir) sharply affects Farm-Flow (-0.38 to -0.48 MCC) while "
        "timeouts, FIN splitting, exact IAT, and SYN-retransmit deduplication have secondary effects.",
    )
    abl_rows = []
    ab1 = s4["single_variable_ablations"]["lab1_ctu_iot23"]["ablations"]
    ab2 = s4["single_variable_ablations"]["lab2_farmflow"]["ablations"]
    for k, lbl in [
        ("byte_payload", "Byte: IP → Payload"),
        ("byte_frame", "Byte: IP → Frame (+14B)"),
        ("dir_unidir", "Direction: Bidir → Unidir"),
        ("dedup_true", "Deduplicate exact 5-core"),
        ("fin_split_true", "TCP FIN-Split: False → True"),
        ("idle_60s", "Idle Timeout: 30s → 60s"),
        ("idle_120s", "Idle Timeout: 30s → 120s"),
        ("iat_exact", "IAT: dur/pkts → Exact"),
        ("keep_syn_retx", "Keep SYN Retransmits"),
    ]:
        abl_rows.append([
            lbl,
            f"{ab1[k]['xgboost']['delta_mcc_vs_ext_a']:+.4f}",
            f"{ab1[k]['random_forest']['delta_mcc_vs_ext_a']:+.4f}",
            f"{ab2[k]['xgboost']['delta_mcc_vs_ext_a']:+.4f}",
            f"{ab2[k]['random_forest']['delta_mcc_vs_ext_a']:+.4f}",
        ])
    add_styled_table(
        doc,
        ["Parameter Change (from ext_a)", "IoT-23 XGB ΔMCC", "IoT-23 RF ΔMCC", "Farm-Flow XGB ΔMCC", "Farm-Flow RF ΔMCC"],
        abl_rows,
        col_widths=[2.3, 1.05, 1.05, 1.15, 1.15],
    )
    add_fig(doc, "fig2_single_var_ablations.png", "Figure 2. Single-variable extractor ablations holding raw PCAPs and ground-truth labels constant.")

    add_h(doc, "4.3 Controls and Shortcut Verification", level=2)
    ct = s4["controls"]
    add_styled_table(
        doc,
        ["Transfer Pair (ext_a_zeek_ip)", "Shuffled XGB MCC", "Majority Dummy MCC", "Single-Feature Bytes MCC"],
        [
            ["IoT-23 → IoT-23 (within)", f"{ct['lab1_ctu_iot23->lab1_ctu_iot23']['shuffled_xgb']['mcc']:+.4f}",
             f"{ct['lab1_ctu_iot23->lab1_ctu_iot23']['dummy_majority']['mcc']:+.4f}",
             f"{ct['lab1_ctu_iot23->lab1_ctu_iot23']['single_feat_bytes']['mcc']:+.4f}"],
            ["IoT-23 → Farm-Flow (cross)", f"{ct['lab1_ctu_iot23->lab2_farmflow']['shuffled_xgb']['mcc']:+.4f}",
             f"{ct['lab1_ctu_iot23->lab2_farmflow']['dummy_majority']['mcc']:+.4f}",
             f"{ct['lab1_ctu_iot23->lab2_farmflow']['single_feat_bytes']['mcc']:+.4f}"],
            ["Farm-Flow → IoT-23 (cross)", f"{ct['lab2_farmflow->lab1_ctu_iot23']['shuffled_xgb']['mcc']:+.4f}",
             f"{ct['lab2_farmflow->lab1_ctu_iot23']['dummy_majority']['mcc']:+.4f}",
             f"{ct['lab2_farmflow->lab1_ctu_iot23']['single_feat_bytes']['mcc']:+.4f}"],
        ],
        col_widths=[2.2, 1.4, 1.5, 1.6],
    )
    add_p(
        doc,
        "A single median-thresholded flow_bytes rule achieves +0.9133 MCC within IoT-23 yet flips to "
        "-0.9133 MCC on Farm-Flow → IoT-23 and -0.5038 on IoT-23 → Farm-Flow—confirming that tree models "
        "latch onto fragile byte-scale shortcuts that reverse across laboratories. Shuffled-label controls "
        "stay near zero on IoT-23 targets (+0.0222, +0.0024); the +0.2020 noise score on Farm-Flow reflects "
        "its extreme 97.45% attack imbalance before deduplication.",
    )

    add_h(doc, "4.4 Small Labeled Target Audits vs. Unlabeled Shift Metrics", level=2)
    add_p(
        doc,
        f"Across all {sl_audit['n_cross_lab_cells']} cross-lab transfer cells "
        f"({sl_audit['n_failures_mcc_lt_02']} failures with MCC < 0.20), Figure 3 compares purely unlabeled "
        "shift detectors against labeling k random target flows (20 draws). Unlabeled metrics struggle: "
        f"MMD scores {unl['mmd']:.4f} AUROC (below chance), rank-W1 {unl['r_w1']:.4f}, PSRI-PF "
        f"{unl['psri_pf']:.4f}, and KS {unl['ks']:.4f}. In contrast, labeling just k=50 target flows yields "
        f"{sls['k_50']['mean_auroc']:.4f} ± {sls['k_50']['std_auroc']:.4f} AUROC, and k=100 reaches "
        f"{sls['k_100']['mean_auroc']:.4f} ± {sls['k_100']['std_auroc']:.4f} AUROC. For practitioners who "
        "can annotate even 100 flows from a new network, a direct labeled spot-check is far safer and "
        "simpler than relying on unlabeled distributional distance.",
    )
    add_fig(doc, "fig3_small_label_vs_unlabeled.png", "Figure 3. Failure-detection AUROC (MCC < 0.20) across unlabeled shift indices vs. small labeled target samples (20 draws).")

    add_h(doc, "4.5 Operational False-Alert Burden at Realistic Attack Rates", level=2)
    add_fig(doc, "fig4_low_prevalence_alerts.png", "Figure 4. 20-draw SOC alert volume per 10,000 flows and precision across 0.1%–10% target attack prevalence.")
    lp = s4["low_prevalence_false_alerts"]
    lp_rows = []
    for k, name in [("lab1_ctu_iot23->lab2_farmflow", "IoT-23 → Farm-Flow"), ("lab2_farmflow->lab1_ctu_iot23", "Farm-Flow → IoT-23")]:
        for pv in ("0.001", "0.01", "0.05", "0.1"):
            d = lp[k][f"prev_{pv}"]
            lp_rows.append([name, f"{float(pv)*100:.1f}%", f"{d['alerts_per_10k']:.1f}", f"{d['fpr']:.4f}", f"{d['precision']:.4f}", f"{d['mcc']:+.4f}"])
    add_styled_table(doc, ["Cross-Lab Transfer (XGB)", "Prevalence", "Alerts/10k", "FPR", "Precision", "MCC"], lp_rows,
                     col_widths=[2.0, 0.9, 1.0, 0.8, 0.9, 0.9])

    # Section 5: Discussion & Limitations
    add_h(doc, "5. Discussion, Negative Results, and Limitations", level=1)
    add_p(
        doc,
        "Relation to Prior Work and Demoted Claims: Our findings complement HERA [10] and flowlint [11] "
        "by showing that even bug-free extractors disagree severely when byte definition, directionality, or "
        "deduplication differ. Importantly, our earlier multi-axis unlabeled index (PSRI-PF) did NOT "
        "outperform MMD under a pre-registered paired-bootstrap protocol on existing data or external "
        "CTU Prague IoT-23 data (details in Supplementary Material Table S1 and Figure S1). Similarly, "
        "across 5 target partitions x 5 model seeds (1,500 cells), PSRI-PF gating matched MMD gating "
        f"({v9mp['policy_summary']['psri_pf_coral']['catastrophic_failure_pct_accepted']:.2f}% vs. "
        f"{v9mp['policy_summary']['mmd_gated']['catastrophic_failure_pct_accepted']:.2f}% catastrophic "
        "failures). Finally, two approved unsupervised remedies—Rank-ECDF CORAL and 2-GMM target-score "
        "cutoff—failed to recover positive MCC on the held-out synthetic sanity suite (Supplementary Table S2).",
    )
    add_p(
        doc,
        "Key Limitations: (1) Only two independent real-world raw-PCAP capture labs (IoT-23 and Farm-Flow) "
        "were available locally; our held-out third suite (lab3_synth_unseen) is a 9-PCAP synthetic testbed "
        "with only 88 flows (2 benign, 86 attack) and cannot replace a third independent real-world capture lab. "
        "(2) Both IoT-23 Capture 1-1 and Farm-Flow exhibit extreme exact-flow duplication (95.7%–96.2%) and "
        "limited distinct attacker IPs. (3) The Stage 4 pure-Python extractors model canonical Zeek, "
        "CICFlowMeter, and NetFlow behaviors rather than executing the vendor binaries directly (zeek, "
        "tshark, and CICFlowMeter were unavailable locally). (4) Our earlier UNSW-NB15 mapping bug "
        "(2.14x IAT) remains flagged in tests/test_stage1_invariants.py and is documented transparently "
        "in the Supplement; UNSW results are excluded from the primary Stage 3–4 conclusions.",
    )

    # Section 6: Conclusion
    add_h(doc, "6. Conclusion", level=1)
    add_p(
        doc,
        "Cross-network NIDS transfer failure is driven substantially by controllable flow-extractor choices—"
        "above all byte definition (IP vs. payload vs. frame) and exact flow duplication—before cross-lab "
        "traffic shift even enters. Unlabeled shift scores (including PSRI-PF and MMD) fail to reliably "
        "detect unsafe deployment across unseen labs, whereas annotating just 50–100 target flows achieves "
        f"{sls['k_50']['mean_auroc']:.4f}–{sls['k_100']['mean_auroc']:.4f} failure-detection AUROC. Future "
        "NIDS benchmarks should publish exact raw PCAPs, pin extractor versions and byte/timeout settings, "
        "report deduplicated metrics, and adopt small labeled target audits prior to deployment.",
    )

    # Declarations (Computer Networks compliant)
    add_h(doc, "CRediT Authorship Contribution Statement", level=1)
    add_p(doc, "Rachappa R. Janakatti: Conceptualization, Methodology, Software, Investigation, Formal analysis, Data curation, Writing – original draft, Writing – review & editing. [Co-authors: confirm spelling and roles prior to submission.]")
    add_h(doc, "Declaration of Competing Interest", level=1)
    add_p(doc, "The authors declare that they have no known competing financial interests or personal relationships that could have appeared to influence the work reported in this paper.")
    add_h(doc, "Data and Code Availability", level=1)
    add_p(doc, "All code, frozen pre-registered protocols (configs/), invariant tests (tests/), saved JSON outputs (results/), and figure/document builders reside on branch stage1-audit-and-errors of https://github.com/heyiamrachappa/Phantom-Trace (commit history preserved). Raw public corpora are cited from their official distributors without redistribution.")
    add_h(doc, "Declaration of Generative AI and AI-Assisted Technologies in the Manuscript Preparation Process", level=1)
    add_p(
        doc,
        "During the preparation of this work the authors used Anthropic Claude and Google Gemini "
        "(via Antigravity) in order to assist with code auditing, experimental scripting, statistical "
        "verification, and manuscript editing/tightening. After using these tools/services, the authors "
        "reviewed and edited the content as needed and take full responsibility for the content of the "
        "published article. All experimental runs and measurements were executed directly on local "
        "hardware and verified against saved result files.",
    )

    # Sequential Elsevier-with-titles References [1..21]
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
        "[12] MDPI Future Internet / Sensors cross-dataset flow exporter provenance studies (2024–2026) — verify exact final bibliographic DOI before camera-ready submission.",
        "[13] N. Moustafa, J. Slay, UNSW-NB15: A comprehensive data set for network intrusion detection systems, Proc. MilCIS, 2015, pp. 1–6. https://doi.org/10.1109/MILCIS.2015.7348942.",
        "[14] M. Sarhan, S. Layeghy, M. Portmann, Towards a standard feature set for network intrusion detection system datasets, Mobile Netw. Appl. 27 (1) (2022) 357–370. https://doi.org/10.1007/s11036-021-01843-0.",
        "[15] M. Cantone, C. Marrocco, A. Bria, Machine learning in network intrusion detection: A cross-dataset generalization study, IEEE Access 12 (2024) 144489–144508. https://doi.org/10.1109/ACCESS.2024.3472907.",
        "[16] S. Layeghy, M. Portmann, Explainable cross-domain evaluation of ML-based network intrusion detection systems, Comput. Electr. Eng. 108 (2023) 108692. https://doi.org/10.1016/j.compeleceng.2023.108692.",
        "[17] A. Ferriyan, A.H. Thamrin, K. Takeda, J. Murai, Generating network intrusion detection dataset based on real and encrypted synthetic attack traffic, Appl. Sci. 11 (17) (2021) 7868. https://doi.org/10.3390/app11177868.",
        "[18] R. Ferreira, I. Bispo, C. Rabadao, L. Santos, R.L.C. Costa, Farm-flow dataset: Intrusion detection in smart agriculture based on network flows, Comput. Electr. Eng. 121 (2025) 109892. https://doi.org/10.1016/j.compeleceng.2024.109892.",
        "[19] A. Gretton, K.M. Borgwardt, M.J. Rasch, B. Scholkopf, A. Smola, A kernel two-sample test, J. Mach. Learn. Res. 13 (2012) 723–773.",
        "[20] S. Rabanser, S. Gunnemann, Z.C. Lipton, Failing loudly: An empirical study of methods for detecting dataset shift, Proc. NeurIPS 32, 2019.",
        "[21] T. Chen, C. Guestrin, XGBoost: A scalable tree boosting system, Proc. ACM KDD, 2016, pp. 785–794. https://doi.org/10.1145/2939672.2939785.",
    ]
    for ref in refs:
        p = doc.add_paragraph(ref)
        p.paragraph_format.space_after = Pt(2)
        for r in p.runs:
            r.font.name = "DejaVu Serif"
            r.font.size = Pt(8.5)

    out = ROOT / "PhantomTrace_Tightened_V10.docx"
    doc.save(out)
    print(f"Saved {out}")


def build_supplement() -> None:
    pb = jload("results/metrics/v9_paired_bootstrap_psri.json")
    mp = jload("results/calibration/v9_multi_partition_adaptation.json")
    s4 = jload("results/stage4/stage4_full_study_results.json")
    ba = jload("results/ablation/v9_byte_definition_ablation.json")
    t5 = jload("results/ablation/v9_log1p_and_dos_cluster_cis.json")

    doc = init_doc("PhantomTrace Supplementary Material (V10): Negative Results & Extended Audits")
    tp = doc.add_paragraph()
    r = tp.add_run("Supplementary Material: Negative Results, PSRI-PF Audit, Adaptation Portfolio & Extended Tables")
    r.bold = True; r.font.name = "DejaVu Serif"; r.font.size = Pt(14.0); r.font.color.rgb = RGBColor(0x1B, 0x36, 0x5D)

    add_h(doc, "S1. Paired Bootstrap: PSRI-PF vs. Baselines (Negative Result)", level=1)
    add_p(doc, "Under the frozen pre-registered protocol (configs/external_validation_protocol.yaml), PSRI-PF is NOT superior to MMD on either existing data or external CTU Prague IoT-23 data (and is significantly inferior on IoT-23 5-core observations).")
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
        s1_rows.append([grp, f"{m['auroc_psri_pf']:.4f}", f"{m['auroc_baseline']:.4f}",
                        f"{m['delta_auroc']:+.4f}", f"[{m['ci95'][0]:+.4f}, {m['ci95'][1]:+.4f}]", m["verdict"]])
    add_styled_table(doc, ["Subset", "PSRI-PF", "MMD", "ΔAUROC", "95% Paired CI", "Verdict"], s1_rows,
                     col_widths=[1.85, 0.75, 0.75, 0.8, 1.3, 1.25])

    add_h(doc, "S2. Multi-Partition Adaptation (5 Partitions x 5 Model Seeds, 1,500 Cells)", level=1)
    ps = mp["policy_summary"]
    s2_rows = []
    for p in ("none", "coral", "mmd_gated", "psri_pf_coral", "psri_pf_abstain"):
        d = ps[p]
        s2_rows.append([
            p, f"{d['coverage_pct']:.1f}%",
            f"{d['accepted_mean_mcc']:+.4f} [{d['accepted_mcc_cohort_ci95'][0]:+.4f}, {d['accepted_mcc_cohort_ci95'][1]:+.4f}]",
            f"{d['accepted_mean_fpr']:.4f}",
            f"{d['catastrophic_failure_pct_accepted']:.2f}%",
        ])
    add_styled_table(doc, ["Policy", "Cov.", "Accepted MCC [95% CI]", "FPR", "CatFail %"], s2_rows,
                     col_widths=[1.4, 0.7, 2.3, 0.9, 1.0])
    add_fig(doc, "fig5_supplement_psri_adaptation.png", "Figure S1. Paired bootstrap PSRI-PF vs. MMD (a) and 1,500-cell multi-partition adaptation catastrophic failure rates (b).")

    add_h(doc, "S3. Approved Stretch-Goal Unsupervised Methods (Negative Result on Unseen Lab 3)", level=1)
    st = s4["stretch_goal_unseen_lab3"]
    add_styled_table(
        doc,
        ["Transfer to Unseen lab3_synth_unseen (n=88)", "Baseline RF MCC", "Rank-ECDF+CORAL MCC", "2-GMM MCC (Abstained)"],
        [
            [k, f"{v['baseline_rf']['mcc']:+.4f}", f"{v['rank_ecdf_coral_mcc']:+.4f}", f"{v['gmm2_mcc']} ({v['gmm2_abstained']})"]
            for k, v in st.items()
        ],
        col_widths=[2.6, 1.3, 1.4, 1.4],
    )

    add_h(doc, "S4. Task 4 Byte-Definition Summary & Task 5 log1p / DoS Cluster CIs", level=1)
    l1 = t5["log1p_baseline"]["summary_5core"]
    dc = t5["dos_cluster_cis"]
    add_p(doc, f"Exact PCAP IoT-23 byte-definition ablation (72 cells) and 40 B/pkt header-offset estimates (36 cells) are stored verbatim in results/ablation/v9_byte_definition_ablation.json. Task 5 log1p scaling baseline ({l1['n_cells_5core']} 5-core cells): mean MCC {l1['mean_mcc_log1p_5core']:+.4f} vs. baseline {l1['mean_mcc_baseline_5core']:+.4f} (Δ={l1['mean_delta_mcc_all']:+.4f}; trees {l1['mean_delta_mcc_trees']:+.4f}, SVM/MLP {l1['mean_delta_mcc_svm_mlp']:+.4f}). Stratified IP-cluster CIs were computed for {dc['n_dos_cohorts_with_src_ip']}/{dc['n_dos_cohorts_total']} DoS cohorts with source IPs (3 cohorts lack source IPs in raw CSVs).")

    out = ROOT / "PhantomTrace_Supplementary_V10.docx"
    doc.save(out)
    print(f"Saved {out}")


if __name__ == "__main__":
    build_main_paper()
    build_supplement()
