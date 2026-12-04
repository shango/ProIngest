"""The shot list's view, filter and two line cells. `ui/shot_list.py`, M5.2.

What can honestly be asserted about a view drawn to nothing: which rows it shows, what
it spans, what it hands back as selected, and that a cell paints without raising. How it
looks is a person's job on a Mac (docs/MAC_SESSION.md).
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from PySide6.QtCore import QEvent, QModelIndex, QRect, Qt
from PySide6.QtGui import QAction, QImage, QKeyEvent, QPainter, QPixmap
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QLineEdit,
    QStyleOptionViewItem,
)

from proingest.ui.shot_list import (
    BAR_HEIGHT,
    ERROR_COLOR,
    SKIP_TEXT,
    SKIP_TURNOVER_TEXT,
    UNSKIP_TEXT,
    UNSKIP_TURNOVER_TEXT,
    ShotListView,
    TwoLineDelegate,
)
from proingest.ui.shot_model import (
    COLUMNS,
    DOT_COLORS,
    DOT_SIZE,
    FROZEN_COLUMNS,
    IN,
    INDENT,
    NOTES,
    OUT,
    PROGRESS,
    SHOT,
    SOURCE,
    STATUS,
    DisplayMode,
    RowState,
    ShotListModel,
)
from tests.fixtures.batches import batch, delivered, row, turnover


@pytest.fixture
def view(qt_app: QApplication) -> ShotListView:
    model = ShotListModel()
    model.set_batch(
        batch(
            row("MELT0001_pl01"),
            row("MELT0002_pl01"),
            row("BRIK0007_pl01", turnover_id="turnover002"),
            turnovers=[turnover(), turnover("turnover002")],
        )
    )
    return ShotListView(model)


def shown(view: ShotListView) -> list[str]:
    """Every shot the list is currently showing, in order, turnover headers aside."""
    proxy = view.proxy
    names = []
    for parent_row in range(proxy.rowCount()):
        parent = proxy.index(parent_row, 0)
        for child in range(proxy.rowCount(parent)):
            names.append(str(proxy.index(child, SHOT, parent).data(Qt.ItemDataRole.DisplayRole)))
    return names


class TestWhatItShows:
    def test_every_shot_of_every_turnover(self, view: ShotListView) -> None:
        assert shown(view) == ["MELT0001", "MELT0002", "Stringout", "BRIK0007", "Stringout"]

    def test_turnovers_open_expanded(self, view: ShotListView) -> None:
        """A collapsed turnover on first sight hides what the tool was opened to look at."""
        assert view.isExpanded(view.proxy.index(0, 0))

    def test_the_group_header_spans_the_width(self, view: ShotListView) -> None:
        """It carries one sentence, not fifteen cells."""
        assert view.isFirstColumnSpanned(0, QModelIndex())

    def test_it_does_not_sort(self, view: ShotListView) -> None:
        """Section 2 fixes the order to the timeline's; a sortable list is one an editor
        can put into an order the delivery does not use."""
        assert not view.isSortingEnabled()

    def test_a_whole_row_is_selected_at_once(self, view: ShotListView) -> None:
        assert view.selectionBehavior().name == "SelectRows"


class TestTheSearchBox:
    def test_it_narrows_to_matching_shots(self, view: ShotListView) -> None:
        view.filter_by("MELT0002")
        assert shown(view) == ["MELT0002"]

    def test_it_is_a_substring_and_not_a_pattern(self, view: ShotListView) -> None:
        """The editor types part of a shot code, not a regular expression to escape."""
        view.filter_by("0007")
        assert shown(view) == ["BRIK0007"]

    def test_case_does_not_matter(self, view: ShotListView) -> None:
        view.filter_by("brik")
        assert shown(view) == ["BRIK0007"]

    def test_a_turnover_with_no_match_disappears_with_its_rows(self, view: ShotListView) -> None:
        view.filter_by("MELT")
        assert view.proxy.rowCount() == 1

    def test_a_matching_shot_keeps_its_turnover_visible(self, view: ShotListView) -> None:
        """Filtering narrows the list without losing which turnover a shot came from."""
        view.filter_by("BRIK")
        header = str(view.proxy.index(0, 0).data(Qt.ItemDataRole.DisplayRole))
        assert "turnover002" in header

    def test_clearing_it_brings_everything_back(self, view: ShotListView) -> None:
        view.filter_by("BRIK")
        view.filter_by("")
        assert shown(view) == ["MELT0001", "MELT0002", "Stringout", "BRIK0007", "Stringout"]

    def test_nothing_matching_shows_nothing_rather_than_everything(self, view: ShotListView) -> None:
        view.filter_by("ZZZZ")
        assert shown(view) == []

    def test_the_rows_that_survive_are_still_spanned_and_expanded(self, view: ShotListView) -> None:
        view.filter_by("BRIK")
        assert view.isFirstColumnSpanned(0, QModelIndex())
        assert view.isExpanded(view.proxy.index(0, 0))


class TestWhatItHandsBack:
    def test_the_selection_is_shot_rows(self, view: ShotListView) -> None:
        parent = view.proxy.index(0, 0)
        view.setCurrentIndex(view.proxy.index(1, SHOT, parent))
        selected = view.selected_rows()
        assert [r.clip_name for r in selected] == ["MELT0002_pl01"]

    def test_a_selected_group_header_is_not_a_shot(self, view: ShotListView) -> None:
        """Section 12.3: a turnover header selects the Turnover section, not a shot."""
        view.setCurrentIndex(view.proxy.index(0, 0))
        assert view.selected_rows() == []
        assert view.current_shot_row() is None

    def test_the_current_row_follows_the_cursor(self, view: ShotListView) -> None:
        parent = view.proxy.index(0, 0)
        view.setCurrentIndex(view.proxy.index(0, SHOT, parent))
        current = view.current_shot_row()
        assert current is not None and current.clip_name == "MELT0001_pl01"


class TestTheTwoLineCell:
    """Section 2: the demoted representation sits under the primary one, never hidden."""

    def option(self, view: ShotListView) -> QStyleOptionViewItem:
        option = QStyleOptionViewItem()
        option.initFrom(view)
        option.rect = QRect(0, 0, 120, 40)
        return option

    def index_of(self, view: ShotListView, column: int) -> QModelIndex:
        return view.proxy.index(0, column, view.proxy.index(0, 0))

    def test_a_row_is_tall_enough_for_two_lines(self, view: ShotListView) -> None:
        delegate = TwoLineDelegate(view)
        option = self.option(view)
        hint = delegate.sizeHint(option, self.index_of(view, IN))
        assert hint.height() >= option.fontMetrics.height() * 2

    def test_it_paints_a_cell_that_has_a_second_line(self, view: ShotListView) -> None:
        """The In cell under Frames carries the source timecode beneath it."""
        pixmap = QPixmap(120, 40)
        painter = QPainter(pixmap)
        TwoLineDelegate(view).paint(painter, self.option(view), self.index_of(view, IN))
        painter.end()

    def test_it_paints_a_cell_that_has_not(self, view: ShotListView) -> None:
        pixmap = QPixmap(120, 40)
        painter = QPainter(pixmap)
        TwoLineDelegate(view).paint(painter, self.option(view), self.index_of(view, SHOT))
        painter.end()

    def test_the_second_line_follows_the_display_mode(self, view: ShotListView) -> None:
        view.shot_model.set_display_mode(DisplayMode.SOURCE_TC)
        from proingest.ui.shot_model import SECONDARY_ROLE

        assert self.index_of(view, IN).data(SECONDARY_ROLE) == "8"


class TestTheProgressCell:
    """Section 7: a slim bar with the job count, in the Progress column.

    Drawn to a pixmap, so what is asserted is the pixels: an offscreen view paints
    nothing by itself, and "it did not raise" would pass with the bar left out.
    """

    def option(self, view: ShotListView) -> QStyleOptionViewItem:
        option = QStyleOptionViewItem()
        option.initFrom(view)
        option.rect = QRect(0, 0, 90, 40)
        return option

    def painted(self, view: ShotListView, row_index: int = 0) -> QImage:
        pixmap = QPixmap(90, 40)
        pixmap.fill(Qt.GlobalColor.black)
        painter = QPainter(pixmap)
        index = view.proxy.index(row_index, PROGRESS, view.proxy.index(0, 0))
        TwoLineDelegate(view).paint(painter, self.option(view), index)
        painter.end()
        return pixmap.toImage()

    def bar_width(self, image: QImage) -> int:
        """How far the filled part of the bar reaches along its own line."""
        line = image.height() - 3
        accent = DOT_COLORS[RowState.RENDERING].rgb()
        done = DOT_COLORS[RowState.DONE].rgb()
        return sum(1 for x in range(image.width()) if image.pixel(x, line) in (accent, done))

    def test_a_row_half_rendered_draws_a_bar_about_half_way(self, qt_app: QApplication) -> None:
        model = ShotListModel()
        planned = delivered(row(), status="planned")
        planned.deliverables[0].status = "done"
        model.set_batch(batch(planned))
        view = ShotListView(model)

        width = self.bar_width(self.painted(view))
        assert 0 < width < 90
        assert abs(width - 42) <= 4, "half of the cell, less its padding"

    def test_a_row_with_nothing_planned_has_no_bar_at_all(self, view: ShotListView) -> None:
        """An empty track would read as a job that has not started rather than none."""
        assert self.bar_width(self.painted(view)) == 0

    def test_the_bar_is_slim_rather_than_a_filled_cell(self, qt_app: QApplication) -> None:
        model = ShotListModel()
        model.set_batch(batch(delivered(row())))
        view = ShotListView(model)
        image = self.painted(view)
        done = DOT_COLORS[RowState.DONE].rgb()
        column = sum(1 for y in range(image.height()) if image.pixel(4, y) == done)
        assert column == BAR_HEIGHT


class TestTheCellEditor:
    """Section 5: what the editor shows while it is open, and what it hands back."""

    def index_of(self, view: ShotListView, column: int) -> QModelIndex:
        return view.proxy.index(0, column, view.proxy.index(0, 0))

    def editor(self, view: ShotListView, column: int) -> QLineEdit:
        delegate = TwoLineDelegate(view)
        option = QStyleOptionViewItem()
        option.initFrom(view)
        widget = delegate.createEditor(view, option, self.index_of(view, column))
        assert isinstance(widget, QLineEdit)
        return widget

    def test_a_cell_edits_as_a_line_edit(self, view: ShotListView) -> None:
        assert self.editor(view, SHOT).text() == ""

    def test_an_unrecognized_in_goes_red_while_it_is_still_being_typed(self, view: ShotListView) -> None:
        editor = self.editor(view, IN)
        editor.setText("sometime tuesday")
        assert ERROR_COLOR.name() in editor.styleSheet()
        assert editor.toolTip() == "unrecognized"

    def test_and_goes_back_when_it_parses(self, view: ShotListView) -> None:
        editor = self.editor(view, IN)
        editor.setText("nope")
        editor.setText("+12")
        assert editor.styleSheet() == ""
        assert editor.toolTip() == ""

    def test_it_is_read_against_the_row_it_is_editing(self, view: ShotListView) -> None:
        """A timecode the media does hold parses; the same one is nonsense elsewhere."""
        editor = self.editor(view, IN)
        editor.setText("01:00:00:12")
        assert editor.styleSheet() == ""

    def test_a_cell_that_cannot_be_wrong_is_not_policed(self, view: ShotListView) -> None:
        editor = self.editor(view, NOTES)
        editor.setText("anything at all")
        assert editor.styleSheet() == ""

    def test_typing_starts_an_edit_without_f2(self, view: ShotListView) -> None:
        """Section 4. The trigger rather than the keystroke, because an offscreen view
        has no focus to type into."""
        assert view.editTriggers() & QAbstractItemView.EditTrigger.AnyKeyPressed


class TestTabbingBetweenCells:
    """Section 4: Tab moves between editable cells, wrapping to the next row's first."""

    def cell(self, view: ShotListView, shot: int, column: int, group: int = 0) -> QModelIndex:
        return view.proxy.index(shot, column, view.proxy.index(group, 0))

    def tab(self, view: ShotListView, forward: bool = True) -> QModelIndex:
        action = (
            QAbstractItemView.CursorAction.MoveNext
            if forward
            else QAbstractItemView.CursorAction.MovePrevious
        )
        return view.moveCursor(action, Qt.KeyboardModifier.NoModifier)

    def test_tab_reaches_the_list_at_all(self, view: ShotListView) -> None:
        """QTreeView ships with this off and QTableView ships with it on. With it off,
        Tab moves focus out of the list and `moveCursor` is never asked."""
        assert view.tabKeyNavigation()

    def test_it_steps_from_shot_to_in_rather_than_to_elem(self, view: ShotListView) -> None:
        view.setCurrentIndex(self.cell(view, 0, SHOT))
        assert self.tab(view) == self.cell(view, 0, IN)

    def test_it_steps_over_the_columns_nobody_can_edit(self, view: ShotListView) -> None:
        view.setCurrentIndex(self.cell(view, 0, OUT))
        assert self.tab(view) == self.cell(view, 0, NOTES)

    def test_the_end_of_a_row_wraps_to_the_next_row_s_first_cell(self, view: ShotListView) -> None:
        view.setCurrentIndex(self.cell(view, 0, NOTES))
        assert self.tab(view) == self.cell(view, 1, SHOT)

    def test_the_end_of_a_turnover_wraps_into_the_next_one(self, view: ShotListView) -> None:
        view.setCurrentIndex(self.cell(view, 1, NOTES))
        assert self.tab(view) == self.cell(view, 0, SHOT, group=1)

    def test_the_end_of_the_list_wraps_round_to_the_start(self, view: ShotListView) -> None:
        view.setCurrentIndex(self.cell(view, 0, NOTES, group=1))
        assert self.tab(view) == self.cell(view, 0, SHOT)

    def test_shift_tab_goes_back(self, view: ShotListView) -> None:
        view.setCurrentIndex(self.cell(view, 0, IN))
        assert self.tab(view, forward=False) == self.cell(view, 0, SHOT)

    def test_it_only_offers_what_the_filter_is_showing(self, view: ShotListView) -> None:
        """A hidden row is not one Tab can put the cursor into."""
        view.filter_by("MELT0002")
        view.setCurrentIndex(self.cell(view, 0, NOTES))
        assert self.tab(view) == self.cell(view, 0, SHOT)

    def test_from_a_turnover_header_it_starts_at_the_first_editable_cell(self, view: ShotListView) -> None:
        view.setCurrentIndex(view.proxy.index(0, 0))
        assert self.tab(view) == self.cell(view, 0, SHOT)

    def test_an_empty_list_leaves_qt_to_it(self, qt_app: QApplication) -> None:
        empty = ShotListView(ShotListModel())
        assert not self.tab(empty).isValid()

    def test_from_a_cell_nobody_edits_it_goes_on_along_that_row(self, view: ShotListView) -> None:
        """Review, 2026-11-11 (E7): from Source or the status dot it jumped to row 0's Shot
        and scrolled to the top."""
        view.setCurrentIndex(self.cell(view, 1, SOURCE))
        assert self.tab(view) == self.cell(view, 1, IN)
        view.setCurrentIndex(self.cell(view, 0, STATUS, group=1))
        assert self.tab(view) == self.cell(view, 0, SHOT, group=1)

    def test_it_skips_to_the_next_editable_cell_in_that_row(self, view: ShotListView) -> None:
        view.setCurrentIndex(self.cell(view, 1, PROGRESS))
        assert self.tab(view) == self.cell(view, 1, NOTES)

    def test_shift_tab_from_a_cell_nobody_edits_goes_back_along_that_row(self, view: ShotListView) -> None:
        view.setCurrentIndex(self.cell(view, 1, SOURCE))
        assert self.tab(view, forward=False) == self.cell(view, 1, SHOT)
        view.setCurrentIndex(self.cell(view, 1, STATUS))
        assert self.tab(view, forward=False) == self.cell(view, 0, NOTES)


