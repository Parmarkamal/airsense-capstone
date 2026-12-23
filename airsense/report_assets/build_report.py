"""
AirSense — Final Examiner-Grade Gujarat University M.Sc. IT Capstone Report Builder
Outputs: airsense/report_output/AirSense_Capstone_Report_Final.docx

Format & Layout Rules:
  - A4 (210mm x 297mm), Left margin 1.25", Top/Right/Bottom margins 1.0"
  - Font: Bookman Old Style throughout
  - Chapter Title: 22pt Bold | Heading: 16pt Bold | Sub-Heading: 14pt Bold
  - Body: 12pt Normal, Justified, 1.15 line spacing, 6pt after
  - Captions / Footnotes: 10pt Italic
  - Plain-English callout boxes: #F2F6FA fill, #1F3864 left border, 11pt, cantSplit
  - Tables: #E8EEF5 header shading, tblHeader, cantSplit
  - Hard page break before every Front Matter section, Chapter 1-8, and References
  - Dynamic Word TOC field + PAGEREF-linked List of Figures & List of Tables
"""

from __future__ import annotations

import re
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches, Mm, Pt, RGBColor

AIRSENSE_ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = AIRSENSE_ROOT / "report_assets"
FIG_DIR = ASSETS_DIR / "figures"
LOGO_DIR = ASSETS_DIR / "logos"
OUT_DIR = AIRSENSE_ROOT / "report_output"
OUT_DIR.mkdir(parents=True, exist_ok=True)
OUT_DOCX = OUT_DIR / "AirSense_Capstone_Report_Final.docx"

FONT_NAME = "Bookman Old Style"
NAVY = RGBColor(0x1F, 0x38, 0x64)
ACCENT = RGBColor(0x2E, 0x5C, 0x9A)
DARK = RGBColor(0x1E, 0x29, 0x3B)
MUTED = RGBColor(0x47, 0x55, 0x69)

BOOKMARK_ID = 100
FIGURE_REFS: list[tuple[str, str, str]] = []
TABLE_REFS: list[tuple[str, str, str]] = []


# ── XML & Styling Helpers ─────────────────────────────────────────────────────

def clean_text(text: str) -> str:
    return text.replace("`", "")


def set_run_font(
    run,
    size_pt: float,
    bold: bool = False,
    italic: bool = False,
    color: RGBColor = DARK,
    subscript: bool = False,
    superscript: bool = False,
    font_name: str = FONT_NAME,
) -> None:
    run.font.name = font_name
    run.font.size = Pt(size_pt)
    run.bold = bold
    run.italic = italic
    run.font.color.rgb = color
    if subscript:
        run.font.subscript = True
    if superscript:
        run.font.superscript = True
    rPr = run._r.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.insert(0, rFonts)
    for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rFonts.set(qn(attr), font_name)


def add_rich_runs(
    p,
    text: str,
    size_pt: float,
    bold: bool = False,
    italic: bool = False,
    color: RGBColor = DARK,
    font_name: str = FONT_NAME,
) -> None:
    """Support _{sub} and ^{sup} inline markers cleanly."""
    text = clean_text(text)
    parts = re.split(r"(_\{[^}]+\}|\^\{[^}]+\})", text)
    for part in parts:
        if not part:
            continue
        if part.startswith("_{") and part.endswith("}"):
            r = p.add_run(part[2:-1])
            set_run_font(r, size_pt, bold=bold, italic=italic, color=color, subscript=True, font_name=font_name)
        elif part.startswith("^{") and part.endswith("}"):
            r = p.add_run(part[2:-1])
            set_run_font(r, size_pt, bold=bold, italic=italic, color=color, superscript=True, font_name=font_name)
        else:
            r = p.add_run(part)
            set_run_font(r, size_pt, bold=bold, italic=italic, color=color, font_name=font_name)


def configure_a4_section(section, restart_num: int | None = None, num_fmt: str = "decimal") -> None:
    section.page_width = Mm(210)
    section.page_height = Mm(297)
    section.left_margin = Inches(1.25)
    section.right_margin = Inches(1.0)
    section.top_margin = Inches(1.0)
    section.bottom_margin = Inches(1.0)
    section.header_distance = Inches(0.45)
    section.footer_distance = Inches(0.45)

    sectPr = section._sectPr
    pgNumType = sectPr.find(qn("w:pgNumType"))
    if pgNumType is None:
        pgNumType = OxmlElement("w:pgNumType")
        sectPr.append(pgNumType)
    pgNumType.set(qn("w:fmt"), num_fmt)
    if restart_num is not None:
        pgNumType.set(qn("w:start"), str(restart_num))
    elif qn("w:start") in pgNumType.attrib:
        del pgNumType.attrib[qn("w:start")]


def add_field(
    p,
    field_instr: str,
    placeholder: str = "1",
    size_pt: float = 10.5,
    bold: bool = False,
    italic: bool = False,
    color: RGBColor = DARK,
) -> None:
    run_begin = p.add_run()
    set_run_font(run_begin, size_pt, bold, italic, color)
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    run_begin._r.append(fld_begin)

    run_instr = p.add_run()
    set_run_font(run_instr, size_pt, bold, italic, color)
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = f" {field_instr} "
    run_instr._r.append(instr)

    run_sep = p.add_run()
    set_run_font(run_sep, size_pt, bold, italic, color)
    fld_sep = OxmlElement("w:fldChar")
    fld_sep.set(qn("w:fldCharType"), "separate")
    run_sep._r.append(fld_sep)

    run_val = p.add_run(placeholder)
    set_run_font(run_val, size_pt, bold, italic, color)

    run_end = p.add_run()
    set_run_font(run_end, size_pt, bold, italic, color)
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    run_end._r.append(fld_end)


def set_page_number_footer(section) -> None:
    footer = section.footer
    footer.is_linked_to_previous = False
    p = footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)
    add_field(p, "PAGE", placeholder="1", size_pt=10.5, color=MUTED)


def set_running_header(section, text: str) -> None:
    hdr = section.header
    hdr.is_linked_to_previous = False
    p = hdr.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(2)
    r = p.add_run(text)
    set_run_font(r, 9.0, italic=True, color=MUTED)
    pPr = p._p.get_or_add_pPr()
    pBdr = parse_xml(f'<w:pBdr {nsdecls("w")}><w:bottom w:val="single" w:sz="4" w:space="4" w:color="CBD5E1"/></w:pBdr>')
    pPr.append(pBdr)


def clear_header_footer(section) -> None:
    section.header.is_linked_to_previous = False
    section.footer.is_linked_to_previous = False
    section.header.paragraphs[0].text = ""
    section.footer.paragraphs[0].text = ""


def add_bookmark(p, name: str) -> None:
    global BOOKMARK_ID
    BOOKMARK_ID += 1
    bm_id = str(BOOKMARK_ID)
    start = OxmlElement("w:bookmarkStart")
    start.set(qn("w:id"), bm_id)
    start.set(qn("w:name"), name)
    end = OxmlElement("w:bookmarkEnd")
    end.set(qn("w:id"), bm_id)
    p._p.insert(0, start)
    p._p.append(end)


def set_cell_shading(cell, hex_color: str) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{hex_color}"/>')
    tcPr.append(shd)


def set_cell_margins(cell, top=80, bottom=80, left=110, right=110) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = OxmlElement("w:tcMar")
    for side, val in (("top", top), ("bottom", bottom), ("left", left), ("right", right)):
        node = OxmlElement(f"w:{side}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tcMar.append(node)
    tcPr.append(tcMar)


def set_table_borders(table, color: str = "CBD5E1") -> None:
    tblPr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'  <w:top w:val="single" w:sz="6" w:space="0" w:color="{color}"/>'
        f'  <w:bottom w:val="single" w:sz="8" w:space="0" w:color="1F3864"/>'
        f'  <w:left w:val="single" w:sz="4" w:space="0" w:color="{color}"/>'
        f'  <w:right w:val="single" w:sz="4" w:space="0" w:color="{color}"/>'
        f'  <w:insideH w:val="single" w:sz="4" w:space="0" w:color="{color}"/>'
        f'  <w:insideV w:val="single" w:sz="4" w:space="0" w:color="{color}"/>'
        f'</w:tblBorders>'
    )
    tblPr.append(borders)


def remove_table_borders(table) -> None:
    tblPr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'  <w:top w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        f'  <w:bottom w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        f'  <w:left w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        f'  <w:right w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        f'  <w:insideH w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        f'  <w:insideV w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        f'</w:tblBorders>'
    )
    tblPr.append(borders)


def set_row_cant_split(row) -> None:
    trPr = row._tr.get_or_add_trPr()
    trPr.append(OxmlElement("w:cantSplit"))


def set_row_header(row) -> None:
    trPr = row._tr.get_or_add_trPr()
    trPr.append(OxmlElement("w:tblHeader"))


# ── Content Builders ──────────────────────────────────────────────────────────

def add_chapter(doc: Document, title: str, page_break: bool = True) -> None:
    p = doc.add_paragraph(style="Heading 1")
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.page_break_before = page_break
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(12)
    p.paragraph_format.keep_with_next = True
    r = p.add_run(title)
    set_run_font(r, 22, bold=True, color=NAVY)
    pPr = p._p.get_or_add_pPr()
    pBdr = parse_xml(f'<w:pBdr {nsdecls("w")}><w:bottom w:val="single" w:sz="12" w:space="6" w:color="1F3864"/></w:pBdr>')
    pPr.append(pBdr)


def add_front_heading(doc: Document, title: str, page_break: bool = True) -> None:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.page_break_before = page_break
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(14)
    p.paragraph_format.keep_with_next = True
    r = p.add_run(title)
    set_run_font(r, 18, bold=True, color=NAVY)


def add_h2(doc: Document, title: str) -> None:
    p = doc.add_paragraph(style="Heading 2")
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.space_before = Pt(12)
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.keep_with_next = True
    r = p.add_run(title)
    set_run_font(r, 16, bold=True, color=NAVY)


def add_h3(doc: Document, title: str) -> None:
    p = doc.add_paragraph(style="Heading 3")
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.space_before = Pt(10)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.keep_with_next = True
    r = p.add_run(title)
    set_run_font(r, 14, bold=True, color=ACCENT)


def add_body(doc: Document, text: str, bold_prefix: str = "", space_after: float = 6.0) -> None:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p.paragraph_format.line_spacing = 1.15
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(space_after)
    if bold_prefix:
        add_rich_runs(p, bold_prefix, 12, bold=True, color=DARK)
    add_rich_runs(p, text, 12, color=DARK)


def add_callout(doc: Document, heading: str, lines: list[str] | str) -> None:
    """Clean examiner-friendly callout box (#F2F6FA fill, #1F3864 left border, 11pt, cantSplit)."""
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.autofit = False
    tbl.columns[0].width = Inches(5.95)
    cell = tbl.cell(0, 0)
    cell.width = Inches(5.95)
    set_cell_shading(cell, "F2F6FA")
    set_cell_margins(cell, top=110, bottom=110, left=150, right=140)
    tcPr = cell._tc.get_or_add_tcPr()
    tcBorders = parse_xml(
        f'<w:tcBorders {nsdecls("w")}>'
        f'  <w:top w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/>'
        f'  <w:bottom w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/>'
        f'  <w:left w:val="single" w:sz="24" w:space="0" w:color="1F3864"/>'
        f'  <w:right w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/>'
        f'</w:tcBorders>'
    )
    tcPr.append(tcBorders)
    set_row_cant_split(tbl.rows[0])

    if isinstance(lines, str):
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        p.paragraph_format.line_spacing = 1.15
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        add_rich_runs(p, f"{heading}: ", 11, bold=True, color=NAVY)
        add_rich_runs(p, lines, 11, italic=False, color=DARK)
    else:
        p0 = cell.paragraphs[0]
        p0.alignment = WD_ALIGN_PARAGRAPH.LEFT
        p0.paragraph_format.space_before = Pt(0)
        p0.paragraph_format.space_after = Pt(4)
        add_rich_runs(p0, heading, 11, bold=True, color=NAVY)
        for idx, line in enumerate(lines):
            pi = cell.add_paragraph()
            pi.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            pi.paragraph_format.line_spacing = 1.15
            pi.paragraph_format.left_indent = Inches(0.18)
            pi.paragraph_format.space_before = Pt(0)
            pi.paragraph_format.space_after = Pt(0 if idx == len(lines) - 1 else 3)
            add_rich_runs(pi, line, 11, color=DARK)

    spacer = doc.add_paragraph()
    spacer.paragraph_format.space_before = Pt(0)
    spacer.paragraph_format.space_after = Pt(5)


def add_plain_english(doc: Document, topic: str, text: str) -> None:
    add_callout(doc, f"In Plain English ({topic})", text)


def add_bullet(doc: Document, bold_prefix: str, text: str) -> None:
    p = doc.add_paragraph(style="List Bullet")
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p.paragraph_format.line_spacing = 1.15
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(4)
    if bold_prefix:
        add_rich_runs(p, bold_prefix, 12, bold=True, color=DARK)
    add_rich_runs(p, text, 12, color=DARK)


