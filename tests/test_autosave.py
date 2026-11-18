"""Autosave. `ui/autosave.py`, M5.3.

UI_SPEC section 5 ends a commit with "autosave fires". What can be asserted without
waiting out the debounce is what it writes, when it decides there is nothing to write,
and what it does with a batch that has no file yet.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from proingest.core import batchfile
from proingest.ui.autosave import AutoSaver
from tests.fixtures.batches import batch, row


@pytest.fixture
def saver(qt_app: QApplication) -> AutoSaver:
    return AutoSaver()


def test_a_scheduled_edit_is_written_on_flush(saver: AutoSaver, tmp_path: Path) -> None:
    path = tmp_path / "melt.pibatch"
    saver.watch(batch(row()), path)
    saver.schedule()
    saver.flush()
    assert batchfile.load(path, reconcile=False).rows[0].clip_name == "MELT0001_pl01"


def test_it_waits_rather_than_writing_per_keystroke(saver: AutoSaver, tmp_path: Path) -> None:
    """Tabbing along a row is four commits in a second and a batch file is the whole batch."""
    saver.watch(batch(row()), tmp_path / "melt.pibatch")
    saver.schedule()
    assert saver.pending
    assert not (tmp_path / "melt.pibatch").exists()


def test_the_wait_is_restarted_rather_than_queued(saver: AutoSaver, tmp_path: Path) -> None:
    """Two edits inside the window are one write, not two."""
    written: list[object] = []
    saver.saved.connect(written.append)
    saver.watch(batch(row()), tmp_path / "melt.pibatch")
    saver.schedule()
    saver.schedule()
    assert saver._timer.isActive()
    saver.flush()
    assert len(written) == 1
    assert not saver._timer.isActive() and not saver.pending


def test_the_timer_is_what_calls_flush(saver: AutoSaver, tmp_path: Path) -> None:
    """The signal rather than a real wait: the connection is the thing under test, and
    a test that sat out the debounce would cost the suite a second and a half."""
    path = tmp_path / "melt.pibatch"
    saver.watch(batch(row()), path)
    saver.schedule()
    saver._timer.timeout.emit()
    assert path.exists()


def test_flushing_with_nothing_pending_writes_nothing(saver: AutoSaver, tmp_path: Path) -> None:
    path = tmp_path / "melt.pibatch"
    saver.watch(batch(row()), path)
    saver.flush()
    assert not path.exists()


def test_a_batch_with_no_file_yet_keeps_its_edits_pending(saver: AutoSaver) -> None:
    """New and Open are M5.4. Until one of them names a file there is nowhere to write."""
    saver.watch(batch(row()), None)
    saver.schedule()
    saver.flush()
    assert saver.pending


def test_and_writes_them_as_soon_as_there_is_somewhere_to_write(saver: AutoSaver, tmp_path: Path) -> None:
    held = batch(row())
    saver.watch(held, None)
    saver.schedule()
    saver.watch(held, tmp_path / "melt.pibatch")
    saver.schedule()
    saver.flush()
    assert (tmp_path / "melt.pibatch").exists()


def test_changing_batch_writes_what_the_last_one_still_owed(saver: AutoSaver, tmp_path: Path) -> None:
    """Closing one batch to open another is not a way to lose the last edit made to it."""
    first = tmp_path / "first.pibatch"
    saver.watch(batch(row(), name="first"), first)
    saver.schedule()
    saver.watch(batch(row(), name="second"), tmp_path / "second.pibatch")
    assert batchfile.load(first, reconcile=False).name == "first"
    assert not saver.pending


def test_a_write_that_fails_keeps_the_edits_rather_than_raising(saver: AutoSaver, tmp_path: Path) -> None:
    """A batch on a network mount that blinked is not a reason to lose the window."""
    blocked = tmp_path / "file.txt"
    blocked.write_text("not a folder")
    saver.watch(batch(row()), blocked / "melt.pibatch")
    saver.schedule()
    saver.flush()
    assert saver.pending


def test_switching_batches_over_a_failed_write_says_the_edits_are_gone(
    saver: AutoSaver, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """`watch` flushes the old batch first; when that write fails the edits go with
    the batch, and a log line is the least that can be said about it."""
    blocked = tmp_path / "file.txt"
    blocked.write_text("not a folder")
    saver.watch(batch(row()), blocked / "melt.pibatch")
    saver.schedule()
    assert not saver.flush()
    with caplog.at_level("WARNING"):
        saver.watch(batch(row()), None)
    assert "discarded" in caplog.text
    assert not saver.pending


def test_it_says_what_it_wrote(saver: AutoSaver, tmp_path: Path) -> None:
    written: list[object] = []
    saver.saved.connect(written.append)
    saver.watch(batch(row()), tmp_path / "melt.pibatch")
    saver.schedule()
    saver.flush()
    assert written == [tmp_path / "melt.pibatch"]


def test_adopting_a_path_is_what_save_does(saver: AutoSaver, tmp_path: Path) -> None:
    """Save writes the batch itself, so what `adopt` changes is where the next one goes."""
    path = tmp_path / "melt.pibatch"
    saver.watch(batch(row()), None)
    saver.schedule()
    saver.adopt(path)
    assert not saver.pending

    saver.schedule()
    saver.flush()
    assert path.exists()


class TestHeldWhileTheBatchIsWrittenElsewhere:
    """Review, 2026-11-11 (E2): the debounce could fire on the UI thread while planning
    wrote the batch file on another thread, both through the same `.part`."""

    def test_the_timer_waits_again_while_held(self, qt_app: QApplication, tmp_path: Path) -> None:
        held = [True]
        saver = AutoSaver(held=lambda: held[0])
        path = tmp_path / "melt.pibatch"
        saver.watch(batch(row()), path)
        saver.schedule()
        saver._timer.timeout.emit()
        assert not path.exists() and saver.pending and saver._timer.isActive()
        held[0] = False
        saver._timer.timeout.emit()
        assert path.exists() and not saver.pending

    def test_an_explicit_flush_still_writes(self, qt_app: QApplication, tmp_path: Path) -> None:
        saver = AutoSaver(held=lambda: True)
        path = tmp_path / "melt.pibatch"
        saver.watch(batch(row()), path)
        saver.schedule()
        assert saver.flush() and path.exists()
