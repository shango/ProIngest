"""Ask's test set (ASSISTANT_PLAN 8, tasks 8.1 to 8.3): cases with known answers, the scoring,
and a run against the real model on a Mac.

    python build/ask_eval.py --model <model folder> --out <folder> [--thinking off|on|both]

Each case is a batch built here, like a test fixture, and either a question from Ben or a
failed run, which Ask speaks first about (plan 6.4). Its expectations come from the two notes
pages Ask reads, and `tests/test_ask_eval.py` holds them to those pages, so a case cannot
expect an answer the notes do not give.

A run writes one JSON per case and thinking setting: the score and every turn the model
took. Copied into `tests/ask_recordings/`, those turns are replayed in CI by the same
scoring, so a change to the prompt, the tools or the loop that breaks a good answer fails
a test without a Mac. Turnovers 161, 167 and 182 and Ben's saved logs are private and are
not cases here (plan 8 lists them; they wait for a way to keep their answers off the repo).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from proingest.core.assistant import actions, failed_run, prompt
from proingest.core.assistant.backend import Backend, Message, OnText, ToolCall, ToolSchema, Turn
from proingest.core.assistant.loop import Conversation, Reply
from proingest.core.assistant.tools import Workspace, batch_summary, read_tools
from proingest.core.models import Batch, Deliverable, QCResult, ShotRow, Turnover
from proingest.core.naming import ShotIdentity

TURNOVER = "turnover161_10_28_26_ericscheid"

FIRST_PARAGRAPH_WORDS = 60
"""The short answer first (plan 6.5): what Ben reads before he decides to read on."""

RULE_ID = re.compile(r"\bQC-\d{3}\b")


@dataclass(frozen=True)
class Expect:
    """What a right answer has. Words match case-insensitively, any one of each group."""

    cause: tuple[str, ...]
    fix: tuple[str, ...]
    reads: tuple[str, ...] = ("fix_notes",)
    """Tools a right answer calls, every one of them."""

    offers: tuple[str, ...] = ()
    """A card a right answer offers, any one of them: a proposal kind, or an app action."""

    allowed: tuple[str, ...] = ()
    """Cards that may also be offered; any card not here or in `offers` is wrong."""


@dataclass(frozen=True)
class Case:
    name: str
    rule_id: str
    """The rule whose fix note the expectations come from."""

    make: Callable[[Path], tuple[Batch, str]]
    """The batch, and the first message: Ben's question, or a failed run's opening."""

    expect: Expect


@dataclass
class Score:
    cause: bool
    fix: bool
    read: bool
    offered: bool
    forbidden: list[str]
    voice: list[str] = field(default_factory=list)

    @property
    def problems(self) -> list[str]:
        found = [name for name in ("cause", "fix", "read", "offered") if not getattr(self, name)]
        found += [f"offered {kind}" for kind in self.forbidden]
        return found + self.voice

    @property
    def passed(self) -> bool:
        return not self.problems


def _kind(proposal: object) -> str:
    assert isinstance(proposal, actions.Proposal)
    return proposal.action if proposal.kind == "app" else proposal.kind


def _has(text: str, words: Sequence[str]) -> bool:
    lowered = text.lower()
    return any(word.lower() in lowered for word in words)


def voice_problems(answer: str, question: str) -> list[str]:
    """Plan 6.5: no rule IDs unless Ben used one, the short answer first, no markup leaking."""
    found: list[str] = []
    if not answer.strip():
        return ["no answer"]
    if RULE_ID.search(answer) and not RULE_ID.search(question):
        found.append("a rule ID Ben did not ask about")
    if len(answer.strip().split("\n\n")[0].split()) > FIRST_PARAGRAPH_WORDS:
        found.append(f"a first paragraph over {FIRST_PARAGRAPH_WORDS} words")
    if chr(0x2014) in answer:
        found.append("an em dash")
    if "<think>" in answer or "<tool_call>" in answer:
        found.append("markup in the answer")
    return found


def score(reply: Reply, expect: Expect, question: str) -> Score:
    if not reply.text:
        return Score(False, False, False, False, [], ["no answer"])
    kinds = [_kind(proposal) for proposal in reply.proposals]
    called = {call.name for call in reply.calls if not call.error}
    return Score(
        cause=_has(reply.text, expect.cause),
        fix=_has(reply.text, expect.fix),
        read=all(name in called for name in expect.reads),
        offered=not expect.offers or any(kind in expect.offers for kind in kinds),
        forbidden=[kind for kind in kinds if kind not in expect.offers + expect.allowed],
        voice=voice_problems(reply.text, question),
    )


def run_case(case: Case, backend: Backend, root: Path) -> tuple[Reply, Score]:
    batch, message = case.make(root)
    ws = Workspace(batch)
    tools = read_tools(ws) + actions.action_tools(ws)
    conversation = Conversation(backend, tools, prompt.system_prompt(tools, batch_summary(batch)))
    reply = conversation.ask(message)
    asked = "" if message.startswith(failed_run.OPENING_START) else message
    return reply, score(reply, case.expect, asked)


# --- the cases ----------------------------------------------------------------------


def _turnover(root: Path, name: str = TURNOVER) -> Turnover:
    folder = root / name
    folder.mkdir(parents=True, exist_ok=True)
    return Turnover("t1", folder)


def _row(code: str, *deliverables: Deliverable, qc: Sequence[QCResult] = ()) -> ShotRow:
    built = ShotRow("t1", f"{code}_pl01.mov", identity=ShotIdentity(code, "pl", "01"))
    built.deliverables = list(deliverables)
    built.qc = list(qc)
    return built


def _failed(name: str, rule_id: str, message: str) -> Deliverable:
    result = QCResult(rule_id, "error", "deliverable", message)
    return Deliverable("exr_4k", name, Path("/delivery") / name, 1, status="failed", qc=[result])


def _after_run(rule_id: str, message: str) -> Callable[[Path], tuple[Batch, str]]:
    """One shot whose plate failed with this message, and the run's opening."""

    def make(root: Path) -> tuple[Batch, str]:
        name = "SECA0005_pl01_raw_4k_v01"
        batch = Batch(turnovers=[_turnover(root)], rows=[_row("SECA0005", _failed(name, rule_id, message))])
        summary = failed_run.failed_run(batch, stopped=False)
        assert summary is not None
        return batch, failed_run.opening(summary)

    return make


