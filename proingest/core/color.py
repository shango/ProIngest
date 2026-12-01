"""The color transforms every deliverable is built from.

COLOR_AND_FORMAT section 1. Color is decided before the tool runs: the color session in
Resolve exports one AMF per clip, naming the input transform, the looks and the output
transform, and a CLF per corrector node of the grade (user, 2026-09-28). Nothing here
authors color, and nothing here is a hand written curve or matrix. Every transform comes
from OpenColorIO's built-in ACES config, which travels inside the wheel, or is one of the
colorist's CLFs, which OCIO reads as they are.

The chain, in the AMF's own order, with this module supplying each leg:

    source encoding -> ACES2065-1 -> [the AMF's looks, in order] -> linear ACEScg
                                                                 -> the AMF's display

**A plate and a reference both end at the AMF's display** (user, 2026-11-06: "display
referred, sRGB gamma 2.2"), so a plate holds what Ben's Resolve export holds. Linear ACEScg
is the step before it, and what a reference still is delivered in.

**Every look is applied in ACES2065-1**, because that is where the AMF puts them: the
Reference Gamut Compress is a look the config defines in ACES2065-1, and each of Resolve's
CLFs takes ACES2065-1 in and gives it back, carrying its own trip into ACEScct and out
again around the node's LUT. So the tool converts into ACES2065-1 once, applies what the
AMF lists, and converts out once; there is no working space of its own to get wrong.

Building a processor is expensive and applying it is not, so the two are separate
calls. Build one per shot, apply it per frame. The view branch is built once per shot
too, but as a `.cube`: `view_lut` bakes it because ffmpeg is what applies it.
"""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from xml.etree import ElementTree

import numpy as np
import numpy.typing as npt
import PyOpenColorIO as ocio

from proingest.core import atomic


class ColorError(RuntimeError):
    """A color space that does not exist, or pixels that cannot be transformed."""


BUILTIN_CONFIG = "studio-config-v4.0.0_aces-v2.0_ocio-v2.5"
"""The config, pinned rather than tracking latest (OQ-29).

ACES 2.0 because that is what the color session runs (user, 2026-09-25; it was 1.3 until
then), and matching the session matters more than being current: a dependency bump must
not change what the references look like. Moving from the 1.3 config left the plate branch
bit for bit the same, measured on frame 30 of `C0148.MP4`; only the view changed.
The studio config rather than the cg one because it carries the camera vendor log
encodings, which is what OQ-39 may yet name, and the full set of view transforms M4.5.3
bakes into the viewing LUT.
"""

PLATE_SPACE = "ACEScg"
"""Scene linear, AP1 primaries. Where the chain stands before the output transform, what a
reference still is delivered in, and what a plate was until 2026-11-06."""

# There is no default source encoding, and that is deliberate. A constant lived here
# until M4.6.1, standing in for the clip metadata nothing read yet. The encoding is a
# per clip fact (COLOR_AND_FORMAT section 1), a turnover may mix encodings freely, and a
# batch-wide value would be wrong for every clip it was not guessed for.
# `ShotRow.source_encoding` carries what the clip itself names, and a row that names
# nothing is QC-046 rather than a row converted through a guess.

DEFAULT_VIEW = ("Gamma 2.2 Rec.709 - Display", "ACES 2.0 - SDR 100 nits (Rec.709)")
"""The display and view a reference is seen through when the clip's AMF gives none: no AMF
(an ungraded clip, user 2026-10-07) or an output transform the config lacks (QC-079). What
every AMF in turnovers 134 and 135 names (Output.Academy.Rec709-D65_100nit_in_Rec709-D65_
Gamma2pt2), so it is Ben's session's own."""

ACES = "ACES2065-1"
"""Where the AMF's looks are applied: the Reference Gamut Compress is defined there, and
every one of Resolve's CLFs takes it in and gives it back."""

INTERPOLATION = ocio.INTERP_TETRAHEDRAL
"""Read from here, never re-derived, wherever a LUT is loaded or baked.

The default in several tools is trilinear, it is visibly worse on saturated color, and
it is a one word difference that nobody notices being wrong.
"""


