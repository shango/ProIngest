"""The read tools: what Ask may look at, each answer short text (plan 6.2).

Every tool reads what ProIngest already has: the batch's QC results and deliverables,
the turnover folder (listed once per conversation, CLAUDE.md: a slow mount), the CSV as
the Handover tab reads it, the EDL as the scan reads it, the grade the scan resolved, the
media the scan probed, and the log. None of them writes anything. A tool that cannot
answer says so in words, which the model reads like any other result (`loop.py`).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from proingest.core import clf, colorfacts, frames, logsetup, metacsv, naming
from proingest.core.assistant import knowledge, manual
from proingest.core.assistant.loop import Tool
from proingest.core.models import Batch, MediaInfo, QCResult, ShotRow, Turnover

LINE_LIMIT = 60
"""Lines in one answer before the rest is counted rather than shown."""

SKIPPED_FOLDERS = frozenset({"proxy"})
"""The scan passes these over (`media.py`), so the listing says so rather than lists them."""


@dataclass
class Workspace:
    """What the tools read: the batch open in the window, and where the log is."""

    batch: Batch
    log_dir: Path | None = None
    docs_root: Path = knowledge.DOCS_DIR
    show_pattern: str = naming.DEFAULT_SHOW_PATTERN
    manual: Path | None = None
    """The Resolve manual's index (`manual.py`); `resolve_manual` is offered only when it exists."""

    listings: dict[Path, str] = field(default_factory=dict)
    """`folder()`'s answers, kept for the conversation: a Drive folder is listed once."""


def _cap(lines: list[str], limit: int = LINE_LIMIT) -> str:
    if len(lines) > limit:
        lines = [*lines[:limit], f"... and {len(lines) - limit} more"]
    return "\n".join(lines)


def _same(a: str, b: str) -> bool:
    return a.strip().casefold() == b.strip().casefold()


def find_turnover(batch: Batch, name: str) -> Turnover | None:
    """A turnover by its folder name, its ID, or its number (`161`, `turnover161`)."""
    for turnover in batch.turnovers:
        if _same(turnover.folder.name, name) or _same(turnover.turnover_id, name):
            return turnover
    digits = "".join(ch for ch in name if ch.isdigit())
    matches = [t for t in batch.turnovers if digits and t.number is not None and t.number == int(digits)]
    return matches[0] if len(matches) == 1 else None


def find_rows(batch: Batch, shot: str) -> list[ShotRow]:
    """Rows by shot code, clip name, or clip name without its extension."""
    return [
        row
        for row in batch.rows
        if _same(row.shot_code or "", shot)
        or _same(row.clip_name, shot)
        or _same(Path(row.clip_name).stem, shot)
    ]


def _turnover_of(batch: Batch, row: ShotRow) -> Turnover | None:
    return next((t for t in batch.turnovers if t.turnover_id == row.turnover_id), None)


def _label(row: ShotRow) -> str:
    return f"{row.shot_code} ({row.clip_name})" if row.shot_code else row.clip_name


def _result(result: QCResult) -> str:
    return f"{result.severity} {result.rule_id}: {result.message}"


def batch_summary(batch: Batch) -> str:
    """For the system prompt: each turnover, its clips, and how many are held back."""
    if not batch.turnovers:
        return "No turnover is scanned yet."
    lines = []
    for turnover in batch.turnovers:
        rows = batch.rows_for(turnover.turnover_id)
        held = sum(1 for row in rows if any(result.holds for result in row.qc))
        failed = sum(1 for row in rows for d in row.deliverables if d.status == "failed")
        line = f"- {turnover.folder.name}: {len(rows)} clips, {held} held back"
        if failed:
            line += f", {failed} files failed in the last run"
        if any(result.holds for result in turnover.qc):
            line += ", the turnover itself has a problem"
        lines.append(line)
    return "\n".join(lines)


