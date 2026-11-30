"""The Fix-it report (user, 2026-10-06): what Ben needs to change, in plain words."""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path

import pytest

from proingest.core import atomic, fixit, models, qc, scan
from proingest.core.models import Batch, QCResult, ShotRow, Turnover
from tests.fixtures import media as fixtures

FOLDER = "turnover134_09_29_26_sethcarroll"
DAY = date(2026, 10, 6)
UNKNOWN_SPACE = "Cineon Film Log"
"""An Input Color Space the pinned config lacks and `color.csv_encoding` leaves as written."""


def scanned(folder: Path) -> Batch:
    turnover, rows = scan.scan_turnover(folder, "t1", scan.ScanSettings(rules=fixtures.SMALL_RULES))
    return Batch(name="sethcarroll", turnovers=[turnover], rows=rows)


def turnover(tmp_path: Path, shots: int = 2, shot_types: list[str] | None = None) -> Path:
    return fixtures.make_turnover(tmp_path / FOLDER, shots=shots, frames=4, shot_types=shot_types)


def only(batch: Batch) -> fixit.TurnoverReport:
    (report,) = fixit.reports(batch)
    return report


def titled(report: fixit.TurnoverReport, title: str) -> fixit.Item:
    (item,) = [item for item in report.items if item.advice.title == title]
    return item


