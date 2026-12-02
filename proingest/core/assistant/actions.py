"""What Ask may suggest, and how a suggestion Ben confirms is carried out (plan 6.3, A6, A7).

The model only proposes. A propose tool checks the suggestion against this list and
hands back a `Proposal`, which the window shows as a card; nothing changes until Ben
presses Do it. Then `apply_file_change` checks the target is still what the model read,
backs up what it overwrites, writes atomically and logs one line. Changes the window
owns (a shot code, which goes through the Shot Code cell, and the app actions) are
carried out there, so their locks and refusals apply.

The list is closed: the "Without Resolve: yes" fixes of the two notes pages and nothing
else. Never an AMF, a CLF, the EDL or a media file's contents, nothing in the delivery
folder, and nothing outside the turnover folder but the set-aside folder beside it.
"""

from __future__ import annotations

import logging
import shutil
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Literal

from proingest.core import atomic, metacsv, naming, scan
from proingest.core.assistant import csvedit
from proingest.core.assistant.loop import Tool, ToolOutput
from proingest.core.assistant.tools import Workspace, find_rows, find_turnover
from proingest.core.models import Turnover

log = logging.getLogger(__name__)

Kind = Literal["shot_code", "shot_type", "rename", "set_aside", "rename_turnover", "app"]

APP_ACTIONS = {
    "rescan_shot": "Re-scan {shot}",
    "rescan_turnover": "Re-scan {turnover}",
    "build_stringout": "Build the stringout of {turnover}",
    "run": "Run",
    "save_logs": "Save the logs as a CSV",
    "fixit_report": "Open the Fix-it report",
    "open_folder": "Show {turnover} in Finder",
}
"""The app actions Ask may suggest (the user: "help to control a tool"), each done by the
window's own code for it."""

NOT_RENAMED = frozenset({".amf", ".clf", ".edl", ".csv", ".ale", ".drt", ".otio"})
"""Exports Ben makes in Resolve: renaming one is never the fix, re-exporting is."""

SET_ASIDE_SUFFIX = "_set_aside"
"""Q1 (OQ-112): a file set aside goes to `<turnover folder>_set_aside` beside it, because
every folder inside a turnover is searched for media (only `proxy` is passed over)."""

CSV_NOTE = (
    "Your next metadata export from Resolve will put the old value back unless you change it "
    "in Resolve too: select the clip in the Media Pool, then in the Metadata panel set Shot Type."
)


class Refused(Exception):
    """A suggestion outside the list, or one whose target is not what the model read."""


@dataclass(frozen=True)
class Proposal:
    kind: Kind
    summary: str
    """What it will do, in a line, for the card's heading and the log."""

    why: str
    turnover_id: str = ""
    before: str = ""
    after: str = ""
    path: Path | None = None
    """The file or folder it changes."""

    clip: str = ""
    stamp: tuple[int, int] | None = None
    """The file's size and modification time when proposed: a file changed since is refused."""

    cells: tuple[tuple[int, int], ...] = ()
    """For a CSV edit, the (record, column) cells it sets."""

    note: str = ""
    action: str = ""
    """For an app action, its key in `APP_ACTIONS`."""


def _stamp(path: Path) -> tuple[int, int]:
    status = path.stat()
    return status.st_size, status.st_mtime_ns


def _turnover(ws: Workspace, name: str) -> Turnover:
    found = find_turnover(ws.batch, name)
    if found is None:
        raise Refused(f"no turnover called {name} is in the batch")
    return found


def _inside(path: Path, folder: Path, ws: Workspace) -> Path:
    """`path` resolved, if it is inside `folder` and not in the delivery folder."""
    resolved = path.resolve()
    if not resolved.is_relative_to(folder.resolve()):
        raise Refused(f"{path.name} is not inside the turnover folder")
    root = ws.batch.delivery_root
    if root is not None and resolved.is_relative_to(root.resolve()):
        raise Refused("nothing in the delivery folder is changed")
    return resolved


