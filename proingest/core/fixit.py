"""The Fix-it report: what Ben needs to change, in plain words, as one HTML page.

User, 2026-10-06: a link above the Details dock, named "Fix-it report", opening in the
browser. Written for the colorist rather than the editor: he knows basic editing and
color, and is not a Resolve expert. So each QC rule he can act on gets a sentence in
his terms (`ADVICE`), every clip it applies to is listed once under it, and the rule IDs
stay out of sight. Rules about the editor's own choices (In/Out edits, the delivery
root, a run) are not his and are left out.

Built from the QC results already on the batch, so the page says what the Issues dock
says. The page is self-contained: no fonts or scripts from anywhere, because it is
opened from disk and sent on as a file.
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Literal, NamedTuple

from proingest import __version__
from proingest.core import atomic, exports, frames, models, naming, planner, qc, scan
from proingest.core.models import Batch, QCResult, ShotRow, Turnover

Where = Literal["resolve", "folder", "look"]

SECTIONS: dict[Where, str] = {
    "resolve": "Fix in Resolve",
    "folder": "Fix in the turnover folder",
    "look": "Worth a look",
}
"""Where each fix happens, in the order the page shows them."""


@dataclass(frozen=True)
class Advice:
    where: Where
    title: str
    """What is wrong, as a short sentence."""

    explain: str
    """Why it matters and what to do, in a sentence or two."""

    detail: Literal["none", "message", "handles"] = "none"
    """What each listed clip adds: nothing, the tool's own message, or which side is short
    of spare frames (QC-030)."""


def _shot_type_example(kind: str) -> str:
    """`pl01` for an element, `pl01_wit01` for a witness cam, a still's name as it is."""
    if kind == naming.WITNESS_KIND:
        return f"pl01_{kind}01"
    return kind + "01" if kind in naming.ELEMENT_TYPES else kind


