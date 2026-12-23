"""Makes the invented tender PDFs and their answer key.

python -m synth.generate

You only need this after changing synth/tenders.py. The finished PDFs are in eval/documents.
"""

import json
from html import escape
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer
from reportlab.platypus import Table as PdfTable

from tender_agent import documents
from tender_agent.config import DOCUMENTS_EVAL_DIR
from tender_agent.requirements import plain

from .parts import Fact, Heading, Table
from .tenders import TENDERS

BODY = ParagraphStyle("body", fontName="Helvetica", fontSize=11, leading=16, spaceAfter=9)
HEAD = ParagraphStyle("head", parent=BODY, fontName="Helvetica-Bold", fontSize=13, spaceBefore=12, keepWithNext=1)
SMALL = ParagraphStyle("small", parent=BODY, fontSize=9, leading=12, spaceAfter=0)


def words(piece) -> str:
    return piece.text if isinstance(piece, Fact) else piece


def flowable(block):
    if isinstance(block, Heading):
        return Paragraph(escape(block.text), HEAD)
    if isinstance(block, Table):
        width = 16 * cm / len(block.rows[0])
        widths = [1.5 * cm, 10.5 * cm, 4 * cm] if len(block.rows[0]) == 3 and block.rows[0][0] == "Nr." else None
        widths = widths or ([3 * cm, 11 * cm, 2 * cm] if len(block.rows[0]) == 3 else [width] * 2)
        rows = [[Paragraph(escape(words(cell)), SMALL) for cell in row] for row in block.rows]
        table = PdfTable(rows, colWidths=widths)
        table.setStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.grey), ("VALIGN", (0, 0), (-1, -1), "TOP")])
        return KeepTogether([table, Spacer(1, 10)])
    pieces = block if isinstance(block, list) else [block]
    return KeepTogether([Paragraph(escape(" ".join(map(words, pieces))), BODY)])


def write_pdf(path: Path, blocks: list) -> None:
    def footer(canvas, pdf):
        canvas.setFont("Helvetica", 8)
        canvas.drawString(2.5 * cm, 1.2 * cm, "Erfundenes Testdokument")
        canvas.drawRightString(18.5 * cm, 1.2 * cm, f"Seite {pdf.page}")

    # invariant: the same input always gives exactly the same file
    pdf = SimpleDocTemplate(str(path), pagesize=A4, margins=2.5 * cm, title=path.stem, author="synth", invariant=1)
    pdf.build([flowable(b) for b in blocks], onFirstPage=footer, onLaterPages=footer)


def facts(blocks: list):
    for block in blocks:
        cells = [c for row in block.rows for c in row] if isinstance(block, Table) else block if isinstance(block, list) else [block]
        yield from (c for c in cells if isinstance(c, Fact))


def answer_key(folder: Path, files: dict) -> list[dict]:
    pages = documents.read(folder).pages
    key: dict[str, dict] = {}
    for name, blocks in files.items():
        for fact in facts(blocks):
            on = [p.number for p in pages if p.file == name and plain(fact.text) in plain(p.text)]
            if len(on) != 1:
                raise ValueError(f"{name}: '{fact.text}' is on pages {on}, expected exactly one")
            row = key.setdefault(fact.id, {
                "id": fact.id, "kind": fact.kind, "topic": fact.topic, "must": fact.must,
                "date": fact.date, "amount": fact.amount, "places": [],
            })
            row["places"].append({"file": name, "page": on[0], "text": fact.text})
    return list(key.values())


def main(out: Path = DOCUMENTS_EVAL_DIR) -> None:
    for tender, files in TENDERS.items():
        folder = out / tender
        folder.mkdir(parents=True, exist_ok=True)
        for name, blocks in files.items():
            write_pdf(folder / name, blocks)
        key = answer_key(folder, files)
        (out / f"{tender}.json").write_text(json.dumps(key, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"{tender}: {len(files)} PDFs, {len(documents.read(folder).pages)} pages, {len(key)} answers")


if __name__ == "__main__":
    main()
