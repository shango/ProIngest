"""The Ask tab, its cards and the model's install, in the window (ASSISTANT_PLAN 5.4 and 6;
tasks 5.1 to 5.8). Linux runs these with a scripted model: Ask is macOS only (OQ-111), so
each test that wants the tab says this machine could run it."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from build import model_pack
from proingest.core.assistant import gate, manual, modelfile
from proingest.core.assistant.backend import Message, OnText, ScriptedBackend, ToolCall, ToolSchema, Turn
from proingest.core.assistant.process import ModelStopped
from proingest.core.models import Deliverable, QCResult
from proingest.ui import ask as ui_ask
from proingest.ui import paths
from proingest.ui.ask_panel import ASK, YOU
from proingest.ui.background import Background, Inline
from proingest.ui.issues import ASK_ABOUT_THIS
from proingest.ui.main_window import MainWindow
from proingest.ui.scanner import Scanner
from proingest.ui.settings_dialog import SettingsDialog
from tests.fixtures.batches import batch, fail, row, turnover
from tests.test_assistant_manual import PAGES, make_pdf
from tests.test_runner import pump_until
from tests.test_ui_shell import DrivenWindow

MODEL = modelfile.InstalledModel(
    Path("/models/m"),
    modelfile.Manifest("mlx-community/Qwen3.6-35B-A3B-4bit", "38740b847e4cb78f", "mlx-lm==0.32.2", "x", ()),
)


class Turns:
    """The scripted model's next turns; a test appends before it asks."""

    def __init__(self) -> None:
        self.turns: list[Turn] = []
        self.backend: ScriptedBackend | None = None

    def make(self, model: modelfile.InstalledModel, thinking: bool) -> ScriptedBackend:
        self.backend = ScriptedBackend(())
        self.backend.turns = self.turns  # shared, so a test can append after the window is built
        return self.backend


@pytest.fixture
def turns(monkeypatch: pytest.MonkeyPatch) -> Turns:
    made = Turns()
    monkeypatch.setattr(ui_ask, "availability", lambda: gate.Availability(MODEL, ""))
    monkeypatch.setattr(ui_ask, "make_backend", made.make)
    return made


@pytest.fixture(autouse=True)
def inline(monkeypatch: pytest.MonkeyPatch) -> None:
    """The conversation and the install answer at once, so a test reads the result on the
    next line; `tests/test_background.py` is where the thread itself is tested."""
    monkeypatch.setattr(ui_ask, "Background", Inline)


def driven(qt_app: QApplication, tmp_path: Path) -> DrivenWindow:
    return DrivenWindow(tmp_path / "settings.json")


@pytest.fixture
def window(qt_app: QApplication, tmp_path: Path, turns: Turns) -> Iterator[DrivenWindow]:
    built = driven(qt_app, tmp_path)
    yield built
    built.log_view.detach()


def tabs(window: MainWindow) -> list[str]:
    return [window.bottom_tabs.tabText(i) for i in range(window.bottom_tabs.count())]


