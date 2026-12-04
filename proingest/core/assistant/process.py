"""The model in its own process (plan 7, task 4.2).

Started with the spawn context, as the render workers are (`build/entry.py`'s
`freeze_support` covers a frozen spawn), so the model's 20 GB, a crash or a memory spike
cannot take the window with it. `ProcessBackend` is a `Backend` to the conversation loop
and forwards each call over two queues to `serve`, which runs the real backend.

Started on first use and stopped when idle or on close, by the window, so Resolve gets the
memory back. The child is told to stay offline before anything that could reach the
network is imported (A9).
"""

from __future__ import annotations

import multiprocessing
import os
import queue
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from multiprocessing.context import SpawnProcess
from pathlib import Path
from typing import Any

from proingest.core.assistant.backend import Backend, Message, OnText, ToolSchema, Turn

OFFLINE = {"HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1", "HF_HUB_DISABLE_TELEMETRY": "1"}

POLL_S = 0.5
"""How often a wait checks the child is still alive."""


class ModelStopped(Exception):
    """The model process could not load or has ended; the message is for the panel."""


@dataclass(frozen=True)
class MlxFactory:
    """Makes the real backend in the child; picklable, so spawn can send it."""

    folder: Path
    thinking: bool = False

    def __call__(self) -> Backend:
        from proingest.core.assistant.mlx_backend import MlxBackend

        return MlxBackend(self.folder, thinking=self.thinking)


def serve(requests: Any, responses: Any, make_backend: Callable[[], Backend]) -> None:
    """The child: load, say ready, then answer requests until told to stop (None)."""
    os.environ.update(OFFLINE)
    try:
        backend = make_backend()
    except Exception as exc:
        responses.put(("error", f"the model could not be loaded: {exc}"))
        return
    responses.put(("ready",))
    while (request := requests.get()) is not None:
        kind, messages, tools = request
        try:
            if kind == "count":
                responses.put(("count", backend.count_tokens(messages, tools)))
            else:
                turn = backend.generate(messages, tools, lambda piece: responses.put(("text", piece)))
                responses.put(("turn", turn))
        except Exception as exc:
            responses.put(("error", f"the model failed: {exc}"))


class ProcessBackend:
    def __init__(self, make_backend: Callable[[], Backend]) -> None:
        self.make_backend = make_backend
        self.context = multiprocessing.get_context("spawn")
        self.process: SpawnProcess | None = None
        self.requests: Any = None
        self.responses: Any = None
        self.ready = False

    @property
    def running(self) -> bool:
        return self.process is not None and self.process.is_alive()

    def start(self) -> None:
        if self.running:
            return
        self.requests = self.context.Queue()
        self.responses = self.context.Queue()
        self.ready = False
        self.process = self.context.Process(
            target=serve,
            args=(self.requests, self.responses, self.make_backend),
            name="ProIngest-Ask",
            daemon=True,
        )
        self.process.start()

    def stop(self, timeout: float = 5.0) -> None:
        if self.process is None:
            return
        if self.process.is_alive():
            self.requests.put(None)
            self.process.join(timeout)
            if self.process.is_alive():
                self.process.terminate()
                self.process.join(timeout)
        self.process = None
        self.ready = False

    def _next(self) -> tuple[Any, ...]:
        while True:
            try:
                message: tuple[Any, ...] = self.responses.get(timeout=POLL_S)
                return message
            except queue.Empty:
                if not self.running:
                    code = self.process.exitcode if self.process is not None else None
                    self.process = None
                    raise ModelStopped(f"the model process ended (exit code {code})") from None

    def _call(self, kind: str, messages: Sequence[Message], tools: Sequence[ToolSchema]) -> tuple[Any, ...]:
        self.start()
        if not self.ready:
            self._expect("ready")
            self.ready = True
        self.requests.put((kind, list(messages), list(tools)))
        return self._next()

    def _expect(self, kind: str) -> tuple[Any, ...]:
        message = self._next()
        if message[0] == "error":
            self.stop()
            raise ModelStopped(message[1])
        if message[0] != kind:
            raise ModelStopped(f"the model process said {message[0]!r} where {kind!r} was expected")
        return message

    def count_tokens(self, messages: Sequence[Message], tools: Sequence[ToolSchema]) -> int:
        message = self._call("count", messages, tools)
        if message[0] == "error":
            raise ModelStopped(message[1])
        return int(message[1])

    def generate(
        self, messages: Sequence[Message], tools: Sequence[ToolSchema], on_text: OnText | None
    ) -> Turn:
        message = self._call("generate", messages, tools)
        while message[0] == "text":
            if on_text is not None:
                on_text(message[1])
            message = self._next()
        if message[0] == "error":
            raise ModelStopped(message[1])
        turn: Turn = message[1]
        return turn
