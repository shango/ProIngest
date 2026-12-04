"""Turning a turnover folder into shot rows.

**One folder, one phase** (OQ-74, settled 2026-09-22). Ben hands over the media, his
EDL, his metadata CSV and one AMF per EDL event together, and there is nothing to scan
before he does. So this reads four things and nothing else: the folder for media, the CSV
for **who each clip is**, the EDL for **the approved cut**, and each event's AMF with its
CLFs for **the color** (user, 2026-09-28).

**Rows come from CSV rows, not from timeline clips.** `Shot Type` is the whole of the
tool's scope: a clip that carries one becomes a row, and a clip that carries none is
**ignored** and counted by QC-064 at turnover scope. That rule is why QC-064 exists - a
turnover whose metadata was never filled in would otherwise deliver nothing and say
nothing.

Only the QC results that are *discovered while scanning* are raised here, meaning the
ones that cannot be recomputed from the saved model later: media that could not be
found, matched ambiguously or failed to probe. Rules that are pure functions of the
model, such as duration limits, resolution and fps, belong to the rule registry so they
can re-run after every edit.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field, replace
from pathlib import Path

from proingest.core import ale, amf, clf, color, colorfacts, ffmpeg, frames, metacsv, naming, qc
from proingest.core import media as media_module
from proingest.core.models import (
    Batch,
    FrameRate,
    Grade,
    GradeLook,
    InOut,
    MediaInfo,
    QCResult,
    ShotRow,
    Turnover,
)

EDL_SUFFIX = ".edl"

TURNOVER_FOLDER_PATTERN = re.compile(
    r"^turnover(?P<number>\d{3})_(?P<month>\d{2})_(?P<day>\d{2})_(?P<year>\d{2}|\d{4})_(?P<shooter>.+)$"
)


@dataclass
class ScanSettings:
    """Settings the scan needs. Defaults match docs/OPEN_QUESTIONS.md."""

    show_pattern: str = naming.DEFAULT_SHOW_PATTERN
    path_map: dict[str, str] = field(default_factory=dict)
    project_rate: FrameRate = field(default_factory=lambda: FrameRate(24))
    rules: qc.RuleSettings = field(default_factory=qc.RuleSettings)
    """Thresholds the rule registry compares against, so the scan's first pass of QC
    matches what the Settings page will later re-run with."""


@dataclass(frozen=True)
class TurnoverFields:
    """What the folder name says a turnover is, read off it."""

    number: int
    month: int
    day: int
    year: int
    shooter: str


def parse_turnover_folder(folder: Path) -> TurnoverFields | None:
    """Prefill turnover number, date and shooter from the folder name.

    Returns None when the name does not match, which is QC-005 and means the editor
    types the fields by hand. The date is `MM_DD_YY` (user, 2026-10-05), read as 20YY; a
    four digit year, as older folders carry, is still read.
    """
    match = TURNOVER_FOLDER_PATTERN.match(folder.name)
    if match is None:
        return None
    year = int(match["year"])
    return TurnoverFields(
        number=int(match["number"]),
        month=int(match["month"]),
        day=int(match["day"]),
        year=year + 2000 if year < 100 else year,
        shooter=match["shooter"],
    )


@dataclass(frozen=True)
class Fold:
    """A row `_collapse` folded into another, and the QC-072 said on the one kept. For the CSV
    View, which found the row kept by searching QC-072's text for the file name and could
    show the wrong reason for a clip both cut twice and absorbing another (review, 2026-11-11)."""

    folded: ShotRow
    kept: ShotRow
    said: QCResult


def scan_turnover(
    folder: Path,
    turnover_id: str,
    settings: ScanSettings | None = None,
    probe_cache: dict[str, MediaInfo] | None = None,
    folds: list[Fold] | None = None,
) -> tuple[Turnover, list[ShotRow]]:
    """Scan one turnover folder into a Turnover and its rows.

    Never raises for a bad turnover: a folder missing either handover file, or carrying
    one that will not parse, comes back as a Turnover with QC-001 or QC-002 and no rows,
    so one bad folder cannot take down a batch. `folds`, when given, is filled with what
    `_collapse` folded.
    """
    settings = settings or ScanSettings()
    cache = probe_cache if probe_cache is not None else {}

    turnover = Turnover(turnover_id=turnover_id, folder=folder)
    _prefill(turnover, folder)

    handover = _handover_files(folder, turnover)
    if handover is None:
        return turnover, []
    edl_path, csv_path = handover
    turnover.edl_path, turnover.csv_path = edl_path, csv_path
    try:
        turnover.edl_digest, turnover.csv_digest = qc.file_digest(edl_path), qc.file_digest(csv_path)
    except OSError as exc:
        # The mount dropped out between the listing and the read (review, 2026-11-08).
        turnover.qc.append(QCResult("QC-002", "error", "turnover", f"could not read {exc.filename}: {exc}"))
        return turnover, []

    try:
        meta = metacsv.read(csv_path, settings.show_pattern)
    except metacsv.MetaCsvError as exc:
        turnover.qc.append(QCResult("QC-002", "error", "turnover", f"{csv_path.name}: {exc}"))
        return turnover, []

    try:
        session = clf.load_session(edl_path, settings.project_rate)
    except clf.ColorSessionError as exc:
        turnover.qc.append(QCResult("QC-002", "error", "turnover", f"{edl_path.name}: {exc}"))
        return turnover, []

    # The EDL is read here rather than ingested later: OQ-74 collapsed the two-phase
    # flow, so there is one moment at which the folder is in front of the tool.
    turnover.color_session_edl = edl_path
    turnover.qc.extend(_ignored_clips(meta.ignored))
    turnover.qc.extend(_lens_grids(meta.by_hand))

    if not meta.rows:
        turnover.qc.append(
            QCResult(
                "QC-004",
                "error",
                "turnover",
                f"{csv_path.name} describes no clip carrying a Shot Type, so there is nothing to deliver",
            )
        )
        return turnover, []
    session = replace(session, events=_named_events(folder, session.events, turnover))
    index = media_module.index_directory(folder)
    turnover.qc.extend(_unlisted(index))
    rows = [_build_row(entry, index, turnover_id, settings, cache) for entry in _fold_hdri_exrs(meta.rows)]
    grades = Grades.read(folder)
    turnover.qc.extend(grades.qc)
    names = [*(entry.file_name for entry in meta.rows), *meta.ignored, *meta.by_hand]
    listed = {Path(name).stem.casefold() for name in names}
    turnover.qc.extend(_conform_all(rows, session, grades, settings.project_rate, listed))
    rows, by_hand = _hand_delivered(rows)
    turnover.qc.extend(by_hand)
    if session.events and all(event.clip_name for event in session.events):
        # Only by name does no event mean "not on the timeline". With timecode, it is a
        # mismatch between the EDL and the file, and stays a red row (review, 2026-11-11).
        rows, off_timeline = _off_timeline(rows)
        turnover.qc.extend(off_timeline)
    rows = _collapse(rows, folds)
    for row in rows:
        # Only the plate has an associated audio clip (user, 2026-09-23).
        if qc.is_plate(row):
            _attach_audio(row, index, settings)
        qc.apply_row_rules(row, settings.project_rate, settings.rules)
    return turnover, rows


def _prefill(turnover: Turnover, folder: Path) -> None:
    """Number, date and shooter off the folder name, or QC-005 asking for them by hand."""
    prefill = parse_turnover_folder(folder)
    if prefill is None:
        turnover.qc.append(
            QCResult(
                "QC-005",
                "info",
                "turnover",
                f"folder name {folder.name!r} does not match turnover###_MM_DD_YY_name; "
                f"number, date and shooter need manual entry",
            )
        )
        return
    turnover.number = prefill.number
    turnover.month = prefill.month
    turnover.day = prefill.day
    turnover.year = prefill.year
    turnover.shooter = prefill.shooter


def is_turnover_folder(folder: Path) -> bool:
    """Whether a folder holds an EDL and a metadata CSV directly in it.

    What a drop onto the window asks of each thing dropped (user, 2026-09-25): anything
    else is skipped rather than added and left to fail QC-001. Two of either still counts,
    because that folder is a turnover with a problem to report, not something else.
    """
    try:
        entries = [entry for entry in folder.iterdir() if entry.is_file()]
    except OSError:
        return False
    suffixes = {entry.suffix.lower() for entry in entries}
    return EDL_SUFFIX in suffixes and metacsv.CSV_SUFFIX in suffixes


def _handover_files(folder: Path, turnover: Turnover) -> tuple[Path, Path] | None:
    """Ben's EDL and his metadata CSV, or QC-001 saying which is missing.

    **Exactly one of each, directly in the folder.** Two EDLs is not something to choose
    between: choosing between two cuts is choosing a cut, and the same argument covers
    two CSVs. Not recursive, because the handover is one folder (OQ-74) and a recursive
    search would find a colorist's working copy in a subfolder as readily as the export.
    A folder that cannot be listed at all, a Drive mount dropping out, is QC-001 too.
    """
    try:
        # By suffix in any case: `.EDL` is as much Ben's export as `.edl` (F27).
        edls = sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() == EDL_SUFFIX)
        csvs = metacsv.find(folder)
    except OSError as exc:
        turnover.qc.append(QCResult("QC-001", "error", "turnover", f"{folder} could not be listed: {exc}"))
        return None

    missing = [name for name, found in (("the EDL", edls), ("the metadata CSV", csvs)) if not found]
    if missing:
        turnover.qc.append(
            QCResult(
                "QC-001",
                "error",
                "turnover",
                f"{' and '.join(missing)} {'are' if len(missing) > 1 else 'is'} missing from {folder}",
            )
        )
        return None

    for label, found in (("EDL", edls), ("metadata CSV", csvs)):
        if len(found) > 1:
            names = ", ".join(path.name for path in found)
            turnover.qc.append(
                QCResult(
                    "QC-001",
                    "error",
                    "turnover",
                    f"{folder} holds {len(found)} {label} files ({names}); one handover is one of each, "
                    f"and choosing between them would be choosing a cut",
                )
            )
            return None
    return edls[0], csvs[0]


def _unlisted(index: media_module.DirectoryIndex) -> list[QCResult]:
    """QC-001: a folder under the turnover that could not be listed, so whatever media was in
    it reads as missing (QC-012) rather than the scan stopping (review, 2026-11-08)."""
    return [
        QCResult(
            "QC-001",
            "error",
            "turnover",
            f"{directory} could not be listed ({why}); any media in it is reported missing",
        )
        for directory, why in index.unreadable
    ]


def _hand_delivered(rows: list[ShotRow]) -> tuple[list[ShotRow], list[QCResult]]:
    """The CSV's HDRI EXR and LDRI image rows that no EDL event cuts, left out, and said once.

    Ben delivers the EXR or image by hand (user, 2026-10-30), so a row for one with no cut has
    nothing to deliver and nothing to show; held red with QC-066 it put a file the tool never
    touches on the Fix-it report. `_fold_hdri_exrs` drops one a pre-render is named after;
    turnover150 names its renders after nothing in the folder (`INCA3001_pl01_HDRI01_Render.mov`
    beside `SHOT3001_pl01_HDRI_01_v01.exr`, review 2026-11-08), so this drops by the cut. One
    that an event does cut is the timeline's HDRI and stays.
    """
    dropped = [
        row
        for row in rows
        if qc.is_hdri(row)
        and not qc.is_prerender_name(row.clip_name)
        and any(result.rule_id == "QC-066" for result in row.qc)
    ]
    if not dropped:
        return rows, []
    names = ", ".join(row.clip_name for row in dropped)
    note = QCResult(
        "QC-080",
        "info",
        "turnover",
        f"no EDL event cuts {names}: an HDRI's or LDRI's own file, which Ben delivers by hand, so no row",
    )
    return [row for row in rows if all(row is not gone for gone in dropped)], [note]


def _ignored_clips(ignored: list[str]) -> list[QCResult]:
    """QC-064: the clips with no `Shot Type`, which are not delivered and are not errors.

    The counterweight to the rule that created it. Ignoring such a clip is the intended
    behaviour; a whole turnover ignored is what wants saying out loud.
    """
    if not ignored:
        return []
    return [
        QCResult(
            "QC-064",
            "warning",
            "turnover",
            f"{len(ignored)} clips carry no Shot Type and were ignored: {', '.join(sorted(ignored))}",
        )
    ]


def _lens_grids(names: list[str]) -> list[QCResult]:
    """QC-090: the clips typed as a lens grid, which are Ben's to deliver by hand. A warning so
    the Fix-it report says it under "Worth a look", where he will see it."""
    if not names:
        return []
    return [
        QCResult(
            "QC-090",
            "warning",
            "turnover",
            f"{len(names)} lens grid {'clip' if len(names) == 1 else 'clips'} to deliver by hand: "
            f"{', '.join(sorted(names))}",
        )
    ]


def _build_row(
    entry: metacsv.MetaRow,
    index: media_module.DirectoryIndex,
    turnover_id: str,
    settings: ScanSettings,
    cache: dict[str, MediaInfo],
) -> ShotRow:
    """One CSV row into one shot row: identity, media and encoding. The EDL comes after,
    across every row at once (`_conform_all`), because a match is only unambiguous when no
    other row claims the same event."""
    row = ShotRow(
        turnover_id=turnover_id,
        clip_name=entry.file_name,
        resolve_start_tc=entry.start_tc,
        take=entry.take,
        csv_shot=entry.shot,
        csv_shot_type=entry.shot_type,
    )
    row.qc.extend(entry.qc)
    if entry.kind is not None and entry.index is not None and not row.errors():
        row.identity = naming.ShotIdentity(
            shot_code=entry.shot, kind=entry.kind, index=entry.index, plate=entry.plate
        )

    hdri = naming.hdri_kind(entry.shot_type) or naming.HDRI_KIND
    if entry.hdri and qc.is_prerender_name(entry.file_name):
        _resolve_prerender(entry.file_name, hdri, index, row, cache, settings.project_rate)
    elif entry.hdri:
        _resolve_hdri(entry.file_name, hdri, index, row, cache, settings.project_rate)
    else:
        item = _resolve_media(entry.file_name, index, row)
        if item is not None:
            _probe_into(row, item, cache, settings.project_rate)

    row.scene = entry.scene
    if entry.input_color_space:
        # What an ungraded clip is read as; its AMF, when one grades it, says instead (QC-009).
        row.source_encoding = color.csv_encoding(entry.input_color_space)
        row.source_encoding_origin = "CSV"
        row.csv_input_color_space = entry.input_color_space
    return row


def _fold_hdri_exrs(entries: list[metacsv.MetaRow]) -> list[metacsv.MetaRow]:
    """The CSV's HDRI EXR rows that a pre-render on the timeline already names, left out.

    Turnover135 (2026-10-07) lists each HDRI twice: the EXR, which no EDL event cuts, and
    its pre-render, which the timeline does. The pre-render's row carries the EXR, so the
    EXR's own row would only be a second HDRI with no cut (QC-066).
    """
    named = {
        exr.casefold()
        for entry in entries
        if entry.hdri
        and (exr := hdri_source_name(entry.file_name)) is not None
        and qc.is_prerender_name(entry.file_name)
    }
    return [entry for entry in entries if not (entry.hdri and entry.file_name.casefold() in named)]


_HDRI_SOURCE = re.compile(r"^(?P<name>.+?\.(?:exr|jpe?g|png))(?![A-Za-z0-9])", re.IGNORECASE)


def hdri_source_name(prerender: str) -> str | None:
    """The HDRI EXR or LDRI image a pre-render is named after: its name up to `.exr`, `.jpg`,
    `.jpeg` or `.png`, as Resolve names a render of a clip (`SECA0009_pl01_HDRI_01_v01.exr
    Render 1.mov`, turnover134 and 135, 2026-10-07; an LDRI the same, user 2026-10-08). None
    when the name carries none of them."""
    match = _HDRI_SOURCE.match(prerender)
    return match["name"] if match else None


def _resolve_prerender(
    file_name: str,
    hdri: str,
    index: media_module.DirectoryIndex,
    row: ShotRow,
    cache: dict[str, MediaInfo],
    timeline_rate: FrameRate,
) -> None:
    """An HDRI or LDRI whose timeline event is Ben's pre-render (user, 2026-10-07).

    The pre-render is found by the name the timeline uses. It is the stringout's event, and
    what is delivered, as an mp4. **The EXR (or an LDRI's JPG or PNG) is not looked for**
    (user, 2026-10-30): Ben delivers it by hand, maybe after the tool has run, and the
    pre-render need not be named after it (turnover150 names it `INCA3001_pl01_HDRI01_Render.mov`
    beside `SHOT3001_pl01_HDRI_01_v01.exr`). A pre-render missing from the folder is QC-083.
    """
    found = index.media_matching(Path(file_name).stem)
    renders = [item for item in found if _suffix(item) in media_module.VIDEO_EXTENSIONS]
    if len(renders) == 1:
        try:
            row.hdri_render = media_module.probe_cached(renders[0], cache, fallback_rate=timeline_rate)
        except (ffmpeg.FFprobeError, ffmpeg.FFmpegNotFound) as exc:
            row.qc.append(QCResult("QC-014", "error", "row", f"media unreadable: {exc}"))
        return
    why = (
        f"two or more files in the turnover folder are named {file_name}"
        if renders
        else f"the timeline's pre-render {file_name} is not in the turnover folder: it was rendered "
        "somewhere else, or the timeline event points at a file in another folder"
    )
    shown = f"its stringout event is black and no {hdri} mp4 is delivered"
    row.qc.append(QCResult("QC-083", "warning", "row", f"{why}, so {shown}"))


def _resolve_hdri(
    file_name: str,
    hdri: str,
    index: media_module.DirectoryIndex,
    row: ShotRow,
    cache: dict[str, MediaInfo],
    timeline_rate: FrameRate,
) -> None:
    """An HDRI's EXR cut on the timeline itself, and its pre-render. The pre-render is what the
    stringout shows and what is delivered, as an mp4; the EXR is held on the stringout when
    there is no pre-render, and is Ben's to deliver by hand (user, 2026-10-30).

    The two share a name and differ by extension (`xxxx_001.exr` and `xxxx_001.mp4`, user
    2026-10-07), so the one stem resolves to both rather than being ambiguous (QC-013).
    """
    matches = index.media_matching(Path(file_name).stem)
    renders = [item for item in matches if _suffix(item) in media_module.VIDEO_EXTENSIONS]
    images = [item for item in matches if item not in renders]
    if len(images) == 1:
        _probe_into(row, images[0], cache, timeline_rate)
    elif len(renders) != 1:
        # Only the stringout, holding it for want of a pre-render, needs the EXR. With one,
        # its absence is nothing: the pre-render is what is delivered (review, 2026-11-08).
        _resolve_media(file_name, _only(index, images), row)  # says QC-012 or QC-013
    if len(renders) == 1:
        try:
            row.hdri_render = media_module.probe_cached(renders[0], cache, fallback_rate=timeline_rate)
        except (ffmpeg.FFprobeError, ffmpeg.FFmpegNotFound) as exc:
            row.qc.append(QCResult("QC-014", "error", "row", f"media unreadable: {exc}"))
        return
    stem = Path(file_name).stem
    why = "two or more files are" if renders else "no file is"
    row.qc.append(
        QCResult(
            "QC-083",
            "warning",
            "row",
            f"{why} the pre-render of {hdri} {file_name} (a video named {stem}, such as {stem}.mp4), "
            f"so the stringout shows the {hdri} held still",
        )
    )


def _suffix(item: media_module.Sequence | media_module.FileEntry) -> str:
    return item.ext if isinstance(item, media_module.Sequence) else item.suffix


def _only(
    index: media_module.DirectoryIndex, items: list[media_module.Sequence | media_module.FileEntry]
) -> media_module.DirectoryIndex:
    """The index narrowed to `items`, so `_resolve_media` reports them as it would any clip."""
    singles = [item for item in items if isinstance(item, media_module.FileEntry)]
    sequences = [item for item in items if isinstance(item, media_module.Sequence)]
    return media_module.DirectoryIndex(root=index.root, sequences=sequences, singles=singles)


def read_session(turnover: Turnover, rate: FrameRate) -> clf.ColorSession:
    """The turnover's final EDL with its events named as the scan named them.

    For the stringout, which needs every event rather than every row. What the ALE said
    was already reported at scan, so its findings go nowhere here.
    """
    if turnover.edl_path is None:
        raise clf.ColorSessionError(f"{turnover.folder.name} has no EDL")
    session = clf.load_session(turnover.edl_path, rate)
    scratch = Turnover(turnover_id=turnover.turnover_id, folder=turnover.folder)
    return replace(session, events=_named_events(turnover.folder, session.events, scratch))


def _named_events(folder: Path, events: list[clf.ConformEvent], turnover: Turnover) -> list[clf.ConformEvent]:
    """Name each EDL event from the ALE beside it, row for row (`core/ale.py`).

    Only when the EDL names none of its events itself and the folder holds one ALE. An ALE
    that cannot be paired with the EDL is QC-071 and names nothing, so the scan falls back
    to timecode, which refuses what it cannot tell apart rather than guessing.
    """
    if all(event.clip_name for event in events):
        return events
    try:
        found = ale.find(folder)
    except OSError as exc:
        turnover.qc.append(QCResult("QC-071", "error", "turnover", f"{folder} could not be listed: {exc}"))
        return events
    if not found:
        return events
    if len(found) > 1:
        listed = ", ".join(path.name for path in found)
        turnover.qc.append(
            QCResult("QC-071", "error", "turnover", f"{folder} holds {len(found)} ALEs ({listed})")
        )
        return events
    try:
        names = ale.read_names(found[0])
    except ale.AleError as exc:
        turnover.qc.append(QCResult("QC-071", "error", "turnover", str(exc)))
        return events
    if len(names) != len(events):
        turnover.qc.append(
            QCResult(
                "QC-071",
                "error",
                "turnover",
                f"{found[0].name} lists {len(names)} clips and the EDL cuts {len(events)} events, "
                f"so its rows cannot name the events",
            )
        )
        return events
    turnover.ale_path = found[0]
    return [
        event if event.clip_name else event.named(name) for event, name in zip(events, names, strict=True)
    ]


def _conform_all(
    rows: list[ShotRow],
    session: clf.ColorSession,
    grades: Grades,
    rate: FrameRate,
    listed: set[str] | None = None,
) -> list[QCResult]:
    """Pair every row with its EDL event, and return what the turnover should hear.

    A row with no event (QC-066) or with a match that could go two ways (QC-067) gets
    neither a cut nor a grade and cannot render. Nothing here reaches for the nearest
    event or picks one of two: a neighbour's cut and a neighbour's grade both look
    entirely plausible. Such a row still gets the whole media as its range, so the
    editor can see what arrived. An event no row claims is QC-068, for the record.

    Decided per event: a clip some event names pairs with its named events by use, and only
    the rest are matched by timecode against the events that name nothing. One unnamed event
    used to turn the whole turnover over to timecode, so a clip cut at two ranges was QC-067
    on both rows (review, 2026-11-11).
    """
    named = [event for event in session.events if event.clip_name]
    unnamed = [event for event in session.events if not event.clip_name]
    if not unnamed:
        return _conform_by_use(rows, named, grades, rate, listed or set())
    if named:
        stems = {event.clip_stem.casefold() for event in named}
        by_name = [row for row in rows if Path(row.clip_name).stem.casefold() in stems]
        rest = [row for row in rows if Path(row.clip_name).stem.casefold() not in stems]
        results = _conform_by_use(by_name, named, grades, rate, listed or set())
        return results + _conform_all(rest, replace(session, events=unnamed), grades, rate)
    found = [session.candidates(row) for row in rows]
    claims: dict[int, list[str]] = {}
    for row, events in zip(rows, found, strict=True):
        for event in events:
            claims.setdefault(id(event), []).append(row.clip_name)

    for row, events in zip(rows, found, strict=True):
        if not events:
            row.qc.append(
                QCResult(
                    "QC-066",
                    "error",
                    "row",
                    f"no event in the EDL falls inside {row.clip_name}, "
                    f"so the row has no approved cut and no grade",
                )
            )
            _whole_media(row)
        elif len(events) > 1:
            ids = ", ".join(event.event_id for event in events)
            row.qc.append(
                QCResult(
                    "QC-067",
                    "error",
                    "row",
                    f"EDL events {ids} all fall inside {row.clip_name}; "
                    f"the tool will not choose between them",
                )
            )
            _whole_media(row)
        elif len(claims[id(events[0])]) > 1:
            names = ", ".join(claims[id(events[0])])
            row.qc.append(
                QCResult(
                    "QC-067",
                    "error",
                    "row",
                    f"EDL event {events[0].event_id} falls inside more than one file ({names}); "
                    f"the tool will not choose between them",
                )
            )
            _whole_media(row)
        else:
            _conform(row, events[0], grades)
            _refuse_retimes(row, events, rate)

    unclaimed = [event.event_id for event in session.events if id(event) not in claims]
    if not unclaimed:
        return []
    return [
        QCResult(
            "QC-068",
            "info",
            "turnover",
            f"EDL events {', '.join(unclaimed)} fall inside no file the CSV describes",
        )
    ]


def _conform_by_use(
    rows: list[ShotRow],
    events: list[clf.ConformEvent],
    grades: Grades,
    rate: FrameRate,
    listed: set[str],
) -> list[QCResult]:
    """Pair rows with events by name, one CSV row per use of a clip.

    Resolve's CSV carries a row for each **distinct source range** a clip is cut at
    (`ConformEvent.use`), not one per event: a chart cut at frame 212 twice and at 221 once
    is two rows. Verified on all nine rows of Turnover121 (2026-09-23). So a clip's uses, in
    timeline order, pair with its rows in file order, and a count that disagrees is QC-067:
    the tool will not guess which row is which use.
    """
    by_clip: dict[str, list[clf.ConformEvent]] = {}
    for event in events:
        by_clip.setdefault(event.clip_stem.casefold(), []).append(event)
    rows_by_clip: dict[str, list[ShotRow]] = {}
    for row in rows:
        rows_by_clip.setdefault(Path(row.clip_name).stem.casefold(), []).append(row)

    claimed: set[int] = set()
    for key, clip_rows in rows_by_clip.items():
        uses: dict[tuple[int, int], list[clf.ConformEvent]] = {}
        for event in by_clip.get(key, []):
            uses.setdefault(event.use, []).append(event)
            claimed.add(id(event))
        if not uses:
            for row in clip_rows:
                row.qc.append(
                    QCResult(
                        "QC-066",
                        "error",
                        "row",
                        f"no event in the EDL cuts {row.clip_name}, "
                        f"so the row has no approved cut and no grade",
                    )
                )
                _whole_media(row)
        elif len(uses) != len(clip_rows):
            ids = ", ".join(event.event_id for group in uses.values() for event in group)
            for row in clip_rows:
                row.qc.append(
                    QCResult(
                        "QC-067",
                        "error",
                        "row",
                        f"the EDL cuts {row.clip_name} at {len(uses)} different ranges (events {ids}) and "
                        f"the CSV lists it {len(clip_rows)} times; the tool will not pair them by guesswork",
                    )
                )
                _whole_media(row)
        else:
            for row, group in zip(clip_rows, uses.values(), strict=True):
                _conform(row, group[0], grades)
                _refuse_retimes(row, group, rate)

    left = [event for event in events if id(event) not in claimed]
    unlisted = [event for event in left if _is_unlisted_file(event, listed)]
    untyped = [event.event_id for event in left if not _is_unlisted_file(event, listed)]
    results = _unlisted_clips(unlisted)
    if untyped:
        results.append(
            QCResult(
                "QC-068",
                "info",
                "turnover",
                f"EDL events {', '.join(untyped)} cut clips the CSV gives no Shot Type or does not list",
            )
        )
    return results


def _is_unlisted_file(event: clf.ConformEvent, listed: set[str]) -> bool:
    """A media file on the timeline that the metadata CSV has no row for at all.

    By extension, because the CSV lists files and a generator or a title on the timeline
    (`Text+`, `Solid Color`) is not one, and is nothing to deliver."""
    return bool(Path(event.clip_name).suffix) and event.clip_stem.casefold() not in listed


def _unlisted_clips(events: list[clf.ConformEvent]) -> list[QCResult]:
    """QC-068, a warning per clip: turnover161's two HDRIs were cut on the timeline and
    left out of the CSV export, and the info line saying so never reached the Fix-it report
    (2026-11-11). Holds nothing, since nothing can be delivered without a row."""
    by_clip: dict[str, list[str]] = {}
    for event in events:
        by_clip.setdefault(event.clip_name, []).append(event.event_id)
    return [
        QCResult(
            "QC-068",
            "warning",
            "turnover",
            f"{name} is on the timeline (EDL event{'s' if len(ids) > 1 else ''} {', '.join(ids)}) but "
            "not in the metadata CSV, so it is not delivered",
        )
        for name, ids in by_clip.items()
    ]


def _refuse_retimes(row: ShotRow, events: list[clf.ConformEvent], rate: FrameRate) -> None:
    """QC-073: a clip the EDL retimes or reverses, a warning. Only a freeze is rendered as
    cut (OQ-63); any other speed renders the range at normal speed, and Ben sees the retime
    on his timeline (user, 2026-10-07: never a block).

    On the row paired with the retimed event only: a clip cut three times is three rows,
    and one retimed cut said nothing about the other two (turnover142, C2041, 2026-10-13)."""
    for event in events:
        if event.retimed(rate):
            row.qc.append(
                QCResult(
                    "QC-073",
                    "warning",
                    "row",
                    f"EDL event {event.event_id} plays {row.clip_name} at {event.speed:g} fps; "
                    f"the tool renders its range at normal speed",
                )
            )


def _off_timeline(rows: list[ShotRow]) -> tuple[list[ShotRow], list[QCResult]]:
    """The CSV rows with a Shot Type that no EDL event cuts, left out and said once (QC-066).

    User, 2026-11-11, of turnover161's C2194: "If so, ignore it." A clip in the folder that is
    not on the timeline has nothing to deliver. Held red as a row it blocked nothing of its own
    but its `pl01` held back C2208, the take on the timeline (QC-011), and its whole length
    was measured as if it were cut (QC-034, QC-089).
    """
    dropped = [
        row
        for row in rows
        if not qc.is_hdri(row)  # a pre-render is kept with its error by `_hand_delivered`
        and any(result.rule_id == "QC-066" for result in row.qc)
    ]
    if not dropped:
        return rows, []
    names = ", ".join(row.clip_name for row in dropped)
    note = QCResult(
        "QC-066",
        "info",
        "turnover",
        f"no EDL event cuts {names}, so {'it is' if len(dropped) == 1 else 'they are'} not delivered",
    )
    return [row for row in rows if all(row is not gone for gone in dropped)], [note]


def _collapse(rows: list[ShotRow], folds: list[Fold] | None = None) -> list[ShotRow]:
    """One row per thing delivered, in timeline order of first use (user, 2026-09-23).

    A reference still (a color chart, a grey ball) is delivered **once per shot code and
    number**, from its first use: a chart cut at two frames is the same chart, and
    `colorChart02` is another one (turnover150, 2026-10-30). Any other clip cut
    twice to the same frames, as two holds of one frame are, is delivered once too. The row
    kept says so (QC-072). A row that did not conform is never folded: its error has to show.
    """
    kept: dict[tuple[object, ...], ShotRow] = {}
    others: dict[tuple[object, ...], int] = {}
    result: list[ShotRow] = []
    for row in sorted(rows, key=lambda row: (row.approved is None, row.record_in)):
        key = _delivers(row)
        if key is None or key not in kept:
            if key is not None:
                kept[key] = row
            result.append(row)
            continue
        first = kept[key]
        folded = _folded(first, row, rows, others.get(key, 0))
        if folded.severity == "warning":
            others[key] = others.get(key, 0) + 1
        first.qc.append(folded)
        if folds is not None:
            folds.append(Fold(row, first, folded))
    order = {id(row): index for index, row in enumerate(rows)}
    return sorted(result, key=lambda row: order[id(row)])


def _folded(first: ShotRow, row: ShotRow, rows: list[ShotRow], earlier: int = 0) -> QCResult:
    """QC-072 on the row kept. Info for one clip cut twice; a warning when two different files
    carry one reference still's name, because then one of them is not delivered: turnover161's
    C2189 and C2201 were both a bare `colorChart`, told apart only in the Angle column, which
    the tool does not read (2026-11-11). `earlier` other files already folded into `first`
    have been offered the numbers before this one's, so three charts get 02 and 03."""
    if Path(row.clip_name).stem.casefold() == Path(first.clip_name).stem.casefold():
        return QCResult(
            "QC-072",
            "info",
            "row",
            f"{row.clip_name} is also cut at {_frames_text(row)}; delivered once, from its first use",
        )
    assert first.identity is not None  # `_delivers` keys only rows with an identity
    spare = qc.free_names(first, rows, earlier + 1)[-1]
    return QCResult(
        "QC-072",
        "warning",
        "row",
        f"{first.clip_name} and {row.clip_name} are both {first.identity.shot_code} "
        f"{first.identity.elem}; only {first.clip_name} is delivered. If they differ, make "
        f"{row.clip_name} {spare}",
    )


def _frames_text(row: ShotRow) -> str:
    if row.current is None:
        return "no range"
    if row.current.in_frame == row.current.out_frame:
        return f"frame {row.current.in_frame}"
    return f"frames {row.current.in_frame}-{row.current.out_frame}"


def _delivers(row: ShotRow) -> tuple[object, ...] | None:
    """What two rows share when they would deliver the same thing, or None to keep it."""
    if row.approved is None or row.identity is None or row.errors():
        return None
    if row.identity.is_still:
        # Its number too: turnover150's `colorChart01` and `colorChart02` are two charts, and
        # without it the second was folded into the first and its stringout event went black.
        return ("still", row.identity.shot_code, row.identity.kind, row.identity.index)
    return ("same", Path(row.clip_name).stem.casefold(), row.identity.kind, row.identity.index, row.current)


def _conform(row: ShotRow, event: clf.ConformEvent, grades: Grades) -> None:
    """The approved cut off this row's one EDL event, and the color off that event's AMF."""

    row.record_in, row.record_out = event.record_in, event.record_out
    # Here and not by the caller, so a freeze matched by timecode is one as well as one
    # matched by name: it gets no audio (QC-073) and holds its frame (review, 2026-11-08).
    row.freeze = event.freeze
    # A file that is not there (QC-012) has its AMF checked once it is. A pre-render on the
    # timeline is graded by its own AMF whether or not the HDRI EXR is there, which is never looked for.
    if row.media is not None or row.hdri_render is not None:
        before = len(row.qc)
        grades.attach(row, event)
        if qc.is_hdri(row) or qc.is_stringout_only(row):
            # An HDRI's grade colors the pre-render on the stringout and a style frame or an
            # Avid reference is shown as it is; no check runs on any (user, 2026-10-07), so what is wrong
            # with its AMF goes unsaid.
            del row.qc[before:]
    media = row.media
    if media is None:
        return
    # One rule for every row, checked or not, so what is delivered and what the stringout
    # shows are the same frames (review, 2026-11-08: an Avid reference whose file timecode
    # is off Resolve's was delivered by the file's clock and shown by Resolve's).
    approved, whole = cut_in_file(event, media, row.resolve_start_tc)
    if not whole and not (qc.is_hdri(row) or qc.is_stringout_only(row)):
        row.qc.append(_outside(row, event, media, approved))
    row.approved = approved
    row.snapshot = approved
    row.current = approved


def _fits(cut: InOut, media: MediaInfo) -> bool:
    return media.start_frame <= cut.in_frame and cut.out_frame <= media.max_available_out


def cut_in_file(event: clf.ConformEvent, media: MediaInfo, resolve_start_tc: str = "") -> tuple[InOut, bool]:
    """The event's frames in its file, and whether the file holds them all.

    The EDL counts in Resolve's clock, which is the file's own timecode (Turnover199) or,
    after Resolve's media management, the CSV's `Start TC` (turnover134's mirror balls;
    turnover150's camera clips, whose own timecode is six seconds off Resolve's). So the
    file's is tried first and Resolve's second, with nothing said. When neither puts the cut
    inside the file, the frames the file has are taken (user, 2026-10-07: "take the timeline
    at face value"; Ben sees any gap on his timeline), and the second value is False.

    The scan's conform and the stringout both read the cut here, so they cannot disagree
    about which frames a clip shows (turnover150, 2026-10-30: the stringout counted from the
    file's timecode alone, 98 frames before the file began, and was not written).
    """
    cut = clf.approved_in_out(event, media)
    if _fits(cut, media):
        return cut, True
    # The timeline's rate, which the EDL and the file's timecode are both counted at
    # (`media.probe`); a 25 fps file's own rate moved the cut by hours (review, 2026-11-08).
    rate = media.rate.as_float()
    resolve = _resolve_start(resolve_start_tc, rate)
    if resolve is not None and resolve != (media.start_timecode or 0):
        moved = clf.approved_in_out(event, replace(media, start_timecode=resolve))
        if _fits(moved, media):
            return moved, True
    first, last = media.start_frame, media.max_available_out
    kept = InOut(max(cut.in_frame, first), min(cut.out_frame, last))
    if kept.in_frame > kept.out_frame:
        kept = InOut(first, min(first + cut.duration - 1, last))
    return kept, False


def _outside(row: ShotRow, event: clf.ConformEvent, media: MediaInfo, kept: InOut) -> QCResult:
    """QC-029, noting a cut the file does not hold all of, in timecode at the timeline's rate."""
    rate = media.rate.as_float()
    own = _span(media.start_timecode or 0, media.frame_count, rate)
    edl = _span(event.source_in, event.duration, rate)
    return QCResult(
        "QC-029",
        "info",
        "row",
        f"the EDL cuts {edl}, but {row.clip_name} runs {own}; rendered the {kept.duration} "
        "frames the file has",
    )


def _span(first: int, count: int, rate: float) -> str:
    """`15:13:40:00 to 15:13:40:09`: frames as Resolve shows them, never as a file index."""
    return f"{frames.frames_to_timecode(first, rate)} to {frames.frames_to_timecode(first + count - 1, rate)}"


def _resolve_start(start_tc: str, rate: float) -> int | None:
    try:
        return frames.timecode_to_frames(start_tc, rate) if start_tc else None
    except ValueError:
        return None


def _whole_media(row: ShotRow) -> None:
    """Every frame there is, for a row the EDL said nothing usable about."""
    if row.media is None:
        return
    chosen = InOut(row.media.start_frame, row.media.max_available_out)
    row.snapshot = chosen
    row.current = chosen


def _resolve_media(
    file_name: str, index: media_module.DirectoryIndex, row: ShotRow
) -> media_module.Sequence | media_module.FileEntry | None:
    """The media the CSV's `File Name` names, found in the turnover folder.

    **By name, and only by name.** The CSV's `Clip Directory` points at the
    pre-consolidation originals in the real sample, so a path out of it would resolve to
    a file on somebody else's drive or to nothing at all; `File Name` is the one field in
    that file measured to still match what was delivered.
    """
    matches = index.media_matching(Path(file_name).stem)
    if not matches:
        row.qc.append(
            QCResult(
                "QC-012",
                "error",
                "row",
                f"the CSV names {file_name!r} and no file in the turnover folder matches it",
            )
        )
        return None
    if len(matches) > 1:
        described = ", ".join(sorted(_describe(match) for match in matches))
        row.qc.append(QCResult("QC-013", "error", "row", f"media ambiguous for {file_name!r}: {described}"))
        return None
    return matches[0]


def _describe(item: media_module.Sequence | media_module.FileEntry) -> str:
    if isinstance(item, media_module.Sequence):
        return f"{item.first_path} ({item.count} frames)"
    return str(item.path)


def _probe_into(
    row: ShotRow,
    item: media_module.Sequence | media_module.FileEntry,
    cache: dict[str, MediaInfo],
    timeline_rate: FrameRate,
) -> None:
    """Probe and attach, turning a probe failure into QC-014 instead of an exception."""
    try:
        row.media = media_module.probe_cached(item, cache, fallback_rate=timeline_rate)
    except (ffmpeg.FFprobeError, ffmpeg.FFmpegNotFound) as exc:
        row.qc.append(QCResult("QC-014", "error", "row", f"media unreadable: {exc}"))
        return

    if isinstance(item, media_module.Sequence) and item.has_gaps:
        missing = item.missing_frames
        shown = ", ".join(str(n) for n in missing[:5])
        more = f" and {len(missing) - 5} more" if len(missing) > 5 else ""
        row.qc.append(QCResult("QC-015", "warning", "row", f"sequence has missing frames: {shown}{more}"))


def _attach_audio(row: ShotRow, index: media_module.DirectoryIndex, settings: ScanSettings) -> None:
    """The audio beside this clip, found by name.

    An EDL cannot associate audio and there is no other timeline, so a same-name search
    is the whole mechanism rather than a fallback (FR-1). Counting rules (QC-040,
    QC-041) are left to the rule registry; this only records what was found.
    """
    by_name = index.audio_matching(Path(row.clip_name).stem)
    row.audio_clip_count = len(by_name)
    if len(by_name) != 1:
        return
    listed = by_name[0].path
    row.audio_path = media_module.remap(listed, settings.path_map)
    # The index listed the file, so only a path map's rewrite needs looking up: a stat per
    # plate is slow on a Drive mount (review, 2026-11-11).
    if row.audio_path != listed and not row.audio_path.is_file():
        return
    try:
        row.audio = media_module.probe_audio(row.audio_path)
    except (ffmpeg.FFprobeError, ffmpeg.FFmpegNotFound) as exc:
        row.qc.append(QCResult("QC-042", "warning", "row", f"audio unreadable, so none is delivered: {exc}"))
        row.audio_path = None


TURNOVER_ID_PATTERN = re.compile(r"t(\d+)")


def next_turnover_id(batch: Batch) -> str:
    """`t1`, `t2`, and so on: the id the next turnover added to this batch takes.

    **Counted past the highest in use rather than off how many there are**, because a
    row points at its turnover by id: removing the second of three turnovers and then
    adding one must not hand the new one an id the rows of the old one still carry.

    One authority for both ways a turnover is numbered - `scan_batch` below, and Add
    Turnover in the window - so a batch built by the CLI and one built by hand cannot
    end up numbered differently. An id that is not `t` and a number is left out of the
    count rather than refused: nothing writes one, and a hand edited batch file that
    carries one still has to be able to take another turnover.
    """
    numbered = [TURNOVER_ID_PATTERN.fullmatch(t.turnover_id) for t in batch.turnovers]
    highest = max((int(match.group(1)) for match in numbered if match), default=0)
    return f"t{highest + 1}"


def next_turnover_ids(batch: Batch, count: int) -> list[str]:
    """The ids the next `count` turnovers take, for several added at once before any is scanned."""
    first = int(next_turnover_id(batch)[1:])
    return [f"t{first + offset}" for offset in range(count)]


def scan_batch(
    folders: list[Path],
    name: str = "untitled",
    settings: ScanSettings | None = None,
) -> Batch:
    """Scan several turnover folders into one batch, sharing the probe cache."""
    settings = settings or ScanSettings()
    batch = Batch(name=name, project_rate=settings.project_rate)
    for folder in folders:
        turnover, rows = scan_turnover(
            folder, next_turnover_id(batch), settings, probe_cache=batch.probe_cache
        )
        batch.turnovers.append(turnover)
        batch.rows.extend(rows)
    # QC-011 is the one row rule that needs every row, so it can only run once they exist.
    qc.apply_batch_rules(batch, settings.rules)
    return batch


def carry_over(old: Turnover, old_rows: list[ShotRow], new: Turnover, new_rows: list[ShotRow]) -> None:
    """A turnover rescanned, where it was (D8) or from a new folder (D16), keeps what the
    editor did to it.

    Rows are matched by File Name, in CSV order, so a clip used twice (D3) pairs its
    first row with the first and its second with the second. What carries over is the
    editor's: a trim, but only one the editor made, so an EDL that moved the cut is not
    overridden by the cut it replaced; the shot code correction, the skip and its reason,
    the notes, the delivered state, and the mark Re-scan puts on a row for the next Run,
    since that mark is set just before this rescan (user, 2026-09-25). The turnover keeps its stringout.
    Everything else is the new scan's.

    A changed EDL or CSV is a warning on the turnover, QC-070: the edits carried over
    were made against the old one.
    """
    waiting: dict[str, list[ShotRow]] = {}
    for row in old_rows:
        waiting.setdefault(row.clip_name.casefold(), []).append(row)
    for row in new_rows:
        matches = waiting.get(row.clip_name.casefold())
        if not matches:
            continue
        before = matches.pop(0)
        if before.was_edited:
            row.current = before.current
        row.shot_code_override = before.shot_code_override
        row.skipped, row.skip_reason = before.skipped, before.skip_reason
        row.notes = before.notes
        row.deliverables = before.deliverables
        row.delivered_range = before.delivered_range
        row.rerun = before.rerun
    new.stringout = old.stringout
    changed = [
        name
        for name, was, now in (
            ("EDL", old.edl_digest, new.edl_digest),
            ("CSV", old.csv_digest, new.csv_digest),
        )
        if was and was != now
    ]
    if changed:
        new.qc.append(
            QCResult(
                "QC-070",
                "warning",
                "turnover",
                f"the {' and the '.join(changed)} changed since this batch last scanned "
                f"{old.folder.name}; the trims and skips carried over were made against the old one",
            )
        )


NO_AMF = "the turnover folder holds no AMF, so no clip in it has a grade"
"""Said once on the turnover, so the Fix-it report can say why every clip lacks a color
space (turnover161 at 14:15 on 2026-11-10: a new EDL had arrived and its AMFs had not)."""


@dataclass
class Grades:
    """The turnover's AMFs by the timeline index each grades (`core/amf.py`), read once.

    An AMF that will not parse, or whose name carries no timeline index, is reported on
    the turnover and matches nothing; two AMFs claiming one event are reported on that
    event's row rather than chosen between. When no AMF at an event's index names its
    clip, the one AMF that does grades it instead: turnover135's only AMF,
    exported on its own, is numbered 0 and names the sixth clip (2026-10-06). Two or more
    that do are reported on the row the same way.
    """

    folder: Path
    by_index: dict[int, list[amf.Amf]] = field(default_factory=dict)
    qc: list[QCResult] = field(default_factory=list)

    @classmethod
    def read(cls, folder: Path) -> Grades:
        grades = cls(folder)
        try:
            # By suffix in any case, as the EDL, CSV and ALE are (F27): `glob` is case
            # sensitive on the Mac and not on Windows (review, 2026-11-08).
            paths = sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() == amf.SUFFIX)
        except OSError as exc:
            grades.qc.append(
                QCResult("QC-075", "warning", "turnover", f"{folder} could not be listed: {exc}")
            )
            return grades
        if not paths:
            grades.qc.append(QCResult("QC-075", "info", "turnover", NO_AMF))
        for path in paths:
            try:
                found = amf.read(path)
            except amf.AmfError as exc:
                grades.qc.append(QCResult("QC-075", "warning", "turnover", f"{exc}; ignored"))
                continue
            if found.index is None:
                grades.qc.append(
                    QCResult(
                        "QC-075",
                        "warning",
                        "turnover",
                        f"{path.name} carries no timeline index in its name, so no EDL event can be "
                        "matched to it; ignored",
                    )
                )
                continue
            grades.by_index.setdefault(found.index, []).append(found)
        return grades

    def match(self, clip_name: str, event: clf.ConformEvent) -> tuple[amf.Amf | None, QCResult | None]:
        """The AMF that grades this clip at this event, and what is wrong when there is none.

        The one pairing rule, which the scan and the CSV View tab both ask (`core/handover.py`),
        so the two cannot disagree about a clip's grade. None and no finding is a clip with no
        AMF at all: ungraded in Resolve (user, 2026-10-07), which QC-009 says.
        """
        found = self.by_index.get(event.position, [])
        if not any(item.names(clip_name) for item in found):
            named = [item for items in self.by_index.values() for item in items if item.names(clip_name)]
            if len(named) > 1:
                # Two exports in one folder, or a clip cut twice on a timeline that has since
                # moved: either is a choice between grades, and it was a silent "ungraded".
                names = ", ".join(item.path.name for item in named)
                return None, QCResult(
                    "QC-075",
                    "error",
                    "row",
                    f"{len(named)} AMFs name {clip_name} ({names}) and none is at its place on "
                    f"the timeline (EDL event {event.event_id}), so the tool cannot tell which grade "
                    "is Ben's",
                )
            found = named or found
        else:
            # Two exports in one folder: the one at this index that names the clip is its.
            found = [item for item in found if item.names(clip_name)]
        if not found:
            return None, None
        if len(found) > 1:
            names = ", ".join(item.path.name for item in found)
            return None, QCResult(
                "QC-075",
                "error",
                "row",
                f"EDL event {event.event_id} ({clip_name}): two or more AMFs claim it ({names}), "
                "so the tool cannot tell which grade is Ben's",
            )
        (match,) = found
        if not match.names(clip_name):
            return None, QCResult(
                "QC-075",
                "info",
                "row",
                f"{match.path.name} grades video clip {event.position + 1} of the EDL (event "
                f"{event.event_id}) but names {match.clip_file}, not {clip_name}; read as ungraded",
            )
        return match, None

    def attach(self, row: ShotRow, event: clf.ConformEvent) -> None:
        """This row's grade from its event's AMF, and what is wrong with it on the row."""
        match, finding = self.match(row.clip_name, event)
        if finding is not None:
            row.qc.append(finding)
        if match is None:
            return
        row.grade, findings = _grade_of(match, self.folder)
        row.qc.extend(findings)
        if match.input_applied or match.input_transform:
            space = color.ACES if match.input_applied else amf.input_encoding_for(match)
            row.source_encoding = space
            row.source_encoding_origin = "AMF" if space else None
        # An AMF that names no input transform leaves the CSV's Input Color Space standing,
        # as a Rec.709 plate's does (user, 2026-11-25); with no CSV name either it is QC-046.
        row.qc.extend(_on_source_findings(row, match))
        # What the grade does, in words for Ask and the qc ingest log (ASSISTANT_PLAN 6.8):
        # measured once here, from the files, in milliseconds. Not a check.
        row.grade = replace(row.grade, effect=colorfacts.grade_effect(clf.shot_color(row)))


