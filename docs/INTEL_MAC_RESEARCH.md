# ProIngest and Ask on an Intel Mac Pro: research

**Research only, 2026-12-03. Not to be built:** the user, the same day, "We're only building for
the Apple Silicon machine. That's ben's machine." Kept for reference. The user: a second user, "Same as
Ben", will work on an Intel Mac Pro, and asked "Can we accommodate that system with the same
model?" Then: "Just research for now. First full build out and launch will be on Ben's system."
So this waits until Ask has shipped on Ben's Mac (ASSISTANT_PLAN, ASSISTANT_TASKS). Open question
OQ-119.

## The machine

From the user's screenshot: Mac Pro 2019, 2.7 GHz 24-core Intel Xeon W, AMD Radeon Pro Vega II Duo
32 GB, 768 GB 2933 MHz DDR4, macOS 26.7.3.

- The 24-core 2.7 GHz option is the Xeon W-3265M, 48 threads, Turbo Boost to 4.4 GHz
  ([EveryMac](https://everymac.com/systems/apple/mac_pro/specs/mac-pro-24-core-2.7-xeon-w-silver-tower-workstation-2019-specs.html),
  [Apple](https://support.apple.com/en-by/118461)), a Cascade Lake part
  ([Sound On Sound](https://www.soundonsound.com/reviews/apple-mac-pro-2019?page=2)).
- **Not verified:** that this CPU has AVX-512 and six memory channels (none of the sources above
  says so). `sysctl machdep.cpu.features machdep.cpu.leaf7_features` on the machine settles AVX-512.

## 1. ProIngest itself: a third build

Today's Mac build runs only on Apple Silicon, and Rosetta translates Intel code for Apple Silicon,
not the reverse:

- `build/mac_build.sh` stops on anything but arm64 ("Apple Silicon only").
- CI builds the Mac app on `macos-latest`, arm64 (`.github/workflows`).
- The pinned ffmpeg (`build/ffmpeg.lock.json`) is `macos/arm64` only.

What an Intel build would use, each checked on 2026-12-03:

| Piece | Intel Mac | Source |
|---|---|---|
| PySide6-Essentials 6.12.1 | `macosx_14_0_universal2` wheel | PyPI |
| OpenEXR 3.5.5 | `macosx_10_15_x86_64` wheel | PyPI |
| numpy 2.5.5 | `macosx_14_0_x86_64` wheel | PyPI |
| ffmpeg | martin-riedl.de lists `macos/amd64` builds (a 9.1 release and snapshots); the 9.0.1 build ID pinned for arm64 has no amd64 file (404), so both Macs would move to one version that has both | ffmpeg.martin-riedl.de |
| CI runner | `macos-15-intel`, a standard runner; Intel macOS runners end when the macOS 15 image retires, fall 2027 ([GitHub changelog](https://github.blog/changelog/2025-09-19-github-actions-macos-13-runner-image-is-closing-down/); [WordPress's ticket](https://core.trac.wordpress.org/ticket/64246) says August 2027) | GitHub |

So: a second Mac CI job and dmg, a second ffmpeg pin, `mac_build.sh` accepting x86_64, and
CLAUDE.md's targets and `docs/PACKAGING.md` updated. The code is the same; nothing in the app is
specific to Apple Silicon except Ask. **Its life is limited** by the CI runner (2027).

## 2. Ask: the same model, another runtime

mlx, which runs the model on Ben's Mac, publishes only `arm64` wheels (mlx 0.32.5 and mlx-metal:
`macosx_14/15/26/27_0_arm64`, PyPI). It cannot run on this machine.

**The same model in another format exists.** llama.cpp's own organization publishes
[`ggml-org/Qwen3.6-35B-A3B-GGUF`](https://huggingface.co/ggml-org/Qwen3.6-35B-A3B-GGUF) (revision
`52f9f9b`, Apache 2.0): `Qwen3.6-35B-A3B-Q4_K_M.gguf`, 20.54 GB, beside Q8_0 (36.9 GB) and BF16
(69.4 GB). Same base model as Ben's mlx 4-bit file, a different 4-bit quantization, so answers will
be close but not identical; `build/ask_eval.py` would score both.

**llama.cpp ships an Intel Mac build**, `llama-<build>-bin-macos-x64.tar.gz` (checked: b12948,
12.8 MB, with `llama-server`). What it is, from its
[release workflow](https://github.com/ggml-org/llama.cpp/blob/master/.github/workflows/release.yml)
and the archive:

- **CPU only.** Built with `-DGGML_METAL=OFF`, "due to intermittent failures with Github runners not
  having a GPU"; the archive holds `libggml-cpu` and `libggml-blas`, no GPU backend.
- **Built for the runner's own CPU.** `GGML_NATIVE` defaults to on unless cross compiling, so the
  binary may use instructions of whatever Intel CPU the `macos-15-intel` runner had. For a shipped
  app ProIngest would build llama.cpp itself with `GGML_NATIVE=OFF` and explicit AVX2 (and AVX-512
  if the Mac Pro has it), as it pins ffmpeg.

How it would fit: the model already runs in its own process behind `Backend`
(`core/assistant/process.py`), so a second backend would start the bundled `llama-server` on
localhost and stream from it; the conversation, tools, cards, the manual and speaking first are
unchanged. A second model file (`Qwen3.6-35B-A3B-Q4_K_M-52f9f9b.proingest-model`) through the same
installer. **Not verified:** how `llama-server` handles Qwen3.6's tool calls; the fallback is to
send it the prompt rendered from the model's own chat template and parse the reply with the code
the mlx backend already uses.

### Speed: the open question

Ask's prompt, counted with the model's own tokenizer on 2026-12-03: **2,807 tokens** of instructions
and tool definitions before anything is asked, **2,963** with the opening after a failed run; each
fix note read adds about 800 (QC-100's: 824). The model reads all of that before its first word.

On a CPU, generating is limited by memory bandwidth and reading the prompt by compute. The model
activates about 3 billion of its 35 billion parameters per token, which suits a CPU. The only close
published figure: an older Xeon, 256 GB, no GPU, running the similar Qwen3-30B-A3B at 4-bit, read
prompts at 22.3 tokens/s and generated 11.3
([treeru.com](https://treeru.com/en/blog/cpu-only-llm-inference-xeon-256gb-benchmark); its CPU
and memory are not stated). At that prompt rate the opening would take over two minutes before Ask's
first word, which would be too slow; generation would be fine. The W-3265M may be several times
faster; **only a measurement says.** `llama-server` reuses the cached start of a prompt between
turns, so the cost is paid mostly once per conversation.

### The GPU: possible, unproven

The Vega II Duo's 32 GB per GPU would hold the 20.5 GB model. Two routes, both community reports:

- **Metal**, built with `GGML_METAL=ON` on an Intel Mac. One discussion found Metal 1.9x faster
  than Vulkan at reading prompts on an Intel Mac with an AMD 6800
  ([llama.cpp #19187](https://github.com/ggml-org/llama.cpp/discussions/19187)). But stock
  llama.cpp's Metal backend is not made for these GPUs
  ([llama.cpp #15228](https://github.com/ggml-org/llama.cpp/issues/15228), closed): a Radeon Pro
  Vega 56 needed a patch to run at all, and a maintainer of a fork for Intel Macs with AMD GPUs
  says its 32-wide simdgroup kernels "don't just underperform on GCN, they corrupt the output".
  The Vega II is GCN too, so this route means a patched fork; a flash attention slowdown is also
  open ([#19431](https://github.com/ggml-org/llama.cpp/issues/19431)).
- **Vulkan through MoltenVK.** Reported working on a Radeon Pro 5500M, about 4x the CPU, with flash
  attention off ([gist](https://gist.github.com/khalidhalba-jhu/d066c664e2b3386856d38464cf636692)).

Either way, correctness has to be checked on this card, not only speed.

## 3. What to measure on the Mac Pro, when it is its turn

One session, about an hour, no ProIngest build needed:

1. `sysctl machdep.cpu.brand_string machdep.cpu.features machdep.cpu.leaf7_features`: the CPU and
   whether it has AVX-512.
2. llama.cpp's macos-x64 release and `Qwen3.6-35B-A3B-Q4_K_M.gguf`; `llama-bench -m <gguf> -p 3000
   -n 200` with `-t 24` and `-t 48`: prompt and generation speed on the CPU.
3. The same with llama.cpp built with Metal, then with Vulkan, on one Vega II: speed, and whether a
   known question gets a sane answer.
4. `llama-server` with Ask's real system prompt and tools (a small script, written then): time to
   first word, and whether the tool call comes back whole.

**Decision rule, proposed:** Ask on this machine if the opening's first word comes within about
30 seconds and tool calls work; otherwise ProIngest without Ask there, which is how it runs on
Windows.

## 4. Order

Ben's Mac first (the user, 2026-12-03). Then, if the user wants it: the Intel build of ProIngest
(useful to that user with or without Ask), the measurement session, and only then a llama.cpp
backend.
