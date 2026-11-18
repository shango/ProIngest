"""Golden tests for naming.

Examples come from docs/NAMING_SPEC.md section 3 and from the shooters' spec PDF.
The round-trip tests are what QC-151 relies on.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from proingest.core import naming
from proingest.core.naming import ShotIdentity

PLATE = ShotIdentity(shot_code="MELT0001", kind="pl", index="01")
CLEAN = ShotIdentity(shot_code="MELT0001", kind="cp", index="01")
CHART = ShotIdentity(shot_code="MELT0001", kind="colorChart", index="01")


class TestShotIdentity:
    def test_derived_properties(self) -> None:
        assert PLATE.shot_code == "MELT0001"
        assert PLATE.show == "MELT"
        assert PLATE.elem == "pl01"
        assert PLATE.stem == "MELT0001_pl01"
        assert not PLATE.is_still

    def test_a_still_has_no_element_stem(self) -> None:
        """`MELT0001_colorChart01` is a name nothing writes, so it is refused rather
        than returned: a still that cannot be named beats one named plausibly wrong."""
        assert CHART.is_still
        assert CHART.show == "MELT"
        with pytest.raises(ValueError, match="reference still"):
            _ = CHART.stem


class TestParseShotType:
    """The `Shot Type` vocabulary (NAMING_SPEC section 1, the reading rules)."""

    @pytest.mark.parametrize(
        ("written", "expected"),
        [
            ("pl01", ("pl", "01")),
            ("cp02", ("cp", "02")),
            ("el01", ("el", "01")),
            ("pl01_wit01", ("wit", "01")),
            ("colorChart", ("colorChart", "01")),
            ("mirrorBall", ("mirrorBall", "01")),
            ("greyBall", ("greyBall", "01")),
            ("sizeRef", ("sizeRef", "01")),
        ],
    )
    def test_every_clip_type(self, written: str, expected: tuple[str, str]) -> None:
        assert naming.parse_shot_type(written) == expected

    @pytest.mark.parametrize("written", ["PL01", "pL01", "COLORCHART", "colorchart", "SIZEREF"])
    def test_case_insensitive(self, written: str) -> None:
        """The shooters do not keep the camel case, so nothing may depend on it."""
        assert naming.parse_shot_type(written) is not None

    def test_output_spelling_is_the_specs_not_the_shooters(self) -> None:
        assert naming.parse_shot_type("colorchart") == ("colorChart", "01")

    def test_an_avidref_is_no_clip_type_and_is_burned_in_as_it_is_typed(self) -> None:
        """User, 2026-10-15: `avidRef01`, treated as a style frame is (metacsv reads it, QC-088)."""
        assert naming.parse_shot_type("avidRef01") is None
        identity = naming.ShotIdentity("INCA5002", naming.AVIDREF_KIND, "02")
        assert naming.shot_label(identity) == "INCA5002_avidRef02"

    @pytest.mark.parametrize("kind", [naming.MEAS_KIND, naming.RECON_KIND])
    def test_a_measurement_or_recon_is_burned_in_with_its_number(self, kind: str) -> None:
        """User, 2026-10-27: `INCA5002_meas01`, `INCA5002_recon01`."""
        identity = naming.ShotIdentity("INCA5002", kind, "01")
        assert naming.shot_label(identity) == f"INCA5002_{kind}01"
        assert naming.as_is_file(identity, 1, ".mp4") == f"INCA5002_{kind}01_v01.mp4"

    @pytest.mark.parametrize("written", ["re", "re01", "meas01", "recon01"])
    def test_re_is_retired_and_meas_and_recon_are_read_by_metacsv(self, written: str) -> None:
        assert naming.parse_shot_type(written) is None

    @pytest.mark.parametrize(
        ("written", "plate", "index"),
        [
            ("pl01_wit01", "pl01", "01"),
            ("pl02_wit01", "pl02", "01"),
            ("PL2_WIT3", "pl02", "03"),
            ("pl_wit", "pl01", "01"),
        ],
    )
    def test_a_witness_names_the_plate_it_covers(self, written: str, plate: str, index: str) -> None:
        """User, 2026-10-23: Ben types `pl01_wit01` or `pl02_wit01`."""
        assert naming.parse_shot_type(written) == ("wit", index)
        assert naming.witness_plate(written) == plate

    @pytest.mark.parametrize("written", ["wit01", "wit", "WIT2", "cp01_wit01", "pl01_wit01_x"])
    def test_a_witness_with_no_plate_resolves_to_nothing(self, written: str) -> None:
        assert naming.parse_shot_type(written) is None
        assert naming.witness_plate(written) == ""

    def test_a_witness_is_named_under_its_plate(self) -> None:
        identity = ShotIdentity("INCA5002", "wit", "01", plate="pl02")
        assert identity.elem == "pl02_wit01"
        assert naming.raw_sequence_dir(identity, "4k", 1) == "INCA5002_pl02_wit01_raw_4k_v01"
        assert naming.raw_frame(identity, "HD", 1, 1001) == "INCA5002_pl02_wit01_raw_HD_v01.1001.exr"
        assert naming.ref_mp4(identity, "4k", 1) == "INCA5002_pl02_wit01_ref_4k_v01.mp4"
        assert naming.ref_mp4(identity, "HD", 1) == "INCA5002_pl02_wit01_ref_HD_v01.mp4"
        assert naming.shot_label(identity) == "INCA5002_pl02_wit01"

    @pytest.mark.parametrize("written", ["pl", "cp", "colorChart", "greyBall"])
    def test_a_bare_code_means_01(self, written: str) -> None:
        """Load bearing: three of the five real sample rows are bare."""
        assert naming.parse_shot_type(written) is not None
        assert naming.parse_shot_type(written)[1] == "01"  # type: ignore[index]

    def test_one_digit_index_is_padded(self) -> None:
        assert naming.parse_shot_type("pl2") == ("pl", "02")

    @pytest.mark.parametrize("written", ["cl", "CL", "cl01"])
    def test_clean_plate_is_accepted_as_cl_and_written_cp(self, written: str) -> None:
        """OQ-72: the user types `cl`, their own spec sheet says `cp` everywhere."""
        assert naming.parse_shot_type(written) == ("cp", "01")

    @pytest.mark.parametrize(
        "written",
        ["", "   ", "Wide", "Close Up", "Banana", "BTS", "lensgrid", "pl001", "pl_01", "01"],
    )
    def test_anything_else_resolves_to_nothing(self, written: str) -> None:
        """Including `BTS` and `lensgrid`, which are no longer deliverables, and `Wide`,
        which is what Resolve's built-in framing field is for."""
        assert naming.parse_shot_type(written) is None

    def test_the_codes_are_distinct_casefolded(self) -> None:
        """Why ignoring case is safe rather than lenient."""
        folded = [name.casefold() for name in naming.CLIP_TYPES]
        assert len(set(folded)) == len(folded)

    def test_aliases_do_not_collide_with_a_real_code(self) -> None:
        assert not set(naming.SHOT_TYPE_ALIASES) & {name.casefold() for name in naming.CLIP_TYPES}


