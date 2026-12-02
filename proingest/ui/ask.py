"""Ask in the window: the conversation, its cards, and installing the model (ASSISTANT_PLAN
5.4, 6 and 7; tasks 5.1 to 5.7). macOS on Apple Silicon only (OQ-111): on any other
machine `availability()` says why not, and the window has no Ask tab and no Ask section.

The conversation runs off the UI thread, as the scan does (`background.Background`), and
talks to the model in its own process (`core/assistant/process.py`). A card is carried
out here, on the UI thread, through the window's own methods, so the batch's lock and
every refusal the menus have apply to Ask too (plan 6.3).
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import TYPE_CHECKING, cast

from PySide6.QtCore import QDeadlineTimer, QObject, QTimer, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QProgressBar, QPushButton, QWidget

from proingest.core.assistant import actions, failed_run, gate, manual, modelfile, prompt
from proingest.core.assistant.actions import Proposal, Refused
from proingest.core.assistant.backend import Backend
from proingest.core.assistant.loop import Conversation, Reply
from proingest.core.assistant.process import MlxFactory, ProcessBackend
from proingest.core.assistant.tools import Workspace, batch_summary, find_rows, read_tools
from proingest.core.models import QCResult, ShotRow, Turnover
from proingest.ui import paths, settings_form
from proingest.ui.ask_panel import ASK, YOU, AskPanel, Card
from proingest.ui.background import Background, Failure
from proingest.ui.issues import Issue

if TYPE_CHECKING:
    from proingest.ui.main_window import MainWindow

log = logging.getLogger(__name__)

ASK_TAB = "Ask"
LOADING = "Starting the model. The first answer takes a little longer..."
THINKING = "Thinking..."
BUSY = "Not now: ProIngest is scanning or running. Press Do it again when it has finished."
STOPPED = "Ask stopped: {reason}. Ask again to start it."
NO_MODEL_LINE = "No model is installed"
BACKUPS_SUFFIX = "_ask_backups"
UNSAVED_BACKUPS = "Ask backups"
"""Where a changed file is backed up when the batch has never been saved, so has no folder."""

SINCE = "What happened since your last answer:"


def availability() -> gate.Availability:
    """Whether Ask can run on this machine. A function so the window tests can say yes."""
    return gate.availability(paths.models_dir())


def make_backend(model: modelfile.InstalledModel, thinking: bool) -> Backend:
    """The model in its own process. A function so the window tests can script it."""
    return ProcessBackend(MlxFactory(model.folder, thinking))


def _install_folders() -> list[Path]:
    """Where the pkg was opened from, then beside the app. Never a search of the disk."""
    folders = modelfile.install_source_folders(paths.install_source_files())
    return [*folders, modelfile.beside_app(Path(sys.executable))]


def model_files() -> list[Path]:
    """Model files the pkg left for the first launch (plan 5.4)."""
    return modelfile.find_model_files(_install_folders())


def manual_files() -> list[Path]:
    """Resolve manual PDFs left beside the model file (plan 6.6, Q9)."""
    return manual.find_manuals(_install_folders())


def manual_index() -> Path:
    """The manual's index, beside the installed model, so it outlives the install folder."""
    return paths.models_dir() / manual.INDEX_NAME


def model_line(state: gate.Availability) -> str:
    if state.model is None:
        return NO_MODEL_LINE
    manifest = state.model.manifest
    return f"{manifest.model_id.split('/')[-1]}, revision {manifest.revision[:7]}"


def backup_root(batch_path: Path | None) -> Path:
    """`<batch>_ask_backups` beside the batch file (plan 6.3)."""
    if batch_path is None:
        return paths.app_data_dir() / UNSAVED_BACKUPS
    return batch_path.with_name(batch_path.stem + BACKUPS_SUFFIX)


def errors_in(turnover: Turnover, rows: list[ShotRow]) -> int:
    return sum(r.severity == "error" for r in turnover.qc) + sum(
        r.severity == "error" for row in rows for r in row.qc
    )


