"""The final EDL, which is the cut, and a shot's color chain from its AMF.

COLOR_AND_FORMAT section 1. Two failures are what these tests exist for and neither
looks like a failure: a row conformed from a neighbour's event delivers the wrong
frames, and a chain with a look in the wrong place delivers the wrong grade under the
right filename. So the matching tests mostly ask what does **not** match, and the chain
tests ask what a written CLF actually does to a pixel rather than what it is called.
"""

from __future__ import annotations

import pickle
from dataclasses import replace
from pathlib import Path

import numpy as np
import PyOpenColorIO as ocio
import pytest

from proingest.core import clf, color
from proingest.core.models import (
    FrameRate,
    Grade,
    GradeLook,
    InOut,
    MediaInfo,
    ShotRow,
    SourceEncodingOrigin,
)
from tests.fixtures import color as color_fixtures
from tests.fixtures.names import identity_of

RATE_24 = FrameRate(24)

ACESCCT_MID_GREY = 0.413588
"""The ACEScct encoding of 0.18 scene linear, as `tests/test_color.py` derives it."""

UNGRADED = color_fixtures.UNGRADED
"""A clip whose AMF names ACEScct and no look, viewed on sRGB.

ACEScct keeps the numeric anchors here where they were before the AMF (2026-09-28).
"""

GAMUT_COMPRESS = GradeLook("look", "ACES 1.3 Reference Gamut Compression")


def doubled(tmp_path: Path) -> GradeLook:
    """A CLF that doubles scene linear, ACES2065-1 in and out."""
    return GradeLook("clf", str(color_fixtures.make_clf(tmp_path / "node_1.clf", gain=2.0)))


FINAL_EDL = """TITLE: MELT_FINAL_v03
FCM: NON-DROP FRAME

001  MELT0001 V     C        01:00:00:08 01:00:09:08 01:00:00:00 01:00:09:00
* FROM CLIP NAME: MELT0001_pl01.mov
*ASC_SOP (1.020000 0.990000 1.010000)(0.001000 -0.002000 0.000000)(0.980000 1.000000 1.020000)
*ASC_SAT 1.050000

002  MELT0002 V     C        02:00:00:00 02:00:04:00 01:00:09:00 01:00:13:00
* FROM CLIP NAME: MELT0002_pl01.mov
*ASC_SOP (1.000000 1.000000 1.000000)(0.000000 0.000000 0.000000)(1.000000 1.000000 1.000000)
*ASC_SAT 1.000000
"""


def edl(tmp_path: Path, text: str = FINAL_EDL) -> Path:
    path = tmp_path / "MELT_FINAL_v03.edl"
    path.write_text(text)
    return path


def row(
    clip_name: str = "MELT0001_pl01",
    source_encoding: str | None = None,
    source_encoding_origin: SourceEncodingOrigin | None = None,
    **kwargs: object,
) -> ShotRow:
    """A scanned row: 240 frames of ProRes starting at 01:00:00:00. `kwargs` are the media's."""
    media: dict[str, object] = {"frame_count": 240, "start_timecode": 86400, **kwargs}
    return ShotRow(
        turnover_id="turnover001",
        clip_name=clip_name,
        identity=identity_of(clip_name),
        source_encoding=source_encoding,
        source_encoding_origin=source_encoding_origin,
        media=MediaInfo(
            path=Path(f"/turnover/{clip_name}.mov"),
            codec="prores",
            pixel_format="yuv444p12le",
            width=3840,
            height=2160,
            rate=RATE_24,
            start_frame=0,
            **media,  # type: ignore[arg-type]
        ),
    )


