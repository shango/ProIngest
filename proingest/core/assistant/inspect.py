"""`inspect_frame`: a frame Ben exported from Resolve, compared with ProIngest's (plan 6.8).

The last resort for a color question that `color` and `deliverables` leave open. It runs
only on a file Ben names, and only reads. The frame is placed from the EXR's timecode (the
source timecode, as a Resolve render writes it), else a timeline timecode or a frame number
in the file's name; compared with ProIngest's delivered EXR of that frame, both reduced to
the same small grid; and, when the clip can be decoded, both are measured against the clip
ungraded, which says whose grade differs from the grade files.
"""

from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import numpy.typing as npt
import PyOpenColorIO as ocio

from proingest.core import clf, colorfacts, exr, ffmpeg, frames, naming, planner, render
from proingest.core.assistant.tools import Workspace, find_rows
from proingest.core.models import Deliverable, ShotRow

SAME = 2 / 255
"""Mean difference in display code values under which two frames are the same picture.
Assumed (OQ-122): 8-bit rounding and EXR half precision come to well under it."""

SAME_PICTURE = 0.9
"""Luma correlation under which two frames are not the same picture at all."""

GRID_WIDTH = 960
"""Both frames are averaged down to this width before comparing: half HD, enough to
measure, and a 4K and an HD export of one frame then line up pixel for pixel."""

ASPECT_TOLERANCE = 0.01

READABLE = frozenset({".exr", ".png", ".tif", ".tiff", ".jpg", ".jpeg", ".dpx"})
"""What Resolve's still export and a one-frame render write (manual p. 3406)."""

FPS = 24.0
"""The project rate, asserted (CLAUDE.md): timecode is counted at 24."""

_NUMBER = re.compile(r"[._](\d{3,7})$")
_TIMECODE = re.compile(r"(\d\d)_(\d\d)_(\d\d)_(\d\d)$")
"""A frame number (`_1006`, `.1006`) or a timeline timecode (`_01_00_24_09`) ending a name."""

_READ_ERRORS = (RuntimeError, OSError, ValueError, ocio.Exception)


def inspect_frame(ws: Workspace, shot: str, file: str) -> str:
    """Ben's exported frame against ProIngest's, in words. See the module docstring."""
    rows = find_rows(ws.batch, shot)
    if not rows:
        return f"No clip or shot called {shot} is in the batch."
    plates = [row for row in rows if _plate(row) is not None]
    if not plates:
        return f"ProIngest has not delivered a plate for {shot} yet, so there is nothing to compare with."
    path = _locate(ws, file)
    if path is None:
        return f"There is no file called {file} where ProIngest can see it. Ask Ben for its full path."
    if path.suffix.lower() not in READABLE:
        return f"{path.name} is not a still ProIngest can read: it reads EXR, PNG, TIFF, JPEG and DPX."
    try:
        theirs, timecode = _read(path)
    except _READ_ERRORS as exc:
        return f"{path.name} cannot be read: {exc}"
    placed = _place(plates, path, timecode)
    if isinstance(placed, str):
        return placed
    row, frame, how = placed
    deliverable = _plate(row)
    assert deliverable is not None
    ours_path = deliverable.path / naming.frame_in_sequence(deliverable.name, frame)
    if not ours_path.is_file():
        return f"ProIngest's frame {frame} of {deliverable.name} is not on disk at {ours_path}."
    ours = np.ascontiguousarray(exr.read_pixels(ours_path)[..., :3], dtype=np.float32)
    lines = [
        f"{path.name} is {row.shot_code or row.clip_name} frame {frame} ({how}); "
        f"ProIngest's is {ours_path.name}."
    ]
    lines += _compare(theirs, ours, row, deliverable, frame, ws.show_pattern)
    return "\n".join(lines)


def _plate(row: ShotRow) -> Deliverable | None:
    """The row's delivered plate, the frames there are to compare with: the first, the 4K."""
    return next((d for d in row.deliverables if d.kind == "raw_dir" and d.status in ("done", "exists")), None)


def _locate(ws: Workspace, file: str) -> Path | None:
    """The file as given, else by name in a turnover folder (one walk: a slow mount)."""
    given = Path(file).expanduser()
    if given.is_absolute():
        return given if given.is_file() else None
    for turnover in ws.batch.turnovers:
        direct = turnover.folder / given
        if direct.is_file():
            return direct
        found = next((p for p in turnover.folder.rglob(given.name) if p.is_file()), None)
        if found is not None:
            return found
    return None


