"""EXR reading and writing.

The header assertions here are the same ones QC-103, QC-104 and QC-105 will make
after a render, so a frame this writer produces is checked against the delivery spec
at the point it is written, not only at the point it is verified.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np
import OpenEXR
import pytest

from proingest.core import clf, color, exr, frames
from proingest.core.models import GradeLook
from tests.fixtures import media as fixtures

FPS = 24.0
ONE_HOUR = frames.timecode_to_frames("01:00:00:00", FPS)


def image(height: int = 16, width: int = 24, channels: int = 3, value: float = 0.5) -> np.ndarray:
    return np.full((height, width, channels), value, dtype=np.float32)


class TestWriteFrame:
    def test_a_written_frame_reads_back(self, tmp_path: Path) -> None:
        path = tmp_path / "MELT0001_pl01_raw_4k_v01.1001.exr"
        exr.write_frame(path, image())
        header = exr.read_header(path)
        assert header.resolution == (24, 16)

    def test_compression_is_dwaa_at_the_specified_level(self, tmp_path: Path) -> None:
        """QC-105. DWAA at 45 is what COLOR_AND_FORMAT section 3 requires."""
        path = tmp_path / "frame.exr"
        exr.write_frame(path, image())
        assert exr.read_header(path).compression == "DWAA_COMPRESSION"
        with OpenEXR.File(str(path)) as handle:
            assert handle.header()["dwaCompressionLevel"] == exr.DWA_COMPRESSION_LEVEL

    def test_a_level_in_force_is_what_is_written(self, tmp_path: Path) -> None:
        """FR-12, Output. The Settings page may move it, M5.12, and a worker is told it."""
        was = exr.current_compression_level()
        try:
            exr.set_compression_level(60)
            path = tmp_path / "frame.exr"
            exr.write_frame(path, image())
            with OpenEXR.File(str(path)) as handle:
                assert handle.header()["dwaCompressionLevel"] == 60.0
        finally:
            exr.set_compression_level(was)

    def test_a_stated_level_wins_over_the_one_in_force(self, tmp_path: Path) -> None:
        was = exr.current_compression_level()
        try:
            exr.set_compression_level(60)
            path = tmp_path / "frame.exr"
            exr.write_frame(path, image(), compression_level=10)
            with OpenEXR.File(str(path)) as handle:
                assert handle.header()["dwaCompressionLevel"] == 10.0
        finally:
            exr.set_compression_level(was)

    def test_pixels_are_half_float(self, tmp_path: Path) -> None:
        """QC-105, and OQ-13: half, not full float."""
        path = tmp_path / "frame.exr"
        exr.write_frame(path, image())
        assert exr.read_header(path).pixel_type == "float16"

    def test_the_windows_match(self, tmp_path: Path) -> None:
        """QC-104. Nothing this writer produces has an offset data window."""
        path = tmp_path / "frame.exr"
        exr.write_frame(path, image(height=108, width=192))
        header = exr.read_header(path)
        assert header.windows_match
        assert header.data_window == (0, 0, 191, 107)

    def test_it_is_a_scanline_image(self, tmp_path: Path) -> None:
        path = tmp_path / "frame.exr"
        exr.write_frame(path, image())
        with OpenEXR.File(str(path)) as handle:
            assert str(handle.header()["type"]).endswith("scanlineimage")

    def test_rgb_by_default(self, tmp_path: Path) -> None:
        path = tmp_path / "frame.exr"
        exr.write_frame(path, image(channels=3))
        assert exr.read_header(path).channels == ("R", "G", "B")

    def test_alpha_is_kept_when_the_source_has_it(self, tmp_path: Path) -> None:
        path = tmp_path / "frame.exr"
        exr.write_frame(path, image(channels=4))
        assert exr.read_header(path).channels == ("R", "G", "B", "A")

    @pytest.mark.parametrize("shape", [(16, 16), (16, 16, 1), (16, 16, 2), (16, 16, 5)])
    def test_an_unusable_channel_count_is_refused(self, tmp_path: Path, shape: tuple[int, ...]) -> None:
        with pytest.raises(ValueError, match="h, w, 3"):
            exr.write_frame(tmp_path / "frame.exr", np.zeros(shape, dtype=np.float32))

    def test_an_unwritable_path_is_an_exr_error(self, tmp_path: Path) -> None:
        with pytest.raises(exr.ExrError, match="could not write"):
            exr.write_frame(tmp_path / "no_such_folder" / "frame.exr", image())


class TestWrittenMetadata:
    def test_a_scene_linear_frame_states_acescg(self, tmp_path: Path) -> None:
        """A reference still, and a plate delivered before 2026-11-06."""
        path = tmp_path / "frame.exr"
        exr.write_frame(path, image())
        with OpenEXR.File(str(path)) as handle:
            assert handle.header()[exr.COLORSPACE_ATTRIBUTE] == color.PLATE_SPACE

    def test_the_source_encoding_is_named(self, tmp_path: Path) -> None:
        """Which log the frame was read as, and therefore the input transform applied."""
        path = tmp_path / "frame.exr"
        exr.write_frame(path, image(), shot_color=clf.ShotColor(source_encoding="ARRI LogC3 (EI800)"))
        with OpenEXR.File(str(path)) as handle:
            assert handle.header()[exr.SOURCE_ENCODING_ATTRIBUTE] == "ARRI LogC3 (EI800)"

    def test_the_origin_of_the_encoding_is_named_beside_it(self, tmp_path: Path) -> None:
        """How a wrong encoding is traced back to whoever wrote it (M4.6.5)."""
        path = tmp_path / "frame.exr"
        shot_color = clf.ShotColor(source_encoding="BMDFilm WideGamut Gen5", source_encoding_origin="AMF")
        exr.write_frame(path, image(), shot_color=shot_color)
        with OpenEXR.File(str(path)) as handle:
            assert handle.header()[exr.SOURCE_ENCODING_ORIGIN_ATTRIBUTE] == "AMF"

    def test_the_csv_s_own_words_are_named_beside_a_rec709_encoding(self, tmp_path: Path) -> None:
        """Which of Resolve's Rec.709 names the clip had, lost in the encoding (review)."""
        path = tmp_path / "frame.exr"
        shot_color = clf.ShotColor(
            source_encoding=color.csv_encoding("Rec.709 Gamma 2.4"),
            source_encoding_origin="CSV",
            csv_input_color_space="Rec.709 Gamma 2.4",
            display=color.REC1886_VIEW[0],
            view=color.REC1886_VIEW[1],
        )
        exr.write_frame(path, image(), shot_color=shot_color, display_referred=True)
        with OpenEXR.File(str(path)) as handle:
            header = handle.header()
            assert header[exr.CSV_INPUT_COLOR_SPACE_ATTRIBUTE] == "Rec.709 Gamma 2.4"
            assert header[exr.COLORSPACE_ATTRIBUTE] == "Rec.1886 Rec.709 - Display"

    def test_an_origin_with_no_encoding_beside_it_is_not_written(self, tmp_path: Path) -> None:
        """A source for a name the header does not state would say nothing at all."""
        path = tmp_path / "frame.exr"
        shot_color = clf.ShotColor(source_encoding=None, source_encoding_origin="AMF")
        exr.write_frame(path, image(), shot_color=shot_color)
        with OpenEXR.File(str(path)) as handle:
            assert exr.SOURCE_ENCODING_ORIGIN_ATTRIBUTE not in handle.header()

    def test_a_clip_that_named_no_encoding_leaves_the_attribute_out(self, tmp_path: Path) -> None:
        """Absent rather than a guess. There is no default to write (M4.6.1, QC-046)."""
        path = tmp_path / "frame.exr"
        exr.write_frame(path, image())
        with OpenEXR.File(str(path)) as handle:
            assert exr.SOURCE_ENCODING_ATTRIBUTE not in handle.header()

    def test_a_display_referred_frame_states_its_display_and_rec709(self, tmp_path: Path) -> None:
        path = tmp_path / "frame.exr"
        shown = clf.ShotColor(display="Gamma 2.2 Rec.709 - Display", view="ACES 2.0 - SDR 100 nits (Rec.709)")
        exr.write_frame(path, image(), shot_color=shown, display_referred=True)
        with OpenEXR.File(str(path)) as handle:
            header = dict(handle.header())
        assert header[exr.COLORSPACE_ATTRIBUTE] == shown.display
        assert header[exr.VIEW_ATTRIBUTE] == shown.view
        written = np.asarray(header["chromaticities"], dtype=np.float64)
        assert np.allclose(written, exr.REC709_CHROMATICITIES, atol=1e-6)

    def test_a_display_of_other_primaries_states_none_rather_than_a_guess(self, tmp_path: Path) -> None:
        path = tmp_path / "frame.exr"
        shown = clf.ShotColor(display="P3-D65 - Display", view="ACES 2.0 - SDR 100 nits (P3 D65)")
        exr.write_frame(path, image(), shot_color=shown, display_referred=True)
        with OpenEXR.File(str(path)) as handle:
            assert "chromaticities" not in handle.header()

    def test_a_frame_with_no_colorspace_is_not_display_referred(self, tmp_path: Path) -> None:
        path = tmp_path / "frame.exr"
        channels = {"RGB": image(channels=3).astype(np.float16)}
        OpenEXR.File({"compression": OpenEXR.ZIP_COMPRESSION}, channels).write(str(path))
        assert not exr.is_display_referred(path)

    def test_primaries_are_written(self, tmp_path: Path) -> None:
        path = tmp_path / "frame.exr"
        exr.write_frame(path, image())
        with OpenEXR.File(str(path)) as handle:
            written = handle.header()["chromaticities"]
        assert np.allclose(np.asarray(written, dtype=np.float64), exr.CHROMATICITIES, atol=1e-6)

    def test_the_primaries_are_ap1_and_not_rec709(self, tmp_path: Path) -> None:
        """Written out rather than read off the constant: that constant is the file's

        only claim to being ACEScg, and a regression to sRGB's red at 0.64 is exactly
        the kind a test that reads the constant back cannot see.
        """
        path = tmp_path / "frame.exr"
        exr.write_frame(path, image())
        with OpenEXR.File(str(path)) as handle:
            red_x, red_y, *_ = np.asarray(handle.header()["chromaticities"], dtype=np.float64)
        assert (red_x, red_y) == pytest.approx((0.713, 0.293), abs=1e-6)


