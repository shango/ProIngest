"""Make the model file Ben receives: `<model>-<revision>.proingest-model` (ASSISTANT_PLAN.md 5.2).

Run once per model by a developer, not in CI (20 GB):

    python build/model_pack.py --out ~/ProIngestModel        # download, pack, verify
    python build/model_pack.py --out DIR --cache DIR         # keep the download for a re-pack

It downloads the pinned revision of the mlx build and the LICENSE from its base repository
(the mlx build carries none, and Apache 2.0 asks that a copy go with the weights), checks
every file against the checksum Hugging Face publishes for it, writes `NOTICE.txt` and the
manifest, packs them stored (no compression) as Zip64, and reads the result back through
the app's own installer code before renaming it into place.
"""

from __future__ import annotations

import argparse
import hashlib
import http.client
import json
import os
import shutil
import sys
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from proingest.core.assistant import modelfile

MODEL_ID = "mlx-community/Qwen3.6-35B-A3B-4bit"
REVISION = "38740b847e4cb78f352aba30aa41c76e08e6eb46"
BASE_ID = "Qwen/Qwen3.6-35B-A3B"
BASE_REVISION = "345d467b117d1fd5eda9b879a5988de9ae5f47a7"
RUNTIME = "mlx-lm==0.32.2"
LICENSE = "Apache-2.0"

SKIPPED = {".gitattributes"}
"""Every other file of the revision goes in: the folder as mlx-lm loads it, nothing chosen
by guesswork about which of the small config files the loader reads."""

HUB = "https://huggingface.co"
USER_AGENT = "ProIngest-model-pack/1.0"
TIMEOUT_S = 60

NOTICE = """\
This file packages, unchanged, the model files of {model_id} at revision {revision}
(https://huggingface.co/{model_id}), a 4-bit MLX conversion of {base_id}
(https://huggingface.co/{base_id}), for use by ProIngest's Ask assistant.

The model is licensed under the Apache License, Version 2.0. LICENSE is a copy of the
license file of {base_id} at revision {base_revision}. Nothing in the model files was
modified; ProIngest added this notice, LICENSE and {manifest}.
"""


@dataclass(frozen=True)
class RemoteFile:
    path: str
    size: int
    sha256: str | None
    """Published for large (LFS) files."""

    git_sha1: str | None
    """For the rest: git's blob hash, which checks the bytes as well."""


def list_files(repo: str, revision: str) -> list[RemoteFile]:
    with _open(f"{HUB}/api/models/{repo}/tree/{revision}") as response:
        tree: list[dict[str, Any]] = json.load(response)
    files = []
    for entry in tree:
        if entry.get("type") != "file" or entry["path"] in SKIPPED:
            continue
        lfs = entry.get("lfs")
        files.append(
            RemoteFile(
                path=entry["path"],
                size=int(entry["size"]),
                sha256=lfs["oid"] if lfs else None,
                git_sha1=None if lfs else entry["oid"],
            )
        )
    return files


def matches(path: Path, remote: RemoteFile) -> bool:
    if not path.is_file() or path.stat().st_size != remote.size:
        return False
    if remote.sha256 is not None:
        return sha256_of(path) == remote.sha256
    digest = hashlib.sha1(f"blob {remote.size}\0".encode())
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest() == remote.git_sha1


def fetch(repo: str, revision: str, remote: RemoteFile, dest: Path) -> None:
    """Download unless the cache already holds exactly these bytes."""
    if matches(dest, remote):
        print(f"  have {remote.path}")
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    temp = dest.with_name(dest.name + ".part")
    print(f"  downloading {remote.path} ({remote.size / 1e9:.2f} GB)")
    download(f"{HUB}/{repo}/resolve/{revision}/{remote.path}", temp, remote.size)
    if not matches(temp, remote):
        temp.unlink()
        raise SystemExit(f"{remote.path} does not match the checksum Hugging Face publishes for it")
    os.replace(temp, dest)


ATTEMPTS = 8
"""Connections a file may take. Each one resumes where the last stopped."""