ADVICE: dict[str, Advice] = {
    "QC-001": Advice(
        "resolve",
        "The EDL or the metadata CSV is missing.",
        "Export both from the timeline into the turnover folder.",
        "message",
    ),
    "QC-002": Advice(
        "resolve",
        "The EDL or the metadata CSV cannot be read.",
        "Export it again from the timeline.",
        "message",
    ),
    "QC-004": Advice(
        "resolve",
        "The EDL or the metadata CSV is empty.",
        "Export it again from the timeline, with the clips on it.",
        "message",
    ),
    "QC-010": Advice(
        "resolve",
        "A clip's Shot or Shot Type cannot be used.",
        "Shot looks like SECA0012. Shot Type is one of: "
        + ", ".join(_shot_type_example(t) for t in naming.CLIP_TYPES)
        + ", HDRI01, LDRI01, styleFrame, avidRef01, meas01, recon01. Correct it in the clip's metadata.",
        "message",
    ),
    "QC-011": Advice(
        "resolve",
        "Two clips have the same Shot Type number.",
        "Both would deliver under one name. Renumber as below.",
        "message",
    ),
    "QC-033": Advice(
        "look", "A plate is shorter than usual.", "Delivered as cut. Fine if intended.", "message"
    ),
    "QC-034": Advice(
        "look", "A plate is longer than usual.", "Delivered as cut. Fine if intended.", "message"
    ),
    "QC-089": Advice("look", "An EXR shot is over the frame limit.", "Delivered as cut.", "message"),
    "QC-020": Advice(
        "look",
        "A plate is 8 bit or 4:2:0.",
        "Delivered, but color edges may band. Supply a 10 bit 4:2:2 version if there is one.",
        "message",
    ),
    "QC-046": Advice(
        "resolve",
        "A clip has no input color space.",
        "Held back: the tool cannot convert it. Set its input color space in Resolve and export its "
        "AMF again.",
        "message",
    ),
    "QC-047": Advice(
        "resolve",
        "A clip's input color space is unknown to the tool.",
        "Check it in Resolve. If it is right, tell the editor which camera this is.",
        "message",
    ),
    "QC-065": Advice(
        "resolve",
        "The two Shot Type columns disagree.",
        "Make them match in the clip's metadata.",
    ),
    "QC-066": Advice(
        "resolve",
        "A clip with a Shot Type is not in the cut.",
        "Put it on the timeline, or clear its Shot Type.",
    ),
    "QC-067": Advice(
        "resolve",
        "The tool cannot tell which cut is which clip.",
        "Use each clip once per range, and no two clips at one timecode.",
        "message",
    ),
    "QC-068": Advice(
        "resolve",
        "A clip on the timeline is not in the metadata CSV.",
        "Not delivered. Add it to the metadata export with a Shot and Shot Type (HDRI for an HDRI).",
    ),
    "QC-072": Advice(
        "resolve",
        "Two different clips have the same still name.",
        "Only one is delivered. If they differ, renumber as below.",
        "message",
    ),
    "QC-071": Advice(
        "resolve",
        "The ALE does not match the EDL.",
        "Export the ALE again from the same timeline, or remove it.",
    ),
    "QC-073": Advice(
        "look",
        "A clip is retimed or reversed.",
        "Delivered at normal speed. Fine if intended.",
        "message",
    ),
    "QC-075": Advice(
        "resolve",
        "An AMF cannot be used.",
        "Export the AMFs again from the timeline, one per clip.",
        "message",
    ),
    "QC-076": Advice(
        "resolve",
        "A CLF an AMF names is missing or changed.",
        "Export the clip's AMF and CLF again, together.",
        "message",
    ),
    "QC-077": Advice(
        "resolve",
        "Part of a clip's AMF is not applied.",
        "This part of the AMF is not applied. Check the shot still looks right.",
        "message",
    ),
    "QC-079": Advice(
        "look",
        "An AMF names an unknown viewing setup.",
        "References were made for Rec.709. Check the project's output color space.",
        "message",
    ),
    "QC-082": Advice(
        "resolve",
        "A clip's AMF names no CLF.",
        "Its CDL was used as the grade. Fine for primaries only; otherwise export its CLF.",
    ),
    "QC-012": Advice(
        "folder",
        "A clip is not in the turnover folder.",
        "Copy it in, or relink the timeline to the camera original.",
    ),
    "QC-013": Advice("folder", "Two files match one clip.", "Remove the extra copy.", "message"),
    "QC-014": Advice("folder", "A file cannot be opened.", "Copy it into the folder again.", "message"),
    "QC-015": Advice("folder", "An image sequence has missing frames.", "Copy it in again.", "message"),
    "QC-083": Advice(
        "folder",
        "An HDRI or LDRI render is missing.",
        "Render it into the turnover folder and relink the timeline event to it.",
        "message",
    ),
    "QC-022": Advice("folder", "A clip's format cannot be read.", "Supply it as ProRes.", "message"),
    "QC-023": Advice("look", "A clip is not UHD (3840 x 2160).", "Delivered fitted to UHD.", "message"),
    "QC-026": Advice("look", "A clip is not 24 fps.", "Delivered at 24 fps, frame for frame.", "message"),
    "QC-027": Advice(
        "look", "A clip has drop-frame timecode.", "Delivered anyway. Check its timecode.", "message"
    ),
    "QC-041": Advice("folder", "Several sound files match a plate.", "Keep one per plate.", "message"),
    "QC-042": Advice(
        "look",
        "A plate's sound file cannot be read.",
        "Delivered without sound. Copy it in again.",
        "message",
    ),
    "QC-028": Advice("look", "A clip has no timecode.", "Fine if the camera recorded none.", "message"),
    "QC-030": Advice(
        "look",
        "A cut has few or no handles.",
        "Fine if intended; otherwise extend the cut on the timeline.",
        "handles",
    ),
    "QC-040": Advice("look", "A plate has no sound.", "Fine if shot without sound."),
    "QC-043": Advice(
        "look",
        "A plate's sound is a different length from the cut.",
        "Check it is the right file.",
        "message",
    ),
    "QC-064": Advice(
        "look",
        "Some clips have no Shot Type, so they are skipped.",
        "Fine for alternate takes. To deliver one, give it a Shot and Shot Type.",
    ),
}
"""Every rule Ben can act on, in his words. A rule not here is the editor's, or the tool's."""

