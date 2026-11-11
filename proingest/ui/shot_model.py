"""The shot list's model: a batch presented as turnovers with their rows beneath.

UI_SPEC section 2 is the column list and section 3 the row coloring. Both live here
rather than in the view, because what a cell says is a fact about the batch and what it
looks like is one color per state: a delegate that had to work either out would be
reading the model twice.

Editing (M5.3) is here too, because the cell that writes has to write to the row the
cell that reads read. Four columns are editable (FR-5) and `core/frames.py` is the input
grammar behind In and Out.

**A commit re-runs the row's rules and nothing else.** `qc.apply_row_rules` is per row
and cheap, which is what UI_SPEC section 5 asks for, and the only batch level input the
row rules take is the clip name counts QC-011 needs - which no editable cell can change,
since `clip_name` is the name the turnover arrived with and is not one of the four. The
rules that read the disk belong to pre-flight and to the run, and neither is a
keystroke's job.

Two levels and no more: a turnover, then its rows in timeline order, then one line for its
stringout (user, 2026-10-07), with a ball and a bar like a shot's. Sorting is fixed
(section 2), so there is no sort implementation to get wrong, and the search box filters
through a proxy rather than by rebuilding the model.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from typing import Any

from PySide6.QtCore import (
    QAbstractItemModel,
    QModelIndex,
    QObject,
    QPersistentModelIndex,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import QBrush, QColor, QPainter, QPixmap

from proingest.core import frames, qc, stringout
from proingest.core.models import Batch, Deliverable, InOut, ShotRow, Turnover
from proingest.ui.runner import RunProgress, format_eta

ModelIndex = QModelIndex | QPersistentModelIndex

NO_PARENT = QModelIndex()
"""The invalid index, which is what "the top level" means to `QAbstractItemModel`.

A module level one rather than `QModelIndex()` in each signature's default: Qt's own
signatures spell it that way, but a default that constructs an object is built once at
import and shared anyway, so this says so rather than looking like a fresh one per call.
"""


class DisplayMode(Enum):
    """What the In and Out cells show as their primary value. UI_SPEC section 2.

    Three states rather than two, and **frames is the default**: the frame number is
    what the model holds, what the rules quote, what the delivered sequence is numbered
    by and what gets typed into a cell. Timecode is derived at the boundary. Opening on
    the derived value would show the editor a translation of the thing they are about
    to edit rather than the thing itself.
    """

    FRAMES = "Frames"
    SOURCE_TC = "Source TC"
    RECORD_TC = "Record TC"

    def next(self) -> DisplayMode:
        """Ctrl+T cycles, and round again (UI_SPEC section 4)."""
        order = list(DisplayMode)
        return order[(order.index(self) + 1) % len(order)]

    @property
    def timecode_mode(self) -> frames.TimecodeMode:
        """Which anchor a timecode is read against. Meaningless in FRAMES."""
        return "record" if self is DisplayMode.RECORD_TC else "source"


class RowState(Enum):
    """The seven states of UI_SPEC section 3's table, in precedence order.

    Precedence matters because a row can be several at once: a skipped row with a
    warning is skipped, and a row whose render failed is failed even though it also has
    an error rule about it. The order below is the order they are tested in, and it runs
    from "the editor decided this" through "the machine is busy" to "nobody has done
    anything to it yet".
    """

    SKIPPED = "skipped"
    RENDERING = "rendering"
    FAILED = "failed"
    ERROR = "error"
    WARNING = "warning"
    DONE = "done"
    OK = "ok"


DOT_COLORS = {
    RowState.SKIPPED: QColor("#5c626d"),
    RowState.RENDERING: QColor("#4d8fd6"),
    RowState.FAILED: QColor("#cf5a52"),
    RowState.ERROR: QColor("#cf5a52"),
    RowState.WARNING: QColor("#cf9a3a"),
    RowState.DONE: QColor("#58a97a"),
    RowState.OK: QColor("#868d9a"),
}
"""One color per state, the palette `ui/theme.qss` states at the top. A stylesheet
cannot see a model, so the dot and the tint are painted from here."""

HOLLOW_STATES = frozenset({RowState.SKIPPED})
"""Drawn as an outline rather than filled: the row is deliberately not being delivered."""

TINTS = {
    RowState.FAILED: QColor(207, 90, 82, 28),
    RowState.ERROR: QColor(207, 90, 82, 28),
    RowState.WARNING: QColor(207, 154, 58, 24),
}
"""Faint red and faint amber, section 3. Every other state has no tint at all: a list
where most rows are tinted is a list where the tint means nothing."""

DIMMED_TEXT = QColor("#5c626d")
"""Skipped rows only, which section 3 calls dimmed text."""

DOT_SIZE = 9

SECONDARY_ROLE = Qt.ItemDataRole.UserRole + 1
"""Whichever representation is not primary, for the second line of an In or Out cell.

