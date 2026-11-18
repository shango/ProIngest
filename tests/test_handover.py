"""The CSV View tab's reading of a turnover folder (`core/handover.py`).

Rebuilt from fixture media in turnover161's shape (2026-11-11): two cut clips with one `cp02`,
a `pl04` that is not on the timeline, two different clips that are both a bare `colorChart`,
an HDRI on the timeline that the CSV leaves out, and AMFs from Resolve's `Still` preset.
Since the review of 2026-11-11 the tab reads through the scan, so these also pin that the
two agree in the cases the first version got wrong.
"""

from __future__ import annotations

from pathlib import Path

from proingest.core import handover, scan
from tests.fixtures import media as fixtures

FOLDER = "turnover161_10_28_26_ericscheid"
SETTINGS = scan.ScanSettings(rules=fixtures.SMALL_RULES)
ROWS = (
    ("MELT0001_pl01", "MELT0001", "pl01"),
    ("MELT0002_pl01", "MELT0001", "cp02"),
    ("MELT0003_pl01", "MELT0001", "cp02"),
    ("MELT0004_pl01", "MELT0001", "colorChart"),
    ("MELT0005_pl01", "MELT0001", "colorChart"),
    ("MELT0006_pl01", "MELT0001", "pl04"),
)
HDRI = "MELT0001_pl01_HDRI_01_v01.exr"
CUT = [name for name, _, _ in ROWS[:5]]


def handover_folder(tmp_path: Path) -> Path:
    folder = fixtures.make_turnover(tmp_path / FOLDER, shots=6, frames=4)
    fixtures.make_meta_csv(folder / "metadata.csv", list(ROWS))
    fixtures.make_final_edl(folder / "FINAL_v01.edl", [*CUT, HDRI], duration=4)
    for path in folder.glob("*.amf"):
        path.rename(path.with_name(path.name.replace("_2026-09-28_180306Z", "")))
    return folder


def build(folder: Path) -> handover.Handover:
    return handover.build(folder, "t1", SETTINGS)


def read(folder: Path) -> dict[str, handover.Clip]:
    found = build(folder)
    assert found.problem == ""
    return {clip.name: clip for clip in found.clips}


class TestTheColumns:
    def test_every_csv_row_and_every_clip_on_the_timeline_is_a_line(self, tmp_path: Path) -> None:
        clips = read(handover_folder(tmp_path))
        assert list(clips) == [name for name, _, _ in ROWS] + [HDRI]

    def test_the_csv_s_other_columns_follow_the_six(self, tmp_path: Path) -> None:
        found = build(handover_folder(tmp_path))
        assert "File Name" not in found.columns and "Shot Type" not in found.columns
        assert "Shot Code" in found.columns
        assert found.clips[0].values[found.columns.index("Shot Code")] == "MELT0001"

    def test_a_clip_with_its_amf_and_clf_reads_clean(self, tmp_path: Path) -> None:
        clip = read(handover_folder(tmp_path))["MELT0001_pl01"]
        assert [cell.tone for cell in clip.cells] == ["ok"] * 6
        assert clip.timeline.text == "01:00:00:00"
        assert clip.amf.text.endswith("_MELT0001_pl01_0.amf")
        assert clip.clf.text == "MELT0001_pl01_0_ClipGraph_CorrectorNode_1.clf"