NO_PLATE = Advice(
    "look",
    "A shot has reference clips but no plate.",
    "Check the Shot is typed right on these clips. Fine if the shot has no plate here.",
)
"""Not a QC rule: turnover134's mirror ball typed SECA0001 for SECA0011 (2026-10-06)."""

KIND_WORDS = {
    "pl": "plate",
    "cp": "clean plate",
    "el": "element",
    "wit": "witness",
    "meas": "measurement",
    "recon": "recon",
    "avidRef": "Avid reference",
    "colorChart": "color chart",
    "greyBall": "grey ball",
    "mirrorBall": "mirror ball",
    "sizeRef": "size reference",
}


class Clip(NamedTuple):
    """One line under an item: the clip's name, its shot, where it is on the timeline, and
    what is particular to it."""

    who: str = ""
    name: str = ""
    """The clip's name as the timeline has it. The EDL's `FROM CLIP NAME` is paired with the
    CSV's `File Name` (`clf.ColorSession.candidates`), so the two are one name."""

    detail: str = ""
    looked_for: str = ""
    """The full path of the file the tool looked for and did not find, or found wrong."""

    named_by: str = ""
    """Which of Ben's files names it or says what is wrong: the EDL, the CSV, an AMF."""

    at: str = ""
    """The record timecode of the clip's event, so it can be found on the timeline."""


@dataclass
class Item:
    """One thing to fix, and every clip it applies to."""

    advice: Advice
    blocks: bool = False
    clips: list[Clip] = field(default_factory=list)


@dataclass
class TurnoverReport:
    turnover: Turnover
    clips: int
    blocked: int
    items: list[Item]
    whole: bool = False
    """Nothing in this turnover is delivered: it read no rows (QC-001, QC-002, QC-004) or its
    folder has moved (QC-069). `blocked` alone said "Nothing held back" then (review,
    2026-11-08)."""


TURNOVER_STOPPING_RULES = models.TURNOVER_STOPPING_RULES
"""The turnover errors that leave it nothing to deliver: no EDL or CSV, one that will not
parse, or one that is empty (`scan.scan_turnover` returns no rows, or rows with no cut).
Every other turnover error, such as QC-071, holds no clip on its own."""


def report_name(batch: Batch, when: date | None = None) -> str:
    """`fixit_report_<batch>_<YYYYMMDD>.html`, beside the two spreadsheets (NAMING_SPEC section 5)."""
    return naming.fixit_report_html(batch.name, when or date.today())


def report_path(
    batch: Batch,
    delivery_root: Path,
    when: date | None = None,
    show_pattern: str = naming.DEFAULT_SHOW_PATTERN,
) -> Path:
    """Beside the two spreadsheets, under `<delivery_root>/<show>/_reports/`."""
    qc_log, _ = exports.report_paths(batch, delivery_root, when, show_pattern)
    return qc_log.parent / report_name(batch, when)


def write(batch: Batch, path: Path, when: date | None = None) -> Path:
    """Write the page, through a temporary name so a half-written page is never left."""
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + ".part")
    partial.write_text(render(batch, when), encoding="utf-8")
    atomic.replace(partial, path)
    return path


def reports(batch: Batch) -> list[TurnoverReport]:
    """Each turnover's items, in the order the page shows them."""
    return [_turnover_report(batch, turnover) for turnover in batch.turnovers]


