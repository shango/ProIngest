"""The model file Ben receives, and installing it (ASSISTANT_PLAN.md sections 5.2 to 5.5).

A `.proingest-model` is a zip with no compression (safetensors do not compress, and a
stored entry streams straight out) holding a manifest, `proingest-model.json`, and the
model folder as mlx-lm loads it. `build/model_pack.py` makes one; this module reads it,
copies it into the models folder with every file's SHA-256 checked as it streams, and
says at launch, cheaply, whether a model is installed.

An install goes through a temp folder beside its destination and is renamed into place
only when every file matched, so a crash, a cancel or a bad byte never leaves a folder
that looks installed (CLAUDE.md: nothing that looks finished until it is).
"""

from __future__ import annotations

import hashlib
import json
import shutil
import zipfile
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

SUFFIX = ".proingest-model"
MANIFEST_NAME = "proingest-model.json"
FORMAT_VERSION = 1
"""The manifest layout this app reads. A newer number is refused rather than guessed at."""

FREE_SPACE_MARGIN = 1 << 30
"""Room left over after the copy (plan 5.4: the model's size plus 1 GB)."""

CHUNK = 8 << 20

TEMP_PREFIX = ".installing-"
OLD_PREFIX = ".replaced-"


class ModelFileError(Exception):
    """A model file that cannot be read or installed; the message is for Ben's log."""


class InstallCanceled(Exception):
    """Ben pressed Cancel; the temp folder is already gone."""


@dataclass(frozen=True)
class ModelEntry:
    name: str
    """A path inside the model folder, with forward slashes."""

    size: int
    sha256: str


@dataclass(frozen=True)
class Manifest:
    model_id: str
    """The Hugging Face repository the weights came from."""

    revision: str
    runtime: str
    """The runtime it was checked with, e.g. `mlx-lm==0.32.2`."""

    license: str
    files: tuple[ModelEntry, ...]

    @property
    def folder_name(self) -> str:
        """`<model>-<short revision>`, the folder it installs to and the file's stem."""
        return f"{self.model_id.rsplit('/', 1)[-1]}-{self.revision[:7]}"

    @property
    def total_size(self) -> int:
        return sum(entry.size for entry in self.files)

    def to_json(self) -> dict[str, Any]:
        return {
            "format": FORMAT_VERSION,
            "model_id": self.model_id,
            "revision": self.revision,
            "runtime": self.runtime,
            "license": self.license,
            "files": [{"name": e.name, "size": e.size, "sha256": e.sha256} for e in self.files],
        }


@dataclass(frozen=True)
class InstalledModel:
    folder: Path
    manifest: Manifest


def _safe_name(name: str) -> str:
    """Refuse a name that would land outside the model folder."""
    path = PurePosixPath(name)
    if not name or path.is_absolute() or ".." in path.parts or "\\" in name or name == MANIFEST_NAME:
        raise ModelFileError(f"the model file lists a file it may not hold: {name!r}")
    return name


def parse_manifest(data: bytes) -> Manifest:
    try:
        raw = json.loads(data)
        if raw.get("format") != FORMAT_VERSION:
            raise ModelFileError(
                f"the model file is format {raw.get('format')!r}; this ProIngest reads {FORMAT_VERSION}"
            )
        files = tuple(
            ModelEntry(_safe_name(str(f["name"])), int(f["size"]), str(f["sha256"]).lower())
            for f in raw["files"]
        )
        manifest = Manifest(
            model_id=str(raw["model_id"]),
            revision=str(raw["revision"]),
            runtime=str(raw["runtime"]),
            license=str(raw["license"]),
            files=files,
        )
    except ModelFileError:
        raise
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise ModelFileError(f"the model file's manifest cannot be read: {exc}") from exc
    if not files:
        raise ModelFileError("the model file lists no files")
    if len({e.name for e in files}) != len(files):
        raise ModelFileError("the model file lists a file twice")
    return manifest


def read_manifest(pack: Path) -> Manifest:
    """The manifest of a `.proingest-model`, without reading anything else."""
    try:
        with zipfile.ZipFile(pack) as archive:
            return parse_manifest(archive.read(MANIFEST_NAME))
    except KeyError as exc:
        raise ModelFileError(f"{pack.name} has no {MANIFEST_NAME}") from exc
    except (OSError, zipfile.BadZipFile) as exc:
        raise ModelFileError(f"{pack.name} cannot be opened: {exc}") from exc


def find_model_files(folders: Iterable[Path]) -> list[Path]:
    """Every `.proingest-model` directly inside these folders, in the order given.

    Never a search below them (plan 5.4: "It never searches the disk"); a folder that is
    gone or unreadable is passed over.
    """
    found: list[Path] = []
    seen: set[Path] = set()
    for folder in folders:
        try:
            entries = sorted(folder.iterdir())
        except OSError:
            continue
        for entry in entries:
            if entry.suffix == SUFFIX and entry not in seen and entry.is_file():
                seen.add(entry)
                found.append(entry)
    return found


