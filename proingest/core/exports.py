"""The two spreadsheets a run produces.

`QC_RULES.md` under "QC log structure" is the spec for both, and the difference between
them is who the document belongs to.

**The QC log is ours.** Five sheets, as wide as the tool's own knowledge, written fresh
every time and read by whoever is checking a delivery.

**The tracker is the studio's**, and the tool only ever adds rows to it. Its 39 columns
are the production's own, and thirty of them are filled in by the vendor's team over
the weeks after a delivery: statuses, owners, difficulty grades, callout movies. So the
sheet written here is rows to paste, in that column order, with every column the tool
does not own left empty. A blank cell pastes over nothing.

Both are openpyxl, which is already a dependency, and neither reads a template file.
The tracker's columns were a Settings-configurable template while OQ-2 was open and
nobody knew them; they are known now, and a template loader would be a configuration
point standing where a fact belongs.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from datetime import date
from pathlib import Path

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font
from openpyxl.worksheet.worksheet import Worksheet

from proingest import __version__
from proingest.core import atomic, colorfacts, ffmpeg, frames, naming, planner, qc
from proingest.core.models import Batch, Deliverable, MediaInfo, QCResult, ShotRow

_HEADER_FONT = Font(bold=True)


def _append(sheet: Worksheet, values: Sequence[object]) -> None:
    """One line, with the control characters openpyxl refuses taken out of every string.

    A note or a message can carry one, pasted from somewhere, and openpyxl raises on it
    rather than writing the cell. That raise used to escape after a run and leave the
    window with Run greyed and Stop lit (F15).
    """
    sheet.append([ILLEGAL_CHARACTERS_RE.sub("", v) if isinstance(v, str) else v for v in values])


def report_names(batch: Batch, when: date | None = None) -> tuple[str, str]:
    """The two filenames, `(qc log, tracker)`. NAMING_SPEC section 5."""
    day = when or date.today()
    return naming.qc_log_xlsx(batch.name, day), naming.shot_tracker_xlsx(batch.name, day)


def report_paths(
    batch: Batch,
    delivery_root: Path,
    when: date | None = None,
    show_pattern: str = naming.DEFAULT_SHOW_PATTERN,
) -> tuple[Path, Path]:
    """Those two files under `<delivery_root>/<show>/_reports/`.

    The show comes from the first row that has a shot code, because NAMING_SPEC section
    5 puts `_reports/` under the show and a batch is one turnover set. A batch that
    spans two shows writes both reports under the first, which is visible in the path
    rather than silent, and is a one line change if it ever happens.

    **The code is the one the deliverables are named for** (`planner.effective_identity`):
    an editor's correction from `MLET0001` to `MELT0001` sends the plates to `MELT/`, so
    the reports go there too, under the same show pattern the names were built with.
    """
    identities = (planner.effective_identity(row, show_pattern) for row in batch.rows)
    show = next((identity.show for identity in identities if identity is not None), None)
    if show is None:
        raise ValueError("no row in the batch has a shot code, so there is no show to file under")
    folder = naming.reports_dir(delivery_root, show)
    log_name, tracker_name = report_names(batch, when)
    return folder / log_name, folder / tracker_name


def severity_counts(batch: Batch) -> Counter[str]:
    """Every QC result in the batch, counted by severity. The Summary's own tally."""
    return Counter(result.severity for results in _every_result(batch) for result in results)


def _sheet(book: Workbook, title: str, headers: tuple[str, ...]) -> Worksheet:
    """A sheet with a bold, frozen header row and columns wide enough to read."""
    sheet = book.create_sheet(title)
    _append(sheet, list(headers))
    for cell in sheet[1]:
        cell.font = _HEADER_FONT
        cell.alignment = Alignment(vertical="top", wrap_text=True)
    sheet.freeze_panes = "A2"
    for index, header in enumerate(headers, start=1):
        sheet.column_dimensions[sheet.cell(row=1, column=index).column_letter].width = min(
            max(len(header) + 2, 10), 42
        )
    return sheet


def _timecode(row: ShotRow, source_frame: int | None) -> str:
    """A source frame as `HH:MM:SS:FF`, or empty when the media states no timecode."""
    media = row.media
    if media is None or media.start_timecode is None or source_frame is None:
        return ""
    total = frames.timecode_frames_for(source_frame, media.start_frame, media.start_timecode)
    return frames.frames_to_timecode(total, media.rate.as_float())


def _rule_ids(results: list[QCResult], severity: str) -> str:
    return ", ".join(sorted({r.rule_id for r in results if r.severity == severity}))


