"""Application settings. `core/settings.py`, M5.1.

A settings file is disposable in a way a batch file is not, and these pin that
difference: nothing here raises for a bad file, and nothing here loses a key it did not
recognise.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

import pytest

from proingest.core import exr, ffmpeg, logsetup, settings
from proingest.core.models import DEFAULT_WORKERS


class TestRoundTrip:
    def test_what_was_saved_is_what_loads(self, tmp_path: Path) -> None:
        path = tmp_path / "settings.json"
        saved = settings.AppSettings(window_geometry="Z2VvbQ==", window_state="c3RhdGU=")
        settings.save(saved, path)
        assert settings.load(path) == saved

    def test_the_folder_is_created_on_first_save(self, tmp_path: Path) -> None:
        """First run has no Application Support folder for this app yet."""
        path = tmp_path / "ProIngest" / "settings.json"
        settings.save(settings.AppSettings(), path)
        assert path.is_file()

    def test_a_rewrite_leaves_no_temp_file_behind(self, tmp_path: Path) -> None:
        """Written to a temp name and renamed, the same rule as a deliverable."""
        path = tmp_path / "settings.json"
        settings.save(settings.AppSettings(window_geometry="first"), path)
        settings.save(settings.AppSettings(window_geometry="second"), path)
        assert settings.load(path).window_geometry == "second"
        assert list(tmp_path.iterdir()) == [path]

    def test_the_two_advanced_fields_survive(self, tmp_path: Path) -> None:
        """M5.8.3. The level is stored by name, because a settings file is sometimes read."""
        path = tmp_path / "settings.json"
        saved = settings.AppSettings(log_level="Debug", ffmpeg_path="/opt/ffmpeg")
        settings.save(saved, path)
        assert settings.load(path).log_level == "Debug"
        assert settings.load(path).ffmpeg_path == "/opt/ffmpeg"
        assert json.loads(path.read_text())["log_level"] == "Debug"

    def test_a_level_the_file_names_wrongly_reads_back_as_the_default(self, tmp_path: Path) -> None:
        """A hand edit, or a later version's level this one does not know. Not an error."""
        path = tmp_path / "settings.json"
        path.write_text(json.dumps({"schema_version": 1, "log_level": "Chatty"}))
        assert settings.load(path).log_level == logsetup.name_of(logsetup.DEFAULT_LEVEL)

    def test_a_file_written_before_the_advanced_section_existed_logs_normally(self, tmp_path: Path) -> None:
        path = tmp_path / "settings.json"
        path.write_text(json.dumps({"schema_version": 1}))
        loaded = settings.load(path)
        assert loaded.log_level == logsetup.name_of(logsetup.DEFAULT_LEVEL)
        assert loaded.ffmpeg_path == ""

    def test_the_collapsed_metadata_sections_survive(self, tmp_path: Path) -> None:
        """Titles rather than indexes, so reordering the sections cannot collapse a
        different one the next time the window opens (UI_SPEC section 12.1)."""
        path = tmp_path / "settings.json"
        settings.save(settings.AppSettings(metadata_collapsed=["Range", "Turnover"]), path)
        assert settings.load(path).metadata_collapsed == ["Range", "Turnover"]

    def test_a_file_written_before_the_pane_existed_collapses_nothing(self, tmp_path: Path) -> None:
        path = tmp_path / "settings.json"
        path.write_text(json.dumps({"schema_version": settings.SCHEMA_VERSION}))
        assert settings.load(path).metadata_collapsed == []

    def test_what_the_settings_page_edits_survives(self, tmp_path: Path) -> None:
        """M5.7.2's five fields, additive, so the schema version does not move."""
        path = tmp_path / "settings.json"
        settings.save(
            settings.AppSettings(
                workers=9,
                show_pattern="ABC",
                path_map={"G:/media": "/Volumes/drive"},
                rules={"min_duration_frames": 11},
            ),
            path,
        )
        loaded = settings.load(path)
        assert loaded.workers == 9
        assert loaded.show_pattern == "ABC"
        assert loaded.path_map == {"G:/media": "/Volumes/drive"}
        assert loaded.rules == {"min_duration_frames": 11}

    def test_the_two_output_fields_survive(self, tmp_path: Path) -> None:
        """M5.12, additive for the same reason: the schema version does not move."""
        path = tmp_path / "settings.json"
        settings.save(settings.AppSettings(reference_crf=23, exr_compression_level=60), path)
        loaded = settings.load(path)
        assert (loaded.reference_crf, loaded.exr_compression_level) == (23, 60)

    def test_a_file_written_before_the_output_section_existed_delivers_the_spec(self, tmp_path: Path) -> None:
        """A settings file that predates the section has to read back as the spec values."""
        path = tmp_path / "settings.json"
        path.write_text(json.dumps({"schema_version": settings.SCHEMA_VERSION}))
        loaded = settings.load(path)
        assert loaded.reference_crf == ffmpeg.REFERENCE_CRF
        assert loaded.exr_compression_level == exr.DWA_COMPRESSION_LEVEL

    def test_a_file_written_before_the_settings_page_existed_reads_back_bare(self, tmp_path: Path) -> None:
        """`workers` has to read back as what the tool would have done anyway."""
        path = tmp_path / "settings.json"
        path.write_text(json.dumps({"schema_version": settings.SCHEMA_VERSION}))
        loaded = settings.load(path)
        assert loaded.workers == DEFAULT_WORKERS
        assert loaded.show_pattern == ""
        assert loaded.path_map == {} and loaded.rules == {}

    def test_the_schema_version_is_written(self, tmp_path: Path) -> None:
        path = tmp_path / "settings.json"
        settings.save(settings.AppSettings(), path)
        assert json.loads(path.read_text())["schema_version"] == settings.SCHEMA_VERSION