class TestReadFinalEdl:
    def test_it_reads_every_video_event(self, tmp_path: Path) -> None:
        events = clf.read_final_edl(edl(tmp_path), RATE_24)
        assert [event.event_id for event in events] == ["001", "002"]
        assert [event.reel for event in events] == ["MELT0001", "MELT0002"]

    def test_the_clip_name_is_the_from_clip_name_comment(self, tmp_path: Path) -> None:
        first = clf.read_final_edl(edl(tmp_path), RATE_24)[0]
        assert first.clip_name == "MELT0001_pl01.mov"
        assert first.clip_stem == "MELT0001_pl01"

    def test_ranges_are_inclusive_where_the_edl_is_not(self, tmp_path: Path) -> None:
        """An EDL's out is the first frame after the cut. Ours is the last one in it."""
        first = clf.read_final_edl(edl(tmp_path), RATE_24)[0]
        assert (first.source_in, first.source_out) == (86408, 86623)
        assert (first.record_in, first.record_out) == (86400, 86615)
        assert first.duration == 216

    def test_the_rate_is_the_project_rate(self, tmp_path: Path) -> None:
        """An EDL states no rate anywhere, so reading one at 24 by default is a guess."""
        first = clf.read_final_edl(edl(tmp_path), FrameRate(30))[0]
        assert first.source_in == 108008

    def test_a_dissolve_still_yields_four_timecodes(self, tmp_path: Path) -> None:
        """A transition puts a duration field ahead of the timecodes on the same line."""
        text = FINAL_EDL.replace(
            "002  MELT0002 V     C        02:00:00:00",
            "002  MELT0002 V     D    024 02:00:00:00",
        )
        second = clf.read_final_edl(edl(tmp_path, text), RATE_24)[1]
        assert second.source_in == 172800

    def test_audio_only_events_are_skipped(self, tmp_path: Path) -> None:
        text = FINAL_EDL + (
            "\n003  MELT0002 A     C        02:00:00:00 02:00:04:00 01:00:09:00 01:00:13:00\n"
        )
        assert len(clf.read_final_edl(edl(tmp_path, text), RATE_24)) == 2

    def test_an_audio_and_video_event_is_kept(self, tmp_path: Path) -> None:
        text = FINAL_EDL.replace("001  MELT0001 V ", "001  MELT0001 B ")
        assert clf.read_final_edl(edl(tmp_path, text), RATE_24)[0].event_id == "001"

    def test_a_comment_under_an_audio_event_does_not_reach_the_one_before(self, tmp_path: Path) -> None:
        text = FINAL_EDL + (
            "\n003  MELT0009 A     C        02:00:00:00 02:00:04:00 01:00:09:00 01:00:13:00\n"
            "* FROM CLIP NAME: MELT0009_pl01.wav\n"
        )
        assert clf.read_final_edl(edl(tmp_path, text), RATE_24)[1].clip_name == "MELT0002_pl01.mov"

    def test_drop_frame_is_refused_rather_than_misread(self, tmp_path: Path) -> None:
        text = FINAL_EDL.replace("01:00:00:08", "01:00:00;08")
        with pytest.raises(clf.ColorSessionError, match="drop-frame timecode"):
            clf.read_final_edl(edl(tmp_path, text), RATE_24)

    def test_an_edl_with_no_video_events_is_refused(self, tmp_path: Path) -> None:
        with pytest.raises(clf.ColorSessionError, match="no video events"):
            clf.read_final_edl(edl(tmp_path, "TITLE: EMPTY\nFCM: NON-DROP FRAME\n"), RATE_24)

    def test_a_missing_file_is_refused(self, tmp_path: Path) -> None:
        with pytest.raises(clf.ColorSessionError, match="could not read"):
            clf.read_final_edl(tmp_path / "nothing.edl", RATE_24)

    def test_an_event_short_of_timecodes_is_refused(self, tmp_path: Path) -> None:
        text = "001  MELT0001 V     C        01:00:00:08 01:00:09:08\n"
        with pytest.raises(clf.ColorSessionError, match="not four"):
            clf.read_final_edl(edl(tmp_path, text), RATE_24)


RESOLVE_EDL = """TITLE: Turnover199
FCM: NON-DROP FRAME

001  AX       V     C        01:00:00:08 01:00:09:08 01:00:00:00 01:00:09:00
*ASC_SOP (1.020000 0.990000 1.010000)(0.001000 -0.002000 0.000000)(0.980000 1.000000 1.020000)
*ASC_SAT 1.050000

002  AX       V     C        02:00:00:00 02:00:04:00 01:00:09:00 01:00:13:00
*ASC_SOP (1.000000 1.000000 1.000000)(0.000000 0.000000 0.000000)(1.000000 1.000000 1.000000)
*ASC_SAT 1.000000
"""
"""The shape Resolve's CDL export actually writes (`Turnover199/Turnover199.edl`, 2026-09-23):
no `FROM CLIP NAME` on any event, and `AX` for every reel."""


class TestEventMatching:
    def test_a_named_event_matches_its_clip_by_name(self, tmp_path: Path) -> None:
        session = clf.load_session(edl(tmp_path), RATE_24)
        matched = session.event_for(row())
        assert matched is not None and matched.event_id == "001"

    def test_case_alone_does_not_lose_a_match(self, tmp_path: Path) -> None:
        text = FINAL_EDL.replace("MELT0001_pl01.mov", "melt0001_PL01.MOV")
        session = clf.load_session(edl(tmp_path, text), RATE_24)
        matched = session.event_for(row())
        assert matched is not None and matched.event_id == "001"

    def test_a_named_event_never_matches_another_clip(self, tmp_path: Path) -> None:
        """The name has to agree even when the timecode would fit."""
        session = clf.load_session(edl(tmp_path), RATE_24)
        assert session.event_for(row("MELT0007_pl01")) is None

    def test_an_unnamed_event_matches_the_file_whose_timecode_holds_it(self, tmp_path: Path) -> None:
        """OQ-30, answered by the real export: timecode is the only thing it states."""
        session = clf.load_session(edl(tmp_path, RESOLVE_EDL), RATE_24)
        matched = session.event_for(row("C0145"))
        assert matched is not None and matched.event_id == "001"
        later = row("C0152", start_timecode=2 * 86400)
        matched = session.event_for(later)
        assert matched is not None and matched.event_id == "002"

    def test_the_reel_is_never_read(self, tmp_path: Path) -> None:
        text = RESOLVE_EDL.replace("001  AX", "001  ZZ")
        session = clf.load_session(edl(tmp_path, text), RATE_24)
        assert session.event_for(row("C0145")) is not None

    def test_an_unnamed_event_outside_the_media_matches_nothing(self, tmp_path: Path) -> None:
        text = RESOLVE_EDL.replace("01:00:00:08 01:00:09:08", "05:00:00:08 05:00:09:08")
        session = clf.load_session(edl(tmp_path, text), RATE_24)
        assert session.event_for(row("C0145")) is None

    def test_an_event_running_past_the_end_of_the_file_matches_nothing(self, tmp_path: Path) -> None:
        session = clf.load_session(edl(tmp_path, RESOLVE_EDL), RATE_24)
        assert session.event_for(row("C0145", frame_count=100)) is None

    def test_two_events_inside_one_file_are_both_candidates_and_neither_is_chosen(
        self, tmp_path: Path
    ) -> None:
        text = RESOLVE_EDL.replace("02:00:00:00 02:00:04:00", "01:00:02:00 01:00:04:00")
        session = clf.load_session(edl(tmp_path, text), RATE_24)
        assert [event.event_id for event in session.candidates(row("C0145"))] == ["001", "002"]
        assert session.event_for(row("C0145")) is None

    def test_media_with_no_timecode_matches_no_unnamed_event(self, tmp_path: Path) -> None:
        session = clf.load_session(edl(tmp_path, RESOLVE_EDL), RATE_24)
        assert session.event_for(row("C0145", start_timecode=None)) is None


