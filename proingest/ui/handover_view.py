"""The CSV View tab: every clip the metadata CSV and the EDL mention, with its AMF and CLF.

UI_SPEC section 6.4, option A of the 2026-11-11 mockups (user: "Please build option A"). Six
columns collapsed - File Name, Shot, Shot Type, Timeline, AMF, CLF - so a turnover can be
checked down the columns at a glance; "Show all columns" adds every column of the CSV beside
them. Built by `core/handover.py` from the files, on a worker thread, for the turnover the
selection is in.

A `QTreeWidget` rebuilt whole, as the Issues and Deliverables tabs are: nothing edits it and a
turnover is a few dozen lines. A problem reads in words ("missing", "cp02, twice", "not in
CSV"), in the error or warning color and bold, with a dot, and its tooltip says what to do.

File Name stays in view however far the table is scrolled sideways (user, 2026-11-11): a
second view of the same model and selection, showing only that column, laid over the
table's left edge, as in Qt's frozen column example. Refresh View reads the folder again, for a
handover fixed on disk since it was read.

A batch of several turnovers is paged with the picker beside Refresh View (user, 2026-11-11):
previous, a list of every turnover, next. It does not keep a turnover of its own: picking one
selects its heading in the shot list, and the tab follows the selection as it always has, so
the two can never disagree about which turnover is in view. When the folder's EDL or CSV is
no longer what the scan read, a line under the bar says so, with Re-scan beside it.
"""

from __future__ import annotations

from PySide6.QtCore import QEvent, QModelIndex, QObject, QPersistentModelIndex, QPointF, QSize, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTreeView,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from proingest.core import handover
from proingest.core.handover import Handover, Tone

TONE_COLORS: dict[Tone, QColor] = {
    "ok": QColor("#ced3db"),
    "bad": QColor("#cf5a52"),
    "warn": QColor("#cf9a3a"),
    "dim": QColor("#868d9a"),
}
"""The theme's text, error, warning and secondary colors (`theme.qss`)."""

WIDTHS = (270, 120, 170, 120, 340, 320)
CSV_WIDTH = 140

NO_SCAN = "Run a scan on a turnover."
"""Before any turnover's scan is complete: the tab shows what a scan read (user, 2026-11-11)."""
LOADING = "Reading the handover files..."


def scanning_text(name: str) -> str:
    return f"Scanning {name}..."


def show_all_text(count: int) -> str:
    return f"Show all {count} columns"


SHOW_FEWER = f"Show {len(handover.COLUMNS)} columns"


def _dot(color: QColor) -> QIcon:
    """A small filled circle, so a problem is marked by shape as well as by color."""
    pixmap = QPixmap(10, 10)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setBrush(color)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawEllipse(1, 1, 8, 8)
    painter.end()
    return QIcon(pixmap)


def _chevron(pointing_left: bool) -> QIcon:
    """Previous or next, drawn rather than a text arrow, which every platform's font
    draws differently. Text color, and the disabled text color at either end."""
    icon = QIcon()
    for mode, color in ((QIcon.Mode.Normal, "#ced3db"), (QIcon.Mode.Disabled, "#5c626d")):
        pixmap = QPixmap(24, 24)
        pixmap.setDevicePixelRatio(2)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(QColor(color), 1.6)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        tip, back = (4.5, 7.5) if pointing_left else (7.5, 4.5)
        painter.drawPolyline([QPointF(back, 3), QPointF(tip, 6), QPointF(back, 9)])
        painter.end()
        icon.addPixmap(pixmap, mode)
    return icon


class _RowsOf(QStyledItemDelegate):
    """The pinned view's rows as tall as the table's, so the two stay level. The table
    sizes a row by its tallest shown cell, and a problem's dot makes a cell in another
    column taller than File Name alone; so the same, across the table's shown columns (a
    hidden CSV column with a two line value would make the pinned rows too tall)."""

    def __init__(self, parent: QWidget, table: QTreeWidget) -> None:
        super().__init__(parent)
        self.table = table

    def sizeHint(self, option: QStyleOptionViewItem, index: QModelIndex | QPersistentModelIndex) -> QSize:
        hint = super().sizeHint(option, index)
        model, row, parent = index.model(), index.row(), index.parent()
        tallest = hint.height()
        for column in range(1, model.columnCount(parent)):
            if self.table.isColumnHidden(column):
                continue
            cell = super().sizeHint(QStyleOptionViewItem(option), model.index(row, column, parent))
            tallest = max(tallest, cell.height())
        return QSize(hint.width(), tallest)


