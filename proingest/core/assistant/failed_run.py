"""After a run that went wrong, Ask speaks first (plan 6.4, A5).

The user, 2026-12-02: "If the tool has a failed export, or portion fails to export, the
model should initiate the conversation with acknowledgement of an issue, then some things
to try or a solution."

`failed_run` decides whether a finished run counts (a run Ben stopped does not) and
gathers what went wrong, grouped by cause: one cause behind many files is one thing to
fix (memory `ben-is-colorist-and-editor`). `opening` turns that into the first message
of the conversation, written by the app, so the model starts from facts rather than
from a question it has to investigate before it can say anything.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

from proingest.core.models import Batch, QCResult

STRINGOUT_RULES = ("QC-142", "QC-144")
"""A stringout not written, or written with black or missing events."""


@dataclass
class Cause:
    rule_id: str
    message: str
    """ProIngest's message for the first file, as evidence."""

    shots: list[str] = field(default_factory=list)
    files: list[str] = field(default_factory=list)


@dataclass
class Summary:
    headline: str
    """What went wrong, in one plain line."""

    causes: list[Cause]
    refused: QCResult | None = None
    reports_written: bool = True


def failed_run(
    batch: Batch, *, stopped: bool, refused: QCResult | None = None, reports_written: bool = True
) -> Summary | None:
    """What went wrong in the run that just ended, or None if nothing did or Ben stopped it.

    `refused` is the QC-062 result when the run never started; `reports_written` is
    False when the spreadsheets could not be written.
    """
    if refused is not None:
        return Summary("The run did not start: the delivery folder cannot be written to.", [], refused)
    if stopped:
        return None
    causes: dict[str, Cause] = {}

    def add(result: QCResult, shot: str, file: str) -> None:
        cause = causes.setdefault(result.rule_id, Cause(result.rule_id, result.message))
        if shot and shot not in cause.shots:
            cause.shots.append(shot)
        if file:
            cause.files.append(file)

    failed_files = 0
    for row in batch.rows:
        shot = row.shot_code or row.clip_name
        for deliverable in row.deliverables:
            if deliverable.status != "failed":
                continue
            failed_files += 1
            errors = [r for r in deliverable.qc if r.severity == "error"]
            add(
                errors[0] if errors else QCResult("QC-100", "error", "deliverable", "not made"),
                shot,
                deliverable.name,
            )
        for result in row.qc:
            if result.rule_id == "QC-150":
                add(result, shot, "")
    for turnover in batch.turnovers:
        for result in turnover.qc:
            if result.rule_id in STRINGOUT_RULES and result.severity != "info":
                add(result, "", f"the stringout of {turnover.folder.name}")
    for result in batch.qc:
        if result.rule_id == "QC-151":
            add(result, "", "")
    if not causes and reports_written:
        return None
    return Summary(
        _headline(causes, failed_files, reports_written), list(causes.values()), None, reports_written
    )


def _headline(causes: dict[str, Cause], failed_files: int, reports_written: bool) -> str:
    parts = []
    shots = {shot for cause in causes.values() for shot in cause.shots}
    if failed_files:
        files = "1 file" if failed_files == 1 else f"{failed_files} files"
        of = f" of {next(iter(shots))}" if len(shots) == 1 else f" of {len(shots)} shots" if shots else ""
        parts.append(f"{files}{of} {'was' if failed_files == 1 else 'were'} not made")
    if any(rule in causes for rule in STRINGOUT_RULES):
        parts.append("a stringout is missing or has gaps")
    if not reports_written:
        parts.append("the reports were not written")
    if not parts:
        parts.append("not everything was delivered")
    text = "; ".join(parts)
    return text[0].upper() + text[1:] + "."


OPENING_START = "ProIngest's run has just finished"
"""How an opening begins, so a reader of the conversation can tell it from Ben's question."""


def opening(summary: Summary, findings: Sequence[str] = ()) -> str:
    """The first message, from the app: the facts, then what Ask is to do with them."""
    lines = [f"{OPENING_START}, and something went wrong.", f"In short: {summary.headline}"]
    if summary.refused is not None:
        lines.append(f"ProIngest's message: {summary.refused.rule_id} {summary.refused.message}")
    for cause in summary.causes:
        where = ", ".join(cause.shots[:5]) + (
            f" and {len(cause.shots) - 5} more" if len(cause.shots) > 5 else ""
        )
        count = f"{len(cause.files)} files" if len(cause.files) != 1 else "1 file"
        lines.append(
            f"- {cause.rule_id}, {count}" + (f", shots {where}" if where else "") + f": {cause.message}"
        )
    if not summary.reports_written:
        lines.append("- the QC log and shot tracker spreadsheets were not written")
    lines += [f"- {line}" for line in findings]
    lines.append(
        "Speak to Ben first, without waiting for a question. Start with one line saying what went "
        "wrong. Then, for each cause, read its fix note and the files, and tell him what to check "
        "or try. Then offer what you can do with your propose tools, such as a re-scan or a rename. "
        "Group by cause; never list every file."
    )
    return "\n".join(lines)
