"""core/assistant/selftest.py and `proingest --ask-selftest`."""

from __future__ import annotations

import importlib.util
import io
from pathlib import Path

import pytest

from proingest.__main__ import main
from proingest.core.assistant import selftest
from proingest.core.assistant.backend import ScriptedBackend, ToolCall, Turn


def test_it_passes_when_the_note_is_read_and_answered() -> None:
    backend = ScriptedBackend(
        [Turn("", (ToolCall("fix_notes", {"rule_id": "QC-012"}),)), Turn("QC-012 means ...")]
    )
    out = io.StringIO()
    assert selftest.run(backend, out) == 0
    text = out.getvalue()
    assert "QC-012 means ..." in text and "called fix_notes {'rule_id': 'QC-012'}" in text
    assert text.endswith("passed\n")
    assert "QC-012" in backend.prompts[1][0][-1]["content"]


def test_it_fails_when_the_model_answers_without_reading() -> None:
    out = io.StringIO()
    assert selftest.run(ScriptedBackend([Turn("I think it is about names.")]), out) == 1
    assert "the fix note was not read" in out.getvalue()


@pytest.mark.skipif(importlib.util.find_spec("mlx_lm") is not None, reason="mlx-lm is installed")
def test_the_hidden_flag_without_mlx(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Where mlx-lm is absent the model will not load, and says so rather than crashing."""
    assert main(["--ask-selftest", str(tmp_path)]) == 1
    assert "could not be loaded: No module named 'mlx_lm'" in capsys.readouterr().out


def test_the_flag_is_hidden(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        main(["--help"])
    assert "ask-selftest" not in capsys.readouterr().out