class TestTheReport:
    def test_a_clean_turnover_says_there_is_nothing_to_fix(self, tmp_path: Path) -> None:
        batch = scanned(turnover(tmp_path))
        report = only(batch)
        assert report.items == [] and report.blocked == 0
        page = fixit.render(batch, DAY)
        assert fixit.NOTHING_TO_FIX in page and "Every clip is ready." in page

    def test_a_clip_with_no_color_at_all_is_one_item_and_it_holds_the_clip(self, tmp_path: Path) -> None:
        """No AMF and no Input Color Space in the CSV: nothing says what color it is in (QC-046)."""
        folder = turnover(tmp_path, shots=3)
        next(folder.glob("*_0_*.amf")).unlink()
        report = only(scanned(folder))
        item = titled(report, fixit.ADVICE["QC-046"].title)
        assert item.blocks and item.advice.where == "resolve"
        assert [clip.name for clip in item.clips] == ["MELT0001_pl01"]
        assert item.clips[0].who == "MELT0001 plate"
        assert report.blocked == 1 and fixit._status(report) == "1 of 3 clips are waiting. 2 are ready."

    def test_a_red_warning_is_worth_a_look_and_holds_nothing_back(self, tmp_path: Path) -> None:
        batch = scanned(turnover(tmp_path, shots=1))
        batch.rows[0].qc.append(QCResult("QC-089", "error", "row", "EXR shot was 260 frames on the timeline"))
        report = only(batch)
        item = titled(report, fixit.ADVICE["QC-089"].title)
        assert not item.blocks and item.advice.where == "look"
        assert report.blocked == 0

    def test_a_clip_with_no_amf_but_a_color_space_is_ungraded_not_an_item(self, tmp_path: Path) -> None:
        """User, 2026-10-07: "If there is no CLF, AMF or CDL, assume ungraded". A note in the
        QC log (QC-009), nothing for Ben to fix."""
        folder = turnover(tmp_path, shots=3)
        rows = [(f"MELT000{i}_pl01", f"MELT000{i}", "pl01") for i in (1, 2, 3)]
        fixtures.make_meta_csv(folder / "metadata.csv", rows, input_color_space=fixtures.SOURCE_ENCODING)
        next(folder.glob("*_0_*.amf")).unlink()
        report = only(scanned(folder))
        assert report.items == [] and report.blocked == 0

    def test_every_clip_is_listed_even_when_it_is_every_clip(self, tmp_path: Path) -> None:
        """User, 2026-10-07: "If it's every clip, list each clip in the fixit item." """
        folder = turnover(tmp_path, shots=3)
        for path in folder.glob("*.amf"):
            path.unlink()
        report = only(scanned(folder))
        item = titled(report, fixit.ADVICE["QC-046"].title)
        assert [clip.who for clip in item.clips] == ["MELT0001 plate", "MELT0002 plate", "MELT0003 plate"]
        assert fixit._status(report) == "Every clip is waiting."

    def test_an_unknown_color_space_from_the_csv_is_reported_by_the_csv(self, tmp_path: Path) -> None:
        """INCA6010 (2026-10-12): no AMF, and the CSV's Input Color Space is one the config
        lacks. It is the clip's input color space, not its grade, and the CSV said it, not an
        AMF. INCA6010's own 'Rec.709 (Scene)' renders since 2026-11-25 (`color.csv_encoding`)."""
        folder = turnover(tmp_path, shots=2)
        rows = [("MELT0001_pl01", "MELT0001", "pl01"), ("MELT0002_pl01", "MELT0002", "pl01")]
        fixtures.make_meta_csv(folder / "metadata.csv", rows, input_color_space=UNKNOWN_SPACE)
        for path in folder.glob("*.amf"):
            path.unlink()
        batch = scanned(folder)
        item = titled(only(batch), fixit.ADVICE["QC-047"].title)
        assert [clip.name for clip in item.clips] == ["MELT0001_pl01", "MELT0002_pl01"]
        assert all(clip.named_by.endswith("Input Color Space column") for clip in item.clips)
        page = fixit.render(batch, DAY)
        assert page.count(UNKNOWN_SPACE) == 1, "the message once, every clip under it"
        assert "<code>MELT0001_pl01</code> - MELT0001 plate, at 01:00:00:00 on the timeline" in page
        assert "<code>MELT0002_pl01</code> - MELT0002 plate, at 01:00:00:04 on the timeline" in page

    def test_the_csv_s_color_space_says_so_and_names_no_amf(self, tmp_path: Path) -> None:
        folder = turnover(tmp_path, shots=1)
        fixtures.make_meta_csv(
            folder / "metadata.csv",
            [("MELT0001_pl01", "MELT0001", "pl01")],
            input_color_space=UNKNOWN_SPACE,
        )
        for path in folder.glob("*.amf"):
            path.unlink()
        batch = scanned(folder)
        (clip,) = titled(only(batch), fixit.ADVICE["QC-047"].title).clips
        assert clip.detail.startswith("No AMF matched this clip, so the metadata CSV was used.")
        assert f"'{UNKNOWN_SPACE}'" in clip.detail
        assert "the clip's AMF" not in fixit.render(batch, DAY)

    def test_an_amf_passed_over_is_named_with_the_csv_s_color_space(self) -> None:
        """An AMF at the clip's index that names another clip is not used (QC-075, info)."""
        passed = QCResult(
            "QC-075", "info", "row", "x_3.amf grades video clip 4 of the EDL (event 004) but names B.mov"
        )
        row = ShotRow(turnover_id="t1", clip_name="A.mov", source_encoding="Rec.709 (Scene)", qc=[passed])
        row.source_encoding_origin = "CSV"
        said = fixit._color_space_detail(row, QCResult("QC-047", "error", "row", "source encoding"))
        assert said.startswith(
            "x_3.amf grades video clip 4 of the EDL (event 004) but names B.mov, so the metadata CSV"
        )

    def test_a_color_space_from_nowhere_the_tool_can_show_asks_for_a_look(self) -> None:
        """User, 2026-10-12: "This clip is appearing as a rec709, please investigate why"."""
        row = ShotRow(turnover_id="t1", clip_name="A.mov", source_encoding="Rec.709 (Scene)")
        result = QCResult("QC-047", "error", "row", "source encoding")
        said = fixit._color_space_detail(row, result)
        assert said == "This clip is appearing as 'Rec.709 (Scene)', please investigate why."
        assert fixit._named_by(row, result, Turnover(turnover_id="t1", folder=Path("/t")), 24) == ""

    def test_an_amf_with_no_input_transform_is_not_called_missing(self, tmp_path: Path) -> None:
        """QC-046 fires for an AMF naming no input transform too: the item must not say "no AMF"."""
        folder = turnover(tmp_path, shots=1)
        (amf,) = folder.glob("*.amf")
        text = amf.read_text()
        start, end = text.index("<aces:inputTransform"), text.index("</aces:inputTransform>")
        amf.write_text(text[:start] + text[end + len("</aces:inputTransform>") :])
        item = titled(only(scanned(folder)), fixit.ADVICE["QC-046"].title)
        assert "no AMF" not in item.advice.explain and "It has no AMF" not in item.advice.explain
        assert item.clips[0].detail == "Its AMF has no camera color setting in it."
        # Review, 2026-11-08: it said "no AMF, and no Input Color Space" of a clip whose AMF matched.
        assert item.clips[0].named_by == f"the AMF ({amf.name})"

    @pytest.mark.parametrize(
        "rule",
        [
            "QC-011",
            "QC-014",
            "QC-027",
            "QC-028",
            "QC-041",
            "QC-042",
            "QC-043",
            "QC-046",
            "QC-067",
            "QC-073",
            "QC-075",
        ],
    )
    def test_a_rule_whose_message_names_things_shows_it(self, rule: str) -> None:
        """User, 2026-10-12: "This fixit tool is useless if it's not very specific". Each of these
        messages names events, files or the reason, which the heading alone does not."""
        assert fixit.ADVICE[rule].detail == "message"

    def test_clips_are_grouped_under_each_detail_they_share(self) -> None:
        clips = [
            fixit.Clip("A plate", "a.mov", "said once"),
            fixit.Clip("B plate", "b.mov", "said apart"),
            fixit.Clip("C plate", "c.mov", "said once"),
            fixit.Clip(detail="a turnover's own message"),
        ]
        assert [(detail, [clip.name for clip in group]) for detail, group in fixit.clip_groups(clips)] == [
            ("said once", ["a.mov", "c.mov"]),
            ("said apart", ["b.mov"]),
            ("", [""]),
        ]

    def test_a_clip_whose_shot_did_not_read_is_named_by_the_metadata(self) -> None:
        said = ShotRow(turnover_id="t1", clip_name="x.exr", csv_shot="SECA0009", csv_shot_type="HDRI")
        blank = ShotRow(turnover_id="t1", clip_name="y.exr", csv_shot_type="HDRI")
        assert fixit._who(said) == "SECA0009 HDRI"
        assert fixit._who(blank) == "HDRI, no Shot in the metadata"

    def test_a_missing_file_is_a_folder_fix(self, tmp_path: Path) -> None:
        folder = turnover(tmp_path)
        fixtures.make_meta_csv(
            folder / "metadata.csv", [("MELT0001_pl01", "MELT0001", "pl01"), ("GONE", "MELT0002", "pl01")]
        )
        fixtures.make_final_edl(folder / "FINAL_v01.edl", ["MELT0001_pl01", "GONE"], duration=4)
        report = only(scanned(folder))
        item = titled(report, fixit.ADVICE["QC-012"].title)
        assert item.advice.where == "folder" and item.blocks
        assert [clip.name for clip in item.clips] == ["GONE"]

    def test_a_missing_file_says_where_it_was_looked_for_and_who_named_it(self, tmp_path: Path) -> None:
        """User, 2026-10-07: "filename the tool is looking for along with the expected path ...
        what is reporting the file. Is it the EDL, CSV etc?"."""
        folder = turnover(tmp_path)
        fixtures.make_meta_csv(
            folder / "metadata.csv", [("MELT0001_pl01", "MELT0001", "pl01"), ("GONE", "MELT0002", "pl01")]
        )
        fixtures.make_final_edl(folder / "FINAL_v01.edl", ["MELT0001_pl01", "GONE"], duration=4)
        (clip,) = titled(only(scanned(folder)), fixit.ADVICE["QC-012"].title).clips
        assert clip.looked_for == str(folder / "GONE")
        assert clip.named_by.startswith("the metadata CSV (metadata.csv), File Name column")
        page = fixit.render(scanned(folder))
        assert f"Looking for <code>{folder / 'GONE'}</code>" in page
        assert "Reported by the metadata CSV" in page

    def test_a_missing_clf_names_the_clf_and_its_amf(self, tmp_path: Path) -> None:
        folder = turnover(tmp_path)
        clf = next(folder.glob("*.clf"))
        clf.unlink()
        item = titled(only(scanned(folder)), fixit.ADVICE["QC-076"].title)
        clip = item.clips[0]
        assert clip.looked_for == str(folder / clf.name) and clip.named_by.startswith("the AMF (")

    def test_a_shot_with_references_and_no_plate_is_worth_a_look(self, tmp_path: Path) -> None:
        """Turnover134's mirror ball typed SECA0001 rather than SECA0011."""
        batch = scanned(turnover(tmp_path, shot_types=["pl01", "mirrorBall"]))
        item = titled(only(batch), fixit.NO_PLATE.title)
        assert [(clip.who, clip.name) for clip in item.clips] == [("MELT0002 mirror ball", "MELT0002_pl01")]
        assert not item.blocks

    def test_a_blank_duplicate_row_says_it_can_go(self, tmp_path: Path) -> None:
        """Turnover135's A001_09301520_C026_S003 on two rows, the first with no Shot Type."""
        batch = scanned(turnover(tmp_path))
        names = "MELT0001_pl01, OTHER.mov"
        batch.turnovers[0].qc.append(QCResult("QC-064", "warning", "turnover", f"2 clips ...: {names}"))
        item = titled(only(batch), fixit.ADVICE["QC-064"].title)
        assert item.clips == [
            fixit.Clip(name="MELT0001_pl01", detail=fixit.DUPLICATE_ROW),
            fixit.Clip(name="OTHER.mov"),
        ]

    def test_the_editors_own_findings_are_left_out(self, tmp_path: Path) -> None:
        batch = scanned(turnover(tmp_path))
        batch.rows[0].qc.append(QCResult("QC-031", "error", "row", "In/Out outside"))
        batch.turnovers[0].qc.append(QCResult("QC-069", "error", "turnover", "folder moved"))
        assert only(batch).items == []


