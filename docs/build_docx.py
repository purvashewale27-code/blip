"""Turn the Markdown documents into Word files:  .venv\\Scripts\\python docs\\build_docx.py

Understands only what our documents use: headings, paragraphs, lists, tables, images, **bold**, `code`, links.
"""
import re
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

DOCS = Path(__file__).parent


def add_text(paragraph, text):
    text = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", r"\1 (\2)", text)
    for piece in re.split(r"(\*\*.+?\*\*|`.+?`)", text):
        if piece.startswith("**"):
            paragraph.add_run(piece[2:-2]).bold = True
        elif piece.startswith("`"):
            paragraph.add_run(piece[1:-1]).font.name = "Consolas"
        elif piece:
            paragraph.add_run(piece)


def shade(cell, colour):
    fill = OxmlElement("w:shd")
    fill.set(qn("w:val"), "clear")
    fill.set(qn("w:fill"), colour)
    cell._tc.get_or_add_tcPr().append(fill)


def add_table(doc, lines):
    rows = [[c.strip() for c in line.strip().strip("|").split("|")] for line in lines if not re.match(r"^\|[\s|:-]+\|$", line)]
    table = doc.add_table(len(rows), len(rows[0]), style="Table Grid")
    for r, row in enumerate(rows):
        properties = table.rows[r]._tr.get_or_add_trPr()
        properties.append(OxmlElement("w:cantSplit"))
        if r == 0:
            properties.append(OxmlElement("w:tblHeader"))
        for c, text in enumerate(row):
            cell = table.cell(r, c)
            paragraph = cell.paragraphs[0]
            paragraph.paragraph_format.space_after = Pt(2)
            add_text(paragraph, text)
            for run in paragraph.runs:
                run.font.size = Pt(9)
                run.bold = run.bold or r == 0
            if r == 0:
                shade(cell, "E8E8E8")
    doc.add_paragraph().paragraph_format.space_after = Pt(4)


def convert(name):
    doc = Document()
    section = doc.sections[0]
    section.page_width, section.page_height = Cm(21), Cm(29.7)
    section.left_margin = section.right_margin = Cm(2.2)
    section.top_margin = section.bottom_margin = Cm(2)
    doc.styles["Normal"].font.name, doc.styles["Normal"].font.size = "Calibri", Pt(11)
    for style in ("Title", "Heading 1", "Heading 2"):
        doc.styles[style].font.color.rgb = RGBColor(0x11, 0x11, 0x11)

    lines = (DOCS / f"{name}.md").read_text(encoding="utf-8").split("\n")
    doc.core_properties.title = lines[0].lstrip("# ")
    doc.core_properties.author = ""
    i = 0
    while i < len(lines):
        line = lines[i]
        if line.startswith("|"):
            start = i
            while i < len(lines) and lines[i].startswith("|"):
                i += 1
            add_table(doc, lines[start:i])
            continue
        if image := re.match(r"!\[(.*)\]\((.*)\)", line):
            picture = doc.add_paragraph()
            picture.alignment = WD_ALIGN_PARAGRAPH.CENTER
            picture.paragraph_format.keep_with_next = True
            picture.add_run().add_picture(str(DOCS / image[2]), width=Cm(16))
            doc.add_paragraph(image[1], style="Caption").alignment = WD_ALIGN_PARAGRAPH.CENTER
        elif line.startswith("# "):
            doc.add_heading(line[2:], 0)
        elif line.startswith("## "):
            doc.add_heading(line[3:], 1)
        elif line.startswith("- "):
            add_text(doc.add_paragraph(style="List Bullet"), line[2:])
        elif re.match(r"\d+\. ", line):
            # Keep the written number, so each list starts again at 1
            paragraph = doc.add_paragraph()
            paragraph.paragraph_format.left_indent, paragraph.paragraph_format.first_line_indent = Cm(1), Cm(-0.6)
            add_text(paragraph, line)
        elif line.strip():
            paragraph = doc.add_paragraph()
            add_text(paragraph, line)
            if re.match(r"^\*\*[^*]+\*\*$", line.strip()):
                paragraph.paragraph_format.keep_with_next = True
                paragraph.paragraph_format.space_after = Pt(2)
        i += 1
    doc.save(DOCS / f"{name}.docx")
    print("Wrote", DOCS / f"{name}.docx")


if __name__ == "__main__":
    for document in ("REPORT", "ISM_POLICY", "VIVA"):
        convert(document)
