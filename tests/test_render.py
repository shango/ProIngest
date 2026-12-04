"""Executing one job.

The invariant every test here circles is atomicity: after `render_job` either the
destination exists complete, or it does not exist and no `.part` is left behind. A
half written sequence that looks finished is the failure this module exists to
prevent, so the failure paths get as much attention as the happy ones.

Header assertions are deliberately the same ones QC-103 to QC-105 will make in M4. A
frame is checked against the delivery spec at the point it is written, not only at the
point it is verified.
"""

from __future__ import annotations

import multiprocessing
import pickle
import shutil
import subprocess
import sys
import time
from collections.abc import Callable, Generator
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt
import OpenEXR
import pytest

from proingest.core import atomic, clf, color, colorfacts, exr, ffmpeg, media, naming, qc, render
from proingest.core.models import Batch, Deliverable, FrameRate, GradeLook, QCResult, ShotRow
from proingest.core.planner import DeliverableJob
from tests.fixtures import color as color_fixtures
from tests.fixtures import media as fixtures

FPS = FrameRate(24)
SMALL = fixtures.SMALL
HALF = (SMALL[0] // 2, SMALL[1] // 2)


def sequence_job(
    source: Path,
    destination: Path,
    in_frame: int,
    out_frame: int,
    kind: str = "raw_dir",
    is_sequence: bool = True,
    start_frame: int = 1001,
    res: str | None = None,
    shot_color: clf.ShotColor = color_fixtures.UNGRADED,
) -> DeliverableJob:
    """A picture job pointed at test media, with the source facts a worker needs.

    `res` is left off by default so no resample runs: the fixtures are tiny, and a job
    with a resolution set would scale them to the real 4k or HD numbers.
    """
    job = DeliverableJob(
        kind=kind,  # type: ignore[arg-type]
        source=source,
        destination=destination,
        version=1,
        shot_code="MELT0001",
        elem="pl01",
        in_frame=in_frame,
        out_frame=out_frame,
        source_is_sequence=is_sequence,
        source_size=SMALL,
        rate=FPS,
        source_start_frame=start_frame,
        res=res,  # type: ignore[arg-type]
        shot_color=shot_color,
    )
    return job


def raw_job(tmp_path: Path, count: int = 4, first: int = 1001, **kwargs: object) -> DeliverableJob:
    fixture = fixtures.make_exr_sequence(tmp_path / "src", count=count, first=first)
    destination = tmp_path / "out" / "MELT0001" / "MELT0001_pl01_raw_4k_v01"
    return sequence_job(
        fixture.path_for(first),
        destination,
        first,
        first + count - 1,
        start_frame=first,
        **kwargs,  # type: ignore[arg-type]
    )


def frame_names(directory: Path) -> list[str]:
    return sorted(path.name for path in directory.iterdir())


def ids(results: list[QCResult]) -> list[str]:
    return [result.rule_id for result in results]


class TestRawSequence:
    def test_the_source_stream_is_run_to_its_end(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A decode that finishes checks ffmpeg's exit code; one closed a frame early
        is killed and a late failure is never read."""
        real = render._source_pixels
        ran_to_the_end: list[bool] = []

        def tracked(job: DeliverableJob) -> Generator[npt.NDArray[np.float32], None, None]:
            yield from real(job)
            ran_to_the_end.append(True)

        monkeypatch.setattr(render, "_source_pixels", tracked)
        render.render_job(raw_job(tmp_path, count=2))
        assert ran_to_the_end == [True]

    def test_a_sequence_lands_with_one_frame_per_source_frame(self, tmp_path: Path) -> None:
        job = raw_job(tmp_path, count=4)
        deliverable = render.render_job(job)
        assert job.destination.is_dir()
        assert deliverable.frame_count == 4
        assert frame_names(job.destination) == [
            "MELT0001_pl01_raw_4k_v01.1001.exr",
            "MELT0001_pl01_raw_4k_v01.1002.exr",
            "MELT0001_pl01_raw_4k_v01.1003.exr",
            "MELT0001_pl01_raw_4k_v01.1004.exr",
        ]

    def test_output_numbering_starts_at_1001_whatever_the_source_numbering(self, tmp_path: Path) -> None:
        job = raw_job(tmp_path, count=3, first=5000)
        render.render_job(job)
        assert frame_names(job.destination)[0].endswith(".1001.exr")

    def test_a_sub_range_delivers_only_that_range(self, tmp_path: Path) -> None:
        fixture = fixtures.make_exr_sequence(tmp_path / "src", count=8, first=1001)
        job = sequence_job(
            fixture.path_for(1001),
            tmp_path / "out" / "MELT0001_pl01_raw_4k_v01",
            1003,
            1005,
        )
        deliverable = render.render_job(job)
        assert deliverable.frame_count == 3
        assert len(frame_names(job.destination)) == 3

    def test_every_frame_is_dwaa_half_with_matching_windows(self, tmp_path: Path) -> None:
        """QC-104 and QC-105, asserted where the frame is written."""
        job = raw_job(tmp_path, count=2)
        render.render_job(job)
        for path in sorted(job.destination.iterdir()):
            header = exr.read_header(path)
            assert header.compression == "DWAA_COMPRESSION"
            assert header.windows_match
            assert header.resolution == SMALL

    def test_each_frame_carries_its_own_number_as_timecode(self, tmp_path: Path) -> None:
        """User, 2026-09-25: the camera's timecode stays behind; frame 1001 is 00:00:41:17."""
        job = raw_job(tmp_path, count=3, first=1001)
        render.render_job(job)
        written = sorted(job.destination.iterdir())
        got = [exr.start_timecode_frames(path, 24.0) for path in written]
        assert got == [1001, 1002, 1003]
        assert exr.read_header(written[0]).timecode == "00:00:41:17"

    def test_a_sub_range_still_starts_at_1001(self, tmp_path: Path) -> None:
        """Wherever the In sits in the media, the first delivered frame is 1001."""
        fixture = fixtures.make_exr_sequence(tmp_path / "src", count=8, first=1001)
        job = sequence_job(fixture.path_for(1001), tmp_path / "out" / "MELT0001_pl01_raw_4k_v01", 1004, 1005)
        render.render_job(job)
        first = sorted(job.destination.iterdir())[0]
        assert exr.start_timecode_frames(first, 24.0) == 1001

    def test_every_delivered_frame_states_its_display(self, tmp_path: Path) -> None:
        """User, 2026-11-06: a plate is display referred, and the header says through what."""
        job = raw_job(tmp_path, count=1)
        render.render_job(job)
        with OpenEXR.File(str(job.frame_path(1001))) as handle:
            header = dict(handle.header())
        assert header[exr.COLORSPACE_ATTRIBUTE] == color_fixtures.DISPLAY
        assert header[exr.VIEW_ATTRIBUTE] == color_fixtures.VIEW
        assert exr.is_display_referred(job.frame_path(1001))
        assert exr.GAMMA_ATTRIBUTE not in header, "ungraded, so not lifted"

    def test_a_graded_plate_through_gamma_2_2_says_it_was_lifted(self, tmp_path: Path) -> None:
        """User, 2026-12-01: graded output goes on from gamma 2.2 to 2.35, and the header says so."""
        graded = clf.ShotColor(
            source_encoding=color_fixtures.SOURCE_ENCODING,
            looks=(GradeLook("clf", str(color_fixtures.make_clf(tmp_path / "node.clf"))),),
            display=color.DEFAULT_VIEW[0],
            view=color.DEFAULT_VIEW[1],
        )
        job = raw_job(tmp_path, count=1, shot_color=graded)
        render.render_job(job)
        with OpenEXR.File(str(job.frame_path(1001))) as handle:
            header = dict(handle.header())
        assert header[exr.GAMMA_ATTRIBUTE] == "2.35"

    def test_the_first_frame_is_described_for_ask(self, tmp_path: Path) -> None:
        """ASSISTANT_PLAN 6.8: frame 1001's levels, color and clipping, from what was written,
        carried back from the worker on the Deliverable as its checksums are."""
        job = raw_job(tmp_path, count=2)
        deliverable = render.render_job(job)
        picture = deliverable.picture
        assert picture is not None and picture.frame == 1001
        written = exr.read_pixels(job.frame_path(1001))[..., :3].astype(np.float32)
        expected = colorfacts.picture_facts(1001, colorfacts.sample(np.ascontiguousarray(written)))
        assert np.allclose(picture.levels, expected.levels, atol=0.002)
        assert picture.warmth == pytest.approx(expected.warmth, abs=0.002)
        assert pickle.loads(pickle.dumps(deliverable)).picture == picture


class TestPlateBranch:
    """The color the plate is delivered in. COLOR_AND_FORMAT section 1.

    The fixture writes a flat 0.2 into red, which is a code value in the source's log
    encoding and not a scene linear one. What lands in the EXR is what the chain makes
    of it, and the number is far enough from 0.2 that a chain that never ran shows up.
    """

    SOURCE_PIXEL = (0.2, 0.0, 0.0)
    """What the fixture writes on the first of four frames: red is `1 / (4 + 1)`.

    The whole triple, not just red: the session's CLF carries a saturation, which mixes
    channels, so red out of a red-only pixel is not red out of a neutral one.
    """

    def delivered(
        self, tmp_path: Path, shot_color: clf.ShotColor = color_fixtures.UNGRADED
    ) -> npt.NDArray[np.float32]:
        job = raw_job(tmp_path, count=4, shot_color=shot_color)
        render.render_job(job)
        return exr.read_pixels(job.frame_path(1001))

    def expected(self, shot_color: clf.ShotColor) -> float:
        """The source pixel through the same chain, asked of OCIO rather than typed out."""
        pixels = np.array([[list(self.SOURCE_PIXEL)]], dtype=np.float32)
        color.apply(pixels, color.processor(*shot_color.view_transforms()))
        return float(pixels[0, 0, 0])

    def test_the_source_is_transformed_and_not_passed_through(self, tmp_path: Path) -> None:
        red = float(self.delivered(tmp_path)[0, 0, 0])
        assert red == pytest.approx(self.expected(color_fixtures.UNGRADED), abs=0.002)
        assert red != pytest.approx(self.SOURCE_PIXEL[0], abs=0.01)

    def test_the_shot_s_clf_is_what_is_applied(self, tmp_path: Path) -> None:
        """A different grade has to give a different plate, or nothing was applied."""
        node = color_fixtures.make_clf(tmp_path / "node.clf", gain=1.6)
        graded = clf.ShotColor(
            source_encoding=color_fixtures.SOURCE_ENCODING,
            looks=(GradeLook("look", "ACES 1.3 Reference Gamut Compression"), GradeLook("clf", str(node))),
            display=color_fixtures.DISPLAY,
            view=color_fixtures.VIEW,
        )
        with_grade = self.delivered(tmp_path / "graded", shot_color=graded)
        without = self.delivered(tmp_path / "plain")
        assert float(with_grade[0, 0, 0]) != pytest.approx(float(without[0, 0, 0]), abs=0.002)
        assert float(with_grade[0, 0, 0]) == pytest.approx(self.expected(graded), abs=0.002)

    def test_the_header_names_the_encoding_that_was_applied(self, tmp_path: Path) -> None:
        job = raw_job(tmp_path, count=1)
        render.render_job(job)
        with OpenEXR.File(str(job.frame_path(1001))) as handle:
            # Copied rather than held: the mapping the bindings hand back empties when
            # the file closes, and an assertion on it outside the block passes on nothing.
            header = dict(handle.header())
        assert header[exr.SOURCE_ENCODING_ATTRIBUTE] == color_fixtures.SOURCE_ENCODING

    def test_alpha_does_not_go_through_the_chain(self) -> None:
        """Coverage is not color, and a transformed alpha only shows up over a comp."""
        branch = render._plate_branch(
            DeliverableJob(
                kind="raw_dir",
                source=Path("x"),
                destination=Path("y"),
                version=1,
                shot_code="MELT0001",
                elem="pl01",
                shot_color=color_fixtures.UNGRADED,
            )
        )
        pixels = np.full((2, 2, 4), 0.5, dtype=np.float32)
        pixels[:, :, 3] = 0.25
        out = branch.apply(pixels)
        assert out.shape == (2, 2, 4)
        assert np.all(out[:, :, 3] == 0.25)
        assert not np.any(out[:, :, :3] == 0.5)


class TestChecksums:
    def test_one_checksum_per_frame_in_output_order(self, tmp_path: Path) -> None:
        job = raw_job(tmp_path, count=4)
        deliverable = render.render_job(job)
        assert len(deliverable.frame_checksums) == 4
        for path, digest in zip(sorted(job.destination.iterdir()), deliverable.frame_checksums, strict=True):
            assert render.file_digest(path) == digest

    def test_frames_of_different_content_hash_differently(self, tmp_path: Path) -> None:
        """The fixture ramps per frame, so identical hashes would mean a stuck read."""
        job = raw_job(tmp_path, count=4)
        deliverable = render.render_job(job)
        assert len(set(deliverable.frame_checksums)) == 4

    def test_size_is_the_sum_of_the_frames(self, tmp_path: Path) -> None:
        job = raw_job(tmp_path, count=3)
        deliverable = render.render_job(job)
        assert deliverable.size == sum(p.stat().st_size for p in job.destination.iterdir())

    def test_a_re_render_of_the_same_pixels_hashes_the_same(self, tmp_path: Path) -> None:
        """QC-106 only means anything if the encoder is deterministic. It is."""
        first = render.render_job(raw_job(tmp_path / "a", count=2))
        second = render.render_job(raw_job(tmp_path / "b", count=2))
        assert first.frame_checksums == second.frame_checksums


class TestAtomicity:
    def test_nothing_is_left_at_the_destination_when_the_source_is_short(self, tmp_path: Path) -> None:
        fixture = fixtures.make_exr_sequence(tmp_path / "src", count=3, first=1001)
        job = sequence_job(fixture.path_for(1001), tmp_path / "out" / "MELT0001_pl01_raw_4k_v01", 1001, 1008)
        with pytest.raises(render.RenderError):
            render.render_job(job)
        assert not job.destination.exists()
        assert not job.temp.exists()

    def test_a_missing_source_frame_leaves_no_part_behind(self, tmp_path: Path) -> None:
        fixture = fixtures.make_exr_sequence(tmp_path / "src", count=5, first=1001)
        fixture.path_for(1003).unlink()
        job = sequence_job(fixture.path_for(1001), tmp_path / "out" / "MELT0001_pl01_raw_4k_v01", 1001, 1005)
        with pytest.raises(render.RenderError, match="missing"):
            render.render_job(job)
        assert not job.destination.exists()
        assert not job.temp.exists()

    def test_a_stale_part_from_a_previous_crash_is_replaced(self, tmp_path: Path) -> None:
        job = raw_job(tmp_path, count=2)
        job.temp.mkdir(parents=True)
        (job.temp / "MELT0001_pl01_raw_4k_v01.1001.exr").write_bytes(b"half written")
        render.render_job(job)
        assert len(frame_names(job.destination)) == 2
        assert not job.temp.exists()

    def test_an_occupied_destination_is_refused_rather_than_overwritten(self, tmp_path: Path) -> None:
        job = raw_job(tmp_path, count=1)
        job.destination.mkdir(parents=True)
        with pytest.raises(render.RenderError, match="already exists"):
            render.render_job(job)

    def test_the_destination_appears_only_at_the_end(self, tmp_path: Path) -> None:
        """The temp carries the final frame names, so only the rename makes it real."""
        job = raw_job(tmp_path, count=2)
        assert job.temp.name == job.destination.name + ".part"
        render.render_job(job)
        assert job.frame_path(1001).is_file()


class TestContainerSource:
    def test_a_mov_source_delivers_the_same_frame_count(self, tmp_path: Path) -> None:
        source = fixtures.make_mov(tmp_path / "src" / "plate.mov", count=6)
        job = sequence_job(
            source,
            tmp_path / "out" / "MELT0001_pl01_raw_4k_v01",
            1,
            4,
            is_sequence=False,
            start_frame=0,
        )
        deliverable = render.render_job(job)
        assert deliverable.frame_count == 4
        assert len(frame_names(job.destination)) == 4

    def test_a_dpx_sequence_goes_through_ffmpeg_not_the_exr_reader(self, tmp_path: Path) -> None:
        directory = fixtures.make_dpx_sequence(tmp_path / "src", count=5, first=1001)
        job = sequence_job(
            directory / "MELT0002_pl01.1001.dpx",
            tmp_path / "out" / "MELT0002_pl01_raw_4k_v01",
            1001,
            1003,
        )
        deliverable = render.render_job(job)
        assert deliverable.frame_count == 3

    def test_a_container_that_runs_out_leaves_nothing_behind(self, tmp_path: Path) -> None:
        source = fixtures.make_mov(tmp_path / "src" / "plate.mov", count=3)
        job = sequence_job(
            source,
            tmp_path / "out" / "MELT0001_pl01_raw_4k_v01",
            0,
            9,
            is_sequence=False,
            start_frame=0,
        )
        with pytest.raises(render.RenderError):
            render.render_job(job)
        assert not job.destination.exists()
        assert not job.temp.exists()


class TestResample:
    """A job with a resolution set is resampled to exactly that size, never to the
    source's. COLOR_AND_FORMAT section 4: the two delivery sizes are fixed numbers and
    are never derived from the source."""

    def test_an_exr_source_is_resampled_by_numpy(self, tmp_path: Path) -> None:
        job = raw_job(tmp_path, count=2, res="HD")
        render.render_job(job)
        assert exr.read_header(job.frame_path(1001)).resolution == (1920, 1080)

    def test_a_container_source_is_resampled_by_ffmpeg(self, tmp_path: Path) -> None:
        source = fixtures.make_mov(tmp_path / "src" / "plate.mov", count=2)
        job = sequence_job(
            source,
            tmp_path / "out" / "MELT0001_pl01_raw_HD_v01",
            0,
            1,
            is_sequence=False,
            start_frame=0,
            res="HD",
        )
        render.render_job(job)
        assert exr.read_header(job.frame_path(1001)).resolution == (1920, 1080)

    def test_a_source_of_another_shape_is_letterboxed_not_stretched(self, tmp_path: Path) -> None:
        """F9: a 2048x1080 source fits HD at 1920x1012, centred, with black bars."""
        source = fixtures.make_mov(tmp_path / "src" / "plate.mov", count=1, size=(2048, 1080))
        job = sequence_job(
            source,
            tmp_path / "out" / "MELT0001_pl01_raw_HD_v01",
            0,
            0,
            is_sequence=False,
            start_frame=0,
            res="HD",
        )
        render.render_job(replace(job, source_size=(2048, 1080)))
        pixels = exr.read_pixels(job.frame_path(1001))
        assert pixels.shape[:2] == (1080, 1920)
        # DWAA is lossy in 8 pixel blocks, so the rows next to the picture carry a trace.
        assert np.abs(pixels[:34]).max() < 1e-3
        assert np.abs(pixels[-34:]).max() < 1e-3
        assert np.abs(pixels[34:1046]).max() > 0.0

    def test_no_resolution_means_the_source_size_is_kept(self, tmp_path: Path) -> None:
        job = raw_job(tmp_path, count=1)
        render.render_job(job)
        assert exr.read_header(job.frame_path(1001)).resolution == SMALL


class TestAuxStill:
    def test_an_aux_still_is_one_exr_file_not_a_folder(self, tmp_path: Path) -> None:
        fixture = fixtures.make_exr_sequence(tmp_path / "src", count=4, first=1001)
        job = sequence_job(
            fixture.path_for(1001),
            tmp_path / "out" / "MELT0001_pl01_colorChart_01_4k_v01.exr",
            1002,
            1002,
            kind="aux_still",
        )
        deliverable = render.render_job(job)
        assert job.destination.is_file()
        assert deliverable.frame_count == 1
        assert deliverable.checksum == render.file_digest(job.destination)
        assert exr.start_timecode_frames(job.destination, 24.0) == 1001

    def still_job(self, tmp_path: Path, shot_color: clf.ShotColor) -> DeliverableJob:
        fixture = fixtures.make_exr_sequence(tmp_path / "src", count=1, first=1001)
        return sequence_job(
            fixture.path_for(1001),
            tmp_path / "out" / "MELT0001_pl01_colorChart_01_4k_v01.exr",
            1001,
            1001,
            kind="aux_still",
            shot_color=shot_color,
        )

    def test_an_ungraded_still_stays_linear_acescg_when_a_plate_does_not(self, tmp_path: Path) -> None:
        """OQ-91: only the plates moved to display referred on 2026-11-06, and a graded
        still on 2026-12-01."""
        job = self.still_job(tmp_path, color_fixtures.UNGRADED)
        deliverable = render.render_job(job)
        assert exr.read_header(job.destination).colorspace == color.PLATE_SPACE
        assert not exr.is_display_referred(job.destination)
        assert deliverable.picture is None, "linear values are not a picture's levels"

    def test_a_graded_still_is_delivered_like_a_plate(self, tmp_path: Path) -> None:
        """User, 2026-12-01: "If the stills have been graded, yes": graded, through the AMF's
        display, and raised to gamma 2.35."""
        graded = clf.ShotColor(
            source_encoding=color_fixtures.SOURCE_ENCODING,
            looks=(GradeLook("clf", str(color_fixtures.make_clf(tmp_path / "node.clf", gain=1.6))),),
            display=color.DEFAULT_VIEW[0],
            view=color.DEFAULT_VIEW[1],
        )
        job = self.still_job(tmp_path, graded)
        deliverable = render.render_job(job)
        assert deliverable.picture is not None and deliverable.picture.frame == 1001
        with OpenEXR.File(str(job.destination)) as handle:
            header = dict(handle.header())
        assert header[exr.COLORSPACE_ATTRIBUTE] == color.DEFAULT_VIEW[0]
        assert header[exr.GAMMA_ATTRIBUTE] == "2.35"
        source = exr.read_pixels(job.source)[..., :3].astype(np.float32).copy()
        color.apply(source, color.processor(*graded.view_transforms()))
        assert np.allclose(exr.read_pixels(job.destination)[..., :3], source, atol=0.002)

    def test_one_whose_clip_named_no_encoding_is_refused_rather_than_converted(self, tmp_path: Path) -> None:
        """QC-046's claim, end to end: the deliverable is blocked rather than approximated.

        A mis-converted color chart still looks exactly like a chart, so a still with
        nothing to convert it by is worth failing. Nothing is left behind, like every
        other failure here.
        """
        fixture = fixtures.make_exr_sequence(tmp_path / "src", count=1, first=1001)
        job = sequence_job(
            fixture.path_for(1001),
            tmp_path / "out" / "MELT0001_pl01_colorChart_01_4k_v01.exr",
            1001,
            1001,
            kind="aux_still",
            shot_color=clf.DEFAULT_SHOT_COLOR,
        )
        with pytest.raises(clf.ClfError, match="no source encoding"):
            render.render_job(job)
        assert not job.destination.exists()
        assert not list(job.destination.parent.glob("*.part"))
        assert ids(render._worker(job).qc) == [render.RENDER_FAILED]


class TestAudio:
    def test_a_wav_is_copied_byte_for_byte(self, tmp_path: Path) -> None:
        source = fixtures.make_wav(tmp_path / "src" / "plate.wav", seconds=0.25)
        job = DeliverableJob(
            kind="audio",
            source=source,
            destination=tmp_path / "out" / "MELT0001_pl01_audio_v01.wav",
            version=1,
            shot_code="MELT0001",
            elem="pl01",
        )
        deliverable = render.render_job(job)
        assert job.destination.read_bytes() == source.read_bytes()
        assert deliverable.checksum == render.file_digest(source)

    def test_audio_inside_a_container_is_extracted_as_16_bit_pcm(self, tmp_path: Path) -> None:
        source = fixtures.make_mov(tmp_path / "src" / "plate.mov", count=8, with_audio=True)
        job = DeliverableJob(
            kind="audio",
            source=source,
            destination=tmp_path / "out" / "MELT0001_pl01_audio_v01.wav",
            version=1,
            shot_code="MELT0001",
            elem="pl01",
        )
        render.render_job(job)
        info = media.probe_audio(job.destination)
        assert info.bit_depth == 16
        assert info.sample_rate == 48000
        assert info.channels == 2

    def test_a_source_with_no_audio_at_all_fails_and_leaves_nothing(self, tmp_path: Path) -> None:
        source = fixtures.make_mov(tmp_path / "src" / "plate.mov", count=4, with_audio=False)
        job = DeliverableJob(
            kind="audio",
            source=source,
            destination=tmp_path / "out" / "MELT0001_pl01_audio_v01.wav",
            version=1,
            shot_code="MELT0001",
            elem="pl01",
        )
        with pytest.raises(render.RenderError):
            render.render_job(job)
        assert not job.destination.exists()
        assert not job.temp.exists()


def ref_job(
    tmp_path: Path,
    source: Path,
    in_frame: int,
    out_frame: int,
    is_sequence: bool = False,
    start_frame: int = 0,
    audio: Path | None = None,
    res: str | None = None,
) -> DeliverableJob:
    """A reference mp4 job. The destination carries the `.mp4` the name spec gives it."""
    job = sequence_job(
        source,
        tmp_path / "out" / "MELT0001_pl01_ref_4k_v01.mp4",
        in_frame,
        out_frame,
        kind="ref_mp4",
        is_sequence=is_sequence,
        start_frame=start_frame,
        res=res,
    )
    return job if audio is None else replace(job, audio_source=audio)


def streams(path: Path) -> list[dict[str, object]]:
    probed: list[dict[str, object]] = ffmpeg.probe_raw(path)["streams"]
    return probed


def video_stream(path: Path) -> dict[str, object]:
    return next(s for s in streams(path) if s["codec_type"] == "video")


class TestViewBranch:
    """The reference's color, which reaches ffmpeg as a baked cube (section 1).

    What these guard is the join: the cube has to exist, be a real LUT and be named in
    the command **while ffmpeg runs**, and be gone afterwards. A missing cube is an
    ffmpeg error nobody would misread; a stale one is a reference that silently carries
    the wrong look.
    """

    def captured(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, object]:
        """Render a reference with the encode stubbed, keeping what it was handed."""
        seen: dict[str, object] = {}

        def fake_encode(*args: object, **kwargs: object) -> None:
            cube = kwargs["lut"]
            assert isinstance(cube, Path)
            seen["path"] = cube
            seen["text"] = cube.read_text()
            Path(str(args[1])).write_bytes(b"")  # the `.part` the real encode would write

        monkeypatch.setattr(ffmpeg, "encode_reference", fake_encode)
        monkeypatch.setattr(ffmpeg, "container_frame_count", lambda path: 4)
        source = fixtures.make_mov(tmp_path / "src" / "plate.mov", count=8)
        render.render_job(ref_job(tmp_path, source, 0, 3))
        return seen

    def test_the_encode_is_handed_a_real_cube(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        seen = self.captured(tmp_path, monkeypatch)
        text = str(seen["text"])
        assert text.startswith(f"LUT_3D_SIZE {color.LUT_SIZE}")
        assert len(text.splitlines()) == color.LUT_SIZE**3 + 1

    def test_the_cube_is_named_after_the_deliverable(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The ffmpeg command is logged verbatim, so the name has to say which shot."""
        cube = self.captured(tmp_path, monkeypatch)["path"]
        assert isinstance(cube, Path)
        assert cube.name == f"MELT0001_pl01_ref_4k_v01{render.LUT_SUFFIX}"

    def test_nothing_is_left_behind_once_the_encode_is_over(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The cube is not a deliverable, and it is not written to the delivery root."""
        cube = self.captured(tmp_path, monkeypatch)["path"]
        assert isinstance(cube, Path)
        assert not cube.exists()
        assert not cube.parent.exists()
        assert render.LUT_SUFFIX not in [path.suffix for path in (tmp_path / "out").iterdir()]

    def test_the_delivered_reference_is_not_the_raw_log(self, tmp_path: Path) -> None:
        """End to end through the real ffmpeg: the view branch has to change the picture.

        A reference encoded with no transform is the failure M3 shipped with, and it
        looks flat and milky rather than broken, so the check is against an encode of
        the same frames with no LUT at all.
        """
        source = fixtures.make_mov(tmp_path / "src" / "plate.mov", count=4)
        job = ref_job(tmp_path, source, 0, 3)
        render.render_job(job)
        plain = tmp_path / "plain.mp4"
        ffmpeg.encode_reference(str(source), plain, 0, 3, is_sequence=False, rate="24/1")
        assert render.file_digest(job.destination) != render.file_digest(plain)


class TestReferenceMp4:
    """COLOR_AND_FORMAT section 3. One ffmpeg pass, and the file has to be real.

    These assert on the encoded file rather than the command because the command is
    already pinned in test_ffmpeg; what is worth proving here is that the pieces meet.
    """

    def test_a_container_source_delivers_the_range_as_a_playable_mp4(self, tmp_path: Path) -> None:
        source = fixtures.make_mov(tmp_path / "src" / "plate.mov", count=8)
        job = ref_job(tmp_path, source, 0, 3)
        deliverable = render.render_job(job)
        assert job.destination.is_file()
        assert ffmpeg.count_frames(job.destination) == 4
        assert video_stream(job.destination)["codec_name"] == "h264"
        assert deliverable.status == "done"

    @pytest.mark.parametrize(
        ("display", "transfer"),
        [("Gamma 2.2 Rec.709 - Display", "bt470m"), ("sRGB - Display", "iec61966-2-1")],
    )
    def test_the_written_file_is_labelled_for_its_display(
        self, tmp_path: Path, display: str, transfer: str
    ) -> None:
        """The file, not the command: ffmpeg 9 ignored `-color_trc` on its own (CI, 2026-09-28).
        Turnover097's AMFs name Gamma 2.2 Rec.709, which the standard codes as bt470m."""
        source = fixtures.make_mov(tmp_path / "src" / "plate.mov", count=4)
        job = ref_job(tmp_path, source, 0, 3)
        shown = replace(job.shot_color, display=display)
        render.render_job(replace(job, shot_color=shown))
        stream = video_stream(job.destination)
        assert (stream.get("color_transfer"), stream.get("color_primaries"), stream.get("color_space")) == (
            transfer,
            "bt709",
            "bt709",
        )

    def test_a_24000_1001_file_is_delivered_at_24_frame_for_frame(self, tmp_path: Path) -> None:
        """Every real file states 24000/1001 (user, 2026-09-23). QC-113 refused all four
        references of the real turnover before the encode read the file as 24."""
        source = fixtures.make_mov(tmp_path / "src" / "plate.mov", count=8, rate="24000/1001")
        job = replace(ref_job(tmp_path, source, 2, 5), source_rate=NTSC)
        render.render_job(job)
        assert video_stream(job.destination)["r_frame_rate"] == "24/1"
        assert ffmpeg.count_frames(job.destination) == 4

    def test_the_reference_starts_at_frame_1001s_timecode(self, tmp_path: Path) -> None:
        """Not the camera's, which stays behind (user, 2026-09-25): 1001 at 24 is 00:00:41:17."""
        source = fixtures.make_mov(tmp_path / "src" / "plate.mov", count=8)
        job = replace(ref_job(tmp_path, source, 2, 5), source_start_frame=0)
        render.render_job(job)
        tags = video_stream(job.destination).get("tags", {})
        assert isinstance(tags, dict) and tags.get("timecode") == "00:00:41:17"

    def test_an_exr_sequence_reference_plays_at_the_timeline_rate(self, tmp_path: Path) -> None:
        """The image2 demuxer defaults to 25, so this is the `-framerate` trap."""
        fixture = fixtures.make_exr_sequence(tmp_path / "src", count=6, first=1001)
        job = ref_job(tmp_path, fixture.path_for(1001), 1001, 1004, is_sequence=True, start_frame=1001)
        render.render_job(job)
        assert video_stream(job.destination)["r_frame_rate"] == "24/1"
        assert ffmpeg.count_frames(job.destination) == 4

    def test_a_sub_range_delivers_only_that_range(self, tmp_path: Path) -> None:
        source = fixtures.make_mov(tmp_path / "src" / "plate.mov", count=8)
        job = ref_job(tmp_path, source, 2, 4)
        deliverable = render.render_job(job)
        assert ffmpeg.count_frames(job.destination) == 3
        assert deliverable.frame_count == 3

    def test_the_record_carries_a_checksum_and_a_size(self, tmp_path: Path) -> None:
        source = fixtures.make_mov(tmp_path / "src" / "plate.mov", count=4)
        deliverable = render.render_job(ref_job(tmp_path, source, 0, 3))
        assert deliverable.checksum
        assert deliverable.size > 0

    def test_a_resolution_scales_the_output_exactly(self, tmp_path: Path) -> None:
        source = fixtures.make_mov(tmp_path / "src" / "plate.mov", count=2)
        job = ref_job(tmp_path, source, 0, 1, res="HD")
        render.render_job(job)
        stream = video_stream(job.destination)
        assert (stream["width"], stream["height"]) == (1920, 1080)

    def test_a_source_of_another_shape_is_letterboxed_in_the_reference(self, tmp_path: Path) -> None:
        source = fixtures.make_mov(tmp_path / "src" / "plate.mov", count=2, size=(2048, 1080))
        job = replace(ref_job(tmp_path, source, 0, 1, res="HD"), source_size=(2048, 1080))
        render.render_job(job)
        stream = video_stream(job.destination)
        assert (stream["width"], stream["height"]) == (1920, 1080)
        top_row = subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-i",
                str(job.destination),
                "-frames:v",
                "1",
                "-f",
                "rawvideo",
                "-pix_fmt",
                "gray",
                "-",
            ],
            check=True,
            capture_output=True,
        ).stdout[:1920]
        assert max(top_row) <= 17

    def test_associated_audio_is_muxed_as_aac(self, tmp_path: Path) -> None:
        source = fixtures.make_mov(tmp_path / "src" / "plate.mov", count=8)
        wav = fixtures.make_wav(tmp_path / "src" / "MELT0001_pl01.wav", seconds=8 / 24)
        job = ref_job(tmp_path, source, 0, 7, audio=wav)
        render.render_job(job)
        audio = [s for s in streams(job.destination) if s["codec_type"] == "audio"]
        assert [s["codec_name"] for s in audio] == ["aac"]

    def test_audio_in_the_source_does_not_reach_a_row_that_delivers_none(self, tmp_path: Path) -> None:
        """`-an`, not silence. The mov's timecode track does ride along, deliberately."""
        source = fixtures.make_mov(tmp_path / "src" / "plate.mov", count=4, with_audio=True)
        job = ref_job(tmp_path, source, 0, 3)
        render.render_job(job)
        kinds = [s["codec_type"] for s in streams(job.destination)]
        assert "audio" not in kinds
        assert "video" in kinds

    def test_audio_shorter_than_the_picture_does_not_truncate_it(self, tmp_path: Path) -> None:
        """OQ-27: the wav is cut to cut, so extending Out into the handles outruns it.

        The picture is what the deliverable is, so it wins and the audio is padded with
        silence. Before the pad existed a short wav cut the picture down with it: 24
        frames asked for, 12 delivered.
        """
        source = fixtures.make_mov(tmp_path / "src" / "plate.mov", count=24)
        wav = fixtures.make_wav(tmp_path / "src" / "short.wav", seconds=0.5)
        job = ref_job(tmp_path, source, 0, 23, audio=wav)
        deliverable = render.render_job(job)
        assert ffmpeg.count_frames(job.destination) == 24
        assert deliverable.frame_count == 24

    def test_audio_longer_than_the_picture_is_still_cut_to_it(self, tmp_path: Path) -> None:
        """Padding the audio must not stop a wav that overruns being cut back.

        This is the test that caught `-shortest` letting audio buffer ahead of the
        `lut3d` filtergraph: on ffmpeg 9.0.1 it delivered 0.98 seconds of sound against
        a third of a second of picture, and only the macOS runner saw it.
        """
        source = fixtures.make_mov(tmp_path / "src" / "plate.mov", count=8)
        wav = fixtures.make_wav(tmp_path / "src" / "long.wav", seconds=5.0)
        job = ref_job(tmp_path, source, 0, 7, audio=wav)
        render.render_job(job)
        video = video_stream(job.destination)
        audio = next(s for s in streams(job.destination) if s["codec_type"] == "audio")
        assert float(str(audio["duration"])) <= float(str(video["duration"])) + 0.05

    def test_a_source_that_cannot_be_read_leaves_nothing_behind(self, tmp_path: Path) -> None:
        job = ref_job(tmp_path, tmp_path / "src" / "missing.mov", 0, 3)
        with pytest.raises(render.RenderError):
            render.render_job(job)
        assert not job.destination.exists()
        assert not job.temp.exists()

    def test_a_range_past_the_end_of_the_media_leaves_nothing_behind(self, tmp_path: Path) -> None:
        """ffmpeg exits 0 having written fewer frames, so the count is what catches it."""
        source = fixtures.make_mov(tmp_path / "src" / "plate.mov", count=4)
        job = ref_job(tmp_path, source, 0, 99)
        with pytest.raises(render.RenderError):
            render.render_job(job)
        assert not job.destination.exists()
        assert not job.temp.exists()


NTSC = FrameRate(24000, 1001)


class TestTrimmedAudio:
    """D2: the wav is the plate's range, sped up to follow the picture played at 24."""

    def audio_job(self, tmp_path: Path, source: Path, in_frame: int, out_frame: int) -> DeliverableJob:
        return DeliverableJob(
            kind="audio",
            source=source,
            destination=tmp_path / "out" / "MELT0001_pl01_audio_v01.wav",
            version=1,
            shot_code="MELT0001",
            elem="pl01",
            in_frame=in_frame,
            out_frame=out_frame,
            rate=FPS,
            source_rate=NTSC,
        )

    def test_the_wav_is_exactly_the_plates_length_at_24(self, tmp_path: Path) -> None:
        source = fixtures.make_mov(tmp_path / "src" / "p.mov", count=48, rate="24000/1001", with_audio=True)
        job = self.audio_job(tmp_path, source, 24, 35)
        deliverable = render.render_job(job)
        assert deliverable.status == "done", deliverable.qc
        assert media.probe_audio(job.destination).duration_samples == 12 * 48000 // 24

    def test_the_skip_is_measured_at_the_files_own_rate(self, tmp_path: Path) -> None:
        job = self.audio_job(tmp_path, Path("p.mov"), 24, 35)
        assert render._audio_skip(job) == pytest.approx(24 * 1001 / 24000)
        assert render._audio_tempo(job) == pytest.approx(1.001)

    def test_a_file_already_at_24_is_not_retimed(self, tmp_path: Path) -> None:
        job = replace(self.audio_job(tmp_path, Path("p.mov"), 24, 35), source_rate=FPS)
        assert render._audio_tempo(job) == 1.0


class TestAudioAlignment:
    """OQ-27: the wav covers the clip, the picture may be a trimmed part of it."""

    def test_an_untrimmed_shot_skips_no_audio(self, tmp_path: Path) -> None:
        job = ref_job(tmp_path, tmp_path / "p.mov", 1001, 1004, start_frame=1001, audio=Path("a.wav"))
        assert render._audio_skip(job) == 0.0

    def test_a_trimmed_shot_skips_the_length_of_the_trim(self, tmp_path: Path) -> None:
        job = ref_job(tmp_path, tmp_path / "p.mov", 1013, 1016, start_frame=1001, audio=Path("a.wav"))
        assert render._audio_skip(job) == pytest.approx(0.5)

    def test_a_row_with_no_audio_has_nothing_to_skip(self, tmp_path: Path) -> None:
        job = ref_job(tmp_path, tmp_path / "p.mov", 1013, 1016, start_frame=1001)
        assert render._audio_skip(job) == 0.0


class TestASeparateWavCoversTheCut:
    """User, 2026-11-11: "Audio, should be the cut. Only the cut on the timeline." A wav beside
    the clip starts at the cut's In, not the file's first frame."""

    def job(self, tmp_path: Path, in_frame: int) -> DeliverableJob:
        made = ref_job(
            tmp_path, tmp_path / "p.mov", in_frame, in_frame + 3, start_frame=1001, audio=Path("a.wav")
        )
        return replace(made, audio_start_frame=1013)

    def test_the_cut_as_approved_skips_nothing(self, tmp_path: Path) -> None:
        assert render._audio_skip(self.job(tmp_path, 1013)) == 0.0

    def test_a_trim_in_skips_only_the_trim(self, tmp_path: Path) -> None:
        assert render._audio_skip(self.job(tmp_path, 1025)) == pytest.approx(0.5)

    def test_a_picture_extended_before_the_cut_starts_the_sound_late(self, tmp_path: Path) -> None:
        assert render._audio_skip(self.job(tmp_path, 1007)) == pytest.approx(-0.25)
        fit = ffmpeg._audio_fit(1.0, 1.0, 0.25)
        assert fit.startswith("adelay=delays=250:all=1,")

    def test_the_planner_starts_a_separate_wav_at_the_cut(self) -> None:
        from proingest.core import planner
        from proingest.core.models import InOut
        from tests.fixtures.batches import row as batch_row

        shot = batch_row()
        shot.audio_path = Path("/media/MELT0001_pl01.wav")
        shot.approved = InOut(1013, 1100)
        found = planner._shot(shot, shot.identity, Path("/out"), 1, clf.DEFAULT_SHOT_COLOR)
        assert found is not None and found.audio_start == 1013


class TestSequencePaths:
    def test_a_frame_of_the_source_is_found_by_number(self, tmp_path: Path) -> None:
        fixture = fixtures.make_exr_sequence(tmp_path / "src", count=4, first=1001)
        found = media.frame_path_for(fixture.path_for(1001), 1003)
        assert found == fixture.path_for(1003)
        assert found.is_file()

    def test_output_frames_start_at_the_first_output_frame(self, tmp_path: Path) -> None:
        job = raw_job(tmp_path, count=3)
        assert list(job.output_frames()) == [
            naming.FIRST_OUTPUT_FRAME,
            naming.FIRST_OUTPUT_FRAME + 1,
            naming.FIRST_OUTPUT_FRAME + 2,
        ]


class TestUnwritablePixels:
    def test_a_source_frame_that_will_not_read_leaves_nothing(self, tmp_path: Path) -> None:
        fixture = fixtures.make_exr_sequence(tmp_path / "src", count=4, first=1001)
        fixture.path_for(1002).write_bytes(b"not an exr")
        job = sequence_job(fixture.path_for(1001), tmp_path / "out" / "MELT0001_pl01_raw_4k_v01", 1001, 1004)
        with pytest.raises(exr.ExrError):
            render.render_job(job)
        assert not job.destination.exists()
        assert not job.temp.exists()


class TestHooks:
    """The two seams the pool hangs off. Both are plain callables, so they are
    tested here without a process in sight."""

    def test_progress_counts_every_frame_in_order(self, tmp_path: Path) -> None:
        seen: list[int] = []
        render.render_job(raw_job(tmp_path, count=4), on_frame=seen.append)
        assert seen == [1, 2, 3, 4]

    def test_cancelling_before_the_start_writes_nothing_at_all(self, tmp_path: Path) -> None:
        job = raw_job(tmp_path, count=4)
        with pytest.raises(render.RenderCancelled, match="before it started"):
            render.render_job(job, cancelled=lambda: True)
        assert not job.destination.exists()
        assert not job.temp.exists()

    def test_cancelling_part_way_leaves_no_partial_sequence(self, tmp_path: Path) -> None:
        job = raw_job(tmp_path, count=6)
        written: list[int] = []

        def stop_after_two() -> bool:
            return len(written) >= 2

        with pytest.raises(render.RenderCancelled, match="after 2 frames"):
            render.render_job(job, on_frame=written.append, cancelled=stop_after_two)
        assert not job.destination.exists()
        assert not job.temp.exists()

    def test_a_cancel_check_that_stays_false_renders_normally(self, tmp_path: Path) -> None:
        job = raw_job(tmp_path, count=3)
        deliverable = render.render_job(job, cancelled=lambda: False)
        assert deliverable.status == "done"
        assert deliverable.frame_count == 3


class TestProgressMessage:
    def test_a_fraction_needs_no_guard_against_a_job_with_no_frames(self) -> None:
        assert render.Progress("copy", "done").fraction == 0.0

    def test_a_fraction_is_clamped_and_proportional(self) -> None:
        assert render.Progress("s", "frame", 5, 10).fraction == 0.5
        assert render.Progress("s", "frame", 12, 10).fraction == 1.0


class TestUserFolders:
    def test_both_are_made_at_the_delivery_root(self, tmp_path: Path) -> None:
        render.make_user_folders(tmp_path / "delivery")
        assert sorted(p.name for p in (tmp_path / "delivery").iterdir()) == ["User_Generated", "User_Uploads"]

    def test_what_the_user_put_in_them_is_left_alone(self, tmp_path: Path) -> None:
        kept = tmp_path / "User_Uploads" / "notes.txt"
        kept.parent.mkdir()
        kept.write_text("mine")
        render.make_user_folders(tmp_path)
        assert kept.read_text() == "mine"
        assert (tmp_path / "User_Generated").is_dir()

    def test_one_that_cannot_be_made_is_logged_not_raised(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        (tmp_path / "User_Generated").write_text("a file in the way")
        render.make_user_folders(tmp_path)
        assert "User_Generated" in caplog.text
        assert (tmp_path / "User_Uploads").is_dir()


class TestExecute:
    def test_every_job_comes_back_in_the_order_it_was_given(self, tmp_path: Path) -> None:
        jobs = [raw_job(tmp_path / f"j{index}", count=2) for index in range(4)]
        results = render.execute(jobs, workers=2)
        # Paths, not names: every job here delivers the same shot into its own root,
        # so the names are identical and only the path tells them apart.
        assert [d.path for d in results] == [job.destination for job in jobs]
        assert all(d.status == "done" for d in results)
        assert all(job.destination.is_dir() for job in jobs)

    def test_no_jobs_is_not_an_error_and_starts_no_pool(self) -> None:
        assert render.execute([]) == []

    def test_one_failing_job_does_not_stop_the_others(self, tmp_path: Path) -> None:
        good = raw_job(tmp_path / "good", count=2)
        broken = raw_job(tmp_path / "broken", count=2)
        broken.source.unlink()
        results = render.execute([good, broken], workers=2)
        statuses = {d.path: d.status for d in results}
        assert statuses[good.destination] == "done"
        assert statuses[broken.destination] == "failed"
        assert good.destination.is_dir()
        assert not broken.destination.exists()

    def test_a_failure_carries_qc_100_and_the_reason(self, tmp_path: Path) -> None:
        broken = raw_job(tmp_path, count=2)
        broken.source.unlink()
        failed = render.execute([broken], workers=1)[0]
        assert [result.rule_id for result in failed.qc] == [render.RENDER_FAILED]
        assert failed.qc[0].severity == "error"
        assert failed.qc[0].scope == "deliverable"
        assert broken.name in failed.qc[0].message

    def test_progress_arrives_in_the_calling_process(self, tmp_path: Path) -> None:
        seen: list[render.Progress] = []
        job = raw_job(tmp_path, count=3)
        render.execute([job], workers=1, on_progress=seen.append)
        states = [message.state for message in seen]
        assert states[0] == "started"
        assert states[-1] == "done"
        assert [m.frames_done for m in seen if m.state == "frame"] == [1, 2, 3]
        assert all(m.name == job.name for m in seen)

    def test_a_cancelled_run_writes_nothing_and_reports_skipped(self, tmp_path: Path) -> None:
        context = multiprocessing.get_context("spawn")
        cancel = context.Event()
        cancel.set()
        jobs = [raw_job(tmp_path / f"j{index}", count=2) for index in range(3)]
        results = render.execute(jobs, workers=2, cancel=cancel)
        assert {d.status for d in results} == {"skipped"}
        assert not any(job.destination.exists() for job in jobs)
        assert not any(job.temp.exists() for job in jobs)


class TestAWorkerThatDies:
    """F12. A dead worker breaks the whole pool, and every result of the run went with it."""

    def pool(self, dies: Callable[[DeliverableJob, int], bool]) -> type:
        """A stand-in pool: `dies(job, round)` says whether that job's worker dies."""
        from concurrent.futures import Future
        from concurrent.futures.process import BrokenProcessPool

        rounds = [0]

        class Pool:
            def __init__(self, *args: object, **kwargs: object) -> None:
                rounds[0] += 1

            def __enter__(self) -> Pool:
                return self

            def __exit__(self, *args: object) -> None:
                pass

            def submit(self, _fn: object, job: DeliverableJob, *_args: object) -> Future[Deliverable]:
                future: Future[Deliverable] = Future()
                if dies(job, rounds[0]):
                    future.set_exception(BrokenProcessPool("a worker died abruptly"))
                else:
                    landed = job.to_deliverable()
                    landed.status = "done"
                    future.set_result(landed)
                return future

        return Pool

    def test_the_results_already_in_are_kept(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        jobs = [raw_job(tmp_path / f"j{index}", count=2) for index in range(3)]
        monkeypatch.setattr(render, "ProcessPoolExecutor", self.pool(lambda job, _round: job is jobs[1]))
        results = render.execute(jobs, workers=2)
        assert [d.status for d in results] == ["done", "failed", "done"]
        assert ids(results[1].qc) == [render.RENDER_FAILED]
        assert "worker stopped" in results[1].qc[0].message

    def test_a_job_lost_with_the_pool_gets_one_more(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Measured: a killed worker took every job in flight on the others with it."""
        jobs = [raw_job(tmp_path / f"j{index}", count=2) for index in range(3)]
        monkeypatch.setattr(render, "ProcessPoolExecutor", self.pool(lambda _job, round_: round_ == 1))
        assert [d.status for d in render.execute(jobs, workers=2)] == ["done", "done", "done"]


class TestTheCompressionLevelReachingAWorker:
    """M5.12, FR-12 Output. It travels on the channel M5.8.3 built for the override.

    A worker is a fresh interpreter that never saw the Settings page, so a level that
    stayed in the parent would be every plate written at 45 while the page said
    otherwise, and nothing anywhere would say so. The reference quality is the other
    half of this and is tested in `test_logsetup.py`, because the logged command is the
    only place a rate factor is visible after the fact.
    """

    def test_a_worker_writes_at_the_level_the_settings_page_set(self, tmp_path: Path) -> None:
        was = exr.current_compression_level()
        exr.set_compression_level(60)
        try:
            job = raw_job(tmp_path, count=2)
            assert render.execute([job], workers=1)[0].status == "done"
        finally:
            exr.set_compression_level(was)

        written = sorted(job.destination.iterdir())
        assert written
        for frame in written:
            with OpenEXR.File(str(frame)) as handle:
                assert handle.header()["dwaCompressionLevel"] == 60.0


class TestApplyResults:
    def test_executed_records_replace_the_planned_ones_on_their_row(self) -> None:
        planned = Deliverable(kind="raw_dir", name="a", path=Path("/x/a"), version=1)
        other = Deliverable(kind="audio", name="b", path=Path("/x/b"), version=1)
        row = ShotRow(turnover_id="t1", clip_name="MELT0001_pl01")
        row.deliverables = [planned, other]
        batch = Batch(name="b", rows=[row])

        done = Deliverable(kind="raw_dir", name="a", path=Path("/x/a"), version=1, status="done")
        render.apply_results(batch, [done])

        assert row.deliverables[0].status == "done"
        assert row.deliverables[1] is other

    def test_a_result_for_a_path_no_row_planned_is_ignored(self) -> None:
        planned = Deliverable(kind="raw_dir", name="a", path=Path("/x/a"), version=1)
        row = ShotRow(turnover_id="t1", clip_name="MELT0001_pl01")
        row.deliverables = [planned]
        batch = Batch(name="b", rows=[row])

        stray = Deliverable(kind="audio", name="z", path=Path("/x/z"), version=1, status="done")
        render.apply_results(batch, [stray])
        assert row.deliverables == [planned]


class TestPostRenderQC:
    """Phase B runs inside `render_job`, on the temp, before the rename (D11, F11)."""

    def test_a_clean_render_carries_no_qc_results(self, tmp_path: Path) -> None:
        deliverable = render.render_job(raw_job(tmp_path, count=3))
        assert deliverable.status == "done"
        assert deliverable.qc == []

    def test_a_failed_check_leaves_nothing_that_looks_finished(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """D11: no final name, no temp, no sidecar; the record names the output and why."""
        job = raw_job(tmp_path, count=2)
        monkeypatch.setattr(
            qc,
            "run_phase_b",
            lambda _job, _deliverable: [QCResult("QC-105", "error", "deliverable", "wrong")],
        )
        deliverable = render.render_job(job)

        assert deliverable.status == "failed"
        assert ids(deliverable.qc) == ["QC-105"]
        assert not job.destination.exists()
        assert not job.temp.exists()
        assert sorted(p.name for p in job.destination.parent.iterdir()) == []

    def test_the_check_reads_the_temp_and_reports_the_final_name(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """F11: the rename used to come first, so a failing file sat under its final name."""
        job = raw_job(tmp_path, count=2)
        seen: list[tuple[Path, str, bool]] = []

        def look(checked: DeliverableJob, _deliverable: object) -> list[QCResult]:
            seen.append((checked.destination, checked.name, job.destination.exists()))
            return []

        monkeypatch.setattr(qc, "run_phase_b", look)
        render.render_job(job)
        assert seen == [(job.temp, job.name, False)]

    def test_a_warning_alone_does_not_fail_the_deliverable(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        job = raw_job(tmp_path, count=2)
        monkeypatch.setattr(
            qc,
            "run_phase_b",
            lambda _job, _deliverable: [QCResult("QC-107", "warning", "deliverable", "dark")],
        )
        deliverable = render.render_job(job)
        assert deliverable.status == "done"
        assert ids(deliverable.qc) == ["QC-107"]

    def test_apply_results_runs_the_row_and_batch_rules(self, tmp_path: Path) -> None:
        """QC-150 and QC-151 cannot run in a worker: one sees a job, not a batch."""
        job = raw_job(tmp_path, count=2)
        deliverable = render.render_job(job)
        deliverable.name = "nonsense"
        row = ShotRow(turnover_id="t1", clip_name="x", deliverables=[job.to_deliverable()])
        batch = Batch(rows=[row])
        render.apply_results(batch, [deliverable])
        assert "QC-151" in ids(batch.qc)

    def test_apply_results_reparses_under_the_pattern_the_names_were_planned_with(
        self, tmp_path: Path
    ) -> None:
        """A custom show pattern names the deliverables; QC-151 must read them with it too."""
        job = raw_job(tmp_path, count=2)
        deliverable = render.render_job(job)
        deliverable.name = "mx0001_pl01_raw_4k_v01"
        row = ShotRow(turnover_id="t1", clip_name="x", deliverables=[job.to_deliverable()])
        batch = Batch(rows=[row])
        render.apply_results(batch, [deliverable], show_pattern="[a-z]{2}")
        assert "QC-151" not in ids(batch.qc)


class TestAnAvidRef:
    """User, 2026-10-22: an Avid reference is never an EXR. A `Render` movie is an mp4 with its
    color as it is ("color is baked in"), a held still is delivered as it is, or as a JPG."""

    def job(self, tmp_path: Path, source: Path, name: str, out_frame: int) -> DeliverableJob:
        return sequence_job(
            source, tmp_path / "out" / name, 0, out_frame, kind="avidref", is_sequence=False, start_frame=0
        )

    def test_a_mov_render_is_an_mp4_of_its_cut_at_24_with_no_cube(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        handed: list[object] = []
        real = ffmpeg.encode_reference

        def spy(*args: object, **kwargs: object) -> None:
            handed.append(kwargs["lut"])
            real(*args, **kwargs)  # type: ignore[arg-type]

        monkeypatch.setattr(ffmpeg, "encode_reference", spy)
        source = fixtures.make_mov(tmp_path / "src" / "split diopter Render.mov", count=8, rate="24000/1001")
        job = self.job(tmp_path, source, "MELT0001_avidRef01_v01.mp4", 5)
        deliverable = render.render_job(job)
        assert deliverable.status == "done", deliverable.qc
        assert handed == [None]
        assert deliverable.frame_count == 6
        video = video_stream(job.destination)
        assert (video["r_frame_rate"], video["width"], video["height"]) == ("24/1", *SMALL)
        assert "audio" not in [s["codec_type"] for s in streams(job.destination)]

    def test_a_png_is_copied_byte_for_byte(self, tmp_path: Path) -> None:
        source = fixtures.make_still(tmp_path / "src" / "frame.png")
        job = self.job(tmp_path, source, "MELT0001_avidRef01_v01.png", 0)
        assert render.render_job(job).status == "done"
        assert job.destination.read_bytes() == source.read_bytes()

    def test_a_tif_still_becomes_a_jpg(self, tmp_path: Path) -> None:
        source = fixtures.make_still(tmp_path / "src" / "frame.tif")
        job = self.job(tmp_path, source, "MELT0001_avidRef01_v01.jpg", 0)
        deliverable = render.render_job(job)
        assert deliverable.status == "done"
        video = video_stream(job.destination)
        assert (video["codec_name"], video["width"], video["height"]) == ("mjpeg", *SMALL)

    def test_a_lone_exr_becomes_a_jpg(self, tmp_path: Path) -> None:
        fixture = fixtures.make_exr_sequence(tmp_path / "src", count=1, first=1001)
        job = self.job(tmp_path, fixture.path_for(1001), "MELT0001_avidRef01_v01.jpg", 0)
        assert render.render_job(job).status == "done"
        assert video_stream(job.destination)["codec_name"] == "mjpeg"

    def test_its_pixels_come_out_as_they_went_in(self, tmp_path: Path) -> None:
        """No transform: a flat Rec.709 pre-render comes out at the same code values. Flat, because
        on a busy picture this small 4:2:0 and x264 move pixels by several values."""

        def first_frame(path: Path) -> bytes:
            command = ["ffmpeg", "-v", "error", "-i", str(path), "-frames:v", "1", "-f", "rawvideo"]
            return subprocess.run(
                [*command, "-pix_fmt", "rgb24", "-"], check=True, capture_output=True
            ).stdout

        source = tmp_path / "src" / "pre Render.mp4"
        source.parent.mkdir(parents=True)
        subprocess.run(
            [
                *("ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=0x8040c0:size=64x36:rate=24"),
                *(
                    "-frames:v",
                    "4",
                    "-c:v",
                    "libx264",
                    "-pix_fmt",
                    "yuv420p",
                    "-colorspace",
                    "bt709",
                    str(source),
                ),
            ],
            check=True,
        )
        job = replace(
            self.job(tmp_path, source, "MELT0001_avidRef01_v01.mp4", 3),
            source_color_space="bt709",
            source_color_range="tv",
        )
        assert render.render_job(job).status == "done"
        before, after = first_frame(source), first_frame(job.destination)
        assert len(before) == len(after)
        assert max(abs(a - b) for a, b in zip(before, after, strict=True)) <= 1


class TestAnOddSizedAvidRef:
    """x264 refuses an odd 4:2:0 frame, and an Avid reference keeps its source's size, so a
    1919x1080 screen recording failed (review, 2026-11-08). It is padded, never cropped."""

    def test_an_odd_source_is_padded_to_the_next_even_size(self, tmp_path: Path) -> None:
        source = fixtures.make_mov(tmp_path / "src" / "screen Render.mov", count=4, size=(63, 35))
        job = replace(
            sequence_job(
                source,
                tmp_path / "out" / "MELT0001_avidRef01_v01.mp4",
                0,
                3,
                kind="avidref",
                is_sequence=False,
                start_frame=0,
            ),
            source_size=(63, 35),
        )
        deliverable = render.render_job(job)
        assert deliverable.status == "done", deliverable.qc
        video = video_stream(job.destination)
        assert (video["width"], video["height"]) == (64, 36)

    def test_an_even_source_is_not_padded(self) -> None:
        job = sequence_job(Path("/s.mov"), Path("/o/x.mp4"), 0, 3, kind="avidref", is_sequence=False)
        assert render._canvas(job) is None
        assert render._canvas(replace(job, source_size=(1919, 1080))) == (1920, 1080)


class TestALinearSourcesReference:
    """A plate whose AMF reads it as scene linear gets the shaper a pre-render gets, or its
    33 point cube puts one sample in the darkest 3% (review, 2026-11-08)."""

    def handed(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, encoding: str) -> dict[str, object]:
        seen: dict[str, object] = {}

        def fake_encode(*args: object, **kwargs: object) -> None:
            seen.update(kwargs)
            Path(str(args[1])).write_bytes(b"")

        monkeypatch.setattr(ffmpeg, "encode_reference", fake_encode)
        monkeypatch.setattr(ffmpeg, "container_frame_count", lambda path: 4)
        monkeypatch.setattr(qc, "run_phase_b", lambda _job, _deliverable: [])
        source = fixtures.make_mov(tmp_path / "src" / "plate.mov", count=4)
        job = ref_job(tmp_path, source, 0, 3)
        render.render_job(replace(job, shot_color=replace(job.shot_color, source_encoding=encoding)))
        return seen

    @pytest.mark.parametrize("encoding", ["ACEScg", "ACES2065-1", "Linear Rec.709 (sRGB)"])
    def test_a_linear_plate_goes_through_the_shaper(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, encoding: str
    ) -> None:
        assert self.handed(tmp_path, monkeypatch, encoding)["shaper"] is not None

    @pytest.mark.parametrize("encoding", ["ACEScct", "S-Log3 S-Gamut3.Cine"])
    def test_a_log_plate_does_not(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, encoding: str
    ) -> None:
        assert self.handed(tmp_path, monkeypatch, encoding)["shaper"] is None

    def test_an_avid_reference_has_neither_cube(self) -> None:
        job = sequence_job(Path("/s.mov"), Path("/o/x.mp4"), 0, 3, kind="avidref", is_sequence=False)
        linear = replace(job, shot_color=clf.ShotColor(source_encoding="ACEScg"))
        assert not render._graded(linear) and not render._shaped(linear)


class TestACgPlateWithABoundingBox:
    """A CG EXR storing only a data window inside its display window was stretched across
    the frame, since the job is sized from the display window (review, 2026-11-08)."""

    def test_the_box_stays_where_it_is_on_the_plate(self, tmp_path: Path) -> None:
        source = tmp_path / "src" / "MELT0001_el01.1001.exr"
        source.parent.mkdir(parents=True)
        box = np.full((20, 40, 3), 0.6, dtype=np.float32)
        header = {
            "compression": OpenEXR.ZIP_COMPRESSION,
            "type": OpenEXR.scanlineimage,
            "dataWindow": ((30, 10), (69, 29)),
            "displayWindow": ((0, 0), (99, 49)),
        }
        with OpenEXR.File(header, {"RGB": box}) as handle:
            handle.write(str(source))
        job = replace(
            sequence_job(source, tmp_path / "out" / "MELT0001_el01_raw_4k_v01", 1001, 1001),
            source_size=(100, 50),
        )
        assert render.render_job(job).status == "done"
        written = exr.read_pixels(job.frame_path(1001))[..., 1]
        assert written.shape == (50, 100)
        # Away from the box's edges, which DWAA's 8 pixel blocks ring around.
        outside, inside = written[0, 0], written[20, 50]
        assert np.allclose(written[:2], outside, atol=0.01) and np.allclose(
            written[:, :22], outside, atol=0.01
        )
        assert np.allclose(written[14:26, 38:62], inside, atol=0.01) and abs(inside - outside) > 0.1


class TestTheProgressOfAFailedCheck:
    def test_a_deliverable_that_failed_its_checks_is_published_as_failed(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """It read as written on the row until `apply_results` (review, 2026-11-08)."""
        published: list[render.Progress] = []
        monkeypatch.setattr(render, "_publish", published.append)
        monkeypatch.setattr(
            qc,
            "run_phase_b",
            lambda _job, _deliverable: [QCResult("QC-105", "error", "deliverable", "wrong")],
        )
        deliverable = render._worker(raw_job(tmp_path, count=2))
        assert deliverable.status == "failed"
        assert [(m.state, m.message) for m in published if m.state != "frame"] == [
            ("started", ""),
            ("failed", "wrong"),
        ]


class TestTheEnvelopeHoldsTheChecksAndTheRename:
    """A check that raises, or a rename Windows refuses while Drive syncs, left a .part that
    could be gigabytes; a leftover that would not go then failed as a bare FileExistsError
    (review, 2026-11-08)."""

    @pytest.fixture(autouse=True)
    def no_waiting(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(atomic, "PATIENCE", (0.0, 0.0))

    def refuse(self, monkeypatch: pytest.MonkeyPatch, times: int) -> list[Path]:
        """Path.replace raises PermissionError the first `times` calls, then works."""
        real = Path.replace
        calls: list[Path] = []

        def replace_(self: Path, target: Path) -> Path:
            calls.append(self)
            if len(calls) <= times:
                raise PermissionError(13, "Access is denied", str(self))
            return real(self, target)

        monkeypatch.setattr(Path, "replace", replace_)
        return calls

    def test_a_check_that_raises_leaves_no_part(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        job = raw_job(tmp_path, count=2)

        def broken(_job: object, _deliverable: object) -> list[QCResult]:
            raise OSError("the mount went away")

        monkeypatch.setattr(qc, "run_phase_b", broken)
        with pytest.raises(OSError, match="mount went away"):
            render.render_job(job)
        assert not job.temp.exists() and not job.destination.exists()

    def test_a_rename_refused_for_good_leaves_no_part(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        job = raw_job(tmp_path, count=2)
        self.refuse(monkeypatch, times=99)
        with pytest.raises(PermissionError):
            render.render_job(job)
        assert not job.temp.exists() and not job.destination.exists()

    def test_a_rename_refused_for_a_moment_lands(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        job = raw_job(tmp_path, count=2)
        calls = self.refuse(monkeypatch, times=1)
        assert render.render_job(job).status == "done"
        assert len(calls) == 2 and job.destination.is_dir() and not job.temp.exists()

    def test_a_leftover_that_will_not_go_is_a_render_error_that_says_so(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        job = raw_job(tmp_path, count=2)
        job.temp.mkdir(parents=True)
        (job.temp / "locked.exr").touch()

        def locked(path: Path, *args: object, **kwargs: object) -> None:
            raise PermissionError(13, "Access is denied", str(path))

        monkeypatch.setattr(shutil, "rmtree", locked)
        with pytest.raises(render.RenderError, match="left from an earlier run"):
            render.render_job(job)
        assert not job.destination.exists()


class TestARetryFindsItsOwnDelivery:
    """A worker killed with the pool after its rename lost the result, and the retry failed
    the job with "already exists" (review, 2026-11-08)."""

    def test_a_landed_sequence_that_passes_its_checks_is_kept(self, tmp_path: Path) -> None:
        job = raw_job(tmp_path, count=3)
        first = render.render_job(job)
        again = render.render_job(job, landed_ok=True)
        assert again.status == "done"
        assert again.frame_checksums == first.frame_checksums and again.frame_count == 3
        assert again.size == first.size

    def test_a_landed_reference_is_kept_too(self, tmp_path: Path) -> None:
        source = fixtures.make_mov(tmp_path / "src" / "plate.mov", count=4)
        job = ref_job(tmp_path, source, 0, 3)
        first = render.render_job(job)
        again = render.render_job(job, landed_ok=True)
        assert (again.status, again.checksum, again.frame_count) == ("done", first.checksum, 4)

    def test_a_folder_that_is_not_the_delivery_is_refused_and_left_alone(self, tmp_path: Path) -> None:
        job = raw_job(tmp_path, count=3)
        job.destination.mkdir(parents=True)
        stranger = job.destination / "notes.txt"
        stranger.write_text("not a frame")
        with pytest.raises(render.RenderError, match="not this job's finished delivery"):
            render.render_job(job, landed_ok=True)
        assert stranger.read_text() == "not a frame"

    def test_without_the_retry_an_occupied_destination_is_still_refused(self, tmp_path: Path) -> None:
        job = raw_job(tmp_path, count=2)
        render.render_job(job)
        with pytest.raises(render.RenderError, match="already exists"):
            render.render_job(job)

    def test_only_the_second_round_is_told_it_may_find_one(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from concurrent.futures import Future
        from concurrent.futures.process import BrokenProcessPool

        told: list[bool] = []

        class Pool:
            def __init__(self, *args: object, **kwargs: object) -> None:
                pass

            def __enter__(self) -> Pool:
                return self

            def __exit__(self, *args: object) -> None:
                pass

            def submit(self, _fn: object, job: DeliverableJob, landed_ok: bool) -> Future[Deliverable]:
                told.append(landed_ok)
                future: Future[Deliverable] = Future()
                if not landed_ok:
                    future.set_exception(BrokenProcessPool("a worker died abruptly"))
                else:
                    future.set_result(job.to_deliverable())
                return future

        monkeypatch.setattr(render, "ProcessPoolExecutor", Pool)
        render.execute([raw_job(tmp_path, count=2)], workers=1)
        assert told == [False, True]


class TestASingleExrStill:
    """Review, 2026-11-11: a single EXR (a mirror or grey ball) went through ffmpeg, which
    clamped its values above 1.0 or zeroed them; it is read as a sequence's frames are."""

    def test_values_above_one_survive(self, tmp_path: Path) -> None:
        source = tmp_path / "src" / "MELT0001_mirrorBall01.exr"
        source.parent.mkdir()
        pixels = np.full((8, 16, 3), 4.0, dtype=np.float32)
        exr.write_frame(source, pixels)
        job = DeliverableJob(
            kind="aux_still",
            source=source,
            destination=tmp_path / "out" / "MELT0001_mirrorBall01_v01.exr",
            version=1,
            shot_code="MELT0001",
            elem="mirrorBall01",
            in_frame=0,
            out_frame=0,
            source_size=(16, 8),
        )
        (frame,) = list(render._source_pixels(job))
        assert float(frame.max()) == pytest.approx(4.0, rel=1e-2), "half float, not clamped to 1.0"


HEARTBEAT = (
    "import sys, time\nwhile True:\n    open(sys.argv[1], 'w').write(str(time.time()))\n    time.sleep(.05)\n"
)


def _a_worker_holding_a_child(heartbeat: str, cancel: Any, queue: Any, log_queue: Any) -> None:
    """A render worker waiting on a child that runs until it is killed. Module level so the
    spawn context can import it."""
    render._worker_init(queue, cancel, log_queue, 20, None, ffmpeg.current_reference_crf(), 0.0)
    ffmpeg.run([sys.executable, "-c", HEARTBEAT, heartbeat], timeout=60)


class TestAWorkerTerminatedWithItsPool:
    """Review, 2026-11-11 (C4): a pool that loses a worker terminates the others, and their
    ffmpeg went on writing the `.part` the retry had to clear; on Windows the retry could
    not delete it and failed QC-100."""

    def test_its_child_dies_with_it(self, tmp_path: Path) -> None:
        context = multiprocessing.get_context("spawn")
        heartbeat = tmp_path / "beat"
        # Held here: `start` lets go of its arguments before the child has read them.
        handed = (str(heartbeat), context.Event(), context.Queue(), context.Queue())
        worker = context.Process(target=_a_worker_holding_a_child, args=handed)
        worker.start()
        deadline = time.monotonic() + 30
        while not heartbeat.exists() and time.monotonic() < deadline:
            time.sleep(0.05)
        assert heartbeat.exists(), "the child never started"
        worker.terminate()
        worker.join(10)
        time.sleep(0.5)
        before = heartbeat.read_text()
        time.sleep(0.5)
        assert heartbeat.read_text() == before, "the child outlived its worker"

    def test_a_retry_waits_longer_for_a_held_part(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        job = raw_job(tmp_path, count=2)
        job.temp.mkdir(parents=True)
        waited: list[tuple[float, ...] | None] = []

        def patiently(action: Callable[[], object], delays: tuple[float, ...] | None = None) -> None:
            waited.append(delays)
            action()

        monkeypatch.setattr(render, "_patiently", patiently)
        render.render_job(job, landed_ok=True)
        assert waited[0] == atomic.LONG_PATIENCE


class TestAStopThatKillsTheChild:
    """Review, 2026-11-11 (C7): a child killed by Stop fails its job's ffmpeg call, and that
    is a skipped job to finish next Run, not a QC-100."""

    def test_it_is_skipped(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        stop = multiprocessing.get_context("spawn").Event()

        def killed(*_args: object, **_kwargs: object) -> Deliverable:
            stop.set()
            raise render.RenderError("encoding failed: canceled")

        monkeypatch.setattr(render, "_CANCEL", stop)
        monkeypatch.setattr(render, "render_job", killed)
        assert render._worker(raw_job(tmp_path, count=2)).status == "skipped"

    def test_a_failure_without_a_stop_still_fails(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def broke(*_args: object, **_kwargs: object) -> Deliverable:
            raise render.RenderError("encoding failed")

        monkeypatch.setattr(render, "render_job", broke)
        assert ids(render._worker(raw_job(tmp_path, count=2)).qc) == [render.RENDER_FAILED]
