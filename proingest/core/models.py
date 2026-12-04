"""Data model for a batch.

Plain dataclasses with explicit dict conversion. Core stays dependency-light and
`mypy --strict` clean, and the JSON shape is visible in one place rather than
inferred from a library's behaviour.

Everything here is JSON round-trippable: `to_dict` and `from_dict` are inverses, and
that is asserted in the tests. The batch file is schema versioned, so changing a
field name is a migration, not an edit.
"""

from __future__ import annotations

from dataclasses import MISSING, asdict, dataclass, field, fields
from fractions import Fraction
from pathlib import Path
from typing import Any, Literal

from proingest.core import frames
from proingest.core.naming import ShotIdentity

SCHEMA_VERSION = 2
"""The batch file's schema.

**2 since 2026-09-22**, when `clf_path` and `side_files` left the row with the
deliverables they described. A version 1 batch is **refused rather than migrated**
(TO_A_WORKING_BUILD.md Q5): it is less code than a migration nobody will run, and no
real batch exists yet - say so if one turns up, because that is what makes this the
wrong call.
"""

DEFAULT_WORKERS = 4
"""Capped rather than one per core on purpose.

Each worker may run its own ffmpeg, and ffmpeg is already multi-threaded, so more
workers than this mostly buys contention. It is a parameter because the right number
depends on the machine and on whether the source is on a network mount; measuring it
against a real turnover is M8.
"""

Severity = Literal["error", "warning", "info"]
Scope = Literal["batch", "turnover", "row", "deliverable"]
DeliverableStatus = Literal["planned", "rendering", "done", "failed", "exists", "skipped"]

SourceEncodingOrigin = Literal["AMF", "CSV"]
"""Which carrier named a row's source encoding. COLOR_AND_FORMAT, EXR metadata.

Since 2026-09-28 (user) there is one: the clip's AMF, exported from the color session,
whose input transform ID the pinned config resolves. It is still written into the EXR
header, because the origin is how a wrong encoding is traced back to where it was set.
"""


def _as_path(value: Any) -> Path | None:
    return Path(value) if value else None


@dataclass(frozen=True)
class FrameRate:
    """An exact frame rate. 24 is 24/1; NTSC 23.976 is 24000/1001.

    Kept rational so equality is exact. QC-025 and QC-026 compare these directly
    rather than comparing floats with a tolerance.
    """

    numerator: int
    denominator: int = 1

    def __post_init__(self) -> None:
        if self.numerator <= 0 or self.denominator <= 0:
            raise ValueError(f"frame rate must be positive, got {self.numerator}/{self.denominator}")

    @classmethod
    def from_float(cls, value: float) -> FrameRate:
        """Recognise the NTSC rates exactly; treat everything else as a whole number."""
        for whole in (24, 30, 60, 120):
            # 1e-3 rather than tighter: 119.88 is 1.2e-4 off 120000/1001, and the nearest
            # whole number is 0.12 away, so nothing else can fall inside it.
            if abs(value - (whole * 1000 / 1001)) < 1e-3:
                return cls(whole * 1000, 1001)
        if abs(value - round(value)) < 1e-6:
            return cls(round(value))
        raise ValueError(f"unsupported frame rate {value}")

    def as_float(self) -> float:
        return self.numerator / self.denominator

    def nominal(self) -> int:
        """The integer rate timecode counts at."""
        return frames.nominal_rate(self.as_float())

    def __str__(self) -> str:
        return str(self.numerator) if self.denominator == 1 else f"{self.numerator}/{self.denominator}"

    def to_dict(self) -> dict[str, int]:
        return {"numerator": self.numerator, "denominator": self.denominator}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> FrameRate:
        return cls(numerator=int(data["numerator"]), denominator=int(data["denominator"]))


FIX_IN_RESOLVE = "Fix in Resolve - "

RED_WARNING_RULES = frozenset({"QC-089"})
"""Errors that color a row red and hold nothing back: the shot still renders."""

TURNOVER_STOPPING_RULES = frozenset({"QC-001", "QC-002", "QC-004"})
"""The turnover errors that leave it nothing to deliver: no EDL or CSV, one that will not
parse, or one that is empty (`scan.scan_turnover` returns no rows, or rows with no cut).
A turnover carrying one keeps the rows it had (UI_SPEC section 15), and they wait with it
(`planner.held_turnovers`), as QC-069's do. Every other turnover error, such as QC-071,
holds no clip on its own."""

