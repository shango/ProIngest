"""OpenEXR reading and writing.

Reading exists because an EXR sequence carries its start timecode in a `timeCode`
attribute that ffprobe does not surface, and COLOR_AND_FORMAT section 5 says source
timecode comes from the container or the EXR header.

Writing is the raw deliverable, COLOR_AND_FORMAT section 3: scanline, DWAA at level
45, half float, data window equal to display window, frames numbered from 1001.

The bindings take the header first and the channel dict second:
`OpenEXR.File(header, {"RGB": pixels})`.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt
import OpenEXR

from proingest.core import clf, color, frames

DWA_COMPRESSION_LEVEL = 45
"""What COLOR_AND_FORMAT section 3 pins, and the default. Written as a float attribute.

Higher is smaller and lossier. The Settings page's Output section may move it (FR-12),
which is what `set_compression_level` is for; an integer because every value anyone
states for DWAA is one, and a spin box is how the page edits it.
"""

_LEVEL = float(DWA_COMPRESSION_LEVEL)
"""The level in force for this process (FR-12, Output).

A module global for the reason `ffmpeg._OVERRIDE` is one, and it crosses the spawn
boundary on the same channel: `core/render.py` hands it to every worker at its
initialiser, because a worker is a fresh interpreter that never saw the Settings page.
"""


def set_compression_level(level: float) -> None:
    """Write every later frame at this DWAA level."""
    global _LEVEL
    _LEVEL = float(level)


def current_compression_level() -> float:
    """What is in force, so a caller can hand it to a process that has not got it."""
    return _LEVEL


CHROMATICITIES = (0.713, 0.293, 0.165, 0.830, 0.128, 0.044, 0.32168, 0.33767)
"""**AP1 primaries with the ACES white point**, for a reference still, COLOR_AND_FORMAT section 1.

Written as the eight floats the attribute is defined as, red through white, so a
reader knows the primaries the linear data is in without being told. This constant is
the difference between a file that is ACEScg and a file that lies about being ACEScg,
and it moved here from sRGB and Rec.709 in M4.5.4 along with everything else that used
to assume a display referred source.
"""

REC709_CHROMATICITIES = (0.64, 0.33, 0.30, 0.60, 0.15, 0.06, 0.3127, 0.3290)
"""Rec.709 primaries, the same as sRGB's, with D65: what a display referred plate is in."""

COLORSPACE_ATTRIBUTE = "proingest/colorspace"
"""What the pixels are, stated in the file. COLOR_AND_FORMAT section 1.

The AMF's display on a plate since 2026-11-06 (user), `color.PLATE_SPACE` on a reference
still. A plate delivered before then says `color.PLATE_SPACE` too, which is how the stringout
tells it from one with the output transform already in it (`is_display_referred`).
"""

VIEW_ATTRIBUTE = "proingest/view"
"""The view a display referred plate was rendered through, beside its display."""

GAMMA_ATTRIBUTE = "proingest/gamma"
"""`color.LIFTED_GAMMA` as text on a frame re-encoded for it after the display's own 2.2
(`ShotColor.lifted`, user 2026-12-01). Absent on any other frame."""

SOURCE_ENCODING_ATTRIBUTE = "proingest/source_encoding"
"""The log encoding the source was read as, and therefore the input transform applied."""

SOURCE_ENCODING_ORIGIN_ATTRIBUTE = "proingest/source_encoding_origin"
"""Where that name came from: since 2026-09-28 always the clip's AMF.

The encoding is the fact that matters and the origin is how a wrong one is traced back
to whoever wrote it (COLOR_AND_FORMAT, EXR metadata). Written only beside an encoding,
so the header never carries a source for a name it does not state.
"""

CSV_INPUT_COLOR_SPACE_ATTRIBUTE = "proingest/csv_input_color_space"
"""The CSV's `Input Color Space` as written, beside the encoding it was read as: a Rec.709
name is stored as a display's view undone (`color.csv_encoding`), and which of Resolve's
names it was is otherwise lost (review, 2026-11-25). Absent when the CSV did not name it."""

AMF_ATTRIBUTE = "proingest/amf"
"""The AMF the color came from, by file name (user, 2026-09-28)."""

