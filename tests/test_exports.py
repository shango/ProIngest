"""The QC log and the shot tracker (M4.3, QC_RULES "QC log structure").

The two sheets are tested from opposite directions. The QC log is ours, so the tests
ask whether it says what happened. The tracker is the studio's, so they mostly ask what
it does **not** write: 30 of its 39 columns belong to the vendor's team and a pasted row
that filled one would overwrite a fortnight of somebody else's tracking.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
from openpyxl import load_workbook

from proingest.core import exports, naming, qc
from proingest.core.models import (
    AudioInfo,
    Batch,
    ColorEffect,
    Deliverable,
    FrameRate,
    Grade,
    GradeLook,
    InOut,
    MediaInfo,
    QCResult,
    ShotRow,
    Turnover,
)
from tests.fixtures.names import identity_of

RATE_24 = FrameRate(24)
RATE_2398 = FrameRate(24000, 1001)


def deliverable(kind: str, name: str, res: str | None = None, **kwargs: object) -> Deliverable:
    return Deliverable(
        kind=kind,
        name=name,
        path=Path("/delivery/MELT/MELT0001") / name,
        version=1,
        res=res,
        status=kwargs.pop("status", "done"),  # type: ignore[arg-type]
        **kwargs,  # type: ignore[arg-type]
    )


def row(clip_name: str = "MELT0001_pl01", rate: FrameRate = RATE_24, **kwargs: object) -> ShotRow:
    """A delivered plate: 4k and HD sequences, both references, audio and side files."""
    built = ShotRow(
        turnover_id="turnover001",
        clip_name=clip_name,
        identity=identity_of(clip_name),
        media=MediaInfo(
            path=Path("/turnover/MELT0001_pl01.mov"),
            codec="prores",
            pixel_format="yuv444p12le",
            width=3840,
            height=2160,
            rate=rate,
            frame_count=240,
            start_frame=0,
            start_timecode=86400,
        ),
        snapshot=InOut(8, 231),
        current=InOut(8, 231),
        audio_path=Path("/turnover/MELT0001_pl01.wav"),
        audio=AudioInfo(
            path=Path("/turnover/MELT0001_pl01.wav"),
            duration_samples=448000,
            sample_rate=48000,
            channels=2,
            bit_depth=24,
        ),
    )
    built.deliverables = [
        deliverable("raw_dir", "MELT0001_pl01_raw_4k_v01", "4k", frame_count=224),
        deliverable("raw_dir", "MELT0001_pl01_raw_HD_v01", "HD", frame_count=224),
        deliverable("ref_mp4", "MELT0001_pl01_ref_4k_v01.mp4", "4k", checksum="aa"),
        deliverable("ref_mp4", "MELT0001_pl01_ref_HD_v01.mp4", "HD", checksum="bb"),
        deliverable("audio", "MELT0001_pl01_audio_v01.wav", checksum="cc"),
        deliverable("hdri_ref", "MELT0001_pl01_HDRI01_v01.mp4", checksum="dd"),
        deliverable("camdata", "MELT0001_pl01_camData_v01.txt", checksum="ee"),
    ]
    for key, value in kwargs.items():
        setattr(built, key, value)
    return built


def batch_of(*rows: ShotRow, name: str = "melt") -> Batch:
    return Batch(
        name=name,
        delivery_root=Path("/delivery"),
        turnovers=[Turnover(turnover_id="turnover001", folder=Path("/turnover"))],
        rows=list(rows),
    )


def sheet_rows(path: Path, title: str) -> list[list[object]]:
    return [list(values) for values in load_workbook(path)[title].values]


class TestReportPaths:
    def test_both_land_in_the_show_s_reports_folder(self) -> None:
        log, tracker = exports.report_paths(batch_of(row()), Path("/d"), date(2026, 9, 11))
        assert log.parent == Path("/d/MELT/_reports")
        assert tracker.parent == log.parent

    def test_the_names_carry_the_batch_and_the_date(self) -> None:
        log, tracker = exports.report_paths(batch_of(row()), Path("/d"), date(2026, 9, 11))
        assert log.name == "qc_ingest_log_melt_20260911.xlsx"
        assert tracker.name == "shot_tracker_melt_20260911.xlsx"

    def test_a_batch_with_no_shot_code_says_so(self) -> None:
        """There is no show to file under, and guessing one writes to the wrong place."""
        with pytest.raises(ValueError, match="no show"):
            exports.report_paths(batch_of(ShotRow(turnover_id="t", clip_name="junk")), Path("/d"))

    def test_a_corrected_shot_code_files_them_under_its_show(self) -> None:
        """Review, 2026-11-08: the deliverables go under the corrected code's show
        (`planner.effective_identity`), so the reports, the Fix-it report beside them and the
        stringout follow it, rather than the show of the code the CSV gave."""
        corrected = row(shot_code_override="MELT0001")
        corrected.identity = identity_of("MLET0001_pl01")
        log, _ = exports.report_paths(batch_of(corrected), Path("/d"), date(2026, 9, 11))
        assert log.parent == Path("/d/MELT/_reports")

    def test_a_correction_that_does_not_parse_names_no_show(self) -> None:
        """No name can be built from it, so nothing of that row is delivered under it."""
        broken = row(shot_code_override="not a code")
        with pytest.raises(ValueError, match="no show"):
            exports.report_paths(batch_of(broken), Path("/d"))
        log, _ = exports.report_paths(batch_of(broken, row("MELT0002_pl01")), Path("/d"))
        assert log.parent == Path("/d/MELT/_reports")

    def test_a_correction_is_read_under_the_show_pattern_given(self) -> None:
        corrected = row(shot_code_override="AB12C0001")
        with pytest.raises(ValueError, match="no show"):
            exports.report_paths(batch_of(corrected), Path("/d"))
        log, _ = exports.report_paths(batch_of(corrected), Path("/d"), show_pattern=r"[A-Z]{2}\d{2}[A-Z]")
        assert log.parent == Path("/d/AB12C/_reports")


class TestTheWrite:
    def test_both_files_land_atomically(self, tmp_path: Path) -> None:
        """Written to a temp name and renamed, like every deliverable: a crash mid-save
        must not leave a file that looks finished, and no temp name survives."""
        exports.write_qc_log(batch_of(row()), tmp_path / "r" / "log.xlsx")
        exports.write_shot_tracker(batch_of(row()), tmp_path / "r" / "tracker.xlsx")
        assert sorted(p.name for p in (tmp_path / "r").iterdir()) == ["log.xlsx", "tracker.xlsx"]

    def test_a_control_character_in_a_note_is_dropped_not_raised(self, tmp_path: Path) -> None:
        """F15: openpyxl refuses one, and the raise used to leave Run greyed for good."""
        noted = row(notes="sky \x07replace")
        written = exports.write_qc_log(batch_of(noted), tmp_path / "log.xlsx")
        assert written.is_file()


class TestQcLogSheets:
    @pytest.fixture
    def log(self, tmp_path: Path) -> Path:
        return exports.write_qc_log(batch_of(row()), tmp_path / "log.xlsx", date(2026, 9, 11))

    def test_the_summary_records_the_ffmpeg_version(self, log: Path) -> None:
        """PACKAGING.md: every QC log names the ffmpeg that made the deliverables."""
        summary = {line[0]: line[1] for line in sheet_rows(log, "Summary")}
        assert "ffmpeg version" in str(summary["ffmpeg"]).lower()

    def test_the_four_sheets(self, log: Path) -> None:
        """Side Files and Camera Data went on 2026-09-22; Issues came on 2026-10-07."""
        assert load_workbook(log).sheetnames == ["Summary", "Shots", "Issues", "Deliverables"]

    def test_the_summary_counts_what_ran(self, log: Path) -> None:
        summary: dict[object, object] = {key: value for key, value in sheet_rows(log, "Summary")[1:]}
        assert summary["Batch"] == "melt"
        assert summary["Rows"] == 1
        assert summary["Rows delivered"] == 1
        assert summary["Deliverables"] == 7

    def test_a_warning_renders_and_is_delivered_and_tracked(self, tmp_path: Path) -> None:
        """User, 2026-10-07: a plate outside the length limits is rendered as it is."""
        long = row(qc=[QCResult("QC-034", "warning", "row", "Plate was 260 frames on the timeline")])
        batch = batch_of(long)
        log = exports.write_qc_log(batch, tmp_path / "log.xlsx", date(2026, 10, 7))
        summary: dict[object, object] = {key: value for key, value in sheet_rows(log, "Summary")[1:]}
        assert (summary["Rows delivered"], summary["Rows held back"], summary["Rows failed"]) == (1, 0, 0)
        assert "QC bypassed (QC-074)" not in summary
        tracked = exports.tracker_rows(batch)
        assert len(tracked) == 1 and "MELT0001" in tracked[0]

    def test_a_red_warning_renders_and_is_delivered_and_tracked(self, tmp_path: Path) -> None:
        long = row(qc=[QCResult("QC-089", "error", "row", "EXR shot was 260 frames on the timeline")])
        batch = batch_of(long)
        log = exports.write_qc_log(batch, tmp_path / "log.xlsx", date(2026, 11, 5))
        summary: dict[object, object] = {key: value for key, value in sheet_rows(log, "Summary")[1:]}
        assert (summary["Rows delivered"], summary["Rows held back"]) == (1, 0)
        assert exports.issue_lines(batch)[0][5] == "rendered"
        assert len(exports.tracker_rows(batch)) == 1

    def test_a_row_with_an_error_is_held_back_and_untracked(self, tmp_path: Path) -> None:
        batch = batch_of(row(qc=[QCResult("QC-012", "error", "row", "no such file")]))
        log = exports.write_qc_log(batch, tmp_path / "log.xlsx", date(2026, 10, 7))
        summary: dict[object, object] = {key: value for key, value in sheet_rows(log, "Summary")[1:]}
        assert (summary["Rows held back"], summary["Rows failed"]) == (1, 0)
        assert exports.tracker_rows(batch) == []

    def test_the_issues_sheet_says_every_finding_in_words_and_what_it_did(self, tmp_path: Path) -> None:
        """User, 2026-10-07: "expand the qc list that gets exported afterward to pick up
        non-blocker issues"."""
        ungraded = QCResult("QC-009", "info", "row", "Clip ungraded in Resolve project: no AMF grades it")
        missing = QCResult("QC-012", "error", "row", "no such file")
        chain = QCResult("QC-048", "info", "row", "rendered through Apple Log to ACEScg")
        batch = batch_of(row(qc=[ungraded, chain]), row("MELT0002_pl01", qc=[missing]))
        log = exports.write_qc_log(batch, tmp_path / "log.xlsx", date(2026, 10, 7))
        header, *lines = sheet_rows(log, "Issues")
        assert tuple(header) == exports.ISSUES_HEADERS
        found = {line[3]: dict(zip(header, line, strict=True)) for line in lines}
        assert set(found) == {"QC-009", "QC-012"}, "QC-048 is a record, not an issue"
        assert found["QC-009"]["Message"] == ungraded.message
        assert found["QC-009"]["Effect"] == "rendered"
        assert found["QC-012"]["Effect"] == "held this shot back"
        assert found["QC-012"]["Shot code"] == "MELT0002"

    def test_only_a_delivery_root_error_says_it_stopped_the_run(self) -> None:
        """Review, 2026-11-08: QC-151 is batch scope too, and it stops no run."""
        batch = batch_of(row())
        batch.qc = [
            QCResult("QC-062", "error", "batch", "not writable"),
            QCResult("QC-151", "error", "batch", "x.mp4: does not parse as a delivery name"),
        ]
        effects = {line[3]: line[5] for line in exports.issue_lines(batch)}
        assert effects == {"QC-062": "stopped the run", "QC-151": ""}

    def test_a_moved_turnover_s_findings_say_it_was_held(self, tmp_path: Path) -> None:
        """Review, 2026-11-11: under QC-069 every row is held, and its findings read "rendered"."""
        noted = QCResult("QC-034", "warning", "row", "Plate was 260 frames on the timeline")
        waiting = row(qc=[noted])
        for item in waiting.deliverables:
            item.status = "planned"
        batch = batch_of(waiting)
        batch.turnovers[0].qc.append(QCResult("QC-069", "error", "turnover", "not there any more"))
        assert exports.issue_lines(batch)[1][5] == "held this shot back"
        log = exports.write_qc_log(batch, tmp_path / "log.xlsx", date(2026, 11, 11))
        summary: dict[object, object] = {key: value for key, value in sheet_rows(log, "Summary")[1:]}
        assert (summary["Rows held back"], summary["Rows delivered"]) == (1, 0)

    def test_a_skipped_shot_s_error_says_it_was_skipped(self) -> None:
        batch = batch_of(row(skipped=True, qc=[QCResult("QC-012", "error", "row", "no such file")]))
        assert exports.issue_lines(batch)[0][5] == "row skipped"

    def test_one_shots_row_per_shot(self, log: Path) -> None:
        rows = sheet_rows(log, "Shots")
        assert rows[0][:4] == ["Turnover", "Clip name", "Shot code", "Elem"]
        assert len(rows) == 2
        assert rows[1][:4] == ["turnover001", "MELT0001_pl01", "MELT0001", "pl01"]

    def test_the_shots_sheet_carries_timecode_as_well_as_frames(self, log: Path) -> None:
        """Frames are what the tool computes in; timecode is what a human reads."""
        header, values = sheet_rows(log, "Shots")
        row_of = dict(zip(header, values, strict=True))
        assert row_of["Turnover In"] == 8
        assert row_of["Turnover In TC"] == "01:00:00:08"

    def test_the_turnover_range_is_the_one_it_arrived_with_after_a_trim(self, tmp_path: Path) -> None:
        """Review, 2026-11-08: these columns were headed "Delivered" and held the snapshot,
        so after a trim they disagreed with the files. They are the turnover's range, as
        QC_RULES says, and Final In/Out is the trimmed one."""
        trimmed = row(current=InOut(12, 200), delivered_range=InOut(12, 200))
        path = exports.write_qc_log(batch_of(trimmed), tmp_path / "log.xlsx")
        header, values = sheet_rows(path, "Shots")
        row_of = dict(zip(header, values, strict=True))
        assert not any(str(key).startswith("Delivered") for key in header)
        assert (row_of["Turnover In"], row_of["Turnover Out"]) == (8, 231)
        assert (row_of["Final In"], row_of["Final Out"]) == (12, 200)

    def test_a_still_s_max_available_of_zero_is_written(self, tmp_path: Path) -> None:
        """Review, 2026-11-08: a one frame file's last frame is 0, which `or ""` blanked."""
        still = row("MELT0001_colorChart")
        assert still.media is not None
        still.media.frame_count = 1
        assert still.max_available_out == 0
        path = exports.write_qc_log(batch_of(still), tmp_path / "log.xlsx")
        header, values = sheet_rows(path, "Shots")
        assert dict(zip(header, values, strict=True))["Max available"] == 0

    @pytest.mark.parametrize("status", ["planned", "rendering"])
    def test_a_row_whose_render_did_not_finish_is_not_delivered(self, tmp_path: Path, status: str) -> None:
        """Review, 2026-11-08: after a Stop, a row with deliverables still planned or rendering
        was counted delivered. Only a row whose deliverables all landed is, as the tracker has it."""
        stopped = row()
        stopped.deliverables[1].status = status  # type: ignore[assignment]
        never_ran = row("MELT0002_pl01")
        never_ran.deliverables = []
        path = exports.write_qc_log(batch_of(row(), stopped, never_ran), tmp_path / "log.xlsx")
        summary: dict[object, object] = {key: value for key, value in sheet_rows(path, "Summary")[1:]}
        assert (summary["Rows delivered"], summary["Rows not rendered"], summary["Rows failed"]) == (1, 2, 0)

    def test_the_shots_sheet_names_the_encoding_the_clip_asked_for(self, tmp_path: Path) -> None:
        """Verbatim, because what QC-047 needs corrected is the string somebody typed."""
        named = row()
        named.source_encoding = "C-Log3"
        path = tmp_path / "log.xlsx"
        exports.write_qc_log(Batch(name="b", rows=[named]), path)
        header, values = sheet_rows(path, "Shots")
        assert dict(zip(header, values, strict=True))["Source encoding"] == "C-Log3"

    def test_the_color_column_says_what_the_grade_does(self, tmp_path: Path) -> None:
        """Q11 (user, 2026-12-04): the grade's shape and effect, in the scan's words."""
        graded = row()
        node = GradeLook("clf", "/t/C2153_1_ClipGraph_CorrectorNode_3.clf")
        effect = ColorEffect(contrast=1.19, brightness=0.77, warmth=-1.05, tint=0.0)
        graded.grade = Grade(amf=Path("/t/a.amf"), looks=(node,), effect=effect)
        path = tmp_path / "log.xlsx"
        exports.write_qc_log(Batch(name="b", rows=[graded, row("MELT0002_pl01")]), path)
        rows = sheet_rows(path, "Shots")
        column = rows[0].index("Color")
        said = "1 CLF node (3): raises contrast about 19%, about 0.8 stops brighter, much cooler"
        assert rows[1][column] == said
        assert not rows[2][column]

    def test_a_clip_that_named_no_encoding_leaves_the_column_empty(self, log: Path) -> None:
        header, values = sheet_rows(log, "Shots")
        assert not dict(zip(header, values, strict=True))["Source encoding"]

    def source_columns(self, path: Path) -> dict[str, object]:
        """The eight columns describing the file; Source encoding is the metadata's, not the file's."""
        header, values = sheet_rows(path, "Shots")
        described = zip(header, values, strict=True)
        return {
            str(key): value
            for key, value in described
            if str(key).startswith("Source ") and key != "Source encoding"
        }

    def test_the_shots_sheet_says_what_the_source_file_is(self, log: Path) -> None:
        """User, 2026-09-24: whoever checks a turnover sees whether it is usable for VFX.
        A tag the file does not state says so, rather than leaving a blank to wonder at."""
        assert self.source_columns(log) == {
            "Source codec": "prores",
            "Source pixel format": "yuv444p12le",
            "Source bit depth": 12,
            "Source chroma": "4:4:4",
            "Source primaries": "not stated",
            "Source transfer": "not stated",
            "Source matrix": "not stated",
            "Source range": "not stated",
        }

    def test_an_eight_bit_rec709_clip_is_visible_in_the_sheet(self, tmp_path: Path) -> None:
        """Turnover121's media: Resolve's 8 bit 4:2:0 H.264, labelled BT.709. Reported,
        never blocked; QC-020 is the rule that warns."""
        clip = row()
        assert clip.media is not None
        clip.media.codec, clip.media.pixel_format = "h264", "yuv420p"
        clip.media.color_primaries = clip.media.color_transfer = clip.media.color_space = "bt709"
        clip.media.color_range = "tv"
        path = tmp_path / "log.xlsx"
        exports.write_qc_log(Batch(name="b", rows=[clip]), path)
        assert self.source_columns(path) == {
            "Source codec": "h264",
            "Source pixel format": "yuv420p",
            "Source bit depth": 8,
            "Source chroma": "4:2:0",
            "Source primaries": "bt709",
            "Source transfer": "bt709",
            "Source matrix": "bt709",
            "Source range": "tv",
        }

    def test_a_row_with_no_media_leaves_the_source_columns_empty(self, tmp_path: Path) -> None:
        missing = row()
        missing.media = None
        path = tmp_path / "log.xlsx"
        exports.write_qc_log(Batch(name="b", rows=[missing]), path)
        assert not any(self.source_columns(path).values())

    def test_one_deliverables_row_each(self, log: Path) -> None:
        assert len(sheet_rows(log, "Deliverables")) == 8