class TestEdlLayouts:
    def test_resolves_real_export_reads_with_crlf(self, tmp_path: Path) -> None:
        events = clf.read_final_edl(edl(tmp_path, RESOLVE_EDL.replace("\n", "\r\n")), RATE_24)
        assert [event.event_id for event in events] == ["001", "002"]
        assert all(event.clip_name == "" for event in events)

    def test_an_audio_line_under_the_same_event_keeps_the_pictures_comments(self, tmp_path: Path) -> None:
        text = FINAL_EDL.replace(
            "* FROM CLIP NAME: MELT0001_pl01.mov",
            "001  MELT0001 A     C        01:00:00:08 01:00:09:08 01:00:00:00 01:00:09:00\n"
            "* FROM CLIP NAME: MELT0001_pl01.mov",
        )
        first = clf.read_final_edl(edl(tmp_path, text), RATE_24)[0]
        assert first.clip_name == "MELT0001_pl01.mov"

    def test_a_wipe_is_an_event_not_a_comment(self, tmp_path: Path) -> None:
        text = FINAL_EDL.replace("002  MELT0002 V     C       ", "002  MELT0002 V     W001 030")
        events = clf.read_final_edl(edl(tmp_path, text), RATE_24)
        assert [event.event_id for event in events] == ["001", "002"]
        assert events[0].clip_name == "MELT0001_pl01.mov"

    def test_an_audio_only_event_takes_a_number_but_no_place(self, tmp_path: Path) -> None:
        """Turnover134 (2026-10-05): `002 AX A` between two pictures. Resolve's AMF index
        counts video clips only, so the picture after it is the second, not the third."""
        text = FINAL_EDL.replace(
            "002  MELT0002 V     C       ",
            "002  MELT0001 A     C        01:00:00:08 01:00:09:08 01:00:00:00 01:00:09:00\n"
            "* FROM CLIP NAME: MELT0001_pl01.mov\n\n"
            "003  MELT0002 V     C       ",
        )
        events = clf.read_final_edl(edl(tmp_path, text), RATE_24)
        assert [(event.event_id, event.position) for event in events] == [("001", 0), ("003", 1)]

    def test_the_outgoing_side_of_a_dissolve_takes_no_place(self, tmp_path: Path) -> None:
        text = FINAL_EDL.replace("02:00:00:00 02:00:04:00 01:00:09:00", "02:00:00:00 02:00:00:00 01:00:09:00")
        text += "003  MELT0003 V     C        03:00:00:00 03:00:01:00 01:00:13:00 01:00:14:00\n"
        events = clf.read_final_edl(edl(tmp_path, text), RATE_24)
        assert [(event.event_id, event.position) for event in events] == [("001", 0), ("003", 1)]

    def test_the_incoming_side_of_a_dissolve_is_its_to_clip(self, tmp_path: Path) -> None:
        """Review, 2026-11-08: a CMX dissolve writes event 002 twice, the outgoing clip held
        for no frames and then the incoming one, followed by `FROM CLIP NAME` (the outgoing
        clip) and `TO CLIP NAME` (the incoming one). The incoming event was named after the
        outgoing clip, so both clips' rows claimed one event (QC-066 and QC-067)."""
        text = (
            "TITLE: MELT_FINAL_v03\nFCM: NON-DROP FRAME\n\n"
            "001  MELT0001 V     C        01:00:00:08 01:00:09:08 01:00:00:00 01:00:09:00\n"
            "* FROM CLIP NAME: MELT0001_pl01.mov\n\n"
            "002  MELT0001 V     C        01:00:09:08 01:00:09:08 01:00:09:00 01:00:09:00\n"
            "002  MELT0002 V     D    024 02:00:00:00 02:00:04:00 01:00:09:00 01:00:13:00\n"
            "* FROM CLIP NAME: MELT0001_pl01.mov\n"
            "* TO CLIP NAME: MELT0002_pl01.mov\n"
        )
        events = clf.read_final_edl(edl(tmp_path, text), RATE_24)
        assert [(event.event_id, event.clip_name, event.position) for event in events] == [
            ("001", "MELT0001_pl01.mov", 0),
            ("002", "MELT0002_pl01.mov", 1),
        ]
        assert events[1].source_in == 172800

    def test_a_zero_length_event_conforms_nothing(self, tmp_path: Path) -> None:
        """The outgoing side of a dissolve is written as a cut covering no frames."""
        text = FINAL_EDL.replace("02:00:00:00 02:00:04:00", "02:00:00:00 02:00:00:00")
        events = clf.read_final_edl(edl(tmp_path, text), RATE_24)
        assert [event.event_id for event in events] == ["001"]


