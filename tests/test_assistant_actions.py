"""core/assistant/actions.py: only the listed changes, each checked, backed up and logged."""

from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path

import pytest

from proingest.core.assistant import actions, csvedit
from proingest.core.assistant.actions import Refused
from proingest.core.assistant.loop import ToolOutput
from proingest.core.assistant.tools import Workspace
from proingest.core.models import Batch, ShotRow, Turnover
from tests.fixtures.names import identity_of

FOLDER = "turnover161_10_28_26_tester"
CSV = (
    "File Name,Shot,Shot Type,Comments,Shot Type\n"
    "A001_C001.mov,SECA0001,pl01,,pl01\n"
    "A001_C002.mov,SECA0002,,x,\n"
)


@pytest.fixture
def ws(tmp_path: Path) -> Workspace:
    folder = tmp_path / "source" / FOLDER
    (folder / "media").mkdir(parents=True)
    (folder / "media" / "A001_C001.mov").write_bytes(b"one")
    (folder / "media" / "A001_C002_copy.mov").write_bytes(b"two")
    (folder / "FINAL.edl").write_text("TITLE: x\n")
    (folder / "old.amf").write_text("<amf/>")
    csv_path = folder / "metadata.csv"
    csv_path.write_bytes(b"\xff\xfe" + CSV.encode("utf-16-le"))
    turnover = Turnover("t1", folder, edl_path=folder / "FINAL.edl", csv_path=csv_path, number=161)
    rows = [
        ShotRow("t1", "A001_C001.mov", identity=identity_of("SECA0001_pl01")),
        ShotRow("t1", "A001_C002.mov", identity=identity_of("SECA0002_pl01")),
    ]
    batch = Batch(turnovers=[turnover], rows=rows, delivery_root=tmp_path / "delivery")
    return Workspace(batch)


def folder_of(ws: Workspace) -> Path:
    return ws.batch.turnovers[0].folder


NOW = datetime(2026, 12, 2, 15, 30, 0)


class TestShotCode:
    def test_a_correction(self, ws: Workspace) -> None:
        p = actions.propose_shot_code(
            ws, "A001_C001.mov", "SECA0005", "the CSV says SECA0001 but the slate says 5"
        )
        assert (p.kind, p.before, p.after, p.clip) == ("shot_code", "SECA0001", "SECA0005", "A001_C001.mov")

    @pytest.mark.parametrize("code", ["seca5", "SECA000", "SECA00001", ""])
    def test_not_a_shot_code(self, ws: Workspace, code: str) -> None:
        with pytest.raises(Refused, match="is not a shot code"):
            actions.propose_shot_code(ws, "SECA0001", code, "")

    def test_no_such_clip(self, ws: Workspace) -> None:
        with pytest.raises(Refused, match="no clip"):
            actions.propose_shot_code(ws, "nothing", "SECA0005", "")

    def test_the_window_carries_it_out(self, ws: Workspace, tmp_path: Path) -> None:
        p = actions.propose_shot_code(ws, "SECA0001", "SECA0005", "")
        with pytest.raises(ValueError, match="window"):
            actions.apply_file_change(p, tmp_path / "backups")