class TestParseShotCode:
    """A shot code the editor corrected has to split back into show and number."""

    def test_splits_show_and_number(self) -> None:
        assert naming.parse_shot_code("MELT0001") == ("MELT", "0001")

    def test_leading_zeros_survive(self) -> None:
        parsed = naming.parse_shot_code("AB0007")
        assert parsed is not None and parsed[1] == "0007"

    @pytest.mark.parametrize("code", ["MELT001", "melt0001", "MELT0001_pl01", "0001", ""])
    def test_rejects_anything_else(self, code: str) -> None:
        assert naming.parse_shot_code(code) is None

    def test_honours_the_configured_show_pattern(self) -> None:
        assert naming.parse_shot_code("MELT0001", show_pattern=r"[A-Z]{2}") is None


class TestBuildNames:
    """Every example in NAMING_SPEC.md section 3, verbatim."""

    def test_raw_frame(self) -> None:
        assert naming.raw_frame(PLATE, "4k", 1, 1001) == "MELT0001_pl01_raw_4k_v01.1001.exr"

    def test_frame_in_sequence_names_a_frame_from_its_folder(self) -> None:
        folder = naming.raw_sequence_dir(PLATE, "HD", 2)
        assert naming.frame_in_sequence(folder, 1234) == "MELT0001_pl01_raw_HD_v02.1234.exr"

    def test_raw_sequence_dir(self) -> None:
        assert naming.raw_sequence_dir(PLATE, "4k", 1) == "MELT0001_pl01_raw_4k_v01"

    def test_ref_mp4(self) -> None:
        assert naming.ref_mp4(PLATE, "HD", 1) == "MELT0001_pl01_ref_HD_v01.mp4"

    def test_audio(self) -> None:
        assert naming.audio_wav(PLATE, 1) == "MELT0001_pl01_audio_v01.wav"

    def test_aux_still(self) -> None:
        assert naming.aux_still_exr(CHART, 1) == "MELT0001_colorChart_01_4k_v01.exr"

    def test_clean_plate_uses_its_own_element(self) -> None:
        assert naming.raw_sequence_dir(CLEAN, "HD", 3) == "MELT0001_cp01_raw_HD_v03"

    def test_version_is_two_digits(self) -> None:
        assert naming.ref_mp4(PLATE, "4k", 12).endswith("_v12.mp4")

    def test_frame_is_four_digits(self) -> None:
        assert naming.raw_frame(PLATE, "4k", 1, 1240).endswith(".1240.exr")

    def test_aux_still_requires_an_aux(self) -> None:
        with pytest.raises(ValueError):
            naming.aux_still_exr(PLATE, 1)