def _file_in(ws: Workspace, turnover: Turnover, file: str) -> Path:
    """A file of the turnover by its path inside the folder, or by its name if unique."""
    direct = turnover.folder / file
    if direct.is_file():
        return _inside(direct, turnover.folder, ws)
    matches = [p for p in turnover.folder.rglob(Path(file).name) if p.is_file()]
    if len(matches) != 1:
        raise Refused(
            f"{file} is not in the turnover folder"
            if not matches
            else f"{len(matches)} files are called {file}"
        )
    return _inside(matches[0], turnover.folder, ws)


def propose_shot_code(ws: Workspace, shot: str, new_code: str, why: str) -> Proposal:
    rows = find_rows(ws.batch, shot)
    if len(rows) != 1:
        raise Refused(f"name one clip: {len(rows)} clips match {shot}" if rows else f"no clip called {shot}")
    row = rows[0]
    if naming.parse_shot_code(new_code.strip(), ws.show_pattern) is None:
        raise Refused(f"{new_code} is not a shot code (show letters, then four digits, like SECA0001)")
    return Proposal(
        "shot_code",
        f"Correct the shot code of {row.clip_name} from {row.shot_code or 'none'} to {new_code.strip()}",
        why,
        row.turnover_id,
        before=row.shot_code or "",
        after=new_code.strip(),
        clip=row.clip_name,
        note="ProIngest keeps this correction for the clip, through a re-scan and a new export.",
    )


def propose_shot_type(ws: Workspace, turnover: str, clip: str, new_type: str, why: str) -> Proposal:
    found = _turnover(ws, turnover)
    if found.csv_path is None:
        raise Refused(f"no metadata CSV is known for {turnover}")
    if not metacsv.known_shot_type(new_type.strip()):
        raise Refused(f"{new_type} is not a Shot Type ProIngest knows")
    path = _inside(found.csv_path, found.folder, ws)
    try:
        records = csvedit.read_rows(path.read_bytes())
    except (OSError, csvedit.CsvEditError) as exc:
        raise Refused(f"{path.name} cannot be read: {exc}") from exc
    header = [cell.strip().casefold() for cell in records[0]] if records else []
    type_columns = [i for i, column in enumerate(header) if column == "shot type"]
    if "file name" not in header or not type_columns:
        raise Refused(f"{path.name} has no File Name or Shot Type column")
    name_column = header.index("file name")
    matching = [
        n
        for n, row in enumerate(records)
        if n and len(row) > name_column and row[name_column].strip().casefold() == clip.strip().casefold()
    ]
    if len(matching) != 1:
        raise Refused(
            f"{path.name} has {len(matching)} rows for {clip}; fix it in Resolve"
            if matching
            else f"no row for {clip}"
        )
    record = matching[0]
    row = records[record]
    before = " / ".join(dict.fromkeys((row[c] if c < len(row) else "") or "(empty)" for c in type_columns))
    return Proposal(
        "shot_type",
        f"Set the Shot Type of {clip} in {path.name} to {new_type.strip()}",
        why,
        found.turnover_id,
        before=before,
        after=new_type.strip(),
        path=path,
        clip=clip,
        stamp=_stamp(path),
        cells=tuple((record, c) for c in type_columns),
        note=CSV_NOTE,
    )