def install_source_folders(source_files: Iterable[Path]) -> list[Path]:
    """The folders the pkg was opened from, as its postinstall recorded them (plan 5.3).

    `install-source.json` is `{"folder": "<the pkg's folder>"}`. A file that is missing or
    unreadable is no answer, not an error: the next place is tried.
    """
    folders: list[Path] = []
    for source in source_files:
        try:
            folder = json.loads(source.read_text(encoding="utf-8"))["folder"]
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if isinstance(folder, str) and folder:
            folders.append(Path(folder))
    return folders


def beside_app(executable: Path) -> Path:
    """The folder holding the app: for `X/ProIngest.app/Contents/MacOS/ProIngest`, `X`."""
    for parent in executable.parents:
        if parent.suffix == ".app":
            return parent.parent
    return executable.parent


def installed_model(models_root: Path) -> InstalledModel | None:
    """The installed model, checked cheaply: a manifest this app reads, every file present at
    its size (plan 5.5). No hashing, so it is quick enough for every launch."""
    try:
        folders = sorted(p for p in models_root.iterdir() if p.is_dir() and not p.name.startswith("."))
    except OSError:
        return None
    for folder in folders:
        try:
            manifest = parse_manifest((folder / MANIFEST_NAME).read_bytes())
            if all((folder / e.name).stat().st_size == e.size for e in manifest.files):
                return InstalledModel(folder, manifest)
        except (OSError, ModelFileError):
            continue
    return None


Progress = Callable[[int, int], None]
"""Bytes copied so far, bytes in all."""


def install_from(
    pack: Path,
    models_root: Path,
    progress: Progress | None = None,
    canceled: Callable[[], bool] = lambda: False,
    free_space: Callable[[Path], int] | None = None,
) -> InstalledModel:
    """Copy a model file into `models_root/<model>-<revision>/`, checking every file.

    The copy streams each stored entry to a temp folder beside the destination with its
    SHA-256 taken on the way, and the folder is renamed into place only when all of them
    match. A mismatch, a short read or a cancel deletes the temp folder and raises.
    Installing replaces any model already there: Ask uses one model, and each is 20 GB.
    """
    manifest = read_manifest(pack)
    models_root.mkdir(parents=True, exist_ok=True)
    space = (free_space or (lambda p: shutil.disk_usage(p).free))(models_root)
    needed = manifest.total_size + FREE_SPACE_MARGIN
    if space < needed:
        raise ModelFileError(
            f"not enough free space: the model needs {_gb(needed)} and the disk has {_gb(space)}"
        )
    temp = models_root / (TEMP_PREFIX + manifest.folder_name)
    shutil.rmtree(temp, ignore_errors=True)
    try:
        _copy_entries(pack, manifest, temp, progress, canceled)
        (temp / MANIFEST_NAME).write_text(json.dumps(manifest.to_json(), indent=2), encoding="utf-8")
    except BaseException:
        shutil.rmtree(temp, ignore_errors=True)
        raise
    destination = models_root / manifest.folder_name
    _replace_folder(temp, destination)
    _remove_other_models(models_root, keep=destination)
    return InstalledModel(destination, manifest)


def _copy_entries(
    pack: Path,
    manifest: Manifest,
    temp: Path,
    progress: Progress | None,
    canceled: Callable[[], bool],
) -> None:
    total = manifest.total_size
    done = 0
    try:
        archive = zipfile.ZipFile(pack)
    except (OSError, zipfile.BadZipFile) as exc:
        raise ModelFileError(f"{pack.name} cannot be opened: {exc}") from exc
    with archive:
        for entry in manifest.files:
            target = temp / entry.name
            target.parent.mkdir(parents=True, exist_ok=True)
            digest = hashlib.sha256()
            written = 0
            try:
                with archive.open(entry.name) as source, target.open("wb") as out:
                    while chunk := source.read(CHUNK):
                        if canceled():
                            raise InstallCanceled
                        out.write(chunk)
                        digest.update(chunk)
                        written += len(chunk)
                        done += len(chunk)
                        if progress is not None:
                            progress(done, total)
            except KeyError as exc:
                raise ModelFileError(f"{pack.name} is missing {entry.name}") from exc
            except (zipfile.BadZipFile, EOFError) as exc:
                raise ModelFileError(f"{entry.name} in {pack.name} cannot be read: {exc}") from exc
            if written != entry.size or digest.hexdigest() != entry.sha256:
                raise ModelFileError(
                    f"{entry.name} in {pack.name} is damaged: it does not match its checksum"
                )


def _replace_folder(temp: Path, destination: Path) -> None:
    """Rename `temp` to `destination`; an existing one is moved aside first, then deleted."""
    old = destination.with_name(OLD_PREFIX + destination.name)
    shutil.rmtree(old, ignore_errors=True)
    if destination.exists():
        destination.rename(old)
    temp.rename(destination)
    shutil.rmtree(old, ignore_errors=True)


def _remove_other_models(models_root: Path, keep: Path) -> None:
    for folder in models_root.iterdir():
        if folder != keep and folder.is_dir() and (folder / MANIFEST_NAME).exists():
            shutil.rmtree(folder, ignore_errors=True)


def remove_model(model: InstalledModel) -> None:
    """Settings, Remove Model."""
    shutil.rmtree(model.folder)


def _gb(size: int) -> str:
    return f"{size / 1e9:.1f} GB"
