"""Ben's final EDL, which is the cut, and a shot's color chain from its AMF.

COLOR_AND_FORMAT section 1. Color is decided before the tool runs. Since 2026-09-28
(user) Ben's session hands over the final EDL, which is **the cut** (the approved In/Out
of every event), and one AMF per event with the CLFs it names, which is **the color**
(`core/amf.py`). The EDL's `*ASC_SOP` lines, if any, are no longer read. This module keeps
its name: it is still where the session's cut is read, and `ShotColor` is where a shot's
chain is put together.

**The EDL is parsed here rather than through `core/timeline.py`.** An event line is a
fixed format, so reading it directly costs less than reconstructing what otio's CMX3600
adapter throws away (the event id, which is also how an AMF is matched to its event), and
timecode still goes through `frames.timecode_to_frames`, which refuses drop-frame.

**An event belongs to the row whose file's timecode contains its source range** (OQ-30,
answered 2026-09-23 by Ben's real EDL). Where an event does name its clip, the name has to
agree. Every failure here looks entirely plausible on screen: a row paired with a
neighbour's event takes the wrong approved In/Out and the wrong AMF. Nothing guesses at the
nearest candidate, and a match that could go two ways is reported rather than chosen
(QC-066, QC-067).
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, replace
from pathlib import Path

import PyOpenColorIO as ocio

from proingest.core import color, frames
from proingest.core.models import (
    FrameRate,
    GradeLook,
    InOut,
    MediaInfo,
    ShotRow,
    SourceEncodingOrigin,
)

log = logging.getLogger(__name__)


class ColorSessionError(RuntimeError):
    """The final EDL cannot be read. Reported as QC-002."""


class ClfError(RuntimeError):
    """A chain that cannot be built, most often because nothing resolved the encoding."""


@dataclass(frozen=True)
class ConformEvent:
    """One event of the color session's final EDL.

    Source and record values are frames at the EDL's rate, and both ranges are
    inclusive: an EDL's own out timecode is the first frame after the cut and it is
    converted on the way in, so nothing downstream has to remember which convention
    this came from.
    """

    event_id: str
    reel: str
    clip_name: str
    source_in: int
    source_out: int
    record_in: int
    record_out: int
    speed: float | None = None
    """The M2 speed in frames a second, or None for an event with no motion effect."""

    freeze: bool = False
    """An M2 at speed 0: the event holds `source_in` for its whole length, so it uses one
    source frame and `source_out` is where the EDL would have run to, not a frame it shows."""

    position: int = 0
    """Its place among the EDL's video events, from 0: Resolve's timeline index, which is
    what an AMF's file name carries (`amf.Amf.index`). Not the event number less one: an
    audio-only event takes a number of its own (turnover134, 2026-10-05)."""

    def retimed(self, rate: FrameRate) -> bool:
        """A motion effect other than a freeze or normal speed: a retime or a reversal,
        which the tool does not render (OQ-63, QC-073)."""
        return self.speed is not None and self.speed != 0 and self.speed != rate.as_float()

    @property
    def used_out(self) -> int:
        """The last source frame the event actually shows."""
        return self.source_in if self.freeze else self.source_out

    @property
    def duration(self) -> int:
        """Source frames the event uses: one for a freeze."""
        return frames.duration(self.source_in, self.used_out)

    @property
    def use(self) -> tuple[int, int]:
        """What makes two events of one clip the same use of it, as Resolve counts uses:
        the source range the EDL states. The metadata CSV carries one row per clip per use
        (verified on Turnover121, 2026-09-23), so this is what pairs events with rows. A
        freeze keeps its stated out, because two holds of different length are two uses."""
        return self.source_in, self.source_out

    def named(self, clip_name: str) -> ConformEvent:
        """This event with the clip it cuts, from the ALE when the EDL names none."""
        return replace(self, clip_name=clip_name)

    @property
    def clip_stem(self) -> str:
        """`FROM CLIP NAME` without its extension, which is what a clip name is."""
        return Path(self.clip_name).stem


@dataclass(frozen=True)
class ShotColor:
    """One shot's color, in the form that survives a pickle to a worker process.

    A render job is self contained (`planner.DeliverableJob`), so what a worker needs to
    know about color travels on it. That rules out holding an `ocio` object: it does not
    pickle, and a transform built in the parent could not cross a spawn boundary anyway.
    What crosses is names and paths, which are plain data.

    The default is a shot with nothing resolved, which is the honest starting point rather
    than a usable chain: every chain starts at the encoding the clip's AMF names.
    """

    source_encoding: str | None = None
    """The color space the AMF's input transform converts from, or None (QC-046, QC-047).
    Nothing renders without it."""

    source_encoding_origin: SourceEncodingOrigin | None = None
    """Which carrier named it, carried so the delivered EXR header can say."""

    csv_input_color_space: str = ""
    """The CSV's `Input Color Space` as written, for the EXR header beside the encoding it
    was read as (`ShotRow.csv_input_color_space`)."""

    looks: tuple[GradeLook, ...] = ()
    """The AMF's looks in order: the Reference Gamut Compress, then the CLF nodes."""

    amf: str = ""
    """The AMF's file name, for the delivered EXR header."""

    display: str | None = None
    view: str | None = None
    """What the AMF's output transform resolved to: where a reference is viewed."""

    def plate_transforms(self) -> list[ocio.Transform]:
        """Into ACES2065-1, the looks in order, out to ACEScg: the scene linear chain.

        One leg when there is no look, which is the same pixels in one transform. A CLF
        made for Rec.709 code values (`GradeLook.on_source`) comes first, on the source's
        own pixels. A plate goes on through `view_transforms` since 2026-11-06 (user).
        """
        if self.source_encoding is None:
            raise ClfError(
                f"no source encoding: nothing turns these pixels into {color.ACES} "
                f"or {color.PLATE_SPACE}. QC-046 and QC-047 report this before a render"
            )
        legs = self._source_legs()
        scene = [look for look in self.looks if not look.on_source]
        if not scene:
            return [*legs, color.input_transform(self.source_encoding)]
        legs.append(color.to_aces(self.source_encoding))
        for look in scene:
            if look.kind == "look":
                legs.append(color.look_transform(look.name))
            elif look.kind == "cdl":
                legs.append(color.cdl_transform(look.cdl, look.name))
            else:
                legs.append(color.clf_transform(Path(look.name)))
        legs.append(color.to_plate())
        return legs

    def passes_through(self) -> bool:
        """Whether the plate keeps the source's code values: a display referred source, a
        Rec.709 clip among them (user, 2026-11-25), seen through the very view it was made
        for, with no look in ACES2065-1. The view undone and done again is nothing.

        One answer for the render (`view_transforms`) and the audit line (QC-048), so the
        record cannot describe a chain the plate did not go through.
        """
        return (
            self.display is not None
            and self.view is not None
            and self.source_encoding == color.inverse_view(self.display, self.view)
            and all(look.on_source for look in self.looks)
        )

    @property
    def graded(self) -> bool:
        """Whether the colorist left this clip a grade: the rule `Grade.graded` reads."""
        return any(look.kind in ("clf", "cdl") for look in self.looks)

    def lifted(self) -> bool:
        """Whether the output goes on from gamma 2.2 to `color.LIFTED_GAMMA` (user, 2026-12-01).

        Only a graded clip, since the lift matches Ben's Resolve export of a grade. Only
        through `color.DEFAULT_VIEW`'s display, whose transfer is the 2.2 the lift starts from.
        Never a source that `passes_through`, whose code values are kept exactly.
        """
        return self.graded and self.display == color.DEFAULT_VIEW[0] and not self.passes_through()

    def view_transforms(self) -> list[ocio.Transform]:
        """The scene linear chain, then the AMF's output transform: a plate and a reference.

        Everything up to linear ACEScg is shared with `plate_transforms`, which is why
        this is that chain plus one leg rather than a chain of its own. A source that
        `passes_through` gets its Rec.709 CLFs alone, or no transform at all: its code
        values exactly, in half the time of the round trip. A graded clip ends with
        `color.gamma_lift` (`lifted`).
        """
        if self.display is None or self.view is None:
            raise ClfError("no output transform: the clip's AMF names none the config has (QC-079)")
        if self.passes_through():
            return self._source_legs()
        chain = [*self.plate_transforms(), color.output_transform(self.display, self.view)]
        return [*chain, color.gamma_lift()] if self.lifted() else chain

    def _source_legs(self) -> list[ocio.Transform]:
        """The CLFs made for Rec.709 code values, which only a Rec.709 source has."""
        legs: list[ocio.Transform] = [
            color.clf_transform(Path(look.name)) for look in self.looks if look.on_source
        ]
        if legs and not color.is_rec709_render(self.source_encoding or ""):
            raise ClfError(
                f"a CLF made for Rec.709 code values cannot be applied to {self.source_encoding} (QC-076)"
            )
        return legs


