"""What a clip's grade does, and what a delivered frame looks like, in numbers and in words.

ASSISTANT_PLAN 6.8 (user, 2026-12-03): "provide as much data as possible about the clips
before and after an export ... and provide Ask with all the data to help work with ben".
Nothing here is a check. It has no rule ID and holds nothing back; it is read by Ask and by
the `Color` column of the qc ingest log (Q11, user, 2026-12-04).

**Measured in ACEScct.** In a log encoding a colorist's grade is, to a first approximation,
a slope and an offset per channel, so a line through the gray steps reads as contrast (the
slope), brightness (the offset at 18% gray) and warm or cool (red against blue there). That
is how turnover170 was taken apart by hand on 2026-12-03, and this is the same measurement.

Two places measure it, and both answer with a `models.ColorEffect`:

- `grade_effect`, at scan: gray steps run through the clip's looks. No media is read, so it
  costs milliseconds, and it is exact: the render applies the same files the same way.
- `frame_effect`, on demand: how one picture differs from the same picture ungraded or graded
  another way, fitted over its pixels. For `inspect_frame`, which has Resolve's frame.

`picture_facts`, in the render worker, describes the first delivered frame of a plate.

**Not measured, because it did not hold up** (turnover150 and turnover170, 2026-12-04):
saturation. Measured on gray-plus-color patches and on the frame, the two agreed on which way
and not on how much (C2103 x1.76 against x1.34), so neither is said.
"""

from __future__ import annotations

import logging
import math
import re
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

import numpy as np
import numpy.typing as npt
import PyOpenColorIO as ocio

from proingest.core import color
from proingest.core.clf import ClfError, ShotColor
from proingest.core.models import ColorEffect, GradeLook, PictureFacts

log = logging.getLogger(__name__)

LOG_SPACE = "ACEScct"
"""Where a grade is measured: the log encoding Resolve's ACES grading happens in."""

STOPS_PER_UNIT = 17.52
"""ACEScct's log segment is `(log2(x) + 9.72) / 17.52`, so one ACEScct unit is 17.52 stops."""

MID_GRAY = (math.log2(0.18) + 9.72) / STOPS_PER_UNIT
"""18% gray in ACEScct, about 0.4136: where brightness and warmth are read."""

GRAY_STOPS = (-3, -2, -1, 0, 1, 2, 3)
"""The gray steps, in stops from 18% gray: a dark shadow to a bright highlight, all on
ACEScct's log segment, where the slope is the grade's contrast. The first four are the
shadows' slope, the last four the highlights'."""

FIT_RANGE = (0.1, 0.7)
"""The ungraded ACEScct values a frame's pixels are fitted over: deep shadow to highlight,
away from the toe and from clipping, as the turnover170 measurement was (2026-12-03)."""

FIT_MIN_PIXELS = 200
FIT_MIN_SPREAD = 0.03
"""A frame is fitted only with this many pixels in `FIT_RANGE`, spread at least this much
in ACEScct: a flat frame has no slope to measure."""

NEAR_GRAY = 0.05
"""A pixel whose channels are this close in ACEScct is near gray. Warm or cool is read on
those only: on a colorful frame a change in saturation moves each channel's fit, and reads
as a cast the grade does not have (C2103, neutral on gray, read slightly warm on its frame)."""

SAMPLE_WIDTH = 480
"""About how wide the downsampled copy of a frame is: enough pixels for the fit and the
levels, and a 4K frame's copy is then a few megabytes."""

LUMA = (0.2126, 0.7152, 0.0722)
"""Rec.709 luma weights, for the delivered frame's levels."""

BLACK = 0.5 / 255
WHITE = 254.5 / 255
"""What counts as clipped in a delivered frame: what an 8-bit view shows as 0 or 255."""

SHIFT_STEPS = (0.15, 0.3, 0.75)
"""Where a warm, cool, green or magenta shift, in stops, becomes slight, plain and much.
Assumed (OQ-122): under 0.15 a frame's own measurement wanders (C2103, a neutral grade,
read 0.11 warm on its frame)."""

CONTRAST_STEP = 3
SHADOWS_APART = 5
"""Contrast changes under 3% are "unchanged"; shadows and highlights are told apart when
their changes differ by 5 points or more. Assumed (OQ-122)."""

