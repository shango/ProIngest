"""The handover as Ben left it, one line per clip, for the CSV View tab.

User, 2026-11-11: "displays the CSV in a nice easy to read table format and in the table,
there should be a column that shows the existing AMF and a column for the existing CLF, so
that everything can be checked. If an element is missing, it should be obvious." Option A of
the mockups: six columns that say what matters (File Name, Shot, Shot Type, Timeline, AMF,
CLF), and every column of the metadata CSV beside them on request.

**Read by the scan itself** (review, 2026-11-11). The first version re-derived which event
cuts a clip, which AMF grades it and which names clash, and disagreed with the scan on an
EDL that names no clips, a clip cut at two ranges, an HDRI, a style frame and a generator.
Now `build` runs `scan.scan_turnover` on the folder as it is (with the batch's probe cache,
so only a new or changed file is probed) and shows its rows and their QC: the table is what
a re-scan would deliver, and the two cannot disagree. Every CSV row is a line, the ones the
scan delivers nothing from too (no Shot Type, not on the timeline, one name for two files),
and so is a file the timeline cuts that the CSV leaves out (QC-068).

Each cell carries a tone and, when it is not plainly fine, a short tooltip: what is wrong,
then what to do.

**Ahead of the scan, and saying so.** The EDL and the CSV are compared with the digests the
batch's scan stored (`Turnover.edl_digest`, `csv_digest`); `changed` names the ones that
moved, for the tab's "changed since the scan" line. An AMF or CLF changed alone is not
caught: the scan keeps no digest of them.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from proingest.core import clf, fixit, frames, metacsv, qc, scan
from proingest.core.models import MediaInfo, QCResult, ShotRow, Turnover

Tone = Literal["ok", "bad", "warn", "dim"]
"""`bad` stops something being delivered or delivers it wrong, `warn` delivers but wants a
look, `dim` is nothing to do (not needed, or not there by design)."""

COLUMNS = ("File Name", "Shot", "Shot Type", "Timeline", "AMF", "CLF")
"""The six the tab shows collapsed. The CSV's own columns follow them when expanded."""

SHOWN_BY_COLUMNS = frozenset(
    name.casefold() for name in (metacsv.FILE_NAME_COLUMN, metacsv.SHOT_COLUMN, metacsv.SHOT_TYPE_COLUMN)
)
"""CSV columns the first six already show, left out of the rest so nothing reads twice."""

MEDIA_FIXES = {
    "QC-012": "Copy it into the turnover folder.",
    "QC-013": "Remove the extra copy.",
    "QC-014": "Copy it in again.",
    "QC-015": "Copy the sequence in again.",
    "QC-022": "Supply it as ProRes.",
}
"""What is wrong with the clip's file, shown on File Name, and what to do."""

SHOT_TYPE_RULES = ("QC-010", "QC-065")
"""What is wrong with the clip's Shot or Shot Type, shown on Shot Type. QC-011 is worked out
here: it is a batch rule, and the scan of one turnover does not run it."""

TIMELINE_FIXES = {
    "QC-066": ("not cut", "Check the EDL is from this timeline."),
    "QC-067": ("can't pair", "Use each clip once per range, or list it once per range in the CSV."),
}
"""Why a clip has no cut, how the Timeline cell says it, and what to do."""


@dataclass(frozen=True)
class Cell:
    text: str
    tone: Tone = "ok"
    why: str = ""
    """The tooltip: what is wrong and what to do, short."""


DASH = Cell("-", "dim")


@dataclass(frozen=True)
class Clip:
    file_name: Cell
    shot: Cell
    shot_type: Cell
    timeline: Cell
    amf: Cell = DASH
    clf: Cell = DASH
    values: tuple[str, ...] = ()
    """The clip's CSV row, aligned with `Handover.columns`; empty for a clip not in the CSV."""

    @property
    def name(self) -> str:
        return self.file_name.text

    @property
    def cells(self) -> tuple[Cell, ...]:
        """The six, in `COLUMNS` order."""
        return (self.file_name, self.shot, self.shot_type, self.timeline, self.amf, self.clf)