class TestParseOutputName:
    """QC-151: every deliverable name must read back to what the planner intended."""

    @pytest.mark.parametrize(
        ("name", "kind"),
        [
            ("MELT0001_pl01_raw_4k_v01.1001.exr", "raw_frame"),
            ("MELT0001_pl01_raw_4k_v01", "raw_dir"),
            ("MELT0001_pl01_ref_HD_v01.mp4", "ref_mp4"),
            ("MELT0001_pl01_audio_v01.wav", "audio"),
            ("MELT0001_colorChart_01_4k_v01.exr", "aux_still"),
            ("MELT0001_pl02_wit01_raw_4k_v01.1001.exr", "raw_frame"),
            ("MELT0001_pl02_wit01_ref_HD_v01.mp4", "ref_mp4"),
        ],
    )
    def test_each_example_parses_to_exactly_one_kind(self, name: str, kind: str) -> None:
        parsed = naming.parse_output_name(name)
        assert parsed is not None
        assert parsed.kind == kind
        assert parsed.version == 1

    @pytest.mark.parametrize(
        "name",
        [
            "MELT0001_pl01_raw_4k_v01.1001.exr",
            "MELT0001_pl01_raw_4k_v01",
            "MELT0001_pl01_ref_HD_v01.mp4",
            "MELT0001_pl01_audio_v01.wav",
            "MELT0001_colorChart_01_4k_v01.exr",
            "MELT0001_pl02_wit01_raw_4k_v01",
        ],
    )
    def test_patterns_are_mutually_exclusive(self, name: str) -> None:
        """Section 7 claims a match is unambiguous. Check that directly."""
        matched = [
            kind
            for kind, pattern in naming._output_patterns(naming.DEFAULT_SHOW_PATTERN)
            if pattern.match(name)
        ]
        assert len(matched) == 1, f"{name} matched {matched}"

    def test_raw_frame_fields(self) -> None:
        parsed = naming.parse_output_name("MELT0001_pl01_raw_4k_v01.1001.exr")
        assert parsed is not None
        assert (parsed.shot_code, parsed.elem, parsed.res, parsed.frame) == (
            "MELT0001",
            "pl01",
            "4k",
            1001,
        )

    @pytest.mark.parametrize(
        "name",
        [
            "MELT0001_pl01_raw_4k_v01.part",
            "MELT0001_pl01_ref_HD_v01.mp4.part",
            "MELT0001_pl01_raw_4k_v01.1001.exr.part",
            "notes.txt",
            "MELT0001_pl01_raw_4k.exr",  # no version
            "MELT0001_pl01_raw_8k_v01",  # unknown resolution
            "MELT0001_pl01_cp01_raw_4k_v01",  # only a witness has a plate before it
        ],
    )
    def test_rejects_non_deliverables(self, name: str) -> None:
        assert naming.parse_output_name(name) is None


