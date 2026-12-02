"""The shot list itself: the view, its two line cells, and the search filter.

UI_SPEC section 2. The view is thin on purpose - what a cell says and what color it is
are the model's answers (`ui/shot_model.py`), and what is left here is how a row is
drawn, which rows are shown, and what typing into one does.

Editing (M5.3) is the model's too: what arrives here is the editor widget, the inline
error section 5 asks for while it is open, Tab across the four editable columns, and
the prompt Ctrl+K puts in front of somebody skipping a row. A dialog is the one part of
an edit that cannot live in a model.

The frozen left columns (M5.9) are `FrozenColumns` below: section 2 wants Status, Shot
and Elem to stay put while the rest scrolls, QTreeView has no such thing, and what it
takes is a second view overlaid on the first. It is built last because it has to keep
working through editing, filtering and selection rather than be built twice.
"""

from __future__ import annotations

from typing import cast

from PySide6.QtCore import (
    QEvent,
    QModelIndex,
    QPersistentModelIndex,
    QPoint,
    QRect,
    QSize,
    QSortFilterProxyModel,
    Qt,
    Signal,
)
from PySide6.QtGui import QColor, QPainter, QResizeEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QAbstractScrollArea,
    QApplication,
    QFrame,
    QInputDialog,
    QLineEdit,
    QMenu,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTreeView,
    QWidget,
)

from proingest.core.frames import ParsedInput
from proingest.core.models import ShotRow, Turnover
from proingest.ui.issues import ASK_ABOUT_THIS
from proingest.ui.shot_model import (
    COLUMNS,
    DOT_COLORS,
    EDITABLE_COLUMNS,
    FROZEN_COLUMNS,
    IN,
    INDENT,
    OUT,
    PROGRESS,
    PROGRESS_ROLE,
    SECONDARY_ROLE,
    SHOT,
    STATUS,
    RowState,
    ShotListModel,
)

SECONDARY_COLOR = QColor("#868d9a")
SECONDARY_SCALE = 0.85
"""The demoted line is smaller and dimmer, never hidden (section 2)."""

ERROR_COLOR = QColor("#cf5a52")
"""What an unrecognized In or Out turns while the editor is still open (section 5).
The same red as the error dot, because it is the same thing being said."""

BAR_HEIGHT = 4
BAR_TRACK = QColor("#2b2f36")
"""The slim bar in the Progress column (section 7). Four pixels: it sits where the
demoted second line sits in every other column, and it is a glance, not a readout."""

SKIP_PROMPT_TITLE = "Skip shot"
SKIP_PROMPT_LABEL = "Reason for skipping this shot:"
SKIP_TURNOVER_PROMPT_TITLE = "Skip turnover"
SKIP_TURNOVER_PROMPT_LABEL = "Reason for skipping every shot in this turnover:"

ModelIndex = QModelIndex | QPersistentModelIndex


def source_of(index: ModelIndex) -> tuple[ShotListModel, ModelIndex]:
    """The `ShotListModel` behind a view index, and the index into it.

    Everything the view holds is a proxy index, because the search box filters through
    one. Only the model can parse an In or Out, so anything that needs an answer rather
    than a cell has to come back through here first.
    """
    model = index.model()
    if isinstance(model, QSortFilterProxyModel):
        return cast(ShotListModel, model.sourceModel()), model.mapToSource(index)
    return cast(ShotListModel, model), index


def _reading_order(index: ModelIndex) -> tuple[int, int, int]:
    """(turnover, shot, column) for a proxy index; a heading reads before its shots."""
    parent = index.parent()
    if not parent.isValid():
        return (index.row(), -1, index.column())
    return (parent.row(), index.row(), index.column())


def scrolled_by(widget: QWidget | None) -> int:
    """How far right the view holding a cell has scrolled, or zero if it cannot.

    Only the group header line needs this, and only because the frozen overlay draws a
    second copy of it that does not scroll (M5.9).
    """
    return widget.horizontalScrollBar().value() if isinstance(widget, QAbstractScrollArea) else 0


def show_parse(editor: QLineEdit, parsed: ParsedInput) -> None:
    """Section 5's inline red text, while the editor is still open.

    It colors what was typed rather than replacing it: the editor has to be able to see
    the mistake to fix it, and Escape is what reverts. No result is recorded anywhere,
    because a value that was never committed is not a fact about the row.
    """
    editor.setStyleSheet("" if parsed.ok else f"color: {ERROR_COLOR.name()}")
    editor.setToolTip("" if parsed.ok else parsed.error or "")