def findings(ws: Workspace, turnover: str = "", shot: str = "") -> str:
    """What ProIngest found, in the Issues dock's order: the batch, each turnover, its clips."""
    batch = ws.batch
    lines = [f"batch: {_result(r)}" for r in batch.qc] if not (turnover or shot) else []
    for t in batch.turnovers:
        if turnover and find_turnover(batch, turnover) is not t:
            continue
        if not shot:
            lines += [f"{t.folder.name}: {_result(r)}" for r in t.qc]
        rows = find_rows(batch, shot) if shot else batch.rows_for(t.turnover_id)
        for row in rows:
            if row.turnover_id != t.turnover_id:
                continue
            results = row.qc + [r for d in row.deliverables for r in d.qc]
            lines += [f"{t.folder.name} / {_label(row)}: {_result(r)}" for r in results]
    if not lines:
        if shot and not find_rows(batch, shot):
            return f"No clip or shot called {shot} is in the batch."
        return "Nothing was found wrong."
    return _cap(lines)


def deliverables(ws: Workspace, shot: str) -> str:
    rows = find_rows(ws.batch, shot)
    if not rows:
        return f"No clip or shot called {shot} is in the batch."
    lines = []
    for row in rows:
        lines.append(f"{_label(row)}:" + (" skipped" if row.skipped else ""))
        if not row.deliverables:
            lines.append("  nothing planned")
        for d in row.deliverables:
            rules = ", ".join(sorted({r.rule_id for r in d.qc if r.severity != "info"}))
            lines.append(f"  {d.name}: {d.status}" + (f" ({rules})" if rules else ""))
            if d.picture is not None:
                lines.append(f"    {colorfacts.picture_words(d.picture)}")
    return _cap(lines)


def folder(ws: Workspace, turnover: str) -> str:
    """The turnover folder, listed once per conversation."""
    found = find_turnover(ws.batch, turnover)
    if found is None:
        return f"No turnover called {turnover} is in the batch."
    if found.folder not in ws.listings:
        ws.listings[found.folder] = _list_folder(found.folder)
    return ws.listings[found.folder]


def _list_folder(root: Path) -> str:
    lines: list[str] = []
    try:
        for path in sorted(root.rglob("*")):
            relative = path.relative_to(root)
            if any(part.lower() in SKIPPED_FOLDERS for part in relative.parts[:-1]):
                continue
            if path.is_dir():
                note = " (never searched for media)" if path.name.lower() in SKIPPED_FOLDERS else ""
                lines.append(f"{relative}/{note}")
            else:
                lines.append(f"{relative}  {path.stat().st_size / 1e6:.1f} MB")
    except OSError as exc:
        return f"The folder {root} cannot be read: {exc}"
    return f"{root.name}/\n" + _cap(lines, 150) if lines else f"{root.name}/ is empty."


def csv_row(ws: Workspace, turnover: str, clip: str) -> str:
    """The CSV's cells for one clip, the empty ones left out."""
    found = find_turnover(ws.batch, turnover)
    if found is None or found.csv_path is None:
        return f"No metadata CSV is known for {turnover}."
    try:
        header, rows = metacsv.table(found.csv_path)
    except metacsv.MetaCsvError as exc:
        return f"{found.csv_path.name} cannot be read: {exc}"
    try:
        name_column = header.index("File Name")
    except ValueError:
        return f"{found.csv_path.name} has no File Name column."
    matching = [r for r in rows if _same(r[name_column], clip) or _same(Path(r[name_column]).stem, clip)]
    if not matching:
        return f"{found.csv_path.name} has no row whose File Name is {clip}."
    blocks = []
    for number, cells in enumerate(matching, 1):
        filled = [f"  {column}: {value}" for column, value in zip(header, cells, strict=True) if value]
        blocks.append(f"row {number} of {len(matching)}:\n" + "\n".join(filled))
    return f"{found.csv_path.name}\n" + "\n".join(blocks)


