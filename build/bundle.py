"""What goes into the frozen bundle, kept out of the `.spec` file so it can be checked.

A PyInstaller spec is *executed*, not imported, so neither `ruff` nor `mypy` nor the
suite ever sees one. That makes it the worst possible home for a decision, because a
mistake in it does not fail a build: it ships an app with a file missing and surfaces
the first time a user opens a turnover. So everything with a judgement in it lives
here, in a normal module the linters and `tests/test_bundle.py` do see, and
`build/proingest.spec` is a six line shim that calls it.

Nothing here imports PySide6, OpenEXR or OpenColorIO. PyInstaller's own analysis finds
those by following the imports from the entry script; what this module supplies is only
the three kinds of thing that analysis *cannot* find - data files, package metadata,
and modules reached by name at run time.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent

APP_NAME = "ProIngest"
"""The `.app` and the executable inside it. `ui/paths.py` builds the settings folder
from `QApplication.applicationName()` rather than from this, so the two are independent
by design and the app data folder does not move if the bundle is ever renamed."""

BUNDLE_IDENTIFIER = "io.github.shango.proingest"
"""`CFBundleIdentifier`, and it deliberately names nobody.

PACKAGING.md used to specify `com.<studio>.proingest`. **The studio is not to be named
in anything that ships** (OQ-52, answered 2026-09-13), and it does not have to be: an
identifier only has to be unique and never change. Apple does not verify that whoever
registers one owns the domain in it, so reverse-DNS here is a convention for avoiding
collisions rather than a claim of ownership that has to be true.

`io.github.<user>.<app>` is the established form for a project whose only namespace is
its repository, and this one is `github.com/shango/ProIngest`. It is unique because
GitHub usernames are, it belongs to someone who actually controls it, and the only name
in it is the account that already owns the repo. Nothing about the production, the
studio or the show appears in a built app: the identifier is this, the visible name is
`APP_NAME`, and the only show code anywhere in `proingest/` is `MELT` in two docstrings,
which is the synthetic fixture show.

**Do not change it once a build has reached the editor.** macOS keys folder access
grants and its own application register off this string, so a later change means being
asked again for every folder already approved, and means re-notarizing if OQ-9 is ever
answered with a Developer ID. Settings, window state and logs are unaffected either way:
`ui/paths.py` builds those paths from the application *name*."""

MACOS = "darwin"

WINDOWS = "win32"

SHIPPED_PLATFORMS = (MACOS, WINDOWS)
"""Where a bundle is a product, with a pinned ffmpeg inside it. A Linux build is the spec
check CI runs and nobody installs (`build/build.py`)."""

ASK_DOCS = (
    "RESOLVE_FIXES.md",
    "FAILED_RUNS.md",
    "WORKFLOW.md",
    "guide/quickstart.md",
    "guide/reference.md",
    "guide/install.md",
    "QC_RULES.md",
    "NAMING_SPEC.md",
)
"""The pages Ask reads (`core/assistant/knowledge.SEARCHED`, a test keeps the two equal),
shipped under `docs/` beside the package as in the repo. macOS only: Ask is (OQ-111)."""

ASK_MODULES = (
    "mlx",
    "mlx_lm.models",
    "mlx_lm.tool_parsers",
    "mlx_lm.chat_templates",
    "mlx_lm.processors",
    "mlx_lm.kernels",
)
"""mlx-lm's packages it imports by name at run time (`importlib.import_module` in its
`utils.py` and `tokenizer_utils.py`, 0.32.2): the model's architecture from its
`config.json`, the tool parser and chat template its tokenizer names. Import analysis
cannot follow those, so every module in them is listed.

