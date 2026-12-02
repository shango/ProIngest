"""core/assistant/modelfile.py and build/model_pack.py: a model file installs whole or not at all."""

from __future__ import annotations

import hashlib
import json
import threading
import zipfile
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import ClassVar

import pytest

from build import model_pack
from proingest.core.assistant import modelfile

FILES = {
    "config.json": b'{"model_type": "qwen3_5_moe"}',
    "model-00001-of-00002.safetensors": b"\x00" * 3000 + b"weights one",
    "model-00002-of-00002.safetensors": b"\x01" * 2000 + b"weights two",
    "tokenizer.json": b'{"version": "1.0"}',
    "LICENSE": b"Apache License 2.0",
}


def make_folder(root: Path, files: dict[str, bytes] = FILES) -> Path:
    folder = root / "src"
    for name, data in files.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_bytes(data)
    return folder


def make_pack(root: Path, revision: str = "abcdef1234567890", files: dict[str, bytes] = FILES) -> Path:
    folder = make_folder(root, files)
    return model_pack.pack_folder(
        folder,
        list(files),
        root / "out",
        model_id="org/Tiny-Model-4bit",
        revision=revision,
        runtime="mlx-lm==0.32.2",
        license="Apache-2.0",
    )


def rewrite(pack: Path, change: dict[str, bytes | None], manifest: dict[str, object] | None = None) -> Path:
    """A copy of `pack` with entries replaced (bytes) or dropped (None), manifest optional."""
    out = pack.with_name("altered" + modelfile.SUFFIX)
    with zipfile.ZipFile(pack) as old, zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as new:
        for info in old.infolist():
            data = old.read(info.filename)
            if info.filename == modelfile.MANIFEST_NAME and manifest is not None:
                data = json.dumps(manifest).encode()
            elif info.filename in change:
                replacement = change[info.filename]
                if replacement is None:
                    continue
                data = replacement
            new.writestr(info.filename, data)
    return out


def test_pack_and_install(tmp_path: Path) -> None:
    pack = make_pack(tmp_path)
    assert pack.name == "Tiny-Model-4bit-abcdef1.proingest-model"
    with zipfile.ZipFile(pack) as archive:
        assert all(info.compress_type == zipfile.ZIP_STORED for info in archive.infolist())
    seen: list[tuple[int, int]] = []
    models = tmp_path / "Models"
    installed = modelfile.install_from(pack, models, progress=lambda done, total: seen.append((done, total)))
    assert installed.folder == models / "Tiny-Model-4bit-abcdef1"
    for name, data in FILES.items():
        assert (installed.folder / name).read_bytes() == data
    assert seen[-1] == (sum(map(len, FILES.values())),) * 2
    assert modelfile.installed_model(models) == installed
    assert not any(p.name.startswith(".") for p in models.iterdir())


def test_manifest_records_sha256(tmp_path: Path) -> None:
    manifest = modelfile.read_manifest(make_pack(tmp_path))
    by_name = {e.name: e for e in manifest.files}
    assert by_name["LICENSE"].sha256 == hashlib.sha256(FILES["LICENSE"]).hexdigest()
    assert manifest.runtime == "mlx-lm==0.32.2"


def test_damaged_byte_is_refused_and_leaves_nothing(tmp_path: Path) -> None:
    pack = make_pack(tmp_path)
    data = bytearray(FILES["model-00001-of-00002.safetensors"])
    data[10] ^= 0xFF
    bad = rewrite(pack, {"model-00001-of-00002.safetensors": bytes(data)})
    models = tmp_path / "Models"
    with pytest.raises(modelfile.ModelFileError, match="damaged"):
        modelfile.install_from(bad, models)
    assert list(models.iterdir()) == []
    assert modelfile.installed_model(models) is None


def test_missing_entry_is_refused(tmp_path: Path) -> None:
    bad = rewrite(make_pack(tmp_path), {"tokenizer.json": None})
    with pytest.raises(modelfile.ModelFileError, match=r"missing tokenizer\.json"):
        modelfile.install_from(bad, tmp_path / "Models")
    assert list((tmp_path / "Models").iterdir()) == []


def test_too_little_space(tmp_path: Path) -> None:
    with pytest.raises(modelfile.ModelFileError, match="not enough free space"):
        modelfile.install_from(make_pack(tmp_path), tmp_path / "Models", free_space=lambda _p: 100)


def test_cancel_removes_the_temp_folder(tmp_path: Path) -> None:
    models = tmp_path / "Models"
    with pytest.raises(modelfile.InstallCanceled):
        modelfile.install_from(make_pack(tmp_path), models, canceled=lambda: True)
    assert list(models.iterdir()) == []


def test_second_install_replaces_the_first(tmp_path: Path) -> None:
    models = tmp_path / "Models"
    first = modelfile.install_from(make_pack(tmp_path / "a", revision="1111111aaaa"), models)
    again = modelfile.install_from(make_pack(tmp_path / "b", revision="1111111aaaa"), models)
    assert again.folder == first.folder
    newer = modelfile.install_from(make_pack(tmp_path / "c", revision="2222222bbbb"), models)
    assert [p.name for p in models.iterdir()] == [newer.folder.name]
    assert modelfile.installed_model(models) == newer


