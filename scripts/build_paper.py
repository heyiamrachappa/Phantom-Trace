"""Build PhantomTrace V7 publication manuscript and companion Supplementary Material DOCX cleanly from results/ JSONs."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches, Pt, RGBColor

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / "results"
FIGS = RES / "figures"

OUT_MAIN_REPO = ROOT / "PhantomTrace_Final_Paper_V7.docx"
OUT_MAIN_DL = Path("/home/spidey/Downloads/PhantomTrace_Final_Paper_V7.docx")
OUT_SUPP_REPO = ROOT / "PhantomTrace_Supplementary_V7.docx"
OUT_SUPP_DL = Path("/home/spidey/Downloads/PhantomTrace_Supplementary_V7.docx")

FONT_NAME = "DejaVu Serif"
NAVY = RGBColor(0x1E, 0x3A, 0x5F)
SLATE = RGBColor(0x33, 0x41, 0x55)
DARK = RGBColor(0x11, 0x18, 0x27)
MUTED = RGBColor(0x4B, 0x55, 0x63)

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

COHORT_DISPLAY = {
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
    "dos_time_wise": "DoS Time-Wise",
    "dos_host_wise_balanced": "DoS Host-Bal",
    "dos_unsw_to_cic": "DoS UNSW→CIC",
    "dos_cic_to_unsw": "DoS CIC→UNSW",
    "dos_unsw_to_ton": "DoS UNSW→ToN",
    "dos_cic_to_ton": "DoS CIC→ToN",
    "dos_cic17_to_cic18": "DoS CIC17→18",
    "dos_unsw_to_cic18": "DoS UNSW→18",
}

FEATURE_DISPLAY = {
    "flow_duration": "Flow duration",
    "flow_packet_count": "Flow packet count",
    "flow_bytes": "Flow byte volume",
    "flow_size_mean": "Packet size mean",
    "flow_interval_mean": "Inter-arrival mean",
    "flow_size_var": "Packet size variance",
    "flow_interval_var": "Inter-arrival variance",
    "flow_fin_ratio": "FIN flag ratio",
    "flow_syn_ratio": "SYN flag ratio",
    "flow_rst_ratio": "RST flag ratio",
    "flow_ack_ratio": "ACK flag ratio",
}

METHOD_DISPLAY = {
    "none": "None",
    "none+Q": "None+Q",
    "coral": "CORAL",
    "coral+Q": "CORAL+Q",
    "robust": "RobustScaler",
    "quantile": "QuantileAlign",
    "sinkhorn_ot": "Sinkhorn OT",
    "dann": "DANN",
    "mmd_gated": "MMD-Gated",
    "psri_gated": "PSRI-Orig Gated",
    "psri_orig_gated": "PSRI-Orig Gated",
    "psri_pf_gated": "PSRI-PF Gated",
    "psri_pf_coral_only": "PSRI-PF + CORAL",
    "psri_pf_abstain_only": "PSRI-PF Abstain",
}


def disp_cohort(c: str) -> str:
    return COHORT_DISPLAY.get(c, c.replace("_", "-"))


def disp_feature(f: str) -> str:
    return FEATURE_DISPLAY.get(f, f.replace("_", "-"))


def disp_method(m: str) -> str:
    return METHOD_DISPLAY.get(m, m.replace("_", "-"))


def jload(rel: str) -> dict[str, Any]:
    return json.loads((RES / rel).read_text(encoding="utf-8"))


def fmt_pm(mean: float, std: float, det: bool = False) -> str:
    return f"{mean:.4f} (det.)" if det else f"{mean:.4f} ± {std:.4f}"


def fmt_ci(lo: float | None, hi: float | None) -> str:
    return "—" if (lo is None or hi is None) else f"[{lo:+.4f}, {hi:+.4f}]"


def fmt_ci_u(lo: float | None, hi: float | None) -> str:
    return "—" if (lo is None or hi is None) else f"[{lo:.4f}, {hi:.4f}]"


def fmt_pval(p: float | None) -> str:
    if p is None:
        return "N/A"
    if p < 1e-300:
        return "<1e-300"
    if p < 1e-3:
        return f"{p:.2e}"
    return f"{p:.4f}"


def set_cell_shading(cell, hex_color: str) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    tcPr.append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="{hex_color}"/>'))


def set_cell_margins(cell, top: int = 34, bottom: int = 34, left: int = 48, right: int = 48) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = OxmlElement("w:tcMar")
    for tag, val in [("top", top), ("bottom", bottom), ("left", left), ("right", right)]:
        node = OxmlElement(f"w:{tag}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tcMar.append(node)
    tcPr.append(tcMar)


def set_fixed_table_layout(table) -> None:
    tblPr = table._tbl.tblPr
    tblPr.append(parse_xml(f'<w:tblLayout {nsdecls("w")} w:type="fixed"/>'))


def set_table_borders(table, border_color: str = "CBD5E1") -> None:
    tblPr = table._tbl.tblPr
    tblPr.append(
        parse_xml(
            f'<w:tblBorders {nsdecls("w")}>'
            f'<w:top w:val="single" w:sz="8" w:space="0" w:color="1E3A5F"/>'
            f'<w:bottom w:val="single" w:sz="8" w:space="0" w:color="1E3A5F"/>'
            f'<w:insideH w:val="single" w:sz="4" w:space="0" w:color="{border_color}"/>'
            f'<w:left w:val="none"/><w:right w:val="none"/><w:insideV w:val="none"/>'
            f"</w:tblBorders>"
        )
    )


def prevent_row_split(row) -> None:
    trPr = row._tr.get_or_add_trPr()
    trPr.append(OxmlElement("w:cantSplit"))


def repeat_header_row(row) -> None:
    trPr = row._tr.get_or_add_trPr()
    trPr.append(OxmlElement("w:tblHeader"))


def add_page_number_field(run) -> None:
    fld_begin = parse_xml(f'<w:fldChar {nsdecls("w")} w:fldCharType="begin"/>')
    instr = parse_xml(f'<w:instrText {nsdecls("w")} xml:space="preserve"> PAGE </w:instrText>')
    fld_sep = parse_xml(f'<w:fldChar {nsdecls("w")} w:fldCharType="separate"/>')
    fld_end = parse_xml(f'<w:fldChar {nsdecls("w")} w:fldCharType="end"/>')
    run._r.extend([fld_begin, instr, fld_sep, fld_end])


def emit_rich_runs(p, text: str, font_size: float, color: RGBColor, base_bold: bool = False, base_italic: bool = False) -> None:
    """Render clean inline math symbols wrapped in $...$ with native DOCX subscripts/superscripts."""
    assert "\\" not in text, f"Raw TeX backslash leaked into text: {text}"
    math_re = re.compile(r"\$([^$]+)\$")
    tok_re = re.compile(r"([A-Za-z0-9α-ωΑ-ΩΔπσρχ]+|_\{([^}]+)\}|\^\{([^}]+)\}|.)")
    pos = 0
    for m in math_re.finditer(text):
        if m.start() > pos:
            r = p.add_run(text[pos : m.start()])
            r.font.name = FONT_NAME
            r.font.size = Pt(font_size)
            r.font.bold = base_bold
            r.font.italic = base_italic
            r.font.color.rgb = color
        expr = m.group(1)
        idx = 0
        while idx < len(expr):
            if expr.startswith("_{", idx) and "}" in expr[idx:]:
                end = expr.index("}", idx)
                sub = expr[idx + 2 : end]
                r = p.add_run(sub)
                r.font.name = FONT_NAME
                r.font.size = Pt(font_size)
                r.font.bold = base_bold
                r.font.italic = True
                r.font.subscript = True
                r.font.color.rgb = color
                idx = end + 1
            elif expr.startswith("^{", idx) and "}" in expr[idx:]:
                end = expr.index("}", idx)
                sup = expr[idx + 2 : end]
                r = p.add_run(sup)
                r.font.name = FONT_NAME
                r.font.size = Pt(font_size)
                r.font.bold = base_bold
                r.font.italic = True
                r.font.superscript = True
                r.font.color.rgb = color
                idx = end + 1
            else:
                j = idx + 1
                while j < len(expr) and not expr.startswith(("_{", "^{"), j):
                    j += 1
                seg = expr[idx:j]
                r = p.add_run(seg)
                r.font.name = FONT_NAME
                r.font.size = Pt(font_size)
                r.font.bold = base_bold
                r.font.italic = True if re.search(r"[A-Za-z]", seg) else base_italic
                r.font.color.rgb = color
                idx = j
        pos = m.end()
    if pos < len(text):
        r = p.add_run(text[pos:])
        r.font.name = FONT_NAME
        r.font.size = Pt(font_size)
        r.font.bold = base_bold
        r.font.italic = base_italic
        r.font.color.rgb = color


def configure_doc(header_title: str) -> Document:
    doc = Document()
    sec = doc.sections[0]
    sec.page_width = Inches(8.27)
    sec.page_height = Inches(11.69)
    sec.top_margin = Inches(0.64)
    sec.bottom_margin = Inches(0.64)
    sec.left_margin = Inches(0.72)
    sec.right_margin = Inches(0.72)
    sec.different_first_page_header_footer = True

    hdr = sec.header.paragraphs[0]
    hdr.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    rh = hdr.add_run(header_title)
    rh.font.name = FONT_NAME
    rh.font.size = Pt(7.8)
    rh.font.italic = True
    rh.font.color.rgb = MUTED

    ftr = sec.footer.paragraphs[0]
    ftr.alignment = WD_ALIGN_PARAGRAPH.CENTER
    rf1 = ftr.add_run("Page ")
    rf1.font.name = FONT_NAME
    rf1.font.size = Pt(8.0)
    rf1.font.color.rgb = MUTED
    rf_pg = ftr.add_run()
    rf_pg.font.name = FONT_NAME
    rf_pg.font.size = Pt(8.0)
    rf_pg.font.color.rgb = MUTED
    add_page_number_field(rf_pg)

    style = doc.styles["Normal"]
    style.font.name = FONT_NAME
    style.font.size = Pt(9.1)
    style.font.color.rgb = DARK
    return doc


def add_heading(doc: Document, text: str, level: int = 1) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.keep_with_next = True
    if level == 1:
        p.paragraph_format.space_before = Pt(9.5)
        p.paragraph_format.space_after = Pt(3.5)
        emit_rich_runs(p, text, 11.2, NAVY, base_bold=True)
        pBdr = parse_xml(f'<w:pBdr {nsdecls("w")}><w:bottom w:val="single" w:sz="6" w:space="2" w:color="CBD5E1"/></w:pBdr>')
        p._p.get_or_add_pPr().append(pBdr)
    else:
        p.paragraph_format.space_before = Pt(6.5)
        p.paragraph_format.space_after = Pt(2.2)
        emit_rich_runs(p, text, 9.7, SLATE, base_bold=True)


def add_body(doc: Document, text: str, bold_prefix: str | None = None, space_after: float = 3.6, tint: str | None = None) -> None:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p.paragraph_format.space_before = Pt(2.0 if tint else 0)
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = 1.11
    if tint:
        p._p.get_or_add_pPr().append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="{tint}"/>'))
        p._p.get_or_add_pPr().append(
            parse_xml(
                f'<w:pBdr {nsdecls("w")}>'
                f'<w:left w:val="single" w:sz="12" w:space="6" w:color="1E3A5F"/>'
                f"</w:pBdr>"
            )
        )
        p.paragraph_format.left_indent = Inches(0.08)
        p.paragraph_format.right_indent = Inches(0.06)
    if bold_prefix:
        emit_rich_runs(p, bold_prefix, 9.0, NAVY if tint else DARK, base_bold=True)
    emit_rich_runs(p, text, 9.0, DARK)


def add_equation(doc: Document, eq_text: str, eq_num: str) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(2.5)
    p.paragraph_format.space_after = Pt(2.8)
    p.paragraph_format.tab_stops.add_tab_stop(Inches(3.41), WD_TAB_ALIGNMENT.CENTER)
    p.paragraph_format.tab_stops.add_tab_stop(Inches(6.82), WD_TAB_ALIGNMENT.RIGHT)
    p.add_run("\t")
    emit_rich_runs(p, eq_text, 8.8, NAVY, base_italic=True)
    r_num = p.add_run(f"\t{eq_num}")
    r_num.font.name = FONT_NAME
    r_num.font.size = Pt(8.8)
    r_num.font.color.rgb = MUTED


def add_bullet(doc: Document, lead: str, text: str) -> None:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.left_indent = Inches(0.20)
    p.paragraph_format.first_line_indent = Inches(-0.12)
    p.paragraph_format.space_before = Pt(0.4)
    p.paragraph_format.space_after = Pt(2.2)
    p.paragraph_format.line_spacing = 1.09
    rm = p.add_run("•  ")
    rm.font.name = FONT_NAME
    rm.font.size = Pt(8.9)
    rm.font.bold = True
    rm.font.color.rgb = NAVY
    if lead:
        emit_rich_runs(p, lead, 8.9, DARK, base_bold=True)
    emit_rich_runs(p, text, 8.9, DARK)


def add_table(
    doc: Document,
    caption: str,
    headers: list[str],
    rows: list[list[str]],
    col_widths: list[float],
    font_size: float = 6.5,
    right_align_cols: set[int] | None = None,
) -> None:
    pc = doc.add_paragraph()
    pc.paragraph_format.space_before = Pt(5.0)
    pc.paragraph_format.space_after = Pt(2.0)
    pc.paragraph_format.keep_with_next = True
    emit_rich_runs(pc, caption, 8.2, NAVY, base_bold=True)

    tbl = doc.add_table(rows=len(rows) + 1, cols=len(headers))
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.autofit = False
    set_fixed_table_layout(tbl)
    set_table_borders(tbl)
    total_dxa = int(round(sum(col_widths) * 1440))
    tbl._tbl.tblPr.append(parse_xml(f'<w:tblW {nsdecls("w")} w:w="{total_dxa}" w:type="dxa"/>'))
    grid_cols = tbl._tbl.tblGrid.findall(qn("w:gridCol"))
    for j, w_in in enumerate(col_widths):
        w_dxa = int(round(w_in * 1440))
        tbl.columns[j].width = Inches(w_in)
        if j < len(grid_cols):
            grid_cols[j].set(qn("w:w"), str(w_dxa))
    right_align_cols = right_align_cols or set()

    hdr_row = tbl.rows[0]
    repeat_header_row(hdr_row)
    prevent_row_split(hdr_row)
    for j, h in enumerate(headers):
        c = hdr_row.cells[j]
        c.width = Inches(col_widths[j])
        set_cell_shading(c, "1E3A5F")
        set_cell_margins(c, top=32, bottom=32, left=42, right=42)
        c.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        p = c.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.RIGHT if j in right_align_cols else WD_ALIGN_PARAGRAPH.LEFT
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.line_spacing = 1.01
        r = p.add_run(h)
        r.font.name = FONT_NAME
        r.font.size = Pt(font_size)
        r.font.bold = True
        r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)

    for i, rvals in enumerate(rows):
        row = tbl.rows[i + 1]
        prevent_row_split(row)
        bg = "F8FAFC" if i % 2 == 1 else "FFFFFF"
        first_s = str(rvals[0]) if rvals else ""
        is_hl = first_s.startswith(("PSRI-PF", "psri_pf"))
        if is_hl:
            bg = "EFF6FF"
        for j, val in enumerate(rvals):
            c = row.cells[j]
            c.width = Inches(col_widths[j])
            set_cell_shading(c, bg)
            set_cell_margins(c, top=22, bottom=22, left=42, right=42)
            c.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            p = c.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.RIGHT if j in right_align_cols else WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = 1.01
            r = p.add_run(str(val))
            r.font.name = FONT_NAME
            r.font.size = Pt(font_size)
            r.font.bold = (j == 0 or is_hl)
            r.font.color.rgb = DARK

    sp = doc.add_paragraph()
    sp.paragraph_format.space_before = Pt(0)
    sp.paragraph_format.space_after = Pt(2.6)


def add_figure(doc: Document, img_path: Path, caption: str, width_in: float = 6.30) -> None:
    p_img = doc.add_paragraph()
    p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_img.paragraph_format.space_before = Pt(4.5)
    p_img.paragraph_format.space_after = Pt(1.8)
    p_img.paragraph_format.keep_with_next = True
    p_img.add_run().add_picture(str(img_path), width=Inches(width_in))

    p_cap = doc.add_paragraph()
    p_cap.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p_cap.paragraph_format.space_before = Pt(0)
    p_cap.paragraph_format.space_after = Pt(4.5)
    emit_rich_runs(p_cap, caption, 8.0, SLATE, base_italic=True)


def build_paper() -> tuple[Path, Path]:
    splits = jload("v4_splits_report.json")
    prim = jload("metrics/primary_benchmark.json")
    dos = jload("metrics/dos_cross_dataset.json")
    oper = jload("metrics/operational_prevalence.json")
    psri = jload("metrics/psri_loco_validation.json")
    stats = jload("metrics/v4_statistics_and_shift.json")
    cal = jload("calibration/v4_calibration_adaptation.json")
    ab = jload("ablation/unit_cleaning_dedup.json")
    fa = jload("ablation/v5_forensic_ablations.json")

    psri_mb = psri["model_cohort_benchmark"]
    psri_db = psri["dedup_5core_cohort_benchmark"]
    unseen_hk = psri["unseen_hikari_lab_holdout"]
    pol = cal["policy_portfolio_summary"]
    pol_fa = fa["a1_adaptation_decomposition"]["portfolio_summary"]
    a3_all = fa["a3_lotdo_and_psri_diagnostics"]["lotdo_and_subset_auroc"]
    ton_u = fa["a2_ton_uint32_unwrap"]

    hk_svm_5 = prim["results"]["hikari_21_to_22_longitudinal"]["5_core"]["svm"]["mcc"]["mean"]
    hk_svm_11 = prim["results"]["hikari_21_to_22_longitudinal"]["11_si"]["svm"]["mcc"]["mean"]
    lodo_hk_xgb = prim["results"]["lodo_to_hikari21"]["5_core"]["xgboost"]["mcc"]["mean"]
    pf_d = a3_all["dedup_cohorts_28"]["psri_pf_nor"]
    pf_p = a3_all["pooled_351"]["psri_pf_nor"]
    pf_hk = a3_all["unseen_hikari_72"]["psri_pf_nor"]

    doc = configure_doc("PhantomTrace: Unlabeled Shift-Risk Prediction, Cluster Auditing, and Inductive Domain Adaptation")

    # --- TITLE & AUTHOR HEADER ---
    pt = doc.add_paragraph()
    pt.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pt.paragraph_format.space_before = Pt(1)
    pt.paragraph_format.space_after = Pt(4)
    rt = pt.add_run(
        "PhantomTrace: Unlabeled Shift-Risk Prediction, Cluster-Aware Auditing, and Inductive Domain Adaptation for Network Intrusion Detection"
    )
    rt.font.name = FONT_NAME
    rt.font.size = Pt(13.8)
    rt.font.bold = True
    rt.font.color.rgb = NAVY

    pa = doc.add_paragraph()
    pa.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pa.paragraph_format.space_after = Pt(1)
    ra = pa.add_run("Rachappa R. Janakatti")
    ra.font.name = FONT_NAME
    ra.font.size = Pt(10.2)
    ra.font.bold = True
    ra.font.color.rgb = DARK

    paf = doc.add_paragraph()
    paf.alignment = WD_ALIGN_PARAGRAPH.CENTER
    paf.paragraph_format.space_after = Pt(5)
    raf = paf.add_run(
        "Department of Computer Science and Engineering, BMS College of Engineering, Bengaluru, Karnataka, India\n"
        "Corresponding author email: rr.rachappajanakatti@gmail.com"
    )
    raf.font.name = FONT_NAME
    raf.font.size = Pt(8.4)
    raf.font.italic = True
    raf.font.color.rgb = SLATE

    # --- ABSTRACT (Strictly 200-240 words, clean academic narrative, zero code leaks) ---
    add_heading(doc, "Abstract", level=1)
    abstract_text = (
        f"Machine learning network intrusion detection systems (NIDS) routinely achieve high accuracy on random intra-corpus splits yet fail silently on unseen enterprise, campus, IoT, and encrypted networks. "
        f"Security operators still lack a strictly label-free diagnostic that anticipates failure before target labels exist and safely governs domain adaptation. "
        f"We present PhantomTrace, a 28-cohort benchmark unifying six public releases across four capture laboratories: Cleaned and Raw CIC-IDS-2017, CSE-CIC-IDS2018, UNSW-NB15, NF-ToN-IoT-v2, and encrypted Zeek HIKARI-2021/2022 captures. "
        f"We evaluate nine model families across ten seeds under standardized International System units. "
        f"Intra-ecosystem HIKARI-2021→2022 temporal drift stays learnable when full 11-feature native telemetry remains intact, lifting Support Vector Machine Matthews Correlation Coefficient (MCC) from {hk_svm_5:+.4f} to {hk_svm_11:+.4f}. "
        f"Conversely, zero-imputing absent cross-exporter flags triggers collapse, and four-corpus pooling fails zero-shot on HIKARI-2021 (XGBoost MCC {lodo_hk_xgb:+.4f}). "
        f"Exporter forensics further expose a NetFlow unsigned duration wraparound defect and extreme source-IP skew ($N_{{eff}}$ = {splits['host_wise']['test']['cluster_stats']['kish_n_eff']:.2f}) masking ninefold false-positive surges. "
        f"Removing prior-sensitive support rates yields Prior-Free $PSRI_{{PF}}$, reaching {pf_d['auroc']:.4f} AUROC across 28 deduplicated directions and {pf_hk['auroc']:.4f} AUROC on unseen HIKARI. "
        f"Finally, blind quantile matching across 60 adaptation cells inflicts 45/60 alert floods, whereas Prior-Free gating paired with alignment-only CORAL lowers false-positive rates to {pol_fa['psri_pf_coral_only']['accepted_mean_fpr']:.4f} (+{pol_fa['psri_pf_coral_only']['accepted_mean_mcc']:.4f} MCC) and cuts catastrophic failures from 68.8% to 22.2%."
    )
    add_body(doc, abstract_text)

    # --- RESEARCH HIGHLIGHTS (Strictly 5 bullets, each <= 85 characters incl. spaces) ---
    add_heading(doc, "Research Highlights", level=2)
    highlights = [
        "Unified 28-cohort SI benchmark spans 6 public releases and 4 capture laboratories.",
        "Bidirectional schema law contrasts cross-lab collapse with 11-SI HIKARI rescue.",
        "NetFlow wraparound and host IP skew uncover hidden ninefold false-alarm surges.",
        "Prior-free PSRI achieves 0.9688 direction AUROC and 0.7127 on unseen HIKARI.",
        "Prior-free gating with CORAL cuts severe deployment failures from 68.8% to 22.2%.",
    ]
    for h in highlights:
        assert len(h) <= 85, f"Highlight exceeds 85 chars ({len(h)}): {h}"
        add_bullet(doc, "", h)

    add_body(
        doc,
        "Network intrusion detection; Domain generalization; Dataset shift risk; Encrypted traffic drift; Stratified cluster bootstrap; Inductive domain adaptation; Selective abstention.",
        bold_prefix="Keywords: ",
    )

    # --- SECTION 1 ---
    add_heading(doc, "1. Introduction and Problem Formulation", level=1)
    add_body(
        doc,
        "Machine learning-based network intrusion detection systems (NIDS) routinely achieve F1 and ROC-AUC scores above 0.99 on random within-corpus partitions [1, 2]. When deployed across unseen organizations, packet exporters, host topologies, or multi-month intervals, however, models suffer severe degradation [3, 4]. Methodological audits trace this transfer gap to sampling bias, temporal leakage, metadata shortcuts, unit mismatches, duplicate memorization, and base-rate neglect [5, 6, 7].",
    )
    add_body(
        doc,
        "Despite widespread agreement that cross-dataset validation is mandatory, operators deploying a trained NIDS on a new network still lack clear decision guidance prior to labeling attacks. Four structural confounders complicate deployment. First, unit heterogeneity and exporter asymmetries—spanning microsecond CICFlowMeter clocks, millisecond UNSW intervals, NetFlow sub-millisecond truncation, and Timedelta formatting changes across HIKARI releases [39]—create silent feature gaps. Second, extreme source-IP skew and duplicate repetition distort flow-level uncertainty [8]. Third, unsupervised domain adaptors such as CORAL [23], Sinkhorn Optimal Transport [25], and Domain-Adversarial Neural Networks (DANN [24]) can repair aligned features yet trigger catastrophic alert floods under incompatible exporters or class-prior shifts. Fourth, pre-deployment risk estimators require strict Leave-One-Target-Domain-Out validation on unseen laboratories rather than circular meta-fitting.",
    )
    add_body(
        doc,
        "We present PhantomTrace, a reproducible cross-ecosystem, longitudinal, and adaptation-auditing benchmark spanning six public releases across five corpus suites and four laboratories: Cleaned and Raw CIC-IDS-2017 [9], CSE-CIC-IDS2018 [1], UNSW-NB15 [10], NF-ToN-IoT-v2 [11], and Keio University HIKARI-2021/2022 captures [39]. Public release CIC-IoT-2023 [12] is excluded from the present empirical scope due to dataset acquisition and storage constraints and is reserved for external follow-up validation. Five research questions structure this study:",
    )
    add_bullet(doc, "RQ1 (Cross-Ecosystem & Longitudinal Generalization): ", "How do supervised and anomaly-based NIDS behave across temporal, IP-balanced, cross-exporter, LODO, and 1-year encrypted drift regimes, and how does schema completeness (5-core vs. 11-SI) govern transferability?")
    add_bullet(doc, "RQ2 (Exporter Forensics & Cluster-Aware Auditing): ", "How do exporter timing defects, duplicate flows, and source-IP skew distort NIDS metrics, and how do stratified IP-cluster inference and split-host tests correct them?")
    add_bullet(doc, "RQ3 (Label-Free Shift-Risk Prediction): ", "Can a strictly unlabeled, prior-free shift-risk index predict cross-domain failure prior to label acquisition across unseen laboratories?")
    add_bullet(doc, "RQ4 (Safe Inductive Domain Adaptation): ", "How do geometric CORAL alignment and quantile-threshold shifting independently shape adaptation safety, and can risk-gated adaptation suppress catastrophic alert floods?")
    add_bullet(doc, "RQ5 (Operational SOC Utility): ", "How do realistic low base rates (0.1%–10%) translate benchmark discrimination into security operations center (SOC) alert volumes?")

    add_body(doc, "Across 28 cohorts, 9 model families, 10 seeds, 20 prevalence-resampling draws, and 10 target-isolated adaptation scenarios, PhantomTrace makes six contributions:")
    add_bullet(doc, "Multi-Ecosystem SI Benchmark & Exporter Forensics: ", "Unifies 20 Reconnaissance/temporal/host/LODO and 8 DoS/DDoS cohorts under standardized seconds and seconds-squared units. Ingestion audits resolve HIKARI-2022 Timedelta strings and expose a previously unreported NF-ToN-IoT-v2 unsigned 32-bit wraparound defect.")
    add_bullet(doc, "Bidirectional Schema-Completeness Principle: ", "Shows when minimal shared support (5-core) prevents zero-imputed collapse across different exporters versus when retaining native 11-SI flags rescues 1-year encrypted TLS drift.")
    add_bullet(doc, "Stratified Cluster Inference & Split Host Power Audit: ", "Replaces degenerate unstratified resampling with class-stratified IP-cluster bootstraps and separates high-power benign-IP false-positive tests from scanner-sparse recall tests.")
    add_bullet(doc, "6-Fold LOTDO & Prior-Free PSRI Validation: ", "Evaluates unlabeled four-axis risk prediction across 28 deduplicated directions and six target holdouts, diagnosing HIKARI prior-rate sensitivity and deriving Prior-Free $PSRI_{PF}$.")
    add_bullet(doc, "Causal Adaptation Decomposition & Portfolio Safety: ", "Isolates CORAL covariance alignment from forced source-prior quantile matching (+Q), proving Prior-Free gating paired with alignment-only CORAL cuts catastrophic failures nearly threefold.")
    add_bullet(doc, "Operational SOC Alert & Overlap Forensics: ", "Quantifies alert volume per 10,000 flows at 0.1%–10% prevalence alongside Precision@1000, calibration error, 2×2 duplicate-vs-prevalence counterfactuals, and feature attribution drift.")

    add_body(
        doc,
        "Roadmap: Section 2 synthesizes prior cross-dataset, shift-detection, and domain-adaptation literature. Section 3 details canonical feature mapping, exporter defects, and 28-cohort construction, while Section 4 formalizes PSRI and its gating policy. Section 5 specifies locked models and statistical tests, Sections 6 and 7 answer RQ1–RQ5, Section 8 discusses literature comparisons, deployment playbooks, validity threats, and reproducibility, and Section 9 concludes. Complete hyperparameter tables, isolated cohort splits, and full per-cell sweeps appear in Online Supplementary Material (Tables S1–S13).",
    )

    # --- SECTION 2 (Strictly 700-900 words prose, synthesized thematically) ---
    add_heading(doc, "2. Related Work and Comparative Positioning", level=1)
    add_heading(doc, "2.1 Cross-Dataset NIDS Generalization and Methodological Pitfalls", level=2)
    add_body(
        doc,
        "Sommer and Paxson first warned that closed-world evaluation assumptions poorly reflect operational enterprise networks [3]. Subsequent cross-corpus benchmarks spanning CIC-IDS-2017 [1], UNSW-NB15 [10], and NF-ToN-IoT-v2 [11] confirmed severe out-of-distribution drops for both supervised learners and anomaly detectors. Apruzzese et al. [4] and Verkerken et al. [40] showed that models attaining high intra-dataset validation scores collapse completely across distinct enterprise captures. Catillo et al. [13, 19] extended this finding across CIC-IDS-2017 and cyber-physical autoencoders, while Layeghy and Portmann [17] and Cantone et al. [18] exposed acute sensitivity to exporter-specific covariate distributions. Critically, packet exporters vary sharply in semantic fidelity: IXIA synthetic flow records in UNSW-NB15 omit per-flow TCP flag counts tracked by CICFlowMeter [1, 10], leaving aligned benchmarks vulnerable to hidden column sparsity.",
    )
    add_body(
        doc,
        "Parallel forensic studies trace cross-dataset failures directly to benchmark construction flaws rather than genuine behavioral shift. D'hooge et al. [14] demonstrated how transport metadata leakage lets classifiers memorize capture infrastructure instead of attack dynamics. Engelen et al. [9] uncovered stateful flow-termination and labeling errors inside CICFlowMeter and distributed Cleaned CIC-IDS-2017, while Flood et al. [7] cataloged structural design smells across public packet traces. Broad methodological critiques by Arp et al. [5], Pendlebury et al. [6] via the TESSERACT framework, and Apruzzese et al. [15] formalized temporal leakage, spatial sampling distortion, duplicate memorization, and base-rate fallacy. To curb exporter divergence, Sarhan et al. [11, 16] promoted uniform NetFlow v9 attributes, while Ferriyan et al. [39] introduced HIKARI-2021 and HIKARI-2022 combining production campus flows with encrypted TLS attacks. Yet schema unification alone retains subtle timing defects, string-formatting inconsistencies, and extreme source-IP volume skew requiring Kish effective sample size correction [8].",
    )

    add_heading(doc, "2.2 Distribution Shift Detection, Calibration Uncertainty, and Open-World NIDS", level=2)
    add_body(
        doc,
        "Predicting deployment degradation before ground-truth attack labels arrive bridges statistical shift testing and open-world security monitoring. Nonparametric two-sample tests including Kernel Maximum Mean Discrepancy (MMD) [27] and Black-Box Shift Detection via source classifier logits (Rabanser et al. [28]) quantify marginal divergence cleanly yet conflate benign class-prior fluctuations with decision-boundary breakdown. In malware and intrusion detection, Transcendent [21] computes conformal non-conformity p-values to reject uncertain samples under concept drift, whereas CADE [22] leverages contrastive autoencoders to flag and explain anomalous test inputs. Extending normality monitoring directly to flow NIDS, OWAD [42] recalibrates open-world normality scores prior to model updates, while Tserenkhuu et al. [20] and Soltani et al. [37] integrate XAI-constrained feature selection and adaptive deep detectors. However, existing rejection monitors generally assume consistent exporter feature support and lack rigorous unseen-laboratory cross-domain validation.",
    )
    add_body(
        doc,
        "Shift rejection also intersects directly with probabilistic reliability. Ovadia et al. [29] demonstrated across vision and tabular benchmarks that predicted confidence degrades precipitously under dataset shift even when ROC-AUC ranking stays high, reinforcing classical Brier calibration [36], Platt logistic scaling [45], and isotonic calibration [31]. Although Geifman and El-Yaniv [41] established formal selective risk-coverage trade-offs, NIDS evaluations seldom measure selective utility alongside calibration error under deduplicated McNemar [32], Holm–Bonferroni [33], and cluster-stratified Wilcoxon tests [46].",
    )

    add_heading(doc, "2.3 Unsupervised and Inductive Domain Adaptation in Security", level=2)
    add_body(
        doc,
        "When labeled target attacks are unavailable, unsupervised domain adaptation aligns source and target feature spaces before inference. Second-order Covariance Alignment (Deep CORAL [23]), gradient-reversed Domain-Adversarial Neural Networks (DANN [24]), and Sinkhorn Optimal Transport [25] reduce marginal covariate discrepancy without touching target labels, whereas Saerens et al. [26] adjust posterior operating cutoffs strictly for prior probability shift. Across intrusion detection benchmarks implemented in modern toolkits [38], practitioners commonly combine linear and neural models with gradient-boosted ensembles—Random Forests [2], XGBoost [34], LightGBM [43], CatBoost [44]—and unsupervised Isolation Forests [35] or tabular FT-Transformers [30]. Crucially, prior adaptation studies rarely separate geometric alignment from quantile-based alert matching or prevent indiscriminate adaptation from triggering massive false-positive cascades.",
    )

    add_heading(doc, "Synthesis of the Research Gap", level=2)
    add_body(
        doc,
        "Together, five gaps motivate PhantomTrace: (1) raw exporter timing wraparounds and parsing mismatches remain confounded with true traffic drift; (2) canonical feature sets are adopted without specifying when common support outperforms imputed full schemas; (3) statistical intervals neglect extreme IP concentration; (4) shift-risk scores lack multi-laboratory Leave-One-Target-Domain-Out auditing and over-trigger under prior shift; and (5) unsupervised adaptors overlook alert floods generated by blind quantile thresholding. Table 1 positions PhantomTrace against this literature.",
    )

    lit_headers = ["Study", "Focus / Method", "Corpora / Scope", "Key Limitation", "PhantomTrace Advancement"]
    lit_rows = [
        ["Sommer & Paxson [3]", "Closed-world ML critique", "Conceptual enterprise IDS", "No quantitative cross-corpus benchmark", "Operationalizes 28 cohorts & SOC alert audits"],
        ["Pendlebury et al. [6]", "TESSERACT space-time metrics", "Malware binaries (time decay)", "Malware domain; no NetFlow exporter shift", "Ports chronological + 0-IP overlap & cluster Neff"],
        ["Engelen et al. [9]", "Repaired CICFlowMeter (Cleaned)", "CIC-IDS-2017 audit", "Single-dataset cleaning scope", "Pairs Raw vs Cleaned in 2×2 counterfactuals"],
        ["Ferriyan et al. [39]", "HIKARI encrypted Zeek corpus", "HIKARI-2021/2022 campus", "Intra-lab splits; Timedelta parsing trap", "Standardizes SI units + cross-lab LOTDO"],
        ["CADE [22] / Transcendent [21]", "Contrastive drift & rejection", "Malware & single-lab NIDS", "Assumes shared space; no exporter gap score", "Quantifies exporter schema gaps, units & transfer"],
        ["OWAD [42]", "Open-world normality shift", "Unsupervised anomaly NIDS", "Focuses on normality drift; no CORAL/+Q split", "Tests 9 models × 10 policies across 60 cells"],
        ["Verkerken [40] / CPS-GUARD [19]", "Unsupervised / AE cross-NIDS", "CIC17/18, ToN-IoT, CPS", "No cluster CIs, pre-test risk score, or gating", "Compares AE/IF vs 7 supervised models + OT/DANN"],
        ["Arp et al. [5]", "10 ML security pitfalls", "Cross-domain malware/NIDS", "Taxonomy only; no automated pre-test score", "Encodes unlabeled PSRI LOTDO & selective AUSUC"],
        ["Sarhan et al. [16]", "Standardized NetFlow schema", "UNSW, ToN-IoT, BoT, CIC18", "Retains ToN timing artifacts; no adaptors", "Uncovers ToN 93.1% zeros + uint32 wraparound"],
        ["Apruzzese et al. [4, 15]", "Cross-evaluation & pragmatic SoK", "CIC17, UNSW, enterprise logs", "Limited shift-risk scoring or gated adaptation", "Benchmarks Prior-Free PSRI vs MMD portfolio"],
        ["Catillo [13] / Layeghy [17]", "Cross-scenario / SHAP transfer", "CIC17, UNSW, ToN-IoT", "No multi-seed GBDTs, adaptation, or cluster CIs", "9 models × 10 seeds, CORAL/+Q decomp., LOTDO"],
        ["Cantone et al. [18]", "Cross-dataset ML generalization", "CIC17/18, UNSW, LycoS", "No stratified cluster CIs or split host Wilcoxon", "Adds benign/attack IP Wilcoxon & stratified CIs"],
        ["Flood et al. [7]", "Bad design smells in NIDS", "CIC17/18, benchmark PCAPs", "Diagnostic critique without risk index/gating", "Unifies PSRI LOTDO + HIKARI + DoS + ToN unwrap"],
        ["Rabanser [28] / Ovadia [29]", "Shift detection & shifted ECE", "Vision/tabular shifts", "Unvalidated on zero-inflated skewed NIDS clusters", "6-fold LOTDO & 28-dir audit vs MMD/KS + ECE"],
    ]
    add_table(
        doc,
        "Table 1. Literature positioning matrix comparing PhantomTrace against prior cross-dataset, drift-detection, and dataset-audit studies.",
        lit_headers,
        lit_rows,
        col_widths=[1.18, 1.34, 1.16, 1.50, 1.65],
        font_size=6.5,
    )

    # --- SECTION 3 ---
    add_heading(doc, "3. Dataset Ecology, SI Feature Mapping, and 28-Cohort Construction", level=1)
    add_body(
        doc,
        "PhantomTrace ingests six public benchmark releases spanning five corpus families across four capture laboratories: (1) Cleaned CIC-IDS-2017 [9] spanning Thursday working hours and Friday afternoon scans/DDoS, alongside Raw CIC-IDS-2017 strictly for cleaning counterfactuals; (2) CSE-CIC-IDS2018 AWS CICFlowMeter captures (Infiltration and DoS) [1]; (3) UNSW-NB15 CSV partitions generated via IXIA PerfectStorm [10]; (4) NF-ToN-IoT-v2 NetFlow v9 Parquet captures retaining source IPv4 addresses [11]; and (5) Keio University HIKARI-2021 (555,278 flows, including 23,388 Probing and 14,308 Bruteforce/CryptoMiner flows) and HIKARI-2022 (226,328 flows across 5,744 zero-overlap IPs after removing 59 source IPs present in 2021) [39], evaluated explicitly as temporal releases within one ecosystem rather than separate laboratories. Release CIC-IoT-2023 [12] is excluded from the present empirical scope due to acquisition and storage constraints and reserved for follow-up external validation.",
    )

    add_heading(doc, "3.1 Canonical SI Feature Mapping and Exporter Asymmetry Forensics", level=2)
    add_body(
        doc,
        "Every ingested feature is normalized into International System (SI) seconds and seconds squared (Table 2). Packet-rate invariant checks uncovered three exporter defects across public corpora. First, across 2,523,408 NF-ToN-IoT-v2 rows, exported millisecond durations show 93.1% exact zeros on scanning flows (91.9% benign, 99.2% DoS, 27.3% DDoS). Every remaining non-zero duration sits in [4,175,393, 4,294,966] ms with zero flows in (0, 4,175,392] ms. That range matches an unsigned 32-bit wraparound (4,294,967 − true duration ms) within ±1 ms for 87.3% of benign and 99.4% of DDoS non-zero rows (Section 7.3). Second, HIKARI-2021 stores flow duration as float seconds, whereas HIKARI-2022 uses Timedelta strings; naive numeric coercion causes total missingness unless parsed via timedelta resolution (87.5% positive). Third, both HIKARI releases export inter-arrival means and deviations in microseconds, requiring $10^{-6}$ and $10^{-12}$ scaling.",
    )

    sch_headers = ["Canonical SI Feature", "5c", "CIC-IDS-2017 (SI)", "CSE-CIC-IDS2018", "UNSW-NB15 (SI)", "NF-ToN-IoT-v2", "HIKARI-21 / 22 (SI)"]
    sch_rows = [
        ["Flow duration", "Y", "Dur × 10⁻⁶", "Dur × 10⁻⁶", "dur [s] (97.5%)", "DurMS×10⁻³ (6.9% wrap; 93.1% 0)", "s / td (92.3/87.5%)"],
        ["Flow packet count", "Y", "Fwd+Bwd Pkts", "Fwd+Bwd Pkts", "Src+Dst Pkts (100%)", "IN+OUT Pkts (100%)", "fwd+bwd (100/100%)"],
        ["Flow byte volume", "Y", "TotLen F+B (62.2%)", "TotLen F+B (69.4%)", "Src+Dst B (100%)", "IN+OUT B (100%)", "fwd+bwd (88.0/41.1%)"],
        ["Packet size mean", "Y", "Pkt Len Mean (62.2%)", "Pkt Len Mean (69.4%)", "bytes/pkts (100%)", "bytes/pkts (100%)", "sz mean (88.0/41.1%)"],
        ["Inter-arrival mean", "Y", "IAT Mean × 10⁻⁶", "IAT Mean × 10⁻⁶", ".5(s+d)×10⁻³ (99.7)", "dur/pkts (6.9%)", "iat avg×10⁻⁶ (92.3/88)"],
        ["Packet size variance", "N", "Pkt Len Var (59.9%)", "Pkt Len Var (68.2%)", "0.0 (absent)", "0.0 (absent)", "sz std² (80.7/33.9%)"],
        ["Inter-arrival variance", "N", "(IAT Std×10⁻⁶)²", "(IAT Std×10⁻⁶)²", "0.0 (absent)", "0.0 (absent)", "(iat std×10⁻⁶)² (75/73)"],
        ["FIN flag ratio", "N", "FIN/pkts (18.6%)", "FIN/pkts (0.6%)", "0.0 (absent)", "0.0 (bitmask)", "FIN/pkts (54.3/64.7%)"],
        ["SYN flag ratio", "N", "SYN/pkts (55.3%)", "SYN/pkts (6.5%)", "state SYN (0%)", "0.0 (bitmask)", "SYN/pkts (66.1/91.7%)"],
        ["RST flag ratio", "N", "RST/pkts (40.8%)", "RST/pkts (19.9%)", "state RST (0.05%)", "0.0 (bitmask)", "RST/pkts (54.9/18.1%)"],
        ["ACK flag ratio", "N", "ACK/pkts (57.7%)", "ACK/pkts (20.7%)", "0.0 (absent)", "0.0 (bitmask)", "ACK/pkts (63.6/80.4%)"],
    ]
    add_table(
        doc,
        "Table 2. Canonical SI feature definitions separating five common-support core features (5-core, marked Y) from the full 11-SI schema, with observed non-zero rates across all five corpora.",
        sch_headers,
        sch_rows,
        col_widths=[1.08, 0.28, 1.06, 1.04, 1.10, 1.07, 1.20],
        font_size=6.2,
    )

    add_heading(doc, "3.2 Complete 28-Cohort Leakage-Audited Split Topology", level=2)
    add_body(
        doc,
        "We partition the five corpus suites into 28 deterministic Parquet cohorts (Table 3, Figure 1). Fourteen core cohorts test Reconnaissance, temporal, IP-balanced, cross-exporter, and Leave-One-Dataset-Out (LODO) splits, while eight cohorts mirror DoS/DDoS transfers. Six HIKARI cohorts capture 1-year encrypted drift (HIKARI-21→22 over 226,328 IP-disjoint flows spanning Bruteforce, Bruteforce-XML, and CryptoMiner at 5.90% prevalence) alongside Probing transfer and four-corpus pooling. Compact labels denote five common-support features (5-core) versus full 11-SI telemetry. UNSW-NB15 Reconnaissance, CIC PortScan, and HIKARI Probing represent distinct scanning sub-distributions analyzed under unified labels.",
    )

    sp_headers = ["Cohort", "Train N (π)", "Val N (π)", "Test N (π)", "Dup% (Tr/Te; Te∈Tr)", "Kish Neff (IPs)", "AllPos F1", "Isolation / Gap"]
    sp_rows = []
    ov_map = fa["a3_lotdo_and_psri_diagnostics"]["split_duplicate_overlap_28"]
    iso_map = {
        "time_wise": "15.93h gap; 15 IPs ovlp",
        "time_wise_ip_disjoint": "0 IP ovlp (8/8/13 IPs)",
        "dos_time_wise": "Wed→Fri gap (CIC DoS)",
        "host_wise": "0 IP ovlp (37/32/110 IPs)",
        "host_wise_balanced": "0 IP ovlp (1243/487/1198)",
        "dos_host_wise_balanced": "0 IP ovlp (1261/338/1196)",
        "hikari_21_to_22_longitudinal": "~12 mo; 0 IP (5,744)",
        "lodo_to_hikari21": "LODO (4→Keio)",
    }
    for cname, s in splits.items():
        tr, va, te = s["train"], s["val"], s["test"]
        cs = te.get("cluster_stats")
        neff = f"{cs['kish_n_eff']:.2f} ({cs['n_clusters']})" if cs else "N/A (no IP)"
        iso = iso_map.get(cname, "LODO (3→1)" if cname.startswith("lodo") else ("Cross-lab (Keio)" if "hikari" in cname else "Cross-corpus"))
        allpos = prim["all_positive_reference"].get(cname) or dos["all_positive_reference"].get(cname) or {}
        ap_f1 = allpos.get("f1", 2 * te["prevalence"] / (1 + te["prevalence"]))
        ov_p = ov_map[cname]["test_in_train_exact_overlap_pct_5core"] if cname in ov_map else 0.0
        sp_rows.append([
            disp_cohort(cname),
            f"{tr['total']:,} ({tr['prevalence']:.3f})",
            f"{va['total']:,} ({va['prevalence']:.3f})",
            f"{te['total']:,} ({te['prevalence']:.3f})",
            f"{tr['dup_pct_11']:.0f}/{te['dup_pct_11']:.0f} ({ov_p:.1f}%)",
            neff,
            f"{ap_f1:.4f}",
            iso,
        ])
    add_table(
        doc,
        "Table 3. Complete 28-cohort split inventory reporting class prevalence (π), exact 11-SI duplicate percentages (Train/Test), 5-core test-in-train overlap (Te∈Tr%), Kish effective IP sample size ($N_{eff}$), all-positive F1 baseline, and isolation topology.",
        sp_headers,
        sp_rows,
        col_widths=[1.10, 0.82, 0.80, 0.87, 0.94, 0.78, 0.52, 1.00],
        font_size=6.1,
        right_align_cols={6},
    )

    add_figure(
        doc,
        FIGS / "fig1_architecture.png",
        "Figure 1. End-to-end PhantomTrace pipeline connecting five SI-standardized suites (six releases, 28 cohorts), nine model families across 10 seeds, label-free PSRI shift profiling, target-isolated domain adaptation with three gating outcomes, and stratified cluster auditing.",
        width_in=6.25,
    )

    # --- SECTION 4 (First-principles derivation of Prior-Free PSRI_PF + math symbols) ---
    add_heading(doc, "4. PhantomTrace Shift-Risk Index (PSRI) and Policy Gating Formulation", level=1)
    add_body(
        doc,
        "A pre-deployment shift-risk estimator must consume zero target labels, remain invariant to unit-scaling disparities, and separate true covariate breakdown from benign repetition or base-rate fluctuations. Given subsampled source traffic ($D_{S}$ ≤ 15,000 flows) and unlabeled target flows ($D_{T}^{unlabeled}$ in offline profiling; strictly the adaptation partition $D_{T}^{adapt}$ during gating while $D_{T}^{eval}$ stays held out), PSRI aggregates four axes:",
    )
    add_bullet(
        doc,
        "Axis A — Schema Constant Collapse & Prior-Free Formulation ($r_{schema}$, $r_{supp}$, $r_{axis-A}$): ",
        "Over $d$ features with equal weights $w_{j} = 1/d$, unilateral variance collapse $r_{schema} = ∑_{j} w_{j} · 1[(σ_{S,j} < 10^{-9} ∧ σ_{T,j} ≥ 10^{-9}) ∨ (σ_{S,j} ≥ 10^{-9} ∧ σ_{T,j} < 10^{-9})]$ detects zero-imputed channels. Baseline telemetry drift $r_{supp} = ∑_{j} w_{j} · |mean(X_{S,j} ≠ 0) − mean(X_{T,j} ≠ 0)|$ sets $r_{axis-A} = max(r_{schema}, r_{supp})$ in $PSRI_{Orig}$. First principles reveal why $r_{supp}$ fails under prior shift: when an intact exporter satisfies $P_{S}(X | Y) ≈ P_{T}(X | Y)$ and classes differ in occupancy by $|z\u0304_{1,j} − z\u0304_{0,j}| > 0$, changing prevalence ($π_{S} → π_{T}$) induces $r_{supp} = ∑_{j} w_{j} |(π_{S} − π_{T})(z\u0304_{1,j} − z\u0304_{0,j})| > 0$ despite unchanged decision boundaries. By contrast, $r_{schema}$ remains prior-invariant whenever both classes retain positive variance. We therefore define Prior-Free $PSRI_{PF}$ from $r_{schema}$ alone, noting this refinement emerged while diagnosing HIKARI false alarms and requires untouched external confirmation.",
    )
    add_bullet(
        doc,
        "Axis B — Scale-Free Bounded ECDF Shift & OOD Tail Exceedance ($r_{W1}$, $r_{OOD}$, $r_{cov}$): ",
        "Source-ECDF rank mapping produces $u_{S,j} = F_{S,j}(X_{S,j})$ and $u_{T,j} = F_{S,j}(X_{T,j}) ∈ [0, 1]$, avoiding z-score explosions under near-zero source variance. Marginal Wasserstein shift is $r_{W1} = ∑_{j} w_{j} · min(1, 2 · W_{1}(u_{S,j}, u_{T,j}))$, while tail exceedance is $r_{OOD} = ∑_{j} w_{j} · mean(1[X_{T,j} < Q_{0.01}(X_{S,j}) ∨ X_{T,j} > Q_{0.99}(X_{S,j})])$. Rank-correlation divergence $r_{cov} = min(1, ||Corr(R_{S}) − Corr(R_{T})||_{F} / (d + 10^{-12}))$ stays small empirically (mean 0.0229, max 0.0560) and tracks $r_{W1}$ ($ρ$ = 0.720), so it stays reserved as a covariate:",
    )
    add_equation(doc, "$PSRI_{Orig}$ = 1 − (1 − $r_{axis-A}$) · (1 − $r_{W1}$) · (1 − $r_{OOD}$)", "(1a)")
    add_equation(doc, "$PSRI_{PF}$ = 1 − (1 − $r_{schema}$) · (1 − $r_{W1}$) · (1 − $r_{OOD}$)", "(1b)")
    add_bullet(
        doc,
        "Axis C — Evaluation Fragility Flag ($r_{dup}$, $r_{clust}$, $N_{eff}$): ",
        "Diagnostic only (excluded from Eqs. 1–2): duplicate fraction $r_{dup} = 1 − (N_{unique} / N_{target})$ and host skew $r_{clust} = 1 − (N_{eff} / C)$ using Kish $N_{eff} = (∑ n_{c})^{2} / ∑ n_{c}^{2}$ [8], summarized as $r_{fragility} = max(r_{dup}, r_{clust})$.",
    )
    add_bullet(
        doc,
        "Axis D — Black-Box Confidence & Score Shift ($r_{score-W1}$): ",
        "Measures $r_{score-W1} = W_{1}(p_{val}, p_{target})$ between source validation and target probabilities alongside $ΔPPR = π\u0302_{T} − π\u0302_{S}$ and extreme low-tail saturation $P(p_{target} < 10^{-6})$, yielding:",
    )
    add_equation(doc, "$PSRI_{Joint}$ = 1 − (1 − $PSRI_{Orig}$) · (1 − $r_{score-W1}$)", "(2)")
    add_body(
        doc,
        "Closed-Loop Gating Policy & Three-Outcome Controller: On unlabeled adaptation traffic ($D_{T}^{adapt}$), a four-branch rule outputs three execution actions. It abstains when $PSRI ≥ 0.85$ (or under baseline $PSRI_{Orig}$ when $r_{supp} ≥ 0.30$), adapts via masking when $r_{schema} ≥ 0.25$ or unsupervised alignment otherwise (both executing as adaptation on 5-core where $r_{schema} = 0$), and deploys directly when $PSRI < 0.25$ and $|ΔPPR| < 0.20$. We benchmark original PSRI gating against scalar RBF-MMD gating (adapting with CORAL+Q when $MMD ≥ 0.35$) plus three prior-free policies: Prior-Free gating with quantile matching (+Q), Prior-Free gating with alignment-only CORAL (PSRI-PF + CORAL), and two-action deploy-or-abstain ($PSRI_{PF} ≥ 0.85$ or $r_{OOD} ≥ 0.35$).",
    )

    # --- SECTION 5 (Deterministic SVM & Single Adapt Split justification, no file paths) ---
    add_heading(doc, "5. Experimental Protocol, Locked Models, Adaptation, and Statistical Inference", level=1)
    add_body(
        doc,
        "All benchmark evaluations run from one locked hyperparameter and seed specification (Online Supplementary Tables S1–S3) across 10 random seeds (42, 7, 13, 99, 2024, 101, 202, 303, 404, 505) via scikit-learn [38], XGBoost [34], LightGBM [43], CatBoost [44], and PyTorch. Evaluated families include four tree ensembles—Random Forest (100 balanced trees [2]), XGBoost (150 depth-5 trees [34]), LightGBM (200 balanced leaves [43]), and CatBoost (300 depth-6 balanced trees [44])—alongside RBF-SVM ($C = 1.0$ with L-BFGS validation Platt scaling [45]). Anomaly and neural baselines include Isolation Forest (100 trees, source-mean polarity, validation F1 cutoff [35]), benign-only Autoencoder (five-layer bottleneck, 20 Adam epochs, validation log-MSE cutoff), MLP (100 hidden units, early stopping), and FT-Transformer [30] (token dimension 24, four heads, two layers, weighted BCE). Because fixed-kernel RBF-SVM solves a deterministic convex dual problem paired with deterministic Platt scaling, it yields identical outputs per split and is fit once without pseudo-replication.",
    )
    add_body(
        doc,
        "For inductive adaptation across 10 cohorts (Section 7.1), each target test split is partitioned once via a stratified 50/50 split (seed = 42) into unlabeled adaptation inputs ($D_{T}^{adapt}$) and held-out evaluation flows ($D_{T}^{eval}$). Fixing one partition isolates learner variance across five stochastic seeds (42, 7, 13, 99, 2024), while multi-split variability is flagged in Section 8.3. Unsupervised methods—unadapted, standard, robust, quantile, CORAL, CORAL+Q (matching CORAL scores to the unlabeled $D_{T}^{adapt}$ quantile matching source positive rate), None+Q (threshold shifting alone), DANN [24], Sinkhorn OT [25], and gated policies—access zero target labels. Offline Prior-Shift [26], Platt [45]/Isotonic [31], and Oracle thresholds serve strictly as quarantined diagnostic bounds (Table S6).",
    )
    add_body(
        doc,
        "Small attacker-IP counts ($n = 1$ in CIC-IDS-2017 PortScan) create seed-test floors ($p ≥ 0.0625$ [5]) and degenerate cluster draws. We resolve both issues through three statistical procedures. First, stratified IP-cluster bootstrapping (1,000 resamples) draws attack and benign IPs separately when attacker clusters number $≥ 2$, and draws benign IP clusters alongside attack flows otherwise. Second, split cluster Wilcoxon [46] signed-rank tests separate benign-IP FPR from attacker-IP recall across hosts with $≥ 5$ flows. Third, deduplicated Holm–Bonferroni [33] McNemar tests [32] ($α = 0.05$) pair with 1,000-bootstrap ΔAUROC intervals against MMD [27] and selective Area Under Selective-Utility Curve (AUSUC-MCC [41], mean target MCC over 25%–100% coverage) across 28 directions and six LOTDO holdouts.",
    )

    # --- SECTION 6 (RQ1-RQ3 Results, Sequential Figs 2-5, Sequential Tables 4-9) ---
    add_heading(doc, "6. Empirical Results: Generalization, Schema Laws, Cluster Audits, and PSRI LOTDO", level=1)
    add_heading(doc, "6.1 Cross-Dataset, Temporal, and Encrypted Generalization (RQ1)", level=2)
    add_body(
        doc,
        "Table 4 compiles 10-seed performance across representative 5-core cohorts (all remaining cohorts and LightGBM cells appear in Supplementary Table S4; Figure 2 visualizes all 20 Reconnaissance/External/LODO cohorts across 9 models). Within same-week CIC-IDS-2017 captures, tree ensembles and neural models generalize strongly (Time-Wise CatBoost MCC +0.9831, FT-Transformer +0.9860, FPR 0.0038–0.0094) and strengthen slightly on the IP-disjoint temporal holdout ($π = 0.5918$). Shifting 1–3 days across campus-to-cloud exporters (CIC17→CIC18) reduces supervised MCC sharply to +0.1617–+0.1988 (ROC-AUC 0.5757–0.6006, FPR 0.1592–0.2632).",
    )
    add_body(
        doc,
        "Keio HIKARI captures reveal two sharp longitudinal and cross-laboratory contrasts. Over 1 year of IP-disjoint intra-exporter encrypted drift (HIKARI-21→22, 226,328 flows at natural 5.90% prevalence), 5-core gradient boosters preserve substantial discrimination (XGBoost MCC +0.5570, LightGBM +0.5451, FPR 0.0081–0.0088), confirming temporal decay inside a single toolchain does not force total collapse. Across laboratory boundaries, however, even four-corpus Leave-One-Dataset-Out pooling (CIC17 + CIC18 + UNSW + ToN tested zero-shot on HIKARI-21) collapses completely (XGBoost MCC −0.2997, SVM −0.3107, FT-Transformer −0.3139; F1 0.0000–0.0080), while CIC18→HIKARI-21 attains noisy alignment (XGBoost +0.3540 at 40.23% FPR) and reconstruction Autoencoder detects CIC17→HIKARI-21 anomalies (+0.5167 MCC, FPR 0.4532).",
    )

    t4_headers = ["Cohort (AllPos F1)", "Model", "F1 (Mean ± SD)", "MCC", "BA", "ROC-AUC", "FPR", "ECE"]
    t4_cohorts = [
        "time_wise", "time_wise_ip_disjoint", "host_wise", "host_wise_balanced",
        "unsw_to_cic", "cic_to_unsw", "cic17_to_cic18", "unsw_to_ton",
        "lodo_to_cic17", "hikari_21_to_22_longitudinal", "cic17_to_hikari21", "cic18_to_hikari21", "lodo_to_hikari21",
    ]
    t4_mods = ["random_forest", "xgboost", "catboost", "svm", "isolation_forest", "mlp", "autoencoder", "ft_transformer"]
    t4_rows = []
    for c in t4_cohorts:
        ap = prim["all_positive_reference"][c]["f1"]
        for m in t4_mods:
            d = prim["results"][c]["5_core"][m]
            t4_rows.append([
                f"{disp_cohort(c)} ({ap:.3f})",
                MODEL_LABELS[m],
                fmt_pm(d["f1"]["mean"], d["f1"]["std"], det=(m == "svm")),
                f"{d['mcc']['mean']:+.4f}",
                f"{d['balanced_accuracy']['mean']:.4f}",
                f"{d['roc_auc']['mean']:.4f}",
                f"{d['fpr']['mean']:.4f}",
                f"{d['ece']['mean']:.4f}",
            ])
    add_table(
        doc,
        "Table 4. Representative 10-seed temporal, IP-balanced, cross-corpus, LODO, and encrypted HIKARI-2021/2022 performance (5-core schema; LightGBM and remaining cohorts appear in Supplementary Table S4 and Figure 2).",
        t4_headers,
        t4_rows,
        col_widths=[1.46, 1.12, 1.15, 0.58, 0.56, 0.64, 0.56, 0.56],
        font_size=6.3,
        right_align_cols={3, 4, 5, 6, 7},
    )

    add_figure(
        doc,
        FIGS / "fig2_transfer_heatmap.png",
        "Figure 2. Mean Matthews Correlation Coefficient (MCC) across all 20 Reconnaissance, Temporal/Host, HIKARI-2021/2022, Cross-Corpus, and LODO cohorts × 9 model families (5-core schema, 10 seeds; deterministic RBF-SVM fit once per cohort).",
        width_in=6.20,
    )
    add_body(
        doc,
        "Intra-exporter temporal drift stays strongly learnable on encrypted traffic (+0.5570 XGBoost MCC over 1 year), whereas four-corpus LODO pooling still collapses completely across unseen capture laboratories.",
        bold_prefix="Key Takeaway (RQ1): ",
        tint="F1F5F9",
    )

    add_heading(doc, "6.2 Bidirectional Schema-Completeness Principle and Probability Saturation (RQ1)", level=2)
    add_body(
        doc,
        "Contrasting common-support 5-core against full 11-SI features across cross-exporter and intra-exporter shifts reveals a strict bidirectional rule (Table 5, Figure 3; full results in Table S5). Across heterogeneous exporters lacking flag or variance telemetry, zero-imputing missing channels triggers catastrophic failure: on UNSW→CIC, SVM drops from +0.4733 MCC (ROC-AUC 0.9968) to −0.1085 (ROC-AUC 0.4731) while extreme MLP saturation ($p < 10^{-6}$) surges from 0.29% to 51.74%; on CIC17→CIC18, gradient boosters fall from +0.1988 to −0.0020 because CSE-CIC-IDS2018 leaves TCP flag ratios predominantly zero (Table 2). Conversely, across 1-year encrypted HIKARI-2021→2022 drift where all 11 native Zeek channels stay active, retaining 11-SI drives large gains: SVM rises +0.3493 → +0.7836 MCC (F1 0.7769, ROC-AUC 0.9855, FPR 0.0011), FT-Transformer rises +0.3091 → +0.7766, and MLP climbs +0.4159 → +0.7650 (FPR 0.0008). Crucially, 57.59% low-tail probabilities on 11-SI HIKARI-22 reflect crisp separation of the 94.1% benign majority (0.0008 FPR), whereas 53.85% low-tail probabilities on 5-core CIC17→HK21 represent false-negative attack rejection (MCC −0.2521).",
    )

    t5_headers = ["Cohort", "Model", "5-core MCC", "11-SI MCC", "ΔMCC", "5-core ROC", "11-SI ROC", "MLP % <10⁻⁶ (5c/11s)"]
    t5_rows = []
    for c in ["time_wise", "host_wise_balanced", "unsw_to_cic", "cic_to_unsw", "cic17_to_cic18", "unsw_to_ton", "hikari_21_to_22_longitudinal", "cic17_to_hikari21"]:
        sat5 = stats["probability_collapse_diagnostics"].get(c, {}).get("5_core", {}).get("frac_below_1e-6", 0.0) * 100
        sat11 = stats["probability_collapse_diagnostics"].get(c, {}).get("11_si", {}).get("frac_below_1e-6", 0.0) * 100
        sat_txt = f"{sat5:.1f}% / {sat11:.1f}%" if (sat5 or sat11) else "—"
        for m in ["random_forest", "xgboost", "svm", "isolation_forest", "mlp", "ft_transformer"]:
            d5 = prim["results"][c]["5_core"][m]
            d11 = prim["results"][c]["11_si"][m]
            dm = d11["mcc"]["mean"] - d5["mcc"]["mean"]
            t5_rows.append([
                disp_cohort(c),
                MODEL_LABELS[m],
                f"{d5['mcc']['mean']:+.4f}",
                f"{d11['mcc']['mean']:+.4f}",
                f"{dm:+.4f}",
                f"{d5['roc_auc']['mean']:.4f}",
                f"{d11['roc_auc']['mean']:.4f}",
                sat_txt if m == "mlp" else "—",
            ])
    add_table(
        doc,
        "Table 5. Schema-completeness sensitivity comparing common-support 5-core vs. full 11-SI telemetry across representative transfers (remaining cohorts in Supplementary Table S5).",
        t5_headers,
        t5_rows,
        col_widths=[1.22, 1.12, 0.72, 0.72, 0.65, 0.68, 0.68, 1.04],
        font_size=6.3,
        right_align_cols={2, 3, 4, 5, 6},
    )

    add_figure(
        doc,
        FIGS / "fig3_shift_and_saturation.png",
        "Figure 3. (a) Bounded rank-ECDF Wasserstein, OOD-tail, and support-gap shift components across key pairs (5-core); (b) Extreme low-probability tail saturation contrasting schema-induced cross-exporter collapse with benign-majority precision on 11-SI HIKARI-21→22.",
        width_in=6.20,
    )
    add_body(
        doc,
        "Retaining 11-SI telemetry rescues longitudinal generalization inside intact exporters (+0.4343 SVM MCC gain on HIKARI-21→22), whereas pruning absent columns down to 5-core prevents zero-imputed breakdown across heterogeneous exporters.",
        bold_prefix="Key Takeaway (RQ1): ",
        tint="F1F5F9",
    )

    add_heading(doc, "6.3 Host-Volume Skew, Stratified Cluster Inference, and Split Host Wilcoxon (RQ2)", level=2)
    add_body(
        doc,
        "Table 6 and Figure 4 quantify host-level uncertainty using our stratified IP-cluster bootstrap across representative cohorts (remaining cohorts in Table S8). On Time-Wise (1 attacker IP, 26 benign IPs, $N_{eff} = 5.93$) and natural NF-ToN-IoT-v2 Host-Wise ($N_{eff} = 1.07$ across 110 IPs, where one scanner IP generates 96.45% of test flows), stratified resampling eliminates zero-class draw artifacts: Time-Wise CatBoost tightens to [+0.9748, +0.9876] and Host-Wise XGBoost spans [+0.2620, +0.7717]. Capping flows per IP (Host-Bal, 1,198 zero-overlap IPs, $N_{eff} = 11.83$) compresses XGBoost interval width by 2.4× to [+0.4852, +0.6945] while exposing a ninefold false-positive surge (0.0302 → 0.2712) and 0.0000 worst-cluster scanner recall across every discriminative model. Over 5,744 zero-overlap IPs in HIKARI-21→22 ($N_{eff} = 8.52$), 5-core XGBoost spans [+0.2213, +0.7451].",
    )
    add_body(
        doc,
        "Splitting paired cluster Wilcoxon tests by host label exposes severe statistical power asymmetry invisible in pooled host tests: on HIKARI-21→22, $n = 1,628$ benign IPs yield conclusive FPR separation (RF vs. XGBoost $p = 7.08 \\times 10^{-12}$, XGBoost vs. CatBoost $p = 7.82 \\times 10^{-23}$), whereas only $n = 11$ attacker IPs produce modest recall separation ($p = 0.0625$ and $0.0156$). Likewise, Time-Wise ($n = 1$ attacker IP) and Host-Bal ($n = 6$ attacker IPs) carry zero or low attack-IP power, while deduplicating NF-ToN-IoT-v2 flows (65,755 → 1,169 Host-Wise; 4,413 → 775 Host-Bal) leaves top gradient boosters statistically indistinguishable (Holm McNemar $p_{Holm} = 0.99\\text{–}1.00$).",
    )

    t6_headers = ["Cohort (Neff)", "Model / Pair", "Stratified IP CI", "Dedup 5c CI", "Worst Rec/FPR", "Dedup χ² (p_H) | Ben-IP / Att-IP Wilc"]
    t6_rows = []
    for c in ["time_wise", "host_wise", "host_wise_balanced", "unsw_to_cic", "unsw_to_ton", "hikari_21_to_22_longitudinal", "cic17_to_hikari21"]:
        ne = stats["cluster_audits"][c]["ip_cluster_stats"]["kish_n_eff"]
        for m in ["random_forest", "xgboost", "catboost", "svm", "mlp"]:
            b = stats["bootstrap_cis_95"][c][m]["mcc_ci95"]
            db = stats["dedup_bootstrap_cis_95"][c][m]["mcc_ci95"]
            wc = stats["worst_cluster_tails"].get(c, {}).get(m, {})
            wc_s = f"{wc['worst_cluster_recall']:.2f} / {wc['worst_cluster_fpr']:.2f}" if wc else "—"
            t6_rows.append([
                f"{disp_cohort(c)} ({ne:.2f})",
                MODEL_LABELS[m],
                fmt_ci(b[0], b[1]),
                fmt_ci(db[0], db[1]),
                wc_s,
                "—",
            ])
        mc_dict = stats["dedup_mcnemar_pairwise"][c].get("5_core_dedup", {})
        hws_dict = stats.get("host_wilcoxon_split", {}).get(c, {})
        for pname, pdic in list(mc_dict.items())[:2]:
            ws = hws_dict.get(pname, {})
            wb = ws.get("benign_ip_fpr", {})
            wa = ws.get("attack_ip_recall", {})
            b_str = f"B:{wb['n_clusters']}({fmt_pval(wb.get('p_value'))})" if wb else "B:N/A"
            a_str = f"A:{wa['n_clusters']}({fmt_pval(wa.get('p_value'))})" if wa else "A:N/A"
            t6_rows.append([
                f"{disp_cohort(c)} (N={pdic['n_unique']:,})",
                pname.replace("random_forest", "RF").replace("xgboost", "XGB").replace("catboost", "CatB").replace("_vs_", " vs "),
                "—",
                "—",
                "—",
                f"{pdic['chi2']:.1f} ({fmt_pval(pdic['p_holm'])}) | {b_str}, {a_str}",
            ])
    add_table(
        doc,
        "Table 6. Stratified IP-cluster 95% bootstrap CIs, unique-flow CIs, worst-case host tails, deduplicated Holm McNemar χ², and split benign-IP (FPR) vs. attacker-IP (recall) Wilcoxon tests.",
        t6_headers,
        t6_rows,
        col_widths=[1.18, 0.96, 1.05, 1.02, 0.78, 1.84],
        font_size=6.1,
        right_align_cols={4, 5},
    )

    add_figure(
        doc,
        FIGS / "fig5_host_skew_and_cis.png",
        "Figure 4. (a) Heavy-tailed source-IP concentration in NF-ToN-IoT-v2 ($N_{eff} = 1.07$ vs. $11.83$ after per-IP capping); (b) Stratified 95% IP-cluster MCC intervals demonstrating tightened uncertainty without degenerate zero-class bootstrap draws.",
        width_in=6.20,
    )
    add_body(
        doc,
        "Extreme source-IP concentration ($N_{eff} = 1.07$) masks ninefold false-alarm surges on low-volume hosts, and split cluster Wilcoxon tests confirm benign-IP power exceeds attacker-IP recall power by over two orders of magnitude.",
        bold_prefix="Key Takeaway (RQ2): ",
        tint="F1F5F9",
    )

    add_heading(doc, "6.4 DoS and DDoS Generalization Parity (RQ1)", level=2)
    add_body(
        doc,
        "Evaluating an orthogonal volumetric attack family across 8 DoS/DDoS cohorts (Table 7; remaining cohorts in Table S4) confirms that cross-exporter degradation extends beyond scanning traffic. While DoS Time-Wise achieves +0.9945–+0.9949 MCC for gradient boosters (+0.9687 SVM, +0.9669 FT-Transformer) and DoS Host-Bal sustains +0.9150–+0.9512 MCC for tree ensembles (SVM +0.1371), cross-corpus transfers split sharply: benign-trained Isolation Forest reaches +0.9052 MCC on DoS CIC17→18 (F1 0.9455 ± 0.0946, FPR 0.0773) where every supervised model collapses (−0.0483 to +0.0369), yet Isolation Forest fails inversely inside DoS Time-Wise (−0.3959 MCC, FPR 0.6616).",
    )

    t7_headers = ["DoS Cohort (AllPos)", "Model", "F1 (Mean ± SD)", "MCC", "ROC-AUC", "FPR", "ECE"]
    t7_rows = []
    for c in ["dos_time_wise", "dos_host_wise_balanced", "dos_unsw_to_cic", "dos_cic_to_unsw", "dos_unsw_to_ton", "dos_cic17_to_cic18"]:
        ap = dos["all_positive_reference"][c]["f1"]
        for m in ["random_forest", "xgboost", "catboost", "isolation_forest", "mlp", "ft_transformer"]:
            d = dos["results"][c]["5_core"][m]
            t7_rows.append([
                f"{disp_cohort(c)} ({ap:.3f})",
                MODEL_LABELS[m],
                fmt_pm(d["f1"]["mean"], d["f1"]["std"], det=(m == "svm")),
                f"{d['mcc']['mean']:+.4f}",
                f"{d['roc_auc']['mean']:.4f}",
                f"{d['fpr']['mean']:.4f}",
                f"{d['ece']['mean']:.4f}",
            ])
    add_table(
        doc,
        "Table 7. DoS and DDoS generalization parity across temporal, IP-balanced, and cross-corpus cohorts (5-core schema, 10 seeds).",
        t7_headers,
        t7_rows,
        col_widths=[1.48, 1.15, 1.18, 0.65, 0.72, 0.65, 0.65],
        font_size=6.3,
        right_align_cols={3, 4, 5, 6},
    )
    add_body(
        doc,
        "Volumetric DoS/DDoS traffic reproduces the same intra-corpus strength and cross-exporter collapse seen in Reconnaissance, with anomaly detectors flipping sharply between datasets.",
        bold_prefix="Key Takeaway (RQ1): ",
        tint="F1F5F9",
    )

    add_heading(doc, "6.5 Deduplicated Direction-Level PSRI Validation and 6-Fold LOTDO (RQ3)", level=2)
    add_body(
        doc,
        "Table 8 and Figure 5 benchmark unlabeled risk predictors across all $N_{obs} = 351$ runs and deduplicated across $N_{dir} = 28$ unique 5-core directions spanning six target releases. Across $N_{dir} = 28$, $PSRI_{Joint}$ achieves 0.9437 AUROC (95% CI [0.8333, 1.0000], AUSUC-MCC = 0.2958, tying kernel MMD [27] at 0.9437, ΔAUROC CI [−0.0769, +0.0870]), while rank Wasserstein $r_{W1}$ reaches AUSUC-MCC = 0.3038 ($ρ = -0.5660$, $p = 1.69 \\times 10^{-3}$). Across all 351 observations, $PSRI_{Joint}$ leads forecasting of Expected Calibration Error growth ($ρ = +0.5193$ vs. MMD +0.3953), whereas Axis C fragility remains uninformative ($r_{dup}$ direction AUROC 0.3625, $ρ = +0.3483$).",
    )
    add_body(
        doc,
        f"Component Redundancy, HIKARI Failure Diagnosis, and Prior-Free Validation (Table 9; full Spearman matrix in Table S7): Across 351 observations, telemetry support drift $r_{{supp}}$ correlates $ρ = 0.999$ with Axis A and $r_{{W1}}$ correlates $ρ = 0.900$ with MMD. On unseen HIKARI-2021/2022 captures ($N = 72$), original $PSRI_{{Orig}}$ falls to AUROC {unseen_hk['psri_shift_nor']['fail_auroc_unseen_lab']:.4f} (inverted $ρ = {unseen_hk['psri_shift_nor']['spearman_mcc_unseen_lab']:+.4f}$ vs. MMD {unseen_hk['baseline_mmd']['fail_auroc_unseen_lab']:.4f}, KS {unseen_hk['baseline_ks']['fail_auroc_unseen_lab']:.4f}) because the 33.3% → 5.9% prior drop inside HIKARI-21→22 inflates $r_{{supp}}$ (0.2066–0.2265) and C2ST (0.599–0.809) despite stable boundaries (+0.5570 to +0.7836 MCC), whereas $r_{{OOD}}$ remains 0.0015–0.0043 longitudinally versus up to 0.0778–0.1671 cross-lab (reaching 0.7373 AUROC). Prior-Free $PSRI_{{PF}}$ (Eq. 1b)—theoretically motivated by prior-invariance though verified after diagnosing HIKARI—achieves AUROC {pf_d['auroc']:.4f} ({fmt_ci_u(*pf_d['ci95'])}, $ρ = -0.5669$, $p = 1.66 \\times 10^{{-3}}$) across 28 directions, {pf_p['auroc']:.4f} pooled, and {pf_hk['auroc']:.4f} on unseen HIKARI (tying MMD 0.7127). Table 9 shows strong single-domain discrimination on CIC-IDS-2017 (0.9669) and NF-ToN-IoT-v2 (0.9038) alongside severe class imbalance in single-domain folds ($n_{{pass}} = 1$ in CIC18, $2$ in UNSW), proving pooled AUROC measures cross-ecosystem separation rather than 28 independent labs.",
    )

    t8_headers = ["Predictor / Baseline", "Obs AUROC [95% CI]", "ρ (MCC)", "ρ (ECE)", "Dir AUROC [95% CI]", "Dir ρ (MCC)", "AUSUC-MCC"]
    t8_rows = [
        [
            "PSRI-PF (Prior-Free)",
            f"{pf_p['auroc']:.4f} {fmt_ci_u(*pf_p['ci95'])}",
            f"{pf_p['spearman_mcc']:+.4f}",
            "—",
            f"{pf_d['auroc']:.4f} {fmt_ci_u(*pf_d['ci95'])}",
            f"{pf_d['spearman_mcc']:+.4f}",
            "—",
        ]
    ]
    pred_labels = {
        "baseline_mmd": "Kernel MMD [27]",
        "psri_joint_nor": "PSRI-Joint",
        "r_w1": "Rank ECDF-W1",
        "psri_shift_nor": "PSRI-Orig",
        "baseline_ks": "Marginal KS",
        "psri_lotdo_full_prob": "LOTDO Meta (Full)",
        "r_ood": "OOD-Tail Fraction",
        "r_cov": "Rank-Corr Shift",
        "ppr_shift_mag": "|ΔPPR| Shift",
        "baseline_c2st": "C2ST Classifier",
        "psri_lotdo_data_prob": "LOTDO Meta (Data)",
        "r_supp": "Support Gap",
        "r_score_w1": "Score ECDF-W1",
        "baseline_bbsd_ks": "BBSD-KS [28]",
        "r_dup": "Duplicate Rate",
        "r_fragility": "Fragility Index",
    }
    for k, lbl in pred_labels.items():
        mb, db = psri_mb[k], psri_db[k]
        ci_o, ci_d = mb.get("auroc_ci95", [None, None]), db.get("auroc_ci95", [None, None])
        t8_rows.append([
            lbl,
            f"{mb['fail_mcc_lt_02_auroc']:.4f} {fmt_ci_u(ci_o[0], ci_o[1])}",
            f"{mb['spearman_mcc']:+.4f}",
            f"{mb['spearman_ece_inc']:+.4f}",
            f"{db['fail_auroc']:.4f} {fmt_ci_u(ci_d[0], ci_d[1])}",
            f"{db['spearman_mean_mcc']:+.4f}",
            f"{db['selective_aurc_mcc']:.4f}",
        ])
    add_table(
        doc,
        "Table 8. Unlabeled shift-risk validation across 351 model-cohort runs and deduplicated across 28 5-core transfer directions (1,000-bootstrap 95% CIs for baselines / 2,000 for PSRI-PF; selective utility AUSUC-MCC [41]).",
        t8_headers,
        t8_rows,
        col_widths=[1.12, 1.50, 0.54, 0.54, 1.50, 0.79, 0.84],
        font_size=6.1,
        right_align_cols={2, 3, 5, 6},
    )

    t9_lotdo_headers = ["Eval Fold / Subset", "N (Fail/Pass)", "PSRI-PF AUROC [CI]", "PSRI-Orig", "PSRI-Joint", "MMD", "OOD-Tail", "ρ_PF(MCC)"]
    t9_lotdo_rows = []
    fold_labels = {
        "pooled_351": "Pooled All Runs",
        "dedup_cohorts_28": "Dedup 5-Core Dirs",
        "unseen_hikari_72": "Unseen HIKARI (21+22)",
        "lotdo_fold_cic17": "Holdout: CIC-IDS-17",
        "lotdo_fold_cic18": "Holdout: CIC-IDS-18",
        "lotdo_fold_ton": "Holdout: NF-ToN-v2",
        "lotdo_fold_unsw": "Holdout: UNSW-NB15",
        "lotdo_fold_hikari21": "Holdout: HIKARI-21",
        "lotdo_fold_hikari22": "Holdout: HIKARI-22",
    }
    for fkey, flbl in fold_labels.items():
        sd = a3_all[fkey]
        pf, po, pj, mm, ro = sd["psri_pf_nor"], sd["psri_shift_nor"], sd["psri_joint_nor"], sd["baseline_mmd"], sd["r_ood"]
        ci_s = fmt_ci_u(*pf["ci95"]) if pf["ci95"] else "[n_pass<2]"
        t9_lotdo_rows.append([
            flbl,
            f"{pf['n_obs']} ({pf['n_fail']}/{pf['n_pass']})",
            f"{pf['auroc']:.4f} {ci_s}",
            f"{po['auroc']:.4f}",
            f"{pj['auroc']:.4f}",
            f"{mm['auroc']:.4f}",
            f"{ro['auroc']:.4f}",
            f"{pf['spearman_mcc']:+.4f}",
        ])
    add_table(
        doc,
        "Table 9. Six-fold Leave-One-Target-Domain-Out (LOTDO) and subset breakdown contrasting Prior-Free PSRI-PF against PSRI-Orig, PSRI-Joint, MMD, and OOD-tail exceedance.",
        t9_lotdo_headers,
        t9_lotdo_rows,
        col_widths=[1.28, 0.84, 1.48, 0.65, 0.68, 0.63, 0.65, 0.62],
        font_size=6.1,
        right_align_cols={3, 4, 5, 6, 7},
    )

    add_figure(
        doc,
        FIGS / "fig4_psri_validation.png",
        "Figure 5. (a) Strictly unlabeled PSRI-Orig vs. observed target MCC across 351 evaluation runs; (b) Deduplicated direction-level validation across 28 5-core directions comparing failure AUROC and rank correlation across baselines and Prior-Free PSRI-PF (0.9688 AUROC).",
        width_in=6.20,
    )
    add_body(
        doc,
        "Removing prior-sensitive support gaps lifts unlabeled failure prediction to 0.9688 AUROC across 28 directions and resolves unseen HIKARI false alarms (0.3936 → 0.7127), though untouched external confirmation remains necessary.",
        bold_prefix="Key Takeaway (RQ3): ",
        tint="F1F5F9",
    )

    # --- SECTION 7 (RQ4, RQ5, RQ2; Sequential Tables 10-15, Figs 6-8) ---
    add_heading(doc, "7. Inductive Domain Adaptation, Operational SOC Auditing, and Forensic Ablations", level=1)
    add_heading(doc, "7.1 Inductive Adaptation, CORAL vs. Quantile-Shift Decomposition, and Portfolio Utility (RQ4)", level=2)
    add_body(
        doc,
        "Tables 10, 11, and 12 alongside Figure 6 evaluate strictly target-isolated adaptation across held-out 50% evaluation partitions (10 cohorts, 60 model-cohort cells; remaining cohorts and offline calibration bounds appear in Supplementary Tables S6 and S10). Where covariate geometry aligns across domains, unsupervised adaptation recovers discrimination without target labels: on UNSW→CIC (adaptation $PSRI_{Orig} = 0.5818$), raw CORAL scores 0.0000 MCC at the default 0.50 threshold despite ROC-AUC 0.9156 (RF) and 0.9283 (SVM), while matching unlabeled $D_{T}^{adapt}$ quantiles to the source positive rate (CORAL+Q) raises RF to +0.8775 and SVM to +0.8965 (DANN MLP +0.9660, Sinkhorn OT SVM +0.9252); on CIC→UNSW, CORAL+Q raises SVM to +0.6312 and MLP to +0.5907.",
    )
    add_body(
        doc,
        f"Causal Decomposition and Portfolio Safety Audit (Tables 11–12): Defining a catastrophic deployment failure operationally as MCC < −0.10 or FPR > 0.35 isolates why forced quantile matching (+Q) behaves dangerously at portfolio scale. Shifting thresholds without CORAL geometry (None+Q) collapses 60-cell portfolio MCC from +0.0854 to +0.0061 (FPR 0.5231, 48/60 failures), damaging UNSW→CIC RF (−0.3040 → −0.5295) and HIKARI-21→22 XGBoost (+0.5597 → +0.1686). Meanwhile, CORAL+Q triggers {pol['coral+Q']['catastrophic_failure_events']}/60 catastrophic failures (saved FPR {pol['coral+Q']['accepted_mean_fpr']:.4f}; 0.5051 / +0.0714 in unclipped recomputation differing by ≤ 0.0002 due to discrete RF ties on NF-ToN-IoT-v2) whenever weak post-CORAL ranking meets forced source-rate alert quotas (CIC17→HK21 FPR 0.790, UNSW→ToN 0.768). Baseline PSRI-Orig gating avoids all 12 ToN floods (80% coverage, 0.0000 abstained FPR) yet still routes 42 intermediate cells into CORAL+Q, causing {pol['psri_gated']['catastrophic_failure_events']}/48 accepted failures (68.8%, FPR {pol['psri_gated']['accepted_mean_fpr']:.4f}). Pairing Prior-Free $PSRI_{{PF}}$ gating with alignment-only CORAL (90% coverage) preserves +{pol_fa['psri_pf_coral_only']['accepted_mean_mcc']:.4f} MCC while reducing accepted FPR nearly threefold ({pol_fa['psri_pf_coral_only']['accepted_mean_fpr']:.4f}, 1,902.3 alerts/10k) and cutting catastrophic failures to {pol_fa['psri_pf_coral_only']['catastrophic_failure_events']}/54 ({pol_fa['psri_pf_coral_only']['catastrophic_failure_pct_accepted']:.1f}%), whereas a two-action deploy-or-abstain controller delivers +{pol_fa['psri_pf_abstain_only']['accepted_mean_mcc']:.4f} MCC at {pol_fa['psri_pf_abstain_only']['accepted_mean_fpr']:.4f} FPR (18/48 failures).",
    )

    t10_headers = ["Cohort (AllPos)", "Method", "Model", "MCC", "F1", "ROC-AUC", "FPR", "Alerts/10k", "ECE"]
    t10_picks = [
        ("time_wise", "none", ["random_forest", "catboost", "svm"]),
        ("time_wise", "coral", ["random_forest", "svm"]),
        ("time_wise", "psri_gated", ["random_forest", "catboost"]),
        ("unsw_to_cic", "none", ["random_forest", "xgboost", "svm", "mlp"]),
        ("unsw_to_cic", "coral", ["random_forest", "svm"]),
        ("unsw_to_cic", "coral+Q", ["random_forest", "xgboost", "svm", "mlp"]),
        ("unsw_to_cic", "sinkhorn_ot", ["xgboost", "svm"]),
        ("unsw_to_cic", "dann", ["mlp"]),
        ("cic_to_unsw", "none", ["xgboost", "svm", "mlp"]),
        ("cic_to_unsw", "coral", ["svm", "mlp"]),
        ("cic_to_unsw", "coral+Q", ["xgboost", "svm", "mlp"]),
        ("cic_to_unsw", "dann", ["mlp"]),
        ("unsw_to_ton", "none", ["xgboost", "svm"]),
        ("unsw_to_ton", "mmd_gated", ["xgboost", "svm"]),
        ("unsw_to_ton", "psri_gated", ["xgboost", "svm"]),
        ("cic_to_ton", "psri_gated", ["xgboost", "svm"]),
        ("hikari_21_to_22_longitudinal", "none", ["xgboost", "svm", "mlp"]),
        ("hikari_21_to_22_longitudinal", "mmd_gated", ["xgboost", "mlp"]),
        ("hikari_21_to_22_longitudinal", "psri_gated", ["xgboost", "mlp"]),
        ("cic17_to_hikari21", "none", ["xgboost", "svm"]),
        ("cic17_to_hikari21", "psri_gated", ["xgboost", "svm"]),
    ]
    t10_rows = []
    for coh, meth, mlist in t10_picks:
        ap = (prim["all_positive_reference"].get(coh) or dos["all_positive_reference"].get(coh) or {})["f1"]
        for m in mlist:
            if meth == "coral+Q":
                base_d = cal["inductive_adaptation"][coh]["methods"]["coral"][m]
                qd = base_d["post_coral_quantile_matched"]
                mcc_v, f1_v, roc_v, fpr_v, a10_v, ece_v = (
                    qd["mcc"]["mean"], qd["f1"]["mean"], base_d["roc_auc"]["mean"],
                    qd["fpr"]["mean"], qd["alerts_per_10k"]["mean"], base_d["ece"]["mean"],
                )
                extra = ""
            else:
                d = cal["inductive_adaptation"][coh]["methods"][meth][m]
                mcc_v, f1_v, roc_v, fpr_v, a10_v, ece_v = (
                    d["mcc"]["mean"], d["f1"]["mean"], d["roc_auc"]["mean"],
                    d["fpr"]["mean"], d["alerts_per_10k"]["mean"], d["ece"]["mean"],
                )
                sel = d.get("selected_method", "")
                extra = f" [{sel.split()[0]}]" if sel else ""
            t10_rows.append([
                f"{disp_cohort(coh)} ({ap:.3f})",
                disp_method(meth) + extra,
                MODEL_LABELS[m],
                f"{mcc_v:+.4f}",
                f"{f1_v:.4f}",
                f"{roc_v:.4f}",
                f"{fpr_v:.4f}",
                f"{a10_v:.1f}",
                f"{ece_v:.4f}",
            ])
    add_table(
        doc,
        "Table 10. Strictly target-isolated domain adaptation across held-out 50% target evaluation sets (5 seeds; remaining cohorts and offline calibration bounds appear in Supplementary Tables S6 and S10).",
        t10_headers,
        t10_rows,
        col_widths=[1.22, 1.17, 0.94, 0.56, 0.54, 0.62, 0.54, 0.66, 0.58],
        font_size=6.2,
        right_align_cols={3, 4, 5, 6, 7, 8},
    )

    t11_headers = ["Policy (N=60 cells)", "Cov.", "Abs.", "Acc MCC", "Adj MCC", "Acc FPR", "Alerts/10k", "Cat. Fail (%Acc)"]
    t11_rows = []
    pol_order = [
        ("None (p ≥ 0.50)", pol_fa["none"]),
        ("None+Q", pol_fa["none+Q"]),
        ("CORAL (Align)", pol_fa["coral"]),
        ("CORAL+Q (saved)", pol["coral+Q"]),
        ("Sinkhorn OT", pol["sinkhorn_ot"]),
        ("MMD-Gated", pol["mmd_gated"]),
        ("PSRI-Orig Gated", pol["psri_gated"]),
        ("PSRI-PF Gated (+Q)", pol_fa["psri_pf_gated"]),
        ("PSRI-PF + CORAL", pol_fa["psri_pf_coral_only"]),
        ("PSRI-PF Abstain", pol_fa["psri_pf_abstain_only"]),
    ]
    for pname, pv in pol_order:
        n_acc = max(1, 60 - int(pv["n_abstained"]))
        cf_n = int(pv["catastrophic_failure_events"])
        t11_rows.append([
            pname,
            f"{pv['coverage_pct']:.1f}%",
            str(pv["n_abstained"]),
            f"{pv['accepted_mean_mcc']:+.4f}",
            f"{pv['overall_risk_adjusted_mcc']:+.4f}",
            f"{pv['accepted_mean_fpr']:.4f}",
            f"{pv['accepted_mean_alerts_10k']:.1f}",
            f"{cf_n}/{n_acc} ({100.0*cf_n/n_acc:.1f}%)",
        ])
    add_table(
        doc,
        "Table 11. End-to-end 10-policy portfolio comparison across 60 adaptation cells (catastrophic failure: MCC < −0.10 or FPR > 0.35; saved CORAL+Q [+0.0712] matches recomputed [+0.0714] within 0.0002).",
        t11_headers,
        t11_rows,
        col_widths=[1.22, 0.56, 0.48, 0.72, 0.72, 0.72, 0.80, 1.04],
        font_size=6.3,
        right_align_cols={1, 2, 3, 4, 5, 6, 7},
    )

    t12_headers = ["Cohort (6-Model Mean)", "None MCC (FPR)", "None+Q MCC (FPR)", "CORAL MCC (FPR)", "CORAL+Q MCC (FPR)", "CORAL / None ROC"]
    t12_rows = []
    cad = fa["a1_adaptation_decomposition"]["cohort_avg_decomposition"]
    for coh in cad:
        n0, nq, c0, cq = cad[coh]["none"], cad[coh]["none+Q"], cad[coh]["coral"], cad[coh]["coral+Q"]
        t12_rows.append([
            disp_cohort(coh),
            f"{n0['mcc']:+.4f} ({n0['fpr']:.3f})",
            f"{nq['mcc']:+.4f} ({nq['fpr']:.3f})",
            f"{c0['mcc']:+.4f} ({c0['fpr']:.3f})",
            f"{cq['mcc']:+.4f} ({cq['fpr']:.3f})",
            f"{c0['roc_auc']:.3f} / {n0['roc_auc']:.3f}",
        ])
    add_table(
        doc,
        "Table 12. Per-cohort causal decomposition averaging across six models (five seeds), isolating CORAL geometric alignment from quantile-threshold shifting (+Q).",
        t12_headers,
        t12_rows,
        col_widths=[1.22, 1.12, 1.12, 1.12, 1.12, 1.13],
        font_size=6.3,
        right_align_cols={1, 2, 3, 4, 5},
    )

    add_figure(
        doc,
        FIGS / "fig6_adaptation_pareto.png",
        "Figure 6. (a) Causal CORAL vs. +Q quantile-shift decomposition across four canonical transfers; (b) 60-cell portfolio Pareto frontier relating accepted MCC, FPR (%), and catastrophic failures (bubble area proportional to failures).",
        width_in=6.20,
    )
    add_body(
        doc,
        "Geometric alignment drives transferable discrimination whereas blind prior-quantile matching triggers alert floods under prior shift; pairing Prior-Free PSRI gating with alignment-only CORAL yields the lowest catastrophic failure rate (22.2%).",
        bold_prefix="Key Takeaway (RQ4): ",
        tint="F1F5F9",
    )

    add_heading(doc, "7.2 Operational Low-Prevalence SOC Auditing Across 0.1%–10% Base Rates (RQ5)", level=2)
    add_body(
        doc,
        "Table 13 and Figure 7 evaluate realistic SOC base rates (0.1%, 1%, and 10%; 5.0% and additional cohorts in Table S11) across 20 Monte Carlo draws per seed. Under temporal continuity (Time-Wise), CatBoost sustains Precision@1000 = 0.2499 at 1% prevalence (recall 0.9992 at 1% source FPR) while generating 136.0 alerts per 10,000 flows (ECE 0.0070). Under cross-host or cross-exporter drift, however, false-alarm volume overwhelms analysts: at 1% prevalence, CatBoost emits 2,809.8 alerts per 10,000 flows (FPR 0.2715) on NF-ToN-IoT-v2 Host-Bal and XGBoost triggers 1,612.0 alerts per 10,000 flows (Precision@1000 = 0.0093) on CIC17→CIC18.",
    )

    t13_headers = ["Cohort", "Prev", "Model", "F1 (20-Draw)", "MCC", "FPR", "Alerts/10k", "P@1000", "Rec@1%", "ECE"]
    t13_rows = []
    for coh in ["time_wise", "host_wise_balanced", "cic17_to_cic18", "unsw_to_cic"]:
        for pk, pstr in [("prev_0.001", "0.1%"), ("prev_0.01", "1.0%"), ("prev_0.1", "10.0%")]:
            for m in ["random_forest", "xgboost", "catboost", "svm", "mlp"]:
                d = oper["results"][coh][pk]["models"][m]
                t13_rows.append([
                    disp_cohort(coh),
                    pstr,
                    MODEL_LABELS[m],
                    fmt_pm(d["f1"]["mean"], d["f1"]["std"]),
                    f"{d['mcc']['mean']:+.4f}",
                    f"{d['fpr']['mean']:.4f}",
                    f"{d['alerts_per_10k']['mean']:.1f}",
                    f"{d['precision_at_1000']['mean']:.4f}",
                    f"{d['fixed_src_1pct_fpr_recall']['mean']:.4f}",
                    f"{d['ece']['mean']:.4f}",
                ])
    add_table(
        doc,
        "Table 13. 20-draw operational prevalence evaluation (0.1%, 1%, 10%; 5.0% prevalence and additional cohorts in Supplementary Table S11) tracking SOC alert load, Precision@1000, 1% FPR recall, and ECE.",
        t13_headers,
        t13_rows,
        col_widths=[1.08, 0.42, 0.90, 0.96, 0.54, 0.52, 0.60, 0.55, 0.70, 0.56],
        font_size=6.2,
        right_align_cols={4, 5, 6, 7, 8, 9},
    )

    add_figure(
        doc,
        FIGS / "fig7_operational_prevalence_v4.png",
        "Figure 7. (a) 20-draw mean MCC decay across 10% down to 0.1% attack prevalence; (b) False-alarm volume per 10,000 flows illustrating analyst triage overload under exporter and host-disjoint shift.",
        width_in=6.20,
    )
    add_body(
        doc,
        "Even moderate cross-host or cross-exporter FPR shifts (0.16–0.27) translate into 1,612–2,810 daily alerts per 10,000 benign flows at 1% prevalence, rendering unadapted deployment operationally unusable.",
        bold_prefix="Key Takeaway (RQ5): ",
        tint="F1F5F9",
    )

    add_heading(doc, "7.3 Cleaning Counterfactuals, NetFlow uint32 Unwrapping, Overlap Forensics, and Attribution (RQ2, RQ1)", level=2)
    add_body(
        doc,
        "Tables 14 and 15 synthesize cleaning counterfactuals, 2×2 duplicate-vs-prevalence factorization, scale-free covariate shift, NF-ToN-IoT-v2 wraparound unwrapping, and attribution stability paired with DoS parity in Figure 8 (unit ablation, duplicate caps, full 54-cell wraparound results, and extended shift ranks appear in Tables S9, S12, and S13). First, substituting Raw with Cleaned CIC-IDS-2017 lowers 11-SI duplicates from 63.44% to 39.38% and improves UNSW→CIC SVM MCC from +0.4318 to +0.4733 (ROC-AUC 0.9257 → 0.9968), yet tree ensembles remain inverted (−0.3015 to −0.3333 vs. −0.3122 to −0.3416). Second, holding class prevalence fixed across 20 draws isolates an exact +0.0852 to +0.0854 duplicate ROC-AUC inflation for SVM (0.9968 vs. 0.9114; 0.9969 vs. 0.9117), while MCC moves chiefly with base-rate prevalence (+0.4195 vs. +0.0578). Exact 5-core overlap checks (Table 3) separate intra-corpus template cloning (97.0% Host-Wise, 76.2% Host-Bal, 30.4%–41.9% Time-Wise) from zero-duration 5-core collisions across unrelated labs (29.8% HIKARI-21→CIC17 vs. 0.0% UNSW→CIC).",
    )
    add_body(
        doc,
        "Third, repairing NF-ToN-IoT-v2 unsigned 32-bit wraparound ($d \\ge 2000 \\rightarrow 4294.967 - d$; Table 15) clarifies three effects: intra-corpus Host-Bal tree accuracy holds steady (+0.6186 → +0.6187 RF); cross-corpus Reconnaissance remains failed due to 93.1% truncated zeros (UNSW→ToN XGBoost −0.1217 → −0.1326; $PSRI_{PF}$ 0.7815–0.9357); and DoS splits sharply—unwrapping rescues DoS UNSW→ToN trees (+0.3206 → +0.5662 RF, +0.3000 → +0.4988 LightGBM) while collapsing DoS CIC→ToN MLP and Autoencoder scores (+0.4382/+0.5046 → −0.0455/−0.0367), proving those neural gains exploited the 4,294 s wraparound bug present on 72.7% of non-zero DDoS rows. Finally, Figure 8 unites Section 6.4 DoS parity (Panel a) with descriptive five-feature attribution stability (Panel b): XGBoost reverses timing feature ranks on alien exporters ($ρ = -0.90$ on CIC→UNSW, $-0.70$ on HIKARI-21→22), whereas MLP retains enterprise/Zeek ordering ($ρ = +0.90$) while reversing on truncated ToN-IoT ($-0.70$).",
    )

    t14_headers = ["Audit Experiment", "Condition / Feature", "Model / TgtMean", "F1 / SrcMean", "MCC / ECDF-W1", "ROC / OOD-Tail", "FPR / KS-Stat"]
    t14_rows = []
    for cond_k, lbl in [("unsw_to_clean_cic_5core", "Cleaned CIC17 (39.4% dup)"), ("unsw_to_raw_cic_5core", "Raw CIC17 (63.4% dup)")]:
        for m in ["random_forest", "xgboost", "svm", "mlp"]:
            d = ab["raw_vs_cleaned_cic"][cond_k][m]
            t14_rows.append(["CIC Cleaning", lbl, MODEL_LABELS[m], f"{d['f1']['mean']:.4f}", f"{d['mcc']['mean']:+.4f}", f"{d['roc_auc']['mean']:.4f}", f"{d['fpr']['mean']:.4f}"])
    for cell_k, clbl in [("full_nat", "Full Nat (447.6k, π=.355)"), ("unique_at_full_prev", "Uniq@Full (3.18k, π=.355)"), ("full_at_unique_prev", "Full@Uniq (289.9k, π=.005)"), ("unique_nat", "Unique Nat (241.0k, π=.005)")]:
        for m in ["random_forest", "svm", "mlp"]:
            d = ab["controlled_prevalence"]["cells"][cell_k]["models"][m]
            t14_rows.append(["2×2 Dup × Prev", clbl, MODEL_LABELS[m], f"{d['f1']['mean']:.4f}", f"{d['mcc']['mean']:+.4f}", f"{d['roc_auc']['mean']:.4f}", f"{d['fpr']['mean']:.4f}"])
    for dir_k in ["unsw_to_cic", "cic_to_unsw", "cic17_to_cic18", "unsw_to_ton", "cic17_to_hikari21", "hikari_21_to_22_longitudinal"]:
        for r in stats["feature_shift_diagnostics"][dir_k][:3]:
            t14_rows.append(["Scale-Free Shift", f"{disp_cohort(dir_k)}: {disp_feature(r['feature'])}", f"Tgt {r['tgt_mean']:.1f}", f"{r['src_mean']:.1f}", f"{r['ecdf_w1']:.4f}", f"{r['ood_tail']:.4f}", f"{r['ks_statistic']:.4f}"])
    add_table(
        doc,
        "Table 14. Counterfactual ablations: Raw vs. Cleaned CIC-IDS-2017, 20-draw 2×2 duplicate-vs-prevalence factorization, and scale-free feature shift diagnostics.",
        t14_headers,
        t14_rows,
        col_widths=[0.98, 1.72, 1.04, 0.70, 0.80, 0.80, 0.79],
        font_size=6.2,
        right_align_cols={3, 4, 5, 6},
    )

    add_figure(
        doc,
        FIGS / "fig8_dos_and_attribution.png",
        "Figure 8. (a) Visual summary of Section 6.4 DoS/DDoS parity exposing supervised collapse vs. Isolation Forest (+0.9052 MCC) on DoS CIC17→18; (b) Cross-domain permutation attribution Spearman rank correlation relative to Time-Wise (descriptive over five core features).",
        width_in=6.20,
    )

    t15_headers = ["ToN Cohort (Scope)", "PSRI-PF (Raw→Unw)", "Model", "Raw MCC", "Unwrap MCC", "ΔMCC", "Raw ROC", "Unwrap ROC"]
    t15_rows = []
    ton_picks = [
        ("host_wise_balanced", ["random_forest", "xgboost", "mlp"]),
        ("unsw_to_ton", ["random_forest", "xgboost", "svm"]),
        ("lodo_to_ton", ["random_forest", "xgboost", "svm"]),
        ("dos_unsw_to_ton", ["random_forest", "xgboost", "lightgbm", "catboost"]),
        ("dos_cic_to_ton", ["random_forest", "xgboost", "mlp", "autoencoder"]),
    ]
    for tc, mlist in ton_picks:
        co = ton_u[tc]
        pr = co["psri_raw_vs_unwrapped"]
        ps_txt = f"{pr['psri_pf_raw']:.3f}→{pr['psri_pf_unwrapped']:.3f}"
        sc_lbl = f"{disp_cohort(tc)} ({'2-side' if co['unwrapped_both_sides'] else 'Tgt'})"
        for m in mlist:
            mv = co["models"][m]
            r, u = mv["as_published"], mv["uint32_unwrapped"]
            t15_rows.append([
                sc_lbl, ps_txt, MODEL_LABELS[m],
                f"{r['mcc_mean']:+.4f}", f"{u['mcc_mean']:+.4f}", f"{mv['delta_mcc']:+.4f}",
                f"{r['roc_auc_mean']:.4f}", f"{u['roc_auc_mean']:.4f}",
            ])
    add_table(
        doc,
        "Table 15. NF-ToN-IoT-v2 uint32 duration wraparound unwrap diagnostic (5-core, 10 seeds; complete 54-cell matrix in Supplementary Table S12).",
        t15_headers,
        t15_rows,
        col_widths=[1.46, 0.96, 1.02, 0.65, 0.72, 0.62, 0.68, 0.72],
        font_size=6.2,
        right_align_cols={3, 4, 5, 6, 7},
    )
    add_body(
        doc,
        "CIC-IDS-2017 bug cleaning removes duplicates without curing tree inversion, duplicates inflate SVM ROC-AUC by +0.0854 independently of prevalence, and repairing NetFlow wraparound exposes artificial DoS neural gains.",
        bold_prefix="Key Takeaway (RQ2): ",
        tint="F1F5F9",
    )

    # --- SECTION 8 (New 8.1 Comparative Discussion [450-650w] + 8.2 Playbook + 8.3 Threats + 8.4 Reproducibility) ---
    add_heading(doc, "8. Discussion, Operational Playbook, Threats to Validity, and Reproducibility", level=1)
    add_heading(doc, "8.1 Comparative Discussion and Synthesis with Prior Literature", level=2)
    add_body(
        doc,
        "Cross-Ecosystem Generalization and Schema Completeness (RQ1): Prior cross-corpus evaluations across Sarhan et al. [11, 16], Cantone et al. [18], Layeghy and Portmann [17], and Catillo et al. [13, 19] demonstrated severe performance drops across UNSW-NB15, CIC-IDS-2017, and NF-ToN-IoT-v2 while arguing for uniform canonical feature schemas. Our bidirectional schema-completeness audit resolves a key nuance overlooked in those studies: standardizing feature names does not preserve semantics when exporters zero-fill unavailable TCP flags or flow variances. On heterogeneous transfers (UNSW→CIC, CIC17→CIC18), retaining zero-imputed 11-SI columns drives catastrophic model failure (−0.1085 SVM MCC) because decision boundaries rely on absent telemetry density rather than traffic dynamics. Conversely, inside HIKARI-2021/2022 [39], where native Zeek sensors populate all 11 channels across a 1-year encrypted horizon, keeping 11-SI lifts SVM to +0.7836 MCC. Temporal decay inside homogeneous exporters is therefore far less fatal than exporter semantic drift—extending Pendlebury et al. [6] and Ferriyan et al. [39] from single-corpus splits to cross-laboratory transfer.",
    )
    add_body(
        doc,
        "Exporter Forensics, Duplicate Factors, and Cluster Power (RQ2): Engelen et al. [9] and Flood et al. [7] established that CICFlowMeter bugs distort intra-corpus evaluation. Our counterfactual reveals two sobering extensions: first, cleaning CIC-IDS-2017 slashes 11-SI duplication (63.44% → 39.38%) yet fails to resolve cross-dataset tree inversion (−0.3015 to −0.3333 MCC); second, NF-ToN-IoT-v2 [16] combines 93.1% scanning zero durations with a silent 32-bit wraparound artifact that inflated neural DoS scores (+0.4382/+0.5046 MCC) before disappearing under unwrapping (−0.0455/−0.0367). Similarly, isolating prevalence across fixed-rate draws proves flow duplicates inflate ROC-AUC (+0.0854) whereas prevalence governs MCC. For statistical auditing [5, 8], stratified IP-cluster bootstrapping eliminates degenerate zero-class draws, while split host Wilcoxon testing exposes why pooled tests mislead: benign host counts ($n = 1,628$) yield overwhelming FPR power while scarce scanner IPs ($n = 1\\text{–}16$) leave recall differences statistically underpowered.",
    )
    add_body(
        doc,
        "Label-Free Risk Prediction Across Unseen Laboratories (RQ3): Generic shift detectors including Kernel MMD [27] and Black-Box Shift Detection [28], alongside security monitors such as Transcendent [21] and CADE [22], trigger alarms indiscriminately under benign label-prior drift unless explicitly calibrated against concept invariance. Original $PSRI_{Orig}$ failed inside unseen HIKARI (0.3936 AUROC) precisely because telemetry support gaps responded to a 33.3% → 5.9% prevalence decline rather than classifier drift. Eliminating support gaps in Prior-Free $PSRI_{PF}$ restores failure discrimination on unseen HIKARI (0.7127 AUROC, tying MMD) while matching global selectivity (0.9688 across 28 directions)—proving feature variance collapse plus OOD tail exceedance better signal unlearnable domain excursions.",
    )
    add_body(
        doc,
        "Inductive Adaptation Safety and Operational SOC Realism (RQ4–RQ5): Unsupervised adaptors including Deep CORAL [23], DANN [24], Sinkhorn OT [25], and OWAD [42] are commonly promoted for unlabelled target adaptation, whereas Sommer and Paxson [3], Arp et al. [5], and Apruzzese et al. [4, 15] caution against operational false-alarm cascades. Disentangling representation alignment from source-prior quantile matching (+Q) reconciles both literatures: CORAL geometry succeeds when target features remain alignable, but enforcing source alert rates onto drifted probabilities (via CORAL+Q or None+Q) generates 45–48 catastrophic alert floods out of 60 cells whenever ranking degrades or priors drop. Paired with Ovadia et al. [29] calibration breakdowns under shift, our 0.1%–10% SOC audits show that even 0.16–0.27 false-positive shifts flood analysts with 1,612–2,810 alerts per 10,000 benign flows—rendering abstention gating paired with alignment-only CORAL essential for practical NIDS deployment.",
    )

    add_heading(doc, "8.2 Operational Decision Playbook and Identified Boundaries", level=2)
    add_body(
        doc,
        "Practitioners can operationalize these findings via three deployment rules. First, audit raw ingestion counters for wraparound, string parsing traps, and sub-millisecond truncation prior to multi-dataset training. Second, preserve full 11-SI telemetry for longitudinal intra-exporter pipelines while dropping imputed channels to 5-core across different exporters. Third, gate transfer via Prior-Free $PSRI_{PF}$ and $r_{OOD}$: deploy directly when shift and tail excursion stay minimal ($r_{OOD} = 0.0015$ on HIKARI-21→22), abstain under extreme corruption ($PSRI_{PF} \\ge 0.85$ or $r_{OOD} \\ge 0.35$), and run CORAL without blind quantile matching unless prior estimation [26] verifies prevalence alignment.",
    )

    add_heading(doc, "8.3 Threats to Validity and Honest Limitations", level=2)
    add_bullet(doc, "Post-Hoc Motivation of Prior-Free $PSRI_{PF}$: ", "Although Prior-Free $PSRI_{PF}$ is mathematically grounded in prior-invariance, it was formalized while diagnosing support-gap false alarms on HIKARI. Its 0.7127 unseen-HIKARI AUROC should therefore be treated as hypothesis-confirming rather than strictly confirmatory until evaluated on untouched external benchmarks.")
    add_bullet(doc, "Telemetry Defects and External Target Scope: ", "NF-ToN-IoT-v2 exhibits 93.1% scanning zero durations alongside integer wraparound, UNSW-NB15 lacks TCP flags, CSE-CIC-IDS2018 shares CICFlowMeter heritage with CIC-IDS-2017, and HIKARI-2021/2022 originate from one Keio testbed. Release CIC-IoT-2023 [12] remains reserved for independent external follow-up validation.")
    add_bullet(doc, "Attacker-IP Scarcity and Single Adaptation Partition: ", "Even across 5,744 HIKARI-2022 source IPs, scanning originates from 11 IPs (only one scanner IP in CIC-IDS-2017 PortScan), limiting recall test power. Section 7.1 adaptation reflects five model seeds over a single locked 50/50 $D_{T}^{adapt}$/$D_{T}^{eval}$ partition (seed = 42), while multi-split variability and raw packet payloads remain untested.")
    add_bullet(doc, "Calibration Bounds and Deterministic SVM: ", "Unadapted models suffer heavy shift miscalibration (ECE 0.15–0.53) [29, 36], source-only Platt/Isotonic calibration stays ≤ +0.0503 MCC on CIC→UNSW, and deterministic RBF-SVM with L-BFGS validation Platt scaling [45] is fit once per split.")

    add_heading(doc, "8.4 Reproducibility, Artifacts, and Governance Statements", level=2)
    add_body(
        doc,
        "All source modules, locked dependencies (Python 3.14.4, scikit-learn 1.7.2 [38], XGBoost 3.0.4 [34], LightGBM 4.7.0 [43], CatBoost 1.2.10 [44], PyTorch 2.15.0+cpu, SciPy 1.16.3, NumPy 2.3.5, pandas 2.3.3), manifest configs/benchmark.yaml, 28 Parquet splits (splits/), serialized JSON metrics (results/, including ablation/v5_forensic_ablations.json), end-to-end runner experiments/run_all.py, CSV table and figure generators (scripts/make_tables.py, scripts/make_figures.py, scripts/build_paper.py), container recipe (Dockerfile), and Zenodo descriptor (.zenodo.json) reside on branch paper-benchmark-release at https://github.com/heyiamrachappa/Phantom-Trace (complete artifact provenance in Online Supplementary Tables S1–S3). Raw corpora are linked via official distributors without redistribution.",
    )
    add_body(
        doc,
        "Rachappa R. Janakatti: Conceptualization, Methodology, Software, Validation, Formal Analysis, Investigation, Data Curation, Writing — Original Draft, Writing — Review & Editing, Visualization.",
        bold_prefix="CRediT Authorship Contribution Statement: ",
    )
    add_body(
        doc,
        "The author declares no known competing financial interests or personal relationships that could influence this work. No specific external grant funded this research.",
        bold_prefix="Declaration of Competing Interest & Funding: ",
    )
    add_body(
        doc,
        "During manuscript preparation, the author used generative AI assistance (Google Gemini) for code refactoring, equation checking, and editorial refinement; all experimental runs, statistical computations, dataset audits, and scientific conclusions were executed on local hardware and verified directly by the author.",
        bold_prefix="Declaration of Generative AI and AI-Assisted Technologies: ",
    )

    # --- SECTION 9 (220-300 words, 3 paragraphs + 3 concrete future directions) ---
    add_heading(doc, "9. Conclusion and Future Work", level=1)
    add_body(
        doc,
        f"This study investigated whether strictly label-free shift diagnostics can forecast cross-network NIDS failure and safely govern adaptation across heterogeneous telemetry. Evaluating 9 model families across 28 cohorts and four capture laboratories answers all five research questions conclusively. For RQ1, intra-ecosystem temporal drift remains learnable across 1 year of encrypted HIKARI traffic when intact 11-SI features are preserved (+0.7836 SVM MCC), whereas cross-exporter transfers require minimal shared 5-core support and four-corpus LODO pooling fails zero-shot across unseen laboratories. For RQ2, raw exporter audits uncover NF-ToN-IoT-v2 unsigned duration wraparound and extreme source-IP skew ($N_{{eff}} = 1.07$) behind artificial DoS gains and hidden ninefold false-positive surges. For RQ3, eliminating prior-sensitive support gaps delivers Prior-Free $PSRI_{{PF}}$, raising failure prediction AUROC to {pf_d['auroc']:.4f} across 28 directions and {pf_hk['auroc']:.4f} on unseen HIKARI. For RQ4–RQ5, disentangling CORAL alignment from quantile thresholding cuts catastrophic deployment failures from 68.8% to 22.2% at 0.1501 FPR, preventing severe alert overloads under realistic 0.1%–10% SOC base rates.",
    )
    add_body(
        doc,
        "Scientifically and operationally, these findings shift cross-dataset NIDS research away from fragile default-threshold benchmarks toward telemetry hygiene, cluster-aware statistical testing, and conservative risk-gated abstention. Models cannot rely on benchmark-specific feature counts, wrapper defaults, or forced prior quotas when crossing organizational boundaries.",
    )
    add_body(
        doc,
        "Three concrete avenues remain for future work: (1) executing an external confirmatory validation of Prior-Free $PSRI_{PF}$ on untouched datasets including CIC-IoT-2023 [12]; (2) integrating strictly unlabeled target prior-estimation algorithms such as Black-Box Shift Estimation or Saerens Expectation-Maximization [26, 28] prior to threshold adjustment; and (3) extending stratified cluster evaluation to multi-host scanner packet captures and payload-level TLS/header modalities.",
    )

    # --- REFERENCES [1..46] ---
    add_heading(doc, "References", level=1)
    refs = [
        "[1] I. Sharafaldin, A. H. Lashkari, and A. A. Ghorbani, 'Toward Generating a New Intrusion Detection Dataset and Intrusion Traffic Characterization,' Proc. 4th Int. Conf. Inf. Syst. Secur. Privacy (ICISSP), pp. 108–116, 2018. DOI: 10.5220/0006639801080116.",
        "[2] L. Breiman, 'Random Forests,' Machine Learning, vol. 45, no. 1, pp. 5–32, 2001. DOI: 10.1023/A:1010933404324.",
        "[3] R. Sommer and V. Paxson, 'Outside the Closed World: On Using Machine Learning for Network Intrusion Detection,' Proc. IEEE Symp. Security and Privacy (S&P), pp. 305–316, 2010. DOI: 10.1109/SP.2010.25.",
        "[4] G. Apruzzese, L. Pajola, and M. Conti, 'The Cross-Evaluation of Machine Learning-Based Network Intrusion Detection Systems,' IEEE Trans. Network and Service Management, vol. 19, no. 4, pp. 5152–5169, 2022. DOI: 10.1109/TNSM.2022.3157344.",
        "[5] D. Arp, E. Quiring, F. Pendlebury, A. Warnecke, F. Pierazzi, C. Wressnegger, L. Cavallaro, and K. Rieck, 'Dos and Don'ts of Machine Learning in Computer Security,' Proc. 31st USENIX Security Symposium, pp. 3971–3988, 2022.",
        "[6] F. Pendlebury, F. Pierazzi, R. Jordaney, J. Kinder, and L. Cavallaro, 'TESSERACT: Eliminating Experimental Bias in Malware Classification across Space and Time,' Proc. 28th USENIX Security Symposium, pp. 729–746, 2019.",
        "[7] R. Flood, G. Engelen, D. Aspinall, and L. Desmet, 'Bad Design Smells in Benchmark NIDS Datasets,' Proc. 9th IEEE European Symp. Security and Privacy (EuroS&P), pp. 658–675, 2024. DOI: 10.1109/EuroSP60621.2024.00042.",
        "[8] L. Kish, Survey Sampling. New York: John Wiley & Sons, 1965.",
        "[9] G. Engelen, V. Rimmer, and W. Joosen, 'Troubleshooting an Intrusion Detection Dataset: the CICIDS2017 Case Study,' IEEE Security and Privacy Workshops (SPW), pp. 7–12, 2021. DOI: 10.1109/SPW53761.2021.00009.",
        "[10] N. Moustafa and J. Slay, 'UNSW-NB15: a comprehensive data set for network intrusion detection systems,' MilCIS, pp. 1–6, 2015. DOI: 10.1109/MILCIS.2015.7348942.",
        "[11] M. Sarhan, S. Layeghy, and M. Portmann, 'Towards a Standard Feature Set for Network Intrusion Detection System Datasets,' Mobile Networks and Applications (MONET), vol. 27, no. 1, pp. 357–370, 2022. DOI: 10.1007/s11036-021-01843-0.",
        "[12] E. C. P. Neto, S. Dadkhah, R. Ferreira, A. Zohourian, R. Lu, and A. A. Ghorbani, 'CICIoT2023: A Real-Time Dataset and Benchmark for Large-Scale Attacks in IoT Environment,' Sensors, vol. 23, no. 13, 5941, 2023. DOI: 10.3390/s23135941.",
        "[13] M. Catillo, A. Del Vecchio, A. Pecchia, and U. Villano, 'Transferability of machine learning models learned from public intrusion detection datasets: the CICIDS2017 case study,' Software Quality Journal, vol. 30, no. 4, pp. 955–981, 2022. DOI: 10.1007/s11219-022-09587-0.",
        "[14] L. D'hooge, M. Verkerken, B. Volckaert, T. Wauters, and F. De Turck, 'Establishing the Contaminating Effect of Metadata Feature Inclusion in Machine-Learned Network Intrusion Detection Models,' DIMVA, pp. 23–41, 2022. DOI: 10.1007/978-3-031-09484-2_2.",
        "[15] G. Apruzzese, P. Laskov, and J. Schneider, 'SoK: Pragmatic Assessment of Machine Learning for Network Intrusion Detection,' IEEE EuroS&P, pp. 592–614, 2023. DOI: 10.1109/EuroSP57164.2023.00042.",
        "[16] M. Sarhan, S. Layeghy, N. Moustafa, and M. Portmann, 'NetFlow Datasets for Machine Learning-Based Network Intrusion Detection Systems,' BDTA 2020 / LNICST, Springer, vol. 366, pp. 117–135, 2021. DOI: 10.1007/978-3-030-72802-1_9.",
        "[17] S. Layeghy and M. Portmann, 'Explainable cross-domain evaluation of ML-based network intrusion detection systems,' Computers and Electrical Engineering, vol. 108, 108692, 2023. DOI: 10.1016/j.compeleceng.2023.108692.",
        "[18] M. Cantone, C. Marrocco, and A. Bria, 'Machine Learning in Network Intrusion Detection: A Cross-Dataset Generalization Study,' IEEE Access, vol. 12, pp. 144489–144508, 2024. DOI: 10.1109/ACCESS.2024.3472907.",
        "[19] M. Catillo, A. Pecchia, and U. Villano, 'CPS-GUARD: Intrusion detection for cyber-physical systems and IoT devices using outlier-aware deep autoencoders,' Computers & Security, vol. 129, 103210, 2023. DOI: 10.1016/j.cose.2023.103210.",
        "[20] M. Tserenkhuu, M. D. Hossain, Y. Taenaka, and Y. Kadobayashi, 'Intrusion Detection System Framework for SDN-Based IoT Networks Using Deep Learning Approaches With XAI-Based Feature Selection Techniques and Domain-Constrained Features,' IEEE Access, vol. 13, pp. 136864–136880, 2025. DOI: 10.1109/ACCESS.2025.3595595.",
        "[21] F. Barbero, F. Pendlebury, F. Pierazzi, and L. Cavallaro, 'Transcending TRANSCEND: Revisiting Malware Classification in the Presence of Concept Drift,' Proc. IEEE Symp. Security and Privacy (S&P), pp. 805–823, 2022. DOI: 10.1109/SP46214.2022.9833659.",
        "[22] L. Yang, W. Guo, Q. Hao, A. Ciptadi, A. Ahmadzadeh, X. Xing, and G. Wang, 'CADE: Detecting and Explaining Concept Drift Samples for Security Applications,' Proc. 30th USENIX Security Symposium, pp. 2327–2344, 2021.",
        "[23] B. Sun and K. Saenko, 'Deep CORAL: Correlation Alignment for Deep Domain Adaptation,' ECCV 2016 Workshops, Springer, pp. 443–450, 2016. DOI: 10.1007/978-3-319-49409-8_35.",
        "[24] Y. Ganin, E. Ustinova, H. Ajakan, P. Germain, H. Larochelle, F. Laviolette, M. Marchand, and V. Lempitsky, 'Domain-Adversarial Training of Neural Networks,' JMLR, vol. 17, no. 59, pp. 1–35, 2016.",
        "[25] N. Courty, R. Flamary, D. Tuia, and A. Rakotomamonjy, 'Optimal Transport for Domain Adaptation,' IEEE TPAMI, vol. 39, no. 9, pp. 1853–1865, 2017. DOI: 10.1109/TPAMI.2016.2615921.",
        "[26] M. Saerens, P. Latinne, and C. Decaestecker, 'Adjusting the Outputs of a Classifier to New a Priori Probabilities: A Simple Procedure,' Neural Computation, vol. 14, no. 1, pp. 21–41, 2002. DOI: 10.1162/089976602753284446.",
        "[27] A. Gretton, K. M. Borgwardt, M. J. Rasch, B. Schölkopf, and A. Smola, 'A Kernel Two-Sample Test,' JMLR, vol. 13, pp. 723–773, 2012.",
        "[28] S. Rabanser, S. Günnemann, and Z. C. Lipton, 'Failing Loudly: An Empirical Study of Methods for Detecting Dataset Shift,' NeurIPS, vol. 32, 2019. DOI: 10.48550/arXiv.1810.11953.",
        "[29] Y. Ovadia, E. Fertig, J. Ren, Z. Nado, D. Sculley, S. Nowozin, J. Dillon, B. Lakshminarayanan, and J. Snoek, 'Can You Trust Your Model's Uncertainty? Evaluating Predictive Uncertainty Under Dataset Shift,' NeurIPS, vol. 32, 2019. DOI: 10.48550/arXiv.1906.02530.",
        "[30] Y. Gorishniy, I. Rubachev, V. Khrulkov, and A. Babenko, 'Revisiting Deep Learning Models for Tabular Data,' NeurIPS, vol. 34, 2021. DOI: 10.48550/arXiv.2106.11959.",
        "[31] B. Zadrozny and C. Elkan, 'Transforming classifier scores into accurate multiclass probability estimates,' KDD, pp. 694–699, 2002. DOI: 10.1145/775047.775151.",
        "[32] Q. McNemar, 'Note on the sampling error of the difference between correlated proportions or percentages,' Psychometrika, vol. 12, pp. 153–157, 1947. DOI: 10.1007/BF02295996.",
        "[33] S. Holm, 'A simple sequentially rejective multiple test procedure,' Scandinavian J. Statistics, vol. 6, no. 2, pp. 65–70, 1979. DOI: 10.2307/4615733.",
        "[34] T. Chen and C. Guestrin, 'XGBoost: A Scalable Tree Boosting System,' KDD, pp. 785–794, 2016. DOI: 10.1145/2939672.2939785.",
        "[35] F. T. Liu, K. M. Ting, and Z.-H. Zhou, 'Isolation Forest,' ICDM, pp. 413–422, 2008. DOI: 10.1109/ICDM.2008.17.",
        "[36] G. W. Brier, 'Verification of forecasts expressed in terms of probability,' Monthly Weather Review, vol. 78, no. 1, pp. 1–3, 1950. DOI: 10.1175/1520-0493(1950)078<0001:VOFEIT>2.0.CO;2.",
        "[37] M. Soltani, B. Ousat, M. J. Siavoshani, and A. A. Jahangir, 'An adaptable deep learning-based intrusion detection system to zero-day attacks,' J. Information Security and Applications, vol. 76, 103516, 2023. DOI: 10.1016/j.jisa.2023.103516.",
        "[38] F. Pedregosa et al., 'Scikit-learn: Machine Learning in Python,' JMLR, vol. 12, pp. 2825–2830, 2011.",
        "[39] A. Ferriyan, A. H. Thamrin, K. Takeda, and J. Murai, 'Generating Network Intrusion Detection Dataset Based on Real and Encrypted Synthetic Attack Traffic,' Applied Sciences, vol. 11, no. 17, 7868, 2021. DOI: 10.3390/app11177868 (Zenodo 10.5281/zenodo.5199540 / 10.5281/zenodo.6463389).",
        "[40] M. Verkerken, L. D'hooge, T. Wauters, B. Volckaert, and F. De Turck, 'Towards Model Generalization for Intrusion Detection: Unsupervised Machine Learning Techniques,' J. Network and Systems Management, vol. 30, art. 15, 2022. DOI: 10.1007/s10922-021-09615-7.",
        "[41] Y. Geifman and R. El-Yaniv, 'Selective Classification for Deep Neural Networks,' Advances in Neural Information Processing Systems (NeurIPS), pp. 4878–4887, 2017.",
        "[42] D. Han, Z. Wang, W. Chen, K. Wang, R. Yu, S. Wang, H. Zhang, Z. Wang, M. Jin, J. Yang, X. Shi, and X. Yin, 'Anomaly Detection in the Open World: Normality Shift Detection, Explanation, and Adaptation,' NDSS, 2023. DOI: 10.14722/ndss.2023.24830.",
        "[43] G. Ke, Q. Meng, T. Finley, T. Wang, W. Chen, W. Ma, Q. Ye, and T.-Y. Liu, 'LightGBM: A Highly Efficient Gradient Boosting Decision Tree,' NeurIPS, vol. 30, pp. 3146–3154, 2017.",
        "[44] L. Prokhorenkova, G. Gusev, A. Vorobev, A. V. Dorogush, and A. Gulin, 'CatBoost: unbiased boosting with categorical features,' NeurIPS, vol. 31, pp. 6639–6649, 2018.",
        "[45] J. C. Platt, 'Probabilistic Outputs for Support Vector Machines and Comparisons to Regularized Likelihood Methods,' Advances in Large Margin Classifiers, MIT Press, pp. 61–74, 1999.",
        "[46] F. Wilcoxon, 'Individual Comparisons by Ranking Methods,' Biometrics Bulletin, vol. 1, no. 6, pp. 80–83, 1945. DOI: 10.2307/3001968.",
    ]
    for rtxt in refs:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        p.paragraph_format.left_indent = Inches(0.22)
        p.paragraph_format.first_line_indent = Inches(-0.22)
        p.paragraph_format.space_before = Pt(0.4)
        p.paragraph_format.space_after = Pt(1.8)
        p.paragraph_format.line_spacing = 1.05
        rr = p.add_run(rtxt)
        rr.font.name = FONT_NAME
        rr.font.size = Pt(7.9)
        rr.font.color.rgb = DARK

    OUT_MAIN_REPO.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(OUT_MAIN_REPO))
    if OUT_MAIN_DL.parent.exists():
        doc.save(str(OUT_MAIN_DL))

    # --- BUILD CLEAN ONLINE SUPPLEMENTARY MATERIAL (Tables S1-S13) ---
    sdoc = configure_doc("Online Supplementary Material — PhantomTrace V7")
    spt = sdoc.add_paragraph()
    spt.alignment = WD_ALIGN_PARAGRAPH.CENTER
    spt.paragraph_format.space_before = Pt(2)
    spt.paragraph_format.space_after = Pt(4)
    srt = spt.add_run("Online Supplementary Material\nPhantomTrace: Unlabeled Shift-Risk Prediction, Cluster-Aware Auditing, and Inductive Domain Adaptation")
    srt.font.name = FONT_NAME
    srt.font.size = Pt(12.2)
    srt.font.bold = True
    srt.font.color.rgb = NAVY

    spa = sdoc.add_paragraph()
    spa.alignment = WD_ALIGN_PARAGRAPH.CENTER
    spa.paragraph_format.space_after = Pt(6)
    sra = spa.add_run("Rachappa R. Janakatti — Department of Computer Science and Engineering, BMS College of Engineering")
    sra.font.name = FONT_NAME
    sra.font.size = Pt(8.6)
    sra.font.italic = True
    sra.font.color.rgb = SLATE

    add_heading(sdoc, "Supplementary Note A. Experimental Isolation Matrix, Locked Model Registry, and Provenance", level=1)
    add_body(
        sdoc,
        "Tables S1–S3 document strict target-label isolation guarantees across all pipeline stages, locked hyperparameters and random seeds across all 9 model families, and exact file-to-table provenance on branch paper-benchmark-release.",
    )
    add_table(
        sdoc,
        "Table S1. Stage-wise data access and target-label isolation matrix across all PhantomTrace experimental protocols.",
        ["Stage", "Source Train", "Source Val", "Target Inputs Consumed", "Target Labels?", "Evaluation Scope"],
        [
            ["E1–E2 Benchmark & DoS", "train.parquet", "val.parquet (cutoff/Platt)", "None (zero-shot)", "Never", "Full test across 28 cohorts"],
            ["E3 PSRI Profiling", "Subsampled (≤15k)", "val (score shift)", "Full unlabeled test (D_T^unlabeled)", "Never", "Fail label (MCC<0.2) over 351 runs"],
            ["E4 Adaptation & Gating", "train.parquet", "val.parquet (π̂_S quantile)", "50% target_adapt (seed=42 split)", "Never", "Held-out 50% target_eval (5 seeds)"],
            ["A1–A3 Forensic Ablations", "train.parquet", "val.parquet", "Same 50% target_adapt / test unwrap", "Never", "Exact matched splits & seeds"],
            ["Offline Calib Bounds", "train.parquet", "val.parquet (Platt/Iso)", "Oracle inspects target prior/labels", "Diagnostic Only", "Quarantined upper bounds (Table S6)"],
        ],
        col_widths=[1.20, 0.96, 1.15, 1.32, 0.80, 1.40],
        font_size=6.2,
    )
    add_table(
        sdoc,
        "Table S2. Complete locked 9-model hyperparameter, scaling, validation, and seed registry (configs/benchmark.yaml, src/models.py).",
        ["Model Family", "Locked Hyperparameters", "Scaling", "Threshold / Calibration", "Determinism & Seeds"],
        [
            ["Random Forest", "n_estimators=100, class_weight='balanced'", "No", "Default p ≥ 0.50", "Stochastic (10 seeds)"],
            ["XGBoost", "n_estimators=150, max_depth=5, lr=0.10, subsample=0.85, colsample_bytree=0.85", "No", "Default p ≥ 0.50", "Stochastic (10 seeds)"],
            ["LightGBM", "n_estimators=200, max_depth=6, lr=0.05, sub=0.85, col=0.85, balanced", "No", "Default p ≥ 0.50", "Stochastic (10 seeds)"],
            ["CatBoost", "iterations=300, depth=6, lr=0.05, rsm=0.85, auto_class_weights='Balanced'", "No", "Default p ≥ 0.50", "Stochastic (10 seeds)"],
            ["SVM (RBF+Platt)", "C=1.0, kernel='rbf', probability=False", "StandardScaler", "Val L-BFGS logistic Platt", "Deterministic (1 fit/split)"],
            ["Isolation Forest", "n_estimators=100, contamination=0.10, train_mean_sign polarity", "StandardScaler", "Val F1-optimal cutoff", "Stochastic (10 seeds)"],
            ["MLP", "hidden_layer_sizes=(100,), max_iter=200, early_stopping=True", "StandardScaler", "Default p ≥ 0.50", "Stochastic (10 seeds)"],
            ["Benign Autoencoder", "[d, 16, 4, 16, d], 20 epochs, Adam lr=1e-3, bs=512, benign_only", "StandardScaler", "Val F1 cutoff log1p(MSE)", "Stochastic (10 seeds)"],
            ["FT-Transformer", "d_token=24, 4 heads, 2 layers, dropout=0.1, 15 ep, AdamW lr=2e-3, wBCE", "StandardScaler", "Val-early-stop, p ≥ 0.50", "Stochastic (10 seeds)"],
        ],
        col_widths=[1.05, 2.52, 0.78, 1.25, 1.23],
        font_size=6.1,
    )
    add_table(
        sdoc,
        "Table S3. Code-to-artifact provenance map (Branch: paper-benchmark-release; Python 3.14.4, PyTorch 2.15.0+cpu, scikit-learn 1.7.2).",
        ["Script / Module", "JSON / Output Artifact", "Manuscript & Supplementary Coverage"],
        [
            ["experiments/00_build_splits.py, 07_v5_hikari_external.py", "results/v4_splits_report.json, splits/*", "Tables 2, 3, S1; Figs 1, 4a"],
            ["experiments/01_primary_and_lodo.py, 07_v5_hikari_external.py", "results/metrics/primary_benchmark.json, dos_cross_dataset.json", "Tables 4, 5, 7, S4, S5; Figs 2, 8a"],
            ["experiments/02_operational_and_calib.py", "results/metrics/operational_prevalence.json", "Tables 13, S11; Fig 7"],
            ["experiments/03_ablations_unit_dedup.py", "results/ablation/unit_cleaning_dedup.json", "Tables 14 (top), S9"],
            ["experiments/04_adaptation_benchmark.py", "results/calibration/v4_calibration_adaptation.json", "Tables 10, 11, S6, S10; Fig 6"],
            ["experiments/05_psri_validation.py", "results/metrics/psri_loco_validation.json", "Tables 8, 9; Figs 3a, 5"],
            ["experiments/06_attribution_and_stats.py", "results/metrics/v4_statistics_and_shift.json, v4_importance.json", "Tables 5, 6, 14, S8, S13; Figs 3b, 4b, 8b"],
            ["experiments/08_v5_forensic_ablations.py", "results/ablation/v5_forensic_ablations.json", "Tables 3, 8, 9, 11, 12, 15, S7, S12; Figs 5b, 6"],
            ["scripts/make_tables.py, make_figures.py, build_paper.py", "16 CSVs, 8 PNG/PDFs, PhantomTrace_Final_Paper_V7.docx + Supplementary", "Deterministic full-document generation"],
        ],
        col_widths=[2.18, 2.38, 2.27],
        font_size=6.1,
    )

    add_heading(sdoc, "Supplementary Note B. Complete Remaining Benchmark, Schema, and Calibration-Bound Tables", level=1)
    s4_rows = []
    t4_set = set(t4_cohorts)
    t4_mset = set(t4_mods)
    for cname, sdict in prim["results"].items():
        ap = prim["all_positive_reference"][cname]["f1"]
        for m in ["random_forest", "xgboost", "lightgbm", "catboost", "svm", "isolation_forest", "mlp", "autoencoder", "ft_transformer"]:
            if cname in t4_set and m in t4_mset:
                continue
            d = sdict["5_core"][m]
            s4_rows.append([
                f"Recon: {cname} ({ap:.3f})", MODEL_LABELS[m],
                fmt_pm(d["f1"]["mean"], d["f1"]["std"], det=(m == "svm")),
                f"{d['mcc']['mean']:+.4f}", f"{d['balanced_accuracy']['mean']:.4f}",
                f"{d['roc_auc']['mean']:.4f}", f"{d['fpr']['mean']:.4f}", f"{d['ece']['mean']:.4f}",
            ])
    t7_set = {"dos_time_wise", "dos_host_wise_balanced", "dos_unsw_to_cic", "dos_cic_to_unsw", "dos_unsw_to_ton", "dos_cic17_to_cic18"}
    t7_mset = {"random_forest", "xgboost", "catboost", "isolation_forest", "mlp", "ft_transformer"}
    for cname, sdict in dos["results"].items():
        ap = dos["all_positive_reference"][cname]["f1"]
        for m in ["random_forest", "xgboost", "lightgbm", "catboost", "svm", "isolation_forest", "mlp", "autoencoder", "ft_transformer"]:
            if cname in t7_set and m in t7_mset:
                continue
            d = sdict["5_core"][m]
            s4_rows.append([
                f"DoS: {cname} ({ap:.3f})", MODEL_LABELS[m],
                fmt_pm(d["f1"]["mean"], d["f1"]["std"], det=(m == "svm")),
                f"{d['mcc']['mean']:+.4f}", f"{d['balanced_accuracy']['mean']:.4f}",
                f"{d['roc_auc']['mean']:.4f}", f"{d['fpr']['mean']:.4f}", f"{d['ece']['mean']:.4f}",
            ])
    add_table(
        sdoc,
        "Table S4. Complete remaining 5-core benchmark cells across all 20 Reconnaissance/External/LODO cohorts and 8 DoS cohorts (complementing Tables 4 and 7).",
        ["Cohort (AllPos F1)", "Model", "F1 (Mean ± SD)", "MCC", "BA", "ROC-AUC", "FPR", "ECE"],
        s4_rows,
        col_widths=[1.62, 1.06, 1.12, 0.56, 0.54, 0.63, 0.65, 0.65],
        font_size=5.8,
        right_align_cols={3, 4, 5, 6, 7},
    )

    t5_set = {"time_wise", "host_wise_balanced", "unsw_to_cic", "cic_to_unsw", "cic17_to_cic18", "unsw_to_ton", "hikari_21_to_22_longitudinal", "cic17_to_hikari21"}
    t5_mset = {"random_forest", "xgboost", "svm", "isolation_forest", "mlp", "ft_transformer"}
    s5_rows = []
    for c, sdict in prim["results"].items():
        if "11_si" not in sdict:
            continue
        for m in ["random_forest", "xgboost", "lightgbm", "catboost", "svm", "isolation_forest", "mlp", "autoencoder", "ft_transformer"]:
            if c in t5_set and m in t5_mset:
                continue
            d5, d11 = sdict["5_core"][m], sdict["11_si"][m]
            s5_rows.append([
                c, MODEL_LABELS[m],
                f"{d5['mcc']['mean']:+.4f}", f"{d11['mcc']['mean']:+.4f}", f"{d11['mcc']['mean']-d5['mcc']['mean']:+.4f}",
                f"{d5['roc_auc']['mean']:.4f}", f"{d11['roc_auc']['mean']:.4f}",
                f"{d5['fpr']['mean']:.4f} / {d11['fpr']['mean']:.4f}",
            ])
    add_table(
        sdoc,
        "Table S5. Complete remaining 11-SI schema-sensitivity cells across all 11 supported cohorts and 9 model families (complementing Table 5).",
        ["Cohort", "Model", "5_core MCC", "11_si MCC", "ΔMCC", "5_core ROC", "11_si ROC", "FPR (5c / 11s)"],
        s5_rows,
        col_widths=[1.30, 1.06, 0.70, 0.70, 0.62, 0.68, 0.68, 1.09],
        font_size=5.9,
        right_align_cols={2, 3, 4, 5, 6},
    )

    s6_rows = []
    for coh, mdict in cal["calibration_bounds"].items():
        for m, cd in mdict.items():
            s6_rows.append([
                coh, MODEL_LABELS[m],
                f"{cd['uncalibrated']['mcc']['mean']:+.4f} ({cd['uncalibrated']['ece']['mean']:.3f})",
                f"{cd['platt_source']['mcc']['mean']:+.4f} ({cd['platt_source']['ece']['mean']:.3f})",
                f"{cd['isotonic_source']['mcc']['mean']:+.4f} ({cd['isotonic_source']['ece']['mean']:.3f})",
                f"{cd['prevalence_adjusted_oracle']['mcc']['mean']:+.4f} ({cd['prevalence_adjusted_oracle']['ece']['mean']:.3f})",
                f"{cd['target_optimal_oracle']['mcc']['mean']:+.4f} (th={cd['target_optimal_oracle']['th']['mean']:.2f})",
            ])
    add_table(
        sdoc,
        "Table S6. Complete offline calibration and target-oracle threshold diagnostic bounds across 5 cohorts × 6 models (5 seeds; parentheses report ECE or oracle threshold).",
        ["Cohort", "Model", "Uncalib (ECE)", "Src Platt (ECE)", "Src Iso (ECE)", "Prev-Adj Oracle", "Target-Opt Oracle"],
        s6_rows,
        col_widths=[1.05, 0.94, 0.96, 0.96, 0.96, 0.95, 1.01],
        font_size=5.9,
        right_align_cols={2, 3, 4, 5, 6},
    )

    add_heading(sdoc, "Supplementary Note C. PSRI Redundancy Matrix, Extended Cluster CIs, Duplicate Caps, & Operational Sweeps", level=1)
    cm_p = fa["a3_lotdo_and_psri_diagnostics"]["component_spearman_pooled_351"]
    cm_cols = ["r_schema", "r_supp", "r_w1", "r_ood", "r_cov", "r_score_w1", "baseline_mmd", "psri_shift_nor", "psri_pf_nor"]
    cm_short = ["r_sch", "r_sup", "r_w1", "r_ood", "r_cov", "r_scr", "MMD", "PSRI_O", "PSRI_PF"]
    s7_rows = [[r_l] + [f"{cm_p[r_k][c_k]:+.3f}" for c_k in cm_cols] for r_k, r_l in zip(cm_cols, cm_short)]
    add_table(
        sdoc,
        "Table S7. PSRI and baseline Spearman rank-correlation matrix across all N = 351 model-cohort observations.",
        ["Metric"] + cm_short,
        s7_rows,
        col_widths=[0.71] + [0.68] * 9,
        font_size=6.1,
        right_align_cols=set(range(1, 10)),
    )

    t6_cohs = {"time_wise", "host_wise", "host_wise_balanced", "unsw_to_cic", "unsw_to_ton", "hikari_21_to_22_longitudinal", "cic17_to_hikari21"}
    t6_mods = {"random_forest", "xgboost", "catboost", "svm", "mlp"}
    s8_rows = []
    for c, cis in stats["bootstrap_cis_95"].items():
        ca = stats["cluster_audits"][c]
        cs = ca["ip_cluster_stats"] if ca["ip_cluster_stats"] else ca["pattern_cluster_stats"]
        lbl_t = f"IP:{cs['kish_n_eff']:.1f}" if ca["ip_cluster_stats"] else f"Pat:{cs['kish_n_eff']:.1f}"
        for m in ["random_forest", "xgboost", "lightgbm", "catboost", "svm", "isolation_forest", "mlp", "autoencoder", "ft_transformer"]:
            if c in t6_cohs and m in t6_mods:
                continue
            if m not in cis:
                continue
            b = cis[m]["mcc_ci95"]
            db = stats["dedup_bootstrap_cis_95"][c][m]["mcc_ci95"]
            wc = stats["worst_cluster_tails"].get(c, {}).get(m, {})
            wc_s = f"{wc['worst_cluster_recall']:.2f}/{wc['worst_cluster_fpr']:.2f}" if wc else "—"
            s8_rows.append([f"{c} ({lbl_t})", MODEL_LABELS[m], fmt_ci(b[0], b[1]), fmt_ci(db[0], db[1]), wc_s])
    add_table(
        sdoc,
        "Table S8. Remaining stratified IP-cluster and flow-level 95% bootstrap confidence intervals across all 13 audited cohorts (complementing Table 6).",
        ["Cohort (N_eff)", "Model", "Cluster/Flow MCC CI", "Unique-5c MCC CI", "Worst Rec/FPR"],
        s8_rows,
        col_widths=[1.72, 1.12, 1.48, 1.48, 1.03],
        font_size=5.8,
        right_align_cols={4},
    )

    s9_rows = []
    for uk, ulbl in [
        ("unsw_to_cic_si_11", "Units: unsw_to_cic (SI 11_si)"),
        ("unsw_to_cic_uncorrected_11", "Units: unsw_to_cic (Uncorr. μs)"),
        ("cic_to_unsw_si_11", "Units: cic_to_unsw (SI 11_si)"),
        ("cic_to_unsw_uncorrected_11", "Units: cic_to_unsw (Uncorr. μs)"),
    ]:
        for m, d in ab["unit_ablation"][uk].items():
            s9_rows.append([ulbl, MODEL_LABELS[m], f"{d['f1']['mean']:.4f}", f"{d['mcc']['mean']:+.4f}", f"{d['roc_auc']['mean']:.4f}", f"{d['fpr']['mean']:.4f}"])
    for ck, clbl in [
        ("cap_1", "Dup Cap k≤1 (N=241k, π=.0047)"),
        ("cap_2", "Dup Cap k≤2 (N=255k, π=.0060)"),
        ("cap_5", "Dup Cap k≤5 (N=271k, π=.0078)"),
        ("cap_10", "Dup Cap k≤10 (N=282k, π=.0101)"),
        ("uncapped", "Uncapped ∞ (N=448k, π=.3554)"),
    ]:
        co = ab["duplicate_caps"][ck]
        for m, d in co["models_5core"].items():
            s9_rows.append([clbl, MODEL_LABELS[m], f"{d['f1']['mean']:.4f}", f"{d['mcc']['mean']:+.4f}", f"{d['roc_auc']['mean']:.4f}", f"{d['fpr']['mean']:.4f}"])
    add_table(
        sdoc,
        "Table S9. Complete 11-SI unit-mismatch counterfactual and duplicate-cap sweep (k = 1..∞ on UNSW→CIC, 10 seeds; confounded with π shift as isolated in Table 14).",
        ["Ablation Condition", "Model", "F1", "MCC", "ROC-AUC", "FPR"],
        s9_rows,
        col_widths=[2.25, 1.15, 0.85, 0.86, 0.86, 0.86],
        font_size=5.9,
        right_align_cols={2, 3, 4, 5},
    )

    s10_rows = []
    for coh in ["cic17_to_cic18", "dos_cic_to_unsw", "unsw_to_hikari21"]:
        ap = (prim["all_positive_reference"].get(coh) or dos["all_positive_reference"].get(coh) or {})["f1"]
        md = cal["inductive_adaptation"][coh]["methods"]
        for meth in ["none", "robust", "quantile", "coral", "sinkhorn_ot", "mmd_gated", "psri_gated"]:
            for m in ["random_forest", "xgboost", "svm", "mlp"]:
                d = md[meth][m]
                s10_rows.append([
                    f"{coh} ({ap:.3f})", meth, MODEL_LABELS[m],
                    f"{d['mcc']['mean']:+.4f}", f"{d['f1']['mean']:.4f}", f"{d['roc_auc']['mean']:.4f}",
                    f"{d['fpr']['mean']:.4f}", f"{d['alerts_per_10k']['mean']:.1f}",
                ])
    add_table(
        sdoc,
        "Table S10. Remaining inductive adaptation cohorts omitted from compact Table 10 (cic17_to_cic18, dos_cic_to_unsw, unsw_to_hikari21; held-out 50% target_eval, 5 seeds).",
        ["Cohort (AllPos)", "Method", "Model", "MCC", "F1", "ROC-AUC", "FPR", "Alerts/10k"],
        s10_rows,
        col_widths=[1.36, 0.88, 0.96, 0.65, 0.64, 0.72, 0.65, 0.97],
        font_size=5.8,
        right_align_cols={3, 4, 5, 6, 7},
    )

    s11_rows = []
    for coh in oper["results"]:
        for pk, pstr in [("prev_0.001", "0.1%"), ("prev_0.01", "1.0%"), ("prev_0.05", "5.0%"), ("prev_0.1", "10.0%")]:
            if coh in {"time_wise", "host_wise_balanced", "cic17_to_cic18", "unsw_to_cic"} and pk != "prev_0.05":
                continue
            for m in ["random_forest", "xgboost", "catboost", "svm", "mlp"]:
                d = oper["results"][coh][pk]["models"][m]
                s11_rows.append([
                    coh, pstr, MODEL_LABELS[m],
                    fmt_pm(d["f1"]["mean"], d["f1"]["std"]), f"{d['mcc']['mean']:+.4f}",
                    f"{d['fpr']['mean']:.4f}", f"{d['alerts_per_10k']['mean']:.1f}",
                    f"{d['precision_at_1000']['mean']:.4f}", f"{d['ece']['mean']:.4f}",
                ])
    add_table(
        sdoc,
        "Table S11. Extended 20-draw operational prevalence sweeps (5.0% base rate on Table 13 cohorts plus complete 0.1%–10% sweeps on time_wise_ip_disjoint and cic_to_unsw).",
        ["Cohort", "Prev", "Model", "F1 (20-Draw)", "MCC", "FPR", "Alerts/10k", "P@1000", "ECE"],
        s11_rows,
        col_widths=[1.25, 0.44, 0.94, 1.00, 0.60, 0.60, 0.71, 0.65, 0.64],
        font_size=5.8,
        right_align_cols={4, 5, 6, 7, 8},
    )

    add_heading(sdoc, "Supplementary Note D. Complete 54-Cell NF-ToN-IoT-v2 uint32 Unwrap Audit & Extended Shift Diagnostics", level=1)
    s12_rows = []
    for tc, co in ton_u.items():
        pr = co["psri_raw_vs_unwrapped"]
        ps_txt = f"{pr['psri_pf_raw']:.3f}→{pr['psri_pf_unwrapped']:.3f}"
        sc_lbl = f"{tc} ({'2-side' if co['unwrapped_both_sides'] else 'Tgt'})"
        for m in ["random_forest", "xgboost", "lightgbm", "catboost", "svm", "isolation_forest", "mlp", "autoencoder", "ft_transformer"]:
            mv = co["models"][m]
            r, u = mv["as_published"], mv["uint32_unwrapped"]
            s12_rows.append([
                sc_lbl, ps_txt, MODEL_LABELS[m],
                f"{r['mcc_mean']:+.4f}", f"{u['mcc_mean']:+.4f}", f"{mv['delta_mcc']:+.4f}",
                f"{r['roc_auc_mean']:.4f}", f"{u['roc_auc_mean']:.4f}", f"{mv['delta_roc_auc']:+.4f}",
            ])
    add_table(
        sdoc,
        "Table S12. Complete 54-cell NF-ToN-IoT-v2 uint32 duration wraparound unwrap diagnostic across all 6 ToN cohorts × 9 models (10 seeds; 5-core).",
        ["ToN Cohort (Scope)", "PSRI_PF Raw→Unw", "Model", "Raw MCC", "Unw MCC", "ΔMCC", "Raw ROC", "Unw ROC", "ΔROC"],
        s12_rows,
        col_widths=[1.46, 0.90, 0.96, 0.59, 0.59, 0.57, 0.60, 0.60, 0.56],
        font_size=5.7,
        right_align_cols={3, 4, 5, 6, 7, 8},
    )

    s13_rows = []
    for dir_k, flist in stats["feature_shift_diagnostics"].items():
        for r in flist[3:6]:
            s13_rows.append([
                dir_k, r["feature"],
                f"{r['src_mean']:.2f}", f"{r['tgt_mean']:.2f}",
                f"{r['ecdf_w1']:.4f}", f"{r['ood_tail']:.4f}", f"{r['ks_statistic']:.4f}",
            ])
    add_table(
        sdoc,
        "Table S13. Extended scale-free distribution shift ranks 4–6 per audited direction (complementing top ranks in Table 14).",
        ["Direction", "Feature", "Src Mean", "Tgt Mean", "ECDF-W1", "OOD-Tail", "KS Stat"],
        s13_rows,
        col_widths=[1.25, 1.35, 0.85, 0.85, 0.85, 0.85, 0.83],
        font_size=6.0,
        right_align_cols={2, 3, 4, 5, 6},
    )

    OUT_SUPP_REPO.parent.mkdir(parents=True, exist_ok=True)
    sdoc.save(str(OUT_SUPP_REPO))
    if OUT_SUPP_DL.parent.exists():
        sdoc.save(str(OUT_SUPP_DL))

    return OUT_MAIN_REPO, OUT_SUPP_REPO


if __name__ == "__main__":
    m_path, s_path = build_paper()
    print(f"Built V7 Main -> {m_path} ({m_path.stat().st_size:,} bytes)")
    print(f"Built V7 Supp -> {s_path} ({s_path.stat().st_size:,} bytes)")