class TestSkippingFromTheList:
    """Ctrl+K. The prompt is the view's, because a dialog cannot live in a model."""

    def first_row(self, view: ShotListView) -> None:
        view.setCurrentIndex(view.proxy.index(0, SHOT, view.proxy.index(0, 0)))

    def test_it_asks_for_a_reason_and_records_it(self, view: ShotListView) -> None:
        view.ask_skip_reason = lambda row: "reshoot on friday"  # type: ignore[method-assign]
        self.first_row(view)
        view.toggle_skip()
        skipped = view.shot_model.batch.rows[0]
        assert skipped.skipped and skipped.skip_reason == "reshoot on friday"

    def test_escape_at_the_prompt_cancels_the_skip(self, view: ShotListView) -> None:
        view.ask_skip_reason = lambda row: None  # type: ignore[method-assign]
        self.first_row(view)
        view.toggle_skip()
        assert not view.shot_model.batch.rows[0].skipped

    def test_toggling_back_on_does_not_ask_again(self, view: ShotListView) -> None:
        asked: list[object] = []

        def ask(row: object) -> str:
            asked.append(row)
            return "reshoot"

        view.ask_skip_reason = ask  # type: ignore[method-assign]
        self.first_row(view)
        view.toggle_skip()
        view.toggle_skip()
        view.toggle_skip()
        assert len(asked) == 1
        assert view.shot_model.batch.rows[0].skipped

    def test_a_turnover_header_is_not_a_row_to_skip(self, view: ShotListView) -> None:
        view.ask_skip_reason = lambda row: "reshoot"  # type: ignore[method-assign]
        view.setCurrentIndex(view.proxy.index(0, 0))
        view.toggle_skip()
        assert not any(shot.skipped for shot in view.shot_model.batch.rows)

    def skip_entry(self, view: ShotListView) -> QAction:
        menu = view.menu_for(view.proxy.index(0, SHOT, view.proxy.index(0, 0)))
        assert menu is not None
        return next(a for a in menu.actions() if a.text() in (SKIP_TEXT, UNSKIP_TEXT))

    def test_the_right_click_menu_skips_and_unskips_the_shot_under_it(self, view: ShotListView) -> None:
        """User, 2026-10-12: "Please add a right click exclude for list items"."""
        view.ask_skip_reason = lambda row: "not in the cut"  # type: ignore[method-assign]
        entry = self.skip_entry(view)
        assert entry.text() == SKIP_TEXT
        entry.trigger()
        shot = view.shot_model.batch.rows[0]
        assert shot.skipped and shot.skip_reason == "not in the cut"
        entry = self.skip_entry(view)
        assert entry.text() == UNSKIP_TEXT
        entry.trigger()
        assert not shot.skipped

    def test_the_right_click_skip_is_greyed_while_locked(self, view: ShotListView) -> None:
        view.shot_model.set_locked(True)
        assert not self.skip_entry(view).isEnabled()


