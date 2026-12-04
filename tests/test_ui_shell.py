"""The main window shell. `ui/app.py` and `ui/main_window.py`, M5.1.

Every test here runs on the offscreen platform, which is what lets the UI be checked on
both CI runners and on a machine with no display. What is asserted is what the window
is made of and what it remembers, not how it looks: a screenshot test would pin the
theme, and the theme is the one part of this a person has to judge (docs/MAC_SESSION.md).
"""

from __future__ import annotations

import csv
import logging
import os
import sys
import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path

import pytest
from PySide6.QtCore import QMimeData, QModelIndex, QPoint, QPointF, Qt, QThread, QUrl
from PySide6.QtGui import QAction, QDragEnterEvent, QDropEvent, QKeySequence, QPalette
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QDockWidget,
    QLabel,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QWidget,
)

from proingest import __version__
from proingest.core import batchfile, expiry, logsetup, naming, planner, qc, scan, stringout
from proingest.core import settings as core_settings
from proingest.core.models import DEFAULT_BATCH_NAME, Batch, Deliverable, QCResult, Turnover
from proingest.core.planner import DeliverableJob
from proingest.core.render import Progress
from proingest.ui import app as ui_app
from proingest.ui import background as ui_background
from proingest.ui import deliverables, paths
from proingest.ui.background import Background, Inline
from proingest.ui.batch_bar import NO_DELIVERY_ROOT
from proingest.ui.handover_view import LOADING
from proingest.ui.log_view import SAVE_TEXT
from proingest.ui.main_window import (
    BOTTOM_TABS,
    EMPTY_STATE_TEXT,
    FIXIT_TEXT,
    NO_ROWS_TEXT,
    NO_TURNOVERS_TEXT,
    MainWindow,
    unsaved_question,
)
from proingest.ui.metadata import MIXED, NO_SELECTION, as_text
from proingest.ui.run_controller import (
    BUILDING_STRINGOUT,
    CHECKING_BATCH,
    MUST_FIX_TITLE,
    NOTHING_TO_RENDER,
    STOPPING_STRINGOUT,
    STRINGOUT_STOPPED,
    WRITING_REPORTS,
    turnovers_written,
)
from proingest.ui.run_strip import LINK_COLOR, RunStrip
from proingest.ui.runner import RENDERING
from proingest.ui.settings_dialog import SettingsDialog
from proingest.ui.shot_list import CANCEL_RERUN_TEXT, RELOCATE_TEXT, RESCAN_TEXT, SKIP_TEXT, STRINGOUT_TEXT
from proingest.ui.shot_model import IN, NOTES, PROGRESS, SHOT, DisplayMode, RowState
from tests.fixtures import media as media_fixtures
from tests.fixtures.batches import (
    batch,
    delivered,
    fail,
    ingested,
    media,
    row,
    turnover,
    warn,
)
from tests.fixtures.names import identity_of
from tests.test_handover import handover_folder
from tests.test_runner import pump_until


class DrivenWindow(MainWindow):
    """A window whose dialogs are answered rather than opened.

    **Every modal the window can open is overridden here rather than per test**, and
    each defaults to the answer that changes nothing. An offscreen modal is a hung suite
    rather than a failed assertion, so a test that forgets to stub one would not fail,
    it would stop - which is exactly what happened to this file the first time a batch
    was opened whose delivery root did not exist.
    """

    def __init__(self, settings_path: Path) -> None:
        super().__init__(settings_path)
        self.problems: list[tuple[str, str]] = []
        self.expired_said: list[str] = []
        self.folder_answer: Path | None = None
        self.folders_asked: list[str] = []
        self.open_answer: Path | None = None
        self.save_answer: Path | None = None
        self.save_asked: list[str] = []
        self.log_answer: Path | None = None
        self.unsaved_answer = QMessageBox.StandardButton.Discard
        self.opened_folders: list[Path] = []
        self.opened_pages: list[Path] = []
        self.settings_answer = QDialog.DialogCode.Rejected
        self.settings_edit: Callable[[SettingsDialog], None] = lambda dialog: None
        """What a person does on the Settings page before pressing Apply. The default
        changes nothing, so a test that only wanted the page open gets a Cancel."""

        # The run's disk steps answer straight away, so a test reads the result on the
        # next line; `tests/test_background.py` is where the thread itself is tested.
        self.run.background = Inline(self.run)
        self.disk = Inline(self)
        self.handover_reader = Inline(self)

    def settings_dialog(self) -> SettingsDialog:
        dialog = super().settings_dialog()
        self.settings_edit(dialog)
        dialog.exec = lambda: int(self.settings_answer)  # type: ignore[method-assign]
        return dialog

    def report_problem(self, title: str, text: str) -> None:
        self.problems.append((title, text))

    def report_expired(self, text: str) -> None:
        self.expired_said.append(text)

    def ask_folder(self, title: str, start: Path | None) -> Path | None:
        self.folders_asked.append(title)
        return self.folder_answer

    def ask_open_path(self) -> Path | None:
        return self.open_answer

    def ask_save_path(self, suggested_name: str) -> Path | None:
        self.save_asked.append(suggested_name)
        return self.save_answer

    def ask_log_path(self, suggested: str) -> Path | None:
        return self.log_answer

    def ask_unsaved(self) -> QMessageBox.StandardButton:
        return self.unsaved_answer

    def open_folder(self, folder: Path) -> None:
        self.opened_folders.append(folder)

    def open_in_browser(self, path: Path) -> None:
        self.opened_pages.append(path)


@pytest.fixture
def window(qt_app: QApplication, tmp_path: Path) -> Iterator[DrivenWindow]:
    """A window whose settings file is a temporary one, never the user's own.

    Detached from the root logger afterwards: every window installs a handler there,
    and one left behind per test means every later log line is formatted into all of them.
    """
    built = DrivenWindow(tmp_path / "settings.json")
    yield built
    built.log_view.detach()


REMEMBERED_SIZE = (640, 480)
"""Smaller than any screen this runs on. `restoreGeometry` clamps to the screen, and the
offscreen platform's is 800 by 800, so a larger size here would test the clamp instead."""


def actions(window: DrivenWindow) -> dict[str, QAction]:
    return {action.text(): action for action in window.findChildren(QAction)}


