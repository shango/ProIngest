"""What a grade does, and what a delivered frame looks like (ASSISTANT_PLAN 6.8).

Synthetic grades with a known answer: a CLF gain, which in ACEScct is pure brightness, and a
CDL in ACEScct, which is a slope and an offset per channel there. The real-media check
(turnover170's C2153, turnover150's C2103) is recorded in ASSISTANT_TASKS 11.2.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from proingest.core import clf, color, colorfacts
from proingest.core.colorfacts import MID_GRAY, STOPS_PER_UNIT
from proingest.core.models import ColorEffect, Deliverable, Grade, GradeLook, PictureFacts
from tests.fixtures import color as color_fixtures

GAMUT = GradeLook("look", "ACES 1.3 Reference Gamut Compression")


def shot(*looks: GradeLook, source: str | None = "ACEScct") -> clf.ShotColor:
    return clf.ShotColor(
        source_encoding=source,
        looks=(GAMUT, *looks),
        display=color.DEFAULT_VIEW[0],
        view=color.DEFAULT_VIEW[1],
    )


def cdl(slope: tuple[float, float, float], offset: tuple[float, float, float]) -> GradeLook:
    """A CDL in ACEScct: there it is exactly a slope and an offset per channel."""
    return GradeLook("cdl", "ACEScct", cdl=(*slope, *offset, 1.0, 1.0, 1.0, 1.0))


def pivot(slope: float) -> float:
    """The offset that keeps 18% gray where it is under `slope`."""
    return MID_GRAY * (1 - slope)


class TestGradeEffect:
    def test_an_identity_clf_does_nothing(self, tmp_path: Path) -> None:
        clf_path = color_fixtures.make_clf(tmp_path / "C_ClipGraph_CorrectorNode_1.clf", gain=1.0)
        effect = colorfacts.grade_effect(shot(GradeLook("clf", str(clf_path))))
        assert effect is not None
        assert effect.contrast == pytest.approx(1, abs=1e-3)
        assert effect.brightness == pytest.approx(0, abs=1e-3)
        assert effect.warmth == pytest.approx(0, abs=1e-3)
        assert colorfacts.effect_words(effect) == "changes the picture very little"

    def test_a_linear_gain_is_brightness_in_stops(self, tmp_path: Path) -> None:
        clf_path = color_fixtures.make_clf(tmp_path / "n.clf", gain=2.0)
        effect = colorfacts.grade_effect(shot(GradeLook("clf", str(clf_path))))
        assert effect is not None
        assert effect.brightness == pytest.approx(1, abs=0.01)
        assert effect.contrast == pytest.approx(1, abs=0.01)
        assert colorfacts.effect_words(effect) == "about 1.0 stops brighter"

    def test_a_slope_in_acescct_is_contrast(self) -> None:
        effect = colorfacts.grade_effect(shot(cdl((1.2,) * 3, (pivot(1.2),) * 3)))
        assert effect is not None
        assert effect.contrast == pytest.approx(1.2, abs=0.005)
        assert effect.shadows == pytest.approx(1.2, abs=0.005)
        assert effect.highlights == pytest.approx(1.2, abs=0.005)
        assert effect.brightness == pytest.approx(0, abs=0.01)
        assert colorfacts.effect_words(effect) == "raises contrast about 20%"

    def test_red_up_and_blue_down_is_warmer(self) -> None:
        shift = 0.5 / STOPS_PER_UNIT
        effect = colorfacts.grade_effect(shot(cdl((1.0,) * 3, (shift, 0.0, -shift))))
        assert effect is not None
        assert effect.warmth == pytest.approx(1.0, abs=0.01)
        assert effect.tint == pytest.approx(0, abs=0.01)
        assert colorfacts.effect_words(effect) == "much warmer"

    def test_on_source_clf_is_measured_through_the_source(self, tmp_path: Path) -> None:
        """A Rec.709 CLF works on code values, so the gray steps go there first."""
        clf_path = color_fixtures.make_clf(tmp_path / "n.clf", gain=1.0, descriptor="Rec.709")
        looks = GradeLook("clf", str(clf_path), on_source=True)
        effect = colorfacts.grade_effect(shot(looks, source=color.inverse_view(*color.DEFAULT_VIEW)))
        assert effect is not None
        assert effect.contrast == pytest.approx(1, abs=1e-3)
        assert effect.brightness == pytest.approx(0, abs=1e-3)

    def test_no_grade_no_encoding_or_an_unreadable_clf_is_none(self, tmp_path: Path) -> None:
        assert colorfacts.grade_effect(shot()) is None
        assert colorfacts.grade_effect(shot(cdl((1.2,) * 3, (0.0,) * 3), source=None)) is None
        assert colorfacts.grade_effect(shot(GradeLook("clf", str(tmp_path / "missing.clf")))) is None


class TestWords:
    def test_a_curve_says_shadows_and_highlights(self) -> None:
        effect = ColorEffect(contrast=1.08, brightness=-1.8, warmth=0, tint=0, shadows=1.0, highlights=1.19)
        assert colorfacts.effect_words(effect) == (
            "contrast unchanged in the shadows and up about 19% in the highlights, about 1.8 stops darker"
        )

    @pytest.mark.parametrize(
        ("warmth", "said"),
        [(0.1, ""), (-0.2, "slightly cooler"), (0.5, "warmer"), (-1.0, "much cooler")],
    )
    def test_warm_and_cool_have_sizes(self, warmth: float, said: str) -> None:
        words = colorfacts.effect_words(ColorEffect(contrast=1, brightness=0, warmth=warmth, tint=0))
        assert words == (said or "changes the picture very little")

    def test_a_grade_s_shape(self) -> None:
        nodes = [GradeLook("clf", f"/t/C2153_1_ClipGraph_CorrectorNode_{n}.clf") for n in (3, 4)]
        assert colorfacts.grade_shape([GAMUT, *nodes]) == "2 CLF nodes (3 and 4)"
        assert colorfacts.grade_shape([GAMUT, nodes[0]]) == "1 CLF node (3)"
        assert colorfacts.grade_shape([GradeLook("clf", "/t/other.clf")]) == "1 CLF node"
        assert colorfacts.grade_shape([GAMUT, cdl((1,) * 3, (0,) * 3)]) == "the AMF's CDL"
        assert colorfacts.grade_shape([GAMUT]) == "no grade"


def frame_pair(slope: float, warmth: float) -> tuple[np.ndarray, np.ndarray]:
    """A frame in ACEScct, half near gray and half colored, and the same graded."""
    rng = np.random.default_rng(1)
    level = rng.uniform(0.2, 0.6, size=(64, 64, 1))
    color_offset = rng.uniform(-0.1, 0.1, size=(64, 64, 3))
    color_offset[:32] *= 0.1
    before = (level + color_offset).astype(np.float32)
    cast = np.asarray([warmth / 2, 0.0, -warmth / 2]) / STOPS_PER_UNIT
    after = (MID_GRAY + slope * (before - MID_GRAY) + cast).astype(np.float32)
    return before, after


class TestFrameEffect:
    def test_contrast_and_a_cast_are_read_off_the_pixels(self) -> None:
        effect = colorfacts.frame_effect(*frame_pair(0.75, -0.6))
        assert effect is not None
        assert effect.contrast == pytest.approx(0.75, abs=0.01)
        assert effect.warmth == pytest.approx(-0.6, abs=0.05)
        assert effect.shadows is None
        assert colorfacts.effect_words(effect) == "lowers contrast about 25%, cooler"

    def test_a_flat_frame_cannot_be_measured(self) -> None:
        flat = np.full((64, 64, 3), MID_GRAY, dtype=np.float32)
        assert colorfacts.frame_effect(flat, flat) is None


class TestPictureFacts:
    def test_levels_color_and_clipping(self) -> None:
        frame = np.zeros((10, 10, 3), dtype=np.float32)
        frame[:, :, :] = np.linspace(0, 1, 10, dtype=np.float32)[:, None, None]
        frame[5:, :, 0] += 0.02
        facts = colorfacts.picture_facts(1001, frame)
        assert facts.frame == 1001
        assert facts.levels[1] == pytest.approx(0.5, abs=0.06)
        assert facts.clipped_dark == pytest.approx(0.1)
        assert facts.clipped_bright == pytest.approx(0.1)
        assert facts.warmth == pytest.approx(0.01)
        words = colorfacts.picture_words(facts)
        assert words.startswith("frame 1001 as delivered: darkest tenth below")
        assert "warm overall (red 3/255 over blue)" in words
        assert "10.0% clipped to black" in words

    def test_sample_takes_every_nth_pixel_as_a_copy(self) -> None:
        frame = np.ones((2160, 3840, 4), dtype=np.float32)
        small = colorfacts.sample(frame)
        assert small.shape == (270, 480, 3)
        small[:] = 0
        assert frame.min() == 1


class TestStored:
    def test_a_grade_carries_its_effect_and_an_older_one_has_none(self) -> None:
        effect = ColorEffect(
            contrast=1.19, brightness=0.77, warmth=-1.05, tint=-0.35, shadows=1.2, highlights=1.15
        )
        grade = Grade(amf=Path("/a.amf"), effect=effect)
        assert Grade.from_dict(grade.to_dict()) == grade
        older = Grade(amf=Path("/a.amf")).to_dict()
        assert "effect" not in older
        assert Grade.from_dict(older).effect is None

    def test_a_deliverable_carries_its_picture(self) -> None:
        picture = PictureFacts(
            frame=1001, levels=(0.11, 0.61, 0.92), warmth=0.09, clipped_dark=0, clipped_bright=0.001
        )
        made = Deliverable(kind="raw_dir", name="n", path=Path("/n"), version=1, picture=picture)
        assert Deliverable.from_dict(made.to_dict()) == made
        assert "picture" not in Deliverable(kind="raw_dir", name="n", path=Path("/n"), version=1).to_dict()
