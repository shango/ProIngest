"""core/assistant/manual.py: the Resolve manual, indexed by printed page and searched (task 2.13).

The PDFs are written by hand here, a few objects each, so nothing binary is committed. The
real Reference Manual is checked when `PROINGEST_RESOLVE_MANUAL` names it (slow: a minute).
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from proingest.core.assistant import manual
from proingest.core.assistant.tools import Workspace, read_tools
from proingest.core.models import Batch

ROMAN_THEN_255 = b"<< /Nums [0 << /S /r >> 2 << /S /D /St 255 >>] >>"
"""Two front-matter pages numbered i and ii, then 255 on: as a real manual's labels run."""

PAGES = [
    "Contents",
    "Welcome",
    "Using the Metadata Editor\nSelect a clip in the Media Pool to edit its metadata.\n"
    "255Ingest and Organize Media | Chapter 18 Using Clip Metadata\nMEDIA",
    "To export an ALE file\nRight-click the Timeline and choose Timelines > Export > ALE.\n"
    "256Deliver | Chapter 190 Exporting Timelines to Other Applications\nDELIVER",
]


def make_pdf(path: Path, pages: list[str], labels: bytes | None = ROMAN_THEN_255) -> Path:
    """A PDF with one Helvetica text line per line of each page."""
    count = len(pages)
    kids = " ".join(f"{4 + 2 * i} 0 R" for i in range(count))
    catalog = b"<< /Type /Catalog /Pages 2 0 R" + (b" /PageLabels " + labels if labels else b"") + b" >>"
    objects = {
        1: catalog,
        2: f"<< /Type /Pages /Kids [{kids}] /Count {count} >>".encode(),
        3: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    }
    for i, text in enumerate(pages):
        shown = " ".join(f"({line}) Tj T*" for line in text.split("\n"))
        stream = f"BT /F1 12 Tf 72 720 Td 14 TL {shown} ET".encode("latin-1")
        objects[4 + 2 * i] = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {5 + 2 * i} 0 R >>"
        ).encode()
        objects[5 + 2 * i] = b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream)
    out = bytearray(b"%PDF-1.4\n")
    offsets = {}
    for number in sorted(objects):
        offsets[number] = len(out)
        out += b"%d 0 obj\n%s\nendobj\n" % (number, objects[number])
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    for number in sorted(objects):
        out += b"%010d 00000 n \n" % offsets[number]
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref)
    path.write_bytes(bytes(out))
    return path


@pytest.fixture
def pdf(tmp_path: Path) -> Path:
    folder = tmp_path / "install"
    folder.mkdir()
    return make_pdf(folder / "DaVinci_Resolve_21_Reference_Manual.pdf", PAGES)


def test_only_a_resolve_pdf_directly_in_the_folder_is_a_manual(pdf: Path, tmp_path: Path) -> None:
    folder = pdf.parent
    (folder / "ProIngest User Guide.pdf").write_bytes(b"%PDF-1.4")
    (folder / "inner").mkdir()
    (folder / "inner" / "Resolve_New_Features.pdf").write_bytes(b"%PDF-1.4")
    (folder / "resolve-notes.txt").write_text("not a pdf")
    assert manual.find_manuals([folder, folder, tmp_path / "gone"]) == [pdf]


def test_a_title_reads_as_the_manual_s_name(pdf: Path) -> None:
    assert manual.title_of(pdf) == "DaVinci Resolve 21 Reference Manual"


def test_pages_keep_their_printed_numbers(pdf: Path) -> None:
    assert [label for label, _ in manual.read_pages(pdf)] == ["i", "ii", "255", "256"]


def test_a_pdf_without_labels_counts_from_one(tmp_path: Path) -> None:
    plain = make_pdf(tmp_path / "Resolve.pdf", ["one", "two"], labels=None)
    assert [label for label, _ in manual.read_pages(plain)] == ["1", "2"]


def test_the_footer_becomes_the_chapter() -> None:
    """The Reference Manual's own footer, en and em spaces as pypdf reads them from page 4250."""
    text = (
        "Exporting Timeline Markers to EDL\nThis command lets you export a quick report.\n"
        "4250Deliver\u2002|\u2002Chapter 190\u2003Exporting Timelines to Other Applications\nDELIVER"
    )
    heading, body = manual.page_heading("4250", text)
    assert heading == "page 4250 (Chapter 190, Exporting Timelines to Other Applications)"
    assert body.endswith("quick report.") and "DELIVER" not in body