class TestWhatIsWrongIsObvious:
    def test_a_plate_number_used_twice_names_both_and_the_next_number(self, tmp_path: Path) -> None:
        clips = read(handover_folder(tmp_path))
        for name in ("MELT0002_pl01", "MELT0003_pl01"):
            cell = clips[name].shot_type
            assert (cell.text, cell.tone) == ("cp02, twice", "bad")
            assert cell.why == "MELT0002_pl01 and MELT0003_pl01 are both MELT0001 cp02. Make one cp03."

    def test_two_charts_with_one_name_are_a_warning_on_both(self, tmp_path: Path) -> None:
        clips = read(handover_folder(tmp_path))
        for name in ("MELT0004_pl01", "MELT0005_pl01"):
            cell = clips[name].shot_type
            assert (cell.text, cell.tone) == ("colorChart, twice", "warn")
            assert "make MELT0005_pl01 colorChart02" in cell.why

    def test_a_clip_off_the_timeline_needs_nothing(self, tmp_path: Path) -> None:
        clip = read(handover_folder(tmp_path))["MELT0006_pl01"]
        assert (clip.timeline.text, clip.timeline.tone) == ("not on timeline", "dim")
        assert clip.amf.tone == "dim" and clip.shot_type.tone == "ok"

    def test_a_clip_on_the_timeline_the_csv_leaves_out(self, tmp_path: Path) -> None:
        clip = read(handover_folder(tmp_path))[HDRI]
        assert (clip.shot.text, clip.shot.tone) == ("not in CSV", "bad")
        assert clip.values == () and "(HDRI for an HDRI)" in clip.shot.why

    def test_a_missing_amf_says_the_folder_has_none(self, tmp_path: Path) -> None:
        folder = handover_folder(tmp_path)
        for path in folder.glob("*.amf"):
            path.unlink()
        cell = read(folder)["MELT0001_pl01"].amf
        assert (cell.text, cell.tone) == ("missing", "bad")
        assert cell.why == "The folder has no AMFs. Export its AMF into the turnover folder."

    def test_a_missing_amf_among_others_says_none_is_for_this_clip(self, tmp_path: Path) -> None:
        folder = handover_folder(tmp_path)
        next(folder.glob("*_MELT0001_pl01_0.amf")).unlink()
        cell = read(folder)["MELT0001_pl01"].amf
        assert (cell.text, cell.tone) == ("missing", "bad")
        assert cell.why.startswith("No AMF for this clip.")

    def test_a_clf_the_amf_names_and_the_folder_lacks(self, tmp_path: Path) -> None:
        folder = handover_folder(tmp_path)
        (folder / "MELT0001_pl01_0_ClipGraph_CorrectorNode_1.clf").unlink()
        cell = read(folder)["MELT0001_pl01"].clf
        assert (cell.text, cell.tone) == ("missing", "bad")
        assert cell.why.endswith("is not in the turnover folder. Export its AMF and CLF again.")

    def test_no_amf_but_a_csv_color_space_is_ungraded_not_missing(self, tmp_path: Path) -> None:
        folder = handover_folder(tmp_path)
        fixtures.make_meta_csv(
            folder / "metadata.csv", list(ROWS), input_color_space=fixtures.SOURCE_ENCODING
        )
        for path in folder.glob("*.amf"):
            path.unlink()
        cell = read(folder)["MELT0001_pl01"].amf
        assert (cell.text, cell.tone) == ("none, ungraded", "dim")

    def test_a_file_the_csv_lists_and_the_folder_lacks(self, tmp_path: Path) -> None:
        """QC-012 had no cell: the File Name says it now (review, 2026-11-11)."""
        folder = handover_folder(tmp_path)
        fixtures.make_meta_csv(folder / "metadata.csv", [*ROWS, ("MELT0099_pl01", "MELT0001", "pl05")])
        fixtures.make_final_edl(folder / "FINAL_v01.edl", [*CUT, "MELT0099_pl01"], duration=4)
        cell = read(folder)["MELT0099_pl01"].file_name
        assert cell.tone == "bad" and cell.why.endswith("Copy it into the turnover folder.")


