"""Application settings: what the app remembers between launches.

JSON at `~/Library/Application Support/ProIngest/settings.json` on macOS and
`%APPDATA%\\ProIngest\\settings.json` on Windows (PACKAGING.md, "Runtime locations").
**This module never works out where that is.** The path comes from `ui/paths.py`, which
asks `QStandardPaths` for it as UI_SPEC section 11 requires, and every function here
takes it as an argument. Core imports no Qt, so the alternative
would be a second implementation of the same path in a module that cannot check Qt's
answer, and two authorities for one location is how a settings file ends up written in
one place and read from another.

Unlike a batch file, a settings file is disposable: it is one user's preferences, not a
record of work. So a file that cannot be read is replaced with defaults rather than
raising, and a key the current version does not know is kept on save rather than
dropped, which is what lets an older build open a file a newer one wrote.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import Any, TypeVar

from proingest.core import atomic, logsetup
from proingest.core.exr import DWA_COMPRESSION_LEVEL
from proingest.core.ffmpeg import REFERENCE_CRF
from proingest.core.models import DEFAULT_WORKERS

log = logging.getLogger(__name__)

T = TypeVar("T")

SCHEMA_VERSION = 1

RANGES: dict[str, tuple[int, int]] = {
    "workers": (1, 32),
    "reference_crf": (0, 51),
    "exr_compression_level": (0, 200),
    "ask_idle_minutes": (1, 240),
}
"""The inclusive bounds the Settings page's spin boxes allow (`ui/settings_form.py`, UI_SPEC
section 9). A value outside them is a hand edit, and it reads back as the default as a value
of the wrong type does (review, 2026-11-11); a test holds the page to the same numbers."""

SETTINGS_FILENAME = "settings.json"
"""The name under the app data folder. The folder itself is `ui/paths.py`'s answer."""