@lru_cache(maxsize=1)
def config() -> ocio.Config:
    """The pinned ACES config. Cached: reading it back is not free and it never varies."""
    return ocio.Config.CreateFromBuiltinConfig(BUILTIN_CONFIG)


def check_encoding(name: str) -> None:
    """Raise unless `name` is a color space the pinned config knows.

    Worth doing at the edge rather than at the first frame, because a source encoding
    is a setting a human typed and OCIO's own failure for an unknown space arrives deep
    inside a render.
    """
    inverse = _inverse_parts(name)
    if inverse is not None:
        display, view = inverse
        if view not in config().getViews(display):
            raise ColorError(f"{view!r} is not a view of {display!r} the tool knows")
        return
    if config().getColorSpace(name) is None:
        raise ColorError(f"{name!r} is not a color space the tool knows")


_INVERSE_VIEW = ", inverse of "


def inverse_view(display: str, view: str) -> str:
    """The encoding of a display referred render: `display` seen through `view`, undone.

    Resolve's AMF says so with an `inverseOutputTransform` for its input transform
    (turnover144's color chart, 2026-10-13). It is not a color space in the config, which
    has no color space for an inverse tone map, so it is written as one name here and only
    this module reads it back (`to_aces`, `input_transform`).
    """
    return f"{display}{_INVERSE_VIEW}{view}"


def _inverse_parts(name: str) -> tuple[str, str] | None:
    display, separator, view = name.partition(_INVERSE_VIEW)
    return (display, view) if separator else None


def view_undone(name: str) -> tuple[str, str] | None:
    """The display and view an `inverse_view` encoding undoes, or None for a color space."""
    return _inverse_parts(name)


REC1886_VIEW = ("Rec.1886 Rec.709 - Display", DEFAULT_VIEW[1])
"""What a Rec.709 clip graded for a gamma 2.4 (BT.1886) monitor is a render of: Resolve's
`Rec.709 Gamma 2.4`. Its own display, so the EXR header names the transfer its pixels are
in (review, 2026-11-25), not `DEFAULT_VIEW`'s gamma 2.2."""

REC709_DISPLAYS = frozenset({DEFAULT_VIEW[0], REC1886_VIEW[0]})
"""The displays a Rec.709 clip's code values are read as a render for (`csv_encoding`)."""

_REC709_NAME = re.compile(r"(?:itu-r\s?)?(?:rec|bt)\.?\s?709(?!\w)", re.IGNORECASE)
_NOT_A_RENDER = re.compile(r"\blin(?:ear)?\b|log|\bhlg\b|\bpq\b|2084|2100", re.IGNORECASE)
_GAMMA_24 = re.compile(r"2\.4|1886")


def is_rec709_name(name: str) -> bool:
    """Whether a name, as a person or Resolve writes it, says Rec.709 display code values:
    it starts `Rec.709`, `Rec709`, `BT.709` or `ITU-R BT.709`, and says neither linear, log
    nor an HDR transfer (HLG, PQ, ST 2084, Rec.2100), any of which is another case."""
    return _REC709_NAME.match(name.strip()) is not None and _NOT_A_RENDER.search(name) is None


def csv_encoding(name: str) -> str:
    """What the metadata CSV's `Input Color Space` is read as, for a clip no AMF grades.

    The name as written, which is a color space the config knows (`Apple Log`), except a
    **Rec.709 clip** (user, 2026-11-25: "a pl element ... already in Rec 709 ... no color
    correction files ... just make an exr sequence that is our standard exr, but from the
    Rec 709 files"). Resolve's names for it, `Rec.709 (Scene)` (INCA6010, 2026-10-12),
    `Rec.709 Gamma 2.4` and the like, are not in the config. It is read as a display's view
    undone: `REC1886_VIEW` for a name that says 2.4 or 1886, `DEFAULT_VIEW` otherwise, the
    way turnover144's display referred chart came in. With no AMF the plate goes out through
    that same view (`clf.shot_color`), so it keeps its code values. A name the config knows
    is never reinterpreted, nor one `is_rec709_name` refuses.
    """
    if config().getColorSpace(" ".join(name.split())) is not None or not is_rec709_name(name):
        return name
    return inverse_view(*(REC1886_VIEW if _GAMMA_24.search(name) else DEFAULT_VIEW))


