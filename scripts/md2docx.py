"""
Minimal Markdown -> DOCX converter for the data preparation notes.
Handles: headings, tables, bullet/numbered lists, fenced code blocks,
         blockquotes, horizontal rules, and inline **bold** *italic* `code`.
Fonts: Calibri (body) + Consolas (code).
"""
import re, io, os, sys
from docx import Document
from docx.shared import Pt, RGBColor, Inches
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

from _paths import DOCS

SRC = os.path.join(DOCS, "data-preparation.md")
OUT = os.path.join(DOCS, "data-preparation.docx")

BODY_FONT = "Calibri"
CODE_FONT = "Consolas"

with io.open(SRC, encoding="utf-8") as f:
    lines = f.read().split("\n")

doc = Document()

# ---------------------------------------------------------------- base styles
st = doc.styles["Normal"]
st.font.name = BODY_FONT
st.font.size = Pt(10.5)
st.element.rPr.rFonts.set(qn("w:eastAsia"), BODY_FONT)
st.paragraph_format.space_after = Pt(6)
st.paragraph_format.space_before = Pt(0)

for name, size, color in [("Heading 1", 20, "1F3864"),
                          ("Heading 2", 15, "1F3864"),
                          ("Heading 3", 12.5, "2E5395")]:
    s = doc.styles[name]
    s.font.name = BODY_FONT
    s.font.size = Pt(size)
    s.font.bold = True
    s.font.color.rgb = RGBColor.from_string(color)
    s.paragraph_format.space_before = Pt(14 if name == "Heading 1" else 11)
    s.paragraph_format.space_after = Pt(5)

def set_cell_bg(cell, hexcolor):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hexcolor)
    tcPr.append(shd)

# ---------------------------------------------------------- inline formatting
def add_runs(par, text, base_bold=False, base_italic=False, mono=False):
    """Parse **bold**, *italic*, `code` into runs."""
    tokens = re.split(r"(\*\*.+?\*\*|`[^`]+?`|\*[^*]+?\*)", text)
    for tok in tokens:
        if not tok:
            continue
        bold, italic, code = base_bold, base_italic, mono
        if tok.startswith("**") and tok.endswith("**") and len(tok) > 4:
            tok, bold = tok[2:-2], True
        elif tok.startswith("`") and tok.endswith("`") and len(tok) > 2:
            tok, code = tok[1:-1], True
        elif tok.startswith("*") and tok.endswith("*") and len(tok) > 2:
            tok, italic = tok[1:-1], True
        r = par.add_run(tok)
        r.font.name = CODE_FONT if code else BODY_FONT
        r._element.rPr.rFonts.set(qn("w:eastAsia"), CODE_FONT if code else BODY_FONT)
        r.bold = bold
        r.italic = italic
        if code:
            r.font.size = Pt(9.5)
            r.font.color.rgb = RGBColor.from_string("9C2A2A")

def is_table_row(s):
    s = s.strip()
    return s.startswith("|") and s.endswith("|") and len(s) > 1

def split_row(s):
    s = s.strip()
    s = s[1:-1] if s.startswith("|") and s.endswith("|") else s
    return [c.strip() for c in s.split("|")]

def is_sep_row(cells):
    return all(re.fullmatch(r":?-{2,}:?", c.replace(" ", "")) for c in cells if c != "")

def add_code_block(text):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(6)
    p.paragraph_format.space_after = Pt(8)
    p.paragraph_format.left_indent = Inches(0.15)
    p.paragraph_format.keep_together = True
    r = p.add_run(text)
    r.font.name = CODE_FONT
    r._element.rPr.rFonts.set(qn("w:eastAsia"), CODE_FONT)
    r.font.size = Pt(8.5)
    r.font.color.rgb = RGBColor.from_string("1F3864")
    # light background
    pPr = p._p.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), "F2F5FA")
    pPr.append(shd)

