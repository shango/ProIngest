"""What the conversation loop needs from a model, and a scripted stand-in for tests (plan 7).

Two implementations: `mlx_backend.MlxBackend`, the real model on the Mac, and
`ScriptedBackend` here, which replays model turns written into a test, so the loop, the
tools, the cards and their refusals are all tested on Linux (plan A10).

Messages are the chat-template shape Qwen's template reads: `{"role": "system" | "user" |
"assistant" | "tool", "content": str}`, an assistant message carrying `tool_calls` as
`[{"function": {"name": ..., "arguments": {...}}}]`.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol

Message = dict[str, Any]
ToolSchema = dict[str, Any]
OnText = Callable[[str], None]
"""Called with each piece of answer text as it arrives, for the panel to show it growing."""


@dataclass(frozen=True)
class ToolCall:
    name: str
    arguments: dict[str, Any] = field(default_factory=dict)
    error: str = ""
    """Set when the model wrote a call that could not be parsed; the loop tells it so."""


@dataclass(frozen=True)
class Turn:
    """One model turn: what it said, and the tools it asked for."""

    text: str
    tool_calls: tuple[ToolCall, ...] = ()
    reasoning: str = ""


class Backend(Protocol):
    def generate(
        self, messages: Sequence[Message], tools: Sequence[ToolSchema], on_text: OnText | None
    ) -> Turn:
        """The model's next turn, given the conversation so far and the tools it may call
        (none: it must answer in words)."""
        ...

    def count_tokens(self, messages: Sequence[Message], tools: Sequence[ToolSchema]) -> int:
        """The prompt's size in tokens, for keeping the context under its budget."""
        ...


class ScriptedBackend:
    """Replays `turns` in order and keeps every prompt it was given, for tests to read."""

    def __init__(self, turns: Sequence[Turn]) -> None:
        self.turns = list(turns)
        self.prompts: list[tuple[list[Message], list[ToolSchema]]] = []

    def generate(
        self, messages: Sequence[Message], tools: Sequence[ToolSchema], on_text: OnText | None
    ) -> Turn:
        self.prompts.append((json.loads(json.dumps(list(messages))), list(tools)))
        if not self.turns:
            raise AssertionError("the scripted model has no turn left")
        turn = self.turns.pop(0)
        if on_text is not None and turn.text:
            on_text(turn.text)
        return turn

    def count_tokens(self, messages: Sequence[Message], tools: Sequence[ToolSchema]) -> int:
        """About four characters a token, which is close enough for the budget's tests."""
        return len(json.dumps(list(messages))) // 4 + len(json.dumps(list(tools))) // 4
