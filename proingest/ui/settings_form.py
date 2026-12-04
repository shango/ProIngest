"""What the Settings page offers, worked out without a widget in sight.

PRD FR-12 is the section list and UI_SPEC section 9 is the shape: a section list on the
left, a form on the right, Apply and Cancel at the bottom. This module turns the two
settings objects into `Section`s of `Field`s and back again; `ui/settings_dialog.py`
draws the answer and owns every widget.

Apart for the reason `ui/metadata.py` is: **the field list is the part that gets argued
about**, and an argument about which settings a tool should have is easier against a
list than against a layout. It also makes the page's contents assertable without a
window, which is how a section that quietly lost a field gets caught.

**A field is here only if something already reads it**, with one stated exception: the
Color section's ingest folder is read by the chooser in M5.7.3 and is remembered from
now, because the alternative is a Color section that is entirely read only and a page
reopened one chunk later for one line. **Every section is live as of M5.12**, Output
last: the two settings it carries are applied inside a worker process, so they had to
travel there before the section could mean anything. `Section.enabled` stays, because
listing a section that has nothing behind it yet and saying what it waits on is the rule
the page was built to - the same one the toolbar was built to in M5.1.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from proingest.core import color, exr, ffmpeg, logsetup, naming, platecsv, qc
from proingest.core.settings import AppSettings
from proingest.ui import paths

Kind = Literal["int", "text", "resolution", "lines", "list", "folder", "readonly", "choice"]
"""What a field is edited with. `lines` is a `key = value` per line block, which is how
a small mapping is edited without a table widget and two buttons to maintain, `list` is
one entry per line, in order, and `choice` is a fixed list where a typo would otherwise
mean an unreadable setting."""


@dataclass(frozen=True)
class Field:
    """One row of the form.

    `key` is where the value lives in the flat dict this module hands back and forth,
    prefixed by which object owns it: `app.` for the per user settings and `rules.` for
    the thresholds a batch carries. The prefix is what stops the two ever being written
    to the wrong place.
    """

    key: str
    label: str
    kind: Kind
    help: str = ""
    minimum: int = 0
    maximum: int = 0
    options: tuple[str, ...] = ()
    """The choices, for a `choice` field. Empty for every other kind."""


@dataclass(frozen=True)
class Section:
    """One entry in the left list, and the form it shows.

    `note` is shown above the fields. On a disabled section it is the whole content and
    says what the section is waiting on, so a page with nothing behind it yet reads as a
    plan rather than as a bug.
    """

    title: str
    fields: tuple[Field, ...] = ()
    enabled: bool = True
    note: str = ""


GENERAL = "General"
RULES = "Rules"
COLOR = "Color"
NAMING = "Naming"
OUTPUT = "Output"
METADATA_CSV = "Metadata CSV"
ADVANCED = "Advanced"
ASK = "Ask"

THINKING_CHOICES = ("Off", "On")


def sections(ask: bool = False) -> tuple[Section, ...]:
    """Every section of the page, in the order PRD FR-12 lists them, and Ask's last when
    `ask`: only on a Mac where Ask could run (ASSISTANT_PLAN 5.4, OQ-111).

    A function rather than a constant because the Color section reads the pinned
    config's own names, and a constant would fix them at import time and then disagree
    with the library after a version bump - which is precisely the thing OQ-29 pinned
    the config to prevent.
    """
    return _sections() + ((_ask_section(),) if ask else ())


def _ask_section() -> Section:
    return Section(
        ASK,
        (
            Field("readonly.ask_model", "Model", "readonly"),
            Field(
                "app.ask_idle_minutes",
                "Stop the model after",
                "int",
                "Minutes unused. The model takes about 20 GB of memory; stopping it gives that "
                "back to Resolve, and the next question starts it again.",
                minimum=1,
                maximum=240,
            ),
            Field(
                "app.ask_thinking",
                "Think before answering",
                "choice",
                "Slower, and sometimes better on a hard question.",
                options=THINKING_CHOICES,
            ),
        ),
        note="Ask answers questions about the turnovers and suggests fixes. It runs on this Mac only.",
    )


def _sections() -> tuple[Section, ...]:
    return (
        Section(
            GENERAL,
            (
                Field(
                    "app.workers",
                    "Render processes",
                    "int",
                    "How many deliverables are written at once. More is faster until the "
                    "disk or the mount is the limit.",
                    minimum=1,
                    maximum=32,
                ),
                Field(
                    "app.path_map",
                    "Media path map",
                    "lines",
                    "One rewrite per line, as from = to. A timeline exported on Windows "
                    "carries paths that mean nothing here (FR-2). Leave it empty unless a "
                    "turnover needs it: the scan already searches the source root by "
                    "filename, which needs no configuration.",
                ),
            ),
        ),
        Section(
            RULES,
            (
                Field(
                    "rules.min_duration_frames",
                    "Shortest shot",
                    "int",
                    "Frames. A plate (pl) shorter than this is QC-033.",
                    minimum=1,
                    maximum=100_000,
                ),
                Field(
                    "rules.max_duration_frames",
                    "Longest shot",
                    "int",
                    "Frames. A plate (pl) longer than this is QC-034.",
                    minimum=1,
                    maximum=100_000,
                ),
                Field(
                    "rules.max_exr_frames",
                    "Longest EXR shot",
                    "int",
                    "Frames. A shot delivered as an EXR sequence longer than this is QC-089, red.",
                    minimum=1,
                    maximum=100_000,
                ),
                Field(
                    "rules.expected_handle_frames",
                    "Expected handles",
                    "int",
                    "Frames either side of the cut. Fewer is QC-030.",
                    minimum=0,
                    maximum=1_000,
                ),
                Field(
                    "rules.target_resolution",
                    "Expected resolution",
                    "resolution",
                    "What a source is expected to arrive at, as width x height.",
                ),
                Field(
                    "rules.sync_tolerance_frames",
                    "Audio sync tolerance",
                    "int",
                    "Frames audio may run from picture before QC-043.",
                    minimum=0,
                    maximum=1_000,
                ),
            ),
            note=(
                "Thresholds the checks compare against. Applying them re-checks the open "
                "batch, and the batch keeps its own copy: changing these later does not "
                "re-judge a delivery that has already shipped."
            ),
        ),
        Section(
            COLOR,
            (
                Field(
                    "readonly.config",
                    "ACES config",
                    "readonly",
                    "Pinned rather than tracking the latest, so a dependency bump cannot "
                    "change what a reference looks like (OQ-29).",
                ),
                Field(
                    "readonly.color_source",
                    "Color",
                    "readonly",
                    "Where each clip's color comes from. Its AMF names the input "
                    "transform, the looks and the output transform, and the CLFs beside it "
                    "carry the grade; the tool applies them in that order, in ACES2065-1, "
                    "and carries the result to the AMF's display, plates included.",
                ),
                Field(
                    "readonly.output_transform",
                    "Output transform",
                    "readonly",
                    "What a plate and a reference mp4 are rendered through: the one each clip's AMF names.",
                ),
            ),
            note=(
                "There is no color setting: each clip's AMF says what it is and what was "
                "done to it, and every ID in it is resolved by the ACES config itself."
            ),
        ),
        Section(
            NAMING,
            (
                Field(
                    "app.show_pattern",
                    "Show prefix pattern",
                    "text",
                    "The regular expression every clip name is parsed with and every "
                    "delivered name is built from. Empty means the default.",
                ),
            ),
        ),
        Section(
            OUTPUT,
            (
                Field(
                    "app.reference_crf",
                    "Reference quality",
                    "int",
                    "The x264 rate factor a reference mp4 is encoded at. Lower is better "
                    "and bigger; 0 is lossless and 51 is the worst the encoder will do. "
                    f"The spec is {ffmpeg.REFERENCE_CRF}, at preset {ffmpeg.REFERENCE_PRESET}, "
                    "and the preset is not editable.",
                    minimum=0,
                    maximum=51,
                ),
                Field(
                    "app.exr_compression_level",
                    "EXR compression level",
                    "int",
                    "How hard DWAA compresses a delivered plate. Higher is smaller and "
                    f"lossier; the spec is {exr.DWA_COMPRESSION_LEVEL}. DWAA is lossy at "
                    "every level, so this moves how lossy rather than whether.",
                    minimum=0,
                    maximum=200,
                ),
            ),
            note=(
                "What the two delivered picture formats cost. Both are applied inside a "
                "render's worker processes, so a change reaches the next run rather than "
                "one already going, and both are pinned by the spec: moving either is a "
                "decision about a delivery, not a preference."
            ),
        ),
        Section(
            METADATA_CSV,
            (
                Field(
                    "app.metadata_columns",
                    "Columns",
                    "list",
                    "One column per line, in the order the file has them. A name is one of "
                    f"ProIngest's own ({', '.join(platecsv.OWN_COLUMNS)}) or a column of the "
                    "metadata CSV exported from Resolve, in any case. A value nobody filled in "
                    "is left empty. Empty restores the default list.",
                ),
            ),
            note=(
                "Each shot folder a run delivers plates into gets a CSV with a row per plate, "
                "for the plate tracker: SHOT_metadata_v01.csv. A change here reaches the next run."
            ),
        ),
        Section(
            ADVANCED,
            (
                Field(
                    "app.log_level",
                    "Log level",
                    "choice",
                    "How much reaches the Log tab and the log file. Info includes every "
                    "ffmpeg command the tool runs, which is what makes a render "
                    "reproducible. A level changed while a run is going applies from the "
                    "next run: a worker process is told the level when it starts.",
                    options=logsetup.LEVEL_NAMES,
                ),
                Field(
                    "app.ffmpeg_path",
                    "ffmpeg override",
                    "folder",
                    "The folder holding ffmpeg and ffprobe, or one of the binaries "
                    "itself. Empty uses the bundled pair, then whatever is on PATH. A "
                    "path that is not there is an error rather than a silent fallback: "
                    "an override that was ignored is a render done with the wrong build.",
                ),
                Field(
                    "readonly.log_file",
                    "Log file",
                    "readonly",
                    "The complete record. The Log tab shows its tail.",
                ),
            ),
            note=(
                "Where the log goes and which ffmpeg writes the deliverables. Both take "
                "effect as soon as they are applied, and both reach a render's worker "
                "processes when the next run starts them."
            ),
        ),
    )


def readonly_values() -> dict[str, str]:
    """The Color section's read-only lines, read from core rather than copied."""
    return {
        "readonly.config": color.BUILTIN_CONFIG,
        "readonly.color_source": f"each clip's AMF and its CLFs, applied in {color.ACES}",
        "readonly.output_transform": "each clip's AMF",
        "readonly.log_file": str(paths.log_dir() / logsetup.LOG_FILENAME),
    }