@dataclass(frozen=True)
class Handover:
    folder: Path
    columns: tuple[str, ...] = ()
    """The CSV's own columns after the six, in file order."""

    clips: tuple[Clip, ...] = ()
    problem: str = ""
    """Why there is nothing to show: no EDL or CSV, or one that will not read."""

    changed: tuple[str, ...] = ()
    """"the EDL", "the metadata CSV": the ones not as the batch's scan read them."""


def since_scan(changed: tuple[str, ...]) -> str:
    """The tab's line for a handover the scan has not caught up with, or empty."""
    if not changed:
        return ""
    files = " and ".join(changed)
    verb, them = ("have", "them") if len(changed) > 1 else ("has", "it")
    return f"{files[0].upper()}{files[1:]} {verb} changed since the scan. Re-scan to deliver {them}."


def build(
    folder: Path,
    turnover_id: str,
    settings: scan.ScanSettings,
    probe_cache: dict[str, MediaInfo] | None = None,
    scanned: tuple[str, str] = ("", ""),
) -> Handover:
    """Scan the folder as it is and lay its result out a line per clip. Disk work, for a
    worker thread. `probe_cache` is a copy of the batch's, so a file already probed is not
    probed again; `scanned` is the EDL's and the CSV's digest as the batch's scan read
    them, an empty one (a batch from before 2026-09-23) not compared."""
    turnover, rows = scan.scan_turnover(folder, turnover_id, settings, dict(probe_cache or {}))
    if turnover.edl_path is None or turnover.csv_path is None:
        return Handover(folder, problem=_said(turnover, ("QC-001", "QC-002")))
    try:
        header, records = metacsv.table(turnover.csv_path)
        meta = metacsv.read(turnover.csv_path, settings.show_pattern)
        events = scan.read_session(turnover, settings.project_rate, settings.show_pattern).events
    except (metacsv.MetaCsvError, clf.ColorSessionError, OSError) as exc:
        return Handover(folder, problem=str(exc))
    changed = tuple(
        label
        for label, now, then in (
            ("the EDL", turnover.edl_digest, scanned[0]),
            ("the metadata CSV", turnover.csv_digest, scanned[1]),
        )
        if then and now and now != then
    )
    reader = _Reader(header, records, meta, events, turnover, rows, settings.project_rate.nominal())
    return Handover(folder, reader.columns(), tuple(reader.clips()), changed=changed)


def _said(turnover: Turnover, rules: tuple[str, ...]) -> str:
    said = [r.message.removeprefix("Fix in Resolve - ") for r in turnover.qc if r.rule_id in rules]
    return "; ".join(said) or "the turnover could not be read"