class TestRoundTrip:
    """Build then parse must recover the same shot, elem, kind, res and version."""

    @pytest.mark.parametrize("res", ["4k", "HD"])
    @pytest.mark.parametrize("version", [1, 7, 99])
    def test_raw_dir(self, res: str, version: int) -> None:
        built = naming.raw_sequence_dir(PLATE, res, version)  # type: ignore[arg-type]
        parsed = naming.parse_output_name(built)
        assert parsed is not None
        assert (parsed.kind, parsed.shot_code, parsed.elem, parsed.res, parsed.version) == (
            "raw_dir",
            PLATE.shot_code,
            PLATE.elem,
            res,
            version,
        )

    @pytest.mark.parametrize("elem_type", naming.ELEMENT_TYPES)
    def test_ref_mp4_for_every_element_type(self, elem_type: str) -> None:
        identity = ShotIdentity(shot_code="MELT0042", kind=elem_type, index="02")
        parsed = naming.parse_output_name(naming.ref_mp4(identity, "4k", 5))
        assert parsed is not None
        assert parsed.shot_code == "MELT0042"
        assert parsed.elem == f"{elem_type}02"
        assert parsed.version == 5

    def test_a_witness_reads_back_with_its_plate(self) -> None:
        identity = ShotIdentity(shot_code="MELT0042", kind="wit", index="01", plate="pl02")
        for built in (naming.raw_sequence_dir(identity, "HD", 3), naming.ref_mp4(identity, "4k", 3)):
            parsed = naming.parse_output_name(built)
            assert parsed is not None
            assert (parsed.shot_code, parsed.elem, parsed.version) == ("MELT0042", "pl02_wit01", 3)

    def test_every_output_frame_of_a_sequence(self) -> None:
        duration = 240
        for offset in range(duration):
            frame = naming.FIRST_OUTPUT_FRAME + offset
            parsed = naming.parse_output_name(naming.raw_frame(PLATE, "4k", 1, frame))
            assert parsed is not None
            assert parsed.frame == frame

    @pytest.mark.parametrize("aux", naming.AUX_NAMES)
    def test_aux_still(self, aux: str) -> None:
        identity = ShotIdentity(shot_code="MELT0001", kind=aux, index="03")
        parsed = naming.parse_output_name(naming.aux_still_exr(identity, 2))
        assert parsed is not None
        assert (parsed.kind, parsed.aux, parsed.aux_index, parsed.version) == (
            "aux_still",
            aux,
            "03",
            2,
        )