Section 2: nothing is ever hidden, only demoted. The delegate paints it; the model
decides what it says, because the model is what knows the display mode.
"""

ROW_ROLE = Qt.ItemDataRole.UserRole + 2
"""The `ShotRow` behind an index, for the metadata pane and the Issues dock."""

PROGRESS_ROLE = Qt.ItemDataRole.UserRole + 3
"""How far this row's deliverables have got, 0.0 to 1.0, for the bar section 7 asks for.

A float rather than the "3/5" text, because the bar and the text are two readings of the
same fact and the delegate should not have to parse one to draw the other.
"""

DELIVERED = frozenset({"done", "exists"})
"""The two statuses that mean the file is there. `exists` is a deliverable the planner
found already written at the current version, which is done as far as a bar is concerned."""


@dataclass(frozen=True)
class Column:
    """One column of section 2's list."""

    title: str
    width: int


INDENT = 20
"""How far one level of the tree steps in. Qt's own default, stated here because the
status column's width is derived from it.

A shot row sits two indents in - one for the group header's branch arrow and one for
itself - and `QTreeView` takes that out of the **first column**, not out of the row. A
status column narrower than two indents plus the dot leaves the cell with no width at
all, and a decoration with no rectangle is simply never drawn."""

STATUS_WIDTH = INDENT * 2 + DOT_SIZE + 14
"""Wide enough that a shot row's dot has somewhere to be. See `INDENT`: this was 30 and
the dot was invisible on every shot row in the list, while the model served it
correctly and every test that asked the model got one."""

COLUMNS = (
    Column("", STATUS_WIDTH),
    Column("Shot", 150),
    Column("Elem", 70),
    Column("Source", 230),
    Column("Res", 100),
    Column("FPS", 70),
    Column("In", 110),
    Column("Out", 110),
    Column("Dur", 70),
    Column("Max", 80),
    Column("Audio", 70),
    Column("Ver", 60),
    Column("Progress", 90),
    Column("Notes", 240),
)

STATUS, SHOT, ELEM, SOURCE, RES, FPS, IN, OUT, DURATION, MAX_AVAIL = range(10)
AUDIO, VERSION, PROGRESS, NOTES = range(10, 14)

EDITABLE_COLUMNS = (SHOT, IN, OUT, NOTES)
"""The cells the list owns and nothing else does (FR-5), in Tab order.

Everything else in the row is either read off the media, derived from these, or written
by a run. A tuple rather than a set because section 4 tabs through them in this order,
and there are four of them.
"""

FROZEN_COLUMNS = 3
"""Status, Shot and Elem stay put while the rest scrolls (section 2). The overlaid
second view that does it is its own chunk; this constant is where it will read the
count from, and it is stated here so the model and that view cannot disagree."""


def row_state(row: ShotRow) -> RowState:
    """Which of section 3's states this row is in, by the precedence above."""
    if row.skipped:
        return RowState.SKIPPED
    # A row put back by Re-scan is judged afresh, not by what the last run left it as.
    statuses = set() if row.rerun else {item.status for item in row.deliverables}
    if "rendering" in statuses:
        return RowState.RENDERING
    if "failed" in statuses:
        return RowState.FAILED
    if row.errors():
        return RowState.ERROR
    if row.warnings():
        return RowState.WARNING
    if statuses and statuses <= DELIVERED and not row.rerun:
        return RowState.DONE
    return RowState.OK


def turnover_state(turnover: Turnover, rows: list[ShotRow]) -> RowState:
    """The group header's aggregate: the worst state anything under it is in.

    A turnover's own rules count too, since QC-001 and QC-002 are turnover level and
    leave it with no rows at all to carry the color.
    """
    states = [row_state(row) for row in rows]
    if any(result.severity == "error" for result in turnover.qc):
        states.append(RowState.ERROR)
    elif any(result.severity == "warning" for result in turnover.qc):
        states.append(RowState.WARNING)
    if not states:
        return RowState.OK
    order = list(RowState)
    return min(states, key=order.index)


STRINGOUT_LABEL = "Stringout"

ESTIMATING = "Estimating time left"
"""The stringout line's Notes before its first event is encoded: no rate to go on yet."""


def stringout_eta(fraction: float, elapsed: float) -> float | None:
    """Seconds left on a stringout build, at its average rate so far, or None before any
    of it is done. The average over the whole build, as the run's ETA is (`RunProgress`):
    events vary from a one second still to a ten second plate, and a recent window swings."""
    if fraction <= 0 or elapsed <= 0:
        return None
    return max(0.0, elapsed * (1 - fraction) / fraction)