def _turnover_report(batch: Batch, turnover: Turnover) -> TurnoverReport:
    # A clip the editor skipped is his choice, not Ben's to fix (review, 2026-11-11).
    rows = [row for row in batch.rows if row.turnover_id == turnover.turnover_id and not row.skipped]
    # What "no plate" looks at: an HDRI, a style frame or an Avid reference is no clip of a shot's.
    delivered = [row for row in rows if not qc.is_hdri(row) and not qc.is_stringout_only(row)]
    # What "every clip" counts, held and all: whatever delivers a file, an HDRI's mp4 and an Avid
    # reference included (review, 2026-11-11: an HDRI held, and not counted, read as every clip).
    counted = [row for row in rows if not qc.is_style_frame(row)]
    items: dict[str, Item] = {}
    whole = turnover.turnover_id in planner.held_turnovers(batch)
    for result in turnover.qc:
        stops = result.holds and result.rule_id in TURNOVER_STOPPING_RULES
        whole |= stops
        if result.rule_id not in ADVICE or result.severity == "info":
            continue  # not Ben's, or a note for the QC log rather than something to fix
        _add(items, result.rule_id, ADVICE[result.rule_id], result, _turnover_clips(result, delivered), stops)
    rate = batch.project_rate.nominal()
    for row in rows:
        for result in row.qc:
            if result.rule_id in ADVICE and result.severity != "info":
                clip = _clip(row, result, turnover, rate)
                if result.rule_id == "QC-011":
                    clip = clip._replace(detail=same_name_detail(row, batch.rows))
                _add(items, result.rule_id, ADVICE[result.rule_id], result, [clip], result.holds)
    # What the planner holds, the editor's own errors (QC-031) included: they are left out of
    # the items, not out of the count (review, 2026-11-11).
    blocked = sum(1 for row in counted if planner.holding_errors(row))
    if whole:
        blocked = len(counted)
    if orphans := _without_a_plate(delivered):
        _add(items, "NO_PLATE", NO_PLATE, None, orphans)
    order = list(SECTIONS)
    ranked = sorted(items.items(), key=lambda kv: (order.index(kv[1].advice.where), not kv[1].blocks, kv[0]))
    return TurnoverReport(turnover, len(counted), blocked, [item for _, item in ranked], whole)


def _add(
    items: dict[str, Item],
    key: str,
    advice: Advice,
    result: QCResult | None,
    clips: list[Clip],
    blocks: bool = False,
) -> None:
    """`blocks` is whether this finding keeps something from being delivered: a row's error
    that holds it, or a turnover error that leaves the turnover nothing (review, 2026-11-08:
    a turnover's QC-071 holds no row and was labelled as stopping clips)."""
    item = items.setdefault(key, Item(advice))
    if result is not None and blocks:
        item.blocks = True
    item.clips.extend(clip for clip in clips if clip not in item.clips)


def _turnover_clips(result: QCResult, rows: list[ShotRow]) -> list[Clip]:
    """QC-064 names its clips after a colon; a clip also on a row of its own is a
    duplicate row (turnover135's C026_S003). Other turnover rules name no clip."""
    if result.rule_id == "QC-064":
        named = {row.clip_name for row in rows}
        names = [name.strip() for name in result.message.split(": ", 1)[-1].split(",") if name.strip()]
        return [Clip(name=name, detail=DUPLICATE_ROW if name in named else "") for name in names]
    if result.rule_id == "QC-068" and (cut := _UNLISTED.match(_plain(result.message))):
        return [Clip(name=cut["name"], who=cut["events"])]
    if ADVICE[result.rule_id].detail == "message":
        return [Clip(detail=_plain(result.message))]
    return []


_UNLISTED = re.compile(r"(?P<name>.+) is on the timeline \((?P<events>EDL events? [^)]+)\)")
"""QC-068's warning, `C2195.MP4 is on the timeline (EDL event 004) but not ...`: its clip
and events, so the line is the clip rather than the heading said again."""


DUPLICATE_ROW = "it is also on another row that has a Shot Type, so this blank row can go"


def _without_a_plate(rows: list[ShotRow]) -> list[Clip]:
    """The clips of every shot that has reference clips and no plate in this turnover."""
    plated = {row.shot_code for row in rows if row.identity and row.identity.kind == "pl"}
    return [Clip(_who(row), row.clip_name) for row in rows if row.shot_code and row.shot_code not in plated]


def _clip(row: ShotRow, result: QCResult, turnover: Turnover, rate: int) -> Clip:
    """`SECA0012 plate`, its file, then what is particular to this clip, the file the tool
    looked for and which of Ben's files named it (user, 2026-10-07: "very specific, filename
    the tool is looking for along with the expected path ... what is reporting the file")."""
    return Clip(
        _who(row),
        row.clip_name,
        _no_color_detail(turnover) if _has_no_color(row, result) else _detail(row, result),
        _looked_for(row, result, turnover),
        _named_by(row, result, turnover, rate),
        frames.frames_to_timecode(row.record_in, rate) if row.record_out > row.record_in else "",
    )