class TestPastTheUsualDigits:
    """Review, 2026-11-08: `v100` and a frame above 9999 were written and then not read back,
    so `next_version` ignored them and QC-151 failed. Two digits and four are the least."""

    HDRI = ShotIdentity(shot_code="SECA0009", kind="HDRI", index="01")
    AVID = ShotIdentity(shot_code="INCA5002", kind="avidRef", index="01")

    @pytest.mark.parametrize("version", [100, 123])
    def test_every_name_reads_back_its_three_digit_version(self, version: int) -> None:
        built = [
            naming.raw_sequence_dir(PLATE, "4k", version),
            naming.raw_frame(PLATE, "HD", version, 1001),
            naming.ref_mp4(PLATE, "HD", version),
            naming.audio_wav(PLATE, version),
            naming.aux_still_exr(CHART, version),
            # An HDRI's or LDRI's own copy is no longer written (review, 2026-11-08), but one
            # delivered before 0.5.53 still counts toward the shot's version.
            f"SECA0009_pl01_HDRI01_v{version}.exr",
            f"SECA0009_pl01_LDRI01_v{version}.jpg",
            naming.hdri_prerender_mp4(self.HDRI, version),
            naming.as_is_file(self.AVID, version, ".mp4"),
        ]
        versions = [parsed.version if (parsed := naming.parse_output_name(name)) else None for name in built]
        assert versions == [version] * len(built)
        assert naming.next_version(built) == version + 1

    def test_a_version_under_100_keeps_two_digits(self) -> None:
        assert naming.ref_mp4(PLATE, "HD", 7) == "MELT0001_pl01_ref_HD_v07.mp4"
        assert naming.ref_mp4(PLATE, "HD", 100) == "MELT0001_pl01_ref_HD_v100.mp4"

    def test_a_frame_past_9999_reads_back(self) -> None:
        assert naming.raw_frame(PLATE, "4k", 1, 1001) == "MELT0001_pl01_raw_4k_v01.1001.exr"
        parsed = naming.parse_output_name(naming.raw_frame(PLATE, "4k", 1, 10000))
        assert parsed is not None and parsed.frame == 10000

    def test_a_stringout_s_three_digit_version_reads_back(self) -> None:
        name = naming.stringout_mp4(121, 9, 23, 2026, "danielluckett", 100)
        assert naming.stringout_version(name, 121, 9, 23, 2026, "danielluckett") == 100

    def test_one_digit_is_still_not_a_name_the_tool_wrote(self) -> None:
        assert naming.parse_output_name("MELT0001_pl01_ref_HD_v7.mp4") is None


class TestNextVersion:
    def test_empty_destination_starts_at_one(self) -> None:
        assert naming.next_version([]) == 1

    def test_takes_max_plus_one(self) -> None:
        names = [
            "MELT0001_pl01_raw_4k_v01",
            "MELT0001_pl01_raw_4k_v03",
            "MELT0001_pl01_ref_HD_v02.mp4",
        ]
        assert naming.next_version(names) == 4

    def test_ignores_part_files_and_strays(self) -> None:
        """A .part leftover must never push the version forward."""
        names = ["MELT0001_pl01_raw_4k_v01", "MELT0001_pl01_raw_4k_v09.part", "readme.txt"]
        assert naming.next_version(names) == 2


