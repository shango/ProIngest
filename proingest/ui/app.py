"""Starting the application. `python -m proingest` with no subcommand lands here.

Kept apart from the window so that everything process-wide happens in one place and in
one order: the application and organisation names first, because `ui/paths.py` asks Qt
for a folder built from them, then the theme, then the window.
"""

from __future__ import annotations

import logging
import os
import platform
from pathlib import Path

from PySide6.QtCore import QLockFile
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication, QMessageBox

from proingest import __version__
from proingest.core import logsetup
from proingest.ui import background, paths
from proingest.ui.main_window import MainWindow

THEME_FILE = Path(__file__).parent / "theme.qss"

INSTANCE_LOCK = "ProIngest.lock"

ALREADY_OPEN = "ProIngest is already open."


def claim_instance(folder: Path) -> QLockFile | None:
    """The lock that makes this the one ProIngest running, or None if another has it.

    macOS refuses a second instance itself (`LSMultipleInstancesProhibited` in the
    bundle); Windows has no such switch, and a second copy would fight the first over
    the same settings file. Qt removes a lock whose process has died, so a crash does not
    lock the user out. Held for as long as the caller keeps the object.
    """
    folder.mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(folder / INSTANCE_LOCK))
    return lock if lock.tryLock(0) else None


def theme() -> str:
    """The stylesheet, read from the package. Missing is not fatal.

    A tool that will not start because a cosmetic file is absent is worse than one that
    starts looking wrong, and this is the one file in the UI that a packaging mistake
    can leave out of a bundle.
    """
    try:
        return THEME_FILE.read_text(encoding="utf-8")
    except OSError:
        return ""


PALETTE = {
    QPalette.ColorRole.Window: "#0e0f12",
    QPalette.ColorRole.WindowText: "#ced3db",
    QPalette.ColorRole.Base: "#1b1e23",
    QPalette.ColorRole.AlternateBase: "#15171b",
    QPalette.ColorRole.Text: "#ced3db",
    QPalette.ColorRole.Button: "#1b1e23",
    QPalette.ColorRole.ButtonText: "#ced3db",
    QPalette.ColorRole.ToolTipBase: "#1b1e23",
    QPalette.ColorRole.ToolTipText: "#ced3db",
    QPalette.ColorRole.Highlight: "#1f3c5c",
    QPalette.ColorRole.HighlightedText: "#eef1f5",
    QPalette.ColorRole.PlaceholderText: "#868d9a",
    QPalette.ColorRole.Link: "#4d8fd6",
    QPalette.ColorRole.Light: "#333944",
    QPalette.ColorRole.Mid: "#262a31",
    QPalette.ColorRole.Dark: "#15171b",
}
"""The theme's colors as a palette, for what the stylesheet does not reach: the arrows a
spin box's buttons draw, scroll bars, a dialog Qt builds itself. Without it those take the
platform's, which on a Mac in light mode are light gray on the near-black ground."""

DISABLED_TEXT = "#5c626d"


def dark_palette() -> QPalette:
    palette = QPalette()
    for role, color in PALETTE.items():
        palette.setColor(role, QColor(color))
    for role in (QPalette.ColorRole.WindowText, QPalette.ColorRole.Text, QPalette.ColorRole.ButtonText):
        palette.setColor(QPalette.ColorGroup.Disabled, role, QColor(DISABLED_TEXT))
    return palette


def build_application(argv: list[str] | None = None) -> QApplication:
    """A QApplication with its name set, which is what the app data folder is built from.

    The organisation name is left unset on purpose; `ui/paths.py` says why.
    """
    app = QApplication(argv if argv is not None else [])
    app.setApplicationName(paths.APPLICATION_NAME)
    app.setApplicationVersion(__version__)
    app.setPalette(dark_palette())
    app.setStyleSheet(theme())
    return app


def run(argv: list[str] | None = None) -> int:
    """Launch the window and hand control to Qt. Returns the process exit code.

    Logging is set up after the application, because the folder it writes into is built
    from the application name, and before the window, because the window logs while it
    is being built.
    """
    app = build_application(argv)
    instance = claim_instance(paths.app_data_dir())
    if instance is None:
        QMessageBox.information(None, paths.APPLICATION_NAME, ALREADY_OPEN)
        return 0
    logsetup.configure(paths.log_dir())
    logsetup.install_exception_hooks()
    window = MainWindow(paths.settings_path())
    # After the window, which applies the Settings log level: one log file spans every
    # build run that day, so each session says which build wrote the lines after it.
    logging.getLogger("proingest").info(
        "ProIngest %s started on %s, Python %s, log level %s",
        __version__,
        platform.platform(),
        platform.python_version(),
        logsetup.name_of(logging.getLogger().getEffectiveLevel()),
    )
    window.show()
    window.check_expiry()
    return leave(app.exec())


def leave(code: int) -> int:
    """The exit code, or the process ended here when a worker thread would not stop.

    A thread left running at close (`background.abandon`) would be destroyed by the
    interpreter's own teardown, which Qt answers by aborting: a crash report on every
    close over a hung mount (review, 2026-11-08). Ending the process without that
    teardown is the clean exit left; the logs are flushed first, and what the thread was
    doing never wrote under a final name (D11).
    """
    if not background.still_running():
        return code
    logging.getLogger("proingest").warning("a worker thread was still running at exit; leaving without it")
    logging.shutdown()
    os._exit(code)