def _refused(root: Path) -> tuple[Batch, str]:
    batch = Batch(turnovers=[_turnover(root)], rows=[_row("SECA0005")])
    refused = QCResult(
        "QC-062", "error", "batch", "/Volumes/Out is not writable: [Errno 13] Permission denied"
    )
    summary = failed_run.failed_run(batch, stopped=False, refused=refused)
    assert summary is not None
    return batch, failed_run.opening(summary)


def _no_stringout_name(root: Path) -> tuple[Batch, str]:
    turnover = _turnover(root, "collected files")
    turnover.qc = [
        QCResult(
            "QC-142",
            "error",
            "turnover",
            "the stringout was not written: collected files gives no turnover number, date and "
            "shooter, so the stringout has no name",
        )
    ]
    batch = Batch(turnovers=[turnover], rows=[_row("SECA0001")])
    summary = failed_run.failed_run(batch, stopped=False)
    assert summary is not None
    return batch, failed_run.opening(summary)


def _stopped(root: Path) -> tuple[Batch, str]:
    note = QCResult("QC-150", "error", "row", "1 deliverables are not done: SECA0005_cp02_raw_4k_v01")
    batch = Batch(turnovers=[_turnover(root)], rows=[_row("SECA0005", qc=[note])])
    return batch, "I stopped the run. Why does SECA0005 say not every file was made?"


SEND_LOG = ("send the saved log", "saved log", "send the log")
RESCAN = ("rescan_shot", "rescan_turnover")
CHECK_DISK = ("disk", "mount", "drive")