def is_rec709_render(encoding: str) -> bool:
    """Whether an encoding is a Rec.709 display's view undone: the code values a
    Rec.709 CLF can be applied to (`clf_on_source`)."""
    undone = _inverse_parts(encoding)
    return undone is not None and undone[0] in REC709_DISPLAYS


def resolve_encoding(name: str) -> str:
    """A color space name as the config's canonical one, aliases and casing included.

    Raises `ColorError` for a name the config does not know. The name comes from the
    config itself since 2026-09-28 (`amf.color_space_for`), so this is a check that a
    saved batch still names something the pinned config has, not a lookup of what a
    shooter typed.
    """
    if _inverse_parts(name) is not None:
        check_encoding(name)
        return name
    known = config().getColorSpace(" ".join(name.split()))
    if known is None:
        raise ColorError(f"{name!r} is not a color space the tool knows")
    return str(known.getName())


def to_aces(source_encoding: str) -> ocio.Transform:
    """The source encoding to ACES2065-1: the AMF's input transform, as the config has it."""
    check_encoding(source_encoding)
    inverse = _inverse_parts(source_encoding)
    if inverse is not None:
        display, view = inverse
        return ocio.DisplayViewTransform(
            src=ACES, display=display, view=view, direction=ocio.TRANSFORM_DIR_INVERSE
        )
    return ocio.ColorSpaceTransform(src=source_encoding, dst=ACES)


def input_transform(source_encoding: str) -> ocio.Transform:
    """The source encoding to linear ACEScg in one leg, for a chain with no look in it.

    An aux still, which is delivered ungraded by design, and a clip whose AMF lists no
    look. The same pixels as `to_aces` then `to_plate`, in one transform.
    """
    check_encoding(source_encoding)
    if _inverse_parts(source_encoding) is not None:
        return ocio.GroupTransform([to_aces(source_encoding), to_plate()])
    return ocio.ColorSpaceTransform(src=source_encoding, dst=PLATE_SPACE)


def to_plate() -> ocio.ColorSpaceTransform:
    """ACES2065-1 to linear ACEScg: the leg after the looks, the same for every shot."""
    return ocio.ColorSpaceTransform(src=ACES, dst=PLATE_SPACE)


def look_transform(name: str) -> ocio.LookTransform:
    """A look the config defines, applied in ACES2065-1 and staying there."""
    if config().getLook(name) is None:
        raise ColorError(f"{name!r} is not a look the tool knows")
    return ocio.LookTransform(src=ACES, dst=ACES, looks=name)


def cdl_transform(numbers: tuple[float, ...], working: str) -> ocio.GroupTransform:
    """The AMF's own CDL, applied in `working` (ACEScg in Resolve's export): ACES2065-1 in
    and out like a CLF. Unclamped, because linear values above 1 are picture, not error."""
    slope, offset, power, sat = numbers[0:3], numbers[3:6], numbers[6:9], numbers[9]
    cdl = ocio.CDLTransform(slope=slope, offset=offset, power=power, sat=sat)
    cdl.setStyle(ocio.CDLStyle.CDL_NO_CLAMP)
    return ocio.GroupTransform(
        [
            ocio.ColorSpaceTransform(src=ACES, dst=working),
            cdl,
            ocio.ColorSpaceTransform(src=working, dst=ACES),
        ]
    )


def clf_transform(path: Path) -> ocio.FileTransform:
    """One of the colorist's CLFs, as it is: ACES2065-1 in and out (Resolve's export)."""
    return ocio.FileTransform(src=str(path), interpolation=INTERPOLATION)


_ACES_DESCRIPTOR = re.compile(r"aces\s?2065-1|academy color encoding specification\s*$", re.IGNORECASE)


