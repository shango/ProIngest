"""core/assistant/prompt.py: short, in step with WORKFLOW.md, and naming every tool."""

from __future__ import annotations

import re
from pathlib import Path

from proingest.core.assistant import prompt
from proingest.core.assistant.loop import Tool

REPO = Path(__file__).resolve().parent.parent

TERMS = [
    "Copy with trim",
    "Shot Type",
    "File Name",
    "AMF",
    "CLF",
    "EDL",
    "ALE",
    "debayer",
    "24",
    "stringout",
    "colorChart",
    "mirrorBall",
    "greyBall",
    "sizeRef",
    "HDRI",
]


def tools() -> list[Tool]:
    return [
        Tool("fix_notes", "The fix note for a rule. Long detail.", {}, lambda: ""),
        Tool("folder", "What is in the turnover folder.", {}, lambda: ""),
    ]


def test_the_briefing_names_every_actor() -> None:
    for actor in ("shooters", "Ben", "ProIngest"):
        assert actor in prompt.BRIEFING


def test_the_briefing_s_terms_are_workflow_md_s() -> None:
    """A term the briefing teaches the model must still be the workflow page's."""
    workflow = (REPO / "docs" / "WORKFLOW.md").read_text(encoding="utf-8")
    for term in TERMS:
        assert term in prompt.BRIEFING, term
        assert term in workflow, term


def test_every_tool_is_named() -> None:
    text = prompt.system_prompt(tools(), "")
    assert "- fix_notes: The fix note for a rule." in text
    assert "- folder: What is in the turnover folder." in text


def test_no_rule_ids_and_no_words_ben_would_look_up_in_the_voice() -> None:
    text = prompt.system_prompt(tools(), "turnover161: 12 clips, 1 held back")
    assert not re.search(r"QC-\d", text)
    assert "turnover161: 12 clips" in text


def test_it_stays_short() -> None:
    """About four characters a token: the whole prompt well under 1,500 tokens."""
    assert len(prompt.system_prompt(tools(), "")) < 6000


def test_no_em_dashes() -> None:
    assert chr(0x2014) not in prompt.system_prompt(tools(), "")
