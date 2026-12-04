"""Planning: the type table, output placement, and versioning.

Names are checked against the examples in docs/NAMING_SPEC.md sections 3 and 5. The
round-trip test is the one QC-151 will lean on: every planned name must read back as
the kind, resolution and version the planner intended.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from proingest.core import clf, color, naming, planner
from proingest.core.models import (
    Batch,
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
from proingest.core.naming import ShotIdentity
from tests.fixtures.names import identity_of

ROOT = Path("/delivery")
GRADE = Grade(
    amf=Path("/turnover/MELT0001_pl01.amf"),
    looks=(GradeLook("look", "ACES 1.3 Reference Gamut Compression"),),
    display="Gamma 2.2 Rec.709 - Display",
    view="ACES 2.0 - SDR 100 nits (Rec.709)",
)
GRADE_COLOR = clf.ShotColor(source_encoding="Apple Log", display="Gamma 2.2 Rec.709 - Display")
SHOT_DIR = ROOT / "MELT" / "MELT0001"
RATE = FrameRate(24)


def media(
    path: str = "/turnover/MELT0001_pl01.1001.exr",
    is_sequence: bool = True,
    has_audio: bool = False,
) -> MediaInfo:
    return MediaInfo(
        path=Path(path),
        codec="exr",
        pixel_format="gbrpf32le",
        width=3840,
        height=2160,
        rate=RATE,
        frame_count=300,
        start_frame=1001,
        is_sequence=is_sequence,
        has_audio=has_audio,
    )


def row(
    clip_name: str = "MELT0001_pl01",
    audio_path: Path | None = None,
    source: str = "/turnover/MELT0001_pl01.1001.exr",
    has_audio: bool = False,
    **overrides: object,
) -> ShotRow:
    built = ShotRow(
        turnover_id="t1",
        clip_name=clip_name,
        identity=identity_of(clip_name),
        media=media(source, has_audio=has_audio),
        snapshot=InOut(1001, 1240),
        current=InOut(1001, 1240),
        audio_path=audio_path,
    )
    for key, value in overrides.items():
        setattr(built, key, value)
    return built


def names(jobs: list[planner.DeliverableJob]) -> list[str]:
    return [job.name for job in jobs]


def kinds(jobs: list[planner.DeliverableJob]) -> list[str]:
    return [job.kind for job in jobs]


class TestAnHdriPreRender:
    """User, 2026-10-27: the HDRI's pre-render, which the stringout shows, is delivered as an
    mp4. User, 2026-10-30: only that; the EXR (or an LDRI's image) is Ben's to deliver by hand."""

    def hdri(
        self, kind: str, clip_name: str = "SECA0009_pl01_HDRI.exr", render: bool = True, file: bool = True
    ) -> ShotRow:
        graded = Grade(amf=Path("/t/x.amf"), input_transform="", looks=(GradeLook("clf", "/t/x.clf"),))
        return row(
            clip_name,
            identity=naming.ShotIdentity("SECA0009", kind, "02"),
            csv_shot_type=f"{kind}02",
            grade=graded,
            media=media("/t/hdri.exr" if kind == naming.HDRI_KIND else "/t/ldri.jpg", is_sequence=False)
            if file
            else None,
            hdri_render=replace(media("/t/hdri.mp4", is_sequence=False), start_frame=0, frame_count=48)
            if render
            else None,
        )

    def test_an_hdri_delivers_its_pre_render_graded_and_never_its_exr(self) -> None:
        jobs = planner.plan_row(self.hdri(naming.HDRI_KIND), ROOT, 1, shot_color=GRADE_COLOR).jobs
        assert [(job.kind, job.name) for job in jobs] == [("hdri_ref", "SECA0009_pl01_HDRI02_v01.mp4")]
        (mp4,) = jobs
        assert (mp4.source, mp4.in_frame, mp4.out_frame, mp4.audio_source, mp4.res) == (
            Path("/t/hdri.mp4"),
            0,
            47,
            None,
            None,
        )
        assert mp4.shot_color == replace(GRADE_COLOR, source_encoding="Linear Rec.709 (sRGB)")

    def test_an_ldri_pre_render_is_delivered_as_it_is(self) -> None:
        jobs = planner.plan_row(self.hdri(naming.LDRI_KIND), ROOT, 1, shot_color=GRADE_COLOR).jobs
        assert [job.name for job in jobs] == ["SECA0009_pl01_LDRI02_v01.mp4"]
        assert jobs[0].shot_color == clf.ShotColor(display=GRADE_COLOR.display)

    def test_no_pre_render_delivers_nothing(self) -> None:
        assert planner.plan_row(self.hdri(naming.HDRI_KIND, render=False), ROOT, 1).jobs == []

    def test_the_pre_render_is_delivered_with_no_exr_in_the_folder(self) -> None:
        """Turnover150 (2026-10-30): Ben delivers the EXR later, so the scan never found one."""
        jobs = planner.plan_row(self.hdri(naming.HDRI_KIND, file=False), ROOT, 1).jobs
        assert [job.name for job in jobs] == ["SECA0009_pl01_HDRI02_v01.mp4"]


class TestAnAvidRef:
    """User, 2026-10-22: "avidRef types are never processed to exr files." A movie is an mp4, a
    held still is delivered as it is, and neither is graded ("color is baked in")."""

    def avidref(self, path: str, is_sequence: bool = False) -> ShotRow:
        graded = Grade(amf=Path("/t/x.amf"), input_transform="", looks=(GradeLook("clf", "/t/x.clf"),))
        return row(
            identity=naming.ShotIdentity("MELT0001", naming.AVIDREF_KIND, "01"),
            grade=graded,
            media=media(path, is_sequence=is_sequence),
        )

    def test_a_mov_render_is_one_ungraded_mp4_over_its_cut(self) -> None:
        mov = self.avidref("/t/split diopter Render.mov")
        jobs = planner.plan_row(mov, ROOT, 1, shot_color=GRADE_COLOR).jobs
        assert names(jobs) == ["MELT0001_avidRef01_v01.mp4"]
        job = jobs[0]
        assert (job.kind, job.destination.parent, job.res) == ("avidref", SHOT_DIR, None)
        assert (job.in_frame, job.out_frame, job.audio_source) == (1001, 1240, None)
        assert job.shot_color == clf.ShotColor(display=GRADE_COLOR.display)

    def test_a_held_png_is_copied_under_its_own_extension(self) -> None:
        jobs = planner.plan_row(self.avidref("/t/frame.PNG"), ROOT, 1).jobs
        assert names(jobs) == ["MELT0001_avidRef01_v01.png"]
        assert (jobs[0].in_frame, jobs[0].out_frame) == (1001, 1001)

    @pytest.mark.parametrize("path", ["/t/frame.tif", "/t/frame.1001.exr"])
    def test_any_other_still_is_a_jpg_never_an_exr(self, path: str) -> None:
        jobs = planner.plan_row(self.avidref(path), ROOT, 1).jobs
        assert names(jobs) == ["MELT0001_avidRef01_v01.jpg"]

    def test_an_image_sequence_is_a_movie(self) -> None:
        jobs = planner.plan_row(self.avidref("/t/frame.1001.exr", is_sequence=True), ROOT, 1).jobs
        assert names(jobs) == ["MELT0001_avidRef01_v01.mp4"]
        assert (jobs[0].in_frame, jobs[0].out_frame) == (1001, 1240)

    def test_its_name_reads_back(self) -> None:
        for name in ("MELT0001_avidRef01_v03.mp4", "MELT0001_avidRef02_v01.jpg"):
            parsed = naming.parse_output_name(name)
            assert parsed is not None and parsed.kind == "avidref"
        assert naming.next_version(["MELT0001_avidRef01_v03.mp4"]) == 4

    @pytest.mark.parametrize(
        ("kind", "path", "name"),
        [
            (naming.MEAS_KIND, "/t/tape.mov", "MELT0001_meas02_v01.mp4"),
            (naming.RECON_KIND, "/t/set.JPG", "MELT0001_recon02_v01.jpg"),
            (naming.RECON_KIND, "/t/set.dng", "MELT0001_recon02_v01.jpg"),
        ],
    )
    def test_a_measurement_or_recon_is_delivered_the_same_way(self, kind: str, path: str, name: str) -> None:
        """User, 2026-10-27: "If the file on the timeline is a still, deliver a still, if the
        file is a movie, deliver an mp4", never color corrected."""
        shot = replace(self.avidref(path), identity=naming.ShotIdentity("MELT0001", kind, "02"))
        jobs = planner.plan_row(shot, ROOT, 1, shot_color=GRADE_COLOR).jobs
        assert names(jobs) == [name] and jobs[0].kind == "avidref"
        assert jobs[0].shot_color == clf.ShotColor(display=GRADE_COLOR.display)
        parsed = naming.parse_output_name(name)
        assert parsed is not None and (parsed.kind, parsed.aux, parsed.aux_index) == ("avidref", kind, "02")


class TestTypeTable:
    def test_plate_delivers_two_sequences_two_refs_and_audio(self) -> None:
        plan = planner.plan_row(row(audio_path=Path("/turnover/MELT0001_pl01.wav")), ROOT, 1)
        assert names(plan.jobs) == [
            "MELT0001_pl01_raw_4k_v01",
            "MELT0001_pl01_raw_HD_v01",
            "MELT0001_pl01_ref_4k_v01.mp4",
            "MELT0001_pl01_ref_HD_v01.mp4",
            "MELT0001_pl01_audio_v01.wav",
        ]

    @pytest.mark.parametrize("elem_type", ["cp", "el", "wit"])
    def test_every_other_type_delivers_the_four_picture_outputs(self, elem_type: str) -> None:
        clip = f"MELT0001_{elem_type}01"
        plan = planner.plan_row(row(clip, audio_path=Path("/turnover/audio.wav")), ROOT, 1)
        assert kinds(plan.jobs) == ["raw_dir", "raw_dir", "ref_mp4", "ref_mp4"]
        assert all(job.name.startswith(f"MELT0001_{elem_type}01_") for job in plan.jobs)

    def test_witness_cam_is_a_sequence_like_the_others(self) -> None:
        """OQ-5, confirmed by the user 2026-09-11: `wit` is a normal deliverable treated
        like any other clip, so its raw output is a sequence. The spec PDF omits its frame
        range, which reads as though it meant something; it does not.
        """
        plan = planner.plan_row(row("MELT0001_wit01"), ROOT, 1)
        assert "MELT0001_wit01_raw_4k_v01" in names(plan.jobs)

    def test_a_witness_cam_is_named_under_the_plate_it_covers(self) -> None:
        """User, 2026-10-23: `pl02_wit01` in the CSV, `_pl02_wit01_` in all four names."""
        witness = row("MELT0001_wit01", identity=ShotIdentity("MELT0001", "wit", "01", plate="pl02"))
        assert names(planner.plan_row(witness, ROOT, 1).jobs) == [
            "MELT0001_pl02_wit01_raw_4k_v01",
            "MELT0001_pl02_wit01_raw_HD_v01",
            "MELT0001_pl02_wit01_ref_4k_v01.mp4",
            "MELT0001_pl02_wit01_ref_HD_v01.mp4",
        ]

    def test_resolutions_are_exact(self) -> None:
        plan = planner.plan_row(row(), ROOT, 1)
        sizes = {job.res: job.target_size for job in plan.jobs if job.res}
        assert sizes == {"4k": (3840, 2160), "HD": (1920, 1080)}


class TestPlacement:
    def test_deliverables_land_in_the_shot_folder(self) -> None:
        plan = planner.plan_row(row(), ROOT, 1)
        assert {job.destination.parent for job in plan.jobs} == {SHOT_DIR}

    def test_temp_name_is_the_final_name_plus_part(self) -> None:
        plan = planner.plan_row(row(), ROOT, 1)
        for job in plan.jobs:
            assert job.temp == job.destination.with_name(job.name + ".part")

    def test_a_part_leftover_never_parses_as_a_delivery(self) -> None:
        plan = planner.plan_row(row(), ROOT, 1)
        assert all(naming.parse_output_name(job.temp.name) is None for job in plan.jobs)


class TestFrameRange:
    def test_picture_jobs_carry_the_current_in_out(self) -> None:
        plan = planner.plan_row(row(current=InOut(1050, 1169)), ROOT, 1)
        picture = [job for job in plan.jobs if job.kind in ("raw_dir", "ref_mp4")]
        assert all((job.in_frame, job.out_frame) == (1050, 1169) for job in picture)
        assert all(job.frame_count == 120 for job in picture)

    def test_output_frames_start_at_1001(self) -> None:
        job = planner.plan_row(row(current=InOut(1050, 1169)), ROOT, 1).jobs[0]
        assert job.frame_path(1001).name == "MELT0001_pl01_raw_4k_v01.1001.exr"
        assert job.source_frame(1001) == 1050
        assert job.source_frame(1120) == 1169

    def test_frames_are_written_into_the_temp_folder(self) -> None:
        job = planner.plan_row(row(), ROOT, 1).jobs[0]
        assert job.frame_path(1001, temp=True) == (
            SHOT_DIR / "MELT0001_pl01_raw_4k_v01.part" / "MELT0001_pl01_raw_4k_v01.1001.exr"
        )

    def test_only_a_sequence_has_frame_paths(self) -> None:
        mp4 = next(job for job in planner.plan_row(row(), ROOT, 1).jobs if job.kind == "ref_mp4")
        with pytest.raises(ValueError, match="not a sequence"):
            mp4.frame_path(1001)


class TestAudio:
    def test_audio_comes_from_the_associated_clip(self) -> None:
        wav = Path("/turnover/MELT0001_pl01.wav")
        plan = planner.plan_row(row(audio_path=wav), ROOT, 1)
        audio = next(job for job in plan.jobs if job.kind == "audio")
        assert audio.source == wav
        assert audio.destination == SHOT_DIR / "MELT0001_pl01_audio_v01.wav"

    def test_audio_inside_the_picture_container_is_used_when_there_is_no_clip(self) -> None:
        """COLOR_AND_FORMAT section 3: extract it rather than deliver no audio."""
        plan = planner.plan_row(row(source="/turnover/MELT0001_pl01.mov", has_audio=True), ROOT, 1)
        audio = next(job for job in plan.jobs if job.kind == "audio")
        assert audio.source == Path("/turnover/MELT0001_pl01.mov")

    def test_no_audio_anywhere_means_no_audio_job(self) -> None:
        plan = planner.plan_row(row(), ROOT, 1)
        assert "audio" not in kinds(plan.jobs)

    def test_only_the_plate_delivers_audio(self) -> None:
        plan = planner.plan_row(row("MELT0001_cp01", audio_path=Path("/t/a.wav")), ROOT, 1)
        assert "audio" not in kinds(plan.jobs)

    @pytest.mark.parametrize("clip", ["MELT0001_cp01", "MELT0001_el01"])
    def test_a_non_plate_reference_is_silent(self, clip: str) -> None:
        """Only a plate comes with audio; a cp or el that has some is ignored (user,
        2026-09-23), whether it is a clip beside it or a track inside its own file."""
        for plan in (
            planner.plan_row(row(clip, audio_path=Path("/t/a.wav")), ROOT, 1),
            planner.plan_row(row(clip, source=f"/turnover/{clip}.mov", has_audio=True), ROOT, 1),
        ):
            assert plan.jobs and all(job.audio_source is None for job in plan.jobs)

    def test_reference_mp4s_carry_the_audio_to_mux(self) -> None:
        wav = Path("/turnover/MELT0001_pl01.wav")
        plan = planner.plan_row(row(audio_path=wav), ROOT, 1)
        for job in plan.jobs:
            assert job.audio_source == (wav if job.kind == "ref_mp4" else None)


class TestAFreeze:
    """An M2 at speed 0: a one-frame EXR and a reference holding it for five seconds."""

    def test_the_exr_is_one_frame_and_the_reference_is_held(self) -> None:
        held = row("MELT0001_cp01", current=InOut(1042, 1042), freeze=True)
        plan = planner.plan_row(held, ROOT, 1)
        for job in plan.jobs:
            assert job.frame_count == 1
            if job.kind == "ref_mp4":
                assert job.hold_frames == 5 * 24 and job.written_frames == 120
            else:
                assert job.hold_frames == 0 and job.written_frames == 1

    def test_a_frozen_plate_delivers_no_sound(self) -> None:
        held = row(audio_path=Path("/t/a.wav"), current=InOut(1042, 1042), freeze=True)
        plan = planner.plan_row(held, ROOT, 1)
        assert "audio" not in kinds(plan.jobs)
        assert all(job.audio_source is None for job in plan.jobs)


class TestAuxStills:
    def test_reference_still_delivers_one_4k_exr(self) -> None:
        plan = planner.plan_row(row("MELT0001_pl01_colorChart_01"), ROOT, 1)
        assert names(plan.jobs) == ["MELT0001_colorChart_01_4k_v01.exr"]
        assert plan.jobs[0].res == "4k"

    @pytest.mark.parametrize("aux", naming.AUX_NAMES)
    def test_every_aux_name(self, aux: str) -> None:
        plan = planner.plan_row(row(f"MELT0001_pl01_{aux}_01"), ROOT, 1)
        assert names(plan.jobs) == [f"MELT0001_{aux}_01_4k_v01.exr"]

    def test_only_the_first_frame_of_the_clip_is_used(self) -> None:
        plan = planner.plan_row(row("MELT0001_pl01_greyBall_01", current=InOut(1005, 1030)), ROOT, 1)
        job = plan.jobs[0]
        assert (job.in_frame, job.out_frame) == (1005, 1005)
        assert job.frame_count == 1

    def test_an_aux_clip_delivers_nothing_else(self) -> None:
        plan = planner.plan_row(row("MELT0001_pl01_sizeRef_01", audio_path=Path("/t/a.wav")), ROOT, 1)
        assert kinds(plan.jobs) == ["aux_still"]


class TestVersioning:
    def test_first_delivery_is_v01(self, tmp_path: Path) -> None:
        assert planner.resolve_version(tmp_path / "nothing_here") == 1
        assert planner.resolve_version(tmp_path) == 1

    def test_next_version_is_one_past_the_highest(self, tmp_path: Path) -> None:
        (tmp_path / "MELT0001_pl01_raw_4k_v01").mkdir()
        (tmp_path / "MELT0001_pl01_ref_HD_v03.mp4").touch()
        assert planner.resolve_version(tmp_path) == 4

    def test_a_part_leftover_does_not_inflate_the_version(self, tmp_path: Path) -> None:
        (tmp_path / "MELT0001_pl01_raw_4k_v01").mkdir()
        (tmp_path / "MELT0001_pl01_raw_4k_v09.part").mkdir()
        (tmp_path / "notes_v12.txt").touch()
        assert planner.resolve_version(tmp_path) == 2

    def test_every_element_of_a_shot_shares_one_version(self, tmp_path: Path) -> None:
        shot = tmp_path / "MELT" / "MELT0001"
        shot.mkdir(parents=True)
        (shot / "MELT0001_cp01_raw_4k_v01").mkdir()

        batch = Batch(rows=[row("MELT0001_pl01"), row("MELT0001_cp01")])
        jobs = planner.plan_batch(batch, tmp_path)
        assert {job.version for job in jobs} == {2}

    def test_a_different_shot_versions_independently(self, tmp_path: Path) -> None:
        shot = tmp_path / "MELT" / "MELT0001"
        shot.mkdir(parents=True)
        (shot / "MELT0001_pl01_raw_4k_v01").mkdir()

        batch = Batch(rows=[row("MELT0001_pl01"), row("MELT0002_pl01")])
        planner.plan_batch(batch, tmp_path)
        assert [job.version for job in batch.rows[0].deliverables] == [2, 2, 2, 2]
        assert [job.version for job in batch.rows[1].deliverables] == [1, 1, 1, 1]

    def test_existing_versions_are_reported_on_the_row(self, tmp_path: Path) -> None:
        shot = tmp_path / "MELT" / "MELT0001"
        shot.mkdir(parents=True)
        (shot / "MELT0001_pl01_raw_4k_v02").mkdir()

        batch = Batch(rows=[row()])
        planner.plan_batch(batch, tmp_path)
        results = [result for result in batch.rows[0].qc if result.rule_id == "QC-060"]
        assert len(results) == 1
        assert "v02" in results[0].message and "v03" in results[0].message

    def test_no_warning_on_a_first_delivery(self, tmp_path: Path) -> None:
        batch = Batch(rows=[row()])
        planner.plan_batch(batch, tmp_path)
        assert batch.rows[0].qc == []


class TestShotCodeCorrection:
    def test_a_corrected_code_renames_every_deliverable(self) -> None:
        plan = planner.plan_row(row(shot_code_override="MELT0009"), ROOT, 1)
        assert names(plan.jobs)[0] == "MELT0009_pl01_raw_4k_v01"
        assert plan.jobs[0].destination.parent == ROOT / "MELT" / "MELT0009"

    def test_the_element_still_comes_from_the_clip_name(self) -> None:
        identity = planner.effective_identity(row("MELT0001_cp02", shot_code_override="ABC1234"))
        assert identity is not None
        assert identity.shot_code == "ABC1234"
        assert identity.elem == "cp02"

    def test_a_correction_that_does_not_parse_names_nothing(self) -> None:
        assert planner.effective_identity(row(shot_code_override="melt1")) is None
        assert planner.plan_row(row(shot_code_override="melt1"), ROOT, 1).jobs == []


class TestAnErrorHoldsOneShot:
    """User, 2026-10-07: "nothing prevents rendering an entire batch or turnover". A row's
    error holds that row back until it is fixed and re-scanned; every other row renders."""

    def batch(self, *rows: ShotRow, turnover_qc: list[QCResult] | None = None) -> Batch:
        return Batch(turnovers=[Turnover("t1", Path("/turnover"), qc=turnover_qc or [])], rows=list(rows))

    def test_a_warning_renders(self, tmp_path: Path) -> None:
        long = row(qc=[QCResult("QC-034", "warning", "row", "Plate was 260 frames on the timeline")])
        assert planner.plan_batch(self.batch(long), tmp_path)

    @pytest.mark.parametrize("rule_id", ["QC-012", "QC-046", "QC-075", "QC-999"])
    def test_an_error_holds_its_row(self, rule_id: str, tmp_path: Path) -> None:
        held = row(qc=[QCResult(rule_id, "error", "row", "held")])
        assert planner.holding_errors(held) == held.errors()
        assert planner.plan_batch(self.batch(held), tmp_path) == []

    def test_a_red_warning_renders(self, tmp_path: Path) -> None:
        long = row(qc=[QCResult("QC-089", "error", "row", "EXR shot was 260 frames on the timeline")])
        assert planner.holding_errors(long) == []
        assert planner.plan_batch(self.batch(long), tmp_path)

    def test_one_held_row_holds_back_no_other(self, tmp_path: Path) -> None:
        held = row(clip_name="MELT0002_pl01", qc=[QCResult("QC-012", "error", "row", "no file")])
        assert {job.shot_code for job in planner.plan_batch(self.batch(row(), held), tmp_path)} == {
            "MELT0001"
        }

    def test_a_missing_turnover_folder_holds_every_row_of_it(self, tmp_path: Path) -> None:
        """QC-069 is missing media for every row of that turnover."""
        moved = [QCResult("QC-069", "error", "turnover", "the folder is gone")]
        batch = self.batch(row(), turnover_qc=moved)
        assert planner.held_turnovers(batch) == {"t1"}
        assert planner.plan_batch(batch, tmp_path) == []

    @pytest.mark.parametrize("rule_id", ["QC-001", "QC-002", "QC-004"])
    def test_a_turnover_with_nothing_to_deliver_holds_the_rows_it_kept(
        self, rule_id: str, tmp_path: Path
    ) -> None:
        """Review, 2026-11-11 (C9): a re-scan that found no EDL keeps the old rows (UI_SPEC
        section 15), and Fix-it says every clip is held back, so none of them renders."""
        batch = self.batch(row(), turnover_qc=[QCResult(rule_id, "error", "turnover", "no EDL")])
        assert planner.held_turnovers(batch) == {"t1"}
        assert planner.plan_batch(batch, tmp_path) == []

    def test_any_other_turnover_error_holds_nothing(self, tmp_path: Path) -> None:
        said = [QCResult("QC-071", "error", "turnover", "the ALE does not match")]
        assert planner.plan_batch(self.batch(row(), turnover_qc=said), tmp_path)


class TestRowsThatOweNothing:
    def test_a_skipped_row(self) -> None:
        assert planner.plan_row(row(skipped=True), ROOT, 1).jobs == []

    def test_a_row_carrying_an_error(self) -> None:
        blocked = row(qc=[QCResult("QC-012", "error", "row", "no file")])
        assert planner.plan_row(blocked, ROOT, 1).jobs == []

    def test_a_warning_does_not_block(self) -> None:
        warned = row(qc=[QCResult("QC-021", "warning", "row", "integer container")])
        assert len(planner.plan_row(warned, ROOT, 1).jobs) == 4

    def test_a_row_whose_clip_name_never_parsed(self) -> None:
        assert planner.plan_row(row("scene_7_take_2"), ROOT, 1).jobs == []

    def test_a_row_with_no_media(self) -> None:
        assert planner.plan_row(row(media=None), ROOT, 1).jobs == []

    def test_planning_clears_a_previous_plan_from_a_row(self, tmp_path: Path) -> None:
        batch = Batch(rows=[row()])
        planner.plan_batch(batch, tmp_path)
        assert batch.rows[0].deliverables

        batch.rows[0].skipped = True
        planner.plan_batch(batch, tmp_path)
        assert batch.rows[0].deliverables == []


class TestPlanBatch:
    def test_the_batch_delivery_root_is_used_when_none_is_passed(self, tmp_path: Path) -> None:
        batch = Batch(delivery_root=tmp_path, rows=[row()])
        jobs = planner.plan_batch(batch)
        assert jobs[0].destination.is_relative_to(tmp_path)

    def test_no_delivery_root_at_all_is_an_error(self) -> None:
        with pytest.raises(ValueError, match="delivery root"):
            planner.plan_batch(Batch(rows=[row()]))

    def test_the_plan_is_recorded_on_the_row(self, tmp_path: Path) -> None:
        batch = Batch(delivery_root=tmp_path, rows=[row()])
        jobs = planner.plan_batch(batch)
        recorded = batch.rows[0].deliverables
        assert [item.name for item in recorded] == names(jobs)
        assert all(item.status == "planned" for item in recorded)
        assert recorded[0].frame_count == 240

    def test_a_recorded_plan_survives_the_batch_file(self, tmp_path: Path) -> None:
        batch = Batch(delivery_root=tmp_path, rows=[row()])
        planner.plan_batch(batch)
        restored = Batch.from_dict(batch.to_dict())
        assert restored.rows[0].deliverables == batch.rows[0].deliverables


class TestOutputNamesReadBack:
    """QC-151 in advance: what the planner writes must parse back to what it meant."""

    def test_every_planned_name_round_trips(self) -> None:
        plan = planner.plan_row(row(audio_path=Path("/t/a.wav")), ROOT, 4)
        for job in plan.jobs:
            parsed = naming.parse_output_name(job.name)
            assert parsed is not None, job.name
            assert parsed.kind == job.kind
            assert parsed.version == job.version
            assert parsed.res == job.res
            assert parsed.shot_code == job.shot_code
            assert parsed.elem == job.elem

    def test_a_planned_frame_reads_back_as_its_sequence(self) -> None:
        job = planner.plan_row(row(), ROOT, 2).jobs[0]
        parsed = naming.parse_output_name(job.frame_path(1001).name)
        assert parsed is not None
        assert (parsed.kind, parsed.res, parsed.version, parsed.frame) == ("raw_frame", "4k", 2, 1001)

    def test_aux_names_round_trip(self) -> None:
        job = planner.plan_row(row("MELT0001_pl01_mirrorBall_01", source="/t/x.exr"), ROOT, 1).jobs[0]
        parsed = naming.parse_output_name(job.name)
        assert parsed is not None
        assert parsed.kind == job.kind


class TestShotColorOnJobs:
    """Which chain each deliverable is rendered through. COLOR_AND_FORMAT section 1.

    A job is self contained, so the color rides on it. The one that matters here is
    the aux still: `colorChart`, `mirrorBall`, `greyBall` and `sizeRef` are the
    references a comp matches lighting against. An ungraded one lands in linear ACEScg;
    one Ben graded is delivered like a plate (user, 2026-12-01: "If the stills have been
    graded, yes").
    """

    def ingest(self, batch: Batch, tmp_path: Path) -> None:
        """Put a grade on each row, which is what the scan does from its AMF (`scan.Grades`)."""
        batch.turnovers.append(Turnover(turnover_id="turnover001", folder=tmp_path))
        for row_ in batch.rows:
            row_.grade = GRADE

    def test_a_picture_job_carries_the_amf_s_looks_and_display(self, tmp_path: Path) -> None:
        batch = Batch(name="b", rows=[row()], delivery_root=ROOT)
        self.ingest(batch, tmp_path)
        jobs = planner.plan_batch(batch)
        picture = [job for job in jobs if job.kind in ("raw_dir", "ref_mp4")]
        assert picture
        for job in picture:
            assert job.shot_color.looks == GRADE.looks
            assert (job.shot_color.display, job.shot_color.view) == (GRADE.display, GRADE.view)

    def test_a_graded_aux_still_carries_its_whole_color(self, tmp_path: Path) -> None:
        aux = row("MELT0001_pl01_colorChart_01", source_encoding="ACEScc")
        batch = Batch(name="b", rows=[aux], delivery_root=ROOT)
        self.ingest(batch, tmp_path)
        node = GradeLook("clf", "/turnover/MELT0001_pl01_1_ClipGraph_CorrectorNode_1.clf")
        aux.grade = replace(GRADE, looks=(*GRADE.looks, node))
        still = next(job for job in planner.plan_batch(batch) if job.kind == "aux_still")
        assert still.shot_color == clf.shot_color(aux)
        assert still.shot_color.lifted()

    def test_an_ungraded_aux_still_carries_its_input_transform_alone(self, tmp_path: Path) -> None:
        """The Reference Gamut Compress is no grade, so it lands in ACEScg as before."""
        aux = row("MELT0001_pl01_colorChart_01", source_encoding="ACEScc")
        batch = Batch(name="b", rows=[aux], delivery_root=ROOT)
        self.ingest(batch, tmp_path)
        jobs = planner.plan_batch(batch)
        still = next(job for job in jobs if job.kind == "aux_still")
        assert still.shot_color.looks == ()
        assert still.shot_color.source_encoding == "ACEScc"

    def test_without_an_ingest_every_job_plans_ungraded(self) -> None:
        """The same files in the same places; the grade is the only difference. With no
        AMF the references are seen through Ben's session's own output (2026-10-07)."""
        batch = Batch(name="b", rows=[row()], delivery_root=ROOT)
        jobs = planner.plan_batch(batch)
        pictures = [job for job in jobs if job.kind != "audio"]
        assert pictures and all(not job.shot_color.looks and not job.shot_color.amf for job in pictures)
        assert {(job.shot_color.display, job.shot_color.view) for job in pictures} == {color.DEFAULT_VIEW}

    def test_the_source_encoding_reaches_every_job_from_its_own_row(self) -> None:
        """Per clip, off the row the clip's metadata was read into (M4.6.1)."""
        batch = Batch(name="b", rows=[row(source_encoding="ACEScc")], delivery_root=ROOT)
        jobs = planner.plan_batch(batch)
        assert {job.shot_color.source_encoding for job in jobs} == {"ACEScc"}

    def test_the_config_s_own_spelling_reaches_the_job(self) -> None:
        """Resolved at plan time, so a worker is handed the canonical space."""
        batch = Batch(name="b", rows=[row(source_encoding="acescc")], delivery_root=ROOT)
        jobs = planner.plan_batch(batch)
        assert {job.shot_color.source_encoding for job in jobs} == {"ACEScc"}

    def test_a_name_that_does_not_resolve_leaves_the_job_naming_none(self) -> None:
        """`S-Log3` is not a color space. QC-047 reports it; the chain carries nothing."""
        batch = Batch(name="b", rows=[row(source_encoding="S-Log3")], delivery_root=ROOT)
        jobs = planner.plan_batch(batch)
        assert {job.shot_color.source_encoding for job in jobs} == {None}

    def test_where_the_name_came_from_reaches_every_job_too(self) -> None:
        """The resolved space loses the shooter's string, so the origin is what traces it."""
        scanned = row(source_encoding="ACEScc", source_encoding_origin="AMF")
        batch = Batch(name="b", rows=[scanned], delivery_root=ROOT)
        jobs = planner.plan_batch(batch)
        assert {job.shot_color.source_encoding_origin for job in jobs} == {"AMF"}

    def test_an_aux_still_carries_the_origin_as_well_as_the_encoding(self) -> None:
        """Its chain is the one the encoding is applied on, so its header states both."""
        aux = row(
            "MELT0001_pl01_colorChart_01",
            source_encoding="ACEScc",
            source_encoding_origin="AMF",
        )
        batch = Batch(name="b", rows=[aux], delivery_root=ROOT)
        jobs = planner.plan_batch(batch)
        still = next(job for job in jobs if job.kind == "aux_still")
        assert still.shot_color.source_encoding_origin == "AMF"

    def test_an_aux_still_is_decoded_with_its_own_matrix_and_range(self) -> None:
        """A full range file read as limited stretches the chart, which still looks like one."""
        aux = row("MELT0001_pl01_colorChart_01", source="/turnover/chart.mov")
        assert aux.media is not None
        aux.media = replace(aux.media, is_sequence=False, color_space="bt2020nc", color_range="pc")
        batch = Batch(name="b", rows=[aux], delivery_root=ROOT)
        still = next(job for job in planner.plan_batch(batch) if job.kind == "aux_still")
        assert (still.source_color_space, still.source_color_range) == ("bt2020nc", "pc")

    def test_two_rows_may_name_two_different_encodings(self) -> None:
        """A turnover may mix encodings freely, so nothing batch wide can stand in."""
        rows = [
            row("MELT0001_pl01", source_encoding="ACEScc"),
            row("MELT0002_pl01", source_encoding="S-Log3 S-Gamut3.Cine"),
        ]
        batch = Batch(name="b", rows=rows, delivery_root=ROOT)
        jobs = planner.plan_batch(batch)
        by_shot = {job.shot_code: job.shot_color.source_encoding for job in jobs}
        assert by_shot == {"MELT0001": "ACEScc", "MELT0002": "S-Log3 S-Gamut3.Cine"}

    def test_a_row_that_plans_nothing_keeps_the_grade_it_was_ingested_with(self, tmp_path: Path) -> None:
        """Planning does not own the grade: a skipped row is not un-graded."""
        skipped = row(skipped=True)
        batch = Batch(name="b", rows=[skipped], delivery_root=ROOT)
        self.ingest(batch, tmp_path)
        planner.plan_batch(batch)
        assert skipped.deliverables == []
        assert skipped.grade is GRADE


class TestTheShowPatternTravels:
    def test_every_job_carries_the_pattern_it_was_named_with(self) -> None:
        """F23: a worker reads its names back (QC-102), and read them with the default."""
        plan = planner.plan_row(row(), ROOT, 1, show_pattern="[A-Z]{2,6}")
        assert plan.jobs
        assert {job.show_pattern for job in plan.jobs} == {"[A-Z]{2,6}"}


class TestTheNextRun:
    """D11 and D12: what a Run does with a row the last run already touched."""

    def planned(self, tmp_path: Path) -> Batch:
        batch = Batch(rows=[row()])
        planner.plan_batch(batch, tmp_path)
        return batch

    def land(self, batch: Batch, *statuses: str) -> None:
        for item, status in zip(batch.rows[0].deliverables, statuses, strict=False):
            item.status = status  # type: ignore[assignment]
            if status == "done":
                item.path.parent.mkdir(parents=True, exist_ok=True)
                item.path.mkdir() if item.kind == "raw_dir" else item.path.touch()

    def test_a_complete_row_is_skipped_and_says_so(self, tmp_path: Path) -> None:
        batch = self.planned(tmp_path)
        self.land(batch, "done", "done", "done", "done")
        before = list(batch.rows[0].deliverables)
        assert planner.plan_batch(batch, tmp_path) == []
        assert batch.rows[0].deliverables == before
        assert [(r.rule_id, r.severity) for r in batch.rows[0].qc] == [("QC-061", "info")]

    def test_what_a_stopped_run_never_wrote_runs_at_the_same_version(self, tmp_path: Path) -> None:
        batch = self.planned(tmp_path)
        self.land(batch, "done", "done", "skipped", "planned")
        jobs = planner.plan_batch(batch, tmp_path)
        assert len(jobs) == 2
        assert {job.version for job in jobs} == {1}
        assert [d.status for d in batch.rows[0].deliverables] == ["done", "done", "planned", "planned"]

    def test_a_file_that_landed_under_a_stale_status_is_not_rendered_again(self, tmp_path: Path) -> None:
        """Review, 2026-11-08 (E1), case B: a batch saved after planning still says planned
        or skipped for files a run then landed, and re-planning them made `render._prepare`
        refuse an occupied destination (QC-100) until a Re-scan. A final name only exists
        after its checks (D11), so it landed."""
        batch = self.planned(tmp_path)
        items = batch.rows[0].deliverables
        for item in items[:2]:
            item.path.parent.mkdir(parents=True, exist_ok=True)
            item.path.mkdir() if item.kind == "raw_dir" else item.path.touch()
        items[1].status = "skipped"
        jobs = planner.plan_batch(batch, tmp_path)
        assert [job.destination for job in jobs] == [item.path for item in items[2:]]
        assert {job.version for job in jobs} == {1}
        assert [d.status for d in batch.rows[0].deliverables][:2] == ["done", "done"]

    def test_a_resumed_run_that_died_resumes_again_at_the_same_version(self, tmp_path: Path) -> None:
        """Review, 2026-11-08 (E1): run 1 stopped with two skipped; run 2 landed one of them
        and the app died before anything was saved, so the batch still says skipped."""
        batch = self.planned(tmp_path)
        self.land(batch, "done", "done", "skipped", "skipped")
        third = batch.rows[0].deliverables[2]
        third.path.mkdir() if third.kind == "raw_dir" else third.path.touch()
        jobs = planner.plan_batch(batch, tmp_path)
        assert [job.destination for job in jobs] == [batch.rows[0].deliverables[3].path]
        assert {job.version for job in jobs} == {1}

    def test_a_landed_file_deleted_since_is_rendered_again(self, tmp_path: Path) -> None:
        batch = self.planned(tmp_path)
        self.land(batch, "done", "done", "done", "done")
        first = batch.rows[0].deliverables[0].path
        first.rmdir() if first.is_dir() else first.unlink()
        jobs = planner.plan_batch(batch, tmp_path)
        assert [job.destination for job in jobs] == [first]

    def test_a_failed_row_waits_for_reset(self, tmp_path: Path) -> None:
        """D11: the editor fixes the cause and Re-scans first; the next Run does not retry blindly."""
        batch = self.planned(tmp_path)
        self.land(batch, "done", "failed", "done", "done")
        assert planner.plan_batch(batch, tmp_path) == []
        assert batch.rows[0].deliverables[1].status == "failed"

    def test_a_failed_row_re_scanned_runs_whole_at_the_next_version(self, tmp_path: Path) -> None:
        """User, 2026-09-25: Re-scan puts it back, and what landed at v01 makes this v02."""
        batch = self.planned(tmp_path)
        self.land(batch, "done", "failed", "done", "done")
        batch.rows[0].rerun = True
        jobs = planner.plan_batch(batch, tmp_path)
        assert len(jobs) == 4
        assert {job.version for job in jobs} == {2}

    def test_re_run_writes_the_next_version_and_is_consumed(self, tmp_path: Path) -> None:
        batch = self.planned(tmp_path)
        self.land(batch, "done", "done", "done", "done")
        batch.rows[0].rerun = True
        jobs = planner.plan_batch(batch, tmp_path)
        assert len(jobs) == 4
        assert {job.version for job in jobs} == {2}
        assert not batch.rows[0].rerun
        assert batch.rows[0].delivered_range == batch.rows[0].current


class TestAHoldKeepsWhatWasDelivered:
    """Review, 2026-11-11 (C1): a delivered row that owes nothing for one Run, skipped, held
    by an error, or in a turnover held back, keeps its record, so the Run after it does not
    write v02 of a shot that is already delivered."""

    def delivered(self, tmp_path: Path) -> Batch:
        batch = Batch(rows=[row()], turnovers=[Turnover("t1", tmp_path / "turnover")])
        planner.plan_batch(batch, tmp_path)
        for item in batch.rows[0].deliverables:
            item.status = "done"
            item.path.parent.mkdir(parents=True, exist_ok=True)
            item.path.mkdir() if item.kind == "raw_dir" else item.path.touch()
        return batch

    def assert_still_delivered(self, batch: Batch, tmp_path: Path) -> None:
        shot = batch.rows[0]
        assert [item.status for item in shot.deliverables] == ["done"] * 4
        assert shot.delivered_range == shot.current
        assert planner.plan_batch(batch, tmp_path) == []
        assert [r.rule_id for r in shot.qc] == ["QC-061"]

    def test_skipped_then_put_back(self, tmp_path: Path) -> None:
        batch = self.delivered(tmp_path)
        batch.rows[0].skipped = True
        assert planner.plan_batch(batch, tmp_path) == []
        batch.rows[0].skipped = False
        self.assert_still_delivered(batch, tmp_path)

    def test_held_by_an_error_for_one_run(self, tmp_path: Path) -> None:
        """Turnover161: a new EDL with no AMF held the shot by QC-046 for one Run."""
        batch = self.delivered(tmp_path)
        batch.rows[0].qc = [QCResult("QC-046", "error", "row", "no input transform")]
        assert planner.plan_batch(batch, tmp_path) == []
        batch.rows[0].qc = []
        self.assert_still_delivered(batch, tmp_path)

    @pytest.mark.parametrize("rule_id", ["QC-069", "QC-001"])
    def test_its_turnover_held_for_one_run(self, rule_id: str, tmp_path: Path) -> None:
        batch = self.delivered(tmp_path)
        batch.turnovers[0].qc = [QCResult(rule_id, "error", "turnover", "the folder is gone")]
        assert planner.plan_batch(batch, tmp_path) == []
        batch.turnovers[0].qc = []
        self.assert_still_delivered(batch, tmp_path)


class TestOneVersionPerShotPerRun:
    """NAMING_SPEC section 4: a shot's deliverables never disagree, a stopped run's rows
    included (review, 2026-11-08; OQ-95)."""

    def stopped_with_a_re_scanned_neighbor(self, tmp_path: Path) -> Batch:
        """pl01 stopped part way through v01; cp01 landed whole at v01 and was Re-scanned."""
        batch = Batch(rows=[row("MELT0001_pl01"), row("MELT0001_cp01")])
        planner.plan_batch(batch, tmp_path)
        for index, item in enumerate(batch.rows[0].deliverables + batch.rows[1].deliverables):
            if index in (2, 3):
                continue  # what pl01's stopped run never wrote
            item.status = "done"
            item.path.parent.mkdir(parents=True, exist_ok=True)
            item.path.mkdir() if item.kind == "raw_dir" else item.path.touch()
        batch.rows[1].rerun = True
        return batch

    def test_a_stopped_row_moves_with_its_shot_to_the_next_version(self, tmp_path: Path) -> None:
        batch = self.stopped_with_a_re_scanned_neighbor(tmp_path)
        jobs = planner.plan_batch(batch, tmp_path)
        assert {job.version for job in jobs} == {2}
        assert len(jobs) == 8, "both rows whole: what landed at v01 is a version the run does not finish"
        assert {d.version for r in batch.rows for d in r.deliverables} == {2}

    def test_a_stopped_row_alone_in_its_shot_still_finishes_where_it_stopped(self, tmp_path: Path) -> None:
        batch = self.stopped_with_a_re_scanned_neighbor(tmp_path)
        batch.rows[1].rerun = False  # cp01 complete: it is left alone and needs no version
        jobs = planner.plan_batch(batch, tmp_path)
        assert [job.version for job in jobs] == [1, 1]

    def test_two_shots_do_not_pull_each_other(self, tmp_path: Path) -> None:
        batch = self.stopped_with_a_re_scanned_neighbor(tmp_path)
        batch.rows[1] = row("MELT0002_cp01")
        jobs = planner.plan_batch(batch, tmp_path)
        assert (
            sorted((job.shot_code, job.version) for job in jobs)
            == [("MELT0001", 1)] * 2 + [("MELT0002", 1)] * 4
        )


class TestAnOldBatchsHdriCopy:
    """Before 0.5.53 an HDRI delivered its EXR as well as its pre-render's mp4 (kind `hdri`).
    Nothing plans that copy now, so one that never landed must not hold its row open
    (review, 2026-11-08)."""

    def hdri_row(self, tmp_path: Path, copy: str, mp4: str) -> ShotRow:
        built = TestAnHdriPreRender().hdri(naming.HDRI_KIND)
        shot = tmp_path / "SECA" / "SECA0009"
        shot.mkdir(parents=True)
        recorded = [
            Deliverable("hdri", "SECA0009_pl01_HDRI02_v01.exr", shot / "SECA0009_pl01_HDRI02_v01.exr", 1),
            Deliverable("hdri_ref", "SECA0009_pl01_HDRI02_v01.mp4", shot / "SECA0009_pl01_HDRI02_v01.mp4", 1),
        ]
        for item, status in zip(recorded, (copy, mp4), strict=True):
            item.status = status  # type: ignore[assignment]
            if status == "done":
                item.path.touch()
        built.deliverables = recorded
        return built

    def test_an_unlanded_copy_beside_a_landed_mp4_leaves_the_row_complete(self, tmp_path: Path) -> None:
        hdri = self.hdri_row(tmp_path, copy="planned", mp4="done")
        assert planner.plan_batch(Batch(rows=[hdri]), tmp_path) == []
        assert [d.kind for d in hdri.deliverables] == ["hdri_ref"]
        assert [r.rule_id for r in hdri.qc] == ["QC-061"]

    def test_an_unlanded_copy_beside_an_unlanded_mp4_runs_the_mp4_alone(self, tmp_path: Path) -> None:
        hdri = self.hdri_row(tmp_path, copy="skipped", mp4="planned")
        jobs = planner.plan_batch(Batch(rows=[hdri]), tmp_path)
        assert [(job.kind, job.version) for job in jobs] == [("hdri_ref", 1)]
        assert [d.kind for d in hdri.deliverables] == ["hdri_ref"]

    def test_a_landed_copy_stays_on_the_row_for_the_tracker(self, tmp_path: Path) -> None:
        hdri = self.hdri_row(tmp_path, copy="done", mp4="planned")
        jobs = planner.plan_batch(Batch(rows=[hdri]), tmp_path)
        assert [job.kind for job in jobs] == ["hdri_ref"]
        assert [(d.kind, d.status) for d in hdri.deliverables] == [("hdri", "done"), ("hdri_ref", "planned")]