class TestSkippingATurnover:
    """User, 2026-10-12: "turnover headings should have a right click to skip entire turnover"."""

    def entry(self, view: ShotListView) -> QAction:
        menu = view.menu_for(view.proxy.index(0, 0))
        assert menu is not None
        return next(a for a in menu.actions() if a.text() in (SKIP_TURNOVER_TEXT, UNSKIP_TURNOVER_TEXT))

    def test_it_skips_every_shot_in_the_turnover_and_no_other(self, view: ShotListView) -> None:
        asked: list[object] = []

        def ask(turnover: object) -> str:
            asked.append(turnover)
            return "late"

        view.ask_turnover_skip_reason = ask  # type: ignore[method-assign]
        self.entry(view).trigger()
        first, second, other = view.shot_model.batch.rows
        assert len(asked) == 1
        assert first.skipped and second.skipped and first.skip_reason == second.skip_reason == "late"
        assert not other.skipped

    def test_a_shot_already_skipped_keeps_its_own_reason(self, view: ShotListView) -> None:
        first = view.shot_model.batch.rows[0]
        first.skipped, first.skip_reason = True, "reshoot"
        view.ask_turnover_skip_reason = lambda turnover: "late"  # type: ignore[method-assign]
        self.entry(view).trigger()
        assert first.skip_reason == "reshoot"
        assert view.shot_model.batch.rows[1].skip_reason == "late"

    def test_an_unskipped_shot_keeps_the_reason_it_was_given_before(self, view: ShotListView) -> None:
        """Review, 2026-11-11 (E10): the turnover's reason overwrote a kept one."""
        first = view.shot_model.batch.rows[0]
        first.skip_reason = "reshoot"
        view.ask_turnover_skip_reason = lambda turnover: "late"  # type: ignore[method-assign]
        self.entry(view).trigger()
        assert first.skipped and first.skip_reason == "reshoot"
        assert view.shot_model.batch.rows[1].skip_reason == "late"

    def test_escape_skips_nothing(self, view: ShotListView) -> None:
        view.ask_turnover_skip_reason = lambda turnover: None  # type: ignore[method-assign]
        self.entry(view).trigger()
        assert not any(shot.skipped for shot in view.shot_model.batch.rows)

    def test_once_every_shot_is_skipped_it_unskips_them_all(self, view: ShotListView) -> None:
        view.ask_turnover_skip_reason = lambda turnover: "late"  # type: ignore[method-assign]
        self.entry(view).trigger()
        entry = self.entry(view)
        assert entry.text() == UNSKIP_TURNOVER_TEXT
        entry.trigger()
        assert not any(shot.skipped for shot in view.shot_model.batch.rows)

    def test_it_is_greyed_while_locked(self, view: ShotListView) -> None:
        view.shot_model.set_locked(True)
        assert not self.entry(view).isEnabled()