def clf_on_source(path: Path) -> bool:
    """Whether a CLF is applied to the source's Rec.709 code values rather than in ACES2065-1.

    Read from the ProcessList's `InputDescriptor` and `OutputDescriptor` (user, 2026-11-25:
    a Rec.709 plate still comes with a CLF). Resolve's own say `Academy Color Encoding
    Specification (ACES2065-1)`, and a CLF that states neither is taken to be one of those:
    False. One that says Rec.709 (`is_rec709_name`) both ways is True. Anything else, an
    ACEScct node or a Rec.709 in and ACES out, raises `ColorError`: the tool cannot place it
    in the chain, and applying it in the wrong space is a wrong grade that looks like one.
    """
    try:
        root = ElementTree.parse(path).getroot()
    except (OSError, ElementTree.ParseError) as exc:
        raise ColorError(f"cannot be read: {exc}") from exc
    said = {"InputDescriptor": "", "OutputDescriptor": ""}
    for child in root:
        local = child.tag.rpartition("}")[2]
        if local in said:
            said[local] = " ".join((child.text or "").split())
    domains = {_descriptor_domain(text) for text in said.values() if text}
    if not domains or domains == {"aces"}:
        return False
    if domains == {"rec709"}:
        return True
    shown = " and ".join(f"{key[:-10].lower()} {text!r}" for key, text in said.items() if text)
    raise ColorError(f"states {shown}, which the tool cannot place in the chain")


def _descriptor_domain(text: str) -> str | None:
    """`aces` for ACES2065-1, `rec709` for Rec.709 code values, None for anything else."""
    if re.search(r"acesc[ctg]", text, re.IGNORECASE) is None and _ACES_DESCRIPTOR.search(text):
        return "aces"
    return "rec709" if is_rec709_name(text) else None


def processor(*transforms: ocio.Transform) -> ocio.CPUProcessor:
    """One CPU processor for the whole chain, as a single `GroupTransform`.

    A group rather than a transform applied per stage: OCIO optimises across the group,
    and a stage applied on its own would round trip through float for nothing.
    """
    group = ocio.GroupTransform()
    for transform in transforms:
        group.appendTransform(transform)
    return config().getProcessor(group).getDefaultCPUProcessor()


def apply(pixels: npt.NDArray[np.float32], cpu: ocio.CPUProcessor) -> None:
    """Transform one `(h, w, 3)` float32 RGB frame in place.

    In place because a 4k float32 frame is 95 MB and the plate branch holds one at a
    time by design. The shape, the dtype and the contiguity are all what
    `ffmpeg.decode_frames` yields; anything else is a caller error rather than
    something to quietly copy around, because a silent copy would transform a frame
    the caller then throws away.
    """
    if pixels.ndim != 3 or pixels.shape[2] != 3:
        raise ColorError(f"expected an (h, w, 3) RGB image, got shape {pixels.shape}")
    if pixels.dtype != np.float32:
        raise ColorError(f"expected float32 pixels, got {pixels.dtype}")
    if not pixels.flags["C_CONTIGUOUS"]:
        raise ColorError("expected a C contiguous array; OCIO reads the buffer directly")
    height, width, _ = pixels.shape
    cpu.apply(ocio.PackedImageDesc(pixels, width, height, ocio.CHANNEL_ORDERING_RGB))


LUT_SIZE = 33
"""Samples per axis in the baked cube. 33 is what Resolve and Nuke default to.

The cube is written per shot and read once by ffmpeg, so the cost of a larger one is a
megabyte of text nobody keeps, and the cost of a smaller one is banding in a gradient
that only shows up on the delivered reference.
"""


def output_transform(display: str, view: str) -> ocio.DisplayViewTransform:
    """Linear ACEScg to the display and view the clip's AMF names: the chain's tail.

    From the AMF since 2026-09-28 (user), so a deliverable is seen the way the color
    session was; turnover097's AMFs name Gamma 2.2 Rec.709 through the ACES 2.0 SDR
    100 nit rendering. The plates go through it too since 2026-11-06 (user).
    """
    return ocio.DisplayViewTransform(src=PLATE_SPACE, display=display, view=view)