def to_values(app: AppSettings, rules: qc.RuleSettings) -> dict[str, Any]:
    """The two settings objects as the flat dict the form edits."""
    values: dict[str, Any] = {
        "app.workers": app.workers,
        "app.path_map": dict(app.path_map),
        "app.show_pattern": app.show_pattern,
        "app.log_level": app.log_level,
        "app.ffmpeg_path": app.ffmpeg_path,
        "app.reference_crf": app.reference_crf,
        "app.exr_compression_level": app.exr_compression_level,
        "app.metadata_columns": platecsv.columns_in_use(app.metadata_columns),
        "app.ask_idle_minutes": app.ask_idle_minutes,
        "app.ask_thinking": THINKING_CHOICES[app.ask_thinking],
        "rules.target_resolution": tuple(rules.target_resolution),
    }
    for name in (
        "min_duration_frames",
        "max_duration_frames",
        "max_exr_frames",
        "expected_handle_frames",
        "sync_tolerance_frames",
    ):
        values[f"rules.{name}"] = getattr(rules, name)
    values.update(readonly_values())
    return values


def apply_values(
    app: AppSettings, values: dict[str, Any], rules: qc.RuleSettings | None = None
) -> qc.RuleSettings:
    """Write the form back: the app settings in place, the thresholds as a new object.

    In place for one and not the other because that is what each is. `AppSettings` is
    one long-lived object the window holds and saves; `RuleSettings` is frozen and is
    handed to whatever re-runs the checks, so a changed one is a new one.

    Anything the form could not parse is absent from `values` rather than present and
    wrong, so every read here takes what is already set when a key is missing: `app` for
    its own fields and `rules` for the thresholds, which is why the thresholds the page
    opened with have to be passed back in. A field that would not parse therefore changes
    nothing, which is the same answer the shot list gives a value it will not accept
    (UI_SPEC section 5).
    """
    current = rules if rules is not None else qc.RuleSettings()
    app.workers = int(values.get("app.workers", app.workers))
    app.path_map = dict(values.get("app.path_map", app.path_map))
    app.show_pattern = str(values.get("app.show_pattern", app.show_pattern))
    app.log_level = logsetup.name_of(logsetup.level_of(str(values.get("app.log_level", app.log_level))))
    app.ffmpeg_path = str(values.get("app.ffmpeg_path", app.ffmpeg_path))
    app.reference_crf = int(values.get("app.reference_crf", app.reference_crf))
    app.exr_compression_level = int(values.get("app.exr_compression_level", app.exr_compression_level))
    if "app.metadata_columns" in values:
        listed = platecsv.columns_in_use(values["app.metadata_columns"])
        # The default kept as empty, so a later default reaches this user (`metadata_columns`).
        app.metadata_columns = [] if listed == list(platecsv.DEFAULT_COLUMNS) else listed
    app.ask_idle_minutes = int(values.get("app.ask_idle_minutes", app.ask_idle_minutes))
    if "app.ask_thinking" in values:
        app.ask_thinking = values["app.ask_thinking"] == THINKING_CHOICES[1]
    applied = qc.RuleSettings(
        min_duration_frames=int(values.get("rules.min_duration_frames", current.min_duration_frames)),
        max_duration_frames=int(values.get("rules.max_duration_frames", current.max_duration_frames)),
        max_exr_frames=int(values.get("rules.max_exr_frames", current.max_exr_frames)),
        expected_handle_frames=int(
            values.get("rules.expected_handle_frames", current.expected_handle_frames)
        ),
        target_resolution=_pair(values.get("rules.target_resolution", current.target_resolution)),
        sync_tolerance_frames=int(values.get("rules.sync_tolerance_frames", current.sync_tolerance_frames)),
    )
    app.rules = applied.to_dict()
    return applied