def resolved_encoding(row: ShotRow) -> str | None:
    """The color space this row's AMF named, or None when it names none the config has."""
    if row.source_encoding is None:
        return None
    try:
        return color.resolve_encoding(row.source_encoding)
    except color.ColorError:
        return None


def has_grade(row: ShotRow) -> bool:
    """Whether the colorist left this row a grade: a CLF in its AMF. QC-009 asks."""
    return row.grade is not None and row.grade.graded


DEFAULT_SHOT_COLOR = ShotColor()
"""No grade and no encoding: what a job carries until the planner fills it in.

A copy job carries this and ignores it, because bytes are bytes. Anything that renders
pixels is given a real one, and a row that cannot be given one is what QC-046 reports.
"""


@dataclass(frozen=True)
class ColorSession:
    """One final EDL, read once. It is the whole of what Ben's session hands over."""

    edl_path: Path
    events: list[ConformEvent]

    def event_for(self, row: ShotRow) -> ConformEvent | None:
        """The one event that conforms this row, or None when there is none or several."""
        found = self.candidates(row)
        return found[0] if len(found) == 1 else None

    def candidates(self, row: ShotRow) -> list[ConformEvent]:
        """Every event that could conform this row.

        An event that names its clip (`FROM CLIP NAME`) is this row's when the name agrees,
        compared without extension or case; QC-029 reports one that then runs outside the
        media. An event that names nothing, which is what Resolve's CDL export writes, is
        this row's when its whole source range sits inside the file's own timecode. The
        reel is never read: the real export writes `AX` on every event.

        A list rather than one answer, because an event inside two files, or two events
        inside one file, is a match the tool must refuse rather than choose (QC-067), and
        only the caller sees every row at once.
        """
        stem = Path(row.clip_name).stem.casefold()
        span = _timecode_span(row.media)
        found: list[ConformEvent] = []
        for event in self.events:
            if event.clip_name:
                if event.clip_stem.casefold() == stem:
                    found.append(event)
            elif span is not None and row.media is not None:
                day = frames.frames_per_day(row.media.rate.as_float())
                first = frames.unwrap(event.source_in, span[0], day)
                last = frames.unwrap(event.used_out, span[0], day)
                if span[0] <= first <= last <= span[1]:
                    found.append(event)
        return found