STRINGOUT_PROBLEMS = ("QC-142", "QC-144")
"""A stringout that was not written, or one with an event that had nothing to show. Red;
an event cut from a stand-in (QC-143) is still green (user, 2026-10-07)."""


def stringout_state(turnover: Turnover, building: float | None = None) -> RowState | None:
    """The stringout line's ball: blue while it builds, red for a problem, green once
    written, and none before it has been built."""
    if building is not None:
        return RowState.RENDERING
    if any(result.rule_id in STRINGOUT_PROBLEMS for result in turnover.qc):
        return RowState.ERROR
    return RowState.DONE if turnover.stringout is not None else None


def _summary(turnover: Turnover, rows: list[ShotRow]) -> str:
    """The counts a collapsed group still has to report (section 2)."""
    errors = sum(1 for row in rows if row.errors()) + sum(
        1 for result in turnover.qc if result.severity == "error"
    )
    warnings = sum(1 for row in rows if row.warnings()) + sum(
        1 for result in turnover.qc if result.severity == "warning"
    )
    parts = [f"{len(rows)} shot{'' if len(rows) == 1 else 's'}"]
    if errors:
        parts.append(f"{errors} error{'' if errors == 1 else 's'}")
    if warnings:
        parts.append(f"{warnings} warning{'' if warnings == 1 else 's'}")
    skipped = sum(1 for row in rows if row.skipped)
    if skipped:
        parts.append(f"{skipped} skipped")
    return ", ".join(parts)


def _version(row: ShotRow) -> str:
    """The version the row's deliverables were planned at. Empty before planning."""
    versions = {item.version for item in row.deliverables}
    return f"v{max(versions):02d}" if versions else ""


def _delivered(item: Deliverable, run: RunProgress | None) -> bool:
    """Whether this one output is written.

    **A live run outranks the recorded status**, because the statuses on the row are not
    written back until the run finishes (`render.apply_results`): during a run the row
    still says `planned` and the only thing that knows better is the run itself.
    """
    if run is not None and run.knows(item.name):
        return run.is_done(item.name)
    return item.status in DELIVERED


def _item_fraction(item: Deliverable, run: RunProgress | None) -> float:
    """How far one output has got. Frames within a job, while the job is running."""
    if run is not None and run.knows(item.name):
        return run.fraction(item.name)
    return 1.0 if item.status in DELIVERED else 0.0


def _progress(row: ShotRow, run: RunProgress | None = None) -> str:
    """Done out of planned, the job count section 7 asks for beside the bar.

    Empty for a row Re-scan put back for the next Run, like one never rendered, so it stops reading as
    finished the moment it is asked for again (user, 2026-09-25).
    """
    if not row.deliverables or row.rerun:
        return ""
    done = sum(1 for item in row.deliverables if _delivered(item, run))
    return f"{done}/{len(row.deliverables)}"


def _progress_fraction(row: ShotRow, run: RunProgress | None = None) -> float:
    """The whole row, 0.0 to 1.0: every deliverable counted equally.

    Equally rather than weighted by frames, because the bar is 90 pixels wide and what
    it is read for is "is this row moving", not how many frames a reference has next to
    a plate.
    """
    if not row.deliverables or row.rerun:
        return 0.0
    return sum(_item_fraction(item, run) for item in row.deliverables) / len(row.deliverables)


def _audio(row: ShotRow) -> str:
    """None, one or many. Section 2 asks for an icon; the tool ships no icon set yet,
    so the count is the honest stand-in and the tooltip carries the path."""
    if not row.audio_path:
        return ""
    return "1" if row.audio_clip_count <= 1 else str(row.audio_clip_count)


