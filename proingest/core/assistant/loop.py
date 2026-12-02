"""The conversation loop: the model asks for tools, core runs them, until it answers (plan 7).

Nothing here raises at the model's mistakes. An unknown tool, a missing or extra
argument, a call that would not parse, a tool that fails: each becomes a short error the
model reads as the tool's result, so it can try again or say it does not know (A8). After
`max_calls` tool calls in one answer it is asked once more with no tools, so an answer
always comes back.

A tool may hand back a proposal (a card: a file change or an app action, plan 6.3)
beside its text. The loop does not judge it; it collects it for the panel, which shows it
and lets Ben decide (A6).
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

from proingest.core.assistant.backend import Backend, Message, OnText, ToolCall, ToolSchema, Turn

log = logging.getLogger(__name__)

MAX_CALLS = 8
TOKEN_BUDGET = 16_000
"""Plan 7: the context kept under 16k tokens, well below where mlx-lm's issue #1061 showed
malformed tool calls (about 20k)."""

DROPPED = "(an earlier result, dropped to keep the conversation short; ask for it again if needed)"


@dataclass(frozen=True)
class ToolOutput:
    text: str
    proposal: object | None = None


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    parameters: dict[str, dict[str, Any]]
    """Each parameter's JSON schema, e.g. `{"rule_id": {"type": "string", "description": ...}}`."""

    run: Callable[..., str | ToolOutput]
    required: tuple[str, ...] = ()

    def schema(self) -> ToolSchema:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": {
                    "type": "object",
                    "properties": self.parameters,
                    "required": list(self.required),
                },
            },
        }


@dataclass
class Reply:
    text: str
    proposals: list[object] = field(default_factory=list)
    calls: list[ToolCall] = field(default_factory=list)


_TYPES: dict[str, type | tuple[type, ...]] = {
    "string": str,
    "integer": int,
    "number": (int, float),
    "boolean": bool,
}


def check_arguments(tool: Tool, arguments: dict[str, Any]) -> str:
    """Empty if the arguments fit the tool; otherwise what is wrong, for the model to read."""
    unknown = sorted(set(arguments) - set(tool.parameters))
    if unknown:
        takes = ", ".join(tool.parameters) or "none"
        return f"{tool.name} has no argument {', '.join(unknown)}; it takes {takes}"
    missing = [name for name in tool.required if arguments.get(name) in (None, "")]
    if missing:
        return f"{tool.name} needs {', '.join(missing)}"
    for name, value in arguments.items():
        expected = _TYPES.get(str(tool.parameters[name].get("type", "")))
        if value is not None and expected is not None and not isinstance(value, expected):
            return f"{name} must be of type {tool.parameters[name]['type']}"
        if isinstance(value, bool) and tool.parameters[name].get("type") in ("integer", "number"):
            return f"{name} must be of type {tool.parameters[name]['type']}"
    return ""


class Conversation:
    def __init__(
        self,
        backend: Backend,
        tools: Sequence[Tool],
        system: str,
        *,
        max_calls: int = MAX_CALLS,
        token_budget: int = TOKEN_BUDGET,
    ) -> None:
        self.backend = backend
        self.tools = {tool.name: tool for tool in tools}
        self.max_calls = max_calls
        self.token_budget = token_budget
        self.messages: list[Message] = [{"role": "system", "content": system}]

    def ask(self, text: str, on_text: OnText | None = None) -> Reply:
        """Ben's message (or the app's, for the opening after a failed run) and the answer."""
        self.messages.append({"role": "user", "content": text})
        reply = Reply(text="")
        schemas = [tool.schema() for tool in self.tools.values()]
        while True:
            offered = schemas if len(reply.calls) < self.max_calls else []
            self._trim(offered)
            turn = self.backend.generate(self.messages, offered, on_text)
            calls = turn.tool_calls if offered else ()
            self.messages.append(_assistant_message(turn, calls))
            if not calls:
                reply.text = turn.text.strip()
                return reply
            for call in calls:
                reply.calls.append(call)
                output = self._run(call)
                if output.proposal is not None:
                    reply.proposals.append(output.proposal)
                self.messages.append({"role": "tool", "content": output.text})

    def _run(self, call: ToolCall) -> ToolOutput:
        if call.error:
            return ToolOutput(f"error: that tool call could not be read ({call.error}); write it again")
        tool = self.tools.get(call.name)
        if tool is None:
            return ToolOutput(f"error: there is no tool {call.name}; the tools are {', '.join(self.tools)}")
        problem = check_arguments(tool, call.arguments)
        if problem:
            return ToolOutput(f"error: {problem}")
        try:
            result = tool.run(**call.arguments)
        except Exception as exc:
            log.exception("ask: tool %s failed", call.name)
            return ToolOutput(f"error: {call.name} failed: {exc}")
        return result if isinstance(result, ToolOutput) else ToolOutput(result)

    def _trim(self, tools: Sequence[ToolSchema]) -> None:
        """Drop the oldest tool results first until the prompt fits the budget."""
        for message in self.messages:
            if self.backend.count_tokens(self.messages, tools) <= self.token_budget:
                return
            if message["role"] == "tool" and message["content"] != DROPPED:
                message["content"] = DROPPED


def _assistant_message(turn: Turn, calls: Sequence[ToolCall]) -> Message:
    message: Message = {"role": "assistant", "content": turn.text}
    if turn.reasoning:
        message["reasoning_content"] = turn.reasoning
    if calls:
        message["tool_calls"] = [
            {"type": "function", "function": {"name": c.name, "arguments": c.arguments}} for c in calls
        ]
    return message
