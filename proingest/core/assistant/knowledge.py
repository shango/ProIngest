"""What Ask reads instead of remembering: the fix notes and ProIngest's docs (plan 6.2, 6.6).

The pages are split at their headings into passages. `fix_notes` finds a rule's passage
by the rule ID in its heading; `search` ranks every passage against a question by BM25,
plain keyword ranking that needs no second model and no index on disk (a few hundred
passages score in milliseconds). The same ranking serves the Resolve manual
(`manual.py`), one passage per page.

The docs ship inside the Mac app under `docs/`, beside the `proingest` package
(`build/bundle.py`), which is the repo's own layout, so one path serves both.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path

DOCS_DIR = Path(__file__).resolve().parents[3] / "docs"

NOTES = ("RESOLVE_FIXES.md", "FAILED_RUNS.md")
"""The fix notes, for `fix_notes`: what a scan finds, and what a run finds."""

SEARCHED = (
    *NOTES,
    "WORKFLOW.md",
    "guide/quickstart.md",
    "guide/reference.md",
    "guide/install.md",
    "QC_RULES.md",
    "NAMING_SPEC.md",
)
"""The pages `docs(query)` searches: the user guide, the workflow, the notes, the rules and
the naming spec (plan 6.6). Developer pages (plans, reviews, audits) are left out: they
record decisions and history Ben has no use for."""

PASSAGE_LIMIT = 1800
"""Characters of one passage given to the model; the rest is cut with a note."""

NOTE_LIMIT = 4000
"""The same for a fix note, which is never cut: the notes are what Ask is told to rely on,
and QC-100's table of causes runs past `PASSAGE_LIMIT` (a test holds every note under this)."""


@dataclass(frozen=True)
class Passage:
    source: str
    """The page, e.g. `RESOLVE_FIXES.md`, or `Resolve manual`."""

    heading: str
    """The heading path, e.g. `Rule by rule > To fix in Resolve > QC-010. ...`, or a page."""

    text: str
    keys: tuple[str, ...] = ()
    """The rule IDs (`QC-010`), shared steps (`R1`) or `NO_PLATE` its heading names."""

    def render(self, limit: int = PASSAGE_LIMIT) -> str:
        body = self.text if len(self.text) <= limit else self.text[:limit].rstrip() + "\n(cut short)"
        return f"[{self.source}: {self.heading}]\n{body}"


_HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*$")
_RULE = re.compile(r"QC-(\d{3})")
_RANGE = re.compile(r"QC-(\d{3}) to QC-(\d{3})")
_STEP = re.compile(r"^(R\d+)\.")


def heading_keys(heading: str) -> tuple[str, ...]:
    """The rules a heading is about: `QC-101 to QC-121` is every rule in that range."""
    keys = [f"QC-{n}" for n in _RULE.findall(heading)]
    for low, high in _RANGE.findall(heading):
        keys += [f"QC-{n:03d}" for n in range(int(low), int(high) + 1)]
    if step := _STEP.match(heading):
        keys.append(step.group(1))
    if heading.lower().startswith("no plate"):
        keys.append("NO_PLATE")
    return tuple(dict.fromkeys(keys))


def split_page(source: str, text: str) -> list[Passage]:
    """One passage per heading, holding the text up to the next heading of any level."""
    passages: list[Passage] = []
    path: list[str] = []
    heading = ""
    body: list[str] = []
    in_code = False

    def flush() -> None:
        content = "\n".join(body).strip()
        if heading and content:
            passages.append(Passage(source, " > ".join(path), content, heading_keys(heading)))

    for line in text.splitlines():
        if line.startswith("```"):
            in_code = not in_code
        match = None if in_code else _HEADING.match(line)
        if match is None:
            body.append(line)
            continue
        flush()
        level = len(match.group(1))
        heading = match.group(2)
        path = [*path[: max(level - 2, 0)], heading] if level > 1 else []
        body = []
        if level == 1:
            heading = ""
    flush()
    return passages


@cache
def load_pages(names: tuple[str, ...], root: Path = DOCS_DIR) -> tuple[Passage, ...]:
    passages: list[Passage] = []
    for name in names:
        try:
            text = (root / name).read_text(encoding="utf-8")
        except OSError:
            continue
        passages += split_page(name, text)
    return tuple(passages)


def fix_notes(rule_id: str, root: Path = DOCS_DIR) -> str:
    """The fix note for a rule (`QC-012`), a shared step (`R1`) or `NO_PLATE`."""
    key = rule_id.strip().upper().replace("NO PLATE", "NO_PLATE")
    if re.fullmatch(r"QC-?\d{1,3}", key):
        key = f"QC-{int(key.removeprefix('QC').lstrip('-')):03d}"
    found = [p for p in load_pages(NOTES, root) if key in p.keys]
    if not found:
        return f"No fix note for {rule_id}. Try docs() with words from the message instead."
    return "\n\n".join(p.render(NOTE_LIMIT) for p in found)


_WORD = re.compile(r"[a-z0-9]+(?:[-.][a-z0-9]+)*")
STOP = frozenset(
    (
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "can",
        "do",
        "does",
        "for",
        "from",
        "has",
        "have",
        "how",
        "i",
        "if",
        "in",
        "is",
        "it",
        "its",
        "my",
        "no",
        "not",
        "of",
        "on",
        "or",
        "so",
        "that",
        "the",
        "this",
        "to",
        "was",
        "what",
        "when",
        "where",
        "which",
        "why",
        "will",
        "with",
        "you",
        "your",
    )
)


def words(text: str) -> list[str]:
    return [w for w in _WORD.findall(text.lower()) if w not in STOP]


@dataclass
class Index:
    """BM25 over passages (k1 1.5, b 0.75, the usual defaults)."""

    passages: Sequence[Passage]
    counts: list[Counter[str]] = field(init=False)
    frequency: Counter[str] = field(init=False)
    average: float = field(init=False)

    def __post_init__(self) -> None:
        self.counts = [Counter(words(p.heading + " " + p.text)) for p in self.passages]
        self.frequency = Counter(w for c in self.counts for w in c)
        self.average = sum(sum(c.values()) for c in self.counts) / max(len(self.counts), 1)

    def search(self, query: str, limit: int = 3) -> list[Passage]:
        terms = set(words(query))
        total = len(self.passages)
        scored: list[tuple[float, int]] = []
        for i, count in enumerate(self.counts):
            length = sum(count.values())
            score = 0.0
            for term in terms:
                tf = count.get(term, 0)
                if not tf:
                    continue
                df = self.frequency[term]
                idf = math.log(1 + (total - df + 0.5) / (df + 0.5))
                score += idf * tf * 2.5 / (tf + 1.5 * (0.25 + 0.75 * length / self.average))
            if score > 0:
                scored.append((score, i))
        scored.sort(key=lambda pair: (-pair[0], pair[1]))
        return [self.passages[i] for _, i in scored[:limit]]


@cache
def docs_index(root: Path = DOCS_DIR) -> Index:
    return Index(load_pages(SEARCHED, root))


def search_docs(query: str, root: Path = DOCS_DIR) -> str:
    found = docs_index(root).search(query)
    if not found:
        return "Nothing in ProIngest's docs matches. Try other words."
    return "\n\n".join(p.render(NOTE_LIMIT) for p in found)


def search_text(passages: Iterable[Passage], query: str, limit: int = 3) -> list[Passage]:
    return Index(list(passages)).search(query, limit)
