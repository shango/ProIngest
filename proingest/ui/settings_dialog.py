"""The Settings page. UI_SPEC section 9, PRD FR-12.

A section list on the left and a form on the right, Apply and Cancel at the bottom,
which is the shape the spec asks for and the one the editor already knows from Resolve's
project settings. `ui/settings_form.py` says what the sections are; this draws them and
owns every widget.

**Nothing here reaches the batch.** The dialog hands back the two settings objects and
the window decides what to do with them, for the same reason the metadata pane never
writes to a row: one surface writing to the model is a rule worth keeping, and a
settings page that re-ran the checks itself would be a second one.

**A value that will not parse changes nothing**, rather than being corrected to
something plausible. That is UI_SPEC section 5's rule for the shot list's In and Out and
it is the right one here too: a resolution typed as `3840` is a person part way through
typing, not a person asking for a height of zero.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from proingest.core import qc
from proingest.core.settings import AppSettings
from proingest.ui import settings_form

DIALOG_SIZE = (760, 520)
SECTION_LIST_WIDTH = 150

CHOOSE = "Choose..."
CHOOSE_TITLE = "Choose a folder"

RESOLUTION_PATTERN = re.compile(r"^\s*(\d+)\s*x\s*(\d+)\s*$", re.IGNORECASE)
"""`3840x2160`, with spaces allowed around the x. Anything else is not a resolution and
leaves the setting alone."""

LINES_HEIGHT = 96

LIST_HEIGHT = 240
"""Tall enough to show a dozen columns of the metadata CSV list at once; it scrolls past that."""

CHECKED_TEXT = ("app.show_pattern",)
"""Text fields whose value `settings_form.text_problem` checks as it is typed."""

PROBLEM_COLOR = "#cf5a52"
"""The error dot's red, as the shot list's unrecognized In or Out uses."""

CHECKED_FORM = ("rules.target_resolution", "rules.max_duration_frames")
"""Fields with a line under them for `settings_form.form_problems`."""

RECHECKED_BY = ("rules.target_resolution", "rules.min_duration_frames", "rules.max_duration_frames")
"""The editors whose change can change a `form_problems` answer."""

INSTALL_MODEL = "Install Model..."
REMOVE_MODEL = "Remove Model"
MODEL_FILES = "Ask model (*.proingest-model)"
REMOVE_QUESTION = (
    "Remove Ask's model? Ask is gone until a model is installed again, which copies about 20 GB."
)


@dataclass(frozen=True)
class AskHooks:
    """The Ask section's two buttons, which act at once rather than on Apply: each is a
    20 GB copy or delete, not a preference (ASSISTANT_PLAN 5.4). The window does both."""

    model_line: str
    installed: bool
    install: Callable[[Path], None]
    remove: Callable[[], None]


class SettingsDialog(QDialog):
    """The page, opened modally over the window.

    `rules` comes in as whatever the open batch is being checked with, or the app's own
    defaults when no batch is open, and goes back out the same way. Which of the two the
    caller then writes to is the caller's business (`MainWindow.open_settings`).
    """

    def __init__(
        self,
        app: AppSettings,
        rules: qc.RuleSettings,
        parent: QWidget | None = None,
        ask: AskHooks | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Settings")
        self.setObjectName("settings_dialog")
        self.setModal(True)
        self.resize(*DIALOG_SIZE)

        self._app = app
        self._rules = rules
        self._values = settings_form.to_values(app, rules)
        self._ask = ask
        if ask is not None:
            self._values["readonly.ask_model"] = ask.model_line
        self._editors: dict[str, QWidget] = {}
        self._problems: dict[str, QLabel] = {}
        """The line under each `CHECKED_FORM` field."""
        self._sections = settings_form.sections(ask=ask is not None)

        self.list = QListWidget(self)
        self.list.setObjectName("settings_sections")
        self.list.setFixedWidth(SECTION_LIST_WIDTH)
        self.pages = QStackedWidget(self)
        for section in self._sections:
            self.list.addItem(section.title)
            self.pages.addWidget(self._page(section))
        self.list.currentRowChanged.connect(self.pages.setCurrentIndex)
        self.list.setCurrentRow(0)

        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Apply | QDialogButtonBox.StandardButton.Cancel,
            self,
        )
        apply = self.buttons.button(QDialogButtonBox.StandardButton.Apply)
        apply.setDefault(True)
        apply.clicked.connect(self.accept)
        self.buttons.rejected.connect(self.reject)

        columns = QHBoxLayout()
        columns.setContentsMargins(0, 0, 0, 0)
        columns.addWidget(self.list)
        columns.addWidget(self.pages, 1)

        layout = QVBoxLayout(self)
        layout.addLayout(columns, 1)
        layout.addWidget(self.buttons)

        for key in RECHECKED_BY:
            changed = self._editors[key]
            if isinstance(changed, QSpinBox):
                changed.valueChanged.connect(self._recheck)
            elif isinstance(changed, QLineEdit):
                changed.textChanged.connect(self._recheck)
        self._recheck()

    # --- building -----------------------------------------------------------------

    def _page(self, section: settings_form.Section) -> QWidget:
        """One section's form, or its note alone when the section is not built yet."""
        page = QWidget(self)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(14, 12, 14, 12)
        if section.note:
            layout.addWidget(self._note(section.note))
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        for field in section.fields:
            widget = self._editor(field)
            form.addRow(
                field.label, self._with_problem(field.key, widget) if field.key in CHECKED_FORM else widget
            )
            if field.help:
                form.addRow("", self._note(field.help))
        layout.addLayout(form)
        if section.title == settings_form.ASK and self._ask is not None:
            layout.addLayout(self._ask_buttons(self._ask))
        layout.addStretch(1)
        page.setEnabled(section.enabled)
        return page

    def _ask_buttons(self, ask: AskHooks) -> QHBoxLayout:
        row = QHBoxLayout()
        self.install_button = QPushButton(INSTALL_MODEL, self)
        self.install_button.clicked.connect(self._install_model)
        self.remove_button = QPushButton(REMOVE_MODEL, self)
        self.remove_button.setEnabled(ask.installed)
        self.remove_button.clicked.connect(self._remove_model)
        row.addWidget(self.install_button)
        row.addWidget(self.remove_button)
        row.addStretch(1)
        return row

    def _install_model(self) -> None:
        chosen = self.ask_model_file()
        if chosen is not None and self._ask is not None:
            self._ask.install(chosen)
            self.install_button.setEnabled(False)
            self.remove_button.setEnabled(False)

    def _remove_model(self) -> None:
        if self._ask is not None and self.confirm_remove():
            self._ask.remove()
            self.remove_button.setEnabled(False)
            editor = self._editors.get("readonly.ask_model")
            if isinstance(editor, QLabel):
                editor.setText("No model is installed")

    def ask_model_file(self) -> Path | None:
        """Overridden in tests, which cannot answer a native modal dialog."""
        chosen, _ = QFileDialog.getOpenFileName(self, INSTALL_MODEL, "", MODEL_FILES)
        return Path(chosen) if chosen else None

    def confirm_remove(self) -> bool:
        """Overridden in tests."""
        answer = QMessageBox.question(self, REMOVE_MODEL, REMOVE_QUESTION)
        return answer == QMessageBox.StandardButton.Yes

    def _note(self, text: str) -> QLabel:
        label = QLabel(text, self)
        label.setObjectName("settings_note")
        label.setWordWrap(True)
        return label

    def _editor(self, field: settings_form.Field) -> QWidget:
        """The widget for one field, registered under its key so Apply can read it back."""
        value = self._values.get(field.key)
        widget: QWidget
        if field.kind == "int":
            spin = QSpinBox(self)
            spin.setRange(field.minimum, field.maximum)
            # No stepper arrows: once the theme styles a spin box Qt draws its buttons
            # without arrows. Typing, the wheel and the arrow keys still step it.
            spin.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
            spin.setValue(int(value or 0))
            widget = spin
        elif field.kind == "resolution":
            width, height = value if value else (0, 0)
            edit = QLineEdit(f"{width}x{height}", self)
            widget = edit
        elif field.kind == "lines":
            block = QPlainTextEdit(self)
            block.setPlainText(_lines_of(dict(value or {})))
            block.setFixedHeight(LINES_HEIGHT)
            widget = block
        elif field.kind == "list":
            block = QPlainTextEdit(self)
            block.setPlainText("\n".join(value or ()))
            block.setFixedHeight(LIST_HEIGHT)
            widget = block
        elif field.kind == "choice":
            box = QComboBox(self)
            box.addItems(field.options)
            box.setCurrentText(str(value or ""))
            widget = box
        elif field.kind == "folder":
            widget = self._folder_editor(str(value or ""))
        elif field.kind == "readonly":
            widget = self._readonly(str(value or ""))
        elif field.key in CHECKED_TEXT:
            widget = self._checked_editor(field.key, str(value or ""))
        else:
            widget = QLineEdit(str(value or ""), self)
        self._editors[field.key] = widget
        return widget

    def _checked_editor(self, key: str, current: str) -> QWidget:
        """A text field with what is wrong with it shown under it as it is typed.

        The value is still simply absent from Apply while it is wrong, as a half typed
        resolution is; the line says why, because a pattern that will not compile is not
        visibly unfinished the way `3840` is (review, 2026-11-08).
        """
        box = QWidget(self)
        edit = QLineEdit(current, box)
        problem = QLabel(box)
        problem.setObjectName("settings_problem")
        problem.setWordWrap(True)
        problem.setStyleSheet(f"color: {PROBLEM_COLOR};")
        layout = QVBoxLayout(box)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(edit)
        layout.addWidget(problem)

        def show(text: str) -> None:
            said = settings_form.text_problem(key, text.strip())
            problem.setText(f"{said}. Apply keeps the pattern in use." if said else "")
            problem.setVisible(bool(said))

        edit.textChanged.connect(show)
        show(current)
        return box

    def _with_problem(self, key: str, widget: QWidget) -> QWidget:
        """An editor with a line under it for what `_recheck` finds. The editor itself
        stays registered, so it reads back as any other."""
        box = QWidget(self)
        widget.setParent(box)
        problem = QLabel(box)
        problem.setObjectName("settings_problem")
        problem.setWordWrap(True)
        problem.setStyleSheet(f"color: {PROBLEM_COLOR};")
        problem.setVisible(False)
        layout = QVBoxLayout(box)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(widget)
        layout.addWidget(problem)
        self._problems[key] = problem
        return box

    def _recheck(self) -> None:
        found = settings_form.form_problems(self._read_all())
        for key, problem in self._problems.items():
            said = found.get(key, "")
            problem.setText(f"{said}. Apply keeps the values in use." if said else "")
            problem.setVisible(bool(said))

    def _folder_editor(self, current: str) -> QWidget:
        """A path and a chooser beside it. The path stays typable: a person who knows
        where it is should not have to walk a dialog to it."""
        row = QWidget(self)
        edit = QLineEdit(current, row)
        edit.setObjectName("settings_folder")
        button = QPushButton(CHOOSE, row)
        button.clicked.connect(lambda: self._choose_into(edit))
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(edit, 1)
        layout.addWidget(button)
        return row

    def _readonly(self, text: str) -> QWidget:
        """A value the tool states rather than takes. Selectable, because the reason to
        read it is usually to paste it into a message to the colorist."""
        label = QLabel(text, self)
        label.setObjectName("settings_readonly")
        label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        label.setWordWrap(True)
        return label

    def _choose_into(self, edit: QLineEdit) -> None:
        chosen = self.ask_folder(edit.text())
        if chosen:
            edit.setText(chosen)

    def ask_folder(self, start: str) -> str:
        """Overridden in tests, which cannot answer a native modal dialog."""
        return QFileDialog.getExistingDirectory(self, CHOOSE_TITLE, start)

    # --- reading back -------------------------------------------------------------

    def values(self) -> dict[str, Any]:
        """What the editors hold now, with anything unparseable simply absent.

        Absent rather than corrected, so `settings_form.apply_values` keeps what was
        already set: a half typed resolution changes nothing instead of becoming a
        number nobody asked for.
        """
        read = self._read_all()
        for key in settings_form.form_problems(read):
            for refused in settings_form.REFUSED_WITH.get(key, (key,)):
                read.pop(refused, None)
        return read

    def _read_all(self) -> dict[str, Any]:
        read: dict[str, Any] = {}
        for section in self._sections:
            if not section.enabled:
                continue
            for field in section.fields:
                widget = self._editors[field.key]
                value = _read(field, widget)
                if value is not None:
                    read[field.key] = value
        return read

    def result_settings(self) -> tuple[AppSettings, qc.RuleSettings]:
        """Apply the form and hand back both objects. The caller saves and re-checks."""
        rules = settings_form.apply_values(self._app, self.values(), self._rules)
        return self._app, rules


