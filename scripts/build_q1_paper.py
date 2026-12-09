#!/usr/bin/env python3
"""Build the complete formal Q1 journal manuscript (DOCX) directly from verified JSON artifacts in `results/`."""

from __future__ import annotations

import json
from pathlib import Path
import docx
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
FIGS = RESULTS / "figures"
OUT_DOCX = Path("/home/spidey/Downloads/PhantomTrace_Q1_Paper.docx")

NAVY = RGBColor(0x1E, 0x3A, 0x5F)
SLATE = RGBColor(0x33, 0x41, 0x55)
DARK = RGBColor(0x0F, 0x17, 0x2A)
MUTED = RGBColor(0x64, 0x74, 0x8B)

MODEL_ORDER = ["random_forest", "xgboost", "lightgbm", "catboost", "svm", "isolation_forest", "mlp"]
MODEL_LABELS = {
    "random_forest": "Random Forest",
    "xgboost": "XGBoost",
    "lightgbm": "LightGBM",
    "catboost": "CatBoost",
    "svm": "SVM (RBF+Platt)",
    "isolation_forest": "Isolation Forest",
    "mlp": "MLP",
}


def load_json(rel: str) -> dict:
    with open(RESULTS / rel) as f:
        return json.load(f)


def set_cell_shading(cell, fill_hex: str) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    tcPr.append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>'))


def set_cell_margins(cell, top=55, bottom=55, left=80, right=80) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = OxmlElement("w:tcMar")
    for m, val in [("top", top), ("bottom", bottom), ("left", left), ("right", right)]:
        node = OxmlElement(f"w:{m}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tcMar.append(node)
    tcPr.append(tcMar)


def set_table_borders(table) -> None:
    tblPr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        '<w:top w:val="single" w:sz="8" w:space="0" w:color="1E3A5F"/>'
        '<w:bottom w:val="single" w:sz="8" w:space="0" w:color="1E3A5F"/>'
        '<w:insideH w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/>'
        '<w:left w:val="none"/><w:right w:val="none"/><w:insideV w:val="none"/>'
        '</w:tblBorders>'
    )
    tblPr.append(borders)


def prevent_row_split(row) -> None:
    trPr = row._tr.get_or_add_trPr()
    trPr.append(OxmlElement("w:cantSplit"))


def repeat_header_row(row) -> None:
    trPr = row._tr.get_or_add_trPr()
    trPr.append(OxmlElement("w:tblHeader"))


def add_page_number_footer(section) -> None:
    footer = section.footer
    p = footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r1 = p.add_run("PhantomTrace — Q1 Journal Manuscript   |   Page ")
    r1.font.name = "Georgia"
    r1.font.size = Pt(8.5)
    r1.font.color.rgb = MUTED
    fld = parse_xml(r'<w:fldSimple %s w:instr="PAGE"/>' % nsdecls("w"))
    p._p.append(fld)


def add_header(section) -> None:
    hdr = section.header
    p = hdr.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    r = p.add_run("PhantomTrace: Cross-Dataset, Temporal, and Host-Disjoint Intrusion Auditing")
    r.font.name = "Georgia"
    r.font.size = Pt(8.5)
    r.font.italic = True
    r.font.color.rgb = MUTED


def add_heading(doc: Document, text: str, level: int = 1) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.keep_with_next = True
    if level == 1:
        p.paragraph_format.space_before = Pt(14)
        p.paragraph_format.space_after = Pt(5)
        r = p.add_run(text)
        r.font.name = "Georgia"
        r.font.size = Pt(13)
        r.font.bold = True
        r.font.color.rgb = NAVY
        # Subtle bottom border under H1
        pBdr = parse_xml(f'<w:pBdr {nsdecls("w")}><w:bottom w:val="single" w:sz="6" w:space="3" w:color="CBD5E1"/></w:pBdr>')
        p._p.get_or_add_pPr().append(pBdr)
    else:
        p.paragraph_format.space_before = Pt(10)
        p.paragraph_format.space_after = Pt(3)
        r = p.add_run(text)
        r.font.name = "Georgia"
        r.font.size = Pt(11)
        r.font.bold = True
        r.font.color.rgb = SLATE


def add_body(doc: Document, text: str, bold_prefix: str | None = None, space_after: float = 5.5) -> None:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = 1.15
    if bold_prefix:
        rb = p.add_run(bold_prefix)
        rb.font.name = "Georgia"
        rb.font.size = Pt(10)
        rb.font.bold = True
        rb.font.color.rgb = DARK
    r = p.add_run(text)
    r.font.name = "Georgia"
    r.font.size = Pt(10)
    r.font.color.rgb = DARK


def add_bullet(doc: Document, lead: str, text: str) -> None:
    p = doc.add_paragraph(style="List Bullet")
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p.paragraph_format.space_before = Pt(1)
    p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.line_spacing = 1.12
    rb = p.add_run(lead)
    rb.font.name = "Georgia"
    rb.font.size = Pt(9.8)
    rb.font.bold = True
    rb.font.color.rgb = DARK
    r = p.add_run(text)
    r.font.name = "Georgia"
    r.font.size = Pt(9.8)
    r.font.color.rgb = DARK


def add_equation(doc: Document, eq_text: str, eq_num: str) -> None:
    tbl = doc.add_table(rows=1, cols=2)
    tbl.autofit = False
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.columns[0].width = Inches(6.35)
    tbl.columns[1].width = Inches(0.48)
    c0, c1 = tbl.rows[0].cells
    c0.width = Inches(6.35)
    c1.width = Inches(0.48)
    prevent_row_split(tbl.rows[0])
    p0 = c0.paragraphs[0]
    p0.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p0.paragraph_format.space_before = Pt(4)
    p0.paragraph_format.space_after = Pt(4)
    r0 = p0.add_run(eq_text)
    r0.font.name = "Cambria Math"
    r0.font.size = Pt(9.5)
    r0.font.italic = True
    p1 = c1.paragraphs[0]
    p1.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    p1.paragraph_format.space_before = Pt(4)
    p1.paragraph_format.space_after = Pt(4)
    r1 = p1.add_run(f"({eq_num})")
    r1.font.name = "Georgia"
    r1.font.size = Pt(9.5)
    r1.font.color.rgb = SLATE


def add_table(doc: Document, caption: str, headers: list[str], rows: list[list[str]], col_widths: list[float] | None = None, font_pt: float = 8.0, footnote: str | None = None) -> None:
    cap_p = doc.add_paragraph()
    cap_p.paragraph_format.keep_with_next = True
    cap_p.paragraph_format.space_before = Pt(9)
    cap_p.paragraph_format.space_after = Pt(3)
    rc = cap_p.add_run(caption)
    rc.font.name = "Georgia"
    rc.font.size = Pt(9.2)
    rc.font.bold = True
    rc.font.color.rgb = NAVY

    tbl = doc.add_table(rows=len(rows) + 1, cols=len(headers))
    tbl.autofit = False
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(tbl)
    if col_widths:
        for j, w in enumerate(col_widths):
            tbl.columns[j].width = Inches(w)

    # Header row
    hdr_row = tbl.rows[0]
    repeat_header_row(hdr_row)
    prevent_row_split(hdr_row)
    for j, h in enumerate(headers):
        cell = hdr_row.cells[j]
        if col_widths:
            cell.width = Inches(col_widths[j])
        set_cell_shading(cell, "1E3A5F")
        set_cell_margins(cell, top=60, bottom=60, left=65, right=65)
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        p = cell.paragraphs[0]
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT if j <= 1 else WD_ALIGN_PARAGRAPH.RIGHT
        r = p.add_run(h)
        r.font.name = "Georgia"
        r.font.size = Pt(font_pt)
        r.font.bold = True
        r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)

    # Body rows
    for i, row_vals in enumerate(rows):
        row = tbl.rows[i + 1]
        prevent_row_split(row)
        is_ref = any("All-Positive" in str(v) for v in row_vals)
        bg = "E2E8F0" if is_ref else ("F8FAFC" if i % 2 == 1 else "FFFFFF")
        for j, val in enumerate(row_vals):
            cell = row.cells[j]
            if col_widths:
                cell.width = Inches(col_widths[j])
            set_cell_shading(cell, bg)
            set_cell_margins(cell, top=42, bottom=42, left=65, right=65)
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT if j <= 1 else WD_ALIGN_PARAGRAPH.RIGHT
            r = p.add_run(str(val))
            r.font.name = "Georgia"
            r.font.size = Pt(font_pt)
            if is_ref:
                r.font.bold = True
            r.font.color.rgb = DARK

    if footnote:
        fp = doc.add_paragraph()
        fp.paragraph_format.space_before = Pt(2)
        fp.paragraph_format.space_after = Pt(6)
        rf = fp.add_run(footnote)
        rf.font.name = "Georgia"
        rf.font.size = Pt(8.2)
        rf.font.italic = True
        rf.font.color.rgb = SLATE


def add_figure(doc: Document, img_path: Path, caption: str, width_in: float = 6.7) -> None:
    p_img = doc.add_paragraph()
    p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_img.paragraph_format.keep_with_next = True
    p_img.paragraph_format.space_before = Pt(8)
    p_img.paragraph_format.space_after = Pt(3)
    p_img.add_run().add_picture(str(img_path), width=Inches(width_in))

    p_cap = doc.add_paragraph()
    p_cap.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p_cap.paragraph_format.space_before = Pt(0)
    p_cap.paragraph_format.space_after = Pt(7)
    r = p_cap.add_run(caption)
    r.font.name = "Georgia"
    r.font.size = Pt(8.8)
    r.font.italic = True
    r.font.color.rgb = SLATE


