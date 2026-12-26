"""Read the documents of one tender and list what a bidder must know.

python -m tender_agent.read eval/documents/stadtportal
python -m tender_agent.read data/documents/my-tender
"""

import argparse
import sys
from datetime import datetime
from pathlib import Path

from . import documents, requirements, tracing
from .model import Gemini, ModelError
from .requirements import Finding

TITLES = {"deadline": "DATES", "requirement": "REQUIREMENTS", "document": "PAPERS TO HAND IN"}


def german_date(value: str) -> str:
    return datetime.fromisoformat(value).strftime("%d.%m.%Y %H:%M" if "T" in value else "%d.%m.%Y")


def describe(finding: Finding) -> str:
    extra = [] if finding.must else ["optional"]
    if finding.date:
        extra.append(german_date(finding.date))
    if finding.amount:
        extra.append(f"{finding.amount:,.0f} EUR")
    lines = [
        f"- {finding.summary}" + (f" [{', '.join(extra)}]" if extra else ""),
        f'    "{finding.quote}"',
        f"    {finding.file}, page {finding.page}",
    ]
    if finding.problem:
        lines.append(f"    Problem: {finding.problem}")
    return "\n".join(lines)


def report(findings: list[Finding], not_read: list[str]) -> str:
    blocks = []
    for kind, title in TITLES.items():
        group = [f for f in findings if f.kind == kind and f.proven]
        group.sort(key=lambda f: (f.date or "", not f.must))
        blocks.append("\n".join([f"{title} ({len(group)})", *map(describe, group)]))
    unproven = [f for f in findings if not f.proven]
    if unproven:
        blocks.append("\n".join([f"CHECK BY HAND ({len(unproven)})", *map(describe, unproven)]))
    clashes = requirements.conflicts(findings)
    if clashes:
        blocks.append("\n".join(["WARNING: different dates for the same thing. Ask the buyer.", *(f"- {c}" for c in clashes)]))
    if not_read:
        blocks.append("\n".join(["WARNING: not read, look at these yourself:", *(f"- {n}" for n in not_read)]))
    return "\n\n".join(blocks)


def main(argv: list[str] | None = None, model=None) -> int:
    parser = argparse.ArgumentParser(description="List what a bidder must know, with page and quote.")
    parser.add_argument("path", type=Path, help="a PDF, or a folder with the PDFs of one tender")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")  # PDFs contain signs that some Windows windows can't show

    try:
        found = documents.read(args.path)
    except FileNotFoundError as error:
        print(error, file=sys.stderr)
        return 1
    if not found.pages:
        print("No readable PDF text here.", *found.not_read, sep="\n- ", file=sys.stderr)
        return 1
    print(f"Reading {len(found.pages)} pages ...", file=sys.stderr)
    model = model or Gemini()
    try:
        with tracing.step("read", title=f"Read: {args.path.name}"):
            findings = requirements.find(found.pages, model)
    except ModelError as error:
        print(error, file=sys.stderr)
        return 1
    print(report(findings, found.not_read))
    return 0


if __name__ == "__main__":
    sys.exit(main())