def add_table(rows):
    hdr = rows[0]
    body = rows[1:]
    t = doc.add_table(rows=1, cols=len(hdr))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = True
    for i, cell_text in enumerate(hdr):
        c = t.rows[0].cells[i]
        c.text = ""
        p = c.paragraphs[0]
        p.paragraph_format.space_after = Pt(2)
        p.paragraph_format.space_before = Pt(2)
        add_runs(p, cell_text, base_bold=True)
        set_cell_bg(c, "DEE6F2")
    for ri, row in enumerate(body):
        cells = t.add_row().cells
        for i, cell_text in enumerate(row):
            if i >= len(hdr):
                continue
            c = cells[i]
            c.text = ""
            p = c.paragraphs[0]
            p.paragraph_format.space_after = Pt(2)
            p.paragraph_format.space_before = Pt(2)
            add_runs(p, cell_text)
            if ri % 2 == 1:
                set_cell_bg(c, "F7F9FC")
    doc.add_paragraph().paragraph_format.space_after = Pt(2)

# ------------------------------------------------------------------- scan loop
i = 0
n = len(lines)
while i < n:
    line = lines[i]

    # fenced code block
    if line.strip().startswith("```"):
        lang = line.strip()[3:].strip()
        i += 1
        buf = []
        while i < n and not lines[i].strip().startswith("```"):
            buf.append(lines[i])
            i += 1
        add_code_block("\n".join(buf))
        i += 1
        continue

    # table
    if is_table_row(line):
        rows = []
        while i < n and is_table_row(lines[i]):
            cells = split_row(lines[i])
            if not is_sep_row(cells):
                rows.append(cells)
            i += 1
        if rows:
            add_table(rows)
        continue

    s = line.strip()

    # horizontal rule
    if s in ("---", "***", "___"):
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(4)
        p.paragraph_format.space_after = Pt(4)
        pPr = p._p.get_or_add_pPr()
        pbdr = OxmlElement("w:pBdr")
        bottom = OxmlElement("w:bottom")
        bottom.set(qn("w:val"), "single")
        bottom.set(qn("w:sz"), "6")
        bottom.set(qn("w:color"), "B8C4DA")
        pbdr.append(bottom)
        pPr.append(pbdr)
        i += 1
        continue

    # headings
    m = re.match(r"^(#{1,4})\s+(.*)$", s)
    if m:
        lvl = len(m.group(1))
        p = doc.add_heading(level=min(lvl, 4))
        add_runs(p, m.group(2))
        i += 1
        continue

    # blockquote
    if s.startswith(">"):
        buf = []
        while i < n and lines[i].strip().startswith(">"):
            buf.append(re.sub(r"^>\s?", "", lines[i].strip()))
            i += 1
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Inches(0.3)
        p.paragraph_format.space_before = Pt(4)
        p.paragraph_format.space_after = Pt(8)
        add_runs(p, " ".join(buf), base_italic=True)
        pPr = p._p.get_or_add_pPr()
        pbdr = OxmlElement("w:pBdr")
        left = OxmlElement("w:left")
        left.set(qn("w:val"), "single")
        left.set(qn("w:sz"), "18")
        left.set(qn("w:space"), "8")
        left.set(qn("w:color"), "8FA8C8")
        pbdr.append(left)
        pPr.append(pbdr)
        continue

    # bullet list
    m = re.match(r"^[-*]\s+(.*)$", s)
    if m:
        p = doc.add_paragraph(style="List Bullet")
        p.paragraph_format.space_after = Pt(3)
        add_runs(p, m.group(1))
        i += 1
        continue

    # numbered list
    m = re.match(r"^(\d+)\.\s+(.*)$", s)
    if m:
        p = doc.add_paragraph(style="List Number")
        p.paragraph_format.space_after = Pt(3)
        add_runs(p, m.group(2))
        i += 1
        continue

    # blank
    if not s:
        i += 1
        continue

    # continuation of previous paragraph
    p = doc.add_paragraph()
    add_runs(p, s)
    i += 1

doc.save(OUT)
print("WROTE", OUT)
print("paragraphs:", len(doc.paragraphs), " tables:", len(doc.tables))