class TestItAgreesWithTheScan:
    """Review, 2026-11-11: each of these the first version, which re-derived the scan, got wrong."""

    def test_it_pairs_amfs_exactly_as_the_scan_does(self, tmp_path: Path) -> None:
        folder = handover_folder(tmp_path)
        clips = read(folder)
        _, rows = scan.scan_turnover(folder, "t1", SETTINGS)
        for row in rows:
            assert row.grade is not None
            assert clips[row.clip_name].amf.text == row.grade.amf.name

    def test_an_edl_that_names_no_clips_is_matched_by_timecode(self, tmp_path: Path) -> None:
        folder = fixtures.make_turnover(tmp_path / FOLDER, shots=2, frames=4)
        two = [("MELT0001_pl01", "MELT0001", "pl01"), ("MELT0002_pl01", "MELT0002", "pl01")]
        fixtures.make_meta_csv(folder / "metadata.csv", two)
        fixtures.make_final_edl(folder / "FINAL_v01.edl", ["", ""], duration=4)
        _, rows = scan.scan_turnover(folder, "t1", SETTINGS)
        clips = read(folder)
        assert rows
        for row in rows:
            assert clips[row.clip_name].timeline.text != "not on timeline"
            assert (row.grade is not None) == clips[row.clip_name].amf.text.endswith(".amf")

    def test_a_generator_on_the_timeline_is_not_a_missing_clip(self, tmp_path: Path) -> None:
        folder = handover_folder(tmp_path)
        fixtures.make_final_edl(folder / "FINAL_v01.edl", [*CUT, "Solid Color"], duration=4)
        assert "Solid Color" not in read(folder)

    def test_two_style_frames_with_one_name_are_not_a_clash(self, tmp_path: Path) -> None:
        """A style frame is never delivered (QC-085), so two of them collide with nothing."""
        folder = handover_folder(tmp_path)
        frames = [("MELT0001_pl01", "MELT0001", "styleFrame"), ("MELT0002_pl01", "MELT0001", "styleFrame")]
        fixtures.make_meta_csv(folder / "metadata.csv", frames)
        clips = read(folder)
        assert all(clips[name].shot_type.tone != "bad" for name, _, _ in frames)

    def test_an_hdri_with_no_amf_needs_none(self, tmp_path: Path) -> None:
        """The scan never grades an HDRI, so its AMF is not "missing" (review, 2026-11-11)."""
        folder = handover_folder(tmp_path)
        fixtures.make_meta_csv(folder / "metadata.csv", [*ROWS, (HDRI, "MELT0001", "HDRI01")])
        assert read(folder)[HDRI].amf.tone != "bad"

    def test_a_chart_cut_twice_that_absorbs_another_says_why_of_each(self, tmp_path: Path) -> None:
        """The second use of a chart read as the other chart's clash: the row kept was found by
        searching QC-072's text for the file name, and both messages name it."""
        folder = handover_folder(tmp_path)
        charts = [
            ("MELT0004_pl01", "MELT0001", "colorChart"),
            ("MELT0005_pl01", "MELT0001", "colorChart"),
            ("MELT0004_pl01", "MELT0001", "colorChart"),
        ]
        fixtures.make_meta_csv(folder / "metadata.csv", charts)
        tc = fixtures.timecode
        cuts = [("MELT0004_pl01", 86400), ("MELT0005_pl01", 86401), ("MELT0004_pl01", 86402)]
        edl = ["TITLE: T", "FCM: NON-DROP FRAME", ""]
        for number, (name, start) in enumerate(cuts, 1):
            record = 86400 + number
            edl += [f"{number:03d}  AX V C {tc(start)} {tc(start + 1)} {tc(record)} {tc(record + 1)}"]
            edl += [f"* FROM CLIP NAME: {name}"]
        (folder / "FINAL_v01.edl").write_text("\n".join(edl) + "\n")
        lines = [(clip.name, clip.timeline.text, clip.shot_type.tone) for clip in build(folder).clips]
        assert lines == [
            ("MELT0004_pl01", "01:00:00:01", "warn"),
            ("MELT0005_pl01", "-", "warn"),
            ("MELT0004_pl01", "again", "ok"),
        ]

    def test_a_clip_the_csv_leaves_out_is_said_by_both_with_an_unnamed_event(self, tmp_path: Path) -> None:
        """One event naming nothing stopped the scan's QC-068 for the HDRI, and the tab still
        showed it red."""
        folder = handover_folder(tmp_path)
        fixtures.make_final_edl(folder / "FINAL_v01.edl", [*CUT, HDRI, ""], duration=4, source_start=0)
        lines = [clip.name for clip in build(folder).clips if clip.shot.text == "not in CSV"]
        turnover, _ = scan.scan_turnover(folder, "t1", SETTINGS)
        said = [r for r in turnover.qc if r.rule_id == "QC-068" and r.severity == "warning"]
        assert lines == [HDRI]
        assert len(said) == 1 and HDRI in said[0].message


class TestChangedSinceTheScan:
    """User, 2026-11-11: Refresh View shows the folder as it is now, so the tab says when that
    is ahead of what the scan read and the shot list will deliver."""

    def scanned(self, folder: Path) -> tuple[str, str]:
        turnover, _ = scan.scan_turnover(folder, "t1", SETTINGS)
        return turnover.edl_digest, turnover.csv_digest

    def test_as_scanned_nothing_has_changed(self, tmp_path: Path) -> None:
        folder = handover_folder(tmp_path)
        found = handover.build(folder, "t1", SETTINGS, scanned=self.scanned(folder))
        assert found.changed == () and handover.since_scan(found.changed) == ""

    def test_a_csv_exported_again_is_named(self, tmp_path: Path) -> None:
        folder = handover_folder(tmp_path)
        digests = self.scanned(folder)
        fixtures.make_meta_csv(folder / "metadata.csv", [*ROWS[:5], ("MELT0006_pl01", "MELT0001", "pl05")])
        found = handover.build(folder, "t1", SETTINGS, scanned=digests)
        assert found.changed == ("the metadata CSV",)
        assert handover.since_scan(found.changed) == (
            "The metadata CSV has changed since the scan. Re-scan to deliver it."
        )

    def test_both_changed_read_as_one_line(self) -> None:
        assert handover.since_scan(("the EDL", "the metadata CSV")) == (
            "The EDL and the metadata CSV have changed since the scan. Re-scan to deliver them."
        )

    def test_a_batch_from_before_digests_is_not_compared(self, tmp_path: Path) -> None:
        folder = handover_folder(tmp_path)
        fixtures.make_meta_csv(folder / "metadata.csv", list(ROWS[:5]))
        assert build(folder).changed == ()


class TestAFolderThatCannotBeRead:
    def test_no_csv_is_the_problem_line(self, tmp_path: Path) -> None:
        folder = handover_folder(tmp_path)
        (folder / "metadata.csv").unlink()
        found = build(folder)
        assert found.clips == () and found.problem.startswith("the metadata CSV is missing from")