def edl_events(ws: Workspace, turnover: str) -> str:
    found = find_turnover(ws.batch, turnover)
    if found is None or found.edl_path is None:
        return f"No EDL is known for {turnover}."
    rate = ws.batch.project_rate
    try:
        events = clf.read_final_edl(found.edl_path, rate)
    except (clf.ColorSessionError, OSError) as exc:
        return f"{found.edl_path.name} cannot be read: {exc}"
    fps = rate.as_float()

    def tc(frame: int) -> str:
        return frames.frames_to_timecode(frame, fps)

    lines = [f"{found.edl_path.name}: {len(events)} events"]
    for e in events:
        speed = f" speed {e.speed:g}" if e.speed is not None else ""
        lines.append(
            f"{e.event_id} {e.clip_name or '(no clip name)'} source {tc(e.source_in)}-{tc(e.source_out)} "
            f"record {tc(e.record_in)}-{tc(e.record_out)}{speed}"
        )
    return _cap(lines)


def color(ws: Workspace, clip: str) -> str:
    """The grade the scan read from the clip's AMF."""
    rows = find_rows(ws.batch, clip)
    if not rows:
        return f"No clip or shot called {clip} is in the batch."
    lines = []
    for row in rows:
        grade = row.grade
        if grade is None:
            lines.append(f"{_label(row)}: no AMF was read for this clip")
            continue
        looks = ", ".join(look.label for look in grade.looks) or "none"
        lines += [
            f"{_label(row)}:",
            f"  AMF: {grade.amf.name}" + (f" (preset {grade.preset})" if grade.preset else ""),
            f"  camera (input transform): {grade.input_transform or 'none named'}",
            f"  grade, in order: {looks}",
            f"  the grade is {colorfacts.grade_shape(grade.looks)}",
            f"  output: {grade.display or '?'} / {grade.view or '?'}",
        ]
        if grade.effect is not None:
            does = colorfacts.effect_words(grade.effect)
            lines.append(f"  what the grade files do, measured on gray: {does}")
    return _cap(lines)


def probe(ws: Workspace, file: str) -> str:
    """What the scan learned about a media file, from its cache: no file is opened."""
    for row in ws.batch.rows:
        for media in (row.media, row.hdri_render):
            if media is not None and (_same(media.path.name, file) or _same(str(media.path), file)):
                return _describe(media)
    return f"ProIngest has not read a media file called {file}. Check the name with folder()."


def _describe(media: MediaInfo) -> str:
    fps = media.rate.as_float()
    start = (
        frames.frames_to_timecode(media.start_timecode, fps) if media.start_timecode is not None else "none"
    )
    lines = [
        media.path.name,
        f"  {media.codec} {media.pixel_format}, {media.width}x{media.height}, {fps:g} fps",
        f"  {media.frame_count} frames, starts at timecode {start}",
        f"  audio: {media.audio_channels} channels" if media.has_audio else "  no audio",
    ]
    if media.color_transfer or media.color_space:
        lines.append(f"  tagged: {media.color_space or '?'} / {media.color_transfer or '?'}")
    return "\n".join(lines)


RUN_MARKERS = ("failed post-render QC", "Run finished", "QC summary")


def run_log(ws: Workspace) -> str:
    """The last run's story from the log: what failed, why, and how it ended."""
    if ws.log_dir is None:
        return "The log is not available."
    records = [row for path in logsetup.log_files(ws.log_dir) for row in logsetup.log_rows(path)]
    starts = [i for i, row in enumerate(records) if row[3].startswith("Run started")]
    if not starts:
        return "The log has no run in it."
    run = records[starts[-1] :]
    failed_names = {
        row[3].split(" failed post-render QC")[0] for row in run if "failed post-render QC" in row[3]
    }
    lines = [f"{run[0][0]} {run[0][3]}"]
    for time, level, _source, message, _file in run[1:]:
        keep = level in ("WARNING", "ERROR", "CRITICAL") or any(m in message for m in RUN_MARKERS)
        if message.startswith("running:") and any(name in message for name in failed_names):
            keep, message = True, message[:400]
        if keep:
            lines.append(f"{time} {level} {message.splitlines()[0]}")
    return _cap(lines, 80)