def download(url: str, temp: Path, size: int) -> None:
    """Fill `temp` to `size` bytes, resuming a partial file with a Range request.

    A dropped connection does not always raise: `http.client` returns a short read without
    `IncompleteRead` when the length was known ("it might break compatibility", its source
    says), so the bytes on disk, not the absence of an error, say whether a file is whole.
    """
    problem = "the connection ended early"
    for _ in range(ATTEMPTS):
        have = temp.stat().st_size if temp.is_file() else 0
        if have == size:
            return
        if have > size:
            temp.unlink()
            have = 0
        try:
            with _open(url, {"Range": f"bytes={have}-"} if have else {}) as response:
                resumed = have > 0 and response.status == 206
                with temp.open("ab" if resumed else "wb") as out:
                    while block := response.read(8 << 20):
                        out.write(block)
        except (OSError, http.client.HTTPException) as exc:
            problem = str(exc)
    if (temp.stat().st_size if temp.is_file() else 0) != size:
        raise SystemExit(f"could not download {url.rsplit('/', 1)[-1]}: {problem}")


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(8 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def pack_folder(
    folder: Path, names: list[str], out_dir: Path, *, model_id: str, revision: str, runtime: str, license: str
) -> Path:
    """Pack `names` (relative to `folder`) into `out_dir/<model>-<revision>.proingest-model`.

    Written to a temp name, read back through `modelfile.install_from` into a scratch
    folder (every byte hashed again), then renamed: a pack that exists is one that installs.
    """
    entries = tuple(
        modelfile.ModelEntry(name, (folder / name).stat().st_size, sha256_of(folder / name))
        for name in sorted(names)
    )
    manifest = modelfile.Manifest(model_id, revision, runtime, license, entries)
    out_dir.mkdir(parents=True, exist_ok=True)
    final = out_dir / (manifest.folder_name + modelfile.SUFFIX)
    temp = final.with_name(final.name + ".part")
    with zipfile.ZipFile(temp, "w", compression=zipfile.ZIP_STORED, allowZip64=True) as archive:
        archive.writestr(modelfile.MANIFEST_NAME, json.dumps(manifest.to_json(), indent=2))
        for entry in entries:
            print(f"  packing {entry.name}")
            archive.write(folder / entry.name, entry.name)
    check = out_dir / ".verify"
    try:
        modelfile.install_from(temp, check)
    except modelfile.ModelFileError:
        temp.unlink()
        raise
    finally:
        shutil.rmtree(check, ignore_errors=True)
    os.replace(temp, final)
    return final


def _open(url: str, headers: dict[str, str] | None = None) -> Any:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **(headers or {})})
    return urllib.request.urlopen(request, timeout=TIMEOUT_S)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", type=Path, required=True, help="the folder the model file is written to")
    parser.add_argument("--cache", type=Path, help="where the download is kept (default: <out>/download)")
    args = parser.parse_args(argv)
    cache: Path = args.cache or args.out / "download"
    model_dir = cache / REVISION

    print(f"{MODEL_ID} at {REVISION[:7]}")
    remote = list_files(MODEL_ID, REVISION)
    for item in remote:
        fetch(MODEL_ID, REVISION, item, model_dir / item.path)
    license_file = next(f for f in list_files(BASE_ID, BASE_REVISION) if f.path == "LICENSE")
    fetch(BASE_ID, BASE_REVISION, license_file, model_dir / "LICENSE")
    (model_dir / "NOTICE.txt").write_text(
        NOTICE.format(
            model_id=MODEL_ID,
            revision=REVISION,
            base_id=BASE_ID,
            base_revision=BASE_REVISION,
            manifest=modelfile.MANIFEST_NAME,
        ),
        encoding="utf-8",
    )
    names = [item.path for item in remote] + ["LICENSE", "NOTICE.txt"]
    final = pack_folder(
        model_dir, names, args.out, model_id=MODEL_ID, revision=REVISION, runtime=RUNTIME, license=LICENSE
    )
    print(f"wrote {final} ({final.stat().st_size / 1e9:.2f} GB), sha256 {sha256_of(final)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