# --- The QC log: five sheets, ours ---------------------------------------------------

SHOTS_HEADERS = (
    "Turnover", "Clip name", "Shot code", "Elem", "Source", "FPS", "Res",
    "Turnover In", "Turnover Out", "Turnover In TC", "Turnover Out TC",
    "Final In", "Final Out", "Duration", "Max available", "Audio", "Edited",
    "Source encoding", "Color",
    "Source codec", "Source pixel format", "Source bit depth", "Source chroma",
    "Source primaries", "Source transfer", "Source matrix", "Source range",
    "Skip reason", "Notes", "Warnings", "Errors",
)  # fmt: skip
"""The QC log's own columns, QC_RULES "QC log structure".

The four **Turnover** columns are the range the turnover arrived with (`ShotRow.snapshot`),
and Final In/Out the range as the editor left it, which is what a run delivers. They
were headed "Delivered" until 2026-11-08 (review), which a trim made untrue.

Source encoding is the color space the clip's AMF input transform resolved to in the
pinned config (user, 2026-09-28); empty means the AMF named none the config has, which
is QC-046 or QC-047. The looks applied after it are in the delivered EXR header
(`exr.LOOKS_ATTRIBUTE`).

**Color** is what the grade is made of and what it does, in words, as the scan measured it
from the grade files (`colorfacts`, ASSISTANT_PLAN 6.8; Q11, user, 2026-12-04): "2 CLF nodes
(3 and 4): raises contrast about 19%, about 0.8 stops brighter, much cooler". Empty when no
AMF was read.

The eight **Source** columns after it are the file as ffprobe read it, so whoever
checks a turnover can see whether the media is usable for VFX without opening it: an
8 bit 4:2:0 clip labelled BT.709 beside a log encoding is visible here at a glance
(user, 2026-09-24). They report and never block; QC-020 is the rule that warns. A
color tag the file does not state reads `not stated`, so an absent label is told apart
from a row with no media, whose cells are empty."""

NOT_STATED = "not stated"

DELIVERABLE_HEADERS = (
    "Shot code", "Elem", "Kind", "Res", "Version", "Path", "Frames", "Size", "Checksum",
)  # fmt: skip


def _write_summary(book: Workbook, batch: Batch, when: date) -> None:
    """One key and one value per line: what was run, and what it said."""
    sheet = _sheet(book, "Summary", ("Item", "Value"))
    counts = severity_counts(batch)
    held = planner.held_turnovers(batch)
    states = Counter(_row_state(row, held) for row in batch.rows)
    for label, value in (
        ("Batch", batch.name),
        ("Date", when.isoformat()),
        ("Tool version", __version__),
        ("ffmpeg", ffmpeg_version()),
        ("Delivery root", str(batch.delivery_root) if batch.delivery_root else ""),
        ("Turnovers", len(batch.turnovers)),
        ("Rows", len(batch.rows)),
        ("Rows delivered", states["delivered"]),
        ("Rows skipped", states["skipped"]),
        ("Rows held back", states["held"]),
        ("Rows failed", states["failed"]),
        ("Rows not rendered", states["not rendered"]),
        ("Deliverables", sum(len(row.deliverables) for row in batch.rows)),
        ("Errors", counts["error"]),
        ("Warnings", counts["warning"]),
        ("Info", counts["info"]),
    ):
        _append(sheet, [label, value])
    sheet.column_dimensions["B"].width = 60


def ffmpeg_version() -> str:
    """The first line of `ffmpeg -version`, which PACKAGING.md wants in every QC log, or
    what stopped it being asked. A report is not refused over it."""
    try:
        return ffmpeg.tool_info("ffmpeg").version
    except (ffmpeg.FFmpegNotFound, ffmpeg.FFmpegError, OSError) as exc:
        return f"unknown ({exc})"


def _every_result(batch: Batch) -> list[list[QCResult]]:
    results = [batch.qc] + [turnover.qc for turnover in batch.turnovers]
    for row in batch.rows:
        results.append(row.qc)
        results.extend(item.qc for item in row.deliverables)
    return results