def _read(field: settings_form.Field, widget: QWidget) -> Any:
    """One editor's value, or None when it holds nothing this field can use."""
    if isinstance(widget, QSpinBox):
        return widget.value()
    if isinstance(widget, QComboBox):
        return widget.currentText()
    if isinstance(widget, QPlainTextEdit):
        if field.kind == "list":
            return [line.strip() for line in widget.toPlainText().splitlines() if line.strip()]
        return _map_of(widget.toPlainText())
    edit = widget if isinstance(widget, QLineEdit) else widget.findChild(QLineEdit)
    if edit is None:
        return None
    if field.kind == "resolution":
        matched = RESOLUTION_PATTERN.match(edit.text())
        return (int(matched.group(1)), int(matched.group(2))) if matched else None
    text = edit.text().strip()
    return None if settings_form.text_problem(field.key, text) else text


def _lines_of(mapping: dict[str, str]) -> str:
    return "\n".join(f"{key} = {value}" for key, value in sorted(mapping.items()))


def _map_of(text: str) -> dict[str, str]:
    """`from = to` per line. A line with no `=` is dropped rather than guessed at."""
    mapping: dict[str, str] = {}
    for line in text.splitlines():
        key, separator, value = line.partition("=")
        if separator and key.strip():
            mapping[key.strip()] = value.strip()
    return mapping