class TestApprovedInOut:
    def test_the_event_becomes_frames_in_this_media(self, tmp_path: Path) -> None:
        event = clf.read_final_edl(edl(tmp_path), RATE_24)[0]
        media = row().media
        assert media is not None
        approved = clf.approved_in_out(event, media)
        assert approved is not None
        assert (approved.in_frame, approved.out_frame) == (8, 223)
        assert approved.duration == event.duration

    def test_a_sequence_keeps_its_own_frame_numbers(self, tmp_path: Path) -> None:
        event = clf.read_final_edl(edl(tmp_path), RATE_24)[0]
        media = row().media
        assert media is not None
        numbered = MediaInfo(**{**media.__dict__, "start_frame": 1001, "is_sequence": True})
        approved = clf.approved_in_out(event, numbered)
        assert approved is not None
        assert (approved.in_frame, approved.out_frame) == (1009, 1224)

    def test_media_with_no_timecode_counts_from_zero(self, tmp_path: Path) -> None:
        """User, 2026-10-07: the timeline at face value. Resolve starts a file with no
        timecode at 00:00:00:00, and the EDL's source In counts from there."""
        event = clf.read_final_edl(edl(tmp_path), RATE_24)[0]
        media = row().media
        assert media is not None
        blank = MediaInfo(**{**media.__dict__, "start_timecode": None})
        cut = clf.approved_in_out(event, blank)
        assert cut.in_frame == blank.start_frame + event.source_in
        assert cut.duration == event.duration


class TestSession:
    def test_it_reads_the_edl(self, tmp_path: Path) -> None:
        session = clf.load_session(edl(tmp_path), RATE_24)
        assert len(session.events) == 2
        assert session.edl_path == edl(tmp_path)


