"""core/assistant/mlx_backend.py's text handling, which runs without mlx."""

from __future__ import annotations

import re
import sys
from typing import Any

import pytest

from proingest.core.assistant import mlx_backend
from proingest.core.assistant.mlx_backend import AnswerFilter, split_turn


def qwen_parse(text: str, tools: Any) -> dict[str, Any]:
    """The shape mlx-lm's `qwen3_coder.parse_tool_call` returns, for the text inside the
    markers: `<function=name>` and `<parameter=key>value</parameter>` blocks."""
    match = re.fullmatch(r"<function=([^>\s]+)>(.*)</function>", text, re.DOTALL)
    if match is None:
        raise ValueError("No function provided.")
    arguments = {
        k: v.strip("\n")
        for k, v in re.findall(r"<parameter=([^>\s]+)>(.*?)</parameter>", match[2], re.DOTALL)
    }
    return {"name": match[1], "arguments": arguments}


CALL = (
    "<tool_call>\n<function=fix_notes>\n<parameter=rule_id>\nQC-012\n</parameter>\n</function>\n</tool_call>"
)


def test_a_plain_answer() -> None:
    turn = split_turn("Rename the clip.\n", qwen_parse, [], thinking=False)
    assert (turn.text, turn.tool_calls, turn.reasoning) == ("Rename the clip.", (), "")


def test_text_then_a_call() -> None:
    turn = split_turn("Let me read the note.\n\n" + CALL, qwen_parse, [], thinking=False)
    assert turn.text == "Let me read the note."
    (call,) = turn.tool_calls
    assert (call.name, call.arguments, call.error) == ("fix_notes", {"rule_id": "QC-012"}, "")


def test_two_calls() -> None:
    other = CALL.replace("fix_notes", "findings").replace("rule_id", "shot")
    turn = split_turn(CALL + "\n" + other, qwen_parse, [], thinking=False)
    assert [c.name for c in turn.tool_calls] == ["fix_notes", "findings"]


def test_reasoning_is_kept_apart() -> None:
    turn = split_turn("The clip is renamed.\n</think>\n\nRename it back.", qwen_parse, [], thinking=True)
    assert (turn.reasoning, turn.text) == ("The clip is renamed.", "Rename it back.")


def test_thinking_that_never_ends_is_an_error_the_loop_reports() -> None:
    turn = split_turn("hmm, still thinking", qwen_parse, [], thinking=True)
    assert turn.tool_calls[0].error.startswith("the answer ran out of room")


@pytest.mark.parametrize(
    ("text", "error"),
    [
        ("<tool_call>\n<function=fix_notes>\n<parameter=rule_id>\nQC-0", "cut off"),
        ("<tool_call>\nnot a call\n</tool_call>", "No function provided."),
    ],
)
def test_a_bad_call_becomes_an_error(text: str, error: str) -> None:
    (call,) = split_turn(text, qwen_parse, [], thinking=False).tool_calls
    assert call.name == "" and error in call.error


def stream(pieces: list[str], thinking: bool) -> str:
    shown: list[str] = []
    answer = AnswerFilter(shown.append, thinking=thinking)
    for piece in pieces:
        answer.feed(piece)
    answer.finish()
    return "".join(shown)


def test_the_stream_shows_the_answer_only() -> None:
    assert stream(["Two files ", "were not ", "made."], thinking=False) == "Two files were not made."


def test_the_stream_hides_reasoning_split_across_pieces() -> None:
    assert (
        stream(["I should ", "check.</th", "ink>\n\nTwo files", " failed."], thinking=True)
        == "Two files failed."
    )


def test_the_stream_stops_at_a_tool_call_split_across_pieces() -> None:
    assert stream(["Let me look.\n<tool", "_call>\n<function=x>"], thinking=False) == "Let me look."


def test_a_lone_angle_bracket_is_not_held_forever() -> None:
    assert stream(["a < b", " and done"], thinking=False) == "a < b and done"


def test_the_card_s_sampling() -> None:
    """Plan 3: non-thinking 0.7 / 0.8 / 20 / 1.5, thinking 1.0 / 0.95 / 20 / 1.5."""
    assert (mlx_backend.NON_THINKING.temperature, mlx_backend.NON_THINKING.top_p) == (0.7, 0.8)
    assert (mlx_backend.THINKING.temperature, mlx_backend.THINKING.top_p) == (1.0, 0.95)
    assert mlx_backend.NON_THINKING.top_k == mlx_backend.THINKING.top_k == 20


def test_importing_it_does_not_import_mlx() -> None:
    assert "mlx_lm" not in sys.modules