class TestProvenance:
    """What a graded plate says was done to it. COLOR_AND_FORMAT section 1.

    A delivered EXR leaves the tool and the studio, so the header is the only record a
    facility with no color session has. These assert the file, not the dict.
    """

    def shot_color(self, tmp_path: Path) -> clf.ShotColor:
        return clf.ShotColor(
            source_encoding="S-Log3 S-Gamut3.Cine",
            source_encoding_origin="AMF",
            looks=(
                GradeLook("look", "ACES 1.3 Reference Gamut Compression"),
                GradeLook("clf", str(tmp_path / "C4261_1_ClipGraph_CorrectorNode_1.clf")),
            ),
            amf="Tool_Test2_turnover097_DailiesRequest_C4261_1_2026-09-28_180306Z.amf",
        )

    def written(self, tmp_path: Path) -> dict[str, object]:
        path = tmp_path / "frame.exr"
        exr.write_frame(path, image(), shot_color=self.shot_color(tmp_path))
        with OpenEXR.File(str(path)) as handle:
            return dict(handle.header())

    def test_the_amf_it_came_from_is_named(self, tmp_path: Path) -> None:
        assert self.written(tmp_path)[exr.AMF_ATTRIBUTE] == self.shot_color(tmp_path).amf

    def test_the_looks_are_named_in_order_clfs_by_file_name(self, tmp_path: Path) -> None:
        """What a human compares against the AMF: no paths from this machine."""
        assert self.written(tmp_path)[exr.LOOKS_ATTRIBUTE] == (
            "ACES 1.3 Reference Gamut Compression; C4261_1_ClipGraph_CorrectorNode_1.clf"
        )

    def test_a_plate_with_no_look_carries_no_looks_attribute(self, tmp_path: Path) -> None:
        path = tmp_path / "frame.exr"
        exr.write_frame(path, image(), shot_color=clf.ShotColor(source_encoding="ACEScct"))
        with OpenEXR.File(str(path)) as handle:
            header = handle.header()
        assert exr.LOOKS_ATTRIBUTE not in header and exr.AMF_ATTRIBUTE not in header

    def test_a_frame_carries_its_own_timecode(self, tmp_path: Path) -> None:
        path = tmp_path / "frame.exr"
        exr.write_frame(path, image(), timecode_frames=ONE_HOUR + 12, fps=FPS)
        assert exr.read_header(path).timecode == "01:00:00:12"

    def test_timecode_round_trips_through_the_reader(self, tmp_path: Path) -> None:
        path = tmp_path / "frame.exr"
        exr.write_frame(path, image(), timecode_frames=ONE_HOUR, fps=FPS)
        assert exr.start_timecode_frames(path, FPS) == ONE_HOUR

    def test_no_timecode_is_written_when_the_source_had_none(self, tmp_path: Path) -> None:
        """QC-028 says a source without timecode is a warning, not an invention."""
        path = tmp_path / "frame.exr"
        exr.write_frame(path, image())
        assert exr.read_header(path).timecode is None