class TestShotColor:
    """What rides on a render job: a color space name, the AMF's looks and its display.

    The failure these guard against is the one COLOR_AND_FORMAT section 1 warns about
    under the chain diagram: a look applied in the wrong space, or a conversion applied
    twice. It raises nothing and looks like a grade. So these ask **which** transforms a
    chain contains as well as what it does to a pixel.
    """

    def applied(self, shot_color: clf.ShotColor, value: float) -> float:
        """One neutral value through the plate branch, green channel out."""
        pixels = np.array([[[value, value, value]]], dtype=np.float32)
        color.apply(pixels, color.processor(*shot_color.plate_transforms()))
        return float(pixels[0, 0, 1])

    def viewed(self, shot_color: clf.ShotColor, value: float) -> float:
        pixels = np.array([[[value, value, value]]], dtype=np.float32)
        color.apply(pixels, color.processor(*shot_color.view_transforms()))
        return float(pixels[0, 0, 1])

    def test_with_no_look_the_chain_supplies_the_conversion_itself(self) -> None:
        """ACEScct mid grey is 0.18 scene linear, and nothing else is."""
        assert self.applied(UNGRADED, ACESCCT_MID_GREY) == pytest.approx(0.18, abs=1e-3)

    def test_the_looks_sit_in_aces2065_1_in_the_amf_s_order(self, tmp_path: Path) -> None:
        """Into ACES2065-1 from the clip's encoding, each look, out to ACEScg."""
        shot_color = clf.ShotColor(
            source_encoding="S-Log3 S-Gamut3.Cine", looks=(GAMUT_COMPRESS, doubled(tmp_path))
        )
        into, compress, node, out = shot_color.plate_transforms()
        assert (into.getSrc(), into.getDst()) == ("S-Log3 S-Gamut3.Cine", color.ACES)
        assert isinstance(compress, ocio.LookTransform) and compress.getLooks() == GAMUT_COMPRESS.name
        assert isinstance(node, ocio.FileTransform) and node.getSrc().endswith("node_1.clf")
        assert (out.getSrc(), out.getDst()) == (color.ACES, color.PLATE_SPACE)

    def test_a_clf_does_to_a_pixel_what_it_says(self, tmp_path: Path) -> None:
        """Doubling in ACES2065-1 doubles the plate: the matrices either side are linear."""
        graded = clf.ShotColor(source_encoding="ACEScct", looks=(doubled(tmp_path),))
        assert self.applied(graded, ACESCCT_MID_GREY) == pytest.approx(0.36, abs=1e-3)

    def test_turnover097_s_node_changes_mid_grey(self) -> None:
        """A real CLF shape: AP0 to ACEScct, a 33 cube, back. Skipped where the sample is absent."""
        node = Path(__file__).parent.parent / "turnover097_09_28_26_danielluckett" / "collected files"
        node = node / "C4261_1_ClipGraph_CorrectorNode_1.clf"
        if not node.is_file():
            pytest.skip("turnover097 is not committed")
        graded = clf.ShotColor(source_encoding="ACEScct", looks=(GradeLook("clf", str(node)),))
        assert self.applied(graded, ACESCCT_MID_GREY) != pytest.approx(0.18, abs=1e-2)

    def test_an_ungraded_plate_chain_is_one_leg_to_acescg(self) -> None:
        """The reference still's chain, and every clip whose AMF lists no look."""
        transforms = UNGRADED.plate_transforms()
        assert len(transforms) == 1
        assert transforms[0].getDst() == color.PLATE_SPACE

    def test_a_graded_row_with_no_encoding_is_refused(self, tmp_path: Path) -> None:
        """The encoding is what gets the clip into ACES, so nothing renders without it."""
        with pytest.raises(clf.ClfError, match="no source encoding"):
            clf.ShotColor(looks=(doubled(tmp_path),)).plate_transforms()

    def test_no_look_and_no_encoding_is_refused_rather_than_guessed(self) -> None:
        """Passing the pixels through would deliver a log frame under a header claiming
        ACEScg. QC-046 and QC-047 stop the row long before a worker reaches this."""
        with pytest.raises(clf.ClfError, match="no source encoding"):
            clf.DEFAULT_SHOT_COLOR.plate_transforms()

    def test_the_plate_branch_is_unbounded_and_the_view_branch_is_not(self) -> None:
        """ACEScct 1.0 is 222 in scene linear; every display rendering tone maps it."""
        assert self.applied(UNGRADED, 1.0) > 200.0
        assert self.viewed(UNGRADED, 1.0) < 1.1

    def test_the_view_branch_is_the_plate_branch_plus_the_amf_s_output(self) -> None:
        """Compared by what each transform says it is: OCIO transforms compare by identity."""
        plate = [str(item) for item in UNGRADED.plate_transforms()]
        view = UNGRADED.view_transforms()
        assert [str(item) for item in view[: len(plate)]] == plate
        (output,) = view[len(plate) :]
        assert isinstance(output, ocio.DisplayViewTransform)
        assert (output.getDisplay(), output.getView()) == (color_fixtures.DISPLAY, color_fixtures.VIEW)

    def test_a_graded_view_branch_ends_raised_from_gamma_2_2_to_2_35(self, tmp_path: Path) -> None:
        """User, 2026-12-01: Ben's grades go out "a gamma just .15 over 2.2"."""
        graded = clf.ShotColor(
            source_encoding="ACEScct",
            looks=(doubled(tmp_path),),
            display=color.DEFAULT_VIEW[0],
            view=color.DEFAULT_VIEW[1],
        )
        assert graded.lifted()
        *chain, lift = graded.view_transforms()
        assert isinstance(chain[-1], ocio.DisplayViewTransform)
        assert isinstance(lift, ocio.ExponentTransform)
        pixels = np.array([[[0.3, ACESCCT_MID_GREY, 0.55]]], dtype=np.float32)
        at_2_2 = pixels.copy()
        color.apply(at_2_2, color.processor(*chain))
        color.apply(pixels, color.processor(*chain, lift))
        assert np.allclose(pixels, at_2_2 ** (2.2 / 2.35), atol=1e-4)
        assert np.all(pixels > at_2_2)

    def test_only_a_graded_clip_through_gamma_2_2_is_lifted(self, tmp_path: Path) -> None:
        """Ungraded (the Reference Gamut Compress alone is no grade), another display, and a
        source kept to its code values all end at the output transform as before."""
        ungraded = clf.ShotColor(
            source_encoding="ACEScct",
            looks=(GAMUT_COMPRESS,),
            display=color.DEFAULT_VIEW[0],
            view=color.DEFAULT_VIEW[1],
        )
        other_display = replace(ungraded, looks=(doubled(tmp_path),), display=color.REC1886_VIEW[0])
        clf_path = color_fixtures.make_clf(tmp_path / "n.clf", descriptor="Rec.709")
        kept = replace(
            ungraded,
            source_encoding=color.inverse_view(*color.DEFAULT_VIEW),
            looks=(GradeLook("clf", str(clf_path), on_source=True),),
        )
        for shot_color in (ungraded, other_display, kept):
            assert not shot_color.lifted()
            assert not any(isinstance(leg, ocio.ExponentTransform) for leg in shot_color.view_transforms())

    def test_a_source_made_for_the_view_passes_through_untouched(self) -> None:
        """A Rec.709 clip with no color files (user, 2026-11-25) is the view undone, so the
        view applied again is nothing: its code values exactly, not a round trip."""
        rec709 = clf.ShotColor(
            source_encoding=color.csv_encoding("Rec.709 (Scene)"),
            display=color.DEFAULT_VIEW[0],
            view=color.DEFAULT_VIEW[1],
        )
        assert rec709.view_transforms() == []
        pixels = np.array([[[0.0, 0.746, 1.0], [0.2, 0.0, 0.0]]], dtype=np.float32)
        expected = pixels.copy()
        color.apply(pixels, color.processor(*rec709.view_transforms()))
        assert np.array_equal(pixels, expected)

    def test_a_graded_source_made_for_the_view_still_gets_its_grade(self, tmp_path: Path) -> None:
        graded = clf.ShotColor(
            source_encoding=color.inverse_view(*color.DEFAULT_VIEW),
            looks=(doubled(tmp_path),),
            display=color.DEFAULT_VIEW[0],
            view=color.DEFAULT_VIEW[1],
        )
        assert len(graded.view_transforms()) > 1

    def test_a_rec709_clf_on_a_rec709_source_is_its_whole_chain(self, tmp_path: Path) -> None:
        """User, 2026-11-25: a Rec.709 plate still comes with a CLF. One made for Rec.709 code
        values is applied to them, and nothing else is: no trip into ACES and back."""
        clf_path = color_fixtures.make_clf(tmp_path / "n.clf", gain=1.5, descriptor="Rec.709")
        graded = clf.ShotColor(
            source_encoding=color.inverse_view(*color.DEFAULT_VIEW),
            looks=(GradeLook("clf", str(clf_path), on_source=True),),
            display=color.DEFAULT_VIEW[0],
            view=color.DEFAULT_VIEW[1],
        )
        assert graded.passes_through()
        pixels = np.array([[[0.2, 0.4, 0.6]]], dtype=np.float32)
        color.apply(pixels, color.processor(*graded.view_transforms()))
        assert np.allclose(pixels, [[[0.3, 0.6, 0.9]]], atol=1e-6)

    def test_a_rec709_clf_goes_before_the_input_transform_beside_an_aces_look(self, tmp_path: Path) -> None:
        clf_path = color_fixtures.make_clf(tmp_path / "n.clf", descriptor="Rec.709")
        graded = clf.ShotColor(
            source_encoding=color.inverse_view(*color.DEFAULT_VIEW),
            looks=(GAMUT_COMPRESS, GradeLook("clf", str(clf_path), on_source=True)),
            display=color.DEFAULT_VIEW[0],
            view=color.DEFAULT_VIEW[1],
        )
        assert not graded.passes_through()
        first, second, *_ = graded.view_transforms()
        assert isinstance(first, ocio.FileTransform) and isinstance(second, ocio.DisplayViewTransform)

    def test_a_rec709_clf_on_any_other_source_is_refused(self, tmp_path: Path) -> None:
        """QC-076 holds the row at scan; this is the render's own guard."""
        clf_path = color_fixtures.make_clf(tmp_path / "n.clf", descriptor="Rec.709")
        wrong = clf.ShotColor(
            source_encoding="ACEScct",
            looks=(GradeLook("clf", str(clf_path), on_source=True),),
            display=color.DEFAULT_VIEW[0],
            view=color.DEFAULT_VIEW[1],
        )
        with pytest.raises(clf.ClfError, match=r"Rec\.709 code values"):
            wrong.view_transforms()

    def test_the_display_follows_the_amf(self) -> None:
        """Gamma 2.2 Rec.709 is turnover097's; it renders mid grey differently from sRGB."""
        gamma = clf.ShotColor(
            source_encoding="ACEScct", display="Gamma 2.2 Rec.709 - Display", view=color_fixtures.VIEW
        )
        assert self.viewed(gamma, ACESCCT_MID_GREY) != pytest.approx(
            self.viewed(UNGRADED, ACESCCT_MID_GREY), abs=1e-3
        )

    def test_no_output_transform_is_refused_for_a_reference(self) -> None:
        with pytest.raises(clf.ClfError, match="QC-079"):
            clf.ShotColor(source_encoding="ACEScct").view_transforms()

    def test_it_pickles(self, tmp_path: Path) -> None:
        """A job crosses a spawn boundary, so everything it carries has to survive one."""
        shot_color = clf.ShotColor(source_encoding="ACEScct", looks=(GAMUT_COMPRESS, doubled(tmp_path)))
        assert pickle.loads(pickle.dumps(shot_color)) == shot_color


