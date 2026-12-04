"""core/assistant/knowledge.py: every rule Ben can meet has a fix note, and search finds it."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from proingest.core import fixit
from proingest.core.assistant import knowledge

REPO = Path(__file__).resolve().parent.parent


def live_run_rules() -> list[str]:
    """Every QC-1xx rule QC_RULES.md lists and has not retired: what a run can report."""
    rules = []
    for line in (REPO / "docs" / "QC_RULES.md").read_text(encoding="utf-8").splitlines():
        match = re.match(r"\| (QC-1\d\d) \| ([A-Za-z]+)", line)
        if match and match.group(2) != "RETIRED":
            rules.append(match.group(1))
    return rules


def test_docs_dir_is_the_repo_s() -> None:
    assert knowledge.DOCS_DIR == REPO / "docs"
    for name in knowledge.SEARCHED:
        assert (knowledge.DOCS_DIR / name).is_file(), name


@pytest.mark.parametrize("rule", [*sorted(fixit.ADVICE), "NO_PLATE"])
def test_every_scan_rule_has_a_note(rule: str) -> None:
    assert not knowledge.fix_notes(rule).startswith("No fix note")


@pytest.mark.parametrize("rule", live_run_rules())
def test_every_run_rule_has_a_note(rule: str) -> None:
    note = knowledge.fix_notes(rule)
    assert note.startswith("[FAILED_RUNS.md"), rule


@pytest.mark.parametrize("step", [f"R{n}" for n in range(1, 9)])
def test_every_shared_step_has_a_note(step: str) -> None:
    assert knowledge.fix_notes(step).startswith(f"[RESOLVE_FIXES.md: Steps used by many fixes > {step}.")


@pytest.mark.parametrize("asked", ["QC-012", "qc-012", "QC012", "qc12", " QC-012 "])
def test_rule_ids_are_read_loosely(asked: str) -> None:
    assert "QC-012. A clip is not in the turnover folder." in knowledge.fix_notes(asked)


def test_an_unknown_rule_says_so() -> None:
    assert knowledge.fix_notes("QC-999").startswith("No fix note for QC-999")


def test_heading_keys() -> None:
    assert set(knowledge.heading_keys("QC-101 to QC-121. A file was made")) == {
        f"QC-{n}" for n in range(101, 122)
    }
    assert knowledge.heading_keys("QC-143 and QC-144. Stand-ins") == ("QC-143", "QC-144")
    assert knowledge.heading_keys("R3. Export the EDL") == ("R3",)
    assert knowledge.heading_keys("No plate. A shot has reference clips") == ("NO_PLATE",)


def test_split_page_keeps_headings_out_of_code_blocks() -> None:
    page = "# Title\n\nintro\n\n## One\n\ntext one\n\n```\n# not a heading\n```\n\n### Two\n\ntext two\n"
    passages = knowledge.split_page("x.md", page)
    assert [p.heading for p in passages] == ["One", "One > Two"]
    assert "# not a heading" in passages[0].text


def test_no_fix_note_is_cut() -> None:
    """Ask's test set found QC-100's note cut before its full disk row (2026-12-02)."""
    longest = max(len(p.text) for p in knowledge.load_pages(knowledge.NOTES))
    assert longest <= knowledge.NOTE_LIMIT
    assert "No space left on device" in knowledge.fix_notes("QC-100")


def test_a_long_passage_is_cut_with_a_note() -> None:
    passage = knowledge.Passage("x.md", "H", "word " * 1000)
    assert passage.render(limit=100).endswith("(cut short)")


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("a clip is not in the turnover folder", "QC-012. A clip is not in the turnover folder."),
        ("how do I export the AMFs", "R4. Export the AMFs"),
        ("set the camera a clip was shot on", "R5. Set the camera"),
        ("the delivery folder cannot be written to", "QC-062. The delivery folder cannot be written to."),
        ("relink a clip", "R6. Relink a clip"),
    ],
)
def test_search_finds_the_section(question: str, expected: str) -> None:
    assert expected in knowledge.search_docs(question)


def test_search_with_nothing_to_find() -> None:
    assert knowledge.search_docs("zzzz qqqq").startswith("Nothing in ProIngest's docs matches")