_CLF_NAMED = re.compile(r"^(?P<amf>\S+\.amf): (?P<clf>\S+\.clf) ", re.IGNORECASE)
"""QC-076's message, `<AMF>: <CLF> is missing`, as `scan._grade_of` writes it."""


def _looked_for(row: ShotRow, result: QCResult, turnover: Turnover) -> str:
    """The full path of the file a missing, doubled or unreadable file finding is about."""
    folder = turnover.folder
    rule = result.rule_id
    if rule == "QC-022" and row.media is not None:
        return str(row.media.path)
    if rule in ("QC-012", "QC-013", "QC-014", "QC-022", "QC-083"):
        return str(folder / row.clip_name)
    if rule == "QC-076" and (named := _CLF_NAMED.match(_plain(result.message))):
        return str(folder / named["clf"])
    return ""


def _named_by(row: ShotRow, result: QCResult, turnover: Turnover, rate: int) -> str:
    """Which of Ben's files names the clip, for a finding that holds it or a missing file."""
    csv = f"the metadata CSV ({turnover.csv_path.name})" if turnover.csv_path else "the metadata CSV"
    edl = f"the EDL ({turnover.edl_path.name})" if turnover.edl_path else "the EDL"
    cut = row.record_out > row.record_in
    at = f", at {frames.frames_to_timecode(row.record_in, rate)} on the timeline" if cut else ""
    amf = f"the AMF ({row.grade.amf.name})" if row.grade is not None else "the clip's AMF"
    rule = result.rule_id
    if rule in ("QC-012", "QC-013", "QC-014", "QC-022"):
        return f"{csv}, File Name column" + (f", and {edl}{at}" if cut else "")
    if rule == "QC-083":
        return f"{edl}{at}, and {csv}, File Name column"
    if rule == "QC-076" and (named := _CLF_NAMED.match(_plain(result.message))):
        return f"the AMF ({named['amf']})"
    if rule in ("QC-010", "QC-065"):
        return f"{csv}, Shot and Shot Type columns"
    if rule == "QC-011":
        return ""  # the detail names both clips and the number to use
    if rule == "QC-066":
        return f"{csv} lists it; {edl} has no event that cuts it"
    if rule == "QC-067":
        return f"{edl} and {csv}"
    if rule == "QC-046" and row.grade is not None:
        return amf  # it matched and names no input transform (review, 2026-11-08)
    if rule == "QC-046":
        return f"no AMF, and no Input Color Space in {csv}"
    if rule == "QC-047" and row.grade is None and row.source_encoding_origin == "CSV":
        return f"{csv}, Input Color Space column"
    if rule in ("QC-047", "QC-082") and row.grade is not None:
        return amf
    if rule == "QC-075":
        return f"the AMFs in the turnover folder, for {edl}{at}"
    return ""


def same_name_detail(row: ShotRow, rows: list[ShotRow]) -> str:
    """`C2196.MP4 and C2209.MP4 are both SHOT3012 cp02. Make one cp03.` One line for
    every clip sharing the name, so they list together (turnover161, 2026-11-11: the user asked
    for "pl01 wasn't incremented", not "another row in this batch")."""
    key = qc.identity_key(row)
    if key is None:
        return ""
    names = [other.clip_name for other in rows if qc.identity_key(other) == key]
    free = qc.free_names(row, rows, max(len(names) - 1, 1))
    listed = ", ".join(names[:-1]) + f" and {names[-1]}"
    renumber = (
        f"Make one {free[0]}." if len(free) == 1 else f"Renumber {', '.join(free[:-1])} and {free[-1]}."
    )
    return f"{listed} are {'both' if len(names) == 2 else 'all'} {key}. {renumber}"


def _has_no_color(row: ShotRow, result: QCResult) -> bool:
    """QC-046 with no AMF matched: a matched AMF that names no input transform says so itself."""
    return result.rule_id == "QC-046" and row.grade is None