def add_numbered_item(doc: Document, number: int, bold_prefix: str, text: str) -> None:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p.paragraph_format.left_indent = Inches(0.28)
    p.paragraph_format.first_line_indent = Inches(-0.22)
    p.paragraph_format.line_spacing = 1.15
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(4)
    rn = p.add_run(f"{number}. ")
    set_run_font(rn, 12, bold=True, color=NAVY)
    if bold_prefix:
        add_rich_runs(p, bold_prefix, 12, bold=True, color=DARK)
    add_rich_runs(p, text, 12, color=DARK)


def add_formula(doc: Document, formula: str) -> None:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(6)
    add_rich_runs(p, formula, 12, bold=True, color=NAVY, font_name="Cambria Math")


def add_styled_table(
    doc: Document,
    label: str,
    caption: str,
    headers: list[str],
    rows: list[list[str]],
    col_widths_in: list[float],
    bold_last_row: bool = False,
    font_size: float = 10.5,
) -> None:
    bm_name = "tbl_" + label.lower().replace(" ", "_").replace(".", "_")
    TABLE_REFS.append((label, caption, bm_name))

    cap_p = doc.add_paragraph()
    cap_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cap_p.paragraph_format.space_before = Pt(6)
    cap_p.paragraph_format.space_after = Pt(4)
    cap_p.paragraph_format.keep_with_next = True
    add_bookmark(cap_p, bm_name)
    r_lbl = cap_p.add_run(f"{label}: ")
    set_run_font(r_lbl, 10, bold=True, italic=True, color=NAVY)
    add_rich_runs(cap_p, caption, 10, italic=True, color=DARK)

    tbl = doc.add_table(rows=len(rows) + 1, cols=len(headers))
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.autofit = False
    set_table_borders(tbl)

    hdr_row = tbl.rows[0]
    set_row_header(hdr_row)
    set_row_cant_split(hdr_row)
    for j, htext in enumerate(headers):
        cell = hdr_row.cells[j]
        cell.width = Inches(col_widths_in[j])
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        set_cell_shading(cell, "E8EEF5")
        set_cell_margins(cell, top=80, bottom=80, left=95, right=95)
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.line_spacing = 1.08
        p.paragraph_format.keep_with_next = True
        add_rich_runs(p, htext, font_size, bold=True, color=NAVY)

    for i, row_vals in enumerate(rows):
        row = tbl.rows[i + 1]
        set_row_cant_split(row)
        is_last = bold_last_row and (i == len(rows) - 1)
        bg = "F8FAFC" if (i % 2 == 1 and not is_last) else ("E8EEF5" if is_last else None)
        for j, val in enumerate(row_vals):
            cell = row.cells[j]
            cell.width = Inches(col_widths_in[j])
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            if bg:
                set_cell_shading(cell, bg)
            set_cell_margins(cell, top=65, bottom=65, left=95, right=95)
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = 1.08
            add_rich_runs(p, val, font_size, bold=is_last, color=NAVY if is_last else DARK)

    sp = doc.add_paragraph()
    sp.paragraph_format.space_before = Pt(0)
    sp.paragraph_format.space_after = Pt(6)


def add_figure(doc: Document, label: str, caption: str, filename: str, width_in: float = 5.85) -> None:
    img_path = FIG_DIR / filename
    if not img_path.exists():
        raise FileNotFoundError(f"Missing figure image: {img_path}")

    bm_name = "fig_" + label.lower().replace(" ", "_").replace(".", "_")
    FIGURE_REFS.append((label, caption, bm_name))

    img_p = doc.add_paragraph()
    img_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    img_p.paragraph_format.space_before = Pt(6)
    img_p.paragraph_format.space_after = Pt(4)
    img_p.paragraph_format.keep_with_next = True
    img_p.add_run().add_picture(str(img_path), width=Inches(width_in))

    cap_p = doc.add_paragraph()
    cap_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cap_p.paragraph_format.space_before = Pt(0)
    cap_p.paragraph_format.space_after = Pt(10)
    add_bookmark(cap_p, bm_name)
    r_lbl = cap_p.add_run(f"{label}: ")
    set_run_font(r_lbl, 10, bold=True, italic=True, color=NAVY)
    add_rich_runs(cap_p, caption, 10, italic=True, color=DARK)


# ── Main Document Assembly ────────────────────────────────────────────────────