And all of `mlx`: its compiled `core` imports `mlx._reprlib_fix` when it starts, which no
`import` statement shows. Without it the frozen app's `--ask-mlx-check` failed on the runner
with "No module named 'mlx._reprlib_fix'" while the same check passed unfrozen (phase 0 run
47112910258, 2026-12-03)."""

MLX_LIB = Path("mlx") / "lib"
"""Where the mlx-metal wheel puts `libmlx.dylib` and `mlx.metallib`, side by side: mlx looks
for its Metal library beside the dylib it was loaded from (plan V1)."""

METALLIB = "mlx.metallib"

MINIMUM_MACOS = "12.0"
"""`LSMinimumSystemVersion`. PySide6 6.7's own floor, per PACKAGING.md."""

FONTS_DIR = Path("proingest") / "resources" / "fonts"
FONT_FILES = ("OpenSans-Regular.ttf", "OFL.txt")

FFMPEG_DIR = Path("proingest") / "resources" / "ffmpeg"
"""Where `core/ffmpeg.py` looks, relative to the package root.

`BUNDLED_DIR` there is `Path(__file__).parent.parent / "resources" / "ffmpeg"`, and in a
frozen bundle `__file__` is `<sys._MEIPASS>/proingest/core/ffmpeg.py`, so laying the
binaries out under the same relative path is what makes that resolution work unchanged.
"""

FFMPEG_TOOLS = ("ffmpeg", "ffprobe")


def ffmpeg_files(platform: str = sys.platform) -> list[str]:
    """The two binaries' file names as this platform spells them: `.exe` on Windows."""
    suffix = ".exe" if platform == WINDOWS else ""
    return [f"{tool}{suffix}" for tool in FFMPEG_TOOLS]


RELEASE_FILE = Path("proingest") / "resources" / "release.txt"
"""The build's date, which `core/expiry.py` counts a month from. `build.py` writes it."""


def version() -> str:
    """The version the bundle is stamped with, read from the package itself.

    `proingest/__init__.py` is a single assignment with no imports behind it, so this
    costs nothing and cannot fail for a missing dependency. `tests/test_bundle.py` pins
    it equal to `pyproject.toml`'s, which is what stops a dmg from being named after a
    version the About box does not agree with.
    """
    from proingest import __version__

    return __version__


def datas(platform: str = sys.platform) -> list[tuple[str, str]]:
    """Files PyInstaller's import analysis cannot find by following imports.

    Two groups:

    - `theme.qss`, read by `ui/app.py` with `Path(__file__).parent`. Its absence is not
      fatal there by design, which is exactly why it has to be listed: a missing
      stylesheet would ship as an app that merely looks wrong.
    - ffmpeg's licence and provenance, which ship beside the binaries or not at all.
    - The stringout's burn-in font and its OFL licence (`core/stringout.py`, 2026-09-25),
      read by path: without it every stringout fails QC-142, so it ships on every platform.
    - Ask's docs, on macOS only (`ASK_DOCS`), read by path by `core/assistant/knowledge.py`.
    - The release date `build.py` stamps (`core/expiry.py`, 2026-10-05). Without it the
      app never expires, so it is listed whether or not it is there yet: PyInstaller
      then fails a build that forgot to write it.

    OpenTimelineIO and its adapters went on 2026-09-23: `clf.read_final_edl` reads the
    EDL itself and nothing imported otio any more.
    """
    collected: list[tuple[str, str]] = [
        (str(REPO_ROOT / "proingest" / "ui" / "theme.qss"), str(Path("proingest") / "ui")),
    ]
    collected += [(str(REPO_ROOT / FONTS_DIR / name), str(FONTS_DIR)) for name in FONT_FILES]
    collected.append((str(REPO_ROOT / RELEASE_FILE), str(RELEASE_FILE.parent)))

    if platform in SHIPPED_PLATFORMS:
        for name in ("LICENSE.ffmpeg.txt", "PROVENANCE.md"):
            collected.append((str(REPO_ROOT / FFMPEG_DIR / name), str(FFMPEG_DIR)))
    if platform == MACOS:
        for name in ASK_DOCS:
            collected.append((str(REPO_ROOT / "docs" / name), str((Path("docs") / name).parent)))
    return collected


