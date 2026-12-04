"""Change cells of Resolve's metadata CSV and keep every other byte (plan 6.3, task 2.9).

Resolve writes UTF-16 LE with a BOM, LF line ends, commas, and quotes only some fields
(turnover161). Reading the file with `csv` and writing it back would normalize all of
that, so this does not: it finds the byte span of each cell to change and splices in the
new value, encoded the way the file is, quoted if the old one was or the new one must
be. Everything outside those spans is copied unchanged, and the result is read back and
compared cell by cell before it is returned.
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass


class CsvEditError(Exception):
    pass


@dataclass(frozen=True)
class Encoding:
    bom: bytes
    codec: str


def detect(raw: bytes) -> Encoding:
    for bom, codec in ((b"\xff\xfe", "utf-16-le"), (b"\xfe\xff", "utf-16-be"), (b"\xef\xbb\xbf", "utf-8")):
        if raw.startswith(bom):
            return Encoding(bom, codec)
    return Encoding(b"", "utf-8")


@dataclass(frozen=True)
class Field:
    start: int
    end: int
    """Character offsets of the field as written, quotes included."""

    quoted: bool


def fields(text: str) -> list[list[Field]]:
    """Every record's fields with their spans, by the CSV rules `csv` reads them with:
    a field that starts with a quote runs to the closing quote, `""` inside it is a quote,
    and a line end inside quotes belongs to the field."""
    records: list[list[Field]] = []
    row: list[Field] = []
    i = 0
    n = len(text)
    while i <= n:
        start = i
        quoted = i < n and text[i] == '"'
        if quoted:
            i += 1
            while i < n:
                if text[i] == '"':
                    if i + 1 < n and text[i + 1] == '"':
                        i += 2
                        continue
                    i += 1
                    break
                i += 1
        while i < n and text[i] not in ",\r\n":
            i += 1
        row.append(Field(start, i, quoted))
        if i < n and text[i] == ",":
            i += 1
            continue
        records.append(row)
        row = []
        if i >= n:
            break
        i += 2 if text.startswith("\r\n", i) else 1
        if i >= n:
            break
    return [r for r in records if not (len(r) == 1 and r[0].start == r[0].end)]


def _written(value: str, quoted: bool) -> str:
    if quoted or any(ch in value for ch in ',"\r\n') or value != value.strip():
        return '"' + value.replace('"', '""') + '"'
    return value


def _parse(text: str) -> list[list[str]]:
    return [r for r in csv.reader(io.StringIO(text, newline="")) if r]


def read_rows(raw: bytes) -> list[list[str]]:
    """The records as `set_cells` numbers them: record 0 is the header, blank lines skipped."""
    encoding = detect(raw)
    try:
        return _parse(raw[len(encoding.bom) :].decode(encoding.codec))
    except UnicodeDecodeError as exc:
        raise CsvEditError(f"the CSV cannot be read: {exc}") from exc


def set_cells(raw: bytes, changes: dict[tuple[int, int], str]) -> bytes:
    """`raw` with each (record, column) cell set to its value; record 0 is the header.

    Raises `CsvEditError` if a cell is not in the file or the result does not read back
    as exactly the requested change.
    """
    encoding = detect(raw)
    try:
        text = raw[len(encoding.bom) :].decode(encoding.codec)
    except UnicodeDecodeError as exc:
        raise CsvEditError(f"the CSV cannot be read: {exc}") from exc
    spans = fields(text)
    before = _parse(text)
    edits: list[tuple[Field, str]] = []
    for (record, column), value in changes.items():
        if record >= len(spans) or column >= len(spans[record]):
            raise CsvEditError(f"the CSV has no cell at record {record}, column {column}")
        edits.append((spans[record][column], value))
    out = bytearray(raw[: len(encoding.bom)])
    position = 0
    for span, value in sorted(edits, key=lambda edit: edit[0].start):
        out += text[position : span.start].encode(encoding.codec)
        out += _written(value, span.quoted).encode(encoding.codec)
        position = span.end
    out += text[position:].encode(encoding.codec)
    result = bytes(out)
    _check(before, result, encoding, changes)
    return result


def _check(
    before: list[list[str]], result: bytes, encoding: Encoding, changes: dict[tuple[int, int], str]
) -> None:
    after = _parse(result[len(encoding.bom) :].decode(encoding.codec))
    expected = [list(record) for record in before]
    for (record, column), value in changes.items():
        expected[record][column] = value
    if after != expected:
        raise CsvEditError("the edited CSV does not read back as the change asked for")