class TestAFileThatCannotBeUsed:
    """None of these raise. Refusing to launch over a preferences file is the worse bug."""

    def test_no_file_at_all_is_the_first_run(self, tmp_path: Path) -> None:
        assert settings.load(tmp_path / "nothing.json") == settings.AppSettings()

    def test_a_corrupt_file_falls_back_and_says_so(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        path = tmp_path / "settings.json"
        path.write_text("{ this is not json")
        with caplog.at_level(logging.WARNING):
            assert settings.load(path) == settings.AppSettings()
        assert "could not be read" in caplog.text

    def test_json_that_is_not_an_object_falls_back(self, tmp_path: Path) -> None:
        path = tmp_path / "settings.json"
        path.write_text("[1, 2, 3]")
        assert settings.load(path) == settings.AppSettings()

    @pytest.mark.parametrize(
        "content",
        ['{"workers": "lots"}', '{"workers": null}', '{"path_map": [1, 2]}', '{"metadata_collapsed": 5}'],
    )
    def test_a_value_of_the_wrong_type_falls_back(self, tmp_path: Path, content: str) -> None:
        path = tmp_path / "settings.json"
        path.write_text(content)
        assert settings.load(path) == settings.AppSettings()

    @pytest.mark.parametrize(
        ("key", "bad"),
        [("workers", "four"), ("workers", None), ("reference_crf", [18]), ("metadata_collapsed", 5)],
    )
    def test_one_bad_field_is_its_default_and_the_rest_still_load(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture, key: str, bad: object
    ) -> None:
        """Review, 2026-11-08: one wrong-typed field made the whole file read as defaults, and
        the next save then wrote away the path map, the rules, the show pattern, the ffmpeg
        override and every key a newer build wrote."""
        path = tmp_path / "settings.json"
        kept = {
            "path_map": {"G:\\": "/Volumes/GoogleDrive/"},
            "rules": {"qc": {"max_frames": 300}},
            "show_pattern": "[A-Z]{4}",
            "ffmpeg_path": "/opt/ffmpeg",
            "spare": {"from": "a newer build"},
        }
        path.write_text(json.dumps({**kept, key: bad}))
        with caplog.at_level(logging.WARNING):
            loaded = settings.load(path)
        assert getattr(loaded, key) == getattr(settings.AppSettings(), key)
        assert key in caplog.text
        settings.save(loaded, path)
        written = json.loads(path.read_text())
        assert {name: written[name] for name in kept} == kept

    def test_a_missing_key_takes_its_default(self, tmp_path: Path) -> None:
        path = tmp_path / "settings.json"
        path.write_text(json.dumps({"schema_version": 1}))
        assert settings.load(path).window_geometry == ""


class TestADowngrade:
    def test_a_key_this_version_does_not_know_survives_a_save(self, tmp_path: Path) -> None:
        """An older build opening a newer build's file must not delete what it cannot read."""
        path = tmp_path / "settings.json"
        path.write_text(json.dumps({"schema_version": 99, "delivery_root": "/deliveries"}))
        loaded = settings.load(path)
        settings.save(loaded, path)
        assert json.loads(path.read_text())["delivery_root"] == "/deliveries"

    def test_the_unknown_keys_do_not_overwrite_the_known_ones(self, tmp_path: Path) -> None:
        """A key this version owns is written from the field, whatever the file said."""
        path = tmp_path / "settings.json"
        path.write_text(json.dumps({"window_geometry": "old", "spare": 1}))
        loaded = settings.load(path)
        loaded.window_geometry = "new"
        settings.save(loaded, path)
        written = json.loads(path.read_text())
        assert (written["window_geometry"], written["spare"]) == ("new", 1)


class TestTheLastFolder:
    """Where the file choosers open when the batch cannot say (UI_SPEC section 11)."""

    def test_it_survives_a_save_and_a_load(self, tmp_path: Path) -> None:
        path = tmp_path / "settings.json"
        settings.save(settings.AppSettings(last_folder="/Volumes/drive/turnovers"), path)
        assert settings.load(path).last_folder == "/Volumes/drive/turnovers"

    def test_a_first_run_has_none_and_guesses_none(self) -> None:
        """A wrong guess opens somewhere plausible and empty, which reads as the folder
        being wrong rather than as nothing having been chosen yet."""
        assert settings.AppSettings().last_folder == ""


class TestANumberOutOfRange:
    """Review, 2026-11-11: a number of the right type but outside what the Settings page
    accepts (a hand edit) reads back as its default, the same as a wrong type."""

    @pytest.mark.parametrize(
        ("key", "bad"),
        [
            ("workers", 0),
            ("workers", 33),
            ("reference_crf", -1),
            ("reference_crf", 52),
            ("exr_compression_level", -1),
            ("exr_compression_level", 201),
        ],
    )
    def test_it_reads_as_the_default(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture, key: str, bad: int
    ) -> None:
        path = tmp_path / "settings.json"
        path.write_text(json.dumps({key: bad, "show_pattern": "[A-Z]{4}"}))
        with caplog.at_level(logging.WARNING):
            loaded = settings.load(path)
        assert getattr(loaded, key) == getattr(settings.AppSettings(), key)
        assert loaded.show_pattern == "[A-Z]{4}"
        assert key in caplog.text

    @pytest.mark.parametrize(
        ("key", "edge"), [("workers", 1), ("workers", 32), ("reference_crf", 0), ("reference_crf", 51)]
    )
    def test_the_edges_are_kept(self, tmp_path: Path, key: str, edge: int) -> None:
        path = tmp_path / "settings.json"
        path.write_text(json.dumps({key: edge}))
        assert getattr(settings.load(path), key) == edge

    def test_the_ranges_are_the_settings_pages(self) -> None:
        """One range per field: the page's spin box and the loader must agree."""
        from proingest.ui import settings_form

        fields = {f.key: f for section in settings_form.sections(ask=True) for f in section.fields}
        for name, (low, high) in settings.RANGES.items():
            field = fields[f"app.{name}"]
            assert (field.minimum, field.maximum) == (low, high), name


class TestASaveThatCannotFinish:
    """Review, 2026-11-11: on Windows a settings.json something holds open refused the
    rename once and left `settings.json.part` beside it."""

    def test_a_held_file_is_waited_for(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        from proingest.core import atomic

        monkeypatch.setattr(atomic, "PATIENCE", (0.0,))
        path = tmp_path / "settings.json"
        real = Path.replace
        refusals = iter([PermissionError("held")])

        def replace_once_refused(self: Path, target: Path) -> Path:
            for refusal in refusals:
                raise refusal
            return real(self, target)

        monkeypatch.setattr(Path, "replace", replace_once_refused)
        settings.save(settings.AppSettings(window_geometry="new"), path)
        assert settings.load(path).window_geometry == "new"
        assert list(tmp_path.iterdir()) == [path]

    def test_a_rename_that_never_succeeds_leaves_no_temp(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from proingest.core import atomic

        monkeypatch.setattr(atomic, "PATIENCE", (0.0,))

        def refuse(self: Path, target: Path) -> Path:
            raise PermissionError("held")

        monkeypatch.setattr(Path, "replace", refuse)
        with pytest.raises(OSError):
            settings.save(settings.AppSettings(), tmp_path / "settings.json")
        assert list(tmp_path.iterdir()) == []

    def test_a_write_that_fails_leaves_no_temp(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        real = Path.write_text

        def write_half(self: Path, data: str, *args: object, **kwargs: object) -> int:
            real(self, data[:5], encoding="utf-8")
            raise OSError("disk full")

        monkeypatch.setattr(Path, "write_text", write_half)
        with pytest.raises(OSError):
            settings.save(settings.AppSettings(), tmp_path / "settings.json")
        assert list(tmp_path.iterdir()) == []
