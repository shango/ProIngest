"""The plate metadata CSV: one in each shot folder a run delivers plates into (OQ-120).

The user, 2026-12-03: "we need a csv file to be included in each delivery folder ... The
csv is each plate in the delivery and it's metadata info from the resolve project",
picked up by the studio's plate tracking tool. One file per shot code, a row per `pl`
plate of that shot that landed, named `<shot>_metadata_vNN.csv` (`naming.metadata_csv`)
at the version the plates went out at.

**The columns are a list, not code** ("Columns will change"): `AppSettings.metadata_columns`,
edited on the Settings page, empty meaning `DEFAULT_COLUMNS`. Each name is either one of
ProIngest's own (`OWN_COLUMNS`: the shot code after edits, the element, the version, the
frame range and the delivered names) or a column of the metadata CSV Ben exports from
Resolve, matched as `metacsv` matches its own, ignoring case. Every listed column is
always written, in the listed order, so the file keeps its shape from run to run: a value
nobody filled in is an empty cell, never a failed run ("If data is missing, just leave
that column blank for that run"). Resolve's export leaves out a field no clip has filled
(manual page 434), which is why the columns come from the list and not from the export.

A file that cannot be written is QC-145 on the shot's plates; it holds nothing, as no
phase B rule does (`planner.holding_errors`).
"""

from __future__ import annotations

import csv
import io
import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from proingest.core import atomic, metacsv, naming, planner
from proingest.core.models import Batch, Deliverable, QCResult, ShotRow

log = logging.getLogger(__name__)

RULE = "QC-145"

PLATE_KIND = "pl"

LANDED = ("done", "exists")
"""A deliverable on disk that passed: written this run, or already complete."""


def _delivered(row: ShotRow, kind: str, res: str | None = None) -> Deliverable | None:
    for item in row.deliverables:
        if item.kind == kind and (res is None or item.res == res) and item.status in LANDED:
            return item
    return None


def _frames(row: ShotRow) -> int:
    """Frames delivered: the raw EXR folder's count, else the reference's."""
    for kind in ("raw_dir", "ref_mp4"):
        for item in row.deliverables:
            if item.kind == kind and item.status in LANDED and item.frame_count > 0:
                return item.frame_count
    return 0


def _version(row: ShotRow) -> int:
    return max((item.version for item in row.deliverables if item.status in LANDED), default=0)


def _name_of(kind: str, res: str | None = None) -> Callable[[ShotRow, str], str]:
    def value(row: ShotRow, shot_code: str) -> str:
        item = _delivered(row, kind, res)
        return item.name if item is not None else ""

    return value


def _first_frame(row: ShotRow, shot_code: str) -> str:
    return str(naming.FIRST_OUTPUT_FRAME) if _frames(row) else ""


def _last_frame(row: ShotRow, shot_code: str) -> str:
    frames = _frames(row)
    return str(naming.FIRST_OUTPUT_FRAME + frames - 1) if frames else ""


OWN_COLUMNS: dict[str, Callable[[ShotRow, str], str]] = {
    "Shot Code": lambda row, shot_code: shot_code,
    "Element": lambda row, shot_code: row.identity.elem if row.identity else "",
    "Version": lambda row, shot_code: f"v{_version(row):02d}" if _version(row) else "",
    "First Frame": _first_frame,
    "Last Frame": _last_frame,
    "Frames": lambda row, shot_code: str(_frames(row) or ""),
    "Raw 4K": _name_of("raw_dir", "4k"),
    "Raw HD": _name_of("raw_dir", "HD"),
    "Ref 4K": _name_of("ref_mp4", "4k"),
    "Ref HD": _name_of("ref_mp4", "HD"),
    "Audio": _name_of("audio"),
}
"""ProIngest's own columns, by the name a list gives them. `Shot Code` is the code the
plate was delivered under, after any correction in the list (NAMING_SPEC section 6); the
metadata CSV's own `Shot` is still there to ask for. The frame range is the delivered one,
which starts at 1001."""

DEFAULT_COLUMNS: tuple[str, ...] = (
    *OWN_COLUMNS,
    "File Name",
    "Shot",
    "Shot Type",
    "Scene",
    "Take",
    "Angle",
    "Environment",
    "Date Recorded",
    "Location",
    "Shooter",
    "Camera Type",
    "Camera Manufacturer",
    "Sensor",
    "Lens Type",
    "Lens Number",
    "Camera Aperture",
    "Distance",
    "ISO",
    "Shutter Angle",
    "Shutter Speed",
    "Camera Tilt Angle",
    "Camera Roll Angle",
    "Camera Position",
    "Resolution",
    "Shot Frame Rate",
    "Start TC",
    "End TC",
    "Input Gamma",
    "Comments",
)
"""The list until the Settings page says otherwise: ProIngest's own, then the metadata
columns of turnover161's CSV (42 columns, every one filled) that describe the shoot
rather than the file. `Shooter` is no Resolve field: a custom field of that name in Ben's
project fills it (Resolve has custom metadata fields, manual pages 420 to 421), and until
one does it is empty."""