def test_installed_model_needs_every_file_at_its_size(tmp_path: Path) -> None:
    models = tmp_path / "Models"
    installed = modelfile.install_from(make_pack(tmp_path), models)
    (installed.folder / "tokenizer.json").write_bytes(b"short")
    assert modelfile.installed_model(models) is None
    (installed.folder / "tokenizer.json").unlink()
    assert modelfile.installed_model(models) is None
    assert modelfile.installed_model(tmp_path / "nowhere") is None


@pytest.mark.parametrize("name", ["../escape.txt", "/etc/passwd", "a/../../b", "dir\\file", ""])
def test_a_name_outside_the_folder_is_refused(tmp_path: Path, name: str) -> None:
    pack = make_pack(tmp_path)
    manifest = modelfile.read_manifest(pack).to_json()
    manifest["files"] = [{"name": name, "size": 1, "sha256": "00"}]
    with pytest.raises(modelfile.ModelFileError, match="may not hold"):
        modelfile.read_manifest(rewrite(pack, {}, manifest))


def test_an_unknown_format_is_refused(tmp_path: Path) -> None:
    pack = make_pack(tmp_path)
    manifest = modelfile.read_manifest(pack).to_json()
    manifest["format"] = 2
    with pytest.raises(modelfile.ModelFileError, match="format 2"):
        modelfile.read_manifest(rewrite(pack, {}, manifest))


def test_not_a_zip(tmp_path: Path) -> None:
    junk = tmp_path / "junk.proingest-model"
    junk.write_bytes(b"not a zip")
    with pytest.raises(modelfile.ModelFileError, match="cannot be opened"):
        modelfile.read_manifest(junk)


def test_find_model_files_looks_only_in_the_folders_given(tmp_path: Path) -> None:
    (tmp_path / "a" / "deep").mkdir(parents=True)
    (tmp_path / "a" / "one.proingest-model").write_bytes(b"x")
    (tmp_path / "a" / "deep" / "two.proingest-model").write_bytes(b"x")
    (tmp_path / "a" / "other.zip").write_bytes(b"x")
    found = modelfile.find_model_files([tmp_path / "a", tmp_path / "missing", tmp_path / "a"])
    assert found == [tmp_path / "a" / "one.proingest-model"]


def test_install_source_folders(tmp_path: Path) -> None:
    good = tmp_path / "good.json"
    good.write_text(json.dumps({"folder": "/Volumes/USB/ProIngest 0.6.0"}), encoding="utf-8")
    broken = tmp_path / "broken.json"
    broken.write_text("{", encoding="utf-8")
    assert modelfile.install_source_folders([tmp_path / "none.json", broken, good]) == [
        Path("/Volumes/USB/ProIngest 0.6.0")
    ]


def test_beside_app() -> None:
    assert modelfile.beside_app(Path("/Users/x/Install/ProIngest.app/Contents/MacOS/ProIngest")) == Path(
        "/Users/x/Install"
    )
    assert modelfile.beside_app(Path("/opt/proingest/ProIngest")) == Path("/opt/proingest")


def test_remove_model(tmp_path: Path) -> None:
    models = tmp_path / "Models"
    installed = modelfile.install_from(make_pack(tmp_path), models)
    modelfile.remove_model(installed)
    assert modelfile.installed_model(models) is None


DATA = bytes(range(256)) * 400


class Dropping(BaseHTTPRequestHandler):
    """Serves DATA, honoring Range, and drops the first connection a third of the way in
    while promising the whole length, as a dropped download looks to `http.client`."""

    requests: ClassVar[list[str | None]] = []
    ranges = True

    def do_GET(self) -> None:
        asked = self.headers.get("Range")
        self.requests.append(asked)
        start = int(asked.removeprefix("bytes=").rstrip("-")) if asked and self.ranges else 0
        self.send_response(206 if start else 200)
        self.send_header("Content-Length", str(len(DATA) - start))
        self.end_headers()
        end = len(DATA) // 3 if len(self.requests) == 1 else len(DATA)
        self.wfile.write(DATA[start:end])
        self.close_connection = True

    def log_message(self, *args: object) -> None:
        pass


@pytest.fixture
def server() -> Iterator[str]:
    Dropping.requests = []
    Dropping.ranges = True
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Dropping)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}/model.safetensors"
    httpd.shutdown()
    httpd.server_close()


def test_a_dropped_download_resumes_where_it_stopped(server: str, tmp_path: Path) -> None:
    temp = tmp_path / "model.safetensors.part"
    model_pack.download(server, temp, len(DATA))
    assert temp.read_bytes() == DATA
    assert Dropping.requests == [None, f"bytes={len(DATA) // 3}-"]


def test_a_server_that_ignores_the_range_starts_the_file_again(server: str, tmp_path: Path) -> None:
    Dropping.ranges = False
    temp = tmp_path / "model.safetensors.part"
    model_pack.download(server, temp, len(DATA))
    assert temp.read_bytes() == DATA


def test_a_download_that_never_completes_says_so(server: str, tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match=r"could not download model\.safetensors"):
        model_pack.download(server, tmp_path / "part", len(DATA) + 1)