@pytest.fixture
def tall(qt_app: QApplication) -> Iterator[ShotListView]:
    """A list with more rows and columns than it can show, on screen.

    Scroll ranges, geometry and fonts are what Qt only works out for a view that has
    been shown and had its events delivered, and the frozen overlay is about all three.
    """
    model = ShotListModel()
    model.set_batch(batch(*[row(f"MELT{shot:04d}_pl01") for shot in range(1, 30)], turnovers=[turnover()]))
    view = ShotListView(model)
    view.resize(500, 200)
    view.show()
    qt_app.processEvents()
    yield view
    view.close()


class TestTheFrozenColumns:
    """M5.9, UI_SPEC section 2: Status, Shot and Elem stay while the rest scrolls.

    What can be asserted about an overlay drawn to nothing is that it shows the same
    rows as the view under it, covers the columns it claims to, and moves with it.
    Whether it looks like one list is a person's job on a Mac (docs/MAC_SESSION.md).
    """

    def test_it_shows_the_columns_section_2_freezes(self, view: ShotListView) -> None:
        assert [view.frozen.isColumnHidden(column) for column in range(FROZEN_COLUMNS)] == [
            False,
            False,
            False,
        ]

    def test_and_hides_every_column_that_scrolls(self, view: ShotListView) -> None:
        hidden = [view.frozen.isColumnHidden(column) for column in range(FROZEN_COLUMNS, NOTES + 1)]
        assert all(hidden)

    def test_it_is_the_same_rows_through_the_same_filter(self, view: ShotListView) -> None:
        """One model between the two views is what stops them disagreeing about a row."""
        assert view.frozen.model() is view.proxy

    def test_and_the_same_selection(self, view: ShotListView) -> None:
        assert view.frozen.selectionModel() is view.selectionModel()

    def test_it_covers_exactly_the_three_columns(self, tall: ShotListView) -> None:
        expected = sum(tall.columnWidth(column) for column in range(FROZEN_COLUMNS))
        assert tall.frozen.width() == expected

    def test_it_covers_the_header_as_well_as_the_rows(self, tall: ShotListView) -> None:
        """The titles have to stay above the columns they name."""
        assert tall.frozen.height() == tall.viewport().height() + tall.header().height()

    def test_the_rows_line_up(self, tall: ShotListView) -> None:
        """Two views of a row at two heights is a list that reads as torn in half."""
        cell = tall.proxy.index(0, SHOT, tall.proxy.index(0, 0))
        assert tall.frozen.rowHeight(cell) == tall.rowHeight(cell)

    def test_widening_a_column_widens_the_overlay_with_it(self, tall: ShotListView) -> None:
        tall.header().resizeSection(SHOT, 300)
        assert tall.frozen.columnWidth(SHOT) == 300
        assert tall.frozen.width() == sum(tall.columnWidth(column) for column in range(FROZEN_COLUMNS))

    def test_widening_it_on_the_overlay_widens_the_list(self, tall: ShotListView) -> None:
        """Either header can be the one the mouse is on, so both are wired."""
        tall.frozen.header().resizeSection(SHOT, 300)
        assert tall.columnWidth(SHOT) == 300

    def test_a_column_that_scrolls_leaves_the_overlay_alone(self, tall: ShotListView) -> None:
        before = tall.frozen.width()
        tall.header().resizeSection(NOTES, 400)
        assert tall.frozen.width() == before

    def test_scrolling_the_list_scrolls_the_overlay(self, tall: ShotListView) -> None:
        tall.verticalScrollBar().setValue(40)
        assert tall.frozen.verticalScrollBar().value() == 40

    def test_scrolling_the_overlay_scrolls_the_list(self, tall: ShotListView) -> None:
        """The wheel over the left three columns is over the overlay, not the list."""
        tall.frozen.verticalScrollBar().setValue(25)
        assert tall.verticalScrollBar().value() == 25

    def test_collapsing_a_turnover_collapses_it_in_both(self, view: ShotListView) -> None:
        group = view.proxy.index(0, 0)
        view.collapse(group)
        assert not view.frozen.isExpanded(group)

    def test_and_expanding_it_on_the_overlay_opens_the_list(self, view: ShotListView) -> None:
        group = view.proxy.index(0, 0)
        view.collapse(group)
        view.frozen.expand(group)
        assert view.isExpanded(group)

    def test_a_group_header_spans_the_overlay_too(self, view: ShotListView) -> None:
        assert view.frozen.isFirstColumnSpanned(0, QModelIndex())

    def test_filtering_leaves_the_overlay_spanned_and_open(self, view: ShotListView) -> None:
        """The spans and the expansion are per view, so a filter has to redo both."""
        view.filter_by("BRIK")
        assert view.frozen.isFirstColumnSpanned(0, QModelIndex())
        assert view.frozen.isExpanded(view.proxy.index(0, 0))