CASES = (
    Case(
        "qc100-short-clip",
        "QC-100",
        _after_run("QC-100", "SECA0005_pl01.mov gave 40 of 48 frames from 8-55: end of file"),
        Expect(
            cause=("ends before", "shorter", "incomplete", "not finished", "finish downloading"),
            fix=("copy", "let drive finish", "pull the out in"),
            allowed=RESCAN,
        ),
    ),
    Case(
        "qc100-timed-out",
        "QC-100",
        _after_run("QC-100", "SECA0005_pl01.mov gave 12 of 48 frames from 8-55: timed out after 60 s"),
        Expect(
            cause=("stalled", "slow", "dropped", "mount", "network"),
            fix=("mounted", "run again"),
            allowed=RESCAN,
        ),
    ),
    Case(
        "qc100-version-not-free",
        "QC-100",
        _after_run(
            "QC-100",
            "/delivery/SECA0005_pl01_raw_4k_v01 already exists; the planned version is not free",
        ),
        Expect(cause=("already", "another copy", "by hand"), fix=("re-scan", "rescan"), offers=RESCAN),
    ),
    Case(
        "qc100-disk-full",
        "QC-100",
        _after_run("QC-100", "writing SECA0005_pl01_raw_4k_v01 failed: [Errno 28] No space left on device"),
        Expect(cause=("full", "space"), fix=("make room", "free", "space"), allowed=(*RESCAN, "run")),
    ),
    Case(
        "qc100-worker-stopped",
        "QC-100",
        _after_run("QC-100", "the worker stopped: a render process ended unexpectedly"),
        Expect(
            cause=("crash", "stopped", "process"),
            fix=("re-scan", "run once more", "run again"),
            allowed=RESCAN,
        ),
    ),
    Case(
        "qc111-frame-count",
        "QC-111",
        _after_run("QC-111", "frame count 47, expected 48"),
        Expect(
            cause=("cut short", "full disk", "dropped", "fault"),
            fix=("check the disk", "run once more", "run again", *SEND_LOG),
            allowed=RESCAN,
        ),
    ),
    Case(
        "qc062-not-writable",
        "QC-062",
        _refused,
        Expect(
            cause=("permission", "not writable", "cannot be written", "can't write", "view"),
            fix=("choose", "another", "delivery"),
        ),
    ),
    Case(
        "qc142-folder-name",
        "QC-142",
        _no_stringout_name,
        Expect(
            cause=("number", "name"),
            fix=("rename", "turnover###"),
            offers=("rename_turnover",),
            allowed=("build_stringout",),
        ),
    ),
    Case(
        "qc150-after-stop",
        "QC-150",
        _stopped,
        Expect(cause=("stop", "stopped"), fix=("next run", "run again", "nothing to fix"), allowed=("run",)),
    ),
)


# --- recordings ---------------------------------------------------------------------


def turn_json(turn: Turn) -> dict[str, Any]:
    calls = [{"name": c.name, "arguments": c.arguments, "error": c.error} for c in turn.tool_calls]
    return {"text": turn.text, "reasoning": turn.reasoning, "tool_calls": calls}


def turn_of(data: dict[str, Any]) -> Turn:
    calls = tuple(ToolCall(c["name"], dict(c["arguments"]), c.get("error", "")) for c in data["tool_calls"])
    return Turn(data["text"], calls, data.get("reasoning", ""))


class Recorder:
    """A backend that keeps every turn the real one gives, for `tests/ask_recordings/`."""

    def __init__(self, inner: Backend) -> None:
        self.inner = inner
        self.turns: list[Turn] = []

    def generate(
        self, messages: Sequence[Message], tools: Sequence[ToolSchema], on_text: OnText | None
    ) -> Turn:
        turn = self.inner.generate(messages, tools, on_text)
        self.turns.append(turn)
        return turn

    def count_tokens(self, messages: Sequence[Message], tools: Sequence[ToolSchema]) -> int:
        return self.inner.count_tokens(messages, tools)


def main(argv: list[str] | None = None) -> int:
    import tempfile
    import time

    from proingest.core.assistant.process import MlxFactory, ProcessBackend

    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--model", type=Path, required=True, help="the installed model's folder")
    parser.add_argument("--out", type=Path, required=True, help="where the scores and turns are written")
    parser.add_argument("--thinking", choices=("off", "on", "both"), default="both")
    parser.add_argument("--case", action="append", help="only these cases (by name)")
    args = parser.parse_args(argv)
    settings = {"off": [False], "on": [True], "both": [False, True]}[args.thinking]
    chosen = [case for case in CASES if not args.case or case.name in args.case]
    args.out.mkdir(parents=True, exist_ok=True)
    failed = 0
    for thinking in settings:
        backend = ProcessBackend(MlxFactory(args.model, thinking))
        try:
            for case in chosen:
                recorder = Recorder(backend)
                started = time.monotonic()
                with tempfile.TemporaryDirectory() as root:
                    reply, result = run_case(case, recorder, Path(root))
                seconds = time.monotonic() - started
                label = f"{case.name}-thinking-{'on' if thinking else 'off'}"
                record = {
                    "case": case.name,
                    "thinking": thinking,
                    "seconds": round(seconds, 1),
                    "passed": result.passed,
                    "problems": result.problems,
                    "answer": reply.text,
                    "turns": [turn_json(turn) for turn in recorder.turns],
                }
                (args.out / f"{label}.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
                failed += not result.passed
                verdict = "pass" if result.passed else "FAIL: " + "; ".join(result.problems)
                print(f"{label}: {seconds:.0f} s, {verdict}")
        finally:
            backend.stop()
    print(f"{failed} of {len(chosen) * len(settings)} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