def build_paper() -> None:
    splits = load_json("q1_splits_report.json")
    prim = load_json("metrics/primary_benchmark.json")
    oper = load_json("metrics/operational_prevalence.json")
    ua = load_json("ablation/unit_cleaning_dedup.json")
    cal = load_json("calibration/q1_calibration_adaptation.json")
    dos = load_json("metrics/dos_cross_dataset.json")
    stats = load_json("metrics/q1_statistics_and_shift.json")
    imp = load_json("shap/q1_importance.json")

    doc = Document()
    sec = doc.sections[0]
    sec.page_width = Inches(8.27)   # A4
    sec.page_height = Inches(11.69)
    sec.top_margin = Inches(0.75)
    sec.bottom_margin = Inches(0.75)
    sec.left_margin = Inches(0.72)
    sec.right_margin = Inches(0.72)
    add_header(sec)
    add_page_number_footer(sec)

    # Title Block
    tp = doc.add_paragraph()
    tp.paragraph_format.space_before = Pt(2)
    tp.paragraph_format.space_after = Pt(6)
    rt = tp.add_run(
        "PhantomTrace: A Reproducible Cross-Dataset, Temporal, and Host-Disjoint "
        "Evaluation Framework for Machine Learning-Based Network Intrusion Detection"
    )
    rt.font.name = "Georgia"
    rt.font.size = Pt(16.5)
    rt.font.bold = True
    rt.font.color.rgb = NAVY

    ap = doc.add_paragraph()
    ap.paragraph_format.space_before = Pt(0)
    ap.paragraph_format.space_after = Pt(2)
    ra = ap.add_run("Rachappa R Janakatti")
    ra.font.name = "Georgia"
    ra.font.size = Pt(11)
    ra.font.bold = True
    ra.font.color.rgb = DARK

    af = doc.add_paragraph()
    af.paragraph_format.space_before = Pt(0)
    af.paragraph_format.space_after = Pt(8)
    raf = af.add_run(
        "Department of Computer Science and Engineering, BMS College of Engineering, "
        "Bengaluru, Karnataka, India   •   Corresponding email: rr.rachappajanakatti@gmail.com"
    )
    raf.font.name = "Georgia"
    raf.font.size = Pt(9.2)
    raf.font.color.rgb = SLATE

    # Highlights Box
    add_heading(doc, "Highlights", level=2)
    add_bullet(doc, "Leakage-Free Multi-Corpus Protocol: ",
               "Establishes an SI-normalized, unit-verified benchmark spanning Cleaned CIC-IDS-2017, UNSW-NB15, and NF-ToN-IoT-v2 with multi-day chronological splits (15.93 h gap) and zero-IP-overlap host-disjoint splits.")
    add_bullet(doc, "Cross-Dataset Failure & Operational Alert Volume: ",
               "Demonstrates that strong within-corpus performance (CatBoost MCC = 0.9849 under 15.93 h temporal transfer; XGBoost MCC = 0.7626 under host-disjoint transfer) collapses under bidirectional cross-corpus transfer (GBDT MCC ≤ 0.0024), while distance/neural boundaries generate 7,421–8,572 alerts per 10,000 flows at 1%–10% prevalence.")
    add_bullet(doc, "Mechanistic Account of Probability Saturation: ",
               "Quantifies standardized Wasserstein-1 (W1) and Kolmogorov–Smirnov (KS) shifts across absent TCP flag ratios (flow_ack_ratio W1 = 1.2553, KS = 0.6742), explaining why 40.87% of reverse-transfer MLP probabilities saturate below 10^-6 (median 3.29×10^-5, 25th percentile 1.93×10^-16).")
    add_bullet(doc, "Unsupervised Adaptation & Attack Generalization: ",
               "Shows that strictly label-free CORAL feature covariance alignment recovers reverse-transfer SVM from MCC = 0.0000 to +0.5401 and MLP from +0.0024 to +0.4808, and extends auditing across DoS/DDoS transfer (UNSW→ToN XGBoost MCC = 0.4729).")

    # Abstract
    add_heading(doc, "Abstract", level=1)
    p5_tw_cb = prim["results"]["time_wise"]["5_core"]["catboost"]
    p5_hw_xg = prim["results"]["host_wise"]["5_core"]["xgboost"]
    p5_hw_svm = prim["results"]["host_wise"]["5_core"]["svm"]
    p5_uc_svm = prim["results"]["unsw_to_cic"]["5_core"]["svm"]
    p5_cu_mlp = prim["results"]["cic_to_unsw"]["5_core"]["mlp"]
    coral_cu_svm = cal["unsupervised_adaptation"]["cic_to_unsw"]["5_core"]["svm"]["coral"]
    raw_s = ua["raw_vs_cleaned_cic"]["raw_stats"]
    cln_s = ua["raw_vs_cleaned_cic"]["cleaned_stats"]

    add_body(
        doc,
        f"Machine learning intrusion detectors routinely exceed 0.99 F1 on single-corpus benchmarks, yet fail unpredictably under live network deployment. "
        f"We introduce PhantomTrace, a reproducible auditing framework evaluating seven unified models (Random Forest, XGBoost, LightGBM, CatBoost, single-fit RBF SVM with validation Platt scaling, Isolation Forest, and MLP) over Cleaned CIC-IDS-2017, UNSW-NB15, and NF-ToN-IoT-v2 across five random seeds (42, 7, 13, 99, 2024). "
        f"Enforcing canonical SI normalization, five-feature common-support (5_core) vs. eleven-feature (11_si) schemas, multi-day chronological isolation (15.93 h overnight gap, N = {splits['time_wise']['test']['total']:,}), zero-IP-overlap host-disjoint splits (263 train / 110 test IPs), and realistic 1%–10% operational prevalences, we reveal sharp regime separation. "
        f"Under multi-day temporal separation, CatBoost achieves F1 = {p5_tw_cb['f1']['mean']:.4f} (MCC = {p5_tw_cb['mcc']['mean']:.4f}) and sustains F1 = {oper['results']['time_wise']['prev_1pct']['models']['catboost']['f1']['mean']:.4f} ({oper['results']['time_wise']['prev_1pct']['models']['catboost']['alerts_per_10k']['mean']:.1f} alerts/10k flows) at 1% prevalence. "
        f"Under IP-disjoint evaluation, XGBoost retains MCC = {p5_hw_xg['mcc']['mean']:.4f} (FPR = {p5_hw_xg['fpr']['mean']:.4f}), whereas SVM collapses into false alarms (FPR = {p5_hw_svm['fpr']['mean']:.4f}). "
        f"Across corpora, all tree ensembles collapse on UNSW→CIC (F1 = 0.0000) even after dataset cleaning (63.43% → 39.38% duplicates), while missing TCP flags (flow_ack_ratio W1 = 1.2553) saturate 40.87% of reverse CIC→UNSW MLP probabilities below 10^-6. "
        f"Strictly unsupervised CORAL alignment restores reverse SVM to F1 = {coral_cu_svm['f1']['mean']:.4f} (MCC = {coral_cu_svm['mcc']['mean']:.4f}), and DoS/DDoS auditing confirms that shift-aware validation is essential."
    )

    add_body(doc, "Network Intrusion Detection; Cross-Dataset Generalization; Temporal Evaluation; Host-Disjoint Splitting; Dataset Shift; Unsupervised Domain Adaptation", bold_prefix="Keywords: ")

    # 1. Introduction
    add_heading(doc, "1. Introduction", level=1)
    add_body(
        doc,
        "Supervised and anomaly-based machine learning models frequently report near-perfect accuracy and F1-scores on benchmark network intrusion datasets such as CIC-IDS-2017, UNSW-NB15, and NF-ToN-IoT-v2 [1, 2, 3]. "
        "However, operational security operations centers (SOCs) routinely observe severe degradation when models trained on historical or laboratory captures encounter traffic from new subnets, subsequent collection days, or heterogeneous flow exporters [4, 5]. "
        "A central methodological obstacle is that conventional random holdout evaluation conflates five distinct failure mechanisms: (i) flow-extractor unit discrepancies across corpora, (ii) non-common support caused by zero-imputation of absent protocol counters, (iii) duplicate flow memorization coupled with extreme class-prevalence distortion, (iv) same-host and same-day temporal leakage, and (v) decision-threshold miscalibration under covariate and prior probability shift."
    )
    add_body(
        doc,
        "Earlier cross-corpus studies often examine these hazards in isolation or rely on unaligned random holdouts within single-day PCAP captures [6, 7]. Moreover, standard F1 reporting without chance-corrected metrics hides trivial behavior: when an evaluation partition has attack prevalence π = 0.941, a trivial all-positive classifier obtains F1_trivial = 2π / (1 + π) = 0.9695 despite zero discriminative skill (MCC = 0.0000). Conversely, deploying high-ROC-AUC models calibrated on source attack prevalences of 33%–50% onto live enterprise links where true attacks constitute 1%–5% of traffic can overwhelm analysts with thousands of false alerts per 10,000 flows."
    )
    add_body(
        doc,
        "To resolve these ambiguities rigorously, we present PhantomTrace, a leakage-free, reproducible evaluation and diagnostic framework across seven unified detector families—Random Forest (RF), XGBoost (XGB), LightGBM (LGBM), CatBoost, single-fit RBF SVM with out-of-sample validation Platt scaling, Isolation Forest (IF), and Multilayer Perceptron (MLP)—evaluated across Engelen et al.'s Cleaned CIC-IDS-2017 [8], UNSW-NB15 [2], and NF-ToN-IoT-v2 [3]. "
        "Every experiment enforces canonical SI units (seconds and seconds^2) and contrasts a five-feature strictly observed core intersection (5_core) against the full eleven-feature zero-imputed SI schema (11_si)."
    )

    add_heading(doc, "1.1 Summary of Principal Research Contributions", level=2)
    add_bullet(doc, "(1) Leakage-Free Multi-Day Temporal and Zero-IP Host-Disjoint Benchmarking: ",
               "We replace synthetic or shuffled within-day proxies with a true chronological split spanning Cleaned CIC-IDS-2017 Thursday training/validation and Friday testing separated by a 15.93 h overnight gap (N_test = 447,610), alongside a strict zero-IP-overlap split over NF-ToN-IoT-v2 (263 train, 66 validation, and 110 disjoint test source IPs).")
    add_bullet(doc, "(2) Operational Low-Prevalence False-Alarm Auditing: ",
               "Across 1%, 5%, and 10% realistic operational attack prevalences, we evaluate False Positive Rate (FPR), Alerts per 10,000 flows, and Precision@1000 alongside MCC, revealing a stark stability separation between gradient-boosted trees (383–405 alerts/10k at 1% host-wise prevalence) and hyperplane/neural boundaries (7,421–8,443 alerts/10k).")
    add_bullet(doc, "(3) Causal Disentanglement of Unit Shift, Dataset Cleaning, Duplicates, and Prevalence: ",
               "Through paired uncorrected-μs ablations, a raw vs. Engelen-cleaned CIC-IDS-2017 comparison (duplicate fraction 63.43% vs. 39.38%), and a 2×2 factorial duplicate-prevalence decomposition, we demonstrate that dataset cleaning and deduplication alone do not rescue unaligned cross-corpus tree transfer (F1 = 0.0000), while prevalence dilution explains 99.0% of raw F1 decay on SVM.")
    add_bullet(doc, "(4) Mechanistic Account of Reverse Probability Saturation and Unsupervised CORAL Recovery: ",
               "Standardized Wasserstein-1 (W1) and Kolmogorov–Smirnov (KS) measurements trace the reverse-transfer MLP probability saturation (40.87% below 10^-6) to absent TCP flag distributions and packet-count scaling offsets. Strictly unlabeled CORAL covariance alignment recovers bidirectional reverse transfer up to MCC = +0.5401 (SVM) without target labels.")
    add_bullet(doc, "(5) Cross-Attack Generalization & Practitioner Artifact Release: ",
               "We validate PhantomTrace on DoS/DDoS traffic across all three public corpora and release a complete reproducible artifact package (src/, experiments/, materialized Parquet splits/, scripts/make_tables.py, Dockerfile, .zenodo.json, and the live Streamlit/Scapy diagnostic UI in tool/) enabling reviewers and practitioners to audit new detectors against every failure mode out of the box.")

    # 2. Related Work
    add_heading(doc, "2. Related Work", level=1)
    add_body(
        doc,
        "Public intrusion benchmarks have historically driven supervised NIDS progress. Sharafaldin et al. [1] released CIC-IDS-2017 using CICFlowMeter, while Moustafa and Slay [2] introduced UNSW-NB15 via IXIA PerfectStorm and Argus/Bro feature generation, and Sarhan et al. [3] standardized NetFlow schemas in NF-ToN-IoT-v2. Subsequent audits exposed serious data-quality flaws: Engelen et al. [8] identified flow-termination accounting bugs, mislabeled flows, and heavy duplication in CIC-IDS-2017, publishing an improved flow reconstruction; Liu et al. [9] further documented feature-generation artifacts across CIC datasets."
    )
    add_body(
        doc,
        "Methodologically, Arp et al. [4] and Pendlebury et al. [5] formalized pitfalls in learning-based security evaluation, notably spatial/temporal sampling bias and base-rate fallacy effects (Axelsson [10]). Apruzzese et al. [6] and Sommer and Paxson [11] highlighted that cross-dataset evaluations frequently fail even when within-dataset ROC-AUC exceeds 0.99. On statistical validation, Demšar [12] cautioned against misapplying omnibus rank tests to dependent or small-sample repeats, whereas Efron and Tibshirani [13] and McNemar [14] established bootstrap intervals and paired contingency tests as rigorous fixed-split estimators."
    )
    add_body(
        doc,
        "Calibration and domain adaptation provide two distinct lenses on shift. Platt [15] and Zadrozny and Elkan [16] calibrated monotonic posterior mappings from in-domain validation data, while Saerens et al. [17] derived closed-form Bayesian prior-shift adjustment. When covariate shifts alter marginal feature covariances rather than merely class priors, Sun and Saenko [18] proposed Correlation Alignment (CORAL), aligning second-order feature statistics without target labels. Whereas prior studies diagnose CIC-IDS-2017 flow cleaning [8], temporal malware decay [5], or methodological pitfalls [4, 6] in isolation, PhantomTrace unifies SI unit canonicalization, common-support ablation, multi-day chronological and zero-IP host-disjoint evaluation, operational low-prevalence alerting, unlabeled CORAL recovery, and DoS generalization in one executable auditing framework."
    )

    # 3. Canonical Pipeline, Datasets & Leakage-Free Splits
    add_heading(doc, "3. Canonical Pipeline, Datasets, and Leakage-Free Splits", level=1)
    add_heading(doc, "3.1 Public Corpora and Raw Label Mapping", level=2)
    add_body(
        doc,
        "We ingest three public network flow datasets without synthetic test contamination: "
        "(1) Engelen et al. Cleaned CIC-IDS-2017 [8] (Thursday WorkingHours containing 71,767 Infiltration - Portscan and 288,172 BENIGN flows; Friday WorkingHours containing 159,066 Portscan, 95,144 DDoS, and 288,544 BENIGN flows; Wednesday WorkingHours containing 192,163 DoS Hulk/GoldenEye/Slowloris/Slowhttptest and 319,120 BENIGN flows), contrasted against Original Raw CIC-IDS-2017 Friday PortScan (286,467 flows) [1]; "
        "(2) UNSW-NB15 combined training and testing CSVs [2] yielding 13,987 Reconnaissance, 16,353 DoS, and 93,000 Normal flows with ground-truth Argus flow descriptors; and "
        "(3) NF-ToN-IoT-v2 [3] (3,388,100 flows preserving IPV4_SRC_ADDR, scanning = 756,869, ddos/dos = 547,546, Benign = 1,218,993)."
    )

    add_heading(doc, "3.2 Leakage-Free Q1 Splitting Design", level=2)
    add_body(
        doc,
        "Table 1 summarizes the exact sample counts, attack prevalences, duplicate proportions over 11 SI features, and structural isolation guarantees across all six experimental split cohorts."
    )
    t1_rows = []
    for s in ["time_wise", "host_wise", "unsw_to_cic", "cic_to_unsw", "dos_unsw_to_cic", "dos_cic_to_unsw"]:
        r = splits[s]
        pi = r["test"]["prevalence"]
        all_pos = (2.0 * pi) / (1.0 + pi) if pi > 0 else 0.0
        extra = "Cross-corpus isolation"
        if "temporal_gap_hours" in r:
            extra = f"Overnight gap {r['temporal_gap_hours']:.2f} h (Thu→Fri)"
        elif "ip_counts" in r:
            ic = r["ip_counts"]
            extra = f"IPs tr/va/te={ic['train_ips']}/{ic['val_ips']}/{ic['test_ips']} (0 overlap)"
        t1_rows.append([
            s,
            f"{r['train']['total']:,} ({r['train']['prevalence']:.3f})",
            f"{r['val']['total']:,} ({r['val']['prevalence']:.3f})",
            f"{r['test']['total']:,} ({pi:.3f})",
            f"{r['train']['dup_pct_11']:.1f}% / {r['test']['dup_pct_11']:.1f}%",
            f"{all_pos:.4f}",
            extra,
        ])
    add_table(
        doc,
        "Table 1. Q1 split construction, class prevalence, exact-vector duplication rates, trivial all-positive F1 baselines, and structural isolation guarantees.",
        ["Split Strategy", "Train N (π)", "Val N (π)", "Test N (π)", "Dup % (Tr / Te)", "All-Pos F1", "Isolation Mechanism"],
        t1_rows,
        col_widths=[1.1, 1.05, 0.95, 1.05, 0.9, 0.65, 1.13],
        font_pt=7.5,
        footnote="Note: All splits use random_state = 42 for deterministic pool subsampling where bounded; time_wise trains on Cleaned Thursday ≤80th percentile timestamp, validates on ≥85th percentile (5.6 min buffer), and tests on Friday after a 15.93 h overnight gap. Cross-corpus UNSW→ToN and CIC→ToN evaluate 40,000 balanced NF-ToN-IoT-v2 scanning+benign flows (π = 0.5000, All-Pos F1 = 0.6667), while DoS→ToN cohorts evaluate 25,000 DoS/DDoS+benign flows (π = 0.4000, All-Pos F1 = 0.5714)."
    )

    add_heading(doc, "3.3 Canonical SI Units, UNSW State Mapping, and 5-Core Support", level=2)
    add_body(
        doc,
        "Flow exporters encode identical physical concepts using incompatible units and missing protocol indicators. Table 2 documents the exact canonical mapping onto 11 SI-normalized flow features (seconds and s^2) and distinguishes the strictly shared 5-feature intersection (5_core: flow_duration, flow_packet_count, flow_bytes, flow_size_mean, flow_interval_mean) from the six partially supported extended features (11_si). Specifically, UNSW-NB15 stores sinpkt and dinpkt in milliseconds per its schema specification (multiplied by 10^-3 to obtain seconds), whereas CIC-IDS-2017 stores Flow Duration and Flow IAT Mean in microseconds (multiplied by 10^-6) and Flow IAT Std in microseconds (squared after conversion to yield s^2). For UNSW-NB15 TCP flag ratios, the categorical state attribute is mapped directly to binary indicators: flow_fin_ratio = 1[state == 'FIN'], flow_syn_ratio = 1[state == 'SYN'], and flow_rst_ratio = 1[state == 'RST'], while ACK flags and variance fields are absent (zero-imputed)."
    )
    schema_rows = [
        ["flow_duration", "Yes", "Flow Duration × 10^-6 (μs→s)", "dur (s)", "FLOW_DURATION_MILLISECONDS\n× 10^-3 (ms→s)"],
        ["flow_packet_count", "Yes", "Tot Fwd + Tot Bwd Pkts", "spkts + dpkts", "IN_PKTS + OUT_PKTS"],
        ["flow_bytes", "Yes", "TotLen Fwd + Bwd Pkts", "sbytes + dbytes", "IN_BYTES + OUT_BYTES"],
        ["flow_size_mean", "Yes", "flow_bytes / pkts", "flow_bytes / pkts", "flow_bytes / pkts"],
        ["flow_interval_mean", "Yes", "Flow IAT Mean × 10^-6 (μs→s)", "0.5·(sinpkt+dinpkt) × 10^-3", "0.0 (absent, imputed)"],
        ["flow_size_var", "No", "(Packet Length Std)^2", "0.0 (absent, imputed)", "0.0 (absent, imputed)"],
        ["flow_interval_var", "No", "(Flow IAT Std × 10^-6)^2 (s^2)", "0.0 (absent, imputed)", "0.0 (absent, imputed)"],
        ["flow_fin_ratio", "No", "FIN Flag Count / pkts", "1[state == 'FIN']", "0.0 (aggregate TCP_FLAGS mask)"],
        ["flow_syn_ratio", "No", "SYN Flag Count / pkts", "1[state == 'SYN']", "0.0 (aggregate TCP_FLAGS mask)"],
        ["flow_rst_ratio", "No", "RST Flag Count / pkts", "1[state == 'RST']", "0.0 (aggregate TCP_FLAGS mask)"],
        ["flow_ack_ratio", "No", "ACK Flag Count / pkts", "0.0 (absent, imputed)", "0.0 (aggregate TCP_FLAGS mask)"],
    ]
    add_table(
        doc,
        "Table 2. Canonical 11-feature SI flow schema and 5_core common-support intersection across public datasets.",
        ["Canonical Feature", "5-Core", "CIC-IDS-2017 Raw Mapping", "UNSW-NB15 Raw Mapping", "NF-ToN-IoT-v2 Raw Mapping"],
        schema_rows,
        col_widths=[1.18, 0.50, 1.58, 1.48, 2.09],
        font_pt=7.5,
        footnote="Dataset support summary (non-constant observed features): CIC-IDS-2017: 11; UNSW-NB15: 8 (5_core + FIN/SYN/RST state indicators); NF-ToN-IoT-v2: 4 observed + interval mean imputed."
    )

    # 4. Experimental Protocol & Statistical Methodology
    add_heading(doc, "4. Unified Experimental Protocol and Statistical Methodology", level=1)
    add_heading(doc, "4.1 Locked Model Suite Across All Experiments", level=2)
    add_body(
        doc,
        "To eliminate cross-table configuration drift identified in preliminary audits, we lock one invariant hyperparameter and scaling specification per model family across all five seeds ∈ {42, 7, 13, 99, 2024} (src/models.py): "
        "(1) Random Forest: n_estimators ∈ {100, 200}, max_depth ∈ {None, 15}, tuned by validation F1; "
        "(2) XGBoost [21]: n_estimators = 200, max_depth = 6, learning_rate = 0.1, eval_metric = 'logloss'; "
        "(3) LightGBM [19]: n_estimators = 200, max_depth = 6, learning_rate = 0.1; "
        "(4) CatBoost [20]: iterations = 300, depth = 6, learning_rate = 0.1; "
        "(5) SVM: Standardized RBF-kernel SVC (C = 1.0, probability = False) fitted once per split and calibrated out-of-sample on validation decision_function outputs via LogisticRegression Platt scaling (eliminating internal 5-fold LIBSVM CV label-flip artifacts); "
        "(6) Isolation Forest [22]: contamination = 0.1 fitted exclusively on standardized source features, oriented by validation ROC-AUC sign, and thresholded at the validation-optimal F1 point without ever inspecting target labels; and "
        "(7) MLP: Standardized two-layer architecture with hidden_layer_sizes = (100,) and early_stopping = True on source validation."
    )

    add_heading(doc, "4.2 Evaluation Metrics, Threshold Calibration, and Domain Adaptation", level=2)
    add_body(
        doc,
        "At true attack prevalence π ∈ (0, 1), a trivial all-positive predictor achieves zero correlation yet high F1, underscoring the necessity of evaluating Matthews Correlation Coefficient (MCC), Balanced Accuracy (BA), False Positive Rate (FPR), and operational alert volume per 10,000 flows alongside F1:"
    )
    add_equation(doc, "F1_trivial = 2π / (1 + π),     MCC_all-positive = 0.0000", "1")
    add_equation(doc, "MCC = (TP·TN − FP·FN) / √[(TP + FP)(TP + FN)(TN + FP)(TN + FN)]", "2")
    add_body(
        doc,
        "To prevent SOC alert fatigue under realistic low prevalences (π ∈ {0.01, 0.05, 0.10}), we report Alerts/10k = 10,000 × PPR (where PPR = (TP + FP) / N) and top-ranked Precision@1000. For threshold calibration experiments, we distinguish source-fitted methods—Platt logistic scaling [15], non-parametric Isotonic Regression [16], and validation-optimal source thresholding—from target-informed diagnostics: Saerens et al. [17] prior-shift adjustment,"
    )
    add_equation(doc, "p' / (1 − p') = ρ · [p / (1 − p)],     ρ = [π_t / (1 − π_t)] · [(1 − π_s) / π_s]", "3")
    add_body(
        doc,
        "and exact target-optimal threshold bounds computed over every distinct sorted prediction score (eliminating coarse-grid misses). Finally, we benchmark two strictly unsupervised feature alignment baselines that observe only unlabeled target covariates X_target: Quantile Matching onto source marginal distributions, and Correlation Alignment (CORAL) [18], which transforms standardized source features Z_s via C_s^(-1/2) C_t^(1/2) to match target second-order covariance before classification."
    )

    add_heading(doc, "4.3 Fixed-Split Statistical Inference and Shift Quantification", level=2)
    add_body(
        doc,
        "Because repeated random seeds evaluated on identical fixed test splits do not represent independent dataset replications, small-n nonparametric seed tests (e.g., 5-seed Wilcoxon p_min = 0.0625) lack statistical validity and power. Instead, we compute 1,000-resample stratified bootstrap 95% confidence intervals over test flows [13] and evaluate paired model contingency significance via continuity-corrected McNemar χ² tests [14] with Holm-Bonferroni correction (α = 0.05) across all model pairs. To mechanistically explain extreme low-probability saturation, we compute per-feature standardized Wasserstein-1 distance W1 = ∫|F_s(z) − F_t(z)| dz and two-sample Kolmogorov–Smirnov (KS) statistics on z-scored source vs. target inputs."
    )

    # 5. Primary Empirical Results
    add_heading(doc, "5. Primary Empirical Results (Unit-Corrected 5-Core & 11-SI)", level=1)
    add_heading(doc, "5.1 Multi-Day Temporal, Host-Disjoint, and Cross-Corpus Transfer", level=2)
    add_body(
        doc,
        "Table 3 reports the complete primary benchmark over the shared 5-feature SI intersection (5_core) across all six leakage-free evaluation cohorts. Two sharp regimes emerge. First, within-corpus generalization across genuine operational boundaries remains highly effective for modern gradient-boosted ensembles: under multi-day temporal separation (15.93 h gap from Thursday to Friday, 447,610 test flows), CatBoost achieves F1 = 0.9902 ± 0.0016 (MCC = 0.9849, FPR = 0.0038), followed closely by SVM (MCC = 0.9781), LightGBM (MCC = 0.9761), and XGBoost (MCC = 0.9737). Under strict zero-IP-overlap host-wise evaluation on NF-ToN-IoT-v2 (110 unseen test IPs), all four tree ensembles sustain robust separation (XGBoost F1 = 0.9168, MCC = 0.7626, FPR = 0.0299), whereas distance-based SVM (FPR = 0.8428, MCC = 0.2893), Isolation Forest (FPR = 0.8270, MCC = 0.1484), and MLP (FPR = 0.7399, MCC = 0.3121) suffer catastrophic false-alarm inflation, issuing 8,916 to 9,477 alerts per 10,000 flows."
    )
    add_body(
        doc,
        "Second, across distinct collection corpora without synthetic leakage, unadapted classifiers fail decisively. On UNSW→CIC, RF, XGBoost, LightGBM, CatBoost, and Isolation Forest record F1 = 0.0000 and negative MCC (-0.2889 to -0.3831), performing worse than trivial chance; SVM alone retains strong ranking separability (ROC-AUC = 0.9968, PR-AUC = 0.9757, F1 = 0.6666, MCC = 0.4733) albeit at FPR = 0.5507. In the reverse direction (CIC→UNSW) and onto NF-ToN-IoT-v2 (unsw_to_ton, cic_to_ton), default-threshold F1 drops near zero across all tree and neural models despite moderate ranking AUC (e.g., CIC→UNSW MLP ROC-AUC = 0.7911 vs. F1 = 0.0001). Figure 2 illustrates this sharp bifurcation across evaluation regimes."
    )

    t3_rows = []
    for s in ["time_wise", "host_wise", "unsw_to_cic", "cic_to_unsw", "unsw_to_ton", "cic_to_ton"]:
        ref = prim["all_positive_reference"][s]
        for m in MODEL_ORDER:
            d = prim["results"][s]["5_core"][m]
            t3_rows.append([
                s,
                MODEL_LABELS[m],
                f"{d['f1']['mean']:.4f} ± {d['f1']['std']:.4f}",
                f"{d['mcc']['mean']:.4f}",
                f"{d['balanced_accuracy']['mean']:.4f}",
                f"{d['roc_auc']['mean']:.4f}",
                f"{d['fpr']['mean']:.4f}",
                f"{d['alerts_per_10k']['mean']:.1f}",
                f"{d['precision_at_1000']['mean']:.4f}",
            ])
        t3_rows.append([
            s, "All-Positive Ref", f"{ref['f1']:.4f}", "0.0000", "0.5000", "0.5000", "1.0000", "10000.0", f"{ref['precision']:.4f}"
        ])
    add_table(
        doc,
        "Table 3. Primary unit-corrected 5-core common-support benchmark across seven unified models and six leakage-free evaluation strategies (mean ± SD over five seeds).",
        ["Strategy", "Model", "F1 (mean ± SD)", "MCC", "BA", "ROC-AUC", "FPR", "Alerts/10k", "P@1000"],
        t3_rows,
        col_widths=[0.88, 1.12, 1.28, 0.56, 0.54, 0.60, 0.54, 0.68, 0.63],
        font_pt=7.1,
    )

    add_figure(doc, FIGS / "fig1_architecture.png",
               "Figure 1. PhantomTrace Q1 reproducible evaluation architecture, enforcing canonical SI normalization, 5-core vs. 11-SI schema isolation, multi-day temporal and zero-IP host-wise splits, operational prevalence stress-testing, unsupervised domain adaptation, and paired statistical diagnostics.",
               width_in=6.65)
    add_figure(doc, FIGS / "fig2_primary_mcc_comparison.png",
               "Figure 2. Matthews Correlation Coefficient (MCC) across all six primary evaluation cohorts on 5-core unit-corrected features. Gradient-boosted ensembles succeed under temporal (15.93 h gap) and host-disjoint (0 IP overlap) within-corpus generalization, whereas unadapted cross-corpus transfer collapses around or below the trivial MCC = 0 line.",
               width_in=6.65)

    add_heading(doc, "5.2 Schema Sensitivity (5-Core vs. 11-SI) and Bootstrap Statistical Inference", level=2)
    add_body(
        doc,
        "Comparing the strictly observed 5_core schema against the 11_si zero-imputed schema (Table 4) exposes feature-induced fragility. Under multi-day time_wise evaluation (where all 11 CIC features are genuinely populated), adding packet-size variances and TCP flag ratios lifts RF from MCC = 0.9532 to 0.9865 (+0.0333), LightGBM to 0.9865, and SVM to 0.9905, while degrading Isolation Forest from 0.8631 to 0.3382 due to high-variance heavy-tailed noise. Under cross-dataset UNSW→CIC transfer, adding UNSW zero-imputed variance and ACK indicators destroys SVM's forward separability (ROC-AUC drops 0.9968 → 0.4731; MCC +0.4733 → -0.1085), confirming that unshared feature imputation acts as a destructive domain shortcut."
    )
    t4_rows = []
    for s in ["time_wise", "host_wise", "unsw_to_cic", "cic_to_unsw"]:
        for m in MODEL_ORDER:
            d5 = prim["results"][s]["5_core"][m]
            d11 = prim["results"][s]["11_si"][m]
            t4_rows.append([
                s, MODEL_LABELS[m],
                f"{d5['f1']['mean']:.4f}", f"{d11['f1']['mean']:.4f}",
                f"{d5['mcc']['mean']:.4f}", f"{d11['mcc']['mean']:.4f}",
                f"{d11['mcc']['mean'] - d5['mcc']['mean']:+.4f}",
                f"{d5['roc_auc']['mean']:.4f}", f"{d11['roc_auc']['mean']:.4f}",
            ])
    add_table(
        doc,
        "Table 4. Schema sensitivity comparing strictly shared 5-core features against zero-imputed 11-SI features across primary splits.",
        ["Strategy", "Model", "5-Core F1", "11-SI F1", "5-Core MCC", "11-SI MCC", "ΔMCC", "5-Core ROC", "11-SI ROC"],
        t4_rows,
        col_widths=[0.92, 1.15, 0.7, 0.68, 0.72, 0.7, 0.62, 0.67, 0.67],
        font_pt=7.3,
    )

    add_body(
        doc,
        "Stratified 1,000-resample bootstrap 95% confidence intervals and Holm-Bonferroni McNemar contingency tests (Table 5) establish statistical precision without relying on tiny seed counts. On time_wise (5_core), CatBoost's MCC 95% CI [0.9823, 0.9854] significantly exceeds Isolation Forest ([0.8976, 0.9055], McNemar χ² = 14,718.79, p_Holm < 0.0001). On host_wise, XGBoost [0.7573, 0.7682] statistically outperforms SVM [0.2893] and MLP [0.3121] (χ² = 3,209.82 and 3,310.31, p_Holm < 0.0001). Conversely, on unadapted cic_to_unsw, pairwise McNemar comparisons yield χ² = 0.50 (p_Holm = 1.0000), confirming symmetric null collapse across classifiers."
    )
    t5_rows = []
    for s in ["time_wise", "host_wise", "unsw_to_cic", "cic_to_unsw"]:
        for m in ["catboost", "xgboost", "random_forest", "svm", "mlp"]:
            ci = stats["bootstrap_cis_95"][s]["5_core"][m]
            t5_rows.append([
                s, MODEL_LABELS[m],
                f"[{ci['f1_ci95'][0]:.4f}, {ci['f1_ci95'][1]:.4f}]",
                f"[{ci['mcc_ci95'][0]:+.4f}, {ci['mcc_ci95'][1]:+.4f}]",
                f"[{ci['ba_ci95'][0]:.4f}, {ci['ba_ci95'][1]:.4f}]",
            ])
    add_table(
        doc,
        "Table 5. Fixed-split stratified 1,000-resample bootstrap 95% confidence intervals (5-core schema).",
        ["Strategy", "Model", "F1 95% CI", "MCC 95% CI", "BA 95% CI"],
        t5_rows,
        col_widths=[1.05, 1.35, 1.48, 1.5, 1.45],
        font_pt=7.6,
        footnote="Selected Holm-Bonferroni McNemar tests: time_wise XGB vs IF χ² = 10,799.73 (p_Holm < 1e-4); host_wise XGB vs SVM χ² = 3,209.82 (p_Holm < 1e-4); cic_to_unsw pairwise GBDT/SVM/MLP χ² = 0.50 (p_Holm = 1.000)."
    )

    # 6. Operational Low-Prevalence False-Alarm Audit
    add_heading(doc, "6. Operational Low-Prevalence False-Alarm Audit", level=1)
    add_body(
        doc,
        "Because reconnaissance typically represents a small fraction of operational enterprise flows, Table 6 evaluates models across subsampled attack prevalences π ∈ {1%, 5%, 10%} on time_wise, host_wise, and unsw_to_cic. Under 1% temporal prevalence (time_wise), CatBoost limits alerts to 136.3 per 10,000 flows (FPR = 0.0038) while achieving Precision@1000 = 0.9536 and MCC = 0.8451, making analyst triage viable. Under 1% IP-disjoint host_wise evaluation, gradient-boosted trees sustain MCC = 0.4279–0.4409 (383–405 alerts/10k), whereas SVM (8,442.6 alerts/10k, FPR = 0.8428), Isolation Forest (8,279.3/10k), and MLP (7,421.3/10k) saturate SOC alert queues with overwhelming benign false positives (Figure 3). Under unsw_to_cic at 1% prevalence, all uncalibrated GBDTs trigger 2,019–2,672 false alerts per 10k flows with zero true-positive recall (Precision@1000 = 0.0000)."
    )
    t6_rows = []
    for s in ["time_wise", "host_wise", "unsw_to_cic"]:
        for pv in ["prev_1pct", "prev_5pct", "prev_10pct"]:
            obj = oper["results"][s][pv]
            pi_lbl = f"{obj['attacks']/obj['test_n']:.1%}"
            for m in ["catboost", "xgboost", "random_forest", "svm", "mlp"]:
                d = obj["models"][m]
                t6_rows.append([
                    s, pi_lbl, MODEL_LABELS[m],
                    f"{d['f1']['mean']:.4f}", f"{d['mcc']['mean']:.4f}",
                    f"{d['fpr']['mean']:.4f}", f"{d['alerts_per_10k']['mean']:.1f}",
                    f"{d['precision_at_1000']['mean']:.4f}",
                ])
    add_table(
        doc,
        "Table 6. Operational low-prevalence audit (1%, 5%, 10%) reporting false-positive volume, alert burden per 10k flows, and triage Precision@1000.",
        ["Strategy", "Prev", "Model", "F1", "MCC", "FPR", "Alerts/10k", "P@1000"],
        t6_rows,
        col_widths=[0.95, 0.52, 1.25, 0.72, 0.76, 0.72, 0.95, 0.76],
        font_pt=7.3,
    )
    add_figure(doc, FIGS / "fig3_operational_prevalence_alerts.png",
               "Figure 3. Operational low-prevalence stress test (1%–10%): (a) MCC stability of GBDTs vs. neural/hyperplane decay under temporal and IP-disjoint evaluation; (b) alert burden per 10,000 flows demonstrating severe analyst overload (>7,400 alerts/10k) for unaligned SVM/MLP on unseen hosts.",
               width_in=6.65)

    # 7. Diagnostic Audits & Mechanistic Explanations
    add_heading(doc, "7. Diagnostic Audits, Probability Collapse, and Domain Adaptation", level=1)
    add_heading(doc, "7.1 Unit-Mismatch Diagnostic & Raw vs. Engelen-Cleaned CIC-IDS-2017", level=2)
    add_body(
        doc,
        "Table 7 contrasts the corrected 11_si schema against raw CIC μs values left unconverted and evaluates whether replacing Original Raw CIC-IDS-2017 (N = 286,467; 63.43% duplicate vectors; π = 0.5548) with Engelen et al. Cleaned CIC-IDS-2017 (N = 447,610; 39.38% duplicates; π = 0.3554) resolves UNSW→CIC failure. Strikingly, cleaning reduces duplication by 24.05 percentage points and alters SVM's ROC-AUC from 0.9257 to 0.9968 (MCC +0.4318 → +0.4733), yet leaves all four tree ensembles collapsed at F1 = 0.0000 in both cohorts. Likewise, in our 2×2 duplicate-and-prevalence control on UNSW→CIC (Table 8), SVM retains F1 = 0.6518 (MCC = 0.4213, ROC-AUC = 0.9108) when duplicates are removed at fixed natural prevalence (π = 0.3553, N = 3,180), but drops to F1 = 0.0168 (MCC = 0.0617, ROC-AUC = 0.9974) when evaluated on all flows subsampled to the unique cohort prevalence π = 0.0047 (N = 289,903). Thus, 99.0% of the F1 reduction (0.6666 → 0.0168 vs. 0.0173 in unique_nat) stems from class-prevalence dilution, while duplicates inflate SVM's ROC-AUC by +0.0866 (0.9108 → 0.9974) (Figure 5b)."
    )
    t7_rows = []
    for clbl, ck in [
        ("Cleaned CIC (dup=39.38%)", "unsw_to_clean_cic_5core"),
        ("Raw CIC (dup=63.43%)", "unsw_to_raw_cic_5core"),
    ]:
        for m in ["random_forest", "xgboost", "catboost", "svm", "mlp"]:
            d = ua["raw_vs_cleaned_cic"][ck][m]
            t7_rows.append([
                "Cleaning Audit", clbl, MODEL_LABELS[m],
                f"{d['f1']['mean']:.4f}", f"{d['mcc']['mean']:.4f}", f"{d['roc_auc']['mean']:.4f}", f"{d['fpr']['mean']:.4f}"
            ])
    for clbl, ck in [
        ("UNSW→CIC (SI 11)", "unsw_to_cic_si_11"),
        ("UNSW→CIC (Uncorr. μs)", "unsw_to_cic_uncorrected_11"),
        ("CIC→UNSW (SI 11)", "cic_to_unsw_si_11"),
        ("CIC→UNSW (Uncorr. μs)", "cic_to_unsw_uncorrected_11"),
    ]:
        for m in ["random_forest", "xgboost", "svm", "isolation_forest", "mlp"]:
            d = ua["unit_ablation"][ck][m]
            t7_rows.append([
                "Unit Ablation", clbl, MODEL_LABELS[m],
                f"{d['f1']['mean']:.4f}", f"{d['mcc']['mean']:.4f}", f"{d['roc_auc']['mean']:.4f}", f"{d['fpr']['mean']:.4f}"
            ])
    add_table(
        doc,
        "Table 7. Diagnostic comparison: Raw vs. Engelen-Cleaned CIC-IDS-2017 (5-core) and SI vs. uncorrected-μs feature ablation (11 features).",
        ["Audit", "Condition", "Model", "F1", "MCC", "ROC-AUC", "FPR"],
        t7_rows,
        col_widths=[0.95, 1.65, 1.35, 0.7, 0.75, 0.72, 0.71],
        font_pt=7.2,
    )

    t8_rows = []
    for cname, lbl in [
        ("full_nat", "Full Corpus (Natural π=0.3554, N=447,610)"),
        ("unique_at_full_prev", "Unique Flows (Matched π=0.3553, N=3,180)"),
        ("unique_nat", "Unique Flows (Natural π=0.0047, N=241,008)"),
        ("full_at_unique_prev", "Full Corpus (Matched π=0.0047, N=289,903)"),
    ]:
        co = ua["controlled_prevalence"][cname]
        for m in ["random_forest", "xgboost", "svm", "mlp"]:
            d = co["models"][m]
            t8_rows.append([lbl, MODEL_LABELS[m], f"{d['f1']['mean']:.4f}", f"{d['mcc']['mean']:.4f}", f"{d['roc_auc']['mean']:.4f}", f"{d['fpr']['mean']:.4f}"])
    add_table(
        doc,
        "Table 8. 2×2 Factorial Controlled-Prevalence & Duplicate Disentanglement on UNSW→CIC (5-core).",
        ["Cohort / Prevalence Control", "Model", "F1", "MCC", "ROC-AUC", "FPR"],
        t8_rows,
        col_widths=[2.45, 1.35, 0.72, 0.78, 0.78, 0.75],
        font_pt=7.3,
    )

    add_heading(doc, "7.2 Mechanistic Explanation of the 10^-16 Reverse-Transfer Collapse", level=2)
    add_body(
        doc,
        "Standardized Wasserstein-1 (W1) and KS diagnostics (Table 9, Figure 4a) reveal why CIC→UNSW classifiers emit near-zero positive probabilities without throwing runtime errors. In 11_si, CIC-trained models exploit TCP flag ratios—flow_ack_ratio (W1 = 1.2553, KS = 0.6742), flow_syn_ratio (W1 = 1.1204, KS = 0.6554), and flow_rst_ratio (W1 = 1.0252, KS = 0.5433)—whose target UNSW means are 0.0000 (or 0.0005 for RST). Even within shared 5_core covariates, UNSW flows contain far larger packet counts (44.67 ± 132.86 vs. CIC 9.54 ± 42.63; W1 = 0.8252, KS = 0.5052, max |z| = 142.2) and mean packet sizes (168.02 vs. 68.88 bytes; W1 = 0.7082, KS = 0.5536). Because negative-class benign flows in CIC exhibit higher packet counts and bytes, large positive target z-scores push linear and MLP pre-activations deep into negative logit saturation: the 5th, 25th, and 50th percentiles of CIC→UNSW MLP probabilities drop to 2.52×10^-33, 1.93×10^-16, and 3.29×10^-5, respectively, with 40.87% of all test outputs falling below 10^-6 (compared to 0.29% in UNSW→CIC)."
    )
    t9_rows = []
    for direction in ["cic_to_unsw", "unsw_to_cic"]:
        for r in stats["feature_shift_wasserstein_ks"][direction][:6]:
            t9_rows.append([
                direction, r["feature"],
                f"{r['src_mean']:.2f} ± {r['src_std']:.2f}",
                f"{r['tgt_mean']:.2f} ± {r['tgt_std']:.2f}",
                f"{r['wasserstein_standardized']:.4f}",
                f"{r['ks_statistic']:.4f}",
            ])
    add_table(
        doc,
        "Table 9. Top standardized Wasserstein-1 (W1) and Kolmogorov–Smirnov (KS) feature shifts driving cross-corpus logit saturation.",
        ["Direction", "Feature", "Source Mean ± SD", "Target Mean ± SD", "Std W1", "KS Stat"],
        t9_rows,
        col_widths=[1.0, 1.38, 1.38, 1.38, 0.85, 0.84],
        font_pt=7.4,
    )

    add_heading(doc, "7.3 Calibration vs. Unsupervised CORAL and Quantile Domain Adaptation", level=2)
    add_body(
        doc,
        "Table 10 compares source-fitted probability calibration (Platt, Isotonic, validation source-optimal), target-informed oracle bounds, and strictly unlabeled target adaptation (Quantile Matching and CORAL) across both directions (5_core). Because validation data originate from the source distribution, Platt and Isotonic calibration alone cannot shift decision boundaries across covariate shift (all CIC→UNSW supervised models remain at F1 ≤ 0.0001, MCC ≤ 0.0024). Even Saerens prior adjustment fails whenever probability logits are saturated in the wrong manifold. By contrast, Target-Optimal Oracle search reveals substantial latent ranking structure (UNSW→CIC SVM MCC = +0.9886; CIC→UNSW MLP MCC = +0.6464). Crucially, strictly label-free CORAL second-order alignment closes much of this gap in reverse transfer (Figure 4b): without inspecting a single UNSW label, CORAL raises SVM from MCC = 0.0000 to +0.5401 (F1 = 0.6967), MLP from +0.0024 to +0.4808 (F1 = 0.6612), CatBoost to +0.3920, XGBoost to +0.3693, and LightGBM to +0.3649. On UNSW→CIC 5_core, CORAL lifts tree ROC-AUC substantially (RF 0.1216 → 0.8011, XGB 0.3369 → 0.8394, MLP 0.4236 → 0.8718), indicating that covariance alignment restores feature-space alignment even when residual prior offsets still require adaptive thresholding."
    )
    t10_rows = []
    for direction in ["cic_to_unsw", "unsw_to_cic"]:
        for m in MODEL_ORDER:
            cm = cal["calibration"][direction]["5_core"][m]
            q = cal["unsupervised_adaptation"][direction]["5_core"][m]["quantile"]
            co = cal["unsupervised_adaptation"][direction]["5_core"][m]["coral"]
            t10_rows.append([
                direction, MODEL_LABELS[m],
                f"{cm['uncalibrated']['mcc']['mean']:+.4f}",
                f"{cm['isotonic_fixed05']['mcc']['mean']:+.4f}",
                f"{cm['prevalence_adjusted']['mcc']['mean']:+.4f}",
                f"{cm['target_optimal_mcc']['mcc']['mean']:+.4f}",
                f"{q['mcc']['mean']:+.4f} ({q['roc_auc']['mean']:.3f})",
                f"{co['mcc']['mean']:+.4f} ({co['roc_auc']['mean']:.3f})",
            ])
    add_table(
        doc,
        "Table 10. Source calibration, target-informed oracle upper bounds, and strictly unlabeled domain adaptation (MCC; ROC-AUC in parentheses for unsupervised aligners, 5-core).",
        ["Direction", "Model", "Uncal.", "Isotonic", "Prev-Adj*", "Oracle*", "Quantile (ROC)", "CORAL (ROC)"],
        t10_rows,
        col_widths=[0.9, 1.15, 0.62, 0.66, 0.68, 0.66, 1.08, 1.08],
        font_pt=7.2,
        footnote="*Prev-Adj and Oracle use target prevalence π_t or target labels solely as diagnostic upper bounds, not deployable procedures. Quantile and CORAL operate strictly on unlabeled target features."
    )
    add_figure(doc, FIGS / "fig4_shift_and_coral_adaptation.png",
               "Figure 4. Mechanistic diagnosis and unsupervised recovery on CIC→UNSW: (a) standardized Wasserstein-1 (W1) and KS feature shift driving 40.87% MLP saturation below 10^-6; (b) MCC before and after strictly unlabeled Quantile and CORAL feature alignment.",
               width_in=6.65)

    # 8. Generalization Beyond Reconnaissance (DoS/DDoS) & Feature Importance
    add_heading(doc, "8. Attack-Family Generalization (DoS/DDoS) and Feature Importance", level=1)
    add_body(
        doc,
        "To establish that PhantomTrace's failure diagnostics are not unique to port-scanning behaviors, Table 11 evaluates cross-dataset generalization on DoS/DDoS traffic across four transfer pairs (dos_unsw_to_cic, dos_cic_to_unsw, dos_unsw_to_ton, dos_cic_to_ton). Asymmetric directional collapse recurs across every corpus pair: on dos_unsw_to_ton, XGBoost achieves F1 = 0.6214 (MCC = 0.4729, ROC-AUC = 0.7851) and LightGBM achieves F1 = 0.5890 (MCC = 0.4411, ROC-AUC = 0.8797), and on dos_cic_to_ton MLP reaches F1 = 0.5777 (MCC = 0.4464), whereas reverse dos_cic_to_unsw GBDTs again collapse at default thresholds (F1 = 0.0002–0.0029, MCC ≤ 0.0012 despite ROC-AUC up to 0.7425). Only unsupervised Isolation Forest maintains moderate reverse DoS F1 (0.6172, MCC = 0.3813) because UNSW DoS floods lie in elevated anomaly quantiles relative to CIC background traffic (Figure 5a)."
    )
    t11_rows = []
    for s in ["dos_unsw_to_cic", "dos_cic_to_unsw", "dos_unsw_to_ton", "dos_cic_to_ton"]:
        ref = dos["all_positive_reference"][s]
        for m in ["random_forest", "xgboost", "lightgbm", "catboost", "isolation_forest", "mlp"]:
            d = dos["results"][s]["5_core"][m]
            t11_rows.append([
                s, MODEL_LABELS[m], f"{ref['f1']:.4f}",
                f"{d['f1']['mean']:.4f}", f"{d['mcc']['mean']:.4f}",
                f"{d['balanced_accuracy']['mean']:.4f}", f"{d['roc_auc']['mean']:.4f}", f"{d['fpr']['mean']:.4f}",
            ])
    add_table(
        doc,
        "Table 11. Generalization to DoS / DDoS cross-dataset transfer (5-core SI features, 5 seeds).",
        ["Strategy", "Model", "All-Pos F1", "F1", "MCC", "BA", "ROC-AUC", "FPR"],
        t11_rows,
        col_widths=[1.05, 1.25, 0.75, 0.72, 0.76, 0.72, 0.78, 0.8],
        font_pt=7.3,
    )
    add_figure(doc, FIGS / "fig5_dos_and_cleaning_audit.png",
               "Figure 5. (a) Cross-dataset DoS/DDoS MCC confirming bidirectional asymmetry across CIC, UNSW, and NF-ToN-IoT-v2; (b) dataset cleaning and deduplication impact on UNSW→CIC showing persistent GBDT failure across raw, cleaned, and unique-only CIC cohorts.",
               width_in=6.65)

    add_heading(doc, "8.1 Permutation ROC-AUC and Tree-Gain Feature Attributions", level=2)
    add_body(
        doc,
        "Table 12 summarizes the top three permutation ROC-AUC importances alongside normalized split-gain importances across representative splits. Under within-corpus multi-day evaluation (time_wise 11_si), XGBoost relies heavily on flow_syn_ratio (ΔROC = +0.1122) and flow_interval_mean (+0.0186), whereas under host_wise 5_core evaluation, tree splits shift cleanly onto flow_size_mean (+0.2665) and flow_bytes (+0.1852). Conversely, under cross-corpus unsw_to_cic, UNSW-fitted trees assign large gain weights to UNSW-specific byte/duration patterns that produce negative permutation ΔROC (-0.0940 to -0.2479) on unseen CIC traffic, directly explaining why feature-gain rankings computed in-domain do not guarantee cross-corpus invariance."
    )
    t12_rows = []
    for s, sc, m in [
        ("time_wise", "11_si", "xgboost"),
        ("time_wise", "5_core", "mlp"),
        ("host_wise", "5_core", "xgboost"),
        ("unsw_to_cic", "5_core", "mlp"),
        ("cic_to_unsw", "5_core", "lightgbm"),
    ]:
        for rk, r in enumerate(imp[s][sc][m][:3], start=1):
            tg = f"{r['tree_gain_norm']:.4f}" if r["tree_gain_norm"] is not None else "—"
            t12_rows.append([s, sc, MODEL_LABELS[m], str(rk), r["feature"], f"{r['perm_roc_mean']:+.5f} ± {r['perm_roc_std']:.5f}", tg])
    add_table(
        doc,
        "Table 12. Top-3 permutation ROC-AUC importances (5-repeat test permutation) and normalized split-gain weights.",
        ["Strategy", "Schema", "Model", "Rank", "Feature", "Perm ΔROC-AUC", "Tree Gain"],
        t12_rows,
        col_widths=[0.95, 0.65, 1.15, 0.45, 1.38, 1.45, 0.8],
        font_pt=7.3,
    )

    # 9. Threats to Validity, Limitations & Reproducibility
    add_heading(doc, "9. Threats to Validity, Limitations, and Reproducibility", level=1)
    add_body(
        doc,
        "Construct Validity: Public datasets use distinct flow exporters (CICFlowMeter vs. Argus/Bro vs. nProbe/NetFlow); although our SI pipeline eliminates unit scaling errors, exporter flow-timeout policies (e.g., 120 s vs. 60 s idle splitting) cannot be retrofitted cleanly without raw PCAP packet traces. Internal Validity: Fixing UNSW train/val budgets at 10,000/2,000 flows matches realistic constrained-label cross-domain protocols, though supplementary checks indicate boundary sensitivity when UNSW sample volume scales to full corpus size (41.9k rows). External Validity: Evaluating two attack families (PortScan/Reconnaissance and DoS/DDoS) across three diverse testbeds supports broad generalizability, yet multi-week concept drift in production ISP backbones and encrypted payload/QUIC telemetry remain left for future extensions."
    )
    add_body(
        doc,
        "Availability & Reproducibility: All source code (src/, experiments/), exact materialized Parquet train/val/test splits (splits/), compressed prediction outputs (results/), table/figure generators (scripts/make_tables.py), pinned dependencies (requirements.txt), container definition (Dockerfile), Zenodo release metadata (.zenodo.json), and the live Scapy/Streamlit practitioner auditing interface (tool/) are released on the paper-benchmark-release branch of github.com/heyiamrachappa/Phantom-Trace."
    )

    # 10. Conclusion
    add_heading(doc, "10. Conclusion", level=1)
    add_body(
        doc,
        "PhantomTrace demonstrates that machine learning intrusion detectors cannot be validated credibly through shuffled within-day splits, uncalibrated F1 scores, or unverified cross-corpus schemas. Across multi-day chronological isolation (15.93 h overnight gap) and zero-IP-overlap host-disjoint cohorts, gradient-boosted ensembles (CatBoost, XGBoost, LightGBM) retain high discrimination and low operational false-alarm volume (≤ 405 alerts/10k at 1% prevalence), whereas SVM and MLP collapse under host shift (> 7,400 alerts/10k). Across corpora, unadapted detectors suffer severe margin inversion and logit saturation (40.87% of MLP outputs < 10^-6) driven by standardized feature shifts in missing TCP flag indicators and packet-count scaling—failures that persist even on Engelen-cleaned captures and extend identically to DoS/DDoS transfer. Strictly unlabeled CORAL feature alignment recovers substantial reverse-transfer utility (SVM MCC +0.5401), underscoring that unit-verified pipelines, realistic prevalence reporting, and explicit shift-mitigation baselines are essential standards for next-generation cybersecurity ML evaluation."
    )

    # End-Matter Declarations (Journal Submission Ready)
    add_heading(doc, "Declarations", level=1)
    add_body(
        doc,
        "Rachappa R Janakatti: Conceptualization, Methodology, Software, Data curation, Formal analysis, Visualization, Writing – original draft, Writing – review & editing.",
        bold_prefix="CRediT Authorship Contribution Statement: ",
    )
    add_body(
        doc,
        "The author declares that there are no known competing financial interests or personal relationships that could have appeared to influence the work reported in this paper.",
        bold_prefix="Declaration of Competing Interest: ",
    )
    add_body(
        doc,
        "This research did not receive any specific grant from funding agencies in the public, commercial, or not-for-profit sectors.",
        bold_prefix="Funding: ",
    )
    add_body(
        doc,
        "Complete source code (src/, experiments/), materialized Parquet splits (splits/), derived canonical feature tables (data/mapped/), compressed predictions (results/), table/figure generators (scripts/make_tables.py), pinned container metadata (requirements.txt, Dockerfile, .zenodo.json), and the live Streamlit/Scapy auditing UI (tool/) are published on branch paper-benchmark-release at https://github.com/heyiamrachappa/Phantom-Trace. Raw third-party datasets remain hosted by their original providers [1, 2, 3, 8]. (For double-blind review venues, author identity, BMS College of Engineering affiliation, email, and identifying repository links are redacted prior to portal upload.)",
        bold_prefix="Data and Code Availability: ",
    )
    add_body(
        doc,
        "During the preparation of this manuscript, the author utilized AI-assisted software engineering and editorial tools to audit experimental scripts, enforce cross-table consistency, and polish academic formatting. All experiments were executed deterministically on public datasets, and the author reviewed and takes full responsibility for all reported results and text.",
        bold_prefix="Declaration of Generative AI and AI-Assisted Technologies: ",
    )

    # References
    add_heading(doc, "References", level=1)
    refs = [
        "[1] I. Sharafaldin, A. H. Lashkari, and A. A. Ghorbani, \"Toward generating a new intrusion detection dataset and intrusion traffic characterization,\" in Proc. Int. Conf. Information Systems Security and Privacy (ICISSP), 2018, pp. 108–116.",
        "[2] N. Moustafa and J. Slay, \"UNSW-NB15: A comprehensive data set for network intrusion detection systems (UNSW-NB15 network data set),\" in Proc. Military Communications and Information Systems Conf. (MilCIS), 2015, pp. 1–6.",
        "[3] M. Sarhan, S. Layeghy, and M. Portmann, \"Towards a standard feature set for network intrusion detection system datasets,\" Mobile Networks and Applications, vol. 27, pp. 357–370, 2022.",
        "[4] D. Arp, E. Quiring, F. Pendlebury, A. Warnecke, F. Pierazzi, C. Wressnegger, L. Cavallaro, and K. Rieck, \"Dos and don'ts of machine learning in computer security,\" in Proc. USENIX Security Symposium, 2022, pp. 3971–3988.",
        "[5] F. Pendlebury, F. Pierazzi, R. Jordaney, J. Kinder, and L. Cavallaro, \"TESSERACT: Eliminating experimental bias in malware classification across space and time,\" in Proc. USENIX Security Symposium, 2019, pp. 729–746.",
        "[6] G. Apruzzese, P. Laskov, E. Montes de Oca, W. Mallouli, L. Brdalo Rapa, A. V. Grammatopoulos, and F. Di Franco, \"The role of machine learning in cybersecurity,\" Digital Threats: Research and Practice, vol. 4, no. 1, pp. 1–38, 2023.",
        "[7] C. Catillo, A. Pecchia, and U. Villano, \"Transferability of machine learning models for network intrusion detection across heterogeneous datasets,\" Computer Networks, vol. 214, 109128, 2022.",
        "[8] G. Engelen, V. Rimmer, and W. Joosen, \"Troubleshooting an intrusion detection dataset: the CICIDS2017 case study,\" in Proc. IEEE Security and Privacy Workshops (SPW), 2021, pp. 7–12.",
        "[9] L. Liu, G. Engelen, T. Lynar, D. Essam, and W. Joosen, \"Error prevalence in NIDS datasets: A case study on CIC-IDS-2017 and CSE-CIC-IDS-2018,\" in Proc. IEEE Conf. Communications and Network Security (CNS), 2022, pp. 254–262.",
        "[10] S. Axelsson, \"The base-rate fallacy and the difficulty of intrusion detection,\" ACM Trans. Information and System Security (TISSEC), vol. 3, no. 3, pp. 186–205, 2000.",
        "[11] R. Sommer and V. Paxson, \"Outside the closed world: On using machine learning for network intrusion detection,\" in Proc. IEEE Symp. Security and Privacy (SP), 2010, pp. 305–316.",
        "[12] J. Demšar, \"Statistical comparisons of classifiers over multiple data sets,\" Journal of Machine Learning Research, vol. 7, pp. 1–30, 2006.",
        "[13] B. Efron and R. J. Tibshirani, An Introduction to the Bootstrap. Chapman & Hall/CRC, 1994.",
        "[14] Q. McNemar, \"Note on the sampling error of the difference between correlated proportions or percentages,\" Psychometrika, vol. 12, no. 2, pp. 153–157, 1947.",
        "[15] J. Platt, \"Probabilistic outputs for support vector machines and comparisons to regularized likelihood methods,\" Advances in Large Margin Classifiers, pp. 61–74, 1999.",
        "[16] B. Zadrozny and C. Elkan, \"Transforming classifier scores into accurate multiclass probability estimates,\" in Proc. ACM SIGKDD Int. Conf. Knowledge Discovery and Data Mining, 2002, pp. 694–699.",
        "[17] M. Saerens, P. Latinne, and C. Decaestecker, \"Adjusting the outputs of a classifier to new a priori probabilities: A simple procedure,\" Neural Computation, vol. 14, no. 1, pp. 21–41, 2002.",
        "[18] B. Sun and K. Saenko, \"Return of frustratingly easy domain adaptation,\" in Proc. AAAI Conf. Artificial Intelligence, vol. 30, no. 1, 2016, pp. 2058–2065.",
        "[19] G. Ke, Q. Meng, T. Finley, T. Wang, W. Chen, W. Ma, Q. Ye, and T.-Y. Liu, \"LightGBM: A highly efficient gradient boosting decision tree,\" Advances in Neural Information Processing Systems (NeurIPS), vol. 30, 2017.",
        "[20] L. Prokhorenkova, G. Gusev, A. Vorobev, A. V. Dorogush, and A. Gulin, \"CatBoost: unbiased boosting with categorical features,\" Advances in Neural Information Processing Systems (NeurIPS), vol. 31, 2018.",
        "[21] T. Chen and C. Guestrin, \"XGBoost: A scalable tree boosting system,\" in Proc. ACM SIGKDD Int. Conf. Knowledge Discovery and Data Mining, 2016, pp. 785–794.",
        "[22] F. T. Liu, K. M. Ting, and Z.-H. Zhou, \"Isolation forest,\" in Proc. IEEE Int. Conf. Data Mining (ICDM), 2008, pp. 413–422.",
    ]
    for rf in refs:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        p.paragraph_format.left_indent = Inches(0.25)
        p.paragraph_format.first_line_indent = Inches(-0.25)
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(2.5)
        r = p.add_run(rf)
        r.font.name = "Georgia"
        r.font.size = Pt(8.6)
        r.font.color.rgb = DARK

    OUT_DOCX.parent.mkdir(parents=True, exist_ok=True)
    doc.save(OUT_DOCX)
    print(f"Saved Q1 DOCX manuscript -> {OUT_DOCX} ({OUT_DOCX.stat().st_size / 1024:.1f} KB)")


if __name__ == "__main__":
    build_paper()