def propose_rename(ws: Workspace, turnover: str, file: str, new_name: str, why: str) -> Proposal:
    found = _turnover(ws, turnover)
    path = _file_in(ws, found, file)
    new_name = new_name.strip()
    if path.suffix.lower() in NOT_RENAMED:
        raise Refused(f"{path.name} is an export from Resolve: export it again rather than rename it")
    if "/" in new_name or "\\" in new_name or new_name in ("", ".", ".."):
        raise Refused("the new name must be a file name, not a path")
    if Path(new_name).suffix.lower() != path.suffix.lower():
        raise Refused(f"{new_name} would change the file's type ({path.suffix})")
    if found.csv_path is not None:
        try:
            header, rows = metacsv.table(found.csv_path)
        except metacsv.MetaCsvError as exc:
            raise Refused(f"the metadata CSV cannot be read: {exc}") from exc
        column = next((i for i, c in enumerate(header) if c.casefold() == "file name"), None)
        if column is None or not any(row[column] == new_name for row in rows):
            raise Refused(f"no row of the metadata CSV has the File Name {new_name}")
    destination = path.with_name(new_name)
    if destination.exists():
        raise Refused(f"{new_name} is already in that folder")
    return Proposal(
        "rename",
        f"Rename {path.name} to {new_name}",
        why,
        found.turnover_id,
        before=path.name,
        after=new_name,
        path=path,
        stamp=_stamp(path),
    )


def set_aside_folder(turnover_folder: Path) -> Path:
    return turnover_folder.with_name(turnover_folder.name + SET_ASIDE_SUFFIX)


def propose_set_aside(ws: Workspace, turnover: str, file: str, why: str) -> Proposal:
    found = _turnover(ws, turnover)
    path = _file_in(ws, found, file)
    relative = path.relative_to(found.folder.resolve())
    destination = set_aside_folder(found.folder) / relative
    if destination.exists():
        raise Refused(f"{destination.name} is already in {destination.parent.name}")
    return Proposal(
        "set_aside",
        f"Move {relative} out of the turnover, into {set_aside_folder(found.folder).name}",
        why,
        found.turnover_id,
        before=str(relative),
        after=str(destination),
        path=path,
        stamp=_stamp(path),
    )


def propose_rename_turnover(ws: Workspace, turnover: str, new_name: str, why: str) -> Proposal:
    found = _turnover(ws, turnover)
    new_name = new_name.strip()
    if scan.TURNOVER_FOLDER_PATTERN.match(new_name) is None or "/" in new_name or "\\" in new_name:
        raise Refused(f"{new_name} is not turnover###_MM_DD_YY_<shooter>")
    if found.folder.with_name(new_name).exists():
        raise Refused(f"a folder called {new_name} is already there")
    return Proposal(
        "rename_turnover",
        f"Rename the turnover folder {found.folder.name} to {new_name}",
        why,
        found.turnover_id,
        before=found.folder.name,
        after=new_name,
        path=found.folder,
        note="ProIngest then looks for the turnover under its new name.",
    )


def propose_action(ws: Workspace, action: str, why: str, turnover: str = "", shot: str = "") -> Proposal:
    if action not in APP_ACTIONS:
        raise Refused(f"{action} is not an action; the actions are {', '.join(APP_ACTIONS)}")
    turnover_id = ""
    if "{turnover}" in APP_ACTIONS[action]:
        turnover_id = _turnover(ws, turnover).turnover_id
    clip = ""
    if "{shot}" in APP_ACTIONS[action]:
        rows = find_rows(ws.batch, shot)
        if not rows:
            raise Refused(f"no clip called {shot}")
        clip, turnover_id = rows[0].clip_name, rows[0].turnover_id
    name = next((t.folder.name for t in ws.batch.turnovers if t.turnover_id == turnover_id), turnover)
    return Proposal(
        "app",
        APP_ACTIONS[action].format(turnover=name, shot=shot),
        why,
        turnover_id,
        clip=clip,
        action=action,
    )