def _no_color_detail(turnover: Turnover) -> str:
    """Whether the folder had AMFs at all: at 14:15 on 2026-11-10 turnover161's had none, a new
    EDL having arrived before them, and "no AMF grades the clip" did not say so."""
    if any(result.message == scan.NO_AMF for result in turnover.qc):
        return "The turnover folder has no AMFs at all, and the metadata CSV has no Input Color Space."
    return (
        "No usable AMF in the turnover folder is for this clip, and the metadata CSV has no Input Color "
        "Space."
    )


def _who(row: ShotRow) -> str:
    """`SECA0012 plate`. A clip whose Shot or Shot Type did not read is named by what the
    metadata says, so every line points at a shot (user, 2026-10-07)."""
    identity = row.identity
    if identity is None:
        if row.shot_code:
            return row.shot_code
        said = f"{row.csv_shot} {row.csv_shot_type}".strip()
        return said if row.csv_shot else f"{said}, no Shot in the metadata".lstrip(", ")
    word = KIND_WORDS.get(identity.kind, identity.kind)
    number = "" if identity.index in ("", "01", "1") else f" {int(identity.index)}"
    return f"{row.shot_code} {word}{number}"


def _detail(row: ShotRow, result: QCResult) -> str:
    if result.rule_id == "QC-047":
        return _color_space_detail(row, result)
    kind = ADVICE[result.rule_id].detail
    if kind == "message":
        return _plain(result.message)
    if kind == "handles":
        return _handles_detail(result.message)
    return ""


def _color_space_detail(row: ShotRow, result: QCResult) -> str:
    """Where the unknown input color space came from, as far as the tool can show it (user,
    2026-10-12: "If an issue is not coming from somewhere the tool can verify, I'd rather it
    say, This clip is appearing as a rec709, please investigate why")."""
    space = row.source_encoding
    if row.grade is not None:
        return _plain(result.message)  # the AMF's own input transform, which `_named_by` names
    if space is not None and row.source_encoding_origin == "CSV":
        # An AMF at the clip's timeline index that names another clip is passed over (QC-075, info).
        passed = next((r.message for r in row.qc if r.rule_id == "QC-075"), None)
        why = f"{passed}. So the" if passed else "No AMF was matched to this clip, so the"
        return f"{why} metadata CSV's Input Color Space column was used. It says {space!r}."
    if space is not None:
        return f"This clip is appearing as {space!r}, please investigate why."
    return _plain(result.message)


def _plain(message: str) -> str:
    return message.removeprefix(models.FIX_IN_RESOLVE)


_SHORT = re.compile(r"(\d+) (before In|after Out)")


def _handles_detail(message: str) -> str:
    sides = {"before In": "before the cut", "after Out": "after the cut"}
    return " and ".join(_spare(int(count)) + " " + sides[side] for count, side in _SHORT.findall(message))


def _spare(count: int) -> str:
    return "no spare frames" if count == 0 else f"only {count} spare frame{'s' if count != 1 else ''}"


# --- the page -------------------------------------------------------------------------


def render(batch: Batch, when: date | None = None) -> str:
    """The whole page."""
    day = when or date.today()
    found = reports(batch)
    body = "".join(_turnover_html(report) for report in found)
    names = [turnover_name(report.turnover) for report in found]
    title = "Fix-it report"
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{title}</title><style>{_STYLE}</style></head><body><main>"
        f'<header><div class="eyebrow">{_e(", ".join(names))}</div><h1>{title}</h1>'
        '<p class="lede">What needs changing before ProIngest can deliver '
        f"{'this turnover' if len(found) == 1 else 'these turnovers'}. Anything that stops a clip "
        "from being delivered comes first in each list.</p>"
        f"{_summary(found)}</header>{body}"
        f"<footer>Made by ProIngest {__version__} on {day:%B} {day.day}, {day.year}. When these are fixed, "
        "export the EDL, metadata CSV and AMFs again into the same folder, and the editor can "
        "re-scan the turnover.</footer></main></body></html>"
    )


def turnover_name(turnover: Turnover) -> str:
    if turnover.number is None:
        return turnover.folder.name
    return f"Turnover {turnover.number}"


