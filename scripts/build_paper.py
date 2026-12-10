#!/usr/bin/env python3
"""Build one single self-contained camera-ready PhantomTrace manuscript (DOCX) directly from verified JSON artifacts."""

from __future__ import annotations

import json
import re
from pathlib import Path
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
FIGS = RESULTS / "figures"
OUT_MAIN = Path("/home/spidey/Downloads/PhantomTrace_Final_Paper.docx")
FONT_NAME = "DejaVu Serif"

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


def keep_inline_ranges(txt: str) -> str:
    """Prevent awkward mid-bracket CI, citation list, or page-range line breaks."""
    def _nb_ci(m: re.Match) -> str:
        lo = m.group(1).replace("-", "-\u2060")
        hi = m.group(2).replace("-", "-\u2060")
        return f"[{lo},\u00A0{hi}]"

    txt = re.sub(r"\[([+-]?\d+\.\d+),\s+([+-]?\d+\.\d+)\]", _nb_ci, txt)
    txt = re.sub(r"\[(\d+(?:,\s*\d+)+)\]", lambda m: m.group(0).replace(", ", ",\u00A0"), txt)
    txt = re.sub(r"1\[state[^\]]+\]", lambda m: m.group(0).replace(", ", ",\u00A0").replace(" ", "\u00A0"), txt)
    return re.sub(r"(pp\.\s*\d+)–(\d+)", lambda m: f"{m.group(1)}\u2060–\u2060{m.group(2)}", txt)


def load_json(rel: str) -> dict:
    with open(RESULTS / rel) as f:
        return json.load(f)


def set_cell_shading(cell, fill_hex: str) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    tcPr.append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>'))


def set_cell_margins(cell, top=50, bottom=50, left=60, right=60) -> None:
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


def setup_doc() -> Document:
    doc = Document()
    sec = doc.sections[0]
    sec.page_width = Inches(8.27)
    sec.page_height = Inches(11.69)
    sec.top_margin = Inches(0.75)
    sec.bottom_margin = Inches(0.75)
    sec.left_margin = Inches(0.72)
    sec.right_margin = Inches(0.72)

    hdr = sec.header.paragraphs[0]
    hdr.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    rh = hdr.add_run("PhantomTrace: Cross-Dataset, Temporal, and Host-Disjoint Intrusion Auditing")
    rh.font.name = FONT_NAME
    rh.font.size = Pt(8.2)
    rh.font.italic = True
    rh.font.color.rgb = MUTED

    ftr = sec.footer.paragraphs[0]
    ftr.alignment = WD_ALIGN_PARAGRAPH.CENTER

    def _add_ftr_text(txt: str) -> None:
        rx = ftr.add_run(txt)
        rx.font.name = FONT_NAME
        rx.font.size = Pt(8.2)
        rx.font.color.rgb = MUTED

    def _add_ftr_field(instr: str) -> None:
        for tag in [
            f'<w:fldChar {nsdecls("w")} w:fldCharType="begin"/>',
            f'<w:instrText {nsdecls("w")} xml:space="preserve"> {instr} </w:instrText>',
            f'<w:fldChar {nsdecls("w")} w:fldCharType="separate"/>',
            None,
            f'<w:fldChar {nsdecls("w")} w:fldCharType="end"/>',
        ]:
            rx = ftr.add_run("1" if tag is None else "")
            rx.font.name = FONT_NAME
            rx.font.size = Pt(8.2)
            rx.font.color.rgb = MUTED
            if tag is not None:
                rx._r.append(parse_xml(tag))

    _add_ftr_text("PhantomTrace Manuscript   |   Page ")
    _add_ftr_field("PAGE")
    _add_ftr_text(" of ")
    _add_ftr_field("NUMPAGES")
    return doc


def add_heading(doc: Document, text: str, level: int = 1) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.keep_with_next = True
    if level == 1:
        p.paragraph_format.space_before = Pt(11)
        p.paragraph_format.space_after = Pt(4)
        r = p.add_run(text)
        r.font.name = FONT_NAME
        r.font.size = Pt(12.2)
        r.font.bold = True
        r.font.color.rgb = NAVY
        pBdr = parse_xml(f'<w:pBdr {nsdecls("w")}><w:bottom w:val="single" w:sz="6" w:space="3" w:color="CBD5E1"/></w:pBdr>')
        p._p.get_or_add_pPr().append(pBdr)
    else:
        p.paragraph_format.space_before = Pt(8)
        p.paragraph_format.space_after = Pt(3)
        r = p.add_run(text)
        r.font.name = FONT_NAME
        r.font.size = Pt(10.3)
        r.font.bold = True
        r.font.color.rgb = SLATE


def add_body(doc: Document, text: str, bold_prefix: str | None = None, space_after: float = 4.6) -> None:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = 1.12
    if bold_prefix:
        rb = p.add_run(bold_prefix)
        rb.font.name = FONT_NAME
        rb.font.size = Pt(9.2)
        rb.font.bold = True
        rb.font.color.rgb = DARK
    r = p.add_run(keep_inline_ranges(text))
    r.font.name = FONT_NAME
    r.font.size = Pt(9.2)
    r.font.color.rgb = DARK


def add_bullet(doc: Document, lead: str, text: str) -> None:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p.paragraph_format.left_indent = Inches(0.24)
    p.paragraph_format.first_line_indent = Inches(-0.14)
    p.paragraph_format.space_before = Pt(1)
    p.paragraph_format.space_after = Pt(2.6)
    p.paragraph_format.line_spacing = 1.10
    rm = p.add_run("•  ")
    rm.font.name = FONT_NAME
    rm.font.size = Pt(9.0)
    rm.font.bold = True
    rm.font.color.rgb = NAVY
    rb = p.add_run(lead)
    rb.font.name = FONT_NAME
    rb.font.size = Pt(9.0)
    rb.font.bold = True
    rb.font.color.rgb = DARK
    r = p.add_run(keep_inline_ranges(text))
    r.font.name = FONT_NAME
    r.font.size = Pt(9.0)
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
    p0.paragraph_format.space_before = Pt(2)
    p0.paragraph_format.space_after = Pt(2)
    r0 = p0.add_run(eq_text)
    r0.font.name = FONT_NAME
    r0.font.size = Pt(8.8)
    r0.font.italic = False
    p1 = c1.paragraphs[0]
    p1.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    p1.paragraph_format.space_before = Pt(2)
    p1.paragraph_format.space_after = Pt(2)
    r1 = p1.add_run(f"({eq_num})")
    r1.font.name = FONT_NAME
    r1.font.size = Pt(8.8)
    r1.font.color.rgb = SLATE


def add_table(doc: Document, caption: str, headers: list[str], rows: list[list[str]], col_widths: list[float], font_pt: float = 7.3, footnote: str | None = None, alignments: list | None = None, row_pad: int = 36, keep_together: bool = False) -> None:
    eff_pt = max(6.2, font_pt - 0.35)
    cap_p = doc.add_paragraph()
    cap_p.paragraph_format.keep_with_next = True
    cap_p.paragraph_format.space_before = Pt(7)
    cap_p.paragraph_format.space_after = Pt(2.5)
    rc = cap_p.add_run(caption)
    rc.font.name = FONT_NAME
    rc.font.size = Pt(8.6)
    rc.font.bold = True
    rc.font.color.rgb = NAVY

    tbl = doc.add_table(rows=len(rows) + 1, cols=len(headers))
    tbl.autofit = False
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(tbl)
    for j, w in enumerate(col_widths):
        tbl.columns[j].width = Inches(w)

    hdr_pad = max(32, row_pad + 12)
    hdr_row = tbl.rows[0]
    repeat_header_row(hdr_row)
    prevent_row_split(hdr_row)
    for j, h in enumerate(headers):
        cell = hdr_row.cells[j]
        cell.width = Inches(col_widths[j])
        set_cell_shading(cell, "1E3A5F")
        set_cell_margins(cell, top=hdr_pad, bottom=hdr_pad, left=45, right=45)
        cell.vertical_alignment = WD_ALIGN_VERTICAL.TOP
        p = cell.paragraphs[0]
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        p.alignment = alignments[j] if alignments is not None else (WD_ALIGN_PARAGRAPH.LEFT if j <= 1 else WD_ALIGN_PARAGRAPH.RIGHT)
        r = p.add_run(h)
        r.font.name = FONT_NAME
        r.font.size = Pt(eff_pt)
        r.font.bold = True
        r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)

    for i, row_vals in enumerate(rows):
        row = tbl.rows[i + 1]
        prevent_row_split(row)
        is_ref = any("All-Positive" in str(v) for v in row_vals)
        bg = "E2E8F0" if is_ref else ("F8FAFC" if i % 2 == 1 else "FFFFFF")
        for j, val in enumerate(row_vals):
            val_str = str(val).strip()
            if not val_str:
                raise ValueError(f"Empty table cell detected in '{caption}' at row {i}, col {j}")
            cell = row.cells[j]
            cell.width = Inches(col_widths[j])
            set_cell_shading(cell, bg)
            set_cell_margins(cell, top=row_pad, bottom=row_pad, left=45, right=45)
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            if keep_together and i < len(rows) - 1:
                p.paragraph_format.keep_with_next = True
            p.alignment = alignments[j] if alignments is not None else (WD_ALIGN_PARAGRAPH.LEFT if j <= 1 else WD_ALIGN_PARAGRAPH.RIGHT)
            r = p.add_run(val_str)
            r.font.name = FONT_NAME
            r.font.size = Pt(eff_pt)
            if is_ref:
                r.font.bold = True
            r.font.color.rgb = DARK

    if footnote:
        fp = doc.add_paragraph()
        fp.paragraph_format.space_before = Pt(2)
        fp.paragraph_format.space_after = Pt(5)
        rf = fp.add_run(footnote)
        rf.font.name = FONT_NAME
        rf.font.size = Pt(7.6)
        rf.font.italic = True
        rf.font.color.rgb = SLATE


