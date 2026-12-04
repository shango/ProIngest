"""core/assistant/inspect.py: a frame Ben exports, compared with ProIngest's (plan 6.8).

A one-shot fixture turnover, its plate rendered for real, then frames standing in for what
Resolve exports: ProIngest's own frame, a brighter copy, one with less contrast, another
picture, an 8-bit PNG, and a file nothing places.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import numpy as np
import numpy.typing as npt
import OpenEXR
import PyOpenColorIO as ocio
import pytest

from proingest.core import clf, color, colorfacts, exr, frames, planner, render, scan
from proingest.core.assistant import inspect, tools
from proingest.core.models import Batch, ShotRow
from tests.fixtures import media as fixtures

FOLDER = "turnover170_10_22_26_tester"
FRAMES = 3
FFMPEG_RAW = ["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24"]


def texture(width: int, height: int, offset: int) -> npt.NDArray[np.float16]:
    """ACEScct code values with range in them: a ramp, gray on top and colored below."""
    ramp = np.linspace(0.25, 0.6, width, dtype=np.float32)[None, :, None]
    pixels = np.repeat(np.repeat(ramp, height, axis=0), 3, axis=2)
    below = np.zeros_like(pixels)
    below[height // 2 :, : width // 2] = (0.06, -0.03, -0.03)
    below[height // 2 :, width // 2 :] = (-0.03, -0.03, 0.06)
    return (pixels + below + offset * 0.002).astype(np.float16)


@pytest.fixture(scope="module")
def delivered(tmp_path_factory: pytest.TempPathFactory) -> tuple[Batch, ShotRow]:
    base = tmp_path_factory.mktemp("inspect")
    root = fixtures.make_turnover(base / FOLDER, shots=1, frames=FRAMES)
    for index, frame in enumerate(sorted((root / "media").glob("*.exr"))):
        header = dict(OpenEXR.File(str(frame)).header())
        width, height = fixtures.SMALL
        OpenEXR.File(
            {key: header[key] for key in ("timeCode", "framesPerSecond") if key in header},
            {"RGB": texture(width, height, index)},
        ).write(str(frame))
    turnover, rows = scan.scan_turnover(root, "t1", scan.ScanSettings(rules=fixtures.SMALL_RULES))
    (row,) = rows
    plan = planner.plan_row(row, base / "delivery", 1, shot_color=clf.shot_color(row))
    job = next(job for job in plan.jobs if job.kind == "raw_dir")
    row.deliverables = [render.render_job(job)]
    return Batch(name="test", turnovers=[turnover], rows=rows), row


@pytest.fixture
def ws(delivered: tuple[Batch, ShotRow]) -> tools.Workspace:
    return tools.Workspace(delivered[0])


def ours(row: ShotRow, frame: int = 1001) -> Path:
    (plate,) = row.deliverables
    return plate.path / f"{plate.name}.{frame}.exr"


def write_exr(path: Path, pixels: npt.NDArray[np.floating]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    OpenEXR.File({}, {"RGB": pixels.astype(np.float16)}).write(str(path))
    return path


def read(path: Path) -> npt.NDArray[np.float32]:
    return exr.read_pixels(path)[..., :3].astype(np.float32)


def test_proingest_s_own_frame_is_the_same_picture(
    ws: tools.Workspace, delivered: tuple[Batch, ShotRow], tmp_path: Path
) -> None:
    _, row = delivered
    copy = shutil.copy(ours(row, 1002), tmp_path / "export.exr")
    text = inspect.inspect_frame(ws, "MELT0001", str(copy))
    assert "frame 1002 (its timecode is ProIngest's frame number)" in text
    assert "The same picture as ProIngest's" in text


def test_a_brighter_frame_is_a_level_difference(
    ws: tools.Workspace, delivered: tuple[Batch, ShotRow], tmp_path: Path
) -> None:
    _, row = delivered
    shot_color = clf.shot_color(row)
    brighter = colorfacts.display_to_log(read(ours(row)), shot_color) + 0.3 / colorfacts.STOPS_PER_UNIT
    color.apply(
        brighter,
        color.processor(
            ocio.DisplayViewTransform(src="ACEScct", display=shot_color.display, view=shot_color.view)
        ),
    )
    path = write_exr(tmp_path / "MELT0001_pl01_1001.exr", brighter)
    text = inspect.inspect_frame(ws, "MELT0001", str(path))
    assert "frame 1001 (the frame number in its name)" in text
    assert "A level difference only: Resolve's frame is about" in text and "brighter" in text


def test_a_flatter_frame_is_a_different_grade_measured_against_the_clip(
    ws: tools.Workspace, delivered: tuple[Batch, ShotRow], tmp_path: Path
) -> None:
    _, row = delivered
    pixels = read(ours(row))
    path = write_exr(tmp_path / "MELT0001_pl01_1001.exr", 0.5 + 0.6 * (pixels - 0.5))
    text = inspect.inspect_frame(ws, "MELT0001", str(path))
    assert "A different grade: Resolve's frame has about" in text and "less contrast" in text
    assert "Against the clip ungraded, the grade files (what ProIngest applies)" in text
    assert "Against the clip ungraded, Resolve's frame" in text


def test_another_picture_is_said_to_be_one(
    ws: tools.Workspace, delivered: tuple[Batch, ShotRow], tmp_path: Path
) -> None:
    _, row = delivered
    noise = np.random.default_rng(3).random(read(ours(row)).shape)
    path = write_exr(tmp_path / "MELT0001_pl01_1001.exr", noise)
    assert "Not the same picture" in inspect.inspect_frame(ws, "MELT0001", str(path))


def test_an_8_bit_png_is_read_through_ffmpeg(
    ws: tools.Workspace, delivered: tuple[Batch, ShotRow], tmp_path: Path
) -> None:
    _, row = delivered
    pixels = read(ours(row))
    height, width, _ = pixels.shape
    png = tmp_path / "MELT0001_pl01_1001.png"
    rgb = (np.clip(pixels, 0, 1) * 255 + 0.5).astype(np.uint8).tobytes()
    subprocess.run(
        [*FFMPEG_RAW, "-s", f"{width}x{height}", "-i", "-", str(png)],
        input=rgb,
        check=True,
    )
    assert "The same picture as ProIngest's" in inspect.inspect_frame(ws, "MELT0001", str(png))


def test_a_file_nothing_places_asks_which_frame(
    ws: tools.Workspace, delivered: tuple[Batch, ShotRow], tmp_path: Path
) -> None:
    _, row = delivered
    path = write_exr(tmp_path / "export.exr", read(ours(row)))
    assert "cannot tell which frame export.exr is" in inspect.inspect_frame(ws, "MELT0001", str(path))


def test_the_timeline_timecode_in_a_still_s_name_places_it(delivered: tuple[Batch, ShotRow]) -> None:
    """turnover170's still was named for the timeline: SHOT3008_01_00_24_09.png."""
    _, row = delivered
    assert row.approved is not None and row.current is not None
    timecode = frames.frames_to_timecode(row.record_in + 1, 24.0).replace(":", "_")
    placed = inspect._place([row], Path(f"SHOT_{timecode}.png"), None)
    assert not isinstance(placed, str)
    expected = 1001 + row.approved.in_frame + 1 - (row.delivered_range or row.current).in_frame
    assert placed[1:] == (expected, "the timeline timecode in its name")


def test_what_it_cannot_do_it_says(ws: tools.Workspace, tmp_path: Path) -> None:
    assert (
        inspect.inspect_frame(ws, "NOPE0001", "x.exr") == "No clip or shot called NOPE0001 is in the batch."
    )
    assert "There is no file called nothere.exr" in inspect.inspect_frame(ws, "MELT0001", "nothere.exr")
    (tmp_path / "notes.txt").write_text("x")
    assert "is not a still ProIngest can read" in inspect.inspect_frame(
        ws, "MELT0001", str(tmp_path / "notes.txt")
    )
