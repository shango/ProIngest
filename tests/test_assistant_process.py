"""core/assistant/process.py: the model in a spawned child, and the window safe from it."""

from __future__ import annotations

import os
from collections.abc import Iterator, Sequence
from dataclasses import dataclass

import pytest

from proingest.core.assistant.backend import (
    Backend,
    Message,
    OnText,
    ScriptedBackend,
    ToolCall,
    ToolSchema,
    Turn,
)
from proingest.core.assistant.loop import Conversation, Tool
from proingest.core.assistant.process import ModelStopped, ProcessBackend


@dataclass(frozen=True)
class Scripted:
    turns: tuple[Turn, ...]

    def __call__(self) -> Backend:
        return ScriptedBackend(self.turns)


class Offline:
    """Answers with what the child's environment says about the network."""

    def generate(
        self, messages: Sequence[Message], tools: Sequence[ToolSchema], on_text: OnText | None
    ) -> Turn:
        return Turn(os.environ.get("HF_HUB_OFFLINE", "") + os.environ.get("TRANSFORMERS_OFFLINE", ""))

    def count_tokens(self, messages: Sequence[Message], tools: Sequence[ToolSchema]) -> int:
        return 7


def make_offline() -> Backend:
    return Offline()


class Crashing(Offline):
    def generate(
        self, messages: Sequence[Message], tools: Sequence[ToolSchema], on_text: OnText | None
    ) -> Turn:
        os._exit(3)


def make_crashing() -> Backend:
    return Crashing()


def make_failing() -> Backend:
    raise RuntimeError("no Metal device")


@pytest.fixture
def backends() -> Iterator[list[ProcessBackend]]:
    made: list[ProcessBackend] = []
    yield made
    for backend in made:
        backend.stop()


def test_a_conversation_through_the_child(backends: list[ProcessBackend]) -> None:
    turns = (Turn("Reading.", (ToolCall("echo", {"text": "hi"}),)), Turn("Done: hi"))
    backend = ProcessBackend(Scripted(turns))
    backends.append(backend)
    shown: list[str] = []
    tool = Tool("echo", "Echo.", {"text": {"type": "string"}}, lambda text: text)
    reply = Conversation(backend, [tool], "system").ask("go", on_text=shown.append)
    assert reply.text == "Done: hi"
    assert shown == ["Reading.", "Done: hi"]
    assert backend.running


def test_the_child_is_offline_and_counts(backends: list[ProcessBackend]) -> None:
    backend = ProcessBackend(make_offline)
    backends.append(backend)
    assert backend.generate([{"role": "user", "content": "x"}], [], None).text == "11"
    assert backend.count_tokens([], []) == 7
    backend.stop()
    assert not backend.running


def test_a_crash_is_reported_not_raised_through(backends: list[ProcessBackend]) -> None:
    backend = ProcessBackend(make_crashing)
    backends.append(backend)
    with pytest.raises(ModelStopped, match="exit code 3"):
        backend.generate([{"role": "user", "content": "x"}], [], None)
    assert not backend.running


def test_a_model_that_will_not_load(backends: list[ProcessBackend]) -> None:
    backend = ProcessBackend(make_failing)
    backends.append(backend)
    with pytest.raises(ModelStopped, match="could not be loaded: no Metal device"):
        backend.count_tokens([], [])