def _row_state(row: ShotRow, held_turnovers: set[str]) -> str:
    """`skipped`, `held`, `failed`, `delivered` or `not rendered`, which is what the Summary counts.

    Held is a row an error kept back until it is fixed and re-scanned (missing media, or
    color the tool cannot recreate). **Delivered is a row whose deliverables all landed**,
    the tracker's own test (`_landed`). Everything else is not rendered: deliverables still
    planned or rendering when a run was stopped, a batch that has not run, or a row with
    nothing to deliver, such as a style frame (review, 2026-11-08: these all counted as
    delivered). A row of a turnover the planner holds whole (`planner.held_turnovers`) that
    has not landed is held (review, 2026-11-11: it read "not rendered").
    """
    if row.skipped:
        return "skipped"
    if planner.holding_errors(row):
        return "held"
    if any(item.status == "failed" for item in row.deliverables):
        return "failed"
    if _landed(row):
        return "delivered"
    return "held" if row.turnover_id in held_turnovers else "not rendered"


def _write_shots(book: Workbook, batch: Batch) -> None:
    sheet = _sheet(book, "Shots", SHOTS_HEADERS)
    for row in batch.rows:
        media = row.media
        snapshot, current = row.snapshot, row.current
        _append(
            sheet,
            [
                row.turnover_id,
                row.clip_name,
                row.shot_code or "",
                row.identity.elem if row.identity else "",
                str(media.path) if media else "",
                media.rate.as_float() if media else "",
                f"{media.width}x{media.height}" if media else "",
                snapshot.in_frame if snapshot else "",
                snapshot.out_frame if snapshot else "",
                _timecode(row, snapshot.in_frame if snapshot else None),
                _timecode(row, snapshot.out_frame if snapshot else None),
                current.in_frame if current else "",
                current.out_frame if current else "",
                row.duration or "",
                "" if row.max_available_out is None else row.max_available_out,
                str(row.audio_path) if row.audio_path else "",
                "yes" if row.was_edited else "",
                row.source_encoding or "",
                _color(row),
                *_source_fidelity(media),
                row.skip_reason or "",
                row.notes,
                _rule_ids(row.qc, "warning"),
                _rule_ids(row.qc, "error"),
            ],
        )


def _color(row: ShotRow) -> str:
    """The Color column: the grade's shape, and what it does when the scan measured it."""
    grade = row.grade
    if grade is None:
        return ""
    shape = colorfacts.grade_shape(grade.looks)
    return f"{shape}: {colorfacts.effect_words(grade.effect)}" if grade.effect is not None else shape


def _source_fidelity(media: MediaInfo | None) -> list[object]:
    """The eight Source columns: codec, pixel format, bit depth, chroma, then the tags."""
    if media is None:
        return [""] * 8
    tags = (media.color_primaries, media.color_transfer, media.color_space, media.color_range)
    return [
        media.codec,
        media.pixel_format,
        qc.bit_depth(media.pixel_format),
        qc.chroma(media.pixel_format),
        *(tag or NOT_STATED for tag in tags),
    ]


def _write_deliverables(book: Workbook, batch: Batch) -> None:
    """One row per deliverable, then one column per rule reading PASS, FAIL or NA."""
    sheet = _sheet(book, "Deliverables", DELIVERABLE_HEADERS + qc.DELIVERABLE_RULES)
    for row in batch.rows:
        for item in row.deliverables:
            _append(
                sheet,
                [
                    row.shot_code or "",
                    row.identity.elem if row.identity else "",
                    item.kind,
                    item.res or "",
                    item.version,
                    str(item.path),
                    item.frame_count,
                    item.size,
                    _checksum(item),
                    *(qc.deliverable_rule_state(item, rule) for rule in qc.DELIVERABLE_RULES),
                ],
            )


def _checksum(item: Deliverable) -> str:
    """The whole-file digest, or the ends of a sequence, which is what QC-106 holds.

    A 240 frame sequence has 240 of them and a spreadsheet cell is not where they go;
    the first and the last identify the render, and the batch file keeps them all.
    """
    if item.checksum:
        return item.checksum
    if not item.frame_checksums:
        return ""
    first, last = item.frame_checksums[0], item.frame_checksums[-1]
    return first if len(item.frame_checksums) == 1 else f"{first} .. {last}"


ISSUES_HEADERS = ("Turnover", "Shot code", "Clip name", "Rule", "Level", "Effect", "Message")

RECORD_ONLY_RULES = frozenset({"QC-048", "QC-060", "QC-061", "QC-080", "QC-085", "QC-088"})
"""Results that record what the tool did rather than anything about the clip: the color
chain, the version, an HDRI or style frame being what it is. Kept off the Issues sheet."""