class TestShotType:
    def test_both_shot_type_columns_change_and_nothing_else(
        self, ws: Workspace, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        csv_path = folder_of(ws) / "metadata.csv"
        original = csv_path.read_bytes()
        p = actions.propose_shot_type(ws, "161", "A001_C002.mov", "cp01", "it is the clean plate")
        assert p.cells == ((2, 2), (2, 4)) and p.before == "(empty)" and p.note == actions.CSV_NOTE
        with caplog.at_level(logging.INFO):
            done = actions.apply_file_change(p, tmp_path / "backups", NOW)
        assert done == "Set the Shot Type of A001_C002.mov in metadata.csv to cp01"
        assert csvedit.read_rows(csv_path.read_bytes())[2] == [
            "A001_C002.mov",
            "SECA0002",
            "cp01",
            "x",
            "cp01",
        ]
        assert csv_path.read_bytes() == original.replace(
            "SECA0002,,x,\n".encode("utf-16-le"), "SECA0002,cp01,x,cp01\n".encode("utf-16-le")
        )
        assert (tmp_path / "backups" / "20261202-153000" / "metadata.csv").read_bytes() == original
        assert f"ask: {done} (confirmed)" in caplog.text
        assert not list(folder_of(ws).glob(".*.part"))

    def test_an_unknown_type(self, ws: Workspace) -> None:
        with pytest.raises(Refused, match="not a Shot Type"):
            actions.propose_shot_type(ws, "161", "A001_C002.mov", "plate", "")

    def test_a_csv_changed_since_is_refused(self, ws: Workspace, tmp_path: Path) -> None:
        p = actions.propose_shot_type(ws, "161", "A001_C002.mov", "cp01", "")
        csv_path = folder_of(ws) / "metadata.csv"
        csv_path.write_bytes(csv_path.read_bytes() + "A001_C003.mov,SECA0003,pl,,pl\n".encode("utf-16-le"))
        with pytest.raises(Refused, match="has changed since"):
            actions.apply_file_change(p, tmp_path / "backups", NOW)
        assert not (tmp_path / "backups").exists()

    def test_a_clip_the_csv_lacks(self, ws: Workspace) -> None:
        with pytest.raises(Refused, match=r"no row for nothing\.mov"):
            actions.propose_shot_type(ws, "161", "nothing.mov", "pl", "")


class TestRename:
    def test_back_to_the_csv_s_name(self, ws: Workspace, tmp_path: Path) -> None:
        p = actions.propose_rename(ws, "161", "A001_C002_copy.mov", "A001_C002.mov", "renamed after export")
        actions.apply_file_change(p, tmp_path / "backups")
        assert (folder_of(ws) / "media" / "A001_C002.mov").read_bytes() == b"two"
        assert not (folder_of(ws) / "media" / "A001_C002_copy.mov").exists()

    @pytest.mark.parametrize(
        ("file", "new", "reason"),
        [
            ("old.amf", "x.amf", "export it again"),
            ("FINAL.edl", "B.edl", "export it again"),
            ("A001_C002_copy.mov", "A001_C002.mp4", "change the file's type"),
            ("A001_C002_copy.mov", "../A001_C002.mov", "not a path"),
            ("A001_C002_copy.mov", "A001_C009.mov", "no row of the metadata CSV"),
            ("A001_C002_copy.mov", "A001_C001.mov", "already in that folder"),
            ("../../outside.mov", "A001_C002.mov", "not inside the turnover folder"),
            ("missing.mov", "A001_C002.mov", "not in the turnover folder"),
        ],
    )
    def test_refusals(self, ws: Workspace, tmp_path: Path, file: str, new: str, reason: str) -> None:
        (tmp_path / "outside.mov").write_bytes(b"x")
        (tmp_path / "source" / "outside.mov").write_bytes(b"x")
        with pytest.raises(Refused, match=reason):
            actions.propose_rename(ws, "161", file, new, "")

    def test_the_delivery_folder_is_never_touched(self, ws: Workspace) -> None:
        ws.batch.delivery_root = folder_of(ws) / "media"
        with pytest.raises(Refused, match="delivery folder"):
            actions.propose_rename(ws, "161", "A001_C002_copy.mov", "A001_C002.mov", "")


class TestSetAside:
    def test_out_of_the_folder_keeping_its_place(self, ws: Workspace, tmp_path: Path) -> None:
        p = actions.propose_set_aside(ws, "161", "old.amf", "a stale AMF from an earlier export")
        actions.apply_file_change(p, tmp_path / "backups")
        assert not (folder_of(ws) / "old.amf").exists()
        assert (folder_of(ws).with_name(FOLDER + "_set_aside") / "old.amf").read_text() == "<amf/>"
        p2 = actions.propose_set_aside(ws, "161", "media/A001_C002_copy.mov", "")
        actions.apply_file_change(p2, tmp_path / "backups")
        assert (folder_of(ws).with_name(FOLDER + "_set_aside") / "media" / "A001_C002_copy.mov").is_file()

    def test_a_file_already_set_aside(self, ws: Workspace) -> None:
        aside = folder_of(ws).with_name(FOLDER + "_set_aside")
        aside.mkdir()
        (aside / "old.amf").write_text("x")
        with pytest.raises(Refused, match="already in"):
            actions.propose_set_aside(ws, "161", "old.amf", "")


class TestRenameTurnover:
    def test_a_good_name(self, ws: Workspace, tmp_path: Path) -> None:
        p = actions.propose_rename_turnover(ws, "161", "turnover162_10_29_26_tester", "")
        actions.apply_file_change(p, tmp_path / "backups")
        assert (tmp_path / "source" / "turnover162_10_29_26_tester" / "metadata.csv").is_file()

    @pytest.mark.parametrize("name", ["collected files", "turnover16_10_29_26_x", "turnover162_10_29_26_a/b"])
    def test_a_name_that_does_not_fit(self, ws: Workspace, name: str) -> None:
        with pytest.raises(Refused, match="turnover###_MM_DD_YY"):
            actions.propose_rename_turnover(ws, "161", name, "")


class TestAppActions:
    def test_rescan_a_shot(self, ws: Workspace) -> None:
        p = actions.propose_action(ws, "rescan_shot", "the file is back", shot="SECA0002")
        assert (p.kind, p.action, p.clip, p.turnover_id, p.summary) == (
            "app",
            "rescan_shot",
            "A001_C002.mov",
            "t1",
            "Re-scan SECA0002",
        )

    def test_build_the_stringout(self, ws: Workspace) -> None:
        p = actions.propose_action(ws, "build_stringout", "", turnover="161")
        assert p.summary == f"Build the stringout of {FOLDER}"

    def test_an_action_not_on_the_list(self, ws: Workspace) -> None:
        with pytest.raises(Refused, match="is not an action"):
            actions.propose_action(ws, "delete_delivery", "")


def test_the_tools_return_cards_or_refusals(ws: Workspace) -> None:
    tools = {tool.name: tool for tool in actions.action_tools(ws)}
    good = tools["propose_set_aside"].run(turnover="161", file="old.amf", why="stale")
    assert isinstance(good, ToolOutput)
    assert good.proposal is not None and good.text.startswith("Ben sees a card: Move old.amf")
    bad = tools["propose_rename"].run(turnover="161", file="old.amf", new_name="x.amf", why="")
    assert isinstance(bad, ToolOutput)
    assert bad.proposal is None and bad.text.startswith("refused: old.amf is an export")