class TestDeliverableRuleColumns:
    """One column per QC-1xx rule, which is what makes an NA mean anything."""

    def test_a_column_for_every_deliverable_rule(self, tmp_path: Path) -> None:
        log = exports.write_qc_log(batch_of(row()), tmp_path / "log.xlsx")
        header = sheet_rows(log, "Deliverables")[0]
        assert header[-len(qc.DELIVERABLE_RULES) :] == list(qc.DELIVERABLE_RULES)

    def test_a_rule_a_kind_does_not_owe_reads_na(self, tmp_path: Path) -> None:
        """An mp4 has no opinion about EXR compression, so QC-105 is NA and not PASS."""
        log = exports.write_qc_log(batch_of(row()), tmp_path / "log.xlsx")
        header, *rows = sheet_rows(log, "Deliverables")
        by_name = {Path(str(values[5])).name: dict(zip(header, values, strict=True)) for values in rows}
        assert by_name["MELT0001_pl01_ref_HD_v01.mp4"]["QC-105"] == "NA"
        assert by_name["MELT0001_pl01_raw_4k_v01"]["QC-105"] == "PASS"

    def test_a_recorded_failure_reads_fail(self, tmp_path: Path) -> None:
        target = row()
        target.deliverables[0].qc.append(
            QCResult("QC-102", "error", "deliverable", "frame numbering has a gap")
        )
        log = exports.write_qc_log(batch_of(target), tmp_path / "log.xlsx")
        header, *rows = sheet_rows(log, "Deliverables")
        assert dict(zip(header, rows[0], strict=True))["QC-102"] == "FAIL"

    def test_a_render_that_never_happened_is_na_for_everything_else(self, tmp_path: Path) -> None:
        target = row()
        target.deliverables[0].status = "failed"
        target.deliverables[0].qc.append(QCResult("QC-100", "error", "deliverable", "no file"))
        log = exports.write_qc_log(batch_of(target), tmp_path / "log.xlsx")
        header, *rows = sheet_rows(log, "Deliverables")
        first = dict(zip(header, rows[0], strict=True))
        assert first["QC-100"] == "FAIL"
        assert first["QC-101"] == "NA"