def issue_lines(batch: Batch) -> list[list[str]]:
    """Every finding with its words, one line each (user, 2026-10-07: "expand the qc list
    that gets exported afterward to pick up non-blocker issues"). The Effect says what it
    did: an error about the delivery root stopped the run (`qc.RUN_STOPPING_RULES`), a row's
    error held that shot back, and everything else rendered. A batch scope QC-151 stops
    nothing, since 2026-11-08: it reports on names already delivered. Every finding on a row
    of a turnover the planner holds whole held it back, and one on a skipped row says so, as
    `qc.log_results` does (review, 2026-11-11)."""
    names = {t.turnover_id: t.folder.name for t in batch.turnovers}
    held_turnovers = planner.held_turnovers(batch)
    lines: list[list[str]] = []

    def add(turnover: str, row: ShotRow | None, result: QCResult, effect: str) -> None:
        if result.rule_id in RECORD_ONLY_RULES:
            return
        code = (row.shot_code or "") if row is not None else ""
        clip = row.clip_name if row is not None else ""
        lines.append([turnover, code, clip, result.rule_id, result.severity, effect, result.message])

    for result in batch.qc:
        stopped = result.severity == "error" and result.rule_id in qc.RUN_STOPPING_RULES
        add("", None, result, "stopped the run" if stopped else "")
    for turnover in batch.turnovers:
        for result in turnover.qc:
            add(turnover.folder.name, None, result, "")
    for row in batch.rows:
        where = names.get(row.turnover_id, row.turnover_id)
        for result in row.qc:
            held = row.turnover_id in held_turnovers or (
                result.holds and not result.rule_id.startswith("QC-1")
            )
            effect = "row skipped" if row.skipped else "held this shot back" if held else "rendered"
            add(where, row, result, effect)
        for item in row.deliverables:
            for result in item.qc:
                add(where, row, result, f"{item.name}: {item.status}")
    return lines


def _write_issues(book: Workbook, batch: Batch) -> None:
    sheet = _sheet(book, "Issues", ISSUES_HEADERS)
    for line in issue_lines(batch):
        _append(sheet, line)
    sheet.column_dimensions["G"].width = 100


def write_qc_log(batch: Batch, path: Path, when: date | None = None) -> Path:
    """Write the QC log. Creates the folder; overwrites an existing file.

    Four sheets: the Summary, the Shots, every finding in words on Issues (2026-10-07),
    and the Deliverables.
    """
    book = Workbook()
    book.remove(book.active)
    _write_summary(book, batch, when or date.today())
    _write_shots(book, batch)
    _write_issues(book, batch)
    _write_deliverables(book, batch)
    return _save(book, path)


# --- The tracker: the studio's columns, rows to paste --------------------------------

TRACKER_HEADERS = (
    "", "Shot#", "Shot Code (ABCD123)", "Publish Folder", "Plate Video", "HDRI",
    "CAM Data", "PLATES", "FPS", "Shot Audio?", "Plate Thumbnail", "Effect Category",
    "Storyboard Thumbnail", "Pod Point of Contact", "Audio", "Cam Status", "Owner",
    "Layout Status", "Owner", "cam Callouts / Tracktest Mov", "Difficulty",
    "MM Status", "Owner", "MM Callouts / Tracktest Mov", "Difficulty", "Beeble",
    "Roto Status", "Owner", "Roto Callouts / RotoQC Mov", "Difficulty",
    "CP Status", "Owner", "CP Callouts / CPQC MOV", "Diff",
    "Turnover Stringout (Edit)", "CAM REQUESTER", "MM REQUESTER", "ROTO REQUESTER",
    "CP REQUESTER",
)  # fmt: skip
"""The studio tracker's own header row, verbatim, duplicate `Owner` columns included.

Verbatim because the sheet this pastes into has these headings and a reader compares
them by eye. `Shot Code (ABCD123)` says three digits and the real codes have four;
that is the sheet's wording and not a rule, and `naming.py` reads four.
"""

TOOL_OWNED_COLUMNS = (2, 3, 4, 5, 6, 7, 8, 9, 34)
"""Which indices of `TRACKER_HEADERS` the tool fills. Everything else stays empty."""


TRACKER_FPS = "24"
"""Every deliverable is written at 24, frame for frame (user, 2026-09-23), whatever the
source file states, so that is the rate the tracker records."""

_TICK = "✓"
"""The sheet's mark for a sound that is there."""

_LANDED = ("done", "exists")
"""A deliverable that is on disk and passed: written this run, or already complete."""


def _landed(row: ShotRow) -> bool:
    """Whether this row delivered everything it planned.

    Skipped, blocked, failed and cancelled rows did not, and a tracker line for any of
    them would add a shot to the production's sheet that is not in the delivery.
    """
    if row.skipped or planner.holding_errors(row) or not row.deliverables:
        return False
    return all(item.status in _LANDED for item in row.deliverables)


