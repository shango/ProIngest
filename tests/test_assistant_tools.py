"""core/assistant/tools.py: the read tools, over a scanned fixture turnover."""

from __future__ import annotations

from pathlib import Path

import pytest

from proingest.core import scan
from proingest.core.assistant import tools
from proingest.core.models import Batch, Deliverable, PictureFacts, QCResult
from tests.fixtures import media as fixtures

FOLDER = "turnover161_10_28_26_tester"


@pytest.fixture(scope="module")
def batch(tmp_path_factory: pytest.TempPathFactory) -> Batch:
    root = fixtures.make_turnover(tmp_path_factory.mktemp("t") / FOLDER, shots=2, frames=4)
    (root / "proxy").mkdir()
    (root / "proxy" / "MELT0001_pl01_proxy.mov").write_bytes(b"x")
    turnover, rows = scan.scan_turnover(root, "t1", scan.ScanSettings(rules=fixtures.SMALL_RULES))
    return Batch(name="test", turnovers=[turnover], rows=rows)


@pytest.fixture
def ws(batch: Batch, tmp_path: Path) -> tools.Workspace:
    return tools.Workspace(batch, log_dir=tmp_path)


def test_turnovers_are_found_by_name_id_or_number(batch: Batch) -> None:
    turnover = batch.turnovers[0]
    for name in (FOLDER, "t1", "161", "turnover161"):
        assert tools.find_turnover(batch, name) is turnover
    assert tools.find_turnover(batch, "999") is None


def test_rows_are_found_by_shot_or_clip(batch: Batch) -> None:
    (row,) = tools.find_rows(batch, "MELT0001")
    assert tools.find_rows(batch, row.clip_name) == [row]
    assert tools.find_rows(batch, "melt0001") == [row]


def test_findings_in_the_dock_s_order(ws: tools.Workspace, batch: Batch) -> None:
    row = batch.rows[1]
    row.qc.append(QCResult("QC-012", "error", "row", "MELT0002_pl01 is not in the folder"))
    try:
        text = tools.findings(ws)
        assert (
            f"{FOLDER} / MELT0002 ({row.clip_name}): error QC-012: MELT0002_pl01 is not in the folder" in text
        )
        assert "QC-012" not in tools.findings(ws, shot="MELT0001")
        assert "QC-012" in tools.findings(ws, turnover="161")
    finally:
        row.qc.pop()


def test_findings_for_a_shot_that_is_not_there(ws: tools.Workspace) -> None:
    assert tools.findings(ws, shot="NOPE0001") == "No clip or shot called NOPE0001 is in the batch."


def test_deliverables(ws: tools.Workspace, batch: Batch) -> None:
    row = batch.rows[0]
    row.deliverables.append(
        Deliverable(
            "exr_4k",
            "MELT0001_pl01_raw_4k_v01",
            Path("/d/x"),
            1,
            status="failed",
            qc=[QCResult("QC-101", "error", "deliverable", "frame count")],
            picture=PictureFacts(1001, (0.11, 0.61, 0.92), 0.094, 0.0, 0.0),
        )
    )
    try:
        text = tools.deliverables(ws, "MELT0001")
        assert "MELT0001_pl01_raw_4k_v01: failed (QC-101)" in text
        assert (
            "    frame 1001 as delivered: darkest tenth below 11% of white, middle 61%, brightest "
            "tenth above 92%; warm overall (red 24/255 over blue)"
        ) in text.splitlines()
    finally:
        row.deliverables.pop()


def test_folder_lists_once_and_passes_over_proxy(ws: tools.Workspace, batch: Batch) -> None:
    listing = tools.folder(ws, "161")
    assert listing.startswith(f"{FOLDER}/")
    assert "metadata.csv" in listing and "FINAL_v01.edl" in listing
    assert "proxy/ (never searched for media)" in listing
    assert "MELT0001_pl01_proxy.mov" not in listing
    (batch.turnovers[0].folder / "late.txt").write_text("x")
    try:
        assert tools.folder(ws, "161") == listing
    finally:
        (batch.turnovers[0].folder / "late.txt").unlink()


def test_csv_row(ws: tools.Workspace, batch: Batch) -> None:
    clip = batch.rows[0].clip_name
    text = tools.csv_row(ws, "161", clip)
    assert "File Name: MELT0001_pl01" in text and "Shot: MELT0001" in text and "Shot Type: pl01" in text
    assert "has no row whose File Name is nothing" in tools.csv_row(ws, "161", "nothing")


def test_edl_events(ws: tools.Workspace) -> None:
    text = tools.edl_events(ws, "161")
    assert text.splitlines()[0] == "FINAL_v01.edl: 2 events"
    assert "source 01:00:00:00-" in text