def _status(report: TurnoverReport) -> str:
    if report.whole and report.clips == 0:
        return "Nothing can be delivered"
    if report.blocked == 0:
        return "Nothing held back"
    if report.blocked >= report.clips:
        return "Every clip held back"
    return f"{report.blocked} of {report.clips} clips held back"


def _holds(report: TurnoverReport) -> bool:
    return report.whole or report.blocked > 0


def _summary(found: list[TurnoverReport]) -> str:
    if len(found) < 2:
        return ""
    lines = ""
    for r in found:
        name, marker = _e(turnover_name(r.turnover)), "blocks" if _holds(r) else "ok"
        lines += (
            f'<li class="{"resolve" if _holds(r) else "note"}"><span class="name">{name}</span>'
            f'<span class="{marker}">{_status(r)}</span></li>'
        )
    return f'<ol class="summary">{lines}</ol>'


def _turnover_html(report: TurnoverReport) -> str:
    turnover = report.turnover
    head = (
        f'<section class="turnover"><h2>{_e(turnover_name(turnover))}</h2>'
        f'<p class="folder-name"><code>{_e(turnover.folder.name)}</code> &middot; '
        f'<span class="{"blocks" if _holds(report) else "ok"}">{_status(report)}</span></p>'
    )
    if not report.items:
        clean = FOLDER_MOVED if report.whole else EDITOR_HOLDS if report.blocked else NOTHING_TO_FIX
        return head + f'<p class="clean">{clean}</p></section>'
    groups = ""
    for where, heading in SECTIONS.items():
        items = [item for item in report.items if item.advice.where == where]
        if items:
            groups += f"<h3>{heading}</h3><ol>{''.join(_item_html(item) for item in items)}</ol>"
    return head + groups + "</section>"


NOTHING_TO_FIX = "Nothing to fix. Every clip in this turnover is ready to deliver."

EDITOR_HOLDS = "Nothing to fix. The clips held back are waiting on the editor."
"""Rows held only by the editor's own errors, such as an In/Out outside the clip (QC-031)."""

FOLDER_MOVED = (
    "Nothing to fix in Resolve. The turnover folder is not where the editor's batch last found it, "
    "so nothing in it is delivered until the editor points the batch at it again."
)
"""A turnover held whole with nothing of Ben's to fix, which is QC-069, the editor's to fix."""

_CLASSES: dict[Where, str] = {"resolve": "resolve", "folder": "folder", "look": "note"}
_TAGS: dict[Where, str] = {
    "resolve": "Fix in Resolve -",
    "folder": "Fix in the folder -",
    "look": "Worth a look -",
}


def _item_html(item: Item) -> str:
    advice = item.advice
    listed = "".join(_group_html(detail, clips) for detail, clips in clip_groups(item.clips))
    if not item.blocks:
        effect = '<p class="ok">Does not stop the delivery.</p>'
    elif any(clip.who or clip.name for clip in item.clips):
        effect = '<p class="blocks">Stops these clips from being delivered.</p>'
    else:
        # A turnover's own error names no clip: the turnover delivers nothing (review, 2026-11-08).
        effect = '<p class="blocks">Stops this turnover from being delivered.</p>'
    return (
        f'<li class="{_CLASSES[advice.where]}"><p><span class="tag">{_TAGS[advice.where]}</span> '
        f'<span class="what">{_e(advice.title)}</span></p><p>{_e(advice.explain)}</p>{listed}{effect}</li>'
    )


def clip_groups(clips: list[Clip]) -> list[tuple[str, list[Clip]]]:
    """The item's clips under each detail they share, in the order first seen (user,
    2026-10-12: "list, by name, every clip involved. Don't repeat the message though").
    A line that names no clip, a turnover's own message, is a group of its own."""
    groups: dict[str, list[Clip]] = {}
    for clip in clips:
        groups.setdefault(clip.detail if clip.who or clip.name else "", []).append(clip)
    return list(groups.items())