class TestWithoutAModel:
    def test_this_linux_machine_has_no_ask(self, qt_app: QApplication, tmp_path: Path) -> None:
        window = driven(qt_app, tmp_path)
        try:
            assert window.ask is None and ui_ask.ASK_TAB not in tabs(window)
            assert not window.issues.ask_enabled and not window.shot_list.ask_enabled
            dialog = window.settings_dialog()
            assert [dialog.list.item(i).text() for i in range(dialog.list.count())][-1] != "Ask"
        finally:
            window.log_view.detach()

    def test_a_mac_without_a_model_shows_the_settings_section(
        self, qt_app: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(ui_ask, "availability", lambda: gate.Availability(None, gate.NO_MODEL))
        monkeypatch.setattr(ui_ask, "model_files", list)
        window = driven(qt_app, tmp_path)
        try:
            assert window.ask is None
            dialog = window.settings_dialog()
            assert dialog.list.item(dialog.list.count() - 1).text() == "Ask"
            assert not dialog.remove_button.isEnabled()
        finally:
            window.log_view.detach()


class TestTheConversation:
    def test_the_tab_and_a_question(self, window: DrivenWindow, turns: Turns) -> None:
        assert tabs(window)[-1] == ui_ask.ASK_TAB
        assert window.issues.ask_enabled
        turns.turns.append(Turn("Nothing failed."))
        assert window.ask is not None and window.ask_panel is not None
        window.ask_panel.input.setText("What failed?")
        window.ask_panel.send.click()
        assert window.ask_panel.lines == [(YOU, "What failed?"), (ASK, "Nothing failed.")]
        assert window.ask_panel.input.isEnabled()

    def test_off_the_ui_thread_it_streams_then_answers(
        self, qt_app: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, turns: Turns
    ) -> None:
        """The app's own path: the conversation on a worker thread, its pieces queued back."""
        monkeypatch.setattr(ui_ask, "Background", Background)
        window = driven(qt_app, tmp_path)
        try:
            turns.turns.append(Turn("Two files were not made."))
            assert window.ask is not None and window.ask_panel is not None
            window.ask.ask("What failed?")
            assert not window.ask_panel.input.isEnabled()
            assert pump_until(lambda: not window.ask.busy)  # type: ignore[union-attr]
            assert window.ask_panel.lines[-1] == (ASK, "Two files were not made.")
            assert window.ask_panel.input.isEnabled() and window.ask.idle.isActive()
        finally:
            window.ask.shutdown() if window.ask is not None else None
            window.log_view.detach()

    def test_new_conversation_forgets(self, window: DrivenWindow, turns: Turns) -> None:
        turns.turns += [Turn("One."), Turn("Two.")]
        assert window.ask is not None and window.ask_panel is not None
        window.ask.ask("first")
        window.ask_panel.new.click()
        assert window.ask_panel.lines == []
        window.ask.ask("second")
        assert turns.backend is not None
        assert [m["role"] for m in turns.backend.prompts[1][0]] == ["system", "user"]

    def test_a_model_that_stopped_is_said_and_not_raised(
        self, qt_app: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        class Stopped:
            def generate(
                self, messages: Sequence[Message], tools: Sequence[ToolSchema], on_text: OnText | None
            ) -> Turn:
                raise ModelStopped("the model process ended (exit code 9)")

            def count_tokens(self, messages: Sequence[Message], tools: Sequence[ToolSchema]) -> int:
                return 1

        monkeypatch.setattr(ui_ask, "availability", lambda: gate.Availability(MODEL, ""))
        monkeypatch.setattr(ui_ask, "make_backend", lambda model, thinking: Stopped())
        window = driven(qt_app, tmp_path)
        try:
            assert window.ask is not None and window.ask_panel is not None
            window.ask.ask("hello")
            assert window.ask_panel.lines[-1] == (
                ASK,
                "Ask stopped: the model process ended (exit code 9). Ask again to start it.",
            )
            assert window.ask_panel.input.isEnabled()
        finally:
            window.log_view.detach()


def turnover_on_disk(tmp_path: Path) -> tuple[Path, Path]:
    folder = tmp_path / "turnover161_10_28_26_x"
    folder.mkdir()
    (folder / "extra.mov").write_bytes(b"x")
    return folder, folder / "extra.mov"


class TestCards:
    def open_batch(self, window: DrivenWindow, folder: Path) -> None:
        window.set_batch(batch(row(), turnovers=[turnover(folder=folder)]))

    def offer_set_aside(self, window: DrivenWindow, turns: Turns, folder: Path) -> None:
        call = ToolCall("propose_set_aside", {"turnover": folder.name, "file": "extra.mov", "why": "stray"})
        turns.turns += [Turn("", (call,)), Turn("I can set it aside.")]
        assert window.ask is not None
        window.ask.ask("What is extra.mov?")

    def test_do_it_sets_the_file_aside_and_waits_for_the_re_scan(
        self, window: DrivenWindow, turns: Turns, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        folder, clip = turnover_on_disk(tmp_path)
        self.open_batch(window, folder)
        self.offer_set_aside(window, turns, folder)
        assert window.ask is not None and window.ask_panel is not None
        (card,) = window.ask_panel.cards
        scanning = [False]
        monkeypatch.setattr(Scanner, "busy", property(lambda self: scanning[0]))
        monkeypatch.setattr(window, "rescan", lambda turnovers: scanning.__setitem__(0, True))
        card.do_it.click()
        assert not clip.exists() and (tmp_path / "turnover161_10_28_26_x_set_aside" / "extra.mov").exists()
        assert card.result.text() == f"Done. Re-scanning {folder.name}..."
        scanning[0] = False
        window.ask.scan_finished()
        assert card.result.text() == f"Done. After the re-scan, {folder.name} has nothing to fix."
        turns.turns.append(Turn("Good."))
        window.ask.ask("thanks")
        assert turns.backend is not None
        sent = turns.backend.prompts[-1][0][-1]["content"]
        assert sent.startswith(ui_ask.SINCE)
        assert "Ben pressed Do it on: Move extra.mov out of the turnover" in sent

    def test_no_leaves_the_file_and_tells_the_model(
        self, window: DrivenWindow, turns: Turns, tmp_path: Path
    ) -> None:
        folder, clip = turnover_on_disk(tmp_path)
        self.open_batch(window, folder)
        self.offer_set_aside(window, turns, folder)
        assert window.ask is not None and window.ask_panel is not None
        (card,) = window.ask_panel.cards
        card.no.click()
        assert clip.exists() and card.result.text() == "Not done."
        assert window.ask.notes == [f"Ben said no to: {window.ask.proposals[0].summary}."]

    def test_a_locked_batch_keeps_the_card_open(
        self, window: DrivenWindow, turns: Turns, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        folder, clip = turnover_on_disk(tmp_path)
        self.open_batch(window, folder)
        self.offer_set_aside(window, turns, folder)
        assert window.ask_panel is not None
        monkeypatch.setattr(MainWindow, "locked", property(lambda self: True))
        window.ask_panel.cards[0].do_it.click()
        assert clip.exists() and window.ask_panel.cards[0].open
        assert window.ask_panel.status.text() == ui_ask.BUSY

    def test_a_file_changed_since_is_refused(
        self, window: DrivenWindow, turns: Turns, tmp_path: Path
    ) -> None:
        folder, clip = turnover_on_disk(tmp_path)
        self.open_batch(window, folder)
        self.offer_set_aside(window, turns, folder)
        clip.write_bytes(b"longer now")
        assert window.ask_panel is not None
        card = window.ask_panel.cards[0]
        card.do_it.click()
        assert clip.exists()
        assert card.result.text() == "Not done: extra.mov has changed since Ask read it; ask again."

    def test_a_renamed_turnover_is_scanned_from_its_new_name(
        self, window: DrivenWindow, turns: Turns, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        folder = tmp_path / "collected files"
        folder.mkdir()
        self.open_batch(window, folder)
        new = "turnover161_10_28_26_ericscheid"
        call = ToolCall("propose_rename_turnover", {"turnover": folder.name, "new_name": new, "why": "w"})
        turns.turns += [Turn("", (call,)), Turn("Rename it?")]
        assert window.ask is not None and window.ask_panel is not None
        window.ask.ask("Why no stringout?")
        moved: list[Path] = []
        monkeypatch.setattr(Scanner, "busy", property(lambda self: bool(moved)))
        monkeypatch.setattr(window, "relocate_turnover_to", lambda turnover, to: moved.append(to))
        window.ask_panel.cards[0].do_it.click()
        assert moved == [tmp_path / new] and (tmp_path / new).is_dir() and not folder.exists()
        assert window.ask_panel.cards[0].result.text() == f"Done. Re-scanning {new}..."

    def test_an_app_action_goes_through_the_window(
        self, window: DrivenWindow, turns: Turns, tmp_path: Path
    ) -> None:
        folder, _ = turnover_on_disk(tmp_path)
        self.open_batch(window, folder)
        call = ToolCall("propose_action", {"action": "open_folder", "turnover": folder.name, "why": "look"})
        turns.turns += [Turn("", (call,)), Turn("Here it is.")]
        assert window.ask is not None and window.ask_panel is not None
        window.ask.ask("Where is it?")
        window.ask_panel.cards[0].do_it.click()
        assert window.opened_folders == [folder]
        assert window.ask_panel.cards[0].result.text() == "Opened."

    def test_a_shot_code_goes_through_the_shot_list(self, window: DrivenWindow, turns: Turns) -> None:
        shot = row("MELT0001_pl01")
        window.set_batch(batch(shot))
        call = ToolCall("propose_shot_code", {"shot": "MELT0001_pl01", "new_code": "MELT0002", "why": "w"})
        turns.turns += [Turn("", (call,)), Turn("Correct it?")]
        assert window.ask is not None and window.ask_panel is not None
        window.ask.ask("Is the code right?")
        window.ask_panel.cards[0].do_it.click()
        assert shot.shot_code_override == "MELT0002" and shot.shot_code == "MELT0002"
        assert window.ask_panel.cards[0].result.text() == "Done."


def failed_deliverable() -> Deliverable:
    return Deliverable("exr_4k", "a", Path("/d/a"), 1, status="failed")


class TestSpeakingFirst:
    def test_a_refused_run_brings_the_tab_forward(self, window: DrivenWindow, turns: Turns) -> None:
        window.set_batch(batch(row()))
        turns.turns.append(Turn("The delivery folder cannot be written."))
        refused = QCResult("QC-062", "error", "batch", "/Volumes/Out is not writable")
        window.ask_after_run(stopped=False, refused=refused)
        assert window.ask_panel is not None and turns.backend is not None
        assert window.bottom_tabs.currentWidget() is window.ask_panel
        assert window.ask_panel.lines == [(ASK, "The delivery folder cannot be written.")]
        assert turns.backend.prompts[0][0][1]["content"].startswith("ProIngest's run has just finished")

    def test_a_clean_or_stopped_run_says_nothing(self, window: DrivenWindow, turns: Turns) -> None:
        window.set_batch(batch(row()))
        window.ask_after_run(stopped=False)
        window.set_batch(batch(row(deliverables=[failed_deliverable()])))
        window.ask_after_run(stopped=True)
        assert turns.backend is not None and turns.backend.prompts == []


class TestAskAboutThis:
    def test_from_the_issues_dock(self, window: DrivenWindow, turns: Turns) -> None:
        window.set_batch(batch(fail(row())))
        turns.turns.append(Turn("The clip is missing."))
        menu = window.issues.menu_for(window.issues.topLevelItem(0))
        assert menu is not None
        (action,) = [a for a in menu.actions() if a.text() == ASK_ABOUT_THIS]
        action.trigger()
        assert window.ask_panel is not None
        assert window.ask_panel.lines[0][1].startswith("Explain this and how to fix it: MELT0001")
        assert "QC-012: media not found" in window.ask_panel.lines[0][1]

    def test_from_a_shot(self, window: DrivenWindow, turns: Turns) -> None:
        window.set_batch(batch(row()))
        turns.turns.append(Turn("Fine."))
        menu = window.shot_list.menu_for(
            window.shot_list.proxy.index(0, 0, window.shot_list.proxy.index(0, 0))
        )
        assert menu is not None
        (action,) = [a for a in menu.actions() if a.text() == ASK_ABOUT_THIS]
        action.trigger()
        assert window.ask_panel is not None and window.ask_panel.lines[0][1].startswith(
            "Tell me about MELT0001"
        )


class TestInstall:
    @pytest.fixture
    def mac(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, turns: Turns) -> Path:
        """A Mac that could run Ask, with its models folder in tmp_path."""
        models = tmp_path / "Models"
        monkeypatch.setattr(paths, "models_dir", lambda: models)
        monkeypatch.setattr(
            ui_ask,
            "availability",
            lambda: gate.availability(
                models, platform="darwin", machine="arm64", mac_version="15.1", runtime_present=lambda: True
            ),
        )
        return models

    def pack(self, tmp_path: Path) -> Path:
        folder = tmp_path / "src"
        folder.mkdir()
        (folder / "config.json").write_bytes(b"{}")
        return model_pack.pack_folder(
            folder,
            ["config.json"],
            tmp_path / "out",
            model_id="org/Tiny-4bit",
            revision="abcdef1234567890",
            runtime="mlx-lm==0.32.2",
            license="Apache-2.0",
        )

    def test_the_first_launch_installs_what_the_pkg_left(
        self, qt_app: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mac: Path
    ) -> None:
        pack = self.pack(tmp_path)
        monkeypatch.setattr(ui_ask, "model_files", lambda: [pack])
        window = DrivenWindow(tmp_path / "settings.json")
        try:
            assert (mac / "Tiny-4bit-abcdef1" / "config.json").exists()
            assert window.ask is not None and tabs(window)[-1] == ui_ask.ASK_TAB
            assert window.statusBar().currentMessage() == "Ask is ready, in the Details panel"
            assert window.install_strip.isHidden()
        finally:
            window.log_view.detach()

    def test_install_and_remove_from_settings(
        self, qt_app: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mac: Path
    ) -> None:
        monkeypatch.setattr(ui_ask, "model_files", list)
        window = driven(qt_app, tmp_path)
        try:
            assert window.ask is None
            dialog = window.settings_dialog()
            pack = self.pack(tmp_path)
            dialog.ask_model_file = lambda: pack  # type: ignore[method-assign]
            dialog.install_button.click()
            assert ui_ask.ASK_TAB in tabs(window)
            dialog = window.settings_dialog()
            assert dialog.remove_button.isEnabled()
            dialog.confirm_remove = lambda: True  # type: ignore[method-assign]
            dialog.remove_button.click()
            assert ui_ask.ASK_TAB not in tabs(window) and not window.issues.ask_enabled
            assert list(mac.iterdir()) == []
        finally:
            window.log_view.detach()

    def test_a_damaged_file_is_said_and_ask_stays_away(
        self, qt_app: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mac: Path
    ) -> None:
        monkeypatch.setattr(ui_ask, "model_files", list)
        window = driven(qt_app, tmp_path)
        try:
            damaged = tmp_path / "damaged.proingest-model"
            damaged.write_bytes(b"not a zip")
            window.install_model(damaged)
            assert window.ask is None
            assert window.statusBar().currentMessage().startswith("Ask could not be set up:")
        finally:
            window.log_view.detach()

    def test_the_first_launch_indexes_the_manual_left_beside_the_model(
        self, qt_app: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mac: Path
    ) -> None:
        pack = self.pack(tmp_path)
        pdf = make_pdf(tmp_path / "DaVinci_Resolve_21_Reference_Manual.pdf", PAGES)
        monkeypatch.setattr(ui_ask, "model_files", lambda: [pack])
        monkeypatch.setattr(ui_ask, "manual_files", lambda: [pdf])
        window = DrivenWindow(tmp_path / "settings.json")
        try:
            assert (mac / manual.INDEX_NAME).is_file()
            assert window.ask is not None
            assert "resolve_manual" in window.ask._conversation().tools
        finally:
            window.log_view.detach()


def test_the_settings_page_s_thinking_switch(window: DrivenWindow) -> None:
    def think(dialog: SettingsDialog) -> None:
        dialog._editors["app.ask_thinking"].setCurrentText("On")  # type: ignore[attr-defined]

    window.settings_edit = think
    window.settings_answer = window.settings_answer.Accepted
    before = window.ask
    window.open_settings()
    assert window.settings.ask_thinking and window.ask is not None and window.ask is not before
    assert window.ask.thinking