def add_figure(doc: Document, img_path: Path, caption: str, width_in: float = 6.65) -> None:
    p_img = doc.add_paragraph()
    p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_img.paragraph_format.keep_with_next = True
    p_img.paragraph_format.space_before = Pt(6)
    p_img.paragraph_format.space_after = Pt(3)
    p_img.add_run().add_picture(str(img_path), width=Inches(width_in))

    p_cap = doc.add_paragraph()
    p_cap.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p_cap.paragraph_format.space_before = Pt(0)
    p_cap.paragraph_format.space_after = Pt(5)
    r = p_cap.add_run(caption)
    r.font.name = FONT_NAME
    r.font.size = Pt(8.2)
    r.font.italic = True
    r.font.color.rgb = SLATE


def build_final_manuscript() -> None:
    splits = load_json("q1_splits_report.json")
    prim = load_json("metrics/primary_benchmark.json")
    oper = load_json("metrics/operational_prevalence.json")
    ua = load_json("ablation/unit_cleaning_dedup.json")
    cal = load_json("calibration/q1_calibration_adaptation.json")
    dos = load_json("metrics/dos_cross_dataset.json")
    stats = load_json("metrics/q1_statistics_and_shift.json")
    imp = load_json("shap/q1_importance.json")

    doc = setup_doc()

    # Title Block
    tp = doc.add_paragraph()
    tp.paragraph_format.space_before = Pt(2)
    tp.paragraph_format.space_after = Pt(6)
    rt = tp.add_run(
        "PhantomTrace: A Reproducible Cross-Dataset, Temporal, and Host-Disjoint "
        "Evaluation Framework for Machine Learning-Based Network Intrusion Detection"
    )
    rt.font.name = FONT_NAME
    rt.font.size = Pt(14.6)
    rt.font.bold = True
    rt.font.color.rgb = NAVY

    ap = doc.add_paragraph()
    ap.paragraph_format.space_after = Pt(2)
    ra = ap.add_run("Rachappa R Janakatti")
    ra.font.name = FONT_NAME
    ra.font.size = Pt(10.4)
    ra.font.bold = True
    ra.font.color.rgb = DARK

    af = doc.add_paragraph()
    af.paragraph_format.space_after = Pt(7)
    raf = af.add_run(
        "Department of Computer Science and Engineering, BMS College of Engineering, "
        "Bengaluru, Karnataka, India   •   Corresponding email: rr.rachappajanakatti@gmail.com"
    )
    raf.font.name = FONT_NAME
    raf.font.size = Pt(8.6)
    raf.font.color.rgb = SLATE

    # Highlights
    add_heading(doc, "Highlights", level=2)
    add_bullet(doc, "Leakage-Free Multi-Corpus Protocol: ",
               "Establishes an SI-normalized benchmark across Cleaned CIC-IDS-2017, UNSW-NB15, and NF-ToN-IoT-v2 with next-day chronological splits (15.93 h gap) and zero-IP-overlap host-disjoint cohorts.")
    add_bullet(doc, "Operational False-Alarm & Duplicate Inference Audit: ",
               "On 110 disjoint test hosts (98.2% duplicate flows), cluster bootstrapping exposes broad uncertainty (XGBoost MCC = 0.7626, IP-cluster CI [-0.0058, +0.7725]), while SVM and MLP issue 7,421–8,572 alerts per 10k flows at 1%–10% prevalence.")
    add_bullet(doc, "Schema-Specific Probability Saturation Account: ",
               "Demonstrates that packet-count and byte-size shifts (W1 = 0.8252 and 0.7082) drive 34.21% of CIC→UNSW 5-core MLP probabilities below 10⁻⁶, whereas unstandardized zero-variance inputs saturate 46.04% of forward 11-feature UNSW→CIC MLP outputs.")
    add_bullet(doc, "Asymmetric CORAL Recovery & DoS Generalization: ",
               "Strictly label-free CORAL covariance alignment recovers reverse CIC→UNSW SVM transfer from MCC = 0.0000 to +0.5401 (but fails in forward UNSW→CIC, reducing LightGBM/CatBoost ROC-AUC to 0.2693/0.1047), while DoS/DDoS auditing confirms cross-corpus asymmetry.")

    # Abstract
    add_heading(doc, "Abstract", level=1)
    p5_tw_cb = prim["results"]["time_wise"]["5_core"]["catboost"]
    p5_hw_xg = prim["results"]["host_wise"]["5_core"]["xgboost"]
    p5_hw_svm = prim["results"]["host_wise"]["5_core"]["svm"]
    coral_cu_svm = cal["unsupervised_adaptation"]["cic_to_unsw"]["5_core"]["svm"]["coral"]
    cln_s = ua["raw_vs_cleaned_cic"]["cleaned_stats"]
    raw_s = ua["raw_vs_cleaned_cic"]["raw_stats"]

    add_body(
        doc,
        f"Machine learning intrusion detectors routinely exceed 0.99 F1 on single-corpus benchmarks, yet degrade sharply under unseen traffic distributions. "
        f"We present PhantomTrace, a reproducible auditing framework evaluating seven unified models (Random Forest, XGBoost, LightGBM, CatBoost, single-fit RBF SVM with validation Platt scaling, Isolation Forest, and MLP) over Cleaned CIC-IDS-2017, UNSW-NB15, and NF-ToN-IoT-v2 across five random seeds. "
        f"Enforcing SI unit normalization, five-feature shared support (5_core) vs. eleven-feature schemas (11_si), next-day chronological holdouts (15.93 h gap, N = {splits['time_wise']['test']['total']:,}), zero-IP-overlap host-disjoint splits (110 test IPs), and 1%–10% operational prevalences, we observe sharp failure regimes. "
        f"Within CIC-IDS-2017 next-day evaluation, CatBoost achieves F1 = {p5_tw_cb['f1']['mean']:.4f} (MCC = {p5_tw_cb['mcc']['mean']:.4f}) and sustains F1 = {oper['results']['time_wise']['prev_1pct']['models']['catboost']['f1']['mean']:.4f} (136.3 alerts/10k flows) at 1% prevalence. "
        f"Under host-disjoint NF-ToN-IoT-v2 testing, XGBoost achieves MCC = {p5_hw_xg['mcc']['mean']:.4f} (FPR = {p5_hw_xg['fpr']['mean']:.4f}), though IP-cluster bootstrapping across 110 hosts reveals high variance ([-0.0058, +0.7725]), while SVM collapses into false alarms (FPR = {p5_hw_svm['fpr']['mean']:.4f}). "
        f"Across corpora, all tree ensembles collapse on UNSW→CIC (F1 = 0.0000) even after dataset cleaning ({raw_s['dup_pct_11']:.2f}% → {cln_s['dup_pct_11']:.2f}% duplicates). "
        f"Under CIC→UNSW (5_core), packet scaling shifts saturate 34.21% of MLP outputs below 10⁻⁶, whereas label-free CORAL recovers reverse SVM transfer (MCC = +{coral_cu_svm['mcc']['mean']:.4f}) while leaving forward UNSW→CIC unrecovered."
    )
    add_body(doc, "Network Intrusion Detection; Cross-Dataset Generalization; Temporal Evaluation; Host-Disjoint Splitting; Dataset Shift; Unsupervised Domain Adaptation.", bold_prefix="Keywords: ")

    # 1. Introduction
    add_heading(doc, "1. Introduction", level=1)
    add_body(
        doc,
        "Supervised and anomaly-based machine learning detectors regularly report F1 scores above 0.99 on public network intrusion datasets [1, 2, 3]. "
        "Yet security operations centers (SOCs) observe severe reliability drops when laboratory-trained models are applied to unseen subnets, subsequent capture days, or distinct flow exporters [4, 5, 6, 7]. "
        "Standard single-split validation conflates five distinct hazards: (i) incompatible exporter units, (ii) non-common support from zero-imputation of absent protocol fields, (iii) duplicate flow amplification intertwined with extreme class-prevalence distortion, (iv) same-host and same-day temporal leakage, and (v) threshold miscalibration under covariate and prior shift."
    )
    add_body(
        doc,
        "Standard F1 reporting without chance-corrected metrics compounds this problem: at test prevalence π = 0.941, an all-positive classifier trivially achieves F1_trivial = 2π / (1 + π) = 0.9695 despite zero discrimination (MCC = 0.0000). Conversely, deploying high-ROC-AUC models calibrated at 33%–50% laboratory attack prevalence onto live links with 1%–5% attack volume produces unacceptable false-alarm floods (Axelsson [10]). "
        "We introduce PhantomTrace, an executable auditing framework across seven unified detectors—Random Forest (RF), XGBoost [21], LightGBM [19], CatBoost [20], single-fit RBF SVM with validation Platt scaling, Isolation Forest [22], and MLP—evaluated over Engelen et al.'s Cleaned CIC-IDS-2017 [8], UNSW-NB15 [2], and NF-ToN-IoT-v2 [3]."
    )

    add_heading(doc, "1.1 Summary of Principal Research Contributions", level=2)
    add_bullet(doc, "(1) Leakage-Free Multi-Corpus Benchmarking: ",
               "Replaces synthetic or within-session splits with a next-day chronological holdout on Cleaned CIC-IDS-2017 (Thursday → Friday, 15.93 h overnight gap, N_test = 447,610) and a zero-IP-overlap host-wise cohort over NF-ToN-IoT-v2 (263 train, 66 validation, 110 test source IPs).")
    add_bullet(doc, "(2) Operational Low-Prevalence & Cluster-Aware Inference Audit: ",
               "Evaluates 1%, 5%, and 10% realistic attack prevalences (reporting FPR, Alerts/10k, and precision at 1,000, P@1000, across all 7 models) alongside 5-seed pooled bootstrap CIs, 110-IP cluster bootstrap CIs, unique-flow deduplicated McNemar tests, and 110-IP paired Wilcoxon tests.")
    add_bullet(doc, "(3) Causal Disentanglement of Units, Cleaning, Duplicates, and Prevalence: ",
               "Separates SI unit mismatch, dataset cleaning (Raw CIC 63.43% vs. Cleaned CIC 39.38% duplicates), and a 2×2 prevalence-control decomposition showing that prevalence dilution accounts for 97.7%–100% of SVM F1 decay depending on decomposition ordering, while duplicates inflate SVM ROC-AUC by +0.0866.")
    add_bullet(doc, "(4) Schema-Resolved Saturation Diagnosis & Asymmetric CORAL Findings: ",
               "Separates 5_core reverse probability saturation (34.21% < 10⁻⁶ from packet-count/size shifts) from 11_si forward saturation (46.04% < 10⁻⁶ from constant-source variance scaling) and demonstrates asymmetric unlabeled CORAL recovery (+0.5401 SVM MCC on CIC→UNSW vs. failure on UNSW→CIC).")
    add_bullet(doc, "(5) Cross-Attack Extension, Attribution & Reproducible Release: ",
               "Extends cross-corpus evaluation to DoS/DDoS flows across all three datasets, quantifies permutation and split-gain feature attributions, and provides full split definitions, scripts, containers, and a live Streamlit/Scapy auditing tool (src/, experiments/, splits/, results/, tool/).")

    # 2. Related Work
    add_heading(doc, "2. Related Work", level=1)
    add_body(
        doc,
        "Public NIDS datasets—CIC-IDS-2017 [1], UNSW-NB15 [2], and NetFlow-standardized NF-ToN-IoT-v2 [3]—underpin most supervised and anomaly-based detectors. Subsequent dataset-centric audits uncovered fundamental measurement and design flaws: Engelen et al. [8] identified flow-termination and labeling bugs in CIC-IDS-2017, Liu et al. [9] quantified systemic label and parsing errors across CIC benchmarks, and Flood et al. [28] cataloged recurring design smells across benchmark NIDS corpora. Methodologically, Arp et al. [4] and Pendlebury et al. [5] formalized spatial/temporal evaluation bias, while Sommer and Paxson [11], Apruzzese et al. [6], Catillo et al. [7], Layeghy and Portmann [24], and Cantone et al. [29] demonstrated empirically that near-ceiling in-domain accuracy consistently overstates cross-dataset generalization."
    )
    add_body(
        doc,
        "Recent defenses pursue three complementary strategies: schema harmonization, representation alignment, and drift adaptation. Sarhan et al. [23, 26] proposed standard NetFlow feature sets and zero-shot generalization protocols, Pai et al. [30] introduced interpretable flow abstraction for cross-technique anomaly detection, and Zeng et al. [31] addressed imbalance and feature redundancy under redundant packet statistics. To mitigate covariate shift across domains without exhaustive target labels, Bertoli et al. [27] investigated stacked-unsupervised federated generalization, Layeghy et al. [25] proposed domain-invariant adversarial alignment (DI-NIDS), and recent works adapt ReCDA representation enhancement [32], concept-drift adaptation loops (CDDA-MD) [33], calibrated Transformer ranking [34], FT-Transformer CORAL extensions [35], and multi-structure domain alignment [36]. Complementing these architectural proposals, PhantomTrace provides a controlled empirical diagnostic isolating SI unit mismatch, duplicate-prevalence entanglement [10], schema-specific saturation, and cluster-aware statistical validation [12, 13, 14] alongside standard calibration and CORAL baselines [15, 16, 17, 18]."
    )

    # 3. Canonical Pipeline, Datasets & Splits
    add_heading(doc, "3. Canonical Pipeline, Datasets, and Split Design", level=1)
    add_heading(doc, "3.1 Public Corpora", level=2)
    add_body(
        doc,
        "We evaluate three public datasets with zero synthetic test leakage: (1) Engelen et al. Cleaned CIC-IDS-2017 [8] (Thursday Infiltration-Portscan 71,767 + 288,172 BENIGN; Friday Portscan 159,066 + DDoS 95,144 + 288,544 BENIGN; Wednesday DoS 192,163 + 319,120 BENIGN), contrasted against Original Raw CIC-IDS-2017 Friday PortScan (286,467 flows) [1]; (2) UNSW-NB15 [2] (13,987 Reconnaissance, 16,353 DoS, 93,000 Normal flows); and (3) NF-ToN-IoT-v2 [3] (3,388,100 NetFlow records preserving IPV4_SRC_ADDR across scanning = 756,869, ddos/dos = 547,546, and Benign = 1,218,993)."
    )

    add_heading(doc, "3.2 Evaluation Cohorts and Isolation Guarantees", level=2)
    add_body(
        doc,
        "Ten evaluation cohorts span all experimental axes (Table 1): four primary PortScan/Reconnaissance cohorts (next-day CIC time_wise, IP-disjoint NF-ToN-IoT host_wise, unsw_to_cic, and cic_to_unsw), two third-dataset Reconnaissance transfer tests onto NF-ToN-IoT-v2 (unsw_to_ton, cic_to_ton), and four DoS/DDoS generalization cohorts (dos_unsw_to_cic, dos_cic_to_unsw, dos_unsw_to_ton, dos_cic_to_ton). Importantly, time_wise trains on Thursday ≤80th percentile timestamps, validates on ≥85th percentile timestamps (a 5.61-minute buffer), and evaluates on Friday after a 15.93 h overnight gap within the same CIC subnet; thus it represents a next-day single-network chronological holdout rather than multi-month enterprise drift."
    )
    t1_rows = []
    for s in ["time_wise", "host_wise", "unsw_to_cic", "cic_to_unsw"]:
        r = splits[s]
        pi = r["test"]["prevalence"]
        all_pos = (2.0 * pi) / (1.0 + pi)
        extra = "15.93 h overnight gap (Thu→Fri)" if "temporal_gap_hours" in r else f"{r['ip_counts']['train_ips']}/{r['ip_counts']['val_ips']}/{r['ip_counts']['test_ips']} IPs (0 overlap)" if "ip_counts" in r else "Cross-corpus isolation"
        t1_rows.append([s, f"{r['train']['total']:,} ({r['train']['prevalence']:.3f})", f"{r['val']['total']:,} ({r['val']['prevalence']:.3f})", f"{r['test']['total']:,} ({pi:.3f})", f"{r['train']['dup_pct_11']:.1f}% / {r['test']['dup_pct_11']:.1f}%", f"{all_pos:.4f}", extra])
    t1_rows.append(["unsw_to_ton / cic_to_ton", "10,000 (0.333 / 0.500)", "2,000 (0.334 / 0.500)", "40,000 (0.500)", "20.9%–48.6% / 94.4%", "0.6667", "Cross-corpus → NF-ToN-IoT-v2"])
    for s in ["dos_unsw_to_cic", "dos_cic_to_unsw"]:
        r = splits[s]
        pi = r["test"]["prevalence"]
        t1_rows.append([s, f"{r['train']['total']:,} ({r['train']['prevalence']:.3f})", f"{r['val']['total']:,} ({r['val']['prevalence']:.3f})", f"{r['test']['total']:,} ({pi:.3f})", f"{r['train']['dup_pct_11']:.1f}% / {r['test']['dup_pct_11']:.1f}%", f"{(2*pi)/(1+pi):.4f}", "Cross-corpus DoS/DDoS"])
    t1_rows.append(["dos_unsw_to_ton / dos_cic_to_ton", "10,000 (0.333 / 0.500)", "2,000 (0.334 / 0.500)", "25,000 (0.400)", "29.6%–0.2% / 85.8%", "0.5714", "Cross-corpus DoS → NF-ToN-IoT-v2"])

    add_table(
        doc,
        "Table 1. Complete summary of all ten evaluation cohorts across Reconnaissance and DoS/DDoS experiments.",
        ["Evaluation Cohort", "Train N (π)", "Val N (π)", "Test N (π)", "Dup % (Tr / Te)", "All-Pos F1", "Isolation Structure"],
        t1_rows,
        col_widths=[1.24, 1.04, 0.95, 0.90, 0.90, 0.54, 1.26],
        font_pt=6.8,
        row_pad=14,
        keep_together=True,
    )

    add_heading(doc, "3.3 Exact Feature Mappings, Support Gaps, and Schema Differences", level=2)
    add_body(
        doc,
        "Table 2 reports the exact extraction implemented in src/features.py rather than assuming semantic equivalence across flow exporters. Direct inspection of the mapped Parquet tables reveals two critical nuances: (i) in UNSW-NB15, Argus categorical state never emits literal 'SYN'/'S0'/'S1' strings in the raw CSVs and FIN is unmapped, so flow_syn_ratio (0.00% non-zero), flow_fin_ratio (0.00%), and flow_ack_ratio (0.00%) are strictly constant zero; only flow_rst_ratio (1[state ∈ {RST, RSTO, RSTR, RSTRH}], 0.05% non-zero in Benign flows) varies marginally, yielding 6 actually non-constant UNSW features (the 5 physical flow totals/means/durations plus sparse RST state) rather than full TCP flag proportions. Moreover, an Argus flow-termination state indicator is semantically distinct from CICFlowMeter per-packet TCP flag counts divided by packet count. (ii) In NF-ToN-IoT-v2, four core features are directly observed while flow_interval_mean is derived deterministically as flow_duration / flow_packet_count (6.91% non-zero whenever duration > 0). Because cross-exporter flag and variance definitions are incompatible, strictly shared 5_core provides the only physically commensurate common representation."
    )
    schema_rows = [
        ["flow_duration", "Yes", "Flow Duration × 10⁻⁶ (μs→s)", "dur (s) [97.5% > 0]", "FLOW_DURATION_MILLISECONDS × 10⁻³ [6.9%]"],
        ["flow_packet_count", "Yes", "Tot Fwd + Tot Bwd Pkts", "spkts + dpkts [100%]", "IN_PKTS + OUT_PKTS [100%]"],
        ["flow_bytes", "Yes", "TotLen Fwd + Bwd Pkts", "sbytes + dbytes [100%]", "IN_BYTES + OUT_BYTES [100%]"],
        ["flow_size_mean", "Yes", "Packet Length Mean [62.2%]", "flow_bytes / pkts [100%]", "flow_bytes / pkts [100%]"],
        ["flow_interval_mean", "Yes", "Flow IAT Mean × 10⁻⁶ (μs→s)", "0.5·(sintpkt+dintpkt) × 10⁻³ [99.7%]", "Derived: flow_duration / pkts [6.9%]"],
        ["flow_size_var", "No", "Packet Length Variance [59.9%]", "0.0 (absent, constant)", "0.0 (absent, constant)"],
        ["flow_interval_var", "No", "(Flow IAT Std × 10⁻⁶)² (s²)", "0.0 (absent, constant)", "0.0 (absent, constant)"],
        ["flow_fin_ratio", "No", "FIN Flag Count / pkts [18.6%]", "0.0 (not extracted, constant)", "0.0 (aggregate TCP_FLAGS mask)"],
        ["flow_syn_ratio", "No", "SYN Flag Count / pkts [55.3%]", "1[state ∈ {SYN,S0,S1}] = 0.0% in CSV", "0.0 (aggregate TCP_FLAGS mask)"],
        ["flow_rst_ratio", "No", "RST Flag Count / pkts [40.8%]", "1[state ∈ {RST,RSTO,RSTR,RSTRH}] [0.05%]", "0.0 (aggregate TCP_FLAGS mask)"],
        ["flow_ack_ratio", "No", "ACK Flag Count / pkts [57.7%]", "0.0 (absent, constant)", "0.0 (aggregate TCP_FLAGS mask)"],
    ]
    add_table(
        doc,
        "Table 2. Canonical 11-feature SI schema mapping and exact empirical non-zero observation rates in each dataset (src/features.py).",
        ["Canonical Feature", "5-Core", "CIC-IDS-2017 (Cleaned)", "UNSW-NB15 (Recon/Normal)", "NF-ToN-IoT-v2"],
        schema_rows,
        col_widths=[1.05, 0.48, 1.54, 1.66, 2.10],
        font_pt=6.8,
        row_pad=22,
        footnote="Observed non-constant features: CIC-IDS-2017 = 11; UNSW-NB15 = 6 (5 physical flow metrics + 0.05% sparse RST state); NF-ToN-IoT-v2 = 5 (4 direct + derived duration/pkts).",
        keep_together=True,
    )

    # 4. Methodology
    add_heading(doc, "4. Unified Experimental Protocol and Statistical Methodology", level=1)
    add_body(
        doc,
        "Every experiment fixes one unified specification across five random seeds ∈ {42, 7, 13, 99, 2024} (src/models.py): "
        "Random Forest (n_estimators ∈ {100, 200}, max_depth ∈ {None, 15}, tuned on source validation F1), XGBoost [21] (200 trees, depth 6, lr = 0.1), LightGBM [19] (200 trees, depth 6, lr = 0.1), CatBoost [20] (300 trees, depth 6, lr = 0.1), single-fit RBF SVM (C = 1.0, probability = False, with validation Platt logistic calibration fitted strictly out-of-sample), Isolation Forest [22] (contamination = 0.1, validation-ROC sign orientation and validation-F1 cutoff), and early-stopped standardized MLP (hidden_layer_sizes = (100,)). Figure 1 illustrates the complete architecture."
    )
    add_equation(doc, "F1_trivial = 2π / (1 + π)\nMCC = (TP·TN − FP·FN) / √[(TP + FP)(TP + FN)(TN + FP)(TN + FN)]", "1")
    add_equation(doc, "p′ / (1 − p′) = ρ · [p / (1 − p)],     ρ = [π_t / (1 − π_t)] · [(1 − π_s) / π_s]", "2")
    add_body(
        doc,
        "Beyond Saerens et al. [17] prior-shift scaling (Eq. 2), Platt [15], and Isotonic calibration [16], we evaluate two strictly unsupervised aligners operating without target labels: marginal Quantile Alignment and second-order CORAL [18] (C_s⁻¹/² C_t¹/²). To avoid duplicate-inflated inference and seed-count limits [12], Section 5.2 computes (a) 1,000-resample 5-seed pooled bootstrap 95% CIs on time_wise, unsw_to_cic, and cic_to_unsw [13], (b) 110-IP cluster bootstrap 95% CIs and paired Wilcoxon signed-rank tests on host_wise, and (c) Holm-Bonferroni corrected McNemar tests [14] strictly on unique deduplicated flow patterns."
    )
    add_figure(doc, FIGS / "fig1_architecture.png",
               "Figure 1. PhantomTrace auditing pipeline connecting public corpora, verified SI normalization, leakage-free temporal/host-disjoint/cross-corpus splits, seven unified models, unsupervised adaptation baselines, and deduplicated cluster/bootstrap statistics.",
               width_in=4.35)

    # 5. Primary Benchmark & Inference
    add_heading(doc, "5. Primary Empirical Results, Schema Sensitivity, and Statistical Inference", level=1)
    add_heading(doc, "5.1 Primary 5-Core Benchmark and 11-Feature Schema Sensitivity", level=2)
    add_body(
        doc,
        "Table 3 presents the primary 5_core benchmark across all six Reconnaissance evaluation strategies. Within Cleaned CIC-IDS-2017 next-day transfer (time_wise), CatBoost leads with F1 = 0.9902 ± 0.0016 (MCC = 0.9849, FPR = 0.0038), followed by SVM (MCC = 0.9781), LightGBM (0.9761), and XGBoost (0.9737). On IP-disjoint host_wise NF-ToN-IoT-v2 testing, tree ensembles retain strong aggregate point estimates (XGBoost F1 = 0.9168, MCC = 0.7626, FPR = 0.0299), whereas SVM (FPR = 0.8428), Isolation Forest (0.8270), and MLP (0.7399) suffer severe false-alarm overload (8,916–9,477 alerts/10k). Across corpora without synthetic leakage, tree ensembles collapse on UNSW→CIC (F1 = 0.0000, MCC ≤ -0.2889), while SVM retains strong ranking separability (ROC-AUC = 0.9968, MCC = +0.4733, FPR = 0.5507). On cic_to_unsw and third-dataset cic_to_ton / unsw_to_ton, default-threshold GBDT and neural models fail around or below trivial chance (Figure 2). Comparing 5_core against zero-imputed 11_si (Table 4) exposes feature-imputation fragility: while 11_si improves within-CIC time_wise RF (+0.0333 MCC) and LightGBM (+0.0104 MCC), it destroys UNSW→CIC SVM forward separability (ROC-AUC dropping 0.9968 → 0.4731; MCC +0.4733 → -0.1085)."
    )
    t3_rows = []
    for s in ["time_wise", "host_wise", "unsw_to_cic", "cic_to_unsw", "unsw_to_ton", "cic_to_ton"]:
        ref = prim["all_positive_reference"][s]
        for m in MODEL_ORDER:
            d = prim["results"][s]["5_core"][m]
            t3_rows.append([s, MODEL_LABELS[m], f"{d['f1']['mean']:.4f} ± {d['f1']['std']:.4f}", f"{d['mcc']['mean']:.4f}", f"{d['balanced_accuracy']['mean']:.4f}", f"{d['roc_auc']['mean']:.4f}", f"{d['fpr']['mean']:.4f}", f"{d['alerts_per_10k']['mean']:.1f}", f"{d['precision_at_1000']['mean']:.4f}"])
        t3_rows.append([s, "All-Positive Ref", f"{ref['f1']:.4f}", "0.0000", "0.5000", "0.5000", "1.0000", "10000.0", f"{ref['precision']:.4f}"])
    doc.add_page_break()
    add_table(
        doc,
        "Table 3. Primary unit-corrected 5-core common-support benchmark across seven models and six evaluation strategies (mean ± SD over 5 seeds).",
        ["Strategy", "Model", "F1 (mean ± SD)", "MCC", "BA", "ROC-AUC", "FPR", "Alerts/10k", "P@1000"],
        t3_rows,
        col_widths=[0.88, 1.12, 1.28, 0.56, 0.54, 0.60, 0.54, 0.68, 0.63],
        font_pt=6.7,
        row_pad=20,
    )
    doc.add_page_break()
    add_figure(doc, FIGS / "fig2_primary_mcc_comparison.png",
               "Figure 2. Primary 5-core MCC across all six evaluation cohorts, illustrating strong short-horizon next-day and aggregate host-disjoint tree performance contrasted with cross-corpus degradation around or below MCC = 0.",
               width_in=6.65)

    t4_schema_rows = []
    for s in ["time_wise", "host_wise", "unsw_to_cic", "cic_to_unsw"]:
        for m in MODEL_ORDER:
            d5, d11 = prim["results"][s]["5_core"][m], prim["results"][s]["11_si"][m]
            t4_schema_rows.append([s, MODEL_LABELS[m], f"{d5['f1']['mean']:.4f}", f"{d11['f1']['mean']:.4f}", f"{d5['mcc']['mean']:.4f}", f"{d11['mcc']['mean']:.4f}", f"{d11['mcc']['mean']-d5['mcc']['mean']:+.4f}", f"{d5['roc_auc']['mean']:.4f}", f"{d11['roc_auc']['mean']:.4f}"])
    add_table(
        doc,
        "Table 4. Schema sensitivity comparing strictly shared 5-core features against zero-imputed 11-SI features.",
        ["Strategy", "Model", "5-Core F1", "11-SI F1", "5-Core MCC", "11-SI MCC", "ΔMCC", "5-Core ROC", "11-SI ROC"],
        t4_schema_rows,
        col_widths=[0.92, 1.15, 0.70, 0.68, 0.72, 0.70, 0.62, 0.67, 0.67],
        font_pt=7.2,
    )

    add_heading(doc, "5.2 Pooled 5-Seed, IP-Cluster, and Deduplicated Statistical Inference", level=2)
    tw_mc_cb_if = stats["dedup_mcnemar_pairwise"]["time_wise"]["5_core"]["catboost_vs_isolation_forest"]
    hw_mc_xg_if = stats["dedup_mcnemar_pairwise"]["host_wise"]["5_core"]["xgboost_vs_isolation_forest"]
    hw_wx_cb_mlp = stats["host_wise_ip_wilcoxon"]["5_core"]["catboost_vs_mlp"]
    hw_wx_cb_if = stats["host_wise_ip_wilcoxon"]["5_core"]["catboost_vs_isolation_forest"]
    hw_wx_cb_svm = stats["host_wise_ip_wilcoxon"]["5_core"]["catboost_vs_svm"]
    add_body(
        doc,
        f"Tables 5 and 6 resolve both multi-seed interval consistency and duplicate-induced test overconfidence across all seven models. "
        f"In Table 5, every 5-seed pooled bootstrap CI strictly brackets its Table 3 mean (e.g., RF time_wise MCC = 0.9532 ∈ [+0.9511, +0.9555]; MLP unsw_to_cic MCC = -0.0779 ∈ [-0.0809, -0.0746]; CatBoost vs. IF time_wise deduplicated McNemar across N_uniq = {tw_mc_cb_if['n_unique']:,} unique flows yields χ² = {tw_mc_cb_if['chi2']:.2f}, p_Holm = {tw_mc_cb_if['p_holm']:.2e}). "
        f"Crucially, on host_wise—where 98.2% of 65,755 flows are exact duplicates originating from just 110 disjoint test source IPs—IP-level cluster bootstrapping yields wide uncertainty intervals (XGBoost MCC = +0.7626, IP-cluster 95% CI [-0.0058, +0.7725]) because scanner volume concentrates heavily on top scanning IPs. "
        f"Deduplicating to N_uniq = {hw_mc_xg_if['n_unique']:,} unique flow vectors reduces host_wise XGBoost MCC to [+0.3060, +0.4199] and shrinks pairwise McNemar χ² to {hw_mc_xg_if['chi2']:.2f} (XGB vs. IF, p_Holm = {hw_mc_xg_if['p_holm']:.2e}). "
        f"Across all 110 independent IPs (Table 6), paired Wilcoxon tests show CatBoost significantly outperforms MLP (p_Holm = {hw_wx_cb_mlp['p_holm']:.2e}) and Isolation Forest (p_Holm = {hw_wx_cb_if['p_holm']:.4f}), whereas CatBoost vs. SVM is not significant at the host level (p_Holm = {hw_wx_cb_svm['p_holm']:.4f})."
    )
    t5_ci_rows = []
    for s in ["time_wise", "host_wise", "unsw_to_cic", "cic_to_unsw"]:
        for m in MODEL_ORDER:
            ci = stats["bootstrap_cis_95"][s]["5_core"][m]
            dci = stats["dedup_bootstrap_cis_95"][s]["5_core"][m]
            t3_mcc = prim["results"][s]["5_core"][m]["mcc"]["mean"]
            t5_ci_rows.append([
                s, MODEL_LABELS[m], f"{t3_mcc:+.4f}",
                f"[{ci['f1_ci95'][0]:.4f}, {ci['f1_ci95'][1]:.4f}]",
                f"[{ci['mcc_ci95'][0]:+.4f}, {ci['mcc_ci95'][1]:+.4f}]",
                f"[{dci['mcc_ci95'][0]:+.4f}, {dci['mcc_ci95'][1]:+.4f}]",
            ])
    add_table(
        doc,
        "Table 5. Reconciliation of Table 3 point estimates with 1,000-resample 5-seed pooled CIs (time_wise/cross-corpus), 110-IP cluster CIs (host_wise), and deduplicated unique-flow CIs (all 7 models, 5_core).",
        ["Strategy", "Model", "Table 3 MCC", "Pooled/Cluster F1 CI", "Pooled/Cluster MCC CI", "Unique-Flow MCC CI"],
        t5_ci_rows,
        col_widths=[0.72, 0.96, 0.78, 1.45, 1.46, 1.46],
        font_pt=7.0,
        alignments=[
            WD_ALIGN_PARAGRAPH.LEFT,
            WD_ALIGN_PARAGRAPH.LEFT,
            WD_ALIGN_PARAGRAPH.CENTER,
            WD_ALIGN_PARAGRAPH.LEFT,
            WD_ALIGN_PARAGRAPH.LEFT,
            WD_ALIGN_PARAGRAPH.LEFT,
        ],
        row_pad=26,
    )

    t6_stat_rows = []
    for s in ["time_wise", "host_wise", "unsw_to_cic", "cic_to_unsw"]:
        for pk in ["random_forest_vs_xgboost", "xgboost_vs_catboost", "catboost_vs_svm", "xgboost_vs_isolation_forest", "catboost_vs_mlp"]:
            if pk in stats["dedup_mcnemar_pairwise"][s]["5_core"]:
                r = stats["dedup_mcnemar_pairwise"][s]["5_core"][pk]
                ip_w = "N/A (flow-level cohort)"
                if s == "host_wise" and pk in stats["host_wise_ip_wilcoxon"]["5_core"]:
                    w = stats["host_wise_ip_wilcoxon"]["5_core"][pk]
                    ip_w = f"W={w['wilcoxon_stat']:.1f} (p={w['p_holm']:.2e})"
                t6_stat_rows.append([s, pk, f"{r['n_unique']:,}", f"{r['chi2']:.2f}", f"{r['p_holm']:.2e}", str(r['significant_005']), ip_w])
    add_table(
        doc,
        "Table 6. Deduplicated unique-vector Holm-McNemar contingency tests and 110-IP paired Wilcoxon tests (host_wise).",
        ["Strategy", "Model Pair", "Unique Flows", "Dedup χ²", "p_Holm", "Sig (0.05)", "110-IP Wilcoxon"],
        t6_stat_rows,
        col_widths=[0.74, 1.44, 0.88, 0.68, 0.66, 0.64, 1.79],
        font_pt=6.9,
        alignments=[
            WD_ALIGN_PARAGRAPH.LEFT,
            WD_ALIGN_PARAGRAPH.LEFT,
            WD_ALIGN_PARAGRAPH.RIGHT,
            WD_ALIGN_PARAGRAPH.RIGHT,
            WD_ALIGN_PARAGRAPH.RIGHT,
            WD_ALIGN_PARAGRAPH.CENTER,
            WD_ALIGN_PARAGRAPH.LEFT,
        ],
        row_pad=22,
        keep_together=True,
    )

    # 6. Operational Prevalence
    add_heading(doc, "6. Operational Low-Prevalence False-Alarm Audit", level=1)
    add_body(
        doc,
        "Table 7 presents operational false-alarm volume across 1%, 5%, and 10% subsampled prevalences for all seven models. At 1% next-day prevalence (time_wise), CatBoost limits false volume to 136.3 alerts/10k flows (MCC = 0.8451, P@1000 = 0.9536), followed closely by LightGBM (139.1 alerts/10k, MCC = 0.8270). Under 1% IP-disjoint host_wise testing, tree ensembles maintain 383.1–405.0 alerts/10k (XGBoost MCC = 0.4400), whereas SVM (8,442.6/10k), Isolation Forest (8,279.3/10k), and MLP (7,421.3/10k) inundate SOC triage queues (Figure 3)."
    )
    t7_oper_rows = []
    for s in ["time_wise", "host_wise", "unsw_to_cic"]:
        for pv in ["prev_1pct", "prev_5pct", "prev_10pct"]:
            obj = oper["results"][s][pv]
            pi_lbl = f"{obj['attacks']/obj['test_n']:.1%}"
            for m in MODEL_ORDER:
                d = obj["models"][m]
                t7_oper_rows.append([s, pi_lbl, MODEL_LABELS[m], f"{d['f1']['mean']:.4f}", f"{d['mcc']['mean']:.4f}", f"{d['fpr']['mean']:.4f}", f"{d['alerts_per_10k']['mean']:.1f}", f"{d['precision_at_1000']['mean']:.4f}"])
    add_table(
        doc,
        "Table 7. Operational low-prevalence evaluation (1%, 5%, 10%) across all seven models reporting FPR, alert volume per 10k flows, and Precision@1000.",
        ["Strategy", "Prev", "Model", "F1", "MCC", "FPR", "Alerts/10k", "P@1000"],
        t7_oper_rows,
        col_widths=[0.95, 0.50, 1.25, 0.72, 0.76, 0.72, 0.95, 0.78],
        font_pt=7.0,
    )
    add_figure(doc, FIGS / "fig3_operational_prevalence_alerts.png",
               "Figure 3. Operational alert volume under 1%–10% prevalence: tree ensembles sustain low alert rates under next-day and host-disjoint testing, whereas SVM and MLP exceed 7,400 alerts per 10k unseen-host flows.",
               width_in=6.65)

    # 7. Diagnostic Audits & Adaptation
    add_heading(doc, "7. Diagnostic Audits: Cleaning, Duplicate Decomposition, Saturation, and CORAL", level=1)
    add_heading(doc, "7.1 Dataset Cleaning, Unit Ablation, and 2×2 Prevalence-Duplicate Decomposition", level=2)
    add_body(
        doc,
        "Table 8 compares Engelen-Cleaned vs. Raw CIC-IDS-2017 alongside our SI vs. uncorrected-μs diagnostic ablation. Replacing Original Raw CIC-IDS-2017 (63.43% duplicates) with Engelen Cleaned CIC-IDS-2017 (39.38% duplicates) improves UNSW→CIC SVM ROC-AUC from 0.9257 to 0.9968, yet leaves all four tree ensembles collapsed at F1 = 0.0000, showing that dataset cleaning alone does not fix unadapted cross-corpus transfer. In our 2×2 counterfactual control on UNSW→CIC (Table 9), removing duplicates at matched full prevalence (Unique Flows, π = 0.3553, N = 3,180 vs. Full Corpus π = 0.3554, N = 447,610) keeps SVM F1 at 0.6518 (MCC = 0.4213, ROC-AUC = 0.9108), whereas subsampling full traffic down to unique prevalence (π = 0.0047) collapses SVM F1 to 0.0168 (nearly identical to 0.0173 on unique-only flows). Depending on decomposition path—comparing full→full_at_unique_prev ((0.6666 − 0.0168) / (0.6666 − 0.0173) = 100.1%) versus unique_at_full_prev→unique ((0.6518 − 0.0173) / (0.6666 − 0.0173) = 97.7%)—prevalence dilution accounts for 97.7%–100% of raw F1 decay, while flow duplication contributes +0.0866 ROC-AUC inflation on SVM (Figure 5b)."
    )
    t8_clean_rows = []
    for ck, clbl in [("unsw_to_clean_cic_5core", "Cleaned CIC (dup=39.38%)"), ("unsw_to_raw_cic_5core", "Raw CIC (dup=63.43%)")]:
        for m in MODEL_ORDER:
            d = ua["raw_vs_cleaned_cic"][ck][m]
            t8_clean_rows.append(["Cleaning", clbl, MODEL_LABELS[m], f"{d['f1']['mean']:.4f}", f"{d['mcc']['mean']:.4f}", f"{d['roc_auc']['mean']:.4f}", f"{d['fpr']['mean']:.4f}"])
    for ck, clbl in [("unsw_to_cic_si_11", "UNSW→CIC (SI 11)"), ("unsw_to_cic_uncorrected_11", "UNSW→CIC (Uncorr. μs)"), ("cic_to_unsw_si_11", "CIC→UNSW (SI 11)"), ("cic_to_unsw_uncorrected_11", "CIC→UNSW (Uncorr. μs)")]:
        for m in ["random_forest", "xgboost", "svm", "isolation_forest", "mlp"]:
            d = ua["unit_ablation"][ck][m]
            t8_clean_rows.append(["Unit Abl.", clbl, MODEL_LABELS[m], f"{d['f1']['mean']:.4f}", f"{d['mcc']['mean']:.4f}", f"{d['roc_auc']['mean']:.4f}", f"{d['fpr']['mean']:.4f}"])
    add_table(
        doc,
        "Table 8. Engelen-Cleaned vs. Raw CIC-IDS-2017 comparison (5_core) and SI vs. uncorrected-μs diagnostic unit ablation (11 features).",
        ["Audit", "Condition", "Model", "F1", "MCC", "ROC-AUC", "FPR"],
        t8_clean_rows,
        col_widths=[0.85, 1.65, 1.35, 0.72, 0.76, 0.75, 0.75],
        font_pt=7.1,
    )

    t9_ctrl_rows = []
    for cname, lbl in [
        ("full_nat", "Full Corpus (π=0.3554, N=447,610)"),
        ("unique_at_full_prev", "Unique Flows (Matched π=0.3553, N=3,180)"),
        ("unique_nat", "Unique Flows (π=0.0047, N=241,008)"),
        ("full_at_unique_prev", "Full Corpus (Matched π=0.0047, N=289,903)"),
    ]:
        co = ua["controlled_prevalence"][cname]
        for m in ["random_forest", "xgboost", "svm", "mlp"]:
            d = co["models"][m]
            t9_ctrl_rows.append([lbl, MODEL_LABELS[m], f"{d['f1']['mean']:.4f}", f"{d['mcc']['mean']:.4f}", f"{d['roc_auc']['mean']:.4f}", f"{d['fpr']['mean']:.4f}"])
    add_table(
        doc,
        "Table 9. 2×2 Factorial prevalence-and-duplicate control on UNSW→CIC (5_core).",
        ["Cohort / Prevalence Condition", "Model", "F1", "MCC", "ROC-AUC", "FPR"],
        t9_ctrl_rows,
        col_widths=[2.45, 1.35, 0.72, 0.78, 0.78, 0.75],
        font_pt=7.0,
        row_pad=22,
        keep_together=True,
    )

    add_heading(doc, "7.2 Schema-Specific Probability Saturation and Distribution Shift", level=2)
    add_body(
        doc,
        "Table 10 removes all undefined constant-variance artifacts (Undef (const) where source or target SD = 0) and quantifies distribution shifts strictly on non-constant observed pairs alongside 5-seed MLP probability quantiles across both schemas. This reveals two distinct saturation mechanisms: (1) under reverse CIC→UNSW on 5_core (containing zero TCP flags), extreme packet-count (W1 = 0.8252) and packet-size (W1 = 0.7082, flow_bytes max |z| = 160.8) shifts saturate 34.21% of 5-seed MLP probabilities below 10⁻⁶ (23.62% < 10⁻¹²; p25 = 1.22×10⁻¹¹, median 1.02×10⁻⁴), whereas on 11_si absent UNSW flags produce negative bias centered at 0.1726 (0.35% < 10⁻⁶); conversely, (2) under forward UNSW→CIC on 11_si, unstandardized unit-scale StandardScaler weights (SD = 1.0) on UNSW's constant zero-imputed variances/flags amplify CIC target variances (~68,653 B²) to saturate 46.04% of forward 11_si MLP outputs below 10⁻⁶ (vs. only 1.31% on 5_core) (Figure 4a)."
    )
    t10_shift_rows = []
    for d in ["cic_to_unsw", "unsw_to_cic"]:
        for r in stats["feature_shift_wasserstein_ks"][d]:
            w1s = f"{r['wasserstein_standardized']:.4f}" if r.get("wasserstein_standardized") is not None else "Undef (const)"
            t10_shift_rows.append([d, r["feature"], f"{r['src_mean']:.2f} ± {r['src_std']:.2f}", f"{r['tgt_mean']:.2f} ± {r['tgt_std']:.2f}", w1s, f"{r['ks_statistic']:.4f}"])
    add_table(
        doc,
        "Table 10. Per-feature distribution shift across CIC-IDS-2017 and UNSW-NB15; standardized W1 is marked Undef (const) whenever source or target variance is zero.",
        ["Direction", "Feature", "Source Mean ± SD", "Target Mean ± SD", "Std W1", "KS Stat"],
        t10_shift_rows,
        col_widths=[0.95, 1.32, 1.36, 1.36, 0.98, 0.86],
        font_pt=7.1,
    )

    add_heading(doc, "7.3 Calibration vs. Asymmetric Unsupervised CORAL Recovery", level=2)
    add_body(
        doc,
        "Table 11 demonstrates that source-fitted calibration (Platt, Isotonic) cannot repair cross-corpus margin shifts (all CIC→UNSW models remain at MCC ≤ 0.0024). By contrast, label-free CORAL recovers reverse CIC→UNSW (5_core) strongly—boosting SVM from MCC = 0.0000 to +0.5401 (F1 = 0.6967), MLP to +0.4808 (F1 = 0.6612), CatBoost to +0.3920, XGBoost to +0.3693, and LightGBM to +0.3649 (Figure 4b). Crucially, recovery is asymmetric rather than bidirectional: in forward UNSW→CIC (5_core), CORAL leaves all classifiers around MCC = -0.0178 to 0.0000 and degrades LightGBM and CatBoost ranking (ROC-AUC falling from 0.2863/0.2082 to 0.2693/0.1047), indicating that linear covariance matching aligns packet scales for reverse UNSW transfer but cannot resolve forward decision-threshold separation without prior adaptation."
    )
    t11_cal_rows = []
    for direction in ["cic_to_unsw", "unsw_to_cic"]:
        for m in MODEL_ORDER:
            cm = cal["calibration"][direction]["5_core"][m]
            q = cal["unsupervised_adaptation"][direction]["5_core"][m]["quantile"]
            co = cal["unsupervised_adaptation"][direction]["5_core"][m]["coral"]
            t11_cal_rows.append([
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
        "Table 11. Source calibration, target-informed oracle bounds, and strictly unlabeled adaptation (MCC; ROC-AUC in parentheses for Quantile and CORAL, 5_core).",
        ["Direction", "Model", "Uncal.", "Isotonic", "Prev-Adj*", "Oracle*", "Quantile (ROC)", "CORAL (ROC)"],
        t11_cal_rows,
        col_widths=[0.90, 1.15, 0.62, 0.66, 0.68, 0.66, 1.08, 1.08],
        font_pt=7.2,
        footnote="*Prev-Adj and Oracle rely on target prevalence or labels as diagnostic upper bounds. Quantile and CORAL use unlabeled target features only."
    )
    add_figure(doc, FIGS / "fig4_shift_and_coral_adaptation.png",
               "Figure 4. Mechanistic diagnosis and asymmetric recovery: (a) non-constant CIC→UNSW shifts explaining 34.21% 5-core MLP saturation below 10⁻⁶; (b) unlabeled CORAL recovery on CIC→UNSW (SVM +0.5401).",
               width_in=5.75)

    # 8. DoS Generalization & Feature Importance
    add_heading(doc, "8. DoS/DDoS Generalization, Feature Attribution, and Threats to Validity", level=1)
    add_heading(doc, "8.1 DoS / DDoS Cross-Dataset Generalization", level=2)
    add_body(
        doc,
        "Across four cross-dataset DoS/DDoS pairs (Table 12, Figure 5a), directional asymmetry persists identically: dos_unsw_to_ton reaches XGBoost MCC = 0.4729 (F1 = 0.6214, ROC-AUC = 0.7851) and LightGBM MCC = 0.4411 (F1 = 0.5890, ROC-AUC = 0.8797), and dos_cic_to_ton reaches MLP MCC = 0.4464 (F1 = 0.5777), whereas reverse dos_cic_to_unsw GBDTs fail completely (F1 = 0.0002–0.0029). Unsupervised Isolation Forest maintains moderate reverse DoS separation (F1 = 0.6172, MCC = 0.3813) due to elevated anomaly quantiles."
    )
    t12_dos_rows = []
    for s in ["dos_unsw_to_cic", "dos_cic_to_unsw", "dos_unsw_to_ton", "dos_cic_to_ton"]:
        ref = dos["all_positive_reference"][s]
        for m in MODEL_ORDER:
            d = dos["results"][s]["5_core"][m]
            t12_dos_rows.append([s, MODEL_LABELS[m], f"{ref['f1']:.4f}", f"{d['f1']['mean']:.4f}", f"{d['mcc']['mean']:.4f}", f"{d['balanced_accuracy']['mean']:.4f}", f"{d['roc_auc']['mean']:.4f}", f"{d['fpr']['mean']:.4f}"])
    add_table(
        doc,
        "Table 12. Cross-dataset DoS / DDoS generalization across all seven models (5_core SI features).",
        ["Strategy", "Model", "All-Pos F1", "F1", "MCC", "BA", "ROC-AUC", "FPR"],
        t12_dos_rows,
        col_widths=[1.05, 1.25, 0.75, 0.72, 0.76, 0.72, 0.78, 0.80],
        font_pt=6.8,
        row_pad=20,
        keep_together=True,
    )
    add_figure(doc, FIGS / "fig5_dos_and_cleaning_audit.png",
               "Figure 5. (a) DoS/DDoS cross-dataset generalization across CIC, UNSW, and NF-ToN-IoT-v2; (b) persistent UNSW→CIC tree failure across Raw (63.4% dup), Cleaned (39.4% dup), and Unique-Only (0.47% prev) cohorts.",
               width_in=6.65)

    add_heading(doc, "8.2 Permutation ROC-AUC and Normalized Tree-Gain Feature Importances", level=2)
    add_body(
        doc,
        "Table 13 reports top-3 permutation ROC-AUC importances alongside normalized split-gain importances across representative splits. Within CIC-IDS-2017 next-day transfer (time_wise 11_si), XGBoost relies heavily on flow_syn_ratio (ΔROC = +0.1122), whereas host_wise 5_core shifts cleanly onto flow_size_mean (+0.2665) and flow_bytes (+0.1852). Conversely, UNSW-trained models transfer UNSW-specific byte thresholds that invert target CIC ROC-AUC, demonstrating that source split-gain importance does not ensure cross-domain stability."
    )
    doc.paragraphs[-1].paragraph_format.keep_with_next = True
    t13_imp_rows = []
    for s, sc, m in [("time_wise", "11_si", "xgboost"), ("time_wise", "5_core", "mlp"), ("host_wise", "5_core", "xgboost"), ("unsw_to_cic", "5_core", "mlp"), ("cic_to_unsw", "5_core", "lightgbm")]:
        for rk, r in enumerate(imp[s][sc][m][:3], start=1):
            tg = f"{r['tree_gain_norm']:.4f}" if r["tree_gain_norm"] is not None else "N/A (neural net)"
            t13_imp_rows.append([s, sc, MODEL_LABELS[m], str(rk), r["feature"], f"{r['perm_roc_mean']:+.5f} ± {r['perm_roc_std']:.5f}", tg])
    add_table(
        doc,
        "Table 13. Top-3 permutation ROC-AUC importances (5-repeat test permutation) and normalized tree split-gain weights.",
        ["Strategy", "Schema", "Model", "Rank", "Feature", "Perm ΔROC-AUC", "Tree Gain"],
        t13_imp_rows,
        col_widths=[0.84, 0.56, 0.96, 0.42, 1.35, 1.45, 1.25],
        font_pt=6.8,
        alignments=[
            WD_ALIGN_PARAGRAPH.LEFT,
            WD_ALIGN_PARAGRAPH.LEFT,
            WD_ALIGN_PARAGRAPH.LEFT,
            WD_ALIGN_PARAGRAPH.CENTER,
            WD_ALIGN_PARAGRAPH.LEFT,
            WD_ALIGN_PARAGRAPH.LEFT,
            WD_ALIGN_PARAGRAPH.CENTER,
        ],
        row_pad=20,
        keep_together=True,
    )

    add_heading(doc, "8.3 Threats to Validity and Availability", level=2)
    add_body(
        doc,
        "Construct & Internal Validity: Distinct exporter timeout semantics (e.g., UNSW state vs. CIC flag ratios; ToN duration/pkts interval derivation), single-network next-day temporal scope (15.93 h gap rather than longitudinal multi-month enterprise drift), and fixed UNSW training sample budgets (10,000 rows; scaling to full 41.9k rows shifts boundary stability) remain active methodological boundaries. Availability: Complete source code (src/, experiments/, scripts/), materialized Parquet splits (splits/), derived feature tables (data/mapped/), compressed predictions (results/), Dockerfile, Zenodo metadata (.zenodo.json), and live tool (tool/) are maintained on branch paper-benchmark-release of https://github.com/heyiamrachappa/Phantom-Trace."
    )

    # 9. Conclusion
    add_heading(doc, "9. Conclusion", level=1)
    add_body(
        doc,
        "PhantomTrace shows that single-corpus intrusion benchmarks mask severe exporter, prevalence, duplication, and calibration hazards. Even under next-day testing within Cleaned CIC-IDS-2017 and aggregate host-disjoint testing on NF-ToN-IoT-v2, tree ensembles rely on heavily duplicated scanner traffic (wide 110-IP cluster uncertainty), while unadapted SVM/MLP boundaries generate thousands of false operational alerts per 10k flows. Across corpora, neither unit correction nor Engelen dataset cleaning rescues default-threshold GBDT transfer; unlabeled CORAL improves reverse CIC→UNSW detection (+0.5401 SVM MCC) but fails forward transfer, proving that operational prevalence auditing, deduplicated cluster statistics, and shift-aware adaptation are indispensable standards for intrusion detection research."
    )

    # Declarations
    add_heading(doc, "Declarations", level=1)
    add_body(doc, "Rachappa R Janakatti: Conceptualization, Methodology, Software, Data curation, Formal analysis, Visualization, Writing – original draft, Writing – review & editing.", bold_prefix="CRediT Authorship Contribution Statement: ")
    add_body(doc, "The author declares that they have no known competing financial interests or personal relationships that could have appeared to influence the work reported in this paper.", bold_prefix="Declaration of Competing Interest: ")
    add_body(doc, "This research did not receive any specific grant from funding agencies in the public, commercial, or not-for-profit sectors.", bold_prefix="Funding: ")
    add_body(doc, "All benchmark code, Parquet split definitions, compressed prediction logs, table/figure builders, and the interactive tool are maintained on the paper-benchmark-release branch of https://github.com/heyiamrachappa/Phantom-Trace. Raw public datasets remain hosted by their original creators [1, 2, 3, 8].", bold_prefix="Data and Code Availability: ")
    add_body(doc, "During the preparation of this manuscript, the author used Google Gemini / Antigravity coding assistant to refactor evaluation scripts, run automated consistency audits across tables and outputs, verify bibliographic metadata, and improve academic clarity. All experiments were executed directly on public datasets and independently reviewed by the author, who takes full responsibility for the publication.", bold_prefix="Declaration of Generative AI and AI-Assisted Technologies in the Manuscript Preparation Process: ")

    # Verified References [1]-[36]
    add_heading(doc, "References", level=1)
    refs = [
        "[1] I. Sharafaldin, A. H. Lashkari, and A. A. Ghorbani, \"Toward generating a new intrusion detection dataset and intrusion traffic characterization,\" in Proc. Int. Conf. Information Systems Security and Privacy (ICISSP), 2018, pp. 108–116.",
        "[2] N. Moustafa and J. Slay, \"UNSW-NB15: A comprehensive data set for network intrusion detection systems (UNSW-NB15 network data set),\" in Proc. Military Communications and Information Systems Conf. (MilCIS), 2015, pp. 1–6.",
        "[3] M. Sarhan, S. Layeghy, and M. Portmann, \"Towards a standard feature set for network intrusion detection system datasets,\" Mobile Networks and Applications, vol. 27, no. 1, pp. 357–370, 2022.",
        "[4] D. Arp, E. Quiring, F. Pendlebury, A. Warnecke, F. Pierazzi, C. Wressnegger, L. Cavallaro, and K. Rieck, \"Dos and don'ts of machine learning in computer security,\" in Proc. USENIX Security Symposium, 2022, pp. 3971–3988.",
        "[5] F. Pendlebury, F. Pierazzi, R. Jordaney, J. Kinder, and L. Cavallaro, \"TESSERACT: Eliminating experimental bias in malware classification across space and time,\" in Proc. USENIX Security Symposium, 2019, pp. 729–746.",
        "[6] G. Apruzzese, P. Laskov, E. Montes de Oca, W. Mallouli, L. Búrdalo Rapa, A. V. Grammatopoulos, and F. Di Franco, \"The role of machine learning in cybersecurity,\" Digital Threats: Research and Practice, vol. 4, no. 1, Article 8, pp. 1–38, 2023.",
        "[7] M. Catillo, A. Del Vecchio, A. Pecchia, and U. Villano, \"Transferability of machine learning models learned from public intrusion detection datasets: the CICIDS2017 case study,\" Software Quality Journal, vol. 30, no. 4, pp. 955–981, 2022.",
        "[8] G. Engelen, V. Rimmer, and W. Joosen, \"Troubleshooting an intrusion detection dataset: the CICIDS2017 case study,\" in Proc. IEEE Security and Privacy Workshops (SPW), 2021, pp. 7–12.",
        "[9] L. Liu, G. Engelen, T. Lynar, D. Essam, and W. Joosen, \"Error prevalence in NIDS datasets: A case study on CIC-IDS-2017 and CSE-CIC-IDS-2018,\" in Proc. IEEE Conf. Communications and Network Security (CNS), 2022, pp. 254–262.",
        "[10] S. Axelsson, \"The base-rate fallacy and the difficulty of intrusion detection,\" ACM Trans. Information and System Security (TISSEC), vol. 3, no. 3, pp. 186–205, 2000.",
        "[11] R. Sommer and V. Paxson, \"Outside the closed world: On using machine learning for network intrusion detection,\" in Proc. IEEE Symp. Security and Privacy (SP), 2010, pp. 305–316.",
        "[12] J. Demšar, \"Statistical comparisons of classifiers over multiple data sets,\" Journal of Machine Learning Research, vol. 7, pp. 1–30, 2006.",
        "[13] B. Efron and R. J. Tibshirani, An Introduction to the Bootstrap. Chapman & Hall/CRC, 1994.",
        "[14] Q. McNemar, \"Note on the sampling error of the difference between correlated proportions or percentages,\" Psychometrika, vol. 12, no. 2, pp. 153–157, 1947.",
        "[15] J. Platt, \"Probabilistic outputs for support vector machines and comparisons to regularized likelihood methods,\" in Advances in Large Margin Classifiers, A. J. Smola, P. L. Bartlett, B. Schölkopf, and D. Schuurmans, Eds., MIT Press, 2000, pp. 61–74.",
        "[16] B. Zadrozny and C. Elkan, \"Transforming classifier scores into accurate multiclass probability estimates,\" in Proc. ACM SIGKDD Int. Conf. Knowledge Discovery and Data Mining, 2002, pp. 694–699.",
        "[17] M. Saerens, P. Latinne, and C. Decaestecker, \"Adjusting the outputs of a classifier to new a priori probabilities: A simple procedure,\" Neural Computation, vol. 14, no. 1, pp. 21–41, 2002.",
        "[18] B. Sun, J. Feng, and K. Saenko, \"Return of frustratingly easy domain adaptation,\" in Proc. AAAI Conf. Artificial Intelligence, vol. 30, no. 1, 2016, pp. 2058–2065.",
        "[19] G. Ke, Q. Meng, T. Finley, T. Wang, W. Chen, W. Ma, Q. Ye, and T.-Y. Liu, \"LightGBM: A highly efficient gradient boosting decision tree,\" in Advances in Neural Information Processing Systems (NeurIPS), vol. 30, 2017, pp. 3149–3157.",
        "[20] L. Prokhorenkova, G. Gusev, A. Vorobev, A. V. Dorogush, and A. Gulin, \"CatBoost: unbiased boosting with categorical features,\" in Advances in Neural Information Processing Systems (NeurIPS), vol. 31, 2018, pp. 6639–6649.",
        "[21] T. Chen and C. Guestrin, \"XGBoost: A scalable tree boosting system,\" in Proc. ACM SIGKDD Int. Conf. Knowledge Discovery and Data Mining, 2016, pp. 785–794.",
        "[22] F. T. Liu, K. M. Ting, and Z.-H. Zhou, \"Isolation forest,\" in Proc. IEEE Int. Conf. Data Mining (ICDM), 2008, pp. 413–422.",
        "[23] M. Sarhan, S. Layeghy, and M. Portmann, \"Evaluating standard feature sets towards increased generalisability and explainability of ML-based network intrusion detection,\" Big Data Research, vol. 30, 100359, 2022.",
        "[24] S. Layeghy and M. Portmann, \"Explainable cross-domain evaluation of ML-based network intrusion detection systems,\" Computers & Electrical Engineering, vol. 108, 108692, 2023.",
        "[25] S. Layeghy, M. Baktashmotlagh, and M. Portmann, \"DI-NIDS: Domain invariant network intrusion detection system,\" Knowledge-Based Systems, vol. 273, 110626, 2023.",
        "[26] M. Sarhan, S. Layeghy, M. Gallagher, and M. Portmann, \"From zero-shot machine learning to zero-day attack detection,\" International Journal of Information Security, vol. 22, no. 4, pp. 947–959, 2023.",
        "[27] G. de Carvalho Bertoli, L. A. Pereira Junior, O. Saotome, and A. L. dos Santos, \"Generalizing intrusion detection for heterogeneous networks: A stacked-unsupervised federated learning approach,\" Computers & Security, vol. 127, 103106, 2023.",
        "[28] R. Flood, G. Engelen, D. Aspinall, and L. Desmet, \"Bad design smells in benchmark NIDS datasets,\" in Proc. IEEE 9th European Symp. Security and Privacy (EuroS&P), 2024, pp. 658–675.",
        "[29] M. Cantone, C. Marrocco, and A. Bria, \"On the cross-dataset generalization of machine learning for network intrusion detection,\" IEEE Access, vol. 12, pp. 144489–144508, 2024.",
        "[30] H.-T. Pai, Y.-H. Kang, and W.-C. Chung, \"An interpretable generalization mechanism for accurately detecting anomaly and identifying networking intrusion techniques,\" IEEE Trans. Information Forensics and Security, vol. 19, pp. 10302–10313, 2024.",
        "[31] Z. Zeng, X. Liu, M. Dai, J. Zheng, X. Deng, D. Zeng, and J. Chen, \"Causal genetic network anomaly detection method for imbalanced data and information redundancy,\" IEEE Trans. Network and Service Management, vol. 21, no. 6, pp. 6937–6952, 2024.",
        "[32] S. Yang, X. Zheng, J. Li, J. Xu, X. Wang, and E. C. H. Ngai, \"ReCDA: Concept drift adaptation with representation enhancement for network intrusion detection,\" in Proc. 30th ACM SIGKDD Conf. Knowledge Discovery and Data Mining (KDD), 2024, pp. 3818–3828.",
        "[33] S. Cai, H. Tang, J. Chen, Y. Hu, and W. Guo, \"CDDA-MD: An efficient malicious traffic detection method based on concept drift detection and adaptation technique,\" Computers & Security, vol. 148, 104121, 2025.",
        "[34] C. Xin and K. Xu, \"Cross-dataset Transformer-IDS with calibration and AUC optimization,\" Journal of Cyber Security, vol. 7, pp. 483–503, 2025.",
        "[35] F. Li, Y. Tao, and L. Qu, \"FT-Transformer-based IoT network attack detection and cross-dataset generalization analysis,\" Electronics, vol. 15, no. 12, Article 2516, 2026.",
        "[36] Q. Wang, X. Liu, Y. Cheng, Y. Cheng, and B. Zhang, \"A domain adaptation network intrusion detection algorithm based on class-balanced knowledge transfer and multi-structure domain alignment,\" Cluster Computing, vol. 29, no. 8, Article 521, 2026.",
    ]
    for rf in refs:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        p.paragraph_format.left_indent = Inches(0.25)
        p.paragraph_format.first_line_indent = Inches(-0.25)
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(1.1)
        r = p.add_run(keep_inline_ranges(rf))
        r.font.name = FONT_NAME
        r.font.size = Pt(7.9)
        r.font.color.rgb = DARK

    OUT_MAIN.parent.mkdir(parents=True, exist_ok=True)
    doc.save(OUT_MAIN)
    print(f"Saved single unified final paper -> {OUT_MAIN} ({OUT_MAIN.stat().st_size / 1024:.1f} KB)")


if __name__ == "__main__":
    build_final_manuscript()