class TestDeliveryLayout:
    def test_shot_dir(self) -> None:
        assert naming.shot_dir(Path("/d"), PLATE) == Path("/d/MELT/MELT0001")

    def test_reports_sit_beside_shots(self) -> None:
        assert naming.reports_dir(Path("/d"), "MELT") == Path("/d/MELT/_reports")

    def test_an_hdri_copied_before_0_5_53_reads_back_and_counts_as_a_version(self) -> None:
        """User, 2026-10-27: "Lose the underscore. For consistency with all other numbering".
        Nothing writes the copy since 2026-10-30, but one delivered still versions the shot
        (review, 2026-11-08)."""
        hdri = naming.ShotIdentity("SECA0009", naming.HDRI_KIND, "01")
        name = "SECA0009_pl01_HDRI01_v02.exr"
        parsed = naming.parse_output_name(name)
        assert parsed is not None and (parsed.kind, parsed.version, parsed.shot_code) == (
            "hdri",
            2,
            "SECA0009",
        )
        assert naming.shot_label(hdri) == "SECA0009_pl01_HDRI01"
        assert naming.next_version([name]) == 3

    def test_an_hdri_delivered_with_the_old_underscore_still_counts_as_a_version(self) -> None:
        assert naming.next_version(["SECA0009_pl01_HDRI_01_v02.exr", "SECA0009_pl01_LDRI_01_v04.jpg"]) == 5

    @pytest.mark.parametrize("kind", [naming.HDRI_KIND, naming.LDRI_KIND])
    def test_a_pre_render_is_delivered_as_an_mp4_named_as_its_file(self, kind: str) -> None:
        """User, 2026-10-27: the pre-render on the stringout also gets an mp4."""
        identity = naming.ShotIdentity("SECA0009", kind, "02")
        name = naming.hdri_prerender_mp4(identity, 1)
        assert name == f"SECA0009_pl01_{kind}02_v01.mp4"
        parsed = naming.parse_output_name(name)
        assert parsed is not None and (parsed.kind, parsed.aux, parsed.aux_index) == ("hdri_ref", kind, "02")
        with pytest.raises(ValueError):
            naming.hdri_prerender_mp4(PLATE, 1)

    @pytest.mark.parametrize("suffix", [".jpg", ".jpeg", ".png"])
    def test_an_ldri_copied_before_0_5_53_reads_back_under_its_own_extension(self, suffix: str) -> None:
        """User, 2026-10-08: an LDRI was named as the HDRI is, its file copied as it came."""
        ldri = naming.ShotIdentity("SECA0009", naming.LDRI_KIND, "01")
        name = f"SECA0009_pl01_LDRI01_v02{suffix}"
        parsed = naming.parse_output_name(name)
        assert parsed is not None and (parsed.kind, parsed.aux, parsed.version) == ("hdri", "LDRI", 2)
        assert naming.shot_label(ldri) == "SECA0009_pl01_LDRI01"
        assert ldri.is_hdri and ldri.is_ldri and naming.next_version([name]) == 3
        with pytest.raises(ValueError):
            _ = ldri.stem

    def test_an_ldri_was_never_an_exr(self) -> None:
        assert naming.parse_output_name("SECA0009_pl01_LDRI01_v01.exr") is None

    @pytest.mark.parametrize(
        ("written", "kind"),
        [
            ("HDRI", "HDRI"),
            ("hdri", "HDRI"),
            ("LDRI", "LDRI"),
            (" ldri ", "LDRI"),
            ("HDRI2", "HDRI"),
            ("LDRI03", "LDRI"),
            ("HDRI001", None),
            ("LDRIref", None),
            ("pl01", None),
        ],
    )
    def test_hdri_kind_reads_the_shot_type(self, written: str, kind: str | None) -> None:
        assert naming.hdri_kind(written) == kind

    @pytest.mark.parametrize(
        ("written", "index"), [("HDRI", "01"), ("HDRI01", "01"), ("hdri2", "02"), ("LDRI03", "03")]
    )
    def test_the_shot_type_numbers_an_hdri_and_bare_is_01(self, written: str, index: str) -> None:
        """User, 2026-10-27: "Bare HDRI is equal to HDRI01"."""
        assert naming.hdri_index(written) == index

    def test_a_style_frame_is_labelled_by_its_shot_and_has_no_element_stem(self) -> None:
        """User, 2026-10-07: the burn-in reads `SECA0009_styleFrame` (an underscore since 2026-10-13)."""
        style = naming.ShotIdentity("SECA0009", naming.STYLE_FRAME_KIND, "01")
        assert naming.shot_label(style) == "SECA0009_styleFrame"
        with pytest.raises(ValueError):
            _ = style.stem

    def test_an_hdri_has_no_element_stem(self) -> None:
        with pytest.raises(ValueError):
            _ = naming.ShotIdentity("SECA0009", naming.HDRI_KIND, "01").stem

    @pytest.mark.parametrize(
        ("take", "shown"),
        [("2", "SECA0009_pl01_Take_02"), ("12", "SECA0009_pl01_Take_12"), ("1", "SECA0009_pl01"),
         ("", "SECA0009_pl01"), ("A", "SECA0009_pl01")],
    )  # fmt: skip
    def test_a_take_above_1_follows_the_burn_in_label(self, take: str, shown: str) -> None:
        assert naming.take_label("SECA0009_pl01", take) == shown

    @pytest.mark.parametrize("kind", [naming.HDRI_KIND, naming.LDRI_KIND])
    def test_an_hdri_or_ldri_carries_its_number_and_no_take(self, kind: str) -> None:
        """User, 2026-10-27: `SECA0009_pl01_LDRI02`, with no Take after it."""
        identity = naming.ShotIdentity("SECA0009", kind, "02")
        label = naming.shot_label(identity)
        assert naming.take_label(label, "3", identity) == f"SECA0009_pl01_{kind}02"

    def test_the_user_folders_sit_at_the_delivery_root(self) -> None:
        assert naming.user_dirs(Path("/d")) == [Path("/d/User_Generated"), Path("/d/User_Uploads")]

    def test_the_user_folders_never_count_as_a_version(self) -> None:
        assert naming.next_version(list(naming.USER_FOLDERS)) == 1


