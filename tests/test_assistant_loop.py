"""core/assistant/loop.py through the scripted backend: tools run, mistakes come back as text."""

from __future__ import annotations

from typing import Any

from proingest.core.assistant.backend import ScriptedBackend, ToolCall, Turn
from proingest.core.assistant.loop import DROPPED, Conversation, Tool, ToolOutput, check_arguments


def echo_tool(log: list[dict[str, Any]] | None = None) -> Tool:
    def run(**kwargs: Any) -> str:
        if log is not None:
            log.append(kwargs)
        return f"note for {kwargs['rule_id']}"

    return Tool(
        name="fix_notes",
        description="The fix note for a rule.",
        parameters={"rule_id": {"type": "string"}, "short": {"type": "boolean"}},
        run=run,
        required=("rule_id",),
    )


def call(name: str = "fix_notes", **arguments: Any) -> Turn:
    return Turn(text="", tool_calls=(ToolCall(name, arguments),))


def test_a_plain_answer() -> None:
    backend = ScriptedBackend([Turn("Rename the clip.")])
    reply = Conversation(backend, [echo_tool()], "system").ask("What now?")
    assert reply.text == "Rename the clip."
    messages, tools = backend.prompts[0]
    assert [m["role"] for m in messages] == ["system", "user"]
    assert tools[0]["function"]["name"] == "fix_notes"
    assert tools[0]["function"]["parameters"]["required"] == ["rule_id"]


def test_a_tool_call_runs_and_its_result_is_seen() -> None:
    seen: list[dict[str, Any]] = []
    backend = ScriptedBackend([call(rule_id="QC-012"), Turn("Done reading.")])
    conversation = Conversation(backend, [echo_tool(seen)], "system")
    reply = conversation.ask("Why?")
    assert seen == [{"rule_id": "QC-012"}]
    assert reply.text == "Done reading." and [c.name for c in reply.calls] == ["fix_notes"]
    second, _ = backend.prompts[1]
    assert second[-2]["tool_calls"][0]["function"] == {
        "name": "fix_notes",
        "arguments": {"rule_id": "QC-012"},
    }
    assert second[-1] == {"role": "tool", "content": "note for QC-012"}


def test_mistakes_become_tool_errors_not_exceptions() -> None:
    def broken(**_: Any) -> str:
        raise RuntimeError("disk gone")

    tools = [echo_tool(), Tool("folder", "List.", {}, broken)]
    backend = ScriptedBackend(
        [
            call("nope"),
            call(),
            call(rule_id="QC-1", shade="red"),
            call(rule_id=12),
            Turn("", (ToolCall("fix_notes", error="no closing tag"),)),
            call("folder"),
            Turn("I could not read that."),
        ]
    )
    reply = Conversation(backend, tools, "system").ask("?")
    results = [m["content"] for m in backend.prompts[-1][0] if m["role"] == "tool"]
    assert results[0].startswith("error: there is no tool nope")
    assert results[1] == "error: fix_notes needs rule_id"
    assert "has no argument shade" in results[2]
    assert results[3] == "error: rule_id must be of type string"
    assert "could not be read (no closing tag)" in results[4]
    assert results[5] == "error: folder failed: disk gone"
    assert reply.text == "I could not read that."


def test_after_max_calls_it_must_answer_without_tools() -> None:
    backend = ScriptedBackend([call(rule_id="A"), call(rule_id="B"), call(rule_id="C")])
    reply = Conversation(backend, [echo_tool()], "system", max_calls=2).ask("?")
    assert len(reply.calls) == 2
    assert backend.prompts[-1][1] == []
    assert backend.prompts[-1][0][-1]["role"] == "tool"


def test_proposals_are_collected_for_the_panel() -> None:
    card = object()
    tool = Tool("propose", "Suggest.", {}, lambda: ToolOutput("proposed", card))
    backend = ScriptedBackend([call("propose"), Turn("Shall I?")])
    assert Conversation(backend, [tool], "system").ask("?").proposals == [card]


def test_the_oldest_tool_results_are_dropped_first() -> None:
    big = "x" * 2000

    tool = Tool("big", "Big.", {"n": {"type": "integer"}}, lambda n: f"{n}:{big}")
    backend = ScriptedBackend([call("big", n=1), call("big", n=2), call("big", n=3), Turn("ok")])
    conversation = Conversation(backend, [tool], "system", token_budget=1300)
    conversation.ask("?")
    last = [m["content"] for m in backend.prompts[-1][0] if m["role"] == "tool"]
    assert last[0] == DROPPED and last[-1].startswith("3:")


def test_the_conversation_carries_on() -> None:
    backend = ScriptedBackend([Turn("One."), Turn("Two.")])
    conversation = Conversation(backend, [], "system")
    conversation.ask("first")
    conversation.ask("second")
    assert [m["role"] for m in backend.prompts[-1][0]] == ["system", "user", "assistant", "user"]


def test_check_arguments_rejects_a_bool_for_an_integer() -> None:
    tool = Tool("t", "T.", {"n": {"type": "integer"}}, lambda n: "")
    assert check_arguments(tool, {"n": True}) == "n must be of type integer"
    assert check_arguments(tool, {"n": 3}) == ""