def _on_source_findings(row: ShotRow, found: amf.Amf) -> list[QCResult]:
    """QC-076 for a CLF made for Rec.709 code values on a clip whose pixels are not those:
    there is no place in its chain to apply it, and applying it in ACES2065-1 is a wrong
    grade that still looks like one (review, 2026-11-25)."""
    if row.grade is None or color.is_rec709_render(row.source_encoding or ""):
        return []
    return [
        QCResult(
            "QC-076",
            "error",
            "row",
            f"{found.path.name}: {look.label} is made for Rec.709 code values, and the clip is in "
            f"{row.source_encoding or 'no color space the tool knows'}",
        )
        for look in row.grade.looks
        if look.on_source
    ]


def _grade_of(found: amf.Amf, folder: Path) -> tuple[Grade, list[QCResult]]:
    """What one AMF resolves to, and every look it names that cannot be applied.

    A look already applied to the media is left out without comment. A look the config
    does not define, and anything that is neither an ID nor a CLF, is ignored with a
    warning (QC-077, user 2026-09-28: primaries and simple secondaries only). A CLF that is
    missing, changed since the export, or unreadable is an error (QC-076), because the
    grade it carries is the colorist's and cannot be left out quietly.
    """
    findings: list[QCResult] = []
    looks: list[GradeLook] = []
    names_a_clf = any(look.file and not look.applied for look in found.looks)
    for look in found.looks:
        if look.applied:
            continue
        if look.transform_id:
            name = amf.look_for(look.transform_id)
            if name is None:
                findings.append(
                    _ignored(found, f"the look {look.transform_id}, which the tool does not know")
                )
            else:
                looks.append(GradeLook("look", name))
        elif look.file:
            problem = _clf_problem(folder / look.file, look.md5)
            on_source = False
            if not problem:
                try:
                    on_source = color.clf_on_source(folder / look.file)
                except color.ColorError as exc:
                    problem = str(exc)
            if problem:
                findings.append(
                    QCResult("QC-076", "error", "row", f"{found.path.name}: {look.file} {problem}")
                )
            else:
                looks.append(GradeLook("clf", str(folder / look.file), on_source=on_source))
        elif look.cdl is not None:
            findings.append(_cdl_finding(found, look.cdl, looks, names_a_clf))
        else:
            findings.append(
                _ignored(found, f"a look that is not a transform ID or a CLF ({look.unsupported})")
            )
    shown = amf.display_view_for(found.output_transform) if found.output_transform else None
    if shown is not None and shown[0] not in ffmpeg.REFERENCE_TRANSFERS:
        findings.append(
            QCResult(
                "QC-079",
                "warning",
                "row",
                f"{found.path.name}: the output transform is for {shown[0]}, which an 8 bit Rec.709 "
                f"reference cannot be labelled for; the references use {color.DEFAULT_VIEW[1]}",
            )
        )
        shown = None
    elif shown is None:
        findings.append(
            QCResult(
                "QC-079",
                "warning",
                "row",
                f"{found.path.name}: the output transform {found.output_transform or '(none)'} is not one "
                f"the tool knows; the references use {color.DEFAULT_VIEW[1]}",
            )
        )
    if found.preset.casefold() == amf.DAILIES_PRESET.casefold():
        findings.append(
            QCResult("QC-078", "info", "row", f"{found.path.name} is from Resolve's {found.preset} preset")
        )
    grade = Grade(
        amf=found.path,
        input_transform=found.input_transform,
        looks=tuple(looks),
        display=shown[0] if shown else None,
        view=shown[1] if shown else None,
        preset=found.preset,
    )
    return grade, findings