@dataclass
class AppSettings:
    """What the app remembers. Grows a field per Settings page group (PRD FR-12).

    Window state is two opaque base64 strings from Qt's own `saveGeometry` and
    `saveState`, stored rather than interpreted: they encode screen layout and dock
    arrangement in a format only Qt reads, and a settings file is the right place for
    them because they are per user and worthless to anyone else.
    """

    window_geometry: str = ""
    window_state: str = ""

    last_folder: str = ""
    """Where the file choosers open when the batch cannot say (UI_SPEC section 11).

    Per user rather than per batch, because it is about the last thing this person
    browsed to and not about the work: the batch's own two roots are on the batch
    (section 13) and they are what a chooser prefers when there is one open. Empty on a
    first run, which opens the chooser wherever the platform would: **nothing here
    guesses at a Drive mount**, because a wrong guess opens somewhere plausible and
    empty and reads as the folder being wrong.
    """

    workers: int = DEFAULT_WORKERS
    """How many render processes a run uses (PRD FR-12, General).

    Per user rather than per batch: it is a fact about this machine's cores and this
    person's patience, not about the work. `models.DEFAULT_WORKERS` is the default
    rather than a number repeated here, because a settings file written before this
    field existed has to read back as whatever the tool would have done anyway.
    """

    show_pattern: str = ""
    """The show prefix pattern every name is parsed and built with (FR-12, Naming).

    **Empty means the default**, `naming.DEFAULT_SHOW_PATTERN`, rather than a copy of it
    stored on first save: a settings file that froze today's pattern would keep an old
    one after the default moved, and nothing would say why names stopped parsing.
    """

    path_map: dict[str, str] = field(default_factory=dict)
    """Media path prefixes to rewrite, FR-2. A Windows shooter's `G:\\...` for the
    editor's own mount. Per user, because it describes this machine's view of the
    world; `scan._resolve_media`'s filename search is what covers the case where it
    is empty, which is why it is a belt rather than a requirement."""

    rules: dict[str, Any] = field(default_factory=dict)
    """Rule thresholds a **new** batch starts from (FR-12, Rules).

    Stored as the same plain dict a batch carries in `settings_overrides`, so the two
    cannot disagree about the shape and this module needs no import from `core/qc.py`.
    **A batch keeps its own copy** from the moment it is created, for the reason
    UI_SPEC section 13 gives for the two roots: what a delivery was checked against is a
    record of that work, so changing the defaults later must not silently re-judge a
    batch that shipped.
    """

    log_level: str = logsetup.name_of(logsetup.DEFAULT_LEVEL)
    """How much the tool writes to its log and its Log tab (FR-12, Advanced).

    A name from `logsetup.LEVEL_NAMES` rather than a number, because a settings file is
    occasionally read by a person and `20` says nothing. An unknown name reads back as
    the default rather than raising, which is this module's rule for every field.
    """

    ffmpeg_path: str = ""
    """An ffmpeg and ffprobe to use instead of the bundled pair (FR-12, Advanced).

    The folder holding them or one of the binaries itself; `ffmpeg.resolve_tool` takes
    either, because both are natural things to paste into a field. Empty means the
    normal order: bundled, then PATH. **A path that does not exist is an error rather
    than a fallback**, because an override quietly ignored is a render done with the
    wrong build of ffmpeg and nothing said.
    """

    reference_crf: int = REFERENCE_CRF
    """The x264 rate factor every reference mp4 is encoded at (FR-12, Output).

    Per user rather than per batch, which is the one thing about it worth arguing with:
    it is a delivery quality and the spec pins 18. It is here because the page is where
    the spec's number is checked and, on a turnover that has to fit down a slow line,
    moved for a reason someone stated. `ffmpeg.REFERENCE_CRF` is the default rather than
    a number repeated here, so a settings file written before this field existed reads
    back as whatever the tool would have done anyway.
    """

    exr_compression_level: int = DWA_COMPRESSION_LEVEL
    """The DWAA level every delivered plate is written at (FR-12, Output).

    Same shape and the same argument as `reference_crf`, and the same default from
    `exr.DWA_COMPRESSION_LEVEL`. DWAA is lossy at any level (COLOR_AND_FORMAT section
    7), so this moves how lossy rather than whether.
    """

    metadata_collapsed: list[str] = field(default_factory=list)
    """Which sections of the metadata pane the editor has shut (UI_SPEC section 12.1).

    The shut ones rather than the open ones, so a section a later chunk adds arrives
    open: a field list nobody can see is worse than one nobody asked for. Titles rather
    than indexes, so reordering the sections does not silently collapse a different one.
    """

    metadata_columns: list[str] = field(default_factory=list)
    """The plate metadata CSV's columns, in order (`core/platecsv.py`, OQ-120). Empty means
    `platecsv.DEFAULT_COLUMNS`, so a file saved before a default changed gets the new one,
    as an empty show pattern does."""

    ask_idle_minutes: int = 10
    """Minutes Ask's model may sit unused before it is stopped and its memory given back
    to Resolve (ASSISTANT_PLAN section 7). macOS only, as Ask is."""

    ask_thinking: bool = False
    """Whether Ask reasons before it answers: slower, sometimes better (plan 3 and 7)."""

    unknown: dict[str, Any] = field(default_factory=dict)
    """Keys a newer version wrote that this one does not know, kept so a save does not
    delete them. Never read; it exists so downgrading is not destructive."""

    def to_dict(self) -> dict[str, Any]:
        return {
            **self.unknown,
            "schema_version": SCHEMA_VERSION,
            "window_geometry": self.window_geometry,
            "window_state": self.window_state,
            "last_folder": self.last_folder,
            "workers": self.workers,
            "show_pattern": self.show_pattern,
            "path_map": dict(self.path_map),
            "rules": dict(self.rules),
            "log_level": self.log_level,
            "ffmpeg_path": self.ffmpeg_path,
            "reference_crf": self.reference_crf,
            "exr_compression_level": self.exr_compression_level,
            "metadata_collapsed": list(self.metadata_collapsed),
            "metadata_columns": list(self.metadata_columns),
            "ask_idle_minutes": self.ask_idle_minutes,
            "ask_thinking": self.ask_thinking,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AppSettings:
        """The settings in `data`, **field by field**: a value of the wrong type reads back as
        that field's default and the rest still load (review, 2026-11-08). Reading the whole
        file as defaults over one bad field let the next save write away the path map, the
        rules, the show pattern, the ffmpeg override and the keys a newer build wrote."""
        known = {f.name for f in fields(cls)} - {"unknown"} | {"schema_version"}
        defaults = cls()

        def read(key: str, convert: Callable[[Any], T]) -> T:
            default: T = getattr(defaults, key)
            if key not in data:
                return default
            try:
                value = convert(data[key])
            except (TypeError, ValueError, AttributeError) as exc:
                log.warning("settings field %r holds %r (%s); using its default", key, data[key], exc)
                return default
            if key in RANGES and isinstance(value, int):
                low, high = RANGES[key]
                if not low <= value <= high:
                    log.warning(
                        "settings field %r holds %r, outside %d to %d; using its default",
                        key,
                        value,
                        low,
                        high,
                    )
                    return default
            return value

        return cls(
            window_geometry=read("window_geometry", str),
            window_state=read("window_state", str),
            last_folder=read("last_folder", str),
            workers=read("workers", int),
            show_pattern=read("show_pattern", str),
            path_map=read("path_map", lambda value: {str(k): str(v) for k, v in dict(value).items()}),
            rules=read("rules", dict),
            log_level=read("log_level", lambda value: logsetup.name_of(logsetup.level_of(str(value)))),
            ffmpeg_path=read("ffmpeg_path", str),
            reference_crf=read("reference_crf", int),
            exr_compression_level=read("exr_compression_level", int),
            metadata_collapsed=read("metadata_collapsed", lambda value: [str(item) for item in value]),
            metadata_columns=read("metadata_columns", _strings),
            ask_idle_minutes=read("ask_idle_minutes", int),
            ask_thinking=read("ask_thinking", _boolean),
            unknown={key: value for key, value in data.items() if key not in known},
        )


def _strings(value: Any) -> list[str]:
    if not isinstance(value, list):
        raise TypeError("not a list")
    return [str(item) for item in value]


def _boolean(value: Any) -> bool:
    if not isinstance(value, bool):
        raise TypeError("not true or false")
    return value


def load(path: Path) -> AppSettings:
    """The settings at `path`, or defaults when there are none that can be read.

    A missing file is the first run. A corrupt one is a crash mid-write or a hand edit,
    and it is logged and replaced rather than raised: refusing to launch over a
    preferences file would be a worse failure than losing a window position. One field
    of the wrong type costs only that field (`AppSettings.from_dict`).
    """
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return AppSettings()
    except (OSError, ValueError) as exc:
        log.warning("settings at %s could not be read (%s); using defaults", path, exc)
        return AppSettings()
    if not isinstance(data, dict):
        log.warning("settings at %s are not an object; using defaults", path)
        return AppSettings()
    return AppSettings.from_dict(data)


def save(settings: AppSettings, path: Path) -> None:
    """Write the settings, atomically, creating the folder on first run.

    Same rule as a deliverable: write a temp file beside the target and rename it, so a
    crash mid-write leaves the previous settings rather than a truncated file that the
    next launch has to discard. The rename waits out a file something holds open on
    Windows (`atomic.replace`), and a write or a rename that fails leaves no `.part`.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".part")
    try:
        temp.write_text(json.dumps(settings.to_dict(), indent=2) + "\n", encoding="utf-8")
    except OSError:
        temp.unlink(missing_ok=True)
        raise
    atomic.replace(temp, path)