RESOLVE_FIX_RULES = frozenset(
    {
        "QC-001",  # the EDL or the metadata CSV is missing
        "QC-002",  # one of them does not parse
        "QC-004",  # one of them is empty
        "QC-010",  # a Shot Type with no shot code, or one the tool does not deliver
        "QC-011",  # two rows with one shot code, type and index
        "QC-046",  # the AMF names no input transform
        "QC-047",  # the AMF's input transform is not one the config knows
        "QC-065",  # the CSV's two Shot Type columns disagree
        "QC-066",  # no EDL event cuts this clip
        "QC-067",  # two EDL events claim one clip
        "QC-068",  # a file on the timeline that the CSV does not list
        "QC-071",  # the ALE cannot name the EDL's events
        "QC-072",  # two different files with one reference still's name
        "QC-073",  # a retime in the EDL
        "QC-075",  # the clip's AMF is missing or names another clip
        "QC-076",  # a CLF the AMF names is missing or changed
        "QC-079",  # the AMF's output transform is not one the config knows
        "QC-082",  # the grade came as a CDL in the AMF rather than a CLF
    }
)
"""Errors and warnings fixed in Resolve: in Ben's timeline, metadata, or the EDL, CSV, AMF
and CLF exports, rather than in the turnover folder or on the Settings page
(docs/QC_RULES.md). Info lines never say it: nothing needs fixing."""