class _Reader:
    """The scan's rows and turnover findings, cross-referenced with the CSV row by row."""

    def __init__(
        self,
        header: list[str],
        records: list[list[str]],
        meta: metacsv.MetaCsv,
        events: list[clf.ConformEvent],
        turnover: Turnover,
        rows: list[ShotRow],
        fps: int,
    ) -> None:
        self.header = header
        self.records = records
        self.untyped = {name.casefold() for name in meta.ignored}
        self.events = events
        self.turnover = turnover
        self.rows = rows
        self.fps = fps
        self.file_at = _positions(header, metacsv.FILE_NAME_COLUMN)
        self.shot_at = _positions(header, metacsv.SHOT_COLUMN)
        self.type_at = _positions(header, metacsv.SHOT_TYPE_COLUMN)
        self.rest = [i for i, name in enumerate(header) if name.casefold() not in SHOWN_BY_COLUMNS]
        self.by_file: dict[str, list[ShotRow]] = defaultdict(list)
        for row in rows:
            self.by_file[row.clip_name.casefold()].append(row)
        self.cut = {event.clip_stem.casefold() for event in events if event.clip_name}
        self.named = bool(events) and all(event.clip_name for event in events)
        self.keys = Counter(key for row in rows if (key := qc.identity_key(row)) is not None)

    def columns(self) -> tuple[str, ...]:
        return tuple(self.header[i] for i in self.rest)

    def clips(self) -> list[Clip]:
        """A line per CSV row in file order, its k-th row for a file paired with the scan's
        k-th row of that file (the order `scan._conform_by_use` pairs uses in)."""
        taken: Counter[str] = Counter()
        lines = []
        for record in self.records:
            file_name = _value(record, self.file_at)
            if not file_name:
                continue
            values = tuple(record[i] if i < len(record) else "" for i in self.rest)
            key = file_name.casefold()
            mine, nth = self.by_file.get(key, []), taken[key]
            taken[key] += 1
            if nth < len(mine):
                lines.append(self._delivered(mine[nth], values))
            else:
                lines.append(self._not_delivered(record, file_name, values))
        listed = {Path(_value(record, self.file_at)).stem.casefold() for record in self.records}
        return lines + self._unlisted(listed)

    # --- a CSV row the scan made a row of ---------------------------------------------

    def _delivered(self, row: ShotRow, values: tuple[str, ...]) -> Clip:
        shot = row.csv_shot or row.shot_code or ""
        return Clip(
            self._file(row),
            Cell(shot) if shot else Cell("none", "bad", "No Shot. Set it in the clip's metadata."),
            self._shot_type(row),
            self._timeline(row),
            self._amf(row),
            self._clf(row),
            values,
        )

    def _file(self, row: ShotRow) -> Cell:
        found = _first(row, tuple(MEDIA_FIXES))
        if found is None:
            return Cell(row.clip_name)
        return Cell(row.clip_name, "bad", f"{_sentence(found.message)} {MEDIA_FIXES[found.rule_id]}")

    def _shot_type(self, row: ShotRow) -> Cell:
        text = row.csv_shot_type or (row.identity.elem if row.identity else "")
        found = _first(row, SHOT_TYPE_RULES)
        if found is not None:
            fix = "Make the two Shot Type columns match." if found.rule_id == "QC-065" else "Correct it."
            return Cell(text or "none", "bad", f"{_sentence(found.message)} {fix}")
        key = qc.identity_key(row)
        if key is not None and self.keys[key] > 1:
            return Cell(f"{text}, twice", "bad", fixit.same_name_detail(row, self.rows))
        folded = next((r for r in row.qc if r.rule_id == "QC-072" and r.severity == "warning"), None)
        if folded is not None:
            return Cell(f"{text}, twice", "warn", _sentence(folded.message))
        return Cell(text)

    def _timeline(self, row: ShotRow) -> Cell:
        found = _first(row, tuple(TIMELINE_FIXES))
        if found is not None:
            label, fix = TIMELINE_FIXES[found.rule_id]
            return Cell(label, "bad", f"{_sentence(found.message)} {fix}")
        if row.approved is None:
            return DASH
        at = frames.frames_to_timecode(row.record_in, self.fps)
        return Cell(at, why=f"On the timeline at {at}.")

    def _amf(self, row: ShotRow) -> Cell:
        if row.grade is not None:
            return Cell(row.grade.amf.name, why=row.grade.amf.name)
        clash = next((r for r in row.qc if r.rule_id == "QC-075" and r.severity == "error"), None)
        if clash is not None:
            return Cell("can't tell which", "bad", f"{_sentence(clash.message)} Keep one AMF per clip.")
        held = next((r for r in row.qc if r.rule_id == "QC-046" and r.severity == "error"), None)
        if held is not None:
            no_amf = any(result.message == scan.NO_AMF for result in self.turnover.qc)
            said = "The folder has no AMFs." if no_amf else "No AMF for this clip."
            return Cell("missing", "bad", f"{said} Export its AMF into the turnover folder.")
        if row.approved is None:
            return DASH
        if qc.is_hdri(row) or qc.is_stringout_only(row) or (row.identity and row.identity.is_as_is):
            return Cell("not needed", "dim", "Delivered as it is, never graded.")
        return Cell("none, ungraded", "dim", "No AMF; the CSV's Input Color Space says what it is in.")

    def _clf(self, row: ShotRow) -> Cell:
        broken = next((r for r in row.qc if r.rule_id == "QC-076"), None)
        if broken is not None:
            said = broken.message
            label = (
                "missing"
                if "not in the turnover folder" in said
                else "changed"
                if "changed" in said
                else "unreadable"
            )
            return Cell(label, "bad", f"{_sentence(said)} Export its AMF and CLF again.")
        if row.grade is None:
            return DASH
        files = [look.label for look in row.grade.looks if look.kind == "clf"]
        if files:
            return Cell(", ".join(files), why=", ".join(files))
        if any(look.kind == "cdl" for look in row.grade.looks):
            return Cell("none, CDL in the AMF", "dim", "The AMF names no CLF; its CDL is the grade.")
        return Cell("none", "dim", "The AMF carries no grade.")

    # --- a CSV row the scan delivers nothing from -------------------------------------

    def _not_delivered(self, record: list[str], file_name: str, values: tuple[str, ...]) -> Clip:
        shot, shot_type = _value(record, self.shot_at), _value(record, self.type_at)
        if file_name.casefold() in self.untyped or not shot_type:
            reason = Cell("none", "dim", "No Shot Type, so not delivered. Fine if it is not a deliverable.")
            return Clip(Cell(file_name), Cell(shot or "none", "dim"), reason, DASH, values=values)
        folded = self._folded_into(file_name)
        if folded is not None:
            kept, message = folded
            if message.severity == "warning":
                twice = Cell(f"{shot_type}, twice", "warn", _sentence(message.message))
                as_kept = Cell("-", "dim", f"Delivered as {kept.clip_name}.")
                return Clip(Cell(file_name), Cell(shot), twice, as_kept, values=values)
            again = Cell("again", "dim", "Cut again at the same frames; delivered once.")
            return Clip(Cell(file_name), Cell(shot), Cell(shot_type), again, values=values)
        if self.named and Path(file_name).stem.casefold() not in self.cut:
            off = Cell("not on timeline", "dim", "Not in the cut, so not delivered.")
            return Clip(Cell(file_name), Cell(shot), Cell(shot_type), off, values=values)
        return Clip(Cell(file_name), Cell(shot), Cell(shot_type), DASH, values=values)

    def _folded_into(self, file_name: str) -> tuple[ShotRow, QCResult] | None:
        """The row a second file or a second use was folded into (QC-072), by its message."""
        for row in self.rows:
            for result in row.qc:
                if result.rule_id == "QC-072" and f" {file_name} " in f" {result.message} ":
                    return row, result
        return None

    # --- a clip on the timeline that the CSV leaves out -------------------------------

    def _unlisted(self, listed: set[str]) -> list[Clip]:
        """QC-068's clips, chosen as the scan chooses them: a file, so not a generator."""
        by_name: dict[str, list[clf.ConformEvent]] = {}
        for event in self.events:
            if event.clip_name and scan._is_unlisted_file(event, listed):
                by_name.setdefault(event.clip_name, []).append(event)
        missing = Cell(
            "not in CSV",
            "bad",
            "Not delivered: the metadata CSV has no row for it. Add it to the metadata export with a "
            "Shot and Shot Type (HDRI for an HDRI).",
        )
        clips = []
        for name, cuts in by_name.items():
            at = frames.frames_to_timecode(cuts[0].record_in, self.fps)
            clips.append(Clip(Cell(name), missing, missing, Cell(at, why=f"On the timeline at {at}.")))
        return clips


def _first(row: ShotRow, rules: tuple[str, ...]) -> QCResult | None:
    return next((r for r in row.qc if r.rule_id in rules and r.severity != "info"), None)


def _sentence(message: str) -> str:
    """A QC message as a sentence: the Resolve prefix off, a capital, a full stop."""
    text = message.removeprefix("Fix in Resolve - ").strip()
    if not text:
        return ""
    text = text[0].upper() + text[1:]
    return text if text.endswith((".", "?", "!")) else text + "."


def _positions(header: list[str], name: str) -> list[int]:
    return [i for i, column in enumerate(header) if column.casefold() == name.casefold()]


def _value(record: list[str], positions: list[int]) -> str:
    return next((record[i] for i in positions if i < len(record) and record[i]), "")