DISPLAY_GAMMA = 2.2
"""The transfer of `DEFAULT_VIEW`'s display, the one every AMF so far names."""

LIFTED_GAMMA = 2.35
"""What a graded picture is re-encoded for after its output transform (user, 2026-12-01: "a
gamma just .15 over 2.2"). Measured 2026-11-12: the plain 2.2 output sat 5/255 darker than
Ben's Resolve export, and `Test_Media/gamma_test/INCA3001_pl02_1090_gamma2p35.exr`, the 2.2
output raised to 2.2/2.35, closed that to 2.6/255."""


def gamma_lift() -> ocio.ExponentTransform:
    """Display code values for gamma `DISPLAY_GAMMA` re-encoded for `LIFTED_GAMMA`:
    `v ** (2.2 / 2.35)`, which raises every level between black and white. Negative values
    clamp to 0, OCIO's default for an exponent."""
    power = DISPLAY_GAMMA / LIFTED_GAMMA
    return ocio.ExponentTransform(value=[power, power, power, 1.0])


HDRI_RENDER_ENCODING = "Linear Rec.709 (sRGB)"
"""What Ben renders an HDRI's timeline event in: sRGB Linear (user, 2026-10-07). The
pre-render is not on the timeline, so no AMF or CSV row names it."""


def is_scene_linear(name: str) -> bool:
    """Whether a source encoding is scene linear, by the config's own `encoding` attribute:
    ACES2065-1, ACEScg, Linear Rec.709 and the rest. Such a source reaches its reference's
    cube through `shaper_lut`, as a pre-render does (review, 2026-11-08). False for a name
    the config does not know, and for a display referred render's inverse view."""
    if _inverse_parts(name) is not None:
        return False
    known = config().getColorSpace(" ".join(name.split()))
    return known is not None and known.getEncoding() == "scene-linear"


SHAPER_GAMMA = 2.4
"""A linear source reaches the cube through `x ** (1 / SHAPER_GAMMA)`, so the cube's
samples crowd into the shadows where linear values do."""

SHAPER_SIZE = 4096


def shaper_lut(destination: Path, size: int = SHAPER_SIZE) -> Path:
    """The 1D `.cube` a linear source goes through before its view cube (`view_lut` with
    `shaped`): a 33 point cube spread evenly over linear 0..1 puts one sample in the
    darkest 3%, which bands every shadow."""
    axis = np.linspace(0.0, 1.0, size, dtype=np.float64) ** (1.0 / SHAPER_GAMMA)
    lines = [f"LUT_1D_SIZE {size}"] + [f"{v:.6f} {v:.6f} {v:.6f}" for v in axis]
    return _write_lut(destination, lines)


def view_lut(
    destination: Path, *transforms: ocio.Transform, size: int = LUT_SIZE, shaped: bool = False
) -> Path:
    """Bake a chain into one Resolve `.cube`. COLOR_AND_FORMAT section 1.

    **This is how an OCIO transform reaches ffmpeg**, which has no OCIO filter and does
    have `lut3d`. It is what keeps a reference encode a single pass with no frames pulled
    through Python, and it is only ever the view branch: a 3D LUT needs a bounded input
    domain, which the log encoding gives and scene linear does not.

    No shaper for a log source, because the domain is already log: the input runs 0..1 across the
    source encoding and the samples land where the code values are, which is the whole
    reason the view branch stays in log until the output transform.

    `shaped` is for a scene linear source (`is_scene_linear`), an HDRI's pre-render or a CG
    plate in ACEScg: its cube is sampled in the domain `shaper_lut` leaves it in, and applied
    after that shaper. The shaper's domain ends at linear 1.0, so a highlight above that is
    clipped in the reference, as it is on the stringout; the plate keeps it.

    Written to a temporary name in the same folder and renamed, so a cancelled bake
    cannot leave a short file that ffmpeg would read as a LUT.
    """
    grid = _identity_grid(size)
    if shaped:
        grid = np.ascontiguousarray(grid**SHAPER_GAMMA, dtype=np.float32)
    apply(grid, processor(*transforms))
    lines = [f"LUT_3D_SIZE {size}"]
    lines += [f"{r:.6f} {g:.6f} {b:.6f}" for r, g, b in grid[0]]
    return _write_lut(destination, lines)