class ShotListModel(QAbstractItemModel):
    """A `Batch` as a two level tree. Read only until M5.3.

    The rows of a turnover are cached per turnover id rather than filtered out of the
    batch on every `data` call: a hundred shot batch asks fifteen columns a question per
    visible row, and `Batch.rows_for` is a scan of the whole list each time.
    """

    row_edited = Signal(object)
    """One `ShotRow`, after a commit changed it. What autosave listens to.

    The row rather than the index, because what is saved is the batch and what the
    listener wants to know is which row moved, not where it was on screen.
    """

    def __init__(self, parent: QObject | None = None, clock: Callable[[], float] = time.monotonic) -> None:
        super().__init__(parent)
        self._clock = clock
        self._batch = Batch()
        self._rows: dict[str, list[ShotRow]] = {}
        self._mode = DisplayMode.FRAMES
        self._dots: dict[tuple[RowState, bool], QPixmap] = {}
        self._name_counts: dict[str, int] = {}
        self._run: RunProgress | None = None
        self._locked = False
        self._building: dict[str, float] = {}
        """The fraction of each stringout being built, by turnover id."""
        self._build_started: dict[str, float] = {}
        """When each stringout build began, by turnover id, for its time left (user, 2026-10-07)."""
        self._build_estimate: dict[str, tuple[float, float]] = {}
        """Each build's time left as of its latest event, and when that was, to count down from."""
        # Repaints the time left each second between events, so it counts down.
        self._ticker = QTimer(self)
        self._ticker.setInterval(1000)
        self._ticker.timeout.connect(self._tick_stringouts)

    # --- what it is showing ----------------------------------------------------------

    def set_batch(self, batch: Batch) -> None:
        """Show a different batch. A whole reset, because everything changed."""
        self.beginResetModel()
        self._batch = batch
        self._rows = {t.turnover_id: batch.rows_for(t.turnover_id) for t in batch.turnovers}
        self._name_counts = qc.clip_name_counts(batch)
        self.endResetModel()

    @property
    def batch(self) -> Batch:
        return self._batch

    @property
    def display_mode(self) -> DisplayMode:
        return self._mode

    def set_display_mode(self, mode: DisplayMode) -> None:
        """Change what In and Out show. Only those two columns are repainted."""
        if mode is self._mode:
            return
        self._mode = mode
        for parent_row in range(len(self._batch.turnovers)):
            parent = self.index(parent_row, 0, QModelIndex())
            count = self.rowCount(parent)
            if count:
                self.dataChanged.emit(
                    self.index(0, IN, parent),
                    self.index(count - 1, OUT, parent),
                    [Qt.ItemDataRole.DisplayRole, SECONDARY_ROLE],
                )

    @property
    def locked(self) -> bool:
        return self._locked

    def set_locked(self, locked: bool) -> None:
        """Refuse every edit while a scan or a run is going (D15).

        A trim, a skip or a shot code changed during a run changes what the reports say
        without changing what was rendered (F14), so nothing can be changed until it ends.
        """
        if locked == self._locked:
            return
        self._locked = locked
        self.refresh_rows()

    def set_run(self, progress: RunProgress | None) -> None:
        """Show what a run is doing, or go back to reading the rows' own statuses.

        The window hands the same `RunProgress` it shows in the status bar, so the bar
        in a row and the percentage at the bottom cannot disagree. None ends the run,
        which is what `render.apply_results` having written the statuses back means.
        """
        self._run = progress
        self.refresh_rows()

    def set_stringout_progress(self, turnover: Turnover, fraction: float | None) -> None:
        """How far a turnover's stringout build has got, or None once it has ended."""
        key = turnover.turnover_id
        now = self._clock()
        if fraction is None:
            self._building.pop(key, None)
            self._build_started.pop(key, None)
            self._build_estimate.pop(key, None)
        else:
            self._building[key] = fraction
            started = self._build_started.setdefault(key, now)
            left = stringout_eta(fraction, now - started)
            if left is not None:
                self._build_estimate[key] = (left, now)
        if self._building and not self._ticker.isActive():
            self._ticker.start()
        elif not self._building:
            self._ticker.stop()
        self._repaint_stringout(turnover)

    def stringout_time_left(self, turnover: Turnover) -> float | None:
        """Seconds left on this turnover's stringout build, or None before its first event.

        Estimated at each event and counted down between them: an estimate redone every
        second from the average would rise while a long event encodes, and an editor
        reads a number that goes up as the build stalling.
        """
        estimate = self._build_estimate.get(turnover.turnover_id)
        if estimate is None:
            return None
        left, at = estimate
        return max(0.0, left - (self._clock() - at))

    def _tick_stringouts(self) -> None:
        for turnover in self._batch.turnovers:
            if turnover.turnover_id in self._building:
                self._repaint_stringout(turnover)

    def _repaint_stringout(self, turnover: Turnover) -> None:
        position = self._batch.turnovers.index(turnover) if turnover in self._batch.turnovers else None
        if position is None:
            return
        parent = self.index(position, 0, NO_PARENT)
        last = self.rowCount(parent) - 1
        self.dataChanged.emit(self.index(last, STATUS, parent), self.index(last, NOTES, parent))

    def refresh_rows(self) -> None:
        """Repaint every row in place: the status dot, the tints, and every cell but Notes.

        A repaint rather than a reset, because a reset loses the selection, the scroll
        position and which turnovers are collapsed, and what changes under a run or a
        pre-flight is what a cell says rather than which rows there are.

        Called on a timer while a run is going rather than per progress message. A
        hundred shot run emits a message per frame per worker, and Qt would coalesce
        none of it: five repaints a second is a bar an editor reads as live and a UI
        thread that still has time to do something else.
        """
        for parent_row in range(len(self._batch.turnovers)):
            parent = self.index(parent_row, 0, NO_PARENT)
            count = self.rowCount(parent)
            if count:
                self.dataChanged.emit(
                    self.index(0, STATUS, parent),
                    self.index(count - 1, PROGRESS, parent),
                    [
                        Qt.ItemDataRole.DisplayRole,
                        Qt.ItemDataRole.DecorationRole,
                        Qt.ItemDataRole.BackgroundRole,
                        PROGRESS_ROLE,
                    ],
                )

    def row_at(self, index: ModelIndex) -> ShotRow | None:
        """The `ShotRow` an index points at, or None for a turnover header or stringout line."""
        if not index.isValid() or index.internalId() == 0:
            return None
        turnover = self._batch.turnovers[int(index.internalId()) - 1]
        rows = self._rows[turnover.turnover_id]
        return rows[index.row()] if index.row() < len(rows) else None

    def index_for_row(self, row: ShotRow) -> QModelIndex:
        """Where a `ShotRow` sits, for anything holding a row and wanting the cell.

        Identity rather than equality, because two rows of a turnover can be equal in
        every field that is set before a scan finishes and only one of them is the one
        the Issues dock was talking about.
        """
        for position, turnover in enumerate(self._batch.turnovers):
            rows = self._rows[turnover.turnover_id]
            for offset, candidate in enumerate(rows):
                if candidate is row:
                    return self.index(offset, 0, self.index(position, 0, NO_PARENT))
        return QModelIndex()

    def stringout_at(self, index: ModelIndex) -> Turnover | None:
        """The turnover whose stringout line an index is on, or None."""
        if not index.isValid() or index.internalId() == 0:
            return None
        turnover = self._batch.turnovers[int(index.internalId()) - 1]
        return turnover if index.row() == len(self._rows[turnover.turnover_id]) else None

    def turnover_at(self, index: ModelIndex) -> Turnover | None:
        """The turnover an index is under, header or row alike."""
        if not index.isValid():
            return None
        position = index.row() if index.internalId() == 0 else int(index.internalId()) - 1
        return self._batch.turnovers[position] if position < len(self._batch.turnovers) else None

    # --- the tree ---------------------------------------------------------------------

    def index(self, row: int, column: int, parent: ModelIndex = NO_PARENT) -> QModelIndex:
        """Internal id 0 is a turnover; anything else is its position plus one.

        Plus one because 0 is what an index with no id carries, and a child of the first
        turnover has to be distinguishable from a turnover.
        """
        if not self.hasIndex(row, column, parent):
            return QModelIndex()
        if not parent.isValid():
            return self.createIndex(row, column, 0)
        return self.createIndex(row, column, parent.row() + 1)

    def parent(self, index: ModelIndex = NO_PARENT) -> QModelIndex:  # type: ignore[override]
        if not index.isValid() or index.internalId() == 0:
            return QModelIndex()
        return self.createIndex(int(index.internalId()) - 1, 0, 0)

    def rowCount(self, parent: ModelIndex = NO_PARENT) -> int:
        if not parent.isValid():
            return len(self._batch.turnovers)
        if parent.internalId() != 0:
            return 0
        turnover = self._batch.turnovers[parent.row()]
        return len(self._rows[turnover.turnover_id]) + 1  # its stringout line last

    def columnCount(self, parent: ModelIndex = NO_PARENT) -> int:
        return len(COLUMNS)

    def headerData(
        self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole
    ) -> Any:
        if orientation is Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return COLUMNS[section].title
        if (
            orientation is Qt.Orientation.Horizontal
            and role == Qt.ItemDataRole.TextAlignmentRole
            and section in (IN, OUT, DURATION, MAX_AVAIL)
        ):
            # Over the numbers they head, which are right aligned so their digits line up.
            return int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        return None

    # --- what a cell says --------------------------------------------------------------

    def data(self, index: ModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if not index.isValid():
            return None
        row = self.row_at(index)
        if row is not None:
            return self._row_data(row, index, role)
        turnover = self.stringout_at(index)
        if turnover is not None:
            return self._stringout_data(turnover, index.column(), role)
        return self._header_data(index, role)

    def _stringout_data(self, turnover: Turnover, column: int, role: int) -> Any:
        """The stringout line: its name, its ball and what the ball means, and its bar."""
        building = self._building.get(turnover.turnover_id)
        state = stringout_state(turnover, building)
        if role == Qt.ItemDataRole.DisplayRole:
            if column == SHOT:
                return STRINGOUT_LABEL
            if column == SOURCE:
                return turnover.stringout.name if turnover.stringout is not None else ""
            if column == VERSION and turnover.stringout is not None:
                return f"v{turnover.stringout.version:02d}"
            if column == PROGRESS:
                if building is not None:
                    return f"{int(building * 100)}%"
                return "done" if state is RowState.DONE else ""
            if column == NOTES and building is not None:
                left = self.stringout_time_left(turnover)
                return ESTIMATING if left is None else f"About {format_eta(left)} left"
            return ""
        if role == PROGRESS_ROLE and column == PROGRESS:
            return building if building is not None else (1.0 if state is RowState.DONE else 0.0)
        if role == Qt.ItemDataRole.DecorationRole and column == STATUS and state is not None:
            return self._dot(state)
        if role == Qt.ItemDataRole.ToolTipRole and column == STATUS:
            said = [r for r in turnover.qc if r.rule_id in stringout.STRINGOUT_RULES]
            if said:
                return "\n".join(f"{r.rule_id} {r.message}" for r in said)
            return "Built, every event from its delivery" if state is RowState.DONE else "Not built yet"
        return None

    def _header_data(self, index: ModelIndex, role: int) -> Any:
        """A turnover group header. The view spans column 0 across the whole width."""
        turnover = self.turnover_at(index)
        if turnover is None:
            return None
        rows = self._rows[turnover.turnover_id]
        state = turnover_state(turnover, rows)
        if role == Qt.ItemDataRole.DisplayRole and index.column() == 0:
            return f"{turnover.folder.name}  -  {_summary(turnover, rows)}"
        if role == Qt.ItemDataRole.ToolTipRole:
            return "\n".join(f"{r.rule_id} {r.message}" for r in turnover.qc) or str(turnover.folder)
        if role == Qt.ItemDataRole.BackgroundRole:
            return QBrush(TINTS[state]) if state in TINTS else None
        return None

    def state_for(self, row: ShotRow) -> RowState:
        """Section 3's state for one row, which is `row_state` plus whatever a run knows.

        `row_state` reads the deliverables' statuses, and those are only written back
        when the run finishes, so **rendering is a state only a live run can report**.
        Skipped still wins: it is the one state the editor chose rather than the tool.
        """
        state = row_state(row)
        if state is RowState.SKIPPED or self._run is None:
            return state
        if any(self._run.is_running(item.name) for item in row.deliverables):
            return RowState.RENDERING
        return state

    def _row_data(self, row: ShotRow, index: ModelIndex, role: int) -> Any:
        column = index.column()
        state = self.state_for(row)
        if role == Qt.ItemDataRole.DisplayRole:
            return self._text(row, column)
        if role == Qt.ItemDataRole.EditRole:
            return self._edit_text(row, column)
        if role == SECONDARY_ROLE and column in (IN, OUT):
            return self._secondary(row, column)
        if role == PROGRESS_ROLE and column == PROGRESS:
            return _progress_fraction(row, self._run)
        if role == ROW_ROLE:
            return row
        if role == Qt.ItemDataRole.DecorationRole and column == STATUS:
            return self._dot(state)
        if role == Qt.ItemDataRole.ToolTipRole:
            return self._tooltip(row, column)
        if role == Qt.ItemDataRole.BackgroundRole:
            return QBrush(TINTS[state]) if state in TINTS else None
        if role == Qt.ItemDataRole.ForegroundRole and state is RowState.SKIPPED:
            return QBrush(DIMMED_TEXT)
        if role == Qt.ItemDataRole.TextAlignmentRole and column in (IN, OUT, DURATION, MAX_AVAIL):
            return int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        return None

    def _text(self, row: ShotRow, column: int) -> str:
        """One cell, as text. A field the row does not have reads empty rather than a dash.

        An empty cell is how the list says "nothing here"; the status dot and the Issues
        dock are how it says why, and repeating the reason in every column of a row with
        no media would drown the columns that do have something to say.
        """
        media = row.media
        current = row.current
        texts: dict[int, Callable[[], str]] = {
            STATUS: lambda: "",
            SHOT: lambda: row.shot_code or row.clip_name,
            ELEM: lambda: row.identity.elem if row.identity else "",
            SOURCE: lambda: media.path.name if media else "",
            RES: lambda: f"{media.width}x{media.height}" if media else "",
            FPS: lambda: str(media.rate) if media else "",
            IN: lambda: self._frame_text(row, current.in_frame) if current else "",
            OUT: lambda: self._frame_text(row, current.out_frame) if current else "",
            DURATION: lambda: str(row.duration) if row.duration is not None else "",
            MAX_AVAIL: lambda: str(row.max_available_out) if row.max_available_out is not None else "",
            AUDIO: lambda: _audio(row),
            VERSION: lambda: _version(row),
            PROGRESS: lambda: _progress(row, self._run),
            NOTES: lambda: row.notes,
        }
        return texts[column]()

    def _edit_text(self, row: ShotRow, column: int) -> str | None:
        """What an editor opens on, which is the displayed value with one exception.

        Shot opens on the shot code alone, never on the clip name the cell falls back to
        when there is no identity: an editor prefilled with the clip name commits the
        clip name as an override the moment somebody presses Enter on it.
        """
        if column == SHOT:
            return row.shot_code or ""
        if column in (IN, OUT, NOTES):
            return self._text(row, column)
        return None

    def _frame_text(self, row: ShotRow, frame: int) -> str:
        """The primary representation of one frame, per the display mode."""
        if self._mode is DisplayMode.FRAMES:
            return str(frame)
        return frames.source_frame_to_timecode(frame, self._context(row))

    def _secondary(self, row: ShotRow, column: int) -> str:
        """The demoted representation: source TC under frames, the frame under either TC."""
        current = row.current
        if current is None:
            return ""
        frame = current.in_frame if column == IN else current.out_frame
        if self._mode is DisplayMode.FRAMES:
            return frames.source_frame_to_timecode(frame, self._context(row, DisplayMode.SOURCE_TC))
        return str(frame)

    def _context(self, row: ShotRow, mode: DisplayMode | None = None) -> frames.EditContext:
        return row.edit_context(self._batch.project_rate, (mode or self._mode).timecode_mode)

    def _tooltip(self, row: ShotRow, column: int) -> str | None:
        """Only where the cell cannot hold the whole answer. Section 3 for the dot."""
        if column == STATUS:
            return "\n".join(f"{r.rule_id} {r.message}" for r in row.qc) or None
        if column == SHOT:
            return row.clip_name
        if column == SOURCE:
            return str(row.media.path) if row.media else None
        if column == AUDIO:
            return str(row.audio_path) if row.audio_path else None
        if column == NOTES:
            return row.notes or None
        return None

    def _dot(self, state: RowState) -> QPixmap:
        """Section 3's status dot, drawn once per state and kept.

        Filled for everything the tool decided, hollow for what the editor did: a
        skipped row is not a state the run produced, it is one somebody chose.
        """
        hollow = state in HOLLOW_STATES
        key = (state, hollow)
        if key not in self._dots:
            pixmap = QPixmap(DOT_SIZE + 2, DOT_SIZE + 2)
            pixmap.fill(Qt.GlobalColor.transparent)
            painter = QPainter(pixmap)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            color = DOT_COLORS[state]
            painter.setPen(color)
            painter.setBrush(Qt.BrushStyle.NoBrush if hollow else QBrush(color))
            painter.drawEllipse(1, 1, DOT_SIZE - 1, DOT_SIZE - 1)
            painter.end()
            self._dots[key] = pixmap
        return self._dots[key]

    # --- what a cell can be changed to ------------------------------------------------

    def flags(self, index: ModelIndex) -> Qt.ItemFlag:
        """Section 2's four editable columns, on shot rows that have something to edit.

        In and Out are not editable on a row with no range at all: a row whose media was
        never found has nothing for a typed offset to be relative to, and QC-020 is
        already saying so.
        """
        base = super().flags(index)
        row = self.row_at(index)
        if row is None or self._locked or index.column() not in EDITABLE_COLUMNS:
            return base
        if index.column() in (IN, OUT) and row.current is None:
            return base
        return base | Qt.ItemFlag.ItemIsEditable

    def parse_frame(self, index: ModelIndex, text: str) -> frames.ParsedInput:
        """Read a typed In or Out against this row, by UI_SPEC section 5's grammar.

        Public because the cell shows its error inline while the editor is still open
        (section 5) and the commit has to reach the same answer: a second parser is how
        a cell comes to reject what it has just shown as valid.
        """
        row = self.row_at(index)
        current = row.current if row else None
        if row is None or current is None:
            return frames.ParsedInput(None, "no range to edit")
        held = current.in_frame if index.column() == IN else current.out_frame
        return frames.parse_in_out(text, held, self._context(row))

    def setData(self, index: ModelIndex, value: Any, role: int = Qt.ItemDataRole.EditRole) -> bool:
        """Commit one cell. False means nothing was written and the cell keeps what it had.

        An unparseable In or Out is the ordinary case of False here, and it is not an
        error the model reports anywhere: the editor has already shown it inline, and a
        QC result for a value that was never stored would outlive the typing that caused it.
        """
        if role != Qt.ItemDataRole.EditRole or self._locked:
            return False
        row = self.row_at(index)
        if row is None or index.column() not in EDITABLE_COLUMNS:
            return False
        text = str(value)
        if index.column() == SHOT:
            changed = self._set_shot_code(row, text)
        elif index.column() == NOTES:
            changed = self._set_notes(row, text)
        else:
            changed = self._set_frame(row, index, text)
        if changed:
            self._committed(row, index)
        return changed

    def mark_for_rerun(self, rows: list[ShotRow]) -> None:
        """Re-scan's other half: the next Run renders these rows again (user, 2026-09-25).

        Only a row something was planned for is marked; one never run is rendered by the
        next Run anyway, at v01. The planner consumes the mark and picks the version from
        the delivery folder, so a shot delivered before comes out at the next one.
        """
        if self._locked:
            return
        for row in rows:
            if row.deliverables and not row.rerun:
                row.rerun = True
                self._committed(row, self.index_for_row(row))

    def withdraw_rerun(self, rows: list[ShotRow]) -> None:
        """Cancel Re-run: these rows go back to what the last run left them as.

        The caller has asked `qc.cancel_rerun_refusal` first; this only drops the mark.
        """
        if self._locked:
            return
        for row in rows:
            if row.rerun:
                row.rerun = False
                self._committed(row, self.index_for_row(row))

    def set_skipped(self, index: ModelIndex, skipped: bool, reason: str | None = None) -> bool:
        """Ctrl+K (section 4). The reason is asked for by the view, which owns the prompt.

        Un-skipping keeps the reason rather than clearing it, so a row toggled off and on
        again is not a second interrogation about a decision already explained.
        """
        row = self.row_at(index)
        if row is None or self._locked or row.skipped == skipped:
            return False
        row.skipped = skipped
        if skipped:
            row.skip_reason = reason or row.skip_reason
        self._committed(row, index)
        return True

    def _set_shot_code(self, row: ShotRow, text: str) -> bool:
        """An override, or none at all when the cell is emptied.

        Emptying it puts the parsed code back rather than leaving the row nameless: the
        override is a correction of what the CSV's `Shot` gave, and withdrawing a
        correction means the original stands.

        A shot already delivered goes back for the next Run, as Re-scan puts it (user,
        2026-09-25): the files on disk carry the old code, so the next Run writes the
        shot under the new one, at whatever version that shot's folder allows.

        Typing the parsed code is no correction at all, so it stores no override: the
        editor opens on that code, and committing it unchanged (a Tab through the cell)
        used to pin it as an override and send a delivered shot back for the next Run.
        Only a change to the code the files are named for puts the shot back.
        """
        parsed = row.identity.shot_code if row.identity else None
        override = text.strip() or None
        if override == parsed:
            override = None
        if override == row.shot_code_override:
            return False
        was = row.shot_code
        row.shot_code_override = override
        if row.deliverables and row.shot_code != was:
            row.rerun = True
        return True

    def _set_notes(self, row: ShotRow, text: str) -> bool:
        if text == row.notes:
            return False
        row.notes = text
        return True

    def _set_frame(self, row: ShotRow, index: ModelIndex, text: str) -> bool:
        """In or Out, through section 5's grammar.

        A range the media cannot satisfy is stored and then reported, not refused:
        QC-031 and QC-032 are what say so, they say it about the row rather than about
        the keystroke, and an editor who types Out before In on the way to a valid range
        should not be stopped halfway.
        """
        parsed = self.parse_frame(index, text)
        current = row.current
        if parsed.frame is None or current is None:
            return False
        moved = (
            InOut(parsed.frame, current.out_frame)
            if index.column() == IN
            else InOut(current.in_frame, parsed.frame)
        )
        if moved == current:
            return False
        row.current = moved
        # A trim on a delivered shot re-renders it, as a new shot code does (user, 2026-09-25).
        if row.deliverables:
            row.rerun = True
        return True

    def _committed(self, row: ShotRow, index: ModelIndex) -> None:
        """Re-run the row's rules, repaint what could have changed, and say so.

        The whole row repaints rather than the one cell, because an In moves Duration,
        Max Avail, the dot and the tint; and the turnover header with it, since its
        summary counts the errors and warnings that just changed.
        """
        # Read from the batch each time rather than cached: Settings Apply writes new
        # thresholds onto the batch, and the next edit must be judged by those.
        before = self._name_counts
        self._name_counts = qc.clip_name_counts(self._batch)
        qc.apply_row_rules(row, self._batch.project_rate, qc.settings_for(self._batch), self._name_counts)
        if self._name_counts != before:
            # A shot code or a skip changed who collides with whom (QC-011, D6), and the
            # row it collided with is somewhere else in the list.
            qc.apply_duplicate_rule(self._batch, self._name_counts)
            self.refresh_rows()
        parent = index.parent()
        self.dataChanged.emit(
            self.index(index.row(), 0, parent), self.index(index.row(), len(COLUMNS) - 1, parent)
        )
        if parent.isValid():
            self.dataChanged.emit(parent, parent)
        self.row_edited.emit(row)