class TestShotTracker:
    @pytest.fixture
    def tracker(self, tmp_path: Path) -> Path:
        return exports.write_shot_tracker(batch_of(row()), tmp_path / "tracker.xlsx")

    def test_the_header_is_the_studio_s_own(self, tracker: Path) -> None:
        header = sheet_rows(tracker, "Shots")[0]
        assert len(header) == 39
        assert header[2] == "Shot Code (ABCD123)"
        assert header[34] == "Turnover Stringout (Edit)"

    def test_the_columns_the_tool_owns(self, tracker: Path) -> None:
        values = sheet_rows(tracker, "Shots")[1]
        assert values[2] == "MELT0001"
        assert values[3] == "MELT0001"
        assert values[4] == "MELT0001_pl01_ref_HD_v01.mp4"
        assert values[5] == "MELT0001_pl01_HDRI01_v01.mp4", "the HDRI's mp4 (user, 2026-10-30)"
        assert values[6] is None, "CAM Data likewise"

    def test_a_batch_from_before_names_the_exr_it_copied(self, tmp_path: Path) -> None:
        """Before 2026-10-30 the tool copied the HDRI EXR; an old batch's tracker still names it."""
        plate = row()
        plate.deliverables = [item for item in plate.deliverables if item.kind != "hdri_ref"]
        plate.deliverables.append(deliverable("hdri", "MELT0001_pl01_HDRI_v01.exr", checksum="dd"))
        tracker = exports.write_shot_tracker(batch_of(plate), tmp_path / "tracker.xlsx")
        assert sheet_rows(tracker, "Shots")[1][5] == "MELT0001_pl01_HDRI_v01.exr"

    def test_an_ldri_leaves_the_hdri_cell_empty(self, tmp_path: Path) -> None:
        """User, 2026-10-08: no LDRI column; an empty HDRI cell says there is no HDRI."""
        ldri = row(
            "MELT0001_pl01_LDRI_01_v01.jpg",
            identity=naming.ShotIdentity("MELT0001", naming.LDRI_KIND, "01"),
            csv_shot_type="LDRI",
            qc=[QCResult("QC-080", "info", "row", "an LDRI")],
            deliverables=[deliverable("hdri_ref", "MELT0001_pl01_LDRI01_v01.mp4", checksum="dd")],
        )
        plate = row()
        plate.deliverables = [item for item in plate.deliverables if item.kind != "hdri_ref"]
        tracker = exports.write_shot_tracker(batch_of(plate, ldri), tmp_path / "tracker.xlsx")
        values = sheet_rows(tracker, "Shots")[1]
        assert values[4] == "MELT0001_pl01_ref_HD_v01.mp4" and values[5] is None
        assert values[8] == "24"
        assert values[9] == "✓"

    def test_an_avid_reference_is_delivered_but_not_on_the_sheet(self, tmp_path: Path) -> None:
        """User, 2026-10-22: "avidRef doesn't get listed on the sheet." A shot whose only landed
        row is one gets no line."""
        avidref = row(
            "MELT0002_avidRef01_v01.mp4",
            identity=naming.ShotIdentity("MELT0002", naming.AVIDREF_KIND, "01"),
            deliverables=[deliverable("avidref", "MELT0002_avidRef01_v01.mp4", checksum="ee")],
        )
        tracker = exports.write_shot_tracker(batch_of(row(), avidref), tmp_path / "tracker.xlsx")
        assert [values[2] for values in sheet_rows(tracker, "Shots")[1:]] == ["MELT0001"]

    @pytest.mark.parametrize("kind", [naming.MEAS_KIND, naming.RECON_KIND])
    def test_a_measurement_or_recon_is_not_on_the_sheet_either(self, tmp_path: Path, kind: str) -> None:
        """The tracker has no column for either (assumed, OQ-88)."""
        name = f"MELT0002_{kind}01_v01.mp4"
        only = row(
            name,
            identity=naming.ShotIdentity("MELT0002", kind, "01"),
            deliverables=[deliverable("avidref", name)],
        )
        tracker = exports.write_shot_tracker(batch_of(row(), only), tmp_path / "tracker.xlsx")
        assert [values[2] for values in sheet_rows(tracker, "Shots")[1:]] == ["MELT0001"]

    def test_every_other_column_is_empty(self, tracker: Path) -> None:
        """The whole point: 30 columns belong to the vendor and a paste must not touch them."""
        values = sheet_rows(tracker, "Shots")[1]
        for index, value in enumerate(values):
            if index not in exports.TOOL_OWNED_COLUMNS and index != 0:
                assert value is None, f"column {index} ({exports.TRACKER_HEADERS[index]}) was written"

    def test_the_plate_video_is_the_hd_reference_not_the_4k(self, tracker: Path) -> None:
        """Every one of the 782 real values in the studio sheet is the HD one."""
        assert sheet_rows(tracker, "Shots")[1][4] == "MELT0001_pl01_ref_HD_v01.mp4"

    def test_the_plates_cell_names_each_resolution_that_landed(self, tracker: Path) -> None:
        assert sheet_rows(tracker, "Shots")[1][7] == "4K\nHD"

    def test_a_shot_with_only_4k_says_only_4k(self, tmp_path: Path) -> None:
        """No tick and no mark for the one that is missing (user, 2026-10-13)."""
        target = row()
        target.deliverables = [d for d in target.deliverables if d.res != "HD"]
        written = exports.write_shot_tracker(batch_of(target), tmp_path / "t.xlsx")
        assert sheet_rows(written, "Shots")[1][7] == "4K"

    def test_a_shot_with_only_hd_says_only_hd(self, tmp_path: Path) -> None:
        target = row()
        target.deliverables = [d for d in target.deliverables if d.res != "4k"]
        written = exports.write_shot_tracker(batch_of(target), tmp_path / "t.xlsx")
        assert sheet_rows(written, "Shots")[1][7] == "HD"

    def test_the_stringout_column_is_empty_until_one_is_written(self, tracker: Path) -> None:
        assert sheet_rows(tracker, "Shots")[1][34] is None

    def test_the_stringout_column_names_the_turnover_s_stringout(self, tmp_path: Path) -> None:
        """OQ-38, reopened 2026-09-25: the tool's own stringout of the shot's turnover."""
        batch = batch_of(row())
        name = "turnover001_09_23_2026_x_SO_v01.mp4"
        for turnover in batch.turnovers:
            turnover.stringout = Deliverable(kind="stringout", name=name, path=tmp_path / name, version=1)
        written = exports.write_shot_tracker(batch, tmp_path / "t.xlsx")
        assert sheet_rows(written, "Shots")[1][34] == name

    def test_a_23976_source_is_recorded_at_the_24_it_was_delivered_at(self, tmp_path: Path) -> None:
        """Every deliverable is written at 24 frame for frame (user, 2026-09-23)."""
        written = exports.write_shot_tracker(batch_of(row(rate=RATE_2398)), tmp_path / "t.xlsx")
        assert sheet_rows(written, "Shots")[1][8] == "24"

    def test_one_line_per_shot_code(self, tmp_path: Path) -> None:
        """The studio sheet is one line per shot; a shot's plates and stills are one line."""
        clean = row(clip_name="MELT0001_cp01")
        clean.deliverables = [deliverable("raw_dir", "MELT0001_cp01_raw_4k_v01", "4k")]
        other = row(clip_name="MELT0002_pl01")
        written = exports.write_shot_tracker(batch_of(clean, row(), other), tmp_path / "t.xlsx")
        lines = sheet_rows(written, "Shots")[1:]
        assert [line[2] for line in lines] == ["MELT0001", "MELT0002"]
        assert lines[0][4] == "MELT0001_pl01_ref_HD_v01.mp4", "described by its pl, not its cp"

    def test_a_shot_with_no_plate_has_no_plate_video_and_no_marks(self, tmp_path: Path) -> None:
        clean = row(clip_name="MELT0001_cp01")
        written = exports.write_shot_tracker(batch_of(clean), tmp_path / "t.xlsx")
        line = sheet_rows(written, "Shots")[1]
        assert line[4] is None
        assert line[7] is None
        assert line[9] is None

    def test_a_blocked_row_is_not_offered_for_pasting(self, tmp_path: Path) -> None:
        blocked = row()
        blocked.qc.append(QCResult("QC-066", "error", "row", "no event"))
        written = exports.write_shot_tracker(batch_of(blocked), tmp_path / "t.xlsx")
        assert len(sheet_rows(written, "Shots")) == 1

    def test_a_cancelled_or_failed_render_is_not_offered_for_pasting(self, tmp_path: Path) -> None:
        cancelled = row()
        cancelled.deliverables[0].status = "skipped"
        failed = row(clip_name="MELT0002_pl01")
        failed.deliverables[-1].status = "failed"
        written = exports.write_shot_tracker(batch_of(cancelled, failed), tmp_path / "t.xlsx")
        assert len(sheet_rows(written, "Shots")) == 1

    def test_a_skipped_row_is_not_offered_for_pasting(self, tmp_path: Path) -> None:
        """It delivered nothing, so it is not a shot in the delivery."""
        written = exports.write_shot_tracker(
            batch_of(row(), row(clip_name="MELT0002_pl01", skipped=True)), tmp_path / "t.xlsx"
        )
        assert len(sheet_rows(written, "Shots")) == 2
