"""The headless `proingest scan` entry point (M1's definition of done)."""

from __future__ import annotations

import csv
import sys
from pathlib import Path

import OpenEXR
import pytest

from proingest.__main__ import _ProgressPrinter, main
from proingest.core import batchfile, expiry, exr, planner, platecsv, qc, render
from proingest.core.models import Batch, QCResult
from tests.fixtures import color as color_fixtures
from tests.fixtures import media as fixtures

FOLDER = "turnover001_02_23_2026_danielluckett"


class TestScanCommand:
    def test_clean_turnover_exits_zero(self, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
        folder = tmp_path / FOLDER
        fixtures.make_turnover(folder, shots=2, frames=4)
        rules = fixtures.write_rules_file(tmp_path / "rules.json")

        assert main(["scan", str(folder), "--rules", str(rules)]) == 0
        out = capsys.readouterr().out
        assert "MELT0001" in out
        assert "MELT0002" in out
        assert "2 rows, 0 errors, 0 warnings" in out

    def test_fixture_sized_media_is_reported_by_the_real_rules(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Without overrides the shipped thresholds apply, and 64x36 is not 4k. Both are
        warnings since 2026-10-07 (user): reported, and nothing is held back."""
        folder = tmp_path / FOLDER
        fixtures.make_turnover(folder, shots=1, frames=4)

        assert main(["scan", str(folder)]) == 0
        out = capsys.readouterr().out
        assert "QC-023" in out
        assert "QC-033" in out

    def test_a_rules_value_of_the_wrong_type_exits_two(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        folder = tmp_path / FOLDER
        fixtures.make_turnover(folder, shots=1, frames=4)
        rules = tmp_path / "rules.json"
        rules.write_text('{"target_resolution": 3840}', encoding="utf-8")

        assert main(["scan", str(folder), "--rules", str(rules)]) == 2
        assert capsys.readouterr().err.startswith("error:")

    def test_a_bad_rules_file_exits_two(self, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
        folder = tmp_path / FOLDER
        fixtures.make_turnover(folder, shots=1, frames=4)
        rules = tmp_path / "rules.json"
        rules.write_text('{"min_duraiton_frames": 4}', encoding="utf-8")

        assert main(["scan", str(folder), "--rules", str(rules)]) == 2
        assert "unknown rule settings: min_duraiton_frames" in capsys.readouterr().err

    def test_rules_are_saved_into_the_batch(self, tmp_path: Path) -> None:
        """A later `run` or `qc` must apply the same thresholds the scan did."""
        folder = tmp_path / FOLDER
        fixtures.make_turnover(folder, shots=1, frames=4)
        rules = fixtures.write_rules_file(tmp_path / "rules.json")
        target = tmp_path / "melt.pibatch"

        main(["scan", str(folder), "--rules", str(rules), "--save", str(target)])
        loaded = batchfile.load(target)
        assert qc.settings_for(loaded) == fixtures.SMALL_RULES

    def test_prints_the_turnover_header(self, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
        folder = tmp_path / FOLDER
        fixtures.make_turnover(folder, shots=1, frames=4)
        main(["scan", str(folder)])
        assert "turnover001  02_23_26  danielluckett" in capsys.readouterr().out

    def test_errors_exit_one(self, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
        """A row-level error is a non-zero exit so a script can react."""
        folder = tmp_path / FOLDER
        fixtures.make_turnover(folder, shots=1, frames=4)
        fixtures.make_meta_csv(folder / "metadata.csv", [("GONE_pl01", "MELT0001", "pl01")])
        fixtures.make_final_edl(folder / "FINAL_v01.edl", ["GONE_pl01"], duration=4)
        assert main(["scan", str(folder)]) == 1
        assert "QC-012" in capsys.readouterr().out

    def test_missing_folder_exits_two(self, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
        assert main(["scan", str(tmp_path / "absent")]) == 2
        assert "is not a directory" in capsys.readouterr().err

    def test_save_writes_a_loadable_batch(self, tmp_path: Path) -> None:
        folder = tmp_path / FOLDER
        fixtures.make_turnover(folder, shots=1, frames=4)
        target = tmp_path / "melt"

        main(["scan", str(folder), "--save", str(target), "--name", "melt"])
        loaded = batchfile.load(target.with_suffix(".pibatch"))
        assert loaded.name == "melt"
        assert len(loaded.rows) == 1

    def test_a_saved_batch_with_no_name_is_named_for_its_file(self, tmp_path: Path) -> None:
        """Review, 2026-11-11: it kept `untitled`, as the UI does not, and two untitled
        batches on one day wrote their reports over each other's."""
        folder = tmp_path / FOLDER
        fixtures.make_turnover(folder, shots=1, frames=4)
        target = tmp_path / "melt_day1.pibatch"

        main(["scan", str(folder), "--save", str(target)])
        assert batchfile.load(target).name == "melt_day1"

    def test_a_given_name_still_wins_over_the_file(self, tmp_path: Path) -> None:
        folder = tmp_path / FOLDER
        fixtures.make_turnover(folder, shots=1, frames=4)
        target = tmp_path / "melt_day1.pibatch"

        main(["scan", str(folder), "--save", str(target), "--name", "melt"])
        assert batchfile.load(target).name == "melt"


class TestARunStoppedPartWay:
    """Review, 2026-11-11: nothing wrote the batch between the plan and the results, so a
    Ctrl-C mid run left rows with no deliverables on disk and the next run rendered the
    landed shots again at v02. The UI fixed this on 2026-11-08 (`_record_in_flight`)."""

    def scanned(self, tmp_path: Path) -> Path:
        folder = tmp_path / FOLDER
        fixtures.make_turnover(folder, shots=1, frames=4)
        rules = fixtures.write_rules_file(tmp_path / "rules.json")
        batch_path = tmp_path / "batch.pibatch"
        assert main(["scan", str(folder), "--rules", str(rules), "--save", str(batch_path)]) == 0
        return batch_path

    def test_what_landed_before_a_ctrl_c_is_not_rendered_again(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        batch_path = self.scanned(tmp_path)
        delivery = tmp_path / "delivery"

        def land_then_interrupt(jobs: list[planner.DeliverableJob], **_: object) -> list[object]:
            for job in jobs:
                job.destination.parent.mkdir(parents=True, exist_ok=True)
                if job.destination.suffix:
                    job.destination.write_bytes(b"landed")
                else:
                    job.destination.mkdir()
            raise KeyboardInterrupt

        monkeypatch.setattr(render, "execute", land_then_interrupt)
        assert main(["run", str(batch_path), "--delivery-root", str(delivery)]) == 130
        assert "stopped" in capsys.readouterr().err

        saved = batchfile.load(batch_path, reconcile=False)
        assert any(row.deliverables for row in saved.rows)
        assert main(["run", str(batch_path), "--delivery-root", str(delivery), "--dry-run"]) == 0
        out = capsys.readouterr().out
        assert "_v02" not in out
        assert "nothing to render" in out

    def test_the_plan_is_on_disk_before_the_first_job_starts(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        batch_path = self.scanned(tmp_path)
        seen: list[set[str]] = []

        def look(jobs: list[planner.DeliverableJob], **_: object) -> list[object]:
            on_disk = batchfile.load(batch_path, reconcile=False)
            seen.append({item.status for row in on_disk.rows for item in row.deliverables})
            return []

        monkeypatch.setattr(render, "execute", look)
        main(["run", str(batch_path), "--delivery-root", str(tmp_path / "delivery")])
        assert seen == [{"rendering"}]

    def test_scans_several_folders(self, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
        first = tmp_path / "turnover001_02_23_2026_dan"
        second = tmp_path / "turnover002_02_24_2026_sam"
        fixtures.make_turnover(first, shots=1, frames=4)
        fixtures.make_turnover(second, shots=1, frames=4)
        rules = fixtures.write_rules_file(tmp_path / "rules.json")

        # The fixture names both turnovers' shot MELT0001 pl01, which D6 makes a must-fix.
        assert main(["scan", str(first), str(second), "--rules", str(rules)]) == 1
        out = capsys.readouterr().out
        assert "turnover001" in out and "turnover002" in out
        assert "2 rows" in out
        assert "QC-011" in out


class TestTopLevel:
    @pytest.mark.parametrize("command", ["scan", "run", "qc"])
    def test_an_unusable_show_pattern_is_refused_at_the_prompt(
        self, command: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Review, 2026-11-08: `[A-Z` raised `re.error` out of the scan or plan. It is
        refused before anything is read, as Settings refuses it."""
        with pytest.raises(SystemExit) as exit_info:
            main([command, str(tmp_path / "x"), "--show-pattern", "[A-Z"])
        assert exit_info.value.code == 2
        assert "not a usable pattern" in capsys.readouterr().err

    def test_no_command_launches_the_ui(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """M5.1: that is what `proingest` with no subcommand is for.

        The launch is stubbed because the real one hands control to Qt's event loop and
        does not come back. This test used to assert that no subcommand printed help,
        and it is what caught the change: an un-stubbed call hangs the suite rather than
        failing it.
        """
        launched: list[str] = []

        def fake_run() -> int:
            launched.append("ui")
            return 7

        from proingest.ui import app as ui_app

        monkeypatch.setattr(ui_app, "run", fake_run)
        assert main([]) == 7
        assert launched == ["ui"]

    def test_help_is_still_reachable(self, capsys: pytest.CaptureFixture[str]) -> None:
        """Nothing launches from `--help`, which is how the subcommands are discovered."""
        with pytest.raises(SystemExit) as exit_info:
            main(["--help"])
        assert exit_info.value.code == 0
        assert "usage: proingest" in capsys.readouterr().out

    def test_version(self, capsys: pytest.CaptureFixture[str]) -> None:
        with pytest.raises(SystemExit) as exit_info:
            main(["--version"])
        assert exit_info.value.code == 0
        assert "proingest" in capsys.readouterr().out


@pytest.mark.slow
class TestRunCommand:
    """`proingest run` is the whole pipeline headless: load, plan, render, save."""

    def scanned(self, tmp_path: Path) -> Path:
        """A saved batch of one small turnover, ready to render."""
        folder = tmp_path / FOLDER
        fixtures.make_turnover(folder, shots=1, frames=4)
        rules = fixtures.write_rules_file(tmp_path / "rules.json")
        batch_path = tmp_path / "batch.pibatch"
        assert main(["scan", str(folder), "--rules", str(rules), "--save", str(batch_path)]) == 0
        return batch_path

    def test_a_dry_run_prints_the_plan_and_writes_nothing(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        batch_path = self.scanned(tmp_path)
        delivery = tmp_path / "delivery"

        argv = ["run", str(batch_path), "--delivery-root", str(delivery), "--dry-run"]
        assert main(argv) == 0
        out = capsys.readouterr().out
        assert "MELT0001_pl01_raw_4k_v01" in out
        assert "deliverables from 1 shots" in out
        assert not delivery.exists()

    def test_a_run_writes_the_deliverables_it_planned(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        batch_path = self.scanned(tmp_path)
        delivery = tmp_path / "delivery"

        argv = ["run", str(batch_path), "--delivery-root", str(delivery), "--jobs", "2"]
        assert main(argv) == 0
        out = capsys.readouterr().out

        shot = delivery / "MELT" / "MELT0001"
        assert (shot / "MELT0001_pl01_raw_4k_v01").is_dir()
        assert (shot / "MELT0001_pl01_raw_HD_v01").is_dir()
        assert (shot / "MELT0001_pl01_audio_v01.wav").is_file()
        assert len(list((shot / "MELT0001_pl01_raw_4k_v01").iterdir())) == 4
        assert (delivery / "User_Generated").is_dir() and (delivery / "User_Uploads").is_dir()
        assert "written" in out
        assert not list(shot.glob("*.part"))
        # The plate metadata CSV (OQ-120), with the default columns and a row for the plate.
        with (shot / "MELT0001_metadata_v01.csv").open(encoding="utf-8", newline="") as handle:
            header, *rows = list(csv.reader(handle))
        assert header == list(platecsv.DEFAULT_COLUMNS)
        assert [row[:3] for row in rows] == [["MELT0001", "pl01", "v01"]]
        assert "MELT0001_metadata_v01.csv" in out

    def test_a_run_writes_the_stringout_and_the_reports(self, tmp_path: Path) -> None:
        """Review, 2026-11-11: a finished CLI run wrote no stringout, QC log or tracker,
        which the app's Run writes at the end of every delivery (UI_SPEC section 7, FR-10)."""
        batch_path = self.scanned(tmp_path)
        delivery = tmp_path / "delivery"
        assert main(["run", str(batch_path), "--delivery-root", str(delivery)]) == 0

        reports = delivery / "MELT" / "_reports"
        names = sorted(path.name for path in reports.iterdir())
        assert any(name.startswith("qc_ingest_log_") for name in names)
        assert any(name.startswith("shot_tracker_") for name in names)
        assert any(name.endswith(".mp4") for name in names), names
        assert batchfile.load(batch_path).turnovers[0].stringout is not None

    def test_the_run_is_recorded_back_into_the_batch_file(self, tmp_path: Path) -> None:
        batch_path = self.scanned(tmp_path)
        argv = ["run", str(batch_path), "--delivery-root", str(tmp_path / "delivery")]
        main(argv)

        batch = batchfile.load(batch_path)
        done = [d for row in batch.rows for d in row.deliverables if d.status == "done"]
        raw = next(d for d in done if d.name.endswith("raw_4k_v01"))
        assert raw.frame_count == 4
        assert len(raw.frame_checksums) == 4
        assert batchfile.backup(batch_path) is not None

    def test_the_preflight_is_reported_before_the_render(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """The disk-touching rules run once, when a run is about to start.

        A clean turnover has nothing for them to say, which since the scan ingests the
        EDL itself is the ordinary case: what used to print QC-008 here was a batch
        waiting on a color session that no longer exists as a separate step (OQ-74).
        So what this asserts is that the pre-flight ran and let the plan through.
        """
        batch_path = self.scanned(tmp_path)
        main(["run", str(batch_path), "--delivery-root", str(tmp_path / "delivery"), "--dry-run"])
        out = capsys.readouterr().out
        assert "0 err" in out, "the pre-flight found nothing blocking"
        assert "deliverables from 1 shots" in out

    def test_a_row_error_from_the_preflight_does_not_stop_the_run(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """User, 2026-10-07: a row's error holds that shot back and nothing else."""
        batch_path = self.scanned(tmp_path)

        def flag_a_row(batch: Batch) -> None:
            batch.rows[0].qc.append(QCResult("QC-012", "error", "row", "no such file"))

        monkeypatch.setattr(qc, "preflight", flag_a_row)
        code = main(["run", str(batch_path), "--delivery-root", str(tmp_path / "delivery"), "--dry-run"])
        assert code == 0

    @pytest.mark.skipif(sys.platform == "win32", reason="a Windows folder has no mode to make it read only")
    def test_an_unwritable_delivery_root_stops_the_run(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        batch_path = self.scanned(tmp_path)
        locked = tmp_path / "locked"
        locked.mkdir(mode=0o500)
        try:
            assert main(["run", str(batch_path), "--delivery-root", str(locked / "d")]) == 2
        finally:
            locked.chmod(0o700)
        assert "QC-062" in capsys.readouterr().err

    def test_a_missing_batch_file_exits_two(self, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
        assert main(["run", str(tmp_path / "nope.pibatch")]) == 2
        assert "does not exist" in capsys.readouterr().err

    def test_no_delivery_root_anywhere_exits_two(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """The batch carries no root and none was passed, so there is nowhere to write."""
        assert main(["run", str(self.scanned(tmp_path))]) == 2
        assert "delivery root" in capsys.readouterr().err


@pytest.mark.slow
class TestTheGrade:
    """The grade comes from each event's AMF in the turnover folder, read at scan (2026-09-28)."""

    def test_the_grade_reaches_the_delivered_frames(self, tmp_path: Path) -> None:
        folder = tmp_path / FOLDER
        fixtures.make_turnover(folder, shots=1, frames=4)
        rules = fixtures.write_rules_file(tmp_path / "rules.json")
        batch_path = tmp_path / "batch.pibatch"
        assert main(["scan", str(folder), "--rules", str(rules), "--save", str(batch_path)]) == 0
        delivery = tmp_path / "delivery"
        main(["run", str(batch_path), "--delivery-root", str(delivery)])

        frame = next((delivery / "MELT" / "MELT0001" / "MELT0001_pl01_raw_4k_v01").iterdir())
        with OpenEXR.File(str(frame)) as handle:
            header = dict(handle.header())
        assert header[exr.LOOKS_ATTRIBUTE] == (
            "ACES 1.3 Reference Gamut Compression; MELT0001_pl01_0_ClipGraph_CorrectorNode_1.clf"
        )
        assert str(header[exr.AMF_ATTRIBUTE]).endswith(".amf")
        assert header[exr.COLORSPACE_ATTRIBUTE] == color_fixtures.DISPLAY

    def test_there_is_no_color_session_flag_any_more(self) -> None:
        with pytest.raises(SystemExit):
            main(["run", "x.pibatch", "--color-session", "final.edl"])


@pytest.mark.slow
class TestQcCommand:
    """`proingest qc` is M4.3 headless: reopen a batch, re-run the rules, write both sheets."""

    def rendered(self, tmp_path: Path) -> tuple[Path, Path]:
        """A batch that has actually been through a run, so there is something to report."""
        folder = tmp_path / FOLDER
        fixtures.make_turnover(folder, shots=1, frames=4)
        rules = fixtures.write_rules_file(tmp_path / "rules.json")
        batch_path = tmp_path / "batch.pibatch"
        delivery = tmp_path / "delivery"
        main(["scan", str(folder), "--rules", str(rules), "--save", str(batch_path)])
        main(["run", str(batch_path), "--delivery-root", str(delivery), "--jobs", "2"])
        return batch_path, delivery

    def test_both_sheets_land_in_the_show_s_reports_folder(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        batch_path, delivery = self.rendered(tmp_path)
        capsys.readouterr()

        main(["qc", str(batch_path)])
        reports = delivery / "MELT" / "_reports"

        assert len(list(reports.glob("qc_ingest_log_*.xlsx"))) == 1
        assert len(list(reports.glob("shot_tracker_*.xlsx"))) == 1

    def test_it_prints_where_they_went_and_what_they_say(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        batch_path, _ = self.rendered(tmp_path)
        capsys.readouterr()

        main(["qc", str(batch_path)])
        out = capsys.readouterr().out
        assert "qc_ingest_log_" in out
        assert "shot_tracker_" in out
        assert "1 rows" in out

    def test_out_overrides_the_reports_folder(self, tmp_path: Path) -> None:
        batch_path, _ = self.rendered(tmp_path)
        elsewhere = tmp_path / "somewhere"

        main(["qc", str(batch_path), "--out", str(elsewhere)])

        assert len(list(elsewhere.glob("*.xlsx"))) == 2

    def test_a_missing_batch_exits_two(self, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
        assert main(["qc", str(tmp_path / "nope.pibatch")]) == 2
        assert "error:" in capsys.readouterr().err

    def test_a_batch_with_no_delivery_root_says_what_to_pass(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        folder = tmp_path / FOLDER
        fixtures.make_turnover(folder, shots=1, frames=4)
        batch_path = tmp_path / "batch.pibatch"
        main(["scan", str(folder), "--save", str(batch_path)])
        capsys.readouterr()

        assert main(["qc", str(batch_path)]) == 2
        assert "--delivery-root" in capsys.readouterr().err


class TestProgressPrinter:
    """Several workers interleave, so per-frame lines have to stay off a log."""

    def printer(self, live: bool) -> _ProgressPrinter:
        reporter = _ProgressPrinter(interval=0.0)
        reporter._live = live
        return reporter

    def test_redirected_output_gets_result_lines_only(self, capsys: pytest.CaptureFixture[str]) -> None:
        reporter = self.printer(live=False)
        reporter(render.Progress("shot_raw_4k_v01", "started", 0, 3))
        for frame in (1, 2, 3):
            reporter(render.Progress("shot_raw_4k_v01", "frame", frame, 3))
        reporter(render.Progress("shot_raw_4k_v01", "done", 3, 3))

        lines = [line for line in capsys.readouterr().out.splitlines() if line.strip()]
        assert lines == ["  shot_raw_4k_v01                                      done"]

    def test_a_tty_gets_one_aggregate_line_not_one_per_job(self, capsys: pytest.CaptureFixture[str]) -> None:
        reporter = self.printer(live=True)
        reporter(render.Progress("a", "started", 0, 4))
        reporter(render.Progress("b", "started", 0, 4))
        reporter(render.Progress("a", "frame", 2, 4))
        reporter(render.Progress("b", "frame", 1, 4))

        out = capsys.readouterr().out
        assert "0/2 deliverables, 3/8 frames, 37%" in out

    def test_a_failure_reports_its_reason(self, capsys: pytest.CaptureFixture[str]) -> None:
        reporter = self.printer(live=False)
        reporter(render.Progress("x_ref_4k_v01.mp4", "started", 0, 2))
        reporter(render.Progress("x_ref_4k_v01.mp4", "failed", 0, 2, "source vanished"))
        assert "FAILED  source vanished" in capsys.readouterr().out


class TestAnExpiredBuild:
    def test_every_subcommand_is_refused(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """A packaged build a month past its release (user, 2026-10-05); `tests/test_expiry.py`."""
        monkeypatch.setattr(
            expiry, "refusal", lambda today=None: "ProIngest expired. Install the next version."
        )
        assert main(["scan", str(tmp_path)]) == 3
        assert main(["qc", str(tmp_path / "b.pibatch")]) == 3
        assert "Install the next version" in capsys.readouterr().err