class _Table(QTreeWidget):
    """The table, keeping the cell it scrolls to clear of the pinned File Name (Qt's frozen
    column example): a cell in File Name scrolls up and down only, any other is brought
    out from under it."""

    pinned_width = 0

    def scrollTo(
        self,
        index: QModelIndex | QPersistentModelIndex,
        hint: QAbstractItemView.ScrollHint = QAbstractItemView.ScrollHint.EnsureVisible,
    ) -> None:
        bar = self.horizontalScrollBar()
        across = bar.value()
        super().scrollTo(index, hint)
        if not self.pinned_width or not index.isValid():
            return
        if index.column() == 0:
            bar.setValue(across)
            return
        cell = index if isinstance(index, QModelIndex) else self.model().index(index.row(), index.column())
        left = self.visualRect(cell).left()
        if left < self.pinned_width:
            bar.setValue(bar.value() + left - self.pinned_width)


class HandoverView(QWidget):
    """The tab: Refresh View, the turnover picker, a line of counts, a toggle for the CSV's
    columns; the changed-since-scan line when there is one; the table."""

    refresh_requested = Signal()
    """Read the turnover in view from its folder again."""

    turnover_picked = Signal(int)
    """The batch's turnover at this position, picked from the list or by previous and next."""

    rescan_requested = Signal()
    """Scan the turnover in view again: its folder has moved on from what the scan read."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("handover_view")
        self.expanded = False
        self.shown: Handover | None = None
        self.refresh_button = QPushButton("Refresh View", self)
        self.refresh_button.setObjectName("handover_refresh")
        self.refresh_button.setToolTip(
            "Read the turnover folder again: its EDL, metadata CSV, AMFs and CLFs, as they are now."
        )
        self.refresh_button.setEnabled(False)
        self.refresh_button.clicked.connect(self.refresh_requested)
        self.previous = QPushButton(_chevron(pointing_left=True), "", self)
        self.previous.setObjectName("handover_previous")
        self.previous.setToolTip("The previous turnover in the batch")
        self.turnovers = QComboBox(self)
        self.turnovers.setObjectName("handover_turnovers")
        self.turnovers.setToolTip("The turnover shown. Picking one selects it in the shot list.")
        self.turnovers.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        self.turnovers.activated.connect(self.turnover_picked)
        self.next = QPushButton(_chevron(pointing_left=False), "", self)
        self.next.setObjectName("handover_next")
        self.next.setToolTip("The next turnover in the batch")
        self.next.clicked.connect(lambda: self.turnover_picked.emit(self.turnovers.currentIndex() + 1))
        self.previous.clicked.connect(lambda: self.turnover_picked.emit(self.turnovers.currentIndex() - 1))
        self.title = QLabel(NO_SCAN, self)
        self.title.setObjectName("handover_title")
        self.toggle = QPushButton(show_all_text(len(handover.COLUMNS)), self)
        self.toggle.setObjectName("handover_toggle")
        self.toggle.setToolTip("Show every column of the metadata CSV, or only the six that check it.")
        self.toggle.setEnabled(False)
        self.toggle.clicked.connect(lambda: self.set_expanded(not self.expanded))
        bar = QHBoxLayout()
        bar.setContentsMargins(8, 6, 8, 6)
        bar.setSpacing(10)
        bar.addWidget(self.refresh_button)
        picker = QHBoxLayout()
        picker.setSpacing(2)
        for widget in (self.previous, self.turnovers, self.next):
            picker.addWidget(widget)
        bar.addLayout(picker)
        bar.addWidget(self.title, 1)
        bar.addWidget(self.toggle)

        self.notice = QFrame(self)
        self.notice.setObjectName("handover_notice")
        self.notice_text = QLabel(self.notice)
        self.notice_text.setObjectName("handover_notice_text")
        self.rescan_button = QPushButton("Re-scan", self.notice)
        self.rescan_button.setObjectName("handover_rescan")
        self.rescan_button.setToolTip("Scan this turnover again, keeping the edits made to its shots.")
        self.rescan_button.clicked.connect(self.rescan_requested)
        line = QHBoxLayout(self.notice)
        line.setContentsMargins(8, 4, 8, 4)
        line.addWidget(self.notice_text, 1)
        line.addWidget(self.rescan_button)
        self.notice.hide()
        self.set_turnovers([], -1)

        self.table = _Table(self)
        self.table.setObjectName("handover_table")
        self.table.setRootIsDecorated(False)
        self.table.setUniformRowHeights(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        # The end of a name is what tells two apart: `..._Timeline_C2195_4.amf`.
        self.table.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        self.table.header().setStretchLastSection(False)
        # The pinned File Name covers column 0 where it is; a dragged one would slide
        # under it (review, 2026-11-11).
        self.table.header().setSectionsMovable(False)
        self.pinned = self._pinned_view()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addLayout(bar)
        layout.addWidget(self.notice)
        layout.addWidget(self.table, 1)

        self._dots = {tone: _dot(color) for tone, color in TONE_COLORS.items() if tone in ("bad", "warn")}

    def _pinned_view(self) -> QTreeView:
        """File Name over the table's first column, scrolled up and down with it."""
        pinned = QTreeView(self.table)
        pinned.setObjectName("handover_pinned")
        pinned.setModel(self.table.model())
        pinned.setSelectionModel(self.table.selectionModel())
        pinned.setRootIsDecorated(False)
        pinned.setUniformRowHeights(True)
        pinned.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        pinned.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        pinned.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        pinned.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        pinned.setFrameShape(QFrame.Shape.NoFrame)
        pinned.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        pinned.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        pinned.setVerticalScrollMode(self.table.verticalScrollMode())
        pinned.setItemDelegate(_RowsOf(pinned, self.table))
        pinned.header().setStretchLastSection(False)
        pinned.header().setSectionsMovable(False)
        mine, theirs = pinned.verticalScrollBar(), self.table.verticalScrollBar()
        mine.valueChanged.connect(theirs.setValue)
        theirs.valueChanged.connect(mine.setValue)
        self.table.header().sectionResized.connect(self._first_resized)
        pinned.header().sectionResized.connect(self._pinned_resized)
        # The viewport, not the table: its height settles after the table's own resize,
        # once the header and the scroll bar are laid out.
        self.table.viewport().installEventFilter(self)
        pinned.hide()
        return pinned

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if watched is self.table.viewport() and event.type() == QEvent.Type.Resize:
            self._place_pinned()
        return super().eventFilter(watched, event)

    def _first_resized(self, index: int, _old: int, new: int) -> None:
        if index != 0:
            return
        if self.pinned.columnWidth(0) != new:
            self.pinned.setColumnWidth(0, new)
        self._place_pinned()

    def _pinned_resized(self, index: int, _old: int, new: int) -> None:
        """Dragging the pinned header's edge widens the column under it too."""
        if index == 0 and self.table.columnWidth(0) != new:
            self.table.setColumnWidth(0, new)

    def _place_pinned(self) -> None:
        frame = self.table.frameWidth()
        # Its 1px separator (theme.qss) is a frame: added, so the column is not clipped and
        # the overlay has no sideways scroll of its own.
        width = self.table.columnWidth(0) + self.pinned.frameWidth()
        self.pinned.setGeometry(
            frame, frame, width, self.table.header().height() + self.table.viewport().height()
        )
        self.table.pinned_width = width if self.pinned.isVisibleTo(self) else 0

    def _pin(self) -> None:
        """After the columns change: only File Name in the pinned view, at the table's width."""
        for column in range(1, self.table.columnCount()):
            self.pinned.setColumnHidden(column, True)
        self.pinned.setColumnWidth(0, self.table.columnWidth(0))
        self.pinned.setVisible(self.table.columnCount() > 0)
        self._place_pinned()
        self.pinned.doItemsLayout()

    def set_turnovers(self, names: list[str], current: int) -> None:
        """The batch's turnovers, in its order, and which is in view; hidden when it has none."""
        self.turnovers.blockSignals(True)
        if [self.turnovers.itemText(i) for i in range(self.turnovers.count())] != names:
            self.turnovers.clear()
            self.turnovers.addItems(names)
        self.turnovers.setCurrentIndex(current)
        self.turnovers.blockSignals(False)
        for widget in (self.previous, self.turnovers, self.next):
            widget.setVisible(bool(names))
        self.previous.setEnabled(current > 0)
        self.next.setEnabled(0 <= current < len(names) - 1)

    def set_rescan_enabled(self, enabled: bool) -> None:
        """Re-scan grays out with the rest while a scan or a run has the batch (D15)."""
        self.rescan_button.setEnabled(enabled)

    def set_turnover_in_view(self, present: bool) -> None:
        """Refresh View reads a turnover, so it is there to press only while one is in view."""
        self.refresh_button.setEnabled(present)

    def clear(self, text: str = NO_SCAN) -> None:
        self.shown = None
        self.title.setText(text)
        self.notice.hide()
        self.table.clear()
        self.table.setColumnCount(0)
        self.toggle.setEnabled(False)
        self._pin()

    def show_handover(self, found: Handover) -> None:
        """Rebuild from one turnover's handover; the picker says which turnover it is."""
        self.shown = found
        self.table.clear()
        notice = handover.since_scan(found.changed)
        self.notice_text.setText(notice)
        self.notice.setVisible(bool(notice))
        if found.problem:
            self.title.setText(found.problem[0].upper() + found.problem[1:])
            self.table.setColumnCount(0)
            self.toggle.setEnabled(False)
            self._pin()
            return
        listed = sum(1 for clip in found.clips if clip.values)
        self.title.setText(
            f"{listed} rows in the metadata CSV, {len(found.clips) - listed} more on the timeline"
        )
        headers = [*handover.COLUMNS, *found.columns]
        self.table.setColumnCount(len(headers))
        self.table.setHeaderLabels(headers)
        for column, width in enumerate(WIDTHS):
            self.table.setColumnWidth(column, width)
        for column in range(len(handover.COLUMNS), len(headers)):
            self.table.setColumnWidth(column, CSV_WIDTH)
        for clip in found.clips:
            self.table.addTopLevelItem(self._item(clip, len(found.columns)))
        self.toggle.setEnabled(bool(found.columns))
        self._apply_expanded()
        self._pin()

    def set_expanded(self, expanded: bool) -> None:
        if expanded == self.expanded:
            return
        self.expanded = expanded
        self._apply_expanded()

    def _apply_expanded(self) -> None:
        extra = len(self.shown.columns) if self.shown is not None else 0
        total = len(handover.COLUMNS) + extra
        self.toggle.setText(SHOW_FEWER if self.expanded else show_all_text(total))
        for column in range(len(handover.COLUMNS), total):
            self.table.setColumnHidden(column, not self.expanded)
        self.pinned.doItemsLayout()  # its row heights follow the table's shown columns

    def _item(self, clip: handover.Clip, extra: int) -> QTreeWidgetItem:
        values = list(clip.values) + [""] * (extra - len(clip.values))
        item = QTreeWidgetItem([cell.text for cell in clip.cells] + values)
        bold = QFont()
        bold.setBold(True)
        for column, cell in enumerate(clip.cells):
            item.setForeground(column, QBrush(TONE_COLORS[cell.tone]))
            if cell.why:
                item.setToolTip(column, cell.why)
            if cell.tone in self._dots:
                item.setIcon(column, self._dots[cell.tone])
                item.setFont(column, bold)
        for offset, value in enumerate(values):
            if value:
                item.setToolTip(len(handover.COLUMNS) + offset, value)
        return item
