"""core/assistant/failed_run.py: when Ask speaks first, and what it starts from."""

from __future__ import annotations

from pathlib import Path

from proingest.core.assistant import actions, failed_run, prompt
from proingest.core.assistant.backend import ScriptedBackend, ToolCall, Turn
from proingest.core.assistant.loop import Conversation
from proingest.core.assistant.tools import Workspace, read_tools
from proingest.core.models import Batch, Deliverable, QCResult, ShotRow, Turnover
from tests.fixtures.names import identity_of


def deliverable(name: str, status: str, *results: QCResult) -> Deliverable:
    return Deliverable("exr_4k", name, Path("/d") / name, 1, status=status, qc=list(results))  # type: ignore[arg-type]


def batch_with(*rows: ShotRow, turnover_qc: list[QCResult] | None = None) -> Batch:
    turnover = Turnover("t1", Path("/src/turnover161_10_28_26_x"), qc=turnover_qc or [])
    return Batch(turnovers=[turnover], rows=list(rows))


def row(code: str, *deliverables: Deliverable) -> ShotRow:
    return ShotRow("t1", f"{code}.mov", identity=identity_of(f"{code}_pl01"), deliverables=list(deliverables))


MISSING = QCResult(
    "QC-100", "error", "deliverable", "ffmpeg exited 1: Invalid data found when processing input"
)
COUNT = QCResult("QC-111", "error", "deliverable", "frame count 47, expected 48")


def test_a_clean_run_says_nothing() -> None:
    batch = batch_with(row("SECA0001", deliverable("a", "done")))
    assert failed_run.failed_run(batch, stopped=False) is None


def test_a_stopped_run_says_nothing() -> None:
    batch = batch_with(row("SECA0001", deliverable("a", "failed", MISSING)))
    assert failed_run.failed_run(batch, stopped=True) is None


def test_one_cause_many_files_is_one_item() -> None:
    batch = batch_with(
        row("SECA0005", deliverable("a4k", "failed", MISSING), deliverable("ahd", "failed", MISSING)),
        row("SECA0006", deliverable("b", "failed", COUNT), deliverable("c", "done")),
    )
    summary = failed_run.failed_run(batch, stopped=False)
    assert summary is not None
    assert summary.headline == "3 files of 2 shots were not made."
    assert [(c.rule_id, c.shots, len(c.files)) for c in summary.causes] == [
        ("QC-100", ["SECA0005"], 2),
        ("QC-111", ["SECA0006"], 1),
    ]


def test_one_shot_is_named() -> None:
    batch = batch_with(
        row("SECA0005", deliverable("a", "failed", MISSING), deliverable("b", "failed", MISSING))
    )
    summary = failed_run.failed_run(batch, stopped=False)
    assert summary is not None and summary.headline == "2 files of SECA0005 were not made."


def test_the_stringout_and_the_reports() -> None:
    batch = batch_with(
        row("SECA0001", deliverable("a", "done")),
        turnover_qc=[
            QCResult("QC-142", "error", "turnover", "the stringout was not written: no turnover number")
        ],
    )
    summary = failed_run.failed_run(batch, stopped=False, reports_written=False)
    assert summary is not None
    assert summary.headline == "A stringout is missing or has gaps; the reports were not written."
    assert summary.causes[0].files == ["the stringout of turnover161_10_28_26_x"]


def test_qc_150_after_a_run_not_stopped() -> None:
    shot = row("SECA0001", deliverable("a", "done"))
    shot.qc.append(QCResult("QC-150", "error", "row", "SECA0001_pl01_raw_hd_v01 was not delivered"))
    summary = failed_run.failed_run(batch_with(shot), stopped=False)
    assert summary is not None and summary.causes[0].rule_id == "QC-150"


def test_a_refused_run() -> None:
    refused = QCResult("QC-062", "error", "batch", "/Volumes/Out is not writable: read-only")
    summary = failed_run.failed_run(batch_with(), stopped=False, refused=refused)
    assert summary is not None and summary.refused is refused
    text = failed_run.opening(summary)
    assert "QC-062 /Volumes/Out is not writable" in text


def test_the_opening_states_facts_then_asks_ask_to_speak_first() -> None:
    batch = batch_with(*(row(f"SECA{n:04d}", deliverable(f"f{n}", "failed", MISSING)) for n in range(1, 8)))
    summary = failed_run.failed_run(batch, stopped=False)
    assert summary is not None
    lines = failed_run.opening(summary).splitlines()
    assert lines[1] == "In short: 7 files of 7 shots were not made."
    assert lines[2].startswith(
        "- QC-100, 7 files, shots SECA0001, SECA0002, SECA0003, SECA0004, SECA0005 and 2 more:"
    )
    assert lines[-1].startswith("Speak to Ben first")


def test_the_conversation_starts_from_the_opening_and_can_offer_a_card(tmp_path: Path) -> None:
    """The plumbing of plan 6.4: the opening is the first message, the model reads a fix
    note, proposes a re-scan, and answers; the card reaches the panel."""
    batch = batch_with(row("SECA0005", deliverable("a", "failed", MISSING)))
    summary = failed_run.failed_run(batch, stopped=False)
    assert summary is not None
    ws = Workspace(batch)
    tools = read_tools(ws) + actions.action_tools(ws)
    backend = ScriptedBackend(
        [
            Turn("", (ToolCall("fix_notes", {"rule_id": "QC-100"}),)),
            Turn(
                "", (ToolCall("propose_action", {"action": "rescan_shot", "shot": "SECA0005", "why": "w"}),)
            ),
            Turn("One file of SECA0005 was not made. ..."),
        ]
    )
    conversation = Conversation(backend, tools, prompt.system_prompt(tools, ""))
    reply = conversation.ask(failed_run.opening(summary))
    first_prompt = backend.prompts[0][0]
    assert first_prompt[1]["content"].startswith("ProIngest's run has just finished")
    assert "[FAILED_RUNS.md: Failure by failure > QC-100." in backend.prompts[1][0][-1]["content"]
    (card,) = reply.proposals
    assert isinstance(card, actions.Proposal) and card.action == "rescan_shot"
    assert reply.text.startswith("One file of SECA0005")