def _timecode_span(media: MediaInfo | None) -> tuple[int, int] | None:
    """The first and last source timecode frame the file holds, or None when it states none.
    The last runs past a day's frames for a clip that crosses midnight; `frames.unwrap` reads
    an event's timecode on the same count."""
    if media is None or media.start_timecode is None:
        return None
    return media.start_timecode, media.start_timecode + media.frame_count - 1


def load_session(edl_path: Path, rate: FrameRate) -> ColorSession:
    """Read the final EDL. It is the whole session as far as this tool is concerned."""
    return ColorSession(edl_path=edl_path, events=read_final_edl(edl_path, rate))


def shot_color(row: ShotRow) -> ShotColor:
    """What this row's deliverables are rendered through, read off the row alone.

    A planned row and a reopened batch resolve their color the same way, from what the
    scan put on the row out of its AMF.
    """
    grade = row.grade
    shown = (grade.display, grade.view) if grade is not None and grade.display and grade.view else None
    encoding = resolved_encoding(row)
    if grade is None and encoding is not None:
        # No AMF names an output transform, so a display referred source, a Rec.709 clip
        # (user, 2026-11-25), stays in its own display rather than DEFAULT_VIEW's: the plate
        # keeps its code values and the EXR header names the transfer they are in.
        shown = color.view_undone(encoding)
    display, view = shown or color.DEFAULT_VIEW
    return ShotColor(
        source_encoding=encoding,
        source_encoding_origin=row.source_encoding_origin,
        csv_input_color_space=row.csv_input_color_space,
        looks=grade.looks if grade is not None else (),
        amf=grade.amf.name if grade is not None else "",
        display=display,
        view=view,
    )