class TestTheApplication:
    def test_a_worker_left_running_ends_the_process_without_the_teardown(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Review, 2026-11-08 (E2): the interpreter's teardown destroys a running thread and
        Qt aborts the process, so a close over a hung mount ends it before that."""
        exits: list[int] = []
        monkeypatch.setattr(ui_background, "still_running", lambda: True)
        monkeypatch.setattr(logging, "shutdown", lambda: None)
        monkeypatch.setattr(os, "_exit", exits.append)
        ui_app.leave(3)
        assert exits == [3]

    def test_with_nothing_left_running_it_returns_the_code(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(ui_background, "still_running", lambda: False)
        assert ui_app.leave(3) == 3

    def test_its_name_is_set_because_the_data_folder_is_built_from_it(self, qt_app: QApplication) -> None:
        assert qt_app.applicationName() == paths.APPLICATION_NAME

    def test_the_organisation_name_is_left_unset(self, qt_app: QApplication) -> None:
        """Qt appends organisation and application both, and PACKAGING.md wants one level.

        Setting both gives `Application Support/ProIngest/ProIngest`, which is not where
        the packaging document says the settings file is, and nothing would notice until
        somebody went looking for it on a real Mac.
        """
        assert qt_app.organizationName() == ""

    def test_the_app_data_folder_is_named_once(self, qt_app: QApplication) -> None:
        assert paths.app_data_dir().name == paths.APPLICATION_NAME
        assert paths.app_data_dir().parent.name != paths.APPLICATION_NAME

    def test_the_settings_path_lands_under_the_app_data_folder(self, qt_app: QApplication) -> None:
        """Qt is asked where that is; nothing here builds the path (UI_SPEC section 11)."""
        assert paths.settings_path().parent == paths.app_data_dir()
        assert paths.settings_path().name == core_settings.SETTINGS_FILENAME

    def test_the_log_folder_is_named_after_the_app_on_every_platform(self, qt_app: QApplication) -> None:
        """macOS puts it under `~/Library/Logs`; nowhere else has such a place."""
        assert paths.log_dir().name in (paths.APPLICATION_NAME, "logs")
        assert "~" not in str(paths.log_dir())

    @pytest.mark.skipif(sys.platform != "win32", reason="what Qt answers on Windows")
    def test_on_windows_everything_is_in_the_roaming_app_data_folder(self, qt_app: QApplication) -> None:
        """PACKAGING.md says `%APPDATA%\\ProIngest`; only the Windows runner can ask Qt."""
        assert paths.app_data_dir().parent.name == "Roaming"
        assert paths.log_dir() == paths.app_data_dir() / "logs"

    def test_the_mac_log_folder_is_derived_rather_than_written_out(
        self, qt_app: QApplication, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """CLAUDE.md forbids a hardcoded platform path, and PACKAGING.md names this one.

        Asserted here rather than left to a Mac session, because the branch is the whole
        of the decision and neither runner exercises both halves of it.
        """
        monkeypatch.setattr(sys, "platform", paths.MACOS_LOGS)
        folder = paths.log_dir()
        assert folder.name == paths.APPLICATION_NAME
        assert folder.parent.name == "Logs"

    def test_the_models_folder_is_in_the_app_data_folder(self, qt_app: QApplication) -> None:
        assert paths.models_dir() == paths.app_data_dir() / paths.MODELS_FOLDER

    def test_install_source_is_looked_for_past_the_user_s_own_folder(
        self, qt_app: QApplication, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The pkg writes it as root, so never into the user's folder; only macOS has a pkg."""
        assert paths.install_source_files() == [] or sys.platform == paths.MACOS_LOGS
        monkeypatch.setattr(sys, "platform", paths.MACOS_LOGS)
        files = paths.install_source_files()
        assert all(f.name == paths.INSTALL_SOURCE for f in files)
        assert paths.app_data_dir() / paths.INSTALL_SOURCE not in files

    def test_the_theme_is_loaded_and_is_not_empty(self) -> None:
        assert "QMainWindow" in ui_app.theme()

    def test_a_missing_theme_does_not_stop_the_app(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """A cosmetic file left out of a bundle must not be the reason the tool will not start."""
        monkeypatch.setattr(ui_app, "THEME_FILE", Path("/nowhere/theme.qss"))
        assert ui_app.theme() == ""

    def test_the_palette_is_the_theme_s(self) -> None:
        """Polish, 2026-11-11: what the stylesheet does not reach (a dialog Qt builds, a
        spin box's arrows, scroll bars) takes the theme's colors, not a Mac's light mode."""
        palette = ui_app.dark_palette()
        assert palette.color(QPalette.ColorRole.Window).name() == "#0e0f12"
        assert palette.color(QPalette.ColorRole.ToolTipBase).name() == "#1b1e23"
        disabled = palette.color(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText)
        assert disabled.name() == ui_app.DISABLED_TEXT

    def test_a_second_copy_finds_the_first_one_running(self, tmp_path: Path) -> None:
        """Windows starts a second ProIngest on a second double click, and two would
        write one settings file. The lock is what makes the second one stop."""
        first = ui_app.claim_instance(tmp_path / "ProIngest")
        assert first is not None
        assert ui_app.claim_instance(tmp_path / "ProIngest") is None
        first.unlock()
        again = ui_app.claim_instance(tmp_path / "ProIngest")
        assert again is not None
        again.unlock()


class TestTheVersionIsAlwaysInView:
    """User, 2026-09-29: the version visible on the main window, whatever else has happened."""

    def test_it_is_in_the_window_title(self, window: DrivenWindow) -> None:
        assert window.windowTitle() == f"ProIngest {__version__}"

    def test_it_stays_on_the_status_bar_after_other_messages(self, window: DrivenWindow) -> None:
        window.statusBar().showMessage("Scanning turnover097...")
        label = window.statusBar().findChild(QLabel, "status_version")
        assert label is not None and label.text() == f"ProIngest {__version__}"
        assert not label.isHidden()


def released_days_ago(days: int) -> expiry.Expiry:
    return expiry.Expiry(date.today() - timedelta(days=days))


class TestTheFixitReport:
    """User, 2026-10-06: a link above the Details dock that opens the report in the browser."""

    def test_the_link_sits_between_the_list_and_the_dock(self, window: DrivenWindow) -> None:
        assert FIXIT_TEXT in window.fixit_link.text()
        assert not window.fixit_link.isEnabled(), "no batch, nothing to report"
        window.set_batch(batch(fail(row())))
        assert window.fixit_link.isEnabled()

    def test_it_is_filed_with_the_spreadsheets_and_opened(self, window: DrivenWindow, tmp_path: Path) -> None:
        window.set_batch(batch(fail(row()), delivery_root=tmp_path))
        window.open_fixit_report()
        (page,) = window.opened_pages
        assert page.parent.name == "_reports" and page.name.startswith("fixit_report_")
        assert "In the turnover folder" in page.read_text(encoding="utf-8")

    def test_with_no_delivery_root_it_asks_and_a_cancel_writes_nothing(self, window: DrivenWindow) -> None:
        window.set_batch(batch(fail(row()), delivery_root=None))
        window.open_fixit_report()
        assert window.folders_asked and window.opened_pages == []

    def test_an_expired_build_refuses_it(self, window: DrivenWindow, tmp_path: Path) -> None:
        window.set_batch(batch(fail(row()), delivery_root=tmp_path))
        window._expiry = released_days_ago(40)
        window.open_fixit_report()
        assert window.opened_pages == [] and len(window.expired_said) == 1


class TestAnExpiredBuild:
    """User, 2026-10-05: a calendar month after its release a build loads no more work."""

    def test_new_and_open_are_refused_with_the_reason(self, window: DrivenWindow, tmp_path: Path) -> None:
        window._expiry = released_days_ago(40)
        window.new_batch()
        window.open_answer = tmp_path / "x.pibatch"
        window.open_batch()
        assert not window.batch_open and window.folders_asked == []
        assert len(window.expired_said) == 2 and "Install the next version" in window.expired_said[0]

    def test_nothing_in_an_open_batch_starts_either(
        self, window: DrivenWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A window left open over the date stops too: each action asks when it is pressed."""
        window.set_batch(batch(row()))
        window._expiry = released_days_ago(40)
        started: list[str] = []
        monkeypatch.setattr(window.run, "start", lambda: started.append("run"))
        monkeypatch.setattr(window.run, "export_reports", lambda: started.append("export"))
        monkeypatch.setattr(window.run, "build_stringout", lambda t: started.append("stringout"))
        monkeypatch.setattr(window, "_scan", lambda folders: started.append("scan"))
        window.start_run()
        window.export_reports()
        window.build_stringout(window.batch.turnovers[0])
        window.rescan_all()
        window.rescan_row(window.batch.rows[0])
        window.add_turnover()
        window.add_turnovers([tmp_path])
        assert started == [] and window.folders_asked == []
        assert len(window.expired_said) == 7
        assert not window.batch.rows[0].rerun, "refused before the row was marked"

    def test_a_build_inside_its_month_works(self, window: DrivenWindow) -> None:
        window._expiry = released_days_ago(3)
        window.new_batch()
        assert window.batch_open and window.folders_asked == ["Add Turnover"]
        assert window.expired_said == []

    def test_the_last_week_is_said_on_the_status_bar(self, window: DrivenWindow) -> None:
        label = window.statusBar().findChild(QLabel, "status_expiry")
        assert label is not None and label.isHidden(), "from source, nothing to say"
        window._expiry = expiry.Expiry(date.today() - timedelta(days=27))
        window.check_expiry()
        assert not label.isHidden() and "Install the next version before then" in label.text()
        window._expiry = released_days_ago(3)
        window.update_state()
        assert label.isHidden()

    def test_at_launch_an_expired_build_says_so_at_once(self, window: DrivenWindow) -> None:
        window._expiry = released_days_ago(40)
        window.check_expiry()
        assert len(window.expired_said) == 1


class TestTheToolbarAndMenus:
    def test_every_action_in_the_spec_exists(self, window: DrivenWindow) -> None:
        """UI_SPEC section 1's three toolbar groups, in one place so none goes missing."""
        expected = {
            "New", "Open...", "Save",
            "Add Turnover", "Scan", "Run", "Stop",
            "Export", "Settings",
        }  # fmt: skip
        assert expected <= set(actions(window))

    def test_the_toolbar_carries_them_in_the_spec_s_order(self, window: DrivenWindow) -> None:
        named = [action.text() for action in window.toolbar.actions() if action.text()]
        assert named == [
            "New", "Open...", "Save",
            "Add Turnover", "Scan", "Run", "Stop",
            "Export", "Settings",
        ]  # fmt: skip

    def test_the_groups_are_separated_as_section_1_draws_them(self, window: DrivenWindow) -> None:
        separators = [action for action in window.toolbar.actions() if action.isSeparator()]
        assert len(separators) == 2

    def test_nothing_with_no_feature_behind_it_is_enabled(self, window: DrivenWindow) -> None:
        """Disabled rather than absent, and never a live-looking button that does nothing.

        Shorter with every chunk. New and Open came alive in M5.4, the run in M5.5 and
        Settings in M5.7.2, which leaves the exports, and Run and Stop, which wait for a
        batch rather than for a chunk.
        """
        for name in ("Run", "Stop", "Export"):
            assert not actions(window)[name].isEnabled(), name

    def test_settings_opens_without_a_batch(self, window: DrivenWindow) -> None:
        """It is where the defaults a new batch starts from are set, so it cannot wait."""
        assert actions(window)["Settings"].isEnabled()

    def test_what_needs_a_batch_waits_for_one(self, window: DrivenWindow) -> None:
        for name in ("Save", "Add Turnover", "Scan"):
            assert not actions(window)[name].isEnabled(), name

    def test_quit_works_from_the_first_launch(self, window: DrivenWindow) -> None:
        assert actions(window)["Quit"].isEnabled()


class TestTheKeyboardModel:
    """UI_SPEC section 4. `Ctrl` is portable and Qt maps it onto Cmd for macOS itself."""

    @pytest.mark.parametrize(
        ("name", "keys"),
        [("Run", "Ctrl+R"), ("Stop", "Ctrl+.")],
    )
    def test_the_shortcuts_the_spec_names_outright(self, window: DrivenWindow, name: str, keys: str) -> None:
        assert actions(window)[name].shortcut() == QKeySequence(keys)

    @pytest.mark.parametrize(
        ("name", "standard"),
        [
            ("New", QKeySequence.StandardKey.New),
            ("Open...", QKeySequence.StandardKey.Open),
            ("Save", QKeySequence.StandardKey.Save),
            ("Settings", QKeySequence.StandardKey.Preferences),
            ("Quit", QKeySequence.StandardKey.Quit),
        ],
    )
    def test_the_standard_ones_come_from_qt(
        self, window: DrivenWindow, name: str, standard: QKeySequence.StandardKey
    ) -> None:
        """Standard keys also pick up the platform's second binding, which a literal cannot."""
        assert actions(window)[name].shortcut() == QKeySequence(standard)

    @pytest.mark.parametrize(
        ("name", "role"),
        [
            ("About ProIngest", QAction.MenuRole.AboutRole),
            ("Settings", QAction.MenuRole.PreferencesRole),
            ("Quit", QAction.MenuRole.QuitRole),
        ],
    )
    def test_the_three_macos_roles_are_set(
        self, window: DrivenWindow, name: str, role: QAction.MenuRole
    ) -> None:
        """Without these macOS leaves them in the window's menus, where nobody looks."""
        assert actions(window)[name].menuRole() == role


class TestTheLayout:
    def test_the_empty_state_says_what_section_10_says(self, window: DrivenWindow) -> None:
        label = window.findChild(QLabel, "empty_state_text")
        assert label is not None
        assert label.text() == EMPTY_STATE_TEXT

    def test_its_two_buttons_trigger_the_toolbar_s_own_actions(self, window: DrivenWindow) -> None:
        """One action per thing the tool can do, whichever surface the user reaches it from."""
        empty_state = window.findChild(QWidget, "empty_state")
        assert empty_state is not None
        buttons = [button.text() for button in empty_state.findChildren(QPushButton)]
        assert buttons == ["New batch", "Open batch..."]

    def test_they_follow_their_action_both_ways(self, window: DrivenWindow) -> None:
        """The action is the authority on whether the thing can be done at all."""
        button = next(b for b in window.findChildren(QPushButton) if b.text() == "New batch")
        assert button.isEnabled()
        window.action_new.setEnabled(False)
        assert not button.isEnabled()
        window.action_new.setEnabled(True)
        assert button.isEnabled()

    def test_the_bottom_dock_has_its_tabs(self, window: DrivenWindow) -> None:
        names = [window.bottom_tabs.tabText(i) for i in range(window.bottom_tabs.count())]
        assert names == list(BOTTOM_TABS)

    def test_every_tab_is_its_panel_and_none_is_a_placeholder(self, window: DrivenWindow) -> None:
        assert window.bottom_tabs.widget(BOTTOM_TABS.index("Issues")) is window.issues
        assert window.bottom_tabs.widget(BOTTOM_TABS.index("Log")) is window.log_view
        assert window.bottom_tabs.widget(BOTTOM_TABS.index("Deliverables")) is window.deliverables
        assert window.bottom_tabs.widget(BOTTOM_TABS.index("CSV View")) is window.handover_view

    def test_the_status_bar_progress_is_hidden_until_a_run(self, window: DrivenWindow) -> None:
        assert window.progress.isHidden()


class TestOpeningABatch:
    """M5.2: the list replaces the empty state, and the two list controls come alive."""

    def test_the_empty_state_gives_way_to_the_list(self, window: DrivenWindow) -> None:
        assert window.pages.currentIndex() == 0
        window.set_batch(batch(row()))
        assert window.pages.currentIndex() == 1

    def test_the_batch_bar_names_the_batch(self, window: DrivenWindow) -> None:
        window.set_batch(batch(row(), name="melt turnover 12"))
        assert window.batch_bar.name_label.text() == "melt turnover 12"

    def test_the_rows_reach_the_list(self, window: DrivenWindow) -> None:
        window.set_batch(batch(row(), row("MELT0002_pl01")))
        assert window.shot_list.proxy.rowCount(window.shot_list.proxy.index(0, 0)) == 3, "and its stringout"

    def test_the_list_controls_are_dead_until_there_is_a_list(self, window: DrivenWindow) -> None:
        assert not window.action_cycle_display.isEnabled()
        assert not window.action_find.isEnabled()
        window.set_batch(batch(row()))
        assert window.action_cycle_display.isEnabled()
        assert window.action_find.isEnabled()

    def test_ctrl_t_cycles_the_display_and_the_buttons_follow(self, window: DrivenWindow) -> None:
        """One place changes the mode, whichever surface asked (UI_SPEC section 4)."""
        window.set_batch(batch(row()))
        window.action_cycle_display.trigger()
        assert window.shot_model.display_mode is DisplayMode.SOURCE_TC
        checked = [b.text() for b in window.batch_bar.mode_buttons.buttons() if b.isChecked()]
        assert checked == [DisplayMode.SOURCE_TC.value]

    def test_picking_a_mode_on_the_bar_reaches_the_model(self, window: DrivenWindow) -> None:
        window.set_batch(batch(row()))
        window.batch_bar.display_mode_picked.emit(DisplayMode.RECORD_TC)
        assert window.shot_model.display_mode is DisplayMode.RECORD_TC

    def test_typing_in_the_search_box_filters_the_list(self, window: DrivenWindow) -> None:
        window.set_batch(batch(row(), row("MELT0002_pl01")))
        window.batch_bar.search.setText("MELT0002")
        assert window.shot_list.proxy.rowCount(window.shot_list.proxy.index(0, 0)) == 1

    def test_ctrl_f_puts_the_cursor_in_the_search_box(self, window: DrivenWindow) -> None:
        """`focusWidget` rather than `hasFocus`: the offscreen platform activates no window,
        so the second asks whether the desktop gave this process focus, which it cannot."""
        window.set_batch(batch(row()))
        window.action_find.trigger()
        assert window.focusWidget() is window.batch_bar.search


class TestWhatTheWindowRemembers:
    def test_the_size_and_dock_state_come_back_on_the_next_launch(
        self, qt_app: QApplication, tmp_path: Path
    ) -> None:
        path = tmp_path / "settings.json"
        first = MainWindow(path)
        first.resize(*REMEMBERED_SIZE)
        first.save_window_state()

        second = MainWindow(path)
        assert second.size().toTuple() == REMEMBERED_SIZE

    def test_closing_is_what_saves_it(self, qt_app: QApplication, tmp_path: Path) -> None:
        path = tmp_path / "settings.json"
        window = MainWindow(path)
        window.resize(900, 600)
        window.close()
        assert core_settings.load(path).window_geometry != ""

    def test_a_first_launch_opens_at_the_default_size(self, qt_app: QApplication, tmp_path: Path) -> None:
        from proingest.ui.main_window import DEFAULT_SIZE

        assert MainWindow(tmp_path / "none.json").size().toTuple() == DEFAULT_SIZE

    def test_window_state_a_different_qt_wrote_is_ignored_rather_than_fatal(
        self, qt_app: QApplication, tmp_path: Path
    ) -> None:
        """Qt refuses a blob it does not recognise; the launch still has to happen."""
        path = tmp_path / "settings.json"
        core_settings.save(
            core_settings.AppSettings(window_geometry="bm90IHF0", window_state="bm90IHF0"), path
        )
        assert MainWindow(path).size().toTuple() != (0, 0)

    def test_window_state_that_is_not_base64_is_ignored_rather_than_fatal(
        self, qt_app: QApplication, tmp_path: Path
    ) -> None:
        """Qt refuses a bad blob, but the decode before it raises on a hand edit."""
        path = tmp_path / "settings.json"
        from proingest.ui.main_window import DEFAULT_SIZE

        core_settings.save(core_settings.AppSettings(window_geometry="not base64!", window_state="abc"), path)
        assert MainWindow(path).size().toTuple() == DEFAULT_SIZE


class TestEditingFromTheWindow:
    """M5.3: the two pieces of editing the window owns, the skip action and autosave."""

    def test_skip_is_dead_until_there_is_a_row_to_skip(self, window: DrivenWindow) -> None:
        assert not window.action_toggle_skip.isEnabled()
        window.set_batch(batch(row()))
        assert window.action_toggle_skip.isEnabled()

    def test_ctrl_k_is_what_it_answers_to(self, window: DrivenWindow) -> None:
        assert window.action_toggle_skip.shortcut() == QKeySequence("Ctrl+K")

    def test_it_skips_the_current_row(self, window: DrivenWindow) -> None:
        window.set_batch(batch(row()))
        window.shot_list.ask_skip_reason = lambda row: "reshoot"  # type: ignore[method-assign]
        proxy = window.shot_list.proxy
        window.shot_list.setCurrentIndex(proxy.index(0, 1, proxy.index(0, 0)))
        window.action_toggle_skip.trigger()
        assert window.shot_model.batch.rows[0].skipped

    def test_an_edit_schedules_a_save(self, window: DrivenWindow) -> None:
        window.set_batch(batch(row()), tmp_batch_path(window))
        edit(window, "checked against the EDL")
        assert window.autosave.pending

    def test_and_closing_the_window_writes_it(self, window: DrivenWindow) -> None:
        path = tmp_batch_path(window)
        window.set_batch(batch(row()), path)
        edit(window, "checked against the EDL")
        window.close()
        assert batchfile.load(path, reconcile=False).rows[0].notes == "checked against the EDL"

    def test_a_batch_with_no_file_is_asked_about_rather_than_dropped(self, window: DrivenWindow) -> None:
        """A batch made by New has no file until it is saved, so closing has to ask."""
        window.set_batch(batch(row()))
        edit(window, "checked")
        window.close()
        assert window.autosave.pending

    def test_a_save_says_so_in_the_status_bar(self, window: DrivenWindow) -> None:
        window.set_batch(batch(row()), tmp_batch_path(window))
        edit(window, "checked")
        window.autosave.flush()
        assert "melt.pibatch" in window.statusBar().currentMessage()


class TestTheBatchLifecycle:
    """M5.4: New, Open, Save, the two roots, and the empty states between them."""

    def test_new_and_open_are_live_from_the_first_launch(self, window: DrivenWindow) -> None:
        """They are the only way out of the empty state, so they cannot wait on a batch."""
        assert window.action_new.isEnabled()
        assert window.action_open.isEnabled()

    def test_new_opens_the_turnover_chooser_straight_away(self, window: DrivenWindow, tmp_path: Path) -> None:
        """A new batch has one next step, so it is asked for rather than left to a button."""
        started = stub_scanner(window)
        window.folder_answer = tmp_path / "source" / "turnover001"
        window.action_new.trigger()
        assert window.folders_asked == ["Add Turnover"]
        assert started == [[(tmp_path / "source" / "turnover001", "t1")]]

    def test_cancelling_that_chooser_leaves_an_empty_batch_asking_for_one(self, window: DrivenWindow) -> None:
        window.action_new.trigger()
        assert window.pages.currentIndex() == 1
        assert window.list_pages.currentIndex() == 1
        assert window.list_empty_text.text() == NO_TURNOVERS_TEXT

    def test_the_empty_list_has_an_add_turnover_button_that_follows_the_action(
        self, window: DrivenWindow
    ) -> None:
        """Section 10: neither of the open batch's empty states is a dead end."""
        page = window.findChild(QWidget, "list_empty_state")
        assert page is not None
        button = next(b for b in page.findChildren(QPushButton) if b.text() == "Add Turnover...")
        assert not button.isEnabled()
        window.action_new.trigger()
        assert button.isEnabled()
        started = stub_scanner(window)
        window.folder_answer = Path("/a/turnover001")
        button.click()
        assert started == [[(Path("/a/turnover001"), "t1")]]

    def test_a_new_batch_has_no_file_until_it_is_saved(self, window: DrivenWindow) -> None:
        window.action_new.trigger()
        assert window.batch_path is None

    def test_open_reads_a_batch_and_its_rows_reach_the_list(
        self, window: DrivenWindow, tmp_path: Path
    ) -> None:
        path = batchfile.save(batch(row()), tmp_path / "melt.pibatch")
        window.open_answer = path
        window.action_open.trigger()

        assert window.batch.rows[0].clip_name == "MELT0001_pl01"
        assert window.batch_path == path
        assert window.list_pages.currentIndex() == 0

    def test_open_takes_a_backup_first(self, window: DrivenWindow, tmp_path: Path) -> None:
        """The file backed up is the last one the editor saw whole."""
        path = batchfile.save(batch(row()), tmp_path / "melt.pibatch")
        window.open_answer = path
        window.action_open.trigger()
        assert path.with_suffix(batchfile.BACKUP_SUFFIX).is_file()

    def test_a_batch_that_will_not_read_is_reported_rather_than_raised(
        self, window: DrivenWindow, tmp_path: Path
    ) -> None:
        bad = tmp_path / "bad.pibatch"
        bad.write_text("{ not json")
        window.open_answer = bad
        window.action_open.trigger()

        assert window.problems and "bad.pibatch" in window.problems[0][1]
        assert window.pages.currentIndex() == 0

    def test_cancelling_the_open_dialog_changes_nothing(self, window: DrivenWindow) -> None:
        window.action_open.trigger()
        assert window.pages.currentIndex() == 0

    def test_save_asks_where_once_and_then_stops_asking(self, window: DrivenWindow, tmp_path: Path) -> None:
        window.set_batch(batch(row()))
        window.save_answer = tmp_path / "melt.pibatch"
        window.action_save.trigger()
        window.action_save.trigger()
        assert window.save_asked == ["melt"]
        assert (tmp_path / "melt.pibatch").is_file()

    def test_saving_is_what_gives_autosave_somewhere_to_write(
        self, window: DrivenWindow, tmp_path: Path
    ) -> None:
        window.set_batch(batch(row()))
        edit(window, "held while there was no file")
        window.save_answer = tmp_path / "melt.pibatch"
        window.action_save.trigger()
        assert not window.autosave.pending

        edit(window, "and written from here on")
        window.autosave.flush()
        loaded = batchfile.load(tmp_path / "melt.pibatch", reconcile=False)
        assert loaded.rows[0].notes == "and written from here on"

    def test_a_save_that_fails_is_reported_rather_than_logged(
        self, window: DrivenWindow, tmp_path: Path
    ) -> None:
        """Save is the one write the editor is waiting on, unlike an autosave."""
        blocked = tmp_path / "file.txt"
        blocked.write_text("not a folder")
        window.set_batch(batch(row()))
        window.save_answer = blocked / "melt.pibatch"
        window.action_save.trigger()
        assert window.problems

    def test_the_file_it_is_saved_as_is_what_names_it(self, window: DrivenWindow, tmp_path: Path) -> None:
        """The QC log and the tracker are named from the batch name, so an unnamed
        batch that reaches the exports exports as `untitled`."""
        window.set_batch(Batch())
        window.save_answer = tmp_path / "melt_day1.pibatch"
        window.action_save.trigger()

        assert window.batch.name == "melt_day1"
        assert window.batch_bar.name_label.text() == "melt_day1"

    def test_a_batch_that_already_has_a_name_keeps_it(self, window: DrivenWindow, tmp_path: Path) -> None:
        window.set_batch(batch(row(), name="melt"))
        window.save_answer = tmp_path / "something_else.pibatch"
        window.action_save.trigger()
        assert window.batch.name == "melt"

    def test_save_is_dead_until_there_is_a_batch(self, window: DrivenWindow) -> None:
        assert not window.action_save.isEnabled()
        window.set_batch(batch(row()))
        assert window.action_save.isEnabled()


class TestTheTwoRoots:
    """UI_SPEC section 13. Both are remembered on the batch, not in the app settings."""

    def test_the_bar_shows_the_delivery_root(self, window: DrivenWindow) -> None:
        window.set_batch(batch(row()))
        assert window.batch_bar.delivery_root.text() == str(Path("/delivery"))

    def test_clicking_it_changes_it(self, window: DrivenWindow, tmp_path: Path) -> None:
        window.set_batch(batch(row()))
        window.folder_answer = tmp_path
        window.batch_bar.delivery_root.click()

        assert window.batch.delivery_root == tmp_path
        assert window.batch_bar.delivery_root.text() == str(tmp_path)
        assert window.autosave.pending

    def test_the_button_is_flagged_while_there_is_no_root(self, window: DrivenWindow, tmp_path: Path) -> None:
        """Amber until set: it is the one thing Run will stop to ask about."""
        window.set_batch(batch(row(), delivery_root=None))
        button = window.batch_bar.delivery_root
        assert button.text() == NO_DELIVERY_ROOT
        assert button.property("unset") is True
        window.folder_answer = tmp_path
        button.click()
        assert button.property("unset") is False

    def test_a_root_that_has_gone_missing_is_reported_and_the_chooser_reopens(
        self, window: DrivenWindow, tmp_path: Path
    ) -> None:
        """Never silently recreated: a delivery tree written into a stale path is lost."""
        stale = batch(row())
        stale.source_root = tmp_path / "unmounted"
        path = batchfile.save(stale, tmp_path / "melt.pibatch")
        window.open_answer = path
        window.folder_answer = tmp_path / "here"
        window.action_open.trigger()

        assert any("Source root" in title for title, _text in window.problems)
        assert window.batch.source_root == tmp_path / "here"

    def test_a_root_that_is_still_there_is_left_alone(self, window: DrivenWindow, tmp_path: Path) -> None:
        present = batch(row())
        present.source_root = tmp_path
        present.delivery_root = tmp_path
        path = batchfile.save(present, tmp_path / "melt.pibatch")
        window.open_answer = path
        window.action_open.trigger()
        assert window.problems == []


def turnover_folder(folder: Path) -> Path:
    """A folder `scan.is_turnover_folder` accepts: an EDL and a CSV, empty."""
    folder.mkdir(parents=True)
    (folder / "cut.edl").write_text("")
    (folder / "meta.csv").write_text("")
    return folder


_DROPPED: list[QMimeData] = []
"""Every drop's mime data, held: the event keeps only a C++ pointer to it, and Python
collecting it when `drop` returns leaves the window reading freed memory."""


def drop(*paths: Path) -> QDropEvent:
    """A drop of these paths from Finder onto the window."""
    mime = QMimeData()
    _DROPPED.append(mime)
    mime.setUrls([QUrl.fromLocalFile(str(path)) for path in paths])
    return QDropEvent(
        QPointF(0, 0),
        Qt.DropAction.CopyAction,
        mime,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )


class TestAddingAndScanningTurnovers:
    """M5.4's other half: what reaches the scanner, and what comes back from it."""

    def test_adding_a_turnover_scans_it_straight_away(self, window: DrivenWindow, tmp_path: Path) -> None:
        window.set_batch(Batch())
        started = stub_scanner(window)
        window.folder_answer = tmp_path / "source" / "turnover001"
        window.action_add_turnover.trigger()

        assert started == [[(tmp_path / "source" / "turnover001", "t1")]]

    def test_adding_from_outside_the_source_root_moves_the_root(
        self, window: DrivenWindow, tmp_path: Path
    ) -> None:
        """The root is a starting point and not a fence (UI_SPEC section 13)."""
        opened = Batch(source_root=tmp_path / "old")
        window.set_batch(opened)
        stub_scanner(window)
        window.folder_answer = tmp_path / "elsewhere" / "turnover002"
        window.action_add_turnover.trigger()
        assert opened.source_root == tmp_path / "elsewhere"

    def test_a_batch_with_no_delivery_root_delivers_beside_the_turnover(
        self, window: DrivenWindow, tmp_path: Path
    ) -> None:
        """One folder up from the turnover, not inside it (user, 2026-09-25)."""
        opened = Batch()
        window.set_batch(opened)
        stub_scanner(window)
        window.folder_answer = tmp_path / "source" / "turnover001"
        window.action_add_turnover.trigger()
        assert opened.delivery_root == tmp_path / "source"
        assert window.batch_bar.delivery_root.text() == str(tmp_path / "source")

    def test_a_delivery_root_already_chosen_is_kept(self, window: DrivenWindow, tmp_path: Path) -> None:
        opened = Batch(delivery_root=tmp_path / "delivery")
        window.set_batch(opened)
        stub_scanner(window)
        window.folder_answer = tmp_path / "source" / "turnover001"
        window.action_add_turnover.trigger()
        assert opened.delivery_root == tmp_path / "delivery"

    def test_dropping_folders_adds_the_turnovers_and_skips_the_rest(
        self, window: DrivenWindow, tmp_path: Path
    ) -> None:
        """User, 2026-09-25: several at once, and anything that is not a turnover is skipped."""
        first, second = turnover_folder(tmp_path / "turnover121"), turnover_folder(tmp_path / "turnover122")
        stray = tmp_path / "notes"
        stray.mkdir()
        clip = tmp_path / "clip.mov"
        clip.write_text("")
        window.set_batch(Batch())
        started = stub_scanner(window)
        window.dropEvent(drop(first, stray, second, clip))

        assert started == [[(first, "t1"), (second, "t2")]]
        assert window.batch.delivery_root == tmp_path
        assert len(window.problems) == 1
        title, text = window.problems[0]
        assert title == "Skipped 2 of 4" and "notes" in text and "clip.mov" in text

    def test_a_dropped_turnover_already_in_the_batch_is_skipped(
        self, window: DrivenWindow, tmp_path: Path
    ) -> None:
        folder = turnover_folder(tmp_path / "turnover121")
        window.set_batch(Batch(turnovers=[Turnover("t1", folder)]))
        started = stub_scanner(window)
        window.dropEvent(drop(folder))
        assert started == []
        assert "already in this batch" in window.problems[0][1]

    def test_the_window_takes_a_drag_only_while_a_batch_is_open(
        self, window: DrivenWindow, tmp_path: Path
    ) -> None:
        def enter() -> bool:
            dragged = drop(tmp_path)
            event = QDragEnterEvent(
                QPoint(0, 0),
                Qt.DropAction.CopyAction,
                dragged.mimeData(),
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
            )
            window.dragEnterEvent(event)
            return event.isAccepted()

        assert not enter()
        window.set_batch(Batch())
        assert enter()

    def test_a_drop_with_no_batch_open_does_nothing(self, window: DrivenWindow, tmp_path: Path) -> None:
        started = stub_scanner(window)
        window.dropEvent(drop(turnover_folder(tmp_path / "turnover121")))
        assert started == [] and window.problems == []

    def test_the_same_folder_twice_is_refused_rather_than_doubled(self, window: DrivenWindow) -> None:
        window.set_batch(batch(row()))
        started = stub_scanner(window)
        window.folder_answer = window.batch.turnovers[0].folder
        window.action_add_turnover.trigger()

        assert window.problems and started == []

    def test_what_comes_back_reaches_the_list(self, window: DrivenWindow) -> None:
        window.set_batch(Batch())
        window._take_scanned(Turnover("t1", Path("/source/t1")), [row(turnover_id="t1")], {})

        assert len(window.batch.rows) == 1
        assert window.list_pages.currentIndex() == 0
        assert window.shot_list.proxy.rowCount(window.shot_list.proxy.index(0, 0)) == 2, "and its stringout"

    def test_the_probe_cache_is_merged_rather_than_replaced(self, window: DrivenWindow) -> None:
        """The worker started from a copy, so what the UI thread learned meanwhile stays."""
        opened = Batch(probe_cache={"ours|1|2": media()})
        window.set_batch(opened)
        window._take_scanned(Turnover("t1", Path("/s")), [], {"theirs|3|4": media()})
        assert set(opened.probe_cache) == {"ours|1|2", "theirs|3|4"}

    def test_a_turnover_arriving_re_runs_the_rules_across_the_whole_batch(self, window: DrivenWindow) -> None:
        """QC-011 is a fact about every row, and a new turnover can create one."""
        window.set_batch(batch(row(turnover_id="t1"), turnovers=[Turnover("t1", Path("/s/t1"))]))
        window._take_scanned(Turnover("t2", Path("/s/t2")), [row(turnover_id="t2")], {})

        assert all("QC-011" in {result.rule_id for result in r.qc} for r in window.batch.rows)

    def test_an_arriving_turnover_schedules_a_save(self, window: DrivenWindow) -> None:
        window.set_batch(Batch())
        window._take_scanned(Turnover("t1", Path("/s")), [row(turnover_id="t1")], {})
        assert window.autosave.pending

    def test_scan_reads_every_turnover_again(self, window: DrivenWindow) -> None:
        """D8: a correction is dropped into the folder and the editor presses Scan."""
        window.set_batch(
            batch(
                row(turnover_id="t1"),
                turnovers=[Turnover("t1", Path("/s/t1")), Turnover("t2", Path("/s/t2"))],
            )
        )
        started = stub_scanner(window)
        window.action_scan.trigger()
        assert started == [[(Path("/s/t1"), "t1"), (Path("/s/t2"), "t2")]]

    def test_scan_is_dead_with_no_turnover(self, window: DrivenWindow) -> None:
        window.set_batch(Batch())
        assert not window.action_scan.isEnabled()

    def test_a_re_scan_replaces_the_rows_and_keeps_the_edits(self, window: DrivenWindow) -> None:
        """Carried over by File Name (`scan.carry_over`): the skip and the notes survive."""
        old = row(turnover_id="t1", skipped=True, skip_reason="not needed", notes="check sky")
        window.set_batch(batch(old, turnovers=[Turnover("t1", Path("/s/t1"))]))
        stub_scanner(window)
        window.action_scan.trigger()
        window._take_scanned(Turnover("t1", Path("/s/t1")), [row(turnover_id="t1")], {})

        assert len(window.batch.rows) == 1
        fresh = window.batch.rows[0]
        assert fresh is not old
        assert (fresh.skipped, fresh.skip_reason, fresh.notes) == (True, "not needed", "check sky")

    def test_a_re_scan_that_finds_nothing_keeps_the_rows_it_had(self, window: DrivenWindow) -> None:
        """A folder whose EDL went missing must not cost the editor their trims."""
        old = row(turnover_id="t1")
        window.set_batch(batch(old, turnovers=[Turnover("t1", Path("/s/t1"))]))
        stub_scanner(window)
        window.action_scan.trigger()
        missing = Turnover("t1", Path("/s/t1"), qc=[QCResult("QC-001", "error", "turnover", "no EDL")])
        window._take_scanned(missing, [], {})

        assert window.batch.rows == [old]
        assert window.batch.turnovers[0].qc[0].rule_id == "QC-001"

    def test_a_moved_turnover_says_so_when_the_batch_is_opened(
        self, window: DrivenWindow, tmp_path: Path
    ) -> None:
        """D16: QC-069 on its heading, as an error, so it cannot run from nowhere."""
        saved = batch(
            row(turnover_id="t1"), turnovers=[Turnover("t1", tmp_path / "gone")], delivery_root=None
        )
        path = batchfile.save(saved, tmp_path / "melt.pibatch")
        window.open_answer = path
        window.action_open.trigger()

        assert [r.rule_id for r in window.batch.turnovers[0].qc] == ["QC-069"]

    def test_new_folder_location_re_scans_it_from_there(self, window: DrivenWindow, tmp_path: Path) -> None:
        moved = Turnover("t1", tmp_path / "gone")
        window.set_batch(batch(row(turnover_id="t1"), turnovers=[moved]))
        started = stub_scanner(window)
        window.folder_answer = tmp_path / "here"
        menu = window.shot_list.menu_for(window.shot_list.proxy.index(0, 0))
        assert menu is not None
        relocate = next(a for a in menu.actions() if a.text() == RELOCATE_TEXT)
        relocate.trigger()

        assert started == [[(tmp_path / "here", "t1")]]

    def first_shot(self, window: DrivenWindow) -> QModelIndex:
        return window.shot_list.proxy.index(0, 0, window.shot_list.proxy.index(0, 0))

    def rescan_entry(self, window: DrivenWindow, index: QModelIndex) -> QAction:
        menu = window.shot_list.menu_for(index)
        assert menu is not None
        assert [a.text() for a in menu.actions() if a.text() == RESCAN_TEXT] == [RESCAN_TEXT]
        return next(a for a in menu.actions() if a.text() == RESCAN_TEXT)

    def test_a_shot_s_menu_is_re_scan_and_skip(self, window: DrivenWindow) -> None:
        """User, 2026-09-25: one entry replaced Reset and Re-run. Skip Shot joined it 2026-10-12."""
        window.set_batch(batch(delivered(row(turnover_id="t1")), turnovers=[Turnover("t1", Path("/s/t1"))]))
        shot = window.shot_list.proxy.index(0, 0, window.shot_list.proxy.index(0, 0))
        menu = window.shot_list.menu_for(shot)
        assert menu is not None
        assert [a.text() for a in menu.actions()] == [RESCAN_TEXT, SKIP_TEXT]

    @pytest.mark.parametrize("status", ["done", "failed"])
    def test_re_scanning_a_shot_puts_it_back_for_the_next_run(
        self, window: DrivenWindow, status: str
    ) -> None:
        """Delivered or failed, the shot is read again and runs again; its turnover is scanned."""
        shot_row = delivered(row(turnover_id="t1"), status=status)
        window.set_batch(batch(shot_row, turnovers=[Turnover("t1", Path("/s/t1"))]))
        started = stub_scanner(window)
        self.rescan_entry(
            window, window.shot_list.proxy.index(0, 0, window.shot_list.proxy.index(0, 0))
        ).trigger()

        assert window.batch.rows[0].rerun
        assert window.autosave.pending
        assert started == [[(Path("/s/t1"), "t1")]]

    def test_re_scanning_a_shot_never_run_only_scans(self, window: DrivenWindow) -> None:
        window.set_batch(batch(row(turnover_id="t1"), turnovers=[Turnover("t1", Path("/s/t1"))]))
        started = stub_scanner(window)
        self.rescan_entry(
            window, window.shot_list.proxy.index(0, 0, window.shot_list.proxy.index(0, 0))
        ).trigger()
        assert not window.batch.rows[0].rerun
        assert started == [[(Path("/s/t1"), "t1")]]

    def test_re_scanning_a_heading_puts_back_every_shot_in_it_and_no_other(
        self, window: DrivenWindow
    ) -> None:
        first = delivered(row("MELT0001_pl01", turnover_id="t1"))
        second = delivered(row("MELT0002_pl01", turnover_id="t1"))
        elsewhere = delivered(row("MELT0003_pl01", turnover_id="t2"))
        window.set_batch(
            batch(
                first,
                second,
                elsewhere,
                turnovers=[Turnover("t1", Path("/s/t1")), Turnover("t2", Path("/s/t2"))],
            )
        )
        started = stub_scanner(window)
        self.rescan_entry(window, window.shot_list.proxy.index(0, 0)).trigger()

        assert [r.rerun for r in window.batch.rows] == [True, True, False]
        assert started == [[(Path("/s/t1"), "t1")]]

    def entries(self, window: DrivenWindow, index: QModelIndex) -> dict[str, QAction]:
        menu = window.shot_list.menu_for(index)
        assert menu is not None
        return {a.text(): a for a in menu.actions()}

    def test_cancel_re_run_is_offered_only_on_a_marked_shot(self, window: DrivenWindow) -> None:
        window.set_batch(batch(delivered(row(turnover_id="t1")), turnovers=[Turnover("t1", Path("/s/t1"))]))
        assert CANCEL_RERUN_TEXT not in self.entries(window, self.first_shot(window))
        window.batch.rows[0].rerun = True
        assert CANCEL_RERUN_TEXT in self.entries(window, self.first_shot(window))

    def test_cancel_re_run_puts_the_shot_back_as_the_last_run_left_it(self, window: DrivenWindow) -> None:
        """User, 2026-09-25: an armed shot can be told not to render after all."""
        window.set_batch(batch(delivered(row(turnover_id="t1")), turnovers=[Turnover("t1", Path("/s/t1"))]))
        window.batch.rows[0].rerun = True
        self.entries(window, self.first_shot(window))[CANCEL_RERUN_TEXT].trigger()

        assert not window.batch.rows[0].rerun
        progress = self.first_shot(window).siblingAtColumn(PROGRESS)
        assert progress.data() == "2/2", "the bar is back where the last run left it"
        assert window.autosave.pending and window.problems == []

    def test_a_shot_under_a_new_code_is_not_cancelled_and_says_why(self, window: DrivenWindow) -> None:
        shot = delivered(row(turnover_id="t1"))
        shot.deliverables[0].name = "MELT0001_pl01_ref_HD_v01.mp4"
        shot.shot_code_override = "MELT0042"
        shot.rerun = True
        window.set_batch(batch(shot, turnovers=[Turnover("t1", Path("/s/t1"))]))
        self.entries(window, self.first_shot(window))[CANCEL_RERUN_TEXT].trigger()

        assert window.batch.rows[0].rerun
        assert window.problems and "MELT0042" in window.problems[0][1]

    def test_cancel_on_a_heading_withdraws_every_marked_shot_in_it(self, window: DrivenWindow) -> None:
        first = delivered(row("MELT0001_pl01", turnover_id="t1"))
        second = delivered(row("MELT0002_pl01", turnover_id="t1"))
        first.rerun = second.rerun = True
        window.set_batch(batch(first, second, turnovers=[Turnover("t1", Path("/s/t1"))]))
        self.entries(window, window.shot_list.proxy.index(0, 0))[CANCEL_RERUN_TEXT].trigger()
        assert [r.rerun for r in window.batch.rows] == [False, False]

    def test_a_heading_offers_build_stringout(
        self, window: DrivenWindow, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """OQ-38, 2026-09-25: a turnover's stringout on demand, off the UI thread."""
        heading = Turnover("t1", Path("/s/t1"))
        window.set_batch(batch(row(turnover_id="t1"), turnovers=[heading]))
        asked: list[Turnover] = []
        monkeypatch.setattr(window.run, "build_stringout", asked.append)
        self.entries(window, window.shot_list.proxy.index(0, 0))[STRINGOUT_TEXT].trigger()
        assert asked == [heading]

    def test_the_stringout_line_offers_build_stringout_alone(
        self, window: DrivenWindow, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """User, 2026-10-07: the stringout is a line of its own under the shots."""
        heading = Turnover("t1", Path("/s/t1"))
        window.set_batch(batch(row(turnover_id="t1"), turnovers=[heading]))
        asked: list[Turnover] = []
        monkeypatch.setattr(window.run, "build_stringout", asked.append)
        line = window.shot_list.proxy.index(1, 0, window.shot_list.proxy.index(0, 0))
        entries = self.entries(window, line)
        assert list(entries) == [STRINGOUT_TEXT]
        entries[STRINGOUT_TEXT].trigger()
        assert asked == [heading]

    def test_a_build_moves_the_stringout_line_s_bar_and_ends_it(
        self, window: DrivenWindow, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        heading = Turnover("t1", Path("/s/t1"))
        window.set_batch(batch(row(turnover_id="t1"), turnovers=[heading]))
        seen: list[object] = []
        window.run.stringout_progressed.connect(lambda _turnover, fraction: seen.append(fraction))

        def build(
            *_args: object, progress: Callable[[int, int], None], workers: int, cancel: Callable[[], bool]
        ) -> None:
            assert workers == window.settings.workers, "the EXRs convert on the run's workers"
            assert not cancel(), "Stop reaches the build"
            progress(6, 24)
            assert window.shot_model._building == {"t1": 0.25}
            return None

        monkeypatch.setattr(stringout, "build", build)
        window.run._build_one(window.batch, heading, Path("/d"), "")
        assert seen == [0.0, 0.25, None] and window.shot_model._building == {}

    def test_the_heading_offers_no_accept_as_is(self, window: DrivenWindow) -> None:
        """User, 2026-10-07: nothing stops a turnover, so there is nothing to accept as is."""
        window.set_batch(batch(row(turnover_id="t1"), turnovers=[Turnover("t1", Path("/s/t1"))]))
        entries = self.entries(window, window.shot_list.proxy.index(0, 0))
        assert not any("Accept As Is" in text for text in entries)

    def test_a_run_rebuilds_the_stringout_only_where_it_delivered(self) -> None:
        first = delivered(row("MELT0001_pl01", turnover_id="t1"))
        second = delivered(row("MELT0002_pl01", turnover_id="t2"))
        both = batch(first, second, turnovers=[Turnover("t1", Path("/a")), Turnover("t2", Path("/b"))])
        landed = replace(second.deliverables[0], status="done")
        assert [t.turnover_id for t in turnovers_written(both, [landed])] == ["t2"]
        failed = replace(landed, status="failed")
        assert turnovers_written(both, [failed]) == []

    def test_the_heading_menu_is_greyed_while_the_batch_is_locked(self, window: DrivenWindow) -> None:
        window.set_batch(batch(row(turnover_id="t1"), turnovers=[Turnover("t1", Path("/s/t1"))]))
        stub_scanner(window, busy=True)
        window.update_state()
        menu = window.shot_list.menu_for(window.shot_list.proxy.index(0, 0))
        assert menu is not None
        assert not any(action.isEnabled() for action in menu.actions())

    def test_a_turnover_that_scanned_to_nothing_says_so_with_a_way_to_find_out_why(
        self, window: DrivenWindow
    ) -> None:
        window.set_batch(Batch())
        window._take_scanned(Turnover("t1", Path("/source/t1")), [], {})

        assert window.list_pages.currentIndex() == 1
        assert NO_ROWS_TEXT in window.list_empty_text.text()
        assert "#issues" in window.list_empty_text.text()

    def test_an_added_turnover_is_numbered_past_the_ones_in_use(self, window: DrivenWindow) -> None:
        """The numbering itself is `scan.next_turnover_id`; this is that the window asks it."""
        window.set_batch(batch(turnovers=[Turnover("t1", Path("/a")), Turnover("t3", Path("/b"))]))
        started = stub_scanner(window)
        window.folder_answer = Path("/a/turnover004")
        window.action_add_turnover.trigger()

        assert started == [[(Path("/a/turnover004"), "t4")]]

    def test_nothing_can_be_added_while_a_scan_is_running(self, window: DrivenWindow) -> None:
        window.set_batch(Batch())
        stub_scanner(window, busy=True)
        window._scan([(Path("/s/t1"), "t1")])

        assert not window.action_add_turnover.isEnabled()
        assert not window.action_scan.isEnabled()

    def test_new_and_open_wait_for_the_scan(self, window: DrivenWindow) -> None:
        """F13: a scan's result used to land in whichever batch was open when it came back."""
        window.set_batch(Batch())
        stub_scanner(window, busy=True)
        window._scan([(Path("/s/t1"), "t1")])

        assert not window.action_new.isEnabled()
        assert not window.action_open.isEnabled()
        assert not window.action_settings.isEnabled()


class TestTheIssuesDock:
    """M5.4's other half. UI_SPEC section 6, driven from the window."""

    def test_it_fills_when_a_batch_is_opened(self, window: DrivenWindow) -> None:
        window.set_batch(batch(warn(row())))
        assert window.issues.count == 1

    def test_it_empties_when_another_batch_replaces_it(self, window: DrivenWindow) -> None:
        window.set_batch(batch(warn(row())))
        window.set_batch(batch(row()))
        assert window.issues.count == 0

    def test_an_edit_re_checks_the_row_and_the_dock_follows(self, window: DrivenWindow) -> None:
        """M5.3 re-runs that row's rules on a commit, so the dock is what shows it.

        QC-032 rather than a rule about the value being unreadable: a range the media
        cannot satisfy is stored and then reported, which is the whole reason the dock
        has to keep up with the typing.
        """
        window.set_batch(batch(row()), tmp_batch_path(window))
        assert "QC-032" not in rules_shown(window)
        proxy = window.shot_list.proxy
        index = proxy.index(0, IN, proxy.index(0, 0))
        assert proxy.setData(index, "400", Qt.ItemDataRole.EditRole)

        assert "QC-032" in rules_shown(window)

    def test_a_turnover_arriving_reaches_the_dock(self, window: DrivenWindow) -> None:
        window.set_batch(Batch())
        window._take_scanned(Turnover("t1", Path("/s/t1")), [row(turnover_id="t1")], {})
        assert window.issues.count > 0

    def test_double_clicking_an_issue_selects_its_shot_in_the_list(self, window: DrivenWindow) -> None:
        wanted = warn(row("MELT0002_pl01"))
        window.set_batch(batch(row(), wanted))
        window.issues.itemActivated.emit(window.issues.topLevelItem(0), 0)

        assert window.shot_list.current_shot_row() is wanted

    def test_it_reaches_a_shot_the_search_box_had_hidden(self, window: DrivenWindow) -> None:
        """Otherwise the double-click silently does nothing, because of a search the
        editor typed a minute ago and has stopped looking at."""
        wanted = warn(row("MELT0002_pl01"))
        window.set_batch(batch(row(), wanted))
        window.batch_bar.search.setText("MELT0001")
        window.issues.itemActivated.emit(window.issues.topLevelItem(0), 0)

        assert window.shot_list.current_shot_row() is wanted
        assert window.batch_bar.search.text() == "", "the box says what the list shows"

    def test_clicking_a_status_dot_brings_the_dock_up_on_that_shot(self, window: DrivenWindow) -> None:
        """Section 3: "Clicking the dot focuses the Issues dock on that row" (review,
        2026-11-08: nothing was wired to it)."""
        wanted = warn(row("MELT0002_pl01"))
        window.set_batch(batch(warn(row()), wanted))
        window.bottom_tabs.setCurrentIndex(BOTTOM_TABS.index("Log"))
        window.shot_list.status_clicked.emit(wanted)

        assert window.bottom_tabs.currentWidget() is window.issues
        current = window.issues.currentItem()
        assert current is not None
        assert window.issues._rows[current.data(0, Qt.ItemDataRole.UserRole)] is wanted

    def test_the_empty_state_link_brings_the_dock_up(self, window: DrivenWindow) -> None:
        """Section 10: no clips found, plus a link to the Issues dock."""
        window.set_batch(Batch())
        window._take_scanned(Turnover("t1", Path("/s/t1")), [], {})
        window.bottom_tabs.setCurrentIndex(BOTTOM_TABS.index("Log"))
        window.list_empty_text.linkActivated.emit("#issues")

        assert window.bottom_tabs.currentWidget() is window.issues


class TestTheUnsavedQuestion:
    def test_a_batch_with_no_file_is_never_saved(self) -> None:
        assert "never been saved" in unsaved_question(None)

    def test_a_batch_whose_write_failed_says_so_instead(self) -> None:
        """`pending` is also true after a failed write to a file that exists, and
        "never been saved" would send the editor looking for the wrong problem."""
        assert "melt.pibatch" in unsaved_question(Path("/x/melt.pibatch"))


class TestClosingWithWorkInHand:
    def test_a_never_saved_batch_can_refuse_the_close(self, window: DrivenWindow) -> None:
        window.set_batch(batch(row()))
        edit(window, "not finished yet")
        window.unsaved_answer = QMessageBox.StandardButton.Cancel
        window.close()
        assert window.autosave.pending

    def test_answering_save_writes_it(self, window: DrivenWindow, tmp_path: Path) -> None:
        window.set_batch(batch(row()))
        edit(window, "worth keeping")
        window.unsaved_answer = QMessageBox.StandardButton.Save
        window.save_answer = tmp_path / "melt.pibatch"
        window.close()

        assert batchfile.load(tmp_path / "melt.pibatch", reconcile=False).rows[0].notes == "worth keeping"

    def test_a_saved_batch_closes_without_asking(self, window: DrivenWindow) -> None:
        """Nothing is pending after the flush, so there is nothing to ask about."""
        window.set_batch(batch(row()), tmp_batch_path(window))
        edit(window, "checked")
        window.close()
        assert not window.autosave.pending

    def test_a_close_during_a_run_waits_for_its_results(self, window: DrivenWindow, tmp_path: Path) -> None:
        """The results come back by a queued signal and are applied on this thread, so
        a close that blocked on the worker would drop every deliverable it finished."""
        window.set_batch(ingested(batch(row(), delivery_root=tmp_path), tmp_path))
        started = stub_runner(window, busy=True)
        cancels: list[bool] = []
        window.run.runner.cancel = lambda: cancels.append(True)  # type: ignore[method-assign]
        window.action_run.trigger()

        def status() -> str:
            return str(window.batch.rows[0].deliverables[0].status)

        assert not window.close(), "refused for now"
        assert cancels == [True], "but the run was told to stop"
        assert status() == "planned"

        window.run.runner._thread = None
        window.run.runner.finished.emit(done(started[0]), True)

        assert status() == "done", "the results were applied"
        assert core_settings.load(window._settings_path).window_geometry != "", "and then it closed"

    def test_a_close_stops_waiting_for_a_run_that_will_not_stop(
        self, window: DrivenWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A wedged worker must not be a window that cannot be closed."""
        from proingest.ui import run_controller as module

        monkeypatch.setattr(module, "SHUTDOWN_WAIT_MS", 1)
        window.set_batch(ingested(batch(row(), delivery_root=tmp_path), tmp_path))
        stub_runner(window, busy=True)
        window.run.runner.cancel = lambda: None  # type: ignore[method-assign]
        window.run.runner.shutdown = lambda deadline=None: None  # type: ignore[method-assign]
        window.action_run.trigger()

        assert not window.close()
        assert pump_until(lambda: core_settings.load(window._settings_path).window_geometry != "")

    def test_a_backup_that_fails_stops_the_open_and_says_so(
        self, window: DrivenWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Without the copy, the next autosave overwrites the only one there is."""
        saved = batchfile.save(batch(row(), name="on disk"), tmp_path / "m.pibatch")

        def refuse(path: Path) -> Path | None:
            raise PermissionError("read only")

        monkeypatch.setattr(batchfile, "backup", refuse)
        window.open_answer = saved
        window.action_open.trigger()

        assert window.problems and "Could not back up" in window.problems[0][0]
        assert not window._batch_open

    def test_opening_another_batch_asks_about_this_one_first(self, window: DrivenWindow) -> None:
        window.set_batch(batch(row(), name="first"))
        edit(window, "not finished yet")
        window.unsaved_answer = QMessageBox.StandardButton.Cancel
        window.open_answer = Path("/nowhere.pibatch")
        window.action_open.trigger()
        assert window.batch.name == "first"


class TestRunningABatch:
    """M5.5: what the window does before a job reaches a worker, and after one comes back.

    The pool has its own tests (`tests/test_runner.py`); `stub_runner` catches the jobs
    instead, because what these are about is the planning, the blocking and the banner.
    """

    def test_run_is_off_until_there_is_something_to_render(self, window: DrivenWindow) -> None:
        assert not window.action_run.isEnabled()
        window.set_batch(Batch())
        assert not window.action_run.isEnabled()
        window.set_batch(batch(row()))
        assert window.action_run.isEnabled()

    def test_a_run_plans_the_batch_and_hands_the_jobs_over(
        self, window: DrivenWindow, tmp_path: Path
    ) -> None:
        window.set_batch(ingested(batch(row(), delivery_root=tmp_path), tmp_path))
        started = stub_runner(window)
        window.action_run.trigger()

        assert started and [job.shot_code for job in started[0]] == ["MELT0001"] * 4
        assert [item.name for item in window.batch.rows[0].deliverables] == [job.name for job in started[0]]

    def test_a_batch_with_no_delivery_root_is_asked_once(self, window: DrivenWindow, tmp_path: Path) -> None:
        """Section 7: Run opens no dialog if the root is set, and prompts once if not."""
        window.set_batch(ingested(batch(row(), delivery_root=None), tmp_path))
        started = stub_runner(window)
        window.folder_answer = tmp_path
        window.action_run.trigger()

        assert window.batch.delivery_root == tmp_path
        assert len(started) == 1

    def test_refusing_to_name_a_delivery_root_renders_nothing(self, window: DrivenWindow) -> None:
        window.set_batch(batch(row(), delivery_root=None))
        started = stub_runner(window)
        window.action_run.trigger()
        assert started == []

    def test_a_batch_scope_error_stops_the_run_and_says_so(
        self, window: DrivenWindow, tmp_path: Path
    ) -> None:
        """FR-6: an error about the batch blocks it, and one about a row does not."""
        # A delivery root that is a file: QC-062 refuses it and nothing can be written.
        blocked = tmp_path / "not-a-folder"
        blocked.write_text("")
        window.set_batch(batch(fail(row()), delivery_root=blocked))
        started = stub_runner(window)
        window.action_run.trigger()

        assert started == []
        assert window.problems and "QC-0" in window.problems[0][1]
        assert window.bottom_tabs.currentIndex() == BOTTOM_TABS.index("Issues")

    def test_a_row_scope_error_holds_only_that_shot(self, window: DrivenWindow, tmp_path: Path) -> None:
        """User, 2026-10-07: a shot with missing media waits; every other shot renders."""
        window.set_batch(ingested(batch(fail(row()), row("MELT0002_pl01"), delivery_root=tmp_path), tmp_path))
        started = stub_runner(window)
        window.action_run.trigger()
        assert window.problems == []
        assert len(started) == 1 and {job.shot_code for job in started[0]} == {"MELT0002"}

    def test_a_skipped_row_s_error_does_not(self, window: DrivenWindow, tmp_path: Path) -> None:
        """A skipped row renders nothing, so what is wrong with it cannot reach a delivery."""
        broken = fail(row(skipped=True, skip_reason="not needed"))
        window.set_batch(ingested(batch(broken, row("MELT0002_pl01"), delivery_root=tmp_path), tmp_path))
        started = stub_runner(window)
        window.action_run.trigger()
        assert started and window.problems == []

    def test_a_turnover_with_no_color_session_still_runs(self, window: DrivenWindow, tmp_path: Path) -> None:
        """QC-008 went on 2026-10-07: a clip with no AMF is an ungraded clip, not a block."""
        window.set_batch(batch(row(), turnovers=[turnover(folder=tmp_path)], delivery_root=tmp_path))
        started = stub_runner(window)
        window.action_run.trigger()

        assert started and window.problems == []
        assert "QC-008" not in [result.rule_id for result in window.batch.turnovers[0].qc]

    @pytest.mark.skipif(sys.platform == "win32", reason="a Windows folder has no mode to make it read only")
    def test_an_unwritable_delivery_root_stops_the_run_with_a_popup(
        self, window: DrivenWindow, tmp_path: Path
    ) -> None:
        """User, 2026-10-07: "That's a blocker that requires a popup". The one thing that
        stops a run, named with its rule."""
        locked = tmp_path / "locked"
        locked.mkdir(mode=0o500)
        try:
            window.set_batch(batch(row(), delivery_root=locked / "delivery"))
            window.bottom_dock.setVisible(False)
            started = stub_runner(window)
            window.action_run.trigger()
        finally:
            locked.chmod(0o700)

        assert started == []
        assert len(window.problems) == 1
        title, text = window.problems[0]
        assert title == MUST_FIX_TITLE == "The run cannot start"
        assert text.startswith("batch: QC-062")
        assert window.run_strip.state == "empty"
        assert not window.bottom_dock.isHidden()

    def test_a_qc_151_from_the_last_run_does_not_stop_the_next(
        self, window: DrivenWindow, tmp_path: Path
    ) -> None:
        """Review, 2026-11-08: QC-151 is batch scope, and the must-fix popup used to refuse
        every Run after one, with nothing but an Export able to clear it."""
        built = ingested(batch(row(), delivery_root=tmp_path), tmp_path)
        built.qc.append(QCResult("QC-151", "error", "batch", "x.mp4: does not parse as a delivery name"))
        window.set_batch(built)
        started = stub_runner(window)
        window.action_run.trigger()

        assert window.problems == []
        assert len(started) == 1

    def test_one_turnover_s_held_shot_holds_no_other_turnover(
        self, window: DrivenWindow, tmp_path: Path
    ) -> None:
        """User, 2026-10-07: "nothing prevents rendering an entire batch or turnover"."""
        ready, waiting = turnover("turnover001"), turnover("turnover002")
        built = batch(
            row(),
            fail(row("MELT0002_pl01", turnover_id="turnover002")),
            turnovers=[ready, waiting],
            delivery_root=tmp_path,
        )
        ingested(built, tmp_path)
        window.set_batch(built)
        started = stub_runner(window)
        window.action_run.trigger()

        assert window.problems == []
        assert len(started) == 1 and {job.shot_code for job in started[0]} == {"MELT0001"}

    def test_a_batch_that_plans_nothing_says_so_rather_than_starting(
        self, window: DrivenWindow, tmp_path: Path
    ) -> None:
        # A session, so the turnover is not held back: this is about rows that plan
        # nothing, and a turnover that cannot run at all is the dialog above.
        window.set_batch(
            ingested(batch(row(skipped=True, skip_reason="not needed"), delivery_root=tmp_path), tmp_path)
        )
        started = stub_runner(window)
        window.action_run.trigger()

        assert started == []
        assert window.statusBar().currentMessage() == NOTHING_TO_RENDER

    def test_nothing_else_can_touch_the_batch_while_it_runs(
        self, window: DrivenWindow, tmp_path: Path
    ) -> None:
        """New and Open would swap the batch the run is writing into."""
        window.set_batch(ingested(batch(row(), delivery_root=tmp_path), tmp_path))
        stub_runner(window, busy=True)
        window.action_run.trigger()

        assert not window.action_run.isEnabled()
        assert not window.action_new.isEnabled()
        assert not window.action_open.isEnabled()
        assert not window.action_add_turnover.isEnabled()
        assert not window.action_toggle_skip.isEnabled()
        assert not window.batch_bar.delivery_root.isEnabled()
        assert window.action_stop.isEnabled()

    def test_no_cell_can_be_edited_while_it_runs(self, window: DrivenWindow, tmp_path: Path) -> None:
        """F14: an edit during a run changed the reports without changing the render."""
        window.set_batch(ingested(batch(row(), delivery_root=tmp_path), tmp_path))
        stub_runner(window, busy=True)
        window.action_run.trigger()
        shot = window.shot_model.index(0, SHOT, window.shot_model.index(0, 0))

        assert not window.shot_model.flags(shot) & Qt.ItemFlag.ItemIsEditable
        assert not window.shot_model.setData(shot, "MELT0099")
        assert window.batch.rows[0].shot_code == "MELT0001"

    def test_it_refuses_to_start_on_top_of_a_scan_or_another_run(
        self, window: DrivenWindow, tmp_path: Path
    ) -> None:
        """The toolbar greys Run in both states; this is the guard behind the button.

        Asked of the controller rather than the action, because a disabled `QAction`
        swallows a `trigger()` and would pass whether the guard is there or not.
        """
        window.set_batch(ingested(batch(row(), delivery_root=tmp_path), tmp_path))
        started = stub_runner(window, busy=True)
        stub_scanner(window, busy=True)
        window.run.start()
        assert started == []

        # And a second Run on top of the first, once the scan is out of the way.
        window.scanner._thread = None
        window.run.start()
        window.run.start()
        assert len(started) == 1

    def test_progress_reaches_the_status_bar_and_the_rows(self, window: DrivenWindow, tmp_path: Path) -> None:
        window.set_batch(ingested(batch(row(), delivery_root=tmp_path), tmp_path))
        started = stub_runner(window, busy=True)
        window.action_run.trigger()
        window.run.progressed(Progress(started[0][0].name, "frame", 112, 224))
        window.run.refresh()

        assert "%" in window.statusBar().currentMessage()
        assert window.progress.isVisible() or window.progress.value() > 0
        assert window.shot_model.state_for(window.batch.rows[0]) is RowState.RENDERING

    def test_all_four_surfaces_report_the_same_run(self, window: DrivenWindow, tmp_path: Path) -> None:
        """Section 7.1: the strip's bar for the batch, its line for the step, the
        status bar for the numbers, the Progress column for the shot. One `RunProgress`
        behind all four, so they cannot disagree about how far along the run is."""
        window.set_batch(ingested(batch(row(), delivery_root=tmp_path), tmp_path))
        started = stub_runner(window, busy=True)
        window.action_run.trigger()
        window.run.progressed(Progress(started[0][0].name, "started", 0, 100))
        window.run.progressed(Progress(started[0][0].name, "frame", 50, 100))
        window.run.refresh()

        percent = window.run.progress.percent  # type: ignore[union-attr]
        assert window.run_strip.state == "running"
        assert window.run_strip.bar.value() == percent
        assert window.run_strip.line.text() == f"{RENDERING} {started[0][0].name}"
        assert f"{percent}%" in window.statusBar().currentMessage()

    def test_the_line_names_the_steps_either_side_of_the_pool(
        self, window: DrivenWindow, tmp_path: Path
    ) -> None:
        """Planning and writing the spreadsheets both block the UI thread, so a run
        that said nothing about them would look like a window that had stopped."""
        window.set_batch(ingested(batch(row(), delivery_root=tmp_path), tmp_path))
        said: list[str] = []
        window.run_strip.say = said.append  # type: ignore[assignment]
        started = stub_runner(window)
        window.action_run.trigger()
        finish_run(window, done(started[0]), False)

        assert said[0] == CHECKING_BATCH
        assert "Planning 1 shots" in said
        # A run that delivered builds its turnover's stringout in the same step as the
        # spreadsheets, and says so (OQ-38, 2026-09-25).
        assert said[-1] in (WRITING_REPORTS, BUILDING_STRINGOUT)

    def test_a_run_that_delivered_makes_the_user_folders(self, window: DrivenWindow, tmp_path: Path) -> None:
        window.set_batch(ingested(batch(row(), delivery_root=tmp_path), tmp_path))
        started = stub_runner(window)
        window.action_run.trigger()
        finish_run(window, done(started[0]), False)

        assert (tmp_path / "User_Generated").is_dir() and (tmp_path / "User_Uploads").is_dir()

    def test_a_run_that_delivered_writes_the_plate_metadata_csv(
        self, window: DrivenWindow, tmp_path: Path
    ) -> None:
        """OQ-120: in the shot folder, with the columns Settings lists."""
        window.settings.metadata_columns = ["Shot Code", "Element", "Location"]
        window.set_batch(ingested(batch(row(), delivery_root=tmp_path), tmp_path))
        started = stub_runner(window)
        window.action_run.trigger()
        finish_run(window, done(started[0]), False)

        written = tmp_path / "MELT" / "MELT0001" / "MELT0001_metadata_v01.csv"
        assert written.read_text(encoding="utf-8").splitlines() == [
            "Shot Code,Element,Location",
            "MELT0001,pl01,",
        ]

    def test_a_run_that_delivered_nothing_makes_no_user_folders(
        self, window: DrivenWindow, tmp_path: Path
    ) -> None:
        window.set_batch(ingested(batch(row(), delivery_root=tmp_path), tmp_path))
        started = stub_runner(window)
        window.action_run.trigger()
        finish_run(window, done(started[0], "failed"), False)

        assert not (tmp_path / "User_Generated").exists()

    def test_a_run_that_never_starts_takes_the_strip_away_again(
        self, window: DrivenWindow, tmp_path: Path
    ) -> None:
        """A bar left over a batch that was refused is a run that never happened."""
        window.set_batch(batch(row(skipped=True, skip_reason="not needed"), delivery_root=tmp_path))
        stub_runner(window)
        window.action_run.trigger()

        assert window.run_strip.state == "empty"

    def test_a_blocked_batch_takes_the_strip_away_too(self, window: DrivenWindow, tmp_path: Path) -> None:
        blocked = tmp_path / "not-a-folder"
        blocked.write_text("")
        window.set_batch(batch(fail(row()), delivery_root=blocked))
        stub_runner(window)
        window.action_run.trigger()

        assert window.run_strip.state == "empty"

    def test_stop_asks_the_pool_to_stop_and_then_asks_nothing_else(
        self, window: DrivenWindow, tmp_path: Path
    ) -> None:
        window.set_batch(ingested(batch(row(), delivery_root=tmp_path), tmp_path))
        stub_runner(window, busy=True)
        window.action_run.trigger()
        cancelled: list[bool] = []
        window.run.runner.cancel = lambda: cancelled.append(True)  # type: ignore[method-assign]
        window.action_stop.trigger()

        assert cancelled == [True]

    def test_what_comes_back_is_written_onto_the_rows(self, window: DrivenWindow, tmp_path: Path) -> None:
        window.set_batch(ingested(batch(row(), delivery_root=tmp_path), tmp_path), tmp_batch_path(window))
        started = stub_runner(window)
        window.action_run.trigger()
        finish_run(window, done(started[0]), False)

        assert {item.status for item in window.batch.rows[0].deliverables} == {"done"}
        assert window.shot_model.state_for(window.batch.rows[0]) is RowState.DONE

    def test_the_banner_says_what_landed_and_where_the_exports_went(
        self, window: DrivenWindow, tmp_path: Path
    ) -> None:
        window.set_batch(ingested(batch(row(), delivery_root=tmp_path), tmp_path))
        started = stub_runner(window)
        window.action_run.trigger()
        finish_run(window, done(started[0]), False)

        assert not window.run_strip.banner.isHidden()
        assert "Batch complete: 4 done, 0 failed, 0 skipped." in window.run_strip.banner.text()
        reports = naming.reports_dir(tmp_path, "MELT")
        assert str(reports) in window.run_strip.banner.text()
        assert sorted(path.name.split("_")[0] for path in reports.iterdir()) == ["qc", "shot"]

    def test_a_stopped_run_says_so_rather_than_calling_itself_complete(
        self, window: DrivenWindow, tmp_path: Path
    ) -> None:
        window.set_batch(ingested(batch(row(), delivery_root=tmp_path), tmp_path))
        started = stub_runner(window)
        window.action_run.trigger()
        finish_run(window, done(started[0], status="skipped"), True)

        assert window.run_strip.banner.text().startswith("Run stopped: 0 done, 0 failed, 4 skipped.")

    def test_the_link_is_the_accent_rather_than_qt_s_own_blue(
        self, window: DrivenWindow, tmp_path: Path
    ) -> None:
        """Written into the anchor because nothing else can reach it: a stylesheet
        cannot select an anchor inside a QLabel, and it overrides the palette that
        could. Without it the path is #0000ff on a #1b1e23 band."""
        window.set_batch(ingested(batch(row(), delivery_root=tmp_path), tmp_path))
        started = stub_runner(window)
        window.action_run.trigger()
        finish_run(window, done(started[0]), False)

        assert f'style="color:{LINK_COLOR}"' in window.run_strip.banner.text()

    def test_the_banner_link_opens_the_reports_folder(self, window: DrivenWindow, tmp_path: Path) -> None:
        window.set_batch(ingested(batch(row(), delivery_root=tmp_path), tmp_path))
        started = stub_runner(window)
        window.action_run.trigger()
        finish_run(window, done(started[0]), False)
        window.run_strip.link_activated.emit()

        assert window.opened_folders == [naming.reports_dir(tmp_path, "MELT")]

    def test_exports_that_cannot_be_written_are_reported_rather_than_faked(
        self, window: DrivenWindow, tmp_path: Path
    ) -> None:
        """A batch whose rows have no shot code has no show to file the reports under."""
        window.set_batch(batch(row("not_a_shot_name"), delivery_root=tmp_path))
        finish_run(window, [], False)

        assert window.problems and "show" in window.problems[0][1]
        assert "No exports were written." in window.run_strip.banner.text()

    def test_a_new_batch_clears_the_banner_of_the_last_one(
        self, window: DrivenWindow, tmp_path: Path
    ) -> None:
        window.set_batch(ingested(batch(row(), delivery_root=tmp_path), tmp_path))
        started = stub_runner(window)
        window.action_run.trigger()
        finish_run(window, done(started[0]), False)
        window.set_batch(Batch())

        assert not window.run_strip.banner.isVisible()
        assert window.run_strip.state == "empty"


class TestExportWithoutARun:
    """Export: both spreadsheets from the batch as it stands, and no worker started."""

    def test_it_is_greyed_until_there_are_rows(self, window: DrivenWindow) -> None:
        assert not window.action_export.isEnabled()
        window.set_batch(Batch())
        assert not window.action_export.isEnabled()
        window.set_batch(batch(row()))
        assert window.action_export.isEnabled()

    def test_it_writes_both_files_and_the_banner_names_the_folder(
        self, window: DrivenWindow, tmp_path: Path
    ) -> None:
        window.set_batch(batch(row(), delivery_root=tmp_path))
        started = stub_runner(window)
        window.action_export.trigger()

        reports = tmp_path / "MELT" / "_reports"
        names = sorted(path.name for path in reports.iterdir())
        assert [name.split("_")[0] for name in names] == ["qc", "shot"]
        assert started == []
        assert window.run_strip.state == "done"
        assert str(reports) in window.run_strip.banner.text()
        assert str(reports) in window.statusBar().currentMessage()

    def test_the_banner_link_opens_that_folder(self, window: DrivenWindow, tmp_path: Path) -> None:
        window.set_batch(batch(row(), delivery_root=tmp_path))
        window.action_export.trigger()
        window.run_strip.banner.linkActivated.emit("#reports")
        assert window.opened_folders == [tmp_path / "MELT" / "_reports"]

    def test_a_batch_with_no_delivery_root_is_asked_for_one(
        self, window: DrivenWindow, tmp_path: Path
    ) -> None:
        window.set_batch(batch(row(), delivery_root=None))
        window.folder_answer = tmp_path
        window.action_export.trigger()
        assert window.batch.delivery_root == tmp_path
        assert (tmp_path / "MELT" / "_reports").is_dir()

    def test_refusing_writes_nothing_and_says_nothing(self, window: DrivenWindow, tmp_path: Path) -> None:
        window.set_batch(batch(row(), delivery_root=None))
        window.action_export.trigger()
        assert window.run_strip.state == "empty"
        assert not (tmp_path / "MELT").exists()

    def test_it_reparses_names_under_the_settings_show_pattern(
        self, window: DrivenWindow, tmp_path: Path
    ) -> None:
        """Review, 2026-11-08: a run read names back under the Settings pattern and Export
        under the default, so an Export after a clean run called every name a custom show
        writes a QC-151."""
        window._settings.show_pattern = "[a-z]{2}"
        lower = row("mx0001_pl01", identity=identity_of("mx0001_pl01", "[a-z]{2}"))
        window.set_batch(ingested(batch(lower, delivery_root=tmp_path), tmp_path))
        started = stub_runner(window)
        window.action_run.trigger()
        finish_run(window, done(started[0]), False)
        assert "QC-151" not in rules_shown(window)

        window.action_export.trigger()

        assert window.run_strip.state == "done"
        assert "QC-151" not in rules_shown(window)
        assert [result.rule_id for result in window.batch.qc if result.rule_id == "QC-151"] == []


class TestTheDeliverablesTab:
    """Section 6.2: what the selected shot delivers, where, and in what state."""

    def test_it_is_empty_until_a_shot_is_selected(self, window: DrivenWindow) -> None:
        window.set_batch(batch(delivered(row())))
        assert window.deliverables.count == 0

    def test_it_lists_the_selected_shot_s_deliverables(self, window: DrivenWindow) -> None:
        window.set_batch(batch(delivered(row(), status="done")))
        window.shot_list.select_row(window.batch.rows[0])

        assert window.deliverables.count == 2
        first = window.deliverables.topLevelItem(0)
        assert first is not None
        assert first.text(deliverables.COLUMNS.index("Shot")) == "MELT0001"
        assert first.text(deliverables.COLUMNS.index("Kind")) == "raw_dir"
        assert first.text(deliverables.COLUMNS.index("Status")) == "done"
        assert first.text(deliverables.COLUMNS.index("Ver")) == "v01"

    def test_a_failed_check_is_named_by_its_rule(self, window: DrivenWindow) -> None:
        built = batch(delivered(row(), status="failed"))
        built.rows[0].deliverables[0].qc.append(QCResult("QC-104", "error", "deliverable", "short"))
        window.set_batch(built)
        window.shot_list.select_row(built.rows[0])
        first = window.deliverables.topLevelItem(0)
        assert first is not None
        assert first.text(deliverables.COLUMNS.index("Failed")) == "QC-104"

    def test_a_shot_that_has_never_run_says_so_rather_than_showing_nothing(
        self, window: DrivenWindow
    ) -> None:
        window.set_batch(batch(row()))
        window.shot_list.select_row(window.batch.rows[0])
        assert window.deliverables.count == 0
        note = window.deliverables.topLevelItem(0)
        assert note is not None and note.text(0) == deliverables.NO_DELIVERABLES

    def test_it_follows_a_run_writing_statuses_back(self, window: DrivenWindow) -> None:
        """The same refresh the metadata pane gets, so a finished run reaches it."""
        window.set_batch(batch(delivered(row(), status="planned")))
        window.shot_list.select_row(window.batch.rows[0])
        window.batch.rows[0].deliverables[0].status = "done"
        window.show_results()
        first = window.deliverables.topLevelItem(0)
        assert first is not None
        assert first.text(deliverables.COLUMNS.index("Status")) == "done"

    def test_double_clicking_a_line_opens_its_folder(self, window: DrivenWindow) -> None:
        window.set_batch(batch(delivered(row())))
        window.shot_list.select_row(window.batch.rows[0])
        first = window.deliverables.topLevelItem(0)
        assert first is not None
        window.deliverables.itemActivated.emit(first, 0)
        assert window.opened_folders == [Path("/delivery")]

    def test_sizes_read_as_a_person_reads_them(self) -> None:
        assert deliverables.size_text(0) == ""
        assert deliverables.size_text(512) == "512 B"
        assert deliverables.size_text(12_300) == "12 KB"
        assert deliverables.size_text(1_234_000) == "1.2 MB"
        assert deliverables.size_text(64_000_000_000) == "64 GB"


class TestTheMetadataPane:
    """M5.6. The window's half of it: where the pane gets its updates from, which is
    the thing the plan said to decide first. `tests/test_metadata.py` has the rest."""

    def test_it_starts_empty_and_says_so(self, window: DrivenWindow) -> None:
        window.set_batch(batch(row()))
        assert not window.metadata.placeholder.isHidden()
        assert window.metadata.placeholder.text() == NO_SELECTION

    def test_selecting_a_row_fills_it(self, window: DrivenWindow) -> None:
        window.set_batch(batch(row()))
        window.shot_list.select_row(window.batch.rows[0])
        assert [box.title for box in window.metadata._boxes] == [
            "Identity",
            "Source media",
            "Frame rate",
            "Range",
            "Color",
            "Turnover",
            "QC",
        ]

    def test_selecting_two_rows_shows_what_they_agree_on(self, window: DrivenWindow) -> None:
        window.set_batch(batch(row(), row("MELT0002_pl01", record_in=224)))
        window.shot_list.selectAll()
        text = pane_text(window)
        assert "2 shots selected" in window.metadata.summary.text()
        assert f"Clip name: {MIXED}" in text
        assert "Show: MELT" in text

    def test_selecting_a_turnover_header_shows_the_turnover_alone(self, window: DrivenWindow) -> None:
        window.set_batch(batch(row()))
        header = window.shot_list.proxy.index(0, 0)
        window.shot_list.setCurrentIndex(header)
        assert [box.title for box in window.metadata._boxes] == ["Turnover"]

    def test_a_committed_cell_refreshes_the_pane(self, window: DrivenWindow) -> None:
        """The selection has not moved, so a pane on that signal alone would be showing
        the value the editor just replaced."""
        window.set_batch(batch(row()))
        window.shot_list.select_row(window.batch.rows[0])
        assert "Current in/out: 8 - 231" in pane_text(window)
        set_in(window, "20")
        assert "Current in/out: 20 - 231" in pane_text(window)

    def test_a_finished_run_refreshes_the_pane(self, window: DrivenWindow, tmp_path: Path) -> None:
        """QC-150 and QC-151 are written by `apply_results`, so the QC section is only
        right after it."""
        window.set_batch(ingested(batch(row(), delivery_root=tmp_path), tmp_path))
        window.shot_list.select_row(window.batch.rows[0])
        started = stub_runner(window)
        window.action_run.trigger()
        finish_run(window, done(started[0], status="failed"), False)

        assert "Results: none" not in pane_text(window)

    def test_a_finished_run_reparses_names_under_the_settings_show_pattern(
        self, window: DrivenWindow, tmp_path: Path
    ) -> None:
        """The plan named the deliverables with the settings pattern; the reparse after
        the run must use the same one, or every name fails QC-151 as unparseable."""
        window._settings.show_pattern = "[a-z]{2}"
        lower = row("mx0001_pl01", identity=identity_of("mx0001_pl01", "[a-z]{2}"))
        window.set_batch(ingested(batch(lower, delivery_root=tmp_path), tmp_path))
        started = stub_runner(window)
        window.action_run.trigger()
        finish_run(window, done(started[0]), False)

        assert "QC-151" not in rules_shown(window)

    def test_a_new_batch_empties_the_pane(self, window: DrivenWindow) -> None:
        window.set_batch(batch(row()))
        window.shot_list.select_row(window.batch.rows[0])
        window.set_batch(Batch())
        assert window.metadata._boxes == []

    def test_a_rule_id_brings_the_issues_dock_forward(self, window: DrivenWindow) -> None:
        window.set_batch(batch(fail(row())))
        window.shot_list.select_row(window.batch.rows[0])
        window.metadata.issue_clicked.emit("QC-012")

        assert window.bottom_tabs.currentIndex() == BOTTOM_TABS.index("Issues")
        current = window.issues.currentItem()
        assert current is not None and current.text(1) == "QC-012"

    def test_ctrl_i_is_what_toggles_it(self, window: DrivenWindow) -> None:
        assert window.action_metadata.shortcut() == QKeySequence("Ctrl+I")
        assert window.action_metadata.isCheckable()

    def test_the_log_tab_follows_the_same_selection(self, window: DrivenWindow) -> None:
        """FR-13's filter by row needs a shot code, which only the list knows (M5.8.2)."""
        window.set_batch(batch(row(), row("MELT0002_pl01", record_in=224)))
        window.shot_list.select_row(window.batch.rows[1])
        assert window.log_view.selected_only.isEnabled()
        assert window.log_view.selected_only.toolTip().endswith("MELT0002")

    def test_a_selection_spanning_two_shots_leaves_the_log_filter_unavailable(
        self, window: DrivenWindow
    ) -> None:
        """There is no one row to filter by, so the box says there is none."""
        window.set_batch(batch(row(), row("MELT0002_pl01", record_in=224)))
        window.shot_list.selectAll()
        assert not window.log_view.selected_only.isEnabled()

    def test_the_pane_is_not_movable_out_of_its_place(self, window: DrivenWindow) -> None:
        """Section 1 calls it a fixed width reading surface, not a second workspace."""
        features = window.metadata_dock.features()
        assert features & QDockWidget.DockWidgetFeature.DockWidgetClosable
        assert not features & QDockWidget.DockWidgetFeature.DockWidgetFloatable
        assert not features & QDockWidget.DockWidgetFeature.DockWidgetMovable

    def test_what_the_editor_collapsed_is_remembered(self, window: DrivenWindow, tmp_path: Path) -> None:
        window.set_batch(batch(row()))
        window.shot_list.select_row(window.batch.rows[0])
        next(box for box in window.metadata._boxes if box.title == "Range").set_open(False)
        window.close()

        reopened = DrivenWindow(window._settings_path)
        assert reopened.metadata.collapsed == ["Range"]


class TestTheRunStrip:
    """The widget itself. UI_SPEC section 7.1: three states and only ever one of them."""

    def test_a_strip_that_has_seen_no_run_is_nothing_at_all(self, qt_app: QApplication) -> None:
        """Hidden rather than an empty band: the height belongs to the list until a
        run wants it."""
        strip = RunStrip()
        assert strip.state == "empty"
        assert strip.isHidden()

    def test_a_run_shows_the_bar_and_the_line(self, qt_app: QApplication) -> None:
        strip = RunStrip()
        strip.start()
        strip.set_percent(40)
        strip.say("Rendering MELT0001_pl01_raw_4k_v01")

        assert strip.state == "running"
        assert strip.bar.value() == 40
        assert strip.line.text() == "Rendering MELT0001_pl01_raw_4k_v01"

    def test_the_banner_replaces_the_bar_rather_than_joining_it(self, qt_app: QApplication) -> None:
        """A banner from the last run above the bar of this one is two answers to the
        same question."""
        strip = RunStrip()
        strip.start()
        strip.show_banner("Batch complete: 4 done, 0 failed, 0 skipped.")

        assert strip.state == "done"
        assert strip.running_side.isHidden()

    def test_a_second_run_puts_the_last_one_s_banner_away(self, qt_app: QApplication) -> None:
        strip = RunStrip()
        strip.show_banner("Batch complete: 4 done, 0 failed, 0 skipped.")
        strip.start()

        assert strip.state == "running"
        assert strip.banner.isHidden()

    def test_a_new_run_starts_the_bar_from_nothing(self, qt_app: QApplication) -> None:
        strip = RunStrip()
        strip.start()
        strip.set_percent(80)
        strip.say("Rendering MELT0001_pl01_raw_4k_v01")
        strip.start()

        assert strip.bar.value() == 0
        assert strip.line.text() == ""

    def test_a_percentage_outside_the_bar_is_clamped_rather_than_refused(self, qt_app: QApplication) -> None:
        strip = RunStrip()
        strip.start()
        strip.set_percent(140)
        assert strip.bar.value() == 100

    def test_the_link_in_the_banner_is_forwarded(self, qt_app: QApplication) -> None:
        clicked: list[bool] = []
        strip = RunStrip()
        strip.link_activated.connect(lambda: clicked.append(True))
        strip.show_banner('Exports written to <a href="#reports">/tmp/x</a>')
        strip.banner.linkActivated.emit("#reports")

        assert clicked == [True]


class TestSavingTheLogs:
    """A button on the Log tab and a File menu item: every kept log as one CSV to send."""

    @pytest.fixture
    def logs(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
        folder = tmp_path / "logs"
        folder.mkdir()
        (folder / "proingest.log").write_text("2026-09-23 10:00:00,000 ERROR   proingest.ui: it broke\n")
        monkeypatch.setattr(paths, "log_dir", lambda: folder)
        return folder

    def test_the_button_writes_the_csv(self, window: DrivenWindow, logs: Path, tmp_path: Path) -> None:
        window.log_answer = tmp_path / "out.csv"
        window.log_view.save_button.click()
        text = window.log_answer.read_text(encoding="utf-8")
        assert "ABOUT,ProIngest," in text and "it broke" in text
        assert "1 log lines" in window.statusBar().currentMessage()

    def test_the_menu_item_is_live_with_no_batch(
        self, window: DrivenWindow, logs: Path, tmp_path: Path
    ) -> None:
        """The one action that has to work when nothing else does."""
        action = actions(window)[SAVE_TEXT]
        assert action.isEnabled()
        window.log_answer = tmp_path / "menu.csv"
        action.trigger()
        assert window.log_answer.is_file()

    def test_the_csv_holds_the_qc_results_the_dock_shows_at_their_own_level(
        self, window: DrivenWindow, logs: Path, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        """What blocks the run and why, from a log someone sends (user, 2026-09-28)."""
        batch = Batch(delivery_root=tmp_path, turnovers=[Turnover("t1", tmp_path / "Turnover121")])
        batch.turnovers[0].qc = [QCResult("QC-020", "warning", "turnover", "is yuv420p (8 bit)")]
        batch.qc = [QCResult("QC-062", "error", "batch", "no delivery root")]
        window.set_batch(batch)
        handler = logsetup.file_handler(logs)
        logging.getLogger().addHandler(handler)
        try:
            with caplog.at_level(logging.INFO):
                window.log_answer = tmp_path / "out.csv"
                window.log_view.save_button.click()
        finally:
            logging.getLogger().removeHandler(handler)
            handler.close()
        with window.log_answer.open(newline="", encoding="utf-8") as handle:
            rows = [(row[1], row[3]) for row in csv.reader(handle) if row[2] == "proingest.core.qc"]
        assert rows == [
            ("ERROR", "when the logs were saved: batch: QC-062 no delivery root (blocks the run)"),
            ("WARNING", "when the logs were saved: Turnover121: QC-020 is yuv420p (8 bit)"),
            ("ERROR", "when the logs were saved: QC summary: 1 errors, 1 warnings, 0 info; 1 block the run"),
        ]

    def test_cancelling_writes_nothing(self, window: DrivenWindow, logs: Path, tmp_path: Path) -> None:
        window.log_answer = None
        window.log_view.save_button.click()
        assert not list(tmp_path.glob("*.csv"))

    def test_a_folder_that_cannot_be_written_says_so(
        self, window: DrivenWindow, logs: Path, tmp_path: Path
    ) -> None:
        window.log_answer = tmp_path / "missing" / "out.csv"
        window.log_view.save_button.click()
        assert [title for title, _ in window.problems] == ["Logs not saved"]


def land(job: DeliverableJob) -> None:
    """A job's file under its final name, the way a finished render leaves it (D11)."""
    job.destination.parent.mkdir(parents=True, exist_ok=True)
    job.destination.mkdir() if job.kind == "raw_dir" else job.destination.touch()


def statuses_on_disk(path: Path) -> list[str]:
    return [item.status for item in batchfile.load(path, reconcile=False).rows[0].deliverables]


class TestARunThatDies:
    """Review, 2026-11-08 (E1): reopening after a crash shows the state on disk (PRD line 197)
    and the next Run neither renders a landed file again nor at the next version."""

    def test_the_batch_is_written_with_the_run_in_flight_before_a_worker_starts(
        self, window: DrivenWindow, tmp_path: Path
    ) -> None:
        saved = tmp_batch_path(window)
        window.set_batch(ingested(batch(row(), delivery_root=tmp_path), tmp_path), saved)
        on_disk_at_start: list[list[str]] = []
        started = stub_runner(window)
        original = window.run.runner.start

        def start(jobs: list[DeliverableJob], workers: int = 4) -> None:
            on_disk_at_start.append(statuses_on_disk(saved))
            original(jobs, workers)

        window.run.runner.start = start  # type: ignore[method-assign]
        window.action_run.trigger()

        assert started and on_disk_at_start == [["rendering"] * len(started[0])]
        assert {item.status for item in window.batch.rows[0].deliverables} == {"planned"}, (
            "the open batch is not marked: the list draws rendering from the live run"
        )

    def test_a_crash_mid_run_reopens_as_what_landed_and_finishes_at_the_same_version(
        self, window: DrivenWindow, tmp_path: Path
    ) -> None:
        """Case A: the disk held the batch before the plan, so the next Run saw v01 and
        rendered the whole shot again at v02, leaving the v01 files orphaned."""
        saved = tmp_batch_path(window)
        window.set_batch(ingested(batch(row(), delivery_root=tmp_path), tmp_path), saved)
        started = stub_runner(window)
        window.action_run.trigger()
        first = started[0]
        land(first[0])  # one file lands, then the app dies with no results applied

        reopened = batchfile.load(saved)
        assert [item.status for item in reopened.rows[0].deliverables] == ["done"] + ["planned"] * (
            len(first) - 1
        )
        window.set_batch(reopened, saved)
        window.action_run.trigger()
        assert [job.destination for job in started[1]] == [job.destination for job in first[1:]]
        assert {job.version for job in started[1]} == {1}

    def test_a_batch_saved_during_the_run_does_not_hold_the_landed_files_back(
        self, window: DrivenWindow, tmp_path: Path
    ) -> None:
        """Case B: Save during a run writes the plan; files that land after it said
        planned, were planned again, and the render refused their occupied names (QC-100)."""
        saved = tmp_batch_path(window)
        window.set_batch(ingested(batch(row(), delivery_root=tmp_path), tmp_path), saved)
        started = stub_runner(window)
        window.action_run.trigger()
        assert window.save_batch()
        assert set(statuses_on_disk(saved)) == {"planned"}
        land(started[0][0])

        window.set_batch(batchfile.load(saved, reconcile=False), saved)
        window.action_run.trigger()
        assert [job.destination for job in started[1]] == [job.destination for job in started[0][1:]]

    def test_a_resumed_run_that_dies_resumes_again(self, window: DrivenWindow, tmp_path: Path) -> None:
        """Run 1 is stopped with two left skipped; run 2 lands one of them and dies."""
        saved = tmp_batch_path(window)
        window.set_batch(ingested(batch(row(), delivery_root=tmp_path), tmp_path), saved)
        started = stub_runner(window)
        window.action_run.trigger()
        first = started[0]
        for job in first[:2]:
            land(job)
        finish_run(window, done(first[:2]) + done(first[2:], "skipped"), cancelled=True)
        window.autosave.flush()
        assert statuses_on_disk(saved) == ["done", "done"] + ["skipped"] * (len(first) - 2)

        window.action_run.trigger()
        second = started[1]
        assert [job.destination for job in second] == [job.destination for job in first[2:]]
        assert statuses_on_disk(saved) == ["done", "done"] + ["rendering"] * len(second)
        land(second[0])

        window.set_batch(batchfile.load(saved), saved)
        window.action_run.trigger()
        assert [job.destination for job in started[2]] == [job.destination for job in second[1:]]
        assert {job.version for job in started[2]} == {1}

    def test_a_batch_that_was_never_saved_still_runs(self, window: DrivenWindow, tmp_path: Path) -> None:
        window.set_batch(ingested(batch(row(), delivery_root=tmp_path), tmp_path))
        started = stub_runner(window)
        window.action_run.trigger()
        assert started and window.problems == []

    def test_a_batch_file_that_cannot_be_written_does_not_stop_the_run(
        self, window: DrivenWindow, tmp_path: Path
    ) -> None:
        blocker = tmp_path / "a file"
        blocker.write_text("")
        window.set_batch(ingested(batch(row(), delivery_root=tmp_path), tmp_path), blocker / "melt.pibatch")
        started = stub_runner(window)
        window.action_run.trigger()
        assert started and window.problems == []


def slow_build(window: DrivenWindow, built: list[str]) -> Callable[..., Deliverable | None]:
    """A stringout build that runs until it is stopped, as a long one does."""

    def build(
        _batch: Batch, turnover: Turnover, *_args: object, cancel: Callable[[], bool], **_kw: object
    ) -> None:
        built.append(turnover.turnover_id)
        deadline = time.monotonic() + 10
        while not cancel() and time.monotonic() < deadline:
            time.sleep(0.01)
        return None

    return build


class TestStoppingTheStringouts:
    """Review, 2026-11-08 (E2): the stringouts after a render, and a heading's Build
    Stringout, ran on a thread nothing could stop, with Stop grayed and a close waiting."""

    def run_to_the_stringouts(
        self, window: DrivenWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, built: list[str]
    ) -> None:
        two = [turnover("t1"), turnover("t2")]
        rows = [row("MELT0001_pl01", turnover_id="t1"), row("MELT0002_pl01", turnover_id="t2")]
        window.set_batch(ingested(batch(*rows, turnovers=two, delivery_root=tmp_path), tmp_path))
        started = stub_runner(window)
        window.action_run.trigger()
        monkeypatch.setattr(stringout, "build", slow_build(window, built))
        window.run.background = Background(window.run)
        finish_run(window, done(started[0]), False)
        assert pump_until(lambda: bool(built))

    def test_stop_is_live_while_they_build_and_stops_them(
        self, window: DrivenWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        built: list[str] = []
        self.run_to_the_stringouts(window, tmp_path, monkeypatch, built)
        assert window.action_stop.isEnabled()
        window.action_stop.trigger()
        assert STOPPING_STRINGOUT in window.statusBar().currentMessage()
        assert not window.action_stop.isEnabled(), "pressed once"
        assert pump_until(lambda: not window.run.busy)

        assert built == ["t1"], "the second turnover's stringout is skipped"
        text = window.statusBar().currentMessage()
        assert text.startswith("Run stopped") and "Exports written to" in text, "the reports still are"

    def test_closing_during_them_stops_them_and_then_closes(
        self, window: DrivenWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        built: list[str] = []
        self.run_to_the_stringouts(window, tmp_path, monkeypatch, built)
        assert not window.close(), "it waits for the stringout to stop and the reports"
        assert pump_until(lambda: core_settings.load(window._settings_path).window_geometry != "")
        assert built == ["t1"]

    def test_a_heading_s_build_stringout_can_be_stopped(
        self, window: DrivenWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        built: list[str] = []
        window.set_batch(ingested(batch(row(), delivery_root=tmp_path), tmp_path))
        monkeypatch.setattr(stringout, "build", slow_build(window, built))
        window.run.background = Background(window.run)
        window.run.build_stringout(window.batch.turnovers[0])
        assert pump_until(lambda: bool(built))
        assert window.action_stop.isEnabled()
        window.action_stop.trigger()
        assert pump_until(lambda: not window.run.busy)
        assert window.statusBar().currentMessage() == STRINGOUT_STOPPED
        assert window.problems == []

    def test_the_reports_after_them_are_not_a_step_stop_reaches(
        self, window: DrivenWindow, tmp_path: Path
    ) -> None:
        window.set_batch(ingested(batch(row(), delivery_root=tmp_path), tmp_path))
        started = stub_runner(window)
        window.action_run.trigger()
        stops: list[bool] = []

        def reports(batch: Batch, pattern: str) -> Path:
            stops.append(window.run.stoppable)
            return tmp_path

        window.run._write_reports = reports  # type: ignore[method-assign]
        finish_run(window, done(started[0], "failed"), False)
        assert stops == [False]


class TestStopAfterAStoppedRun:
    def test_stop_is_live_through_the_next_run_s_pre_flight(
        self, window: DrivenWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Review, 2026-11-08 (E4): the pool's stop flag was reset only once the next
        run reached the pool, so Stop stayed grayed through its pre-flight and plan."""
        window.set_batch(ingested(batch(row(), delivery_root=tmp_path), tmp_path))
        started = stub_runner(window, busy=True)
        window.run.runner.cancel = lambda: None  # type: ignore[method-assign]
        window.action_run.trigger()
        window.action_stop.trigger()
        window.run.runner._cancelled = True  # what `Runner.cancel` leaves behind
        window.run.runner._thread = None
        finish_run(window, done(started[0], "skipped"), cancelled=True)

        seen: list[bool] = []
        preflight = qc.preflight

        def watched(checked: Batch) -> None:
            seen.append(window.run.stoppable)
            preflight(checked)

        monkeypatch.setattr(qc, "preflight", watched)
        window.action_run.trigger()
        assert seen == [True]


class TestClosingRefusedAfterTheWait:
    def test_a_close_refused_at_the_unsaved_question_is_forgotten(
        self, window: DrivenWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Review, 2026-11-08 (E5): after Cancel the window closed itself when the run ended,
        and a later close skipped the wait for the run."""
        from proingest.ui import run_controller as module

        monkeypatch.setattr(module, "SHUTDOWN_WAIT_MS", 1)
        window.set_batch(ingested(batch(row(), delivery_root=tmp_path), tmp_path))
        edit(window, "never saved")
        window.unsaved_answer = QMessageBox.StandardButton.Cancel
        started = stub_runner(window, busy=True)
        window.run.runner.cancel = lambda: None  # type: ignore[method-assign]
        window.action_run.trigger()

        assert not window.close()
        assert pump_until(lambda: not window.run._close_wait.isActive())
        assert not window.run.wait_expired and not window.run._closing_after_run

        window.run.runner._thread = None
        finish_run(window, done(started[0]), True)
        assert core_settings.load(window._settings_path).window_geometry == "", "still open"


class TestNothingStartsAfterTheClose:
    def test_results_that_arrive_after_shutdown_are_dropped(
        self, window: DrivenWindow, tmp_path: Path
    ) -> None:
        """Review, 2026-11-08 (E6): a timed out close could leave the pool's answer queued,
        which then applied results and started the reports after the window had gone."""
        window.set_batch(ingested(batch(row(), delivery_root=tmp_path), tmp_path))
        started = stub_runner(window)
        window.action_run.trigger()
        window.run.runner.shutdown = lambda deadline=None: None  # type: ignore[method-assign]
        window.run.shutdown()
        reports: list[object] = []

        def write(batch: Batch, pattern: str) -> Path:
            reports.append(batch)
            return tmp_path

        window.run._write_reports = write  # type: ignore[method-assign]
        finish_run(window, done(started[0]), False)
        assert reports == []
        assert {item.status for item in window.batch.rows[0].deliverables} == {"planned"}


class TestTheFixitLinkIsLocked:
    def test_it_is_off_while_a_run_has_the_batch(self, window: DrivenWindow, tmp_path: Path) -> None:
        """Review, 2026-11-08 (E7): it read and wrote the batch while a run's steps on another
        thread changed it; only a scan locked it."""
        window.set_batch(ingested(batch(row(), delivery_root=tmp_path), tmp_path))
        assert window.fixit_link.isEnabled()
        stub_runner(window, busy=True)
        window.action_run.trigger()
        assert not window.fixit_link.isEnabled()
        window.open_fixit_report()
        assert window.opened_pages == []


class TestTheCsvViewTab:
    """UI_SPEC section 6.4: the turnover's files, six columns collapsed, every CSV column on
    request, read only while the tab is in view (user, 2026-11-11: "Please build option A")."""

    def scanned(self, window: DrivenWindow, tmp_path: Path) -> Batch:
        turnover, rows = scan.scan_turnover(
            handover_folder(tmp_path), "t1", scan.ScanSettings(rules=media_fixtures.SMALL_RULES)
        )
        found = Batch(name="melt", turnovers=[turnover], rows=rows)
        window.set_batch(found)
        return found

    def show(self, window: DrivenWindow) -> None:
        window.bottom_tabs.setCurrentIndex(BOTTOM_TABS.index("CSV View"))

    def test_nothing_is_read_until_the_tab_is_shown(self, window: DrivenWindow, tmp_path: Path) -> None:
        self.scanned(window, tmp_path)
        assert window.handover_view.table.topLevelItemCount() == 0
        self.show(window)
        assert window.handover_view.table.topLevelItemCount() == 7

    def test_collapsed_it_shows_six_columns_and_expanded_every_one(
        self, window: DrivenWindow, tmp_path: Path
    ) -> None:
        self.scanned(window, tmp_path)
        self.show(window)
        view = window.handover_view
        table = view.table
        visible = [
            table.headerItem().text(c) for c in range(table.columnCount()) if not table.isColumnHidden(c)
        ]
        assert visible == ["File Name", "Shot", "Shot Type", "Timeline", "AMF", "CLF"]
        view.toggle.click()
        assert not any(table.isColumnHidden(c) for c in range(table.columnCount()))
        assert view.toggle.text() == "Show 6 columns"
        view.toggle.click()
        assert table.isColumnHidden(6)

    def test_a_problem_cell_says_why_in_its_tooltip(self, window: DrivenWindow, tmp_path: Path) -> None:
        self.scanned(window, tmp_path)
        self.show(window)
        table = window.handover_view.table
        count = table.topLevelItemCount()
        items = [found for i in range(count) if (found := table.topLevelItem(i)) is not None]
        (item,) = [found for found in items if found.text(0) == "MELT0002_pl01"]
        assert item.text(2) == "cp02, twice"
        assert item.toolTip(2).endswith("Make one cp03.")
        assert item.foreground(2).color().name() == "#cf5a52"

    def test_a_scan_reads_the_turnover_again(self, window: DrivenWindow, tmp_path: Path) -> None:
        found = self.scanned(window, tmp_path)
        self.show(window)
        before = window.handover_view.shown
        turnover = found.turnovers[0]
        window._take_scanned(turnover, list(found.rows_for(turnover.turnover_id)), {})
        assert window.handover_view.shown is not before

    def test_refresh_view_reads_the_folder_again_without_a_scan(
        self, window: DrivenWindow, tmp_path: Path
    ) -> None:
        """User, 2026-11-11: a handover fixed on disk shows on Refresh View, not only after a re-scan."""
        found = self.scanned(window, tmp_path)
        self.show(window)
        view = window.handover_view
        assert view.refresh_button.isEnabled()
        (found.turnovers[0].folder / "MELT0001_pl01_0_ClipGraph_CorrectorNode_1.clf").unlink()
        assert view.shown is not None and view.shown.clips[0].clf.tone == "ok", "still what was read"
        view.refresh_button.click()
        assert view.shown is not None and view.shown.clips[0].clf.text == "missing"

    def test_before_a_scan_it_asks_for_one(self, window: DrivenWindow) -> None:
        """User, 2026-11-11: the CSV shows once a scan is complete; until then, this line."""
        window.set_batch(Batch(name="empty"))
        self.show(window)
        view = window.handover_view
        assert view.title.text() == "Run a scan on a turnover."
        assert view.table.columnCount() == 0 and view.pinned.isHidden()
        assert not view.refresh_button.isEnabled()

    def test_a_turnover_being_scanned_again_says_so(self, window: DrivenWindow, tmp_path: Path) -> None:
        found = self.scanned(window, tmp_path)
        self.show(window)
        turnover = found.turnovers[0]
        window._rescanning[turnover.turnover_id] = (turnover, list(found.rows_for(turnover.turnover_id)))
        window.refresh_handover()
        view = window.handover_view
        assert view.title.text().startswith("Scanning ") and view.shown is None
        assert not view.refresh_button.isEnabled()
        window._take_scanned(turnover, list(found.rows_for(turnover.turnover_id)), {})
        assert window.handover_view.shown is not None, "read again once the scan is in"
        assert view.refresh_button.isEnabled()

    def test_file_name_stays_in_view_scrolled_sideways(self, window: DrivenWindow, tmp_path: Path) -> None:
        """User, 2026-11-11: the name has to stay pinned across all the CSV's columns."""
        self.scanned(window, tmp_path)
        self.show(window)
        view = window.handover_view
        view.resize(700, 400)
        view.show()
        view.toggle.click()
        table, pinned = view.table, view.pinned
        assert not pinned.isHidden() and pinned.model() is table.model()
        assert pinned.selectionModel() is table.selectionModel(), "one selection, two views"
        shown = [c for c in range(table.columnCount()) if not pinned.isColumnHidden(c)]
        assert shown == [0] and pinned.viewport().width() == table.columnWidth(0)
        assert pinned.horizontalScrollBar().maximum() == 0, "no sideways scroll of its own"
        table.horizontalScrollBar().setValue(table.horizontalScrollBar().maximum())
        assert table.horizontalScrollBar().value() > 0
        assert pinned.geometry().left() == table.frameWidth(), "it does not scroll with the table"
        table.setColumnWidth(0, 300)
        assert pinned.columnWidth(0) == 300 and pinned.width() == 300 + pinned.frameWidth()


class TestTheCsvViewPicker:
    """User, 2026-11-11: a batch of several turnovers is paged in the tab, and the tab says
    when a folder has moved on from its scan."""

    def two(self, window: DrivenWindow, tmp_path: Path) -> Batch:
        turnovers, rows = [], []
        for turnover_id in ("t1", "t2"):
            turnover, found = scan.scan_turnover(handover_folder(tmp_path / turnover_id), turnover_id, READS)
            turnovers.append(turnover)
            rows.extend(found)
        made = Batch(name="two", turnovers=turnovers, rows=rows)
        window.set_batch(made)
        window.bottom_tabs.setCurrentIndex(BOTTOM_TABS.index("CSV View"))
        return made

    def test_it_lists_every_turnover_and_starts_at_the_first(
        self, window: DrivenWindow, tmp_path: Path
    ) -> None:
        self.two(window, tmp_path)
        view = window.handover_view
        assert view.turnovers.count() == 2 and view.turnovers.currentIndex() == 0
        assert not view.previous.isEnabled() and view.next.isEnabled()

    def test_next_selects_the_next_turnover_in_the_shot_list(
        self, window: DrivenWindow, tmp_path: Path
    ) -> None:
        made = self.two(window, tmp_path)
        view = window.handover_view
        view.next.click()
        assert window.shot_list.selected_turnover() is made.turnovers[1]
        assert view.turnovers.currentIndex() == 1 and view.shown is not None
        assert view.shown.folder == made.turnovers[1].folder
        assert view.previous.isEnabled() and not view.next.isEnabled()

    def test_picking_from_the_list_does_the_same(self, window: DrivenWindow, tmp_path: Path) -> None:
        made = self.two(window, tmp_path)
        window.handover_view.turnovers.activated.emit(1)
        assert window.shot_list.selected_turnover() is made.turnovers[1]

    def test_selecting_in_the_shot_list_moves_the_picker(self, window: DrivenWindow, tmp_path: Path) -> None:
        made = self.two(window, tmp_path)
        window.shot_list.select_row(next(iter(made.rows_for("t2"))))
        assert window.handover_view.turnovers.currentIndex() == 1

    def test_no_turnovers_no_picker(self, window: DrivenWindow) -> None:
        window.set_batch(Batch(name="empty"))
        window.bottom_tabs.setCurrentIndex(BOTTOM_TABS.index("CSV View"))
        assert window.handover_view.turnovers.isHidden()

    def test_a_csv_changed_on_disk_says_so_and_re_scan_scans_it(
        self, window: DrivenWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        made = self.two(window, tmp_path)
        view = window.handover_view
        assert view.notice.isHidden()
        folder = made.turnovers[0].folder
        media_fixtures.make_meta_csv(folder / "metadata.csv", [("MELT0001_pl01", "MELT0001", "pl01")])
        view.refresh_button.click()
        assert not view.notice.isHidden()
        assert view.notice_text.text().startswith("The metadata CSV has changed since the scan.")
        rescanned: list[list[Turnover]] = []
        monkeypatch.setattr(window, "rescan", rescanned.append)
        view.rescan_button.click()
        assert rescanned == [[made.turnovers[0]]]


class TestOpeningOffTheUiThread:
    """Review, 2026-11-08 (E3): opening a batch stat'ed every deliverable, every turnover
    folder and both roots on the UI thread, which on a Drive mount froze the window."""

    def test_the_disk_checks_run_elsewhere_and_the_strip_says_so(
        self, window: DrivenWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        saved = batchfile.save(batch(row(), name="on disk", delivery_root=tmp_path), tmp_path / "m.pibatch")
        window.disk = Background(window)
        here = threading.get_ident()
        ran_on: list[int] = []
        reconcile = batchfile.reconcile_with_filesystem

        def recorded(b: Batch) -> None:
            ran_on.append(threading.get_ident())
            reconcile(b)

        monkeypatch.setattr(batchfile, "reconcile_with_filesystem", recorded)
        window.open_answer = saved
        window.action_open.trigger()
        assert window.run_strip.line.text().startswith("Opening m.pibatch")
        assert not window.action_open.isEnabled(), "locked while it reads"
        assert pump_until(lambda: window.batch_open)
        assert ran_on and ran_on[0] != here
        assert window.batch.name == "on disk" and window.run_strip.state == "empty"

    def test_a_missing_root_is_still_asked_about(self, window: DrivenWindow, tmp_path: Path) -> None:
        saved = batchfile.save(batch(row(), delivery_root=tmp_path / "gone"), tmp_path / "m.pibatch")
        window.open_answer = saved
        window.action_open.trigger()
        assert window.problems == [
            ("Delivery root is missing", f"{tmp_path / 'gone'} is not there any more.")
        ]
        assert window.folders_asked == ["Delivery root"]

    def test_a_file_that_is_not_a_batch_is_still_refused(self, window: DrivenWindow, tmp_path: Path) -> None:
        bad = tmp_path / "bad.pibatch"
        bad.write_text("not json")
        window.open_answer = bad
        window.action_open.trigger()
        assert window.problems and window.problems[0][0] == "Could not open batch"
        assert not window.batch_open

    def test_a_drop_is_checked_elsewhere(
        self, window: DrivenWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        window.set_batch(batch(row()))
        window.disk = Background(window)
        here = threading.get_ident()
        ran_on: list[int] = []

        def is_turnover_folder(_path: Path) -> bool:
            ran_on.append(threading.get_ident())
            return False

        monkeypatch.setattr(scan, "is_turnover_folder", is_turnover_folder)
        window.add_turnovers([tmp_path])
        assert pump_until(lambda: not window.disk.busy)
        assert ran_on and ran_on[0] != here
        assert window.problems and window.problems[0][0] == "Skipped 1 of 1"


def stub_scanner(window: DrivenWindow, busy: bool = False) -> list[list[tuple[Path, str]]]:
    """Catch what would have been handed to the worker thread, and say whether it is busy.

    The scanner has its own tests; what these are about is which folders the window
    decides to send, which is a question the thread cannot help answer.
    """
    started: list[list[tuple[Path, str]]] = []
    window.scanner.start = lambda folders, settings, probe_cache=None: started.append(folders)  # type: ignore[method-assign]
    if busy:
        # `busy` is "there is a thread", so a thread that was never started is the
        # smallest honest way to say so, and it goes out with the window.
        window.scanner._thread = QThread(window.scanner)
    return started


def stub_runner(window: DrivenWindow, busy: bool = False) -> list[list[DeliverableJob]]:
    """Catch what would have been handed to the pool, and say whether it is running.

    The runner has its own tests; what these are about is what the window planned and
    what it does with the answer, neither of which a process pool helps establish.
    """
    started: list[list[DeliverableJob]] = []

    def start(jobs: list[DeliverableJob], workers: int = 4) -> None:
        started.append(jobs)
        if busy:
            # `busy` is "there is a thread", so a thread that was never started is the
            # smallest honest way to say so, and it goes out with the window. Set from
            # inside `start` because a runner already busy would refuse the run.
            window.run.runner._thread = QThread(window.run.runner)
            window.update_state()

    window.run.runner.start = start  # type: ignore[method-assign]
    return started


def finish_run(window: DrivenWindow, written: list[Deliverable], cancelled: bool = False) -> None:
    """The pool coming back, through the signal the window actually listens on.

    Emitted rather than calling the slot, because the connection is part of what these
    tests are about: a run whose results reached nothing would still pass otherwise.
    """
    window.run.runner.finished.emit(written, cancelled)


def done(jobs: list[DeliverableJob], status: str = "done") -> list[Deliverable]:
    """What the pool hands back for jobs that all ended the same way."""
    written = []
    for job in jobs:
        deliverable = job.to_deliverable()
        deliverable.status = status  # type: ignore[assignment]
        deliverable.frame_count = job.frame_count
        written.append(deliverable)
    return written


def rules_shown(window: DrivenWindow) -> set[str]:
    """The rule IDs the Issues dock is showing right now."""
    items = [window.issues.topLevelItem(i) for i in range(window.issues.count)]
    return {item.text(1) for item in items if item is not None}


def tmp_batch_path(window: DrivenWindow) -> Path:
    """Beside the window's temporary settings file, which is already in `tmp_path`."""
    return window._settings_path.with_name("melt.pibatch")


def pane_text(window: DrivenWindow) -> str:
    """The metadata pane as `key: value`, which is what it is easiest to assert against."""
    return as_text(window.metadata.sections)


def set_in(window: DrivenWindow, text: str) -> None:
    """Commit the In cell the way the delegate does, through the proxy."""
    proxy = window.shot_list.proxy
    index = proxy.index(0, IN, proxy.index(0, 0))
    assert proxy.setData(index, text, Qt.ItemDataRole.EditRole)


def edit(window: DrivenWindow, notes: str) -> None:
    """Commit a Notes cell the way the delegate does, through the proxy."""
    proxy = window.shot_list.proxy
    index = proxy.index(0, NOTES, proxy.index(0, 0))
    assert proxy.setData(index, notes, Qt.ItemDataRole.EditRole)


class TestThePolishPass:
    """Polish, 2026-11-11: the toolbar's primary action, numeric headers over their numbers,
    and Settings' number fields without the arrowless steppers the theme left them."""

    def test_run_is_the_toolbar_s_accent(self, window: DrivenWindow) -> None:
        run = window.toolbar.widgetForAction(window.action_run)
        assert run is not None and run.objectName() == "toolbar_run"
        assert "#toolbar_run" in ui_app.theme()

    def test_numeric_headers_align_with_their_numbers(self, window: DrivenWindow) -> None:
        model = window.shot_model
        right = int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        assert model.headerData(IN, Qt.Orientation.Horizontal, Qt.ItemDataRole.TextAlignmentRole) == right
        assert model.headerData(SHOT, Qt.Orientation.Horizontal, Qt.ItemDataRole.TextAlignmentRole) is None

    def test_settings_number_fields_have_no_steppers(self, window: DrivenWindow) -> None:
        dialog = window.settings_dialog()
        spins = dialog.findChildren(QSpinBox)
        assert spins and all(spin.buttonSymbols() == QSpinBox.ButtonSymbols.NoButtons for spin in spins)


READS = scan.ScanSettings(rules=media_fixtures.SMALL_RULES)


class Held(Background):
    """A reader that holds each read until the test lets it land, for the races below."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.pending: list[tuple[Callable[[], object], Callable[[object], None]]] = []

    @property
    def busy(self) -> bool:
        return bool(self.pending)

    def run(self, work: Callable[[], object], then: Callable[[object], None]) -> None:
        assert not self.pending, "one read at a time"
        self.pending.append((work, then))

    def land(self) -> None:
        work, then = self.pending.pop(0)
        then(work())


class TestCsvViewReadsInFlight:
    """Review, 2026-11-11: a read that lands late must never show under another turnover's
    name, and one made stale meanwhile (a scan, Refresh View) is dropped, not cached."""

    def batch_of(self, window: DrivenWindow, tmp_path: Path, ids: tuple[str, ...]) -> Batch:
        turnovers, rows = [], []
        for turnover_id in ids:
            turnover, found = scan.scan_turnover(handover_folder(tmp_path / turnover_id), turnover_id, READS)
            turnovers.append(turnover)
            rows.extend(found)
        made = Batch(name="reads", turnovers=turnovers, rows=rows)
        window.set_batch(made)
        return made

    def held(self, window: DrivenWindow) -> Held:
        reader = Held(window)
        window.handover_reader = reader
        window.bottom_tabs.setCurrentIndex(BOTTOM_TABS.index("CSV View"))
        return reader

    def test_a_turnover_waiting_for_a_read_shows_loading_not_the_last_one(
        self, window: DrivenWindow, tmp_path: Path
    ) -> None:
        made = self.batch_of(window, tmp_path, ("t1", "t2", "t3"))
        reader = self.held(window)
        reader.land()
        window.shot_list.select_turnover(made.turnovers[1])  # t2's read starts
        window.shot_list.select_turnover(made.turnovers[2])  # t3 waits for it
        view = window.handover_view
        assert view.shown is None and view.title.text() == LOADING
        reader.land()  # t2's read lands and t3's starts
        reader.land()
        shown = window.handover_view.shown
        assert shown is not None and shown.folder == made.turnovers[2].folder

    def test_a_rescan_keeps_the_turnover_in_view(self, window: DrivenWindow, tmp_path: Path) -> None:
        made = self.batch_of(window, tmp_path, ("t1", "t2"))
        window.bottom_tabs.setCurrentIndex(BOTTOM_TABS.index("CSV View"))
        view = window.handover_view
        view.next.click()
        second = made.turnovers[1]
        window._rescanning["t2"] = (second, list(made.rows_for("t2")))
        turnover, rows = scan.scan_turnover(second.folder, "t2", READS)
        window._take_scanned(turnover, rows, {})
        window._scan_finished()
        assert view.turnovers.currentIndex() == 1

    def test_refresh_view_during_another_read_is_not_lost(self, window: DrivenWindow, tmp_path: Path) -> None:
        made = self.batch_of(window, tmp_path, ("t1", "t2"))
        reader = self.held(window)
        reader.land()
        view = window.handover_view
        window.shot_list.select_turnover(made.turnovers[1])
        window.shot_list.select_turnover(made.turnovers[0])  # cached, while t2 reads
        before = view.shown
        window.reread_handover()
        reader.land()  # t2's read; then t1 is read again
        reader.land()
        assert view.shown is not None and view.shown is not before

    def test_a_read_from_before_a_scan_is_dropped(self, window: DrivenWindow, tmp_path: Path) -> None:
        made = self.batch_of(window, tmp_path, ("t1",))
        reader = self.held(window)
        first = made.turnovers[0]
        media_fixtures.make_meta_csv(first.folder / "metadata.csv", [("MELT0001_pl01", "MELT0001", "pl01")])
        window._rescanning["t1"] = (first, list(made.rows_for("t1")))
        turnover, rows = scan.scan_turnover(first.folder, "t1", READS)
        window._take_scanned(turnover, rows, {})
        window._scan_finished()
        reader.land()  # the read from before the scan: dropped, and read again
        reader.land()
        view = window.handover_view
        assert view.notice.isHidden(), "no false changed-since-the-scan line"

    def test_re_scan_greys_while_the_batch_is_locked(self, window: DrivenWindow, tmp_path: Path) -> None:
        self.batch_of(window, tmp_path, ("t1",))
        window.bottom_tabs.setCurrentIndex(BOTTOM_TABS.index("CSV View"))
        assert window.handover_view.rescan_button.isEnabled()
        locked = Held(window)
        locked.pending.append((lambda: None, lambda _result: None))  # a batch open in hand
        window.disk = locked
        window.update_state()
        assert not window.handover_view.rescan_button.isEnabled()


class TestStopDuringPlanning:
    """Review, 2026-11-11 (E1): Stop while planning refused the run, but the plan had already
    cleared the Re-run mark and replaced the v01 records with planned v02s, and the batch
    file said so. UI_SPEC section 7: the rows return to their previous state."""

    def test_the_rows_and_the_batch_file_are_as_they_were(
        self, window: DrivenWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        saved = tmp_batch_path(window)
        window.set_batch(ingested(batch(row(), delivery_root=tmp_path), tmp_path), saved)
        started = stub_runner(window)
        window.action_run.trigger()
        for job in started[0]:
            land(job)
        finish_run(window, done(started[0]))
        shot = window.batch.rows[0]
        shot.rerun = True
        before = [(item.name, item.status) for item in shot.deliverables]
        window.autosave.schedule()
        window.autosave.flush()

        planned = planner.plan_batch

        def plan_then_stop(*args: object) -> list[DeliverableJob]:
            jobs = planned(*args)  # type: ignore[arg-type]
            window.run.stop()
            return jobs

        monkeypatch.setattr(planner, "plan_batch", plan_then_stop)
        window.action_run.trigger()

        assert len(started) == 1, "the run did not start"
        assert shot.rerun, "Cancel Re-run is still there"
        assert [(item.name, item.status) for item in shot.deliverables] == before
        on_disk = batchfile.load(saved, reconcile=False).rows[0]
        assert on_disk.rerun and [(item.name, item.status) for item in on_disk.deliverables] == before


class TestAPendingAutosaveBeforeARun:
    """Review, 2026-11-11 (E2): an edit's autosave is written before the run's own steps
    start, rather than firing while planning writes the same file on another thread."""

    @pytest.mark.parametrize("start", ["run", "export", "stringout"])
    def test_it_is_written_first(
        self, window: DrivenWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, start: str
    ) -> None:
        saved = tmp_batch_path(window)
        window.set_batch(ingested(batch(row(), delivery_root=tmp_path), tmp_path), saved)
        edit(window, "typed just now")
        assert window.autosave.pending
        seen: list[bool] = []
        monkeypatch.setattr(
            window.run.background, "run", lambda work, then: seen.append(window.autosave.pending)
        )
        if start == "run":
            window.run.start()
        elif start == "export":
            window.run.export_reports()
        else:
            window.run.build_stringout(window.batch.turnovers[0])
        assert seen == [False]
        assert batchfile.load(saved, reconcile=False).rows[0].notes == "typed just now"

    def test_the_debounce_is_held_while_a_run_is_busy(self, window: DrivenWindow) -> None:
        window.set_batch(batch(row()), tmp_batch_path(window))
        window.run.runner._thread = QThread(window.run.runner)
        try:
            assert window.autosave._held()
        finally:
            window.run.runner._thread = None
        assert not window.autosave._held()


class TestClosingWaitsOnce:
    """Review, 2026-11-11 (E3): closing during a scan on a hung mount waited for the scan,
    then the CSV View read, then the run, then the window's disk step, one after another.
    Everything is asked to stop first, then all of them share one short deadline."""

    def test_every_worker_is_asked_first_and_shares_one_deadline(
        self, window: DrivenWindow, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        said: list[tuple[str, object]] = []
        monkeypatch.setattr(window.scanner, "cancel", lambda: said.append(("cancel scan", None)))
        monkeypatch.setattr(window.run, "begin_shutdown", lambda: said.append(("stop run", None)))
        for name, worker in (
            ("scanner", window.scanner),
            ("disk", window.disk),
            ("reader", window.handover_reader),
            ("run", window.run),
        ):
            monkeypatch.setattr(
                worker, "shutdown", lambda deadline=None, name=name: said.append((name, deadline))
            )
        window.close()

        asked = [what for what, _deadline in said]
        assert asked[:2] == ["cancel scan", "stop run"]
        assert asked[2:] == ["scanner", "disk", "reader", "run"]
        deadlines = {id(deadline) for _what, deadline in said[2:]}
        assert len(deadlines) == 1 and said[2][1] is not None

    def test_the_scan_waits_no_longer_than_any_other_worker(self) -> None:
        from proingest.ui import scanner as module

        assert not hasattr(module, "SHUTDOWN_WAIT_MS"), "it waits on the shared deadline"


class TestRelocateOnAnExpiredBuild:
    def test_new_folder_location_is_refused(self, window: DrivenWindow, tmp_path: Path) -> None:
        """Review, 2026-11-11 (E4): every other scan asked `_expired`; this one did not."""
        window.set_batch(batch(row()))
        window._expiry = released_days_ago(40)
        window.folder_answer = tmp_path
        window.relocate_turnover(window.batch.turnovers[0])
        assert window.folders_asked == [] and not window.scanner.busy
        assert len(window.expired_said) == 1


class TestChoosersDoNotStatTheMount:
    """Review, 2026-11-11 (E6): an `is_dir` on the UI thread before and after each chooser,
    which blocks on a hung mount. The dialog copes with a start folder that has gone."""

    def test_the_start_folder_is_not_checked(
        self, window: DrivenWindow, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def stat(_path: Path) -> bool:
            raise AssertionError("stat on the UI thread")

        monkeypatch.setattr(Path, "is_dir", stat)
        assert window._start_folder(Path("/gone/delivery")) == str(Path("/gone/delivery"))
        window._settings.last_folder = "/last"
        assert window._start_folder(None) == "/last"

    def test_a_chosen_folder_and_a_chosen_file_are_remembered_without_a_stat(
        self, window: DrivenWindow, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def stat(_path: Path) -> bool:
            raise AssertionError("stat on the UI thread")

        monkeypatch.setattr(Path, "is_dir", stat)
        window._remember(Path("/mount/turnover001"), folder=True)
        assert window._settings.last_folder == str(Path("/mount/turnover001"))
        window._remember(Path("/mount/batches/melt.pibatch"), folder=False)
        assert window._settings.last_folder == str(Path("/mount/batches"))


def test_the_csv_view_s_columns_cannot_be_dragged_under_the_pinned_one(window: DrivenWindow) -> None:
    """Review, 2026-11-11 (E9): the pinned File Name no longer lined up after a drag."""
    assert not window.handover_view.table.header().sectionsMovable()


class TestTheDisplayModeIsRememberedPerBatch:
    """Review, 2026-11-11 (E11): UI_SPEC section 2 says so, and nothing saved it (OQ-108)."""

    def test_a_pick_is_kept_on_the_batch_and_saved(self, window: DrivenWindow) -> None:
        saved = tmp_batch_path(window)
        window.set_batch(batch(row()), saved)
        window.set_display_mode(DisplayMode.SOURCE_TC)
        assert window.autosave.pending
        window.autosave.flush()
        window.set_batch(batch(row(), name="other"))
        assert window.shot_model.display_mode is DisplayMode.FRAMES, "a batch that never picked"
        window.set_batch(batchfile.load(saved), saved)
        assert window.shot_model.display_mode in (DisplayMode.SOURCE_TC,), "read back from the file"

    def test_a_value_it_does_not_know_opens_in_frames(self, window: DrivenWindow) -> None:
        made = batch(row())
        made.settings_overrides["display_mode"] = "Feet+Frames"
        window.set_batch(made)
        assert window.shot_model.display_mode is DisplayMode.FRAMES

    def test_a_pick_during_a_run_is_kept_once_it_ends(self, window: DrivenWindow) -> None:
        """Not written while another thread may be serializing the batch."""
        window.set_batch(batch(row()))
        window.run.runner._thread = QThread(window.run.runner)
        window.set_display_mode(DisplayMode.RECORD_TC)
        assert "display_mode" not in window.batch.settings_overrides
        window.run.runner._thread = None
        window.update_state()
        assert window.batch.settings_overrides["display_mode"] == DisplayMode.RECORD_TC.value


def test_a_refused_cancel_re_run_is_titled_in_us_spelling(
    window: DrivenWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review, 2026-11-11 (E13): "Re-run not cancelled"."""
    shot = row()
    monkeypatch.setattr(qc, "cancel_rerun_refusal", lambda _row, _pattern: "the files carry another name")
    window.set_batch(batch(shot))
    window.cancel_rerun([shot])
    assert [title for title, _text in window.problems] == ["Re-run not canceled"]


class TestAnUntitledBatchIsSavedBeforeItsReports:
    """Review, 2026-11-11 (E14): an unsaved new batch is `untitled`, and its reports are named
    after it, so two of them overwrote each other's QC log (OQ-109)."""

    def untitled(self, window: DrivenWindow, tmp_path: Path) -> Batch:
        made = ingested(batch(row(), delivery_root=tmp_path, name=DEFAULT_BATCH_NAME), tmp_path)
        window.set_batch(made)
        return made

    @pytest.mark.parametrize("action", ["run", "export"])
    def test_cancel_at_the_save_stops_it(self, window: DrivenWindow, tmp_path: Path, action: str) -> None:
        self.untitled(window, tmp_path)
        started = stub_runner(window)
        (window.start_run if action == "run" else window.export_reports)()
        assert window.save_asked == [DEFAULT_BATCH_NAME]
        assert started == [] and not (tmp_path / "MELT" / "_reports").exists()

    def test_a_save_names_the_batch_and_the_run_goes_ahead(
        self, window: DrivenWindow, tmp_path: Path
    ) -> None:
        self.untitled(window, tmp_path)
        window.save_answer = tmp_path / "melt_day1.pibatch"
        started = stub_runner(window)
        window.start_run()
        assert started and window.batch.name == "melt_day1" and window.batch_path is not None

    def test_a_named_or_saved_batch_is_not_asked(self, window: DrivenWindow, tmp_path: Path) -> None:
        window.set_batch(ingested(batch(row(), delivery_root=tmp_path), tmp_path))
        started = stub_runner(window)
        window.start_run()
        assert window.save_asked == [] and started


class TestASettingsFileThatCannotBeWritten:
    """Review, 2026-11-11 (E15): the OSError raised out of the Apply slot and out of the close."""

    def refuse(self, monkeypatch: pytest.MonkeyPatch) -> None:
        def save(*_args: object) -> None:
            raise OSError("read-only")

        monkeypatch.setattr(core_settings, "save", save)

    def test_apply_says_so_and_still_applies(
        self, window: DrivenWindow, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        self.refuse(monkeypatch)
        window.set_batch(batch(row()))
        window.settings_answer = QDialog.DialogCode.Accepted
        window.action_settings.trigger()
        assert [title for title, _text in window.problems] == ["Settings not saved"]
        assert qc.RULES_OVERRIDE_KEY in window.batch.settings_overrides

    def test_the_window_still_closes(self, window: DrivenWindow, monkeypatch: pytest.MonkeyPatch) -> None:
        self.refuse(monkeypatch)
        assert window.close()
        assert [title for title, _text in window.problems] == ["Window layout not saved"]
