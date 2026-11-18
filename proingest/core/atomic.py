"""The last step of every atomic write: the temp renamed over the finished name.

On Windows a file Drive, a virus scanner, the indexer or Excel has open cannot be renamed
over or deleted, and the hold is usually gone within a second or two. The render has
always waited it out; the reports, the batch file and the stringout renamed once and
failed, leaving a `.part` beside the file (review, 2026-11-11). One helper, so all four
wait the same way.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from pathlib import Path

PATIENCE = (0.25, 0.5, 1.0, 2.0)
"""Seconds to wait between attempts at a rename or a removal that was refused."""

LONG_PATIENCE = (*PATIENCE, 4.0, 8.0, 15.0)
"""About half a minute, for a `.part` a dead render worker's ffmpeg may still hold open
until Windows kills it with its job (`ffmpeg._join_job`; review, 2026-11-11)."""


def patiently(action: Callable[[], object], delays: tuple[float, ...] | None = None) -> None:
    """Run a rename or a removal, trying again a few times when it is refused."""
    for delay in PATIENCE if delays is None else delays:
        try:
            action()
            return
        except PermissionError:
            time.sleep(delay)
    action()


def replace(temp: Path, path: Path) -> None:
    """Rename `temp` over `path`, patiently; on failure the temp is removed and the error
    raised, so no `.part` is left looking like work in progress."""
    try:
        patiently(lambda: temp.replace(path))
    except OSError:
        temp.unlink(missing_ok=True)
        raise
