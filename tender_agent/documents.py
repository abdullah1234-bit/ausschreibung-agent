"""Reads tender documents (PDFs) page by page.

We keep the file name and page number with every text, so each finding can point back to them.
"""

import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

import pymupdf

MIN_CHARS = 25  # a page with less text than this is probably a scan (a photo of a page)

# "Kündi-\ngung" is one broken word. "Miet-\nund Nebenkosten" is not, so skip und/oder.
_BROKEN_WORD = re.compile(r"(?<=[a-zäöüß])-[ \t]*\n[ \t]*(?!(?:und|oder|bzw|sowie)\b)(?=[a-zäöüß])")
_SAME_CHARACTER = str.maketrans({"\u00ad": "", "\u2010": "-", "\u2011": "-", "\ufb01": "fi", "\ufb02": "fl", "\u00a0": " "})


@dataclass(frozen=True)
class Page:
    file: str
    number: int  # starts at 1, as people count
    text: str


@dataclass
class Documents:
    pages: list[Page] = field(default_factory=list)
    not_read: list[str] = field(default_factory=list)  # always shown: a requirement could hide there


def clean(text: str) -> str:
    text = unicodedata.normalize("NFC", text).translate(_SAME_CHARACTER)
    text = _BROKEN_WORD.sub("", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" ?\n ?", "\n", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _read_pdf(path: Path, name: str, into: Documents) -> None:
    try:
        with pymupdf.open(path, filetype="pdf") as pdf:
            if pdf.needs_pass:
                into.not_read.append(f"{name}: has a password")
                return
            for number, page in enumerate(pdf, 1):
                text = clean(page.get_text(sort=True))
                if len(text) >= MIN_CHARS:
                    into.pages.append(Page(name, number, text))
                elif text or page.get_images() or page.get_drawings():
                    into.not_read.append(f"{name}, page {number}: almost no text, maybe a scan")
    except (pymupdf.FileDataError, pymupdf.EmptyFileError):
        into.not_read.append(f"{name}: broken or not a PDF")


def read(path: str | Path) -> Documents:
    """One PDF, or every PDF in a folder and its subfolders."""
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"There is no file or folder named {path}")
    found = Documents()
    root = path if path.is_dir() else path.parent
    files = sorted(p for p in path.rglob("*") if p.is_file()) if path.is_dir() else [path]
    for file in files:
        name = file.relative_to(root).as_posix()
        if file.suffix.lower() == ".pdf":
            _read_pdf(file, name, found)
        else:
            found.not_read.append(f"{name}: not a PDF")
    return found


def split(pages: list[Page], part_chars: int, max_parts: int) -> list[list[Page]]:
    """Cut long documents into parts of whole pages. A part never mixes two files,
    unless there would be too many parts."""
    size = part_chars
    while True:
        parts: list[list[Page]] = []
        for page in pages:
            fits = parts and sum(len(p.text) for p in parts[-1]) + len(page.text) <= size
            same_file = parts and parts[-1][-1].file == page.file
            if fits and (same_file or size > part_chars):
                parts[-1].append(page)
            else:
                parts.append([page])
        if len(parts) <= max_parts:
            return parts
        size = int(size * 1.25)