def _group_html(detail: str, clips: list[Clip]) -> str:
    """The detail once, then every clip it is about."""
    said = f'<p class="detail">{_e(detail)}</p>' if detail else ""
    return said + '<ul class="clips">' + "".join(f"<li>{_clip_html(clip)}</li>" for clip in clips) + "</ul>"


def _clip_html(clip: Clip) -> str:
    """The clip by its timeline name first, which is how Ben finds it (user, 2026-10-12: "use
    the clip name on the timeline"), then its shot and where it is cut. A line naming no clip
    is its detail."""
    where = ", ".join(part for part in (clip.who, f"at {clip.at} on the timeline" if clip.at else "") if part)
    if clip.name:
        line = f"<code>{_e(clip.name)}</code>" + (f" - {_e(where)}" if where else "")
    else:
        line = _e(where or clip.detail)
    if clip.looked_for:
        line += f'<span class="source">Looking for <code>{_e(clip.looked_for)}</code></span>'
    if clip.named_by:
        line += f'<span class="source">Reported by {_e(clip.named_by)}</span>'
    return line


def _e(text: str) -> str:
    return html.escape(text, quote=True)


_STYLE = """
:root{--bg:#f6f7f9;--card:#fff;--fg:#1d2128;--muted:#5d6573;--line:#dfe3e8;--resolve:#c2410c;
--folder:#8a5a00;--note:#2f5e9e;--sans:-apple-system,BlinkMacSystemFont,"Segoe UI",system-ui,sans-serif;
--mono:ui-monospace,Menlo,Consolas,monospace}
@media (prefers-color-scheme: dark){:root:not([data-theme="light"]){--bg:#15181d;--card:#1d2127;
--fg:#e4e7ec;--muted:#9aa3b0;--line:#2c323a;--resolve:#fb923c;--folder:#f0c060;--note:#8db8f0;
color-scheme:dark}}
:root[data-theme="dark"]{--bg:#15181d;--card:#1d2127;--fg:#e4e7ec;--muted:#9aa3b0;--line:#2c323a;
--resolve:#fb923c;--folder:#f0c060;--note:#8db8f0;color-scheme:dark}
body{margin:0;background:var(--bg);color:var(--fg);font-family:var(--sans);font-size:16px;line-height:1.55;
padding:32px 16px 48px}
main{max-width:720px;margin:0 auto;display:grid;gap:28px}
header{display:grid;gap:8px}
.eyebrow{font-family:var(--mono);font-size:13px;color:var(--muted)}
h1{font-size:28px;line-height:1.2;margin:0}
h2{font-size:22px;margin:0}
h3{font-size:14px;text-transform:uppercase;letter-spacing:.06em;color:var(--muted);margin:16px 0 0}
.lede,.folder-name{color:var(--muted);margin:0}
section.turnover{display:grid;gap:12px;border-top:1px solid var(--line);padding-top:20px}
ol{list-style:none;margin:0;padding:0;display:grid;gap:12px}
ol>li{background:var(--card);border:1px solid var(--line);border-left:4px solid var(--line);border-radius:6px;
padding:14px 16px;display:grid;gap:6px;min-width:0}
li.resolve{border-left-color:var(--resolve)} li.folder{border-left-color:var(--folder)}
li.note{border-left-color:var(--note)}
.tag{font-weight:700} .resolve .tag{color:var(--resolve)} .folder .tag{color:var(--folder)}
.note .tag{color:var(--note)}
.what{font-weight:600}
li p{margin:0}
ul.clips{margin:0;padding-left:20px;font-size:15px}
p.detail{margin:6px 0 2px;font-size:15px}
.source{display:block;color:var(--muted);font-size:14px}
.blocks{font-size:13px;font-weight:600;color:var(--resolve)}
.ok{font-size:13px;color:var(--muted)}
.clean{margin:0}
.summary li{display:flex;flex-wrap:wrap;gap:4px 12px;align-items:baseline;padding:10px 14px}
.name{font-weight:700}
code{font-family:var(--mono);font-size:13.5px;background:var(--bg);border:1px solid var(--line);
border-radius:3px;padding:0 4px;overflow-wrap:anywhere}
footer{color:var(--muted);font-size:14px;border-top:1px solid var(--line);padding-top:16px}
"""
