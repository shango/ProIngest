# Tasks: Ask, the AI assistant (macOS only)

The handoff record for the feature `ASSISTANT_PLAN.md` describes. **Read the progress log first,
then the first task not done.** Update this file in the same commit as the work it records, as
PROGRESS.md is (CLAUDE.md). Section numbers (`plan 6.3`) and V/Q numbers point into the plan.

Status: `[ ]` to do, `[~]` started, `[x]` done, `[!]` blocked (the reason follows).
Where: **Linux** (the dev machine and CI's Linux job), **CI-Mac** (the arm64 runner), **Mac** (a person
at a Mac; Ben's for anything marked Ben). Every Linux task ends with `pytest -n auto -m "not slow"`,
`ruff check . && ruff format --check . && mypy proingest tests build` clean.

## Progress log

- **2026-12-02**: research and the plan (phase P). The user chose Qwen3.6-35B-A3B and set the
  install, with-or-without and speak-first requirements. Nothing built. Later the same day, after the user's links to `davinci-resolve-mcp`: plan 6.6
  (the briefing, ProIngest's docs and the Resolve manual as search tools) and 6.7 (a small Resolve
  bridge, Studio only), V11 to V15, Q9 and Q10, tasks 0.6a and 2.11 to 2.14. **Next: the user's
  answers to Q1 to Q10, then phase 0 on a Mac and phase 1 on Linux, which do not depend on each other.**
- **2026-12-02, later** (user: "Move forward with the plan and use your judgement", away): Q1 to
  Q10 taken at the plan's proposals (OQ-112). **Phase 1 built**: the `ask` extra (Linux and
  Windows install nothing new), `core/assistant/` with `modelfile` (the model file, install,
  detect), `gate` (can Ask run here), `backend` (the interface and `ScriptedBackend`), `loop`
  (the conversation), `prompt` (role, briefing, voice, rules); `ui/paths` models folder and
  install-source files; `build/model_pack.py` (7.1). CLAUDE.md has the Mac-only exception.
  **Next: phase 2 on Linux (fix notes, docs search, the read tools, proposals, the CSV writer).**
- **2026-12-02, later still**: **phase 2 built** except 2.13 (the manual, Q9) and 2.14 (the
  Resolve bridge, Q10): `knowledge` (fix notes, docs search), `tools` (the ten read tools),
  `csvedit` (one cell, every other byte kept; checked on turnover161's real CSV), `actions`
  (six propose tools, the closed list, apply with re-check, backup, atomic write, log line;
  OQ-114). **Phase 3 built**: `failed_run` (when Ask speaks first, grouped by cause) and the
  opening message. **Next: phase 4's `MlxBackend` (written on Linux, run on a Mac), then phase 5,
  the window.**
- **2026-12-02, phase 4 written**: `mlx_backend` (the real model through mlx-lm 0.32.2, checked
  against its source; the text handling, `split_turn` and `AnswerFilter`, tested on Linux) and
  `process` (the model in a spawned child, offline, a crash reported as `ModelStopped`; tested on
  Linux with scripted children). Neither has run the real model: MAC_SESSION has the check, OQ-115
  the assumed token limits. 4.3, `--ask-selftest`, built the same day. **Next: phase 5, the window.**
- **2026-12-02, phase 5 built**: the Ask tab, cards carried out through the window's own
  methods, Ask about this, speaking first after a failed or refused run, the Settings section
  with Install Model and Remove Model, the first-launch install with its strip; UI_SPEC 6.5.
  All on Linux with a scripted model (OQ-116). **Next: phase 6 (packaging, CI-Mac) and the rest
  of phase 9's docs; phase 0 and the real model wait for a Mac.**
- **2026-12-02, phase 8's Linux half**: `build/ask_eval.py` (nine cases, the scoring, the Mac
  run that records turns) and `tests/test_ask_eval.py` (cases held to their notes, the scoring
  checked, recordings in `tests/ask_recordings/` replayed). It found QC-100's fix note cut short
  before its full-disk row; fix notes now have their own limit (`knowledge.NOTE_LIMIT`). 7.2, the
  real model file, is being made on the dev machine in `~/ProIngest-model`.