class TestEditingAcrossTheSeam:
    """A cell is edited in whichever of the two views is the one that can be seen."""

    def cell(self, view: ShotListView, column: int) -> QModelIndex:
        return view.proxy.index(0, column, view.proxy.index(0, 0))

    def editors(self, view: QAbstractItemView) -> list[QLineEdit]:
        return view.viewport().findChildren(QLineEdit)

    def open_editor(self, view: QAbstractItemView, cell: QModelIndex) -> bool:
        """What a double click or a typed character asks the view for.

        `AllEditTriggers` rather than a synthetic mouse event, because what is under
        test is where the editor opens and not what opens it.
        """
        return view.edit(cell, QAbstractItemView.EditTrigger.AllEditTriggers, QEvent(QEvent.Type.None_))

    def test_a_frozen_cell_opens_its_editor_in_the_overlay(self, view: ShotListView) -> None:
        """The list's own copy of Shot is underneath the overlay: an editor opened
        there is one the editor cannot see or type into."""
        self.open_editor(view, self.cell(view, SHOT))
        assert len(self.editors(view.frozen)) == 1
        assert self.editors(view) == []

    def test_a_scrolling_cell_asked_of_the_overlay_opens_in_the_list(self, view: ShotListView) -> None:
        """Tab out of a Shot editor asks the overlay to edit In, which it hides."""
        self.open_editor(view.frozen, self.cell(view, IN))
        assert len(self.editors(view)) == 1
        assert self.editors(view.frozen) == []

    def test_tab_in_the_overlay_is_the_list_s_own_step(self, view: ShotListView) -> None:
        """One rule for Tab, in `ShotListView.moveCursor`, not two that could drift."""
        view.setCurrentIndex(self.cell(view, SHOT))
        stepped = view.frozen.moveCursor(
            QAbstractItemView.CursorAction.MoveNext, Qt.KeyboardModifier.NoModifier
        )
        assert stepped == self.cell(view, IN)

    def test_tab_out_of_a_shot_editor_opens_the_next_one_in_the_list(self, tall: ShotListView) -> None:
        """The whole seam in one move: the edit is committed by the overlay and the
        next editor opens in the view on the other side of it."""
        shot = tall.proxy.index(0, SHOT, tall.proxy.index(0, 0))
        tall.setCurrentIndex(shot)
        self.open_editor(tall, shot)
        editor = self.editors(tall.frozen)[0]
        editor.setText("MELT0099")
        QApplication.sendEvent(
            editor, QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Tab, Qt.KeyboardModifier.NoModifier)
        )
        assert tall.shot_model.batch.rows[0].shot_code == "MELT0099"
        assert tall.currentIndex().column() == IN
        assert len(self.editors(tall)) == 1

    def test_tabbing_through_a_delivered_shot_s_code_leaves_it_delivered(self, qt_app: QApplication) -> None:
        """Review, 2026-11-08, as the editor does it: an editor opens on Shot and Tab
        commits it untouched. That used to pin the code as an override and send the shot
        back for the next Run, so a trim pass with Tab re-rendered every shot it crossed."""
        model = ShotListModel()
        model.set_batch(batch(delivered(row("MELT0001_pl01")), turnovers=[turnover()]))
        view = ShotListView(model)
        view.resize(500, 200)
        view.show()
        qt_app.processEvents()
        try:
            shot = view.proxy.index(0, SHOT, view.proxy.index(0, 0))
            view.setCurrentIndex(shot)
            self.open_editor(view, shot)
            editor = self.editors(view.frozen)[0]
            assert editor.text() == "MELT0001"
            QApplication.sendEvent(
                editor, QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Tab, Qt.KeyboardModifier.NoModifier)
            )
            assert view.currentIndex().column() == IN, "the Tab did go through"
            shot_row = model.batch.rows[0]
            assert shot_row.shot_code_override is None
            assert not shot_row.rerun
        finally:
            view.close()

    def test_and_shift_tab_comes_back_into_the_overlay(self, tall: ShotListView) -> None:
        in_cell = tall.proxy.index(0, IN, tall.proxy.index(0, 0))
        tall.setCurrentIndex(in_cell)
        self.open_editor(tall, in_cell)
        editor = self.editors(tall)[0]
        QApplication.sendEvent(
            editor,
            QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Backtab, Qt.KeyboardModifier.ShiftModifier),
        )
        assert tall.currentIndex().column() == SHOT
        assert len(self.editors(tall.frozen)) == 1


