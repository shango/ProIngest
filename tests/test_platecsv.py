"""core/platecsv.py: the plate metadata CSV in each shot folder (OQ-120).

A row per plate that landed, the columns from a list (Settings), ProIngest's own values
and the Resolve metadata CSV's, a missing value an empty cell, the file at the plates'
version, written atomically, and QC-145 when it cannot be.
"""

from __future__ import annotations

import csv
from pathlib import Path

import pytest

from proingest.core import naming, platecsv
from proingest.core.models import Batch, Deliverable, QCResult, ShotRow, Turnover

HEADER = "File Name,Shot,Shot Type,Location,Camera Type,ISO,Comments,ISO\n"


def deliverables(stem: str, version: int = 1, frames: int = 96, status: str = "done") -> list[Deliverable]:
    shot = stem.split("_")[0]
    folder = Path("/delivery") / shot[:-4] / shot
    v = f"v{version:02d}"
    made = [
        ("raw_dir", f"{stem}_raw_4k_{v}", "4k"),
        ("raw_dir", f"{stem}_raw_HD_{v}", "HD"),
        ("ref_mp4", f"{stem}_ref_4k_{v}.mp4", "4k"),
        ("ref_mp4", f"{stem}_ref_HD_{v}.mp4", "HD"),
    ]
    return [
        Deliverable(
            kind=kind,
            name=name,
            path=folder / name,
            version=version,
            res=res,
            status=status,  # type: ignore[arg-type]
            frame_count=frames if kind == "raw_dir" else 0,
        )
        for kind, name, res in made
    ]


def plate(shot: str, kind: str, index: str, clip: str, **kwargs: object) -> ShotRow:
    row = ShotRow(
        turnover_id="t1",
        clip_name=clip,
        identity=naming.ShotIdentity(shot_code=shot, kind=kind, index=index),
    )
    row.deliverables = deliverables(f"{shot}_{kind}{index}")
    for key, value in kwargs.items():
        setattr(row, key, value)
    return row


def batch_with(tmp_path: Path, rows: list[ShotRow], csv_text: str | None = HEADER) -> Batch:
    folder = tmp_path / "turnover"
    folder.mkdir(exist_ok=True)
    csv_path = folder / "meta.csv"
    if csv_text is not None:
        # Resolve writes UTF-16 with a byte order mark (`metacsv._decode`).
        csv_path.write_text(csv_text, encoding="utf-16")
    return Batch(
        name="b",
        delivery_root=tmp_path / "delivery",
        turnovers=[Turnover(turnover_id="t1", folder=folder, csv_path=csv_path)],
        rows=rows,
    )