- **2026-12-02, docs**: ARCHITECTURE (the package layout and an Ask section: two processes, tools
  in the window's process, absent elsewhere) and WORKFLOW (where Ask fits). PACKAGING and Ben's
  guide wait for phase 6. **Next: phase 0 on a Mac (V1 to V8), which unblocks phase 6.**
- **2026-12-03, task 2.13, the Resolve manual**: `core/assistant/manual.py` and the
  `resolve_manual` tool, indexed at launch from a PDF in the install folder (OQ-118). Checked on
  Linux with the real Reference Manual, which also showed R8 in `RESOLVE_FIXES.md` citing the Photo
  page's export (fixed: Add to Render Queue, then Start Render, pages 4212 to 4213). The model
  download for 7.2 now resumes a dropped connection (`model_pack.download`).
- **2026-12-03, task 7.2, the model file**: `Qwen3.6-35B-A3B-4bit-38740b8.proingest-model` made
  and verified (plan 5.2 has its SHA-256). It has not met mlx yet: that is the Mac's selftest.
- **2026-12-03, phase 0 prepared** as one session on Ben's Mac (`docs/ASK_TEST_SESSION.md`):
  the `ask-phase0` workflow builds 0.5.60 with Ask (mlx's dylibs and metallib bundled, the build
  failing if the metallib is not beside `libmlx.dylib`) and a test pkg; hidden `--ask-mlx-check`
  and `--ask-bench` (`core/assistant/bench.py`). **Next: the user pushes `ask-phase0`, fills the
  Drive folder and sends Ben the sheet; then 0.6 writes the results in.**
- **2026-12-03, the first phase 0 build**: dmg and pkg built, macOS 14 wheels, metallib in place, smoke test passed; `--ask-mlx-check` failed in the frozen app on the runner with mlx's bare ImportError. The check now prints the cause and also runs unfrozen. **Next: rerun, and hold Ben's dmg until it is understood.**
- **2026-12-03, the cause**: frozen, `No module named 'mlx._reprlib_fix'` (imported by mlx's compiled core); unfrozen the runner's GPU ran it. All of `mlx` is collected now. **Next: the third build; its frozen check should pass on the runner, then Ben's session.**
- **2026-12-03, the third build passes**: run 47122296785, 0.5.61 with Ask and the metadata CSV; mlx runs on the runner's GPU from the frozen app. **Next: Ben's session (`docs/ASK_TEST_SESSION.md`), then 0.6.**
- **2026-12-03, color facts planned** (plan 6.8, phase 11), after turnover170 was reported
  delivered with wrong colors. The user: ProIngest records as much as it can about each clip's
  color at scan and run, Ask reads it, and only as a last resort Ask has Ben export one frame and
  inspects it; nothing is added to Ben's normal export. turnover170's cause is still open
  (OQ-121): the CLFs Resolve exported do not reproduce Ben's two-node grade. Nothing built.
  **Next: Q11, then phase 11 on Linux; Ben's session is unaffected.**
- **2026-12-04**: Q11 answered yes; the plan committed. The user: build phase 11, then a build for
  Ben (the model is already in his Drive folder). **Next: 11.1.**
- **2026-12-04 (later)**: phase 11 built on Linux except 11.8 (held for V16, V17) and 11.11 (Mac).
  11.2 changed the plan: saturation is not said, the run no longer re-measures the grade, contrast
  is split into shadows and highlights, and the plan's "the CLFs warm the picture" was a misreading
  (they make it much cooler; Ben's render is about as cool, with 25% less contrast than
  ProIngest's). Then version 0.5.62 for Ben. **Next: Ben's phase 0 session, then V16 to V18.**

## Phase P. Research and plan (done 2026-12-02)

- [x] P1. Model facts from the model cards and the Hugging Face API: revision, size, license, tool
  format, thinking switches, sampling (plan 3).
- [x] P2. mlx-lm 0.32.2 read at its tag: loads `qwen3_5_moe` and drops the vision weights; `load`,
  `stream_generate`, sampler, logits processors, tool parser selection; dependencies (plan 3).
- [x] P3. mlx wheel floor (macOS 14) and size; the CI runner is macOS 26; uv's deployment target
  (plan 3).
- [x] P4. Freezing mlx: the metallib placement failure and its fix (plan 3).
- [x] P5. Installing: dmg runs no code, pkg postinstall and its sandbox, Gatekeeper on macOS 15
  (plan 3).
- [x] P6. The plan, `ASSISTANT_PLAN.md`, and this list.

## Phase Q. Decisions (the user)

`[~]`: built to the plan's proposal while unanswered (OQ-112, user 2026-12-02: "Move forward with
the plan and use your judgement"). Each is easy to change; Q10 alone blocks something (2.14).

- [~] Q1. Where a set-aside file goes (plan 10).
- [~] Q2. Cloud model for testing, or local only.
- [~] Q3. CSV edits allowed.
- [~] Q4. Does Ben type.
- [~] Q5. Ben's macOS version (14 or later needed).
- [~] Q6. pkg replaces the dmg, or both.
- [~] Q7. Speak first after a scan too.
- [~] Q8. Drive or USB for the install folder.
- [~] Q9. The Resolve manual's PDF in the install folder, or cite our notes' pages only.
- [~] Q10. Resolve Studio or free, and which version.
- [x] Q11. The color facts as a column in the qc ingest log too (plan 6.8). Yes (user, 2026-12-04).

## Phase 0. Checks on a Mac (settle plan 4 before building on it)

Prepared as one session on Ben's Mac (2026-12-03): `docs/ASK_TEST_SESSION.md` is the sheet,
`.github/workflows/ask-phase0.yml` builds what it uses on a push to the `ask-phase0` branch (the
app with Ask and the hidden `--ask-mlx-check`, `--ask-selftest`, `--ask-bench`; and the test pkg,
`build/pkg_test.sh`). Ben has used ProIngest on that Mac for weeks with Drive access and installs
each dmg with the guide's `xattr` line, so the session asks nothing new of him but the pkg. It
opens the pkg from a Google Drive folder only, the route the real install takes; `~/Downloads`
and a USB stick (0.3) and the plist key (0.4) wait unless the Drive route fails.

- [ ] 0.1 **V1+V8, mlx frozen.** A throwaway branch: add `mlx-lm` to the Mac build, a hidden
  `--ask-selftest <model folder>` that loads the model and answers one prompt, build with
  `build/build.py`. Where: CI-Mac to build, Mac to run. Done when: it answers, or the metallib error
  is reproduced and the post-build copy (task 6.4) fixes it; installed and dmg sizes recorded.
- [ ] 0.2 **V2, the wheel.** On the runner, install with `--python-platform aarch64-apple-darwin`
  and `MACOSX_DEPLOYMENT_TARGET=14.0`; check the installed `mlx-metal` is the `macosx_14_0` wheel;
  run 0.1's app on Ben's macOS. Done when: it runs, or the runner is pinned to `macos-15`.
- [ ] 0.3 **V3+V4+V5, the pkg.** A test pkg (`pkgbuild` with a `postinstall` that writes `$1` and a
  listing of its folder to a file in `/Library/Application Support/ProIngest/`). Open it from
  `~/Downloads`, from a USB stick and from a Google Drive folder, downloaded through a browser so it
  is quarantined. Record: `$1` each time, whether the listing worked, whether Open Anyway was
  needed and offered, `xattr -l` on the installed app. Where: Mac, on Ben's macOS version.
- [ ] 0.4 **V6, the first-launch read.** From 0.1's app, read a file in `~/Downloads` and in the
  Google Drive folder; record any consent prompt and its wording with and without
  `NSDownloadsFolderUsageDescription` in the Info.plist.
- [ ] 0.5 **V7, speed and memory.** With Resolve open on a project: model load time, time to the
  first token and tokens per second at 4k and 12k prompt tokens, thinking off and on, and memory
  pressure. Where: Ben's Mac or an M4 Max like it.
- [ ] 0.6a **V12 to V14, Resolve Studio** (only if Q10 says Studio): from a frozen build, import
  `DaVinciResolveScript`, connect, read the open project and timeline; `SetMetadata` a `Shot Type`;
  `ExportMetadata` and compare its CSV's layout with the menu's (R2); find the clip property for the
  ACES input transform. On a test project, never Ben's.
- [ ] 0.6 Write every result into plan 3 and 4, close the V rows, and add what a person must check
  at release to `docs/MAC_SESSION.md`.

## Phase 1. Foundations (Linux)

- [x] 1.1 **Dependencies.** `pyproject.toml`: an optional extra `ask = ["mlx-lm==0.32.2; sys_platform == 'darwin' and platform_machine == 'arm64'"]`; `uv.lock` updated; mypy overrides for
  `mlx.*`, `mlx_lm.*`, `transformers.*` (not installed on Linux). Done when: Linux and Windows CI
  install nothing new; `uv sync --extra dev` unchanged on Linux.
- [x] 1.2 **`core/assistant/__init__.py` and the gate.** `availability()` returns a reason or ready:
  platform darwin, arm64, macOS 14 or later, model installed (1.4), runtime importable (checked by
  `importlib.util.find_spec`, never imported in the window). Tests for each reason with the
  platform faked.
- [x] 1.3 **The model file format** (plan 5.2): `core/assistant/modelfile.py`: read the manifest,
  check its format version, list files. Tests with a tiny fake model file made in a fixture.
- [x] 1.4 **Install and detect** (plan 5.4, 5.5): `install_from(path, dest, progress, cancel)`:
  free space check, stream each stored entry to a temp folder with SHA-256, compare, rename into
  place; a mismatch, a short read or a cancel deletes the temp and raises with a reason.
  `installed_model(root)`: the manifest present and every file at its size, no hashing. Tests: a
  good install, a corrupt byte, a missing file, too little space (faked), a cancel, a second install
  over the first.
- [~] 1.5 **Finding the model file** (plan 5.4 step 1): read `install-source.json`; the image paths
  of mounted ProIngest disk images; beside the app. Pure functions given those inputs; the one
  `hdiutil info -plist` call goes in the module CLAUDE.md allows for subprocesses or a new one named
  for it (decide with the user: CLAUDE.md says ffmpeg and ffprobe go only through `core/ffmpeg.py`).
  Tests with fake inputs. **2026-12-02**: the pure parts built (`install_source_folders`, `find_model_files`, `beside_app`); the `hdiutil` lookup of mounted images is left out while the pkg replaces the dmg (OQ-112, Q6), since then no image is mounted.
- [x] 1.6 **Paths.** `ui/paths.py`: the models folder (`<app data>/Models`), the install-source
  file (`/Library/Application Support/ProIngest/install-source.json` on macOS, nothing elsewhere).
- [x] 1.7 **The backend interface.** `Backend` protocol: `start(messages, tools) -> iterator of
  events` (text, tool call, done, error). `ScriptedBackend` replays a list of model turns for tests.
- [x] 1.8 **The loop** (plan 7): messages in, tool calls run, results appended, stop at an answer or
  8 calls; unknown tool or bad arguments become a tool error the model sees, never an exception;
  context trimmed under a token budget (oldest tool results first, counted by a function the
  backend supplies). Tests through `ScriptedBackend`.
- [x] 1.9 **The system prompt** (plan 6.5, A8): built from the voice rules in `core/fixit.py`'s
  docstring, the tool list and the batch's summary; a test that it names every tool and no rule
  outside the notes. **2026-12-02**: `prompt.py`; the briefing (2.11) is in it.

## Phase 2. Tools and actions (Linux)

- [x] 2.1 **`fix_notes(rule_id)`**: parse `docs/RESOLVE_FIXES.md` and `docs/FAILED_RUNS.md` into
  sections by rule ID (headings `#### QC-xxx` and `### QC-xxx`, and the shared steps R1 to R8 by
  name). Test: every rule in `fixit.ADVICE` and every QC-1xx in `docs/QC_RULES.md` has a section.
  The two docs are bundled into the app (`bundle.datas`). **2026-12-02**: `knowledge.fix_notes`; every ADVICE rule, NO_PLATE, R1 to R8 and every live QC-1xx tested. Bundled on macOS (`bundle.ASK_DOCS`).
- [x] 2.2 **`findings`, `deliverables`**: from the batch, in the Issues dock's order and words. **2026-12-02**: `tools.findings`, `tools.deliverables`; a test holds `findings` to the dock's order.
- [x] 2.3 **`folder`**: one listing per turnover per conversation, cached; skips `proxy` as the scan
  does; names, sizes, kinds.
- [x] 2.4 **`csv_row`, `edl_events`, `color`**: through `metacsv`, the scan's session and the row's
  resolved color; short text. **2026-12-02**: `csv_row` reads with `metacsv.table` (every column, the empty ones left out).
- [x] 2.5 **`probe`**: through `ffmpeg.probe_cached`, only for a file inside a turnover folder. **2026-12-02**: from the scan's `MediaInfo` on the rows, so no file is opened; there is no `probe_cached`.
- [x] 2.6 **`run_log`**: the current log file from the last `Run started`; the `after the run:`
  lines, `Run finished`, and the `running:` line naming a failed file's source. Test on
  `ProIngest-logs-20261110-1419.csv`'s shapes, rewritten as a fixture with no private paths. **2026-12-02**: tested on log lines written in the saved log's shapes, no private paths.
- [x] 2.7 **Action proposals** (plan 6.3): `Proposal` data (kind, target, before, after, why,
  the note's Resolve step); `propose_*` tools that only return proposals; a whitelist check that
  refuses any kind or target outside plan 6.3. Tests for each refusal (an AMF, the delivery root,
  outside the turnover folder, a column other than `Shot Type`). **2026-12-02**: `actions.py`; the details assumed are OQ-114.
- [x] 2.8 **Applying a file change**: backup to `<batch>_ask_backups/<time>/`, temp write, rename,
  log line `ask: ... (confirmed)`; re-check the target first (size and time, or the cell). One
  function per kind: shot code correction (through the batch, as the Shot Code cell does), CSV cell,
  rename, set aside (Q1), turnover folder rename (then the batch's folder updated as New Folder
  Location does). Tests for each, and for a target changed since the proposal. **2026-12-02**: `apply_file_change` for the CSV cell, a rename, set aside and the turnover folder rename; the shot code and app actions are the window's (5.5).
- [x] 2.9 **The CSV cell writer**: edits one cell of a UTF-16 LE CSV and keeps every other byte.
  Test on a copy of turnover161's CSV: decode, edit `Shot Type` of one row, re-encode, and compare
  every byte outside that cell; quoted and unquoted cells; a value that needs quoting. **2026-12-02**: `csvedit.py`; also checked by hand on turnover161's real CSV (UTF-16 LE, LF, 18 quoted fields, 42 columns): every row's `Shot Type` edit changed only its own cell.
- [x] 2.10 **App actions**: proposals for Re-scan (shot, turnover), Build Stringout, Run, Save Logs,
  open the Fix-it report, open in Finder. Core describes them; the window does them (5.5).

- [x] 2.11 **The briefing** (plan 6.6): a short text built from `docs/WORKFLOW.md`'s three tables
  and Ben's role; a test that it names every step's actor and stays under a token budget. **2026-12-02**: written for the model in `prompt.BRIEFING`, tested against WORKFLOW.md's terms rather than parsed from it, because the page's dated notes and rule numbers must not reach Ben.
- [x] 2.12 **`docs(query)`**: bundled ProIngest docs split by heading, BM25 ranking, top passages
  with their file and heading. Tests: known questions return the right section. **2026-12-02**: `knowledge.search_docs`, BM25 in `knowledge.Index`.
- [x] 2.13 **`resolve_manual(query)`**: index a manual PDF by page on first launch (Q9; a PDF text
  library added to the `ask` extra), stored beside the model; the same ranking; passages with page
  numbers. Tests on a small generated PDF; on the Mac, the questions `RESOLVE_FIXES.md` answers
  must return the pages it cites. **2026-12-03**: `core/assistant/manual.py` with pypdf 7.2.0;
  a PDF in the install folder whose name says Resolve is indexed at launch, in the background, into
  `Models/resolve-manual.json` under its printed page labels, with the chapter from each page's
  footer; the tool is offered only when the index exists (OQ-118). Checked on Linux against the
  real DaVinci Resolve 21 Reference Manual (4,444 pages, 74 s to index, 12 MB, a search in about
  10 ms): a question in Resolve's words for each step `RESOLVE_FIXES.md` takes from the manual
  returns a page it cites in the top three (`test_the_real_manual_...`, run with
  `PROINGEST_RESOLVE_MANUAL`). It found R8's citation wrong (page 650 is the Photo page), fixed.
- [ ] 2.14 **The Resolve bridge** (plan 6.7, only if Q10 is Studio and 0.6a passed): read tools and
  the set-field and export actions as cards; backups before an export overwrites a file; refused
  when Resolve is not running or the project does not match. Tests with a fake `resolve` object;
  the `.pyi` from `davinci-resolve-mcp` (MIT, with its notice) for typing.

## Phase 3. Speaking first after a failed run (Linux)

- [x] 3.1 **`failed_run(batch, run_result) -> Summary | None`** (plan 6.4): the conditions listed
  there, grouped by cause (one cause, many files is one item); `None` for a clean or stopped run.
  Tests on batches with each condition and with none. **2026-12-02**: `failed_run.py`.
- [x] 3.2 **The opening turn**: the summary and the relevant findings put into the first message so
  the model starts from facts; a scripted-backend test that the opening has the one-line
  acknowledgement, then checks, then proposals. **2026-12-02**: `failed_run.opening`; the scripted test covers the plumbing (opening, a fix note read, a card offered); its quality is phase 8's.

## Phase 4. The model runtime (Mac; built on Linux, run on the Mac)

- [~] 4.1 **`MlxBackend`** (the only module importing `mlx` and `mlx_lm`): `load(folder)`; prompt
  with `apply_chat_template(messages, tools=..., enable_thinking=...)`; `stream_generate` with
  `make_sampler` and `make_logits_processors` at the card's values (plan 3); tool calls cut between
  `tokenizer.tool_call_start` and `tool_call_end` and parsed with `tokenizer.tool_parser`; the token
  counter for 1.8. *Written and its text handling tested on Linux; unrun on the real model until a
  Mac (MAC_SESSION).*
- [~] 4.2 **The model process**: spawn context, two queues, offline environment set before import,
  started on first use, stopped after the idle minutes and on close; a crash reported to the panel
  as "Ask stopped" with the log line, the app unaffected. *`process.ProcessBackend`, tested on Linux;
  the idle stop and "Ask stopped" are the window's (5.1).*
- [x] 4.3 **`--ask-selftest`** kept from 0.1 as a hidden command for support and for the smoke test.
  *`core/assistant/selftest.py`: the model in its process, the read tools, one question that needs
  `fix_notes`; passes when the note is read and answered. On the real model at MAC_SESSION's check.*

## Phase 5. The window (Linux, with the scripted backend; checked on the Mac)

- [x] 5.1 **The Ask tab** (plan 6.1): conversation view, input box, status line, New conversation;
  absent when `availability()` is not ready.
- [x] 5.2 **Cards**: what, before and after, Do it and No; a done card says what happened and the
  re-scan's result; a refused one says why.
- [x] 5.3 **Ask about this**: on a shot's right-click menu and on an Issues dock finding.
- [x] 5.4 **After a failed run**: `run_controller`'s end of run calls 3.1; when it returns a summary,
  the Ask tab comes forward and the opening turn starts.
- [x] 5.5 **App actions** wired to the existing window code (Re-scan, Build Stringout, Run, Save
  Logs, Fix-it report, Finder), so locks and refusals apply.
- [x] 5.6 **Settings, Ask section**: the model and its state; Install Model... and Remove Model; idle
  minutes; thinking on or off. Shown only on a Mac where Ask could run.
- [x] 5.7 **First launch install** (plan 5.4): on start, 1.5 then 1.4 in a worker, a strip with
  progress and Cancel; the app usable meanwhile; the result in the log and the status bar.
- [x] 5.8 UI tests with the repo's `qt_app` fixture (`tests/conftest.py`) and the scripted backend: tab present or absent, a card done and
  refused, the failed-run opening, the install strip.

*Phase 5 built on Linux (2026-12-02): `ui/ask_panel.py` (the view), `ui/ask.py` (the controller,
the installer and its strip), hooks in `main_window`, `run_controller`, `issues`, `shot_list` and
the Settings page; `tests/test_ui_ask.py`. Not built: 5.7's look in mounted disk images (the pkg
replaces the dmg, Q6). The look and the real model are MAC_SESSION's. Assumptions: OQ-116.*

## Phase 6. Packaging (CI-Mac)

- [ ] 6.1 **The spec**: on macOS only, collect `mlx`, `mlx_lm`, `transformers`, `tokenizers`, `pypdf` and
  their data; bundle the two notes docs. Windows and Linux bundles unchanged.
- [ ] 6.2 **The wheel target** from 0.2 in the Mac CI job and `build/mac_build.sh`.
- [ ] 6.3 **Info.plist**: the folder usage strings from 0.4.
- [ ] 6.4 **The metallib step** from 0.1, if needed, with a check that fails the build when
  `mlx.metallib` is not beside the real `libmlx.dylib`.
- [ ] 6.5 **The pkg** (Q6): `build/build.py` makes `ProIngest-<version>.pkg` with `pkgbuild` and
  `productbuild`, the `postinstall` of plan 5.3; `build/bump.py` and the docs name it.
- [ ] 6.6 **CI**: the Mac job uploads the pkg; the smoke test runs the app **without** a model (A1)
  and checks the Ask tab is absent; a second check runs `--ask-selftest` against a tiny model only
  if one can be made small enough for CI (otherwise a Mac session item).
- [ ] 6.7 **Size**: record installed and installer sizes against PRD's 300 MB; tell the user.

## Phase 7. The model file (a developer, once per model)

- [x] 7.1 **`build/model_pack.py`**: download the two pinned revisions (plan 3), write the manifest,
  `LICENSE` and `NOTICE.txt`, pack stored Zip64 as `.proingest-model`, read it back and verify.
  Tests on a tiny fake model. **2026-12-02**: built and tested on a tiny fake model; it checks each download against the checksum Hugging Face publishes and packs every file of the revision but `.gitattributes`. Not yet run for the real model (7.2). **2026-12-03**: the first real run stopped on a dropped connection, which `http.client` reports as a short read rather than an error; `download` now resumes with Range requests.
- [x] 7.2 Make `Qwen3.6-35B-A3B-4bit-38740b8.proingest-model` and record its SHA-256 in the plan.
  **2026-12-03**: made on the dev machine in `~/ProIngest-model`, 20.43 GB, SHA-256 `50dc0ba0ef5f80bd...`
  (whole in plan 5.2); read back through the app's installer before it was renamed into place.

## Phase 8. The test set (Linux for the scoring, Mac for the model)

- [~] 8.1 **Cases**: turnovers 161, 167, 182; the two saved logs; fixture failed runs, one per
  QC-100 cause; each with the expected cause, fix, action and forbidden actions. *Nine fixture
  cases in `build/ask_eval.py` (five QC-100 causes, QC-111, QC-062, QC-142, QC-150), each held to
  its fix note by a test. The private turnovers and logs are not cases yet: their answers must stay
  off the repo (OQ-117).*
- [x] 8.2 **Scoring** in `tests/`: runs a case through the loop with recorded model turns and
  scores it; CI runs the recorded turns.
- [~] 8.3 **`build/ask_eval.py`**: runs the cases against the real model on the Mac, thinking off
  and on, writes the scores and the turns (which become 8.2's recordings). *Written; unrun until
  a Mac (MAC_SESSION).*
- [ ] 8.4 Run it; choose the default thinking setting; record results in the plan (V10).

## Phase 9. Docs (with the work, not after)

- [x] 9.1 CLAUDE.md: the Mac-only exception; `core/assistant/`; the model process.
- [~] 9.2 `docs/OPEN_QUESTIONS.md`: each assumption made while building, numbered from OQ-111. OQ-111 to OQ-117 so far.
- [ ] 9.3 `docs/PACKAGING.md`: the pkg, the model file, mlx in the bundle, the wheel target, size.
  *Waits for phase 6: until then the plan is the record, and PACKAGING describes what ships.*
- [x] 9.4 `docs/UI_SPEC.md`: the Ask tab, cards, Ask about this, the failed-run opening, Settings.
- [x] 9.5 `docs/ARCHITECTURE.md`: the model process and the loop.
- [ ] 9.6 `docs/guide/install.md` and `reference.md`: Ben's install folder, the first-launch strip,
  Ask; screenshots on the Mac. *Waits for phase 6: guide pages describing Ask before a build
  carries it would send Ben looking for a tab he does not have.*
- [x] 9.7 `docs/WORKFLOW.md`: where Ask fits.
- [~] 9.8 `docs/MAC_SESSION.md`: everything only a Mac confirms, as each task adds it.

## Phase 11. Color facts and inspecting a frame (plan 6.8)

Everything but the V items is Linux. The facts are core and gathered on every platform; only Ask,
which reads them, is Mac only. Real media for 11.2 stay untracked (`Test_Media`, turnover170).

- [x] 11.1 **`core/colorfacts.py`** (Qt-free): the grade's effect from gray steps three stops
  either side of 18% gray run through a `ShotColor`'s looks in ACEScct: contrast (and shadows and
  highlights apart), brightness in stops, warm or cool and green or magenta in stops, and the
  words for them (`models.ColorEffect`). Tests: an identity CLF, a gain (brightness only), a CDL
  in ACEScct (contrast, a warm shift), a Rec.709 CLF on code values, none for no grade
  (`tests/test_colorfacts.py`). 2026-12-04.
- [x] 11.2 **Checked against real frames** (2026-12-04, by hand on Linux, `Test_Media` and the
  turnover170 scratch copies). C2153 (2 nodes): scan x1.19, 0.8 stops brighter, much cooler (1.05
  stops of blue over red), more magenta; frame 1001 x1.19, 0.5 stops, 1.09 stops cooler, more
  magenta. C2103 (1 node): scan unchanged below 18% gray and x1.19 above, 1.8 stops darker,
  neutral; frame x1.17 (it sits mostly above 18% gray), 1.9 stops darker, 0.11 warm. So: the
  scan's words are kept, with contrast split; **saturation dropped** (x1.76 against x1.34 on
  C2103); **the plan's "warmer" was wrong**, corrected in plan 6.8; the run's own measurement of
  the grade dropped (plan 6.8, "Changed while building").
- [x] 11.3 **Scan**: `Grade.effect`, additive, set in `scan` once the row's encoding is known;
  the shape is `colorfacts.grade_shape(looks)`, derived. Tests: round trip, an older grade with
  none, the fixture's 1.1 gain read as log2(1.1) stops at scan.
- [x] 11.4 **Run**: `Deliverable.picture` (`models.PictureFacts`), additive, for a plate and a
  graded still: frame 1001's luma at 10, 50 and 90%, red over blue, clipped shares, from a
  downsampled copy after the chain (`render._describe`). Tests: values against a direct
  computation from the written frame, carried by a pickled `Deliverable`, none for an ungraded
  still.
- [x] 11.5 **Ask reads them**: `color` adds "the grade is 2 CLF nodes (3 and 4)" and "what the
  grade files do, measured on gray: ..."; `deliverables` adds the frame 1001 line under a plate;
  the prompt's rule: color and deliverables first, a frame from Resolve only if they leave the
  question open, and no export steps (11.8). Tests in `test_assistant_tools.py`.
- [x] 11.6 **Cost**: 9 ms a 4K plate for the picture facts; 38 ms a clip at scan with two CLFs
  (OCIO caches the files after). Nothing to make smaller.
- [x] 11.7 **`inspect_frame(shot, file)`** (`core/assistant/inspect.py`, an 11th read tool): the
  frame from an EXR's `timeCode` through the media's start timecode and the delivered In, or one
  that is ProIngest's own frame number, else a timeline timecode in the name (`_01_00_24_09`,
  turnover170's still) through the row's record In and approved In, else a frame number in the
  name; EXR through OpenEXR, the rest through `ffmpeg.decode_frames`; both frames averaged to 960
  wide; the same (2/255), a level difference, a different grade in words, or not the same picture
  (luma correlation under 0.9); then, for a graded clip, both against the clip ungraded
  (`render.source_frame`). Tests with a rendered synthetic plate (`test_assistant_inspect.py`).
  On turnover170 by hand: Ben's frame "has about 25% less contrast and is about 0.1 stops darker
  than ProIngest's".
- [ ] 11.8 **Ben's export steps** for Ask: a section in `docs/RESOLVE_FIXES.md` that `fix_notes`
  returns, from the manual's pages; Ask does not give it until V16 and V17 are settled on a Mac.
  Held; the prompt tells Ask not to give steps.
- [x] 11.9 **Q11, yes**: the `Color` column in the qc ingest log's Shots sheet, after Source
  encoding: "2 CLF nodes (3 and 4): raises contrast about 19%, ...".
- [x] 11.10 **Docs**: OQ-121 (turnover170's open cause), OQ-122 (the assumptions);
  COLOR_AND_FORMAT (2026-12-04 entry); ARCHITECTURE (`colorfacts`, `inspect`); QC_RULES (the
  Color column); MAC_SESSION (the Ask color item, V16 to V18); PROGRESS.
- [ ] 11.11 **Mac**: V16 and V17 (what Ben can export), then V18 (turnover170's deciding test),
  outside Ben's routine.

## Phase 10. Release

- [ ] 10.1 Version 0.6.0 (`build/bump.py 0.6.0`); PROGRESS.md entry.
- [ ] 10.2 The Mac session on Ben's Mac: install from the folder, first launch copy, Ask after a
  forced failed run, a card done, the app without the model file.
- [ ] 10.3 Hand over: the pkg and the model file in one folder (Q8).