LOOKS_ATTRIBUTE = "proingest/looks"
"""The looks applied, in order, as the AMF lists them: config looks by name, CLFs by file
name, joined with `; `. Absent on a plate rendered through its input transform alone.
Together with the source encoding this is the whole chain, and a human compares it
against the AMF rather than against numbers."""

RGB_CHANNELS = "RGB"
RGBA_CHANNELS = "RGBA"

HALF_MAX = float(np.finfo(np.float16).max)
"""65504, the largest finite half. Anything past it is clamped here rather than cast to inf."""


class ExrError(RuntimeError):
    """The file did not open or its header did not parse. Reported as QC-014 or QC-052."""


@dataclass(frozen=True)
class ExrHeader:
    """The header fields QC-103, QC-104 and QC-105 check."""

    width: int
    height: int
    data_window: tuple[int, int, int, int]
    display_window: tuple[int, int, int, int]
    compression: str
    channels: tuple[str, ...]
    pixel_type: str
    timecode: str | None = None
    is_drop_frame: bool = False
    frames_per_second: tuple[int, int] | None = None
    """Rate as (numerator, denominator). ffprobe cannot know this from one frame."""
    colorspace: str | None = None
    """`COLORSPACE_ATTRIBUTE`, on a file this tool wrote."""

    @property
    def windows_match(self) -> bool:
        """QC-104 requires the data window to equal the display window."""
        return self.data_window == self.display_window

    @property
    def resolution(self) -> tuple[int, int]:
        return self.width, self.height


def _window(value: Any) -> tuple[int, int, int, int]:
    """A window comes back as a pair of (x, y) arrays for the min and max corners."""
    low, high = value
    return int(low[0]), int(low[1]), int(high[0]), int(high[1])


def _channel_names(part: Any) -> tuple[str, ...]:
    """The numpy API groups RGB into one array, so expand it back to real channel names."""
    names: list[str] = []
    for key in part.channels:
        if key in ("RGB", "RGBA"):
            names.extend(key)
        else:
            names.append(key)
    return tuple(names)


def read_header(path: Path) -> ExrHeader:
    """Read one EXR header. Raises ExrError when the file will not open.

    Everything is copied out inside the `with`: the header dict the binding hands
    back is only readable while the file is open, and the file is closed here rather
    than left to the collector because opening it decoded the whole frame with it.
    """
    try:
        with OpenEXR.File(str(path)) as handle:
            header = handle.header()
            part = handle.parts[0]
            data_window = _window(header["dataWindow"])
            display_window = _window(header["displayWindow"])
            compression = str(header["compression"]).rsplit(".", 1)[-1]
            channels = _channel_names(part)
            pixel_type = str(next(iter(part.channels.values())).pixels.dtype)
            timecode = header.get("timeCode")
            rate = header.get("framesPerSecond")
            timecode_text = _format_timecode(timecode) if timecode is not None else None
            is_drop_frame = bool(getattr(timecode, "dropFrame", False)) if timecode is not None else False
            fps = (int(rate.numerator), int(rate.denominator)) if rate is not None else None
            colorspace = header.get(COLORSPACE_ATTRIBUTE)
    except Exception as exc:  # the bindings raise several unrelated types
        raise ExrError(f"could not read EXR header from {path}: {exc}") from exc

    return ExrHeader(
        width=display_window[2] - display_window[0] + 1,
        height=display_window[3] - display_window[1] + 1,
        data_window=data_window,
        display_window=display_window,
        compression=compression,
        channels=channels,
        pixel_type=pixel_type,
        timecode=timecode_text,
        is_drop_frame=is_drop_frame,
        frames_per_second=fps,
        colorspace=colorspace,
    )


def is_display_referred(path: Path) -> bool:
    """Whether this delivered frame has its output transform in it. A plate from before
    2026-11-06 says `color.PLATE_SPACE`, and an older one says nothing."""
    return read_header(path).colorspace not in (None, color.PLATE_SPACE)


def _format_timecode(value: Any) -> str:
    return f"{value.hours:02d}:{value.minutes:02d}:{value.seconds:02d}:{value.frame:02d}"


def start_timecode_frames(path: Path, fps: float) -> int | None:
    """Start timecode of an EXR as a frame count, or None when the header carries none.

    A drop-frame header is refused rather than silently miscounted; the caller
    reports that as QC-027.
    """
    return header_timecode_frames(read_header(path), fps)