def read(path: Path) -> list[list[str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.reader(handle))


RESOLVE = HEADER + (
    "A001.mov,EVAN1003,pl01,Joshua Tree,ARRI Alexa 35,800,,\n"
    "A002.mov,EVAN1003,pl02,,Sony Venice,,a note,1600\n"
    "B001.mov,EVAN1004,pl01,Mojave,RED,,,\n"
)


def test_one_file_per_shot_a_row_per_plate(tmp_path: Path) -> None:
    rows = [
        plate("EVAN1003", "pl", "01", "A001.mov"),
        plate("EVAN1003", "pl", "02", "A002.mov"),
        plate("EVAN1004", "pl", "01", "B001.mov"),
    ]
    batch = batch_with(tmp_path, rows, RESOLVE)
    columns = ["Shot Code", "Element", "Version", "Location", "Camera Type", "ISO", "Shooter"]
    made = platecsv.write(batch, tmp_path / "delivery", ["EVAN1003", "EVAN1004"], columns)
    first = tmp_path / "delivery" / "EVAN" / "EVAN1003" / "EVAN1003_metadata_v01.csv"
    assert [m.path for m in made] == [
        first,
        tmp_path / "delivery" / "EVAN" / "EVAN1004" / "EVAN1004_metadata_v01.csv",
    ]
    assert read(first) == [
        columns,
        ["EVAN1003", "pl01", "v01", "Joshua Tree", "ARRI Alexa 35", "800", ""],
        # A missing value is empty; a repeated column gives its first filled value.
        ["EVAN1003", "pl02", "v01", "", "Sony Venice", "1600", ""],
    ]
    assert not list(first.parent.glob("*.part"))


def test_the_own_columns(tmp_path: Path) -> None:
    batch = batch_with(tmp_path, [plate("EVAN1003", "pl", "01", "A001.mov")], RESOLVE)
    columns = list(platecsv.OWN_COLUMNS)
    (made,) = platecsv.write(batch, tmp_path / "delivery", ["EVAN1003"], columns)
    assert made.path is not None
    assert read(made.path)[1] == [
        "EVAN1003",
        "pl01",
        "v01",
        "1001",
        "1096",
        "96",
        "EVAN1003_pl01_raw_4k_v01",
        "EVAN1003_pl01_raw_HD_v01",
        "EVAN1003_pl01_ref_4k_v01.mp4",
        "EVAN1003_pl01_ref_HD_v01.mp4",
        "",
    ]


def test_names_are_matched_in_any_case_and_the_list_s_spelling_is_kept(tmp_path: Path) -> None:
    batch = batch_with(tmp_path, [plate("EVAN1003", "pl", "01", "A001.mov")], RESOLVE)
    (made,) = platecsv.write(batch, tmp_path / "delivery", ["EVAN1003"], ["location", "shot code"])
    assert made.path is not None
    assert read(made.path) == [["location", "shot code"], ["Joshua Tree", "EVAN1003"]]


def test_an_empty_list_is_the_default_and_repeats_are_dropped() -> None:
    assert platecsv.columns_in_use([]) == list(platecsv.DEFAULT_COLUMNS)
    assert platecsv.columns_in_use([" ", "ISO", "iso", " Location "]) == ["ISO", "Location"]


def test_the_default_starts_with_our_own_and_names_what_the_user_asked_for() -> None:
    assert platecsv.DEFAULT_COLUMNS[: len(platecsv.OWN_COLUMNS)] == tuple(platecsv.OWN_COLUMNS)
    for asked in ("Shooter", "Location", "Camera Type", "Shot Type"):
        assert asked in platecsv.DEFAULT_COLUMNS


def test_only_plates_that_landed_are_rows(tmp_path: Path) -> None:
    held = plate("EVAN1003", "pl", "02", "A002.mov")
    held.qc.append(QCResult("QC-012", "error", "row", "missing"))
    failed = plate("EVAN1003", "pl", "03", "A003.mov")
    failed.deliverables[0].status = "failed"
    rows = [
        plate("EVAN1003", "pl", "01", "A001.mov"),
        held,
        failed,
        plate("EVAN1003", "pl", "04", "A004.mov", skipped=True),
        plate("EVAN1003", "cp", "01", "C001.mov"),
        plate("EVAN1003", "wit", "01", "W001.mov"),
    ]
    batch = batch_with(tmp_path, rows, RESOLVE)
    assert [r.clip_name for r in platecsv.landed_plates(batch, naming.DEFAULT_SHOW_PATTERN)["EVAN1003"]] == [
        "A001.mov"
    ]


def test_the_file_takes_the_plates_highest_version(tmp_path: Path) -> None:
    again = plate("EVAN1003", "pl", "02", "A002.mov")
    again.deliverables = deliverables("EVAN1003_pl02", version=3)
    batch = batch_with(tmp_path, [plate("EVAN1003", "pl", "01", "A001.mov"), again], RESOLVE)
    (made,) = platecsv.write(batch, tmp_path / "delivery", ["EVAN1003"], ["Element", "Version"])
    assert made.path is not None and made.path.name == "EVAN1003_metadata_v03.csv"
    assert read(made.path)[1:] == [["pl01", "v01"], ["pl02", "v03"]]


def test_a_corrected_shot_code_files_it_under_the_correction(tmp_path: Path) -> None:
    moved = plate("EVAN1003", "pl", "01", "A001.mov", shot_code_override="EVAN1013")
    batch = batch_with(tmp_path, [moved], RESOLVE)
    shots = platecsv.shots_to_write(batch, moved.deliverables, naming.DEFAULT_SHOW_PATTERN)
    assert shots == ["EVAN1013"]
    (made,) = platecsv.write(batch, tmp_path / "delivery", shots, ["Shot Code", "Shot"])
    assert made.path == tmp_path / "delivery" / "EVAN" / "EVAN1013" / "EVAN1013_metadata_v01.csv"
    assert read(made.path)[1] == ["EVAN1013", "EVAN1003"]


def test_only_shots_the_run_wrote_a_plate_into(tmp_path: Path) -> None:
    one, two = plate("EVAN1003", "pl", "01", "A001.mov"), plate("EVAN1004", "pl", "01", "B001.mov")
    still = plate("EVAN1005", "cp", "01", "C001.mov")
    batch = batch_with(tmp_path, [one, two, still], RESOLVE)
    written = [*two.deliverables, *still.deliverables]
    assert platecsv.shots_to_write(batch, written, naming.DEFAULT_SHOW_PATTERN) == ["EVAN1004"]
    existed = [Deliverable(**{**vars(item), "status": "exists"}) for item in one.deliverables]
    assert platecsv.shots_to_write(batch, existed, naming.DEFAULT_SHOW_PATTERN) == []


def test_a_csv_that_cannot_be_read_leaves_its_columns_empty(tmp_path: Path) -> None:
    batch = batch_with(tmp_path, [plate("EVAN1003", "pl", "01", "A001.mov")], csv_text=None)
    (made,) = platecsv.write(batch, tmp_path / "delivery", ["EVAN1003"], ["Element", "Location"])
    assert made.path is not None and read(made.path) == [["Element", "Location"], ["pl01", ""]]


def test_a_file_that_cannot_be_written_is_qc_145_and_tried_again(tmp_path: Path) -> None:
    rows = [plate("EVAN1003", "pl", "01", "A001.mov"), plate("EVAN1004", "pl", "01", "B001.mov")]
    batch = batch_with(tmp_path, rows, RESOLVE)
    blocked = tmp_path / "delivery" / "EVAN" / "EVAN1003"
    blocked.parent.mkdir(parents=True)
    blocked.write_text("a file where the shot folder goes")
    made = platecsv.write(batch, tmp_path / "delivery", ["EVAN1003", "EVAN1004"], ["Element"])
    assert made[0].path is None and made[0].problem and made[1].path is not None
    (result,) = rows[0].qc
    assert result.rule_id == "QC-145" and result.severity == "error"
    assert "EVAN1003_metadata_v01.csv was not written" in result.message
    assert not rows[1].qc
    # It holds nothing (phase B), and the next run that ends writes it again.
    assert "EVAN1003" in platecsv.landed_plates(batch, naming.DEFAULT_SHOW_PATTERN)
    assert platecsv.shots_to_write(batch, [], naming.DEFAULT_SHOW_PATTERN) == ["EVAN1003"]
    blocked.unlink()
    platecsv.write(batch, tmp_path / "delivery", ["EVAN1003"], ["Element"])
    assert not rows[0].qc and (blocked / "EVAN1003_metadata_v01.csv").is_file()


def test_the_file_has_no_byte_order_mark(tmp_path: Path) -> None:
    batch = batch_with(tmp_path, [plate("EVAN1003", "pl", "01", "A001.mov")], RESOLVE)
    (made,) = platecsv.write(batch, tmp_path / "delivery", ["EVAN1003"], ["Element"])
    assert made.path is not None and made.path.read_bytes().startswith(b"Element\r\n")


@pytest.mark.parametrize("version", [1, 12, 100])
def test_the_name_reads_back(version: int) -> None:
    name = naming.metadata_csv("EVAN1003", version)
    parsed = naming.parse_output_name(name)
    assert parsed is not None and (parsed.kind, parsed.shot_code, parsed.version) == (
        "metadata_csv",
        "EVAN1003",
        version,
    )
    assert naming.next_version([name]) == version + 1
    assert naming.parse_output_name(name + ".part") is None