def build_document() -> None:
    doc = Document()

    normal = doc.styles["Normal"]
    normal.font.name = FONT_NAME
    normal.font.size = Pt(12)
    normal.font.color.rgb = DARK

    for toc_style_name, indent in (("TOC 1", 0.0), ("TOC 2", 0.2), ("TOC 3", 0.4)):
        if toc_style_name in doc.styles:
            st = doc.styles[toc_style_name]
            st.font.name = FONT_NAME
            st.font.size = Pt(10.5 if toc_style_name == "TOC 1" else 10.0)
            st.font.bold = (toc_style_name == "TOC 1")
            st.font.color.rgb = NAVY if toc_style_name == "TOC 1" else DARK
            st.paragraph_format.left_indent = Inches(indent)
            st.paragraph_format.line_spacing = 1.05
            st.paragraph_format.space_before = Pt(1.5 if toc_style_name == "TOC 1" else 0.5)
            st.paragraph_format.space_after = Pt(1.5)

    # ══════════════════════════════════════════════════════════════════════════
    # SECTION 0: COVER / TITLE PAGE (No Page Number)
    # ══════════════════════════════════════════════════════════════════════════
    sec0 = doc.sections[0]
    configure_a4_section(sec0)
    clear_header_footer(sec0)

    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_title.paragraph_format.space_before = Pt(14)
    p_title.paragraph_format.space_after = Pt(18)
    p_title.paragraph_format.line_spacing = 1.25
    set_run_font(
        p_title.add_run(
            "AirSense: Real-Time Urban Air Quality Forecasting and\n"
            "Grounded GenAI Health Advisory System"
        ),
        22,
        bold=True,
        color=NAVY,
    )

    p_by = doc.add_paragraph()
    p_by.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_by.paragraph_format.space_before = Pt(4)
    p_by.paragraph_format.space_after = Pt(8)
    set_run_font(p_by.add_run("By"), 13, italic=True, color=DARK)

    st_tbl = doc.add_table(rows=3, cols=2)
    st_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    st_tbl.autofit = False
    remove_table_borders(st_tbl)
    students = [
        ("Parmar Kamal", "Enrolment No: 202527600007"),
        ("Pandya Krushna", "Enrolment No: 202527600006"),
        ("Jadeja Meetrajsinh", "Enrolment No: 202527600001"),
    ]
    for i, (sname, senr) in enumerate(students):
        c0, c1 = st_tbl.rows[i].cells[0], st_tbl.rows[i].cells[1]
        c0.width, c1.width = Inches(2.6), Inches(2.8)
        set_cell_margins(c0, top=40, bottom=40, left=60, right=60)
        set_cell_margins(c1, top=40, bottom=40, left=60, right=60)
        p0 = c0.paragraphs[0]
        p0.alignment = WD_ALIGN_PARAGRAPH.LEFT
        set_run_font(p0.add_run(sname), 12, bold=True, color=DARK)
        p1 = c1.paragraphs[0]
        p1.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        set_run_font(p1.add_run(senr), 12, color=DARK)

    p_sup_lbl = doc.add_paragraph()
    p_sup_lbl.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_sup_lbl.paragraph_format.space_before = Pt(20)
    p_sup_lbl.paragraph_format.space_after = Pt(4)
    set_run_font(p_sup_lbl.add_run("Under the Supervision of"), 12, color=DARK)

    p_sup = doc.add_paragraph()
    p_sup.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_sup.paragraph_format.space_before = Pt(0)
    p_sup.paragraph_format.space_after = Pt(20)
    set_run_font(p_sup.add_run("Ms. Swati Solanki"), 13, bold=True, color=NAVY)

    p_sub = doc.add_paragraph()
    p_sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_sub.paragraph_format.line_spacing = 1.25
    p_sub.paragraph_format.space_before = Pt(0)
    p_sub.paragraph_format.space_after = Pt(18)
    set_run_font(
        p_sub.add_run(
            "A Report Submitted to\n"
            "Gujarat University\n"
            "In Partial Fulfilment of the Requirements for the Degree of\n"
            "M.Sc. IT Business Intelligence & Analytics (2 Years)"
        ),
        12,
        color=DARK,
    )

    p_dt = doc.add_paragraph()
    p_dt.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_dt.paragraph_format.space_before = Pt(2)
    p_dt.paragraph_format.space_after = Pt(22)
    set_run_font(p_dt.add_run("December 2026"), 13, bold=True, color=NAVY)

    logo_tbl = doc.add_table(rows=1, cols=3)
    logo_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    logo_tbl.autofit = False
    remove_table_borders(logo_tbl)
    for j, (lfile, w_in) in enumerate([
        ("page2_img2_406x158.png", 1.55),
        ("page2_img1_431x535.png", 1.35),
        ("page2_img0_327x327.png", 1.25),
    ]):
        cell = logo_tbl.rows[0].cells[j]
        cell.width = Inches(1.95)
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        lp = LOGO_DIR / lfile
        if lp.exists():
            p.add_run().add_picture(str(lp), width=Inches(w_in))

    p_inst = doc.add_paragraph()
    p_inst.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_inst.paragraph_format.space_before = Pt(12)
    p_inst.paragraph_format.space_after = Pt(0)
    p_inst.paragraph_format.line_spacing = 1.2
    set_run_font(
        p_inst.add_run(
            "Centre for Professional Courses (CPC)\n"
            "Gujarat University, Navrangpura, Ahmedabad, Gujarat, 380009"
        ),
        12,
        bold=True,
        color=NAVY,
    )

    # ══════════════════════════════════════════════════════════════════════════
    # SECTION 1: FRONT MATTER (Roman Numerals i, ii, iii...)
    # ══════════════════════════════════════════════════════════════════════════
    sec1 = doc.add_section(WD_SECTION.NEW_PAGE)
    configure_a4_section(sec1, restart_num=1, num_fmt="lowerRoman")
    clear_header_footer(sec1)
    set_page_number_footer(sec1)

    # ── Pages i–iii: CERTIFICATE (1 individual page per student) ─────────────────
    student_records = [
        ("Parmar Kamal", "202527600007"),
        ("Pandya Krushna", "202527600006"),
        ("Jadeja Meetrajsinh", "202527600001"),
    ]
    for s_idx, (sname, senr_num) in enumerate(student_records):
        if s_idx > 0:
            doc.add_page_break()

        cert_logos = doc.add_table(rows=1, cols=2)
        cert_logos.alignment = WD_TABLE_ALIGNMENT.CENTER
        cert_logos.autofit = False
        remove_table_borders(cert_logos)
        c_left, c_right = cert_logos.rows[0].cells[0], cert_logos.rows[0].cells[1]
        c_left.width, c_right.width = Inches(2.9), Inches(2.9)
        c_left.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        c_right.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        pl = c_left.paragraphs[0]
        pl.alignment = WD_ALIGN_PARAGRAPH.LEFT
        if (LOGO_DIR / "page2_img2_406x158.png").exists():
            pl.add_run().add_picture(str(LOGO_DIR / "page2_img2_406x158.png"), width=Inches(1.45))
        pr = c_right.paragraphs[0]
        pr.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        if (LOGO_DIR / "page2_img1_431x535.png").exists():
            pr.add_run().add_picture(str(LOGO_DIR / "page2_img1_431x535.png"), width=Inches(0.95))

        p_caddr = doc.add_paragraph()
        p_caddr.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_caddr.paragraph_format.space_before = Pt(8)
        p_caddr.paragraph_format.space_after = Pt(12)
        set_run_font(
            p_caddr.add_run(
                "Centre for Professional Courses\n"
                "Gujarat University, Navrangpura, Ahmedabad, Gujarat, 380009"
            ),
            12,
            bold=True,
            color=NAVY,
        )

        add_front_heading(doc, "CERTIFICATE", page_break=False)

        add_body(
            doc,
            "This is to certify that the capstone research work embodied in this project report "
            "entitled “AirSense: Real-Time Urban Air Quality Forecasting and Grounded GenAI Health "
            f"Advisory System” was carried out by {sname} (Enrolment No: {senr_num}) at the "
            "Centre for Professional Courses (CPC) for partial fulfilment of the M.Sc. IT "
            "Business Intelligence & Analytics (2 Years) degree to be awarded by Gujarat "
            "University. This research work has been carried out under my supervision and is to "
            "the satisfaction of the department.",
            space_after=14,
        )

        p_cdp = doc.add_paragraph()
        p_cdp.paragraph_format.space_after = Pt(24)
        p_cdp.paragraph_format.line_spacing = 1.35
        set_run_font(p_cdp.add_run("Date: ____________________\nPlace: Ahmedabad, Gujarat"), 11.5, bold=True, color=DARK)

        sig_tbl = doc.add_table(rows=1, cols=2)
        sig_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        sig_tbl.autofit = False
        remove_table_borders(sig_tbl)
        for idx, txt in enumerate([
            "Ms. Swati Solanki\n(Guide)\nCPC, Gujarat University",
            "Ms. Amandeep Kaur\n(Program In-Charge)\nCPC, Gujarat University",
        ]):
            c = sig_tbl.rows[0].cells[idx]
            c.width = Inches(2.9)
            p = c.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT if idx == 0 else WD_ALIGN_PARAGRAPH.RIGHT
            p.paragraph_format.line_spacing = 1.25
            set_run_font(p.add_run(txt), 11.5, bold=True, color=DARK)

        p_dir = doc.add_paragraph()
        p_dir.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_dir.paragraph_format.space_before = Pt(34)
        p_dir.paragraph_format.space_after = Pt(0)
        p_dir.paragraph_format.line_spacing = 1.25
        set_run_font(
            p_dir.add_run("Dr. B. S. Agrawal\n(Director (I/C))\nCPC, Gujarat University\nSeal of the Institute"),
            11.5,
            bold=True,
            color=DARK,
        )

    # ── Pages iv–vi: DECLARATION OF ORIGINALITY (1 individual page per student) ─
    for sname, senr_num in student_records:
        add_front_heading(doc, "DECLARATION OF ORIGINALITY", page_break=True)

        add_body(
            doc,
            "I hereby certify that I am the sole author of this Project report entitled "
            "“AirSense: Real-Time Urban Air Quality Forecasting and Grounded GenAI Health Advisory "
            "System” and that neither any part of this Project report nor the whole of the Project "
            "report has been submitted for a degree or diploma to any other University or Institution.",
            space_after=10,
        )
        add_body(
            doc,
            "I certify that, to the best of my knowledge, my Project report does not infringe upon "
            "anyone’s copyright nor violate any proprietary rights and that any ideas, techniques, "
            "quotations, or any other material from the work of other people included in my Project "
            "report, published or otherwise, are fully acknowledged in accordance with standard "
            "referencing practices.",
            space_after=10,
        )
        add_body(
            doc,
            "I declare that this is a true copy of my Project report, including any final revisions, "
            "as approved by my Project report review committee.",
            space_after=18,
        )

        p_ddp = doc.add_paragraph()
        p_ddp.paragraph_format.space_after = Pt(28)
        p_ddp.paragraph_format.line_spacing = 1.35
        set_run_font(p_ddp.add_run("Date: ____________________\nPlace: Ahmedabad, Gujarat"), 11.5, bold=True, color=DARK)

        decl_tbl = doc.add_table(rows=1, cols=2)
        decl_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        decl_tbl.autofit = False
        remove_table_borders(decl_tbl)
        c0, c1 = decl_tbl.rows[0].cells[0], decl_tbl.rows[0].cells[1]
        c0.width, c1.width = Inches(2.9), Inches(2.9)
        set_cell_margins(c0, top=140, bottom=100, left=40, right=40)
        set_cell_margins(c1, top=140, bottom=100, left=40, right=40)
        p0 = c0.paragraphs[0]
        set_run_font(p0.add_run(f"Signature: ____________________\n{sname}"), 11.5, bold=True, color=DARK)
        p1 = c1.paragraphs[0]
        p1.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        set_run_font(p1.add_run(f"\n(Enrolment No: {senr_num})"), 11.5, color=DARK)

    # ── Page vii: PROJECT REPORT APPROVAL ─────────────────────────────────────
    add_front_heading(doc, "PROJECT REPORT APPROVAL", page_break=True)

    add_body(
        doc,
        "This is to certify that the research work embodied in this Project report entitled "
        "“AirSense: Real-Time Urban Air Quality Forecasting and Grounded GenAI Health Advisory "
        "System” was carried out by Parmar Kamal (Enrolment No: 202527600007), Pandya Krushna "
        "(Enrolment No: 202527600006), and Jadeja Meetrajsinh (Enrolment No: 202527600001) at "
        "the Centre for Professional Courses (CPC) for partial fulfilment of M.Sc. IT Business "
        "Intelligence & Analytics (2 Years) to be awarded by Gujarat University.",
        space_after=24,
    )

    p_adp = doc.add_paragraph()
    p_adp.paragraph_format.space_after = Pt(40)
    p_adp.paragraph_format.line_spacing = 1.35
    set_run_font(p_adp.add_run("Date: ____________________\nPlace: Ahmedabad, Gujarat"), 11.5, bold=True, color=DARK)

    p_ex = doc.add_paragraph()
    p_ex.paragraph_format.space_after = Pt(48)
    set_run_font(p_ex.add_run("Examiner(s):"), 12, bold=True, color=DARK)

    ex_tbl = doc.add_table(rows=1, cols=3)
    ex_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    ex_tbl.autofit = False
    remove_table_borders(ex_tbl)
    for j in range(3):
        c = ex_tbl.rows[0].cells[j]
        c.width = Inches(1.93)
        p = c.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        set_run_font(p.add_run("____________________\n(                        )"), 11, color=DARK)

    # ── Pages viii–x: ACKNOWLEDGEMENT (1 individual page per student) ─────────
    for sname, senr_num in student_records:
        add_front_heading(doc, "ACKNOWLEDGEMENT", page_break=True)

        add_body(
            doc,
            "I am sincerely thankful to my guide, Prof. Swati Solanki, for her constant support, "
            "encouragement, and practical guidance throughout this capstone project. Her close "
            "supervision and helpful feedback helped turn my initial concept into a clear, "
            "working end-to-end system.",
        )
        add_body(
            doc,
            "I gratefully acknowledge Prof. Amandeep Kaur, Program In-Charge, for her continuous "
            "cooperation and support during the semester.",
        )
        add_body(
            doc,
            "I am deeply thankful to the faculty members at the Centre for Professional Courses "
            "(CPC), Gujarat University, whose teaching in streaming data, machine learning, and "
            "business intelligence shaped the foundation of this work.",
        )
        add_body(
            doc,
            "I also thank Dr. B. S. Agrawal, Director (I/C), CPC-GU, for providing the academic "
            "facilities and support needed to complete this project.",
        )
        add_body(
            doc,
            "Finally, I thank my parents, family, and friends for their patience and moral "
            "support at every stage of this work.",
            space_after=22,
        )

        p_ack_sig = doc.add_paragraph()
        p_ack_sig.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        p_ack_sig.paragraph_format.line_spacing = 1.3
        set_run_font(
            p_ack_sig.add_run(f"{sname} ({senr_num})"),
            11.5,
            bold=True,
            color=NAVY,
        )

    # ── Page v: TABLE OF CONTENTS ─────────────────────────────────────────────
    add_front_heading(doc, "TABLE OF CONTENTS", page_break=True)
    p_toc_note = doc.add_paragraph()
    p_toc_note.paragraph_format.space_after = Pt(4)
    add_field(p_toc_note, 'TOC \\o "1-3" \\h \\z \\u', placeholder="Table of Contents", size_pt=11)

    # ── Page vi: LIST OF FIGURES ──────────────────────────────────────────────
    add_front_heading(doc, "LIST OF FIGURES", page_break=True)
    lof_placeholder = doc.add_paragraph()
    lof_placeholder.paragraph_format.space_before = Pt(0)
    lof_placeholder.paragraph_format.space_after = Pt(0)

    # ── Page vii: LIST OF TABLES ──────────────────────────────────────────────
    add_front_heading(doc, "LIST OF TABLES", page_break=True)
    lot_placeholder = doc.add_paragraph()
    lot_placeholder.paragraph_format.space_before = Pt(0)
    lot_placeholder.paragraph_format.space_after = Pt(0)

    # ── Page viii: ABSTRACT ───────────────────────────────────────────────────
    add_front_heading(doc, "ABSTRACT", page_break=True)

    add_body(
        doc,
        "Air pollution is a major daily health concern across Indian cities, yet most websites "
        "only show current pollution numbers without telling citizens what tomorrow will look "
        "like or what precautions to take. AirSense is a complete, laptop-ready software system "
        "built to solve this problem across six Indian cities: Ahmedabad, Gandhinagar, Delhi, "
        "Mumbai, Pune, and Bengaluru. Every hour, AirSense automatically gathers live readings "
        "from public monitoring stations (WAQI) and switches to a weather-model backup "
        "(Open-Meteo) if a station stops reporting. Each reading passes through Apache Kafka and "
        "strict Pydantic quality checks before being stored in a fast TimescaleDB database. A "
        "LightGBM machine learning model uses 19 recent and time-of-day patterns to predict "
        "the next 48 hours of air quality. In 4-fold walk-forward testing on a 45-day, "
        "6,486-record CPCB-aligned dataset, the model reached an RMSE of 7.61 and R² of 0.961, "
        "far outperforming simple baseline guesses (RMSE 58.52 and 54.03). A private AI Health "
        "Advisor reads official WHO 2021 and Indian CPCB safety rules from ChromaDB and answers "
        "user questions locally through Ollama (llama3.2:3b) with a medical disclaimer. Results "
        "appear across a six-view Streamlit app, an interactive 3D Experience Lab with a phone "
        "QR companion, and executive Power BI dashboards—all running locally at zero cloud cost.",
        space_after=12,
    )

    p_kw = doc.add_paragraph()
    p_kw.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    set_run_font(p_kw.add_run("Keywords: "), 11.5, bold=True, italic=True, color=NAVY)
    set_run_font(
        p_kw.add_run(
            "Air Quality Index, Apache Kafka, TimescaleDB, LightGBM, Walk-Forward Validation, "
            "Retrieval-Augmented Generation, Ollama, Power BI, Experience Lab"
        ),
        11.5,
        italic=True,
        color=DARK,
    )

    # ══════════════════════════════════════════════════════════════════════════
    # SECTION 2: MAIN BODY (Arabic Numerals 1, 2, 3...)
    # ══════════════════════════════════════════════════════════════════════════
    sec2 = doc.add_section(WD_SECTION.NEW_PAGE)
    configure_a4_section(sec2, restart_num=1, num_fmt="decimal")
    set_running_header(sec2, "AirSense: Real-Time Urban Air Quality Forecasting & GenAI Advisory")
    set_page_number_footer(sec2)

    # ══════════════════════════════════════════════════════════════════════════
    # CHAPTER 1: INTRODUCTION
    # ══════════════════════════════════════════════════════════════════════════
    add_chapter(doc, "Chapter 1: Introduction", page_break=False)

    add_h2(doc, "1.1 Introduction")
    add_body(
        doc,
        "Clean air is essential for everyday health, yet millions of residents in Indian cities "
        "breathe polluted air caused by daily traffic, factory smoke, construction dust, and "
        "seasonal crop burning. The World Health Organization (WHO) identifies fine dust "
        "(PM_{2.5}) and coarse dust (PM_{10}) as major triggers for asthma, lung infections, and "
        "heart strain.",
    )
    add_body(
        doc,
        "India's Central Pollution Control Board (CPCB) measures city pollution and converts raw "
        "sensor numbers into the National Air Quality Index (NAQI)—a simple 0 to 500 score "
        "grouped from Good to Severe. However, when a regular citizen checks existing websites, "
        "three everyday problems still remain:",
    )
    add_bullet(doc, "No Look Ahead: ", "Most portals only show what the air was like an hour ago. Citizens cannot easily check whether air quality will improve or worsen over the next 48 hours.")
    add_bullet(doc, "Numbers Without Clear Action: ", "Seeing a number like 'AQI 215' does not tell an elderly person, a runner, or a parent with an asthmatic child whether they should wear an N95 mask or stay indoors.")
    add_bullet(doc, "Risk of Unverified AI Advice: ", "Ordinary internet chatbots often guess answers from memory rather than quoting official Indian (CPCB) or global (WHO) safety thresholds.")

    add_body(
        doc,
        "AirSense solves all three problems inside one complete, easy-to-use system. Every hour, "
        "it collects live air readings across six Indian cities, checks every number for errors, "
        "forecasts air quality for the next 48 hours, and answers personal health questions "
        "using only verified WHO and CPCB safety rules. Best of all, the entire software stack "
        "runs locally on a single student laptop with zero cloud bills.",
    )

    add_callout(
        doc,
        "How to Read This System in 30 Seconds (Three Simple User Journeys)",
        [
            "• Journey 1 — Check Live Air (Monitoring): Open the dashboard to see live AQI cards, weather wind speed, and an India map across 6 cities. If a city sensor stops updating, AirSense automatically switches to a live atmospheric backup.",
            "• Journey 2 — See the Next 48 Hours (Forecasting): AirSense's LightGBM model looks at recent hourly trends to draw a 48-hour forecast curve with shaded safety bands, plus a What-If simulator showing how cutting traffic or dust lowers AQI.",
            "• Journey 3 — Get Safe Citizen Advice (GenAI + Experience Lab): Citizens can ask health questions in plain language (backed by local Ollama AI and official WHO/CPCB rules), watch 3D lung impact visuals, or scan a phone QR code for mobile tips.",
        ],
    )

    add_h3(doc, "1.1.1 Scope of the Project")
    add_bullet(
        doc,
        "Complete End-to-End Pipeline: ",
        "Covers data collection, live message streaming, error checking, time-series storage, "
        "48-hour AI forecasting, safe health Q&A, Power BI executive charts, and interactive 3D "
        "visualizations.",
    )
    add_bullet(
        doc,
        "Six Monitored Indian Cities: ",
        "Tracks Ahmedabad, Gandhinagar, Delhi, Mumbai, Pune, and Bengaluru across Tier 1, Tier 2, "
        "and Tier 3 urban centres.",
    )

    add_h3(doc, "1.1.2 Key Features")
    add_bullet(doc, "Self-Healing Data Collection: ", "Pulls hourly readings from WAQI and automatically switches to Open-Meteo if a ground station goes silent for more than two hours.")
    add_bullet(doc, "Automatic Error Quarantine: ", "Checks every incoming reading with Pydantic v2 rules and safely sets bad records aside so the dashboard never crashes.")
    add_bullet(doc, "Fast Daily-Chunked Database: ", "Saves all clean history in a TimescaleDB database organized into lightweight 1-day chunks.")
    add_bullet(doc, "48-Hour AI Forecast with Confidence Cone: ", "Predicts AQI 48 hours ahead using LightGBM, tracks runs in MLflow, and shows why each forecast rises or falls.")
    add_bullet(doc, "Private Grounded Health Advisor: ", "Uses ChromaDB and local Ollama (llama3.2:3b) to answer health questions strictly from WHO/CPCB guidelines, block unrelated topics, and attach a medical disclaimer.")
    add_bullet(doc, "Interactive Dashboards & Experience Lab: ", "Includes six Streamlit views, two Power BI executive dashboards, 3D breathing lungs, an offline 3D India map, an offline voice news bulletin, and a token-locked phone QR app.")

    add_h2(doc, "1.2 Motivation")
    add_body(
        doc,
        "Raw sensor tables are useful to scientists, but ordinary citizens and city planners need "
        "clear answers: Is tomorrow morning safe for a walk? Which pollutant—traffic smoke or "
        "road dust—is driving today's spike? Building AirSense bridges that gap by moving from "
        "basic historical charts (what happened) to predictive forecasting (what will happen next) "
        "and prescriptive guidance (what action helps most).",
    )
    add_body(
        doc,
        "Running everything locally was an equally important motivation. Health questions are "
        "private, and university capstone prototypes should remain reproducible without paying "
        "for expensive cloud databases or paid AI API keys. AirSense proves that streaming data "
        "pipelines, forecasting, BI, and local GenAI can all run smoothly on one laptop.",
    )

    add_h2(doc, "1.3 Objectives")
    objectives = [
        "Build an automatic hourly pipeline that collects pollutant readings for six Indian cities and streams them safely through Apache Kafka.",
        "Validate every incoming message with Pydantic v2 rules and save rejected payloads separately without interrupting live collection.",
        "Store clean readings in a 1-day-partitioned TimescaleDB hypertable for fast dashboard and BI queries.",
        "Train and validate a LightGBM 48-hour forecasting model using time-safe walk-forward splits and track experiments in MLflow.",
        "Build a private RAG health advisor grounded strictly in WHO 2021 and CPCB rules that blocks off-topic questions and includes a medical disclaimer.",
        "Present actionable insights across a six-view Streamlit dashboard, an interactive 3D Experience Lab with mobile QR access, and Power BI executive dashboards.",
        "Verify reliability using automated pytest checks (123 passing tests) and one-click Windows startup and shutdown scripts.",
    ]
    for i, obj in enumerate(objectives, start=1):
        add_numbered_item(doc, i, "", obj)

    add_h2(doc, "1.4 Organization of Report")
    add_body(
        doc,
        "The remainder of this report is organized simply: Chapter 2 explains the core concepts "
        "in plain English before showing technical details. Chapter 3 compares existing tools "
        "with AirSense. Chapter 4 outlines the 5-layer design and 14-week project plan. Chapter 5 "
        "lists the laptop hardware and verified software tools. Chapter 6 explains the datasets "
        "and exploratory visuals. Chapter 7 presents model accuracy, 123 automated tests, live "
        "Streamlit screens, Power BI dashboards, and the Experience Lab. Chapter 8 summarizes key "
        "takeaways, current limits, and future enhancements.",
    )

    add_figure(
        doc,
        "Fig 1.1",
        "Unified 5-layer AirSense architecture showing clean top-to-bottom data flow from sensors to dashboards.",
        "fig_1_1_architecture.png",
        width_in=5.85,
    )

    # ══════════════════════════════════════════════════════════════════════════
    # CHAPTER 2: BACKGROUND THEORY
    # ══════════════════════════════════════════════════════════════════════════
    add_chapter(doc, "Chapter 2: Background Theory", page_break=True)

    add_h2(doc, "2.1 Air Quality Standards and Health Impact")
    add_plain_english(
        doc,
        "CPCB NAQI",
        "Air sensors measure different gases and dust in different units. The Air Quality Index "
        "turns all of them into one simple 0–500 score, where the single worst pollutant sets "
        "today's colour warning (Green = safe, Red = unhealthy).",
    )
    add_body(
        doc,
        "India's CPCB National Ambient Air Quality Standards (2009) and National Air Quality "
        "Index (2014) evaluate six major pollutants: PM_{2.5}, PM_{10}, NO_{2}, SO_{2}, CO, and "
        "O_{3}. Each pollutant concentration C_{p} (with CO normalized to mg/m³) is mapped to a "
        "sub-index I_{p} between official breakpoint bounds B_{lo} and B_{hi}:",
    )
    add_formula(doc, "I_{p} = [ (I_{hi} - I_{lo}) / (B_{hi} - B_{lo}) ] × (C_{p} - B_{lo}) + I_{lo}")
    add_body(
        doc,
        "The highest single sub-index becomes the city's overall CPCB AQI, and that pollutant is "
        "marked as the prominent pollutant. Table 2.1 lists all six official bands.",
    )

    add_styled_table(
        doc,
        "Table 2.1",
        "CPCB National AQI categories, particulate breakpoints, and health impacts.",
        ["Category", "AQI Range", "PM_{2.5} (µg/m³)", "PM_{10} (µg/m³)", "Plain-Language Health Impact"],
        [
            ["Good", "0 – 50", "0 – 30", "0 – 50", "Clean air with minimal health risk"],
            ["Satisfactory", "51 – 100", "31 – 60", "51 – 100", "Minor discomfort only for sensitive people"],
            ["Moderate", "101 – 200", "61 – 90", "101 – 250", "Breathing discomfort for people with asthma or heart disease"],
            ["Poor", "201 – 300", "91 – 120", "251 – 350", "Breathing discomfort for most people if outside for hours"],
            ["Very Poor", "301 – 400", "121 – 250", "351 – 430", "High risk of respiratory illness on prolonged exposure"],
            ["Severe", "401 – 500", "250+", "430+", "Affects healthy adults; serious risk for lung/heart patients"],
        ],
        [1.0, 0.85, 1.05, 1.05, 2.0],
        font_size=10.0,
    )

    add_body(
        doc,
        "Global WHO 2021 guidelines are stricter than national standards, recommending a 24-hour "
        "average below 15 µg/m³ for PM_{2.5}. AirSense tracks both CPCB and WHO rules so "
        "citizens and faculty see both regulatory compliance and stricter medical benchmarks.",
    )

    add_h2(doc, "2.2 Apache Kafka")
    add_plain_english(
        doc,
        "Apache Kafka",
        "Think of Kafka as a reliable digital post office sitting between our weather fetchers "
        "and our database. Even if the database restarts for maintenance, new readings wait "
        "safely in line inside Kafka so nothing is ever lost.",
    )
    add_body(
        doc,
        "Apache Kafka organizes streaming events into an ordered log called a topic. In AirSense, "
        "the ingestion collector publishes each hourly city reading as JSON to topic aqi_raw on "
        "port 9092 (managed by ZooKeeper on port 2181). The consumer group airsense_consumer "
        "reads messages in order, runs Pydantic checks, and saves valid rows to TimescaleDB. If "
        "Kafka is stopped during a quick offline demo, the collector switches seamlessly to "
        "direct database insertion (Figure 2.1).",
    )

    add_figure(
        doc,
        "Fig 2.1",
        "Apache Kafka publish-subscribe streaming pipeline (topic aqi_raw) with validation quarantine and direct-DB fallback.",
        "fig_2_1_kafka_pipeline.png",
        width_in=5.8,
    )

    add_h2(doc, "2.3 TimescaleDB")
    add_plain_english(
        doc,
        "TimescaleDB",
        "Instead of putting months of hourly rows into one huge slow table, TimescaleDB quietly "
        "splits data into neat daily folders (chunks). When the dashboard asks for today's air "
        "quality, it only reads today's small folder—keeping queries instant on a laptop.",
    )
    add_body(
        doc,
        "TimescaleDB is a time-series extension built on PostgreSQL 16. AirSense runs it inside "
        "a lightweight Docker container capped at 512 MB RAM on port 5433. The main hypertable "
        "aqi_readings stores 1-day chunks indexed by (city, time DESC), alongside aqi_forecasts "
        "(48-hour predictions), aqi_validation_errors (quarantined bad messages), and a "
        "pre-computed hourly summary view aqi_hourly_avg (Figure 2.2).",
    )

    add_figure(
        doc,
        "Fig 2.2",
        "TimescaleDB 1-day hypertable chunking for aqi_readings and supporting tables on port 5433.",
        "fig_2_2_timescaledb_chunks.png",
        width_in=5.8,
    )

    add_h2(doc, "2.4 LightGBM and Walk-Forward Validation")

    add_h3(doc, "2.4.1 Gradient Boosting and LightGBM")
    add_plain_english(
        doc,
        "LightGBM",
        "LightGBM predicts air quality by building hundreds of small decision trees one after "
        "another—each new tree learns specifically from the mistakes of the earlier trees, giving "
        "fast and accurate forecasts on ordinary laptop CPUs.",
    )
    add_body(
        doc,
        "LightGBM (Ke et al., 2017) uses fast histogram binning and leaf-wise tree splitting. "
        "For structured hourly tables containing recent lag values and rolling averages, it "
        "trains in seconds and avoids the heavy GPU memory requirements of deep neural networks.",
    )

    add_h3(doc, "2.4.2 Cyclical Time Encoding")
    add_body(
        doc,
        "On a clock, 23:00 (11 PM) and 00:00 (midnight) are only one hour apart, even though the "
        "numbers 23 and 0 look far apart to a computer. AirSense converts hour h and weekday d "
        "into smooth sine and cosine waves—sin(2π·h/24), cos(2π·h/24), sin(2π·d/7), and "
        "cos(2π·d/7)—so the model understands midnight and weekend wrap-arounds naturally.",
    )

    add_h3(doc, "2.4.3 Walk-Forward Validation")
    add_plain_english(
        doc,
        "Walk-Forward Validation",
        "Shuffling calendar dates randomly lets a model cheat by peeking at tomorrow to predict "
        "today. Walk-forward validation plays fair: it always trains strictly on past weeks and "
        "tests only on the unseen future week that follows.",
    )
    add_body(
        doc,
        "AirSense tests generalization using four chronological splits (TimeSeriesSplit). Each "
        "fold expands the training history forward and evaluates on the next unseen time block.",
    )

    add_h3(doc, "2.4.4 Recursive Multi-Step Forecasting")
    add_body(
        doc,
        "The trained LightGBM model predicts one hour ahead (t + 1). To project 48 hours ahead, "
        "AirSense feeds each newly predicted hour back as the input lag for the next hour, "
        "advances the clock, gently damps precursor pollutants above safe floors (PM_{2.5} ≥ 5, "
        "PM_{10} ≥ 10, NO_{2} ≥ 2), and draws widening ±1σ and ±2σ uncertainty bands (Figure 2.3).",
    )

    add_figure(
        doc,
        "Fig 2.3",
        "Recursive 48-hour multi-step forecasting loop and expanding ±1σ / ±2σ confidence bands.",
        "fig_2_3_recursive_forecast.png",
        width_in=5.8,
    )

    add_h3(doc, "2.4.5 Model Explanation with SHAP")
    add_body(
        doc,
        "SHAP (Lundberg and Lee, 2017) measures how much each input feature pushed a prediction "
        "up or down. This gives teachers and city analysts a transparent breakdown of why AQI is "
        "forecast to rise or drop instead of a mysterious black-box number.",
    )

    add_h2(doc, "2.5 Retrieval-Augmented Generation (RAG)")
    add_plain_english(
        doc,
        "Grounded RAG",
        "Standard chatbots sometimes invent facts from memory. With RAG, AirSense first searches "
        "trusted WHO and CPCB guideline pages for the exact answer, hands those pages plus "
        "today's live AQI to the local AI, and forces it to reply strictly from those facts.",
    )
    add_body(
        doc,
        "Following Lewis et al. (2020), WHO 2021 guidelines, CPCB NAAQS standards, and curated "
        "health advisories are split into 600-character passages (100-character overlap), turned "
        "into 384-number meaning vectors via all-MiniLM-L6-v2, and stored in ChromaDB. For each "
        "user question, AirSense finds the top three closest passages using cosine distance:",
    )
    add_formula(doc, "Cosine distance(u, v) = 1 - (u · v) / (||u|| · ||v||)")
    add_body(
        doc,
        "A domain filter first blocks unrelated questions (like stocks, cooking recipes, or "
        "medicine dosages). Next, if the best retrieved passage has a cosine distance worse than "
        "0.75, AirSense refuses to guess and serves a verified static CPCB message instead. "
        "Otherwise, local Ollama (llama3.2:3b) writes a concise bulleted summary with a "
        "mandatory medical disclaimer (Figure 2.4).",
    )

    add_figure(
        doc,
        "Fig 2.4",
        "Grounded RAG health advisory workflow with domain guard, ChromaDB top-3 cosine gate, and medical disclaimer.",
        "fig_2_4_rag_workflow.png",
        width_in=5.85,
    )

    # ══════════════════════════════════════════════════════════════════════════
    # CHAPTER 3: LITERATURE SURVEY
    # ══════════════════════════════════════════════════════════════════════════
    add_chapter(doc, "Chapter 3: Literature Survey", page_break=True)

    add_h2(doc, "3.1 Literature Survey")
    add_body(
        doc,
        "AirSense builds upon six well-established areas of research spanning time-series "
        "statistics, machine learning, streaming systems, grounded language models, and public "
        "health standards.",
    )

    add_h3(doc, "3.1.1 Statistical Time-Series Models")
    add_body(
        doc,
        "Box and Jenkins (1976) popularized ARIMA models for forecasting regular seasonal series, "
        "and Kumar and Goyal (2011) applied regression-based statistical forecasting to Delhi AQI. "
        "While straightforward to interpret, linear models struggle when sudden traffic peaks or "
        "weather changes cause sharp, non-linear pollution spikes.",
    )

    add_h3(doc, "3.1.2 Recurrent Neural Networks (LSTM)")
    add_body(
        doc,
        "Hochreiter and Schmidhuber (1997) introduced Long Short-Term Memory (LSTM) networks to "
        "learn long patterns across sequences. Although powerful on multi-year archives, LSTMs "
        "require large datasets, heavy GPU compute, and extra work to explain predictions.",
    )

    add_h3(doc, "3.1.3 Gradient-Boosted Decision Trees")
    add_body(
        doc,
        "XGBoost (Chen and Guestrin, 2016) and LightGBM (Ke et al., 2017) excel on structured "
        "tabular datasets. Combined with lag and rolling features, LightGBM trains in seconds on "
        "a laptop and explains feature contributions cleanly via SHAP (Lundberg and Lee, 2017).",
    )

    add_h3(doc, "3.1.4 Retrieval-Augmented Generation and Embeddings")
    add_body(
        doc,
        "Lewis et al. (2020) showed that pairing text generation with document retrieval cuts "
        "factual hallucinations, while Sentence-BERT (Reimers and Gurevych, 2019) enables fast "
        "meaning-based search using compact sentence embeddings like all-MiniLM-L6-v2.",
    )

    add_h3(doc, "3.1.5 Distributed Event Streaming")
    add_body(
        doc,
        "Kreps, Narkhede, and Rao (2011) designed Apache Kafka as a durable log broker so data "
        "collectors and storage writers operate independently without dropping live events.",
    )

    add_h3(doc, "3.1.6 Regulatory Air Quality Guidelines")
    add_body(
        doc,
        "India's CPCB NAAQS (2009) and National AQI (2014) define statutory pollutant limits "
        "and six colour tiers, while WHO (2021) defines stricter global health targets. Together, "
        "they provide the verified facts inside AirSense's advisor and BI rules.",
    )

    add_h2(doc, "3.2 Comparative Study")
    add_body(
        doc,
        "Table 3.1 summarizes how AirSense improves upon typical government websites, consumer "
        "weather apps, and academic forecasting notebooks.",
    )

    add_styled_table(
        doc,
        "Table 3.1",
        "Comparison of existing air quality solutions versus AirSense.",
        ["Feature", "Public Portals", "Consumer Apps", "Academic Notebooks", "AirSense"],
        [
            ["Main Output", "Current & past AQI", "Current AQI & tips", "Test accuracy score", "Live + 48h forecast + safe advice"],
            ["Data Pipeline", "Periodic web poll", "Vendor cloud API", "Static CSV file", "Kafka stream + Pydantic quality gate"],
            ["Forecasting", "Rarely shown", "Black-box score", "ARIMA / LSTM script", "LightGBM 48h + confidence bands"],
            ["Health Advice", "Generic banner", "Short generic tips", "Usually omitted", "RAG grounded in WHO 2021 & CPCB"],
            ["Sensor Failure", "Shows old reading", "Varies by app", "Not handled", "Open-Meteo backup + 48h gap heal"],
            ["Privacy & Cost", "Public pages", "Cloud data / ads", "Research code only", "100% private laptop, zero cloud cost"],
        ],
        [1.05, 1.15, 1.15, 1.2, 1.4],
        font_size=9.5,
    )

    # ══════════════════════════════════════════════════════════════════════════
    # CHAPTER 4: PROPOSED WORK
    # ══════════════════════════════════════════════════════════════════════════
    add_chapter(doc, "Chapter 4: Proposed Work", page_break=True)

    add_h2(doc, "4.1 Problem Statement and Research Gap")
    add_body(
        doc,
        "To build a zero-cloud-cost, laptop-friendly platform that collects live urban air "
        "quality readings across six Indian cities, checks data quality automatically, forecasts "
        "AQI 48 hours ahead with confidence intervals, and provides guideline-verified citizen "
        "health guidance.",
        bold_prefix="Problem Statement: ",
    )
    add_body(
        doc,
        "Existing tools solve only one piece of the puzzle: research papers focus purely on "
        "offline model accuracy, whereas public websites display past sensor numbers without "
        "forecasts or personalized health guidance. Few projects connect streaming ingestion, "
        "error quarantine, explainable ML, private local RAG, Power BI star-schema analytics, "
        "and interactive 3D citizen education inside one reproducible system.",
        bold_prefix="Research Gap: ",
    )

    add_h2(doc, "4.2 Proposed Approach (Unified 5-Layer Architecture)")
    add_body(
        doc,
        "AirSense is organized into five clean layers (matching Figure 1.1 and Table 4.1). Each "
        "layer has a single clear job and can be restarted independently:",
    )
    layers_desc = [
        ("Layer 1 — Ingestion Layer: ", "Collects hourly readings from WAQI across 6 cities, switches to Open-Meteo coordinates if a station is stale (> 2h), and backfills up to 48 hours of missing readings automatically."),
        ("Layer 2 — Streaming & Validation Layer: ", "Sends JSON readings through Apache Kafka (topic aqi_raw, port 9092). A Pydantic v2 consumer validates every field and quarantines bad records into aqi_validation_errors."),
        ("Layer 3 — Time-Series Storage Layer: ", "Stores clean records in a TimescaleDB hypertable (aqi_readings, 1-day chunks, port 5433) alongside aqi_forecasts and hourly continuous aggregate aqi_hourly_avg."),
        ("Layer 4 — Intelligence Layer (ML + RAG): ", "Pairs a 19-feature LightGBM 48-hour forecaster (tracked in MLflow) with a grounded ChromaDB + local Ollama (llama3.2:3b) health advisor protected by domain and cosine guardrails."),
        ("Layer 5 — Multi-Channel Presentation Layer: ", "Delivers insights via a 6-view Streamlit dashboard (port 8501), an interactive 3D Experience Lab, a token-locked mobile QR web app (port 8000), and Power BI executive dashboards."),
    ]
    for idx, (bp, txt) in enumerate(layers_desc, start=1):
        add_numbered_item(doc, idx, bp, txt)

    add_styled_table(
        doc,
        "Table 4.1",
        "Unified 5-layer system architecture, technologies, and local endpoints.",
        ["Layer", "Technology", "Endpoint / Artifact", "Plain-English Role"],
        [
            ["1. Ingestion", "Python, WAQI, Open-Meteo", "HTTPS / fetch_daemon.py", "Fetches live data + auto-heals gaps"],
            ["2. Streaming & Validation", "Apache Kafka, Pydantic v2", "localhost:9092 (aqi_raw)", "Buffers stream & blocks bad records"],
            ["3. Time-Series Storage", "TimescaleDB (PG 16 / Docker)", "localhost:5433", "Stores daily chunks & forecast tables"],
            ["4. Intelligence (ML + RAG)", "LightGBM, MLflow, ChromaDB, Ollama", "lgbm_aqi.pkl / :11434", "Predicts 48h AQI & gives grounded advice"],
            ["5. Presentation", "Streamlit, Experience Lab, Mobile QR, Power BI", "localhost:8501 & :8000", "Interactive web, 3D visuals, phone QR & BI"],
        ],
        [1.2, 1.65, 1.45, 1.65],
        font_size=9.8,
    )

    add_h2(doc, "4.3 Expected Outcome")
    for oc in [
        "One-click startup (START_AIRSENSE.bat) launching the full live pipeline without manual setup errors.",
        "48-hour forecast validation RMSE far below the 30.0 AQI promotion gate and baseline guesses.",
        "Grounded health advisor citing WHO 2021 / CPCB rules with medical disclaimers and off-topic refusal.",
        "Executive Power BI dashboards, six Streamlit views, and an offline-capable 3D Experience Lab with QR mobile access.",
        "Full quality verification via 123 automated pytest checks within a strict 512 MB database RAM cap.",
    ]:
        add_bullet(doc, "", oc)

    add_h2(doc, "4.4 Workplan")
    add_body(
        doc,
        "Project development progressed systematically across seven stages over 14 weeks, as "
        "listed in Table 4.2 and charted in Figure 4.1.",
    )

    add_styled_table(
        doc,
        "Table 4.2",
        "Phase-wise development workplan and key deliverables.",
        ["Stage", "Focus Area", "Completed Deliverables"],
        [
            ["1", "Data Foundation", "Docker TimescaleDB (5433), Kafka (9092), Pydantic v2 consumer, hypertable schema"],
            ["2", "Operational Dashboard", "Streamlit multi-view app (8501), CPCB gauges, Folium India map, BI league view"],
            ["3", "ML Forecasting", "19 leak-free features, 4-fold LightGBM training, MLflow logging, 48h predictor"],
            ["4", "Grounded RAG Advisor", "WHO/CPCB ChromaDB index, Ollama llama3.2:3b integration, safety guardrails"],
            ["5", "Resilience & Power BI", "Open-Meteo failover, gap auto-heal, 7-day replay, Kimball star-schema CSV export"],
            ["6", "Experience Lab & Mobile QR", "3D Bio-Impact Lungs, Smog Lens, 3D India Hologram, WAV TV bulletin, QR server (8000)"],
            ["7", "QA & Automation", "123 pytest tests across 9 modules, 1-click START/STOP launchers, Capstone Report"],
        ],
        [0.65, 1.75, 3.55],
        font_size=10.0,
    )

    add_figure(
        doc,
        "Fig 4.1",
        "Phase-wise engineering timeline across Weeks 1 to 14.",
        "fig_4_1_workplan.png",
        width_in=5.8,
    )

    # ══════════════════════════════════════════════════════════════════════════
    # CHAPTER 5: IMPLEMENTATION ENVIRONMENT
    # ══════════════════════════════════════════════════════════════════════════
    add_chapter(doc, "Chapter 5: Implementation Environment", page_break=True)

    add_h2(doc, "5.1 System Specification")
    add_body(
        doc,
        "AirSense is engineered to run every database, streaming broker, AI model, and web "
        "server smoothly on a single consumer laptop without memory crashes. Table 5.1 details "
        "the exact hardware specification and memory budget.",
    )

    add_styled_table(
        doc,
        "Table 5.1",
        "Physical host hardware specifications and resource allocation budgets.",
        ["Subsystem", "Host Component Specification", "Allocated Budget", "Operational Role"],
        [
            ["Physical Machine", "Acer Nitro V15 Gaming Laptop", "Single host workstation", "All-in-one local execution"],
            ["Processor (CPU)", "AMD Ryzen 5 6600H (6 Cores / 12 Threads)", "Multi-process concurrency", "Kafka, JVM, Python & LightGBM"],
            ["System Memory (RAM)", "16 GB DDR5 Dual-Channel", "Peak load ~9.8 GB total", "Concurrent streaming, DB & UI"],
            ["Container Memory Cap", "Docker TimescaleDB (mem_limit: 512m)", "512 MB hard / 256 MB resv.", "Prevents PostgreSQL RAM spikes"],
            ["Dedicated GPU", "NVIDIA GeForce RTX 3050 Laptop GPU", "CUDA / 4-bit quantization", "Accelerates local Ollama inference"],
            ["Operating System", "Microsoft Windows 11 (64-bit) + PowerShell 5.1", "Host OS & WSL2 backend", "Batch launchers, Docker & Kafka"],
        ],
        [1.25, 1.95, 1.25, 1.5],
        font_size=10.0,
    )

    add_h2(doc, "5.2 Programming Environment")
    add_body(
        doc,
        "All core services run on Python 3.11.9 (64-bit), OpenJDK 21 (for Apache Kafka and "
        "ZooKeeper), and Docker Desktop (PostgreSQL 16 + TimescaleDB). Table 5.2 documents the "
        "verified active versions across the stack, with exact dependency pins stored in "
        "requirements.txt for reproducible deployment.",
    )

    add_styled_table(
        doc,
        "Table 5.2",
        "Verified software technology stack and active library versions.",
        ["Software Layer", "Framework / Library", "Verified Version", "Role in AirSense"],
        [
            ["Runtime", "Python / OpenJDK", "3.11.9 / OpenJDK 21", "Core Python modules & Kafka JVM"],
            ["Message Broker", "Apache Kafka & ZooKeeper", "Kafka 3.5.1 (C:\\kafka)", "Pub-sub streaming on port 9092 / 2181"],
            ["Kafka Client", "kafka-python", "v2.0.2", "JSON producer & offset-tracked consumer"],
            ["Data Validation", "Pydantic", "v2.10.2", "Strict value bounds & UTC normalization"],
            ["Time-Series DB", "TimescaleDB (Docker)", "latest-pg16 (Port 5433)", "1-day hypertable & continuous aggregate"],
            ["DB Connectivity", "SQLAlchemy / psycopg2-binary", "v2.0.36 / v2.9.9", "Pooled PostgreSQL/TimescaleDB access"],
            ["Machine Learning", "LightGBM / scikit-learn", "v4.5.0 / v1.9.1", "48h forecasting & walk-forward splits"],
            ["Experiment Tracking", "MLflow", "v2.17.2", "Logs RMSE, MAE, R² & model artifacts"],
            ["Embeddings", "Sentence-Transformers", "v3.3.1 (all-MiniLM-L6-v2)", "384-d semantic vectors for RAG"],
            ["Vector Store", "ChromaDB", "v0.5.23", "Local cosine similarity document search"],
            ["Local LLM", "Ollama (langchain-ollama)", "v0.40.21 (llama3.2:3b)", "Local 4-bit LLM inference (llama3.2:3b primary, qwen2.5-coder:3b fallback)"],
            ["Web Dashboard", "Streamlit / streamlit-folium", "v1.40.2 / v0.23.2", "Six-view web app & Experience Lab"],
            ["Charts & Maps", "Plotly / Folium", "v5.24.1 / v0.18.0", "Gauges, forecasts & India Leaflet map"],
            ["Mobile Companion", "FastAPI / HTTP Server", "v0.115.5 / stdlib HTTP", "Token-locked QR phone web app (:8000)"],
            ["Testing & BI", "Pytest / Power BI Desktop", "v8.3.3 / 2026 Edition", "123 automated tests & Kimball star schema"],
        ],
        [1.15, 1.55, 1.4, 1.85],
        font_size=9.5,
    )

    add_h2(doc, "5.3 Tools and Software Used")
    add_bullet(doc, "Antigravity IDE & VS Code: ", "Type checking, PowerShell terminal, and Git synchronization.")
    add_bullet(doc, "Pytest Suite: ", "Runs 123 automated checks across nine test files in ~20 seconds.")
    add_bullet(doc, "Docker Desktop: ", "Runs the memory-capped airsense_timescaledb container (512 MB) on port 5433.")
    add_bullet(doc, "One-Click Automation: ", "The scripts START_AIRSENSE.bat and STOP_AIRSENSE.bat manage Kafka (512 MB JVM), Consumer, Daemon, Ollama, Mobile QR, and Streamlit, while LAUNCH_EXPERIENCE_LAB.bat opens Experience Lab.")

    # ══════════════════════════════════════════════════════════════════════════
    # CHAPTER 6: DATASET AND VISUALIZATION
    # ══════════════════════════════════════════════════════════════════════════
    add_chapter(doc, "Chapter 6: Dataset and Visualization", page_break=True)

    add_h2(doc, "6.1 Dataset Gathering")
    add_body(
        doc,
        "AirSense works with two clear datasets: live hourly telemetry from public APIs and a "
        "consistent 45-day training dataset used for reproducible model benchmarking.",
    )
    add_body(
        doc,
        "Every hour, the hybrid collector checks the World Air Quality Index (WAQI) API for six "
        "Indian cities (Table 6.1). If a ground sensor is offline or older than two hours, it "
        "automatically fetches live atmospheric readings from Open-Meteo for those exact GPS "
        "coordinates and clearly labels the source on each city card. If the laptop was turned "
        "off for several hours, auto_heal_historical_gaps fills up to 48 hours of missing "
        "hourly readings automatically on startup.",
        bold_prefix="Live Data Stream: ",
    )
    add_body(
        doc,
        "To train the forecasting model across a clean, uninterrupted history, "
        "data/prepare_training_data.py builds a 45-day hourly dataset (8 September 2026 to 23 "
        "October 2026; 1,081 hourly rows per city; 6,486 total rows; Table 6.2) following "
        "CPCB-aligned city profiles labeled CPCB_BASELINE. Because this training series is "
        "profile-generated rather than raw sensor history, Chapter 7 reports accuracy on this "
        "dataset honestly and notes live sensor retraining as future work (Section 8.2).",
        bold_prefix="Historical Training Data: ",
    )

    add_styled_table(
        doc,
        "Table 6.1",
        "Monitored Indian urban hubs, economic tiers, and geographic coordinates.",
        ["City", "State / Territory", "Tier", "Latitude", "Longitude"],
        [
            ["Ahmedabad", "Gujarat", "Tier 2", "23.0225", "72.5714"],
            ["Gandhinagar", "Gujarat", "Tier 3", "23.2156", "72.6369"],
            ["Delhi", "Delhi NCR", "Tier 1", "28.6139", "77.2090"],
            ["Mumbai", "Maharashtra", "Tier 1", "19.0760", "72.8777"],
            ["Pune", "Maharashtra", "Tier 2", "18.5204", "73.8567"],
            ["Bengaluru", "Karnataka", "Tier 1", "12.9716", "77.5946"],
        ],
        [1.3, 1.45, 0.85, 1.15, 1.2],
        font_size=10.5,
    )

    add_styled_table(
        doc,
        "Table 6.2",
        "Historical training dataset summary statistics (6,486 records, zero missing values).",
        ["Variable", "Mean", "Std. Dev.", "Min", "Median", "Max"],
        [
            ["AQI", "114.03", "39.37", "32.90", "116.50", "236.70"],
            ["PM_{2.5} (µg/m³)", "71.72", "31.35", "12.10", "72.50", "173.50"],
            ["PM_{10} (µg/m³)", "111.73", "45.22", "25.40", "113.10", "254.10"],
            ["NO_{2} (µg/m³)", "17.07", "6.62", "2.00", "17.05", "39.80"],
            ["CO (mg/m³)", "0.68", "0.24", "0.12", "0.69", "1.48"],
            ["SO_{2} (µg/m³)", "11.41", "4.41", "2.00", "11.40", "25.50"],
            ["O_{3} (µg/m³)", "39.26", "12.06", "5.00", "41.90", "66.10"],
        ],
        [1.45, 0.9, 0.9, 0.9, 0.9, 0.9],
        font_size=10.5,
    )

    add_h2(doc, "6.2 Data Preprocessing")

    add_h3(doc, "6.2.1 Schema Validation and Quarantine")
    add_body(
        doc,
        "Every message leaving Kafka is checked against strict Pydantic v2 rules. AQI must lie "
        "within 0–999 (and CPCB AQI within 0–500), pollutant readings cannot be negative or "
        "exceed physical sensor ceilings (PM_{2.5}/PM_{10} ≤ 1,000 µg/m³; NO_{2}/SO_{2} ≤ "
        "2,000 µg/m³; O_{3} ≤ 600 µg/m³), coordinates must fall within valid Earth bounds, and "
        "timestamps normalize to UTC. Bad payloads are logged into aqi_validation_errors without "
        "interrupting clean data.",
    )

    add_h3(doc, "6.2.2 Feature Engineering")
    add_body(
        doc,
        "Before training LightGBM, ml/training/features.py computes 19 clean features for each "
        "hourly row (Table 6.3). Every rolling average and standard deviation uses shift(1) so "
        "only past hours—never the target hour—are used. Removing the initial 24-hour warm-up "
        "leaves 6,342 complete samples for training.",
    )

    add_styled_table(
        doc,
        "Table 6.3",
        "Engineered 19-feature dictionary used by the LightGBM model.",
        ["Feature Group", "Engineered Features", "Simple Purpose"],
        [
            ["Calendar (3)", "hour, day_of_week, is_weekend", "Separates weekday rush hours from weekends"],
            ["Cyclical (4)", "sin_hour, cos_hour, sin_day, cos_day", "Connects 23:00 smoothly to 00:00"],
            ["AQI Lags (5)", "aqi_lag_1h, 2h, 3h, 24h, 168h", "Recent momentum + same hour yesterday & last week"],
            ["Rolling Stats (3)", "aqi_rolling_mean_6h, std_6h, mean_24h", "Smooth trend and how volatile air is right now"],
            ["Precursors (3)", "pm25_lag_1h, pm10_lag_1h, no2_lag_1h", "Recent dust and traffic gas buildup"],
            ["Location (1)", "city (categorical)", "Accounts for each city's typical baseline"],
        ],
        [1.3, 2.55, 2.1],
        font_size=10.0,
    )

    add_h2(doc, "6.3 Data Visualization")

    add_h3(doc, "6.3.1 Operational Dashboard & Analytics Views")
    add_body(
        doc,
        "AirSense turns live telemetry into three instant visual perspectives inside Streamlit: "
        "Figure 6.1 displays the Live Telemetry view with all six city cards, weather wind "
        "telemetry, the full CPCB semicircular gauge, and the interactive City Action Policy "
        "Simulator sliders. Figure 6.2 plots colour-coded city markers across India on an "
        "interactive Folium map. Figure 6.3 presents the Business Intelligence & Analytics view, "
        "ranking cities in the Urban Air Quality League (Most Polluted to Cleanest), diagnosing "
        "Smoke vs. Road Dust via the PM_{2.5}/PM_{10} ratio, and detecting Z-score pollution spikes.",
    )

    add_figure(
        doc,
        "Fig 6.1",
        "Live Telemetry view showing six city cards, weather telemetry, full CPCB semicircular gauge, and City Action Policy Simulator.",
        "fig_6_1_live_telemetry.png",
        width_in=5.85,
    )
    add_figure(
        doc,
        "Fig 6.2",
        "Interactive Folium India Air Quality Map with CPCB severity-coloured city markers.",
        "fig_6_2_india_map.png",
        width_in=5.85,
    )
    add_figure(
        doc,
        "Fig 6.3",
        "Business Intelligence & Analytics view showing the Urban Air Quality League, Smoke vs. Road Dust ratio, diurnal pattern, and Z-score spike detector.",
        "fig_6_3_bi_analytics.png",
        width_in=5.85,
    )

    add_h3(doc, "6.3.2 Exploratory Findings")
    add_body(
        doc,
        "Table 6.4 and Figure 6.4 summarize city-by-city AQI distributions and hourly patterns "
        "across the 6,486-row training archive.",
    )

    add_styled_table(
        doc,
        "Table 6.4",
        "City-wise AQI summary and particulate composition in the training dataset.",
        ["City", "Mean AQI", "Median", "Min", "Max", "PM_{2.5} / PM_{10}", "Hours > 100 AQI"],
        [
            ["Delhi", "172.2", "172.0", "102.3", "236.7", "0.674", "100.0%"],
            ["Mumbai", "134.6", "134.6", "86.0", "172.5", "0.633", "98.9%"],
            ["Ahmedabad", "123.1", "123.4", "76.2", "170.5", "0.637", "93.3%"],
            ["Pune", "114.2", "114.1", "77.0", "164.2", "0.651", "81.6%"],
            ["Gandhinagar", "77.9", "78.8", "38.4", "110.2", "0.596", "2.1%"],
            ["Bengaluru", "62.3", "62.5", "32.9", "95.9", "0.606", "0.0%"],
        ],
        [1.1, 0.8, 0.75, 0.7, 0.75, 0.9, 0.95],
        font_size=10.0,
    )

    add_bullet(doc, "City Contrast: ", "Delhi has the highest average AQI (172.2) and remains above 100 AQI for 100.0% of hours, while Bengaluru (62.3) and Gandhinagar (77.9) are cleanest.")
    add_bullet(doc, "Category Breakdown: ", "Overall, 61.0% of hours fall in Moderate, 34.9% in Satisfactory, 2.5% in Good, and 1.7% in Poor.")
    add_bullet(doc, "Fine Smoke vs. Dust: ", "Delhi (0.674) and Pune (0.651) show the highest PM_{2.5}/PM_{10} ratios, indicating finer combustion particles.")
    add_bullet(doc, "Daily Rhythm: ", "Figure 6.4 shows average pollution peaking in late afternoon (~17:30 IST, 123.1) and dipping in the morning (~08:30 IST, 101.6).")

    add_figure(
        doc,
        "Fig 6.4",
        "Average hourly AQI diurnal profile (IST) across the six monitored Indian cities.",
        "fig_6_4_hourly_profile.png",
        width_in=5.8,
    )

    # ══════════════════════════════════════════════════════════════════════════
    # CHAPTER 7: IMPLEMENTATION AND EVALUATION
    # ══════════════════════════════════════════════════════════════════════════
    add_chapter(doc, "Chapter 7: Implementation and Evaluation", page_break=True)

    add_h2(doc, "7.1 Training the Model")
    add_body(
        doc,
        "The LightGBM model (ml/training/train_forecast.py) trains on 6,342 chronologically "
        "ordered samples using 4-fold walk-forward splits (TimeSeriesSplit). Each fold logs "
        "RMSE, MAE, and R² to MLflow alongside two simple baseline guesses: 24-hour persistence "
        "(assuming tomorrow matches yesterday) and a seasonal 24-hour average. Only models "
        "beating the 30.0 AQI RMSE promotion gate are saved to ml/production/lgbm_aqi.pkl and "
        "metrics.json. Figure 7.1 illustrates fold-by-fold RMSE across all four splits.",
    )

    add_figure(
        doc,
        "Fig 7.1",
        "4-fold walk-forward validation comparing LightGBM RMSE against persistence, seasonal baselines, and the 30.0 promotion gate.",
        "fig_7_1_walkforward_comparison.png",
        width_in=5.8,
    )

    add_h2(doc, "7.2 Testing the Model")

    add_h3(doc, "7.2.1 Recursive 48-Hour Forecasting")
    add_body(
        doc,
        "During forecasting (ml/training/predict_forecast.py), the model predicts one hour at "
        "a time, feeds that forecast back into the city's lag history, advances the clock, and "
        "repeats 48 times per city—saving 288 forecast points (48 hours × 6 cities) into "
        "aqi_forecasts in under two seconds.",
    )

    add_h3(doc, "7.2.2 Expanding Uncertainty Bands")
    add_body(
        doc,
        "Forecasts naturally grow less certain further into the future. Using the 1-step "
        "validation error σ_{1} = 7.61, the dashboard draws ±1σ (68%) and ±2σ (95%) confidence "
        "bands expanding with the square root of forecast horizon h:",
    )
    add_formula(doc, "σ_{h} = σ_{1} × √h,   clipped to [10, 500] AQI")
    add_body(
        doc,
        "Figure 7.2 shows the live 48-hour forecast view for Ahmedabad with historical continuity, "
        "the LightGBM forecast curve, and expanding uncertainty bands cleanly separated from the "
        "legend.",
    )

    add_figure(
        doc,
        "Fig 7.2",
        "Live 48-hour AQI forecast view for Ahmedabad showing historical trend, LightGBM trajectory, and expanding ±1σ / ±2σ confidence bands.",
        "fig_7_2_forecast_48h.png",
        width_in=5.85,
    )

    add_h3(doc, "7.2.3 Automated Test Suite")
    add_body(
        doc,
        "All core formulas, Pydantic validation guards, lag pipelines, failover rules, RAG "
        "guardrails, Power BI exports, and health checks are verified automatically by 123 pytest "
        "tests (123 passed in ~20 seconds; Table 7.1).",
    )

    add_styled_table(
        doc,
        "Table 7.1",
        "Automated pytest test suite coverage across all nine AirSense modules.",
        ["Test Module", "What It Verifies in Plain English"],
        [
            ["test_cpcb_calculator.py", "CPCB sub-index interpolation, CO mg/m³ conversion, and colour categories"],
            ["test_validate.py", "Pydantic v2 numeric bounds, coordinates, UTC dates, and error quarantine"],
            ["test_forecast.py", "19-feature pipeline, zero-leakage lag shifts, and physical forecast clamps"],
            ["test_rag.py", "ChromaDB top-3 retrieval, 0.75 distance gate, domain guard, and disclaimer"],
            ["test_hybrid_fetch.py", "Automatic switch from stale WAQI stations (>2h) to Open-Meteo"],
            ["test_bi_export.py", "Power BI Star Schema table keys, hourly grain, and ratio clamps"],
            ["test_replay.py", "7-day historical replay mode for offline classroom demonstrations"],
            ["test_health.py", "Live Kafka, TimescaleDB, Ollama, and Ingestion Daemon heartbeat checks"],
            ["test_airsense_core.py", "Configuration loading, data schemas, and core safety rules"],
            ["Total Suite Result", "123 tests collected, 123 passed (100% passing)"],
        ],
        [2.05, 3.9],
        bold_last_row=True,
        font_size=10.0,
    )

    add_h2(doc, "7.3 Evaluation of Model")

    add_h3(doc, "7.3.1 Result Gathering")
    add_body(
        doc,
        "Table 7.2 reports per-fold validation scores from the tracked production MLflow run "
        "(lgbm_v1). Across all four chronological splits, LightGBM achieved a mean RMSE of 7.61, "
        "mean MAE of 5.77, mean R² of 0.961, and directional accuracy of 94.7% (correctly "
        "predicting whether AQI rises or falls in nearly 19 out of 20 hours).",
    )

    add_styled_table(
        doc,
        "Table 7.2",
        "Walk-forward validation results per fold (AQI units).",
        ["Fold", "LightGBM RMSE", "LightGBM MAE", "Persistence RMSE", "Seasonal RMSE"],
        [
            ["Fold 1", "7.76", "5.86", "58.47", "54.80"],
            ["Fold 2", "7.55", "5.77", "60.77", "56.27"],
            ["Fold 3", "7.65", "5.79", "53.99", "49.42"],
            ["Fold 4", "7.48", "5.65", "60.85", "55.63"],
            ["Mean", "7.61", "5.77", "58.52", "54.03"],
        ],
        [0.95, 1.25, 1.25, 1.25, 1.25],
        bold_last_row=True,
        font_size=10.5,
    )

    add_h3(doc, "7.3.2 Result Analysis")
    add_bullet(doc, "Consistent Across Time: ", "Fold RMSE stays tightly between 7.48 and 7.76 across all four splits, showing steady accuracy without depending on a lucky split.")
    add_bullet(doc, "86–87% Error Reduction: ", "LightGBM reduces RMSE by roughly 87% compared with 24-hour persistence (58.52) and 86% compared with the seasonal baseline (54.03).")
    add_bullet(doc, "Top Forecast Drivers: ", "As shown in Figure 7.3, the previous hour's AQI (aqi_lag_1h) is the strongest driver (1,274 splits; SHAP 26.85), refined by recent PM_{10} (1.87), city profile (1.43), time-of-day cos_hour (1.07), and PM_{2.5} (1.05).")
    add_bullet(doc, "Honest Evaluation Scope: ", "Walk-forward metrics reflect 1-step-ahead accuracy on the CPCB-aligned training dataset; multi-step error grows across the 48-hour forecast as illustrated by the widening confidence bands.")

    add_figure(
        doc,
        "Fig 7.3",
        "LightGBM feature split importance and global SHAP attribution from production metrics.json.",
        "fig_7_3_shap_importance.png",
        width_in=5.85,
    )

    add_h3(doc, "7.3.3 Comparison with ML Techniques")
    add_body(
        doc,
        "Table 7.3 compares mean 4-fold scores across LightGBM and both temporal baselines "
        "evaluated on the exact same chronological folds.",
    )

    add_styled_table(
        doc,
        "Table 7.3",
        "Mean 4-fold benchmark comparison against baseline methods.",
        ["Forecasting Method", "Mean RMSE", "Mean MAE", "Mean R²"],
        [
            ["24-Hour Persistence Baseline", "58.52", "48.73", "−1.267"],
            ["Seasonal 24-Hour Baseline", "54.03", "43.08", "−0.932"],
            ["LightGBM Regressor (AirSense)", "7.61", "5.77", "0.961"],
        ],
        [2.55, 1.15, 1.15, 1.1],
        bold_last_row=True,
        font_size=10.5,
    )

    add_h3(doc, "7.3.4 Hyperparameter Configuration")
    add_body(
        doc,
        "Table 7.4 lists the fixed hyperparameter settings used to train lgbm_v1 cleanly without "
        "overfitting 6,342 rows (random_state = 42).",
    )

    add_styled_table(
        doc,
        "Table 7.4",
        "LightGBM production hyperparameters (lgbm_v1).",
        ["Parameter", "Value", "Plain-English Role"],
        [
            ["n_estimators", "350", "Number of decision trees trained sequentially"],
            ["learning_rate", "0.03", "Small step size for smooth, steady learning"],
            ["num_leaves", "31", "Limits tree branching complexity"],
            ["max_depth", "6", "Prevents overly deep, memorized rules"],
            ["min_child_samples", "20", "Ignores isolated noisy single-hour spikes"],
            ["subsample / colsample_bytree", "0.85 / 0.85", "Samples 85% rows & features per tree to curb overfitting"],
            ["random_state", "42", "Ensures identical repeatable results"],
        ],
        [1.95, 1.05, 2.95],
        font_size=10.0,
    )

    add_h2(doc, "7.4 Deployment of the Model")

    add_h3(doc, "7.4.1 Production Model and Forecaster")
    add_body(
        doc,
        "Once promoted, the production model file (ml/production/lgbm_aqi.pkl) and evaluation "
        "summary (ml/production/metrics.json) are loaded automatically by predict_forecast.py "
        "and the Streamlit forecast tab to display live 48-hour projections.",
    )

    add_h3(doc, "7.4.2 Grounded RAG Health Advisor with ChromaDB and Ollama")
    add_body(
        doc,
        "The AI Health Advisor (rag/health_advisor.py) processes every citizen question through "
        "five safety checks: (1) domain filter blocking off-topic prompts or medicine requests, "
        "(2) top-3 ChromaDB cosine search over WHO 2021 and CPCB documents, (3) 0.75 cosine "
        "distance gate preventing LLM guessing, (4) local Ollama (llama3.2:3b) generation "
        "enriched with live city AQI, and (5) a mandatory medical disclaimer. Figure 7.4 shows "
        "a live Ahmedabad asthma exercise answer generated by llama3.2:3b with 3 retrieved "
        "reference chunks, source citations, and the medical disclaimer.",
    )

    add_figure(
        doc,
        "Fig 7.4",
        "AI Health Advisor live grounded response for Ahmedabad (llama3.2:3b, 3 reference chunks) with verified citations and medical disclaimer.",
        "fig_7_4_ai_advisor.png",
        width_in=5.85,
    )

    add_h3(doc, "7.4.3 Result App: Streamlit Operational Dashboard")
    add_body(
        doc,
        "The main web dashboard (dashboard/app.py on port 8501) unifies six clear views listed "
        "in Table 7.5. Figure 7.5 shows the Pipeline Health Monitor confirming live green status "
        "across Kafka Broker, TimescaleDB, Ollama LLM, and the Ingestion Daemon heartbeat.",
    )

    add_styled_table(
        doc,
        "Table 7.5",
        "Six operational views inside the Streamlit dashboard.",
        ["Dashboard View", "What Faculty & Citizens Can Inspect"],
        [
            ["Live Telemetry", "Six city cards, CPCB semicircular gauge, weather wind speed & 2-slider Policy Simulator"],
            ["India Air Quality Map", "Interactive Folium map with colour-coded city markers"],
            ["Business Intelligence & Analytics", "Urban Air Quality League ranking, Smoke vs. Dust ratio & Z-score spike alerts"],
            ["48-Hour AQI Forecast", "LightGBM 48h curve, ±1σ and ±2σ confidence bands, SHAP drivers & baselines"],
            ["AI Health Advisor", "Persona quick-pills, grounded RAG Q&A, citation expanders & medical disclaimer"],
            ["Pipeline Health", "Live status cards for Kafka, TimescaleDB, Ollama, and Ingestion Daemon heartbeat"],
        ],
        [1.95, 4.0],
        font_size=10.0,
    )

    add_figure(
        doc,
        "Fig 7.5",
        "Real-Time Pipeline Health Monitor showing Kafka Broker, TimescaleDB, Ollama LLM, and Ingestion Daemon all online.",
        "fig_7_5_pipeline_health.png",
        width_in=5.85,
    )

    add_h3(doc, "7.4.4 Power BI Executive Dashboard & Star Schema")
    add_plain_english(
        doc,
        "Kimball Star Schema",
        "Instead of repeating full city names, dates, and weekday labels inside thousands of "
        "rows, a Star Schema stores clean numeric readings in one central Fact table connected "
        "to small City, Date, and Time lookup tables—making Power BI slicers fast and reliable.",
    )
    add_body(
        doc,
        "For management reporting, scripts/export_powerbi_data.py exports a four-table Star "
        "Schema (Table 7.6) paired with AirSense_DarkExecutive_Theme.json and an AirSense "
        "Measures DAX table (Average CPCB AQI, Safe Air Hours %, Toxic Air Hours >300, WHO "
        "Exceedance Hours, and Combustion Ratio PM_{2.5}/PM_{10}).",
    )

    add_styled_table(
        doc,
        "Table 7.6",
        "Power BI Kimball Star Schema tables exported by export_powerbi_data.py.",
        ["CSV Table", "Role", "Key Attributes & Grain"],
        [
            ["fact_aqi_readings.csv", "Fact", "5,000 hourly city rows: AQI, CPCB_AQI, PM_{2.5}, PM_{10}, NO_{2}, CO, SO_{2}, O_{3}, CombustionRatio, DataSource"],
            ["dim_city.csv", "Dimension", "6 monitored cities with State, Tier (Tier 1–3), Latitude, Longitude"],
            ["dim_date.csv", "Dimension", "Calendar hierarchy: DateKey, FullDate, Quarter, Month, DayName, IsWeekend"],
            ["dim_time.csv", "Dimension", "24 hourly buckets: TimeKey, Hour24, Period, DayNight, IsRushHour"],
        ],
        [1.7, 0.9, 3.35],
        font_size=10.0,
    )

    add_body(
        doc,
        "Figures 7.6 through 7.8 showcase all three manual Power BI Desktop views cleanly cropped "
        "for executive presentation: the City Command overview (Figure 7.6), the AI-assisted "
        "Pollution Crisis & Root Cause Hub (Figure 7.7), and the underlying 1-to-many Star "
        "Schema relationship diagram (Figure 7.8).",
    )

    add_figure(
        doc,
        "Fig 7.6",
        "Power BI City Command executive dashboard displaying KPI cards, daily trends, health risk exposure, and city ranking.",
        "fig_7_6_powerbi_dashboard.png",
        width_in=5.85,
    )
    add_figure(
        doc,
        "Fig 7.7",
        "Power BI Pollution Crisis & Root Cause Hub featuring AI narrative insights, Key Influencers, hourly heatmap, and root-cause drill-down.",
        "fig_7_7_powerbi_crisis.png",
        width_in=5.85,
    )
    add_figure(
        doc,
        "Fig 7.8",
        "Power BI Kimball Star Schema data model linking fact_aqi_readings to dim_city, dim_date, dim_time, and AirSense Measures.",
        "fig_7_8_powerbi_star_schema.png",
        width_in=5.85,
    )

    add_h3(doc, "7.4.5 AirSense Experience Lab (Interactive & Offline Citizen Layer)")
    add_plain_english(
        doc,
        "AirSense Experience Lab",
        "Graphs can feel abstract to non-technical viewers. The Experience Lab turns AQI "
        "numbers into things anyone understands immediately: breathing 3D lungs, real-looking "
        "smog over a city skyline, a 3D map of India, a spoken 30-second TV news bulletin, and "
        "a phone QR code citizens can scan on local Wi-Fi.",
    )
    add_body(
        doc,
        "Implemented in dashboard/pages/99_Experience_Lab.py and paired with the local LAN "
        "Mobile Companion (mobile_companion/server.py on port 8000), the Experience Lab runs "
        "100% offline with zero external CDNs and three interactive modes:",
    )
    add_bullet(
        doc,
        "Tab 1 — Bio-Impact 3D Lungs & Smog Reality Lens (Figure 7.9): ",
        "Uses an inline Three.js 3D lung model whose breathing speed, trapped particles, and "
        "daily cigarette-equivalent meter react in real time to the selected city, +48h forecast "
        "slider, and traffic/dust curb sliders, alongside a live atmospheric haze and client-side "
        "webcam lens.",
    )
    add_bullet(
        doc,
        "Tab 2 — 100% Offline 3D India Hologram & Diwali Crisis Replay (Figure 7.10, Top): ",
        "Renders extruded 3D pollution columns over an offline india_states.geojson map with "
        "synced live readings, a 48-hour Diwali Crisis Replay animation, and policy relief "
        "controls.",
    )
    add_bullet(
        doc,
        "Tab 3 — Offline WAV TV Bulletin & Session-Token-Locked Phone QR (Figure 7.10, Bottom): ",
        "Generates a 30-second offline Windows WAV news anchor broadcast and displays a LAN QR "
        "code opening the citizen smartphone web app on port 8000—protected by an ephemeral "
        "session token (mobile_session.json) and per-IP rate limiting.",
    )
    add_body(
        doc,
        "Across all Experience Lab tabs, an honest data-freshness header pill distinguishes Live "
        "TimescaleDB from Stale DB or Offline Demo Snapshot, and the optional webcam lens runs "
        "strictly inside the browser without saving frames.",
    )

    add_figure(
        doc,
        "Fig 7.9",
        "AirSense Experience Lab Tab 1: Full-width Bio-Impact 3D Lungs, daily cigarette equivalent, safest 2-hour window, and Smog Reality Lens.",
        "fig_7_10_experience_lab_bio.png",
        width_in=5.85,
    )
    add_figure(
        doc,
        "Fig 7.10",
        "AirSense Experience Lab Tabs 2 & 3: (Top) 100% Offline 3D India Hologram and (Bottom) Offline WAV TV Bulletin with token-locked Phone QR.",
        "fig_7_11_experience_lab_holo_tv.png",
        width_in=5.3,
    )

    add_h3(doc, "7.4.6 Resilience Features & One-Click Automation")
    add_body(
        doc,
        "Three safeguards keep AirSense live-demo ready: (1) WAQI-to-Open-Meteo failover with "
        "48-hour gap healing, (2) direct-DB fallback plus 7-day offline replay "
        "(scripts/run_offline_demo.bat), and (3) one-click batch launchers (START_AIRSENSE.bat, "
        "STOP_AIRSENSE.bat, and LAUNCH_EXPERIENCE_LAB.bat).",
    )

    # ══════════════════════════════════════════════════════════════════════════
    # CHAPTER 8: CONCLUSION
    # ══════════════════════════════════════════════════════════════════════════
    add_chapter(doc, "Chapter 8: Conclusion", page_break=True)

    add_h2(doc, "8.1 Conclusion")
    add_body(
        doc,
        "AirSense proves that a complete real-time air quality streaming, forecasting, grounded "
        "GenAI, and executive BI platform can be built using open-source tools and run reliably on "
        "a single laptop at zero recurring cloud cost. Every project objective was achieved:",
    )
    for c in [
        "Reliable Streaming Ingestion: Live WAQI collection with automatic Open-Meteo failover and 48-hour gap healing feeds Apache Kafka topic aqi_raw seamlessly.",
        "Clean Time-Series Storage: Pydantic v2 checks quarantine invalid messages while storing valid records in a 1-day-chunked TimescaleDB hypertable.",
        "Accurate 48-Hour Forecasting: LightGBM with 19 features achieved RMSE 7.61, MAE 5.77, R² 0.961, and 94.7% directional accuracy—cutting error by ~87% vs. persistence (58.52) and ~86% vs. seasonal (54.03) baselines.",
        "Safe Private Health Advice: ChromaDB + local Ollama (llama3.2:3b) answers strictly from WHO 2021 and CPCB guidance, blocks off-topic prompts, and includes a medical disclaimer.",
        "Actionable Visuals & Verified QA: Six Streamlit views, three Power BI deliverables, an interactive 3D Experience Lab with token-locked mobile QR access, and 123 passing pytest tests deliver a viva-ready solution.",
    ]:
        add_bullet(doc, "", c)

    add_h2(doc, "8.2 Limitations and Future Scope")
    add_h3(doc, "Limitations")
    for bp, txt in [
        ("Training Dataset Origin: ", "The 45-day, 6,486-record training archive was generated from CPCB-aligned city profiles rather than long-term raw station logs, so benchmark scores apply to that profiled dataset."),
        ("Recursive Horizon Drift: ", "Walk-forward checks measure 1-step-ahead error; multi-step recursive predictions accumulate greater uncertainty toward hour 48."),
        ("Baseline Scope: ", "LightGBM was benchmarked against persistence and seasonal baselines rather than XGBoost, Random Forest, or LSTM networks."),
        ("Weather Inputs: ", "Live wind speed, temperature, and humidity appear on dashboards, but are not yet included in the 19 LightGBM training features."),
        ("Compact 3B LLM Size: ", "Using a laptop-friendly 3B model keeps memory low, making response richness strongly reliant on top-3 document retrieval."),
    ]:
        add_bullet(doc, bp, txt)

    add_h3(doc, "Future Scope")
    for f in [
        "Retrain and benchmark LightGBM, XGBoost, and LSTM directly on accumulated live TimescaleDB logs with horizon-wise error tracking (t+6h, t+12h, t+24h, t+48h).",
        "Add live wind speed, humidity, and temperature into the ML feature pipeline.",
        "Schedule automatic champion-challenger retraining with MLflow promotion gating.",
        "Enable automated Telegram/mobile alerts whenever a city crosses Poor or Very Poor AQI bands.",
        "Expand monitoring beyond the initial six hubs to hyper-local neighborhood sensors.",
    ]:
        add_bullet(doc, "", f)

    # ══════════════════════════════════════════════════════════════════════════
    # REFERENCES (Harvard Style)
    # ══════════════════════════════════════════════════════════════════════════
    add_chapter(doc, "References", page_break=True)

    refs = [
        "Box, G.E.P. and Jenkins, G.M. (1976) Time Series Analysis: Forecasting and Control, Holden-Day, San Francisco.",
        "Central Pollution Control Board (2009) National Ambient Air Quality Standards, Ministry of Environment, Forest and Climate Change, Government of India.",
        "Central Pollution Control Board (2014) National Air Quality Index, Ministry of Environment, Forest and Climate Change, Government of India.",
        "Chen, T. and Guestrin, C. (2016) 'XGBoost: A Scalable Tree Boosting System', Proceedings of the 22nd ACM SIGKDD International Conference on Knowledge Discovery and Data Mining, pp. 785–794.",
        "Hochreiter, S. and Schmidhuber, J. (1997) 'Long Short-Term Memory', Neural Computation, Vol. 9, No. 8, pp. 1735–1780.",
        "Ke, G. et al. (2017) 'LightGBM: A Highly Efficient Gradient Boosting Decision Tree', Advances in Neural Information Processing Systems 30, pp. 3146–3154.",
        "Kimball, R. and Ross, M. (2013) The Data Warehouse Toolkit: The Definitive Guide to Dimensional Modeling, 3rd edn, Wiley, Indianapolis.",
        "Kreps, J., Narkhede, N. and Rao, J. (2011) 'Kafka: A Distributed Messaging System for Log Processing', Proceedings of the NetDB Workshop.",
        "Kumar, A. and Goyal, P. (2011) 'Forecasting of Air Quality in Delhi Using Principal Component Regression Technique', Atmospheric Pollution Research, Vol. 2, No. 4, pp. 436–444.",
        "Lewis, P. et al. (2020) 'Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks', Advances in Neural Information Processing Systems 33, pp. 9459–9474.",
        "Lundberg, S.M. and Lee, S.-I. (2017) 'A Unified Approach to Interpreting Model Predictions', Advances in Neural Information Processing Systems 30, pp. 4765–4774.",
        "Reimers, N. and Gurevych, I. (2019) 'Sentence-BERT: Sentence Embeddings using Siamese BERT-Networks', Proceedings of EMNLP-IJCNLP, pp. 3982–3992.",
        "World Health Organization (2021) WHO Global Air Quality Guidelines: Particulate Matter (PM2.5 and PM10), Ozone, Nitrogen Dioxide, Sulfur Dioxide and Carbon Monoxide, Geneva.",
    ]
    for i, ref in enumerate(refs, start=1):
        add_numbered_item(doc, i, "", ref)

    # ══════════════════════════════════════════════════════════════════════════
    # POPULATE DYNAMIC LIST OF FIGURES & LIST OF TABLES (PAGEREF FIELDS)
    # ══════════════════════════════════════════════════════════════════════════
    def populate_ref_table(anchor_p, items: list[tuple[str, str, str]], col1_hdr: str) -> None:
        tbl = doc.add_table(rows=len(items) + 1, cols=3)
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        tbl.autofit = False
        set_table_borders(tbl)
        widths = [1.0, 4.25, 0.7]
        hdr = tbl.rows[0]
        set_row_header(hdr)
        set_row_cant_split(hdr)
        for j, htxt in enumerate((col1_hdr, "Description", "Page")):
            c = hdr.cells[j]
            c.width = Inches(widths[j])
            set_cell_shading(c, "E8EEF5")
            set_cell_margins(c, top=65, bottom=65, left=90, right=90)
            p = c.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.RIGHT if j == 2 else WD_ALIGN_PARAGRAPH.LEFT
            set_run_font(p.add_run(htxt), 10.5, bold=True, color=NAVY)

        for idx, (lbl, cap, bm) in enumerate(items):
            r = tbl.rows[idx + 1]
            set_row_cant_split(r)
            bg = "F8FAFC" if idx % 2 == 1 else None
            for j in range(3):
                c = r.cells[j]
                c.width = Inches(widths[j])
                if bg:
                    set_cell_shading(c, bg)
                set_cell_margins(c, top=55, bottom=55, left=90, right=90)
                p = c.paragraphs[0]
                p.paragraph_format.space_before = Pt(0)
                p.paragraph_format.space_after = Pt(0)
                p.paragraph_format.line_spacing = 1.08
                if j == 0:
                    set_run_font(p.add_run(lbl), 10.0, bold=True, color=NAVY)
                elif j == 1:
                    add_rich_runs(p, cap, 10.0, color=DARK)
                else:
                    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
                    add_field(p, f"PAGEREF {bm} \\h", placeholder="1", size_pt=10.0, bold=True, color=NAVY)

        anchor_p._p.addnext(tbl._tbl)

    populate_ref_table(lof_placeholder, FIGURE_REFS, "Figure")
    populate_ref_table(lot_placeholder, TABLE_REFS, "Table")

    doc.save(OUT_DOCX)
    print(f"SAVED_DOCX: {OUT_DOCX} | FIGURES: {len(FIGURE_REFS)} | TABLES: {len(TABLE_REFS)}")


if __name__ == "__main__":
    build_document()