def _cdl_finding(found: amf.Amf, cdl: amf.AmfCdl, looks: list[GradeLook], names_a_clf: bool) -> QCResult:
    """The CLF is the grade; the AMF's own CDL stands in only when it names none (user,
    2026-10-05), applied in the working space it states, and the row says so (QC-082)."""
    if names_a_clf:
        return _ignored(found, "its CDL (the CLF is the grade)")
    working = amf.color_space_for(cdl.working) if cdl.working else None
    if working is None:
        return _ignored(
            found, f"a CDL in a working space the tool does not know ({cdl.working or 'none stated'})"
        )
    looks.append(GradeLook("cdl", working, (*cdl.slope, *cdl.offset, *cdl.power, cdl.saturation)))
    numbers = " ".join(f"{value:g}" for value in cdl.slope)
    return QCResult(
        "QC-082",
        "warning",
        "row",
        f"{found.path.name}: no CLF carries this clip's grade, so the CDL inside the AMF is used "
        f"(slope {numbers}, in {working}); export the grade with its CLF",
    )


def _ignored(found: amf.Amf, what: str) -> QCResult:
    return QCResult("QC-077", "warning", "row", f"{found.path.name}: {what} is ignored")


def _clf_problem(path: Path, md5: str) -> str:
    """Why a CLF cannot be applied, or empty when it can."""
    try:
        data = path.read_bytes()
    except OSError:
        return "is not in the turnover folder"
    if md5 and hashlib.md5(data).hexdigest() != md5:
        return "has changed since the AMF was exported (its md5 differs)"
    try:
        color.config().getProcessor(color.clf_transform(path))
    except Exception as exc:  # OCIO raises its own Exception type for a file it cannot read
        return f"cannot be read as a CLF: {exc}"
    return ""
