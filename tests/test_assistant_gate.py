"""core/assistant/gate.py: Ask is offered only where it can run, and only with a model."""

from __future__ import annotations

from pathlib import Path

import pytest

from proingest.core.assistant import gate
from tests.test_assistant_modelfile import make_pack


def check(models: Path, **overrides: object) -> gate.Availability:
    values: dict[str, object] = {
        "platform": "darwin",
        "machine": "arm64",
        "mac_version": "15.7.9",
        "runtime_present": lambda: True,
    }
    values.update(overrides)
    return gate.availability(models, **values)  # type: ignore[arg-type]


@pytest.fixture
def models(tmp_path: Path) -> Path:
    from proingest.core.assistant import modelfile

    root = tmp_path / "Models"
    modelfile.install_from(make_pack(tmp_path), root)
    return root


def test_ready_with_a_model(models: Path) -> None:
    result = check(models)
    assert result.ready and result.could_install
    assert result.model is not None and result.model.folder.parent == models


@pytest.mark.parametrize(
    ("overrides", "reason"),
    [
        ({"platform": "win32"}, "only on macOS"),
        ({"platform": "linux"}, "only on macOS"),
        ({"machine": "x86_64"}, "Apple Silicon"),
        ({"mac_version": "13.6.1"}, "macOS 14 or later; this Mac runs 13.6.1"),
        ({"mac_version": ""}, "unknown version"),
        ({"runtime_present": lambda: False}, "does not include Ask"),
    ],
)
def test_reasons(models: Path, overrides: dict[str, object], reason: str) -> None:
    result = check(models, **overrides)
    assert not result.ready and not result.could_install
    assert reason in result.reason


def test_no_model_could_install(tmp_path: Path) -> None:
    result = check(tmp_path / "Models")
    assert result.reason == gate.NO_MODEL
    assert result.could_install and not result.ready


def test_macos_14_is_enough(models: Path) -> None:
    assert check(models, mac_version="14.0").ready
    assert check(models, mac_version="26.1").ready


def test_the_real_check_does_not_import_mlx(tmp_path: Path) -> None:
    import sys

    gate.availability(tmp_path)
    assert "mlx" not in sys.modules and "mlx_lm" not in sys.modules