def header_timecode_frames(header: ExrHeader, fps: float) -> int | None:
    """`start_timecode_frames` for a header already in hand, so a probe reads it once."""
    if header.timecode is None:
        return None
    if header.is_drop_frame:
        raise ExrError("EXR header carries drop-frame timecode (QC-027)")
    return frames.timecode_to_frames(header.timecode, fps)


# --- Reading pixels, for the EXR source path. COLOR_AND_FORMAT section 7. ---


def read_pixels(path: Path) -> npt.NDArray[np.float32]:
    """Read one EXR's color channels as float32 `(h, w, channels)`.

    Float32 rather than the file's own type because everything downstream, the
    resample in particular, works in float and half would lose precision twice.
    Any extra channel the file carries is dropped: a plate delivers RGB, or RGBA
    when the source has a real alpha.

    **The frame is the display window**, which is what ffprobe reports as the source's
    size and so what a job is sized from. A CG render often stores only its data window, a
    bounding box of what is not empty; that is placed where it belongs, zero outside it, and
    anything outside the display window is cut off (review, 2026-11-08). Returned as it was
    read when the two windows agree, which is every frame this tool writes.
    """
    try:
        with OpenEXR.File(str(path)) as handle:
            header = handle.header()
            data_window = _window(header["dataWindow"])
            display_window = _window(header["displayWindow"])
            channels = handle.parts[0].channels
            for grouped in (RGBA_CHANNELS, RGB_CHANNELS):
                if grouped in channels:
                    pixels = np.array(channels[grouped].pixels, dtype=np.float32)
                    break
            else:
                names = _color_channel_names(channels, path)
                pixels = np.stack(
                    [np.asarray(channels[name].pixels, dtype=np.float32) for name in names], axis=-1
                )
    except ExrError:
        raise
    except Exception as exc:  # the bindings raise several unrelated types
        raise ExrError(f"could not read pixels from {path}: {exc}") from exc
    return _in_display_window(pixels, data_window, display_window)


def _in_display_window(
    pixels: npt.NDArray[np.float32],
    data_window: tuple[int, int, int, int],
    display_window: tuple[int, int, int, int],
) -> npt.NDArray[np.float32]:
    """The data window's pixels on a canvas the size of the display window, zero elsewhere."""
    if data_window == display_window:
        return pixels
    left, top, right, bottom = display_window
    canvas = np.zeros((bottom - top + 1, right - left + 1, pixels.shape[2]), dtype=np.float32)
    # Both windows in canvas coordinates, then their overlap: the part of the data that shows.
    x0, y0 = data_window[0] - left, data_window[1] - top
    x1, y1 = x0 + pixels.shape[1], y0 + pixels.shape[0]
    cx0, cy0 = max(x0, 0), max(y0, 0)
    cx1, cy1 = min(x1, canvas.shape[1]), min(y1, canvas.shape[0])
    if cx0 < cx1 and cy0 < cy1:
        canvas[cy0:cy1, cx0:cx1] = pixels[cy0 - y0 : cy1 - y0, cx0 - x0 : cx1 - x0]
    return canvas


def _color_channel_names(channels: Any, path: Path) -> tuple[str, ...]:
    """R, G, B and A when they are separate channels rather than one grouped array."""
    if not all(name in channels for name in RGB_CHANNELS):
        raise ExrError(f"{path} has no RGB channels (found {sorted(channels)})")
    return tuple(RGBA_CHANNELS) if "A" in channels else tuple(RGB_CHANNELS)


# --- Writing the raw deliverable. COLOR_AND_FORMAT section 3. ---


def provenance(shot_color: clf.ShotColor) -> dict[str, Any]:
    """The header's account of how these pixels got here. COLOR_AND_FORMAT section 1.

    A graded plate is only auditable if the file says what was done to it: the source
    encoding it started from, the AMF it came from and the looks it was given. An
    attribute is written or absent, never written empty: a clip whose AMF named no
    input transform (QC-046) leaves the attribute out rather than claiming a guess.
    """
    header: dict[str, Any] = {}
    if shot_color.source_encoding is not None:
        header[SOURCE_ENCODING_ATTRIBUTE] = shot_color.source_encoding
        if shot_color.source_encoding_origin is not None:
            header[SOURCE_ENCODING_ORIGIN_ATTRIBUTE] = shot_color.source_encoding_origin
        if shot_color.source_encoding_origin == "CSV" and shot_color.csv_input_color_space:
            header[CSV_INPUT_COLOR_SPACE_ATTRIBUTE] = shot_color.csv_input_color_space
    if shot_color.amf:
        header[AMF_ATTRIBUTE] = shot_color.amf
    if shot_color.looks:
        header[LOOKS_ATTRIBUTE] = "; ".join(look.label for look in shot_color.looks)
    return header