def approved_in_out(event: ConformEvent, media: MediaInfo) -> InOut:
    """The event's source range as frame indices into this media, at face value.

    A file with no timecode is counted from 00:00:00:00, which is where Resolve starts one
    and what the EDL's source In counts from (turnover097's events 008 and 015). QC-028 says
    the file has none; the cut is taken as the timeline has it (user, 2026-10-07).
    """
    start_tc = media.start_timecode or 0
    day = frames.frames_per_day(media.rate.as_float())
    start = media.start_frame + (frames.unwrap(event.source_in, start_tc, day) - start_tc)
    return InOut(start, start + event.duration - 1)


def read_final_edl(path: Path, rate: FrameRate) -> list[ConformEvent]:
    """Parse the color session's final EDL into events, in file order.

    Video events only: an audio only event conforms nothing, and an EDL that carries
    both has the picture event for the same cut anyway.
    """
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise ColorSessionError(f"could not read {path}: {exc}") from exc
    try:
        # `-sig` drops a byte order mark, which otherwise hides event 001 from `_EVENT_HEAD`.
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        # An EDL saved on Windows in its code page: decoding it as UTF-8 and dropping what
        # failed turned `Café.mov` into `Caf.mov` (review, 2026-11-11).
        text = data.decode("cp1252", errors="replace")

    events: list[ConformEvent] = []
    pending: _Event | None = None
    for line in text.splitlines():
        head = _EVENT_HEAD.match(line)
        if head is not None:
            if _same_event_audio(pending, head):
                # A `V` line then an `A` line under one event number is one cut; the
                # clip name that follows belongs to the picture.
                continue
            if pending is not None:
                _place(events, pending.build(path, rate))
            # The second line of a transition: the first was the outgoing clip.
            outgoing = (
                pending.head if pending is not None and pending.head["event"] == head["event"] else None
            )
            pending = _Event(head, outgoing) if _is_video(head["channel"]) else None
            continue
        if pending is not None:
            pending.comment(line)
    if pending is not None:
        _place(events, pending.build(path, rate))

    if not events:
        raise ColorSessionError(f"{path} carries no video events")
    return events


def _place(events: list[ConformEvent], built: list[ConformEvent]) -> None:
    """Append, numbering each by its place among the video events kept so far. A
    zero-length event is the outgoing side of a dissolve, part of the clip before it, so
    it takes no place."""
    events.extend(replace(event, position=len(events) + offset) for offset, event in enumerate(built))


_EVENT_HEAD = re.compile(
    r"^(?P<event>\d{3,})\s+(?P<reel>\S+)\s+(?P<channel>\S+)\s+(?P<edit>[A-Z]+\d*)\b(?P<rest>.*)$"
)
_TIMECODE = re.compile(r"\d{1,2}:\d{2}:\d{2}[:;]\d{2}")
_FROM_CLIP = re.compile(r"^\*\s*FROM CLIP NAME:\s*(?P<name>.+?)\s*$", re.IGNORECASE)
_TO_CLIP = re.compile(r"^\*\s*TO CLIP NAME:\s*(?P<name>.+?)\s*$", re.IGNORECASE)
"""The incoming clip of a transition. Under a dissolve's incoming event `FROM CLIP NAME` names
the outgoing clip, so this one names the event (review, 2026-11-08)."""
_MOTION = re.compile(
    r"^M2\s+(?P<reel>\S+)\s+(?P<speed>-?\d+(?:\.\d+)?)\s+(?P<entry>\d{1,2}:\d{2}:\d{2}[:;]\d{2})"
)
"""A motion effect: `M2   AX   000.0   00:00:40:10`, reel, speed in frames a second, entry."""
BLACK_REELS = frozenset({"BL", "BLACK"})
"""CMX's reel for black: the far side of a fade, which conforms nothing."""


def _same_event_audio(pending: _Event | None, head: re.Match[str]) -> bool:
    """An audio line under the event number of the picture event being read."""
    return pending is not None and head["event"] == pending.head["event"] and not _is_video(head["channel"])