def _delivered(row: ShotRow, kind: str, res: str | None = None) -> Deliverable | None:
    """The landed deliverable of one kind, or None."""
    for item in row.deliverables:
        if item.kind == kind and (res is None or item.res == res) and item.status in _LANDED:
            return item
    return None


def _plate_marks(row: ShotRow | None) -> str:
    """`4K`, `HD`, or both on two lines: only the resolutions that landed (user, 2026-10-13)."""
    return "\n".join(
        label
        for label, res in (("4K", "4k"), ("HD", "HD"))
        if row is not None and _delivered(row, "raw_dir", res)
    )


def _main_plate(rows: list[ShotRow]) -> ShotRow | None:
    """The shot's `pl` row with the lowest index, which is what the tracker describes.

    The sheet has one Plate Video and one pair of plate marks per shot, and every real
    value in it is a `pl01`. A clean plate, an element or a still has no column.
    """
    plates = [row for row in rows if row.identity is not None and row.identity.kind == "pl"]
    return min(plates, key=lambda row: row.identity.index if row.identity else "", default=None)


def tracker_row(shot_code: str, rows: list[ShotRow], stringout: str = "") -> list[str]:
    """One shot code as the studio's 39 columns, with the thirty that are not ours empty.

    **One line per shot code** (user, 2026-09-23), as the studio's own sheet has always
    been: a shot's `pl01`, `cp01` and reference stills are one line, described by its
    main plate. `rows` are the shot's rows that landed.

    The stringout column names the tool's stringout of the shot's turnover, when one was
    written (OQ-38, reopened 2026-09-25). It was empty while Ben's was the only one.
    """
    plate = _main_plate(rows)
    reference = _delivered(plate, "ref_mp4", "HD") if plate is not None else None
    audio = _delivered(plate, "audio") if plate is not None else None
    cells = [""] * len(TRACKER_HEADERS)
    cells[0] = "FALSE"
    cells[2] = shot_code
    cells[3] = shot_code
    cells[4] = reference.name if reference is not None else ""
    # The HDRI's pre-render mp4 (user, 2026-10-30: "name the mp4 in the HDRI column"), since the
    # EXR is Ben's to deliver by hand; a batch from before then names the EXR the tool copied.
    # CAM Data stays the studio's column. An LDRI has no column: the HDRI cell is left empty,
    # which says there is no HDRI (user, 2026-10-08).
    hdri = next(
        (
            item
            for kind in ("hdri_ref", "hdri")
            for row in rows
            if not qc.is_ldri(row) and (item := _delivered(row, kind)) is not None
        ),
        None,
    )
    cells[5] = hdri.name if hdri is not None else ""
    cells[7] = _plate_marks(plate)
    cells[8] = TRACKER_FPS
    cells[9] = _TICK if audio is not None else ""
    cells[34] = stringout
    return cells


def tracker_rows(batch: Batch) -> list[list[str]]:
    """One line per shot code that delivered anything, in the order the batch lists them."""
    shots: dict[str, list[ShotRow]] = {}
    for row in batch.rows:
        # An Avid reference is delivered but never on the sheet (user, 2026-10-22); nor is a
        # measurement or a recon, which have no column on it.
        if row.shot_code and _landed(row) and not (row.identity is not None and row.identity.is_as_is):
            shots.setdefault(row.shot_code, []).append(row)
    written = {t.turnover_id: t.stringout.name for t in batch.turnovers if t.stringout is not None}
    return [tracker_row(code, rows, written.get(rows[0].turnover_id, "")) for code, rows in shots.items()]


def write_shot_tracker(batch: Batch, path: Path) -> Path:
    """Write the rows to paste into the studio tracker, one per shot code that landed."""
    book = Workbook()
    book.remove(book.active)
    sheet = _sheet(book, "Shots", TRACKER_HEADERS)
    plates_column = TRACKER_HEADERS.index("PLATES") + 1
    for cells in tracker_rows(batch):
        _append(sheet, cells)
        # The plate marks are two lines in one cell, as they are in the real sheet.
        sheet.cell(row=sheet.max_row, column=plates_column).alignment = Alignment(
            wrap_text=True, vertical="top"
        )
    return _save(book, path)


def _save(book: Workbook, path: Path) -> Path:
    """Atomic, like every deliverable: a crash mid-save must not leave a finished-looking file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".part")
    try:
        book.save(temp)
    except OSError:
        temp.unlink(missing_ok=True)
        raise
    atomic.replace(temp, path)
    return path