class TestShotColorFromRow:
    """`clf.shot_color` is the one place a row becomes a chain."""

    def test_a_graded_row_carries_its_looks_and_display(self, tmp_path: Path) -> None:
        graded = row(source_encoding="ACEScct")
        graded.grade = Grade(
            amf=tmp_path / "x.amf",
            looks=(GAMUT_COMPRESS,),
            display=color_fixtures.DISPLAY,
            view=color_fixtures.VIEW,
        )
        shot_color = clf.shot_color(graded)
        assert shot_color.looks == (GAMUT_COMPRESS,)
        assert (shot_color.display, shot_color.view, shot_color.amf) == (
            color_fixtures.DISPLAY,
            color_fixtures.VIEW,
            "x.amf",
        )

    def test_a_row_with_no_amf_gets_no_looks(self) -> None:
        assert clf.shot_color(row("MELT0009_pl01")).looks == ()

    def test_the_source_encoding_comes_off_the_row(self) -> None:
        assert clf.shot_color(row(source_encoding="ACEScc")).source_encoding == "ACEScc"

    def test_a_name_the_config_lacks_is_carried_as_none(self) -> None:
        """QC-047 is where this is reported."""
        assert clf.shot_color(row(source_encoding="S-Log3")).source_encoding is None

    def test_the_origin_of_the_name_travels_with_it(self) -> None:
        scanned = row(source_encoding="ACEScc", source_encoding_origin="AMF")
        assert clf.shot_color(scanned).source_encoding_origin == "AMF"

    def test_a_row_naming_no_encoding_gets_a_chain_that_names_none(self) -> None:
        assert clf.shot_color(row()).source_encoding is None

    def test_a_rec709_clip_with_no_amf_goes_out_in_its_own_display(self) -> None:
        """A gamma 2.4 clip keeps its code values and its header says Rec.1886, not the
        default view's gamma 2.2 (review, 2026-11-25)."""
        gamma24 = row(source_encoding=color.csv_encoding("Rec.709 Gamma 2.4"), source_encoding_origin="CSV")
        gamma24.csv_input_color_space = "Rec.709 Gamma 2.4"
        shot_color = clf.shot_color(gamma24)
        assert (shot_color.display, shot_color.view) == color.REC1886_VIEW
        assert shot_color.passes_through() and shot_color.view_transforms() == []
        assert shot_color.csv_input_color_space == "Rec.709 Gamma 2.4"

    def test_an_amf_s_display_still_decides_for_a_rec709_clip(self, tmp_path: Path) -> None:
        """With an AMF, the plate goes out through its output transform, as Resolve's does."""
        graded = row(source_encoding=color.csv_encoding("Rec.709 Gamma 2.4"), source_encoding_origin="CSV")
        display, view = color.DEFAULT_VIEW
        graded.grade = Grade(amf=tmp_path / "x.amf", display=display, view=view)
        shot_color = clf.shot_color(graded)
        assert (shot_color.display, shot_color.view) == color.DEFAULT_VIEW
        assert not shot_color.passes_through()


