"""Build the user guide as one Word file from its Markdown pages.

Usage:
    python build/guide_docx.py              # docs/guide/ProIngest User Guide.docx
    python build/guide_docx.py --out <file>

The Markdown in `docs/guide/` stays the source: `tests/test_guide.py` holds it to the
window (the button table, the shortcuts, the rule IDs, the picture names), and a .docx
cannot be diffed or tested. This turns it into what gets handed round (user, 2026-12-01:
"The docs should be a docx format with an img folder"), with the pictures from
`docs/guide/img/` embedded so the file stands on its own when it is emailed.

Run it after `build/screenshots.py`, on the Mac, so the pictures in it are the Mac's. A
picture that is not there stops it: a guide with a hole where a picture should be is the
thing the screenshot harness exists to prevent.

It reads only what the pages use: headings, paragraphs, bullet and numbered lists, tables,
fenced code, pictures, and bold, code and link text inline.
"""

from __future__ import annotations

import argparse
import re
import struct
import sys
from pathlib import Path

from docx import Document
from docx.document import Document as DocumentType
from docx.enum.text import WD_BREAK
from docx.shared import Inches, Pt
from docx.text.paragraph import Paragraph

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from proingest import __version__  # noqa: E402

GUIDE_DIR = REPO_ROOT / "docs" / "guide"
PAGES = ("install.md", "quickstart.md", "reference.md")
"""In reading order. Named rather than globbed: a page's place in the book is a decision."""

OUT = GUIDE_DIR / "ProIngest User Guide.docx"

FULL_WIDTH = Inches(6.5)
"""The text width of a US Letter page with Word's one inch margins."""

PANEL_WIDTH = Inches(3.25)
"""For a picture no wider than it is tall (the metadata pane, Settings), which at full
width would fill a page. The window and the tabs are all wider than tall."""

CODE_FONT = "Menlo"

IMAGE = re.compile(r"^!\[([^\]]*)\]\(([^)]+)\)$")
HEADING = re.compile(r"^(#{1,3}) (.+)$")
BULLET = re.compile(r"^- (.+)$")
NUMBERED = re.compile(r"^\d+\. (.+)$")
LINK = re.compile(r"\[([^\]]+)\]\([^)]+\)")
SEPARATOR = re.compile(r"^\|[-| :]+\|$")


def png_size(path: Path) -> tuple[int, int]:
    """Width and height from the PNG's header, without opening it as an image."""
    header = path.read_bytes()[16:24]
    width, height = struct.unpack(">II", header)
    return width, height


def add_inline(paragraph: Paragraph, text: str) -> None:
    """Bold and code spans as runs. Links keep their text: a page anchor means nothing in Word."""
    bold = code = False
    for token in re.split(r"(\*\*|`)", LINK.sub(r"\1", text)):
        if token == "**" and not code:
            bold = not bold
        elif token == "`":
            code = not code
        elif token:
            run = paragraph.add_run(token)
            run.bold = bold
            if code:
                run.font.name = CODE_FONT


def add_picture(document: DocumentType, target: str, alt: str) -> None:
    path = GUIDE_DIR / target
    if not path.is_file():
        raise SystemExit(f"no picture at {path}: run build/screenshots.py first")
    width, height = png_size(path)
    document.add_picture(str(path), width=FULL_WIDTH if width > height else PANEL_WIDTH)
    caption = document.add_paragraph(alt, style="Caption")
    caption.paragraph_format.space_after = Pt(12)


def add_table(document: DocumentType, lines: list[str]) -> None:
    rows = [[cell.strip() for cell in line.strip("|").split("|")] for line in lines]
    header, body = (
        rows[0],
        [row for row, line in zip(rows[1:], lines[1:], strict=True) if not SEPARATOR.match(line)],
    )
    has_header = any(header)
    kept = [header, *body] if has_header else body
    table = document.add_table(rows=len(kept), cols=len(header))
    table.style = "Table Grid"
    for r, cells in enumerate(kept):
        for c, text in enumerate(cells):
            paragraph = table.cell(r, c).paragraphs[0]
            add_inline(paragraph, f"**{text}**" if has_header and r == 0 and text else text)
    document.add_paragraph()


def add_page(document: DocumentType, text: str) -> None:
    """One Markdown page, block by block. A paragraph is the lines up to the next blank one."""
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        if not line:
            i += 1
            continue
        if line.startswith("```"):
            end = next(j for j in range(i + 1, len(lines)) if lines[j].strip().startswith("```"))
            for code in lines[i + 1 : end]:
                run = document.add_paragraph().add_run(code.strip())
                run.font.name = CODE_FONT
            i = end + 1
            continue
        if line.startswith("|"):
            end = i
            while end < len(lines) and lines[end].strip().startswith("|"):
                end += 1
            add_table(document, [row.strip() for row in lines[i:end]])
            i = end
            continue
        if found := IMAGE.match(line):
            add_picture(document, found.group(2), found.group(1))
            i += 1
            continue
        if found := HEADING.match(line):
            document.add_heading(found.group(2), level=len(found.group(1)))
            i += 1
            continue

        # A paragraph or a list item: this line and its continuations, which are indented
        # under a list item and flush under a paragraph, up to a blank line or a new item.
        style = "List Bullet" if BULLET.match(line) else "List Number" if NUMBERED.match(line) else None
        parts = [BULLET.sub(r"\1", NUMBERED.sub(r"\1", line))]
        i += 1
        while i < len(lines):
            following = lines[i].strip()
            if not following or BULLET.match(following) or NUMBERED.match(following):
                break
            if following.startswith(("```", "|", "#", "![")):
                break
            parts.append(following)
            i += 1
        add_inline(document.add_paragraph(style=style), " ".join(parts))


def build(out: Path) -> Path:
    document = Document()
    document.add_heading("ProIngest User Guide", level=0)
    document.add_paragraph(f"Version {__version__}, for macOS")
    for index, name in enumerate(PAGES):
        if index:
            document.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
        add_page(document, (GUIDE_DIR / name).read_text(encoding="utf-8"))
    out.parent.mkdir(parents=True, exist_ok=True)
    document.save(str(out))
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build the user guide as a Word file.")
    parser.add_argument("--out", type=Path, default=OUT, help=f"where to write it (default {OUT})")
    args = parser.parse_args(argv)
    print(f"wrote {build(args.out.expanduser())}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