def _is_video(channel: str) -> bool:
    """`V`, or `B` and `AA/V` which carry picture and audio together."""
    return "V" in channel.upper() or channel.upper() == "B"


class _Event:
    """One event under construction: the head line, then the comments under it."""

    def __init__(self, head: re.Match[str], outgoing: re.Match[str] | None = None) -> None:
        self.head = head
        self.outgoing = outgoing
        """The transition's first line, the outgoing clip held for no frames, when this is its second."""
        self.clip_name = ""
        self.named_by_to = False
        self.motions: list[re.Match[str]] = []

    def comment(self, line: str) -> None:
        from_clip = _FROM_CLIP.match(line)
        to_clip = _TO_CLIP.match(line)
        motion = _MOTION.match(line)
        if motion is not None:
            self.motions.append(motion)
        elif to_clip is not None:
            self.clip_name, self.named_by_to = to_clip["name"], True
        elif from_clip is not None and not self.named_by_to:
            self.clip_name = from_clip["name"]

    def build(self, path: Path, rate: FrameRate) -> list[ConformEvent]:
        """The event, or nothing for a zero-length one or black: the outgoing side of a
        dissolve is written as a cut that covers no frames, the far side of a fade is the reel
        `BL`, and neither conforms anything or takes a place on the timeline."""
        head = self.head
        source_in, source_out, record_in, record_out = _times(path, head, rate)
        day = frames.frames_per_day(rate.as_float())
        # An event that runs through midnight ends on the next day's clock (review, 2026-11-11).
        source_out = frames.unwrap(source_out, source_in, day)
        record_out = frames.unwrap(record_out, record_in, day)
        if source_out <= source_in or head["reel"].upper() in BLACK_REELS:
            return []
        speed = self._speed(path, rate, source_in)
        return [
            ConformEvent(
                event_id=head["event"],
                reel=head["reel"],
                clip_name=self.clip_name,
                source_in=source_in,
                source_out=source_out - 1,
                record_in=record_in,
                record_out=record_out - 1,
                speed=speed,
                freeze=speed == 0,
            )
        ]

    def _speed(self, path: Path, rate: FrameRate, source_in: int) -> float | None:
        """This event's M2, of those under it.

        Under a dissolve the outgoing clip's M2 follows the incoming event too, and Resolve
        writes the reel `Master` for every camera clip, so the reel cannot say whose it is: a
        frozen clip dissolving out froze the one coming in (review, 2026-11-11). The M2's
        entry is the source In of the line it moves, so it is this event's when it is this
        event's source In, the outgoing clip's when it is the outgoing line's, and the reel
        decides only when the entry is both or neither."""
        outgoing_in = _times(path, self.outgoing, rate)[0] if self.outgoing is not None else None
        speed = None
        for motion in self.motions:
            try:
                entry = frames.timecode_to_frames(motion["entry"], rate.as_float())
            except ValueError as exc:
                raise ColorSessionError(
                    _timecode_problem(path, self.head, motion["entry"], exc, rate)
                ) from exc
            mine, theirs = entry == source_in, entry == outgoing_in
            if mine if mine != theirs else motion["reel"] == self.head["reel"]:
                speed = float(motion["speed"])
        return speed


def _times(path: Path, head: re.Match[str], rate: FrameRate) -> list[int]:
    """An event line's source in and out and record in and out, as frames."""
    found = _TIMECODE.findall(head["rest"])
    if len(found) < 4:
        raise ColorSessionError(f"{path}: event {head['event']} states {len(found)} timecodes, not four")
    times = []
    for value in found[-4:]:
        try:
            times.append(frames.timecode_to_frames(value, rate.as_float()))
        except ValueError as exc:
            raise ColorSessionError(_timecode_problem(path, head, value, exc, rate)) from exc
    return times


def _timecode_problem(path: Path, head: re.Match[str], value: str, exc: ValueError, rate: FrameRate) -> str:
    """A timecode the EDL cannot be read past, as a sentence. Drop-frame has no place at the
    asserted 24, so it is said as such rather than as the QC-027 a file's timecode gets."""
    if ";" in value:
        return (
            f"{path}: event {head['event']} has drop-frame timecode {value}, "
            f"which a {rate.nominal()} fps project cannot carry"
        )
    return f"{path}: event {head['event']}: {exc}"