class TestReadPixels:
    def test_reads_what_was_written(self, tmp_path: Path) -> None:
        path = tmp_path / "frame.exr"
        row = np.linspace(0.0, 4.0, 24, dtype=np.float32)
        source = np.repeat(np.tile(row, (16, 1))[:, :, None], 3, axis=2)
        exr.write_frame(path, source)
        read = exr.read_pixels(path)
        assert read.shape == (16, 24, 3)
        assert read.dtype == np.float32
        assert np.allclose(read, source, rtol=0.01, atol=0.002)

    def test_scene_linear_highlights_survive_the_round_trip(self, tmp_path: Path) -> None:
        path = tmp_path / "frame.exr"
        exr.write_frame(path, image(value=64.0))
        assert exr.read_pixels(path).max() == pytest.approx(64.0, rel=1e-2)

    def test_a_value_past_half_is_clamped_not_infinite(self, tmp_path: Path) -> None:
        """F28: 1e6 cast to half is inf, which a comp multiplies into its neighbours."""
        path = tmp_path / "frame.exr"
        exr.write_frame(path, image(value=1e6))
        read = exr.read_pixels(path)
        assert np.isfinite(read).all()
        assert read.max() > 60000  # DWAA is lossy, so near the ceiling rather than on it

    def test_alpha_comes_back(self, tmp_path: Path) -> None:
        path = tmp_path / "frame.exr"
        exr.write_frame(path, image(channels=4))
        assert exr.read_pixels(path).shape[2] == 4

    def test_reads_a_sequence_written_by_the_fixture(self, tmp_path: Path) -> None:
        """The fixture writes ZIP, not DWAA, so this also covers a foreign compression."""
        sequence = fixtures.make_exr_sequence(tmp_path, count=2)
        pixels = exr.read_pixels(sequence.path_for(sequence.first))
        assert pixels.shape == (sequence.height, sequence.width, 3)

    def test_a_missing_file_is_an_exr_error(self, tmp_path: Path) -> None:
        with pytest.raises(exr.ExrError, match="could not read pixels"):
            exr.read_pixels(tmp_path / "absent.exr")

    def test_a_file_without_color_channels_is_an_exr_error(self, tmp_path: Path) -> None:
        path = tmp_path / "depth.exr"
        OpenEXR.File({}, {"Z": np.zeros((8, 8), dtype=np.float32)}).write(str(path))
        with pytest.raises(exr.ExrError, match="no RGB channels"):
            exr.read_pixels(path)

    def test_separate_channels_are_stacked(self, tmp_path: Path) -> None:
        path = tmp_path / "split.exr"
        plane = np.full((8, 8), 0.25, dtype=np.float32)
        OpenEXR.File({}, {"R": plane, "G": plane * 2, "B": plane * 3}).write(str(path))
        pixels = exr.read_pixels(path)
        assert pixels.shape == (8, 8, 3)
        assert pixels[0, 0].tolist() == pytest.approx([0.25, 0.5, 0.75])


