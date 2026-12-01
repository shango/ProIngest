"""The Word copy of the user guide, built from `docs/guide/` by `build/guide_docx.py`.

Built from the real pages with stand-in pictures, since `docs/guide/img/` is filled on the
Mac. What is asserted is what a reader would notice missing: every page, every table and
every picture, and a build that refuses to leave a hole where a picture should be.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from docx import Document
from PySide6.QtGui import QColor, QImage

from build import guide_docx, screenshots

REAL_GUIDE = guide_docx.GUIDE_DIR


@pytest.fixture
def guide(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The real pages beside one small picture per name the harness takes."""
    folder = tmp_path / "guide"
    (folder / "img").mkdir(parents=True)
    for name in guide_docx.PAGES:
        shutil.copy(REAL_GUIDE / name, folder / name)
    for name in screenshots.PICTURES:
        picture = QImage(40, 10, QImage.Format.Format_RGB32)
        picture.fill(QColor("gray"))
        assert picture.save(str(folder / "img" / f"{name}.png"))
    monkeypatch.setattr(guide_docx, "GUIDE_DIR", folder)
    return folder


def test_it_holds_every_page_table_and_picture(guide: Path) -> None:
    built = Document(str(guide_docx.build(guide / "guide.docx")))
    pages = [(guide / name).read_text(encoding="utf-8") for name in guide_docx.PAGES]
    headings = [p.text for p in built.paragraphs if p.style is not None and p.style.name == "Heading 1"]
    assert headings == [page.splitlines()[0].removeprefix("# ") for page in pages]
    assert len(built.inline_shapes) == sum(page.count("](img/") for page in pages)
    assert len(built.tables) == sum(
        1
        for page in pages
        for a, b in zip(page.splitlines(), page.splitlines()[1:], strict=False)
        if b.startswith("|---") and a.startswith("|")
    )


def test_markdown_markup_does_not_reach_the_page(guide: Path) -> None:
    built = Document(str(guide_docx.build(guide / "guide.docx")))
    text = "\n".join(p.text for p in built.paragraphs)
    assert "**" not in text and "`" not in text and "](" not in text


def test_a_missing_picture_stops_the_build(guide: Path) -> None:
    (guide / "img" / "shot-list.png").unlink()
    with pytest.raises(SystemExit, match=r"shot-list\.png"):
        guide_docx.build(guide / "guide.docx")


def test_the_pages_it_reads_are_every_page_there_is() -> None:
    """A page added to `docs/guide/` and not to `PAGES` would be left out of the Word file."""
    assert sorted(guide_docx.PAGES) == sorted(path.name for path in REAL_GUIDE.glob("*.md"))
