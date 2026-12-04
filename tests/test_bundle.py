"""What goes into the frozen app (M7).

These cover `build/bundle.py`, which exists so that the contents of the bundle are
checkable at all: a PyInstaller `.spec` is executed rather than imported, so nothing
otherwise reads it and a mistake in it ships rather than failing a build.

The tests worth having here are the ones that pin a packaging decision against the code
that depends on it, so that moving one without the other fails in the suite rather than
in a delivered app. Whether the bundle actually *works* is not answerable from here and
is `build/smoke_test.py`'s job, which the packaging CI job runs against a real build.
"""

from __future__ import annotations

import tomllib
from datetime import date
from pathlib import Path

import pytest

from build import build, bundle, fetch_ffmpeg
from proingest import __version__
from proingest.core import expiry, ffmpeg, stringout
from proingest.core.assistant import knowledge

DARWIN = bundle.MACOS
WINDOWS = bundle.WINDOWS
LINUX = "linux"


class TestVersion:
    def test_the_package_and_pyproject_agree(self) -> None:
        """The dmg is named from one and the About box reads the other.

        They are two literals in two files, so nothing but this stops them drifting,
        and the symptom of drift is an installer whose filename disagrees with the
        version printed inside every QC log it produces.
        """
        pyproject = tomllib.loads((bundle.REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        assert bundle.version() == pyproject["project"]["version"] == __version__


class TestBinaries:
    def test_the_bundled_ffmpeg_lands_where_core_looks_for_it(self) -> None:
        """`core/ffmpeg.py` resolves its bundled pair relative to its own `__file__`,
        which in a frozen app is inside the bundle. Laying the binaries out anywhere
        else gives an app that starts and then cannot probe a single file."""
        assert bundle.REPO_ROOT / bundle.FFMPEG_DIR == ffmpeg.BUNDLED_DIR

    def test_the_pair_is_the_pair_core_resolves(self) -> None:
        assert set(bundle.FFMPEG_TOOLS) == {"ffmpeg", "ffprobe"}

    def test_macos_collects_both_tools(self) -> None:
        destinations = {Path(source).name: dest for source, dest in bundle.binaries(DARWIN)}
        assert set(destinations) == set(bundle.FFMPEG_TOOLS)
        assert set(destinations.values()) == {str(bundle.FFMPEG_DIR)}

    def test_windows_collects_both_exes(self) -> None:
        destinations = {Path(source).name: dest for source, dest in bundle.binaries(WINDOWS)}
        assert set(destinations) == {"ffmpeg.exe", "ffprobe.exe"}
        assert set(destinations.values()) == {str(bundle.FFMPEG_DIR)}

    def test_the_names_are_the_ones_core_resolves(self) -> None:
        """`core/ffmpeg.py` adds `.exe` itself on Windows; the bundle has to agree."""
        assert bundle.ffmpeg_files(WINDOWS) == ["ffmpeg.exe", "ffprobe.exe"]
        assert bundle.ffmpeg_files(DARWIN) == ["ffmpeg", "ffprobe"]
        assert set(bundle.SHIPPED_PLATFORMS) == ffmpeg.BUNDLED_PLATFORMS

    def test_no_binaries_on_linux(self) -> None:
        """The bundle holds Mach-O or Windows executables and `core/ffmpeg.py` skips it on
        Linux, so collecting it there would be 132 MB in an artifact that cannot run it."""
        assert bundle.binaries(LINUX) == []


class TestDatas:
    def sources(self, platform: str) -> list[str]:
        return [source for source, _ in bundle.datas(platform)]

    def test_the_stylesheet_is_collected(self) -> None:
        """`ui/app.py` treats a missing theme as survivable on purpose, so nothing at
        run time would report its absence: it would simply ship looking wrong."""
        assert str(bundle.REPO_ROOT / "proingest" / "ui" / "theme.qss") in self.sources(LINUX)

    @pytest.mark.parametrize("platform", [LINUX, DARWIN, WINDOWS])
    def test_the_burn_in_font_and_its_licence_ship_everywhere(self, platform: str) -> None:
        """`core/stringout.py` reads it by path; without it every stringout is QC-142."""
        wanted = {str(bundle.REPO_ROOT / bundle.FONTS_DIR / name) for name in bundle.FONT_FILES}
        assert wanted <= set(self.sources(platform))
        assert all(Path(source).is_file() for source in wanted)
        assert stringout.FONT == bundle.REPO_ROOT / bundle.FONTS_DIR / "OpenSans-Regular.ttf"

    def test_the_release_date_ships_where_expiry_reads_it(self) -> None:
        """Listed even before a build writes it, so PyInstaller fails a build that forgot."""
        assert (str(bundle.REPO_ROOT / bundle.RELEASE_FILE), str(bundle.RELEASE_FILE.parent)) in bundle.datas(
            LINUX
        )
        assert bundle.REPO_ROOT / bundle.RELEASE_FILE == expiry.RELEASE_FILE

    def test_a_build_stamps_its_own_date(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(build, "REPO_ROOT", tmp_path)
        (tmp_path / bundle.RELEASE_FILE).parent.mkdir(parents=True)
        written = build.stamp_release(date(2026, 10, 5))
        assert expiry.read_stamp(written) == expiry.Expiry(date(2026, 10, 5))

    def test_ask_s_docs_ship_on_the_mac_only(self) -> None:
        """Ask reads them by path from `docs/` beside the package, the repo's own layout."""
        assert bundle.ASK_DOCS == knowledge.SEARCHED
        mac = {(src, dest) for src, dest in bundle.datas(DARWIN) if "/docs/" in src.replace("\\", "/")}
        for name in bundle.ASK_DOCS:
            source = bundle.REPO_ROOT / "docs" / name
            assert source.is_file()
            assert (str(source), str((Path("docs") / name).parent)) in mac
        assert knowledge.DOCS_DIR == bundle.REPO_ROOT / "docs"
        assert not any("/docs/" in src.replace("\\", "/") for src in self.sources(WINDOWS))

    def test_opentimelineio_is_not_bundled(self) -> None:
        """Gone 2026-09-23: `clf.read_final_edl` reads the EDL, and nothing imports otio."""
        assert not any("otio" in name or "opentimelineio" in name for name in self.sources(LINUX))

    @pytest.mark.parametrize("platform", [DARWIN, WINDOWS])
    def test_ffmpeg_s_licence_ships_with_the_binaries(self, platform: str) -> None:
        names = {Path(source).name for source in self.sources(platform)}
        assert {"LICENSE.ffmpeg.txt", "PROVENANCE.md"} <= names
        assert not {"LICENSE.ffmpeg.txt", "PROVENANCE.md"} & {
            Path(source).name for source in self.sources(LINUX)
        }


class TestHiddenImports:
    def test_there_are_none_since_otio_went(self) -> None:
        assert bundle.hidden_imports() == []


class TestAsk:
    """mlx goes in only where Ask can run, and its Metal library stays beside its dylib."""

    def test_nothing_of_ask_is_bundled_off_a_mac(self) -> None:
        for platform in ("linux", bundle.WINDOWS):
            assert not bundle.ask_bundled(platform)
            assert bundle.ask_binaries(platform) == [] and bundle.hidden_imports(platform) == []

    def test_a_mac_without_the_ask_extra_bundles_none_of_it(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr("importlib.util.find_spec", lambda name: None)
        assert not bundle.ask_bundled(bundle.MACOS)

    def test_the_dylibs_and_the_metallib_go_to_one_folder(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        lib = tmp_path / "mlx" / "lib"
        lib.mkdir(parents=True)
        for name in ("libmlx.dylib", "libjaccl.dylib", bundle.METALLIB):
            (lib / name).write_bytes(b"x")
        spec = type("Spec", (), {"submodule_search_locations": [str(tmp_path / "mlx")]})()
        monkeypatch.setattr("importlib.util.find_spec", lambda name: spec)
        collected = bundle.ask_binaries(bundle.MACOS)
        assert [Path(source).name for source, _ in collected] == [
            "libjaccl.dylib",
            "libmlx.dylib",
            bundle.METALLIB,
        ]
        assert {target for _, target in collected} == {str(bundle.MLX_LIB)}

    def test_the_modules_mlx_lm_loads_by_name_are_listed(self) -> None:
        assert "mlx_lm.models" in bundle.ASK_MODULES and "mlx_lm.tool_parsers" in bundle.ASK_MODULES
        # mlx's extension imports `mlx._reprlib_fix` by name at start (phase 0, 2026-12-03).
        assert "mlx" in bundle.ASK_MODULES


class TestTheMetallibCheck:
    def app(self, tmp_path: Path, *folders: str, metallib: tuple[str, ...] = ()) -> Path:
        app = tmp_path / "ProIngest.app"
        for folder in folders:
            (app / folder).mkdir(parents=True, exist_ok=True)
            (app / folder / "libmlx.dylib").write_bytes(b"x")
        for folder in metallib:
            (app / folder).mkdir(parents=True, exist_ok=True)
            (app / folder / bundle.METALLIB).write_bytes(b"x")
        return app

    def test_a_metallib_beside_each_dylib_passes(self, tmp_path: Path) -> None:
        lib = "Contents/Frameworks/mlx/lib"
        assert build.check_mlx(self.app(tmp_path, lib, metallib=(lib,))) == [
            tmp_path / "ProIngest.app" / lib / "libmlx.dylib"
        ]

    def test_a_symlinked_metallib_counts(self, tmp_path: Path) -> None:
        app = self.app(tmp_path, "Contents/Frameworks/mlx/lib", metallib=("Contents/Resources/mlx/lib",))
        (app / "Contents/Frameworks/mlx/lib" / bundle.METALLIB).symlink_to(
            app / "Contents/Resources/mlx/lib" / bundle.METALLIB
        )
        assert len(build.check_mlx(app)) == 1

    def test_a_second_copy_without_one_stops_the_build(self, tmp_path: Path) -> None:
        lib = "Contents/Frameworks/mlx/lib"
        app = self.app(tmp_path, lib, "Contents/Frameworks", metallib=(lib,))
        with pytest.raises(build.BuildError, match=r"not beside Contents/Frameworks/libmlx\.dylib"):
            build.check_mlx(app)

    def test_no_dylib_at_all_stops_the_build(self, tmp_path: Path) -> None:
        with pytest.raises(build.BuildError, match=r"no libmlx\.dylib"):
            build.check_mlx(self.app(tmp_path))


class TestInfoPlist:
    def test_it_carries_the_identifier_and_the_version(self) -> None:
        plist = bundle.info_plist()
        assert plist["CFBundleIdentifier"] == bundle.BUNDLE_IDENTIFIER
        assert plist["CFBundleShortVersionString"] == bundle.version()

    def test_it_claims_retina_and_a_floor_macos(self) -> None:
        plist = bundle.info_plist()
        assert plist["NSHighResolutionCapable"] is True
        assert plist["LSMinimumSystemVersion"] == bundle.MINIMUM_MACOS


class TestEntryPoint:
    def test_freeze_support_is_called_before_main(self) -> None:
        """`build/entry.py` exists for this one line, and reading it against the
        standard library says it is a no-op off Windows. It is not: PyInstaller's
        runtime hook rebinds the name. Deleting it costs a packaged app that opens a
        new window per worker instead of rendering, which no test but this one and the
        smoke test would notice.
        """
        source = (bundle.REPO_ROOT / "build" / "entry.py").read_text(encoding="utf-8")
        assert source.index("freeze_support()") < source.index("main()")


class TestTheInstaller:
    def test_each_shipped_platform_has_one_and_linux_none(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(build, "build_dmg", lambda version: Path(f"{version}.dmg"))
        monkeypatch.setattr(build, "build_setup", lambda version: Path(f"{version}.exe"))
        assert build.build_installer("1.0", DARWIN) == Path("1.0.dmg")
        assert build.build_installer("1.0", WINDOWS) == Path("1.0.exe")
        assert build.build_installer("1.0", LINUX) is None

    def test_the_setup_exe_is_named_as_the_inno_script_names_it(self) -> None:
        """`build.py` checks for the file `proingest.iss` writes, so the two must agree."""
        script = build.INSTALLER_SCRIPT.read_text(encoding="utf-8")
        assert "OutputBaseFilename=ProIngest-Setup-{#AppVersion}" in script
        assert build.setup_path("0.5.50").name == "ProIngest-Setup-0.5.50.exe"

    def test_it_installs_per_user_for_the_exe_the_build_makes(self) -> None:
        """No administrator rights, as a dmg needs none; and the shortcuts point at the
        executable PyInstaller writes, not at a name that only looks right."""
        script = build.INSTALLER_SCRIPT.read_text(encoding="utf-8")
        assert "PrivilegesRequired=lowest" in script
        assert f"{{app}}\\{build.executable_path(WINDOWS).name}" in script

    def test_a_missing_ffmpeg_stops_a_windows_build(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(build, "REPO_ROOT", tmp_path)
        with pytest.raises(build.BuildError, match=r"ffprobe\.exe, LICENSE\.ffmpeg\.txt missing"):
            build.check_ffmpeg(WINDOWS)
        build.check_ffmpeg(LINUX)

    def test_a_stale_ffmpeg_stops_a_build(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """Review, 2026-11-08: the check tested only that the files existed, so a manual
        build could package binaries from an older lock. They must hash as the lock says."""
        monkeypatch.setattr(build, "REPO_ROOT", tmp_path)
        spec = fetch_ffmpeg.load_spec(WINDOWS)
        folder = tmp_path / bundle.FFMPEG_DIR
        folder.mkdir(parents=True)
        for entry in spec["downloads"]:
            (folder / entry["dest_name"]).write_bytes(b"an older build")
        with pytest.raises(build.BuildError, match="not the pinned build"):
            build.check_ffmpeg(WINDOWS)