def windowed(path: Path, data: tuple[tuple[int, int], tuple[int, int]], value: float = 0.5) -> Path:
    """A CG style frame: 100x50 display window, pixels only inside `data` (min, max corners)."""
    (x0, y0), (x1, y1) = data
    pixels = np.full((y1 - y0 + 1, x1 - x0 + 1, 3), value, dtype=np.float32)
    header = {
        "compression": OpenEXR.ZIP_COMPRESSION,
        "type": OpenEXR.scanlineimage,
        "dataWindow": data,
        "displayWindow": ((0, 0), (99, 49)),
    }
    with OpenEXR.File(header, {"RGB": pixels}) as handle:
        handle.write(str(path))
    return path


class TestADataWindowInsideTheDisplayWindow:
    """A CG render storing only a bounding box was read as the box and stretched across the
    frame ffprobe sized the job from (review, 2026-11-08)."""

    def test_the_box_lands_where_it_belongs_on_the_display_window(self, tmp_path: Path) -> None:
        pixels = exr.read_pixels(windowed(tmp_path / "cg.exr", ((30, 10), (69, 29))))
        assert pixels.shape == (50, 100, 3)
        ys, xs = np.nonzero(pixels[..., 0] > 0)
        assert [int(v) for v in (xs.min(), xs.max(), ys.min(), ys.max())] == [30, 69, 10, 29]
        assert pixels[10:30, 30:70].min() == pytest.approx(0.5)
        assert pixels.sum() == pytest.approx(0.5 * 40 * 20 * 3)

    def test_it_lands_where_ffmpeg_puts_it(self, tmp_path: Path) -> None:
        """A plate's EXRs and its reference's mp4 read the same file two ways (section 7)."""
        path = windowed(tmp_path / "cg.exr", ((30, 10), (69, 29)))
        command = ["ffmpeg", "-v", "error", "-i", str(path), "-f", "rawvideo", "-pix_fmt", "gbrpf32le", "-"]
        raw = subprocess.run(command, capture_output=True, check=True).stdout
        green = np.frombuffer(raw, dtype=np.float32).reshape(3, 50, 100)[0]
        assert np.array_equal(green > 0.25, exr.read_pixels(path)[..., 1] > 0.25)

    def test_what_lies_outside_the_display_window_is_cut_off(self, tmp_path: Path) -> None:
        pixels = exr.read_pixels(windowed(tmp_path / "overscan.exr", ((-10, -5), (109, 54))))
        assert pixels.shape == (50, 100, 3)
        assert pixels.min() == pytest.approx(0.5)

    def test_a_box_wholly_outside_is_an_empty_frame(self, tmp_path: Path) -> None:
        pixels = exr.read_pixels(windowed(tmp_path / "off.exr", ((200, 200), (209, 209))))
        assert pixels.shape == (50, 100, 3) and not pixels.any()