class AskController(QObject):
    piece = Signal(str)
    """A piece of the answer as it streams, emitted on the conversation's thread."""

    def __init__(self, window: MainWindow, panel: AskPanel, backend: Backend, thinking: bool) -> None:
        super().__init__(window)
        self.window = window
        self.panel = panel
        self.backend = backend
        self.thinking = thinking
        self.background = Background(self)
        self.conversation: Conversation | None = None
        self.proposals: list[Proposal] = []
        self.notes: list[str] = []
        """What Ben did with the cards since the model last spoke, told it with the next question."""

        self.awaiting: list[tuple[Card, str, str]] = []
        """Cards whose change is waiting on a re-scan: the card, the turnover's ID, what it said."""

        self.idle = QTimer(self)
        self.idle.setSingleShot(True)
        self.idle.timeout.connect(self.stop_model)
        self.piece.connect(panel.stream)
        panel.submitted.connect(self.ask)
        panel.cleared.connect(self.new_conversation)
        panel.card_answered.connect(self.answer_card)

    # --- the conversation ---------------------------------------------------------

    @property
    def busy(self) -> bool:
        return self.background.busy

    def new_conversation(self) -> None:
        if self.busy:
            return
        self.conversation = None
        self.proposals = []
        self.notes = []
        self.awaiting = []
        self.panel.clear()

    def _conversation(self) -> Conversation:
        if self.conversation is None:
            ws = Workspace(
                self.window.batch,
                log_dir=paths.log_dir(),
                show_pattern=settings_form.show_pattern_of(self.window.settings),
                manual=manual_index(),
            )
            tools = read_tools(ws) + actions.action_tools(ws)
            system = prompt.system_prompt(tools, batch_summary(ws.batch))
            self.conversation = Conversation(self.backend, tools, system)
        return self.conversation

    def ask(self, text: str, shown: str | None = None) -> bool:
        """Send a question; `shown` is what the panel shows as Ben's (empty: nothing)."""
        if self.busy:
            return False
        shown = text if shown is None else shown
        if shown:
            self.panel.say(YOU, shown)
        message = text
        if self.notes:
            message = "\n".join([SINCE, *(f"- {note}" for note in self.notes), "", text])
            self.notes = []
        conversation = self._conversation()
        self.idle.stop()
        running = not isinstance(self.backend, ProcessBackend) or self.backend.running
        self.panel.set_busy(True, THINKING if running else LOADING)
        self.panel.start_answer()
        self.background.run(lambda: conversation.ask(message, on_text=self.piece.emit), self._answered)
        return True

    def _answered(self, result: object) -> None:
        self.panel.set_busy(False)
        if isinstance(result, Failure):
            log.warning("ask: %s", result.error)
            self.panel.finish_answer("")
            self.panel.say(ASK, STOPPED.format(reason=result.error))
            return
        reply = cast(Reply, result)
        self.panel.finish_answer(reply.text)
        for proposal in reply.proposals:
            assert isinstance(proposal, Proposal)
            self.proposals.append(proposal)
            self.panel.add_card(proposal.summary, proposal.before, proposal.after, proposal.note)
        self.idle.start(self.window.settings.ask_idle_minutes * 60_000)

    def ask_about_row(self, row: ShotRow) -> None:
        name = row.shot_code or row.clip_name
        self.window.show_ask()
        self.ask(f"Tell me about {name} ({row.clip_name}): is anything wrong with it, and how do I fix it?")

    def ask_about_issue(self, issue: Issue) -> None:
        found = issue.result
        self.window.show_ask()
        self.ask(f"Explain this and how to fix it: {issue.label}, {found.rule_id}: {found.message}")

    def after_run(
        self, *, stopped: bool, reports_written: bool = True, refused: QCResult | None = None
    ) -> None:
        """Speak first after a failed run (plan 6.4): a new conversation from the opening."""
        summary = failed_run.failed_run(
            self.window.batch, stopped=stopped, refused=refused, reports_written=reports_written
        )
        if summary is None:
            return
        if self.busy:
            log.info("ask: the run failed while Ask was answering, so Ask did not speak first")
            return
        self.new_conversation()
        self.window.show_ask()
        self.ask(failed_run.opening(summary), shown="")

    # --- cards ----------------------------------------------------------------------

    def answer_card(self, number: int, yes: bool) -> None:
        proposal, card = self.proposals[number], self.panel.cards[number]
        if not card.open:
            return
        if not yes:
            card.settle("Not done.")
            self.notes.append(f"Ben said no to: {proposal.summary}.")
            return
        if self.window.locked:
            self.panel.status.setText(BUSY)
            return
        try:
            text = self._carry_out(proposal, card)
        except Refused as exc:
            text = f"Not done: {exc}."
        except OSError as exc:
            log.warning("ask: %s failed: %s", proposal.summary, exc)
            text = f"Not done: {exc}"
        card.settle(text)
        self.notes.append(f"Ben pressed Do it on: {proposal.summary}. {text}")

    def _turnover(self, proposal: Proposal) -> Turnover:
        found = next((t for t in self.window.batch.turnovers if t.turnover_id == proposal.turnover_id), None)
        if found is None:
            raise Refused("that turnover is no longer in the batch")
        return found

    def _row(self, proposal: Proposal) -> ShotRow:
        rows = find_rows(self.window.batch, proposal.clip)
        if not rows:
            raise Refused(f"{proposal.clip} is no longer in the batch")
        return rows[0]

    def _carry_out(self, proposal: Proposal, card: Card) -> str:
        window = self.window
        if proposal.kind == "app":
            return self._app_action(proposal, card)
        if proposal.kind == "shot_code":
            if not window.set_shot_code(self._row(proposal), proposal.after):
                raise Refused("the shot list did not take it")
            log.info("ask: %s (confirmed)", proposal.summary)
            return "Done."
        turnover = self._turnover(proposal)
        actions.apply_file_change(proposal, backup_root(window.batch_path))
        if proposal.kind == "rename_turnover":
            assert proposal.path is not None
            window.relocate_turnover_to(turnover, proposal.path.with_name(proposal.after))
            return self._await_scan(card, turnover, "Done.", proposal.after)
        window.rescan([turnover])
        return self._await_scan(card, turnover, "Done.")

    def _app_action(self, proposal: Proposal, card: Card) -> str:
        window = self.window
        action = proposal.action
        if action == "run":
            window.start_run()
            return "Started."
        if action == "save_logs":
            window.save_logs()
            return "Done."
        if action == "fixit_report":
            window.open_fixit_report()
            return "Opened."
        if action == "rescan_shot":
            row = self._row(proposal)
            window.rescan_row(row)
            return self._await_scan(card, self._turnover(proposal), "Started.")
        turnover = self._turnover(proposal)
        if action == "rescan_turnover":
            window.rescan_turnover(turnover)
            return self._await_scan(card, turnover, "Started.")
        if action == "build_stringout":
            window.build_stringout(turnover)
            return "Started."
        if action == "open_folder":
            window.open_folder(turnover.folder)
            return "Opened."
        raise Refused(f"{action} is not an action")

    def _await_scan(self, card: Card, turnover: Turnover, done: str, name: str = "") -> str:
        """`name` is the folder's new name after a rename; the turnover still has the old one."""
        name = name or turnover.folder.name
        if not self.window.scanner.busy:
            return f"{done} Re-scan {name} to see the result."
        self.awaiting.append((card, turnover.turnover_id, done))
        return f"{done} Re-scanning {name}..."

    def scan_finished(self) -> None:
        """Each card waiting on the re-scan says what it found, and the model is told."""
        batch = self.window.batch
        for card, turnover_id, done in self.awaiting:
            turnover = next((t for t in batch.turnovers if t.turnover_id == turnover_id), None)
            if turnover is None:
                continue
            name = turnover.folder.name
            count = errors_in(turnover, batch.rows_for(turnover_id))
            found = "nothing to fix" if count == 0 else f"{count} thing{'s' * (count != 1)} to fix"
            card.settle(f"{done} After the re-scan, {name} has {found}.")
            self.notes.append(f"The re-scan of {name} after that found {found}.")
        self.awaiting = []

    # --- the model process ------------------------------------------------------------

    def stop_model(self) -> None:
        """After the idle minutes, so Resolve has the memory back (plan 7)."""
        if isinstance(self.backend, ProcessBackend) and self.backend.running and not self.busy:
            self.backend.stop()
            log.info(
                "ask: the model was stopped after %d idle minutes", self.window.settings.ask_idle_minutes
            )

    def shutdown(self, deadline: QDeadlineTimer | None = None) -> None:
        self.idle.stop()
        if isinstance(self.backend, ProcessBackend):
            self.backend.stop(timeout=1.0)
        self.background.shutdown(deadline)


