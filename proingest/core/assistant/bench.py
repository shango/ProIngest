"""`proingest --ask-bench [MODEL_FOLDER]`: how fast Ask's model is on this Mac (task 0.5, V7).

Hidden from `--help`, for the session on Ben's Mac with Resolve open. It loads the model
once, then asks one question at each prompt size in `SIZES`, with thinking off and on,
and prints for each: the time to the first token, the prompt and generation speeds
mlx-lm reports, when the answer itself began (after the reasoning, when thinking), and
the peak memory. The prompt is Ask's real system prompt and tools, padded with the docs
Ask reads, so it costs what a long conversation costs.

The measuring is here and Qt-free; `mlx_lm` is imported only by `mlx_stream`.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, TextIO

from proingest.core.assistant import knowledge, prompt
from proingest.core.assistant.backend import Message, ToolSchema
from proingest.core.assistant.mlx_backend import THINK_END
from proingest.core.assistant.tools import Workspace, read_tools
from proingest.core.models import Batch

SIZES = (4000, 12000)
"""Prompt tokens, as task 0.5 asks: a usual conversation, and a long one."""

ANSWER_TOKENS = {False: 200, True: 1500}
"""Tokens generated per question: enough to time generation, and with thinking on, enough
for the reasoning to end and the answer to start."""

QUESTION = (
    "Using only the notes above, what should Ben check first after a run fails because a disk "
    "is full? Answer in three short sentences."
)


class Piece(Protocol):
    """What mlx-lm's `stream_generate` yields (its `GenerationResponse`, 0.32.2)."""

    text: str
    prompt_tokens: int
    prompt_tps: float
    generation_tokens: int
    generation_tps: float
    peak_memory: float


Stream = Callable[[str, int], Iterable[Piece]]
"""(prompt text, most tokens to generate) -> the pieces as they come."""

Template = Callable[[Sequence[Message], Sequence[ToolSchema], bool], str]
"""(messages, tools, thinking) -> the prompt text the model reads."""

Count = Callable[[str], int]


@dataclass(frozen=True)
class Timing:
    size: int
    thinking: bool
    prompt_tokens: int
    first_token_s: float
    prompt_tps: float
    generation_tps: float
    generated: int
    peak_gb: float
    answer_after_s: float | None
    """Seconds until the answer began: after `</think>` when thinking; None if it never did."""

    def line(self) -> str:
        answer = "never" if self.answer_after_s is None else f"{self.answer_after_s:.1f} s"
        return (
            f"{self.prompt_tokens:>6} tokens, thinking {'on ' if self.thinking else 'off'}: "
            f"first token {self.first_token_s:.1f} s, answer began {answer}, "
            f"reading {self.prompt_tps:.0f} tok/s, writing {self.generation_tps:.1f} tok/s "
            f"({self.generated} tokens), peak memory {self.peak_gb:.1f} GB"
        )


def filler(root: Path = knowledge.DOCS_DIR) -> list[str]:
    """The docs Ask reads, a passage at a time."""
    return [f"{p.source}, {p.heading}\n{p.text}" for p in knowledge.load_pages(knowledge.SEARCHED, root)]


def padded(
    size: int, system: str, tools: Sequence[ToolSchema], text: Template, count: Count, passages: list[str]
) -> list[Message]:
    """Ask's messages with as many passages as keep the prompt at or under `size` tokens,
    found by halving, so the tokenizer runs a dozen times rather than once per passage."""

    def messages(n: int) -> list[Message]:
        notes = "\n\n".join(passages[:n])
        return [
            {"role": "system", "content": system},
            {"role": "user", "content": f"Notes:\n\n{notes}\n\n{QUESTION}"},
        ]

    low, high = 0, len(passages)
    while low < high:
        middle = (low + high + 1) // 2
        if count(text(messages(middle), tools, False)) <= size:
            low = middle
        else:
            high = middle - 1
    return messages(low)


def measure(
    size: int,
    thinking: bool,
    messages: list[Message],
    tools: Sequence[ToolSchema],
    text: Template,
    stream: Stream,
) -> Timing:
    started = time.monotonic()
    first: float | None = None
    thought: float | None = None
    seen = ""
    last: Piece | None = None
    for piece in stream(text(messages, tools, thinking), ANSWER_TOKENS[thinking]):
        now = time.monotonic() - started
        if first is None:
            first = now
        seen += piece.text
        if thought is None and THINK_END in seen:
            thought = now
        last = piece
    if last is None or first is None:
        raise RuntimeError("the model generated nothing")
    return Timing(
        size=size,
        thinking=thinking,
        prompt_tokens=last.prompt_tokens,
        first_token_s=first,
        prompt_tps=last.prompt_tps,
        generation_tps=last.generation_tps,
        generated=last.generation_tokens,
        peak_gb=last.peak_memory,
        answer_after_s=thought if thinking else first,
    )


def run(text: Template, count: Count, stream: Stream, out: TextIO, loaded_s: float) -> list[Timing]:
    tools = read_tools(Workspace(Batch()))
    schemas = [tool.schema() for tool in tools]
    system = prompt.system_prompt(tools, "")
    passages = filler()
    out.write(f"model loaded in {loaded_s:.1f} s\n")
    timings: list[Timing] = []
    for size in SIZES:
        messages = padded(size, system, schemas, text, count, passages)
        for thinking in (False, True):
            timing = measure(size, thinking, messages, schemas, text, stream)
            out.write(timing.line() + "\n")
            out.flush()
            timings.append(timing)
    return timings


def mlx_run(folder: Path, out: TextIO) -> list[Timing]:
    """The real model through mlx-lm. macOS on Apple Silicon only."""
    from mlx_lm import load, stream_generate

    started = time.monotonic()
    model, tokenizer = load(str(folder))
    loaded = time.monotonic() - started

    def text(messages: Sequence[Message], tools: Sequence[ToolSchema], thinking: bool) -> str:
        rendered: str = tokenizer.apply_chat_template(
            list(messages),
            tools=list(tools),
            add_generation_prompt=True,
            tokenize=False,
            enable_thinking=thinking,
        )
        return rendered

    def count(rendered: str) -> int:
        return len(tokenizer.encode(rendered))

    def stream(rendered: str, most: int) -> Iterator[Piece]:
        yield from stream_generate(model, tokenizer, rendered, max_tokens=most)

    return run(text, count, stream, out, loaded)


def mlx_check(out: TextIO) -> int:
    """`proingest --ask-mlx-check`: one small sum on the GPU, no model (task 0.1, V1).

    The first operation on the GPU loads mlx's Metal library, so this is what fails in a
    build that put `mlx.metallib` in the wrong place, in a second and without 20 GB.
    """
    try:
        import mlx.core as mx

        total = mx.sum(mx.arange(1000, stream=mx.gpu), stream=mx.gpu).item()
    except Exception as exc:  # anything mlx raises is the answer
        out.write(f"mlx check failed: {_chain(exc)}\n")
        return 1
    out.write(f"mlx {mx.__version__} on {mx.default_device()}: the sum of 0 to 999 is {total}\n")
    return 0 if total == 499500 else 1


def _chain(exc: BaseException) -> str:
    """The error and what caused it. mlx's extension reports a failed start as a bare
    ImportError ("Encountered an error while initializing the extension") whose cause holds
    the reason, which is the part worth sending back."""
    parts: list[str] = []
    seen: BaseException | None = exc
    while seen is not None and len(parts) < 5:
        parts.append(f"{type(seen).__name__}: {seen}")
        seen = seen.__cause__ or seen.__context__
    return " <- ".join(parts)
