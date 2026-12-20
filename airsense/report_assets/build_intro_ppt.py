"""
AirSense — 6-Slide Widescreen (16:9) Executive Introductory Pitch Deck Builder
Outputs:
  - airsense/report_output/AirSense_Intro_Pitch_Deck.pptx
  - airsense/report_output/AirSense_Intro_Pitch_Deck.pdf (via PowerPoint COM)
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.oxml.xmlchemy import OxmlElement
from pptx.util import Inches, Pt

AIRSENSE_ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = AIRSENSE_ROOT / "report_assets"
LOGO_DIR = ASSETS_DIR / "logos"
FIG_DIR = ASSETS_DIR / "figures"
OUT_DIR = AIRSENSE_ROOT / "report_output"
OUT_DIR.mkdir(parents=True, exist_ok=True)

OUT_PPTX = (OUT_DIR / "AirSense_Intro_Pitch_Deck.pptx").resolve()
OUT_PDF = (OUT_DIR / "AirSense_Intro_Pitch_Deck.pdf").resolve()

SLIDE_W = Inches(13.333)
SLIDE_H = Inches(7.5)
FONT_MAIN = "Segoe UI"

# ── Dark Executive Theme (Matching AirSense UI) ───────────────────────────────
BG_NAVY = RGBColor(0x0B, 0x12, 0x20)
CARD_BG = RGBColor(0x14, 0x1F, 0x35)
CARD_BG_ALT = RGBColor(0x0F, 0x1A, 0x2E)
CARD_BORDER = RGBColor(0x25, 0x35, 0x54)
WHITE = RGBColor(0xF8, 0xFA, 0xFC)
SLATE = RGBColor(0xCB, 0xD5, 0xE1)
MUTED = RGBColor(0x94, 0xA3, 0xB8)
CYAN = RGBColor(0x38, 0xBD, 0xF8)
EMERALD = RGBColor(0x10, 0xB9, 0x81)
AMBER = RGBColor(0xF5, 0x9E, 0x0B)
CORAL = RGBColor(0xEF, 0x44, 0x44)
PURPLE = RGBColor(0xA8, 0x55, 0xF7)
DARK_TEXT = RGBColor(0x0B, 0x12, 0x20)

BANNED_TERMS = (
    "µg/m³",
    "ug/m3",
    "rmse",
    "mae",
    "r²",
    "384-d",
    "cosine",
    "piecewise linear interpolation",
    "shift(1)",
    "sin/cos",
    "kimball",
    "dax",
    "hypertable",
)


def set_slide_bg(slide, color: RGBColor = BG_NAVY) -> None:
    bg = slide.background
    fill = bg.fill
    fill.solid()
    fill.fore_color.rgb = color


def add_rect(
    slide,
    x: float,
    y: float,
    w: float,
    h: float,
    fill_color: RGBColor,
    border_color: RGBColor | None = None,
    border_pt: float = 1.0,
    rounded: bool = True,
    radius: float = 0.06,
):
    shape_type = MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE
    shp = slide.shapes.add_shape(shape_type, Inches(x), Inches(y), Inches(w), Inches(h))
    if rounded and len(shp.adjustments) > 0:
        shp.adjustments[0] = radius
    shp.fill.solid()
    shp.fill.fore_color.rgb = fill_color
    if border_color is not None:
        shp.line.color.rgb = border_color
        shp.line.width = Pt(border_pt)
    else:
        shp.line.fill.background()
    shp.shadow.inherit = False
    return shp


def add_text(
    slide,
    x: float,
    y: float,
    w: float,
    h: float,
    text: str,
    size_pt: float = 16,
    bold: bool = False,
    italic: bool = False,
    color: RGBColor = WHITE,
    align: PP_ALIGN = PP_ALIGN.LEFT,
    valign: MSO_ANCHOR = MSO_ANCHOR.TOP,
    line_spacing: float = 1.15,
):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = valign
    tf.margin_left = Inches(0.04)
    tf.margin_right = Inches(0.04)
    tf.margin_top = Inches(0.02)
    tf.margin_bottom = Inches(0.02)
    p = tf.paragraphs[0]
    p.alignment = align
    p.line_spacing = line_spacing
    run = p.add_run()
    run.text = text
    run.font.name = FONT_MAIN
    run.font.size = Pt(size_pt)
    run.font.bold = bold
    run.font.italic = italic
    run.font.color.rgb = color
    return tb


def add_picture_fitted(
    slide,
    img_path: Path,
    box_x: float,
    box_y: float,
    box_w: float,
    box_h: float,
) -> None:
    if not img_path.exists():
        raise FileNotFoundError(f"Required asset missing: {img_path}")
    with Image.open(img_path) as im:
        iw, ih = im.size
    scale = min(box_w / iw, box_h / ih)
    disp_w = iw * scale
    disp_h = ih * scale
    px = box_x + (box_w - disp_w) / 2.0
    py = box_y + (box_h - disp_h) / 2.0
    slide.shapes.add_picture(str(img_path), Inches(px), Inches(py), Inches(disp_w), Inches(disp_h))


def add_footer(slide, slide_num: int, total: int = 6) -> None:
    add_rect(slide, 0.55, 7.00, 12.23, 0.015, CARD_BORDER, rounded=False)
    add_text(
        slide,
        0.55,
        7.05,
        9.5,
        0.32,
        "AirSense  ·  M.Sc. IT (BI & Analytics)  ·  Gujarat University CPC",
        size_pt=11,
        color=MUTED,
        align=PP_ALIGN.LEFT,
    )
    add_text(
        slide,
        11.2,
        7.05,
        1.58,
        0.32,
        f"{slide_num} / {total}",
        size_pt=11,
        bold=True,
        color=SLATE,
        align=PP_ALIGN.RIGHT,
    )


def set_notes(slide, notes_text: str) -> None:
    notes = slide.notes_slide
    tf = notes.notes_text_frame
    tf.text = notes_text.strip()


def set_cell_border(cell, border_color: str = "253554", width_emu: int = 12700) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    for edge in ("lnL", "lnR", "lnT", "lnB"):
        existing = tcPr.find(qn(f"a:{edge}"))
        if existing is not None:
            tcPr.remove(existing)
        ln = OxmlElement(f"a:{edge}")
        ln.set("w", str(width_emu))
        ln.set("cap", "flat")
        ln.set("cmpd", "sng")
        ln.set("algn", "ctr")
        solidFill = OxmlElement("a:solidFill")
        srgbClr = OxmlElement("a:srgbClr")
        srgbClr.set("val", border_color)
        solidFill.append(srgbClr)
        ln.append(solidFill)
        tcPr.append(ln)


def set_cell_margins(cell, left: float = 0.10, right: float = 0.10, top: float = 0.06, bottom: float = 0.06) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    tcPr.set("marL", str(int(Inches(left))))
    tcPr.set("marR", str(int(Inches(right))))
    tcPr.set("marT", str(int(Inches(top))))
    tcPr.set("marB", str(int(Inches(bottom))))


# ── Slide Builders ────────────────────────────────────────────────────────────

def build_slide_1(prs: Presentation) -> None:
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_slide_bg(slide)

    # Top slim gradient-like accent bar
    add_rect(slide, 0.0, 0.0, 6.67, 0.08, CYAN, rounded=False)
    add_rect(slide, 6.67, 0.0, 6.67, 0.08, EMERALD, rounded=False)

    # Frosted-white logo pill strip (pure white so logo backgrounds blend invisibly)
    strip_x, strip_y, strip_w, strip_h = 2.65, 0.48, 8.03, 1.24
    add_rect(slide, strip_x, strip_y, strip_w, strip_h, RGBColor(0xFF, 0xFF, 0xFF), border_color=CYAN, border_pt=1.5, radius=0.35)

    logo_files = [
        LOGO_DIR / "page2_img2_406x158.png",
        LOGO_DIR / "page2_img1_431x535.png",
        LOGO_DIR / "page2_img0_327x327.png",
    ]
    slot_w = (strip_w - 0.8) / 3.0
    for idx, lp in enumerate(logo_files):
        sx = strip_x + 0.4 + idx * slot_w
        add_picture_fitted(slide, lp, sx + 0.15, strip_y + 0.14, slot_w - 0.30, strip_h - 0.28)

    # Subtle category eyebrow
    add_text(
        slide,
        1.2,
        1.98,
        10.93,
        0.38,
        "M.SC. IT (BUSINESS INTELLIGENCE & ANALYTICS) CAPSTONE SHOWCASE",
        size_pt=13,
        bold=True,
        color=CYAN,
        align=PP_ALIGN.CENTER,
    )

    # Hero Title
    add_text(
        slide,
        1.0,
        2.32,
        11.33,
        1.05,
        "AirSense",
        size_pt=56,
        bold=True,
        color=WHITE,
        align=PP_ALIGN.CENTER,
    )

    # Accent underline
    add_rect(slide, 5.85, 3.38, 1.63, 0.05, EMERALD, rounded=True, radius=0.5)

    # Human Subtitle
    add_text(
        slide,
        1.1,
        3.56,
        11.13,
        0.65,
        "Turning Live City Air Into 48-Hour Forecasts & Private Health Advice",
        size_pt=22,
        bold=False,
        color=SLATE,
        align=PP_ALIGN.CENTER,
    )

    # 3 Crisp Accent Pills
    pills = [
        ("6 Indian Cities", CYAN, RGBColor(0x0E, 0x29, 0x3D)),
        ("100% Private & Local", EMERALD, RGBColor(0x0B, 0x29, 0x24)),
        ("₹0 Cloud Cost", AMBER, RGBColor(0x2B, 0x21, 0x10)),
    ]
    pill_w = 2.95
    pill_h = 0.50
    gap = 0.35
    start_x = (13.333 - (3 * pill_w + 2 * gap)) / 2.0
    for i, (label, border_c, fill_c) in enumerate(pills):
        px = start_x + i * (pill_w + gap)
        add_rect(slide, px, 4.35, pill_w, pill_h, fill_c, border_color=border_c, border_pt=1.5, radius=0.45)
        add_text(
            slide,
            px,
            4.35,
            pill_w,
            pill_h,
            label,
            size_pt=15,
            bold=True,
            color=WHITE,
            align=PP_ALIGN.CENTER,
            valign=MSO_ANCHOR.MIDDLE,
        )

    # Bottom Metadata Card
    add_rect(slide, 0.65, 5.26, 12.03, 1.56, CARD_BG, border_color=CARD_BORDER, border_pt=1.2, radius=0.08)
    add_text(
        slide,
        0.75,
        5.38,
        11.83,
        0.52,
        "Team:  Parmar Kamal (202527600007)   |   Pandya Krushna (202527600006)   |   Jadeja Meetrajsinh (202527600001)",
        size_pt=13.5,
        bold=True,
        color=WHITE,
        align=PP_ALIGN.CENTER,
        valign=MSO_ANCHOR.MIDDLE,
    )
    add_rect(slide, 2.2, 5.98, 8.93, 0.015, CARD_BORDER, rounded=False)
    add_text(
        slide,
        0.75,
        6.10,
        11.83,
        0.52,
        "Guided by: Ms. Swati Solanki   ·   Centre for Professional Courses, Gujarat University   ·   December 2026",
        size_pt=14,
        color=SLATE,
        align=PP_ALIGN.CENTER,
        valign=MSO_ANCHOR.MIDDLE,
    )

    set_notes(
        slide,
        "Good morning respected faculty and guests. We are team AirSense from M.Sc. IT (BI & Analytics) at Gujarat University CPC. "
        "In the next three minutes, we will show how AirSense turns live city air readings across six Indian cities into 48-hour forecasts "
        "and private, grounded health advice—running completely on a single laptop with zero cloud cost.",
    )


def build_slide_2(prs: Presentation) -> None:
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_slide_bg(slide)

    add_text(
        slide,
        0.60,
        0.38,
        12.13,
        0.62,
        "Why AirSense Matters: India's Silent Everyday Health Crisis",
        size_pt=28,
        bold=True,
        color=WHITE,
    )

    cards = [
        (
            "#6 Globally",
            "India ranks 6th most polluted country on Earth — air nearly 10× dirtier than WHO's safe limit.",
            "Source: IQAir World Air Quality Report 2025",
            CORAL,
        ),
        (
            "99%+ of India",
            "Over 140 Crore Indians breathe air worse than global health guidelines every single day.",
            "Source: WHO / Greenpeace India",
            AMBER,
        ),
        (
            "20+ Lakh Deaths / Yr",
            "Air pollution is the #2 leading killer worldwide — ahead of even tobacco smoking.",
            "Source: State of Global Air 2025",
            CORAL,
        ),
        (
            "3.5 Years Lost",
            "Cuts 3.5 years off the average Indian lifespan — and 8.2 years in Delhi-NCR.",
            "Source: Univ. of Chicago AQLI 2025",
            CYAN,
        ),
    ]

    card_w = 5.90
    card_h = 2.15
    gap_x = 0.33
    gap_y = 0.25
    start_x = 0.60
    start_y = 1.18

    for idx, (stat, desc, source, accent) in enumerate(cards):
        col = idx % 2
        row = idx // 2
        cx = start_x + col * (card_w + gap_x)
        cy = start_y + row * (card_h + gap_y)

        add_rect(slide, cx, cy, card_w, card_h, CARD_BG, border_color=CARD_BORDER, border_pt=1.2, radius=0.06)
        add_rect(slide, cx + 0.02, cy + 0.14, 0.08, card_h - 0.28, accent, rounded=True, radius=0.5)

        add_text(slide, cx + 0.28, cy + 0.16, card_w - 0.40, 0.62, stat, size_pt=35, bold=True, color=accent)
        add_text(
            slide,
            cx + 0.28,
            cy + 0.86,
            card_w - 0.48,
            0.84,
            desc,
            size_pt=16,
            color=WHITE,
            line_spacing=1.2,
        )
        add_text(
            slide,
            cx + 0.28,
            cy + 1.76,
            card_w - 0.48,
            0.28,
            source,
            size_pt=11,
            italic=True,
            color=MUTED,
        )

    # Bottom Relatable Punchline Banner
    add_rect(
        slide,
        0.60,
        5.90,
        12.13,
        0.88,
        RGBColor(0x16, 0x28, 0x26),
        border_color=EMERALD,
        border_pt=1.5,
        radius=0.14,
    )
    add_rect(slide, 0.62, 5.98, 0.09, 0.72, AMBER, rounded=True, radius=0.5)
    add_text(
        slide,
        0.90,
        5.94,
        11.65,
        0.80,
        "Real-Life Feel: Breathing heavily polluted city air can equal smoking 5 to 8 cigarettes a day — without ever lighting one.",
        size_pt=16,
        bold=True,
        color=RGBColor(0xFD, 0xE6, 0x8A),
        valign=MSO_ANCHOR.MIDDLE,
    )

    add_footer(slide, 2)
    set_notes(
        slide,
        "Before looking at software, let us look at the real problem. India ranks sixth globally in air pollution, and over 140 crore citizens "
        "breathe unsafe air every day, losing an average of three and a half years of life. On heavy smog days, simply breathing city air "
        "hits our lungs like smoking five to eight cigarettes without ever lighting one.",
    )


def build_slide_3(prs: Presentation) -> None:
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_slide_bg(slide)

    add_text(
        slide,
        0.60,
        0.36,
        12.13,
        0.58,
        "If Popular Apps Already Exist, Why Are Citizens Still Confused?",
        size_pt=27,
        bold=True,
        color=WHITE,
    )

    # Top Curiosity Callout Strip
    add_rect(slide, 0.60, 1.05, 12.13, 1.38, CARD_BG_ALT, border_color=CARD_BORDER, border_pt=1.2, radius=0.08)
    add_text(
        slide,
        0.82,
        1.12,
        11.7,
        0.32,
        'The "Same Street, Two Warnings" Problem',
        size_pt=13,
        bold=True,
        color=CYAN,
    )

    # Left pill (CPCB)
    add_rect(slide, 0.82, 1.48, 5.15, 0.46, RGBColor(0x0B, 0x2B, 0x24), border_color=EMERALD, border_pt=1.4, radius=0.35)
    add_text(
        slide,
        0.92,
        1.48,
        4.95,
        0.46,
        'App A (Indian CPCB Scale): "92 — Satisfactory"',
        size_pt=15,
        bold=True,
        color=RGBColor(0x6E, 0xE7, 0xB7),
        align=PP_ALIGN.CENTER,
        valign=MSO_ANCHOR.MIDDLE,
    )

    add_text(
        slide,
        6.04,
        1.48,
        0.60,
        0.46,
        "vs.",
        size_pt=15,
        bold=True,
        color=MUTED,
        align=PP_ALIGN.CENTER,
        valign=MSO_ANCHOR.MIDDLE,
    )

    # Right pill (Global / US)
    add_rect(slide, 6.70, 1.48, 5.80, 0.46, RGBColor(0x2E, 0x16, 0x1B), border_color=CORAL, border_pt=1.4, radius=0.35)
    add_text(
        slide,
        6.80,
        1.48,
        5.60,
        0.46,
        'App B (Global / US Scale): "149 — Unhealthy"',
        size_pt=15,
        bold=True,
        color=RGBColor(0xFC, 0xA5, 0xA5),
        align=PP_ALIGN.CENTER,
        valign=MSO_ANCHOR.MIDDLE,
    )

    add_text(
        slide,
        0.82,
        2.00,
        11.68,
        0.34,
        "Takeaway: Different countries use different scales — leaving families unsure if it's safe to step out.",
        size_pt=14,
        bold=True,
        color=SLATE,
        align=PP_ALIGN.CENTER,
    )

    # Comparison Table
    headers = [
        "Popular Platform",
        "Indian CPCB Rules",
        "48-Hour Forecast",
        "Personal Health Q&A",
        "Private & Local (Zero Cloud)",
    ]
    rows = [
        ["CPCB / SAMEER App", "Yes (Official)", "No (Live/Past Only)", "No", "No"],
        ["SAFAR-Air (Govt.)", "Yes (Official)", "4 Metros Only", "No (Static Alerts)", "No"],
        ["Google Weather / IQAir", "Global / US Default", "Yes (Satellite Grid)", "Generic 1-Line Tips", "Cloud Only"],
        ["ChatGPT / AI Chatbots", "No Live Sensors", "No", "Guesses / Can Hallucinate", "Sends Data to Cloud"],
        ["AirSense (Our System)", "Yes + Auto-Backup", "Yes (6 Cities AI)", "Yes (WHO & CPCB Rules)", "Yes (100% Laptop + BI)"],
    ]

    table_shape = slide.shapes.add_table(6, 5, Inches(0.60), Inches(2.60), Inches(12.13), Inches(4.18))
    tbl = table_shape.table
    col_widths = [2.65, 2.30, 2.30, 2.50, 2.38]
    for i, cw in enumerate(col_widths):
        tbl.columns[i].width = Inches(cw)

    def cell_color_for(val: str, is_airsense: bool) -> RGBColor:
        if is_airsense:
            return EMERALD if val.startswith("Yes") else WHITE
        low = val.lower()
        if low.startswith("yes"):
            return EMERALD
        if low.startswith("no") or "cloud" in low or "hallucinate" in low:
            return CORAL
        return AMBER

    # Header Row
    for c_idx, h_text in enumerate(headers):
        cell = tbl.cell(0, c_idx)
        cell.fill.solid()
        cell.fill.fore_color.rgb = RGBColor(0x1B, 0x2B, 0x48)
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        set_cell_margins(cell, 0.10, 0.10, 0.08, 0.08)
        set_cell_border(cell, "334155")
        p = cell.text_frame.paragraphs[0]
        p.alignment = PP_ALIGN.LEFT if c_idx == 0 else PP_ALIGN.CENTER
        r = p.add_run()
        r.text = h_text
        r.font.name = FONT_MAIN
        r.font.size = Pt(13.5)
        r.font.bold = True
        r.font.color.rgb = CYAN

    # Data Rows
    for r_idx, row_vals in enumerate(rows, start=1):
        is_airsense = r_idx == len(rows)
        row_bg = RGBColor(0x0D, 0x2C, 0x35) if is_airsense else (CARD_BG if r_idx % 2 == 1 else CARD_BG_ALT)
        border_hex = "10B981" if is_airsense else "253554"

        for c_idx, val in enumerate(row_vals):
            cell = tbl.cell(r_idx, c_idx)
            cell.fill.solid()
            cell.fill.fore_color.rgb = row_bg
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            set_cell_margins(cell, 0.10, 0.10, 0.06, 0.06)
            set_cell_border(cell, border_hex, 19050 if is_airsense else 12700)

            p = cell.text_frame.paragraphs[0]
            p.alignment = PP_ALIGN.LEFT if c_idx == 0 else PP_ALIGN.CENTER
            r = p.add_run()
            r.text = val
            r.font.name = FONT_MAIN
            r.font.size = Pt(14 if is_airsense else 13.5)
            r.font.bold = is_airsense or (c_idx == 0)
            if c_idx == 0:
                r.font.color.rgb = CYAN if is_airsense else WHITE
            else:
                r.font.color.rgb = cell_color_for(val, is_airsense)

    add_footer(slide, 3)
    set_notes(
        slide,
        "Even when citizens check weather apps, they get confused because two apps on the same street can report '92 Satisfactory' "
        "and '149 Unhealthy' depending on Indian versus US rules. Existing government apps lack 48-hour AI forecasts and personal Q&A, "
        "while public chatbots lack live sensors and send data to the cloud. AirSense unites official Indian rules, 48-hour forecasts, "
        "and grounded health Q&A privately on one laptop.",
    )


def build_slide_4(prs: Presentation) -> None:
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_slide_bg(slide)

    add_text(
        slide,
        0.60,
        0.36,
        12.13,
        0.58,
        "How AirSense Works: 5 Simple Steps From Street Air to Safe Action",
        size_pt=26,
        bold=True,
        color=WHITE,
    )
    add_text(
        slide,
        0.60,
        0.96,
        12.13,
        0.38,
        "Easy memory formula:  I – S – T – I – P   (Built to run smoothly on one student laptop)",
        size_pt=16,
        bold=True,
        color=CYAN,
    )

    steps = [
        (
            "1",
            "I · Collect",
            "Dual-SIM Backup",
            "Fetches live air every hour across 6 cities; switches to backup automatically if a sensor stops.",
            "WAQI · Open-Meteo",
            CYAN,
        ),
        (
            "2",
            "S · Check & Protect",
            "Post Office + Guard",
            "Queues readings safely so none are lost and blocks broken sensor numbers.",
            "Apache Kafka · Pydantic",
            EMERALD,
        ),
        (
            "3",
            "T · Store Fast",
            "Daily Date Folders",
            "Splits readings by day so checking today's air stays instant on one laptop.",
            "TimescaleDB · Docker",
            PURPLE,
        ),
        (
            "4",
            "I · Think & Advise",
            "Forecaster + Open-Book Doctor",
            "Predicts the next 48 hours and answers health questions strictly from WHO/CPCB books.",
            "LightGBM · Local Ollama",
            AMBER,
        ),
        (
            "5",
            "P · Show Everyone",
            "3 Audiences, 3 Views",
            "Live control room for analysts, Power BI for leaders, and 3D/QR visuals for citizens.",
            "Streamlit · Power BI · QR",
            CORAL,
        ),
    ]

    card_w = 2.18
    card_h = 5.05
    arrow_gap = 0.30
    start_x = 0.60
    card_y = 1.60

    for idx, (num, title, analogy, desc, tech, accent) in enumerate(steps):
        cx = start_x + idx * (card_w + arrow_gap)

        # Card container
        add_rect(slide, cx, card_y, card_w, card_h, CARD_BG, border_color=CARD_BORDER, border_pt=1.2, radius=0.06)
        add_rect(slide, cx + 0.02, card_y + 0.02, card_w - 0.04, 0.09, accent, rounded=False)

        # Step badge circle
        badge = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(cx + 0.79), Inches(card_y + 0.22), Inches(0.60), Inches(0.60))
        badge.fill.solid()
        badge.fill.fore_color.rgb = accent
        badge.line.fill.background()
        badge.shadow.inherit = False
        tf = badge.text_frame
        tf.vertical_anchor = MSO_ANCHOR.MIDDLE
        p = tf.paragraphs[0]
        p.alignment = PP_ALIGN.CENTER
        r = p.add_run()
        r.text = num
        r.font.name = FONT_MAIN
        r.font.size = Pt(20)
        r.font.bold = True
        r.font.color.rgb = DARK_TEXT

        # Step Title (2-line safe height above analogy pill)
        add_text(
            slide,
            cx + 0.08,
            card_y + 0.90,
            card_w - 0.16,
            0.64,
            title,
            size_pt=15,
            bold=True,
            color=WHITE,
            align=PP_ALIGN.CENTER,
            valign=MSO_ANCHOR.MIDDLE,
            line_spacing=1.08,
        )

        # Analogy Pill (ample height for 1 or 2 lines)
        add_rect(slide, cx + 0.12, card_y + 1.62, card_w - 0.24, 0.50, CARD_BG_ALT, border_color=accent, border_pt=1.0, radius=0.32)
        add_text(
            slide,
            cx + 0.14,
            card_y + 1.62,
            card_w - 0.28,
            0.50,
            analogy,
            size_pt=11.5,
            bold=True,
            color=accent,
            align=PP_ALIGN.CENTER,
            valign=MSO_ANCHOR.MIDDLE,
            line_spacing=1.08,
        )

        # Plain description
        add_text(
            slide,
            cx + 0.14,
            card_y + 2.24,
            card_w - 0.28,
            2.06,
            desc,
            size_pt=14.5,
            color=SLATE,
            align=PP_ALIGN.LEFT,
            line_spacing=1.20,
        )

        # Tech pill at bottom
        add_rect(slide, cx + 0.12, card_y + 4.42, card_w - 0.24, 0.46, RGBColor(0x0D, 0x15, 0x26), border_color=CARD_BORDER, border_pt=1.0, radius=0.25)
        add_text(
            slide,
            cx + 0.14,
            card_y + 4.42,
            card_w - 0.28,
            0.46,
            tech,
            size_pt=10.5,
            bold=True,
            color=MUTED,
            align=PP_ALIGN.CENTER,
            valign=MSO_ANCHOR.MIDDLE,
        )

        # Crisp Arrow between cards
        if idx < len(steps) - 1:
            ax = cx + card_w + 0.04
            ay = card_y + 2.30
            arr = slide.shapes.add_shape(MSO_SHAPE.RIGHT_ARROW, Inches(ax), Inches(ay), Inches(0.22), Inches(0.32))
            arr.fill.solid()
            arr.fill.fore_color.rgb = CYAN
            arr.line.fill.background()
            arr.shadow.inherit = False

    add_footer(slide, 4)
    set_notes(
        slide,
        "To keep the architecture memorable, remember the formula I-S-T-I-P. First, Collect live data with automatic backup like a dual-SIM phone. "
        "Second, Check & Protect every reading through Kafka and a data guard. Third, Store fast in daily folders. Fourth, Think & Advise using a "
        "48-hour forecaster and an open-book local AI doctor. Fifth, Show everyone through tailored views for analysts, leaders, and citizens.",
    )


def build_slide_5(prs: Presentation) -> None:
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_slide_bg(slide)

    add_text(
        slide,
        0.60,
        0.36,
        12.13,
        0.58,
        "Built for M.Sc. IT (BI & Analytics): 5 Real Industry Roles in One Project",
        size_pt=26,
        bold=True,
        color=WHITE,
    )
    add_text(
        slide,
        0.60,
        0.96,
        12.13,
        0.38,
        "Not a basic CRUD app — AirSense executes the exact work companies hire our degree for.",
        size_pt=16,
        color=SLATE,
    )

    roles = [
        (
            "Data Engineer",
            "Builds live auto-healing data pipelines, stops bad data, and manages fast daily-chunked storage.",
            "Kafka · TimescaleDB · Docker",
            CYAN,
        ),
        (
            "Data Scientist (ML)",
            "Teaches AI to predict city air 48 hours ahead using past patterns and honest safety ranges.",
            "LightGBM · MLflow",
            PURPLE,
        ),
        (
            "GenAI Engineer",
            'Builds a 100% private "open-book" AI doctor that refuses to guess outside WHO & Indian CPCB manuals.',
            "ChromaDB · Ollama",
            EMERALD,
        ),
        (
            "BI Developer",
            "Designs a clean 4-table reporting warehouse and interactive executive dashboards for city leaders.",
            "Power BI · Star Schema",
            AMBER,
        ),
        (
            "Data Analyst & QA",
            'Spots smoke vs. road dust, runs "What-If" traffic cut simulations, and verifies everything with 123 auto-tests.',
            "Streamlit · Pytest",
            CORAL,
        ),
    ]

    card_w = 2.28
    card_h = 5.05
    gap = 0.182
    start_x = 0.60
    card_y = 1.60

    for idx, (role, desc, tech, accent) in enumerate(roles):
        cx = start_x + idx * (card_w + gap)
        add_rect(slide, cx, card_y, card_w, card_h, CARD_BG, border_color=CARD_BORDER, border_pt=1.2, radius=0.06)
        add_rect(slide, cx + 0.02, card_y + 0.02, card_w - 0.04, 0.12, accent, rounded=False)

        # Role number pill
        add_text(
            slide,
            cx + 0.18,
            card_y + 0.28,
            card_w - 0.36,
            0.32,
            f"ROLE 0{idx + 1}",
            size_pt=12,
            bold=True,
            color=accent,
        )

        # Role title
        add_text(
            slide,
            cx + 0.18,
            card_y + 0.62,
            card_w - 0.36,
            0.70,
            role,
            size_pt=19,
            bold=True,
            color=WHITE,
            line_spacing=1.1,
        )

        add_rect(slide, cx + 0.18, card_y + 1.42, card_w - 0.36, 0.02, CARD_BORDER, rounded=False)

        # Plain-English description
        add_text(
            slide,
            cx + 0.18,
            card_y + 1.62,
            card_w - 0.36,
            2.60,
            desc,
            size_pt=15.5,
            color=SLATE,
            line_spacing=1.25,
        )

        # Tech pill
        add_rect(slide, cx + 0.12, card_y + 4.42, card_w - 0.24, 0.48, RGBColor(0x0D, 0x15, 0x26), border_color=accent, border_pt=1.0, radius=0.25)
        add_text(
            slide,
            cx + 0.14,
            card_y + 4.42,
            card_w - 0.28,
            0.48,
            tech,
            size_pt=10.5,
            bold=True,
            color=WHITE,
            align=PP_ALIGN.CENTER,
            valign=MSO_ANCHOR.MIDDLE,
        )

    add_footer(slide, 5)
    set_notes(
        slide,
        "As M.Sc. IT Business Intelligence and Analytics students, we designed AirSense so it reflects five real industry roles in one platform: "
        "Data Engineering with Kafka and TimescaleDB, Machine Learning forecasting with LightGBM, private GenAI with Ollama, "
        "BI warehousing in Power BI, and diagnostic What-If analysis verified by 123 automated tests.",
    )


def build_slide_6(prs: Presentation) -> None:
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_slide_bg(slide)

    add_text(
        slide,
        0.60,
        0.34,
        12.13,
        0.58,
        "From Slides to Reality: What You Are About to Experience Live",
        size_pt=27,
        bold=True,
        color=WHITE,
    )

    shots = [
        (
            FIG_DIR / "fig_6_1_live_telemetry.png",
            "1. Live Control Room, Forecast & AI Doctor",
            CYAN,
        ),
        (
            FIG_DIR / "fig_7_6_powerbi_dashboard.png",
            "2. Executive Power BI & Root-Cause Hub",
            AMBER,
        ),
        (
            FIG_DIR / "fig_7_10_experience_lab_bio.png",
            "3. 100% Offline 3D Lungs, India Map & TV Voice",
            EMERALD,
        ),
    ]

    card_w = 3.88
    card_h = 3.72
    gap = 0.245
    start_x = 0.60
    card_y = 1.10

    for idx, (fig_path, caption, accent) in enumerate(shots):
        cx = start_x + idx * (card_w + gap)
        add_rect(slide, cx, card_y, card_w, card_h, CARD_BG, border_color=accent, border_pt=1.4, radius=0.05)

        # Inner dark frame for image
        add_rect(slide, cx + 0.12, card_y + 0.12, card_w - 0.24, 2.94, RGBColor(0x09, 0x0F, 0x1A), border_color=CARD_BORDER, border_pt=0.8, radius=0.03)
        add_picture_fitted(slide, fig_path, cx + 0.16, card_y + 0.16, card_w - 0.32, 2.86)

        add_text(
            slide,
            cx + 0.14,
            card_y + 3.14,
            card_w - 0.28,
            0.50,
            caption,
            size_pt=14,
            bold=True,
            color=WHITE,
            align=PP_ALIGN.CENTER,
            valign=MSO_ANCHOR.MIDDLE,
        )

    # Middle Proof Strip (3 sleek metric pills)
    proofs = [
        ("✓  123 / 123 Automated Checks Passed", EMERALD),
        ("✓  100% Local Laptop  ·  ₹0 Cloud Cost", CYAN),
        ("✓  Works Offline + One-Click Launch", AMBER),
    ]
    pw = 3.88
    ph = 0.56
    py = 5.02
    for idx, (ptext, accent) in enumerate(proofs):
        px = start_x + idx * (pw + gap)
        add_rect(slide, px, py, pw, ph, CARD_BG_ALT, border_color=accent, border_pt=1.4, radius=0.35)
        add_text(
            slide,
            px + 0.10,
            py,
            pw - 0.20,
            ph,
            ptext,
            size_pt=14,
            bold=True,
            color=WHITE,
            align=PP_ALIGN.CENTER,
            valign=MSO_ANCHOR.MIDDLE,
        )

    # Bottom Cliffhanger Invitation Banner
    add_rect(
        slide,
        0.60,
        5.80,
        12.13,
        0.96,
        RGBColor(0x0D, 0x26, 0x38),
        border_color=EMERALD,
        border_pt=2.0,
        radius=0.14,
    )
    add_rect(slide, 0.62, 5.88, 0.10, 0.80, CYAN, rounded=True, radius=0.5)
    add_text(
        slide,
        0.92,
        5.84,
        11.62,
        0.88,
        "Live Demo Starts Now — Next, we'll run AirSense live, show Power BI & VS Code, and invite you to scan our live Phone QR right from your seat!",
        size_pt=16,
        bold=True,
        color=WHITE,
        valign=MSO_ANCHOR.MIDDLE,
    )

    add_footer(slide, 6)
    set_notes(
        slide,
        "Everything you see here is built, tested with 123 automated checks, and running right now on this laptop. "
        "Instead of talking through more slides, let us switch straight to our live AirSense demo, show you Power BI and our codebase, "
        "and invite you to scan our live QR code on your own phone.",
    )


def verify_no_banned_jargon(prs: Presentation) -> None:
    chunks: list[str] = []
    for s_idx, slide in enumerate(prs.slides, start=1):
        for shp in slide.shapes:
            if shp.has_text_frame:
                chunks.append((s_idx, shp.text_frame.text))
            if shp.has_table:
                for row in shp.table.rows:
                    for cell in row.cells:
                        chunks.append((s_idx, cell.text))
    for s_idx, txt in chunks:
        low = txt.lower()
        for term in BANNED_TERMS:
            if term in low:
                raise ValueError(f"Banned jargon '{term}' found on slide {s_idx}: {txt!r}")


def export_pptx_to_pdf() -> None:
    import win32com.client as win32

    ppt = win32.DispatchEx("PowerPoint.Application")
    pres = None
    try:
        pres = ppt.Presentations.Open(str(OUT_PPTX), ReadOnly=True, Untitled=False, WithWindow=False)
        pres.SaveAs(str(OUT_PDF), 32)  # ppSaveAsPDF = 32
        print(f"EXPORTED_PDF_OK: {OUT_PDF}")
    finally:
        if pres is not None:
            pres.Close()
        ppt.Quit()


def main() -> int:
    prs = Presentation()
    prs.slide_width = SLIDE_W
    prs.slide_height = SLIDE_H

    build_slide_1(prs)
    build_slide_2(prs)
    build_slide_3(prs)
    build_slide_4(prs)
    build_slide_5(prs)
    build_slide_6(prs)

    verify_no_banned_jargon(prs)
    prs.save(str(OUT_PPTX))
    print(f"SAVED_PPTX_OK: {OUT_PPTX}")

    export_pptx_to_pdf()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