class TestShowPatternProblem:
    """Review, 2026-11-08: one check for Settings and the command line alike."""

    @pytest.mark.parametrize("pattern", ["[A-Z", "SEC(A", "(?P<show>[A-Z]{4})", "a)b"])
    def test_an_unusable_pattern_says_why(self, pattern: str) -> None:
        assert naming.show_pattern_problem(pattern)

    @pytest.mark.parametrize("pattern", ["", "[A-Z]{2,6}", "[a-z]{2}", "MELT|BRIK"])
    def test_a_usable_one_is_none(self, pattern: str) -> None:
        assert naming.show_pattern_problem(pattern) is None


class TestAShowWithADigit:
    """Review, 2026-11-11: a custom pattern can allow a digit in the show (`[A-Z]{2}\\d?`).
    The shot number is always four digits, so the show is everything before them."""

    def test_the_show_is_what_the_parser_says(self) -> None:
        pattern = r"[A-Z]{2}\d?"
        assert naming.parse_shot_code("AB10001", pattern) == ("AB1", "0001")
        identity = ShotIdentity("AB10001", "pl", "01")
        assert identity.show == "AB1"
        assert naming.shot_dir(Path("/d"), identity) == Path("/d/AB1/AB10001")


class TestTheRetiredRe:
    """Review, 2026-11-11: `re`, the recon plate before 2026-10-27, had no read pattern, so a
    shot's old `re01` deliverables did not count toward its next version."""

    @pytest.mark.parametrize(
        "name",
        ["MELT0001_re01_raw_4k_v02", "MELT0001_re01_ref_HD_v02.mp4", "MELT0001_re01_audio_v02.wav"],
    )
    def test_an_old_re_name_counts_as_a_version(self, name: str) -> None:
        assert naming.next_version([name]) == 3

    def test_recon_is_not_read_as_re(self) -> None:
        assert naming.parse_output_name("MELT0001_recon01_raw_4k_v02") is None

    def test_nothing_builds_an_re_name(self) -> None:
        assert "re" not in naming.ELEMENT_TYPES
        assert naming.parse_shot_type("re01") is None


class TestReportNames:
    """Review, 2026-11-11: the three report names were f-strings in exports and fixit, and a
    batch name went in as it was: `melt/day1` made a folder and `:` fails on Windows."""

    WHEN = date(2026, 9, 11)

    def test_the_three_names(self) -> None:
        assert naming.qc_log_xlsx("melt", self.WHEN) == "qc_ingest_log_melt_20260911.xlsx"
        assert naming.shot_tracker_xlsx("melt", self.WHEN) == "shot_tracker_melt_20260911.xlsx"
        assert naming.fixit_report_html("melt", self.WHEN) == "fixit_report_melt_20260911.html"

    @pytest.mark.parametrize("bad", ["melt/day1", "melt\\day1", 'a<b>c:d"e|f?g*h'])
    def test_a_batch_name_cannot_make_a_folder_or_fail_on_windows(self, bad: str) -> None:
        for name in (
            naming.qc_log_xlsx(bad, self.WHEN),
            naming.shot_tracker_xlsx(bad, self.WHEN),
            naming.fixit_report_html(bad, self.WHEN),
        ):
            assert not set(name) & set('<>:"/\\|?*'), name
            assert Path(name).name == name

    def test_a_plain_name_is_left_as_it_is(self) -> None:
        assert naming.report_batch_name("melt_day 1") == "melt_day 1"
