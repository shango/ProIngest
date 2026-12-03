"""core/assistant/bench.py and `proingest --ask-bench`: timing the model (task 0.5).

The model is scripted: a "tokenizer" that counts words and a stream that yields pieces
shaped like mlx-lm's `GenerationResponse`. The real numbers come from Ben's Mac.
"""

from __future__ import annotations

import importlib.util
import io
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path

import pytest

from proingest import __main__
from proingest.__main__ import main
from proingest.core.assistant import bench
from proingest.core.assistant.backend import Message, ToolSchema
from proingest.ui import paths


@dataclass
class FakePiece:
    text: str
    prompt_tokens: int = 100
    prompt_tps: float = 400.0
    generation_tokens: int = 1
    generation_tps: float = 50.0
    peak_memory: float = 21.5


def text(messages: Sequence[Message], tools: Sequence[ToolSchema], thinking: bool) -> str:
    return " ".join(str(m["content"]) for m in messages) + (" think" if thinking else "")


def count(rendered: str) -> int:
    return len(rendered.split())


def stream_of(*texts: str) -> bench.Stream:
    def stream(rendered: str, most: int) -> Iterator[bench.Piece]:
        for i, piece in enumerate(texts, 1):
            yield FakePiece(piece, prompt_tokens=count(rendered), generation_tokens=i)

    return stream


PASSAGES = [f"passage {i} " + "word " * 10 for i in range(50)]


def test_the_prompt_is_padded_up_to_the_size_and_no_further() -> None:
    messages = bench.padded(200, "system", [], text, count, PASSAGES)
    assert count(text(messages, [], False)) <= 200
    used = sum(p in str(messages[-1]["content"]) for p in PASSAGES)
    longer = bench.padded(10**6, "system", [], text, count, PASSAGES[: used + 1])
    assert count(text(longer, [], False)) > 200
    assert str(messages[-1]["content"]).endswith(bench.QUESTION)


def test_a_size_beyond_the_docs_takes_them_all() -> None:
    messages = bench.padded(10**6, "system", [], text, count, PASSAGES)
    assert all(p in messages[-1]["content"] for p in PASSAGES)


def test_without_thinking_the_answer_begins_with_the_first_token() -> None:
    timing = bench.measure(4000, False, [{"role": "user", "content": "q"}], [], text, stream_of("A", "nswer"))
    assert timing.answer_after_s == timing.first_token_s
    assert (timing.generated, timing.prompt_tps, timing.generation_tps, timing.peak_gb) == (
        2,
        400.0,
        50.0,
        21.5,
    )


def test_with_thinking_the_answer_begins_after_the_reasoning() -> None:
    messages: list[Message] = [{"role": "user", "content": "q"}]
    thought = bench.measure(4000, True, messages, [], text, stream_of("hmm", "</thi", "nk>", "Answer"))
    assert thought.answer_after_s is not None and thought.answer_after_s >= thought.first_token_s
    endless = bench.measure(4000, True, messages, [], text, stream_of("hmm", "still thinking"))
    assert endless.answer_after_s is None and "answer began never" in endless.line()


def test_a_model_that_says_nothing_is_an_error() -> None:
    with pytest.raises(RuntimeError, match="generated nothing"):
        bench.measure(4000, False, [], [], text, stream_of())


def test_a_run_times_each_size_both_ways() -> None:
    out = io.StringIO()
    timings = bench.run(text, count, stream_of("</think>", "Answer"), out, loaded_s=12.3)
    assert [(t.size, t.thinking) for t in timings] == [
        (4000, False),
        (4000, True),
        (12000, False),
        (12000, True),
    ]
    lines = out.getvalue().splitlines()
    assert lines[0] == "model loaded in 12.3 s" and len(lines) == 5
    assert all(t.prompt_tokens <= t.size for t in timings)
    assert timings[2].prompt_tokens > timings[0].prompt_tokens


def test_the_docs_fill_the_largest_size() -> None:
    assert sum(count(p) for p in bench.filler()) > max(bench.SIZES)


def test_no_installed_model_is_said(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(paths, "models_dir", lambda: tmp_path / "Models")
    assert main(["--ask-bench"]) == 1
    assert main(["--ask-selftest"]) == 1
    assert capsys.readouterr().err.count("No model is installed") == 2


def test_the_installed_model_is_found(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    folder = tmp_path / "Models" / "Tiny-abcdef1"
    monkeypatch.setattr(paths, "models_dir", lambda: tmp_path / "Models")
    monkeypatch.setattr(
        "proingest.core.assistant.modelfile.installed_model",
        lambda root: type("Installed", (), {"folder": folder})(),
    )
    assert __main__._model_folder(__main__.INSTALLED) == folder
    assert __main__._model_folder("/elsewhere") == Path("/elsewhere")


def test_the_flag_is_hidden(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        main(["--help"])
    shown = capsys.readouterr().out
    assert "ask-bench" not in shown and "ask-mlx-check" not in shown


def test_the_mlx_check_says_what_failed_without_mlx(capsys: pytest.CaptureFixture[str]) -> None:
    if importlib.util.find_spec("mlx") is not None:
        pytest.skip("mlx is installed here")
    assert main(["--ask-mlx-check"]) == 1
    assert capsys.readouterr().out.startswith("mlx check failed: ModuleNotFoundError")


def test_the_mlx_check_says_the_cause() -> None:
    try:
        try:
            raise RuntimeError("no Metal device")
        except RuntimeError as inner:
            raise ImportError("Encountered an error while initializing the extension.") from inner
    except ImportError as exc:
        said = bench._chain(exc)
    assert said == (
        "ImportError: Encountered an error while initializing the extension. <- RuntimeError: no Metal device"
    )