STRINGOUT_TEXT = "Build Stringout"
"""A turnover heading's entry: its stringout, now, at the next version (OQ-38, 2026-09-25).
A Run builds one on its own for every turnover it delivered to."""

CANCEL_RERUN_TEXT = "Cancel Re-run"
"""Shown on a shot, or a heading, that Re-scan or a new shot code put back for the next Run:
the mark is withdrawn and the shot reads as the last run left it (user, 2026-09-25)."""

RESCAN_TEXT = "Re-scan"
"""The one right-click entry on a shot and on a turnover heading (user, 2026-09-25).

It reads the files again, so a replaced clip, EDL or CSV is what every rule now checks,
and puts the shot, or every shot in the turnover, back for the next Run: a new warning
or must-fix shows on the row, and otherwise the Run renders it again, at the next
version if it was delivered before. It replaced Reset and Re-run."""

SKIP_TEXT = "Skip Shot"
"""A shot's right-click entry, the same as Ctrl+K: it leaves the shot out of the Run, asking
for a reason the first time (user, 2026-10-12)."""

UNSKIP_TEXT = "Unskip Shot"
"""What Skip Shot reads as on a shot already skipped: it puts the shot back in the Run."""

SKIP_TURNOVER_TEXT = "Skip Turnover"
"""A turnover heading's entry: every shot in it is skipped, with one reason asked once (user,
2026-10-12). A shot skipped before keeps the reason it was given."""

UNSKIP_TURNOVER_TEXT = "Unskip Turnover"
"""What Skip Turnover reads as once every shot in the turnover is skipped: all go back in the Run."""

RELOCATE_TEXT = "New Folder Location..."
"""A turnover heading's right-click entry: reload it from where it moved to (D16)."""


