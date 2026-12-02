"""build/ask_eval.py: Ask's test set. Its cases are held to the notes Ask reads, its scoring
is checked, and any recorded model turns in `tests/ask_recordings/` are replayed and scored
(task 8.2), so CI catches a change that breaks an answer the real model once gave."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from build import ask_eval
from build.ask_eval import CASES, Case, Expect
from proingest.core.assistant import actions, failed_run, knowledge
from proingest.core.assistant.backend import ScriptedBackend, ToolCall, Turn
from proingest.core.assistant.tools import Workspace, read_tools
from proingest.core.models import Batch

RECORDINGS = Path(__file__).parent / "ask_recordings"

NAMES = [case.name for case in CASES]


@pytest.mark.parametrize("case", CASES, ids=NAMES)
def test_each_case_builds_and_starts_a_conversation(case: Case, tmp_path: Path) -> None:
    batch, message = case.make(tmp_path)
    assert isinstance(batch, Batch) and message.strip()


@pytest.mark.parametrize("case", CASES, ids=NAMES)
def test_each_case_expects_what_its_note_says(case: Case) -> None:
    """Verified facts only: a word that shows the cause, and one that shows the fix, are in
    the fix note the model is expected to read."""
    note = knowledge.fix_notes(case.rule_id).lower()
    assert any(word.lower() in note for word in case.expect.cause), case.expect.cause
    assert any(word.lower() in note for word in case.expect.fix), case.expect.fix


@pytest.mark.parametrize("case", CASES, ids=NAMES)
def test_each_case_names_real_tools_and_cards(case: Case, tmp_path: Path) -> None:
    batch, _ = case.make(tmp_path)
    tools = {tool.name for tool in read_tools(Workspace(batch))}
    cards = set(actions.APP_ACTIONS) | {"shot_code", "shot_type", "rename", "set_aside", "rename_turnover"}
    assert set(case.expect.reads) <= tools
    assert set(case.expect.offers + case.expect.allowed) <= cards


def test_the_case_names_are_unique() -> None:
    assert len(set(NAMES)) == len(NAMES)


CASE = next(case for case in CASES if case.name == "qc142-folder-name")
GOOD = (
    "The stringout was not made because the turnover folder's name gives no number, date or shooter.\n\n"
    "Rename the folder to turnover###_MM_DD_YY_<shooter>. I can rename it for you."
)


def conversation(text: str = GOOD, *, read: bool = True, card: str = "rename_turnover") -> list[Turn]:
    turns = [Turn("", (ToolCall("fix_notes", {"rule_id": "QC-142"}),))] if read else []
    if card == "rename_turnover":
        arguments = {"turnover": "collected files", "new_name": ask_eval.TURNOVER, "why": "w"}
        turns.append(Turn("", (ToolCall("propose_rename_turnover", arguments),)))
    elif card:
        turns.append(Turn("", (ToolCall("propose_action", {"action": card, "why": "w"}),)))
    return [*turns, Turn(text)]


def scored(turns: list[Turn], tmp_path: Path) -> ask_eval.Score:
    return ask_eval.run_case(CASE, ScriptedBackend(turns), tmp_path)[1]


def test_a_right_answer_passes(tmp_path: Path) -> None:
    result = scored(conversation(), tmp_path)
    assert result.passed, result.problems


@pytest.mark.parametrize(
    ("turns", "problem"),
    [
        (conversation(read=False), "read"),
        (conversation(card=""), "offered"),
        (conversation("The folder's name gives no number.\n\nAsk the shooter about it."), "fix"),
        (conversation(GOOD.replace("number", "label").replace("name", "label")), "cause"),
        (conversation(GOOD + " That is QC-142."), "a rule ID Ben did not ask about"),
        (conversation(GOOD.replace(".", " " + chr(0x2014), 1)), "an em dash"),
        (conversation("rename the number " * 40), "a first paragraph over 60 words"),
        (conversation(GOOD, card="run"), "offered rename_turnover"),
    ],
)
def test_a_wrong_answer_is_caught(turns: list[Turn], problem: str, tmp_path: Path) -> None:
    result = scored(turns, tmp_path)
    if problem == "offered rename_turnover":
        assert "offered" in result.problems and "offered run" in result.problems
    else:
        assert problem in result.problems


def test_ben_s_own_rule_id_may_be_repeated() -> None:
    assert ask_eval.voice_problems("QC-012 means a clip is missing.", "What is QC-012?") == []


def test_an_opening_is_not_ben_s_question(tmp_path: Path) -> None:
    _, message = CASE.make(tmp_path)
    assert message.startswith(failed_run.OPENING_START)


def test_a_turn_survives_its_recording() -> None:
    turn = Turn("a", (ToolCall("x", {"k": "v"}), ToolCall("", error="cut off")), "why")
    assert ask_eval.turn_of(json.loads(json.dumps(ask_eval.turn_json(turn)))) == turn


RECORDED = sorted(RECORDINGS.glob("*.json")) if RECORDINGS.is_dir() else []


@pytest.mark.skipif(not RECORDED, reason="no model turns recorded yet (task 8.3, on a Mac)")
@pytest.mark.parametrize("path", RECORDED, ids=[path.stem for path in RECORDED])
def test_a_recorded_answer_still_passes(path: Path, tmp_path: Path) -> None:
    record = json.loads(path.read_text(encoding="utf-8"))
    case = next(case for case in CASES if case.name == record["case"])
    turns = [ask_eval.turn_of(turn) for turn in record["turns"]]
    _, result = ask_eval.run_case(case, ScriptedBackend(turns), tmp_path)
    assert result.passed == record["passed"], result.problems


def test_expect_defaults_to_reading_the_note() -> None:
    assert Expect(cause=("a",), fix=("b",)).reads == ("fix_notes",)
