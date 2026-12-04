"""`proingest --ask-selftest <model folder>`: one question to the model, for support (task 4.3).

Hidden from `--help`. It goes the whole way the Ask tab does: the model in its own
process, the system prompt, the read tools, a tool call and an answer, so a frozen build
on a Mac shows whether mlx loads, the spawn works and the model calls tools. It passes
when the model reads the fix note it was asked to and then answers.
"""

from __future__ import annotations

import time
from typing import TextIO

from proingest.core.assistant import prompt
from proingest.core.assistant.backend import Backend
from proingest.core.assistant.loop import Conversation
from proingest.core.assistant.process import ModelStopped
from proingest.core.assistant.tools import Workspace, read_tools
from proingest.core.models import Batch

QUESTION = "What does QC-012 mean, and how is it fixed? Read its fix note first."


def run(backend: Backend, out: TextIO) -> int:
    tools = read_tools(Workspace(Batch()))
    conversation = Conversation(backend, tools, prompt.system_prompt(tools, ""))
    started = time.monotonic()
    first: list[float] = []

    def shown(piece: str) -> None:
        if not first:
            first.append(time.monotonic() - started)
        out.write(piece)
        out.flush()

    out.write(f"Q: {QUESTION}\nA: ")
    try:
        reply = conversation.ask(QUESTION, on_text=shown)
    except ModelStopped as exc:
        out.write(f"\nAsk self-test failed: {exc}\n")
        return 1
    out.write("\n\n")
    for call in reply.calls:
        out.write(
            f"called {call.name or '?'} {call.arguments}{f' error: {call.error}' if call.error else ''}\n"
        )
    if first:
        out.write(f"first text after {first[0]:.1f} s; ")
    out.write(f"all of it in {time.monotonic() - started:.1f} s\n")
    read_note = any(call.name == "fix_notes" and not call.error for call in reply.calls)
    passed = read_note and bool(reply.text)
    out.write("passed\n" if passed else "failed: no answer, or the fix note was not read\n")
    return 0 if passed else 1