class TestDetails:
    def test_handles_say_which_side_in_words(self) -> None:
        message = "0 before In and 3 after Out, fewer than the 8 handle frames expected"
        assert fixit._handles_detail(message) == (
            "no spare frames before the cut and only 3 spare frames after the cut"
        )

    def test_the_fix_in_resolve_prefix_is_not_repeated(self) -> None:
        assert fixit._plain(models.FIX_IN_RESOLVE + "no AMF") == "no AMF"


class TestTheAdvice:
    def test_every_fix_in_resolve_rule_has_words_for_ben(self) -> None:
        assert set(fixit.ADVICE) >= models.RESOLVE_FIX_RULES

    def test_every_rule_it_speaks_for_is_in_qc_rules(self) -> None:
        documented = set(re.findall(r"^\| (QC-\d{3}) \|", Path("docs/QC_RULES.md").read_text(), re.MULTILINE))
        assert set(fixit.ADVICE) <= documented

    def test_an_ignored_part_of_an_amf_does_not_say_the_clf_is_used(self) -> None:
        """QC-077 is also said of an AMF that names no CLF (`scan._cdl_finding`)."""
        assert "CLF" not in fixit.ADVICE["QC-077"].explain

    def test_no_rule_ids_reach_the_page(self, tmp_path: Path) -> None:
        folder = turnover(tmp_path)
        for path in folder.glob("*.amf"):
            path.unlink()
        assert not re.search(r"QC-\d{3}", fixit.render(scanned(folder), DAY))