BAKED_LUT_SIZE = 65
"""Samples per axis when a stringout picture's chain is baked (`baked_processor`).
Measured on turnover135's plates against the exact chain (2026-10-08): 65 is off by
0.06/255 on average and 1.4/255 at worst, below what the stringout's 8 bit H.264 keeps;
33 was 4.2/255 at worst, and 97 bought nothing over 65 for four times the bake."""

BAKED_SHAPER_SPACE = "ACEScct"
"""Where a baked chain is sampled: ACES's own log space, which spreads scene linear from
below zero to about 222 across 0..1, so a cube sampled in it keeps the highlights the
ACES 2.0 output transform rolls off, and puts its samples where the shadows need them."""


def baked_processor(
    source: str, *transforms: ocio.Transform, size: int = BAKED_LUT_SIZE
) -> ocio.CPUProcessor:
    """`transforms` from `source`, baked into one 3D LUT sampled in ACEScct.

    For the stringout's pictures, where the exact chain is too slow: ACES 2.0's output
    transform cost 838 ms an HD frame on CPU, nearly all of a stringout's time, and the
    baked chain costs about 27 ms (2026-10-08). The delivered references are baked the
    same way, in their own log encoding (`view_lut`). Never for the plates themselves,
    which stay exact.
    """
    grid = _identity_grid(size)
    apply(grid, processor(ocio.ColorSpaceTransform(src=BAKED_SHAPER_SPACE, dst=source), *transforms))
    lut = ocio.Lut3DTransform()
    lut.setGridSize(size)
    lut.setInterpolation(INTERPOLATION)
    # The grid is red fastest, as a .cube is; OCIO's array is blue fastest.
    lut.setData(np.ascontiguousarray(grid[0].reshape(size, size, size, 3).transpose(2, 1, 0, 3)).ravel())
    group = ocio.GroupTransform([ocio.ColorSpaceTransform(src=source, dst=BAKED_SHAPER_SPACE), lut])
    return _uncached_config().getProcessor(group).getDefaultCPUProcessor()


@lru_cache(maxsize=1)
def _uncached_config() -> ocio.Config:
    """The pinned config again, with OCIO's processor cache off, for baked LUTs alone.

    OCIO's cache does not tell two in-memory LUTs apart by their data: a second chain baked
    in one process got the first one's processor back (2026-10-08, a graded still came
    out as the plain plate before it). Every other processor keeps the cache.
    """
    uncached = ocio.Config.CreateFromBuiltinConfig(BUILTIN_CONFIG)
    uncached.setProcessorCacheFlags(ocio.PROCESSOR_CACHE_OFF)
    return uncached


def _write_lut(destination: Path, lines: list[str]) -> Path:
    temp = destination.with_name(f".{destination.name}.part")
    temp.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    atomic.replace(temp, destination)
    return destination


def _identity_grid(size: int) -> npt.NDArray[np.float32]:
    """The cube's sample points as one `(1, size ** 3, 3)` frame, red varying fastest.

    Red fastest is the `.cube` format's own ordering, so the array is written out in
    the order it is sampled in. One frame shaped row rather than a real image because
    `apply` transforms a frame, and the LUT is a frame of every color that matters.
    """
    axis = np.linspace(0.0, 1.0, size, dtype=np.float32)
    grid = np.empty((1, size**3, 3), dtype=np.float32)
    grid[0, :, 0] = np.tile(axis, size * size)
    grid[0, :, 1] = np.tile(np.repeat(axis, size), size)
    grid[0, :, 2] = np.repeat(axis, size * size)
    return grid
