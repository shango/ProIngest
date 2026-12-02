"""Whether Ask can run here: the one question the window asks at launch (plan 5.5, A1, A4).

Cheap and side-effect free. The runtime is looked up with `find_spec`, never imported:
mlx loads Metal, which only the model process should do, and a Mac below 14 must never
load it at all.
"""

from __future__ import annotations

import importlib.util
import platform as _platform
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from proingest.core.assistant import modelfile

MIN_MACOS = (14, 0)
"""mlx-metal publishes wheels for macOS 14 and later only (plan section 3)."""

RUNTIME_MODULE = "mlx_lm"


@dataclass(frozen=True)
class Availability:
    model: modelfile.InstalledModel | None
    reason: str
    """Empty when Ask can run; otherwise one line for the log saying why not."""

    @property
    def ready(self) -> bool:
        return not self.reason

    @property
    def could_install(self) -> bool:
        """This Mac could run Ask if a model were installed: Settings shows the Ask section."""
        return self.ready or self.reason == NO_MODEL


NO_MODEL = "no model is installed"


def _version(text: str) -> tuple[int, ...]:
    try:
        return tuple(int(part) for part in text.split("."))
    except ValueError:
        return ()


def _runtime_present() -> bool:
    return importlib.util.find_spec(RUNTIME_MODULE) is not None


def availability(
    models_root: Path,
    *,
    platform: str = sys.platform,
    machine: str | None = None,
    mac_version: str | None = None,
    runtime_present: Callable[[], bool] = _runtime_present,
) -> Availability:
    if platform != "darwin":
        return Availability(None, "Ask runs only on macOS")
    machine = _platform.machine() if machine is None else machine
    if machine != "arm64":
        return Availability(None, "Ask needs a Mac with Apple Silicon")
    mac_version = _platform.mac_ver()[0] if mac_version is None else mac_version
    if _version(mac_version) < MIN_MACOS:
        return Availability(
            None, f"Ask needs macOS 14 or later; this Mac runs {mac_version or 'an unknown version'}"
        )
    if not runtime_present():
        return Availability(None, "this build of ProIngest does not include Ask")
    model = modelfile.installed_model(models_root)
    if model is None:
        return Availability(None, NO_MODEL)
    return Availability(model, "")