@dataclass(frozen=True)
class QCResult:
    """One rule outcome. `rule_id` is the stable ID from docs/QC_RULES.md.

    An error or warning whose fix is in Ben's Resolve session leads with `FIX_IN_RESOLVE` (user,
    2026-10-05), so the editor knows at a glance where it gets fixed.
    """

    rule_id: str
    severity: Severity
    scope: Scope
    message: str

    @property
    def holds(self) -> bool:
        """Whether this result keeps its row from rendering: every error but a red warning."""
        return self.severity == "error" and self.rule_id not in RED_WARNING_RULES

    def __post_init__(self) -> None:
        if (
            self.severity != "info"
            and self.rule_id in RESOLVE_FIX_RULES
            and not self.message.startswith(FIX_IN_RESOLVE)
        ):
            object.__setattr__(self, "message", FIX_IN_RESOLVE + self.message)

    def to_dict(self) -> dict[str, str]:
        return {
            "rule_id": self.rule_id,
            "severity": self.severity,
            "scope": self.scope,
            "message": self.message,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> QCResult:
        return cls(
            rule_id=str(data["rule_id"]),
            severity=data["severity"],
            scope=data["scope"],
            message=str(data["message"]),
        )


@dataclass
class MediaInfo:
    """One ffprobe result. Cached in the batch keyed by path, size and mtime (FR-3)."""

    path: Path
    codec: str
    pixel_format: str
    width: int
    height: int
    rate: FrameRate
    """Effective rate: what the timeline conforms this media to, and what frame math uses."""

    frame_count: int
    start_frame: int = 0
    start_timecode: int | None = None
    is_sequence: bool = False
    has_audio: bool = False
    audio_channels: int = 0
    audio_sample_rate: int = 0
    audio_bit_depth: int = 0
    size: int = 0
    mtime: float = 0.0
    tags: dict[str, str] = field(default_factory=dict)
    """The container's own metadata tags, format and stream merged.

    Kept because the source encoding may be written into the file itself rather than
    into the timeline (OQ-44), and the scan is where both are in front of the tool at
    once. Nothing else reads it, and it is not a color tag: COLOR_AND_FORMAT section 2
    is explicit that a container's color tags are overridden rather than trusted, and
    that what is trusted is a named field a person filled in. Additive, so the schema
    version does not move.
    """

    stated_rate: FrameRate | None = None
    """What the media itself claims, when it can claim anything.

    An EXR sequence states this in its header and a container in its stream; a
    sequence of stills states nothing, so this is None. Kept apart from `rate`
    because shooters conform every clip to the project rate in Resolve, which makes
    the timeline authoritative and can leave stale camera metadata behind. QC-026
    compares this against the project rate; nothing computes with it.
    """

    drop_frame: bool = False
    """The media states drop-frame timecode, which no 24 fps frame count can honour (QC-027).
    Its timecode is then not read at all. Additive, so the schema version does not move."""

    color_space: str = ""
    color_range: str = ""
    color_transfer: str = ""
    color_primaries: str = ""
    """The stream's own color tags as ffprobe names them, empty when it states none.

    The decode reads only the matrix and the range: they say how YCbCr becomes RGB, which
    comes before any color transform and which no metadata field names. The transfer
    and primaries are kept for QC-018 and for the record. Additive, so the schema
    version does not move.
    """

    @property
    def rate_matches_timeline(self) -> bool:
        """False only when the media states a rate and it disagrees (QC-026)."""
        return self.stated_rate is None or self.stated_rate == self.rate

    @property
    def max_available_out(self) -> int:
        return frames.max_available_out(self.start_frame, self.frame_count)

    @property
    def resolution(self) -> tuple[int, int]:
        return self.width, self.height

    def cache_key(self) -> str:
        """Path plus size plus mtime. A re-exported file invalidates itself."""
        return f"{self.path}|{self.size}|{self.mtime}"

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": str(self.path),
            "codec": self.codec,
            "pixel_format": self.pixel_format,
            "width": self.width,
            "height": self.height,
            "rate": self.rate.to_dict(),
            "frame_count": self.frame_count,
            "start_frame": self.start_frame,
            "start_timecode": self.start_timecode,
            "tags": dict(self.tags),
            "is_sequence": self.is_sequence,
            "has_audio": self.has_audio,
            "audio_channels": self.audio_channels,
            "audio_sample_rate": self.audio_sample_rate,
            "audio_bit_depth": self.audio_bit_depth,
            "size": self.size,
            "mtime": self.mtime,
            "stated_rate": self.stated_rate.to_dict() if self.stated_rate else None,
            "drop_frame": self.drop_frame,
            "color_space": self.color_space,
            "color_range": self.color_range,
            "color_transfer": self.color_transfer,
            "color_primaries": self.color_primaries,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> MediaInfo:
        return cls(
            path=Path(data["path"]),
            codec=str(data["codec"]),
            pixel_format=str(data["pixel_format"]),
            width=int(data["width"]),
            height=int(data["height"]),
            rate=FrameRate.from_dict(data["rate"]),
            frame_count=int(data["frame_count"]),
            start_frame=int(data["start_frame"]),
            start_timecode=data["start_timecode"],
            tags={str(key): str(value) for key, value in (data.get("tags") or {}).items()},
            is_sequence=bool(data["is_sequence"]),
            has_audio=bool(data["has_audio"]),
            audio_channels=int(data["audio_channels"]),
            audio_sample_rate=int(data["audio_sample_rate"]),
            audio_bit_depth=int(data["audio_bit_depth"]),
            size=int(data["size"]),
            mtime=float(data["mtime"]),
            stated_rate=(FrameRate.from_dict(data["stated_rate"]) if data.get("stated_rate") else None),
            drop_frame=bool(data.get("drop_frame", False)),
            color_space=str(data.get("color_space", "")),
            color_range=str(data.get("color_range", "")),
            color_transfer=str(data.get("color_transfer", "")),
            color_primaries=str(data.get("color_primaries", "")),
        )


@dataclass
class AudioInfo:
    """One audio file, probed only for what sync checking needs.

    Format is deliberately not constrained here: what matters is whether the audio
    lines up with the picture. Duration is kept in samples so the comparison stays
    integer and no float drift creeps in.
    """

    path: Path
    duration_samples: int
    sample_rate: int
    channels: int = 0
    bit_depth: int = 0

    def duration_in_frames(self, rate: FrameRate) -> int:
        """Length in project frames, rounded to the nearest whole frame."""
        if self.sample_rate <= 0:
            return 0
        return round(Fraction(self.duration_samples * rate.numerator, self.sample_rate * rate.denominator))

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": str(self.path),
            "duration_samples": self.duration_samples,
            "sample_rate": self.sample_rate,
            "channels": self.channels,
            "bit_depth": self.bit_depth,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AudioInfo:
        return cls(
            path=Path(data["path"]),
            duration_samples=int(data["duration_samples"]),
            sample_rate=int(data["sample_rate"]),
            channels=int(data.get("channels", 0)),
            bit_depth=int(data.get("bit_depth", 0)),
        )


@dataclass(frozen=True)
class InOut:
    """An inclusive source frame range."""

    in_frame: int
    out_frame: int

    @property
    def duration(self) -> int:
        return frames.duration(self.in_frame, self.out_frame)

    def to_dict(self) -> dict[str, int]:
        return {"in_frame": self.in_frame, "out_frame": self.out_frame}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> InOut:
        return cls(in_frame=int(data["in_frame"]), out_frame=int(data["out_frame"]))


LookKind = Literal["look", "clf", "cdl"]


@dataclass(frozen=True)
class GradeLook:
    """One look of a clip's grade, in the order the AMF applies it.

    `look` is a look the pinned config defines (the Reference Gamut Compress); `clf` is a
    CLF file beside the AMF, by full path, one corrector node of the colorist's grade;
    `cdl` is the CDL written inside the AMF, used only when it names no CLF (QC-082), its
    numbers in `cdl` and the color space it is applied in as `name`.
    """

    kind: LookKind
    name: str
    cdl: tuple[float, ...] = ()
    """Slope, offset and power (three each), then saturation: ten numbers, for `cdl` only."""

    on_source: bool = False
    """A `clf` whose descriptors say it takes Rec.709 code values in and gives them back
    (`color.clf_on_source`), so it is applied to the source's own pixels before the input
    transform rather than in ACES2065-1 (user, 2026-11-25: a Rec.709 plate comes with a
    CLF). Additive: an older batch's CLFs are ACES2065-1, as Resolve's are."""

    @property
    def label(self) -> str:
        """How the look is named to a person: the look, the CLF's file name, or the CDL."""
        if self.kind == "clf":
            return Path(self.name).name
        if self.kind == "cdl":
            return f"the AMF's CDL in {self.name}"
        return self.name

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {"kind": self.kind, "name": self.name}
        if self.cdl:
            data["cdl"] = list(self.cdl)
        if self.on_source:
            data["on_source"] = True
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> GradeLook:
        return cls(
            kind=data["kind"],
            name=str(data["name"]),
            cdl=tuple(float(value) for value in data.get("cdl", [])),
            on_source=bool(data.get("on_source", False)),
        )


@dataclass(frozen=True)
class ColorEffect:
    """What a grade does to a picture, or how one picture differs from another, in numbers:
    `core/colorfacts.py` measures it and words it (ASSISTANT_PLAN 6.8). Measured in ACEScct,
    where a grade is close to a slope and an offset per channel. Nothing checks it: it is
    there for Ask, and for the `Color` column of the qc ingest log, to say in words.
    """

    contrast: float
    """The slope in ACEScct through gray, 18% gray three stops either way: 1.0 leaves contrast."""

    brightness: float
    """Stops brighter at 18% gray, averaged over the channels; negative is darker."""

    warmth: float
    """Stops of red over blue at 18% gray; positive is warmer, negative cooler."""

    tint: float
    """Stops of green over red and blue at 18% gray; positive is greener, negative magenta."""

    shadows: float | None = None
    highlights: float | None = None
    """The slope below and above 18% gray, for a grade that is a curve rather than a line
    (turnover150's C2103: unchanged below, about x1.19 above). None when measured on a frame."""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ColorEffect:
        shadows, highlights = data.get("shadows"), data.get("highlights")
        return cls(
            contrast=float(data["contrast"]),
            brightness=float(data["brightness"]),
            warmth=float(data["warmth"]),
            tint=float(data["tint"]),
            shadows=None if shadows is None else float(shadows),
            highlights=None if highlights is None else float(highlights),
        )


@dataclass(frozen=True)
class PictureFacts:
    """One delivered frame of a plate or a graded still, described (ASSISTANT_PLAN 6.8).

    Taken in the worker from a downsampled copy of the frame after the chain, and carried
    back on the `Deliverable`. The levels are the delivered display code values. What the
    grade does is the scan's `Grade.effect`: the chain applies the grade files exactly.
    """

    frame: int
    """The output frame measured: the first, 1001 for a plate."""

    levels: tuple[float, float, float]
    """Rec.709 luma at the 10, 50 and 90% points, 0 to 1."""

    warmth: float
    """Mean red minus mean blue, 0 to 1: a warm picture is positive, whatever made it so."""

    clipped_dark: float
    """Share of pixels at black in every channel, 0 to 1."""

    clipped_bright: float
    """Share of pixels at white in any channel, 0 to 1."""

    def to_dict(self) -> dict[str, Any]:
        return {
            "frame": self.frame,
            "levels": list(self.levels),
            "warmth": self.warmth,
            "clipped_dark": self.clipped_dark,
            "clipped_bright": self.clipped_bright,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PictureFacts:
        low, mid, high = (float(value) for value in data["levels"])
        return cls(
            frame=int(data["frame"]),
            levels=(low, mid, high),
            warmth=float(data["warmth"]),
            clipped_dark=float(data["clipped_dark"]),
            clipped_bright=float(data["clipped_bright"]),
        )


@dataclass(frozen=True)
class Grade:
    """What a clip's AMF says about its color, resolved at scan (user, 2026-09-28).

    On the row rather than read again at render so that a reopened batch renders and
    records what was scanned. The input transform resolves onto `ShotRow.source_encoding`;
    this carries the rest: the looks in order, the display and view a reference is viewed
    through, and where it all came from.
    """

    amf: Path
    input_transform: str = ""
    """The AMF's input transform ID, verbatim, so QC-047 can quote one the config lacks."""

    looks: tuple[GradeLook, ...] = ()
    display: str | None = None
    view: str | None = None
    """What the AMF's output transform resolves to, None when the config lists no such ID."""

    preset: str = ""
    """The Resolve export preset: `Dailies Request`, `VFX Request`, or empty."""

    effect: ColorEffect | None = None
    """What the looks do, measured at scan (`colorfacts.grade_effect`). Additive: None for
    an ungraded clip, one whose chain cannot be built, and an older batch."""

    @property
    def graded(self) -> bool:
        """Whether the colorist left this clip a grade: a CLF, or the AMF's CDL in its place."""
        return any(look.kind in ("clf", "cdl") for look in self.looks)

    def to_dict(self) -> dict[str, Any]:
        return {
            "amf": str(self.amf),
            "input_transform": self.input_transform,
            "looks": [look.to_dict() for look in self.looks],
            "display": self.display,
            "view": self.view,
            "preset": self.preset,
            **({"effect": self.effect.to_dict()} if self.effect is not None else {}),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Grade:
        return cls(
            amf=Path(data["amf"]),
            input_transform=str(data.get("input_transform", "")),
            looks=tuple(GradeLook.from_dict(item) for item in data.get("looks", [])),
            display=data.get("display"),
            view=data.get("view"),
            preset=str(data.get("preset", "")),
            effect=ColorEffect.from_dict(data["effect"]) if data.get("effect") else None,
        )


@dataclass
class Deliverable:
    """One planned or written output. Populated by the planner in M2.

    Present now so the batch file's schema is stable: FR-11 requires per-deliverable
    state to survive a crash, and the loader reconciles it against the filesystem.
    """

    kind: str
    name: str
    path: Path
    version: int
    res: str | None = None
    status: DeliverableStatus = "planned"
    checksum: str | None = None
    frame_checksums: list[str] = field(default_factory=list)
    """xxhash64 per written frame, in output frame order, for QC-106.

    A sequence has no single checksum, and QC-106 checks every frame, so the writer
    records them all here. `checksum` stays the whole-file digest a single file gets.
    Additive, so the schema version does not move: an older batch simply has none.
    """

    frame_count: int = 0
    size: int = 0
    qc: list[QCResult] = field(default_factory=list)
    picture: PictureFacts | None = None
    """The first delivered frame described, for a plate or a graded still (ASSISTANT_PLAN
    6.8). Additive: None for every other kind and in an older batch."""

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "name": self.name,
            "path": str(self.path),
            "version": self.version,
            "res": self.res,
            "status": self.status,
            "checksum": self.checksum,
            "frame_checksums": list(self.frame_checksums),
            "frame_count": self.frame_count,
            "size": self.size,
            "qc": [result.to_dict() for result in self.qc],
            **({"picture": self.picture.to_dict()} if self.picture is not None else {}),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Deliverable:
        return cls(
            kind=str(data["kind"]),
            name=str(data["name"]),
            path=Path(data["path"]),
            version=int(data["version"]),
            res=data.get("res"),
            status=data.get("status", "planned"),
            checksum=data.get("checksum"),
            frame_checksums=[str(value) for value in data.get("frame_checksums", [])],
            frame_count=int(data.get("frame_count", 0)),
            size=int(data.get("size", 0)),
            qc=[QCResult.from_dict(item) for item in data.get("qc", [])],
            picture=PictureFacts.from_dict(data["picture"]) if data.get("picture") else None,
        )


@dataclass
class ShotRow:
    """One row of the shot list. FR-4.

    `snapshot` is the In/Out the turnover arrived with and is immutable after scan;
    `current` is what the editor has since chosen. The difference is QC-035 and a
    column in the QC log.
    """

    turnover_id: str
    clip_name: str
    track: str = "V1"
    identity: ShotIdentity | None = None
    shot_code_override: str | None = None
    media: MediaInfo | None = None
    resolve_start_tc: str = ""
    csv_shot: str = ""
    csv_shot_type: str = ""
    """The CSV's `Shot` and `Shot Type` as written, kept so a row whose identity did not read
    can still be pointed at in the Fix-it report (user, 2026-10-07). Additive."""

    take: str = ""
    """The CSV's `Take`, as written. The stringout burns `Take 02` after the clip's label when
    it is above 1 (user, 2026-10-07). Additive."""

    """The CSV's `Start TC`: where Resolve has the clip start, which the EDL counts from.
    Used when the file's own timecode puts the cut outside it (QC-084). Additive."""

    hdri_render: MediaInfo | None = None
    """An HDRI's pre-render: its timeline event with the pan, rendered by Ben into the
    turnover folder under the HDRI's name as a video (user, 2026-10-07). What the stringout
    shows; QC-083 when it is missing. Additive, so the schema version does not move."""

    record_in: int = 0
    """The EDL event's record In and Out, as the EDL writes them: absolute frames, so
    `01:00:00:00` at 24 is 86400, not a count from the timeline's start. A batch saved
    before 2026-11-08 may carry a turnover `timeline_start`, which nothing ever set and
    which is ignored on load."""
    record_out: int = 0
    snapshot: InOut | None = None
    current: InOut | None = None
    audio_path: Path | None = None
    audio: AudioInfo | None = None
    audio_clip_count: int = 0
    """How many timeline audio clips overlapped this one. More than one is QC-041.

    Recorded at scan because the timeline is gone by the time the rules run. Additive,
    so the schema version does not move: an older batch simply reports none.
    """

    source_encoding: str | None = None
    """The log encoding this clip's own metadata names, verbatim, or None when it names none.

    **A per clip fact, which is why it lives on the row** (COLOR_AND_FORMAT section 1): a
    turnover may mix encodings freely and nothing batch wide can stand in for this. What
    is stored is the string a shooter wrote, not a color space: `core/color.py` maps it
    onto one, and QC-047 is what a string that maps onto nothing reports. Additive, so
    the schema version does not move and an older batch simply names no encoding.
    """

    csv_input_color_space: str = ""
    """The CSV's `Input Color Space` as written, kept beside `source_encoding` because a
    Rec.709 name is stored as the encoding it is read as (`color.csv_encoding`), and the
    QC messages, the Fix-it report and the EXR header quote what the CSV said. Additive."""

    source_encoding_origin: SourceEncodingOrigin | None = None
    """Which carrier named it, or None when nothing named one.

    Set wherever `source_encoding` is set, so the two never disagree. Additive, so the
    schema version does not move and an older batch names no origin for an encoding it
    does name, which reads as unknown rather than as either carrier.
    """

    approved: InOut | None = None
    """The In/Out the color session's final EDL approved, or None until one is ingested.

    A third range beside `snapshot` and `current`, and the three answer three different
    questions: what the turnover delivered, what will be rendered, and what Ben and the
    AD signed off (COLOR_AND_FORMAT section 1). Ingest writes `current` from it, so the
    two agree until the editor makes a one-off trim, and QC-045 is the gap between them.
    Additive, so the schema version does not move and a batch saved before this has
    nothing approved, which is the state a batch with no color session is in anyway.
    """

    grade: Grade | None = None
    """This clip's color from its AMF, or None when no AMF matched it (QC-075).

    Additive; a batch saved before 2026-09-28 carried a CDL here instead, which is not
    read: its turnovers are re-scanned to pick up their AMFs.
    """

    notes: str = ""
    scene: str = ""
    """The CSV's `Scene`, which the stringout burns in as the Primary Effect (2026-09-25).
    Additive, so the schema version does not move."""
    skipped: bool = False
    skip_reason: str | None = None
    freeze: bool = False
    """The EDL holds this clip on one frame (M2 at speed 0). The row is that one frame: a
    one-frame EXR, a reference that shows it for `planner.FREEZE_HOLD_SECONDS`, and no
    audio (user, 2026-09-23). Additive, so the schema version does not move."""

    rerun: bool = False
    """The editor asked for this row to be rendered again at the next version (D12).

    A row whose deliverables all landed is skipped by the next Run; this is the one way to
    render it anyway. Consumed by the planner, which clears it once the row is planned.
    Additive, so the schema version does not move."""

    delivered_range: InOut | None = None
    """The range the deliverables were planned at, so Cancel Re-run can tell a trim made
    since from the range on disk (user, 2026-09-25). Set by the planner. Additive: an
    older batch has none, and then nothing is compared."""

    deliverables: list[Deliverable] = field(default_factory=list)
    qc: list[QCResult] = field(default_factory=list)

    @property
    def shot_code(self) -> str | None:
        """The corrected shot code when the editor changed it, else the parsed one."""
        if self.shot_code_override:
            return self.shot_code_override
        return self.identity.shot_code if self.identity else None

    @property
    def duration(self) -> int | None:
        return self.current.duration if self.current else None

    @property
    def max_available_out(self) -> int | None:
        return self.media.max_available_out if self.media else None

    @property
    def was_edited(self) -> bool:
        """True when the editor moved In or Out away from the turnover snapshot (QC-035)."""
        return self.snapshot is not None and self.current is not None and self.snapshot != self.current

    def edit_context(
        self,
        project_rate: FrameRate,
        mode: frames.TimecodeMode = "source",
    ) -> frames.EditContext:
        """What this row's In and Out need to become timecode, and back again.

        One definition because two things read it: the list renders a frame as timecode
        with it (UI_SPEC section 2) and a typed timecode becomes a frame through it
        (section 5). Building it in two places is how a display and its editor come to
        disagree about which frame an hour is.

        `record_in` is the EDL's own record frame, `01:00:00:00` at 24 being 86400, so it
        is the record timecode as it stands and nothing is added to it (review, 2026-11-08:
        a `Turnover.timeline_start` that nothing set was added here, and would have put a
        shot an hour late). The record anchor is the clip's
        record start paired with **the snapshot's** In: that pairing is where the
        turnover put this clip, and it does not move when the editor trims, which is
        what keeps the mapping linear rather than sliding with every edit.
        """
        media, snapshot = self.media, self.snapshot
        rate = media.rate if media else project_rate
        source_start = media.start_frame if media else 0
        return frames.EditContext(
            fps=rate.as_float(),
            source_start=source_start,
            source_start_timecode=media.start_timecode if media and media.start_timecode else 0,
            record_start_timecode=self.record_in,
            record_start_source_frame=snapshot.in_frame if snapshot else source_start,
            mode=mode,
        )

    def errors(self) -> list[QCResult]:
        return [result for result in self.qc if result.severity == "error"]

    def warnings(self) -> list[QCResult]:
        return [result for result in self.qc if result.severity == "warning"]

    def to_dict(self) -> dict[str, Any]:
        return {
            "turnover_id": self.turnover_id,
            "clip_name": self.clip_name,
            "track": self.track,
            "identity": _identity_to_dict(self.identity),
            "shot_code_override": self.shot_code_override,
            "media": self.media.to_dict() if self.media else None,
            "resolve_start_tc": self.resolve_start_tc,
            "csv_shot": self.csv_shot,
            "csv_shot_type": self.csv_shot_type,
            "take": self.take,
            "hdri_render": self.hdri_render.to_dict() if self.hdri_render else None,
            "record_in": self.record_in,
            "record_out": self.record_out,
            "snapshot": self.snapshot.to_dict() if self.snapshot else None,
            "current": self.current.to_dict() if self.current else None,
            "audio_path": str(self.audio_path) if self.audio_path else None,
            "audio": self.audio.to_dict() if self.audio else None,
            "audio_clip_count": self.audio_clip_count,
            "source_encoding": self.source_encoding,
            "csv_input_color_space": self.csv_input_color_space,
            "source_encoding_origin": self.source_encoding_origin,
            "approved": self.approved.to_dict() if self.approved else None,
            "grade": self.grade.to_dict() if self.grade else None,
            "notes": self.notes,
            "scene": self.scene,
            "skipped": self.skipped,
            "skip_reason": self.skip_reason,
            "rerun": self.rerun,
            "delivered_range": self.delivered_range.to_dict() if self.delivered_range else None,
            "freeze": self.freeze,
            "deliverables": [item.to_dict() for item in self.deliverables],
            "qc": [result.to_dict() for result in self.qc],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ShotRow:
        media = data.get("media")
        snapshot = data.get("snapshot")
        current = data.get("current")
        return cls(
            turnover_id=str(data["turnover_id"]),
            clip_name=str(data["clip_name"]),
            track=str(data.get("track", "V1")),
            identity=_identity_from_dict(data.get("identity")),
            shot_code_override=data.get("shot_code_override"),
            media=MediaInfo.from_dict(media) if media else None,
            resolve_start_tc=str(data.get("resolve_start_tc", "")),
            csv_shot=str(data.get("csv_shot", "")),
            csv_shot_type=str(data.get("csv_shot_type", "")),
            take=str(data.get("take", "")),
            hdri_render=MediaInfo.from_dict(data["hdri_render"]) if data.get("hdri_render") else None,
            record_in=int(data.get("record_in", 0)),
            record_out=int(data.get("record_out", 0)),
            snapshot=InOut.from_dict(snapshot) if snapshot else None,
            current=InOut.from_dict(current) if current else None,
            audio_path=_as_path(data.get("audio_path")),
            audio=AudioInfo.from_dict(data["audio"]) if data.get("audio") else None,
            audio_clip_count=int(data.get("audio_clip_count", 0)),
            source_encoding=data.get("source_encoding"),
            csv_input_color_space=str(data.get("csv_input_color_space", "")),
            source_encoding_origin=data.get("source_encoding_origin"),
            approved=InOut.from_dict(data["approved"]) if data.get("approved") else None,
            grade=Grade.from_dict(data["grade"]) if data.get("grade") else None,
            notes=str(data.get("notes", "")),
            scene=str(data.get("scene", "")),
            skipped=bool(data.get("skipped", False)),
            skip_reason=data.get("skip_reason"),
            rerun=bool(data.get("rerun", False)),
            delivered_range=InOut.from_dict(data["delivered_range"]) if data.get("delivered_range") else None,
            freeze=bool(data.get("freeze", False)),
            deliverables=[Deliverable.from_dict(item) for item in data.get("deliverables", [])],
            # QC-086, an HDRI's EXR not in the folder, went on 2026-10-30: Ben delivers it by hand.
            qc=[QCResult.from_dict(item) for item in data.get("qc", []) if item.get("rule_id") != "QC-086"],
        )


def _identity_to_dict(identity: ShotIdentity | None) -> dict[str, Any] | None:
    return None if identity is None else asdict(identity)


def _identity_from_dict(data: dict[str, Any] | None) -> ShotIdentity | None:
    """Field by field off the dataclass, so a field added to `ShotIdentity` round trips.

    Required fields are read with `[]` so a missing one is the KeyError `batchfile.load`
    reports; optional ones default the way the class does.
    """
    if data is None:
        return None
    values: dict[str, Any] = {
        f.name: str(data[f.name]) if f.default is MISSING else data.get(f.name, f.default)
        for f in fields(ShotIdentity)
    }
    return ShotIdentity(**values)


@dataclass
class Turnover:
    """One turnover folder and the fields that identify it.

    Number, date and shooter are prefilled from the folder name when it matches the
    `turnover###_MM_DD_YY_name` pattern (a four digit year too), and entered by
    hand otherwise (QC-005). They name the turnover in the window and the headless listing,
    and the stringout's name (OQ-38).
    """

    turnover_id: str
    folder: Path
    edl_path: Path | None = None
    """Ben's EDL, the carrier of the approved cut (OQ-74). Color is in the AMFs beside it."""

    csv_path: Path | None = None
    """Ben's metadata CSV, the carrier of identity and encoding.

    Both are recorded rather than re-found: a batch reopened after the turnover folder
    has been archived still says what it was scanned from.
    """

    color_session_edl: Path | None = None
    """The final EDL of the color session ingested for this turnover, or None.

    **Per turnover rather than per batch** (QC-008), because turnovers arrive on
    different days and the grade for one is finished while the next is still being shot:
    one turnover can be waiting on color while another renders. **On the batch rather
    than in the app settings**, for the reason UI_SPEC section 13 gives for the two
    roots: it is a record of what this work was rendered from, not a preference, so
    reopening a `.pibatch` restores it and a second batch does not disturb it.

    It is the location only. What the session said is on the rows, in `approved` and
    `grade`, so a batch reopened after the session has been archived still renders the
    cut it was scanned with; the CLF files themselves must still be on the disk.
    Additive, so the schema version does not move.
    """

    ale_path: Path | None = None
    """The ALE that named the EDL's events, when the EDL named none itself (`core/ale.py`).
    None where no ALE was read. Additive, so the schema version does not move."""

    number: int | None = None
    month: int | None = None
    day: int | None = None
    year: int | None = None
    shooter: str = ""
    qc: list[QCResult] = field(default_factory=list)

    stringout: Deliverable | None = None
    """The tool's stringout of this turnover's EDL, once written (OQ-38, 2026-09-25).
    Additive, so the schema version does not move."""

    edl_digest: str = ""
    csv_digest: str = ""
    """xxhash64 of the EDL and the CSV as they were scanned, empty before 2026-09-23.

    What a turnover reloaded from a new folder is compared against (D16): the editor's
    trims and skips carry over by File Name, and a changed EDL or CSV is the one case
    where that deserves a second look. Additive, so the schema version does not move.
    """

    def to_dict(self) -> dict[str, Any]:
        return {
            "turnover_id": self.turnover_id,
            "folder": str(self.folder),
            "edl_path": str(self.edl_path) if self.edl_path else None,
            "csv_path": str(self.csv_path) if self.csv_path else None,
            "color_session_edl": str(self.color_session_edl) if self.color_session_edl else None,
            "ale_path": str(self.ale_path) if self.ale_path else None,
            "number": self.number,
            "month": self.month,
            "day": self.day,
            "year": self.year,
            "shooter": self.shooter,
            "qc": [result.to_dict() for result in self.qc],
            "edl_digest": self.edl_digest,
            "csv_digest": self.csv_digest,
            "stringout": self.stringout.to_dict() if self.stringout else None,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Turnover:
        return cls(
            turnover_id=str(data["turnover_id"]),
            folder=Path(data["folder"]),
            edl_path=_as_path(data.get("edl_path")),
            csv_path=_as_path(data.get("csv_path")),
            color_session_edl=_as_path(data.get("color_session_edl")),
            ale_path=_as_path(data.get("ale_path")),
            number=data.get("number"),
            month=data.get("month"),
            day=data.get("day"),
            year=data.get("year"),
            shooter=str(data.get("shooter", "")),
            # Accept As Is (QC-074) went on 2026-10-07: every turnover runs as it then did.
            qc=[QCResult.from_dict(item) for item in data.get("qc", []) if item.get("rule_id") != "QC-074"],
            edl_digest=str(data.get("edl_digest", "")),
            csv_digest=str(data.get("csv_digest", "")),
            stringout=Deliverable.from_dict(data["stringout"]) if data.get("stringout") else None,
        )


DEFAULT_BATCH_NAME = "untitled"
"""What a batch is called before anything has named it. The UI replaces it with the
file's own stem on the first save, so a batch cannot reach the exports unnamed."""


@dataclass
class Batch:
    """Everything needed to reopen a session. Serialized as `.pibatch` (FR-11)."""

    name: str = DEFAULT_BATCH_NAME
    schema_version: int = SCHEMA_VERSION
    source_root: Path | None = None
    """The folder turnovers are added from (UI_SPEC section 13). The `Add Turnover`
    chooser opens here and the folder picked beneath it is what gets scanned.

    Remembered on the batch rather than in the app settings, so a second batch on
    another drive does not move the first one's starting point. Additive, so the schema
    version does not move: a batch saved before this reads back as None, which is the
    same state a batch that has never added a turnover is in. It is a starting point and
    not a fence: adding a turnover from outside it is allowed and moves it.
    """

    delivery_root: Path | None = None
    project_rate: FrameRate = field(default_factory=lambda: FrameRate(24))
    turnovers: list[Turnover] = field(default_factory=list)
    rows: list[ShotRow] = field(default_factory=list)
    probe_cache: dict[str, MediaInfo] = field(default_factory=dict)
    settings_overrides: dict[str, Any] = field(default_factory=dict)
    qc: list[QCResult] = field(default_factory=list)

    def rows_for(self, turnover_id: str) -> list[ShotRow]:
        """Rows in timeline order. Sorting is fixed within a turnover (UI_SPEC section 2)."""
        return [row for row in self.rows if row.turnover_id == turnover_id]

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "name": self.name,
            "source_root": str(self.source_root) if self.source_root else None,
            "delivery_root": str(self.delivery_root) if self.delivery_root else None,
            "project_rate": self.project_rate.to_dict(),
            "turnovers": [item.to_dict() for item in self.turnovers],
            "rows": [row.to_dict() for row in self.rows],
            "probe_cache": {key: value.to_dict() for key, value in self.probe_cache.items()},
            "settings_overrides": self.settings_overrides,
            "qc": [result.to_dict() for result in self.qc],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Batch:
        version = int(data.get("schema_version", SCHEMA_VERSION))
        if version != SCHEMA_VERSION:
            raise ValueError(f"batch schema version {version} is not supported (expected {SCHEMA_VERSION})")
        return cls(
            name=str(data.get("name", DEFAULT_BATCH_NAME)),
            schema_version=version,
            source_root=_as_path(data.get("source_root")),
            delivery_root=_as_path(data.get("delivery_root")),
            project_rate=FrameRate.from_dict(data["project_rate"]),
            turnovers=[Turnover.from_dict(item) for item in data.get("turnovers", [])],
            rows=[ShotRow.from_dict(item) for item in data.get("rows", [])],
            probe_cache={
                key: MediaInfo.from_dict(value) for key, value in data.get("probe_cache", {}).items()
            },
            settings_overrides=dict(data.get("settings_overrides", {})),
            qc=[QCResult.from_dict(item) for item in data.get("qc", [])],
        )