def _scene_space() -> dict[str, Any]:
    return {"chromaticities": CHROMATICITIES, COLORSPACE_ATTRIBUTE: color.PLATE_SPACE}


def _display_space(shot_color: clf.ShotColor) -> dict[str, Any]:
    """The header's account of a display referred plate. Primaries are stated only for a
    display known to be Rec.709 or sRGB; any other AMF display leaves them out, not guessed."""
    display = shot_color.display or ""
    header: dict[str, Any] = {COLORSPACE_ATTRIBUTE: display, VIEW_ATTRIBUTE: shot_color.view or ""}
    if "Rec.709" in display or "sRGB" in display:
        header["chromaticities"] = REC709_CHROMATICITIES
    if shot_color.lifted():
        header[GAMMA_ATTRIBUTE] = f"{color.LIFTED_GAMMA}"
    return header


def write_frame(
    path: Path,
    pixels: npt.NDArray[Any],
    timecode_frames: int | None = None,
    fps: float = 24.0,
    compression_level: float | None = None,
    shot_color: clf.ShotColor = clf.DEFAULT_SHOT_COLOR,
    display_referred: bool = False,
) -> None:
    """Write one delivery frame: DWAA, half float, data window equal to display window.

    `pixels` is `(h, w, 3)` or `(h, w, 4)` in any float type; it is stored as half
    (OQ-13). The data window comes from the array shape, so the two windows always
    agree and QC-104 cannot fail for a frame this function wrote.

    `compression_level` defaults to whatever the Settings page put in force for this
    process rather than to the constant, so a render honours the setting without every
    caller forwarding it.

    `shot_color` is **recorded, never applied**: the pixels arrive already transformed
    and this states what was done to them. It is what `render.py` holds anyway, so the
    header cannot describe a chain other than the one the frame went through.
    `display_referred` says the pixels went on through its output transform, as a plate's
    and a graded still's do.

    The file is not read back here. Every frame is opened again by QC-103 after the
    sequence lands, and doing it twice would double the IO for nothing.
    """
    if pixels.ndim != 3 or pixels.shape[2] not in (3, 4):
        raise ValueError(f"expected an (h, w, 3) or (h, w, 4) image, got shape {pixels.shape}")

    header: dict[str, Any] = {
        "compression": OpenEXR.DWAA_COMPRESSION,
        "dwaCompressionLevel": _LEVEL if compression_level is None else float(compression_level),
        "type": OpenEXR.scanlineimage,
        **(_display_space(shot_color) if display_referred else _scene_space()),
        **provenance(shot_color),
    }
    if timecode_frames is not None:
        header["timeCode"] = _timecode_attribute(timecode_frames, fps)

    key = RGB_CHANNELS if pixels.shape[2] == 3 else RGBA_CHANNELS
    # Half float tops out at 65504 and a larger value casts to infinity without a word,
    # which a comp then multiplies into every pixel near it (F28). Clamped to the largest
    # finite half instead; a NaN is left as it is.
    finite = np.clip(pixels, -HALF_MAX, HALF_MAX)
    half = np.ascontiguousarray(finite, dtype=np.float16)
    try:
        with OpenEXR.File(header, {key: half}) as handle:
            handle.write(str(path))
    except Exception as exc:  # the bindings raise several unrelated types
        raise ExrError(f"could not write {path}: {exc}") from exc


def _timecode_attribute(total_frames: int, fps: float) -> Any:
    """A `timeCode` attribute for one frame.

    Built through the shared timecode formatter rather than repeating the modulo
    arithmetic, so an output frame's timecode is derived exactly as a source frame's
    is. The bindings expose no constructor that takes the four fields, so an empty
    value is filled in.
    """
    hours, minutes, seconds, frame = (
        int(part) for part in frames.frames_to_timecode(total_frames, fps).split(":")
    )
    value = OpenEXR.TimeCode()
    value.hours, value.minutes, value.seconds, value.frame = hours, minutes, seconds, frame
    return value