class TestMotionEffects:
    """An M2 at speed 0 is a freeze: one source frame held (Turnover121, 2026-09-23)."""

    EDL = (
        "TITLE: T\nFCM: NON-DROP FRAME\n\n"
        "001  AX       V     C        00:00:40:10 00:00:50:10 01:00:10:00 01:00:20:00  \n"
        "M2   AX             000.0                00:00:40:10\n\n"
        "002  AX       V     C        00:00:06:04 00:00:16:04 01:00:20:00 01:00:30:00  \n"
    )

    def test_a_freeze_uses_one_frame(self, tmp_path: Path) -> None:
        path = tmp_path / "t.edl"
        path.write_text(self.EDL)
        frozen, cut = clf.read_final_edl(path, FrameRate(24))
        assert frozen.freeze and not cut.freeze
        assert frozen.used_out == frozen.source_in == 970
        assert frozen.duration == 1
        assert frozen.use == (970, 1209), "the stated out tells two holds of one frame apart"
        assert cut.duration == 240

    def test_a_retime_or_a_reversal_is_flagged_and_a_freeze_is_not(self, tmp_path: Path) -> None:
        path = tmp_path / "t.edl"
        path.write_text(
            self.EDL.replace("000.0", "048.0") + "M2   AX             -024.0                00:00:06:04\n"
        )
        fast, reversed_ = clf.read_final_edl(path, FrameRate(24))
        assert fast.retimed(FrameRate(24)) and reversed_.retimed(FrameRate(24))
        assert not fast.freeze

    def test_normal_speed_and_a_freeze_are_not_retimes(self, tmp_path: Path) -> None:
        path = tmp_path / "t.edl"
        path.write_text(self.EDL + "M2   AX             024.0                00:00:06:04\n")
        frozen, normal = clf.read_final_edl(path, FrameRate(24))
        assert not frozen.retimed(FrameRate(24)) and not normal.retimed(FrameRate(24))


class TestMidnight:
    """A night shoot's clip that runs through midnight (review, 2026-11-11): its timecode
    goes 23:59:59:23 then 00:00:00:00, and the cut is read on that one clock."""

    DAY = 24 * 60 * 60 * 24

    def media(self) -> MediaInfo:
        start = self.DAY - 48  # 23:59:58:00
        return MediaInfo(
            path=Path("C001.mov"),
            codec="prores",
            pixel_format="yuv422p10le",
            width=3840,
            height=2160,
            rate=RATE_24,
            frame_count=240,
            start_timecode=start,
        )

    def edl(self, tmp_path: Path, source: str) -> Path:
        path = tmp_path / "t.edl"
        path.write_text(
            "TITLE: T\nFCM: NON-DROP FRAME\n\n"
            f"001  AX       V     C        {source} 01:00:00:00 01:00:01:00  \n"
            "* FROM CLIP NAME: C001.mov\n"
        )
        return path

    def test_a_cut_after_midnight_lands_where_it_is_in_the_file(self, tmp_path: Path) -> None:
        (event,) = clf.read_final_edl(self.edl(tmp_path, "00:00:00:00 00:00:01:00"), RATE_24)
        assert clf.approved_in_out(event, self.media()) == InOut(48, 71)

    def test_an_event_through_midnight_is_kept(self, tmp_path: Path) -> None:
        (event,) = clf.read_final_edl(self.edl(tmp_path, "23:59:59:12 00:00:00:12"), RATE_24)
        assert event.duration == 24
        assert clf.approved_in_out(event, self.media()) == InOut(36, 59)