class TestScrollingToAFrozenCell:
    def test_it_does_not_drag_the_list_back_to_the_left(self, tall: ShotListView) -> None:
        """Qt's answer to "show me this Shot cell" is to scroll to the left edge, which
        throws away the position the editor was reading at to reveal a cell that the
        overlay was showing all along."""
        tall.horizontalScrollBar().setValue(tall.horizontalScrollBar().maximum())
        kept = tall.horizontalScrollBar().value()
        assert kept > 0
        tall.scrollTo(tall.proxy.index(20, SHOT, tall.proxy.index(0, 0)))
        assert tall.horizontalScrollBar().value() == kept

    def test_it_still_scrolls_down_to_the_row(self, tall: ShotListView) -> None:
        tall.scrollTo(tall.proxy.index(25, SHOT, tall.proxy.index(0, 0)))
        assert tall.verticalScrollBar().value() > 0

    def test_a_cell_that_scrolls_is_scrolled_to_as_usual(self, tall: ShotListView) -> None:
        tall.horizontalScrollBar().setValue(0)
        tall.scrollTo(tall.proxy.index(0, NOTES, tall.proxy.index(0, 0)))
        assert tall.horizontalScrollBar().value() > 0


class TestTheTurnoverLine:
    """The group header sentence is drawn by both views, so it must not move in one.

    Section 2's header spans the width, which means the list draws it from wherever the
    first column has scrolled to while the overlay draws it from the left edge. Pinned,
    the two copies land on each other and the sentence reads once.
    """

    def painted(self, view: ShotListView, scrolled: int = 0, width: int = 600) -> QImage:
        """The group header row as the delegate draws it, at a scroll and a width.

        The width is the row's rectangle rather than the image's: the overlay spans
        only its three columns and the list spans the whole of a much wider row, and
        what that difference does to the sentence is the thing being asked about.
        """
        option = QStyleOptionViewItem()
        option.initFrom(view)
        option.widget = view
        option.rect = QRect(-scrolled, 0, width + scrolled, 40)
        pixmap = QPixmap(600, 40)
        pixmap.fill(Qt.GlobalColor.black)
        painter = QPainter(pixmap)
        TwoLineDelegate(view).paint(painter, option, view.proxy.index(0, 0))
        painter.end()
        return pixmap.toImage()

    def test_the_sentence_lands_in_the_same_place_however_far_the_list_has_scrolled(
        self, tall: ShotListView
    ) -> None:
        still = self.painted(tall)
        tall.horizontalScrollBar().setValue(180)
        assert self.painted(tall, scrolled=180) == still

    def test_the_overlay_draws_the_same_sentence_and_does_not_elide_it(self, tall: ShotListView) -> None:
        """An ellipsis at the overlay's edge would land in the middle of a line the
        list is still drawing the rest of, and read as two sentences."""
        frozen_width = sum(tall.columnWidth(c) for c in range(FROZEN_COLUMNS))
        seam = QRect(0, 0, frozen_width, 40)
        assert self.painted(tall, width=frozen_width).copy(seam) == self.painted(tall, width=900).copy(seam)

    def test_it_is_drawn_at_all(self, tall: ShotListView) -> None:
        """An identical pair of blank images would pass either test above."""
        blank = QPixmap(600, 40)
        blank.fill(Qt.GlobalColor.black)
        assert self.painted(tall) != blank.toImage()