def _read(path: Path) -> tuple[npt.NDArray[np.float32], int | None]:
    """Display code values as float RGB, and the EXR's timecode in frames when it has one."""
    if path.suffix.lower() == ".exr":
        pixels = exr.read_pixels(path)[..., :3]
        return np.ascontiguousarray(pixels, dtype=np.float32), exr.start_timecode_frames(path, FPS)
    stream = next(s for s in ffmpeg.probe_raw(path)["streams"] if s.get("codec_type") == "video")
    size = (int(stream["width"]), int(stream["height"]))
    decoded = ffmpeg.decode_frames(str(path), size, 0, 0, color_range="pc")
    try:
        pixels = next(decoded)
    finally:
        decoded.close()
    return pixels, None


def _place(rows: list[ShotRow], path: Path, timecode: int | None) -> tuple[ShotRow, int, str] | str:
    """Which plate and which of its output frames the file is, and how that was found."""
    stem = path.stem
    candidates: list[tuple[ShotRow, int, str]] = []
    named_tc = _TIMECODE.search(stem)
    named_number = _NUMBER.search(stem)
    for row in rows:
        span = row.delivered_range or row.current
        media = row.media
        if span is None or media is None:
            continue
        last = naming.FIRST_OUTPUT_FRAME + frames.duration(span.in_frame, span.out_frame) - 1

        def output(source: int, in_frame: int = span.in_frame, end: int = last) -> int | None:
            frame = naming.FIRST_OUTPUT_FRAME + source - in_frame
            return frame if naming.FIRST_OUTPUT_FRAME <= frame <= end else None

        if timecode is not None:
            if media.start_timecode is not None:
                frame = output(media.start_frame + timecode - media.start_timecode)
                if frame is not None:
                    candidates.append(
                        (row, frame, f"its timecode {frames.frames_to_timecode(timecode, FPS)}")
                    )
                    continue
            if naming.FIRST_OUTPUT_FRAME <= timecode <= last:
                candidates.append((row, timecode, "its timecode is ProIngest's frame number"))
                continue
        if named_tc and row.approved is not None and row.record_in <= _named(named_tc) < row.record_out:
            frame = output(row.approved.in_frame + _named(named_tc) - row.record_in)
            if frame is not None:
                candidates.append((row, frame, "the timeline timecode in its name"))
                continue
        if named_number and naming.FIRST_OUTPUT_FRAME <= int(named_number.group(1)) <= last:
            candidates.append((row, int(named_number.group(1)), "the frame number in its name"))
    if len(candidates) == 1:
        return candidates[0]
    if candidates:
        which = ", ".join(row.csv_shot_type or row.clip_name for row, _, _ in candidates)
        return f"{path.name} could be more than one plate ({which}). Ask Ben which plate he exported."
    return (
        f"ProIngest cannot tell which frame {path.name} is: no timecode it can place and no frame "
        "number in its name. Ask Ben which frame of which plate he exported."
    )


def _named(match: re.Match[str]) -> int:
    return frames.timecode_to_frames(":".join(match.groups()), FPS)


def _compare(
    theirs: npt.NDArray[np.float32],
    ours: npt.NDArray[np.float32],
    row: ShotRow,
    deliverable: Deliverable,
    frame: int,
    show_pattern: str,
) -> list[str]:
    if not _same_shape(theirs, ours):
        return [
            f"Not the same framing: Resolve's frame is {theirs.shape[1]}x{theirs.shape[0]}, ProIngest's "
            f"{ours.shape[1]}x{ours.shape[0]}, a different shape. Ask Ben to export at the plate's size."
        ]
    size = _grid_size(ours)
    theirs_grid, ours_grid = _grid(theirs, size), _grid(ours, size)
    difference = theirs_grid - ours_grid
    if _correlation(theirs_grid, ours_grid) < SAME_PICTURE:
        return [
            "Not the same picture: the two frames barely line up, so it is a different frame, clip or "
            "framing. Ask Ben which frame he exported."
        ]
    mean_abs = float(np.abs(difference).mean())
    if mean_abs <= SAME:
        return [
            f"The same picture as ProIngest's (within {mean_abs * 255:.1f}/255): "
            "ProIngest delivered what Resolve shows."
        ]
    shot_color = clf.shot_color(row)
    mean = float(difference.mean()) * 255
    try:
        ours_log = colorfacts.display_to_log(ours_grid, shot_color)
        theirs_log = colorfacts.display_to_log(theirs_grid, shot_color)
    except _READ_ERRORS as exc:
        return [
            f"Different from ProIngest's by {mean_abs * 255:.0f}/255 on average; "
            f"the grade cannot be compared: {exc}"
        ]
    effect = colorfacts.frame_effect(ours_log, theirs_log)
    level = f"{abs(mean):.0f}/255 {'brighter' if mean > 0 else 'darker'} on average"
    if effect is None:
        return [f"Different from ProIngest's, {level}; the frame is too flat to say more."]
    words = colorfacts.comparison_words(effect, "ProIngest's")
    level_only = (
        abs(effect.contrast - 1) * 100 < colorfacts.CONTRAST_STEP
        and abs(effect.warmth) < colorfacts.SHIFT_STEPS[0]
        and abs(effect.tint) < colorfacts.SHIFT_STEPS[0]
    )
    lines = [
        f"{'A level difference only' if level_only else 'A different grade'}: "
        f"Resolve's frame {words} ({level})."
    ]
    return lines + _against_source(row, deliverable, frame, show_pattern, shot_color, theirs_log, size)