def binaries(platform: str = sys.platform) -> list[tuple[str, str]]:
    """The bundled ffmpeg pair, on macOS and Windows only.

    They are macOS arm64 Mach-O or Windows x64 executables and `core/ffmpeg.py` skips
    them anywhere else for that reason, so collecting them on a Linux build would put
    132 MB into an artifact that could never run them.

    Listed as *binaries* rather than as data so PyInstaller lays them out the way the
    `.app` needs and re-signs them ad-hoc after it rewrites their load commands, which
    the arm64 kernel requires of anything it executes. Their existing Developer ID
    signatures do not survive that. For an unsigned v01 bundle (OQ-9) nothing depends
    on them; if ProIngest is ever signed for real, PACKAGING.md's note about signing
    the nested binaries as part of the bundle is what applies.
    """
    if platform not in SHIPPED_PLATFORMS:
        return []
    ffmpeg = [(str(REPO_ROOT / FFMPEG_DIR / name), str(FFMPEG_DIR)) for name in ffmpeg_files(platform)]
    return ffmpeg + ask_binaries(platform)


def ask_bundled(platform: str = sys.platform) -> bool:
    """Ask's runtime goes in when the build environment has it: on a Mac after
    `uv sync --extra ask`. Without it the app is built as before, Ask absent (A1)."""
    return platform == MACOS and importlib.util.find_spec("mlx_lm") is not None


def hidden_imports(platform: str = sys.platform) -> list[str]:
    """Modules reached by name at run time rather than by an `import` statement.

    Only mlx-lm's (`ASK_MODULES`), when Ask is bundled. OpenTimelineIO's adapters were the
    others, until it went on 2026-09-23.
    """
    if not ask_bundled(platform):
        return []
    from PyInstaller.utils.hooks import collect_submodules

    return [name for package in ASK_MODULES for name in collect_submodules(package)]


def ask_binaries(platform: str = sys.platform) -> list[tuple[str, str]]:
    """mlx's dylibs and its Metal library, kept together in `mlx/lib` as the wheel lays them
    out. The metallib is a binary here, not data, so it lands in the same folder as the
    dylib rather than in `Resources`; `build.py` checks that it did."""
    if not ask_bundled(platform):
        return []
    spec = importlib.util.find_spec("mlx")
    assert spec is not None and spec.submodule_search_locations is not None
    lib = Path(next(iter(spec.submodule_search_locations))) / "lib"
    files = [*sorted(lib.glob("*.dylib")), lib / METALLIB]
    return [(str(path), str(MLX_LIB)) for path in files]


def excludes() -> list[str]:
    """Packages to keep out of a bundle that a developer's environment drags in.

    Deliberately short. The Qt modules are not listed because PyInstaller's PySide6
    hooks are per module and the tool imports only QtCore, QtGui and QtWidgets, so
    nothing pulls QtWebEngine in to be excluded. If the installed size ever runs at the
    300 MB budget in PRD section 8, `build/build.py` prints the number to argue from
    and this is the list to grow - but measure before adding to it.
    """
    return ["pytest", "mypy", "ruff", "tkinter", "PyInstaller"]


def info_plist() -> dict[str, Any]:
    """`Info.plist` additions for the `.app`, per PACKAGING.md.

    No `CFBundleDocumentTypes` and no URL schemes: a `.pibatch` is opened through the
    app's own dialogs, so registering it with Launch Services would claim an extension
    the tool has no way of being handed.
    """
    return {
        "CFBundleIdentifier": BUNDLE_IDENTIFIER,
        "CFBundleShortVersionString": version(),
        "CFBundleVersion": version(),
        "LSMinimumSystemVersion": MINIMUM_MACOS,
        "LSApplicationCategoryType": "public.app-category.video",
        "NSHighResolutionCapable": True,
        # One window, one document at a time. Without this macOS offers to reopen the
        # app in a second instance from the Dock, and a second instance would fight the
        # first over the same settings file.
        "LSMultipleInstancesProhibited": True,
    }