class TestTheStatusDotHasRoomToBeDrawn:
    """UI_SPEC section 3's dot, and the reason it was invisible until 2026-09-13.

    `QTreeView` takes the indentation out of the **first column**, not out of the row,
    and a shot row sits two indents in: one for its turnover's branch arrow and one for
    itself. With the status column at 30 pixels and the indent at 20, the cell came back
    with a **negative width** and Qt drew nothing at all - no dot on any shot row, in
    any state, and nothing to click for section 3's "clicking the dot focuses the Issues
    dock" either. Every test that asked the *model* for the decoration got a pixmap, so
    the suite was green and the feature was not there.

    Asserted against the view's own geometry rather than against a picture: the numbers
    are what the fix is made of, and whether nine pixels reads at 2x Retina is still a
    person's job (docs/MAC_SESSION.md).
    """

    def status_rect(self, view: ShotListView, shot: int = 0) -> QRect:
        parent = view.proxy.index(0, 0)
        return view.visualRect(view.proxy.index(shot, STATUS, parent))

    def test_a_shot_rows_status_cell_is_wider_than_the_dot(self, tall: ShotListView) -> None:
        assert self.status_rect(tall).width() >= DOT_SIZE

    def test_the_frozen_overlay_draws_it_in_the_same_place(self, tall: ShotListView) -> None:
        """The overlay is what is actually on top of the first three columns, so it is
        the one that has to have the room. They share a model and column widths, so a
        difference here means the two have drifted apart."""
        parent = tall.proxy.index(0, 0)
        index = tall.proxy.index(0, STATUS, parent)
        assert tall.frozen.visualRect(index) == tall.visualRect(index)

    def test_the_width_is_derived_from_the_indentation_the_view_is_set_to(self, tall: ShotListView) -> None:
        """The derivation only holds while the view really uses `INDENT`. Qt's default
        is the style's to choose, so a Mac that indented further would take the cell's
        width away again."""
        assert tall.indentation() == tall.frozen.indentation() == INDENT
        assert COLUMNS[STATUS].width >= INDENT * 2 + DOT_SIZE