class TestThePage:
    def test_names_are_escaped(self, tmp_path: Path) -> None:
        batch = scanned(turnover(tmp_path))
        batch.rows[0].qc.append(QCResult("QC-012", "error", "row", "missing"))
        batch.rows[0].clip_name = "<b>clip</b>.mov"
        page = fixit.render(batch, DAY)
        assert "&lt;b&gt;clip&lt;/b&gt;.mov" in page and "<b>clip" not in page

    def test_it_is_written_beside_the_spreadsheets_whole(self, tmp_path: Path) -> None:
        batch = scanned(turnover(tmp_path))
        path = fixit.report_path(batch, tmp_path / "delivery", DAY)
        assert path == tmp_path / "delivery" / "MELT" / "_reports" / "fixit_report_sethcarroll_20261006.html"
        fixit.write(batch, path, DAY)
        assert path.read_text(encoding="utf-8").startswith("<!doctype html>")
        assert list(path.parent.iterdir()) == [path]

    def test_it_is_renamed_into_place_patiently(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Review, 2026-11-11: a bare rename refused while Drive syncs left the `.part`."""
        renamed: list[tuple[Path, Path]] = []
        real = atomic.replace

        def recorded(temp: Path, path: Path) -> None:
            renamed.append((temp, path))
            real(temp, path)

        monkeypatch.setattr(atomic, "replace", recorded)
        path = tmp_path / "report.html"
        fixit.write(scanned(turnover(tmp_path)), path, DAY)
        assert renamed == [(path.with_name("report.html.part"), path)]

    def test_the_page_loads_nothing_from_elsewhere(self, tmp_path: Path) -> None:
        """Opened from disk and sent on as a file, so it must work offline."""
        page = fixit.render(scanned(turnover(tmp_path)), DAY)
        assert "http" not in page and "<script" not in page


class TestWhatHolds:
    """The labels say what actually holds (review, 2026-11-08): a turnover error that holds no
    clip does not say it stops clips, and a turnover that delivers nothing does not say
    "Nothing held back"."""

    def test_a_turnover_qc_071_does_not_stop_the_delivery(self, tmp_path: Path) -> None:
        batch = scanned(turnover(tmp_path))
        batch.turnovers[0].qc.append(QCResult("QC-071", "error", "turnover", "two ALEs"))
        report = only(batch)
        item = titled(report, fixit.ADVICE["QC-071"].title)
        assert not item.blocks
        assert report.blocked == 0 and fixit._status(report) == "Every clip is ready."
        assert "Does not hold any clip back." in fixit._item_html(item)

    def test_a_turnover_with_no_edl_delivers_nothing(self, tmp_path: Path) -> None:
        found = Turnover(turnover_id="t1", folder=tmp_path / FOLDER)
        found.qc.append(QCResult("QC-001", "error", "turnover", "Ben's EDL is missing"))
        report = only(Batch(name="b", turnovers=[found]))
        item = titled(report, fixit.ADVICE["QC-001"].title)
        assert item.blocks
        assert "Nothing in this turnover can be delivered until it is fixed." in fixit._item_html(item)
        assert "Stops these clips" not in fixit._item_html(item)
        assert fixit._status(report) == "Nothing can be delivered yet."
        assert "One thing to fix. Nothing can be delivered yet." in fixit.render(
            Batch(name="b", turnovers=[found]), DAY
        )

    def test_a_moved_turnover_holds_every_clip(self, tmp_path: Path) -> None:
        batch = scanned(turnover(tmp_path))
        batch.turnovers[0].qc.append(QCResult("QC-069", "error", "turnover", "not there any more"))
        report = only(batch)
        assert report.whole and report.blocked == report.clips == 2
        assert fixit._status(report) == "Every clip is waiting."
        page = fixit.render(batch, DAY)
        assert fixit.FOLDER_MOVED in page and fixit.NOTHING_TO_FIX not in page

    def test_a_row_error_still_stops_its_clip(self, tmp_path: Path) -> None:
        batch = scanned(turnover(tmp_path))
        batch.rows[0].qc.append(QCResult("QC-067", "error", "row", "two events"))
        item = titled(only(batch), fixit.ADVICE["QC-067"].title)
        assert item.blocks and item in fixit.to_fix(only(batch))


class TestForBen:
    """User, 2026-11-30: "Ben is colorist and editor. He is the one who runs Resolve and does
    all the exports. It's up to him to discover and fix all issues. He is not technical and is
    scared off by a huge list of errors even though they are all due to one issue."
    """

    URN = "urn:ampas:aces:transformId:v2.0:CSC.Apple.AppleLog_WideGamut_to_ACES.a2.v1"

    def wrong_camera(self, tmp_path: Path, shots: int, urns: list[str] | None = None) -> Batch:
        """Turnover182's shape: every AMF names a camera ProIngest has no conversion for, and the
        metadata CSV says Apple Log."""
        folder = turnover(tmp_path, shots=shots)
        rows = [(f"MELT{n:04d}_pl01", f"MELT{n:04d}", "pl01") for n in range(1, shots + 1)]
        fixtures.make_meta_csv(folder / "metadata.csv", rows, input_color_space="Apple Log")
        for index, amf in enumerate(sorted(folder.glob("*.amf"), key=lambda p: int(p.name.split("_")[-3]))):
            urn = (urns or [self.URN])[index % len(urns or [self.URN])]
            text = amf.read_text()
            start = text.index("<aces:inputTransform")
            end = text.index("</aces:inputTransform>") + len("</aces:inputTransform>")
            block = f"<aces:inputTransform><aces:transformId>{urn}</aces:transformId></aces:inputTransform>"
            amf.write_text(text[:start] + block + text[end:])
        return scanned(folder)

    def test_one_wrong_setting_on_many_clips_is_one_thing_to_fix(self, tmp_path: Path) -> None:
        shots = fixit.FOLD_ABOVE + 2
        batch = self.wrong_camera(tmp_path, shots)
        report = only(batch)
        (item,) = report.items
        assert fixit.heading(item) == "The camera color setting looks wrong on six clips."
        assert fixit.headline(report) == "One thing to fix. Every clip is waiting."
        page = fixit.render(batch, DAY)
        assert page.count(self.URN) == 1, "the cause once, above the clips"
        assert "The metadata CSV says: Apple Log" in page
        assert f"<details><summary>{shots} clips. Show them</summary>" in page
        assert page.count("<code>MELT") == shots, "every clip still named, inside the fold"
        assert "Reported by" not in page, "the detail already says where it came from"
        assert "When that is done, re-scan the turnover in ProIngest." in page

    def test_two_wrong_settings_are_two_things_to_fix(self, tmp_path: Path) -> None:
        other = self.URN.replace("AppleLog_WideGamut", "SomeOtherLog")
        report = only(self.wrong_camera(tmp_path, 4, [self.URN, other]))
        assert len(report.items) == 2 and fixit.headline(report).startswith("2 things to fix.")

    def test_a_few_clips_are_listed_in_the_open(self, tmp_path: Path) -> None:
        page = fixit.render(self.wrong_camera(tmp_path, fixit.FOLD_ABOVE), DAY)
        assert "<details><summary>" not in page

    def test_a_rule_with_a_detail_per_clip_stays_one_thing_to_fix(self, tmp_path: Path) -> None:
        batch = scanned(turnover(tmp_path, shots=3))
        for row in batch.rows:
            row.qc.append(QCResult("QC-014", "error", "row", f"{row.clip_name} is cut short"))
        report = only(batch)
        (item,) = report.items
        assert fixit.heading(item) == "Three files in the folder will not open."
        assert len(fixit.clip_groups(item.clips)) == 3

    def test_notes_are_folded_under_the_fixes_and_open_when_they_are_all_there_is(
        self, tmp_path: Path
    ) -> None:
        batch = scanned(turnover(tmp_path, shots=1))
        batch.rows[0].qc.append(QCResult("QC-028", "warning", "row", "no timecode"))
        assert '<details class="notes" open>' in fixit.render(batch, DAY)
        batch.rows[0].qc.append(QCResult("QC-012", "error", "row", "missing"))
        page = fixit.render(batch, DAY)
        assert '<details class="notes"><summary>Worth a look: One note.' in page

    def test_a_lens_grid_is_worth_a_look_to_deliver_by_hand(self, tmp_path: Path) -> None:
        batch = scanned(turnover(tmp_path, shots=2, shot_types=["pl01", "lensgrid"]))
        report = only(batch)
        (item,) = fixit.worth_a_look(report)
        assert item.advice is fixit.ADVICE["QC-090"] and not item.blocks
        assert [clip.name for clip in item.clips] == ["MELT0002_pl01"]
        assert fixit.headline(report) == "Every clip is ready."

    def test_the_page_never_speaks_of_its_reader_as_someone_else(self) -> None:
        said = [fixit.NOTHING_TO_FIX, fixit.PROINGEST_HOLDS, fixit.FOLDER_MOVED, fixit.DUPLICATE_ROW]
        said += [
            text
            for advice in [*fixit.ADVICE.values(), fixit.NO_PLATE]
            for text in (advice.title, advice.many, advice.explain)
        ]
        banned = ("the tool", "the editor", "the colorist", "ben", "config", "transform id", "held back")
        assert not [text for text in said if any(word in text.lower() for word in banned)]


class TestTheCount:
    """Review, 2026-11-11: what the status line counts is what the page and the planner hold."""

    def test_an_hdri_held_back_is_counted_with_the_clips(self, tmp_path: Path) -> None:
        """One clean plate and an HDRI held by its QC-066 read as "Every clip held back"."""
        batch = scanned(turnover(tmp_path, shots=1))
        hdri = ShotRow(turnover_id="t1", clip_name="MELT0001_pl01_HDRI_01_v01.exr")
        hdri.qc = [
            QCResult("QC-080", "info", "row", "HDRI"),
            QCResult("QC-066", "error", "row", "not in the cut"),
        ]
        batch.rows.append(hdri)
        report = only(batch)
        assert (report.blocked, report.clips) == (1, 2)
        assert fixit._status(report) == "1 of 2 clips are waiting. 1 is ready."

    def test_a_clip_held_by_the_editor_s_own_error_is_counted(self, tmp_path: Path) -> None:
        """QC-031 holds the row (`planner.holding_errors`) and has no words for Ben."""
        batch = scanned(turnover(tmp_path))
        batch.rows[0].qc.append(QCResult("QC-031", "error", "row", "In/Out outside"))
        report = only(batch)
        assert report.items == [] and report.blocked == 1
        assert fixit._status(report) == "1 of 2 clips are waiting. 1 is ready."
        page = fixit.render(batch, DAY)
        assert fixit.NOTHING_TO_FIX not in page and fixit.PROINGEST_HOLDS in page

    def test_a_skipped_clip_is_not_listed_or_counted(self, tmp_path: Path) -> None:
        batch = scanned(turnover(tmp_path))
        batch.rows[0].skipped = True
        batch.rows[0].qc.append(QCResult("QC-012", "error", "row", "missing"))
        report = only(batch)
        assert report.items == [] and (report.blocked, report.clips) == (0, 1)
        assert fixit._status(report) == "Every clip is ready."


class TestTurnover161:
    """Every mistake in turnover161's handover (2026-11-10), each said plainly on the page.

    User, 2026-11-11: "Please be certain that the fix it link would have flagged all these user
    errors and would have explained them, simply." Rebuilt from fixture media: two cut clips
    with one `cp02`, a `pl01` that is not on the timeline, two different clips that are both a
    bare `colorChart`, an HDRI cut on the timeline and left out of the CSV, and AMFs from
    Resolve's `Still` preset, which writes no timestamp.
    """

    ROWS = (
        ("MELT0001_pl01", "MELT0001", "pl01"),
        ("MELT0002_pl01", "MELT0001", "cp02"),
        ("MELT0003_pl01", "MELT0001", "cp02"),
        ("MELT0004_pl01", "MELT0001", "colorChart"),
        ("MELT0005_pl01", "MELT0001", "colorChart"),
        ("MELT0006_pl01", "MELT0001", "pl01"),
    )
    HDRI = "MELT0001_pl01_HDRI_01_v01.exr"

    def handover(self, tmp_path: Path) -> Path:
        folder = fixtures.make_turnover(tmp_path / FOLDER, shots=6, frames=4)
        fixtures.make_meta_csv(folder / "metadata.csv", list(self.ROWS))
        cut = [name for name, _, _ in self.ROWS[:5]]
        fixtures.make_final_edl(folder / "FINAL_v01.edl", [*cut, self.HDRI], duration=4)
        for path in folder.glob("*.amf"):
            path.rename(path.with_name(path.name.replace("_2026-09-28_180306Z", "")))
        return folder

    def page(self, folder: Path) -> str:
        found = scanned(folder)
        qc.apply_batch_rules(found, fixtures.SMALL_RULES)
        return fixit.render(found, DAY)

    def test_the_plate_number_not_counted_up_names_both_clips_and_the_next_number(
        self, tmp_path: Path
    ) -> None:
        page = self.page(self.handover(tmp_path))
        assert fixit.ADVICE["QC-011"].title in page
        assert "MELT0002_pl01 and MELT0003_pl01 are both MELT0001 cp02. Make one cp03." in page

    def test_a_clip_off_the_timeline_is_not_on_the_page_and_holds_nothing(self, tmp_path: Path) -> None:
        page = self.page(self.handover(tmp_path))
        assert "MELT0006_pl01" not in page
        assert "are both MELT0001 pl01" not in page, "MELT0001_pl01 is cut and nothing else is pl01"

    def test_an_hdri_left_out_of_the_csv_is_said(self, tmp_path: Path) -> None:
        page = self.page(self.handover(tmp_path))
        assert fixit.ADVICE["QC-068"].title in page
        assert f"<code>{self.HDRI}</code> - EDL event 006" in page, "the clip and its event, once"
        assert "is on the timeline" not in page, "not the heading said again"

    def test_two_charts_with_one_name_are_said(self, tmp_path: Path) -> None:
        page = self.page(self.handover(tmp_path))
        assert fixit.ADVICE["QC-072"].title in page
        assert "are both MELT0001 colorChart01" in page and "colorChart02" in page

    def test_the_still_preset_amfs_are_read(self, tmp_path: Path) -> None:
        page = self.page(self.handover(tmp_path))
        assert fixit.ADVICE["QC-046"].title not in page
        assert fixit.ADVICE["QC-075"].title not in page

    def test_a_folder_with_no_amfs_says_so(self, tmp_path: Path) -> None:
        """Turnover161 at 14:15: a new EDL had arrived and its AMFs had not."""
        folder = self.handover(tmp_path)
        for path in folder.glob("*.amf"):
            path.unlink()
        page = self.page(folder)
        said = "The turnover folder has no AMFs at all, and the metadata CSV has no Input Color Space."
        assert said in page