BRIGHTNESS_STEP = 0.1
"""Stops under which a brightness change is not mentioned. Assumed (OQ-122)."""

_EFFECT_ERRORS = (ocio.Exception, ocio.ExceptionMissingFile, ClfError, color.ColorError, OSError, ValueError)
"""What building a chain can raise for a clip whose grade cannot be read. A fact that cannot
be measured is left out rather than stopping a scan or a render."""


def grade_effect(shot: ShotColor) -> ColorEffect | None:
    """What the clip's grade does to gray: None when it has no grade, or no source
    encoding, or a grade file that cannot be read (scan reports those)."""
    graded = _graded_looks(shot.looks)
    if not graded or shot.source_encoding is None:
        return None
    grays = np.asarray([[[MID_GRAY + stops / STOPS_PER_UNIT] * 3 for stops in GRAY_STOPS]], dtype=np.float32)
    try:
        before = _run(grays, _patch_chain(shot, ()))[0].astype(np.float64)
        after = _run(grays, _patch_chain(shot, graded))[0].astype(np.float64)
    except _EFFECT_ERRORS as exc:
        log.info("the grade's effect is not measured: %s", exc)
        return None
    x, y = before.mean(axis=1), after.mean(axis=1)
    mid = GRAY_STOPS.index(0)
    red, green, blue = (after[mid] - before[mid]) * STOPS_PER_UNIT
    return ColorEffect(
        contrast=_slope(x, y),
        brightness=float(red + green + blue) / 3,
        warmth=float(red - blue),
        tint=float(green - (red + blue) / 2),
        shadows=_slope(x[: mid + 1], y[: mid + 1]),
        highlights=_slope(x[mid:], y[mid:]),
    )


def frame_effect(before: npt.NDArray[np.float32], after: npt.NDArray[np.float32]) -> ColorEffect | None:
    """How `after` differs from `before`: the same picture, both in ACEScct, any shape
    ending in RGB. None for a frame too flat to fit or with too little gray in it.

    Contrast and brightness from a line through the channels' mean, so a change in color
    does not read as one in contrast; warm or cool from the near gray pixels (`NEAR_GRAY`).
    """
    x = before.reshape(-1, 3).astype(np.float64)
    y = after.reshape(-1, 3).astype(np.float64)
    keep = np.all(np.isfinite(x), axis=1) & np.all(np.isfinite(y), axis=1)
    x_mean, y_mean = x.mean(axis=1), y.mean(axis=1)
    keep &= (x_mean > FIT_RANGE[0]) & (x_mean < FIT_RANGE[1])
    if keep.sum() < FIT_MIN_PIXELS or x_mean[keep].std() < FIT_MIN_SPREAD:
        return None
    slope, offset = np.polyfit(x_mean[keep], y_mean[keep], 1)
    gray = keep & (np.ptp(x, axis=1) < NEAR_GRAY)
    if gray.sum() < FIT_MIN_PIXELS:
        return None
    red, green, blue = np.median(y[gray] - x[gray], axis=0) - np.median(y_mean[gray] - x_mean[gray])
    return ColorEffect(
        contrast=float(slope),
        brightness=float(slope * MID_GRAY + offset - MID_GRAY) * STOPS_PER_UNIT,
        warmth=float(red - blue) * STOPS_PER_UNIT,
        tint=float(green - (red + blue) / 2) * STOPS_PER_UNIT,
    )


