"""The Ask tab in the Details dock (ASSISTANT_PLAN 6.1, task 5.1 and 5.2). macOS only.

A view and nothing more: Ben's messages, Ask's answers as they stream, and cards for what
Ask suggests, each with Do it and No. What a question or a card does is
`ui/ask.AskController`'s; this emits what Ben typed or pressed.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

PLACEHOLDER = "Ask about this batch, a shot or a failed run"
SEND = "Ask"
NEW_CONVERSATION = "New conversation"
DO_IT = "Do it"
NO = "No"
YOU = "You"
ASK = "Ask"


class Card(QFrame):
    """One suggestion: what it will do, before and after, and Do it or No."""

    def __init__(self, heading: str, before: str, after: str, note: str, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("ask_card")
        self.setFrameShape(QFrame.Shape.StyledPanel)
        layout = QVBoxLayout(self)
        layout.addWidget(_text(heading, self, bold=True))
        if before or after:
            layout.addWidget(_text(f"Now: {before or '(empty)'}\nAfter: {after or '(empty)'}", self))
        if note:
            layout.addWidget(_text(note, self))
        buttons = QHBoxLayout()
        self.do_it = QPushButton(DO_IT, self)
        self.no = QPushButton(NO, self)
        buttons.addWidget(self.do_it)
        buttons.addWidget(self.no)
        buttons.addStretch(1)
        layout.addLayout(buttons)
        self.result = _text("", self)
        self.result.hide()
        layout.addWidget(self.result)

    def settle(self, text: str) -> None:
        """Answered: the buttons go, and what happened takes their place."""
        self.do_it.hide()
        self.no.hide()
        self.result.setText(text)
        self.result.show()

    @property
    def open(self) -> bool:
        return not self.do_it.isHidden()


def _text(text: str, parent: QWidget, *, bold: bool = False) -> QLabel:
    label = QLabel(text, parent)
    label.setWordWrap(True)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    if bold:
        font = label.font()
        font.setBold(True)
        label.setFont(font)
    return label


class AskPanel(QWidget):
    submitted = Signal(str)
    """What Ben typed."""

    cleared = Signal()
    """New conversation was pressed."""

    card_answered = Signal(int, bool)
    """A card's number, and whether Ben pressed Do it."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("ask_panel")
        self.cards: list[Card] = []
        self.lines: list[tuple[str, str]] = []
        """(who, text) for every message shown, for the tests and New conversation."""

        self._answer: QLabel | None = None
        self._answer_text = ""

        self.messages = QWidget(self)
        self.column = QVBoxLayout(self.messages)
        self.column.addStretch(1)
        self.scroller = QScrollArea(self)
        self.scroller.setWidgetResizable(True)
        self.scroller.setWidget(self.messages)

        self.status = QLabel("", self)
        self.status.setObjectName("ask_status")
        self.input = QLineEdit(self)
        self.input.setPlaceholderText(PLACEHOLDER)
        self.input.returnPressed.connect(self._submit)
        self.send = QPushButton(SEND, self)
        self.send.clicked.connect(self._submit)
        self.new = QPushButton(NEW_CONVERSATION, self)
        self.new.clicked.connect(self.cleared.emit)

        bottom = QHBoxLayout()
        bottom.addWidget(self.input, 1)
        bottom.addWidget(self.send)
        bottom.addWidget(self.new)
        layout = QVBoxLayout(self)
        layout.addWidget(self.scroller, 1)
        layout.addWidget(self.status)
        layout.addLayout(bottom)

    def _submit(self) -> None:
        text = self.input.text().strip()
        if text and self.input.isEnabled():
            self.input.clear()
            self.submitted.emit(text)

    def set_busy(self, busy: bool, status: str = "") -> None:
        self.input.setEnabled(not busy)
        self.send.setEnabled(not busy)
        self.new.setEnabled(not busy)
        self.status.setText(status)

    def say(self, who: str, text: str) -> None:
        self.lines.append((who, text))
        self._add(_text(f"{who}: {text}", self.messages))

    def start_answer(self) -> None:
        self._answer_text = ""
        self._answer = _text(f"{ASK}: ", self.messages)
        self._add(self._answer)

    def stream(self, piece: str) -> None:
        if self._answer is None:
            self.start_answer()
        assert self._answer is not None
        self._answer_text += piece
        self._answer.setText(f"{ASK}: {self._answer_text}")

    def finish_answer(self, text: str) -> None:
        """The answer as the loop returned it, which replaces what streamed: a turn that
        called tools streamed its words before the call, and the final turn its own."""
        if self._answer is None:
            self.start_answer()
        assert self._answer is not None
        if text:
            self._answer.setText(f"{ASK}: {text}")
            self.lines.append((ASK, text))
        else:
            self._answer.deleteLater()
        self._answer = None

    def add_card(self, heading: str, before: str, after: str, note: str) -> Card:
        number = len(self.cards)
        card = Card(heading, before, after, note, self.messages)
        card.do_it.clicked.connect(lambda: self.card_answered.emit(number, True))
        card.no.clicked.connect(lambda: self.card_answered.emit(number, False))
        self.cards.append(card)
        self._add(card)
        return card

    def clear(self) -> None:
        while self.column.count() > 1:
            item = self.column.takeAt(0)
            widget = item.widget() if item is not None else None
            if widget is not None:
                widget.deleteLater()
        self.cards = []
        self.lines = []
        self._answer = None
        self.status.setText("")

    def _add(self, widget: QWidget) -> None:
        self.column.insertWidget(self.column.count() - 1, widget)
        bar = self.scroller.verticalScrollBar()
        bar.setValue(bar.maximum())
