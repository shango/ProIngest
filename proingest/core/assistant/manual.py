"""The DaVinci Resolve manual, searchable by page (ASSISTANT_PLAN 6.6, task 2.13, Q9).

Blackmagic's PDF is not shipped inside the app: its text carries no redistribution notice,
so it travels as Blackmagic publishes it, in the install folder beside the model file, and
the first launch indexes it. The index is every page's text under its printed page label
(the Reference Manual's labels are its page numbers, which `RESOLVE_FIXES.md` cites), kept
as JSON beside the installed model, so the install folder may be thrown away afterwards.
A search ranks the pages with the docs' BM25 (`knowledge.Index`), one passage per page.

pypdf is imported only when a PDF is indexed: it is in the `ask` extra, which installs
nothing off a Mac.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Callable, Iterable
from functools import cache
from pathlib import Path
from typing import Any

from proingest.core.assistant import knowledge
from proingest.core.assistant.knowledge import Passage

INDEX_NAME = "resolve-manual.json"
FORMAT_VERSION = 1

NAME_MARK = "resolve"
"""A PDF in the install folder is a manual when its name says Resolve: the folder may also
hold Ben's user guide, which `docs()` already searches."""

_FOOTER = re.compile(r"^(?P<label>\S+?)\D.*?Chapter\s+(?P<number>\d+)\s+(?P<title>.+?)\s*$")
"""The Reference Manual's footer line: `256Setup and Workflows | Chapter 9 Data Levels, ...`
(the separators are en and em spaces). The line and the section tab after it are dropped
from the page, and the chapter goes in its heading."""


class ManualError(Exception):
    """A manual that could not be read; the message says why, for the log."""


def find_manuals(folders: Iterable[Path]) -> list[Path]:
    """Every Resolve manual PDF directly inside these folders. Never a search below them."""
    found: list[Path] = []
    for folder in folders:
        try:
            entries = sorted(folder.iterdir())
        except OSError:
            continue
        for entry in entries:
            name = entry.name.casefold()
            if name.endswith(".pdf") and NAME_MARK in name and entry not in found and entry.is_file():
                found.append(entry)
    return found


def title_of(pdf: Path) -> str:
    """`DaVinci_Resolve_21_Reference_Manual.pdf` is `DaVinci Resolve 21 Reference Manual`."""
    return re.sub(r"[_\s-]+", " ", pdf.stem).strip()


def page_heading(label: str, text: str) -> tuple[str, str]:
    """The heading for a page, and its text without the footer when the footer is found."""
    lines = text.rstrip().splitlines()
    for i in range(len(lines) - 1, max(len(lines) - 4, -1), -1):
        match = _FOOTER.match(lines[i])
        if match and match.group("label") == label:
            body = "\n".join(lines[:i]).strip()
            return f"page {label} (Chapter {match.group('number')}, {match.group('title')})", body
    return f"page {label}", text.strip()


def read_pages(pdf: Path, canceled: Callable[[], bool] = lambda: False) -> list[tuple[str, str]]:
    """(printed page label, text) for every page that has text."""
    from pypdf import PdfReader
    from pypdf.errors import PyPdfError

    try:
        reader = PdfReader(pdf)
        labels = reader.page_labels
        pages: list[tuple[str, str]] = []
        for label, page in zip(labels, reader.pages, strict=True):
            if canceled():
                raise ManualError("canceled")
            text = page.extract_text()
            if text.strip():
                pages.append((label, text))
    except (OSError, PyPdfError, ValueError) as exc:
        raise ManualError(f"{pdf.name} could not be read: {exc}") from exc
    return pages


def _sources(manuals: list[dict[str, Any]]) -> list[tuple[str, int]]:
    return [(m["file"], m["size"]) for m in manuals]


def _read_index(index: Path) -> list[dict[str, Any]]:
    try:
        data = json.loads(index.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    if not isinstance(data, dict) or data.get("format") != FORMAT_VERSION:
        return []
    manuals = data.get("manuals")
    return manuals if isinstance(manuals, list) else []


def index_manuals(pdfs: list[Path], index: Path, canceled: Callable[[], bool] = lambda: False) -> bool:
    """Index these PDFs into `index` unless it already holds exactly them; True if written.

    No PDFs is no change: the index outlives the install folder it was made from. The file
    is written to a temp name beside it and renamed, so a crash leaves the old one whole.
    """
    if not pdfs:
        return False
    wanted = [(pdf.name, pdf.stat().st_size) for pdf in pdfs]
    if _sources(_read_index(index)) == wanted:
        return False
    manuals = [
        {"file": pdf.name, "size": size, "title": title_of(pdf), "pages": read_pages(pdf, canceled)}
        for pdf, (_, size) in zip(pdfs, wanted, strict=True)
    ]
    index.parent.mkdir(parents=True, exist_ok=True)
    temp = index.with_name(f".{index.name}.part")
    temp.write_text(json.dumps({"format": FORMAT_VERSION, "manuals": manuals}), encoding="utf-8")
    os.replace(temp, index)
    return True


def load(index: Path) -> knowledge.Index:
    try:
        stamp = index.stat().st_mtime_ns
    except OSError:
        stamp = 0
    return _load(index, stamp)


@cache
def _load(index: Path, stamp: int) -> knowledge.Index:
    passages = [
        Passage(manual["title"], *page_heading(label, text))
        for manual in _read_index(index)
        for label, text in manual["pages"]
    ]
    return knowledge.Index(passages)


def search_manual(query: str, index: Path) -> str:
    found = load(index).search(query)
    if not found:
        return "Nothing in the Resolve manual matches. Try other words, or Resolve's own names."
    return "\n\n".join(p.render(knowledge.NOTE_LIMIT) for p in found)