class TwoLineDelegate(QStyledItemDelegate):
    """Draws the primary value and, under it, whichever representation is not primary.

    Applied to every column rather than only In and Out, because the row height has to
    fit two lines whatever the cell holds, and a delegate that only some columns use
    would leave the rest vertically centred against a different height.
    """

    def createEditor(self, parent: QWidget, option: QStyleOptionViewItem, index: ModelIndex) -> QWidget:
        """A line edit, and for In and Out one that says while typing whether it parses.

        Qt's own `setEditorData` and `setModelData` do the rest: they read the edit role
        and write it back through `setData`, which is where the commit lives. Nothing
        here decides what a cell may hold.
        """
        editor = QLineEdit(parent)
        if index.column() in (IN, OUT):
            model, source_index = source_of(index)
            editor.textChanged.connect(lambda text: show_parse(editor, model.parse_frame(source_index, text)))
        return editor

    def sizeHint(self, option: QStyleOptionViewItem, index: ModelIndex) -> QSize:
        size = super().sizeHint(option, index)
        line = option.fontMetrics.height()
        size.setHeight(max(size.height(), int(line * (1 + SECONDARY_SCALE)) + 6))
        return size

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index: ModelIndex) -> None:
        if index.column() == PROGRESS and index.data(PROGRESS_ROLE) is not None:
            self._paint_progress(painter, option, index)
            return
        if index.column() == 0 and not index.parent().isValid():
            self._paint_group_header(painter, option, index)
            return
        secondary = index.data(SECONDARY_ROLE)
        if not secondary:
            super().paint(painter, option, index)
            return

        styled = QStyleOptionViewItem(option)
        self.initStyleOption(styled, index)
        primary = styled.text
        styled.text = ""
        widget = styled.widget
        style = widget.style() if widget else QApplication.style()
        style.drawControl(QStyle.ControlElement.CE_ItemViewItem, styled, painter, widget)

        rect = styled.rect.adjusted(3, 2, -3, -2)
        align = Qt.AlignmentFlag(styled.displayAlignment) & Qt.AlignmentFlag.AlignHorizontal_Mask
        line = option.fontMetrics.height()

        painter.save()
        painter.setPen(styled.palette.text().color())
        painter.drawText(rect.adjusted(0, 0, 0, -line), int(align | Qt.AlignmentFlag.AlignTop), primary)
        small = painter.font()
        small.setPointSizeF(max(small.pointSizeF() * SECONDARY_SCALE, 7.0))
        painter.setFont(small)
        painter.setPen(SECONDARY_COLOR)
        painter.drawText(rect, int(align | Qt.AlignmentFlag.AlignBottom), str(secondary))
        painter.restore()

    def _paint_group_header(self, painter: QPainter, option: QStyleOptionViewItem, index: ModelIndex) -> None:
        """A turnover's sentence, held at the left edge while its row scrolls (M5.9).

        The row is spanned, so Qt hands it a rectangle that starts wherever the first
        column has scrolled to. The frozen overlay draws the same sentence and never
        scrolls, so left alone the two copies slide apart and the line reads as garbage
        from the seam rightwards. Putting the rectangle back where an unscrolled view
        would have it lands them on each other exactly, and the sentence reads once and
        whole at any scroll position. What is left of the band to the left of it is
        under the overlay, which is why only the rectangle moves and not the text
        inside it. Nor is it elided: the overlay is only as wide as its three columns, and
        an ellipsis at that edge would land in the middle of a sentence the list is still
        drawing the rest of. Clipped there instead, the two copies read as one line.
        """
        pinned = QStyleOptionViewItem(option)
        pinned.rect.setLeft(pinned.rect.left() + scrolled_by(option.widget))
        pinned.textElideMode = Qt.TextElideMode.ElideNone
        super().paint(painter, pinned, index)

    def _paint_progress(self, painter: QPainter, option: QStyleOptionViewItem, index: ModelIndex) -> None:
        """The job count, and under it the slim bar (UI_SPEC section 7).

        Under rather than beside: the row is already two lines high for the In and Out
        cells, and the bar in the demoted line means the count stays where every other
        column's value is. A row with nothing planned has no bar at all rather than an
        empty track, because an empty track reads as a job that has not started.
        """
        styled = QStyleOptionViewItem(option)
        self.initStyleOption(styled, index)
        count = styled.text
        styled.text = ""
        widget = styled.widget
        style = widget.style() if widget else QApplication.style()
        style.drawControl(QStyle.ControlElement.CE_ItemViewItem, styled, painter, widget)

        rect = styled.rect.adjusted(3, 2, -3, -2)
        line = option.fontMetrics.height()
        painter.save()
        painter.setPen(styled.palette.text().color())
        painter.drawText(
            rect.adjusted(0, 0, 0, -line), int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop), count
        )
        if count:
            fraction = float(index.data(PROGRESS_ROLE))
            track = rect.adjusted(0, rect.height() - BAR_HEIGHT, 0, 0)
            painter.fillRect(track, BAR_TRACK)
            filled = QRect(track)
            filled.setWidth(int(track.width() * max(0.0, min(1.0, fraction))))
            done = fraction >= 1.0
            painter.fillRect(filled, DOT_COLORS[RowState.DONE if done else RowState.RENDERING])
        painter.restore()