def read_tools(ws: Workspace) -> list[Tool]:
    """The read tools for one conversation over `ws`."""
    from proingest.core.assistant import inspect  # it reads rows through this module

    def bind(function: Callable[..., str]) -> Callable[..., str]:
        return lambda **kwargs: function(ws, **kwargs)

    text = {"type": "string"}
    tools = [
        Tool(
            "findings",
            "What ProIngest found wrong, for the batch, a turnover or one shot. "
            "Each line: where, level, rule, ProIngest's message.",
            {
                "turnover": {**text, "description": "a turnover folder name or number; empty for all"},
                "shot": {**text, "description": "a shot code or clip name; empty for all"},
            },
            bind(findings),
        ),
        Tool(
            "fix_notes",
            "How to fix a rule, from ProIngest's notes, with Resolve's menu paths and pages. "
            "Takes a rule ID like QC-012, a shared step R1 to R8, or NO_PLATE.",
            {"rule_id": text},
            lambda rule_id: knowledge.fix_notes(rule_id, ws.docs_root),
            ("rule_id",),
        ),
        Tool(
            "docs",
            "Search ProIngest's user guide, workflow and notes for a question in plain words.",
            {"query": text},
            lambda query: knowledge.search_docs(query, ws.docs_root),
            ("query",),
        ),
        Tool(
            "deliverables",
            "Each file ProIngest plans for a shot, its status, the rules it failed, and for a "
            "delivered plate its first frame's brightness, color and clipping.",
            {"shot": text},
            bind(deliverables),
            ("shot",),
        ),
        Tool(
            "folder",
            "Every file in a turnover folder with its size.",
            {"turnover": text},
            bind(folder),
            ("turnover",),
        ),
        Tool(
            "csv_row",
            "The metadata CSV's filled-in cells for one clip, found by its File Name.",
            {"turnover": text, "clip": text},
            bind(csv_row),
            ("turnover", "clip"),
        ),
        Tool(
            "edl_events",
            "The EDL's events: clip, source and record timecodes.",
            {"turnover": text},
            bind(edl_events),
            ("turnover",),
        ),
        Tool(
            "color",
            "A clip's color as its AMF gives it: the camera, the grade files in order, what the "
            "grade does in words (contrast, brightness, warm or cool), the output.",
            {"clip": text},
            bind(color),
            ("clip",),
        ),
        Tool(
            "probe",
            "What ProIngest read from a media file: format, size, rate, frames, timecode.",
            {"file": text},
            bind(probe),
            ("file",),
        ),
        Tool("run_log", "The last run from the log: what failed, why, and how it ended.", {}, bind(run_log)),
        Tool(
            "inspect_frame",
            "Compare a frame Ben exported from Resolve with ProIngest's delivered frame and with the "
            "clip ungraded: the same, a level difference, a different grade and which way, or not the "
            "same picture. Only on a file Ben names, after color and deliverables leave the question open.",
            {"shot": text, "file": {**text, "description": "its full path, or its name in the turnover"}},
            lambda shot, file: inspect.inspect_frame(ws, shot, file),
            ("shot", "file"),
        ),
    ]
    index = ws.manual
    if index is not None and index.is_file():
        tools.insert(
            3,
            Tool(
                "resolve_manual",
                "Search the DaVinci Resolve manual, in Resolve's own words (Metadata Editor, Render "
                "Queue, Clip Attributes). Each passage starts with its page: cite it as manual page N.",
                {"query": text},
                lambda query: manual.search_manual(query, index),
                ("query",),
            ),
        )
    return tools
