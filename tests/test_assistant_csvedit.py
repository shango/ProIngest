"""core/assistant/csvedit.py: one cell changes, every other byte stays."""

from __future__ import annotations

import pytest

from proingest.core.assistant import csvedit

# The shape of Resolve's export (turnover161): UTF-16 LE with a BOM, LF line ends, some
# fields quoted, an empty cell, a comma inside quotes, a doubled quote, a non-ASCII name.
TEXT = (
    "File Name,Shot,Shot Type,Description,Comments,Shot Type\n"
    'A001_C001.MP4,SECA0001,pl01,"wide, low",,pl01\n'
    'A001_C002.MP4,SECA0002,cp,"the ""good"" take",,cp\n'
    "Café_C003.MOV,SECA0003,,,note,\n"
)
RAW = b"\xff\xfe" + TEXT.encode("utf-16-le")


def changed_spans(old: bytes, new: bytes) -> tuple[int, int]:
    """Where the two differ: equal prefix length, equal suffix length."""
    prefix = 0
    while prefix < min(len(old), len(new)) and old[prefix] == new[prefix]:
        prefix += 1
    suffix = 0
    while suffix < min(len(old), len(new)) - prefix and old[-1 - suffix] == new[-1 - suffix]:
        suffix += 1
    return prefix, suffix


def test_one_cell_changes_and_nothing_else() -> None:
    new = csvedit.set_cells(RAW, {(2, 2): "pl02"})
    assert new.startswith(b"\xff\xfe")
    expected = RAW.replace("SECA0002,cp,".encode("utf-16-le"), "SECA0002,pl02,".encode("utf-16-le"))
    assert new == expected
    prefix, suffix = changed_spans(RAW, new)
    assert prefix + suffix >= len(RAW) - len("cp".encode("utf-16-le"))


def test_both_shot_type_columns_and_an_empty_cell() -> None:
    new = csvedit.set_cells(RAW, {(3, 2): "colorChart", (3, 5): "colorChart"})
    assert new[2:].decode("utf-16-le").splitlines()[3] == "Café_C003.MOV,SECA0003,colorChart,,note,colorChart"


def test_a_quoted_cell_stays_quoted() -> None:
    new = csvedit.set_cells(RAW, {(1, 3): "wide"})
    assert '"wide"' in new[2:].decode("utf-16-le")


@pytest.mark.parametrize(
    ("value", "written"), [("a, b", '"a, b"'), ('say "hi"', '"say ""hi"""'), (" pad", '" pad"')]
)
def test_a_value_that_needs_quotes_gets_them(value: str, written: str) -> None:
    new = csvedit.set_cells(RAW, {(2, 4): value})
    assert f'SECA0002,cp,"the ""good"" take",{written},cp' in new[2:].decode("utf-16-le")


def test_crlf_utf8_and_a_last_line_without_an_end() -> None:
    raw = "﻿File Name,Shot Type\r\nx.mov,pl\r\ny.mov,cp".encode()
    new = csvedit.set_cells(raw, {(2, 1): "el"})
    assert new == "﻿File Name,Shot Type\r\nx.mov,pl\r\ny.mov,el".encode()


def test_utf16_big_endian() -> None:
    raw = b"\xfe\xff" + "File Name,Shot Type\nx.mov,pl\n".encode("utf-16-be")
    assert csvedit.set_cells(raw, {(1, 1): "cp"}) == b"\xfe\xff" + "File Name,Shot Type\nx.mov,cp\n".encode(
        "utf-16-be"
    )


def test_a_cell_that_is_not_there() -> None:
    with pytest.raises(csvedit.CsvEditError, match="no cell"):
        csvedit.set_cells(RAW, {(9, 0): "x"})
    with pytest.raises(csvedit.CsvEditError, match="no cell"):
        csvedit.set_cells(RAW, {(1, 40): "x"})


def test_a_file_cut_short_is_refused() -> None:
    with pytest.raises(csvedit.CsvEditError, match="cannot be read"):
        csvedit.set_cells(RAW[:-1], {(1, 1): "x"})


def test_fields_match_csv_reader() -> None:
    text = RAW[2:].decode("utf-16-le")
    spans = csvedit.fields(text)
    assert [
        [text[f.start : f.end].strip('"').replace('""', '"') for f in row] for row in spans
    ] == csvedit._parse(text)
