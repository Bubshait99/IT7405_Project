"""
Build README.docx (Word) from README.md so both always say the same thing.

    python docs/build_readme_docx.py

Supports the small Markdown subset used in README.md: headings (#, ##, ###),
paragraphs, **bold**, `inline code`, bullet lists (- ), numbered lists (1. ),
fenced code blocks (```), and simple pipe tables.
"""

import re
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor, Cm

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / 'README.md'
OUT = ROOT / 'README.docx'

INLINE = re.compile(r'(\*\*[^*]+\*\*|`[^`]+`|\*[^*]+\*|https?://\S+)')


def add_inline(paragraph, text):
    """Add text with **bold**, *italic*, `code` and URLs to a paragraph."""
    for part in INLINE.split(text):
        if not part:
            continue
        if part.startswith('**') and part.endswith('**'):
            paragraph.add_run(part[2:-2]).bold = True
        elif part.startswith('`') and part.endswith('`'):
            run = paragraph.add_run(part[1:-1])
            run.font.name = 'Consolas'
            run.font.size = Pt(9.5)
            run.font.color.rgb = RGBColor(0xC7, 0x25, 0x4E)
        elif part.startswith('*') and part.endswith('*') and len(part) > 2:
            paragraph.add_run(part[1:-1]).italic = True
        elif part.startswith('http'):
            run = paragraph.add_run(part)
            run.font.color.rgb = RGBColor(0x0D, 0x6E, 0xFD)
            run.underline = True
        else:
            paragraph.add_run(part)


def shade(cell, hex_fill):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement('w:shd')
    shd.set(qn('w:val'), 'clear')
    shd.set(qn('w:color'), 'auto')
    shd.set(qn('w:fill'), hex_fill)
    tc_pr.append(shd)


def add_code_block(doc, lines):
    table = doc.add_table(rows=1, cols=1)
    table.style = 'Table Grid'
    cell = table.rows[0].cells[0]
    shade(cell, 'F2F2F2')
    p = cell.paragraphs[0]
    for i, line in enumerate(lines):
        run = p.add_run(line)
        run.font.name = 'Consolas'
        run.font.size = Pt(9.5)
        if i < len(lines) - 1:
            run.add_break()
    doc.add_paragraph()


def add_table(doc, rows):
    header = [c.strip() for c in rows[0].strip('|').split('|')]
    body = [[c.strip() for c in r.strip('|').split('|')] for r in rows[2:]]
    table = doc.add_table(rows=1, cols=len(header))
    table.style = 'Table Grid'
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, h in enumerate(header):
        cell = table.rows[0].cells[i]
        shade(cell, 'D9E2F3')
        p = cell.paragraphs[0]
        p.add_run(h.replace('`', '')).bold = True
    for row in body:
        cells = table.add_row().cells
        for i, value in enumerate(row[:len(header)]):
            add_inline(cells[i].paragraphs[0], value)
    doc.add_paragraph()


def build():
    doc = Document()
    for section in doc.sections:
        section.left_margin = section.right_margin = Cm(2.2)
    normal = doc.styles['Normal']
    normal.font.name = 'Calibri'
    normal.font.size = Pt(11)

    lines = SRC.read_text(encoding='utf-8').splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        if stripped.startswith('```'):
            block = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith('```'):
                block.append(lines[i])
                i += 1
            add_code_block(doc, block)
        elif stripped.startswith('|'):
            rows = []
            while i < len(lines) and lines[i].strip().startswith('|'):
                rows.append(lines[i].strip())
                i += 1
            add_table(doc, rows)
            continue
        elif stripped.startswith('#') and '`' in stripped:
            lines[i] = stripped.replace('`', '')
            continue
        elif stripped.startswith('# '):
            doc.add_heading(stripped[2:], level=0)
        elif stripped.startswith('## '):
            doc.add_heading(stripped[3:], level=1)
        elif stripped.startswith('### '):
            doc.add_heading(stripped[4:], level=2)
        elif re.match(r'^- ', stripped):
            add_inline(doc.add_paragraph(style='List Bullet'), stripped[2:])
        elif re.match(r'^\d+\. ', stripped):
            add_inline(doc.add_paragraph(style='List Number'), re.sub(r'^\d+\. ', '', stripped))
        elif stripped:
            p = doc.add_paragraph()
            add_inline(p, stripped)
            # A paragraph that is only bold text acts as a small sub-heading.
            if stripped.startswith('**') and stripped.endswith('**'):
                p.paragraph_format.space_before = Pt(8)
                p.paragraph_format.keep_with_next = True
        i += 1

    doc.save(OUT)
    print(f'Wrote {OUT.relative_to(ROOT)}')


if __name__ == '__main__':
    build()