def test_a_page_without_a_footer_is_just_its_number() -> None:
    assert manual.page_heading("12", "Text\nmore") == ("page 12", "Text\nmore")


def test_a_search_finds_and_cites_the_page(pdf: Path, tmp_path: Path) -> None:
    index = tmp_path / "models" / manual.INDEX_NAME
    assert manual.index_manuals([pdf], index)
    answer = manual.search_manual("export an ALE", index)
    assert answer.startswith(
        "[DaVinci Resolve 21 Reference Manual: page 256 (Chapter 190, Exporting Timelines to Other "
        "Applications)]"
    )
    assert "Timelines > Export > ALE" in answer
    assert (
        manual.search_manual("Metadata Editor", index)
        .split("\n")[0]
        .endswith("page 255 (Chapter 18, Using Clip Metadata)]")
    )
    assert manual.search_manual("zebra", index).startswith("Nothing in the Resolve manual matches")


def test_an_index_is_made_once_per_manual(pdf: Path, tmp_path: Path) -> None:
    index = tmp_path / manual.INDEX_NAME
    assert manual.index_manuals([pdf], index)
    assert not manual.index_manuals([pdf], index)
    make_pdf(pdf, [*PAGES, "One more page"])
    assert manual.index_manuals([pdf], index)
    assert "One more page" in index.read_text(encoding="utf-8")


def test_the_index_outlives_the_install_folder(pdf: Path, tmp_path: Path) -> None:
    index = tmp_path / manual.INDEX_NAME
    manual.index_manuals([pdf], index)
    pdf.unlink()
    assert not manual.index_manuals([], index)
    assert "page 256" in manual.search_manual("ALE", index)


def test_a_damaged_pdf_says_so_and_leaves_no_index(tmp_path: Path) -> None:
    damaged = tmp_path / "Resolve_Manual.pdf"
    damaged.write_bytes(b"not a pdf at all")
    index = tmp_path / manual.INDEX_NAME
    with pytest.raises(manual.ManualError, match="could not be read"):
        manual.index_manuals([damaged], index)
    assert list(tmp_path.iterdir()) == [damaged]


def test_a_canceled_index_writes_nothing(pdf: Path, tmp_path: Path) -> None:
    index = tmp_path / manual.INDEX_NAME
    with pytest.raises(manual.ManualError, match="canceled"):
        manual.index_manuals([pdf], index, canceled=lambda: True)
    assert not index.exists()


def test_ask_has_the_tool_only_when_there_is_an_index(pdf: Path, tmp_path: Path) -> None:
    index = tmp_path / manual.INDEX_NAME
    names = [tool.name for tool in read_tools(Workspace(Batch(), manual=index))]
    assert "resolve_manual" not in names
    manual.index_manuals([pdf], index)
    tools = {tool.name: tool for tool in read_tools(Workspace(Batch(), manual=index))}
    assert "page 256" in str(tools["resolve_manual"].run(query="ALE"))


REAL = os.environ.get("PROINGEST_RESOLVE_MANUAL", "")

CITED = {
    "Metadata Editor edit clip metadata": "419",
    "export timeline metadata csv": "4250",
    "export the EDL": "4244",
    "AMF ACES export": "256",
    "ACES Input Transform clip attributes": "257",
    "relink a clip to a file": "416",
    "export the ALE": "4248",
    "Deliver page Add to Render Queue": "4212",
    "use drop frame timecode timeline format": "144",
}
"""A question in Resolve's words for each step `RESOLVE_FIXES.md` takes from the manual, and a
page it cites; each was in the top three on the dev machine on 2026-12-03."""


@pytest.mark.slow
@pytest.mark.skipif(not REAL, reason="PROINGEST_RESOLVE_MANUAL does not name the Reference Manual PDF")
def test_the_real_manual_answers_with_the_pages_the_notes_cite(tmp_path: Path) -> None:
    index = tmp_path / manual.INDEX_NAME
    manual.index_manuals([Path(REAL)], index)
    found = manual.load(index)
    missed = {
        question: page
        for question, page in CITED.items()
        if page not in [p.heading.split()[1] for p in found.search(question)]
    }
    assert not missed