class ShotFilterProxy(QSortFilterProxyModel):
    """The search box: shot code substring, and never an empty turnover.

    A turnover is kept when anything under it matches, so filtering narrows the list
    without losing which turnover a shot came from. Nothing here sorts: section 2 fixes
    the order to the timeline's, and a sortable list is one an editor can put into an
    order the delivery does not use.

    The text is kept as typed rather than handed to `setFilterFixedString`, which
    stores it regex-escaped: compared as plain text, "A001.C" became "A001\\.C" and
    matched nothing (review, 2026-11-08).
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._text = ""

    def set_text(self, text: str) -> None:
        """Filter by this substring, as typed."""
        # `beginFilterChange` is Qt 6.10's replacement for `invalidateFilter`, which it
        # deprecates; pyproject still admits PySide6 6.7, which has only the old one.
        if hasattr(self, "beginFilterChange"):
            self.beginFilterChange()
            self._text = text
            self.endFilterChange(QSortFilterProxyModel.Direction.Rows)
        else:
            self._text = text
            self.invalidateFilter()

    def filterAcceptsRow(self, source_row: int, source_parent: ModelIndex) -> bool:
        text = self._text
        if not text:
            return True
        model = self.sourceModel()
        index = model.index(source_row, SHOT, source_parent)
        if not source_parent.isValid():
            return any(self.filterAcceptsRow(child, index) for child in range(model.rowCount(index)))
        return text.lower() in str(index.data(Qt.ItemDataRole.DisplayRole) or "").lower()


class FrozenColumns(QTreeView):
    """Status, Shot and Elem, pinned over the left of the list that owns it (M5.9).

    Section 2 wants three columns that stay while the other twelve scroll, and
    `QTreeView` has no such feature. What it takes is this: a second view sitting over
    the first, showing the same rows through the same proxy, sharing the owner's
    selection model outright, and hiding every column past `FROZEN_COLUMNS`. The owner
    keeps all fifteen and lets its first three scroll away underneath, where nobody can
    see them. One model and one selection between the two views is what stops them
    disagreeing about a row; everything Qt keeps per view - scroll, expansion, spans,
    column widths - is wired together in `ShotListView._wire_frozen`.

    It has no behaviour of its own. Cursor moves and edits that belong to the other side
    of the seam are handed back to the owner, so Tab still steps by the one rule in
    `ShotListView.moveCursor` rather than by two rules that could drift apart.
    """

    def __init__(self, owner: ShotListView) -> None:
        super().__init__(owner)
        self.owner = owner
        self.setModel(owner.proxy)
        self.setSelectionModel(owner.selectionModel())
        # Its own delegate rather than the owner's: the two are identical and stateless,
        # and a delegate set on two views reports every commit to both, one of which
        # does not own the editor and says so on the console.
        self.setItemDelegate(TwoLineDelegate(self))
        for column in range(FROZEN_COLUMNS, len(COLUMNS)):
            self.setColumnHidden(column, True)
        for column in range(FROZEN_COLUMNS):
            self.setColumnWidth(column, owner.columnWidth(column))

        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setEditTriggers(owner.editTriggers())
        self.setUniformRowHeights(True)
        self.setIndentation(INDENT)
        self.setTabKeyNavigation(True)
        self.setAllColumnsShowFocus(True)
        self.setExpandsOnDoubleClick(False)
        self.setAlternatingRowColors(False)
        self.setSortingEnabled(False)
        # No frame and no scrollbars: it is a patch of the list, not a panel beside it.
        # Its vertical position comes from the owner's scrollbar through `_wire_frozen`.
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.header().setStretchLastSection(False)
        self.header().setSectionsMovable(False)

    def moveCursor(
        self, action: QAbstractItemView.CursorAction, modifiers: Qt.KeyboardModifier
    ) -> QModelIndex:
        """Whatever the owner says, including for the columns this view cannot show.

        The cursor is shared, so a move made here has to be the move the owner would
        have made: Tab out of Shot lands on In, which is a column this view hides, and
        the owner's `moveCursor` is the only thing that knows that.
        """
        return self.owner.moveCursor(action, modifiers)

    def edit(  # type: ignore[override]  # Qt calls the three argument virtual, not the slot
        self, index: ModelIndex, trigger: QAbstractItemView.EditTrigger, event: QEvent
    ) -> bool:
        """A cell past the seam is the owner's to open an editor for.

        Tabbing out of a Shot editor asks this view to edit In, which it hides, and a
        hidden column has no rectangle to put a line edit in: the edit would be
        silently declined and the editor would never appear.
        """
        if index.column() >= FROZEN_COLUMNS:
            return self.owner.edit(index, trigger, event)
        return super().edit(index, trigger, event)


class ShotListView(QTreeView):
    filter_cleared = Signal()

    rescan_requested = Signal(object)
    """A `Turnover` whose heading was right-clicked for Re-scan (D8)."""

    row_rescan_requested = Signal(object)
    """A `ShotRow` right-clicked for Re-scan."""

    stringout_requested = Signal(object)
    """A `Turnover` whose heading was right-clicked for Build Stringout."""

    cancel_rerun_requested = Signal(object)
    """The `ShotRow`s, one shot or a heading's, whose Re-run is to be cancelled."""

    relocate_requested = Signal(object)
    """A `Turnover` whose heading was right-clicked for New Folder Location (D16)."""

    status_clicked = Signal(object)
    """A `ShotRow` whose status dot was clicked: section 3 focuses the Issues dock on it."""

    ask_requested = Signal(object)
    """A `ShotRow` right-clicked for Ask about this, offered only with Ask's tab."""

    ask_enabled = False

    """`select_row` emptied the filter to reach a hidden row; the search box should follow."""

    """The list. Two levels, always expanded, fixed order, one row per shot."""

    def __init__(self, model: ShotListModel, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.shot_model = model
        self.proxy = ShotFilterProxy(self)
        self.proxy.setSourceModel(model)
        self.setModel(self.proxy)

        self.setItemDelegate(TwoLineDelegate(self))
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setUniformRowHeights(True)
        # Explicit rather than Qt's default, because `STATUS_WIDTH` is derived from it
        # and the default is the style's to choose: a wider one on some platform would
        # take the status cell's width away again and the dot would stop being drawn.
        self.setIndentation(INDENT)
        self.setEditTriggers(
            QAbstractItemView.EditTrigger.DoubleClicked
            | QAbstractItemView.EditTrigger.EditKeyPressed
            | QAbstractItemView.EditTrigger.AnyKeyPressed
        )
        # QTreeView ships with this off, where QTableView ships with it on, so Tab moved
        # focus out of the list entirely unless a cell editor happened to be open. Section
        # 4 gives Tab to the cells, and `moveCursor` below is only reached when it is on.
        self.setTabKeyNavigation(True)
        self.setAllColumnsShowFocus(True)
        self.setSortingEnabled(False)
        self.setExpandsOnDoubleClick(False)
        self.setAlternatingRowColors(False)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        header = self.header()
        header.setStretchLastSection(True)
        # The frozen overlay draws the first columns where they are; a dragged one would
        # slide under it (review, 2026-11-11).
        header.setSectionsMovable(False)
        for column, spec in enumerate(COLUMNS):
            self.setColumnWidth(column, spec.width)

        self.frozen = FrozenColumns(self)
        self._wire_frozen()

        # Both views, because the frozen one covers the start of every heading.
        for view in (self, self.frozen):
            view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            view.customContextMenuRequested.connect(lambda pos, view=view: self._show_menu(view, pos))

        # The Status column is always under the overlay, so its clicks reach the frozen
        # view only. A click still selects the row as any click does; this adds to that.
        self.frozen.clicked.connect(self._clicked_status)

        for signal in (model.modelReset, model.layoutChanged):
            signal.connect(self._fit_group_headers)
        self._fit_group_headers()

    def _wire_frozen(self) -> None:
        """The state Qt keeps per view, kept the same in both (M5.9).

        The model and the selection are shared outright and need nothing here. What is
        left is scroll position, which turnovers are open, and how wide the three
        columns are. Each pair is connected both ways, because either view can be the
        one the mouse is over, and neither loop runs away: Qt emits none of these
        signals when the value it is being set to is the one it already has.
        """
        self.viewport().stackUnder(self.frozen)
        self.verticalScrollBar().valueChanged.connect(self.frozen.verticalScrollBar().setValue)
        self.frozen.verticalScrollBar().valueChanged.connect(self.verticalScrollBar().setValue)
        self.expanded.connect(lambda index: self.frozen.setExpanded(index, True))
        self.collapsed.connect(lambda index: self.frozen.setExpanded(index, False))
        self.frozen.expanded.connect(lambda index: self.setExpanded(index, True))
        self.frozen.collapsed.connect(lambda index: self.setExpanded(index, False))
        self.header().sectionResized.connect(self._resize_frozen_column)
        self.frozen.header().sectionResized.connect(self._resize_frozen_column)
        self._place_frozen()
        self.frozen.show()

    def _place_frozen(self) -> None:
        """The overlay covers exactly the three columns, header included.

        Its height is the viewport plus the header rather than the whole widget, so the
        titles line up with the owner's and a horizontal scrollbar at the bottom is not
        covered by a view that has none.
        """
        width = sum(self.columnWidth(column) for column in range(FROZEN_COLUMNS))
        frame = self.frameWidth()
        self.frozen.setGeometry(frame, frame, width, self.viewport().height() + self.header().height())

    def _resize_frozen_column(self, column: int, _old: int, new: int) -> None:
        """A frozen column dragged on either header moves the other and the overlay."""
        if column >= FROZEN_COLUMNS:
            return
        self.setColumnWidth(column, new)
        self.frozen.setColumnWidth(column, new)
        self._place_frozen()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._place_frozen()

    def scrollTo(
        self,
        index: ModelIndex,
        hint: QAbstractItemView.ScrollHint = QAbstractItemView.ScrollHint.EnsureVisible,
    ) -> None:
        """Vertically always; horizontally never for a column the overlay is showing.

        Qt's answer to "make this Shot cell visible" is to scroll the list back to the
        left edge, which throws away the horizontal position the editor was reading at
        in order to reveal a cell that was never hidden.
        """
        if index.column() >= FROZEN_COLUMNS:
            super().scrollTo(index, hint)
            return
        bar = self.horizontalScrollBar()
        keep = bar.value()
        super().scrollTo(index, hint)
        bar.setValue(keep)

    def edit(  # type: ignore[override]  # Qt calls the three argument virtual, not the slot
        self, index: ModelIndex, trigger: QAbstractItemView.EditTrigger, event: QEvent
    ) -> bool:
        """A frozen cell is edited in the overlay, which is the copy that can be seen.

        Routing the edit rather than following the focus is what keeps this true: the
        keystroke that starts an edit can arrive at either view, whichever the mouse or
        the last Tab left the focus with, and both of them ask here.
        """
        if index.column() < FROZEN_COLUMNS:
            return self.frozen.edit(index, trigger, event)
        return super().edit(index, trigger, event)

    def filter_by(self, text: str) -> None:
        """What the search box types. Substring, not a pattern the editor has to escape."""
        self.proxy.set_text(text)
        self._fit_group_headers()

    def selected_rows(self) -> list[ShotRow]:
        """The `ShotRow`s currently selected, headers excluded.

        The metadata pane reads this, and section 12.3 wants a multiple selection to
        report what it agrees on, so it is a list rather than the current row.
        """
        rows: list[ShotRow] = []
        for index in self.selectionModel().selectedRows():
            row = self.shot_model.row_at(self.proxy.mapToSource(index))
            if row is not None:
                rows.append(row)
        return rows

    def selected_turnover(self) -> Turnover | None:
        """The turnover whose group header is the selection, or None.

        Section 12.3 gives a selected header the Turnover section alone, and a header
        is the one thing in the list that `selected_rows` deliberately drops. Only when
        nothing else is selected: a header plus two of its shots is a selection of two
        shots, and the pane should say so rather than describing the folder.
        """
        indexes = self.selectionModel().selectedRows()
        if len(indexes) != 1:
            return None
        source = self.proxy.mapToSource(indexes[0])
        if self.shot_model.row_at(source) is not None:
            return None
        return self.shot_model.turnover_at(source)

    def menu_for(self, index: QModelIndex) -> QMenu | None:
        """The right-click menu for a proxy index, or None when it has nothing to offer.

        Built apart from showing it so a test can trigger an entry: an offscreen menu
        opened with `exec` is a hung suite. Everything in it is greyed while the list is
        locked (D15).
        """
        source = self.proxy.mapToSource(index)
        if not source.isValid():
            return None
        row = self.shot_model.row_at(source)
        if row is not None:
            return self._row_menu(row, source)
        built = self.shot_model.stringout_at(source)
        if built is not None:
            return self._stringout_menu(built)
        turnover = self.shot_model.turnover_at(source)
        if turnover is None:
            return None
        menu = QMenu(self)
        entries = (
            (RESCAN_TEXT, self.rescan_requested),
            (RELOCATE_TEXT, self.relocate_requested),
            (STRINGOUT_TEXT, self.stringout_requested),
        )
        for text, signal in entries:
            action = menu.addAction(text)
            action.setEnabled(not self.shot_model.locked)
            action.triggered.connect(lambda _checked=False, signal=signal: signal.emit(turnover))
        rows = self.shot_model.batch.rows_for(turnover.turnover_id)
        if rows:
            every = all(row.skipped for row in rows)
            skip = menu.addAction(UNSKIP_TURNOVER_TEXT if every else SKIP_TURNOVER_TEXT)
            skip.setEnabled(not self.shot_model.locked)
            skip.triggered.connect(lambda: self._skip_turnover(turnover, not every))
        armed = [row for row in rows if row.rerun]
        if armed:
            self._add_cancel(menu, armed)
        return menu

    def _add_cancel(self, menu: QMenu, rows: list[ShotRow]) -> None:
        cancel = menu.addAction(CANCEL_RERUN_TEXT)
        cancel.setEnabled(not self.shot_model.locked)
        cancel.triggered.connect(lambda: self.cancel_rerun_requested.emit(rows))

    def _stringout_menu(self, turnover: Turnover) -> QMenu:
        """The stringout line's Build Stringout, the heading's own entry."""
        menu = QMenu(self)
        build = menu.addAction(STRINGOUT_TEXT)
        build.setEnabled(not self.shot_model.locked)
        build.triggered.connect(lambda: self.stringout_requested.emit(turnover))
        return menu

    def _row_menu(self, row: ShotRow, index: QModelIndex) -> QMenu:
        """A shot's Re-scan and Skip Shot, and Cancel Re-run while it is marked (user, 2026-09-25)."""
        menu = QMenu(self)
        rescan = menu.addAction(RESCAN_TEXT)
        rescan.setEnabled(not self.shot_model.locked)
        rescan.triggered.connect(lambda: self.row_rescan_requested.emit(row))
        skip = menu.addAction(UNSKIP_TEXT if row.skipped else SKIP_TEXT)
        skip.setEnabled(not self.shot_model.locked)
        skip.triggered.connect(lambda: self._toggle_skip_at(QPersistentModelIndex(index)))
        if row.rerun:
            self._add_cancel(menu, [row])
        if self.ask_enabled:
            menu.addSeparator()
            menu.addAction(ASK_ABOUT_THIS).triggered.connect(lambda: self.ask_requested.emit(row))
        return menu

    def _show_menu(self, view: QTreeView, pos: QPoint) -> None:
        menu = self.menu_for(view.indexAt(pos))
        if menu is not None:
            menu.exec(view.viewport().mapToGlobal(pos))

    def select_row(self, row: ShotRow) -> None:
        """Put the cursor on a shot somebody pointed at from somewhere else.

        A row the search box has filtered out has no index in the proxy, so the filter
        is cleared first: the alternative is a double-click in the Issues dock that
        silently does nothing because of a search the editor typed a minute ago.
        """
        source = self.shot_model.index_for_row(row)
        if not source.isValid():
            return
        index = self.proxy.mapFromSource(source)
        if not index.isValid():
            self.filter_by("")
            self.filter_cleared.emit()
            index = self.proxy.mapFromSource(source)
        self.setCurrentIndex(index)
        self.scrollTo(index)
        self.setFocus(Qt.FocusReason.OtherFocusReason)

    def select_turnover(self, turnover: Turnover) -> None:
        """Select a turnover's heading, for the CSV View tab's picker. The focus stays where
        it is, on the picker; a search hiding the heading is cleared, as in `select_row`."""
        position = next((i for i, t in enumerate(self.shot_model.batch.turnovers) if t is turnover), None)
        if position is None:
            return
        source = self.shot_model.index(position, 0)
        index = self.proxy.mapFromSource(source)
        if not index.isValid():
            self.filter_by("")
            self.filter_cleared.emit()
            index = self.proxy.mapFromSource(source)
        self.setCurrentIndex(index)
        self.scrollTo(index)

    def _clicked_status(self, index: QModelIndex) -> None:
        if index.column() != STATUS:
            return
        row = self.shot_model.row_at(self.proxy.mapToSource(index))
        if row is not None:
            self.status_clicked.emit(row)

    def _fit_group_headers(self) -> None:
        """Expand every turnover and let its header span the full width.

        Spanned because a group header carries one sentence, not fifteen cells, and
        expanded because a collapsed turnover on first sight hides the thing the editor
        opened the tool to look at. Collapsing is theirs to do (Space, section 4).
        """
        self.expandAll()
        self.frozen.expandAll()
        for row in range(self.proxy.rowCount()):
            self.setFirstColumnSpanned(row, QModelIndex(), True)
            self.frozen.setFirstColumnSpanned(row, QModelIndex(), True)

    def toggle_skip(self) -> None:
        """Ctrl+K on the current row, prompting for a reason the first time (section 4).

        A row that has been skipped before keeps the reason it was given, so toggling it
        back on does not ask again about a decision already explained. Escape at the
        prompt cancels the skip rather than skipping without a reason.
        """
        self._toggle_skip_at(self.proxy.mapToSource(self.currentIndex()))

    def _toggle_skip_at(self, index: QModelIndex | QPersistentModelIndex) -> None:
        """Skip or unskip the shot at a source index: Ctrl+K's and the right-click menu's."""
        row = self.shot_model.row_at(index)
        if row is None:
            return
        if row.skipped:
            self.shot_model.set_skipped(index, False)
            return
        reason = row.skip_reason or self.ask_skip_reason(row)
        if reason is None:
            return
        self.shot_model.set_skipped(index, True, reason)

    def _skip_turnover(self, turnover: Turnover, skipped: bool) -> None:
        """Skip, or unskip, every shot in a turnover. Skipping asks once, and only when a shot
        in it has no reason of its own yet; Escape cancels the lot."""
        rows = self.shot_model.batch.rows_for(turnover.turnover_id)
        reason: str | None = None
        if skipped and any(not row.skipped and not row.skip_reason for row in rows):
            reason = self.ask_turnover_skip_reason(turnover)
            if reason is None:
                return
        for row in rows:
            # Its own reason first, kept from an earlier skip (review, 2026-11-11).
            self.shot_model.set_skipped(
                self.shot_model.index_for_row(row), skipped, row.skip_reason or reason
            )

    def ask_turnover_skip_reason(self, turnover: Turnover) -> str | None:
        """Skip Turnover's prompt, its own method for the same reason as `ask_skip_reason`."""
        label = f"{SKIP_TURNOVER_PROMPT_LABEL}\n{turnover.folder.name}"
        reason, accepted = QInputDialog.getText(self, SKIP_TURNOVER_PROMPT_TITLE, label)
        return reason if accepted else None

    def ask_skip_reason(self, row: ShotRow) -> str | None:
        """The prompt, and the one part of an edit that cannot live in the model.

        None means cancelled. Its own method so a test can answer it without a dialog:
        an offscreen modal is a hung suite, not a failed assertion.
        """
        shot = row.shot_code or row.clip_name
        reason, accepted = QInputDialog.getText(self, SKIP_PROMPT_TITLE, f"{SKIP_PROMPT_LABEL}\n{shot}")
        return reason if accepted else None

    def moveCursor(
        self, action: QAbstractItemView.CursorAction, modifiers: Qt.KeyboardModifier
    ) -> QModelIndex:
        """Tab and Shift+Tab step through editable cells only, and Up and Down through
        shot rows only (section 4).

        Qt's own next cell is the next column, editable or not, which on this list means
        tabbing out of In and into Duration. Its own next row is the next visible one,
        which lands on turnover headings and stringout lines. The other cursor actions
        are Qt's.
        """
        forward = action is QAbstractItemView.CursorAction.MoveNext
        if forward or action is QAbstractItemView.CursorAction.MovePrevious:
            stepped = self._step_editable(forward)
            if stepped is not None:
                return stepped
        down = action is QAbstractItemView.CursorAction.MoveDown
        if (down or action is QAbstractItemView.CursorAction.MoveUp) and self.currentIndex().isValid():
            return self._step_shot(down)
        return super().moveCursor(action, modifiers)

    def _step_shot(self, down: bool) -> QModelIndex:
        """The next shot row up or down, in the current column; the current cell when
        there is none, so the last shot is as far as Down goes rather than a heading."""
        current = self.currentIndex()
        index = current
        while True:
            index = self.indexBelow(index) if down else self.indexAbove(index)
            if not index.isValid():
                return current
            if self.shot_model.row_at(self.proxy.mapToSource(index)) is not None:
                return index.siblingAtColumn(current.column())

    def _step_editable(self, forward: bool) -> QModelIndex | None:
        """The editable cell after (or before) the current one, wrapping round the list.

        Wrapping rather than stopping: section 4 wraps to the next row's first editable
        cell, and the end of the last row is the same move made at the end of the list.

        From a cell nobody edits (Source, the status dot, a heading) it is the next editable
        cell in reading order, so the cursor stays on its row (review, 2026-11-11: it went
        to the list's first cell and scrolled to the top).
        """
        cells = self._editable_cells()
        if not cells:
            return None
        current = self.currentIndex()
        position = next((at for at, cell in enumerate(cells) if cell == current), None)
        if position is not None:
            return cells[(position + (1 if forward else -1)) % len(cells)]
        if not current.isValid():
            return cells[0]
        here = _reading_order(current)
        if forward:
            return next((cell for cell in cells if _reading_order(cell) > here), cells[0])
        return next((cell for cell in reversed(cells) if _reading_order(cell) < here), cells[-1])

    def _editable_cells(self) -> list[QModelIndex]:
        """Every editable cell the list is showing, in reading order.

        Built per Tab rather than kept, because filtering, skipping and a row losing its
        media all change what is editable, and a cached list is one that goes stale
        silently. Four columns per visible row is a cheap walk.
        """
        cells: list[QModelIndex] = []
        for group in range(self.proxy.rowCount()):
            parent = self.proxy.index(group, 0)
            for shot in range(self.proxy.rowCount(parent)):
                for column in EDITABLE_COLUMNS:
                    index = self.proxy.index(shot, column, parent)
                    if index.flags() & Qt.ItemFlag.ItemIsEditable:
                        cells.append(index)
        return cells

    def current_shot_row(self) -> ShotRow | None:
        """The row under the cursor, or None when a group header is."""
        return self.shot_model.row_at(self.proxy.mapToSource(self.currentIndex()))