class TestAMotionEffectUnderADissolve:
    """Review, 2026-11-11: the outgoing clip's M2 follows the incoming D event, and was read
    as the incoming clip's retime."""

    def test_an_m2_naming_another_reel_is_not_this_event_s(self, tmp_path: Path) -> None:
        path = tmp_path / "t.edl"
        path.write_text(
            "TITLE: T\nFCM: NON-DROP FRAME\n\n"
            "001  OUTREEL  V     C        00:00:10:00 00:00:20:00 01:00:00:00 01:00:10:00  \n"
            "002  OUTREEL  V     C        00:00:20:00 00:00:20:00 01:00:10:00 01:00:10:00  \n"
            "002  INREEL   V     D    024 00:00:30:00 00:00:40:00 01:00:10:00 01:00:20:00  \n"
            "M2   OUTREEL        048.0                00:00:20:00\n"
        )
        events = clf.read_final_edl(path, RATE_24)
        incoming = next(event for event in events if event.reel == "INREEL")
        assert incoming.speed is None and not incoming.retimed(RATE_24)

    DISSOLVE = (
        "TITLE: T\nFCM: NON-DROP FRAME\n\n"
        "001  Master   V     C        00:00:10:00 00:00:20:00 01:00:00:00 01:00:10:00  \n"
        "M2   Master         000.0                00:00:10:00\n"
        "* FROM CLIP NAME: A.MP4\n\n"
        "002  Master   V     C        00:00:20:00 00:00:20:00 01:00:10:00 01:00:10:00  \n"
        "002  Master   V     D    024 00:00:30:00 00:00:40:00 01:00:10:00 01:00:20:00  \n"
        "M2   Master         000.0                00:00:20:00\n"
        "* FROM CLIP NAME: A.MP4\n"
        "* TO CLIP NAME: B.MP4\n"
    )
    """Resolve writes the reel `Master` for every camera clip (turnover161's SHOT3012), so the
    reel cannot tell the outgoing clip's M2 from the incoming one's: the entry timecode does."""

    def test_a_frozen_clip_dissolving_out_does_not_freeze_the_one_coming_in(self, tmp_path: Path) -> None:
        path = tmp_path / "t.edl"
        path.write_text(self.DISSOLVE)
        outgoing, incoming = clf.read_final_edl(path, RATE_24)
        assert outgoing.freeze
        assert incoming.speed is None and not incoming.freeze

    def test_the_incoming_clip_s_own_m2_is_its_own(self, tmp_path: Path) -> None:
        path = tmp_path / "t.edl"
        path.write_text(self.DISSOLVE + "M2   Master         048.0                00:00:30:00\n")
        _, incoming = clf.read_final_edl(path, RATE_24)
        assert incoming.speed == 48 and incoming.retimed(RATE_24)


class TestADissolveToBlack:
    """Review, 2026-11-11: CMX writes a fade out as the clip held for no frames, then a
    dissolve to the reel `BL` under the fading clip's `FROM CLIP NAME`. No real Resolve
    export of one has been seen; this is the CMX convention."""

    EDL = (
        "TITLE: T\nFCM: NON-DROP FRAME\n\n"
        "001  Master   V     C        00:00:10:00 00:00:20:00 01:00:00:00 01:00:10:00  \n"
        "* FROM CLIP NAME: A.MP4\n\n"
        "002  Master   V     C        00:00:30:00 00:00:40:00 01:00:10:00 01:00:20:00  \n"
        "* FROM CLIP NAME: B.MP4\n\n"
        "003  Master   V     C        00:00:40:00 00:00:40:00 01:00:20:00 01:00:20:00  \n"
        "003  BL       V     D    024 00:00:00:00 00:00:01:00 01:00:20:00 01:00:21:00  \n"
        "* FROM CLIP NAME: B.MP4\n\n"
        "004  Master   V     C        00:00:50:00 00:01:00:00 01:00:21:00 01:00:31:00  \n"
        "* FROM CLIP NAME: C.MP4\n"
    )

    def test_black_is_no_event_and_takes_no_place(self, tmp_path: Path) -> None:
        path = tmp_path / "t.edl"
        path.write_text(self.EDL)
        events = clf.read_final_edl(path, RATE_24)
        assert [(event.clip_name, event.position) for event in events] == [
            ("A.MP4", 0),
            ("B.MP4", 1),
            ("C.MP4", 2),
        ]

    def test_a_dissolve_up_from_black_is_the_clip_coming_in(self, tmp_path: Path) -> None:
        path = tmp_path / "t.edl"
        path.write_text(
            "TITLE: T\nFCM: NON-DROP FRAME\n\n"
            "001  BL       V     C        00:00:00:00 00:00:00:00 01:00:00:00 01:00:00:00  \n"
            "001  Master   V     D    024 00:00:10:00 00:00:20:00 01:00:00:00 01:00:10:00  \n"
            "* TO CLIP NAME: A.MP4\n"
        )
        (event,) = clf.read_final_edl(path, RATE_24)
        assert (event.clip_name, event.position) == ("A.MP4", 0)


class TestTheEdlText:
    """Review, 2026-11-11: how the EDL's bytes and a drop-frame timecode are read."""

    def test_drop_frame_says_so_in_a_sentence(self, tmp_path: Path) -> None:
        text = FINAL_EDL.replace("01:00:00:08", "01:00:00;08")
        with pytest.raises(clf.ColorSessionError) as raised:
            clf.read_final_edl(edl(tmp_path, text), RATE_24)
        assert "event 001 has drop-frame timecode 01:00:00;08," in str(raised.value)
        assert "is not supported" not in str(raised.value)

    def test_a_utf8_bom_does_not_lose_the_first_event(self, tmp_path: Path) -> None:
        path = tmp_path / "t.edl"
        path.write_bytes(("﻿" + FINAL_EDL.split("\n", 3)[3]).encode("utf-8"))
        assert [event.event_id for event in clf.read_final_edl(path, RATE_24)] == ["001", "002"]

    def test_an_accented_name_keeps_its_accent(self, tmp_path: Path) -> None:
        path = tmp_path / "t.edl"
        path.write_bytes(FINAL_EDL.replace("MELT0001_pl01.mov", "Café.mov").encode("utf-8"))
        assert clf.read_final_edl(path, RATE_24)[0].clip_name == "Café.mov"

    def test_a_windows_code_page_name_keeps_its_accent(self, tmp_path: Path) -> None:
        path = tmp_path / "t.edl"
        path.write_bytes(FINAL_EDL.replace("MELT0001_pl01.mov", "Café.mov").encode("cp1252"))
        assert clf.read_final_edl(path, RATE_24)[0].clip_name == "Café.mov"