def apply_file_change(proposal: Proposal, backup_root: Path, now: datetime | None = None) -> str:
    """Carry out a confirmed file change; returns what was done, for the card and the log.

    Raises `Refused` if the target is no longer what the proposal read.
    """
    if proposal.kind in ("shot_code", "app") or proposal.path is None:
        raise ValueError(f"{proposal.kind} is carried out by the window, not here")
    path = proposal.path
    if not path.exists():
        raise Refused(f"{path.name} is no longer there")
    if proposal.stamp is not None and _stamp(path) != proposal.stamp:
        raise Refused(f"{path.name} has changed since Ask read it; ask again")
    if proposal.kind == "shot_type":
        _set_csv_cells(proposal, backup_root, now or datetime.now())
    elif proposal.kind == "rename":
        _move(path, path.with_name(proposal.after))
    elif proposal.kind == "set_aside":
        _move(path, Path(proposal.after))
    elif proposal.kind == "rename_turnover":
        _move(path, path.with_name(proposal.after))
    log.info("ask: %s (confirmed)", proposal.summary)
    return proposal.summary


def _set_csv_cells(proposal: Proposal, backup_root: Path, now: datetime) -> None:
    assert proposal.path is not None
    path = proposal.path
    raw = path.read_bytes()
    try:
        new = csvedit.set_cells(raw, dict.fromkeys(proposal.cells, proposal.after))
    except csvedit.CsvEditError as exc:
        raise Refused(f"{path.name} could not be edited: {exc}") from exc
    backup = backup_root / now.strftime("%Y%m%d-%H%M%S") / path.name
    backup.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, backup)
    temp = path.with_name(f".{path.name}.ask.part")
    temp.write_bytes(new)
    atomic.replace(temp, path)
    log.info("ask: backed up %s to %s", path.name, backup)


def _move(source: Path, destination: Path) -> None:
    if destination.exists():
        raise Refused(f"{destination.name} is already there")
    destination.parent.mkdir(parents=True, exist_ok=True)
    atomic.patiently(lambda: source.rename(destination))


def action_tools(ws: Workspace) -> list[Tool]:
    """The propose tools: each answers with a card for Ben, or why it was refused."""

    def offer(make: Callable[..., Proposal]) -> Callable[..., ToolOutput]:
        def run(**kwargs: str) -> ToolOutput:
            try:
                proposal = make(ws, **kwargs)
            except Refused as exc:
                return ToolOutput(f"refused: {exc}")
            return ToolOutput(
                f"Ben sees a card: {proposal.summary}. Nothing changes unless he says so.", proposal
            )

        return run

    text = {"type": "string"}
    why = {"type": "string", "description": "one sentence to Ben on why"}
    return [
        Tool(
            "propose_shot_code",
            "Suggest correcting a clip's shot code inside ProIngest, kept through re-scans. "
            "Preferred to editing Shot in the CSV.",
            {"shot": text, "new_code": text, "why": why},
            offer(propose_shot_code),
            ("shot", "new_code", "why"),
        ),
        Tool(
            "propose_shot_type",
            "Suggest setting one clip's Shot Type in the metadata CSV. Ben's next export undoes it "
            "unless he changes it in Resolve too.",
            {"turnover": text, "clip": text, "new_type": text, "why": why},
            offer(propose_shot_type),
            ("turnover", "clip", "new_type", "why"),
        ),
        Tool(
            "propose_rename",
            "Suggest renaming a media file in the turnover folder back to the CSV's File Name.",
            {"turnover": text, "file": text, "new_name": text, "why": why},
            offer(propose_rename),
            ("turnover", "file", "new_name", "why"),
        ),
        Tool(
            "propose_set_aside",
            "Suggest moving a stray file out of the turnover folder, into a folder beside it.",
            {"turnover": text, "file": text, "why": why},
            offer(propose_set_aside),
            ("turnover", "file", "why"),
        ),
        Tool(
            "propose_rename_turnover",
            "Suggest renaming the turnover folder to turnover###_MM_DD_YY_<shooter>.",
            {"turnover": text, "new_name": text, "why": why},
            offer(propose_rename_turnover),
            ("turnover", "new_name", "why"),
        ),
        Tool(
            "propose_action",
            "Suggest something for ProIngest to do: " + ", ".join(APP_ACTIONS) + ".",
            {"action": text, "turnover": text, "shot": text, "why": why},
            offer(propose_action),
            ("action", "why"),
        ),
    ]