class TestTheSearchBoxTakesTextAsTyped:
    """Review, 2026-11-08: `setFilterFixedString` stores a regex-escaped pattern and the
    filter compared the pattern as plain text, so "A001.C" looked for "A001\\.C" and a
    search with ".", "-" or a space never matched anything."""

    @pytest.mark.parametrize("typed", ["A001.C", "C003-take", "take 2"])
    def test_punctuation_and_spaces_match(self, qt_app: QApplication, typed: str) -> None:
        model = ShotListModel()
        model.set_batch(batch(row("A001.C003-take 2"), turnovers=[turnover()]))
        view = ShotListView(model)
        view.filter_by(typed)
        assert shown(view) == ["A001.C003-take 2"]


class TestArrowsMoveBetweenShots:
    """Section 4: "Arrow Up/Down: move between shot rows (skips group headers)". Review,
    2026-11-08: they landed on turnover headings and stringout lines."""

    def press(self, view: ShotListView, key: Qt.Key) -> None:
        view.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, key, Qt.KeyboardModifier.NoModifier))

    def at(self, view: ShotListView, group: int, shot: int, column: int = IN) -> QModelIndex:
        return view.proxy.index(shot, column, view.proxy.index(group, 0))

    def current_shot(self, view: ShotListView) -> str:
        current = view.currentIndex()
        return str(current.siblingAtColumn(SHOT).data(Qt.ItemDataRole.DisplayRole))

    def test_down_from_a_turnover_s_last_shot_lands_on_the_next_turnover_s_first(
        self, view: ShotListView
    ) -> None:
        view.setCurrentIndex(self.at(view, 0, 1))
        self.press(view, Qt.Key.Key_Down)
        assert self.current_shot(view) == "BRIK0007"
        assert view.currentIndex().column() == IN

    def test_up_skips_the_heading_and_the_stringout_line_too(self, view: ShotListView) -> None:
        view.setCurrentIndex(self.at(view, 1, 0))
        self.press(view, Qt.Key.Key_Up)
        assert self.current_shot(view) == "MELT0002"

    def test_up_from_the_first_shot_stays_put(self, view: ShotListView) -> None:
        first = self.at(view, 0, 0)
        view.setCurrentIndex(first)
        self.press(view, Qt.Key.Key_Up)
        assert view.currentIndex() == first

    def test_down_from_the_last_shot_stays_put(self, view: ShotListView) -> None:
        last = self.at(view, 1, 0)
        view.setCurrentIndex(last)
        self.press(view, Qt.Key.Key_Down)
        assert view.currentIndex() == last

    def test_down_from_a_heading_lands_on_its_first_shot(self, view: ShotListView) -> None:
        view.setCurrentIndex(view.proxy.index(1, 0))
        self.press(view, Qt.Key.Key_Down)
        assert self.current_shot(view) == "BRIK0007"


class TestClickingTheStatusDot:
    """Section 3: "Clicking the dot focuses the Issues dock on that row". Review,
    2026-11-08: nothing was wired to it."""

    def click(self, view: ShotListView, index: QModelIndex) -> None:
        QTest.mouseClick(
            view.frozen.viewport(), Qt.MouseButton.LeftButton, pos=view.frozen.visualRect(index).center()
        )

    def test_a_shot_s_dot_asks_for_that_shot(self, tall: ShotListView) -> None:
        asked: list[object] = []
        tall.status_clicked.connect(asked.append)
        self.click(tall, tall.proxy.index(1, STATUS, tall.proxy.index(0, 0)))
        assert asked == [tall.shot_model.batch.rows[1]]

    def test_the_shot_cell_asks_for_nothing(self, tall: ShotListView) -> None:
        asked: list[object] = []
        tall.status_clicked.connect(asked.append)
        self.click(tall, tall.proxy.index(1, SHOT, tall.proxy.index(0, 0)))
        assert asked == []

    def test_a_heading_asks_for_nothing(self, tall: ShotListView) -> None:
        asked: list[object] = []
        tall.status_clicked.connect(asked.append)
        self.click(tall, tall.proxy.index(0, 0))
        assert asked == []


def test_a_column_cannot_be_dragged_under_the_frozen_overlay(view: ShotListView) -> None:
    """Review, 2026-11-11 (E9): a dragged section left the overlay over the wrong columns."""
    assert not view.header().sectionsMovable()