def test_color(ws: tools.Workspace) -> None:
    text = tools.color(ws, "MELT0001")
    assert "AMF:" in text and "camera (input transform):" in text and ".clf" in text
    assert "  the grade is 1 CLF node" in text
    assert "  what the grade files do, measured on gray: about 0.1 stops brighter" in text.splitlines()


def test_probe_reads_the_scan_s_cache(ws: tools.Workspace, batch: Batch) -> None:
    media = batch.rows[0].media
    assert media is not None
    text = tools.probe(ws, media.path.name)
    assert text.startswith(media.path.name) and f"{media.width}x{media.height}" in text
    assert "has not read a media file called x.mov" in tools.probe(ws, "x.mov")


def line(time: str, level: str, source: str, message: str) -> str:
    return f"2026-11-10 {time},000 {level:<7} {source}: {message}"


def write_log(folder: Path, lines: list[str]) -> None:
    (folder / "proingest.log").write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_run_log_tells_the_last_run(ws: tools.Workspace, tmp_path: Path) -> None:
    run = "proingest.ui.run_controller"
    write_log(
        tmp_path,
        [
            line("14:00:00", "INFO", run, "Run started: 4 jobs on 2 workers"),
            line("14:00:01", "ERROR", "proingest.core.render", "an old run's error"),
            line("14:10:00", "INFO", run, "Run started: 2 jobs on 2 workers"),
            line(
                "14:10:01",
                "INFO",
                "proingest.core.ffmpeg",
                "running: ffmpeg -i a.mov MELT0001_pl01_ref_4k_v01.mp4",
            ),
            line(
                "14:10:01",
                "INFO",
                "proingest.core.ffmpeg",
                "running: ffmpeg -i b.mov MELT0002_pl01_ref_4k_v01.mp4",
            ),
            line(
                "14:10:02",
                "WARNING",
                "proingest.core.render",
                "MELT0001_pl01_ref_4k_v01.mp4 failed post-render QC and was not delivered",
            ),
            line("14:10:03", "ERROR", "proingest.core.qc", "after the run: t / MELT0001: QC-111 frame count"),
            "Traceback line that continues the record",
            line("14:10:04", "INFO", run, "Run finished: Batch complete: 1 done, 1 failed"),
        ],
    )
    text = tools.run_log(ws)
    assert text.startswith("2026-11-10 14:10:00,000 Run started: 2 jobs")
    assert "an old run's error" not in text
    assert "running: ffmpeg -i a.mov MELT0001_pl01_ref_4k_v01.mp4" in text
    assert "b.mov" not in text
    assert "QC-111 frame count" in text and "Traceback" not in text
    assert text.endswith("Run finished: Batch complete: 1 done, 1 failed")


def test_run_log_with_no_run(ws: tools.Workspace, tmp_path: Path) -> None:
    write_log(tmp_path, [line("14:00:00", "INFO", "proingest.ui.app", "started")])
    assert tools.run_log(ws) == "The log has no run in it."
    assert tools.run_log(tools.Workspace(ws.batch)) == "The log is not available."


def test_batch_summary(batch: Batch) -> None:
    assert tools.batch_summary(batch).startswith(f"- {FOLDER}: 2 clips, 0 held back")
    assert tools.batch_summary(Batch()) == "No turnover is scanned yet."


def test_read_tools_have_unique_names_and_run(ws: tools.Workspace) -> None:
    by_name = {tool.name: tool for tool in tools.read_tools(ws)}
    assert len(by_name) == 11
    assert str(by_name["fix_notes"].run(rule_id="QC-012")).startswith("[RESOLVE_FIXES.md")
    assert "No clip or shot called X" in str(by_name["inspect_frame"].run(shot="X", file="f.exr"))
    assert "turnover" in by_name["findings"].parameters
    assert str(by_name["folder"].run(turnover="161")).startswith(FOLDER)


def test_findings_keep_the_issues_dock_s_order(ws: tools.Workspace, batch: Batch) -> None:
    """The model and Ben read the same list in the same order (plan 6.2)."""
    from proingest.ui.issues import issues_for

    batch.rows[1].qc.append(QCResult("QC-012", "error", "row", "missing"))
    batch.rows[0].qc.append(QCResult("QC-026", "warning", "row", "25 fps"))
    try:
        dock = [
            f"{issue.result.severity} {issue.result.rule_id}: {issue.result.message}"
            for issue in issues_for(batch)
        ]
        lines = tools.findings(ws).splitlines()
        assert len(lines) == len(dock)
        assert all(line.endswith(expected) for line, expected in zip(lines, dock, strict=True))
    finally:
        batch.rows[1].qc.pop()
        batch.rows[0].qc.pop()