class TestDwaaIsLossy:
    """DWAA is a lossy codec, so a raw deliverable is not bit-identical to its source.

    COLOR_AND_FORMAT section 3 requires DWAA at 45 anyway, and section 1's "pixels in,
    pixels out" means no color transform is applied, not that the file is a byte copy.
    The error is relative, around a tenth of a percent, so QC cannot compare a rendered
    frame to its source by equality. QC-106 hashes the written file instead, which is
    sound because the encoder is deterministic.
    """

    def test_error_stays_near_a_tenth_of_a_percent(self, tmp_path: Path) -> None:
        path = tmp_path / "frame.exr"
        for value in (0.5, 64.0):
            exr.write_frame(path, image(value=value))
            error = abs(float(exr.read_pixels(path).mean()) - value)
            assert error <= value * 0.002, f"{value} came back off by {error}"

    def test_the_same_pixels_produce_the_same_bytes(self, tmp_path: Path) -> None:
        """QC-106 records a hash per frame, so a re-render has to be reproducible."""
        first, second = tmp_path / "a.exr", tmp_path / "b.exr"
        source = image(height=32, width=32)
        exr.write_frame(first, source, timecode_frames=ONE_HOUR, fps=FPS)
        exr.write_frame(second, source, timecode_frames=ONE_HOUR, fps=FPS)
        assert first.read_bytes() == second.read_bytes()


class TestDeliveryFrame:
    """A source frame becoming a delivered frame, which is what M3 does per frame."""

    def test_four_k_source_to_hd_delivery(self, tmp_path: Path) -> None:
        from proingest.core.resize import lanczos_resize

        source_path = tmp_path / "source.exr"
        exr.write_frame(source_path, image(height=216, width=384))

        delivered = tmp_path / "MELT0001_pl01_raw_HD_v01.1001.exr"
        exr.write_frame(
            delivered,
            lanczos_resize(exr.read_pixels(source_path), 192, 108),
            timecode_frames=ONE_HOUR,
            fps=FPS,
        )

        header = exr.read_header(delivered)
        assert header.resolution == (192, 108)
        assert header.compression == "DWAA_COMPRESSION"
        assert header.pixel_type == "float16"
        assert header.timecode == "01:00:00:00"
        assert exr.read_pixels(delivered).mean() == pytest.approx(0.5, abs=0.01)