def _pair(value: Any) -> tuple[int, int]:
    width, height = value
    return (int(width), int(height))


def show_pattern_of(app: AppSettings) -> str:
    """The pattern to parse and build names with, with empty meaning the default.

    One definition because four callers want it: the scan, the planner, the phase B name
    check and the CLF index all take a pattern, and a settings file that stored a copy of
    today's default would keep it after the default moved.

    A stored pattern that does not compile (a hand edit, or one saved before the page
    checked it) is the default too: every consumer would otherwise raise `re.error`,
    and the scan would drop the turnover with nothing but a log line (review, 2026-11-08).
    """
    if not app.show_pattern or show_pattern_problem(app.show_pattern) is not None:
        return naming.DEFAULT_SHOW_PATTERN
    return app.show_pattern


def show_pattern_problem(pattern: str) -> str | None:
    """Why this show prefix pattern cannot be used, or None when it can
    (`naming.show_pattern_problem`, which the command line asks too)."""
    return naming.show_pattern_problem(pattern)


def text_problem(key: str, text: str) -> str | None:
    """What is wrong with a typed text field, for the page to show under it."""
    if key == "app.show_pattern":
        return show_pattern_problem(text)
    return None


def form_problems(values: dict[str, Any]) -> dict[str, str]:
    """Values that parse but cannot be meant, by the field the page shows each under, and
    the fields each refuses (review, 2026-11-11). Apply leaves those out, so the settings
    in use stay, as for a show pattern that will not compile."""
    problems: dict[str, str] = {}
    resolution = values.get("rules.target_resolution")
    if resolution is not None and min(resolution) < 1:
        problems["rules.target_resolution"] = "Width and height must both be above 0"
    low, high = values.get("rules.min_duration_frames"), values.get("rules.max_duration_frames")
    if low is not None and high is not None and low > high:
        problems["rules.max_duration_frames"] = "Longest shot is shorter than Shortest shot"
    return problems


REFUSED_WITH = {"rules.max_duration_frames": ("rules.min_duration_frames", "rules.max_duration_frames")}
"""A problem shown under one field that refuses more than that field: the pair contradicts."""


def apply_to_process(app: AppSettings) -> None:
    """Put the four settings that change behaviour into force for this process.

    The two Advanced ones and the two Output ones. Apart from `apply_values`, which only
    writes the objects: these change what the rest of the tool does, and doing that
    inside a function whose job is to read a form would mean a test of the form had side
    effects on the interpreter running it.

    Called at startup and again after every Apply. A render's worker processes are told
    all four when they start (`core/render.execute`), so a change reaches the next run
    rather than the one in flight.
    """
    logsetup.set_level(logsetup.level_of(app.log_level))
    ffmpeg.set_override(Path(app.ffmpeg_path) if app.ffmpeg_path else None)
    ffmpeg.set_reference_crf(app.reference_crf)
    exr.set_compression_level(app.exr_compression_level)