def _against_source(
    row: ShotRow,
    deliverable: Deliverable,
    frame: int,
    show_pattern: str,
    shot_color: clf.ShotColor,
    theirs_log: npt.NDArray[np.float32],
    size: tuple[int, int],
) -> list[str]:
    """Both grades measured against the clip ungraded: which one is not the grade files'."""
    if not shot_color.graded:
        return []
    # Planned again only for its source facts (where, which frames, how to decode): the
    # destination is not used, so any root does.
    plan = planner.plan_row(row, deliverable.path.parent, deliverable.version, show_pattern, shot_color)
    job = next((job for job in plan.jobs if job.name == deliverable.name), None)
    if job is None:
        return []
    try:
        source = render.source_frame(job, frame)
    except _READ_ERRORS as exc:
        return [f"The clip itself could not be read ({exc}), so the grades are not measured against it."]
    if not _same_shape(source, theirs_log):
        return []
    source_grid = np.ascontiguousarray(_grid(np.ascontiguousarray(source[..., :3]), size))
    ungraded = colorfacts.source_to_log(source_grid, shot_color, graded=False)
    files = colorfacts.frame_effect(ungraded, colorfacts.source_to_log(source_grid, shot_color, graded=True))
    resolve = colorfacts.frame_effect(ungraded, theirs_log)
    if files is None or resolve is None:
        return []
    return [
        "Against the clip ungraded, the grade files (what ProIngest applies) "
        f"{colorfacts.effect_words(files)}.",
        f"Against the clip ungraded, Resolve's frame {colorfacts.effect_words(resolve)}.",
    ]


def _same_shape(a: npt.NDArray[np.float32], b: npt.NDArray[np.float32]) -> bool:
    """Whether two frames have the same shape, whatever their size."""
    aspect_a = int(a.shape[1]) / int(a.shape[0])
    aspect_b = int(b.shape[1]) / int(b.shape[0])
    return abs(aspect_a - aspect_b) <= ASPECT_TOLERANCE * aspect_b


def _grid_size(pixels: npt.NDArray[np.float32]) -> tuple[int, int]:
    width = min(GRID_WIDTH, pixels.shape[1])
    return width, max(1, round(width * pixels.shape[0] / pixels.shape[1]))


def _grid(pixels: npt.NDArray[np.float32], size: tuple[int, int]) -> npt.NDArray[np.float32]:
    """The frame averaged down to `size` (width, height), block by block."""
    width, height = size
    rows = np.linspace(0, pixels.shape[0], height + 1).astype(int)
    cols = np.linspace(0, pixels.shape[1], width + 1).astype(int)
    summed = np.add.reduceat(np.add.reduceat(pixels.astype(np.float64), rows[:-1], axis=0), cols[:-1], axis=1)
    counts = np.diff(rows)[:, None, None] * np.diff(cols)[None, :, None]
    return np.ascontiguousarray(summed / counts, dtype=np.float32)


def _correlation(a: npt.NDArray[np.float32], b: npt.NDArray[np.float32]) -> float:
    luma = np.asarray(colorfacts.LUMA)
    x, y = (a.reshape(-1, 3) @ luma), (b.reshape(-1, 3) @ luma)
    if x.std() == 0 or y.std() == 0:
        return 1.0 if np.allclose(x, y, atol=SAME) else 0.0
    return float(np.corrcoef(x, y)[0, 1])