def columns_in_use(listed: Sequence[str]) -> list[str]:
    """The list to write: the one given, without blanks or repeats, or the default."""
    seen: set[str] = set()
    names: list[str] = []
    for name in (entry.strip() for entry in listed):
        if name and name.casefold() not in seen:
            seen.add(name.casefold())
            names.append(name)
    return names or list(DEFAULT_COLUMNS)


def is_plate(row: ShotRow) -> bool:
    return row.identity is not None and row.identity.kind == PLATE_KIND


def landed_plates(batch: Batch, show_pattern: str) -> dict[str, list[ShotRow]]:
    """Each shot code's plates that delivered everything they planned, in batch order.

    A held, skipped, failed or stopped plate is not a row (user, 2026-12-03, taking the
    manifest's rule): the file describes what is in the folder.
    """
    shots: dict[str, list[ShotRow]] = {}
    for row in batch.rows:
        identity = planner.effective_identity(row, show_pattern)
        if identity is None or not is_plate(row) or row.skipped or planner.holding_errors(row):
            continue
        if row.deliverables and all(item.status in LANDED for item in row.deliverables):
            shots.setdefault(identity.shot_code, []).append(row)
    return shots


def shots_to_write(batch: Batch, written: Sequence[Deliverable], show_pattern: str) -> list[str]:
    """The shot codes whose file a run writes, in batch order: each it wrote a plate's
    deliverable into, and each whose file failed before (QC-145 on a plate), so the next
    run that ends puts it right without rendering the plates again."""
    names = {item.name for item in written if item.status == "done"}
    return [
        code
        for code, rows in landed_plates(batch, show_pattern).items()
        if any(item.name in names for row in rows for item in row.deliverables)
        or any(result.rule_id == RULE for row in rows for result in row.qc)
    ]


ResolveValues = dict[str, dict[str, dict[str, str]]]
"""Turnover id, then the metadata CSV's `File Name`, then a column name in lower case."""


def render(columns: Sequence[str], rows: Sequence[ShotRow], shot_code: str, resolve: ResolveValues) -> str:
    """The file's text: a header of `columns`, then one line per plate."""
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\r\n")
    writer.writerow(columns)
    own = {name.casefold(): value for name, value in OWN_COLUMNS.items()}
    for row in rows:
        found = resolve.get(row.turnover_id, {}).get(row.clip_name.strip(), {})
        writer.writerow(
            own[name.casefold()](row, shot_code) if name.casefold() in own else found.get(name.casefold(), "")
            for name in columns
        )
    return out.getvalue()


def resolve_values(batch: Batch, turnover_ids: set[str]) -> ResolveValues:
    """Each turnover's metadata CSV, read once. One that cannot be read leaves its
    columns empty and says so in the log: the plates are delivered, and the file still is."""
    values: ResolveValues = {}
    for turnover in batch.turnovers:
        if turnover.turnover_id not in turnover_ids or turnover.csv_path is None:
            continue
        try:
            values[turnover.turnover_id] = metacsv.by_file_name(turnover.csv_path)
        except metacsv.MetaCsvError as exc:
            log.warning("%s: the metadata CSV could not be read (%s); its columns are empty", RULE, exc)
    return values


@dataclass(frozen=True)
class Written:
    shot_code: str
    path: Path | None
    problem: str = ""


def write(
    batch: Batch,
    delivery_root: Path,
    shot_codes: Sequence[str],
    columns: Sequence[str],
    show_pattern: str = naming.DEFAULT_SHOW_PATTERN,
) -> list[Written]:
    """Write each shot's file through a `.part` beside it. Never raises: a file that could
    not be written is QC-145 on that shot's plates, and the others are still written."""
    names = columns_in_use(columns)
    shots = landed_plates(batch, show_pattern)
    wanted = {code: shots[code] for code in shot_codes if code in shots}
    resolve = resolve_values(batch, {row.turnover_id for rows in wanted.values() for row in rows})
    results: list[Written] = []
    for code, rows in wanted.items():
        for row in rows:
            row.qc = [result for result in row.qc if result.rule_id != RULE]
        identity = planner.effective_identity(rows[0], show_pattern)
        assert identity is not None  # landed_plates kept only rows with one
        path = naming.shot_dir(delivery_root, identity) / naming.metadata_csv(
            code, max(_version(row) for row in rows)
        )
        try:
            _write_text(path, render(names, rows, code, resolve))
        except OSError as exc:
            message = f"The plate metadata CSV {path.name} was not written: {exc}"
            log.error("%s: %s", RULE, message)
            for row in rows:
                row.qc.append(QCResult(RULE, "error", "row", message))
            results.append(Written(code, None, str(exc)))
            continue
        log.info("%s: wrote %s, %d plates", RULE, path, len(rows))
        results.append(Written(code, path))
    return results


def _write_text(path: Path, text: str) -> None:
    """UTF-8 without a byte order mark, which a reader that does not expect one keeps as
    part of the first column's name."""
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + ".part")
    partial.write_text(text, encoding="utf-8", newline="")
    atomic.replace(partial, path)
