"""The real model, through mlx-lm 0.32.2 (plan 7, task 4.1). macOS on Apple Silicon only.

The only module that imports `mlx` or `mlx_lm`, and only inside `MlxBackend`, so this
file imports anywhere and its text handling (`split_turn`, `AnswerFilter`) is tested on
Linux. It runs in the model process (`process.py`), never in the window's.

Checked against mlx-lm 0.32.2's source (2026-12-02): `load(path)` returns the model and
a `TokenizerWrapper`; the wrapper forwards `apply_chat_template` to the Hugging Face
tokenizer and carries `tool_call_start`, `tool_call_end` and `tool_parser` (chosen from
the chat template: `qwen3_coder` for Qwen3.6) and `think_start`/`think_end`;
`stream_generate(model, tokenizer, prompt, max_tokens, sampler=, logits_processors=)`
yields responses whose `text` is the next piece and whose `finish_reason` is set on the
last. The prompt goes in as text (`tokenize=False`), as mlx-lm's own command line does.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from proingest.core.assistant.backend import Message, OnText, ToolCall, ToolSchema, Turn

THINK_END = "</think>"
TOOL_CALL_START = "<tool_call>"
TOOL_CALL_END = "</tool_call>"
"""Qwen3.6's markers, as its chat template writes them and mlx-lm's `qwen3_coder` reads them.
The tokenizer's own values are used when it has them; these are for the tests."""


@dataclass(frozen=True)
class Sampling:
    temperature: float
    top_p: float
    top_k: int
    presence_penalty: float
    max_tokens: int


NON_THINKING = Sampling(0.7, 0.8, 20, 1.5, 4096)
THINKING = Sampling(1.0, 0.95, 20, 1.5, 12288)
"""The model card's settings for general tasks (plan 3); repetition_penalty is 1.0, which is
none. `max_tokens` is ours: room for an answer, and for reasoning before it when thinking."""

Parser = Callable[[str, Any], dict[str, Any]]


def split_turn(
    text: str,
    parse: Parser,
    tools: Sequence[ToolSchema],
    *,
    thinking: bool,
    think_end: str = THINK_END,
    start: str = TOOL_CALL_START,
    end: str = TOOL_CALL_END,
) -> Turn:
    """One generated turn as text, reasoning and tool calls.

    With thinking on, everything before `</think>` is reasoning (the prompt already opened
    the `<think>` block). A call that will not parse, or one cut off before its end
    marker, becomes a `ToolCall` with an error, which the loop hands back to the model.
    """
    reasoning = ""
    if thinking and think_end in text:
        reasoning, text = text.split(think_end, 1)
    elif thinking:
        return Turn(
            "", (ToolCall("", error="the answer ran out of room while still thinking"),), text.strip()
        )
    answer, found, rest = text.partition(start)
    calls: list[ToolCall] = []
    while found:
        body, closed, after = rest.partition(end)
        if not closed:
            calls.append(ToolCall("", error="the tool call was cut off before its end"))
            break
        try:
            parsed = parse(body.strip(), list(tools))
            calls.append(ToolCall(str(parsed["name"]), dict(parsed.get("arguments") or {})))
        except Exception as exc:
            calls.append(ToolCall("", error=str(exc) or type(exc).__name__))
        _, found, rest = after.partition(start)
    return Turn(answer.strip(), tuple(calls), reasoning.strip())


class AnswerFilter:
    """Passes on only the answer as it streams: not the reasoning, not a tool call.

    Markers can arrive split across pieces, so text that could be the start of one is held
    back until the next piece shows whether it is.
    """

    def __init__(self, on_text: OnText | None, *, thinking: bool, think_end: str = THINK_END) -> None:
        self.on_text = on_text
        self.in_thought = thinking
        self.think_end = think_end
        self.done = False
        self.pending = ""

    def feed(self, piece: str) -> None:
        if self.on_text is None or self.done:
            return
        self.pending += piece
        if self.in_thought:
            if self.think_end not in self.pending:
                self.pending = self.pending[-len(self.think_end) :]
                return
            self.pending = self.pending.split(self.think_end, 1)[1].lstrip("\n")
            self.in_thought = False
        if TOOL_CALL_START in self.pending:
            self._emit(self.pending.split(TOOL_CALL_START, 1)[0].rstrip())
            self.done = True
            return
        keep = _partial_suffix(self.pending, TOOL_CALL_START)
        ready = self.pending[: len(self.pending) - keep]
        shown = ready.rstrip()  # trailing space waits: it may only lead up to a tool call
        self._emit(shown)
        self.pending = ready[len(shown) :] + self.pending[len(self.pending) - keep :]

    def finish(self) -> None:
        if not self.done and not self.in_thought:
            self._emit(self.pending.rstrip())
        self.pending = ""

    def _emit(self, text: str) -> None:
        if text and self.on_text is not None:
            self.on_text(text)


def _partial_suffix(text: str, marker: str) -> int:
    """How many characters at the end of `text` could begin `marker`."""
    for size in range(min(len(text), len(marker) - 1), 0, -1):
        if marker.startswith(text[-size:]):
            return size
    return 0


class MlxBackend:
    """`backend.Backend` over a model folder, loaded once."""

    def __init__(self, folder: Path, *, thinking: bool = False) -> None:
        from mlx_lm import load

        self.thinking = thinking
        self.model, self.tokenizer = load(str(folder))

    def _prompt(self, messages: Sequence[Message], tools: Sequence[ToolSchema]) -> str:
        prompt: str = self.tokenizer.apply_chat_template(
            list(messages),
            tools=list(tools) or None,
            add_generation_prompt=True,
            tokenize=False,
            enable_thinking=self.thinking,
        )
        return prompt

    def count_tokens(self, messages: Sequence[Message], tools: Sequence[ToolSchema]) -> int:
        return len(self.tokenizer.encode(self._prompt(messages, tools)))

    def generate(
        self, messages: Sequence[Message], tools: Sequence[ToolSchema], on_text: OnText | None
    ) -> Turn:
        from mlx_lm import stream_generate
        from mlx_lm.sample_utils import make_logits_processors, make_sampler

        sampling = THINKING if self.thinking else NON_THINKING
        sampler = make_sampler(temp=sampling.temperature, top_p=sampling.top_p, top_k=sampling.top_k)
        processors = make_logits_processors(presence_penalty=sampling.presence_penalty)
        stream = AnswerFilter(
            on_text, thinking=self.thinking, think_end=self.tokenizer.think_end or THINK_END
        )
        pieces: list[str] = []
        for response in stream_generate(
            self.model,
            self.tokenizer,
            self._prompt(messages, tools),
            max_tokens=sampling.max_tokens,
            sampler=sampler,
            logits_processors=processors,
        ):
            pieces.append(response.text)
            stream.feed(response.text)
        stream.finish()
        parser = self.tokenizer.tool_parser
        if parser is None:
            raise RuntimeError("this model's tokenizer has no tool parser")
        return split_turn(
            "".join(pieces),
            parser,
            tools,
            thinking=self.thinking,
            think_end=self.tokenizer.think_end or THINK_END,
            start=self.tokenizer.tool_call_start or TOOL_CALL_START,
            end=self.tokenizer.tool_call_end or TOOL_CALL_END,
        )
