"""Render the accompanying technical report; optional dependency: reportlab==4.4.10."""
from pathlib import Path
from html import escape
import re
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, KeepTogether

ROOT = Path(__file__).resolve().parents[1]


def inline(text):
    text = escape(text)
    text = text.replace("@@LINEBREAK@@", "<br/>")
    text = re.sub(r"`([^`]+)`", r'<font name="Courier" size="8.2">\1</font>', text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", text)
    return text


def main():
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="ReportTitle", fontName="Helvetica-Bold", fontSize=20, leading=25,
                              textColor=colors.HexColor("#18302c"), spaceAfter=16))
    styles.add(ParagraphStyle(name="ReportBody", fontName="Helvetica", fontSize=9.6, leading=13,
                              spaceAfter=7, alignment=TA_LEFT, splitLongWords=True))
    styles.add(ParagraphStyle(name="ReportSection", fontName="Helvetica-Bold", fontSize=12, leading=16,
                              spaceBefore=10, spaceAfter=6, textColor=colors.HexColor("#244b43"), keepWithNext=True))
    styles.add(ParagraphStyle(name="ReportCell", fontName="Helvetica", fontSize=8.5, leading=12))
    story = []
    lines = (ROOT / "docs/technical-report.md").read_text().splitlines()
    block = []

    def flush():
        if block:
            story.append(Paragraph(inline(" ".join(block)), styles["ReportBody"]))
            block.clear()

    i = 0
    while i < len(lines):
        line = lines[i].strip()
        if line.startswith("# "):
            flush()
            story.append(Paragraph(inline(line[2:]), styles["ReportTitle"]))
        elif line.startswith("## "):
            flush()
            story.append(Paragraph(inline(line[3:]), styles["ReportSection"]))
        elif line.startswith("|"):
            flush()
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                parts = [p.strip() for p in lines[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-+:?", p) for p in parts):
                    rows.append([Paragraph(inline(p), styles["ReportCell"]) for p in parts])
                i += 1
            table = Table(rows, colWidths=[88, 105, 108, 170], repeatRows=1, hAlign="LEFT")
            table.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e5eeea")),
                                       ("LINEBELOW", (0, 0), (-1, 0), .6, colors.HexColor("#56766c")),
                                       ("VALIGN", (0, 0), (-1, -1), "TOP"),
                                       ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
                                       ("TOPPADDING", (0, 0), (-1, -1), 7),
                                       ("LINEBELOW", (0, 1), (-1, -1), .25, colors.HexColor("#d5ded9"))]))
            story.extend([table, Spacer(1, 10)])
            continue
        elif not line:
            flush()
        elif re.match(r"^\d+\. ", line):
            flush()
            story.append(Paragraph(inline(line), styles["ReportBody"]))
        else:
            block.append(line + ("@@LINEBREAK@@" if lines[i].endswith("  ") else ""))
        i += 1
    flush()

    def footer(canvas, doc):
        canvas.saveState()
        width, height = A4
        canvas.setStrokeColor(colors.HexColor("#d5ded9"))
        canvas.line(22 * mm, 18 * mm, width - 22 * mm, 18 * mm)
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.HexColor("#52625a"))
        canvas.drawString(22 * mm, 13 * mm, "Founding Lines | December 2026")
        canvas.drawRightString(width - 22 * mm, 13 * mm, str(doc.page))
        canvas.restoreState()

    out = ROOT / "docs/Founding-Lines-Technical-Report.pdf"
    doc = SimpleDocTemplate(str(out), pagesize=A4, rightMargin=22 * mm, leftMargin=22 * mm,
                            topMargin=21 * mm, bottomMargin=25 * mm,
                            title="Founding Lines: A Replayable Environment for Inspecting Language-Model Decisions",
                            author="Vansh Verma", subject="Working paper, December 2026. Not yet peer reviewed.")
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    print(out.name)


if __name__ == "__main__":
    main()