class ModelInstaller(QObject):
    """Copies a model file into the models folder off the UI thread (plan 5.4, task 5.7)."""

    progressed = Signal(int, int)
    done = Signal(object)
    """An `InstalledModel`, or a `Failure`."""

    STEPS = 500
    """Progress is passed on this many times at most, not once per 1 MB chunk."""

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.background = Background(self)
        self._canceled = False
        self._shown = 0

    @property
    def busy(self) -> bool:
        return self.background.busy

    def start(self, pack: Path, models_root: Path) -> None:
        self._canceled = False
        self._shown = 0
        self.background.run(
            lambda: modelfile.install_from(
                pack, models_root, progress=self._progress, canceled=lambda: self._canceled
            ),
            self.done.emit,
        )

    def _progress(self, copied: int, total: int) -> None:
        if copied - self._shown >= max(total // self.STEPS, 1) or copied == total:
            self._shown = copied
            self.progressed.emit(copied, total)

    def cancel(self) -> None:
        self._canceled = True

    def shutdown(self, deadline: QDeadlineTimer | None = None) -> None:
        self.cancel()
        self.background.shutdown(deadline)


class ManualIndexer(QObject):
    """Indexes the Resolve manual off the UI thread, once per PDF (task 2.13). About a
    minute for the Reference Manual's 4,444 pages; a new conversation then has it."""

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.background = Background(self)
        self._canceled = False

    def start(self, pdfs: list[Path], index: Path) -> None:
        self.background.run(
            lambda: manual.index_manuals(pdfs, index, canceled=lambda: self._canceled), self._done
        )

    def _done(self, result: object) -> None:
        if isinstance(result, Failure):
            log.warning("ask: the Resolve manual was not indexed: %s", result.error)
        elif result:
            log.info("ask: the Resolve manual is indexed in %s", manual_index())

    def shutdown(self, deadline: QDeadlineTimer | None = None) -> None:
        self._canceled = True
        self.background.shutdown(deadline)


def _gb(size: int) -> str:
    return f"{size / 1e9:.1f}"


class InstallStrip(QWidget):
    """'Setting up Ask: 8.2 of 20.4 GB', a bar and Cancel, on the status bar."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.label = QLabel("", self)
        self.bar = QProgressBar(self)
        self.bar.setRange(0, 1000)
        self.bar.setTextVisible(False)
        self.bar.setFixedWidth(160)
        self.cancel = QPushButton("Cancel", self)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.label)
        layout.addWidget(self.bar)
        layout.addWidget(self.cancel)
        self.hide()

    def start(self) -> None:
        self.label.setText("Setting up Ask...")
        self.bar.setValue(0)
        self.show()

    def show_progress(self, copied: int, total: int) -> None:
        self.label.setText(f"Setting up Ask: {_gb(copied)} of {_gb(total)} GB")
        self.bar.setValue(int(copied * 1000 / total) if total else 0)