def sample(pixels: npt.NDArray[np.float32]) -> npt.NDArray[np.float32]:
    """A small copy of a frame's RGB, every n-th pixel: a 4K frame's is a few megabytes."""
    step = max(1, pixels.shape[1] // SAMPLE_WIDTH)
    return np.ascontiguousarray(pixels[::step, ::step, :3], dtype=np.float32)


def picture_facts(frame: int, delivered: npt.NDArray[np.float32]) -> PictureFacts:
    """A delivered frame described: `delivered` is a `sample` of its display code values."""
    rgb = delivered.reshape(-1, 3).astype(np.float64)
    luma = rgb @ np.asarray(LUMA)
    low, mid, high = (float(value) for value in np.quantile(luma, (0.1, 0.5, 0.9)))
    return PictureFacts(
        frame=frame,
        levels=(low, mid, high),
        warmth=float(rgb[:, 0].mean() - rgb[:, 2].mean()),
        clipped_dark=float(np.mean(np.all(rgb <= BLACK, axis=1))),
        clipped_bright=float(np.mean(np.any(rgb >= WHITE, axis=1))),
    )


def effect_words(effect: ColorEffect) -> str:
    """The effect as a person says it: "raises contrast about 19%, about 0.7 stops brighter,
    much cooler"."""
    said = [_contrast_words(effect)]
    if abs(effect.brightness) >= BRIGHTNESS_STEP:
        which = "brighter" if effect.brightness > 0 else "darker"
        said.append(f"about {abs(effect.brightness):.1f} stops {which}")
    said.append(_shift(effect.warmth, "warmer", "cooler"))
    said.append(_shift(effect.tint, "greener", "more magenta"))
    return ", ".join(word for word in said if word) or "changes the picture very little"


def comparison_words(effect: ColorEffect, against: str) -> str:
    """How one frame differs from another, said of the first: "has about 25% less contrast
    and is about 0.4 stops darker than ProIngest's". `effect` is `frame_effect(theirs, this)`."""
    said = []
    contrast = _percent(effect.contrast)
    if abs(contrast) >= CONTRAST_STEP:
        said.append(f"has about {abs(contrast)}% {'more' if contrast > 0 else 'less'} contrast")
    if abs(effect.brightness) >= BRIGHTNESS_STEP:
        which = "brighter" if effect.brightness > 0 else "darker"
        said.append(f"is about {abs(effect.brightness):.1f} stops {which}")
    for amount, more, less in ((effect.warmth, "warmer", "cooler"), (effect.tint, "greener", "more magenta")):
        word = _shift(amount, more, less)
        if word:
            said.append(f"is {word}")
    if not said:
        return f"looks the same as {against}"
    joined = said[0] if len(said) == 1 else ", ".join(said[:-1]) + " and " + said[-1]
    return f"{joined} than {against}"


def display_to_log(pixels: npt.NDArray[np.float32], shot: ShotColor) -> npt.NDArray[np.float32]:
    """Delivered display code values back to ACEScct, through the AMF's view undone (and
    the gamma lift, for a graded clip that had it): where two frames' grades compare."""
    if shot.display is None or shot.view is None:
        raise ClfError("no output transform to undo")
    chain: list[ocio.Transform] = []
    if shot.lifted():
        lift = color.gamma_lift()
        lift.setDirection(ocio.TRANSFORM_DIR_INVERSE)
        chain.append(lift)
    chain.append(
        ocio.DisplayViewTransform(
            src=LOG_SPACE, display=shot.display, view=shot.view, direction=ocio.TRANSFORM_DIR_INVERSE
        )
    )
    return _run(pixels, chain)


def source_to_log(pixels: npt.NDArray[np.float32], shot: ShotColor, graded: bool) -> npt.NDArray[np.float32]:
    """Source pixels to ACEScct, with the clip's grade or without it (the gamut compression
    stays either way, so the difference is the grade alone)."""
    looks = shot.looks if graded else tuple(look for look in shot.looks if look.kind == "look")
    to_log = ocio.ColorSpaceTransform(src=color.PLATE_SPACE, dst=LOG_SPACE)
    return _run(pixels, [*replace(shot, looks=looks).plate_transforms(), to_log])


def picture_words(facts: PictureFacts) -> str:
    """A delivered frame in one line: its levels, its color, what is clipped."""
    low, mid, high = (round(value * 100) for value in facts.levels)
    said = [
        f"frame {facts.frame} as delivered: darkest tenth below {low}% of white, middle {mid}%, "
        f"brightest tenth above {high}%"
    ]
    warmth = round(facts.warmth * 255)
    if abs(warmth) >= 2:
        more, less = ("red", "blue") if warmth > 0 else ("blue", "red")
        said.append(f"{'warm' if warmth > 0 else 'cool'} overall ({more} {abs(warmth)}/255 over {less})")
    for share, where in ((facts.clipped_dark, "black"), (facts.clipped_bright, "white")):
        if share >= 0.001:
            said.append(f"{share * 100:.1f}% clipped to {where}")
    return "; ".join(said)


_NODE = re.compile(r"CorrectorNode_(\d+)", re.IGNORECASE)


def grade_shape(looks: Sequence[GradeLook]) -> str:
    """What the grade is made of: "2 CLF nodes (3 and 4)", "the AMF's CDL", "no grade"."""
    clfs = [look for look in looks if look.kind == "clf"]
    if clfs:
        numbers = [match.group(1) for look in clfs if (match := _NODE.search(Path(look.name).name))]
        said = f"{len(clfs)} CLF node{'s' if len(clfs) != 1 else ''}"
        if len(numbers) > 1 and len(numbers) == len(clfs):
            said += f" ({', '.join(numbers[:-1])} and {numbers[-1]})"
        elif len(numbers) == len(clfs):
            said += f" ({numbers[0]})"
        return said
    if any(look.kind == "cdl" for look in looks):
        return "the AMF's CDL"
    return "no grade"


def _graded_looks(looks: Sequence[GradeLook]) -> tuple[GradeLook, ...]:
    """The colorist's grade: the CLFs and the CDL, not the config's gamut compression."""
    return tuple(look for look in looks if look.kind in ("clf", "cdl"))


def _contrast_words(effect: ColorEffect) -> str:
    """Contrast in words, split into shadows and highlights when the grade is a curve."""
    if effect.shadows is not None and effect.highlights is not None:
        shadows, highlights = _percent(effect.shadows), _percent(effect.highlights)
        if abs(shadows - highlights) >= SHADOWS_APART:
            return f"contrast {_change(shadows)} in the shadows and {_change(highlights)} in the highlights"
    contrast = _percent(effect.contrast)
    if abs(contrast) < CONTRAST_STEP:
        return ""
    return f"{'raises' if contrast > 0 else 'lowers'} contrast about {abs(contrast)}%"


def _percent(slope: float) -> int:
    return round((slope - 1) * 100)


def _change(percent: int) -> str:
    if abs(percent) < CONTRAST_STEP:
        return "unchanged"
    return f"{'up' if percent > 0 else 'down'} about {abs(percent)}%"


def _shift(amount: float, more: str, less: str) -> str:
    """Stops of a color shift in words: none, slightly, plain and much (`SHIFT_STEPS`)."""
    size = abs(amount)
    if size < SHIFT_STEPS[0]:
        return ""
    word = more if amount > 0 else less
    if size < SHIFT_STEPS[1]:
        return f"slightly {word}"
    return word if size < SHIFT_STEPS[2] else f"much {word}"


def _slope(x: npt.NDArray[np.float64], y: npt.NDArray[np.float64]) -> float:
    return float(np.polyfit(x, y, 1)[0])


def _patch_chain(shot: ShotColor, looks: tuple[GradeLook, ...]) -> list[ocio.Transform]:
    """ACEScct patches through `looks` and back to ACEScct.

    A CLF made for Rec.709 code values (`GradeLook.on_source`) needs the source's own
    pixels, so the patches go back to the source's encoding first; otherwise they enter
    as ACEScct, which needs no inverse and clips nothing.
    """
    to_log = ocio.ColorSpaceTransform(src=color.PLATE_SPACE, dst=LOG_SPACE)
    if not any(look.on_source for look in looks):
        return [*replace(shot, source_encoding=LOG_SPACE, looks=looks).plate_transforms(), to_log]
    assert shot.source_encoding is not None
    back = ocio.GroupTransform([color.to_aces(shot.source_encoding)])
    back.setDirection(ocio.TRANSFORM_DIR_INVERSE)
    into_aces = ocio.ColorSpaceTransform(src=LOG_SPACE, dst=color.ACES)
    return [into_aces, back, *replace(shot, looks=looks).plate_transforms(), to_log]


def _run(pixels: npt.NDArray[np.float32], chain: list[ocio.Transform]) -> npt.NDArray[np.float32]:
    """A copy of `pixels` through `chain`: `color.apply` works in place."""
    out = np.array(pixels, dtype=np.float32, order="C", copy=True)
    color.apply(out, color.processor(*chain))
    return out
