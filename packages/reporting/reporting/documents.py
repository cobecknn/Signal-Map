"""Export an outlook report as a structured PDF or Word (.docx) document.

Both formats are built from the same list of blocks (headings, paragraphs,
lists and tables), so the PDF and the Word file always carry the same
sections as the web page: outlook, analysis, scoring, activity over time,
every piece of evidence with its link, and the disclaimer.
"""

from __future__ import annotations

import io
import os
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .export import _description, _published, _score, score_band


@dataclass
class Block:
    kind: str  # title, meta, forecast, quote, heading, paragraph, bullets, table, links, note
    text: str = ""
    items: Sequence[str] = ()
    headers: Sequence[str] = ()
    rows: Sequence[Sequence[str]] = ()
    widths: Sequence[int] = ()
    links: Sequence[tuple[str, str]] = field(default_factory=tuple)


def report_blocks(report: Mapping[str, Any]) -> list[Block]:
    outlook, scoring = report["outlook"], report["scoring"]
    trend, text = outlook["trend"], outlook["text"]
    forecast = report["forecast"]
    blocks = [
        Block("title", f"SignalMap outlook: {report['companyName']}"),
        Block("meta", f"Generated {report['generatedAt'][:16].replace('T', ' ')} UTC · records from {report['windowStart'][:10]} to {report['windowEnd'][:10]} · {report.get('datasetLabel') or 'public records'}"),
        *([Block("note", report["provisional"])] if report.get("provisional") else []),
        Block("forecast", forecast["paragraph"], items=(forecast["title"], forecast["headline"], forecast.get("note", ""))),
        Block("quote", report["disclaimer"]),
        Block("heading", "Outlook"),
        Block("table", headers=("", ""), widths=(28, 72), rows=(
            ("Possible upcoming project", text["headline"]),
            ("Estimated likelihood", f"{score_band(outlook)}. {text['likelihood']}"),
            ("Activity trend", text["trend"]),
            ("Stage", text["stage"]),
        )),
        Block("note", text["caveat"] + (f" {text['note']}" if text.get("note") else "")),
    ]
    if text["watchFor"]:
        blocks += [Block("subheading", "What to watch for next"), Block("bullets", items=list(text["watchFor"]))]

    written_by = "Written by a local language model from the cited records." if report.get("narrativeMode") == "llm" else "Written from fixed rules and the cited records."
    blocks += [Block("heading", "Analysis"), Block("note", written_by)]
    blocks += [Block("paragraph", paragraph) for paragraph in report["narrativeParagraphs"]]

    blocks += [Block("heading", "Scoring"), Block("paragraph", f"Overall {scoring['name'].lower()}: {_score(scoring['overall'])} ({scoring['label']})")]
    if scoring["dimensions"]:
        blocks.append(Block("table", headers=("What is scored", "Score", "Why"), widths=(30, 12, 58), rows=[
            (str(d["label"]), _score(d["score"]), str(d["detail"])) for d in scoring["dimensions"]
        ]))
    blocks.append(Block("bullets", items=[
        f"Usual activity: {scoring['usualActivity'] or '-'}; now: {scoring['currentActivity'] or '-'}",
        f"Records checked: {_count(scoring['recordsChecked'])}, set aside: {_count(scoring['recordsSetAside'])}, key records: {_count(scoring['keyRecords'])}",
        *[f"Set aside - {bucket['reason']}: {bucket['count']}" for bucket in scoring["setAsideReasons"]],
    ]))

    if trend.get("history"):
        blocks += [
            Block("heading", "Activity over time"),
            Block("table", headers=("Period", "Public changes"), widths=(50, 50), rows=[(str(p["period"]), str(p["count"])) for p in trend["history"]]),
        ]
    if trend.get("bySource"):
        blocks += [
            Block("subheading", "Trends by source"),
            Block("table", headers=("Source", "Last 6 months", "6 months before", "Trend", "Latest"), widths=(36, 16, 18, 12, 18), rows=[
                (row["source"], str(row["recent"]), str(row["earlier"]), {"up": "Rising", "down": "Falling"}.get(row["change"], "Steady"), row["latest"])
                for row in trend["bySource"]
            ]),
        ]
    if trend.get("byYear"):
        blocks += [
            Block("subheading", "Public changes by year"),
            Block("table", headers=tuple(str(row["year"]) for row in trend["byYear"]), widths=tuple([100 // len(trend["byYear"])] * len(trend["byYear"])), rows=[
                tuple(str(row["count"]) for row in trend["byYear"]),
            ]),
        ]
    if outlook.get("coverage"):
        blocks += [
            Block("subheading", "Sources checked"),
            Block("table", headers=("Source", "Result of the latest collection"), widths=(40, 60), rows=[
                (row["source"], row["status"]) for row in outlook["coverage"]
            ]),
        ]

    blocks.append(Block("heading", f"All evidence ({len(report['evidence'])})"))
    if report.get("recordCount", 0) > len(report["evidence"]):
        blocks.append(Block("note", f"{report['recordCount']} collected records. Rows that came from one listing or one source response are listed as one item."))
    rows = []
    for item in report["evidence"]:
        text = _description(item)
        if item.get("descriptionSource") == "language model":
            text += f"\nRecord text: {item['about']}"
        rows.append((str(item["number"]), _published(item), str(item["sourceLabel"]), text, str(item["status"])))
    if rows:
        blocks.append(Block("table", headers=("#", "Published", "Source", "Description", "Status"), widths=(7, 16, 19, 44, 14), rows=rows))
        blocks += [
            Block("subheading", "Links to the original records"),
            Block("links", links=[(f"[{item['number']}]", url) for item in report["evidence"] for url in _urls(item)]),
        ]
    else:
        blocks.append(Block("paragraph", "No public records have been collected for this company yet."))

    for cluster in report["clusters"]:
        blocks += [
            Block("heading", "Why the key records were grouped"),
            Block("paragraph", f"Records {', '.join(str(n) for n in cluster['citationNumbers'])}, {cluster['dateRange']}."),
            Block("bullets", items=[str(reason) for reason in cluster["reasons"]]),
        ]
    if outlook["notClaimed"]:
        blocks += [Block("heading", "What the evidence does not establish"), Block("bullets", items=[str(item) for item in outlook["notClaimed"]])]
    blocks += [Block("heading", "Disclaimer"), Block("paragraph", report["disclaimer"])]
    return blocks


def _urls(item: Mapping[str, Any]) -> list[str]:
    """Every distinct original-record link behind an item (a listing can span several lookups)."""
    members = item.get("records") or [item]
    return list(dict.fromkeys(str(member["sourceUrl"]) for member in members))


def _count(value: Any) -> str:
    return "-" if value is None else str(value)


# ---------------------------------------------------------------- PDF

# Fonts tried in order for full Unicode text; without one, the PDF uses the
# built-in Helvetica and characters outside Latin-1 are replaced.
FONT_CANDIDATES = (
    ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"),
    ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    ("/Library/Fonts/Arial.ttf", "/Library/Fonts/Arial Bold.ttf"),
    ("/System/Library/Fonts/Supplemental/Arial.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf"),
)
# Colours of the Word template's built-in styles (Title, Heading 1/2, Intense Quote,
# Light Grid Accent 1), so the PDF looks like the Word file.
INK, MUTED = (24, 24, 27), (100, 100, 110)
TITLE_INK, HEADING_INK, ACCENT = (0x17, 0x36, 0x5D), (0x36, 0x5F, 0x91), (0x4F, 0x81, 0xBD)
BAND, BOX = (0xD3, 0xDF, 0xEE), (0xDC, 0xE6, 0xF2)


def to_pdf(report: Mapping[str, Any]) -> bytes:
    from fpdf import FPDF
    from fpdf.fonts import FontFace

    pdf = FPDF(format="A4")
    pdf.set_margins(18, 18, 18)
    pdf.set_auto_page_break(auto=True, margin=18)
    pdf.set_title(f"SignalMap outlook: {report['companyName']}")
    pdf.set_creator("SignalMap")
    family, unicode_ok = _pdf_font(pdf)

    def clean(text: str) -> str:
        return text if unicode_ok else text.encode("latin-1", "replace").decode("latin-1")

    def footer() -> None:
        pdf.set_y(-12)
        pdf.set_font(family, size=7.5)
        pdf.set_text_color(*MUTED)
        pdf.cell(0, 5, clean(f"SignalMap outlook: {report['companyName']} · not financial, legal or investment advice · page {pdf.page_no()}"), align="C")

    pdf.footer = footer  # type: ignore[method-assign]
    pdf.add_page()
    width = pdf.epw

    for block in report_blocks(report):
        pdf.set_text_color(*INK)
        if block.kind == "title":
            pdf.set_font(family, size=24)
            pdf.set_text_color(*TITLE_INK)
            pdf.multi_cell(width, 11, clean(block.text), align="L", new_x="LMARGIN", new_y="NEXT")
            pdf.set_draw_color(*ACCENT)
            pdf.set_line_width(0.6)
            pdf.line(pdf.l_margin, pdf.get_y() + 1, pdf.l_margin + width, pdf.get_y() + 1)
            pdf.set_line_width(0.2)
            pdf.ln(4)
        elif block.kind == "forecast":
            _pdf_forecast(pdf, family, clean, block)
        elif block.kind == "meta":
            pdf.set_font(family, size=8.5)
            pdf.set_text_color(*MUTED)
            pdf.multi_cell(width, 4.5, clean(block.text), align="L", new_x="LMARGIN", new_y="NEXT")
            pdf.ln(3)
        elif block.kind == "quote":
            # Word's Intense Quote: bold accent text, indented, with a rule underneath.
            pdf.set_font(family, "B", 9)
            pdf.set_text_color(*ACCENT)
            pdf.set_x(pdf.l_margin + 8)
            pdf.multi_cell(width - 16, 4.8, clean(block.text), align="L", new_x="LMARGIN", new_y="NEXT")
            pdf.set_draw_color(*ACCENT)
            pdf.line(pdf.l_margin + 8, pdf.get_y() + 1.5, pdf.l_margin + width - 8, pdf.get_y() + 1.5)
            pdf.ln(5)
        elif block.kind == "heading":
            if pdf.get_y() > pdf.h - 70:
                pdf.add_page()
            pdf.ln(4)
            pdf.set_font(family, "B", 14)
            pdf.set_text_color(*HEADING_INK)
            pdf.multi_cell(width, 7, clean(block.text), align="L", new_x="LMARGIN", new_y="NEXT")
            pdf.ln(1.5)
        elif block.kind == "subheading":
            pdf.ln(2)
            pdf.set_font(family, "B", 12)
            pdf.set_text_color(*ACCENT)
            pdf.multi_cell(width, 6, clean(block.text), align="L", new_x="LMARGIN", new_y="NEXT")
            pdf.ln(0.5)
        elif block.kind in {"paragraph", "note"}:
            pdf.set_font(family, size=8.5 if block.kind == "note" else 10)
            if block.kind == "note":
                pdf.set_text_color(*MUTED)
            pdf.multi_cell(width, 5 if block.kind == "paragraph" else 4.5, clean(block.text), align="L", new_x="LMARGIN", new_y="NEXT")
            pdf.ln(2)
        elif block.kind == "bullets":
            pdf.set_font(family, size=10)
            for item in block.items:
                pdf.set_x(pdf.l_margin + 3)
                pdf.multi_cell(width - 3, 5, clean(f"- {item}" if not unicode_ok else f"• {item}"), align="L", new_x="LMARGIN", new_y="NEXT")
            pdf.ln(2)
        elif block.kind == "table":
            header = any(block.headers)
            pdf.set_font(family, size=8.5)
            pdf.set_draw_color(*ACCENT)
            pdf.set_fill_color(255, 255, 255)  # rows between the shaded bands stay white
            rows, overflow = _fit_rows(pdf, block, [clean(value) for value in block.headers], [[clean(value) for value in values] for values in block.rows])
            with pdf.table(
                col_widths=tuple(block.widths),
                width=width,
                first_row_as_headings=header,
                headings_style=FontFace(emphasis="BOLD", color=INK),
                cell_fill_color=BAND,
                cell_fill_mode="ROWS",
                line_height=LINE_HEIGHT,
                padding=CELL_PADDING,
                text_align="LEFT",
            ) as table:
                if header:
                    table.row([clean(h) for h in block.headers])
                for values in rows:
                    row = table.row()
                    for index, value in enumerate(values):
                        # Like Word, a table without a header row has its labels in bold.
                        row.cell(value, style=FontFace(emphasis="BOLD") if not header and index == 0 else None)
            pdf.ln(3)
            if overflow:
                # Text too long for one table row continues here, where it can flow across pages.
                if pdf.get_y() > pdf.h - 50:
                    pdf.add_page()
                pdf.set_font(family, "B", 10)
                pdf.multi_cell(width, 5.5, clean("Full text of long entries"), align="L", new_x="LMARGIN", new_y="NEXT")
                for label, text in overflow:
                    pdf.set_font(family, "B", 8.5)
                    pdf.multi_cell(width, 4.5, label, align="L", new_x="LMARGIN", new_y="NEXT")
                    pdf.set_font(family, size=8.5)
                    pdf.multi_cell(width, 4.4, text, align="L", new_x="LMARGIN", new_y="NEXT")
                    pdf.ln(1.5)
                pdf.ln(2)
        elif block.kind == "links":
            pdf.set_font(family, size=8)
            for label, url in block.links:
                pdf.set_text_color(*INK)
                pdf.cell(10, 4.4, clean(label))
                pdf.set_text_color(*ACCENT)
                pdf.multi_cell(width - 10, 4.4, clean(url), link=url, align="L", new_x="LMARGIN", new_y="NEXT")
            pdf.ln(2)
    return bytes(pdf.output())


# A table row may not be taller than one page in fpdf2, so each cell is cut
# at this many lines and the rest is printed in full after the table.
MAX_CELL_LINES = 24
LINE_HEIGHT, CELL_PADDING = 4.4, 1.6


def _fit_rows(pdf: Any, block: Block, headers: Sequence[str], rows: Sequence[Sequence[str]]) -> tuple[list[list[str]], list[tuple[str, str]]]:
    fitted: list[list[str]] = []
    overflow: list[tuple[str, str]] = []
    for values in rows:
        row = []
        for index, (value, share) in enumerate(zip(values, block.widths, strict=True)):
            cell_width = pdf.epw * share / 100 - 2 * CELL_PADDING - 1
            lines = pdf.multi_cell(cell_width, LINE_HEIGHT, value, dry_run=True, output="LINES")
            if len(lines) <= MAX_CELL_LINES:
                row.append(value)
                continue
            column = headers[index] if index < len(headers) and headers[index] else "Text"
            label = f"{column} of row {values[0]}" if headers and any(headers) else str(values[0])
            row.append("\n".join(lines[: MAX_CELL_LINES - 1]).rstrip() + " ... (continued below the table)")
            overflow.append((label, value))
        fitted.append(row)
    return fitted, overflow


def _pdf_forecast(pdf: Any, family: str, clean: Any, block: Block) -> None:
    """The highlighted first-page box: shaded, with an accent bar, as in the Word file."""
    title, headline, note = block.items
    x, width, inner = pdf.l_margin, pdf.epw, pdf.epw - 14
    top = pdf.get_y()
    pdf.set_font(family, "B", 15)
    headline_lines = len(pdf.multi_cell(inner, 7, clean(headline), dry_run=True, output="LINES"))
    pdf.set_font(family, size=10.5)
    body_lines = len(pdf.multi_cell(inner, 5.4, clean(block.text), dry_run=True, output="LINES"))
    pdf.set_font(family, size=8)
    note_lines = len(pdf.multi_cell(inner, 4.2, clean(note), dry_run=True, output="LINES")) if note else 0
    height = 6 + 6 + headline_lines * 7 + 2 + body_lines * 5.4 + (note_lines * 4.2 + 2 if note else 0) + 6
    pdf.set_fill_color(*BOX)
    pdf.rect(x, top, width, height, style="F")
    pdf.set_fill_color(*ACCENT)
    pdf.rect(x, top, 2.2, height, style="F")
    pdf.set_xy(x + 8, top + 5)
    pdf.set_font(family, "B", 9)
    pdf.set_text_color(*ACCENT)
    pdf.cell(inner, 5, clean(title.upper()), new_x="LMARGIN", new_y="NEXT")
    pdf.set_x(x + 8)
    pdf.set_font(family, "B", 15)
    pdf.set_text_color(*TITLE_INK)
    pdf.multi_cell(inner, 7, clean(headline), align="L", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(2)
    pdf.set_x(x + 8)
    pdf.set_font(family, size=10.5)
    pdf.set_text_color(*INK)
    pdf.multi_cell(inner, 5.4, clean(block.text), align="L", new_x="LMARGIN", new_y="NEXT")
    if note:
        pdf.ln(2)
        pdf.set_x(x + 8)
        pdf.set_font(family, size=8)
        pdf.set_text_color(*MUTED)
        pdf.multi_cell(inner, 4.2, clean(note), align="L", new_x="LMARGIN", new_y="NEXT")
    pdf.set_y(top + height + 5)


def _pdf_font(pdf: Any) -> tuple[str, bool]:
    configured = os.environ.get("SIGNALMAP_PDF_FONT")
    candidates = ((configured, os.environ.get("SIGNALMAP_PDF_FONT_BOLD") or configured),) if configured else FONT_CANDIDATES
    for regular, bold in candidates:
        if regular and Path(regular).is_file() and bold and Path(bold).is_file():
            pdf.add_font("Report", "", regular)
            pdf.add_font("Report", "B", bold)
            return "Report", True
    return "Helvetica", False


# ---------------------------------------------------------------- Word


def to_docx(report: Mapping[str, Any]) -> bytes:
    from docx import Document
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.shared import Cm, Pt, RGBColor

    document = Document()
    for section in document.sections:
        section.left_margin = section.right_margin = Cm(1.8)
        section.top_margin = section.bottom_margin = Cm(1.8)
    styles = document.styles
    styles["Normal"].font.name = "Calibri"
    styles["Normal"].font.size = Pt(10)
    document.core_properties.title = f"SignalMap outlook: {report['companyName']}"
    document.core_properties.author = "SignalMap"
    muted = RGBColor(0x64, 0x64, 0x6E)
    usable = section.page_width - section.left_margin - section.right_margin

    for block in report_blocks(report):
        if block.kind == "title":
            document.add_heading(block.text, level=0)
        elif block.kind == "meta":
            run = document.add_paragraph().add_run(block.text)
            run.font.size, run.font.color.rgb = Pt(8.5), muted
        elif block.kind == "forecast":
            _docx_forecast(document, block)
        elif block.kind == "quote":
            paragraph = document.add_paragraph(block.text, style="Intense Quote")
            for run in paragraph.runs:
                run.font.size = Pt(9)
        elif block.kind == "heading":
            document.add_heading(block.text, level=1)
        elif block.kind == "subheading":
            document.add_heading(block.text, level=2)
        elif block.kind == "paragraph":
            document.add_paragraph(block.text)
        elif block.kind == "note":
            run = document.add_paragraph().add_run(block.text)
            run.italic, run.font.size, run.font.color.rgb = True, Pt(9), muted
        elif block.kind == "bullets":
            for item in block.items:
                document.add_paragraph(item, style="List Bullet")
        elif block.kind == "table":
            header = any(block.headers)
            table = document.add_table(rows=0, cols=len(block.widths))
            table.style = "Light Grid Accent 1" if header else "Light List Accent 1"
            table.alignment = WD_TABLE_ALIGNMENT.CENTER
            table.autofit = False
            if header:
                cells = table.add_row().cells
                for cell, text in zip(cells, block.headers, strict=True):
                    cell.text = text
            for values in block.rows:
                cells = table.add_row().cells
                for index, (cell, text) in enumerate(zip(cells, values, strict=True)):
                    cell.text = text
                    if not header and index == 0:
                        for run in cell.paragraphs[0].runs:
                            run.bold = True
            for row in table.rows:
                for cell, share in zip(row.cells, block.widths, strict=True):
                    cell.width = int(usable * share / 100)
                    for paragraph in cell.paragraphs:
                        for run in paragraph.runs:
                            run.font.size = Pt(8.5)
            document.add_paragraph()
        elif block.kind == "links":
            for label, url in block.links:
                paragraph = document.add_paragraph()
                paragraph.add_run(f"{label} ").font.size = Pt(8.5)
                _hyperlink(paragraph, url)
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def _docx_forecast(document: Any, block: Block) -> None:
    """The highlighted first-page box: a shaded one-cell table with an accent bar."""
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Pt, RGBColor

    title, headline, note = block.items
    cell = document.add_table(rows=1, cols=1).cell(0, 0)
    properties = cell._tc.get_or_add_tcPr()
    shading = OxmlElement("w:shd")
    for key, value in (("w:val", "clear"), ("w:color", "auto"), ("w:fill", "DCE6F2")):
        shading.set(qn(key), value)
    properties.append(shading)
    borders = OxmlElement("w:tcBorders")
    for edge in ("top", "left", "bottom", "right"):
        border = OxmlElement(f"w:{edge}")
        border.set(qn("w:val"), "single" if edge == "left" else "nil")
        if edge == "left":
            border.set(qn("w:sz"), "48")
            border.set(qn("w:color"), "4F81BD")
        borders.append(border)
    properties.append(borders)
    margins = OxmlElement("w:tcMar")
    for edge, size in (("top", "160"), ("left", "260"), ("bottom", "160"), ("right", "200")):
        margin = OxmlElement(f"w:{edge}")
        margin.set(qn("w:w"), size)
        margin.set(qn("w:type"), "dxa")
        margins.append(margin)
    properties.append(margins)
    for index, (text, size, bold, colour) in enumerate((
        (title.upper(), 9, True, "4F81BD"), (headline, 15, True, "17365D"), (block.text, 10.5, False, "18181B"),
        *([(note, 8, False, "64646E")] if note else []),
    )):
        paragraph = cell.paragraphs[0] if index == 0 else cell.add_paragraph()
        paragraph.paragraph_format.space_after = Pt(4)
        run = paragraph.add_run(text)
        run.bold, run.font.size, run.font.color.rgb = bold, Pt(size), RGBColor.from_string(colour)
    document.add_paragraph()


def _hyperlink(paragraph: Any, url: str) -> None:
    from docx.opc.constants import RELATIONSHIP_TYPE
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    relationship = paragraph.part.relate_to(url, RELATIONSHIP_TYPE.HYPERLINK, is_external=True)
    link = OxmlElement("w:hyperlink")
    link.set(qn("r:id"), relationship)
    run = OxmlElement("w:r")
    properties = OxmlElement("w:rPr")
    for tag, value in (("w:color", "1D4ED8"), ("w:u", "single"), ("w:sz", "17")):
        element = OxmlElement(tag)
        element.set(qn("w:val"), value)
        properties.append(element)
    run.append(properties)
    text = OxmlElement("w:t")
    text.text = url
    run.append(text)
    link.append(run)
    paragraph._p.append(link)
