# Implementation progress

Durable handoff record. It is written to be picked up cold: everything a new session
needs that is not already in the code or the docs lives here. Update it at every
commit.

---

## 1. Resume here

**2026-12-04, version 0.5.62**: Ben's build, 0.5.61 plus the color facts (phase 11), from the `ask-phase0` workflow, which follows `fixit-orange`. The model is already in Ben's Drive folder (user, 2026-12-04), so only the dmg is new. `docs/ASK_TEST_SESSION.md` names it.

**2026-12-04, color facts built (ASSISTANT_TASKS phase 11, all but 11.8 and 11.11).** New `core/colorfacts.py`: at scan, what a clip's grade files do, measured in ACEScct on gray steps (`Grade.effect`, additive: contrast with shadows and highlights apart, brightness in stops, warm or cool, green or magenta); in the render, frame 1001 of a plate or graded still described (`Deliverable.picture`, additive: levels, red over blue, clipped shares); and two frames compared. Ask's `color` and `deliverables` say them in words, and a new 11th read tool `inspect_frame(shot, file)` (`core/assistant/inspect.py`) compares a frame Ben exported from Resolve with ProIngest's and with the clip ungraded. The qc ingest log's Shots sheet has a `Color` column (Q11). Checked on real media (11.2): C2153's CLFs come out x1.19 and much cooler both at scan and on the frame; C2103's grade is a curve (flat below 18% gray, x1.19 above), which is why contrast is split. Saturation was dropped (scan and frame disagreed on its size), the run's own re-measurement of the grade was dropped (it repeats the scan less exactly), and the plan's "the CLFs warm the picture" was a misreading, corrected in plan 6.8: they make it much cooler; Ben's render is about as cool with 25% less contrast than ProIngest's. Cost: 9 ms a 4K plate, 38 ms a clip at scan. Not a check: no rule ID. Held: 11.8 (Ben's export steps, until V16 and V17); the Mac items are in MAC_SESSION. OQ-121 (turnover170's cause, open), OQ-122 (the assumptions).

**2026-12-04, color facts planned (ASSISTANT_PLAN 6.8, ASSISTANT_TASKS phase 11).** turnover170 came back from Ben's 0.5.59 run with wrong colors. Measured on the dev machine: ProIngest followed the AMFs' CLFs exactly, and Ben's Resolve render, and a still he grabbed before exporting the AMFs, show a different grade, so the exported CLFs do not reproduce his two-node grade (OQ-121, open; turnover150's one-node C2103 matches). The user: ProIngest records what it can about each clip's color at scan and run, Ask reads it, and only as a last resort Ask has Ben export one frame and inspects it; nothing is added to Ben's export ("I can't ask ben to export additional clips"). Q11 (a `Color` column in the qc ingest log) answered yes. Nothing built yet.

**2026-12-02, Ask in ARCHITECTURE and WORKFLOW (same session).** ARCHITECTURE's package layout lists `core/assistant/`, `ui/ask.py`, `ui/ask_panel.py`, `build/model_pack.py` and `build/ask_eval.py`, and a new section says how Ask is put together (the loop on a worker thread, the model in a spawned offline process, tools in the window's process, cards through the window's methods, absent off a capable Mac). WORKFLOW says where Ask fits for Ben. PACKAGING and the user guide wait for packaging (phase 6), so Ben's guide does not describe a tab his build lacks.

**2026-12-03, the third Ask phase 0 build passes (run 47122296785).** `ProIngest-0.5.61.dmg` and the test pkg built; `mlx 0.32.5 on Device(gpu, 0): the sum of 0 to 999 is 499500` both unfrozen and in the frozen app on the runner, so mlx loads frozen with its metallib (V1 on the runner; Ben's Mac is the answer that counts). Next: the user fills the Drive folder and sends Ben `docs/ASK_TEST_SESSION.md`.

**2026-12-03, version 0.5.61**: Ben's test build, Ask and the plate metadata CSV together, so there is one build for him rather than two numbered 0.5.60. `docs/ASK_TEST_SESSION.md` says so; the `ask-phase0` branch follows `fixit-orange`.

**2026-12-03, the second Ask phase 0 build found it (run 47112910258).** Unfrozen on the runner mlx ran on the GPU (`mlx 0.32.5 on Device(gpu, 0): the sum of 0 to 999 is 499500`); frozen it failed with `No module named 'mlx._reprlib_fix'`, a module mlx's compiled core imports by name (it is in the 0.32.5 wheel). So the runner is fine and the build was missing it: `bundle.ASK_MODULES` now collects all of `mlx`. Rebuild before Ben's session.

**2026-12-03, CI on Windows: the metallib check's message.** `build.check_mlx` named the dylib with the platform's separator, so its test failed on the Windows runner (run 47101392063); it names the app bundle's path with forward slashes now, as a bundle path is.

**2026-12-03, the plate metadata CSV is built (OQ-120 answered).** The user: a different feature from the JSON manifest, which waits; the recommendations for the rest. Each shot folder a run delivers plates into gets `<shot>_metadata_vNN.csv` (`naming.metadata_csv`, read back by `parse_output_name`), a row per `pl` plate of the shot that landed, written atomically after the stringouts and before the reports, in the app (`RunController._stringouts_then_reports`) and the command line. The columns are `AppSettings.metadata_columns`, a new Settings section, Metadata CSV (a `list` field, one column per line; empty is `platecsv.DEFAULT_COLUMNS`); each is one of ProIngest's own or a column of Resolve's metadata CSV (`metacsv.by_file_name`), and a missing value is an empty cell. A file that cannot be written is QC-145 on the plates, holds nothing, and is written again at the next run's end. Docs: QC_RULES, FAILED_RUNS, NAMING_SPEC 3 and 5, PRD FR-10 and FR-12, UI_SPEC 9, ARCHITECTURE, the guide. Assumptions in OQ-120. To try in Resolve: whether a custom `Shooter` field reaches the exported CSV.

**2026-12-03, the first Ask phase 0 build (run 47101381610).** The dmg and the test pkg were built; the mlx wheels are the macOS 14 ones (V2 on the runner) and the build's check found `mlx.metallib` beside `libmlx.dylib`; the smoke test passed. `--ask-mlx-check` in the frozen app failed on the runner: `ImportError: Encountered an error while initializing the extension.` Not yet known whether that is the runner (a VM with no Metal device) or the build. The check now prints the error's cause, and the workflow runs it unfrozen too, so the next run tells the two apart. Do not send Ben the dmg until it does.

**2026-12-03, OQ-120 partly answered.** The user: "The input goes through Resolve; one CSV per sequence, so there will be one with a row for each plate inside EVAN1003 for example". ProIngest reads only the metadata CSV Ben exports from Resolve; one CSV goes in each `<show>/<shotcode>/` folder with a row per plate. Still open before building: whether the tracking tool is the manifest's tracker app and whether this replaces the manifest (5); columns, held plates and the name.

**2026-12-03, version 0.5.60**, the Ask phase 0 test build for Ben's Mac (`docs/ASK_TEST_SESSION.md`), built by the `ask-phase0` branch's workflow.

**2026-12-03, new deliverable noted: a plate metadata CSV in each delivery (OQ-120, open).** The user asked for a CSV per delivery, one row per plate, with the Resolve project's metadata (shooter, location, camera and so on), blank where a value is missing, read by the internal plate tracking tool, its columns expected to change. Recorded with what was checked and seven open questions in OQ-120; nothing built. It may change the JSON manifest planned for the tracker app on 2026-11-09.

**2026-12-03, Ask phase 0 is ready for Ben's Mac (tasks 0.1 to 0.5 prepared, not run).** The user: Ben has used ProIngest on his Mac for weeks with Drive access. So the session is his routine plus one installer: `docs/ASK_TEST_SESSION.md` has the steps for the user (push `ask-phase0`, download, fill a Drive folder with the dmg, the test pkg, the model file and the Resolve manual) and for Ben (the pkg from Drive, the dmg as usual, first launch reads the model from the folder, then one Terminal line with Resolve open that writes `ask-test.txt`). Built for it: `core/assistant/bench.py` and the hidden `--ask-bench` (load time, first token, prompt and generation speed and peak memory at 4k and 12k tokens, thinking off and on, with Ask's real prompt padded by its docs), `--ask-mlx-check` (one sum on the GPU, the metallib check in a second), `--ask-selftest` with no folder uses the installed model; `build/bundle.py` bundles mlx-lm's by-name modules and mlx's dylibs and metallib into `mlx/lib` when the `ask` extra is installed on macOS, and `build/build.py` fails a build whose `libmlx.dylib` has no `mlx.metallib` beside it; `.github/workflows/ask-phase0.yml` builds the app for macOS 14 wheels (V2) and a test pkg (`build/pkg_test.sh`) whose postinstall records `$1` and writes `install-source.json`, so the app's real first-launch path is what Ben exercises. Next: the user pushes, sets up the Drive folder and sends Ben the sheet; then task 0.6.

**2026-12-03, research: a second user on an Intel Mac Pro (OQ-119).** The user: another user, the same job as Ben, will work on a Mac Pro 2019 (24-core Xeon W, Vega II Duo, 768 GB); "Just research for now. First full build out and launch will be on Ben's system." `docs/INTEL_MAC_RESEARCH.md` records what was checked: ProIngest needs a third build for it (the Mac build, `mac_build.sh` and the pinned ffmpeg are arm64 only; PySide6, OpenEXR, numpy, an amd64 ffmpeg and GitHub's `macos-15-intel` runner exist, the runner until 2027); Ask cannot use mlx there, but the same model is published as a GGUF by llama.cpp's own organization and llama.cpp ships an Intel Mac build, CPU only. Ask's prompt is 2,963 tokens before its first word after a failed run (counted with the model's tokenizer), and the one published CPU figure for a similar model would make that over two minutes, so the machine has to be measured; the doc lists how. Nothing built, and nothing will be: "We're only building for the Apple Silicon machine. That's ben's machine." (user, the same day).

**2026-12-03, the real model file exists (task 7.2).** `build/model_pack.py` made `Qwen3.6-35B-A3B-4bit-38740b8.proingest-model` (20.43 GB, SHA-256 `50dc0ba0ef5f80bd0ea11be5d91422c62d9d3ef3e24af11e01809d023b8d65ca`) in `~/ProIngest-model` on the dev machine and read it back through the app's installer. It is not committed. Next for it: a Mac, where `python -m proingest --ask-selftest <model folder>` is the first time it meets mlx (MAC_SESSION).

**2026-12-03, Ask can search the Resolve manual (task 2.13; user away).** `core/assistant/manual.py` indexes a PDF whose name says Resolve, found where the model file is (the install folder), by its printed page labels with the chapter from each page's footer, into `resolve-manual.json` in the models folder, in the background at launch (`ui/ask.ManualIndexer`); the `resolve_manual` tool is offered only when that index exists (OQ-118). pypdf 7.2.0 is in the `ask` extra (Mac only) and in `dev` for the tests, which use hand-written PDFs. Checked here against the real DaVinci Resolve 21 Reference Manual (4,444 pages, 74 s, 12 MB): each step `RESOLVE_FIXES.md` takes from the manual comes back with a page it cites. That check found R8 citing page 650, which is the Photo page's still export; R8 now says Add to Render Queue, then Start Render, pages 4212 to 4213. MAC_SESSION has the check on the Mac.

**2026-12-03, `build/model_pack.py` resumes a dropped download.** The first run for the real model (task 7.2) stopped at the first 5.3 GB part with a checksum error: `http.client` returns a short read without raising when a connection drops and the length was known, so the part was short, not wrong. `download` now fills the `.part` file with up to eight connections, each a Range request from where the last stopped (a server that ignores the Range starts the file again), and a file still short after that says it could not be downloaded. Tested against a local server that drops the first connection. The run for 7.2 was restarted.

**2026-12-02, Ask's test set (phase 8, the Linux half; same session, user away).** `build/ask_eval.py` holds nine cases built like fixtures (five QC-100 causes, QC-111, a QC-062 refusal, QC-142 for a folder called `collected files`, QC-150 after Stop), the scoring (cause, fix, the note read, the card offered, nothing outside the list, the voice; OQ-117), and a Mac run that records the model's turns; `tests/test_ask_eval.py` holds each case to its fix note, checks the scoring, and replays recordings from `tests/ask_recordings/` once the Mac makes some. Building it found QC-100's fix note cut at 1800 characters before its full-disk and crashed-worker rows; `knowledge.fix_notes` now never cuts a note (`NOTE_LIMIT`). MAC_SESSION has the run.

**2026-12-02, Ask phase 5 built on Linux: the window (same session, user away).** `ui/ask_panel.py` is the Ask tab (the conversation, cards with Do it and No, New conversation); `ui/ask.py` runs the conversation off the UI thread, carries a card out through the window's own methods (`rescan`, `relocate_turnover_to`, `set_shot_code`, `start_run`, `save_logs`, `open_fixit_report`, `open_folder`), tells the model what Ben did with his next question, stops the model after the idle minutes, and installs a model file with a strip on the status bar. After Ask renames a turnover folder its card names the new folder while the re-scan runs. Ask speaks first from `run_controller` at a run's end and at QC-062's refusal; Ask about this is on a shot's menu and the Issues dock's; Settings has an Ask section on a Mac that could run it (`AppSettings.ask_idle_minutes`, `ask_thinking`). On Linux and Windows `ui/ask.availability()` says no and none of it appears. `tests/test_ui_ask.py` drives it with a scripted model. UI_SPEC 6.5 describes it; OQ-116 lists the assumptions; MAC_SESSION has the check. Next: phase 6, packaging (`ASSISTANT_TASKS.md`).

**2026-12-02, Ask phase 4 written on Linux (same session, user away).** `core/assistant/mlx_backend.py`: the real model through mlx-lm 0.32.2, the only module importing it, and only when a backend is made; its text handling (reasoning split off at `</think>`, tool calls cut out and parsed, a cut-off call an error the model is told of, and a stream filter that shows Ben only the answer) is tested on Linux. `core/assistant/process.py`: the model in a spawned child, offline, so a crash or a failed load reaches the panel as `ModelStopped` and the window is untouched. Neither has met the real model: `python -m proingest --ask-selftest <model folder>` (hidden, `core/assistant/selftest.py`) asks it one question that needs a tool, and `docs/MAC_SESSION.md` says to run it; OQ-115 has the assumed token limits and presence penalty window. Next: phase 5, the window (`ASSISTANT_TASKS.md`).

**2026-12-02, Ask phases 2 and 3 built on Linux (same session, user away).** In `core/assistant/`: `knowledge` (a rule's fix note from RESOLVE_FIXES and FAILED_RUNS, and a keyword search over the user guide, WORKFLOW, the notes, QC_RULES and NAMING_SPEC, all shipped in the Mac app by `bundle.ASK_DOCS`), `tools` (findings in the Issues dock's order, deliverables, the folder listed once, a CSV row, the EDL's events, the color, the scan's probe, the last run from the log), `csvedit` (sets cells of Resolve's UTF-16 CSV and keeps every other byte; checked by hand on turnover161's real CSV), `actions` (six propose tools on a closed list; a confirmed change re-checks its target, backs up, writes atomically and logs `ask: ... (confirmed)`; OQ-114), `failed_run` (when Ask speaks first after a run, grouped by cause, and its opening message). `metacsv.known_shot_type` added. Not built: the manual search (Q9), the Resolve bridge (Q10), the model runtime and the window. **`ASSISTANT_TASKS.md` progress log says what is next.**

**2026-12-02, Ask phase 1 built on Linux (user: "Move forward with the plan and use your judgement", away).** **`ASSISTANT_TASKS.md` is the handoff for this feature; read its progress log.** Q1 to Q10 are taken at the plan's proposals until answered (OQ-112). New: the `ask` extra (`mlx-lm==0.32.2` on Apple Silicon Macs only; `uv.lock` grows, Linux and Windows install nothing new); `proingest/core/assistant/`: `modelfile` (the `.proingest-model` file, a verified install through a temp folder, the cheap launch check, OQ-113), `gate` (Ask runs on macOS 14+ arm64 with the runtime and a model, else the app is as it was, OQ-111), `backend` (the model interface and a scripted one for tests), `loop` (tool calls, the model's mistakes returned to it as text, 8 calls at most, a 16k token budget), `prompt` (role, the workflow briefing, the Fix-it voice, the rules); `ui/paths.models_dir` and `install_source_files` (Qt's system-wide app data folder, a MAC_SESSION item); `build/model_pack.py` (not yet run for the real model). CLAUDE.md states the Mac-only exception. Nothing in the window yet; the app is unchanged.

**2026-12-02, the Ask plan rewritten and its task list (user: "ok, 3.6, let's write up a plan, double check it so we're not operating on assumptions ... create a comprehensive and detailed task list").** `ASSISTANT_PLAN.md` replaces the first draft (entry below) and **`ASSISTANT_TASKS.md` is the handoff record for the feature**: phases P (done), Q (ten questions), 0 (Mac checks), 1 to 10. The user's requirements the same day: Qwen3.6-35B-A3B 4-bit MLX; one install folder holding the installer and a model file, found and installed automatically; the app works with or without the model; after a failed or partly failed run Ask speaks first, says what is wrong, what to check, and suggests file edits and app actions (Re-scan, Build Stringout, Run) as cards Ben confirms. **Checked**: model revision `38740b8`, 20.43 GB, Apache 2.0 (the LICENSE is in the base repo, not the mlx build); mlx-lm 0.32.2 loads `qwen3_5_moe` and drops the vision weights; mlx needs macOS 14+ and CI's `macos-latest` is macOS 26, whose mlx wheel would not run on Ben's macOS 15, so the build pins `MACOSX_DEPLOYMENT_TARGET=14.0` through uv; frozen mlx needs `mlx.metallib` beside `libmlx.dylib`; a dmg runs no code at install, and a pkg's postinstall runs sandboxed (a forum log shows `installd` denied a read in `~/Downloads`), so the pkg only records where it was opened from and **the app copies and verifies the model on first launch**. Later the same day (user, on davinci-resolve-mcp: "this model should be aware of the Davinci Resolve manuals as well as the ProIngest app and it's mission"): plan 6.6 gives Ask a briefing built from `docs/WORKFLOW.md` (shooters trim with Copy with trim and hand Ben the timeline and metadata), a search over ProIngest's docs, and a search over the Resolve manual with page cites (the PDF from the install folder, Q9); plan 6.7 adds an optional bridge to Resolve **Studio** only (free 21.1 moved Python scripting to Studio), its own small module rather than the MCP server's 390 tools: set Shot and Shot Type, export the metadata CSV, EDL and ALE, relink; the API has no AMF export. Tasks 0.6a and 2.11 to 2.14, questions Q9 (the manual) and Q10 (Studio or free). **Not verified, each a phase 0 task on a Mac**: V1 to V15 in the plan. Nothing built.

**2026-12-02, `ASSISTANT_PLAN.md` (repo root): the plan for Ask, the Mac-only assistant (user: "Then continue"). Nothing built.** An Ask tab in the Details dock; read tools in a new Qt-free `core/assistant/` (findings, the fix note for a rule ID from the two notes pages, the folder listing, a CSV row, EDL events, a clip's resolved color, a probe, the last run's log lines, deliverables); and **exactly the changes the notes mark "Without Resolve: yes"**, each proposed by the model and applied by core only after Ben clicks Apply, with a backup, an atomic write, a log line and a re-scan: the in-app Shot Code correction (preferred to a CSV `Shot` edit: `shot_code_override` survives a re-scan and a new export), one `Shot Type` cell, renaming a clip back to the CSV's `File Name`, setting a file aside, renaming the turnover folder. Never an AMF, CLF, EDL, media content or anything delivered. **Checked**: `mlx-lm` 0.32 takes tools through the chat template and has an OpenAI-compatible server; Resolve's CSV is UTF-16 LE with BOM, LF, commas, some quoted fields (turnover161), so a cell edit must keep every other byte. **Not verified**: which model (guides for a 64 GB Mac name 27B to 35B at 4-bit, about 20 GB, and disagree), freezing `mlx` with PyInstaller, a model's license to redistribute. The model is to be chosen by a scored test set from turnovers 161, 167, 182, Ben's two logs and fixture-made failed runs. **Five questions for the user** in its section 10: where a set-aside file goes, cloud models for testing, where the model downloads from, whether CSV edits are allowed at all, whether Ben types. Order of work: tools without a model first.

**2026-12-02, `docs/FAILED_RUNS.md`: how to read a failed run (user: "start on the failed run notes").** The companion to RESOLVE_FIXES.md and the assistant's second source: what a run finds, which the Fix-it report never lists (it reads only `fixit.ADVICE`, all scan rules). It covers what a failed run looks like (banner, red row, Deliverables tab, the QC log's Issues and Deliverables sheets), what happens to a failed file (deleted from its `.part`, the shot waits for Re-scan, a stopped run is QC-150 and needs none), **how to read the saved log** (the lines a run writes in order, with their Source: `Run started`, `running:`, `wrote`, `failed post-render QC and was not delivered`, `after the run: ... QC-1xx`, `QC summary`, `Run finished`), then failure by failure: QC-062's four messages, QC-100 as a table from the words of its message to the cause and fix, QC-101 to QC-121 (nothing in the turnover: run again, then send the log), the three warnings, QC-150, QC-151, and the stringout's QC-142 to QC-144. **Every message is quoted from the code** (`render.py`, `ffmpeg.py`, `qc.py`, `stringout.py`, `clf.py`, `run_controller.py`) or from Ben's two saved logs (0.5.18, 0.5.55); neither log has a QC-100 or QC-101 to QC-121 failure, and the page says so. Found on the way, not changed: **a turnover folder whose name does not parse cannot get a stringout** except by renaming the folder and choosing New Folder Location (the UI has no field to type the number, date and shooter that QC-005's message says "need manual entry"); a `RenderError` message already starts with the file name and `render._failed` prefixes it again, so QC-100 lines name the file twice; and whether the Fix-it report should list failed runs is not decided. The assistant's plan followed (entry above).

**2026-12-02, `docs/RESOLVE_FIXES.md`: how to fix each thing the Fix-it report lists (user: "start on the per-rule Resolve fix notes").** Step 1 of an assistant that will talk Ben through a turnover, **macOS only** (user, same day: "This only needs to exist in the macos version", an exception to the parity rule to be written into `CLAUDE.md` when anything is built; Ben's Mac is an M4 Max with 64 GB). The user widened its scope the same day: read a failed run's logs and the turnover folder (CSV, AMFs, CLFs, media), troubleshoot with Ben, and fix what renaming a file or editing the CSV can fix. Nothing of the assistant is built. The page has one section per rule in `fixit.ADVICE` (all 40, checked by script, not yet by a test) plus `NO_PLATE`: why it happens, the fix, and **"Without Resolve"**, whether a file rename or move, or one CSV cell, fixes it, which is what the assistant will be allowed to do. A CSV edit is lost at Ben's next export unless Resolve gets the same change, and the page says so. **Every Resolve step is quoted from the DaVinci Resolve 21 Reference Manual with its page** (EDL p.4244, metadata CSV p.4250, AMF p.256-258, ALE p.4248, relink p.415-416, Metadata Editor p.419-420, ACES input p.253-254, drop frame p.144); what came from real turnovers says so, and five steps the manual does not settle are marked "not verified" and listed in `docs/MAC_SESSION.md`. Found on the way, not changed: the manual names the AMF presets **Source Master, Dailies Request, VFX Request**, and calls the camera menu "ACES Input Device Transform" on p.253 but "ACES Input Transform" on p.257 (the Fix-it report uses the latter); QC-001's Fix-it heading says the EDL or CSV "is not in the turnover folder" also when there are **two** of one; and the EDL export carries only the video track with the destination control on, a cause of QC-066 the report does not mention. The failed-run notes followed the same day (entry above).

**2026-12-01, 0.5.59: graded output raised to gamma 2.35, and graded stills delivered like plates (user: the tool should output EXR and mp4 "in sRGB with a gamma just .15 over 2.2"; on the stills, "If the stills have been graded, yes").** The adjustment tested on 2026-11-12 (OQ-91: plain 2.2 sat 5/255 under Ben's Resolve export, 2.35 left 2.6/255) is built and always on, with no Settings switch. `color.gamma_lift` is an OCIO `ExponentTransform` of 2.2/2.35, added after the output transform by `ShotColor.view_transforms` when `ShotColor.lifted()`: the clip is graded (a CLF or CDL look, `ShotColor.graded`, the same rule as `Grade.graded`), it goes through `Gamma 2.2 Rec.709 - Display`, and it does not `passes_through`. So plates, mp4 references, the stringout's pictures and a graded still are lifted; an ungraded clip, another display and a Rec.709 clip kept to its code values are not. **A graded reference still** now carries its clip's whole color (`planner._aux_plan`) and renders through the view chain with a display referred header (`render._display_referred`); an ungraded one is unchanged, linear ACEScg. The EXR header gains `proingest/gamma` = `2.35` on a lifted frame. The stringout shows a landed still whose header names a display as it is (`stringout._display_referred` now takes a still's file as well as a sequence's folder). QC-048 ends `, then gamma 2.35` and names a graded still's chain. The mp4's transfer tag still says gamma 2.2 (`bt470m`): H.264 has no 2.35. Docs: COLOR_AND_FORMAT's dated section, OQ-91, QC_RULES QC-048, the quickstart's stills line, a MAC_SESSION line to compare against Ben's export.

**2026-12-01, the user guide brought up to date (user: "update the user guide ... add screenshots of the ui where it's going to be helpful"; "Keep it concise and not too verbose").** `docs/guide/quickstart.md` and `reference.md` rewritten, about half their length, addressed to Ben, who runs ProIngest himself (see the 2026-11-30 entry below). Corrected where they had gone stale: QC-008 is retired, so a clip with no AMF renders ungraded (QC-009) rather than nothing rendering; **Reset** and **Re-run** were replaced by right-click **Re-scan** on 2026-09-25 and the guide still named them; nothing stops a run but the delivery root (QC-062). Added: the CSV View tab, the stringout line and Build Stringout, the right-click menus, the Issues tab's Fix column, the Fix-it report as Ben's own page. **The guide is Mac only for now** (user: "Just make this mac centric for now"): `install.md` lost its Windows section, and `build/bump.py` no longer writes the setup exe's name into it. The Windows build itself is untouched. **`build/screenshots.py`** takes eight pictures now, adding `csv-view` (a turnover scanned from fixture media with one AMF removed, so the tab shows a `missing` cell), and the demo turnovers are named for a made-up shooter (`SHOOTER`), because the fixtures' folder name is a real shooter's and a turnover heading is in most pictures. No Deliverables picture: the demo batch's deliverable records are stubs. **The guide is handed round as Word** (user, same day: "The docs should be a docx format with an img folder"): the Markdown stays the source, since `tests/test_guide.py` holds it to the window and a .docx cannot be diffed, and `build/guide_docx.py` (python-docx, a new dev dependency) builds the three pages, install, quickstart, reference, into one `docs/guide/ProIngest User Guide.docx` with the pictures embedded, so it stands alone when emailed. The pictures moved from `docs/guide/images/` to **`docs/guide/img/`**. A missing picture stops the build (`tests/test_guide_docx.py`). A picture wider than it is tall is set at the full text width, anything else at half (the metadata pane, Settings). A PDF with the Linux draft pictures was made for the user the same day from scratch, not in the repo: the Mac set replaces it. **Neither the pictures nor the .docx are committed yet**: both are made on the Mac, screenshots first (`docs/MAC_SESSION.md`).

**2026-11-30, 0.5.58: the Fix-it report rewritten for Ben (user: "Ben is colorist and editor. He is the one who runs Resolve and does all the exports. It's up to him to discover and fix all issues. He is not technical and is scared off by a huge list of errors even though they are all due to one issue").** Planned in `FIXIT_REPORT_PLAN.md` (repo root), then built. The user's answers to its questions: Ben runs ProIngest himself; "The input color space is set by the project, ben doesn't look at it or understand it"; the wording table was not reviewed ("I don't have that answer"), so it is as proposed, with the color items pointing at Resolve's `Project Settings, Color Management, ACES Input Transform` (`fixit.COLOR_SETTING`, the name from the Resolve manual); "lensgrid is defunct I believe. But if it's discovered, it's ben delivering by hand". What changed: (1) **Voice**: the module docstring carries the nine voice rules; no line says "the editor", "the tool", "config" or "held back" (`TestForBen.test_the_page_never_speaks_of_its_reader_as_someone_else`); every heading and instruction in `fixit.ADVICE` reworded, each saying what to export again; `EDITOR_HOLDS` is now `PROINGEST_HOLDS`; `FOLDER_MOVED` names New Folder Location; the link's tooltip no longer says "what Ben needs". (2) **Things before clips**: each turnover leads with `fixit.headline` ("One thing to fix. Every clip is waiting."), `_status` says "N of M clips are waiting. K are ready." / "Every clip is ready.", and "When that is done, re-scan the turnover in ProIngest." follows the list; the footer is the version and date only. (3) **One cause is one thing to fix**: `Advice.by_cause` (QC-011, QC-046, QC-047, QC-072) keys an item by rule and detail; other rules stay one item a rule. (4) **Folding**: more than `FOLD_ABOVE = 4` clips go in a `<details>` under their count; "Worth a look" is a `<details>` folded when there is something to fix, open when not; QC-077 and QC-082 (check the grade looks right) moved there, which took turnover161's count from 5 things to fix to 3. Headings count in words under ten (`heading`, "Two clips..."). (5) **The color detail** says "The AMF says: <transform ID>" and "The metadata CSV says: <name>" on two lines, no guess at which is right; the per-clip "Reported by" line is off where the detail already says (`Advice.show_source`). (6) **QC-090, new**: a `lensgrid` Shot Type (any case, `lens grid`, a number; `metacsv.LENS_GRID`) is passed over like a clip with no Shot Type and said once as a warning, so it is listed under Worth a look to deliver by hand; it was QC-010, which held turnover182's `Distortion Grid-24mm.mov` and put it on the report as a thing to fix. **Assumed**: the fold at more than four, Worth a look folded under fixes, QC-077 and QC-082 as notes. **Not changed, for the user**: about ten QC messages in `scan.py`, `qc.py` and `metacsv.py` still say "the tool" (QC-067 "the tool will not choose between them", QC-073, QC-075 "the tool cannot tell which grade is Ben's", QC-077, QC-079) and reach the page as detail lines; they are also the QC log's text, so the plan's section 6.5 asks before changing more than five. **Verified**: `TestForBen` (six tests, turnover182's shape with fourteen clips), `test_scan` `test_a_lens_grid_is_left_for_ben_to_deliver_by_hand`, the pinned strings updated; the everyday suite, ruff, mypy; turnover161 (repo root) and a turnover182-shaped batch rendered and screenshotted in headless Chrome. UI_SPEC 6.3, WORKFLOW (Ben's role, the `lensgrid` row), QC_RULES (QC-090), MAC_SESSION and WINDOWS_SESSION (the folds in Safari and Edge) updated.

**2026-11-30, 0.5.58: the Fix-it report's QC-047 text (user, of turnover182's report: "That message in the report is so cryptic. It should have simply said, this looks like the wrong type listed in the metadata").** The heading is "A clip's input color space looks wrong.", the advice "Check the Input Color Space in the clip's metadata in Resolve.". The detail under it still quotes the AMF's transform ID in full (user: "NO problem with showing the transform ID. The first sentence in the report is what made no sense"). **Turnover182, looked at, no color change made:** every camera clip's AMF names `CSC.Apple.AppleLog_WideGamut_to_ACES.a2.v1`, which the pinned config lacks (it has `AppleLog_BT2020` only). The clips are iPhone 16 Pro, Blackmagic Camera, ProRes 422 LT, tagged BT.2020 primaries, and the older CSV in the folder says `Apple Log`, so this is original Apple Log and the AMF's transform (it reads as Apple Log 2: Apple Log's curve in Apple Wide Gamut, ACES ID `CSC.Apple.AppleLog2_to_ACES`, in the studio config from OCIO 2.6) looks like the wrong Input Color Space set in Resolve. Not confirmed: the turnover's current EDL, CSV and AMFs were not in the folder read (`_published_turnovers`), and whether Resolve writes that ID for plain Apple Log is not ruled out. An Apple Log 2 color space was prototyped (Apple Log curve builtin plus an Apple Wide Gamut to AP0 Bradford matrix, matching OCIO's published test value) and **taken out again**: accepting the ID would have rendered this footage in the wrong gamut. **Verified**: `test_fixit`, which reads the heading from `fixit.ADVICE`.

**2026-11-30, 0.5.58: the stringout's burn-in boxes a little darker and a border on the insets (user: "make the grey box behind the burnins just a hair darker. Also, the picture in picures could use a thin grey border").** `ffmpeg.BURN_IN_BOX` is black at 40%, was 30%. Each picture in picture gets `ffmpeg.INSET_BORDER`, a 2 px `drawbox` in gray (`#808080`) inside its own edge, after the scale and before its label, so its size and corner are unchanged. **Assumed**: 40%, 2 px, mid gray; each is one constant. **Verified**: `test_ffmpeg` box assertion, `test_stringout` `test_an_inset_has_a_border_under_its_label`, and a rendered frame looked at. UI_SPEC's stringout section updated.

**2026-11-25, unreleased: a plate already in Rec.709 with no color files is delivered as the standard EXR from its own pixels (user: "There will be cases where a pl element is in Ben's timeline and it's already in Rec 709. There will be no color correction files to match. In those cases, just make an exr sequence that is our standard exr, but from the Rec 709 files.").** Before this, a clip with no AMF whose CSV `Input Color Space` was Resolve's `Rec.709 (Scene)` (INCA6010, 2026-10-12) was QC-047 and held, because the config has no space by that name. `color.csv_encoding` now reads a CSV name that starts `Rec.709` / `Rec709` and says neither linear nor log, and that the config does not already know, as `color.DEFAULT_VIEW` undone (`inverse_view`), the same encoding turnover144's display referred chart came in on (`scan._build_row` calls it). A name the config knows is never reinterpreted. `ShotColor.view_transforms` returns no transform when the source is the very view the plate goes out through and there is no look, so the plate is the source's code values exactly (the round trip was within 0.7/255 and twice the time, 5.5 s against 2.8 s a 4k frame). Everything else is the standard EXR: name, DWAA 45, timecode, Rec.709 chromaticities, `proingest/colorspace` Gamma 2.2 Rec.709 - Display, `proingest/source_encoding` the inverse view, origin `CSV`; QC-009 info says it is ungraded. An aux still in Rec.709 went to ACEScg through the inverse view, as the chart did; since the review fixes below it is held (QC-047). **Assumed (OQ-110)**: which names count; that a `Rec.709 Gamma 2.4` clip keeps its code values rather than being re-encoded for a 2.2 display; and that an AMF, when there is one, still wins. **Verified**: `test_color.TestARec709Clip`, `test_scan` `test_an_event_with_no_amf_in_rec709_renders_from_the_csv`, `test_clf` `test_a_source_made_for_the_view_passes_through_untouched`; the two Fix-it QC-047 tests now use `Cineon Film Log` as their unknown space. A synthetic turnover (no AMF, `Rec.709 (Scene)`) scanned and run headless: no hold, 5 written, the raw 4k EXR a flat 0.2001 from a 0.19995 source. Not yet seen on a real Rec.709 clip from Ben. **Review fixes, same day (all seven findings of the `/code-review high` on this change; user: "there will still be a clf file with a pl that is rec709").** (1) **A CLF's descriptors are read** (`color.clf_on_source`, at scan in `scan._grade_of`): absent or ACES2065-1 is applied in ACES2065-1 as before; Rec.709 both ways is `GradeLook.on_source`, applied to the source's own code values before the input transform (`ShotColor._source_legs`), and only on a source that is a Rec.709 display undone (`color.is_rec709_render`), else QC-076 error; any other descriptor (ACEScct, Rec.709 in and ACES out) is QC-076 error. (2) **An AMF that names no input transform leaves the CSV's `Input Color Space` standing** (`Grades.attach`), origin `CSV`; it used to overwrite it with None and hold the row with QC-046. (3) **An aux still whose only color is a CSV Rec.709 name is QC-047 error, held** (`qc._rec709_still`): `Rec.709 (Scene)` is the camera curve, not a display render, and the still is converted to ACEScg. A plate is unaffected; a still whose AMF says inverse output transform (turnover144) is unaffected. (4) **QC-048 uses `ShotColor.passes_through`**, the same test the render uses, and says the plate kept its code values. (5) **`ShotRow.csv_input_color_space`** keeps what the CSV said (additive, no schema bump): quoted in QC-009, the Fix-it detail and the metadata panel (`CSV says`), and written to the EXR as `proingest/csv_input_color_space`. (6) **A name with 2.4 or 1886 reads as `color.REC1886_VIEW` undone**, and **with no AMF `clf.shot_color` sends a display referred source out in its own display**, so a gamma 2.4 clip keeps its code values and its header says `Rec.1886 Rec.709 - Display` (the reference is tagged bt709). With an AMF, its output transform still decides. (7) **`color.is_rec709_name`** also takes `BT.709` and `ITU-R BT.709`, and refuses `lin` as a word, log, HLG, PQ, ST 2084 and Rec.2100. **Verified**: `test_color` `TestARec709Clip` and `TestAClfsDescriptors`; `test_clf` the three Rec.709 CLF chain tests and the two own-display tests; `test_scan` `TestTheAmf` four new; `test_qc` QC-009, QC-047 (three) and QC-048 (two); `test_exr`, `test_models` round trips. ruff, ruff format and mypy clean. Still not seen on a real Rec.709 clip or CLF from Ben: what Resolve writes in a Rec.709 node's descriptors is assumed (OQ-110).

**2026-11-19, 0.5.57: the 2026-11-11 work released, and the review's open questions half answered (user: "let's finish up. commit and build this").** Everything in the 2026-11-11 entries below ships in this version. Answered and **decided but not built yet**, for the next session to plan as one change: (1) OQ-100, matching is per EDL, not per event: an EDL with any named event matches by name only, an unnamed event in it matches nothing and gets one turnover line (info or warning not picked); an EDL with no names matches by timecode as now (Turnover199, Turnover121). (2) OQ-102 (2), the In/Out cell refuses a frame outside the clip's media as it is typed, inline, so no editor error reaches Fix-it, and `fixit.EDITOR_HOLDS` goes; whether In after Out (QC-032) is refused too is not answered (suggested: no, it holds). Confirmed as built: OQ-102 (1) and (3), OQ-104. OQ-101: no fades (the `BL` skip stays as a guard); plain dissolves are used, so (1) waits on a real export of a frozen clip dissolving in and out. Not yet answered: OQ-103, OQ-105 to OQ-109, and whether a reference still keeps its source values or stays linear ACEScg (it is ungraded either way, user). **Plate gamma, investigated, no code change:** Ben finds the gamma "a bit off". His session is ACES 2.0, ACEScct, output `Rec709-D65_100nit_in_Rec709-D65_Gamma2pt2`, which is what the tool uses. Against his EXR of INCA3001 frame 1090 the tool is 5.0/255 dark (mids 7.9); `sRGB - Display` is worse, a 2.35 power closes half, a per channel curve `x^p + c*x(1-x)` fitted to that frame gets to 1.4. The shape (ends fixed, mids up 5 to 8%) points at decode levels (C2103.MP4 is tagged full range, no matrix) or a grade outside the CLF more than at gamma. Test frames are in the untracked `Test_Media/gamma_test/`; Ben is to judge them, and a three step export (no grade no output transform, grade no output transform, both) of a confirmed frame would find the cause (OQ-91).

**2026-11-11, a second full-repo review and its fixes, in 0.5.57 (user: "I'd like to run a detailed code review of this repo", then "Fix them all").** Six read-only reviewers (ingest, QC and Fix-it, render, outputs, UI runs, UI views and build) found 3 high, 13 medium and about 30 low findings; the three highs were reproduced by the coordinator. Five fixers then worked one area each in a git worktree, each new test run against a6ef921 first and failing there; the coordinator merged them, made the new open questions contiguous (OQ-100 to OQ-109, all assumed, for the user to confirm) and ran everything together. By area:
- **High**: (1) a delivered row that is skipped, held by an error, or in a held turnover keeps its deliverables and `delivered_range` (`planner._hold`; it went through `_record(row, RowPlan())`, which emptied them, so turnover161's QC-046 Run, a QC-069 blink or a skip and unskip re-rendered the shot at v02), `TestAHoldKeepsWhatWasDelivered`; (2) a separate wav's chain is `adelay,atempo,apad,atrim` (atempo first lost the delay and half the length at 1.001 on ffmpeg 6.1), `test_a_late_start_at_a_shooters_rate_keeps_its_length_and_onset`, `test_the_reference_mp4_delays_before_it_speeds_up`; (3) an `M2` goes to the event whose source In is its entry timecode, the reel only breaking a tie (Resolve writes `Master` for every camera clip, so the reel check of the morning put an outgoing freeze on the incoming clip), `TestTheIngestReviewOf20261111`, OQ-101.
- **Ingest** (`clf`, `scan`, `handover`): a `BL`/`BLACK` event is dropped and takes no AMF position (`TestADissolveToBlack`, OQ-101); an unnamed event no longer switches a named EDL to timecode matching, matching is per event (OQ-100); CSV View reads the scan's folds (`scan.Fold`, `folds=`) instead of matching QC-072 text; a `;` timecode is still QC-002 with a readable message (QC_RULES QC-002/027 say so; COLOR_AND_FORMAT no longer claims an `FCM:` line is read); the EDL decodes as utf-8-sig, then cp1252 (`TestTheEdlText`); `_attach_audio` stats a wav only under a path map; dead QC-004 branch and the unused `show_pattern` of `load_session` and `read_session` removed.
- **QC and Fix-it** (`qc`, `fixit`, `exports`): no QC-151 on a row marked for re-run; the Fix-it count and total use one list, skipped rows are left out, and a row held by an editor error (QC-031/032) counts ("Nothing to fix. The clips held back are waiting on the editor.") (`TestTheCount`, OQ-102); QC-077 advice "This part of the AMF is not applied."; QC-066/067 no longer also raise QC-046; `fixit.write` uses `atomic.replace`; the Issues sheet says "held this shot back" for a held turnover and "row skipped" for a skip; "canceling"; the footer date is US order. QC_RULES and the summary CSV: QC-062 alone stops a run, QC-068/072 on the Fix in Resolve list, QC-046/066/068/072/075 rows corrected.
- **Render** (`planner`, `ffmpeg`, `render`, `color`, `atomic`): a turnover with a holding QC-001/002/004 is held like QC-069 (`models.TURNOVER_STOPPING_RULES`, shared with Fix-it); an ffmpeg override named `ffmpeg7` or `ffmpeg-9.0.1` is used as given (`test_an_override_with_its_own_name_is_used_as_given`); every child starts through `ffmpeg._spawn`: a terminated worker kills its children (POSIX SIGTERM handler, a Windows kill-on-close job object via ctypes, untested here), Stop kills reference encodes, audio and JPGs as well as decodes, a decode with no frame for `DECODE_TIMEOUT` is killed, and the retry round waits out a held `.part` (`atomic.LONG_PATIENCE`) (`TestAWorkerTerminatedWithItsPool`, `TestAStopThatKillsTheChild`, `test_a_stalled_decode_is_killed`, OQ-103); `DEFAULT_DISPLAY` is the default view's display; the LUT is written through `atomic.replace`. ARCHITECTURE (cancel, step 8) and COLOR_AND_FORMAT (grade after the resize; QC-008 line) match the code.
- **Outputs and build** (`naming`, `settings`, `__main__`, `batchfile`, `expiry`, `build/`): `settings.save` goes through `atomic.replace` and removes its temp on a failed write; the CLI `run` saves the plan in flight, saves again in a `finally` (Ctrl-C exits 130), then builds the stringouts and writes the QC log and tracker (no Fix-it report, OQ-104) (`TestARunStoppedPartWay`); `scan --save x.pibatch` names the batch `x`; report names come from `naming` (`qc_log_xlsx`, `shot_tracker_xlsx`, `fixit_report_html`, `report_batch_name` replacing separators and Windows-illegal characters, OQ-106); `ShotIdentity.show` is `shot_code[:-4]`; an old `re01` name counts toward the version and a loaded `re` row is `recon` (OQ-105); out-of-range numbers in settings.json read as the default (`settings.RANGES`); NAMING_SPEC section 5 tree corrected; expiry dates in US order; `.gitattributes` keeps `proingest/resources/ffmpeg/*` byte for byte; the smoke test expects the HD reference mp4.
- **UI** (`run_controller`, `autosave`, `main_window`, `shot_list`, `settings_form`, `toolbar_help`, `handover_view`): Stop during planning puts the rows and the batch file back (`TestStopDuringPlanning`, OQ-107); a pending autosave is written before Run, Export and Build Stringout and the timer waits while a run is busy; closing asks every worker to stop and waits once (5 s); New Folder Location honors the expiry; the choosers no longer stat the mount; Tab from a cell nobody edits goes to the next editable cell; the Run tooltip names QC-009, not the retired QC-008; columns cannot be dragged under the pinned ones; Skip Turnover keeps an earlier reason; the In/Out display mode is kept per batch in `settings_overrides["display_mode"]` (OQ-108); Settings refuses a 0 in a resolution and a shortest shot above the longest; Run or Export of an unsaved `untitled` batch asks for a Save first (OQ-109); a settings file that cannot be written is a status line, not a raised slot.
Mac and Windows checks added to `docs/MAC_SESSION.md` and `docs/WINDOWS_SESSION.md` (a worker ended mid run, Stop mid encode, a CRLF clone's ffmpeg verify, a locked settings.json, a chooser's vanished start folder, closing during a hung scan). The Windows job object's first real run is the Windows CI job.

**2026-11-11, the user's answers to the review, in 0.5.57.** (1) "Audio, should be the cut. Only the cut on the timeline": a separate wav is counted from the cut's In (`planner._Shot.audio_start`, `DeliverableJob.audio_start_frame`), so a trim in skips only the trim and a picture extended before the cut gets leading silence (`ffmpeg._audio_fit` delay, `adelay`); the picture's own track still counts from the file's first frame; QC-043 was already right. Tests `TestASeparateWavCoversTheCut`, `test_a_late_start_is_leading_silence_and_the_length_holds`. (2) "Free-space floor, this is silly, we dont need to qc this": **QC-063 retired**, `check_free_space`, `estimate_output_bytes` and the EXR floor removed, `RUN_STOPPING_RULES` is QC-062 alone; pre-flight still clears a QC-063 saved in an older batch. (3) The scene-linear reference clipping above 1.0: left for the user to find and re-run. OQ-99 updated.

**2026-11-11, a code review and its fixes, in 0.5.57 (user: "run a comprehensive code review on this repo and fix what you find... pay attention to the fix suggestions in the fix it links and also in the CSV Viewer... Keep solution text short").** Three reviewers (today's UI diff, today's core diff, a fresh pass over the rest of `core/`) plus a read of every Fix-it and CSV View line. Fixed: **CSV View reads through the scan** (`handover.build(folder, turnover_id, settings, probe_cache, scanned)` runs `scan.scan_turnover` and lays out its rows; the first version re-derived the scan and disagreed on an unnamed EDL, a clip cut at two ranges, an HDRI's or avidRef's AMF, a style frame, a generator, a CLF the scan skips) and now shows QC-012/013/014/015/022 on File Name and QC-065 on Shot Type; **its reads in flight** (per-turnover epochs in `MainWindow._forget_handover`, cache keyed by turnover id, never the last turnover's table under another's name, the turnover kept across a re-scan, Refresh View not lost during another read, Settings Apply re-reads, Re-scan grays out while locked), the pinned column's row heights (shown columns only), keyboard scrolling under it (`_Table.scrollTo`) and its 1px border; **scan**: QC-066 rows dropped only on a named EDL (a timecode miss emptied a turnover silently), three same-named stills offered different numbers, an AMF at the index naming the clip wins over another export's (QC-075), one `qc.free_names` for the scan, Fix-it and CSV View; **older core**: source timecode through midnight (`frames.unwrap`, `frames_per_day`; a cut was misplaced, an event dropped), a single EXR still read by OpenEXR not ffmpeg (values above 1.0 clamped or zeroed), an ffmpeg override naming the ffmpeg binary finds ffprobe beside it, a timed-out ffmpeg/ffprobe is a failed exit not a crash, report/batch/stringout renames wait out a Windows hold and leave no `.part` (`core/atomic.py`), an M2 under a dissolve only for its own reel. **Text**: every Fix-it advice cut to a heading and one short instruction, QC-020 added, QC-082 reworded (the AMF names no CLF; its CDL was used), QC-068 lines name the clip and event, QC-011 lines without the "reported by" note; CSV View tooltips end with what to do. **Left as is (user, 2026-11-11: "Let the user discover, trouble shoot and run again")**: the reference mp4 of a scene-linear EXR may clamp above 1.0 in ffmpeg's scale (seen on 6.1, not checked on the bundled 9.0.1; was already open from 2026-11-08). Tests: `TestCsvViewReadsInFlight`, `test_handover.py` `TestItAgreesWithTheScan`, `TestTheReviewOf20261111` (scan, ffmpeg), `TestFreeNames`, `TestMidnight`, `TestAMotionEffectUnderADissolve`, `TestASaveRefusedByWindows`, `TestASingleExrStill`.

**2026-11-11, a polish pass over the whole UI, in 0.5.57 (user: "run through the ui using impeccable and make adjustments to create a more polished look overall").** Refinement of the existing dark theme, not a new look. Defects fixed: no app palette was set, so anything the stylesheet missed took the platform's colors (`ui/app.py` `dark_palette`, applied in `build_application`); no `QComboBox` style, so the Log tab's level list was pale on white (one shared rule now, the CSV View picker's own rule folded into it); the Settings spin box's styled buttons drew no arrows, so its steppers are gone (`NoButtons`: typing, the wheel and the arrow keys still step it) and their rules removed; secondary text at `#5c626d` was about 3:1 against the ground, below 4.5:1, so metadata labels, the metadata placeholder and Copy, Settings' help lines and the timecode under In/Out are `#868d9a` (`#5c626d` is now disabled text only); the In/Out/Dur/Max headers sat left over right-aligned numbers (`ShotListModel.headerData`); the Log tab's Level column cut WARNING. Added: Run filled with the accent as the toolbar's primary action (`#toolbar_run`); themed tooltips, thin dark scroll bars, the dock separators as a band instead of a dotted grip, menu item padding; the CSV View's previous and next drawn as chevrons instead of text arrows, and its changed-since-scan line without the 2px amber left edge. The theme's header now lists the in-between shades it uses. Tests in `TestThePolishPass` and the palette test. Checked offscreen with `build/screenshots.py`; the Mac and Windows look is a session item.

**2026-11-11, the CSV View tab, in 0.5.57 (user: "Please build option A", of four HTML mockups; "This new tab should be named CSV View").** A fourth tab in the Details dock (UI_SPEC section 6.4): every clip the metadata CSV lists or the EDL cuts, six columns (File Name, Shot, Shot Type, Timeline, AMF, CLF), Show all columns for the CSV's own. `core/handover.py` reads the folder (no Qt; `metacsv.table` gives the raw columns); `ui/handover_view.py` draws it; the window reads a turnover only while the tab is shown, on its own `Background` (`handover_reader`, not a batch lock), once per turnover until a scan of it. The AMF pairing moved into `scan.Grades.match` (was `_Grades.attach`), which the scan and the tab both call; `fixit._turnover_name` is public. Tests `tests/test_handover.py` (turnover161's shape, and that it pairs AMFs as the scan does) and `TestTheCsvViewTab` in `test_ui_shell.py`. Mac and Windows checks added. Then (user, 2026-11-11, "fix the name not staying pinned and add a prominent Update button", the button "named Refresh View"): **File Name pinned** by a `QTreeView` over the table's left edge sharing its model and selection model (Qt's frozen column pattern), placed on the viewport's resize and level with the table because its delegate sizes a row by the tallest cell across all columns, as the table does (a problem's dot makes rows 2px taller); **Refresh View**, a filled accent button first on the tab's top line, `MainWindow.reread_handover` drops the turnover in view's cached handover and reads the folder again, no scan; off with no turnover in view and during a read. Checked offscreen on turnover161 scrolled sideways and to the bottom. Only a scanned turnover shows (user, 2026-11-11): "Run a scan on a turnover." before any, "Scanning <turnover>..." while the one in view is re-scanned (`_rescanning`); the tab now also refreshes on `set_batch`, a scan's start and its finish. Then (user, 2026-11-11, "build the picker and the changed-since-scan notice"): a turnover picker (previous, a list, next) that selects the heading in the shot list (`ShotList.select_turnover`) rather than keeping its own turnover, so the two cannot disagree; and `handover.build(..., scanned=(edl_digest, csv_digest))` sets `Handover.changed`, shown as an amber "has changed since the scan. Re-scan to deliver it." line with a Re-scan button (`MainWindow.rescan([turnover])`). AMF/CLF-only changes are not caught (no digest of them at scan time). The title line no longer repeats the turnover's name. The picker is the only `QComboBox` the theme styles; the Log tab's and Settings' are unstyled (not changed). Everything from 2026-11-11 is uncommitted on `fixit-orange`.

**2026-11-11, turnover161's bugs, in 0.5.57 (user: "Let's fix the tool's bugs that were found. Please be certain that the fix it link would have flagged all these user errors and would have explained them, simply").** From the user's log `ProIngest-logs-20261110-1419.csv` (0.5.55 on the Mac) and the folder itself, copied into the repo root, untracked. What happened: at 14:15 a new EDL had arrived with no AMF beside it, so every clip was held by QC-046; the AMFs exported later, with Resolve's `Still` preset, were all ignored. Fixed:
- **`Still` preset AMFs are read** (`amf._INDEX`): the timeline index is the last number, with or without the `Dailies Request` timestamp. Test `test_the_still_preset_writes_the_index_last`, `test_an_amf_from_the_still_preset_grades_its_clip`.
- **A clip no EDL event cuts is left out** (user, of C2194: "If so, ignore it"), with one QC-066 info on the turnover (`scan._off_timeline`), so it no longer holds a cut clip back by sharing its name (QC-011) or gets QC-030/034/089 for its whole length. A pre-render HDRI row keeps its QC-066 error. Tests that used a missing file not on the timeline now cut it.
- **Two AMFs naming a clip, none at its index, is a QC-075 error**, which was a silent "ungraded". A folder with no AMF at all is one QC-075 info (`scan.NO_AMF`), and the Fix-it report's QC-046 line says so.
- **The Fix-it report says each of turnover161's mistakes**: QC-011 names both clips and the next number ("C2196.MP4 and C2209.MP4 are both SHOT3012 cp02. Make one of them cp03."); a file on the timeline the CSV leaves out, the two HDRIs, is a QC-068 warning per clip; two different files with one still's name, the two bare `colorChart`s, is a QC-072 warning with the number to use. QC-068 and QC-072 joined `RESOLVE_FIX_RULES`. Test class `TestTurnover161` in `test_fixit.py` rebuilds the handover from fixture media and reads the page.
- QC-001 no longer says "his metadata CSV is missing".
Assumptions in OQ-98. Not changed, worth raising: QC-082 ("A clip is missing a CLF file") fires on clips whose AMF names no CLF at all, so nothing is missing, and QC-077 on every CLF-graded clip; both are noise on turnover161.

**2026-11-09, the rest of the 2026-11-08 review, no version change yet (user: "Please fix the remaining items").** Six agents fixed one area each in a git worktree, each test run against the code before its fix and failing there; the coordinator merged them, resolved the doc conflicts and two cross-chunk clashes, and ran everything together. New open questions, all assumed and for the user to confirm: OQ-92 (QC-011 on HDRIs and Avid references), OQ-93 (an HDRI EXR the CSV lists and no event cuts), OQ-94 (what the Summary counts as delivered), OQ-95 (one version per shot when a stopped row meets a new one), OQ-96 (crash recovery), OQ-97 (stopping the stringouts). By area:
- **Ingest** (`scan`, `metacsv`, `clf`, `media`, `ale`, `amf`): an HDRI cut on the timeline needs only its pre-render (QC-012 only with neither); every row, Avid references included, is cut by `scan.cut_in_file`, once, so the mp4 and the stringout show the same frames; an HDRI EXR row no event cuts is dropped with one turnover QC-080 info (`scan._hand_delivered`); a dissolve's incoming event takes `TO CLIP NAME`; a sequence with gaps spans first to last frame; the probe cache key includes a sequence's range; a freeze matched by timecode is a freeze; the duplicate `Shot Type` check knows every kind (QC-065); HDRI, style frame and as-is rows keep Start TC and Take; Start TC is read at the timeline rate; a truncated UTF-16 CSV or ALE, a folder that cannot be listed, a vanishing file and an AMF with no `#` run are QC results, not crashes; `.AMF` is found in any case; the media walk is one `scandir` stat per file.
- **QC and Fix-it** (`qc`, `fixit`): the log says "holds this shot back" only when `result.holds`; QC-011 keys on the element, so `pl01_wit01` and `pl02_wit01` differ, and it runs on every kind that delivers a file, at scan and after an edit alike; QC-063 counts a sequence's frames and only rows that will render; a turnover's QC-071 no longer reads as stopping delivery, and QC-001, 002 and 069 say every clip is held; QC-121 is an error for a cut wav; QC-046's "Reported by" names the AMF when one matched.
- **Render** (`planner`, `render`, `exr`, `color`): an old batch's `hdri` copy deliverable is dropped so the row can finish, and the dead HDRI copy code is gone (old names still count toward the version); an HDRI plans through the same `_Shot` and tail as every row; a CG EXR's data window is placed in its display window rather than stretched; a scene-linear source's reference gets the shaper (above 1.0 still clips, as swscale does; COLOR_AND_FORMAT); a deliverable that failed its checks shows failed during the run; the checks and the rename are inside the discard envelope, with retries for a refused rename; one shot folder gets one version per run; an odd-sized as-is source is padded to even; a pool retry accepts its own landed file after checking it. COLOR_AND_FORMAT no longer promises hardware encoding.
- **Outputs** (`stringout`, `exports`, `naming`, `settings`, `batchfile`, `models`): `stringout.build` catches every failure as QC-142 (EXR, CLF, OCIO, ffmpeg timeout) and one unreadable first frame stands in for that event only; each delivered folder's header is read once per plan; reports and the stringout file under the corrected show; delivered means every deliverable landed, with a new "Rows not rendered" line; the Shots sheet's snapshot columns are headed Turnover In/Out; a Max available of 0 is written; one bad settings field reads as its default and the rest load; a batch named `melt_10.30` is `melt_10.30.pibatch`; the missing-media card breaks Windows paths at `\`; `Turnover.timeline_start` is removed (record TC is the EDL's own); names past v99 and frame 9999 parse. The Issues sheet says "stopped the run" only for QC-062 and QC-063 (coordinator, after chunk B saw it).
- **Runs and threading** (`run_controller`, `runner`, `background`, `main_window`, `app`): before the first job the batch file is written with the planned outputs marked `rendering` (`batchfile.save_in_flight`), and on load or plan an unrecorded deliverable whose final file exists is taken as landed (`batchfile.landed_unrecorded`), so a crash leaves neither a v02 re-render nor a QC-100 "already exists"; QC-150 (phase B) no longer holds a row, which had stopped a stopped row from resuming; Stop reaches the stringouts (`cancel` threaded into `stringout.build`), the QC log and tracker are still written, and a thread that will not stop at quit is detached (`background.abandon`, `os._exit` after the logs flush) rather than destroyed, which aborted Qt; opening a batch and dropping folders check the disk off the UI thread; Stop is live after a stopped run; a refused close disarms; nothing starts after the close; the Fix-it link is locked while anything is busy. **Not done**: autosave and Save still write on the UI thread, and an autosave during pre-flight reads a batch the background step is changing.
- **Views and build** (`shot_model`, `shot_list`, `issues`, `deliverables`, `settings_form`, `build/`): an unusable show pattern is refused in Settings, inline, and on the command line (`naming.show_pattern_problem`); a typed timecode resolves across midnight to the value nearest the one it replaces, so an unchanged commit is a no-op; a double-click opens one folder; the search box matches `.`, `-` and spaces; Up and Down skip headings and stringout lines; clicking a status dot opens Issues on that shot; `bump.py` keeps line endings; `fetch_ffmpeg` times out and catches a reset; `build.py` checks the ffmpeg binaries' sha256 against the lock.
Mac and Windows checks added to `docs/MAC_SESSION.md` and `docs/WINDOWS_SESSION.md` (Stop and close during the stringout, a force-quit mid render, a dotted batch name, the status dot, a rename refused on a Drive mount, a backslash card path).

**2026-11-08, the first four fixes from a full-repo review, no version change yet (user: "Start working on the first 4, test thoroughly. Then come back and let's work on the rest of the list").** Six reviewers read all of `proingest/` and `build/`; the ranked list of about 65 findings is not in the repo (it was given to the user in the session). These four stopped batches from running or re-rendered delivered work:
1. **QC-151 no longer stops a run.** `qc.must_fix` returned every batch-scope error, and QC-151 is batch scope, so one leftover QC-151 raised the must-fix popup on every later Run, with only an Export to clear it. It now asks `qc.RUN_STOPPING_RULES` (QC-062, 063), as QC_RULES already said. Tests in `TestBlockingResults`, and `test_a_qc_151_from_the_last_run_does_not_stop_the_next` in `test_ui_shell.py`.
2. **A delivered Avid reference, measurement or recon no longer fails QC-151.** `qc._identity_fault` compared `parsed.elem`, which an `avidRef01`/`meas01`/`recon01` name never has; it now reads their kind and index from `aux`, as stills and HDRIs are read. `cancel_rerun_refusal` asks the same question and refused all of them too. Tests in `TestNamesReparse`.
3. **Tabbing through a Shot cell no longer re-renders a delivered shot.** `shot_model._set_shot_code` stored the parsed code as an override when it was committed unchanged, and marked the shot for the next Run. Typing the parsed code now stores no override, and only a change to the effective code puts a delivered shot back. An override equal to the parsed code, left in a batch by the old behavior, clears without a rerun. Tests in `TestCommittingAnEdit` and, through the real editor and Tab, `test_tabbing_through_a_delivered_shot_s_code_leaves_it_delivered` in `test_shot_list.py`.
4. **Export reads names back under the Settings show pattern.** `run_controller.export_reports` called `qc.apply_phase_b(batch)` with the default pattern, so with a custom one every delivered name became a QC-151 (and, through item 1, refused the next Run). Test `TestExportWithoutARun.test_it_reparses_names_under_the_settings_show_pattern`.
Every new test was run against the code before its fix and failed there. QC_RULES' batch-scope bullet now names QC-151 as the batch-scope rule that does not stop a run. The rest of the list followed on 2026-11-09 (entry above).

**2026-11-07, tooling, no version change (user asked for faster tests and enforced rules).** `pytest-xdist` is a dev dependency and CI runs `pytest -n auto --durations=25`. The classes that render full-size plates or a whole run carry `@pytest.mark.slow` (ten in `test_stringout.py`, three in `test_cli.py`); `pytest -n auto -m "not slow"` is the everyday run (2,060 tests in 29 s here) and CI still runs all of it. `--strict-markers` is on. A full parallel run here took 15:50, nearly all of it `test_stringout.py` setups (up to 480 s each): the module fixture renders 4k plates through the exact ACES 2.0 chain, spawned workers each rebuild it, and 14 workers contend. Smaller plates in tests would fix that, but `planner.RESOLUTIONS` is read inside spawned workers, so a test patch never reaches them; that needs the size carried on the job or made a setting, a production change not yet made (asked of the user). `build/bump.py` sets the version in every place the release handoff lists, or writes nothing if one has drifted (`tests/test_bump.py`). Global Claude Code hooks in `~/.claude/hooks/` (outside the repo) flag em dashes and British spellings in written text, run ruff on edited Python, and block a commit that changes code without `PROGRESS.md`.

**State at 2026-11-19, version 0.5.57 on branch `fixit-orange`, draft PR #22, from `main` after PR #21 (0.5.50) merged as `81c0358`** (0.5.57: the 2026-11-11 work, see the entries above; 0.5.56: the whole-repo review of 2026-11-08 fixed, see the entries below, and `build/bump.py` matches the CRLF a Windows checkout gives `uv.lock`; 0.5.55: plates are display referred through the AMF's output transform, not ACEScg, OQ-91; 0.5.54: QC-089, a red warning on an EXR shot over 250 frames, which renders all the same; `QCResult.holds` says which errors hold a shot, and `models.RED_WARNING_RULES` is the exception; 0.5.53: turnover150, the stringout reads a cut as the scan does, and an HDRI delivers only its pre-render's mp4; 0.5.52: US spelling, "color" everywhere; 0.5.51: the Fix-it report's Fix in Resolve color orange rather than red; 0.5.50: the Windows build, in parity with the Mac; the filter path escape fixed on both; 0.5.49: `meas##` and `recon##` delivered as they are, `re` retired, `HDRI01`/`HDRI02` numbered by the Shot Type with no underscore, the pre-render delivered as an mp4; 0.5.48: a witness cam named under its plate, `pl02_wit01`; 0.5.47: the Avid reference delivered, never an EXR; 0.5.46: the Avid reference typed `avidRef##`; 0.5.40: no Fix-it line claims what the tool did not verify; 0.5.39: the Fix-it report by timeline clip name, each message once; 0.5.38: an HDRI's or LDRI's number is its take; 0.5.37: the LDRI; 0.5.36 and before merged to `main` with PR #19 as `a85cd53`; 0.5.36: the stringout from 26 minutes to 3 on turnover135; 0.5.35: the stringout's time left on its line; 0.5.34: the HDRI pre-render on the timeline; 0.5.33: the QC overhaul, nothing stops a batch or a turnover; 0.5.32: style frames on the stringout, the stringout line in the shot list; 0.5.31: every Fix-it line names its shot; 0.5.30: the take on the burn-in; 0.5.29: reference clips play in the stringout; 0.5.28: everything in the stringout graded; 0.5.27: the stringout from the EXRs; 0.5.26: the HDRI pre-render and delivery, QC-084, Accept As Is runs what it can; 0.5.25, merged to `main` with PR #18: `User_Generated` and `User_Uploads` at the delivery root; 0.5.24: the Fix-it
report, one error per cause, a lone EXR read as one frame, AMFs falling back to the clip they name) (`HANDOFF.md` is the short version, with the session's open items); 0.5.22 went to `main` earlier (PR #17 merged as `70e1160` at the user's request, after its CI
run 37276656318 built the 0.5.22 dmg). The 2026-09-23 review is built (chunks A
to H of `docs/REVIEW_2026-09-23.md`), and so are the fixes that a second official turnover,
Turnover121, called for (`docs/SAMPLE_TURNOVER_121.md`). Turnover199 scans with no must-fix and
renders; Turnover121, every clip 8 bit 4:2:0, runs again with a QC-020 warning on each row
since 2026-09-28 (user). What is left is the Mac: `docs/MAC_SESSION.md`, from "The 0.5.0 build, in
order" down, and Ben's 4.886 slope. Entries are newest first; anything older than 2026-09-22
describes the tool before the review and is history.

**2026-10-30, 0.5.53: turnover150 (user's test on Windows and the Mac).** "the tool was not
seeing the render.mov files that are the HDRI on the timeline ... Also, it was unable to make the
stringout." Reproduced on the user's Windows machine against the G: folder itself, with the
installed app's ffmpeg and the same code (a throwaway venv in `%TEMP%\pi-test`, the turnover
read in place, the stringout written to local temp).

**The stringout** (QC-142, on Windows and the Mac alike): `event 002: ... Value -98.000000 for
parameter 'start_frame' out of range`. `C2098.MP4`'s own timecode is 22:15:05:14 and Resolve's
`Start TC` is 22:14:59:12. The scan's conform already reads a cut by the file's clock and then by
Resolve's (QC-029, since 2026-10-07), and got frames 48 to 195; `stringout._cut` read the file's
clock alone, so asked for frames from 98 before the file began. **Fixed** by one rule for both,
`scan.cut_in_file` (`_outside` keeps QC-029 on top of it); test
`TestACutOutsideItsFile.test_the_stringout_reads_the_same_frames`.

**The HDRI renders were found**: every row had its `hdri_render` and no QC-083. What failed was
the EXR each was taken to be named after: turnover150 names the render
`INCA3001_pl01_HDRI01_Render.mov` beside `SHOT3001_pl01_HDRI_01_v01.exr`, so `hdri_source_name`
found none, QC-086 fired and printed the render's name as the missing file, and with no EXR as the
row's media `planner.plan_row` planned nothing, the pre-render's mp4 included. **The user's rule**:
"Those exr files are delivered manually by Ben. I would not expect him to deliver them before the
scan. He may deliver them after this process for whatever reason. The scan should only check for
the existance of the render files it needs to build the stringout and other mp4s." So
`scan._resolve_prerender` looks only for the render; QC-086 is retired (dropped from old batches on
load); `planner.plannable_identity` and `plan_row` plan an HDRI or LDRI from its pre-render alone,
and `_hdri_plan` delivers only `<shot>_pl01_HDRI01_v01.mp4`, never the EXR or image. A missing
render (QC-083) is now black on the stringout with no mp4. An HDRI whose EXR is itself cut on the
timeline still holds it on the stringout when there is no render. **The tracker's HDRI column
names the pre-render's mp4** (user: "name the mp4 in the HDRI column"), and an old batch's still
names the EXR it copied. **A third bug the rebuilt
stringout showed**: events 013 (`C2112`) and 021 (`C2075`) were black (QC-144). Each is a shot's
`colorChart02`, folded by QC-072 into its `colorChart01` because `scan._delivers` keyed a still by
shot and kind and not its number; it now includes the number (test
`test_two_numbered_charts_of_one_shot_are_two_rows`). **And a fourth**, which the separated chart
then showed: the stringout failed its own check, 10,785 frames for the EDL's 10,787, because
`C2075.MP4` says it holds 388 frames and decodes 386, and event 021 cuts to its end. A stringout
segment now pads with its last decoded frame up to the length asked (`encode_command(pad_short=True)`,
`tpad=stop=-1` capped by `-frames:v`); a deliverable never pads and still fails its own check
(test `test_a_file_that_decodes_short_is_padded_to_the_length_asked`, real ffmpeg). After the cut fix, before this one, the
stringout was written on Windows from G: in 20 minutes: 10,787 frames, 496 MB. Docs: QC_RULES (QC-029,
080, 083, 086), NAMING_SPEC, COLOR_AND_FORMAT, UI_SPEC, WORKFLOW, COLOR_SESSION_EXPORT, PRD, OQ-88,
`docs/Shot_Types.xlsx` and `.docx`.

**2026-10-29, 0.5.52: US spelling, "color" everywhere (user).** "Why am I seeing instances of
the word color spelled "colour"", then "yes, change it all to color. This is a US company and
unfortunatly, some are confused by the spelling colour." No one had chosen British spelling;
sessions had drifted into it. Every `colour` in the repository is now `color` (colorist, colored,
and so on), in the UI (the Settings page's Color section), the Fix-it report, QC messages, the
spreadsheets, identifiers and test names, every doc, `docs/ROADMAP.docx` and
`docs/Shot_Types.xlsx`; `docs/COLOUR_SESSION_EXPORT.md` is `docs/COLOR_SESSION_EXPORT.md`.
Quotations were converted too: the user writes US English, so a `colour` inside one was a
transcription. **Kept as they are**: `colour_primaries` and `colour_description_present_flag`,
the H.264 standard's own field names (`docs/SAMPLE_TURNOVER_199.md`, OQ-60), and the retired
`build-track.html`. No saved key changes (none held the word), so old batches and settings load.
**Write US English from here on.**

**2026-10-29, 0.5.51: the Fix-it report's highlight orange, not red (user).** "Change the highlight
color theme in the fixit browswer to orange rather than red." The red was `--resolve` in
`fixit._STYLE`: the Fix in Resolve tag, the left edge of its cards, and "Stops these clips from
being delivered". Now `#c2410c` on the light page and `#fb923c` on the dark one, 4.8:1 and 7.1:1
against their backgrounds, kept apart from the amber of Fix in the turnover folder (`--folder`,
unchanged). Nothing else in the page or the app changed color. PR #21 was merged first at the
user's word ("merge PR #21") as `81c0358`.

**2026-10-28, 0.5.50: the Windows build, in parity with the Mac (user).** "What would it take
to build a windows version of this ... using Github? Can we keep one repo", then "Let's proceed
with a windows build that works in parity with the MacOS app." PR #20 was merged first, at the
user's word ("yes, merge PR #20 and set up main"), as `b8323cd`; this is branch `windows` from it.
**Built**: one repository, one workflow, two products. `build/ffmpeg.lock.json` is schema 3, one
pin per `sys.platform`: the Mac's martin-riedl.de build as before, and **gyan.dev's 9.0.1
essentials build** for Windows, the same release (`fetch_ffmpeg.load_spec`, `--platform`; a zip
several entries share is downloaded once). `core/ffmpeg.BUNDLED_PLATFORMS` is darwin and win32;
every ffmpeg starts with `CREATE_NO_WINDOW` on Windows, reads its output as UTF-8, and is logged
by `ffmpeg.command_line`, quoted for `cmd.exe` there. `build/bundle.py` collects `ffmpeg.exe`
and `ffprobe.exe` (`ffmpeg_files`); `build/build.py` makes `ProIngest-Setup-<version>.exe` with
Inno Setup from `build/proingest.iss`, per user, no administrator rights
(`build_installer`, `build_setup`, `ISCC` from PATH). `ui/app.claim_instance` holds a lock file
so a second launch says "ProIngest is already open." (macOS does this itself). CI has a
`windows` test job and a `package-windows` job that builds, smoke tests the build, installs it
silently, smoke tests the installed copy and uploads `ProIngest-windows-x64`.
**Fixed on both platforms**: `ffmpeg._filter_path` escaped a path for one of the two levels
ffmpeg reads a filter argument at, so a colon, an apostrophe, a comma, a semicolon or a bracket
in a path broke the filter: every burn-in, LUT and inset on Windows (`C:`), and on the Mac a
turnover folder named, say, `Ben's`. The text files ffmpeg reads (burn-ins, the concat list,
cubes) are written with `\n` on every platform. **Assumed, told the user (OQ-89)**: x64 only;
per user install; the essentials build; unsigned; settings and logs in `%APPDATA%\ProIngest`;
one copy at a time; the menus as on the Mac. **Verified**: `TestAPathInAFilter` runs ffmpeg on
five hostile folder names and fails four of them with the old escape; `test_bundle.py` and
`test_fetch_ffmpeg.py` cover the lock, the names and the installer; the Windows pin was installed
here from the real zip with `--from` and `--verify` passes on both pins. **CI run 40731521748 is
green on all six jobs**: the suite passes on Windows; `ProIngest-Setup-0.5.50.exe` is 95 MB (355
MB installed, inside the 300 MB budget); the frozen app and the copy the setup installed per user
both scan, render through two workers and write both spreadsheets. Getting there took four runs.
23 tests assumed POSIX (`/` paths compared as strings, read only folders by mode, symlinks, an
exec bit, System32's WSL `bash.exe`) and now compare `str(Path(...))` or skip what Windows cannot
express. `fetch_ffmpeg.is_satisfied` asks no exec bit on Windows. `.gitattributes` keeps the Mac
scripts LF. The smoke test's fake spawn check is skipped on Windows (`FAKE_SPAWN_CHECK`), because
the windowed exe answers its exception with PyInstaller's message box and nothing closes it; there
the two worker run is the check. What a person on Windows has to confirm is the new
`docs/WINDOWS_SESSION.md`. Docs: PACKAGING (a Windows section),
PROVENANCE, the install guide, CLAUDE.md, PRD, OQ-8, 16, 24 and 89.

**2026-10-28, 0.5.49: meas and recon, numbered HDRIs, and the pre-render delivered (user).**
"2 new shot types. "meas" and "recon" both will not be color corrected"; asked, and answered: a
still on the timeline is delivered as a still, a movie as an mp4, "Not color corrected is an
indication that no exr is to be delivered"; numbered, bare is 01; burned in `INCA5002_meas01`;
named `INCA5002_meas01_v01.mp4`; "It's now recon", so `re` is retired. "HDRI01, HDRI02 etc.
Burnins should follow that naming", "Lose the underscore", "Bare HDRI is equal to HDRI01", and the
pre-render on the timeline "get[s] an mp4", the EXR being the file; LDRI the same. **Built**:
`naming.MEAS_KIND`, `RECON_KIND` and `AS_IS_KINDS` with the Avid reference; `is_avidref` is now
`ShotIdentity.is_as_is`, `avidref_file` is `as_is_file`, and the job and deliverable kind stays
`avidref` (a saved batch reads it). `metacsv._as_is` reads all three (QC-088, words per kind).
`re` is gone from `ELEMENT_TYPES`; `re01` is QC-010 saying to write `recon01`
(`metacsv._RECON_PLATE`). `naming.HDRI_SHOT_TYPE` takes a number and `naming.hdri_index` reads it
(bare is 01); `hdri_label` drops the underscore, `SECA0009_pl01_HDRI02`; the Take no longer
numbers an HDRI and **QC-087 is retired**; a name written `HDRI_01` still reads back, so it counts
as a version. The pre-render (`row.hdri_render`) is a new `hdri_ref` job,
`SECA0009_pl01_HDRI02_v01.mp4` (`naming.hdri_prerender_mp4`): the whole render, its own size,
silent, colored as the stringout shows it (`planner.prerender_color`, moved from `stringout`;
the HDRI's grade over linear Rec.709 behind the shaper, `ffmpeg.encode_reference(shaper=)`, an
LDRI as it is), checked as a reference is but for its size. The Fix-it QC-010 line lists the
new spellings. **Assumed, told the user (OQ-88)**: the pre-render mp4's name (the message was cut
off there); meas and recon off the tracker; no EXR (QC-086) delivers no mp4 either.
**Verified**: tests in `test_naming.py`, `test_metacsv.py`, `test_planner.py` (meas, recon, the
pre-render job graded and not), `test_exports.py`, `test_scan.py`, and `test_stringout.py`, where
a real HDRI and LDRI turnover now delivers the EXR or image and its mp4, all rendered. Workbook:
`re` Retired, HDRI and LDRI rows, new `meas##` and `recon##` rows; NAMING_SPEC, QC_RULES and its
summary.

**2026-10-23, 0.5.48: a witness cam is named under the plate it covers (user).** "It will appear
in the metadata and csv as wit01, wit02, etc. It should appear in the resulting file names as
_pl01_wit01_. This file will get color correction and become an exr sequence." Already graded and
delivered as EXRs; only the name changed. Asked, and answered: "could be a pl02_wit01"; all four
deliverables; the burn-in too; "Ben will add pl01_wit01 or pl02_wit01 to the metadata and the tool
will read it in the csv"; the shooters' spec sheet (`MELT0001_wit01_...`) is out of date and wants
remaking. **Built**: `naming.WITNESS_SHOT_TYPE` reads `pl02_wit01` (any case, bare `pl` or `wit`
means 01) and `naming.witness_plate` its plate, carried as the new `ShotIdentity.plate` (empty for
every other kind; `MetaRow.plate`, `scan`). `ShotIdentity.elem` is `pl02_wit01` for a witness, so
`stem`, every builder, the burn-in, the exports' element column and QC-151 follow;
`parse_output_name` reads the plate back before `wit` only. A bare `wit01` is QC-010 with a message
saying how to write it (`metacsv._BARE_WITNESS`); the Fix-it QC-010 line lists `pl01_wit01`. The
stringout lays a witness over the plate it names only (`stringout._with_insets`). A batch saved
before this has no `plate` and loads as empty (`models._identity_from_dict` now takes the field's
default). **Assumed, told the user (OQ-87)**: bare `wit01` refused rather than read as pl01; the
inset follows the plate. **Verified**: tests in `test_naming.py`, `test_metacsv.py`,
`test_planner.py` (all four names), `test_stringout.py` (inset over pl01 only for `pl01_wit01`),
`test_scan.py`, `test_models.py` (round trip, old batch). Workbook row updated, NAMING_SPEC
sections 1, 2 and 7.

**2026-10-22, 0.5.47: the Avid reference is delivered, never as an EXR (user).** "avidRef types
are never processed to exr files. If they appear on the EDL as an mp4 file, then they should be
rendered as an mp4, named correctly and placed in the delivery location. If they appear on the EDL
as a still that was held for some frames, then that still should be named correctly and be
delivered." Asked, and answered: named `INCA5002_avidRef01_v01.mp4`, no size tag; a movie marked
`Render` is Ben's pre-render on the Resolve timeline, "the color is baked in and you don't need to
touch color", mp4 or mov alike; a still that is not a JPG or PNG becomes a JPG; "avidRef doesn't
get listed on the sheet". **Built**: `planner._avidref_plan`, one `avidref` job per row. A movie
or an image sequence is encoded by the reference path over its cut at 24, the size it is, with no
cube (`render._render_reference` passes `lut=None` for it) and no audio, labelled for its AMF's
display, and checked as a reference is except QC-112 (no target size); one image file that is a
JPG or PNG is copied byte for byte; any other image file becomes a JPG (`ffmpeg.write_still_jpg`).
`naming.avidref_file` names it and `parse_output_name` reads it back as kind `avidref`, so it
versions like the rest. `exports.tracker_rows` leaves avidRef rows out. The stringout is
unchanged. **Assumed, told the user (OQ-86)**: ungraded whether or not `Render` is in its name;
silent; the EDL's cut with no handles; an image sequence is a movie; an EXR still goes to JPG with
no view transform (no sample has one). **Frame rate (user, same day): "everything is 24fps and the
tool should expect 24"**: already so, nothing changed (the project rate is asserted 24, every file
read at it, QC-026 warns on another rate, audio follows the picture). **Verified**: planner,
render (a 24000/1001 mov comes out a silent 24/1 mp4 of its cut; a flat Rec.709 frame comes out at
the same code values, max difference 1), exports (fails without the fix), naming read-back, the
stringout test now expecting the mp4; ruff, format and mypy clean. **Not yet run on turnover144**,
whose render is still typed `preVis01`. Workbook row updated.

**2026-10-15, 0.5.46: the Avid reference is typed `avidRef##` (user).** "Ben will put avidRef## in
the metadata. Tool will need to use that. Later they might change it." `avidRef01`, `avidRef02`
(any case, bare `avidRef` is 01) is QC-088 as before; the burn-in is `INCA5002_avidRef01`
(assumed, OQ-86). `pl01_avidref` and `preVis01` are QC-010. Since the name may change again, the
spelling is one constant, `naming.AVIDREF_KIND`, and `metacsv._AVIDREF` is built from it: a rename
is that line plus the tests. The workbook's row is renamed. **Verified**: the avidref tests, with
`pl01_avidref` added to the old-spelling test.

**2026-10-14, 0.5.45: the stringout-only type is `pl##_avidref`, not `preVis` (user).** "It
will appear like this pl01_avidref. pl##_avidref is the shot type, just replacing the naming on
preVis." Same behaviour as 0.5.44's preVis: `metacsv._avidref` reads `pl01_avidref` (any case,
`pl_avidref` is 01) as `naming.AVIDREF_KIND`, QC-088 (info), nothing delivered, no checks, shown as
it is and playing its cut, burned in `INCA5002_pl01_avidref` (`naming.shot_label`). `preVis01` is
QC-010 now, so **turnover144's split diopter row needs retyping** in Resolve. QC-088 keeps its
number, revised the same day it was written. The workbook's row is renamed. **Verified**: the
renamed tests and a new one that `preVis01` is QC-010.

**2026-10-14, 0.5.44: preVis is a Shot Type (user), and the Shot Type workbook.** "preVis type
is treated just like styleframe type. No cc needed, no delivery, only lives in the stringout."
`preVis01`, `preVis02` (any case, bare means 01) are read by `metacsv._previs` as a style frame is,
with QC-088 (info). `qc.is_stringout_only` (QC-085 or QC-088) replaces the style frame test in the
scan, preflight, row rules and Fix-it report; the planner plans nothing for `ShotIdentity.is_previs`.
On the stringout it is shown as it is, no grade, no counter, burned in `INCA5002_preVis01`, and
**plays its cut** rather than holding a frame (assumed, OQ-86). Earlier the same day it was an
element type delivered when graded; superseded before release. Turnover144's preVis is now QC-088
alone. **Verified**: tests in `test_metacsv.py`, `test_planner.py`, `test_qc.py`, `test_naming.py`
and `test_stringout.py` (the stringout plan for a preVis).
**`docs/Shot_Types.xlsx`** (user: "a place for new types to be added with all the relavant data
necessary to incoporate into a new version of the app"): one row per type, 33 columns read off the
code (identity, color, delivery, stringout, QC, spreadsheets, decision), five Proposed rows to fill
in, a column guide naming where each behaviour lives in the code, the rules true of every type, and
how a Shot Type is read. Hand kept from here: a new type is added there first. Update a row when a
type's behaviour changes.

**2026-10-14, 0.5.43: a missing file is a card on the stringout (user).** "Put a card that
reads "missing media" with a path to where it's supposed to be, in on the timeline and don't deliver
the missing clip." An event whose clip a CSV row names and whose file the scan did not find
(QC-012, which already holds the row) is black with `MISSING MEDIA` and the turnover folder joined
with the `File Name`, wrapped after a `/` at 90 characters, centred, with the clip's own label and
Primary Effect (`stringout._missing`). QC-144 says these on their own line. The CSV's `Clip
Directory` is not used for the path: `metacsv` documents it as the pre-consolidation originals.
**Verified**: a copy of turnover144 without `pl02.mp4` renders the card on event 003 (looked at,
frame 380). **Open with the user**: what a `preVis##` delivers (Ben's hand delivery in
`VFX_Ingest/turnover144_10_06_26_michaelcrigler` has `INCA5002_preVis01_raw_4k_v01`, 236 frames,
4K raw only). Answered: a wrong folder name passes through as it is (it already did); `el01.mp4`
and `el02.mp4` are not in the EDL, so they are not delivered (already so); Ben's `INCA5002` folder
was inside the turnover folder, and the media scan already walks subfolders.

**2026-10-14, 0.5.42: turnover144 read through, and an inverse output transform is an input
transform.** Turnover144 (Michael Crigler, Ben's export 2026-10-13, `TEST MATERIAL` on the Drive):
six events, INCA5002's style frame, pl01 to pl03 (iPhone 17 Pro Max, Apple Log, H.264 4:2:0 with
no timecode, cut whole so no handles), `colorChart Render.mov` and `split diopter michael test
Render.mov`. **Tool fault, fixed:** both renders' AMFs bring them in through
`<aces:inverseOutputTransform>` (the Gamma 2.2 Rec.709 view undone), which `amf.read` did not look
inside, so the chart was QC-046 "names no input transform" and held. Now read
(`Amf.input_inverse_output`, `amf.input_encoding_for`) and converted by an inverse
`DisplayViewTransform` (`color.inverse_view`). **Verified**: the chart renders, its EXR header
names the inverse, and seen back through the view it matches the render to 0.16/255 on average;
new tests in `test_amf.py` and `test_color.py` failed before the fix. **Asked of the user, not
changed:** `preVis01` on the split diopter render is not a Shot Type the tool delivers (QC-010,
held); the folder name prefills the shooter as `[michaelcrigler]-footage`, brackets and suffix
included (the CSV's Clip Directory shows it is a subfolder of `turnover144_10_06_26_michaelcrigler`);
`el01.mp4` and `el02.mp4` are byte for byte `pl02.mp4` and `pl03.mp4` and no CSV row names them.

**2026-10-13, 0.5.41: QC-073 on its own cut, no space in a burn-in, and a plain PLATES cell (user).** Turnover142
(Ben, 2026-10-12) was read through: its AMFs and CLFs parse, every CLF named is there with its md5,
and the four INCA3002 clips (C2045, C2048, C2050, C2051) are graded on Ben's timeline (`.drt`
`HasCorrection=true`) yet exported only an identity CDL and no CLF, so they deliver ungraded.
**Not a tool fault; asked of Ben.** Also asked: INCA3010 is S-Gamut3 and INCA3002 S-Gamut3.Cine
on one FX30, and event 017 has an M2 of 3172.9 fps at equal source and record lengths. **QC-073
named every row of a clip** whose one cut was retimed (C2041, cut three times, carried event
017's retime on all three): `scan._refuse_retimes` now runs per pairing, in `_conform_all` and
`_conform_by_use`, on the row paired with the event; a row whose pairing failed (QC-066, QC-067)
no longer gets it. **Burn-ins use underscores between every part, never a space** ("There should
never be a space in the burnins, underscore always, between sections of the name"):
`SECA0009_styleFrame` and `SECA0009_pl01_Take_02` (`naming.shot_label`, `naming.take_label`).
**Verified**: the new `test_a_retime_is_said_on_its_own_cut_of_a_clip_only` fails without the fix;
full suite 2006 passed before the burn-in change, `test_naming.py` and `test_stringout.py` after it.
**The shot sheet's PLATES cell names only what landed** ("if the Available Resolution is 4K only
put a 4K in the field, same for if it's HD. Dont cram both with a checkmark next to one"): `4K`,
`HD`, or both on two lines, empty for none; no tick and no dash (`exports._plate_marks`). Both
landing is written `4K` and `HD` on two lines, an assumption.

**2026-10-12, 0.5.40: no Fix-it line claims what the tool did not verify (user).** The old
QC-047 item said an AMF named 'Rec.709 (Scene)' when no AMF was used, and the user read it that way:
"This fixit tool is useless if it's not very specific. If there are other generalities this is an
issue. If an issue is not coming from somewhere the tool can verify, I'd rather it say, "This clip
is appearing as a rec709, please investigate why." **Audited every `fixit.ADVICE` entry** and
fixed: QC-047's line now says per clip which file gave the color space (the AMF, named; or "No
AMF was matched to this clip, so the metadata CSV's Input Color Space column was used. It says
...", naming the passed-over AMF when QC-075's info says one named another clip), and "This clip
is appearing as '...', please investigate why" when neither can be shown
(`fixit._color_space_detail`); `_named_by` never says "the clip's AMF" without an AMF. QC-046
said "It has no AMF" though it also fires for an AMF naming no input transform: heading "Nothing
says what color space a clip was recorded in", per-clip message. QC-075's heading ("Two color
files claim the same clip") was wrong for its turnover warnings (an AMF that will not parse, or
has no index): now "A color file (AMF) cannot be used", per-line message. QC-042 said "missing or
cannot be read" but is only raised for unreadable. QC-076 and QC-067 headings no longer guess
between causes; their lines say which. QC-011, 014, 027, 028, 041, 042, 043, 046, 067, 073 and 075
showed the heading alone and dropped the message's events, files and reasons; each now shows it.
QC-083 keeps "probably rendered into another folder", which is the user's own word for the usual
cause (2026-10-07). **Verified**: `test_fixit.py` (36), turnover134 and 135 reports read through.
Then, same day (user): **no line names the ACES config** ("we know what ACES presets we're
working with already"): QC-047, QC-077, QC-079 and `color.ColorError` say "not one the tool
knows" with the value, and the Fix-it color-space lines lose their second sentence ("It's not
informative. It's already the obvious"). **QC-082's item is "A clip is missing a CLF file.
Defaulting to the CDL in its AMF for color."**, the user's wording; the log message keeps the
slope. **Skip from the right-click menu**: a shot's menu has Skip Shot (Unskip Shot once
skipped), the same as Ctrl+K; a turnover heading's has Skip Turnover, every shot with one reason
asked once, a shot skipped before keeping its own, and Unskip Turnover once all are skipped
(`docs/UI_SPEC.md` 15b). Skipping several selected shots at once is not built. **Verified**: full
suite before the skip work (1998 passed), `test_shot_list.py` and `test_ui_shell.py` after it.

**2026-10-12, 0.5.39: the Fix-it report names every clip, says each message once (user).**
From a Fix-it item on INCA6010 (QC-047, `DJI_0293_S005.mov`, 'Rec.709 (Scene)'): "You'll need to
list, by name, every clip involved. Don't repeat the message though", then "Please use the clip
name on the timeline. The user needs to refer back to the clips by name to fix the issues."
**Built**: each clip line leads with the clip's timeline name (the EDL's `FROM CLIP NAME`, which
the scan pairs with the CSV's `File Name`, so the two are one name), then its shot and its record
timecode: `A001_C003.mov - SECA0009 clean plate, at 01:00:07:21 on the timeline`
(`fixit.Clip.at`). An item's clips are grouped under each message they share, said once above
them (`fixit.clip_groups`). **Found and fixed on the way**: that QC-047 came from the CSV's `Input
Color Space` (the clip had no AMF), yet the item was titled for the AMF and said "Reported by the
clip's AMF"; it is now "A clip's input color space is one the tool does not know", explains it
is the color space Resolve reads the footage as and not its grade, and is reported by the CSV's
Input Color Space column. 'Rec.709 (Scene)' (Resolve's name) is not a color space in the pinned
OCIO config, so the clip is held; whether to map it is open (not asked yet). **Verified**:
`test_fixit.py` (the CSV case, the grouping); turnover134's report read through.

**2026-10-12, 0.5.38: the number in an HDRI's or LDRI's name is its take (user).**
"SECA0009_pl01_LDRI_01_v01.jpg - in this name, _01_ is the take number." Asked, and answered: the
HDRI the same; a blank Take is `01`, with a warning; "There should not be HDRI2, or LDRI2. That's a
mistake."; the burn-in drops the word "Take". **Built**: `metacsv._hdri` numbers the row from the
CSV's `Take` (two digits); a blank or non-numeric Take is `01` and QC-087 (new, warning, Fix in
Resolve); `naming.HDRI_SHOT_TYPE` no longer takes a number, so `HDRI2` or `LDRI2` falls to QC-010
like `HDRIref`; `naming.take_label` takes the identity and adds no `Take` to an HDRI or LDRI (its
burn-in is `SECA0009_pl01_LDRI_02`). Two HDRIs on one shot are now told apart by their takes
(QC-011 only for one take twice). "Yes" to question 2 ("I'd write 01 ... Or would you rather have
a warning?") was read as both: `01` and a warning. **Verified**: metacsv and naming tests (take
numbering, QC-087, QC-010 for `HDRI2`/`LDRI2`/`hdri02`, the burn-in); turnover134 and 135 (every
HDRI Take 1) unchanged, 0 errors, 135 still delivering `SECA0012/13/14_pl01_HDRI_01_v01.exr`.

**2026-10-08, 0.5.37: the LDRI (user).** "In some turnovers, there won't be an HDRI on the
stringout. Instead it will be LDRI shot type. Treated the same as the HDRI in regards to the
stringout. Only difference is that the deliverable file will be a jpg or png rather than an EXR and
the naming is LDRI rather than HDRI." Asked five things and answered: delivered byte for byte;
named as the HDRI mirrored (`SECA0009_pl01_LDRI_01_v01.jpg`, its own extension); its pre-render
named as the HDRI's (`<image> Render 1.mov`); shown on the stringout as it is, never graded, since a
JPG or PNG is display referred; no tracker column ("the list simply indicates that there's no
HDRI"). **Built** as an HDRI of another kind, so every HDRI path carries it: `naming.LDRI_KIND`,
`ShotIdentity.is_hdri` true of both and `is_ldri` for the one, `naming.hdri_kind` reading
`HDRI`/`LDRI` (with an index) for `metacsv`, `qc.is_ldri` from the CSV's `Shot Type` (so a row with
no shot code knows too), `naming.ldri_image` (extension lowercased) read back as kind `hdri`,
`scan.hdri_source_name` (was `hdri_exr_name`) taking the name up to `.exr`, `.jpg`, `.jpeg` or
`.png`, QC-086 reading `LDRI JPG File Missing ...` and QC-083 `the LDRI JPG held still`,
`stringout._prerender_color` returning None for an LDRI, its held image (no pre-render) falling
through to the source segment as it is, and `exports` leaving the HDRI cell empty for one.
**Verified**: `TestAnLdri` in `test_scan.py` and `test_stringout.py` (delivered byte identical as
`.jpg`, a graded AMF not applied, held as it is, the stringout written), naming, metacsv and
tracker tests; turnover134 and 135 still scan with 0 errors and the HDRI wording unchanged. **No
sample has an LDRI**: synthetic JPGs only. Assumptions in OQ-85. Mac check in `docs/MAC_SESSION.md`.

**2026-10-08, 0.5.36, then: the stringout optimised (user).** "I need to get the stringout render
time optimized. Please make a plan and implement. If parallel is the best we have, optimize
that." Profiled one HD frame of turnover135's delivered EXRs: read 39 ms, **OCIO 838 ms** (the
exact ACES 2.0 output transform), packing 4 ms. Then the ffv1 16 bit intermediate wrote 4 frames
a second on real frames. Built, measured each step on turnover135 (6 plate pictures, 21 events):
(1) `color.baked_processor`, the view chain baked into a 65 point cube in ACEScct (27 ms a frame;
0.06/255 mean, 1.4/255 worst on the plates; COLOR_AND_FORMAT section 1); (2) the intermediate is
UT Video 10 bit (`ffmpeg.VIEW_CODEC`; 49 frames a second, a quarter of ffv1's size); (3) the
pictures and segments go to local temp (`tempfile.mkdtemp`), never the delivery root on the Drive
mount, and only the joined `.part` is written beside the stringout; (4) the events are encoded
`workers` at a time on threads (`stringout._encode_all`). **26m15s one at a time, 15m56s with the
pictures in parallel, 4m00s with (1) to (3), 3m00s with (4)**, 2m47s at 6 workers and 2m55s at 8.
The new stringout against the first: 43 dB PSNR (two x264 encodes differ that much anyway) and
average Y, U and V within 0.02 of a code value over 1920 frames. **Found and fixed**: OCIO's
processor cache returned the first baked LUT's processor for a second, different one, so a graded
still would have shown the plain plate's look; baked LUTs use their own config with the cache
off (`color._uncached_config`, `TestBakedProcessor.test_a_second_bake_is_not_the_first_one_again`).
Still x264 `preset slow`, the references' setting; a faster preset for the stringout alone is the
next lever, and the user's call.

**2026-10-08, 0.5.36: the stringout's plates converted in parallel (user).** Asked how long a
stringout takes from the EXRs, then "yes, convert the plates in parallel". Measured on
turnover135 (21 events, six 240 frame plate and clean plate EXR sequences, this Linux box under
WSL, 14 cores): **26m15s one at a time**, of which about 19.5 minutes was converting the six
delivered EXR sequences to their lossless HD pictures (about 3m10s each, 1.3 frames/s: OpenEXR
read, Lanczos to HD, OCIO, ffv1) and about 6.5 minutes encoding the events. Now
`stringout._views_wanted` lists every EXR a stringout shows (plates and inset clean plates) up
front and `_make_views` converts them in a spawn `ProcessPoolExecutor` of the Settings page's
Workers (`run_controller` passes `settings.workers`), each worker initialised with the log queue
and the ffmpeg override as the render's are; one picture, or one worker, stays in process.
Progress counts converted frames through a shared `multiprocessing.Value` polled each second,
then encoded frames, so the line's bar and time left move during the long part. **15m56s with 4
workers** on the same deliverables: the first four conversions ran together in about 6 minutes
(each slowed to about 5m45s by sharing the machine), the last two in about 4, and the events took
about 5m45s. The events are now the larger part left; they are still encoded one at a time.
Verified: `TestBuild.test_its_plates_convert_in_parallel_and_report_as_they_go` (2 workers and
1), the stringout and UI shell suites, and the full suite. Mac check in `docs/MAC_SESSION.md`.

**2026-10-07, 0.5.35: the stringout's time left (user).** "Can you add on the line item itself
an estimated time to finish the stringout render that is dynamic?" The stringout line's Notes
cell (the Progress cell is 90 px, too narrow for both) reads "About 2m 10s left" while it builds,
"Estimating time left" before its first event. `shot_model.stringout_eta` estimates at each event
from the average rate so far, as the run's ETA does; `ShotListModel.stringout_time_left` counts
down from that between events on a one second `QTimer`, because an average redone every second
rises while a long event encodes. Verified: `TestTheStringoutTimeLeft` in `test_shot_model.py`
with a fake clock; 312 shot model and UI shell tests pass. Mac check in `docs/MAC_SESSION.md`.

**2026-10-07, 0.5.34: the HDRI pre-render on the timeline (user).** The replaced turnover134 and
135 exports cut Ben's pre-render on the timeline, typed `HDRI` and named
`SECA0009_pl01_HDRI_01_v01.exr Render 1.mov`, with the EXR off the cut; 134 ships no HDRI EXRs,
135 ships them and lists them in the CSV too. 0.5.33 read the row as the EXR, so each pre-render
was QC-012 ("no file matches", though it was there) and each of 135's EXR rows QC-066. The user:
"leave the pre-render naming alone, just be sure you can find the pre-render file that is
referenced in the timeline. A common error here would be ben pre-rendering into the wrong folder
... or the timeline looking at the wrong folder. The pre-render, it's only value is it's event in
the stringout ... If the EXR isn't in the turnover folder ... do nothing for the HDRI delivery step.
Make a note in the QC sheet, "HDRI EXR File Missing from turnover folder, omitted from delivery""
and "If there's not color files, you can skip any color correction. Make a note to that effect in
the qc output". **Built**: an HDRI row naming a video is the pre-render (`qc.is_prerender_name`,
`scan._resolve_prerender`); the EXR is its name up to `.exr` (`scan.hdri_exr_name`), delivered when
there, else QC-086 (new, warning) and no job; the CSV's own row for that EXR folds into the
pre-render's (`scan._fold_hdri_exrs`); a pre-render not in the folder is QC-083 with the
wrong-folder wording, its event the EXR held or black. The pre-render is graded by its own AMF;
with no CLF and no CDL it is shown as it is (`stringout._prerender_color`) and QC-009 says "...
so the stringout shows the pre-render with no color correction" (`qc.check_prerender_color`, run
for HDRI rows). That AMF's input is the inverse of Rec.709 Gamma 2.2 output and its output the
same, so "as it is" is what Resolve showed. **Verified**: turnover134 scans with 0 errors (three
QC-086, three QC-009), turnover135 with 0 errors and 42 jobs including its three HDRI copies;
new tests in `test_scan.py` (`TestAPreRenderOnTheTimeline`) and `test_stringout.py` (the same
name: no LUT, the stringout written). Assumptions in OQ-84. Mac check in `docs/MAC_SESSION.md`.
**Then the Fix-it report (user, same day):** "If there is a blocking event or a missing file, the
fixit list should be very specific, filename the tool is looking for along with the expected path
- EDL, CSV etc. Also, if possible, add what is reporting the file. Is it the EDL, CSV etc?" Each
clip line now adds `Looking for <full path>` for a missing, doubled or unreadable file (QC-012,
013, 014, 022, 083, 086, and the CLF of QC-076) and `Reported by ...` naming the CSV (and column),
the EDL (with the event's record timecode) or the AMF, for those and for every finding that holds
a clip (QC-010, 011, 046, 047, 065, 066, 067, 075) and QC-082 (`fixit._looked_for`,
`fixit._named_by`). Built in the report, from the row and the turnover's own paths, so the QC
results and the batch schema are unchanged; QC-076's CLF and AMF are read back out of its
message (`fixit._CLF_NAMED`), which a test locks.

**2026-10-07, 0.5.33: the QC overhaul (user).** "From now on, nothing prevents rendering an entire
batch or turnover. Individual shots can get blocked from rendering if there is missing media, or the
amf, cfl or an appropriate cdl are missing so the tool cant recreate the colors ... Use the edl's
source and record timecodes for each event and don't qc by probing the media. Assume that ben can
see any gaps or issues visually on the timeline." Then: the mirror balls were probe noise, "take the
timeline at face value"; no CLF, AMF or CDL is ungraded, noted "Clip ungraded in Resolve project";
plate length "Render whatever is there ... Plate was 260 frames on the timeline"; an unwritable
delivery root is "a blocker that requires a popup"; In/Out stays editable with "in after out"; and
"expand the qc list that gets exported afterward to pick up non-blocker issues". **Built**: an error
on a row holds that shot only (`planner.holding_errors`), a moved folder holds its turnover's rows
(`held_turnovers`, QC-069), and only batch errors stop a run (`qc.must_fix`, QC-062/063, popup "The
run cannot start"). Accept As Is (QC-074) is gone, with `Turnover.qc_bypassed`, the menu entry and
`planner.QC_CANNOT_RENDER`; an old batch's QC-074 is dropped on load. QC-008 retired. **Ungraded**:
no AMF for a clip is no longer QC-075; it is read as the CSV's `Input Color Space`
(`metacsv.INPUT_COLOR_SPACE_COLUMN`, origin "CSV"), its references through `color.DEFAULT_VIEW`
(the output transform every AMF of 134 and 135 names), and QC-009, now a row rule, says "Clip
ungraded in Resolve project". With no AMF and no color space it is QC-046, held. QC-075 is an
error only for two AMFs on one clip. **Face value**: `clf.approved_in_out` counts a file with no TC
from 0; `scan._outside` tries the file's own clock then the CSV's `Start TC` silently (QC-084
retired), else renders the frames the file has with QC-029 info. **Warnings now**: QC-023 (the
Allow other resolutions setting is gone, read and ignored in old batches), 026, 027, 033/034 ("Plate
was N frames on the timeline"), 042 (delivered without sound), 073, 079. **Info now**: QC-021, 055
(they fired on every clip of turnover134). **QC log**: a new Issues sheet, every finding in words with
its Effect (`exports.issue_lines`); Summary counts rows held back. **Fix-it**: info left out, the
QC-008 and QC-029 advice gone, format notes moved to Worth a look, "N of M clips held back". OQ-83
lists the assumptions. **Verified**: turnover134 scans with nothing held (mirror balls cut by
Resolve's clock, nothing said); turnover135, which could not run, plans 38 jobs with only its four
SECA0012 stills held (QC-012, files not in the folder) and six camera clips ungraded from Apple Log;
`SECA0013_pl01_ref_HD_v01.mp4` rendered through that path, 240 frames, phase B clean, a frame looked
at (a plausible ungraded Apple Log picture).

**2026-10-07, 0.5.32: style frames, and the stringout as a line in the shot list (user).** "The
first frame before each shot's footage, there will be a still frame held for a number of frames,
it will have Shot Type styleFrame. This is not a deliverable, just gets added to the stringout.
Also, there needs to be a progress bar for rendering the stringout ... adds the stringout to the
line items of each turnover and has a progress bar like the clips. On the left can be a ball
indicating green for all good and red for something missing or a problem." Then: PNG or JPG,
"a pre-graded png or jpg. as is", burn-in `SECA0009 styleFrame` with no `Frame:` counter, each with
its own CSV row and EDL event before the plate, and red only for a failed build or a black event
(a stand-in stays green, named on hover). **Style frame** (QC-085, info): `naming.STYLE_FRAME_KIND`,
`metacsv._style_frame`, `qc.is_style_frame` (no row or preflight rule, AMF findings dropped in
`scan._conform`), `planner.plannable_identity` gives it nothing to deliver, `fixit` leaves it out
of "every clip" and "no plate". A lone PNG or JPG probes as one frame (`media.STILL_EXTENSIONS`;
ffprobe said 0 for a PNG). The stringout holds it as it is for the EDL's length
(`stringout._style_frame`, `Segment.style_frame`); missing is black. **QC-144** (warning,
turnover) is a stringout's black events, split out of QC-143. **The stringout line**: the last
child of each turnover in `ShotListModel` (`stringout_at`, `stringout_state`,
`set_stringout_progress`): name, version, a bar in percent while building (`stringout.build`'s new
`progress`, frames encoded of the total, sent through `RunController.stringout_progressed`, queued
to the UI thread), a ball green/red/blue/none, a tooltip with QC-142/143/144, and a menu of Build
Stringout alone. OQ-82 lists the assumptions (EDL length kept, no OCIO on the still, index
accepted, unnamed one labelled by its file). **Verified**: tests (naming, metacsv, media, scan,
stringout, shot model, shot list, UI shell); a stringout built through a flat 192/64/32 PNG
measured 190/61/29 in the mp4, so the still is shown as is; an offscreen screenshot of the list
showed the building and red lines. **No sample has a style frame**: synthetic files only; the
MAC_SESSION line asks for a real one.

**2026-10-07, 0.5.31: every Fix-it line names its shot (user).** "In the fix-it list .html file,
please list the shot item that each fixit is referring too", with a screenshot of a newer
turnover134 export (not in the repo) where "A clip with a Shot Type is not in the cut" and "An
HDRI's render is missing" showed only `SECA0009_pl01_HDRI_01_v01.exr`, and "The grade came
without its CLF file" showed "Every clip in this turnover (18)". Then: "If it's every clip, list
each clip in the fixit item." The count shortcut is gone, and a row whose identity did not read
is named by the CSV's own Shot and Shot Type (`ShotRow.csv_shot`, `csv_shot_type`, additive), or
"no Shot in the metadata". **Seen in that screenshot, not yet acted on**: Ben's pre-renders are
named `SECA0009_pl01_HDRI_01_v01.exr Render 1.mov` and sit on the timeline typed HDRI, with the
EXRs off the cut; the tool expects the render under the EXR's stem beside it (QC-083). Asked.

**2026-10-07, 0.5.30: the take on the burn-in (user).** "The tool needs to append the shot take
to the end of the burn-in where applicable ... under the csv mediadata column as 'Take'. If there
is no Take number, then skip it." Then: bottom-right label only, written `SECA0009_pl01 Take 01`,
"Only if there's more than one take." Read as a Take above 1 (OQ-81): `metacsv.TAKE_COLUMN`,
`ShotRow.take` (additive), `naming.take_label`. Every clip in turnover134 and 135 is take 1, so
neither shows a take today.

**2026-10-07, 0.5.29: reference clips play in the stringout (user).** "When you say reference
stills, the timeline in turnover 134 are videos, not stills. Playing at full speed for a few
seconds." Turnover134's charts and balls are 34 to 58 frame videos cut for 10 frames each.
Asked whether to change the stringout, the delivery or both: "Option 1 is perfect. Delivery as
1 frame exr." So a reference clip's event now plays its cut at full speed from the source, graded
through its AMF, and only a real freeze or a one frame cut is held for a second (from the clip's
delivered EXR frame, graded); `stringout._held` no longer looks at the type. Delivery unchanged:
one 4k EXR of the In frame. This reverses the 2026-09-29 "a reference still ... held for one
second".

**2026-10-07, 0.5.28: everything in the stringout is graded (user).** "Yes, everything in the
stringout should be graded." A still's EXR (delivered ungraded) now takes its clip's looks in
ACEScg before the output transform; a plate's EXR, graded already, keeps the output transform
alone (`ExrView.color` carries the whole chain). The source fallback is graded through its AMF
whether held or not (it was only a held frame), and an HDRI with no pre-render is its EXR held,
graded, read as linear Rec.709 like the pre-render. Only a clip with no AMF stays as it is.
Verified: stringouts built through the graded still, the held HDRI EXR and the pre-render.

**2026-10-07, 0.5.27: the stringout from the EXRs (user).** "No switch, strigout is from exr
sources, except for the clip on the timeline labeled hdri." Each event is cut from its row's
delivered HD EXR sequence (a still from its 4k EXR), seen through the clip's AMF output transform
alone; the cp and wit insets likewise; plate sound from the delivered wav. No EXR: the HD
reference, then the source, then black, as before (QC-143 says which). Each EXR is read with
OpenEXR, transformed in OCIO, fitted to HD and written once per stringout to a lossless ffv1
intermediate (`stringout._picture`, `ffmpeg.write_frames`); the segment encode, insets and join
are unchanged. ffmpeg's own EXR decoder was measured and not used: on a 64x36 DWAA frame it failed
the last block and left four rows black (ffmpeg 6.1.1), though a 1080 row frame decoded within
0.15% of OpenEXR. A still now shows ungraded, as delivered. OQ-80 lists the assumptions,
MAC_SESSION the look check. Verified: the stringout tests build real stringouts through the new
path. **Also 2026-10-07**: Ben's page (https://claude.ai/artifact/DFshCWhWiGYsEuH35NPAy3,
version 2) now says the mirror balls were never linked to the proxies, turnover134 blocks
nothing, and asks for the HDRI pre-renders; the older per-turnover page for 134 was not touched.

**2026-10-07, 0.5.26: the HDRI pre-render and delivery, QC-084, Accept As Is runs what it can
(user).** Three requests, one build.

- **HDRI** (user: "HDRI on the timeline is a frame hold on an exr sequence with a basic
  panning/translation effect that should be used in the stringout"; then the pre-render "will be
  something like xxxx_001.mp4" beside `xxxx_001.exr`, "Still needs grading", "Use the in to out on
  the timeline", "if it's missing, ask for the file", delivered "Just like the rest", "copy byte
  for byte", "Ignore checks on the HDRI", and the pre-render is "sRGB Linear"; "That clip is only
  for preview in the timeline ... The actual deliverable that artists will use is the single frame
  exr file that you don't need to touch"). No EDL carries the pan (CMX 3600 has no transform; the
  `.drt` predates the HDRIs). A `Shot Type` `HDRI` row now has an identity (`naming.HDRI_KIND`,
  index from `HDRI2`), is not skipped, and delivers `<shotcode>_pl01_HDRI_<idx>_v<ver>.exr` copied
  byte for byte (`planner._hdri_plan`, `render._copy_hdri`), versioned with its shot; the tracker's
  HDRI column names it. No row, preflight or phase B check runs on it, and its AMF's findings are
  dropped (`qc.is_hdri`). Scan splits the stem's matches into the EXR and a video pre-render
  (`ShotRow.hdri_render`, additive), so the pair is not QC-013; none is **QC-083** (warning, Fix-it
  "Fix in the turnover folder"). The stringout cuts the event from the pre-render, first frame for
  the record length (a short one holds its last frame), graded through the HDRI's AMF with
  `Linear Rec.709 (sRGB)` as input and a 1D shaper `x ** (1/2.4)` ahead of the cube
  (`color.shaper_lut`, ffmpeg `lut1d`); it is no QC-143 stand-in. The Fix-it item "an HDRI on the
  timeline is the stitched panorama image" is gone. Verified: a stringout built with the shaper in
  the graph (ffmpeg accepts `lut1d`). **Turnover134's three HDRI EXRs carry no Shot and no Shot
  Type in its CSV**, so they are still ignored there; nothing in the folder exercises this yet.
  OQ-79 lists the assumptions; MAC_SESSION has the look check.
- **QC-084** (user: "an issue with how the media was being managed in Resolve. There is not gap in
  the timeline, let's demote that type of issue to a warning"). Turnover134's mirror balls: the
  file's timecode puts the cut outside it, Resolve's clock (the CSV's `Start TC`, the original
  camera clip's head) puts it on the file's first ten frames. That case is now a warning and cut by
  Resolve's clock (`scan._outside`); QC-029 stays an error when neither clock fits and is said in
  timecode, never as negative frame indices. Verified on turnover134: C007 and C013 are QC-084 at
  frames 0-9. **The CSV's `Start TC` is read for this alone**: Turnover199 showed it stale while the
  EDL followed the file, so a cut that fits by the file's own timecode is still cut by it, which
  leaves turnover134's C003 (7 frames) and C012 (3 frames) on the file's clock. Told the user.
  The Fix-it QC-029 advice no longer guesses "a proxy copy" (turnover134's `Proxy/` held the camera
  originals; the earlier diagnosis to Ben was wrong).
- **Accept As Is** (user: "the turnover should run everything it can and not hold back any other
  clips"). The allowlist `planner.QC_BYPASSABLE` is now a denylist, `planner.QC_CANNOT_RENDER`:
  only a row with nothing to render or no way to color it is held (QC-012, -013, -014, -022, -029,
  -031, -032, -042, -046, -047, -075, -076; a turnover's QC-008 or QC-069 holds every row). OQ-76
  answered.

**2026-10-06, `User_Generated` and `User_Uploads` (user), 0.5.25.** "For the output folders, we need
to add 2 empty folder for user into the output folder structure", then "delivery root is the
spot. Ignore the specs, this was a quick decision. Do this once per turnover at the top level."
Read as: both folders at the top of the delivery root, made when missing by any run that delivers
a turnover (the UI's end of Run, before the stringouts; the headless `run` when anything is done).
`naming.USER_FOLDERS` and `naming.user_dirs`, `render.make_user_folders`; a folder that cannot be
made is logged and the run is not failed. Never read, written or removed after, never a version.
Build Stringout alone does not make them. NAMING_SPEC section 5, the quickstart. Tests in
`test_naming`, `test_render`, `test_cli` and `test_ui_shell`. **Merged to `main` with PR #18 at
the user's request.** **Open with the user: the EXR stringout** (render the stringout from the
delivered EXRs, a UI switch). Six design questions were put to them on 2026-10-06 (which events,
stills, insets, sound, where the switch lives, the name) and are unanswered; nothing is built.

**2026-10-06, the Fix-it report (user).** "Build the report export into the tool, make it a link
above the feedback panel that appears under the shot list. Name it Fix-it report... Ben is not
super technical, but he does know basic editing and color. He's also not a Resolve expert." Then
"Can this open in a browser rather than display in another panel?": yes. `core/fixit.py` turns
the batch's QC results into one self-contained HTML page per batch, each turnover a status and
items under Fix in Resolve / Fix in the turnover folder / Worth a look, blocking first; each item
is one rule's plain sentence (`fixit.ADVICE`, no rule IDs on the page) with every clip listed
once, or "Every clip in this turnover (N)". Two items are not rules: an HDRI row whose clip is the
stitched EXR, and a shot with reference clips but no plate (catches turnover134's C022 typed
SECA0001). The editor's own findings are left out. The window: a `fixit_bar` strip between the
list and the Details dock, `MainWindow.open_fixit_report` writes
`<delivery root>/<show>/_reports/fixit_report_<batch>_<date>.html` and opens it in the default
browser (`open_in_browser`). UI_SPEC 6.3, NAMING_SPEC 5, the quickstart guide, a MAC_SESSION line.
**Verified**: tests (`tests/test_fixit.py`, `TestTheFixitReport`); generated from turnovers 134 and
135 scanned together, it says what the hand-made page for Ben said, bar three judgement calls
(which camera clips replace the SECA0012 stills, and that C022 should be SECA0011 rather than
only that SECA0001 has no plate); screenshots of the page and of the window looked at.

**2026-10-06, one cause, one error (user).** "Please merge these types of errors. Too much
noise." QC-046 is silent when no AMF matched and QC-075 or QC-012 is already the row's error; a row
whose file is missing (QC-012) is not matched to an AMF at all (`scan._conform`), so it is checked
on the scan that finds the file; QC-031 is silent while the In/Out is still the EDL's cut and
QC-029 has said so. Every one of those rows is still held back by the error that remains.
**Verified**: tests; turnover135 scans with 18 errors, was 39 (one per clip with no AMF, one per
missing still); turnover134 with 2, was 4 (QC-029 alone on each proxy-conformed mirror ball).
QC_RULES and the summary CSV say so.

**2026-10-06, turnover135 run headless again; a lone EXR probes as one frame, AMFs fall back to
the clip they name (user).** "Run a headless test on turnover 135... what Ben needs to fix and
what tool errors or bugs you found and fixed." Folder unchanged since the morning run. **Fixed**:
(1) a lone EXR (a reference still such as `SECA0012_pl01_colorChart_01_raw_4k_v01.exr`) was probed
by ffprobe as 0 frames at an invented 25 fps with no timecode: a false QC-026, and the EDL cut was
never placed, so a wrong still was taken whole with no QC-029. `media.probe` now reads its EXR
header as a sequence's first frame is read: one frame, the header's rate and `timeCode`. Verified
by a scratch copy of the folder with an EXR in place of the chart: QC-026 gone, QC-029 now
reported because that EXR is from another shoot. (2) `scan._Grades.attach`: when no AMF at an
event's index names its clip, the one AMF in the folder that does grades it. Turnover135's only AMF
is numbered 0 but names the sixth clip (the size reference still), exported on its own; the index
pairing is kept first, so turnover134 scans exactly as before (4 errors, 51 warnings). **Render
half**: no row can render without its AMF (QC-046 is not bypassable), so a scratch copy of the
batch borrowed turnover134's Apple Log input transform, ungraded, and rendered the 14 camera rows
(35 deliverables): 35 written, 0 failed, about 2 h 20 min of CPU on the WSL box; a SECA0013 plate
frame looked at. So once its AMFs exist, nothing in the media itself should stop it. Ben's turnover135 page republished.

**2026-10-06, the AMF's CDL is the grade when there is no CLF; proxy folders ignored, 0.5.23
(user).** "Prefer CLF with CDL as backup only if CLF is missing, and a warning for Ben on the item.
Non blocking." `amf.AmfCdl` reads `cdl:ASC_SOP`/`ASC_SAT` and `toCdlWorkingSpace`; `scan._grade_of`
uses it only when the AMF names no CLF, as a `GradeLook("cdl", <working space>, <10 numbers>)`
applied by `color.cdl_transform` (ACES2065-1 to the working space, CDL unclamped, back), with
**QC-082** (warning, "Fix in Resolve - ") on the row. A CLF present wins and the CDL is QC-077.
"Fix in Resolve - " now leads warnings of the listed rules too, never info. Then "If the tool sees
a folder named proxy it should be ignored": `media.IGNORED_FOLDERS`, any case, any depth.
**Verified**: tests; turnover134's real folder, `Proxy/` in place, scans with no QC-013 and only the
two proxy-conformed mirror balls blocked; re-rendered with the CDL, `SECA0009_pl01_ref_HD` is about
a stop brighter and warmer than the ungraded run (frame looked at). Whether it matches Resolve's own
render is a MAC_SESSION line. Ben's turnover134 page updated (CLF item added, Proxy item removed).

**2026-10-06, turnover134 and turnover135 run headless; two fixes and "Fix in Resolve", 0.5.23
(user).** "Run these headless end to end... let me know what's missing... check for any bugs in
the run that might be producing false results." **Fixed**: (1) the AMF to EDL event pairing
(`amf.Amf.event_id` was the AMF index plus one, the event number). Resolve numbers AMFs by video
clip, and turnover134's EDL numbers its audio-only events (002, 010, 018) too, so every AMF after
the first was paired with the wrong event: 34 false QC-075/QC-046 errors. Now
`clf.ConformEvent.position` (place among video events, a dissolve's zero-length side taking none)
is what `scan._Grades` keys on. Verified: all 21 AMFs pair on the real folder. (2) QC-075 no longer
fires on an HDRI row (never graded, QC-080), three false errors in turnover135. (3) **"Fix in
Resolve - "** leads every error whose fix is in Ben's session (`models.RESOLVE_FIX_RULES`, set in
`QCResult.__post_init__`, so every surface says it; user's mid-run request). **Turnover134 run end
to end** on a linked copy without its `Proxy/` folder and with the two proxy-conformed mirror balls
skipped: 37 deliverables written, all QC passed. **Not changed, raised with the user**: Ben's grade
in turnover134 is an inline ASC CDL in each AMF (no CLF), which QC-077 ignores by the 2026-09-28
rule, so the deliverables are ungraded with only a warning (the reference looks dim). Turnover135
cannot run: one AMF for 18 graded clips. Ben's lists are published pages.

**2026-10-05, the status dots are QC levels again, 0.5.23 (user).** "I had you change the color
to reflect the color of the progress bars... That was wrong. The colored balls should reflect the
error levels as before." The 0.5.22 dot change is reverted exactly (`shot_model.DOT_COLORS` done
green, `row_state` asks the rules before done, Deliverables green, theme and UI_SPEC 3). The row's
progress bar is blue while rendering and green when full, as before. **Verified**: the shot model
and list tests. The same message said the saved log CSV's Level column read INFO for blocking
errors; the file supplied (`ProIngest-logs-20261005-1301.csv`, untracked) does not show that: its
1064 "blocks the run" lines are all `ERROR`, the QC lines' levels follow each rule's severity.
Asked the user what they saw; nothing changed there.

**2026-10-05, a build expires a calendar month after its release, 0.5.23 (user).** "Prevent user
from loading a batch, presenting a modal saying they need to update... one month past the release
of each new version." Answers: calendar month, block everything, text only, warn the last week.
`core/expiry.py` (`one_month_after`, `Expiry`, `current`, `refusal`); `build/build.py` stamps
`proingest/resources/release.txt` (untracked) with the build day and `bundle.datas` ships it. Only
a frozen app expires. The window refuses New, Open, Add Turnover, a drop, Scan/Re-scan, Run,
Export and Build Stringout with an "Update ProIngest" modal, asked at each press and once at
launch; a permanent `status_expiry` label in the last 7 days. Headless subcommands of a frozen
build exit 3. **Assumed, told the user** (OQ-78): Save, Stop, Settings, Save Logs stay; a missing
stamp does not expire. **Verified**: tests (core, window, CLI, bundle); a real PyInstaller build
(Linux) carries the stamp, and its binary with the stamp backdated to 2020 refuses `scan` with
exit 3, with today's stamp runs. UI_SPEC 1, PACKAGING "Expiry", MAC_SESSION.

**2026-10-05, two digit dates, burn-in boxes, blue done dots, 0.5.22 (user).** Three requests.
(1) "For turnovers, the date should always be and should be recognized as 2 digits for month day
and year." A folder's `MM_DD_YY` is now the expected form: **QC-081 is retired** (no warning) and
the stringout's name, the Metadata panel's date and the headless listing write `MM_DD_YY`
(`naming.stringout_stem`, `metadata.format_date`). **Assumed, told the user**: a four digit year
folder (Turnover121, Turnover199, the studio spec CSV's example) still parses silently, and an
older stringout named `..._2026_SO_v##` still counts toward the next version. (2) A black 30%
box behind every burn-in, insets' labels too, 8 px padding (`ffmpeg.BURN_IN_BOX`,
`BURN_IN_PADDING`); `y_align=font` makes each box the font's line height so the bottom three match,
which moves the text about 12 px down inside it. **Assumed**: black, 8 px. (3) "The little balls
... should match the progress bar ... if the item is done, it should be blue." Done is the accent
`#4d8fd6` (dot, row bar and Deliverables panel), and `shot_model.row_state` asks for done before
the rules, so a delivered row with a warning is blue, not amber (the turnover header still takes
the worst). **Verified**: tests for each; a 1920x1080 frame with all four burn-ins and an inset
label rendered and looked at; the suite, ruff, format, mypy. UI_SPEC 3 and 8, QC_RULES, NAMING_SPEC,
PRD, MAC_SESSION.

**2026-09-30, a held HDRI keeps the EDL's length, 0.5.21 (user).** The 0.5.18 one second rule made
turnover097's two `M2` held HDRI slots 24 frames; they now keep the EDL's 72 and 120, frame held,
uncolored (`stringout._segment`: `STILL_LENGTH` only when the row is not `qc.is_shooter_delivered`).
Other held frames stay one second. **Verified**: a test that writes a real `M2` line into the
fixture EDL (the old "held HDRI" test changed the row, not the EDL, and never made a hold; replaced);
turnover097's stringout rebuilt: 008 is 72, 015 is 120, the stills 24, 1262 frames in all. Copied
over `..._SO_v01_pip.mp4`.

**2026-09-29, a file that is there always plays, 0.5.20 (user).** "They should never be black, the
mp4 or file should play in the timeline along with all the others." Turnover097's events 008 and
015 were black because their files carry no timecode, so `clf.approved_in_out` could not place the
EDL's source range. `stringout._cut` now counts a timecode-less file from 00:00:00:00 (where Resolve
starts one, and where those events' source In is) and takes a single image's one frame; the scan
and delivery stay strict. **Checked on disk**: the two files the EDL and CSV name for those events,
`DALU0012_pl01_02_HDRI.exr` and `DALU0016_pl01_HDRI.exr`, are OpenEXR images by content (magic
`762f3101`, float 6483x3242 and 6520x3260), not MP4s; told the user, who expects the HDRI-typed
clips to be MP4s. Shown as they are (the HDRI rule), so the linear DALU0012 reads dark.
**Verified**: two tests (no timecode counts from zero; a single image is its frame); turnover097's
stringout rebuilt, both events play (frames 705 and 1100 looked at). Copied over `..._SO_v01_pip.mp4`.

**2026-09-29, the HDRI is a video clip, 0.5.19 (user).** "The hdri that is on the timeline is a
video clip, not a single frame. It's the sRGB version of what the shooter captured that was later
stitched into an actual exr hdri frame... The tool never touches an hdri exr." The user said this
keeps being lost; it is now in QC_RULES QC-080, COLOR_SESSION_EXPORT and a memory. An HDRI clip's
stringout event is its own source, shown as it is: `stringout._segment` never gives a shooter
delivered row AMF color, held or not. **Verified**: three tests on a fixture turnover with a
multi-frame clip typed HDRI (its event is the clip, `source`, full length, uncolored; held, still
uncolored; the stringout is written with it). **Turnover097 holds no HDRI video**: its EDL and its
CSV put the two stitched `.exr` files in the HDRI slots (events 008 and 015, `M2` holds of 72 and
120 frames) and the folder has no HDRI video, so those events are black. Told the user. (A stray
`.otio` and `.drt` sit in `collected files`; **a turnover is only the CMX 3600 EDL, the CSV, one
AMF per clip and the CLFs** (user), and the tool reads nothing else.)

**2026-09-29, held frames play a second and are colored, 0.5.18 (user).** "All the still frame
items should play out as 1 sec long", "the Balls, Chart and size ref all need color applied", "the
same for any still image frames". The stills were flat because a still is delivered as one 4K EXR
and no HD reference, so the stringout fell back to the ungraded camera source; the CSV was not the
cause (it types all eight). Now `stringout._held` (a reference still, `M2` at 0, or a one frame cut)
makes a segment `STILL_LENGTH` (24) frames, frame held, and a held source segment is encoded through
its AMF's view chain (`clf.shot_color(row).view_transforms()` baked by `color.view_lut`, as a
reference is; ungraded with a logged warning if the chain does not resolve). Charts and balls are one
frame of an MP4, not image files (user; the EDL agrees: one frame, no `M2`). **Verified**: tests;
turnover097's stringout rebuilt from its delivered refs: 1118 frames, the eight stills 24 frames each
and graded like the plates (frames 612, 636, 660 looked at); the two HDRIs black for 24 (no source
known). Copied over `..._SO_v01_pip.mp4`. PRD FR-9, UI_SPEC 8.

**2026-09-29, the version always in view, 0.5.17 (user).** It was only the status bar's first
message, which the next one ("Scanning...", "Saved...") replaced for good. Now the window title is
`ProIngest <version>` and a permanent status bar label (`status_version`) carries it too.
**Verified**: two window tests (title; the label survives another message), the suite. UI_SPEC 1,
a MAC_SESSION line (the title in full screen).

**2026-09-29, each inset labelled with its element, 0.5.16 (user).** "The PiPs should have a
slightly smaller burn-in of the shot type." Each inset carries its `ShotIdentity.elem` (`cp01`,
`wit01`), Open Sans 32 px (the frame's are 42), bottom left inside it, 10 px in
(`stringout.INSET_FONT_SIZE`, `INSET_LABEL_X/Y`). Drawn on the inset's own stream
(`ffmpeg.Inset.filters`, after its scale), so it goes when the inset does. `Segment.insets` is now
`PictureInPicture` (the picture and its label). **Assumed, told the user**: placement bottom left
inside the inset, and the label on the insets only, not on the plate under them (the frame's
bottom right already names the plate). **Verified**: tests; a full turnover097 render, then its stringout (frames 1011, 1071, 1023 looked at: `cp01` inside the inset, gone with it); copied over `..._SO_v01_pip.mp4` in the turnover folder.

**2026-09-29, stringout picture in picture, 0.5.15 (user).** Over each `pl` event the shot's first
cp (EDL order) is inset top left and its first wit top right, 480x270 flush in the corner
(Resolve zoom 0.25, X -720/+720, Y 405), from their delivered HD references, playing from their
own cut In at the plate's first frame and **removed** when they run out or at the plate's Out.
None, or not delivered: no inset. `stringout._with_insets`, `ffmpeg.Inset` and `ffmpeg.inset_graph`
(a `movie` source per inset inside the one `-vf` graph, `overlay=eof_action=pass`, burn-ins drawn
after). **Verified**: plan tests, and a real render proving the inset is drawn for its frames and
gone after (CI runs it on the Mac's ffmpeg 9 too); the suite, ruff, mypy. **Turnover097 run in
full** (no must-fix now, 30 jobs, 1078 frame stringout): TEST0013_pl01 carries its 70 frame cp01
and loses it at frame 1071, TEST0014_pl01 its 138 frame cp01; turnover097 has no wit. The top name
spans x 499 to 1411, clear of the insets (480, 1440) by about 20 px. Copied to
`turnover097_09_28_26_danielluckett/..._SO_v01_pip.mp4` for the user. **Noticed, not changed**: the
two HDRI events are black in the stringout (no source known for them). PRD FR-9, UI_SPEC 8, OQ-38.

**2026-09-29, length limits for plates only, 0.5.14 (user).** "There should be no min or max for
anything but pl shot type." `qc.check_duration` (QC-033/034) now asks only `qc.is_plate` rows; it
asked every picture row. Settings help text says so. **Effect on turnover097**: its only two
must-fix were C4261 (cp01, 70 frames) and C4271 (el01, 353), so it now scans with **no must-fix**
and runs without Accept As Is (checked on the real folder). **Verified**: a parametrised test over
cp, el, wit, re; the suite, ruff, format, mypy. QC_RULES, the summary CSV, MAC_SESSION. **Open, with
the user**: a picture-in-picture on the stringout (pl top left, wit top right, Resolve zoom 0.25 at
X -720/+720, Y 405 = 480x270 flush in the corners of 1920x1080); five questions asked, none
answered, nothing built.

**2026-09-29, docs: Ben exports no stringout (user).** "Anything that says that Ben exports is
incorrect. The tool does the stringout export." The docs still said the color session renders
and exports one, left over from 2026-09-11/22. Rewritten: PRD FR-9 and M6, WORKFLOW steps 12 and
24, UI_SPEC section 8 (the burn-in layout, from `core/stringout.py`), NAMING_SPEC (the `_SO_v##`
template), QC_RULES QC-140 and tracker column 34, OQ-12/38/41, COLOR_AND_FORMAT and
COLOR_SESSION_EXPORT (section 2: do not export one; comparisons are against Ben's own Resolve
playback). No code change.

**2026-09-29, OQ-77 answers, 0.5.13 (user).** (4) A two digit year in the folder name
(`turnover097_09_28_26_danielluckett`) is accepted and read as 20YY, with a new warning **QC-081**
(`scan.TURNOVER_FOLDER_PATTERN`, `TurnoverFields.two_digit_year`); before, it was QC-005 and all
three fields were typed. (5) QC-070 not watching AMFs: leave it, not for now. (6) AMFs read only
from the folder pointed at: right. **HDRI rows get no row rules** (`qc.is_shooter_delivered`, keyed
on their QC-080): their QC-026 and QC-032 errors were noise on a row the tool never renders.
`docs/QC_RULES_SUMMARY.csv` is committed, brought up to date (QC-005/008/009/020/046/047/048
reworded, QC-074 to QC-081 and QC-142/143 added). **Verified**: tests for the parse, the scan's
QC-081, the HDRI row; suite (1791), ruff, format, mypy.

**2026-09-29, the label is set on the frames too, 0.5.12.** 0.5.11's CI failed on macOS (run
36526442199): the bundled ffmpeg 9.0.1 wrote **no `color_transfer`** on a reference labelled only by
the `-color_trc` option (`KeyError` in the rendered-file probe); Linux ffmpeg 6.1 labels it. So on
the Mac every reference was probably unlabelled, sRGB included; no earlier test probed a written
file there. Fix: `ffmpeg.reference_label(display)`, a `setparams=color_primaries=bt709:color_trc=
...:colorspace=bt709:range=tv` step after `format=yuv420p` in `encode_command` and `black_command`
(the stringout), with the option tags kept. `REFERENCE_TRANSFERS` now holds two names per display,
because `-color_trc` takes `gamma22` and refuses `bt470m` while `setparams` takes `bt470m` and
refuses `gamma22` (ffmpeg 6.1). **Verified here**: the rendered-file test, parametrised over Gamma
2.2 (`bt470m`) and sRGB (`iec61966-2-1`), probes transfer, primaries and matrix; the three chain
pin tests updated; suite (1787), ruff, format, mypy; **CI run 36527984818 green on all four jobs,
the macOS one probing the labels on the bundled ffmpeg 9.0.1.**

**2026-09-28, a reference is labelled for the AMF's display, 0.5.11.** Found running turnover097:
the references were rendered for the AMF's Gamma 2.2 Rec.709 but still labelled sRGB
(`REFERENCE_TAGS`, fixed), so a player reading the tag would use the wrong curve.
`ffmpeg.reference_tags(display)` labels Rec.709 primaries and matrix with the display's transfer
(`REFERENCE_TRANSFERS`: sRGB `iec61966-2-1`, Gamma 2.2 `gamma22`/`bt470m`, Rec.1886 `bt709`); the
reference job passes its `shot_color.display`, the stringout its turnover's (`Plan.display`). A
display a Rec.709 mp4 cannot be labelled for (P3, HDR) is QC-079 at scan. **Verified**: tests for
the command, a rendered reference probing `bt470m`, QC-079 on a P3 AMF, the suite (1786), ruff,
mypy. **Mac**: whether QuickTime honours the 2.2 label (MAC_SESSION). 0.5.10 was built by CI but
not handed over.

**2026-09-28, color from AMF + CLF (user). Chunk 3 of 3, docs and 0.5.10.** The spec now says
what the code does: COLOR_AND_FORMAT (a new governing section, the CDL policy marked superseded),
COLOR_SESSION_EXPORT (what Ben exports: EDL, CSV, one AMF per event, the CLFs), PRD, ARCHITECTURE,
WORKFLOW, UI_SPEC, the guide, QC_RULES (QC-075 to QC-080; QC-008/009/046/047/048 reworded; QC-009
info), OQ-71 resolved, OQ-76 updated, OQ-77 (what turnover097 did not show: a Resolve render to
compare, EXR sequence naming, the VFX preset, the two digit year folder, QC-070 not watching AMFs,
AMFs read only directly in the folder). The metadata pane's Color section also names the AMF, the
looks and the display. **Verified**: the suite (1780), ruff, mypy. **Mac**: a MAC_SESSION line.

**2026-09-28, in progress: color from AMF + CLF (user). Chunk 2 of 3, wired.** The scan reads
every `*.amf` in the folder (`scan._Grades`), matches one to each row by its EDL event (the
filename index) and checks it names the row's file, then resolves it onto the row:
`ShotRow.source_encoding` from the input transform (origin `AMF`) and `ShotRow.grade` (`Grade`:
the looks in order as config looks and CLF paths, the display and view, the preset). The CDL is
gone from the model, the EDL parser, `color` (`cdl_transform`, `WORKING_SPACE`,
`INPUT_TRANSFORMS`, `DISPLAY`/`VIEW` all removed) and the EXR header, which now carries
`proingest/amf` and `proingest/looks`; the CSV reads identity only. `ShotColor` is input ->
ACES2065-1 -> looks -> ACEScg, and the view ends at the AMF's display/view. New rules: QC-075
(no AMF, two, unreadable, or naming another file; error), QC-076 (CLF missing, md5 changed,
unreadable; error), QC-077 (a look that is neither a config look nor a CLF; ignored, warning),
QC-078 (Dailies preset; info), QC-079 (output transform the config lacks; error), QC-080 (HDRI:
the row is skipped at scan, info). QC-009 is info; QC-008 is "no AMF matches any clip";
QC-046/047 speak of the AMF. QC-008 and QC-009 left `planner.QC_BYPASSABLE`. Aux stills stay
ungraded (input transform only). **Verified**: the suite (1779; new `TestTheAmf` in test_scan,
chain tests in test_clf and test_color), ruff, mypy; turnover097 scanned: must-fix 27 -> 2
(QC-033 C4261 70 frames, QC-034 C4271 353), every plate's QC-048 names its CLF nodes, QC-009 info
on C4271, both HDRIs skipped.

**2026-09-28, in progress: color from AMF + CLF (user). Chunk 1 of 3, `core/amf.py`.** The
user's decisions and the verified facts are in `HANDOFF.md` "In progress". This chunk reads an
AMF (clip file or sequence pattern, timeline index from the file name, preset, input
transform, looks in order with CLF names and md5s, output transform) and resolves its IDs
through the pinned config's own `amf_transform_ids`: no table. Not wired into the scan yet.
**Verified**: all 17 turnover097 AMFs resolve (S-Log3 S-Gamut3.Cine; ACES 1.3 Reference Gamut
Compression; Gamma 2.2 Rec.709 - Display with ACES 2.0 - SDR 100 nits (Rec.709)); both HDRI
sequence patterns match their files; the recorded md5s match the CLFs; OCIO applies a CLF
directly (0.18 grey to 0.47 through C4261 node 1); `tests/test_amf.py` (16).

**2026-09-28, Accept As Is (Ignore QC) on a turnover (user), 0.5.9.** A tick box on a turnover
heading's right-click menu (`ShotListView.bypass_toggled` -> `MainWindow.set_qc_bypassed` ->
`qc.set_qc_bypassed`). `Turnover.qc_bypassed` is saved in the batch and carried over by Re-scan;
QC-074 (warning) says so on the turnover. Agreed with the user: checks still run and report, the
turnover's errors never refuse the Run (`qc.must_fix`), rows that can render do. **What "can
render" means was traced, rule by rule** (a subagent read the planner and renderer, the QC-046
`ClfError` spot-checked): only QC-008, QC-009, QC-023, QC-033, QC-034, QC-071 give a correct file,
so `planner.QC_BYPASSABLE` is an allowlist and every other error still holds its row, a
QC-069 turnover all of its rows (OQ-76 has the three groups). The QC log counts a waived row as
delivered, names the bypass on its Summary, and the tracker lists it; the saved log marks each
error rendered past or held back. Batch errors still block. **Not changed**: the list still paints
a delivered bypassed row red, because its errors are real. **Verified**: `TestQcBypass`,
`TestAcceptAsIs`, the export and log tests, the carry-over and model round trip, a window test of
the menu entry, the suite (1764), ruff, mypy. **Mac**: a MAC_SESSION line. QC_RULES QC-074,
UI_SPEC 15, the guide's reference, OQ-76.

**2026-09-28, the saved log holds the QC results (user), 0.5.8.** Save Logs as CSV exported the
app log, which held no QC result at all: the user could not tell from a log what blocked a run.
`qc.log_results` now logs every result the Issues dock shows, in its order, at its own severity
(info INFO, warning WARNING, error ERROR), `(blocks the run)` on each `must_fix` and `(row skipped)`
on a skipped row's error, then a summary line at ERROR when anything blocks. Called after a scan,
on open, after Settings Apply, on a refused Run, after a run, after Export and on Save Logs itself.
Also logged now: a session start line (version, platform, Python, log level), every
`report_problem` dialog at ERROR, a run's start and closing banner, uncaught exceptions with their
tracebacks (`logsetup.install_exception_hooks`; a Finder app's stderr is lost), and why the
autosave discarded edits (the user's two logs showed 30 of those; the batch had never been saved).
The user's confusion that started it: INFO rows whose message contains `-v error` are ffmpeg
command lines, the flag being ffmpeg's own verbosity. **Verified**: `TestLogResults`, the exception
hook tests, a window test reading the CSV back, the suite (1745), ruff, mypy. **Mac**: a
MAC_SESSION line. UI_SPEC 6.1, the guide's reference.

**2026-09-28, QC-020 is a warning again (user), 0.5.7.** An 8 bit 4:2:0 log source is reported and
no longer blocks the batch, reversing the must-fix of 2026-09-25 below, which had stopped
Turnover121 rendering at all. Only QC-020 changed: QC-033 and QC-034 stay must-fix, and the
message now says the source is a poor linear plate rather than that it cannot carry one.
**Verified**: the rule test asserts warning, the suite (1739), ruff and mypy. QC_RULES,
COLOR_AND_FORMAT section 2.

**2026-09-25, a reference still is decoded with its own matrix and range.** Found tracing Turnover121's
color: `planner._aux_plan` never passed `source_color_space`/`source_color_range`, so every still
decoded as BT.709 limited. Harmless on Turnover121 (tagged bt709/tv); a full range (`pc`) source
such as Turnover199's would have had its color chart stretched. **Verified**: a planner test and
the suite (1739).

**2026-09-25, pinned to ACES 2.0 (OQ-29).** The user found Ben's project on ACES 2.0, timeline
ACEScct, output believed sRGB. `color.BUILTIN_CONFIG` is `studio-config-v4.0.0_aces-v2.0_ocio-v2.5`
(OCIO floor 2.5; the lock already had 2.5.2) and `color.VIEW` is `ACES 2.0 - SDR 100 nits
(Rec.709)` on `sRGB - Display`. The plate branch does not change (measured bit for bit earlier,
OQ-71); the references do. Every camera space the input table maps to exists in v4.
`test_trilinear_is_the_worse_answer...` now compares the two interpolations on mid grey, 0.0005
tetrahedral vs 0.0031 trilinear; the old fixed 0.005 threshold no longer held. **Not borne out
under 2.0**: `color.INTERPOLATION`'s claim that trilinear is visibly worse on saturated color;
on four saturated samples the two were within 0.002 of each other, either way. **Open**: the
display, off Ben's project settings; a MAC_SESSION line compares a reference with his viewer.

**2026-09-25, the stringout is built (OQ-38); docs partly done. Read this first after a compact.**
`core/stringout.py`: `plan` reads the turnover's final EDL (`scan.read_session`, events named by the
ALE as at scan) and makes one `Segment` per event in record order, plus black gaps. An event is cut
from its row's **delivered HD reference** when it landed and `delivered_range` holds the cut; else
**the ungraded source** (`encode_command` with no LUT); else **black** (`ffmpeg.black_command`).
`Frame:` = `1001 + (cut In - delivered In) + n` (drawtext `%{eif:n+N:d}`), static on a freeze.
Burn-ins from `burn-ins.png`, measured: Open Sans 42px white, name top centre y 11, `Frame:` x 184,
`Primary Effect: <Scene>` centred, label `w-150-text_w`, bottom y 892; within 1-3 px of Ben's frame
at his scale. Segments are encoded like the references (`ffmpeg._x264`, 48k stereo AAC, silence
where there is no plate sound), joined by stream copy (`ffmpeg.concat_command`, file timecode = the
EDL's first record TC), checked (`qc.check_stringout`: decoded count, 1920x1080, 24/1, moov first)
and renamed from `.part`. Name `naming.stringout_stem`, dated as the turnover folder, version past
any in `<show>/_reports/`. `stringout.build` never raises: QC-142 (error, phase B, **does not
block**: `qc.must_fix` now skips phase B at turnover scope) or QC-143 (info, events not from a
reference). Recorded on `Turnover.stringout` (additive, carried over a rescan) and named in the
tracker's column 34. **Built**: at the end of a Run for every turnover it delivered to
(`run_controller.turnovers_written`, before the reports), and a heading's **Build Stringout**.
New: `ShotRow.scene` from the CSV's `Scene`; the font and OFL in `proingest/resources/fonts`,
bundled (`build/bundle.py`). **Verified**: 22 new tests including real renders, the suite (1738),
a visual check of a built file. **Left to do**: UI_SPEC section 8 (still says dropped), PRD FR-9,
NAMING_SPEC section 5's stringout name, QC_RULES_SUMMARY.csv rows for 142/143, the CLI does not
build stringouts, an ungraded source segment of a plate is silent (only references carry sound),
and white text with no box vanishes on a bright frame (matches Ben's template; raise with user).

**2026-09-25, deliverables carry 1001-based timecode, not the camera's (user; OQ-35 closed).**
"After the tool, we are leaving the cam timecode behind." `DeliverableJob.timecode_for` is now the
output frame's own number, so every EXR frame's `timeCode` is its frame number (1001 is `00:00:41:17`
at 24), aux stills included, and a reference mp4 starts at `00:00:41:17`. `source_start_timecode`
came off the job. The camera TC is still read (EDL matching, QC-026 to QC-028) and in the QC log.
**Not done, asked, unanswered**: keeping the camera TC as a hidden EXR attribute. Files delivered
before keep camera TC; a re-run gets the new one. **Verified**: render tests read `timeCode` and
the mp4 tag, the suite. COLOR_AND_FORMAT EXR metadata and section 5, QC-102, a MAC_SESSION line.
**Stringout decisions, same day** (OQ-38): route A, cut from the delivered HD references after the
run; the counter is `Frame: 1001 + (EDL source In - delivered In) + n`, tested on a real
`drawtext` render; an event with no reference is **the ungraded source with burn-ins**; "Primary"
spelled right; the name takes **the turnover folder's date**; the file's own timecode is the EDL's
record start. Layout from `burn-ins.png`: name top centre, `Frame:` bottom left, `Primary Effect:
<CSV Scene>` bottom centre, `SHOT_elem` bottom right, white, no box. **Next: build it.**

**2026-09-25, a trim re-runs a delivered shot (user).** `ShotListModel._set_frame` marks a row with
deliverables for the next Run, like a new shot code. So Cancel Re-run cannot leave a trimmed shot
reading as delivered at a range its files were not, the planner records the range it planned at
(`ShotRow.delivered_range`, additive in the batch file, carried over a rescan), and
`qc.cancel_rerun_refusal` refuses when the current range differs. An older batch has no range
and is not compared. **Verified**: model, planner, scan, QC and batch round-trip tests, the suite.
**Waiting on**: the user's screenshot of an ideal stringout, which settles its burn-in layout.

**2026-09-25, Cancel Re-run (user).** A right-click entry on a marked shot, and on a heading with
any, withdraws the mark (`ShotListModel.withdraw_rerun`) so the shot reads as the last run left
it. Refused, with the reason, where a delivered file's name no longer matches the shot's code or
element (`qc.cancel_rerun_refusal`, reusing QC-151's identity check), since it would then read
as delivered under a name it never had. **Verified**: QC and window tests, the suite. UI_SPEC 15b.
**Note**: the test fixtures' deliverable names do not parse, so the refusal tests use real names.

**2026-09-25, a new shot code re-runs the shot (user).** The Shot column was already editable
(`shot_code_override`, QC-036), but a delivered shot stayed complete under a new code and Run
rendered nothing (QC-061). `ShotListModel._set_shot_code` now marks a row that has deliverables
for the next Run, like Re-scan. **Verified headless**: a delivered `MELT0001_pl01` recoded to
`MELT0042` plans `MELT0042_pl01` at v01, all five deliverables; model tests, the suite. UI_SPEC
section 2. **Not changed, asked**: a trim on a delivered shot does not put it back either.

**2026-09-25, the stringout comes back (OQ-38 reopened), not built yet.** The user: Ben renders
one in Resolve and the tool renders one with ffmpeg. Decisions are in OQ-38: the final EDL's
ranges, an ungraded slate for an event with no reference mp4, the Resolve overlay's layout with
source TC, a 1001 counter and the shot code, `turnover###_MM_DD_YYYY_<shooter>_SO_v##.mp4` in
`_reports/`, plate audio only. **Also verified the same day, headless**: a `cp01` changed to `pl02`
in Ben's CSV and Re-scanned as one shot delivers `pl02` at v02 with its wav, and the `cp01` v01
files stay on disk.

**2026-09-25, later: one entry, Re-scan, replaces Reset and Re-run (user).** On a shot and on a
turnover heading. It marks the shot, or every shot in the turnover, for the next Run
(`ShotListModel.mark_for_rerun`, only a row something was planned for), then re-scans the
turnover (`MainWindow._rescan_for_run`; a shot's Re-scan reads the whole turnover too, since a
row is built from the EDL, CSV and media together and the probe cache makes unchanged clips
free). A new warning or must-fix shows; otherwise the Run renders it whole at the next version
the folder allows, so a delivered shot comes out at v02. A marked row is neither done nor failed
(`row_state`) and QC-150 skips it. The toolbar's Scan marks nothing. `qc.reset_row` and the
same-version retry of a failed output are gone. **Verified**: window, model, planner and QC
tests, the suite. UI_SPEC 15b, QC_RULES 061 and phase B, MAC_SESSION chunk D. The entry below is
what it replaced.

**2026-09-25, Re-run re-scans, and stops looking finished (user).** Choosing Re-run on a shot now
also re-scans its turnover (`ShotListView._rerun` emits `rescan_requested`), because a shot is
re-run after its footage or another file was replaced: the probe cache is keyed on path, size
and mtime, so a replaced file is probed afresh, and every rule runs again. The Re-run mark
survives that rescan (`scan.carry_over` now carries `rerun`), and a marked row shows no progress
and is not green (`shot_model.row_state`, `_progress`). **Not changed, not asked**: Reset still
does not re-scan, and Re-run still waits for Run rather than rendering at once. **Verified**:
carry-over, model and window tests, the suite. UI_SPEC 15b.

**2026-09-25, QC-020, QC-033 and QC-034 are must-fix (user).** An 8 bit or 4:2:0 source, and a cut
shorter or longer than the Settings limits, now block the run like any error, until the row is
fixed (trimmed, media replaced, limits moved) or skipped. QC-020 reverses the user's warning of
2026-09-19; **every Turnover121 file is 8 bit 4:2:0, so that turnover no longer runs**, and its
264 frame `pl02` is QC-034 too. Freezes and reference stills are still not asked about duration.
**Verified**: the rule tests now assert error, and the suite. QC_RULES, COLOR_AND_FORMAT section 2.

**2026-09-25, the delivery root defaults to one folder up from the turnover.** There was no
default: Run's chooser opened on the last folder browsed to, the turnover just added, so accepting
it delivered inside the turnover. Adding a turnover to a batch with no delivery root now sets it to
the turnover's parent (`MainWindow.add_turnover`); one already chosen is kept, and the CLI still
takes `--delivery-root` or the batch's. **Verified**: two window tests and the UI suite. UI_SPEC 13.
**Then built, the same day: turnover folders dropped on the window** (user: skip what is not a
turnover, add the rest). `MainWindow.add_turnovers` keeps each dropped folder that
`scan.is_turnover_folder` accepts (an EDL and a CSV directly in it; two of either still counts and
QC-001 says so) and is not already in the batch, numbers them with `scan.next_turnover_ids`, and
scans them in one go; one "Skipped N of M" message lists the rest. **Verified**: core tests, window
tests through a real `QDropEvent`, the suite. UI_SPEC section 10's states, a MAC_SESSION line for a
Finder drag.

**2026-09-25, three threads opened, nothing built.** **AMF (OQ-71, reopened by the user): Ben will
export a per-clip AMF from his grading session.** Read by hand first, against what the tool assumes
per clip (input transform, the CDL's working space, any other look), to explain the white Turnover121
plates; whether it then replaces the CSV's color fields or cross-checks them is decided after.
**Tracker hyperlinks (asked, not answered)**: the user wants the tracker's Publish Folder and Plate
Video cells linked to the items in Google Drive. Design agreed with the user: the run stops writing
the tracker; an Export Tracker button, while the batch is open, first checks every linked item has
synced (progress bar, then a green success and the save dialog, or an orange "not yet synced"). The
link is built from the item's Drive ID. **Waiting on**: `xattr -l` on the Mac for a just-written mp4,
a long-synced mp4 and its folder, beside their "Copy link to clipboard" links (the current Drive for
desktop attribute name is unverified; `user.drive.id` is the 2019 File Stream one), and whether a
hyperlink survives a paste into the studio's sheet. **Resolve reference EXR (asked, not answered)**:
the user supplied `SECA0003_pl01_colorChart_01_raw_4k_v01.exr` (untracked, repo root) as what the
tool's EXR should look like. It matches on size, half, DWAA, scanline, windows and `timeCode`;
differs in a burned-in stringout overlay, pixels that are not scene linear (0 to 1.03, median 0.47,
no `chromaticities`), Blackmagic Camera metadata in the header including GPS, and its name (the spec
says `SECA0003_colorChart_01_4k_v01.exr`). Its clip, `A001_09231741_C007`, is not in any turnover
here. `docs/QC_RULES_SUMMARY.csv` (untracked) was made for the user: severity and blocking per rule.

**2026-09-24, 0.5.5: the QC log says what each source file is.** The user wants whoever checks a
turnover, shooter to Ben, to see from the QC log whether the media is usable for VFX, and an 8 bit
Rec.709 clip in particular; reported, never blocking. The Shots sheet has eight new columns after
Source encoding: codec, pixel format, bit depth, chroma (`qc.chroma`, beside `qc.bit_depth`), and
the file's primaries, transfer, matrix and range tags, `not stated` when the file states none.
Nothing new is probed: `MediaInfo` already held all of it. **Verified**: tests for chroma and the
columns; Turnover121's log reads `h264 yuv420p 8 4:2:0 bt709 bt709 bt709 tv` on all seven rows
beside `Apple Log`, and Turnover199's Sony files read `h264 yuv422p10le 10 4:2:2`, three tags `not
stated`, range `pc`. QC_RULES "QC log structure" and the quickstart. **Doc drift found, not
fixed**: that QC_RULES line lists a **Grade** column the Shots sheet does not have.

**2026-09-24, Turnover121 under investigation, nothing built.** A headless scan, run and QC of
0.5.4 on Turnover121 wrote 22 deliverables (20 before the CSV correction, the two `sizeRef` stills
being the difference), 0 failed; the freeze's references are 120 frames and silent. **The graded
plates are white**: the EXRs' median is 142 to 298 linear, **some pixels are `inf`**, the HD
references average luma 205 to 219 of 255, while the ungraded stills (median 0.013) look like
plausible dark Apple Log. The user says Resolve shows no white frames and that the project is
ACEScct with the timeline "using gamma 2.2". Slope 4.886 in ACEScct takes 0.18 linear to 5.4e7, so
Resolve's picture is not this CDL alone; unexplained. **Found**: every Turnover121 `.mov` was
written by `DaVinci Resolve Studio` (the `encoder` tag), 8 bit 4:2:0 H.264, labelled BT.709 in both
the H.264 VUI and the `colr` box, while the CSV says Apple Log; nothing else in the turnover names
709 or 2020. So the files were rendered, and whether that render converted the pixels or only
labelled them is unknown. Turnover199 also carries Resolve's encoder tag (Copy with trim) but is 10
bit 4:2:2 with no color tags, so the encoder tag cannot tell a copy from a render. **Waiting on**:
one camera original to compare, and the Deliver settings that made the files. **Deferred by the
user**: a QC rule for a log encoding in a file labelled with a display curve. **Asked, not
answered**: the user wants a log of the whole session with every file written and its full path;
three questions put (one file per session and Save Logs exporting it; whether "output" includes
ffmpeg's console; logging at Info). Currently only ffmpeg commands and `wrote <deliverable>` are
logged, a plate being its folder; scans, batch saves, run start and summary and the two reports
are not logged at all.

**2026-09-23, 0.5.4: Turnover121 scans clean.** Built from the user's answers on the second
official turnover (`docs/SAMPLE_TURNOVER_121.md`). **The ALE names the EDL's events** when the
EDL names none (`core/ale.py`): it is one row per event in timeline order, so its `Name` column
pairs by position; a count that disagrees is QC-071 and the scan falls back to timecode.
**One CSV row per use**: Resolve lists a clip once per distinct source range, and
`scan._conform_by_use` pairs a clip's uses with its rows in order (QC-067 when the counts
differ). **Collapsed per the user** (`scan._collapse`, QC-072): a reference still once per shot
code from its first use, and a clip cut twice at the same frames once. **Freezes**: `M2` at 0
is `ConformEvent.freeze`, the row is one frame (`ShotRow.freeze`), the EXR is one frame and the
reference holds it `planner.FREEZE_HOLD_SECONDS` (5) via `tpad`, no audio, and the handle,
length and audio rules skip it. **Any other `M2` speed is refused** (QC-073, OQ-63). **QC-055**
is judged on the cut, not the file, since every real still is one EDL frame of a longer file.
**Verified**: tests for each part including a real held encode; the suite; Turnover121 scans
with 0 errors and a full render wrote 20 deliverables, 0 failed, the freeze's references 120
frames and silent. **Still open**: every event's slope is 4.886, which renders white; taken to
Ben. The ALE is not in the re-scan digest (QC-070), so a changed ALE is not flagged.

**2026-09-23, 0.5.3: Save Logs as CSV.** The user asked for a button that dumps the logs to a
CSV to send for diagnostics. `logsetup.export_csv` reads every kept file in the log folder, oldest
first, parses `FILE_FORMAT` back into Time, Level, Source, Message, File (a traceback stays in its
record), and heads it with ABOUT rows: version, platform, Python, ffmpeg, batch. A button at the
right of the Log tab's filter bar and a File menu item, always enabled, ask where and call it.
**Verified**: core tests including one written through the real handler, window tests for the
button, the menu with no batch, cancel and an unwritable folder, an offscreen screenshot, and the
suite (1642). UI_SPEC 6.1, PRD FR-13, a MAC_SESSION line. Version 0.5.3, which also ships the
Turnover121 fixes below.

**2026-09-23, Turnover121: two false positives.** A second official turnover (iPhone, Apple
Log, H.264; untracked in the repo root) scanned with 23 errors. Two causes were the tool's:
**QC-026 "480 fps"**: ffprobe's `r_frame_rate` is a timestamp grid on these files (480/1) while
the average is 24.004 to 24.014, so `media._stated_rate` now takes the average rounded to the
nearest standard rate within 0.1% when the two disagree. **QC-046**: the CSV has no notes columns
and says `Apple Log` in Resolve's own `Input Color Space`, which the config resolves, so
`MetaRow.written_encoding` falls back to it. Now 11 errors. **Still open, decided by the user and
not built**: name each EDL event from the ALE, which is one row per event in timeline order (the
EDL has no clip names and the iPhone timecodes overlap, so every row is QC-067); a freeze (M2 0)
on a cp delivers a one-frame EXR and a five-second mp4 of that frame; a clip used at different
frames delivers each. **Raised with the user**: every event's slope is 4.886.

**2026-09-23, 0.5.2: cp and el are silent.** The user: cp and el will not come with audio, and
any they have is ignored. `planner._audio_source` now gives a non-plate row no audio at all, so
its reference mp4 is encoded `-an` even when its own file has a track (every `Turnover199` file
does); QC-114 then expects none. **Verified**: a planner test for cp and el, with a wav beside it
and with a track inside it, and the suite (1627). PRD FR-1, COLOR_AND_FORMAT section 3 and
QC_RULES 114 say so. Version 0.5.2 in the four places and `uv.lock`.

**2026-09-23, 0.5.1.** A version bump and nothing else, so the build carrying the plate-only
audio change has its own name: `ProIngest-0.5.1.dmg`. The four places (`pyproject.toml`,
`proingest/__init__.py`, `build/build.py`, `docs/guide/install.md`) and `uv.lock`.

**2026-09-23, audio is the plate's alone.** The user: only shot type pl has an associated audio
clip. The scan now searches for a matching wav only on a plate row (`scan.scan_turnover`), so a cp
or el with a same-named wav beside it gets no audio, no wav deliverable and none of QC-041 to
QC-044; the wav deliverable was already plate-only (`planner.AUDIO_TYPES`). **Not changed, asked**:
a non-plate reference mp4 still carries the clip's own embedded sound, which every file in
`Turnover199` has. **Verified**: a test for cp and el, and the suite (1625). PRD FR-1 and
QC_RULES 041 say so. An older batch picks it up on its next Scan.

**2026-09-23, release prep for 0.5.0.** Two of chunk H's open items closed, both stale text.
**QC-043's message** said an edited row's wav is delivered untrimmed; since D2 the wav is cut to
the edited range, so the message now says the wav is padded with silence (edited past the
recorded sound) or cut (edited inside it), with a test for each. **The docs** (QC_RULES 043, 120,
121; COLOR_AND_FORMAT section 3's audio line) no longer call the wav a byte copy, which it is now
only on a row with no range. **PRD FR-10** now describes the log's two In/Out pairs, Delivered and
Final: the code was right, since the colorist's export became the turnover the shooters' range
and the approved range are one range. **Still open**: OQ-63 (refuse an M2 motion effect) and
non-square pixels when letterboxing; neither affects `Turnover199`. **Verified**: the suite (1623).

**2026-09-23, chunk H: cleanup, docs, and 0.5.0.** **Dead code out**: `clf.ingest` and
`IngestReport`, `proingest run --color-session` (the scan reads the EDL; a scanned batch is
graded), `naming.parse_clip_name` and its BTS pattern (now `tests/fixtures/names.identity_of`,
the tests' shorthand), `qc.check_timeline_rate` (QC-025 was already retired), `ffmpeg.has_nvenc`,
`media.url_to_path`, `DirectoryIndex.containing`, `naming.turnovers_dir`,
`frames.output_frame_for`, the `color_session_folder` setting, and **the `opentimelineio` and
`otio-cmx3600-adapter` dependencies** with their bundling (`build/bundle.py`, PACKAGING.md;
CLAUDE.md's frame math rule no longer names otio). **`ffmpeg.tool_info` was not dead**: PACKAGING
wants the ffmpeg version in every QC log and nothing put it there; the Summary sheet now does.
**The QC log's Shots sheet has a Notes column**, which UI_SPEC section 2 and D14 promised.
QC-041's message now says what the scan does (several matching wavs: none used). **Docs**:
ARCHITECTURE.md's module list is rewritten from the files; PRD, UI_SPEC, NAMING_SPEC, QC_RULES and
the guide no longer describe side files, BTS, the lens grid, the stringout, a timeline input or
the ingest step. `HANDOFF.md` is deleted and section 1 opens on today's state. **0.5.0** in the
four places, `uv.lock` relocked. `docs/MAC_SESSION.md` opens the Mac work with "The 0.5.0
build, in order". **Verified**: the suite, and on `Turnover199` the CLI reports 0.5.0, plans
nothing on a complete batch, and writes a QC log naming the ffmpeg build. **Left open**: PRD
FR-10's three In/Out columns against the log's two, QC-043/120/121 still describing the wav as a
byte copy, and FR-1's "refuse an M2 motion effect" (OQ-63), which is not built.

**2026-09-23, chunk D: failure and re-run.** **A deliverable is verified on its temp and renamed
only when it passes** (D11, F11): `render_job` runs phase B on a copy of the job pointed at the
`.part` (`DeliverableJob.display_name` keeps the messages on the final name), and a failure deletes
the temp. **The `.failed` sidecar is gone**, with `batchfile.FAILED_MARKER`. **What the last run
left decides the next** (`planner._prior_state`, D12): complete rows are skipped with QC-061,
now built; what a stopped run never wrote, or a landed file deleted since, runs at the same
version; a row with a failed output waits for right-click **Reset** (`qc.reset_row`), which runs
what failed at the same version; right-click **Re-run** (`ShotRow.rerun`) writes the next version.
**A worker that dies costs only what was in flight** (F12): `execute` keeps every result already
in and gives the lost jobs one more pool. **Measured on `Turnover199`**: a SIGKILL of one worker
25 s into a re-run of the plate lost all five in-flight jobs to the broken pool, which is why the
second pool exists; with it all five landed at v02 and nothing was left under `.part`. A complete
batch re-run plans nothing. **Next: H.**

**2026-09-23, chunk C: the two QC tiers, and the correctness findings.** **Any must-fix anywhere
stops the run** (D8, D9): `qc.must_fix` lists every error in the batch, its turnovers and every
row that is not skipped, each with where it is, and Run and `proingest run` both refuse on it.
The held-back turnover (M5.7.1, `qc.blocked_turnovers`, `plan_batch(skip_turnovers=)`) is gone.
Phase B is not tiered. **Rules moved to section 4's tiers**: QC-004, QC-029, QC-063 (a shortfall;
an unreadable mount stays a warning) and QC-065 are errors, QC-020 is a warning (F21). **QC-011 is
keyed on shot code, type and index** and is an error (D6, F2); the list recounts it after a shot
code edit or a skip. **QC-027 is raised** for drop-frame timecode (`MediaInfo.drop_frame`, F24).
**00:00:00:00 is a timecode** (F8). **QC-040 counts embedded audio** (F20). **QC-151 compares shot
code and element** (F22). **The show pattern travels on the job** so QC-102 reads names back with it,
and `scan`, `run` and `qc` take `--show-pattern` (F23). **Case**: `.EDL`, `.CSV`, column names and
`File Name` match in any case, and a `Shot` that only parses upper-cased is upper-cased (F27).
QC-016 is retired. **Verified on `Turnover199`**: no must-fix; QC-040 gone. **My call, flagged to
the user**: a skipped row's errors do not block, since it renders nothing. **Next: D, then H.**

**2026-09-23, chunk E: locks and recovery.** **The batch is locked while a scan or a run has it**
(D15): `ShotListModel.set_locked` refuses every edit, and New, Open, Settings, Skip, Add Turnover,
Scan and the delivery root wait (F13, F14). A scan's result is dropped if its batch was replaced.
**A run's disk work is off the UI thread** (F17): the pre-flight, the plan and both spreadsheets
go through `ui/background.py`, one step at a time, each answer back on the UI thread; the window
tests use its `Inline` twin and `tests/test_background.py` tests the thread. **Every spreadsheet
line drops the control characters openpyxl refuses** (`exports._append`), and any error from
the export is reported rather than escaping (F15). **Closing on a hung run** waits live for the
results as before, then `Runner.shutdown` gives the pool 5 s and ends its workers instead of
freezing the window for two more minutes (F18). **Scan re-scans every turnover and keeps the
editor's work** by File Name (`scan.carry_over`, D8); a header's right-click offers Re-scan and
New Folder Location (D16). A moved turnover is **QC-069** on opening and in the pre-flight; a
changed EDL or CSV on a re-scan is **QC-070** (`Turnover.edl_digest`, `csv_digest`). **Ingest
Color Session is removed** (`ui/color_session.py`, the old chunk 5c), and OQ-48 is answered.
**Verified on `Turnover199`**: moved, QC-069 raised, re-scanned from the new place with a trim and
a skip carried over; an edited EDL raised QC-070. **Left for C**: the held-back-turnover run
(every must-fix blocks the run, D8). **Left for H**: `proingest run --color-session`,
`clf.ingest`, and the `color_session_folder` setting the Settings page still shows. **Next: C,
D, H.** The branch is **not pushed**.

**2026-09-23, chunk G: color and format.** **Every decode states its matrix and range**
(`ffmpeg.to_rgb`): the file's own when it states them, else BT.709 (D17, provisional) and
limited. The real files state full range and no matrix, so they were decoded as BT.601 until
now. **The reference states BT.709 on the way out too** (`ffmpeg.REFERENCE_TO_YUV`): Y of pure
red measured 81 (BT.601) under a BT.709 tag, now 63. `MediaInfo` carries the four color tags
(additive, no schema move) and **QC-018 is built** as an info saying which matrix was used.
**A source of another shape is letterboxed, not stretched** (`resize.fit_inside`,
`resize.letterbox`, `ffmpeg.pad_filter`): the EXR's bars are added after the color chain, so
they are linear zero. QC-024 is retired. **Half float is clamped at 65504** rather than cast to
inf (`exr.HALF_MAX`). Non-square pixels are not handled and are written down in
COLOR_AND_FORMAT section 4. **Verified on `Turnover199`**: 12 written, 0 failed, a QC-018 info on
each row. A by-eye check against Resolve is in `docs/MAC_SESSION.md`. **Next: chunk E, then C,
D, H.**

**2026-09-23, chunk F: the shot tracker is one line per shot code.** `exports.tracker_rows`
groups the batch's rows by shot code and writes one line per code, described by the shot's main
plate (the `pl` with the lowest index): Plate Video is its HD reference, PLATES its 4K and HD
sequences, Shot Audio? its wav. **Only rows that landed count**: skipped, blocked, cancelled and
failed rows contribute nothing, where before a cancelled run still ticked plates it never wrote.
**FPS is always `24`**, since everything is delivered at 24. The studio's dash glyph is written as
`\u2014` so the source carries no em dash. **Verified on `Turnover199`**: five rows, one tracker line,
`TEST0002_pl01_ref_HD_v01.mp4`, both plates ticked, 24, audio ticked. `QC_RULES.md`'s tracker table
follows. **Next: chunks E and G** (`docs/REVIEW_2026-09-23.md` section 5). The branch is **not pushed**: the push was refused by the permission check and the
user was asked to run it.

**2026-09-23, chunk B and version 0.4.0: every deliverable is written at 24, and the real turnover
renders.** **QC-026 is silent at 24000/1001** against the project's 24 (`qc._pulled_down`, exact),
and any other rate is still an error: the user made 25 or 30 a must-fix. **The reference encode reads
a container with `-r 24` on the input**, which delivers the same frames bit for bit at 24/1;
restamping after the trim with `setpts` was tried first and left the encoder at 23.976. **The mp4's
timecode is the In frame's** (`-timecode`), not the head of the handles. **The wav is cut to the
plate** and sped up by `rate / source_rate` (1.001) with `atempo`, so it is exactly the plate's
length at 24 (QC-120 now checks that, integer samples, one either way). **Verified on `Turnover199` with the real EDL: 12 written, 0 failed, 0 errors**, `pl01` 4k reference 232 frames at 24/1 with timecode 09:37:03:18, the wav 464000 samples, the EXRs 1001 to 1232. **1619 tests**, `ruff`, `ruff format` and `mypy --strict` clean. `DeliverableJob` grew
`source_rate`, the rate the file's own frames and sound run at, which only audio timing reads.
**Version 0.4.0** in `pyproject.toml`, `proingest/__init__.py`, `build/build.py` and
`docs/guide/install.md`, and **`uv.lock` is no longer stale** (it said 0.2.0). A line in
`docs/MAC_SESSION.md` asks for the sync to be confirmed on the bundled ffmpeg 9.0.1.

**2026-09-23, chunk A of `docs/REVIEW_2026-09-23.md`: an EDL event is matched by source timecode,
and the real turnover now scans with the right cut and grade on every row.** `ColorSession.candidates`
returns every event that could be a row's: a named event when `FROM CLIP NAME` agrees, an unnamed one
when its whole source range sits inside the file's own timecode. **The reel is never read** and
`MATCH_FIELD` and `_event_by_reel` are gone. The scan now matches all rows at once (`_conform_all`),
because ambiguity is a cross-row fact: **new QC-067** (error) when two events fall inside one file or
one event inside two, **new QC-068** (info, turnover) for an event no row claims. The parser keeps a
picture event's comments across an `A` line under the same number, reads `W001` heads as events, and
drops zero-length events. **Verified on `Turnover199` with Ben's real EDL**: `C0145` 24-255 (232),
`C0152` 24-239 (216), the three stills at frame 24, a CDL on all five, and QC-026 the only blocker
left, which is chunk B. **1613 tests**, `ruff`, `ruff format` and `mypy --strict` clean.

**2026-09-23, newest: a full code, architecture and workflow review, and the user's answers to all
of it. Read `docs/REVIEW_2026-09-23.md` first; its section 5 is now the plan.** Two things changed
the ground. **(1) Ben's real EDL arrived** as `Turnover199/Turnover199.edl` and it carries **no
`FROM CLIP NAME` on any event and reel `AX` on all five**, so `clf.MATCH_FIELD` and the reel fallback
both miss and **every real row is QC-066 today** (measured). Source timecode matches all five
unambiguously, 24 frames into each file with the `.drt`'s durations, so OQ-30 is answered: match by
timecode containment. The parser itself read the events and CDLs correctly. **(2) Eighteen
decisions (D1 to D18)**, among them: every source rendered at 24 frame for frame, 24000/1001 silent, 25 or 30 a must-fix;
audio trimmed to the event and retimed 1000/1001; **the plate is the cut only** (`PRD.md:103` said
the opposite and was corrected); stills use their event's frame, never a guess; an unrecognised
`Shot Type` and a duplicate identity are must-fix; **two QC tiers, must-fix and info**, with the
proposed assignment in section 4 **awaiting the user's line-by-line approval**; no `.failed`
sidecar, a failed row names its output and is reset to re-run; one tracker line per shot code;
BT.709 provisionally (OQ-60). Also found by running: reference mp4s fail QC-113 at 24000/1001, the
reference timecode is the source start, and a deliverable is renamed before it is verified. The
end-to-end trace landed 8 of 12 deliverables on the real media with QC-026 patched out in scratch.
**`uv.lock` still pins `proingest` 0.2.0 against `pyproject.toml`'s 0.3.0**, so any `uv run`
rewrites it; left for chunk H. **Docs only, 1605 tests.** `WORKFLOW.md` steps 17, 18, 22, 23, 25 and
rules 5 and 6a, `PRD.md`, `UI_SPEC.md`, OQ-30 and OQ-60 now say what was decided. **The Build Track
board is retired** (user, 2026-09-23): it was last published at version 78 and `build-track.html` is
no longer updated, so section 8's description of it is historical.

**2026-09-22, chunk 3: the scan is rebuilt on the handover folder, and it works on the real
media.** `scan_turnover` now reads **one folder, one `.edl`, one `.csv`** and nothing else. **Rows
come from CSV rows rather than timeline clips**, which is the whole of the change: `Shot Type` is
the tool's scope, so a clip that carries one becomes a row and a clip that carries none is ignored
and counted by **QC-064** at turnover scope. **The EDL is read at the scan** (OQ-74 collapsed the
two-phase flow), so the approved In/Out and the CDL arrive with the row rather than in a later
ingest. QC-001 now names which of the two files is missing; two of either is refused rather than
chosen between, because choosing between two cuts is choosing a cut. **New QC-066** covers Q2's
first half: a row with no event has no approved cut and no grade, which is an error on the row, and
nothing reaches for the nearest event. The row still shows the media it found so it can be trimmed
by hand. **`scan.SOURCE_ENCODING_KEY` is gone** and the encoding is the CSV's two fields joined in
order. `Turnover.timeline_path` became **`edl_path` and `csv_path`**.

**One real defect was found and fixed on the way.** `clf.ColorSession.event_for` compared the
event's stem to the row's whole `clip_name`. That was right while a row was named `MELT0001_pl01`;
a row is now named `C0145.MP4`, so **every match would have failed silently** and every row would
have carried QC-066. It compares stem to stem now. This is exactly the failure OQ-30 is written
about, and it was invisible until the real filenames went through it.

**`proingest/core/timeline.py` and `tests/test_timeline.py` are deleted.** Nothing called them once
rows stopped coming from a timeline: the EDL is read by `clf.read_final_edl` and OTIO read the
`.otio` that never existed. **The `opentimelineio` dependency is now unused in `proingest/`** and
is left in `pyproject.toml` and `build/bundle.py` for a follow-up, noted rather than done.

**Verified on the real folder, twice.** `Turnover199/` alone gives one error that says exactly what
is wrong: `QC-001: Ben's EDL is missing from Turnover199`. With a synthetic EDL written over the
same five real clips, the scan produces **five rows with the right identities** (`TEST0002_pl01`,
`colorChart01`, `mirrorBall01`, `greyBall01`, `cp01`), the EDL's approved cut on each
(`InOut(24, 255)` on `C0145`, which is the 232 frames the `.drt` records), a CDL on every row, and
`S-Log3 S-Gamut3.Cine` resolved on all five. **The only blocking QC left on that folder is QC-026 on
every row**, which is Q1 and chunk 4. Two of the review's three blockers are gone. **1605 tests**,
`ruff`, `ruff format` and `mypy --strict` clean.

**2026-09-22, chunk 2: the identity model is `(shot_code, kind, index)`, and that was a shape
change rather than a rename.** `ShotIdentity` was `(show, shot, elem_type, elem_index, aux,
aux_index)`, which hung a reference still off an element. In the CSV `colorChart` is a **peer** of
`pl01`, so the still now stands on its own: `CLIP_TYPES` holds plates and stills in one tuple, a
still is keyed to the shot code, and `aux_still_exr` builds
**`MELT0001_colorChart_01_4k_v01.exr`** with no element segment - `_output_patterns`' `aux_still`
row moved with it, because QC-151 round-trips the two. **`ShotIdentity.stem` raises for a still**
rather than returning `MELT0001_colorChart01`, a name nothing writes: a still that cannot be named
beats one named plausibly wrong, which is this project's recurring failure mode. `show` is derived
off the shot code rather than carried, since the grammar is letters then four digits and two copies
could disagree. `effective_identity` lost its premise that the element comes from the clip name.
**`parse_clip_name` survives, deliberately, and returns the new shape**: nothing in the real
workflow reaches it, and keeping it until chunk 3 rebuilds the scan is what keeps one commit green
instead of two. Its docstring says so and `docs/NAMING_SPEC.md` section 1 records it. **1653
tests**, `ruff`, `ruff format` and `mypy --strict` clean.

**2026-09-22, chunk 5b: there is no per-shot grade file anywhere in the code.** The CDL on the
EDL event is the whole grade (user, 2026-09-22, "no `.cube`, anywhere"), and what that removed is
larger than a file type. Gone from `clf.py`: `GRADE_EXTENSIONS`, `LoadedClf`, `load_clf`,
`clf_digest`, `index_clfs`, `ColorSession.clfs` and `clf_for`, `AmbiguousClfError`, and
**`_probe_grade_only` with `TONE_MAP_STEP_FLOOR`, `LOG_WHITE` and `LOG_NEAR_WHITE`** - the probe
that asked whether a cube had a display rendering baked into it, which was the sharpest check in the
tool and has nothing left to check. **QC-019 and QC-039 are retired with it**, and QC-009's message
no longer offers "no CDL and no cube". `ShotColor` lost `clf_path` and `load()`, so
`plate_transforms()` and `view_transforms()` take no argument and a worker no longer reads a file
per job. **The EXR header lost `proingest/clf` and `proingest/clf_hash`**, and `proingest/cdl_note`
now has only one thing it can say, the CDL always being what was applied. `ShotRow.clf_path` is
gone, with the QC log's **Grade file** column and the metadata pane's field.

**The batch schema is version 2** and a version 1 file is **refused rather than migrated**
(TO_A_WORKING_BUILD.md Q5). The refusal already existed and says what it is; the bump is one line.
**This is the assumption to correct if it is wrong**: it is the right call only because no real
`.pibatch` exists yet, so say so if one does.

**`clf.find_session`, `session_folders` and `SESSION_FOLDER` went too**, with the post-scan offer in
the window (M5.13): OQ-53's `_color` convention is dissolved rather than superseded, so its removal
does not wait on chunk 3. The Settings field survives as what it always also was, where the Ingest
chooser opens. **The two UI pieces that do wait for chunk 3 are the held-back turnover (M5.7.1) and
normal-case ingest (M5.7.3).** **1652 tests**, `ruff`, `ruff format` and `mypy --strict` clean.

**2026-09-22, chunk 5a: the deliverables that are no longer deliverables are out of the code.**
`Shot Type` is the whole of the tool's scope, so anything that never carries one is not the tool's
to deliver. Gone: **the HDRI and camData side files** (`models.SideFiles` and its whole plumbing,
the scan's `*HDRI*.exr` / `*camData*` discovery, `core/camdata.py` and `tests/test_camdata.py`,
QC-050 to QC-053 and the planner's copy jobs), **BTS** (the planner branch, QC-056, the naming
templates), **the lens grid** (`LensGridIdentity`, `parse_lens_grid_name`, `lens_grid_png`,
QC-054 and QC-057 - Ben delivers it, OQ-20), and **the stringout** (`naming.stringout_mp4`,
`normalize_shooter`, `Turnover.has_stringout_fields`, which no production code called). **QC-130
went with them**: it checked a byte copy under a delivery name and the tool no longer makes one, so
`render._render_copy`, `qc._verify_copy` and `COPY_KINDS` are gone and the job kinds are down to
`raw_dir`, `ref_mp4`, `audio`, `aux_still`. **The QC log is three sheets, not five**: Side Files and
Camera Data went with what they described. **The shot list lost its Side column** and the metadata
pane its Side files section, along with `main_window`'s camData cache. **The tracker keeps the
studio's HDRI and CAM Data columns and leaves them empty**, which is the honest answer: the studio's
sheet still marks both Required and they still reach the vendor, they just no longer pass through
this tool. **1712 tests** (1802 before, and the drop is entirely tests for things that no longer
exist), `ruff`, `ruff format` and `mypy --strict` clean.

**Two deviations from the plan's order, both deliberate.** Chunk 5 is being done **before** chunk 2,
because the identity reshape would otherwise have to carry `hdri_exr`, `camdata`, `bts` and
`lens_grid_png` call sites that were about to be deleted anyway. And chunk 5 is **split**: 5a is
this, 5b is the per-shot grade cube, which is woven through `clf.py`, the batch file schema, the EXR
header and the QC log and wants its own commit. **The three pieces of dead UI - `_color` discovery,
the held-back turnover, normal-case ingest - are deliberately left until after chunk 3**, because
chunk 3 is what makes them dead; removing them first would leave a window where nothing checks that
the grade arrived.

**2026-09-22, the respec build starts: chunk 1 of `docs/TO_A_WORKING_BUILD.md` is in.**
**`proingest/core/metacsv.py` is new and it is the first code this project has had that can read
Ben's metadata CSV at all** - there was no `import csv`, no `utf-16` and no `Shot Type` anywhere in
`proingest/` before it. It reads **identity and encoding and nothing else**, which is a rule rather
than a scope note: the real file's `Frames` say 516 / 168 / 312 / 420 / 360 against delivered files
of 280 / 49 / 49 / 49 / 248 and its `Clip Directory` points at the pre-consolidation originals, so
`MetaRow` deliberately has no field a caller could read a duration, a frame count or a path out of,
and a test asserts that absence. **`csv.reader`, never `csv.DictReader`**, because of the duplicate
`Shot Type` column. **QC-065 is built**: the reader takes the column that resolves to a known clip
type, prefers the later one where both resolve (Resolve writes its own fields before the custom
set), and warns only when both resolve and disagree - one resolving and one not is the normal shape
of a shooter using Resolve's built-in *framing* field as designed, so `Wide` beside `cp01` is
silent. **QC-010 is narrowed to the half-filled row** as the rules doc already says: no `Shot Type`
at all is an ignored clip for QC-064 to count, while a `Shot Type` nothing resolves to, or one with
a blank or malformed `Shot`, is an error on a row that still appears so somebody can fix it.
**`naming.parse_shot_type` landed here rather than in chunk 2**, stated as a deviation, because
chunk 1's arbitration needs it: it is the seed of chunk 2's `(shot_code, kind, index)` model and
carries the three reading rules - casefolded, a bare code means `01`, `cl` is written `cp`.
**Verified on the real folder**: `Turnover199/Turnover199.csv` reads to five rows with `Shot Type`
of `pl01`, `colorChart`, `mirrorBall`, `greyBall` and `cp01`, zero ignored, zero QC, and
`color.resolve_encoding` returns `S-Log3 S-Gamut3.Cine` on all five. The committed tests are
synthetic, because that folder is git-ignored. **1802 tests** (was 1739), `ruff`, `ruff format` and
`mypy --strict` clean. **Q1 is asked and unanswered**; chunk 4 waits on it and nothing else does.

**2026-09-22, latest: the sample folder is `Turnover199/` again, and the docs were brought back
into line with it.** The user renamed `Turnover199_ForBEN/` back to **`Turnover199/`** and deleted
`Turnover199.ale` and `.DS_Store` with the rename. The folder now holds five MP4s, `Turnover199.csv`
and `Turnover199.drt`, and nothing else. **The ALE is gone from disk**, so
`docs/SAMPLE_TURNOVER_199.md` section 8 is now its only record; a note at the head of that section
says so, and marks the paths quoted inside it as verbatim evidence that is not to be renamed.
**Fifteen stale `Turnover199_ForBEN` references across nine files were corrected.** Thirteen were
plain paths and were renamed; four sentences that described the *replacement* were rewritten by hand,
because a blind find-and-replace turns "X replaced Y" into "X replaced X"; two are quotations of the
deleted ALE's `Source File Path` and were deliberately left. **`.gitignore` keeps both patterns**:
`/Turnover199_ForBEN/` stays as a guard so a clone still carrying the old name cannot un-ignore
775 MB into a `git add .`. **Re-verified on the renamed folder**: `find_timeline_files` returns `[]`,
`scan_turnover` returns **0 rows** on `QC-001`, and `find . -iname "*.edl"` over the whole tree
returns nothing - **the cut and the CDL still have no carrier in the sample**, which is Part 1.2 of
`TO_A_WORKING_BUILD.md` and unchanged. **CI is green on `cab9ffa`** (run `35794121651`, all four
jobs), and the dmg artifact `ProIngest-macos-arm64` is 107 MiB and downloadable until 2026-12-21.
**`TEST0001/` at the repo root stays** (user, 2026-09-22): it is a **sample of the exported folder
structure**, informational, not a turnover from anyone, and not an input to anything. It is nine
empty directories named to the delivery spec. Note for whoever needs it to survive a fresh clone:
it is untracked and **not** git-ignored, and git does not track empty directories, so today it
exists only on this machine. **Docs only. No code changed, 1739 tests.**

**2026-09-22, the plan: `docs/TO_A_WORKING_BUILD.md`.** The page a cold session should open first.
Part 1 is what is needed from the user, Part 2 is seven chunks with a verification step each, Part 3
is the shortest path if only some of Part 1 arrives. **Two things block a working build**: the
**Q1** decision (what QC-026 should do at 23.976 - recommended: silent on a 1000/1001 relationship
to the project rate, so a genuinely unconformed 25 or 30 fps file still errors), and **one real
turnover folder as Ben hands it over**, media plus his EDL plus his CSV, because nothing in the EDL
half of the tool has ever met a real file and `clf.MATCH_FIELD` matching on the wrong field silently
applies a neighbouring clip's grade. Two more artifacts improve it rather than unblock it: one
original camera file (OQ-60) and OQ-55's test export, which can arrive in the same folder. Everything
else in Part 1 - Q2 to Q6, OQ-59, OQ-35 - carries a stated default and will be built to it.

**2026-09-22, last: a code and architecture review, `docs/REVIEW_2026-09-22.md`.** Asked for by the
user to quash assumptions about the workflow. **On `Turnover199` the tool today produces zero
deliverables and three errors per row**, demonstrated rather than argued: `parse_clip_name` returns
None on `C0145.MP4` (QC-010), `scan.SOURCE_ENCODING_KEY` is still `Input Color Space` and neither the
CSV nor the container carries it (QC-046/047), and **QC-026 fires on every clip** because the
delivered files state 24000/1001 while the project asserts 24. **That third one is a live spec
defect, not staleness**: a Resolve conform is a timeline property and Copy with trim does not rewrite
the file's rate, so QC-026 as specified is guaranteed to error on every clip of every Sony turnover,
and `media.py`'s own docstring anticipates the shape of it while solving only the frame-math half.
It is **Q1** and it wants a decision. Also recorded: **there is no CSV reader at all** (no `import
csv`, no `utf-16`, no `Shot Type` anywhere in `proingest/`); **the identity model is structurally
wrong** rather than stale, because `ShotIdentity` hangs a reference still off an element where the
CSV makes `colorChart` a peer of `pl01`; **the EDL is read at the wrong time**, since `plan_batch`
still documents the two-phase ingest OQ-74 collapsed; and **QC-018 cannot be built until `MediaInfo`
grows color fields**, which it has none of. Five more questions are open in section 3 of the review,
none built to a default. **Still no code changed.**

**2026-09-22, later: the tool's scope is now exactly `Shot Type`, and a second sample arrived with
it filled in.** The alignment pass the user asked for produced five rulings, all recorded. **(1) The
`_color` folder is gone**: OQ-53 is dissolved, and `WORKFLOW.md`, `COLOR_SESSION_EXPORT.md` and
`UI_SPEC.md` no longer describe a discovery convention, so M5.13's `clf.find_session` and its
post-scan offer come out of the code. **(2) Ben produces and exports the final stringout, and the
tool does nothing with it at all** - not built, read, transcoded, renamed or checked - which closes
OQ-41 and removes `naming.stringout_mp4`. **The EDL is exported off that same stringout timeline**,
so its events state the final clip durations by construction. **(3) No `.cube`, anywhere.**
**(4) `Shot Type` is the whole of the tool's scope**: a row that carries one gets that type's
deliverables, and **a clip with no `Shot Type` is ignored** rather than being QC-010. That drops
HDRI, camData and BTS as deliverables (QC-050 to QC-053 and QC-056 retired, `core/camdata.py`
removed), and the studio sheet marks HDRI and Camera Data **Required**, so they now reach the vendor
without passing through this tool. New **QC-064** counts the ignored clips at turnover scope, because
otherwise a turnover whose metadata was never filled in delivers nothing and says nothing.
**(5) Ben delivers the lens grid**, closing OQ-20 and OQ-73(c) and retiring QC-054 and QC-057.

**`Turnover199/` was re-exported with the metadata filled in** (git-ignored, its own `.gitignore` entry,
`docs/SAMPLE_TURNOVER_199.md` section 7 is the durable record). Same five clips, re-exported `.drt`
and CSV **with the metadata filled in**: `Shot` = `TEST0002`, and `Shot Type` = `pl01`,
`colorChart`, `mirrorBall`, `greyBall`, `cp01`. Plates carry an explicit index and stills are bare,
so "a bare code means `01`" is load bearing rather than lenient. **The CSV has 44 columns and
`Shot Type` appears twice**: position 12 is Resolve's built-in, position 44 is a custom field the
shooters created with the same name, proved out of the `.drt`'s field definitions. They agree here
and nothing guarantees they agree next time, and Resolve's built-in `Shot Type` is a **framing**
field, so a shooter using it as intended puts `Wide` in one and `pl01` in the other.
**`csv.DictReader` silently keeps the last duplicate**, so the reader must take the column that
resolves to a known clip type and QC the disagreement. `Shot Code` likewise duplicates `Shot`, and
`Color Chart` / `VFX Grey Ball` / `VFX Mirror Ball` are Resolve built-in flags that agree with
`Shot Type` on three of the four still types with **no `sizeRef` equivalent**. The **`.drt` carries
the custom field names and none of the values** (all 75 hex blobs, 26 zstd frames decoded), so the
CSV is the sole carrier on a second independent check. The shooters' custom field set also holds
**`HDRI`, `BTS Images` and `Scans`**, all unfilled, plus four misspellings of their own
(`Sensor Dimentions`, `Aputure Stop`, `Date Filmmed`, `Time Filmmed`) and six fields defined twice,
which is how the `Shot Type` collision happened.

**ALE was raised again as a live alternative and is now scoped** (OQ-75). Three of four unknowns are
answered from the Resolve manual, Avid's EDL Manager guide and Pomfort: Resolve exports the CDL as
`ASC_SOP` / `ASC_SAT` columns via **Timelines > Export > ALE and CDL**; it writes a column for every
populated metadata field, and custom fields since **20.3** while the shooters run **21.1.0.0017**, so
an ALE could replace the CSV outright; and an ALE carries **no record timecode**, so it is a clip log
rather than a cut. **Then the user supplied a real ALE the same day and it is answered** (`SAMPLE_TURNOVER_199.md`
section 8). **The ALE replaces the CSV and cannot replace the EDL.** 50 columns carrying `Shot`,
`Shot Type`, `Gamma Notes`, `Color Space Notes`, `ASC_SOP`, `ASC_SAT`, `Shot Code` and a
`Source File Path` that points at the delivered media, with **no duplicate column name**, so it beats
the CSV on four counts. But **`End - Start` is the whole delivered file on all five clips** (280,
248, 49, 49, 49, matching ffprobe) while the `.drt` beside it records `In` 24 and `Duration`
232 / 216 / 1 on the same clips: **the export ignored a trim that existed in the same project**, and
its rows are in timeline record order, so it was a timeline export that knew the cut and declined to
state it. **Then the user skipped it**: "Let's skip the ALE" (OQ-75 closed, not adopted). The
carriers stay as built - **Ben's EDL for the cut and the grade, Ben's CSV for identity and
encoding**. It could not carry the cut, did not fix the misspelling problem it was wanted for (its
only encoding columns are the same hand-typed `Gamma Notes` and `Color Space Notes`, and
**`Input Color Space` is absent** because Ben's dropdown choice is a clip property rather than a
metadata field), duplicated the CDL the EDL already has, and its timecodes are a hybrid - `Start`
is the original clip's head with the delivered file's length, so it sits 43 to 167 frames before
the delivered file's own TC, by a different amount per clip. What it did offer was one failure mode
the CSV reader can handle itself, a stated frame rate, and `RESOLVE_SIZING`, identity on every clip
here. **What would reopen it: Ben reframing shots**, since nothing else in the folder would show a
lost reposition. **Recorded as an accepted gap rather than an oversight.** **Two findings survive the decision and are now load bearing, because the CSV is
confirmed as the carrier rather than merely the incumbent.** First, the **duplicate `Shot Type`
column** is now **QC-065**: Resolve's built-in at column 12 and the shooters' custom field of the
same name at column 44, agreeing in this sample by luck, with the built-in being a *framing* field
whose intended values are `Wide` and the like. The reader takes the column that resolves to a known
clip type, prefers the custom field where both do, and warns when they differ; `csv.DictReader`
silently keeps the last duplicate, which is why it is a named rule. Second, **the metadata CSV in
that folder is stale.** Its `Clip Directory` points at
the pre-consolidation originals and its `Frames` are 516 / 168 / 312 / 420 / 360 against delivered
files of 280 / 49 / 49 / 49 / 248, so **nothing may read a duration, a frame count or a path out of
a metadata CSV**; `File Name` still matches, so identity and encoding off it are still safe. Also:
**tail handles are not reliably 24** (`C0152` has 8), and a reference still is **one timeline frame
inside a 49-frame file**.

**Docs only, again. No code has moved and the 1739 tests are untouched.** What is now stale in
`proingest/` is everything the previous entry lists plus: the side-file discovery in `scan.py`,
`core/camdata.py`, `naming.stringout_mp4`, `naming.lens_grid_png`, the BTS and HDRI planner
branches, `clf.find_session` and the cube in `clf.py`.

**2026-09-22: the user described the real workflow end to end, and every document was corrected
to it in one pass. The code has not moved yet.** The user asked for the misinformation to be found
and fixed; `docs/DOC_AUDIT_2026-09-21.md` is the finding list and records **58 stale claims across
16 files**. What was wrong: the `.otio` was still the required input in 25 places including
`PRD.md` and `CLAUDE.md`'s own description of the project; ProRes 4444 in 7; `Input Color Space` as
the encoding field in 8; and identity coming from the clip name in 18. **The workflow as stated**:
shooters debayer **only** where the camera system records RAW, to a basic file type with nothing
baked in and no colors chosen; set every clip to 24.000; cut a stringout; fill `Shot`, `Shot Type`,
`Gamma Notes` and `Color Space Notes`; then **Copy with trim, consolidating, not transcoding**.
**Ben** does the final trims and the grade and exports **an EDL with the CDL and a metadata CSV**,
and those sit **in the same folder as the media**. The tool does folders, filenames, every export
format and the color. Decisions taken along the way, all recorded: **there are no per-shot grade
files** (the `.cube` is gone, QC-019 and QC-039 retired with it); **the project rate is 24 and the
tool asserts it**, since a CMX 3600 EDL carries no frame rate and the `.drt` is not read; **`cp` is
the clean-plate code** after the user corrected themselves twice (OQ-72 closed, no alias needed);
**`Shot Type` names what the clip is** rather than only an element, over the vocabulary `pl`, `cp`,
`el`, `wit`, `re`, `colorChart`, `mirrorBall`, `greyBall`, `sizeRef`, `BTS`, `lensgrid`; and
**there is nothing to scan until Ben hands over the folder**, which collapses the two-phase flow
(OQ-74) and retires OQ-53's `_color` discovery convention built in M5.13. `docs/WORKFLOW.md` was
rewritten from scratch and is the page to read. **New questions**: OQ-73 (`raw` and `lensgrid` in
the `Shot Type` list), OQ-75 (ALE instead of the CDL, deferred, raised by the user). **Three pieces
of built UI now do nothing and should be removed**: the `_color` discovery (M5.13), the held-back
turnover behaviour (M5.7.1), and normal-case ingest (M5.7.3, which survives only for a revised
EDL). **1739 tests**, untouched: no code changed.

**2026-09-21: OQ-70 is answered, the encoding carrier is verified end to end, and AMF was raised
and deferred.** The user supplied an updated shooters' spec CSV and settled the identity question:
**the shooters fill Resolve's `Shot Type` metadata field with the element code** (`pl` plate, `cl`
clean, and so on) while `Shot` keeps the shot code, a bare code means index `01`, each shot code has
exactly one of each reference still, and **parsing must be case insensitive** because the camel case
is not kept. `docs/NAMING_SPEC.md` section 1 is rewritten to that contract. Two things in the new
spec CSV change the build: **a reference still is now keyed to the shot code, not to an element**, so
`MELT0001_colorChart_01_4k_v01.exr` replaces `MELT0001_pl01_colorChart_01_4k_v01.exr` and both
directions of `naming.py` move with it; and the user's `cl` for clean plate contradicts the spec's own
`cp01` everywhere, which is **OQ-72** and the one naming blocker left. The spec CSV also carries seven
resolution typos (`3840x2161`, `3840x2162`) that must not be copied into a QC table. **The encoding
chain is verified end to end**: `f"{Gamma Notes} {Color Space Notes}"` resolves to `S-Log3
S-Gamut3.Cine` on all five sample rows with no new `INPUT_TRANSFORMS` row, order matters, and how much
shooter sloppiness is safely absorbable is now a **proof**, since casefolding and stripping punctuation
is injective over the pinned config (54 spaces, 166 names and aliases, zero collisions). What no parser
can absorb is a valid name for the wrong space: `S-Gamut3` typed for `S-Gamut3.Cine` resolves silently
and costs **2.17% mean, 41.8% peak** in ACEScg, so the rule stays exact-match-or-QC-047 and the CSV's
own `Camera Manufacturer` and `Camera Type` become a warning cross-check that needs a QC ID. **OQ-60 was
reproduced**: the default decode is bit-for-bit a BT.601 decode, differs from BT.709 on 99.35% of pixels,
and is **1.94% mean, 21.3% peak** in ACEScg, so it remains the largest known defect and still waits on one
original camera file. The `.drt` was re-decoded and **carries none of the metadata** (all 81 blobs
searched), confirming the CSV is the sole carrier; the shooters run **Resolve 21.1.0.0017**; and the user
ruled that **`Input Gamma` is ignored**. **AMF was raised as a direction and deferred the same day: the
EDL stays and the CDL stays in it** (**OQ-71**, which records that Resolve 19.0.1 exports AMF with a VFX
Request preset, that OCIO reads it only through a prototype, and that adopting it means borrowing
`studio-config-v4.0.0`'s URN table rather than upgrading to it, since v4 deletes the `ACES 1.0 - SDR
Video` view `color.VIEW` names). **Nothing was built**, by the rule; this entry, the OQ ledger, the naming
spec and the sample page are the whole change. **1739 tests**, unchanged.

**2026-09-19, later: the sample turnover arrived, and it answered the file-side questions
in the direction the plan did not want.** The user dropped `Turnover199/` into the working tree
(775 MB, now git-ignored): five Sony A7V clips as Resolve's Copy with trim wrote them, a `.drt`
timeline and a Media Pool metadata CSV. **`docs/SAMPLE_TURNOVER_199.md` is the evidence page** and
records how to read each file. What it settled: **the trimmed camera file carries no gamma or
gamut metadata** (Resolve rewraps the MP4 and strips Sony's `rtmd` track; ffprobe reads every
color field `unknown`, only the range flag survives, full), so OQ-58's preferred route cannot be
built; the encoding is named in **exactly one place**, the CSV's `Gamma Notes` = `S-Log3` and
`Color Space Notes` = `S-Gamut3.Cine`, and who filled those fields is **OQ-68**, the user's to
answer, because two sources say Resolve reads Sony MP4 acquisition metadata only through a script.
**The decode is a matrix off, measured**: with no matrix declared ffmpeg decodes these UHD files
as BT.601, and an explicit BT.709 decode differs on 97% of pixels, so OQ-60 is a blocker before
any Sony plate ships. The `.drt` is the file Media Management writes beside trimmed media
automatically (manual), and it carries the timeline rate (24.0), record positions, source starts
and 24-frame handles that an EDL cannot, and no grade (OQ-57, OQ-68). Clip names were **not**
renamed: the clip name is the camera filename with extension, the shot code sits in the `Shot`
metadata field, and nothing carries the element type (OQ-62, now a question for the user). The
files are 24000/1001 and Resolve's timeline is 24.000 with `IsForceConformed` on every clip
(**OQ-69**). Three single-frame clips on the timeline confirm the stills half of OQ-4. **Nothing
was built**, by the rule; `docs/OPEN_QUESTIONS.md` has OQ-58, 60, 61, 62, 57, 4, 19, 44 and 1
amended and OQ-68, OQ-69 added; the review's ledger is updated in place. Still wanted from the
user: OQ-68's four answers, one original camera file or its `M01.XML` sidecar, OQ-59's two
decisions. **Then the user answered, the same evening**: Resolve exports the CSV and **the shooter types the encoding into `Gamma Notes` and `Color Space Notes` by hand**; the shooters conform every clip to 24.000 in Resolve from the camera's 23.98 before Copy with trim, and the outputs must be even 24 (the conform is right and the tool already copes, OQ-69); and, corrected an hour later, **clips are not renamed**: the camera filenames are what is delivered and **the shot code is metadata**, the `Shot` field reaching the tool through the CSV, so NAMING_SPEC section 1's contract moves to a metadata value and the CSV is load bearing for identity as well as encoding (OQ-62). Where the element type and the still type live is **OQ-70**, open, since every sample row says only `TEST0001`. An original camera file is offered. **1739 tests**, unchanged.

**2026-09-19: a review the user asked for found the plan misaligned with the real workflow,
and nothing is to be built on an assumption from here.** Read `docs/REVIEW_2026-09-19.md`
first: it is the whole session on one page. The user stated that **the shooters deliver
camera-native files, never ProRes 4444 or EXR** (OQ-56, reversing OQ-3 and the premise of
COLOR_AND_FORMAT section 2, QC-020 and QC-021), that **they export nothing for the tool and
there is no OTIO** (OQ-57: the scan has to be rebuilt from Ben's EDL and the folder), that clip
names carry extensions (OQ-62), that 4:2:0 is allowed with a warning, and that a **per-turnover
default input transform** is required (OQ-59, two decisions pending). A code audit found the
decode asserts no range or matrix and QC-018 was never built (OQ-60), the approved cut is
dropped silently without media timecode (OQ-65), and four smaller items (OQ-63, OQ-64, OQ-66,
OQ-67). Researched and confirmed: Resolve's CDL export is node one only; ffmpeg decodes every
compressed camera codec and no RAW; Sony and Canon record their log full range. **Nothing was
built this session**, deliberately: the respec waits on one real trimmed clip the user is
sending (OQ-58, OQ-61, OQ-62). PR #12, the CDL-in-ACEScct chain, is green and unmerged; its
docs still describe ProRes sources and an OTIO scan. The memory `verified-facts-only` records
the rule. **1739 tests.**

**2026-09-18, later: the grade is the CDL in the final EDL, applied in ACEScct, and the cube
is the exception.** The user decided it, after the cube correction below: Resolve's CDL export
carries the primaries of **node one** and nothing else, so the colorist grades in node one of a
**color managed** session whose timeline is **ACEScct** by standard, Resolve converts each clip
into ACEScct from its `Input Color Space`, and the tool does the same from the same metadata,
applies the CDL, and converts to ACEScg. That reverses OQ-37 and decides OQ-46: the tool
converts on both sides of the grade again, and the input transform table is load bearing on
every plate, so **QC-046 and QC-047 are errors everywhere**. A `.cube` from Generate LUT out of
that same session is the clip's node graph, ACEScct in and out, and where one names a shot it
**takes the CDL's place**; it is how a curve reaches a plate. The chain is
`ShotColor.plate_transforms` and nowhere else. **QC-039 measures a step, not a ratio**, through
the cube alone in ACEScct, floor 0.07, because a grade-only cube is log in and log out and the
ratio would have refused every one. `color.WORKING_SPACE` is a constant shown read-only in
Settings, not a setting: a value that disagreed with the session grades wrong silently.
`docs/COLOR_SESSION_EXPORT.md` is rewritten for the colorist (a managed session, the wheels in
node one, Offset rather than Lift, Luma Mix 0, a cube only when the wheels could not do it) and
**OQ-55 is the test export**, which now has four things to show rather than one. Branch
`color/cdl-in-acescct`. The note "The grade is the CDL, applied in ACEScct" below has the
detail and the reasoning. **1739 tests.**

**2026-09-18: the per-shot grade file is a `.cube`, not a CLF, because Resolve writes no
CLF.** The user pointed out there was no evidence Resolve exports one, and there is none: the
Resolve manual lists CLF among the LUT formats it reads, and Generate LUT writes 17, 33 or 65
point `.cube` files and nothing else. Every color document had assumed a CLF per shot since
2026-09-11. The mechanism did not move, so the code change is one tuple
(`clf.GRADE_EXTENSIONS`) and the user-facing word: OpenColorIO loads a cube through the same
file transform, the pairing by shot code is unchanged, and QC-039 probes it the same way. The
identifiers (`core/clf.py`, `clf_path`, `proingest/clf`) keep their names, and the module
docstring says why. **`docs/COLOR_SESSION_EXPORT.md` is new and is the page to hand the
colorist**: three files per turnover, the folder, and the Resolve setup that makes a cube
contain the whole conversion. **OQ-54** records it and wants one test export. The note
"The grade file is a cube" below has the detail. **1730 tests.**

**This session, 2026-09-17, was a UX pass on the branch `ux/first-run-and-discovery`, one
commit per item, all six built and **merged into `main` as PR #7** with CI green on all four
jobs (run 35308641062). The version is 0.2.0**, the first bump since scaffolding, and `HANDOFF.md` is this session's disposable note. The user looked at the window and asked
for six things; the note "UX pass, 2026-09-17" below has each. **New batch opens the turnover
chooser straight away**, the empty list has an Add Turnover button, **Export writes both
spreadsheets without a run**, the delivery root is amber until set, **Run refuses in a dialog
when nothing would render**, **a color session exported by convention is found by the scan
and offered** (OQ-53, the convention Ben has to agree to), and **the Deliverables tab exists**.
The toolbar has no dead button and the bottom dock no placeholder left. **1726 tests.**

**The session before, 2026-09-16, was about getting the tool onto a Mac and then onto the editor's
Mac, and it was driven by somebody running out of time on a rented box.** Nothing about what the
tool does changed. Two shell scripts, both merged, and everything anybody learned about handing a
build over is written down rather than left in a chat.

**`build/mac_build.sh` is the Mac clone in one command.** `docs/MAC_SETUP.md` sections 2 to 6 as
a script: the locked environment, the ffmpeg pair and its verify, the `PATH` export, `ruff`,
`mypy` and the suite, then the app, the dmg and the smoke test through the frozen binary.
`--from DIR` installs an ffmpeg pair downloaded by hand, `--skip-checks` builds without the
suite. It adds no step the document did not already have and no step CI does not already run;
what it removes is the chance of typing six commands in the wrong order on a machine that is
rented by the day. Three decisions in it are in its note below, and the sharpest is that it
**execs `ffmpeg -version`** rather than trusting the sha256: the hash says the bytes are the
pinned build, not that this machine can run them.

**`ProIngest.command` is the same folder with nothing built.** Double-click it in Finder and it
prepares the environment on first run and opens the window; after that it takes seconds. It is
the answer to "can it run from a downloaded folder", and `docs/MAC_SETUP.md` section 0.5 is
mostly about the question behind that one, which is **which of the two folders somebody
actually wants**: this one needs `uv` and a network on first use, `dist/ProIngest.app` needs
neither and is what goes to a machine with nothing installed. **An `.app` is a folder**; macOS
draws it as one icon. That confusion cost half an hour and is now a table.

**`tests/test_shell_scripts.py`** (was `test_mac_build.py`) parametrises over both scripts: the
executable bit, `bash -n`, and every repo path each one names still existing. That third check
caught a `docs/MAC_SESSION.md.` with the sentence's full stop attached while it was being
written. The bit matters more for the launcher than for the builder - **Finder will not offer
to run a file that has not got it**.

**Neither script has ever run on a Mac.** CI's macOS jobs do the same steps from their own YAML
rather than by calling either, so `docs/MAC_SESSION.md`'s checklist now opens with two lines
about them, and a third about Google Drive that is described below.

**This session split `MainWindow`, which was the last code on the list that this machine
could write alone.** `REVIEW.md`'s S1 and S2, both closed: the run is `ui/run_controller.py`,
the color session ingest is `ui/color_session.py`, `qc.blocking_results` and
`scan.next_turnover_id` are one authority each where there had been two, and `main_window.py`
is 1394 lines down to 1039. No behaviour changed except the turnover numbering, which now does
what its docstring always claimed. Its note is below, and it is worth reading for the guard the
move dropped in silence. **There is now no code left here**: everything below wants the Mac, a
real turnover, or an answer from a person.

**The session before it built the two things this machine could still finish alone.** **M5.12, the Settings page's sixth section**: reference quality and the EXR compression
level are editable, **every section of the page is live**, and both reach a render's worker
processes on the channel M5.8.3 built rather than on the render job the plan had assumed they
would need. And **the whole of the guide's prose**: **M9.2** the quickstart, **M9.1** the
install section and **M9.3** the reference section, in `docs/guide/`, the first of which found
six stale lines in `docs/WORKFLOW.md` and fixed them in their own commit. Each has its note in
section 5. **M9 is 4 of 5**, and what the last chunk wants is a decision (OQ-49) and the Mac's
pictures rather than more writing.

**The last session, 2026-09-13, did three things and found a fourth.** The user is taking the
repo to a Mac and will put the ffmpeg binaries there by hand, so: **the repo is clone-ready on
a Mac** (`docs/MAC_SETUP.md`, and `build/fetch_ffmpeg.py` takes `--show`, `--from` and
`--verify`), **M9.4's screenshot harness is built**, and **OQ-47 is closed** - QC-039 measures
the slope at the top of the log range now rather than white against a fixed floor, which was
the last open item that was a fault rather than a judgement. Taking the harness's first
picture found that **the status dot had never been drawn on any shot row**; that is fixed with
it, and section 7 has the mechanism. Each has its own note below.

**The branch tangle is over and `main` carries everything, 2026-09-16.** PR #2
(`m7/packaging`, five commits) went in first, then PR #3 (`m9/guide-and-settings`, 27 commits)
on top of it, then **#4** (this file and `HANDOFF.md`, which still told a Mac clone to check out
a branch that no longer mattered) and **#5** (the launcher). All as merge commits, so every
commit message survives. **A fresh clone now lands on `main` with the lot** and needs no
`git checkout` at all, which is what `docs/MAC_SETUP.md` section 0 says. **No PR is open and
CI is green on `main`**: run 35144687967.

**One thing in the old plan was wrong and is worth not re-deriving.** This file said GitHub
would retarget PR #3 to `main` by itself once PR #2 merged. It does that when the base branch
is **deleted**, and this repository does not delete on merge, so #3 sat pointing at
`m7/packaging` after #2 was in. Retargeting it by hand is one call -
`gh api -X PATCH repos/shango/ProIngest/pulls/3 -f base=main` - because `gh pr edit --base`
fails on this repository with a Projects (classic) GraphQL deprecation error that has nothing
to do with the base branch. **Both branches still exist**, unmerged-looking but fully merged;
deleting them is safe and nothing needs them.

**CI went green first time on the push that carried the `MainWindow` split too: run
34904834036, all four jobs, 2026-09-14.** The push before it was run 34900426677, which was CI's
first sight of this branch and also green first time. That was worth watching rather than assuming, because two of the last two CI-only
failures were the Mac disagreeing about something this machine cannot observe, and this push
added `tests/test_guide.py`, which compares keyboard shortcuts. It holds on arm64 because both
sides of the comparison go through `QKeySequence.toString()` in **portable** text - `Ctrl+R` on
either platform - rather than the native glyphs the window draws. `main_window.py` uses
`NativeText` where it wants `⌘R`, and that distinction is the whole reason the test survives a
runner this machine cannot reproduce. The Build Track artifact is at version 60.

**M7 did not need a Mac and this file said it did.** Everything but the `.app`'s behaviour
once double-clicked is exercised by CI on every push: `package-macos` builds the bundle and
the dmg on an arm64 runner and uploads the image, `package-linux` builds the same spec for
free and smoke tests it, and `build/smoke_test.py` drives the packaged binary through a whole
turnover in both. The spec was also built and smoke tested on this Linux machine before it
was ever pushed, which is what turned M7 from written-blind into verified-except-the-wrapper.
**Run 34798702117 is green on all four jobs**, and the macOS packaging job closed the wrapper
too: **251 MB installed, a 110 MB dmg**, and the smoke test inside the real `.app` intercepted
the spawn arguments, rendered through a two worker pool and wrote both spreadsheets. It is on
the branch `m7/packaging` as **PR #2, merged into `main` on 2026-09-16**. Detail is in section 5 under M7.

**A code quality review went in on 2026-09-13, on the branch `review/quality-fixes`.**
`REVIEW.md` at the repo root is the record: 27 bugs fixed with a test each, five structural
findings and the stale docs with them, `uv.lock` committed and installed in CI, and
`ruff format` enforced. The two that changed behaviour a person would notice: closing the
window mid-run now waits for the run's results instead of dropping them, and OTIO clip times
are rescaled to the timeline rate (OQ-51). What the review deferred, and why, is in
`REVIEW.md`'s last section; the largest is the `MainWindow` split. Pushed as PR #1, and run
34783167555 is green on both runners: Linux in 2m32s, macOS arm64 in 1m52s, the first run
with the lock install and the format check.

**What the tool does today, end to end.** A batch is made, opened, saved and filled with
turnover folders; the scan runs off the UI thread; the list shows it grouped by turnover and
can be typed into, with every edit re-checking that row and autosaving. A color session is
ingested from the window, one turnover at a time, which writes the approved cut, the CDL and
each shot's CLF onto the rows. Run plans the batch and drives the worker pool, the rows fill
in as they go, a strip above the list narrates the step, Stop reaches a job mid flight, and a
finished run writes both spreadsheets and says where they went. Everything known about a
selected row reads in the pane beside the list; every QC result reads in the Issues dock and
clicks back to its shot; everything the tool did reads in the Log tab and in a rotating file.
Settings carries five of its six sections. Every toolbar button says what it does and, when it
is greyed, why.

**What the color chain delivers.** A plate is written graded, in linear ACEScg with AP1
primaries and a header stating what was applied to it; a reference mp4 is encoded through the
shot's grade and the ACES output transform baked into one cube. **The chain converts nothing
ahead of the CLF**, which was the one thing in the code that would have delivered a wrong plate
against a real session. The source encoding is camera native log as of 2026-09-12, read per
shot, resolved through a table, recorded in the QC log and stated with its origin in the
delivered header.

**Nothing is left that can be finished on this machine.** M8 wants a real turnover and a real
color session; M9's shipped screenshots want the Mac; the rest is questions for a person.
"Next task" below groups them by what each is waiting on. **Of the two open questions that were
about correctness rather than scope, OQ-47 closed on 2026-09-13**, and OQ-46 was decided by the
user on 2026-09-18; what is left of it is OQ-55, the test export, which is a thing to ask a
person for rather than a thing to build.

**One of the three things added to the plan on 2026-09-12 is still unbuilt**: the user guide
itself (PRD FR-17, the new M9), though **M9.4's harness now takes its pictures**. The other two
are done - the run's strip, built first because it finishes what the user had just watched
being built, and the toolbar tooltips (M5.11). The note below says what the guide is and what
decides its shape.

**M4 is done.** `core/exports.py` writes both spreadsheets, `proingest qc <batch>` writes them
headless, and QC-053 parses camData through the new `core/camdata.py`. Proved end to end on a two
shot turnover: 14 deliverables, five sheets, and a tracker of two rows filling nine columns and
touching none of the other thirty.

M4.5.1 put OpenColorIO in and rebuilt `core/color.py` as the two ends of the chain: the input
transform from the studio standard log to ACEScct, the plate transform from ACEScct to linear
ACEScg, and the machinery to compose them into one `GroupTransform` and apply it to a decoded
frame in place. **Both ends of that sentence were overtaken on 2026-09-12**: ACEScct is gone
from the chain and the input transform no longer runs ahead of a CLF, **which M4.6.2 built on
2026-09-12**. The composition machinery is untouched and is what the whole thing still rests on. **The display referred block it kept under a fence
is gone**, deleted with its tests in M4.5.4 as planned.

### The grade is the CDL, applied in ACEScct, 2026-09-18: the carrier decided

**What the user decided.** The colorist's session is color managed, ACES 1.3, timeline
ACEScct, each clip's Input Color Space set to its camera encoding. The grade is exported once
per turnover as the CDL lines on the final EDL's events, from Timelines > Export > CDL. The tool
reads the clip's encoding from its metadata, converts into ACEScct, applies the CDL, converts
to ACEScg. The user's words: "The grade file is now just a CDL for trims and color adjustments
and metadata on the files indicating which input transform to use. So, I will make ACEScct the
standard for the colorists batch session colorspace."

**Why this and not the cube.** Resolve's manual: the CDL export writes only the primary
corrections in the first node of each clip. The morning's export page had a Color Space
Transform in node one so that a cube would contain the whole conversion, which would have made
the CDL identity; the two setups are mutually exclusive. The CDL route matches how a colorist
actually works (managed), needs one export per turnover instead of one per shot, has no naming
and no pairing for the normal case, is exact arithmetic and readable, and removes the "does the
cube contain the conversion" risk. What it costs: the metadata field is load bearing on every
plate, the tool has to know the working space, and the grade is limited to the wheels of node
one (Gain to slope, Gamma to power, Offset to offset, Lift approximated, Luma Mix 0). The cube
covers the shot that needs more.

**What moved in code.** `color.WORKING_SPACE`, `color.to_working`, `color.from_working`,
`color.cdl_transform` (OpenColorIO's default no-clamp style, OQ-55); `ShotColor.plate_transforms`
builds `[to_working, cube or CDL, from_working]` or the one leg; `clf.has_grade(row)` is the one
definition graded shares across the ingest report, QC-008, QC-009 and QC-048; `load_clf` probes
`is_grade_only` by the step at the top of ACEScct through the cube alone
(`TONE_MAP_STEP_FLOOR = 0.07`; identity 0.2, slope 0.5 gives 0.1, display renderings 0.02 to
0.04 across every encoding in play, measured on 2026-09-18); QC-046 and QC-047 block every row
the tool transforms; QC-048 names the three legs; the EXR `proingest/cdl_note` reads `applied in
ACEScct, between the source encoding and ACEScg`, or the old record-only text where a cube took
the CDL's place; the Settings page shows the working space read-only; the CLI prints events,
CDLs and cubes. `tests/fixtures/color.make_session` writes no cube, `plate_clf` is grade-only,
and every test row fixture names an encoding. **Do not** rename `core/clf.py`, `clf_path` or the
`proingest/clf` attributes: schema for a word.

**Why the probe changed shape.** The ratio measurement (OQ-47) was right while a cube ended in
scene linear, where an offset in log becomes a scale that cancels in a ratio. A grade-only cube
is log in and log out: identity gives 1.0 over 0.8, which is 1.25, under the 1.4 floor, so the
old probe would have refused every correct cube. In log space an offset moves both samples
together and a difference is what it cannot move. Pushing the probe through the tool's linear
leg instead was considered and rejected: the exponential leg turns a display rendering's 0.02
step into a ratio of 1.8 and passes it.

**What has not been seen.** Nothing about this chain has come out of a real session. OQ-55
lists the four facts it rests on and the one export that shows all of them.

### The grade file is a cube, 2026-09-18: what Resolve actually exports

The user: "I have no evidence that Resolve exports a .clf file type." Checked against the
Resolve 18.6 manual and user forums rather than memory: **Resolve reads CLF and does not write
it.** Generate LUT, on a Color page clip, writes a 17, 33 or 65 point `.cube`. Resolve writes
no `.cdl` or `.ccc` either; the CDL travels as comment lines in an EDL from Timelines > Export
> CDL, which is what the tool always read, so that half of the assumption held. Resolve 19 and
20 export AMF, and whether a look comes out beside it as CLF is unconfirmed; not relied on.

**What changed.** `clf.GRADE_EXTENSIONS = (".cube", ".clf")` and `index_clfs` takes either;
`tests/fixtures/color.plate_cube` samples the plate grade onto a real 17 point cube so the
tests load, probe and ingest one; and every user-facing "CLF" is now "grade file": the QC log
column, the metadata pane label, the ingest report, the QC messages, the CLI. The EXR
attribute names `proingest/clf` and `proingest/clf_hash` are unchanged, being a written
contract, and `exr.CDL_NOTE` now says "the grade file named in proingest/clf". Docs: every
normative "CLF" in `COLOR_AND_FORMAT.md`, `WORKFLOW.md`, `PRD.md`, `UI_SPEC.md`, `QC_RULES.md`
and the guide reads "grade file", with a dated section at the top of COLOR_AND_FORMAT saying
why; the history rows in OPEN_QUESTIONS and QC_RULES keep the word and gain a dated note
(OQ-31, 33, 40, 46, 53).

**What a cube contains is the whole risk, and the export page is the answer.** Generate LUT
bakes the clip's node graph and nothing outside it, so the contract (source encoding in,
linear ACEScg out, no display rendering) is met only by a session set up for it: DaVinci YRGB
unmanaged, a Color Space Transform from the clip's encoding to ACEScct as the first node, one
from ACEScct to ACES AP1 linear as the last, and the viewing transform on the timeline node,
never the clip. A session run color managed yields a grade-only cube and the tool would have
to convert around it, which is OQ-46's double-conversion risk. **One test export settles it**,
and it answers OQ-54, OQ-31, OQ-33 and OQ-46 together. There is no separate CDL file to name:
the EDL is named `<turnover folder name>_final_v01.edl` and a re-export replaces it, because
the discovery wants exactly one EDL in the folder.

### UX pass, 2026-09-17: six things the user asked for after looking at the window

The user's own words for the first one: New batch "creates a batch, but one still needs to
add turnovers, I think that seems like a bad or confusing flow". The six, in the order they
are being built, each its own commit on `ux/first-run-and-discovery`:

1. **New batch opens the Add Turnover chooser straight away. Built.** `new_batch` calls
   `add_turnover` after `set_batch`; cancelling lands on section 10's "Add a turnover folder
   to begin", which now has an **Add Turnover...** button under it (and under "No clips found"
   too) that follows the toolbar action both ways through `MainWindow._button_for`, the same
   helper the first empty state's two buttons now use. UI_SPEC section 10 and the quickstart's
   step 1 say so. Tests: `TestTheBatchLifecycle` in `tests/test_ui_shell.py`, and
   `DrivenWindow.folders_asked` records which chooser opened.
2. **Export writes both spreadsheets without a run. Built.** `RunController.export_reports`
   does what `proingest qc <batch>` does: re-runs the rules, pre-flight and phase B so the
   log describes the batch as it is now, asks for the delivery root if there is none, writes
   through the run's own `_write_reports`, and shows the run strip's banner with the folder
   link and no counts (`export_banner_text`). Enabled exactly when Run is; the tooltip's
   note is `NO_ROWS_TO_EXPORT` and `EXPORT_UNBUILT` is gone. The guide's reference says what
   it is for. Tests: `TestExportWithoutARun` in `tests/test_ui_shell.py`.
3. **The batch bar's delivery root is amber while it is unset. Built.** A dynamic property
   `unset` on the button, read by `theme.qss` as `#delivery_root[unset="true"]`, flipped in
   `BatchBar.show_delivery_root` with the unpolish/polish pair a stylesheet needs to re-read
   a property. The label gained an ellipsis and a tooltip saying Run asks for it. Section 13
   and the quickstart's step 5 say so; `docs/MAC_SESSION.md` has the line, because whether
   amber reads as unfinished rather than wrong is a question for a screen.
4. **Run refuses in a dialog when nothing would render. Built.** Not a confirmation: with
   every turnover held back there is nothing to confirm. `RunController.start` compares
   `qc.blocked_turnovers` against the turnovers that have rows and, when it covers them,
   reports `NOTHING_WOULD_RENDER` with each turnover's folder name and the turnover scope
   errors holding it (`_held_back_reasons`), then brings up the Issues tab. The partial
   case is unchanged: a status bar line, and the ready turnovers deliver. UI_SPEC section
   7 and the quickstart's "When Run refuses" say so.
5. **Color session discovery. Built, to a convention that wants a word with Ben (OQ-53).**
   `clf.find_session(turnover_folder, settings_folder)` looks for a folder named exactly as
   the turnover folder, first under the Settings folder the chooser opens at, then in
   `_color` beside the turnovers, and wants exactly one `.edl` in it at any depth; two is
   None rather than a guess, logged. `MainWindow._take_scanned` ends by calling
   `color_session.offer_found`, which asks `ask_ingest_found` (a Yes/No naming the folder)
   for a turnover with rows with media and no session yet, and Yes runs `ingest_edl`, the
   half of the ingest the toolbar route now shares. Asked rather than done because an
   ingest overwrites a trim. The convention is in `docs/WORKFLOW.md` as Ben's step 9a, in
   UI_SPEC section 15, in the quickstart's step 4, the reference, and the Settings field's
   help. The CLI's `run --color-session` does not discover; it is pointed at an EDL as
   before. Tests: `TestFindSession` in `tests/test_clf.py` and
   `TestASessionFoundBesideTheTurnover` in `tests/test_ui_shell.py`.
6. **The Deliverables tab. Built.** `ui/deliverables.py`, a `QTreeWidget` like the Issues
   dock and for its reason: for the selected rows, one line per deliverable with shot, name,
   kind, res, version, status (colored as the list's dot is), frames, size, the rule IDs it
   failed and the path; double-click opens the folder. Redrawn from `refresh_metadata`, so
   it changes exactly when the pane does, including when a run writes statuses back; not on
   the run's timer. A selected shot with nothing planned shows one line saying so. UI_SPEC
   section 6.2, the reference's "The Deliverables tab", and a `docs/MAC_SESSION.md` line for
   the widths and colors. Tests: `TestTheDeliverablesTab` in `tests/test_ui_shell.py`.

### First five minutes

```
.venv/bin/python -m pytest tests/ -q          # 1739, about 100 seconds
.venv/bin/python -m ruff check . && .venv/bin/python -m ruff format --check . && .venv/bin/python -m mypy proingest tests build
```

**On a Mac, none of that works until `docs/MAC_SETUP.md` has been followed**, and the trap it
names twice is that the media tests **skip** rather than fail when ffmpeg is not on PATH: a
suite that reports a few hundred tests instead of sixteen hundred has encoded nothing.

Then read `docs/COLOR_AND_FORMAT.md` section 1 before anything else. It was rewritten twice on
2026-09-11 and again on 2026-09-12, and it invalidates things a commit message or a memory of
this project may still say. The table below dates each version.

### Read this before trusting anything about color

**The color spec has now been wrong twice and rewritten twice.** Take nothing about color
from memory or from a commit message, and check the time on anything dated 2026-09-11 before
trusting it: two of the three versions below share that date.

| dated | what it claimed | status |
|---|---|---|
| 2026-09-10 | sources display referred, sRGB baked in, references apply no transfer | wrong |
| 2026-09-11 am | sources ACEScct, plate **ungraded**, CDL read from the shooters' EDL, four color controls in the tool | superseded |
| 2026-09-11 pm | color finished before ingest, **CLF per shot applied**, plate **graded**, no controls, no viewers, no stringout | current, except the source |
| 2026-09-12 | the source goes back to **camera native log**, named in the clip's metadata. Settled that evening: **no mode**, DaVinci Wide Gamut is one more entry in an input transform table, **the CLF starts at the source encoding** so the tool applies no input transform ahead of it, and **ACEScct leaves the chain** | current |

The mechanics survived all three rewrites almost intact: ACEScg working space, OCIO for every
transform, the plate branch unbounded in numpy, the view branch bounded and collapsed into one
3D LUT. What kept changing is **where color is authored and by whom**, and on 2026-09-12,
**what the source is encoded in**. That last one has now been answered three different ways in
two days - camera original, one studio standard, camera native again - so take nothing about
the source encoding from memory either.

### What the tool is for

**Checking all media, running QC, and producing every turnover output.** The user said it in
those words on 2026-09-11. It does not author color, it does not cut a stringout, and it
decides nothing creative. Everything it writes is either a deliverable named from the spec or
a report about one.

### What the workflow is now

The user described it on 2026-09-11 and it is written up in `docs/COLOR_AND_FORMAT.md`
section 1. In one paragraph: the shooters deliver **ProRes 4444 in their camera's native log**,
each clip's metadata naming which (2026-09-12; S-Log3, C-Log3 and BM Film today, more later, and
DaVinci Wide Gamut is one more value rather than a mode). Their CDL and their string-out
are offline reference and **the tool reads neither**. After the AD meeting, a **color session
in Resolve**, where Ben works with the AD (ACES 1.3, primary grades only, the CLF starting at
whatever the clip is encoded in),
exports an **updated final EDL** (conform, the approved trims, and the CDL as `*ASC_SOP` /
`*ASC_SAT` lines), **a `.clf` per shot**, and the stringout. The tool conforms from the EDL and
**applies the CLF** to everything it writes, plates included, so the plate is delivered graded.

### What changed on 2026-09-11, and where it lives

| decision | where it lives |
|---|---|
| Color is finished before ingest; the tool applies, never authors | COLOR_AND_FORMAT section 1, PRD section 3 |
| The color session's grade is what ships; the shooters' is superseded | COLOR_AND_FORMAT section 1, PRD FR-15 |
| The **CLF is applied**; the CDL travels beside it as the readable record | OQ-40, closed |
| The session's **updated final EDL** is the conform the run uses | COLOR_AND_FORMAT section 1, PRD section 4 |
| **The plate is graded**, reversing the morning's spec | COLOR_AND_FORMAT section 1, PRD section 5 |
| Sources are one **studio standard log**, camera agnostic | COLOR_AND_FORMAT sections 1 and 2, OQ-39 |
| **The four color controls are removed**, then **the three viewers too** | PRD section 3 and FR-16, UI_SPEC section 14 |
| Ben trims with the AD; his final EDL is the **approved cut** as well as the color | COLOR_AND_FORMAT section 1, PRD FR-5 and FR-15 |
| The tool keeps In/Out editing for the **one-off trim**, reported by QC-045 | PRD FR-5, QC-045 |
| **The stringout is dropped**, M6 with it | PRD FR-9, UI_SPEC section 8, OQ-38 |
| A batch cannot render until its color session exists | PRD section 6, QC-008 |
| OCIO `GroupTransform`, tetrahedral, pinned ACES 1.3 | COLOR_AND_FORMAT section 1, OQ-29 |

QC rules: QC-006, QC-007, QC-017 and QC-037 are **retired**, and QC-140 and QC-141 went with
the stringout. QC-008, QC-009, QC-019, QC-038, QC-039 and QC-045 are new. Retired IDs stay in
the table and are never reused, so an old log line still resolves. **QC-009, QC-019 and QC-039
were written, reworded and written back inside the one day**, as the grade carrier went CLF,
CDL, CLF; that is safe only because nothing had ever referred to them, and `QC_RULES.md` says
so and says it is not a precedent.

### Three things behind those that should not be re-derived

- **The graded plate is not a reversal of the argument, it is the argument running out.**
  The morning's spec refused a graded plate because a baked grade stops matching when it moves
  in the DI. This workflow does the DI **first**, so there is no later grade to stop matching.
  The objection's other half, that a baked grade can clip the highlights a comp needs, survives
  as a hard requirement on the CLF rather than as a reason to refuse: it must end in scene
  linear ACEScg and contain **no display rendering**, or the delivered EXR is display referred
  and claims to be linear. That is QC-039, it is an error, and the tool probes for it rather
  than trusting a filename, because the failure is invisible on a monitor and expensive in a
  comp.
- **"Studio standard log" was called the single most valuable line in the spec on 2026-09-11,
  and on 2026-09-12 the user took it back.** It is left here rather than deleted because the
  reasoning was correct and only the premise moved, and because the same instinct will be
  tempting again. What it said: one encoding on every file means **one input transform
  forever**, no per shot IDT, and no mapping of Resolve's transform names onto OpenColorIO's,
  which do not agree; a session that finds itself building an IDT table has taken a wrong turn.
  **The tool is now expected to build exactly that table** (OQ-34, reopened), because the
  shooters deliver camera native log and name it in the clip metadata. That is not a wrong
  turn any more, it is the price of the workflow the user wants. **OQ-37 came back the same
  day and paid most of the bill**: the colorist starts the CLF from the source encoding, so a
  graded plate never goes through the tool's own conversion and a wrong table entry cannot
  reach one. The table is still built, because the user asked for multiple input transforms
  selected by the metadata and because the **aux still** needs one whatever the CLF contains.
  What is left of the original hazard is OQ-46: applying the table *and* a CLF that already
  contains it converts twice, and that is invisible.
- **The tool's stringout would have been the only one cut to the edited In/Out.** The color
  session's QT and the shooters' offline are both cut to the turnover as delivered. That is
  what dropping M6 gives up, and it is recorded in PRD FR-9 so it reads as a decision rather
  than an oversight.

### What changed on 2026-09-12: the source encoding, and only the source encoding

The user's words: there will likely **not** be one studio standard log for the sources; each
camera's native LOG is used and **the shooters write the correct LOG for their camera into the
clip's metadata**. The cameras today are **S-Log3, C-Log3 and BM Film**, and more may be added.

**The shape of it changed twice inside the same evening and the final shape is the simplest
one.** It was first written as a Settings **mode**, Camera log or Studio standard, with DaVinci
Wide Gamut / DaVinci Intermediate as the studio standard. The user then removed the mode:
**DaVinci Wide Gamut is not a mode, it is one more input transform, and a clip encoded in it
says so in its metadata like any other clip.** So there is one mechanism, the metadata names the
encoding per clip, a turnover may mix encodings freely, and nothing has to be switched before a
scan. If a future session finds itself adding a batch-wide source encoding setting, this is the
paragraph that says it was tried and removed within the hour.

| decision | where it lives |
|---|---|
| Source encoding is named **per clip in its own metadata** | COLOR_AND_FORMAT section 1, PRD section 4 and FR-15 |
| **There is no mode.** `DaVinci Intermediate WideGamut` is one entry in the table | OQ-39, answered then dissolved; QC-038 retired |
| A turnover may **mix encodings** freely | COLOR_AND_FORMAT section 1 |
| Resolve's IDT names still do not match OCIO's, and the table is needed again | OQ-34, **reopened, then required** |
| **The CLF starts at the source encoding**, so the tool applies no input transform on a graded plate | OQ-37, **answered yes** |
| **ACEScct leaves the chain entirely** | COLOR_AND_FORMAT section 1 |
| The tool still carries **multiple input transforms, picked per shot from the metadata** | PRD FR-15, OQ-34 |
| Applied on the **aux still** and on rows with no CLF, never alongside a CLF | COLOR_AND_FORMAT section 1, QC-048 |
| What field the metadata is in, and what string goes in it | OQ-44, **new** |
| An unnamed or unresolvable encoding blocks the aux still | QC-046, QC-047, **new** |
| Whether a session's CLF really contains the conversion | OQ-46, **new, and the one open risk** |
| Whether the session should hand aux stills over already converted | OQ-45, **new** |

**Three things checked rather than assumed on 2026-09-12.** All three of today's cameras exist
in the pinned config, as `S-Log3 S-Gamut3.Cine` and three siblings, `CanonLog3 CinemaGamut D55`
and `BMDFilm WideGamut Gen5`, and each built a processor through `color.input_transform`. So
did `DaVinci Intermediate WideGamut`. **The transforms are not the problem; the names are.**

**Two traps, both silent, both written up in COLOR_AND_FORMAT section 1.** A curve name does
not choose a gamut - "S-Log3" names four color spaces - so the shooters must be asked to write
the curve *and* the gamut, ideally the Resolve input transform name verbatim. And the config
carries one variant where the camera offers several: LogC3 at EI800 only, BMD Film Gen 5 only,
Canon at Cinema Gamut only. Neither failure looks wrong on a monitor.

**What did not change**: everything downstream of the input transform. The CLF, both branches,
the LUT bake, the EXR header and every QC rule take the source encoding as a string, and
`clf.ShotColor` has carried it **per shot since M4.5.1**. That is why this is a switch and not a
fork, and why M4.6 is a small milestone rather than a rewrite of M4.5.

### The studio tracker arrived, and M4.3 was built against it

**On 2026-09-11 the user supplied the real shot tracker**, `docs/Pre Pro Shot Tracker - W1.csv`:
790 rows across 55 turnovers of a live production. **OQ-2 is answered** and the full column
mapping is in `QC_RULES.md` under the QC log structure. Three things came out of one file.

- **The tracker has 39 columns and the tool owns nine of them.** The rest is production state
  the vendor's team fills in for weeks after delivery: statuses, owners, difficulty grades,
  callout movies, requesters. So `shot_tracker.xlsx` is **additive rows in the tracker's own
  column order**, never a sheet of our own design, and never anything that could overwrite a
  column someone else maintains. PRD section 6 already said "for paste into the studio tracker";
  the sheet turns that from an intention into a specification.
- **The guessed default template was wrong in ten of its eleven columns.** Only Shot Code
  survived. Four of the columns it invented - duration, source TC in and out, version, delivery
  path - have no home in the real tracker at all, and stay in the QC log where they already are.
  Worth remembering the next time a default is written to stand in for a studio's real document.
- **Two settled things came unsettled.** OQ-19 is reopened, because the FPS column says 24 is no
  longer the only rate on current turnovers, and QC-026 is an error. OQ-41 is new: the stringout
  filename checker accepts **none** of the 55 real names, so it must not ship as a checker.

What the sheet confirmed is worth as much as what it broke. **628 of its 782 reference filenames
parse under the existing output grammar**, to the right kind, and the misses are rows that
predate the convention rather than disagreements with it. The shot code is four letters and four
digits, which is what `naming.py` already reads, whatever the column header's `ABCD123` says.

**M4.3 was then built against it the same evening**, which is the whole of what M4 had left.
Three things in it are worth not re-deriving:

- **`core/exports.py` reads no template file.** The tracker's columns were to be loaded from a
  studio template configured in Settings, which was the right shape while OQ-2 was open and
  nobody knew them. They are known now, and a template loader would be a configuration point
  standing where a fact belongs. PRD section 7's Exports settings group loses its only entry.
- **`qc.DELIVERABLE_RULES` and `DELIVERABLE_RULES_BY_KIND` exist so NA means something.** The
  Deliverables sheet is one column per QC-1xx rule, so the list has to exist whole rather than
  being inferred from whichever rules fired, and the per kind map is what stops an mp4 reading
  PASS on a rule about EXR compression it was never asked. Two tests read `qc.py`'s own source
  back, so a new rule cannot be added without a column appearing.
- **QC-053 went into `preflight`, not into the model rules**, and the existing tests are what
  caught it: it opens a file, exactly like QC-052 next to it. The first placement made the
  fixture row, the one documented as passing every default rule, emit a warning.

### M4.5.2 is built, and OQ-30 and OQ-33 are built to their defaults

`core/clf.py` reads the color session package: the final EDL as the conform, the approved
In/Out and the CDL per event, and the CLF for a row, loaded, hashed and probed. 42 tests.
Five things in it should not be re-derived.

- **The final EDL is parsed here rather than through `core/timeline.py`.** The plan said to
  reuse the otio walk and half of it does exist, but otio's CMX3600 adapter hands back the CDL
  as numbers and **drops the event id and the verbatim `*ASC_SOP` / `*ASC_SAT` lines**, which a
  delivered EXR is specified to carry. Reading a fixed format event line directly costs less
  than reconstructing what the adapter threw away. Timecode still goes through
  `frames.timecode_to_frames`, so drop-frame is refused rather than misread, and the module
  docstring says all of this so the next session does not undo it.
- **OQ-30's answer is one constant, `clf.MATCH_FIELD`.** A row matches an event on
  `FROM CLIP NAME`, compared without the extension and without case, because a case difference
  between a Resolve export and a macOS filesystem is not a disagreement about which shot this
  is. The fallback wants the reel **and** a source range inside the media's own timecode, since
  reels repeat across a turnover and timecode repeats across anything not jam synced. Nothing
  returns a nearest candidate: unmatched is None, and QC-009 is what fires.
- **OQ-33's answer is the shot code in the CLF filename**, and two CLFs naming one shot raises
  rather than choosing, because picking either is picking a grade. A CLF naming no shot at all
  is nobody's rather than an error.
- **An EDL's out timecode is the first frame after the cut and is converted on the way in.**
  `ConformEvent` ranges are inclusive like every other range in the codebase, so nothing
  downstream has to remember which convention the file used.
- **QC-039 is a probe of what the CLF does to the top of the range, not of what it is called.**
  It was a probe of what the CLF does to white until 2026-09-13, when OQ-47 closed: white is
  worth 222 out of ACEScct and 14.7 out of C-Log3, so no fixed floor can straddle the five
  encodings in play and a dark C-Log3 grade was refused. It now compares **two samples**,
  `1.0` and `LOG_NEAR_WHITE` at 0.8, and asks how far apart they come out - the slope at the
  top of the range, which is exactly what a tone map flattens and what a grade cannot move,
  because a grade scales both samples. Measured over all five encodings and grades from
  neutral to aggressively dark: a plate CLF is 1.86 to 11.3 and a CLF with the output
  transform baked in is 1.01 to 1.06, so `TONE_MAP_RATIO_FLOOR` is 1.4 and sits about a third
  from each. The test fixture bakes a real ACES output transform into a 3D LUT to make the
  failing case, which is also the only way such a CLF can exist: the output transform uses ops
  CLF cannot express, so a session that shipped one would have had to bake it exactly the same
  way.

**What is still not checkable is which fields Ben's export actually populates.** Both defaults
are built and both are pinned by tests, so one real EDL and one real CLF confirm or move one
constant each.

**The rules are still not wired.** QC-008, QC-009, QC-019, QC-039 and QC-045 all read this
module and none of them can fire until a batch knows where its color session package is. That
is a Settings value (PRD section 7, Color group) and the wiring is **M5**. What M4.5.4 added is
a caller: the planner asks a `ColorSession` for each row's `ShotColor`, and
`proingest run --color-session` supplies the session headlessly. The rules themselves report
nothing yet.

### M4.5.3 is built: the view branch bakes to a cube

`color.output_transform` and `color.view_lut` finish the view branch, 11 tests. Four things in
it should not be re-derived.

- **OQ-29's open half has a default: `color.VIEW` is `ACES 1.0 - SDR Video` on `sRGB - Display`.**
  The pinned config offers four views on that display and the other three are not candidates:
  two are a D60 simulation and an un-tone-mapped debug view, and `Raw` is no transform at all.
  A test asserts the name is in the config, so a rename in a later ACES version fails at the
  first bake rather than in a delivered mp4.
- **The cube is sampled from the processor, not baked with `ocio.Baker`.** Baker only bakes
  between color spaces a config names, so a chain with a `FileTransform` in it means a deep
  copy of the config, a synthetic color space and a round trip through ACES2065-1 to define
  it. Sampling the processor on the cube's own grid is the chain exactly as composed, and the
  file is 35937 lines of text that OCIO cannot write anyway: `GroupTransform.write` supports
  CLF and CTF only, and answers "format resolve_cube does not support writing".
- **Red varies fastest, and that is pinned from both ends.** It is the `.cube` format's
  ordering, getting it wrong swaps channels in a way that looks like a grade, and two tests
  hold it: OCIO reads the file back as the transform it was baked from, and **ffmpeg's `lut3d`
  applies it to a 16 bit ramp and lands within 0.005 of what OCIO's own processor gives.**
  That second test is the one that matters, because ffmpeg is what will actually apply it.
- **Tetrahedral is not ffmpeg's problem, it is OCIO's.** ffmpeg's `lut3d` already defaults to
  tetrahedral. `ocio.FileTransform` defaults to linear, and reading the same cube that way
  moves mid grey twice as far off; a test pins the difference, which is what `INTERPOLATION`
  exists for.
- **COLOR_AND_FORMAT section 1 was corrected, not the code.** Its chain diagram had the view
  branch "stays in ACEScct" after the CLF, which was true in the morning version where the
  grade was a CDL and the plate branch did the conversion. The CLF lands in linear ACEScg, so
  the output transform starts there, and `color.output_transform` takes `PLATE_SPACE`. The
  bounded view branch property survives the correction and now rests on the LUT's own ends:
  ffmpeg sees log in and display out, and the unbounded stretch is inside the cube where
  swscale never sees it.

### M4.5.4 is built: render and exr are on the new chain

The last color chunk, and the one that makes the other three visible in a file. 34 tests.
`render.py` now splits the way COLOR_AND_FORMAT section 1 does: `_plate_branch` builds one OCIO
processor per job and applies it to every frame on the way to an EXR, and `_view_lut` bakes the
same chain plus the ACES output transform into a `.cube` that ffmpeg applies with `lut3d`.
`exr.py` writes AP1 chromaticities, states `ACEScg`, and carries the CLF's name and sha256, the
source encoding and the CDL both ways. The fenced display referred block and
`TestSupersededDisplayEncode` are deleted. **M3's wrong reference encode is fixed**, which was
the oldest item on the open list.

Seven things in it should not be re-derived.

- **What a worker needs to know about color rides on the job, as `clf.ShotColor`.** A path, a
  color space name and the CDL: three picklable things, because a job crosses a spawn boundary
  and no `ocio` object survives one. The worker calls `ShotColor.load()` once per job to turn the
  path back into a transform, which also means **the digest in the header is taken at render
  time** and describes the file that was actually applied.
- **`plate_transform` is applied only when there is no CLF**, and `ShotColor.plate_transforms`
  is the one place that decides. Applying both converts ACEScct to ACEScg twice and delivers a
  plate about seventeen times too dark, with no error anywhere. A test holds it by writing a CLF
  that only converts and asserting mid grey still lands on 0.18.
- **An aux still is never graded, and that is a decision rather than an oversight.** The aux
  names are `colorChart`, `mirrorBall`, `greyBall` and `sizeRef`. A creative grade applied to a
  color chart destroys the only thing the chart is delivered for, and it does it invisibly. It
  still gets the input transform, so it lands in ACEScg like every other EXR. Enforced in
  `planner._aux_plan`, tested there, and now written into COLOR_AND_FORMAT section 1.
- **The cube goes in a system temp directory, not under `job.temp`.** The handoff proposed the
  job's temp area and the delivery folder is the wrong volume for it: that folder is a Google
  Drive mount (OQ-25), and a megabyte of LUT written there is a megabyte synced up and back for
  a file whose life is one encode. It is named after the deliverable so the ffmpeg command,
  which is logged verbatim, still says which shot the cube belonged to.
- **Both reference jobs of a shot bake their own cube.** Sharing one would mean a cache keyed by
  shot across worker processes; baking is 35937 samples through a processor and costs
  milliseconds.
- **`format=gbrpf32le` precedes `lut3d` in the filtergraph.** Without it ffmpeg negotiates a
  format between the decoder and `lut3d`, which is a high bit depth one today and is not
  something the delivered look should rest on.
- **An EXR header read back from the bindings empties when the file closes.** `handle.header()`
  hands back a live mapping, so an assertion on it outside its `with` block passes on nothing
  and a test that should have failed does not. Copy it with `dict(...)`. This cost twenty
  minutes and the tests that read a header now all copy.

**CI caught the one thing the dev machine could not.** Putting a `lut3d` in the encode's
filtergraph made `-shortest` stop bounding the audio: on the bundled ffmpeg 9.0.1 a
reference delivered 0.98 seconds of sound against a third of a second of picture, where
6.1.1 on this machine was still correct. The audio's length is now stated outright,
`apad,atrim=duration=<seconds>` from integer frames and the exact rational rate, so it
depends on no ffmpeg heuristic at all. **The lesson generalises**: a filter added to the
video chain changes the timing of the audio chain, and only the runner with the shipped
binary will say so.

**Two assumptions came out of it and both are recorded.** OQ-42: an EXR source is transformed as
though it were the studio standard log, which is a wrong image rather than an error for a
sequence already in ACEScg, and reading the source's own header is the way out. OQ-43: the
resize happens before the color transform rather than after it as the chain diagram draws it.
Both orders are bounded so nothing clips and the property the diagram protects holds, but log
and linear resampling ring differently on a high contrast edge. COLOR_AND_FORMAT section 1 was
corrected to say where the resize actually is.

**`proingest run --color-session <final.edl>` is how the package gets in** until Settings holds
it (PRD section 7). Without it the run produces every deliverable in ACEScg, ungraded; the CLF
is the only difference. The EDL's rate comes from the first row that has media, and a batch
carrying more than one rate prints which was used rather than choosing silently (OQ-19).

### M4.6.2 is built: the tool converts nothing ahead of a CLF

The correctness half of M4.6, built 2026-09-12 and the only chunk that changes a delivered
plate. `ShotColor.plate_transforms` returns **the CLF alone** where there is one, and where
there is none it returns one leg, source encoding to linear ACEScg. 876 tests. Four things in
it should not be re-derived.

- **The chain lost a space, not just a call.** `color.WORKING_SPACE` and
  `color.plate_transform` are gone, and `color.input_transform` now goes straight from the
  source encoding to ACEScg. They were two legs because the first landed where the grade began,
  in ACEScct; the grade begins at the source now, so there is no intermediate space to arrive
  in and no way to apply half a chain. ACEScct survived in exactly one place, as the
  placeholder value of `DEFAULT_SOURCE_ENCODING`, and M4.6.1 deleted that the same day.
- **The tests pin which transforms a chain contains, not only what it does to a pixel.** That
  is the point: before this, `plate_transforms` returned `[input_transform, clf]` and every
  numeric test still passed, because the default source encoding made the extra leg identity.
  A test that only checks pixels cannot see this bug at all. `test_the_tool_converts_nothing_ahead_of_a_clf`
  is the numeric one that can, and it works by setting the source encoding to something the
  CLF does **not** start at, which is exactly the real case.
- **The CLF fixtures still start at ACEScct and that is now arbitrary rather than wrong.** A
  real session's CLF starts at whatever its clip is encoded in, the tool applies it whole, and
  so the fixture's choice of starting space no longer means anything to the tool. It is named
  `CLF_SOURCE` in the fixtures rather than borrowed from `core/color.py`, so nothing reads a
  constant of the tool's as though it were a fact about the session.
- **QC-039's probe came out of this looking weaker than it went in, and that was OQ-47.** The
  probe fed log white through the CLF and wanted the answer above 2.0. That floor was set
  when white meant 222, which is what ACEScct white is worth; out of C-Log3 white is worth
  **14.7**, so four stops of grade answers 0.92 and the probe could not tell it from a display
  rendering's 1.0. Measured, not estimated. **Fixed on 2026-09-13** with the ratio probe below;
  it was left alone here because it is QC-039's definition rather than this chunk's chain, and
  because the failure direction was a valid grade refused rather than a bad one delivered.

### M4.6.1 is built: the source encoding is a per row fact

Built 2026-09-12, straight after M4.6.2. `ShotRow.source_encoding` holds what the clip's own
metadata names, verbatim, and it is what reaches every job. **`color.DEFAULT_SOURCE_ENCODING`
is deleted**, and so is every parameter that carried a batch-wide value down to a row:
`plan_batch`, `ColorSession.shot_color` and `proingest run --source-encoding` all lost one.
882 tests. Four things in it should not be re-derived.

- **The constant was deleted rather than given a better value.** OQ-39 named a studio standard
  on 2026-09-12 and the same evening dissolved the question: there is no batch-wide encoding to
  name. A default would have been wrong for every clip it was not guessed for, and wrong
  silently, since a plate converted from the wrong log looks like a grade decision.
- **A chain with no CLF and no encoding is refused, not passed through.** That is the one
  combination that cannot be built: nothing turns those pixels into ACEScg, and writing them
  unconverted would deliver a log frame under a header claiming ACEScg. `plate_transforms`
  raises, which is a backstop rather than the report: QC-046 and QC-047 are what stop the row,
  and they are M4.6.4.
- **A graded row does not need the string at all**, which is why the severity in QC-046 is
  scoped the way it is. The CLF is the whole chain there, so a clip that named no encoding
  still renders correctly and what it loses is one line of EXR header provenance. The header
  leaves the attribute **out** rather than writing an empty one, exactly like `proingest/clf`.
- **Nothing fills the row in yet.** The scan reads no metadata until M4.6.4, so every scanned
  row names no encoding, and `tests/test_cli.py` stamps one onto a saved batch before it runs
  it. That helper is scaffolding with a date on it: M4.6.4 deletes it.

### M4.6.3 is built: the input transform table

Built 2026-09-12. `color.INPUT_TRANSFORMS` maps what a shooter writes onto one color space in
the pinned config and `color.resolve_encoding` is the only way in. 897 tests. Four things in it
should not be re-derived.

- **The table only carries names the config does not already know.** OCIO's own lookup takes
  aliases and any casing, so `S-Log3 S-Gamut3.Cine`, `acescg` and `DaVinci Intermediate
  WideGamut` all resolve with no row at all, and what comes back is the config's own spelling
  so two clips that named one space two ways record the same provenance. Three rows exist:
  `c-log3`, `bm film` and `davinci wide gamut`, which are the names the shooters were given.
- **`S-Log3` has no row on purpose.** It names four color spaces in this config, a curve does
  not choose a gamut, and a row picking one would be picking a gamut on the shooter's behalf.
  It resolves to nothing and the error names all four.
- **The candidate list in the message is built by a substring search, and that search never
  matches.** It exists so QC-047 can say "S-Log3 names 4 color spaces here" rather than "not
  found". Resolving to any of them would be the nearest miss the table exists to refuse.
- **An unresolvable name is not an exception on the way to a job.** `clf.resolved_encoding`
  catches it and carries None, because a graded row renders correctly without it and both
  paths that build a `ShotColor`, with a session and without, need the same answer. QC-047 is
  where it is reported, and that is M4.6.4.

### New scope, 2026-09-12 (late): three things the user asked for, two now built

Asked for immediately after M5.5 landed, as a heads up rather than a change of direction.
All three are in section 5's tables and in the specs that own them.

- **The run should narrate itself above the list.** **Built the same day as M5.10**; the note
  further down says how. `docs/UI_SPEC.md` section 7.1 is the spec.
- **Every toolbar button should say what it does on hover**, concisely. **Built 2026-09-13 as
  M5.11**; the note further down says how. `docs/UI_SPEC.md` section 1 is the spec. The half
  worth building carefully was the **disabled** button, and that is what it got - plus one note
  on a button that is *enabled*, Run over a batch with no color session, which is the case that
  actually reads as broken.
- **A user guide**, and it is a milestone rather than a task: install, quickstart, then a
  section per surface of the window, with screenshots, delivered as a PDF or something that
  pastes into Google Docs. **PRD FR-17** and **M9**, five chunks in section 5. The user said
  "later", so it is scheduled after the interface it documents rather than alongside it.
  **OQ-49** is the one question in it: which of those two forms, and whether anybody but the
  editor edits the result.

**The one left is the guide, and it is partly blocked.** M9.1 waits on M7 and M9.4's shipped
images wait on the Mac session; M9.2 and the screenshot harness could be drafted today. Its
button reference should **read `ui/toolbar_help.py`** rather than restate it, which is the whole
reason that module is apart from the window.

### M5.6 is built: the pane beside the list

Built 2026-09-12. `ui/metadata.py` and `ui/metadata_pane.py` are new, `ui/shot_list.py` gains
`selected_turnover`, `ui/issues.py` gains `select_result`, and `core/settings.py` remembers
which sections are shut. 78 tests, 1344 in total. **Driven on a real three shot turnover**
with a hand written camData file: nine sections, the lens and filter reading out of the side
file, and a three row selection reporting `mixed` on the clip name and `3840x2160` on the
resolution they agree about.

- **The field list is a value, not a layout, and that is the point of the split.**
  `describe(rows, batch)` returns `Section`s of frozen `Field`s with no Qt in it. Two things
  fall out. **OQ-26 wants a review session with the AD** about which fields earn their place,
  and arguing with a list is easier than arguing with a widget. And **the pane redraws only
  when the answer moved**, because two answers can be compared exactly, which is what lets it
  be wired to every signal that might change a value without counting how often they fire.
- **Where the pane gets its updates from was the thing to decide first, and it is three
  signals.** The selection is the obvious one. A cell commit (`row_edited`) changes a value
  while the selection has not moved. And `_show_results` is now the single method that
  refreshes the Issues dock and the pane together, called from all five places that rewrite
  QC wholesale - opening a batch, a scan landing, pre-flight, and a run finishing. **The run
  timer is deliberately not one of them**: it fires five times a second and a run does not
  change what the pane says until `apply_results` has run, which `_show_results` covers.
- **A right `QDockWidget` rather than a splitter pane**, which is three of section 12's asks
  for free: it collapses to nothing, `saveState` remembers its width and whether it is
  showing, and `toggleViewAction` is the Ctrl+I the spec names. Closable but **not movable or
  floatable**: section 1 calls it a fixed width reading surface, not a second workspace.
  Which sections are shut is the one thing Qt's blob cannot hold, so it is a settings field
  storing **the titles of the shut ones** - a section a later chunk adds then arrives open.
- **Every value is one elided line, and that is structural rather than cosmetic.** A wrapping
  `QLabel` reports a one line minimum height whatever it will actually need, so a column of
  them in a scroll area gives the scroll area a minimum far too small: the sections are
  squashed to fit the viewport instead of scrolling, and one overlaps the next. That is what
  it did, and the screenshot is how it was found. One line per field makes every height
  exact, and it also stops one unbreakable 40 character value setting the pane's minimum
  width. What is given up is reading a long message here, which is why a rule ID in the pane
  clicks through to the Issues dock and why the dock carries the full text.
- **The pane never reads a file.** camData is the one field that lives on disk, so it arrives
  through a lookup the window supplies and caches per batch. The pane redraws on every arrow
  key; an uncached read would be a round trip to a Drive mount per keystroke.
- **There is a Color section and section 12.2's table did not have one.** M4.6 put the
  source encoding, its origin and the CLF path on the row after that table was written, and
  all three are exactly what the pane is for: facts about a shot with no column in the list.
  UI_SPEC 12.2 now carries the row and says when it was added.
- **A turnover header shows the Turnover section alone**, and the turnover's own results are
  fields inside it rather than a QC section beside it, so section 12.3's sentence stays
  literally true. The rows' results are not rolled up: the group header in the list already
  counts them and the Issues dock lists every one.
- **The QC section is built across the selection rather than merged field by field**, unlike
  every other section. Two rows with different problems agree on nothing, so the merge would
  reduce it to `mixed`, which is the one answer that helps nobody.
- **QC-012 now names the path the timeline claimed.** Section 12.3 says an unresolved row is
  exactly when somebody wants to see it, and **nothing stores it** once the row has no media,
  so the rule's message is the only record. Three lines in `core/scan.py`; the alternative
  was a new `ShotRow` field, which is a schema change for a string that is already written
  down somewhere.

**What M5.6 does not do.** The pane shows no deliverable: section 12.4 keeps that boundary
and the Deliverables tab in the bottom dock is where an output file belongs. Nothing about
a Drive placeholder that has not downloaded yet, which section 12.3 asks for and which
depends on a scan behaviour nothing has needed yet. And **the field list is a default, not an
answer**: OQ-26 is still open and wants the review session `docs/MAC_SESSION.md` now has a
line for.

### M5.10 is built: the run says what it is doing

Built 2026-09-12, out of order and ahead of M5.6, because it finishes the thing the user
had just watched being built. `ui/run_strip.py` is new, `RunProgress` gains `activity`,
and the window narrates the steps either side of the pool. 17 tests, 1266 in total.
**Driven end to end on a real two shot turnover through the real pool**: 14 deliverables,
the line naming each step in order, and the banner taking the strip when it finished.

- **The strip is one band with three states and the empty one is the widget hidden.**
  A `QStackedWidget` would have been the obvious way and it is the wrong one: it takes the
  tallest page's height whichever page is showing, so a window that has never run a batch
  would carry an empty band above the list forever. Toggling two children and the widget
  itself gives the height back, and `RunStrip.state` is the one place the "only ever one
  of them" invariant is asserted.
- **The line names the longest running job, not the newest message.** `_states` is in the
  order jobs first reported, so the first one still running is the oldest one still
  running, and it holds still until it finishes. Following the newest message instead is a
  line that changes several times a second with four workers, which is a flicker rather
  than a sentence. This is the one decision in the chunk that is not obvious from the
  spec.
- **Four steps come from the window rather than from a worker**, because they happen on
  the UI thread with nothing else running: checking the batch, planning it, applying what
  came back, and writing the two spreadsheets. Those are exactly the moments the window
  looks frozen, so they are the ones most worth naming.
- **`RunStrip.say` repaints immediately**, which is not decoration. Two of those four
  steps block the UI thread for as long as they take, so a label that waited for the next
  trip round the event loop would appear **after** the step it announces had finished. The
  repaint is guarded on the text having changed, so the five draws a second a run does
  cost nothing.
- **All four surfaces read one `RunProgress` and are drawn by the one 200 ms timer.**
  That was the thing section 7.1 said would decide the shape and it turned out to cost
  nothing, because M5.5 had already put the arithmetic in one Qt-free object.
- **There is no "Verifying" step and the spec now says why.** Post-render QC runs inside
  the worker between the rename and the record coming back and the pool publishes nothing
  for it, so the line says "Rendering" through it. Saying otherwise means a new
  `render.ProgressState` and a publish inside `render_job`, which is a core change for a
  wait nobody has measured. UI_SPEC 7.1 carries the note.
- **The banner's link was unreadable and this chunk fixed it.** It rendered in Qt's own
  `#0000ff` on the `#1b1e23` band. A stylesheet cannot select an anchor inside a `QLabel`,
  and the palette's `Link` role that could is overridden by the application stylesheet
  this window sets, so the color is written into the anchor by `banner_text` from
  `run_strip.LINK_COLOR`. A test pins it. It is M5.5's bug, fixed here because it is in
  the widget this chunk took ownership of.

**What M5.10 does not do.** The bar reports the same frame-counted percentage the status
bar does, so a run made only of copies falls back to counting jobs exactly as section 7's
numbers do. The line says nothing between the last job finishing and `_run_finished`
running, which is a gap of milliseconds. And a run started from the CLI narrates nothing,
because this is a window and `proingest run` has its own reporter.

### M5.5 is built: the run reaches the window

Built 2026-09-12. `ui/runner.py` is new, the window gains Run, Stop, the status bar line, the
exports and the banner, and the Progress column finally has a bar in it. 50 tests, 1249 in
total. **Driven end to end on a real two shot turnover before it was committed**: ten
deliverables, both spreadsheets, the banner naming `_reports`, and every row at 5/5.

- **The pool goes on a `QThread` and nothing else changed about it.** `render.execute`
  already takes an `on_progress` callable and a `multiprocessing.Event`, and it already
  calls back in the calling process rather than in a worker, so this chunk is wiring and
  not a mechanism. The shape is `ui/scanner.py`'s, deliberately: a worker `QObject` moved
  onto a thread that lives only as long as the work. **The jobs cross and the batch does
  not**, which is the same rule the scan obeys and is easy here because a `DeliverableJob`
  is self contained already: it crosses a process boundary every run.
- **Progress arrives on a third thread and that is fine.** `execute` drains its queue on a
  plain Python thread, so `on_progress` runs there; the receiver lives on the UI thread, so
  Qt queues the signal and the message arrives where it can be drawn. Nothing shares state
  across the boundary: `Progress` is frozen, and it is the only thing that crosses.
- **Nothing repaints per message.** A hundred shot run emits a message per frame per worker,
  and Qt coalesces none of it. The messages are folded into `RunProgress` and a 200 ms timer
  draws the status bar and the rows, which is one mechanism for both and is why the message
  rate cannot become a frame rate problem. `RunProgress` has no Qt in it, so the percentage,
  the throughput and the ETA are testable against a fake clock.
- **The percentage is counted in frames and the row bars in deliverables.** Jobs are wildly
  uneven - a 240 frame plate and a camData copy are one job each - so a job counter jumps.
  A run made only of copies has no frames at all and falls back to counting jobs. Within one
  row the four deliverables count equally, because that bar is 90 pixels wide and answers
  "is this row moving" rather than how many frames a reference has beside a plate.
- **Rendering is a state only a live run can report.** `row_state` reads the deliverables'
  statuses and `render.apply_results` does not write those back until the run ends, so a row
  in flight would otherwise look untouched for the whole run. `ShotListModel.state_for` is
  `row_state` plus what the run knows, and **skipped still wins**: it is the one state the
  editor chose rather than the tool.
- **A live run outranks the recorded status in the Progress cell too**, for the same reason,
  and a deliverable this run never planned keeps whatever a previous run wrote on it.
- **The run writes the two spreadsheets and the banner says where.** UI_SPEC section 7's
  banner names them, PRD section 7 puts them at the end of a delivery, and doing it here is
  what makes the sentence true. A batch whose rows have no shot code has no show to file them
  under, which `exports.report_paths` refuses; the banner then says nothing was written
  rather than naming a folder that does not exist.
- **A stopped run says "Run stopped" rather than calling itself complete.** The spec gives
  the wording for a finished batch only, and the counts alone would read as a batch that
  finished with most of it skipped.
- **`Runner.shutdown` quits the thread before it waits, and that was a real bug.**
  The thread normally ends when `_collect` runs - on the UI thread, which is the thread
  `shutdown` is about to block. Waiting without quitting first was a deadlock that lasted
  until the 120 second timeout, which a test caught by taking exactly that long.

**What M5.5 does not do, and where each lands.** The run carried **no color session**, so
every row planned ungraded exactly as the CLI did without `--color-session`. **M5.7.1 changed
that**: the session is ingested onto the rows and a turnover with none is held back by QC-008,
so a run is graded or it does not happen. The concurrency is `render.DEFAULT_WORKERS` until Settings can set it (FR-12).
The rendering dot is the accent color but **is not animated**, which section 3 asks for and
which wants a repaint timer of its own. Pre-flight and planning run on the UI thread, which
is the one thing in this chunk worth measuring on a real turnover (section 9). And the
toolbar's **Export button is still disabled**: the run writes both spreadsheets, so what that
button is for is writing them again without rendering, which no chunk in section 5 owns. It
is a handful of lines against `_write_reports`, and it wants asking for before it is built.

### M5.3 is built: the list can be typed into

Built 2026-09-12. `ui/shot_model.py` gains `flags`, `setData`, `parse_frame` and
`set_skipped`, `ui/shot_list.py` the cell editor, Tab and the skip prompt, and
`ui/autosave.py` is new. 64 tests, 1125 in total. Section 5's grammar, section 4's Tab and
Ctrl+K, and the save that follows a commit. Six things in it should not be re-derived.

- **A commit re-runs the row's rules and nothing else, and that was the question to
  settle first.** `qc.apply_row_rules` is per row and cheap, which is what UI_SPEC
  section 5 asks for. The only batch level input the row rules take is the clip name
  counts QC-011 needs, and **no editable cell can change them**: `clip_name` is the name
  the turnover arrived with, and the four editable cells are Shot, In, Out and Notes. So
  a batch wide re-run on every keystroke would recompute the same answers. The rule
  settings and the counts are cached at `set_batch` rather than rebuilt per commit.
- **A range the media cannot satisfy is stored and then reported, never refused.**
  QC-031 and QC-032 already say it, they say it about the row, and an editor typing Out
  before In on the way to a valid range would otherwise be stopped halfway. The cell
  refuses only what it cannot parse at all, and that refusal leaves no trace: a QC result
  about a value that was never committed would outlive the typing that caused it.
- **The editor opens on the shot code, never on the clip name the cell falls back to.**
  A row with no identity shows its clip name in the Shot column, and an editor prefilled
  with it commits the clip name as an override the moment somebody presses Enter. Every
  other editable cell opens on exactly what it displays, In and Out included, so what is
  typed is read against what was shown.
- **`QTreeView` ships with tab key navigation off and `QTableView` ships with it on.**
  With it off, Tab moved focus out of the list entirely unless a cell editor happened to
  be open, and `moveCursor` - where the walk across the four editable columns lives - was
  never asked. **Found by driving a real window, not by a test**, which is the second
  time that has paid for itself in two chunks. One line turns it on and one test pins it.
- **Qt commits an editor on a queued connection, not when the key is pressed.**
  `QAbstractItemDelegate` posts `_q_commitDataAndCloseEditor` so the editor can validate
  first, so the row still holds its old value for the rest of that event loop turn.
  Nothing in the suite is affected, because the tests commit through `setData` the way
  the delegate does; it is written down because a test that sends Return and asserts
  immediately would fail for a reason that has nothing to do with the code.
- **Autosave is debounced, and a batch with no file keeps its edits pending.** Tabbing
  along a row is four commits in a second and a batch file is the whole batch serialized,
  so the write happens 1.5 seconds after the last one. New, Open and Save are M5.4, so
  until one of them names a file there is nowhere to write: the pending state is kept
  rather than dropped, the first `watch` with a path writes it, and closing the window
  flushes. A write that fails is logged and stays pending, because the batch can be on the
  same network mount as everything else and a mount that blinked is not a reason to lose
  an edit.

**The prompt is the view's and the facts are the model's.** Ctrl+K asks for a reason
through `QInputDialog` in `ui/shot_list.py`, because a dialog cannot live in a model, and
`ask_skip_reason` is its own method so a test can answer it: an offscreen modal is a hung
suite rather than a failed assertion. Un-skipping keeps the reason, so a row toggled off
and on is not a second interrogation about a decision already explained.

### M5.2 is built: the list shows a batch

Built 2026-09-12. `ui/shot_model.py`, `ui/shot_list.py` and `ui/batch_bar.py`, 86 tests.
UI_SPEC section 2's columns over a two level tree, section 3's dot and tints, the three state
In/Out display and the search box. **Read only**: editing is M5.3, so nothing here writes to a
row and nothing here can disagree with the rules about what a row now says. Seven things in it
should not be re-derived.

- **Record timecode needed a fact the batch was not keeping.** `ShotRow.record_in` is measured
  from the timeline's own zero, and an edit that starts at `01:00:00:00` is the normal case, so
  a row shown without the timeline's start reads an hour early. `Turnover.timeline_start` is
  new, additive, and filled by the scan from `Timeline.global_start`, which was already parsed
  and then thrown away. A batch saved before it reads back zero, which is what a timeline
  starting at zero would say anyway.
- **`ShotRow.edit_context` is core's, and there is one of it.** The list renders a frame as
  timecode through it and M5.3's typed edit will read a timecode back through the same object.
  Two of them is how a display and its editor come to disagree about which frame an hour is.
  Its **record anchor is the clip's record start paired with the snapshot's In**, which does
  not move when the editor trims: that is what keeps the mapping linear instead of sliding
  with every edit.
- **What a cell says and what color it is are both the model's answers.** A delegate that had
  to work either out would be reading the model twice, and a stylesheet cannot see a model at
  all, which is why the dot and the tints are painted from `shot_model.py` against the palette
  `theme.qss` states at its top.
- **`RowState` is an ordered enum and the order is the precedence.** A row is often several
  states at once: skipped beats everything because the editor chose it, a render that is still
  happening beats one that failed, and a failure beats the rules that were checked before it.
  `turnover_state` is the same order applied to a group, including the turnover's own rules,
  since QC-001 and QC-002 leave it with no rows to carry the color.
- **The two line cell is one delegate on every column, not on In and Out alone.** The row has
  to be tall enough for two lines whatever the cell holds, and a delegate that only some
  columns used would leave the rest centred against a different height.
- **The status dot is drawn once per state and cached.** Fifteen columns of a hundred shot list
  repaint often; a pixmap per cell is a pixmap per repaint. A test compares `cacheKey`, because
  Qt hands back a new Python wrapper each time and identity would pass for the wrong reason.
- **The frozen left columns are deliberately not here. They are M5.9**, built last for the
  reason section 5 gave: QTreeView has no such feature, and the overlaid second view has to
  keep working through editing, filtering and selection, which were the next two chunks.

**One thing is a stand-in.** Section 2 wants icons in the Audio and Side files columns and the
tool ships no icon set at all, toolbar included. The columns carry the count and the names
instead, which is honest and searchable, and the icons can replace them whenever there are any.

### M5.1 is built: the window, and the harness that lets a window be tested at all

Built 2026-09-12, the first chunk of M5. `ui/app.py`, `ui/main_window.py`, `ui/theme.qss`,
`ui/paths.py` and `core/settings.py`, 41 tests. There is no model in it: what it builds is
UI_SPEC section 1's frame, the menu bar with its three macOS roles, the toolbar in its three
groups, the bottom dock's three tabs, the status bar and section 10's empty state. Six things
in it should not be re-derived.

- **Qt tests run on the `offscreen` platform, and that is what makes the UI testable in CI
  at all.** `tests/conftest.py` has one session scoped `qt_app` fixture, because Qt allows one
  `QApplication` per process. Neither runner has a display, so the alternative was a suite that
  only runs on a developer's desktop. The Linux job gained `libegl1`, `libxkbcommon0` and
  `libdbus-1-3`: the offscreen **plugin** still has to load even though it draws nothing, and
  those are what the PySide6 wheel links against. glib is deliberately not named, because its
  package was renamed in the 64 bit `time_t` transition and either spelling breaks on the
  other Ubuntu.
- **`main([])` used to print help and now launches the app, which hung the suite rather than
  failing it.** `tests/test_cli.py` called it, the call entered Qt's event loop, and the run
  never came back. The test now stubs `ui.app.run` and asserts the launch; `--help` keeps its
  own test. **Nothing in the suite may ever call the real one.**
- **Where the settings file lives is `ui/paths.py`'s answer, never core's.** UI_SPEC section 11
  says to ask `QStandardPaths`; core imports no Qt, so a core copy would be a second
  implementation of one path that could not check Qt's. So `core/settings.py` takes a path in
  every function and guesses nothing, and a test points a window at a temporary file.
- **A settings file is disposable in a way a batch file is not.** Unreadable is logged and
  replaced with defaults rather than raised, because refusing to launch over a preferences file
  is a worse failure than losing a window position. Keys a newer version wrote are kept on save,
  so a downgrade is not destructive. Written atomically, the same rule as a deliverable.
- **Every action exists from the first chunk and the ones with nothing behind them are
  disabled.** A toolbar that grows buttons chunk by chunk hides the shape of the tool from
  whoever is reviewing it, and a disabled button cannot be mistaken for a feature that does
  nothing. Each is enabled by the chunk in section 5's table that wires it.
- **Qt is imported inside `_launch_ui`, not at the top of `__main__.py`.** Every subcommand
  runs headless and importing PySide6 to print a scan table would cost the import for nothing.
- **The organisation name is left unset, and that is a fix rather than an omission.** Qt
  appends the organisation **and** the application to `AppDataLocation`, so setting both put
  the settings file in `Application Support/ProIngest/ProIngest`, one level deeper than
  PACKAGING.md specifies. Found by launching the thing with a real event loop rather than by a
  test, which is the argument for doing that once per UI chunk: nothing would have noticed
  until somebody went looking for the file on a Mac. Two tests now pin the depth.

### M4.6.5 is built: the encoding is recorded where it can be read back

Built 2026-09-12, the last chunk of M4.6 and the only one that touches no pixel. 934 tests.
`ShotRow.source_encoding_origin` is set wherever the encoding is, rides to the worker on
`clf.ShotColor`, and comes out as `proingest/source_encoding_origin` in the EXR header; the QC
log's Shots sheet gains a Source encoding column beside the CLF one. Three things in it should
not be re-derived.

- **The two places record two different strings, on purpose.** The header names the **resolved
  color space**, because that is what the pixels went through. The QC log names **what the
  clip's metadata said, verbatim**, because that column is read when QC-046 or QC-047 fires and
  what has to be corrected is the string somebody typed. Neither is derivable from the other:
  four names resolve to `S-Log3 S-Gamut3.Cine` and one resolves to nothing.
- **The origin's values are the two carriers the scan reads**, `clip metadata` and
  `container tag`, as `models.SourceEncodingOrigin`. COLOR_AND_FORMAT specified the pair as
  "the clip's metadata or a per row override" while no override existed and the second carrier
  did; **the doc was corrected rather than the code**. An override, if the tool is ever given
  one, is a third value rather than a second mechanism, and `UI_SPEC.md` asks for none.
- **An origin is written only beside an encoding.** A row whose name resolved to nothing still
  carries its origin through the planner, since that is exactly the case someone has to trace,
  but the header states no source for a name it does not state. The QC log carries the
  unresolvable name itself, which is the whole of what QC-047 needs.

### M4.6.4 is built: the encoding is read off the clip

Built 2026-09-12. The scan reads one named metadata field into `ShotRow.source_encoding`, and
QC-046, QC-047 and QC-048 report what it found. 924 tests. Five things in it should not be
re-derived.

- **OQ-44's field is built to a default and the default is a guess with a reason.**
  `scan.SOURCE_ENCODING_KEY` is `Input Color Space`, which is Resolve's own Media Pool column
  for the input transform, so it is the field most likely to be filled in already rather than a
  new one somebody has to remember. It is a `ScanSettings` value, so the answer to OQ-44 is one
  string and no code.
- **The clip's metadata first, the container's tags second.** The timeline is where a person
  filled the field in; a tag is the same string travelling inside the file, and it comes second
  because a consolidated media file can outlive the session that wrote it. This is not the
  color tag COLOR_AND_FORMAT section 2 says to override: that is what a container writes
  because it must write something, and this is a named field somebody typed.
- **The metadata walk is by field name, not by path.** Resolve nests what it exports under a
  vendor key or two and which one is not knowable here, so `timeline.flatten_metadata` collects
  every string leaf keyed by its own name, outermost spelling winning. The fixture nests the
  field to keep that honest.
- **The row stores what was written, not what it resolves to.** QC-047's whole job is to quote
  a shooter's typing back at whoever briefs them, and the resolution happens at plan time where
  a failure is catchable. The EXR header still names the resolved color space, because that is
  what the pixels went through.
- **QC-048 is in the pre-flight and QC-046 and QC-047 are in the row rules.** A row's chain
  depends on the CLF the planner resolved, so it is a fact about the run about to happen; a
  missing encoding is a fact about the batch as scanned and wants to appear the moment an
  editor looks at the list.

**One seam is left open on purpose.** QC-046 and QC-047 are errors on an **aux still** and
lesser elsewhere, which is what `QC_RULES.md` specifies. A row with no CLF *and* no encoding
also has nothing to render through, and it is not an error here, because at scan time no row
has a CLF yet and the rule would fire on every row of every batch. What catches it instead is
`ShotColor.plate_transforms` refusing the chain, which comes back as QC-100 with the reason and
nothing written. **When M5 wires the color session into Settings**, the rules will be able to
tell "no session yet" from "this session had no grade for this row", and that is the moment to
decide whether QC-046's error widens.

### M5.7.1 is built: the color session reaches the model

**This is the chunk that makes a run from the window a real delivery**, and it changed
what a run does rather than adding a page. Before it, Run planned every row ungraded and
wrote it. Now a turnover with no color session is **held back**, and what the session
said lives on the rows rather than in a `ColorSession` a run has to be handed.

**Five things settled here that should not be re-derived.**

- **The session is ingested, not carried.** `clf.ingest(turnover, rows, session)` writes
  the approved In/Out, the CDL and the CLF path onto the rows and the EDL's location onto
  the turnover, and **nothing reads the package again**. `plan_batch` lost its `session`
  parameter and `ColorSession.shot_color` is gone; `clf.shot_color(row)` is the one place
  a row becomes a chain. The payoff is that a batch reopened after the package has been
  archived plans the same grade, and that the CLI and the window take the same path:
  `--color-session` ingests into every turnover and then plans.
- **The session is recorded per turnover, on the batch** (`Turnover.color_session_edl`),
  which is **OQ-50** and the one place three documents disagreed. PRD FR-12 put the
  location in Settings, PRD section 6 step 4 makes ingest a step in the user flow, and
  QC-008 is turnover scope and says one turnover can wait on color while another
  renders, which a per-user Settings path cannot express. Built to the superset: with one
  turnover it behaves exactly like a batch wide value. The PRD now says so.
- **The approved cut overwrites a trim already made, and the ingest says which rows lost
  one** (`IngestReport.overwritten`, PRD section 6 step 4). QC-045 then fires on the
  one-off trim made *after* an ingest, which is the supported thing FR-5 keeps In/Out
  editing for. That is why `ShotRow.approved` is a third range beside `snapshot` and
  `current` rather than a flag: the three answer what the turnover delivered, what will be
  rendered, and what the AD signed off.
- **QC-008 holds back a turnover rather than stopping the batch.** FR-6's rule is that a
  batch scope error stops a run and a row scope one does not, and turnover scope sat
  between the two with nothing implementing it. `qc.blocked_turnovers` is that, read after
  pre-flight and passed to `plan_batch` as `skip_turnovers`, so planning has one authority
  rather than reading a QC list it cannot see being set. **The CLI now pre-flights before
  it plans**, which the window already did; nothing in pre-flight reads the plan.
- **QC-008 does not check the package's own files and QC-009 does.** An archived EDL costs
  a re-ingest, not a render, because what it said is on the rows. The one file a render
  still needs is the CLF, and that is per row, which is where QC-009 already lives.

**The cost worth knowing about**: a run with no color session now writes **nothing**.
That is COLOR_AND_FORMAT section 1 as specified ("Rendering waits"), and it invalidated
six CLI tests that had been asserting the ungraded run. They now assert the refusal, and
`tests/fixtures/color.make_session` and `batches.ingested` are how a test that is about
something else gets past it.

`CDL` moved from `core/clf.py` to `core/models.py`, because a row carries one now and it
has to survive a save.

### M5.7.2 is built: the Settings page

Four of the six sections were live at this chunk and two were listed and disabled, which is
M5.1's rule for the toolbar applied to a page. **Advanced went live in M5.8.3**, leaving
Output as the only one still waiting. **Five things settled here.**

- **The page is a value and a drawing of it**, `ui/settings_form.py` and
  `ui/settings_dialog.py`, the same split `ui/metadata.py` and its pane use and for the
  same reason: which settings a tool should have is argued about, and an argument is
  easier against a list than against a layout. It also makes the page's contents
  assertable without a window.
- **The thresholds live in two places on purpose.** `AppSettings.rules` is the defaults a
  **new** batch starts from, and the batch takes its own copy at creation, which is
  UI_SPEC section 13's argument for the two roots: what a delivery was checked against is
  a record of that work. Apply writes both when a batch is open, and re-runs the rules.
- **Settings opens with no batch**, and it is the only toolbar action that does not wait
  for one, because it is where a new batch's defaults come from.
- **A field is on the page only if something reads it**, with one stated exception in the
  module docstring. That is what disabled Output and Advanced: reference quality and the
  EXR compression level are applied **inside a worker**, so a setting has to travel on the
  `DeliverableJob` rather than be read from the page, and that is a chunk rather than a
  field. The ffmpeg path override and the log level landed with M5.8.3, which is what gave
  logging somewhere to be configured from; **Advanced is live and Output is not**.
- **The Color section is mostly read only**, and the three read-only lines are read from
  `core/color.py` rather than copied, so a config bump cannot leave the page describing a
  library that has moved. The input transform **overrides** FR-12 asks for are not built:
  an override has to reach a spawned worker, so it travels on a job like everything else,
  and half-building that on a correctness critical path is worse than not building it.

**Two wrong rule IDs were in the help text and no test could have caught them.** They
named QC-032 for a short shot and QC-033 for a long one, where the rules are QC-033 and
QC-034. Found by grabbing the page offscreen and reading it. A test now pins that every ID
a help line names is a live rule rather than a retired one, which catches a typo and a
retirement and **cannot** catch this: naming the wrong live rule is prose being wrong, and
asserting it would mean writing the mapping out twice.

### M5.7.3 is built: the window ingests a session

**The chunk that closed the gap M5.7.1 opened.** The checks refused to render a turnover
with no color session and the window had no way to tell them there was one: a batch
ingested from the CLI and reopened in the window ran correctly, but a person working only
in the window could not deliver. `Ingest Color Session` is a toolbar action beside Scan,
the editor points at the final EDL, and `clf.load_session` then `clf.ingest` do the work
the CLI already did. 19 tests.

**Five things settled here.**

- **One turnover at a time, and the selection is asked before the editor is.** A batch of
  one turnover never asks, a selected group header says which, and so does a selection of
  rows that are all in the same one; a selection spanning two says nothing and a list
  dialog asks. Turnovers with no rows are not offered, because an ingest writes onto rows.
- **The rate is checked before the chooser opens, not after it.** The EDL's timecode is
  read at one rate and a turnover can carry more than one (OQ-19), so the first row with
  media decides and the report says so when there was a choice. A turnover whose rows have
  no media has no rate at all, and being told that after picking a file is being told it
  one dialog too late.
- **The wording lives on `IngestReport`.** `counts` and `notices()` are the phrase and the
  three labelled lists, and both the CLI's print and the window's report read them, so the
  editor comparing a headless run against the window is comparing the same sentences. That
  is the whole of what `core/clf.py` gained; nothing else moved.
- **The report is a modal, and UI_SPEC section 1's rule was amended rather than bent.**
  Section 1 keeps modals out of review; this is the answer to a file dialog the editor just
  opened, and every list in it is something to act on now. `docs/MAC_SESSION.md` asks
  whether a long list of unmatched rows wants somewhere it can be read twice.
- **The rules re-run afterwards because the ingest moves In and Out.** A fixture row
  arriving trimmed 8-231 and conformed to a four frame event fires QC-033 on the spot,
  which is the check reading the cut that is now in force. QC-008 and QC-009 are pre-flight
  and clear at the next Run, which is where they are meant to be read.

**The chooser opens at `AppSettings.color_session_folder` and writes it back.** Where a
turnover was graded from is on the turnover (OQ-50); this is only where the dialog starts,
which is why it is a per user setting and not part of the batch.

**One thing to look at on a Mac and it is cosmetic.** `Ingest Color Session` is two and a
half times the width of every other toolbar button, so a once-per-turnover action sits wider
than Run. The alternative is `Ingest` with the full name in the tooltip M5.11 will add, and
the argument against it is that this is a tool called ProIngest whose log is
`qc_ingest_log.xlsx`: `Ingest` alone can be read as the whole job. Judged in front of the
real window, not from a screenshot.

### M5.8.1 is built: every ffmpeg command line is now actually logged

**The requirement was false, not merely unconfigured.** FR-13 asks for every ffmpeg command
line in the log, and `core/ffmpeg.py` has logged each one at INFO since M1. But a render runs
in a process started by the spawn context, which is a fresh interpreter whose root logger has
**no handlers at all**: `logging.lastResort` prints WARNING and above to stderr and silently
drops everything below it. So every command line a *render* ran - which is all of the ones
worth reproducing - went nowhere. `core/logsetup.py` is the fix and it is where the three
decisions live.

- **The worker sends records; the parent handles them.** A `QueueHandler` in the worker, a
  `QueueListener` in the parent, which is the logging cookbook's own answer and the only one
  that keeps **one process** writing the file: a `TimedRotatingFileHandler` renames the file it
  is holding open, so two processes rotating one path is how a day's log is lost. The queue and
  its listener belong to `execute`, not to the process, because nothing outside a render has a
  worker to hear from, and that means the **CLI got the same fix for free**: `proingest run -v`
  now prints the commands its workers ran, which is what `-v`'s help has always claimed.
- **The parent's level travels to the worker** at process creation, so a quiet parent is not
  sent a record per frame to throw away. The consequence is that a level changed mid-run does
  not reach the pool; that is the right trade and it is why `set_level` exists for the window's
  own logging rather than for a run's.
- **The shot is stamped on the handler, not on the logger.** `record.shot` is what M5.8.2's
  "filter by row" will read, and a record does not know: `ffmpeg.run` holds a command line and
  nothing else. A **logger**'s filters run only for records logged through that logger, and
  every record worth stamping is made by `proingest.core.ffmpeg` and merely propagates to the
  root - so a filter on the root logger would have stamped nothing. On the handler it runs for
  everything the handler is given.

**Two smaller things that would otherwise be rediscovered.**

- **`configure` removes only its own handlers.** A test runner's handler is somebody else's,
  and closing it is how a suite loses its captured output halfway through. It stands in for
  `logging.basicConfig`, which does nothing at all when handlers already exist and is therefore
  the reason a log level cannot be applied twice.
- **The rotated file's name and the pruning are one decision.** PACKAGING.md names
  `proingest-YYYYMMDD.log`, which needs a `namer`; `getFilesToDelete` finds old files by
  searching their names for the handler's own date pattern, which is `%Y-%m-%d` and matches
  nothing in a name with no dashes. That fails **silently** - rotation keeps working and the
  folder grows forever - so `suffix` and `extMatch` are set together and a test drops twenty
  dated files in a folder and asserts the oldest six are found. PACKAGING.md was corrected to
  say that the live file is `proingest.log` and only a rotated one is dated.

**Where the folder is, and the one platform branch.** macOS keeps logs in
`~/Library/Logs/ProIngest` and `QStandardPaths` models no log location to ask for, so
`ui/paths.log_dir()` derives it from the generic data location's parent rather than writing a
`~` into the source, and answers `logs` beside `settings.json` everywhere else. Both halves are
tested, because neither runner exercises both.

### M5.8.2 is built: the Log tab

The second of the bottom dock's three tabs, present and empty since M5.1, now a table of
time, level, shot and message over a filter bar. UI_SPEC section 6.1 is the spec, written
with it. **Four things settled.**

- **A `logging.Handler` cannot touch a widget**, so the module is two halves: `LogBuffer` is a
  plain locked ring buffer that any thread may append to, and the view drains it on a 250 ms
  timer. Records genuinely arrive on three threads - a run's command lines on
  `logsetup`'s listener thread, the scan's on its own `QThread`, everything else on the UI
  thread. A queued signal per record would also have worked and is what was rejected: a run
  emits a record per ffmpeg call, and `ui/runner.py` already folds progress for exactly that
  reason.
- **A record is turned into a `Line` the moment it arrives**, on whichever thread made it. A
  `LogRecord` holds `args` and an `exc_info` that can be any live object, and five thousand of
  them is a panel keeping a whole run's memory alive.
- **The bound is the table, not the filter.** A hidden line still ages out, so no filter can be
  the thing that makes the window grow. The complete record is the file; the panel is its tail.
- **"Selected row only" unticks itself when the selection goes.** The alternative is a box that
  is ticked while filtering nothing, which is a control saying something untrue about the table.
  It is unavailable for a selection spanning two shots for the same reason.

**One Qt trap that cost a test run and would have shipped silently**: `setHidden` on a
`QTreeWidgetItem` that has not been added to a tree yet does nothing. Filtering was applied
before `addTopLevelItem`, so every line arriving while a filter was on came in visible. It
looks like a filter that ignores new lines and nothing about it raises.

### `ProIngest.command`, and everything about handing a build to somebody else

**The launcher.** A bash script at the repo root, double-clicked in Finder. It `cd`s to its own
folder, because **Finder starts a double-clicked script in the home folder**; it `uv sync`s and
fetches ffmpeg if either is missing; and it **holds a failure on screen** with a keypress,
because Terminal closes on exit and takes the error with it. A missing `uv` is a message with
the install line in it rather than a `curl | sh` it decided to run.

**What it is not.** It does not replace the app for the editor. It still wants `uv` and a
network on its first run, so on a machine with nothing installed it is *more* setup, not less.
The thing that runs with nothing installed is `dist/ProIngest.app`, and the half hour this
question cost was spent establishing that **an `.app` is a folder** - so "a folder that runs
without installing anything" is the packaged build rather than a third thing to make.

### Getting a build to the editor: what is actually known

None of this is code and all of it was learned the expensive way on 2026-09-16. It is here
because the alternative is learning it again.

- **Quarantine is applied by the receiving application, not by the file's history.** So the
  route a dmg took before it reached the editor's Mac is irrelevant - relaying it through
  Windows or Drive changes nothing about what their browser does when they download it.
- **`gh` and `curl` do not set it. Browsers and AirDrop do.** `scp`, `rsync`, a USB stick and a
  mounted share do not. This is why `gh run download` is the clean way to pull a CI build.
- **A CI artifact needs a logged-in GitHub account even though this repository is public.**
  That rules artifacts out as a handover channel for anybody who is not a developer, which was
  the assumption being made when this came up.
- **Artifacts expire.** The dmg from run 35144687967 dies on 2026-12-15. A handed-over dmg
  keeps working; the link does not.
- **A `.zip` drops symlinks and the executable bit.** That destroys an `.app` and makes
  `ProIngest.command` unrunnable, and the failure reads as a broken build rather than a broken
  transfer. `.dmg`, `.tar.gz`, `scp`, `rsync` and USB all survive. **A dmg *inside* a zip is
  safe**, because the dmg is one opaque file with nothing for zip to damage - which is the
  distinction that matters when somebody puts a build on Drive. CI uploads the dmg rather than
  the app for exactly this reason and says so in a comment in `ci.yml`.
- **The dialog the editor sees says the app is *damaged* and offers to move it to the Trash,
  and that is the default button.** Somebody following it deletes the build and reports that it
  arrived broken. Any instructions sent with a build have to say **Cancel** in bold before they
  say anything else. `docs/guide/install.md` describes the refusal but was written for somebody
  handed a bare dmg: it does not mention a zip and it does not warn about that button. Worth
  fixing when M9.5 settles (OQ-49).
- **`xattr -dr com.apple.quarantine /Applications/ProIngest.app` prints nothing on success**,
  which a non-technical reader will take for failure unless told.
- **None of this goes away until OQ-9.** A Developer ID and notarization is the only answer that
  makes every route work, and it is still a spend decision rather than a task.

### `build/mac_build.sh`: the Mac clone is one command

**What it is.** A bash script that runs `docs/MAC_SETUP.md` sections 2 to 6 in order and stops
at the first failure. `uv sync --frozen --extra dev --python 3.12`, then
`fetch_ffmpeg.py --verify` and a fetch only if that says no, then the `PATH` export and
`ffmpeg -version` to prove the binary execs, then `ruff check`, `ruff format --check`, `mypy`
and `pytest`, then `build/build.py` and `build/smoke_test.py` against
`dist/ProIngest.app/Contents/MacOS/ProIngest`. It ends by printing where the app and the dmg
are and what the Gatekeeper situation is.

**Three decisions in it.**

- **`--frozen`**, which `MAC_SETUP.md` section 2 does not use and CI does. On a build machine
  the loud failure is the right one: without it, a `pyproject.toml` that has moved ahead of
  `uv.lock` silently resolves a dependency set nothing has proved green.
- **It execs `ffmpeg -version` rather than trusting the verify.** The sha256 says the bytes are
  the pinned build; it does not say this machine can run them. An Intel Mac and a quarantined
  binary both fail here with their own error instead of as a hundred skipped media tests.
- **It does not run `build/screenshots.py`.** That writes files into `docs/guide/images/` for a
  person to look at and commit, which is a Mac-session task and not a build step. The script's
  closing lines point at it rather than doing it.

**It installs nothing behind your back.** A missing `uv` is an error with the one-line
installer in it, not a `curl | sh` the script decided to run.

**What cannot be checked from here.** All of it, in the sense that matters: every line is a
line CI runs and the document already carried, but the wrapper around them has only ever been
parsed on this machine. `tests/test_mac_build.py` covers the three failure modes that are
silent - the executable bit, a syntax error, and a path that a rename left pointing at nothing
- and the rest is the first line of `docs/MAC_SESSION.md`'s checklist.

### The MainWindow split is built: what `REVIEW.md` deferred as S1 and S2

The review's two structural findings that were left for a session of their own. S2 first,
because one half of it was a real mismatch rather than a tidy-up.

- **`qc.blocking_results(batch)`** is now the one place FR-6's "a batch scope error stops the
  run" is decided. It was written out by hand in `main_window.run_batch` and again in
  `__main__._print_preflight`, which is two copies of a rule about whether a delivery may go
  ahead. Its docstring names all three scopes beside each other, since the reason the list
  comprehension looked harmless is that the scope it filters on is the whole rule.
- **`scan.next_turnover_id(batch)`** replaces the window's own copy of the numbering, and
  **`scan_batch` now calls it too** rather than counting with `enumerate`. The window's version
  said "counted past the highest in use" and started at `len(used) + 1`, so a batch holding
  `{t1, t5}` was handed `t3`: not a collision, but not what it claimed either, and the claim is
  the safe behaviour. It now returns `t6`. An id that is not `t` and a number is left out of the
  count rather than refused, because a hand edited batch file carrying one still has to be able
  to take another turnover.

Then S1, one collaborator at a time.

- **`ui/run_controller.py`** is the first half: the whole of a run, out of the window.
  Pre-flight, the blocked turnovers, planning, the timer that draws the four surfaces, the
  records coming back, the two spreadsheets, the banner, and the bounded wait that lets a
  window close mid run without dropping what the run finished. That step alone took
  `main_window.py` from 1394 lines to 1135, and the run's twelve methods are one collaborator
  with the run's own state beside them.
  - **It holds the window rather than a list of the seven things it needs.** A run touches the
    batch, the model, the strip, the status bar, the autosaver, the Issues dock and two
    dialogs; a constructor taking all seven is the same coupling at greater length. What the
    boundary buys is that the run's own state - the progress fold up, the two timers, where the
    exports went - lives beside the code that reads it.
  - **Four of the window's methods are public now and that is the point**: `show_results`,
    `show_issues`, `update_state` and a read only `settings`. They are what a collaborator is
    allowed to ask for, and the module docstring says so, so the next split has a surface to
    aim at rather than a guess.
  - **The run's tests drive the signal rather than the slot.** `window._run_finished(...)` was
    a call into a private method; `finish_run` emits `runner.finished` instead, which is the
    seam the window actually listens on - a run whose results reached nothing would have passed
    the old way.
- **`ui/color_session.py`** is the second half: which turnover the ingest is for, the rate its
  EDL is read at, what `core/clf.py` is handed, and the report the editor is shown, with the
  seven strings that say it. **The dialogs stayed on the window** - `ask_edl_path`,
  `ask_turnover`, `report_ingest` and `report_problem` are each their own method there so a
  test can answer one, and moving them would have traded a hung suite for a tidier module.
- **`main_window.py` is 1394 lines down to 1039**, and what is left is one subject: the frame,
  the batch lifecycle, the scan, what is enabled, the dialogs and what the window remembers.
- **Moving a block dropped a guard, and now two tests hold it down.** `run_batch` began
  `if not self._batch_open or self.runner.busy or self.scanner.busy: return` and the move lost
  it; nothing failed, because **a disabled `QAction` swallows a `trigger()`**, so every test
  that pressed Run while a scan was going still passed. Both guards are asked of the
  controller and of `color_session.ingest` directly now, and each was checked by deleting the
  guard and watching the test go red. **That is the failure mode of this whole refactor**: the
  UI tests drive the toolbar, and the toolbar is the thing that greys itself, so a guard behind
  a greyed button is invisible to them.

### M9.3 is built: the reference section, and the guide's prose is done

`docs/guide/reference.md`. The layout, the toolbar, the list and its fifteen columns, the dot,
the three In/Out displays, editing, the pane, both bottom tabs, the run, Settings, and a table
of every shortcut. 18 tests now in `tests/test_guide.py`, 1683 in the suite. **Three things.**

- **The button table is `toolbar_help.WHAT_IT_DOES` word for word, and a test says so.** That
  module's docstring has claimed since M5.11 that the guide reads it so the two cannot drift,
  and a markdown table cannot import a module: the test is what makes the claim true. Verbatim
  rather than "mentions", because a paraphrase in the guide is exactly the second wording the
  module is apart from the window to prevent. The labels beside the sentences are in the test
  rather than in `toolbar_help.py`, since what is shared is the wording and not the button
  text, and a second test asserts them against the window so they are not a third copy.
- **Two claims in the first draft were wrong and the code said so.** `⌘C` does not copy in the
  metadata pane - it has **Copy** buttons and mouse selection, deliberately, because selecting
  an elided path copies the ellipsis - and Elem is the five type codes rather than a prose
  list. Both were written from the spec and corrected against `ui/metadata_pane.py` and
  `NAMING_SPEC.md` section 2.
- **Export is described as not built**, because it is: the toolbar shows it greyed with "Not
  built yet. A run writes both spreadsheets when it finishes." A reference guide that lists a
  button without saying that is a guide somebody presses.

### M9.1 is built: the install section

`docs/guide/install.md`. What is handed over, what macOS does about it, where the app keeps
its files, and how it is updated and removed. 11 tests now in `tests/test_guide.py`, 1676 in
the suite. **Three things in it.**

- **Gatekeeper is described as what it is rather than softened.** An unsigned app that arrived
  through a browser is **refused**, with a dialog saying it is damaged, and there is no "open
  anyway" to look for. The page says so plainly and gives the two routes that work - a transfer
  that never marks it, or `xattr -dr com.apple.quarantine` once after installing - and says a
  Developer ID would delete the whole section. That is OQ-9 and it is still the studio's
  decision, so the page describes today rather than guessing at the answer.
- **Two numbers in it move on their own, and both are now pinned by a test.** The dmg's
  filename follows `proingest.__version__` and the macOS floor follows `bundle.MINIMUM_MACOS`;
  a reader acts on both, by looking for a filename or deciding whether their machine is new
  enough, and neither announces that it has changed.
- **Nothing that is not built is described.** `PACKAGING.md`'s first-run section names a
  one-time hardware-encoding notice and a crash dump file, and neither exists: `has_nvenc` is
  dead code nothing calls (OQ-23) and nothing writes a dump. The page covers the first run that
  actually happens, which is an empty window and two folder choosers.

### M9.2 is built: the quickstart

`docs/guide/quickstart.md`, and `docs/guide/` is where the guide lives because that is where
M9.4's harness already writes its pictures. Seven steps from Add Turnover to the banner, then
what lands, then the two things somebody stuck actually needs: why Run refuses, and where the
log is. 4 tests in `tests/test_guide.py`, 1669 in the suite. **Five things in it are decisions.**

- **The shortcuts are written the Mac's way, `⌘R`, and a test proves each one is bound.** Qt
  maps `Ctrl` to Command on macOS by itself, so the code says `Ctrl+R` and the editor sees
  `⌘R`; a guide for a Mac that says Ctrl is a guide to a keyboard the reader has not got. The
  test reads them out of the page and compares `QKeySequence(f"Ctrl+{key}")` against a real
  window's bindings, which is the only comparison that works from either platform. **It found
  one immediately**: `⌘C` in the log section is a `QShortcut` on the tree rather than a
  `QAction`, so the first version of the test called it undocumented.
- **Every picture the page shows is checked against `screenshots.PICTURES`.** A renamed picture
  is a broken image in a document that gets emailed around, and nothing says so until somebody
  opens it. The check is on the name rather than on the file existing, because **the files are
  deliberately not in the repo**: the shipped set comes from the Mac (M9.4), and a Linux draft
  committed now is what the Mac line exists to prevent. `docs/MAC_SESSION.md` says to commit
  them on the day.
- **It names no chunk IDs and no people.** An earlier draft opened with "This is M9.2" and
  described the trim as the one the colorist did by name. The guide is the document most likely
  to leave the repo, and neither belongs in it.
- **The button sentences are not restated**, which is what `ui/toolbar_help.py` is apart from
  the window for. The quickstart names buttons and describes the flow; M9.3's button reference
  is the page that should read that module.
- **Writing it found `docs/WORKFLOW.md` six lines stale**, all of them the color policy that
  was superseded on 2026-09-12: the shooters converting to one studio standard, an ACEScct
  timeline, the CLF starting there, and the tool applying an input transform ahead of it. Its
  step 7 also told the colorist not to use curves or color wheels, with a "see below" pointing
  at the rule that says the CLF carries them - which is the whole reason the CLF is applied
  rather than the CDL. Fixed in its own commit, and the report filenames were a simplification
  that read like real ones.

### M5.12 is built: the Output section, and the Settings page is whole

The last section M5.7.2 listed and disabled. FR-12's two values - the reference mp4's x264
rate factor and the delivered EXR's DWAA level - are editable, and **every section of the page
is live**. 17 tests, 1665 in the suite. **Five things in it are worth not re-deriving.**

- **It did not need the render job, which is what the plan said it would.** Both values are
  read inside a worker process, and the note that stood here for two chunks said a setting
  would have to travel on a `DeliverableJob`. It does not: they are per process, not per
  deliverable, so they go on **the channel M5.8.3 built for the ffmpeg override** -
  `_worker_init`'s initargs - and the whole crossing is two lines in `render.execute` and two
  in `_worker_init`. Putting them on the job would have meant the planner reading the app
  settings, which is a coupling it has never had.
- **A module global in the module that applies it**, the same shape `ffmpeg._OVERRIDE` has and
  for the same reason: `ffmpeg._CRF` with `set_reference_crf` / `current_reference_crf`, and
  `exr._LEVEL` with `set_compression_level` / `current_compression_level`. Each also takes an
  explicit argument that wins over the one in force (`encode_command(crf=...)`,
  `write_frame(compression_level=...)`), which is `resolve_tool`'s rule as well: a caller with
  an opinion states it, and everything else gets the setting rather than a constant.
- **The defaults are read from core, not typed into the settings file's defaults.**
  `AppSettings.reference_crf` defaults to `ffmpeg.REFERENCE_CRF` and `exr_compression_level` to
  `exr.DWA_COMPRESSION_LEVEL`, so a settings file written before this chunk reads back as
  exactly what the tool did before it, and moving the spec moves both. Both constants changed
  from `"18"` and `45.0` to plain ints on the way, so the page can edit them with a spin box
  and `str()` / `float()` happen where they are needed.
- **The CRF is bounded 0 to 51 because that is what x264 accepts**; outside it, the encode
  fails on the first frame. The preset stays `slow` and is **not** editable: the PRD asks for
  quality, and the preset is a speed for a given quality. The DWAA level is bounded 0 to 200,
  which is a judgement rather than a limit anything enforces.
- **The rate factor is only observable in the log afterwards.** ffprobe does not surface it, so
  the test that it reaches a spawned worker reads the logged command and lives with the other
  channel tests in `tests/test_logsetup.py`; the compression level is in the header of the file
  the worker wrote, so its test is in `tests/test_render.py`. **The spec still pins both**
  (CRF 18, DWAA 45) and `docs/COLOR_AND_FORMAT.md` section 3 now says which two numbers in its
  table are settings and that nothing else in it is.

### M5.8.3 is built: the Advanced section, and M5.8 is done

The section M5.7.2 listed and disabled because logging had nowhere to be configured from.
**Output is now the only disabled section left**, and it is disabled for the reason it always
was: reference quality and the EXR compression level are read inside a worker, so they have to
travel there. **M5.12 built that on 2026-09-14** and it turned out not to need the job at all,
only the channel this chunk built; its note is above.

- **`apply_to_process` is apart from `apply_values` on purpose.** One writes the settings
  objects, the other changes what the interpreter does. Merging them would mean a test of the
  form had side effects on the process running it, and there are now such tests.
- **The ffmpeg override is a module global in `core/ffmpeg.py`, not an argument.**
  `resolve_tool` already takes one and **seven call sites pass none**; threading a value
  through seven signatures that only forward it is worse than one `set_override`. It crosses
  the spawn boundary on the channel M5.8.1 built - `_worker_init`'s initargs - and `execute`
  reads it off the module rather than taking it as an argument, for the same reason it reads
  the log level: a setting a caller has to remember to forward is a setting that half works.
- **An override that is not there raises rather than falling back.** That was already
  `resolve_tool`'s behaviour and it is now the documented one: an override quietly ignored is a
  render done with the wrong build of ffmpeg and nothing said about it.
- **`set_override` clears `available_encoders`' cache**, which is keyed on the binary it asked.
  A different build of ffmpeg is exactly the thing that changes the answer.
- **The level is stored by name**, `"Debug"` rather than `10`, because a settings file is read
  by a person now and then. An unknown name reads back as the default, which is
  `core/settings.py`'s rule for every field and is what lets a file written by a later version
  be opened by this one.
- **A level changed mid-run applies from the next run**, by design: the parent's level travels
  to a worker at process creation (M5.8.1). The help text on the page says so.

### M5.11 is built: the toolbar says what it does, and why it cannot

UI_SPEC section 1, and the section was written up with it. **Five things settled.**

- **The wording is a value**, `ui/toolbar_help.py`, the same split `ui/metadata.py` and
  `ui/settings_form.py` use and for two of the same reasons: the wording is the part that gets
  argued about, and it is assertable without a window. The third reason is this one's own:
  section 1 says the tooltips must share their wording with the user guide's button reference
  (FR-17, M9) **so the two cannot drift**, and a sentence inside a widget constructor cannot be
  shared. M9 reads the module.
- **Nothing in it decides whether a button is enabled.** `_update_state` is the one authority
  on that and stays so; `toolbar_help` is handed the answer. Two copies of that rule would
  disagree the first time one grew a condition, and the wrong copy is on the button nobody
  presses.
- **One note lands on a button that is enabled**, and it is the case that made this worth
  building. A batch with shots and no ingested session runs, is refused by QC-008 and writes
  nothing: correct, and it reads as a dead button (docs/MAC_SESSION.md). Run now says so
  *before* it is pressed. What it asks is the plain question - **has anything been ingested** -
  read off `Turnover.color_session_edl`, rather than a second implementation of QC-008, which
  needs pre-flight and a look at the disk and so cannot run on every state change.
- **The reason is a second line and there is only ever one**, ordered most fundamental first:
  "No batch is open" is a truer answer than "A scan is going".
- **A tooltip line may not exceed `MAX_LINE`, and a test holds every line in every state under
  it.** Qt word-wraps a tooltip **only** when the text looks like rich text, so plain text is
  drawn on one line however long it is. The first draft had a sentence at 104 characters, which
  renders as a strip most of the way across the screen, and **nothing about that fails**. It was
  found by printing the real window's tooltips rather than by any test, which is the fifth time
  that has caught something - so the test now pins the width rather than the sentence.

**The arm64 runner caught two tests that had spelled a shortcut out.** `QKeySequence.toString()`
gives the portable `Ctrl+R` everywhere, but the tooltip asks for **native** text on purpose, so
macOS draws `⌘R` and Linux draws `Ctrl+R`. Both tests passed here and failed there. The code was
right and the tests were Linux-shaped; they now read the shortcut off the action the same way the
tooltip does. This is the second time CI has caught a difference the dev machine cannot see, and
it is the cheap kind: `Ctrl+R` is the longer of the two, so the width limit is still measured
against the worst case.

**`Ingest Color Session` now has the tooltip that would let it read `Ingest`**, which is the
argument docs/MAC_SESSION.md asks to settle in front of the real window. The label is
deliberately **not** changed here: that judgement is about width on a real toolbar.

### M5.9 is built: the frozen left columns, and M5 with them

UI_SPEC section 2, `FrozenColumns` in `ui/shot_list.py`, 27 tests and 1536 in the suite. The
overlay is a second `QTreeView` sitting on the list, showing the same rows through the same
proxy, sharing the owner's selection model outright, and hiding every column past
`FROZEN_COLUMNS`. The list keeps all fifteen columns and lets its first three scroll away
underneath, where the overlay covers them. **Seven things in it should not be re-derived.**

- **One model and one selection between the two views is the whole trick.** Everything that
  went wrong in the building was one of the things Qt keeps *per view* - scroll position, which
  turnovers are open, the spans on the group header rows, the three column widths - and all
  four are wired both ways in `_wire_frozen`, because either view can be the one the mouse is
  over. None of those loops runs away: Qt emits none of those signals when the value it is
  being set to is the one it already has.
- **The edit is routed, not the focus followed, and the focus follower was built first and
  deleted.** It moved the focus across the seam when the cursor did, and it was wrong twice
  over: it only fires when the current index actually *changes*, so a cursor already sitting on
  Shot got nothing, and the guarantee is needed whichever view the keystroke reached anyway.
  `ShotListView.edit` and `FrozenColumns.edit` hand a cell to whichever of the two can show it,
  so an editor can no longer open underneath the overlay however the edit was started. A test
  drives the whole seam with a real Tab key event: the overlay commits the shot code and the
  list opens the In editor.
- **Each view gets its own delegate instance.** One `TwoLineDelegate` set on both reports every
  commit to both views, one of which does not own the editor and says so on the console:
  `QAbstractItemView::commitData called with an editor that does not belong to this view`. The
  delegate is stateless, so a second instance costs nothing and the two draw identically.
- **The turnover line is drawn twice and has to land in the same place.** The group header row
  is spanned, so Qt hands the list a rectangle starting wherever column 0 has scrolled to while
  the overlay's copy never moves. `TwoLineDelegate._paint_group_header` puts the rectangle back
  where an unscrolled view would have it, reading the offset off `option.widget`, and turns
  eliding off. Without the first, the sentence reads as garbage from the seam rightwards the
  moment the list is scrolled; without the second, the overlay stamps an ellipsis 250 pixels in,
  in the middle of a sentence the list is still drawing the rest of - `dani...ckett - 13 shots`.
  **Both were found by looking at a grab of the real window rather than by any test**, and both
  now have one that fails without the fix.
- **`scrollTo` keeps the horizontal position for a frozen column.** Qt's answer to "make this
  Shot cell visible" is to scroll the list back to the left edge, throwing away where the editor
  was reading in order to reveal a cell the overlay was showing all along. It still scrolls
  vertically, because `select_row` from the Issues dock arrives with a column 0 index and has to
  reach the row.
- **The two views only agree about row height once they have been shown.** The stylesheet's
  `font-size: 13px` reaches a widget when it is polished, and the overlay is polished as a child
  before its owner is: unshown, the rows are 33 pixels against 31. Nothing is wrong and nothing
  needs fixing - the window shows both - but a test that asserts the heights match has to use a
  shown view, which is what the `tall` fixture is for.
- **`FrozenColumns.moveCursor` returns whatever the owner's returns**, including for the columns
  it cannot show. Tab out of Shot lands on In, and `ShotListView.moveCursor` is the only thing
  that knows that. Two implementations of section 4's Tab order would have drifted the first
  time one of them grew a column.

### OQ-47 is built: QC-039 measures the slope at the top, not the value of white

**The one open item that was a correctness bug rather than a judgement, and it is closed.**
QC-039 refuses a CLF with a display rendering baked into it, because a display referred plate
that claims to be linear comps wrong and looks completely normal until somebody tries to work
on it. It probed by feeding log white through the CLF and wanting the answer above 2.0. That
floor was calibrated when every CLF started at ACEScct, where white is worth 222; since OQ-37
a CLF starts at whatever its clip is encoded in, and white is worth **14.7 out of C-Log3**, so
a dark C-Log3 grade answered under the floor and the rule refused a valid delivery. C-Log3 is
one of the three cameras named for this show.

**It now compares two samples rather than one**: `LOG_WHITE` at 1.0 and `LOG_NEAR_WHITE` at
0.8, and how far apart they come out. That is the slope of the chain at the top of the range,
which is exactly what a tone map flattens, and it is the measurement a grade cannot move -
a grade scales both samples and cancels. Per channel, widest channel wins, because a grade with
per channel slopes leaves one channel with more range than the others and one channel with room
at the top is enough.

**The numbers were re-measured rather than taken from the question, and that changed one.**
OQ-47 proposed sampling at 0.9. Over the same grades that puts the darkest legitimate plate at
**1.35** against a display rendering's **1.016**, which no floor near 1.4 can separate; at 0.8
the same pair is **1.86 and 1.055**. So the lower sample is 0.8 and `TONE_MAP_RATIO_FLOOR` is
1.4, about a third from each in the scale they are separated on. Eleven tests, including the
five encodings in play against a dark grade and four of them against a real baked output
transform, and one that states the margin so that narrowing it fails rather than passes
quietly. `QC_RULES.md` carries the rule's new definition, because that is where a rule's
meaning lives.

### M9.4 is built: the guide's pictures are a script, and it found a bug

`python build/screenshots.py` writes seven PNGs - the empty state, the list, the metadata
pane, the Issues dock, the Log tab, a run in progress and the Settings page - into
`docs/guide/images`. The batch in them is the fixtures' synthetic `MELT` show, imported
rather than reimplemented, so a model change that would break the pictures breaks the
suite first and no real shot code or Drive path can reach a document that gets emailed
around. The run picture is driven through `_show_run_progress`, the window's own method,
so the strip, the status bar and the row bars agree in the picture for the same reason
they agree in the tool; a fake clock is passed to `RunProgress` so the status line reads
"9.4 frames/s" rather than the 50,908 that messages arriving in microseconds produce.

**Two things in it are decisions rather than code.** `choose_platform` leaves macOS on
its own cocoa plugin and forces `offscreen` everywhere else: the offscreen plugin draws
with Qt's own Fusion style and font fallbacks, so forcing it on a Mac would take pictures
of a tool the editor does not have, which is the whole reason the shipped set comes from
there. And the images are **not committed** - the guide does not exist yet and the set it
ships with is the Mac's.

**It found that the status dot was never drawn at all.** Section 7 has the mechanism. It
is fixed, with three tests that assert the view's geometry rather than the model's answer,
and `docs/MAC_SESSION.md`'s dot line is now about whether nine pixels read at 2x rather
than about whether anything is there.

### The delivery folder structure, confirmed against a sample the user supplied

On 2026-09-16 the user put a sample shot folder in the repo root, `TEST0001/`, as "the preferred
folder structure of the exports". Nine folders, empty, so it says nothing about the files.
**Eight of the nine are exactly what `naming.raw_sequence_dir` already writes**, character for
character: `cp01`, `el01`, `pl01` and `re01`, each at `4k` and `HD`, all `_raw_..._v01`, under
`<delivery_root>/TEST/TEST0001/`. That is the first time the output naming has been checked
against something the user produced rather than against the spec it was built from.

**The ninth is `TEST0001_lidar`, and nothing in this project knows about it.** It is not in
`ELEMENT_TYPES`, not in `docs/NAMING_SPEC.md`, and **`PRD.md` lists "Lidar deliverables" as an
explicit v01 non-goal**. So either that exclusion is stale or the folder is made by hand like
the lens grid (OQ-20). The user was asked and said the sample was information rather than a
request, so nothing was built. **If lidar comes into scope**, what is needed first is what
arrives - a folder in the turnover, or clips on the timeline - because the lens grid is the
precedent for the first and it is handled by a person.

`TEST0001/` is untracked and git cannot commit empty directories, so it exists on that machine
only. Recording the structure in `docs/NAMING_SPEC.md` section 5 would be the durable form; the
section already describes this layout correctly, which is why it was left alone.

### Next task

**The repo is clone-ready on a Mac as of 2026-09-13, and is one command as of 2026-09-16.**
`bash build/mac_build.sh` is the short route and `docs/MAC_SETUP.md` is the whole of it by
hand: clone, `uv sync --extra dev --python 3.12`, the ffmpeg pair, the PATH line, then the
suite, the app and the build. Two things in it are not obvious and are why the document
exists rather than a paragraph in the README. The ffmpeg binaries can now be **put there by
hand** - `build/fetch_ffmpeg.py --show` prints the URLs and hashes, `--from <folder>`
installs what was downloaded or copied from another machine, `--verify` says whether what is
installed is the pinned build - and every route verifies the same sha256, so a wrong ffmpeg
is refused rather than quietly bundled and written into every QC log. And the media tests
**skip rather than fail** when `shutil.which("ffmpeg")` finds nothing, so a suite run without
the bundled folder on PATH reports green having encoded nothing: the setup doc says so twice
for that reason. 23 tests in `tests/test_fetch_ffmpeg.py`, and the download path is still
what CI exercises on every push.

**M7 is done, and it was the thing standing in front of the Mac day.** `docs/MAC_SESSION.md`'s
own gate said not to rent until the packaging job produced a downloadable artifact whose
headless smoke test passed; all three of its preconditions are now ticked, so the rented day
is bookable.

**Everything this machine could finish on its own is finished as of 2026-09-14.** OQ-47 closed
on the 13th; M5.12, the guide's three pages of prose and the `MainWindow` split went in on the
14th, and each has its note above. What remains is below, grouped by what it is actually
waiting on, because that is the thing that decides whether a session can start it.

**Waiting on a person, not on work:**

- **OQ-9 is now the whole of the handover problem and it has been looked at properly.** Every
  route that reaches the editor without a Developer ID ends in them pasting one line into
  Terminal, or in somebody carrying a USB stick. The one thing that might avoid it and has never
  been tested is the Drive mount, which is a line on `docs/MAC_SESSION.md` now.
- **OQ-9, the Apple Developer ID.** Buy one, or agree a route to the editor that never marks a
  build as downloaded. **This is the single item that blocks handover** and it is a spend
  decision rather than a task. `docs/PACKAGING.md` has the three options in preference order.
- **OQ-49, the guide's form.** A fixed PDF or a Google Doc they can edit. It decides whether the
  repo's copy stays the only one, and it is what M9.5 is waiting on.
- **OQ-44**, to whoever briefs the shooters: which metadata field carries the log name and
  exactly what string goes in it, remembering that "S-Log3" names four color spaces in the
  pinned config.
- **The clip (OQ-58, OQ-61, OQ-62) and the two OQ-59 decisions**, before any of the respec, the
  EDL-only scan or the turnover default is started. `docs/REVIEW_2026-09-19.md` lists what to
  probe on the clip and what to ask Ben and the shooters.
- **OQ-55**, against one real export: one shot graded with the wheels in node one of an ACEScct
  session, its EDL, its stringout and a cube of the same clip. The tool renders it both ways and
  each reference is compared to the stringout. It checks the four things the CDL chain rests on
  (the timeline space, the CDL round trip and clamp style, the camera transforms agreeing with
  Resolve's, the cube being the grade alone), none of which has been seen from a real session.

**Nothing is left that can be done here.** `REVIEW.md`'s S1 and S2 were the last of it and
they closed on 2026-09-14. What is still deferred there is micro-smells, performance that needs
a real mount (S4, which is M8), or test gaps not tied to a bug; `REVIEW.md`'s last section has
each with its reason, and none of them is worth a session on their own.

**Waiting on the Mac** (`docs/MAC_SESSION.md` is the checklist and the day is bookable, since
M7 ticked all three of its preconditions):

- **The guide's images.** `docs/guide/images/` is **empty in the repo on purpose** - the shipped
  set has to be drawn by a Mac - so all three pages have broken image links until the day.
  `python build/screenshots.py`, then commit what it writes.
- **Reading the guide at the window.** Whether the quickstart's seven steps are the order a
  person actually works in, and whether the reference section describes anything that does not
  look like that on screen, cannot be seen from here.
- The rest of that checklist: the `.app` double-clicked, the Dock tile, Retina rendering,
  geometry across displays.

**Waiting on a real turnover and a real color session:** the whole of **M8**, all four chunks.
Nothing here substitutes for it, and M8.2's speed target has never been measured against media
on a Drive mount.

**The pane is where an ingest is seen without running anything**: its Color section reads
`source_encoding`, `source_encoding_origin` and `clf_path` off the row, so selecting a row
is how a person checks that the right CLF was matched.

**Two things worth asking and neither is a build task.** Ask **whoever briefs the
shooters** which metadata field carries the log name and exactly what string goes in it
(OQ-44), remembering that "S-Log3" names four color spaces in the pinned config. And
confirm **OQ-46** against one real export, because the difference between a CLF that
contains the conversion and one that does not is two plausible looking images and no error.

### Two M3 decisions to revisit rather than rediscover

- **A reference encode reports no progress and cannot be cancelled mid-encode.** It is one
  ffmpeg process, so a job goes from started to done with nothing in between and a cancelled
  run finishes the encodes in flight. The plan for M3.5 said to parse `-progress` and kill the
  child; neither was built, deliberately. Sections 6 and 9.
- **x264 CRF 18 `-preset slow` is what shipped and hardware encoding stayed out.**
  `h264_videotoolbox` has no CRF and an uncalibrated `-q:v` (OQ-23). `ffmpeg.has_nvenc()` is
  dead code nothing calls. Hardware encode is an M5 Settings toggle at the earliest and needs
  a real Mac to calibrate.

### Context a cold reader needs before touching anything

- **v01 is macOS on Apple Silicon, decided 2026-09-10.** Not Windows, and not Intel (OQ-24).
  Windows 11 is a v02 intention. Read the section 6 entry before touching packaging, settings
  paths or the reference encodes.
- **The suite runs on the target platform.** CI runs lint, types and the full suite on a
  `macos-latest` arm64 runner on every push, against the bundled ffmpeg 9.0.1 rather than this
  machine's Ubuntu 6.1.1. `h264_videotoolbox` was confirmed to open and encode there, which
  answered half of OQ-23.
- **41 open questions, 18 of them still open** (OQ-47 closed on 2026-09-13). Closed on 2026-09-11: OQ-2, OQ-12, OQ-15, OQ-32,
  OQ-34, OQ-37, OQ-38 and OQ-40. **OQ-30 and OQ-33 each closed and reopened within the same
  day**, as the grade carrier went CLF, then CDL, then CLF again, and **OQ-19 was reopened after
  a day** by the real tracker's FPS column. New: OQ-35, OQ-36, OQ-39, OQ-41. OQ-29 is mostly
  answered, since the color session pins ACES 1.3, and its config half is now built.
- **Everything through M5.9 is pushed**, at the user's instruction on 2026-09-13: 3 commits on
  top of M5.11's six - the chunk, the build track brought forward from the live board, and this
  session's note in `HANDOFF.md`. **Run 34768468796 is green on both runners**, macOS arm64 in
  1m31s and Linux in 2m02s, so **all 1536 tests pass on Apple Silicon against the bundled ffmpeg
  9.0.1** rather than only against this machine's 6.1.1, and this one went green first time.
  Check CI rather than assuming, and **pushing is still the user's call** rather than an
  automatic step: this line has twice claimed a push that had not happened, which is why it
  names the commit count and the run.
- **The push before it went red first, and that is worth expecting.** Run 34767259404 failed on
  the arm64 runner alone, on two M5.11 tests that had written `Ctrl+R` into their expected text
  where macOS draws one glyph. Nothing was wrong with the code. **Two of the last two CI-only
  failures have been the Mac disagreeing about something the Linux machine cannot observe** - the
  other was `-shortest` and the audio length on ffmpeg 9.0.1 - so a first push that goes red is
  the runner doing its job rather than a regression.

---

## 2. What this is, and what to read

A single-user macOS desktop app (PySide6, Python 3.11+) that ingests VFX shot
turnovers. It reads an OpenTimelineIO file exported from DaVinci Resolve, matches
timeline clips to media in a turnover folder on a Google Drive mount, lets the
VFX editor adjust In/Out per shot, then transcodes and names all deliverables per the
studio spec, runs automated QC, and exports spreadsheets.

Read in this order: `CLAUDE.md` (ground rules, non-negotiable), `PRD.md`, then the doc
for the area being worked on. **The docs are the spec. When code and docs disagree,
fix one and say which.**

| doc | what it settles |
|---|---|
| `docs/WORKFLOW.md` | who does what, in twenty lines. Read it first, it is the shortest thing here |
| `docs/NAMING_SPEC.md` | every input and output name, the type table, versioning, delivery layout |
| `docs/COLOR_AND_FORMAT.md` | color policy, accepted sources, output formats, frame math, EXR pipeline |
| `docs/QC_RULES.md` | every rule ID, severity and scope. IDs never change meaning |
| `docs/ARCHITECTURE.md` | package layout, data flow, concurrency, batch file |
| `docs/UI_SPEC.md` | the M5 interface, keyboard model, burn-ins |
| `docs/OPEN_QUESTIONS.md` | OQ-1 to OQ-41, with defaults for the unanswered ones |
| `docs/PACKAGING.md` | M7, the `.app` and dmg, ffmpeg bundling, Gatekeeper |
| `docs/MAC_SESSION.md` | the only work that needs a real Mac, and what to do on the day |

Two of the studio's own documents sit in `docs/` as source material. The shooters' spec sheet is
there in two forms, the PDF and a CSV export of the same document, and **the shot tracker** is
there as `Pre Pro Shot Tracker - W1.csv`, a live production sheet carrying real people's names,
which is one more reason the repo is private. They are source material, not spec: what the app does with them is settled
in `NAMING_SPEC.md`, which is where the known defects in their type table are recorded.
Read the CSV when the question is what a row of that table actually says, since it needs no
PDF viewer.

---

## 3. Environment

- venv at `.venv` (Python 3.12), created and kept current with `uv sync --extra dev`, which
  installs exactly what `uv.lock` pins. Dependencies change by editing `pyproject.toml`, running
  `uv lock`, and committing both. There is no `pip` inside the venv: use
  `uv pip install --python .venv/bin/python` for a one-off.
- otio 0.18.1, OpenEXR 3.4.15 (numpy File API present), numpy 2.5.3, OpenColorIO 2.5.2.
- **OpenColorIO ships no config files.** `opencolorio>=2.4` is a runtime dependency and the ACES
  transforms travel inside the wheel: `Config.CreateFromBuiltinConfig` reads them from there.
  2.4 is the floor because the pinned config (`core/color.BUILTIN_CONFIG`) is a v2.4 built-in.
  There is nothing for an installer to place and nothing for a user to point at.
- Dev machine is Linux/WSL; the target is **macOS on Apple Silicon**, and there is no Mac
  available (OQ-22). Everything in core is verifiable headless on Linux, which is why the
  platform switch was cheap.
- **CI runs the suite on the target platform.** `.github/workflows/ci.yml` has two jobs: Linux
  for a fast contrast signal, and `macos-latest` (macOS 26, arm64, a standard runner on
  included minutes) for the real thing. The macOS job fetches the pinned ffmpeg and **puts it
  on PATH before pytest**, which matters twice over: `tests/fixtures/media.py` shells out to a
  bare `ffmpeg`, and `ffmpeg_available()` uses `shutil.which`, so without it `conftest` would
  skip the entire suite and the job would report green having run nothing. It also means CI
  exercises the shipping ffmpeg 9.0.1 rather than the Ubuntu 6.1.1 this machine has.
- **The repo is private** (github.com/shango/ProIngest). It carries the shooters' spec PDF and
  the client's naming conventions, so public was declined deliberately: private to public is
  one click, public to private does not un-publish. Revisit only if macOS minutes bite.
- **`core/ffmpeg.py` skips the bundled binary unless `sys.platform == "darwin"`.** This
  guard is load bearing, not tidiness. The Windows bundle was `ffmpeg.exe`, so a Linux
  lookup for `ffmpeg` missed it and fell through to PATH by accident. The macOS binary is
  named `ffmpeg`, exactly what Linux looks for, so without the guard `resolve_tool`
  returns an arm64 Mach-O and all 547 tests die with "Exec format error". Found by
  running it, immediately after the first successful fetch.
- ffmpeg binaries are not in git: `python build/fetch_ffmpeg.py` populates them. They are
  now the martin-riedl.de macOS arm64 GPL build of ffmpeg 9.0.1, 132 MB for the pair
  rather than the Windows 446 MB. Two macOS traps are handled in that script and will bite
  anyone who rewrites it: Python's `zipfile` drops the exec bit, and the host answers the
  default `Python-urllib` User-Agent with HTTP 403. Since 2026-09-13 it also takes
  `--show`, `--from <folder>` and `--verify`, so the pair can be put there by hand and is
  checked against the same sha256 either way; a third trap lives in that path, which is
  that a browser download on macOS carries `com.apple.quarantine` and a binary that
  inherits it is killed on first exec, so the installer writes new bytes rather than
  copying the file.
- `mypy python_version` is 3.12, not 3.11: numpy's stubs use `type` statement syntax
  that mypy rejects under 3.11, and pytest imports numpy transitively. The runtime
  floor in `requires-python` stays 3.11, which numpy genuinely supports.
- Tests generate their own media with ffmpeg into `tmp_path`. Nothing is committed.
  `tests/conftest.py` skips the suite outright if ffmpeg is missing.

---

## 4. Modules

| module | what it owns | lines |
|---|---|---|
| `core/naming.py` | every output name, both directions; `next_version`; clip and shot code parsing | 324 |
| `core/frames.py` | integer frame math, timecode, In/Out input grammar | 179 |
| `core/models.py` | Batch, Turnover, ShotRow, Deliverable, MediaInfo, AudioInfo, FrameRate, QCResult, and a row's frame math context | 686 |
| `core/ffmpeg.py` | the only place anything shells out; tool lookup, ffprobe, decode, audio extract, reference encode through the viewing LUT | 608 |
| `core/media.py` | DirectoryIndex, sequence detection, path remap, probe cache | 465 |
| `core/exr.py` | EXR header and pixel reading, delivery frame writing, and the provenance a graded plate carries | 299 |
| `core/resize.py` | antialiased Lanczos downscale for the EXR path | 96 |
| `core/color.py` | the pinned OCIO config, every leg of the chain but the CLF, composing and applying them, and the view branch baked to a `.cube` | 209 |
| `core/timeline.py` | OTIO and EDL loading, audio association | 233 |
| `core/clf.py` | the color session package: the final EDL as the conform, the CDL, the CLF matched per row, loaded, hashed and probed, and `ShotColor`, which is what rides on a job | 606 |
| `core/scan.py` | turnover folder -> Turnover + ShotRows | 459 |
| `core/planner.py` | type table, deliverable jobs, version resolution, the shot's color attached to each job | 485 |
| `core/batchfile.py` | `.pibatch` save/load, backup, filesystem reconciliation | 86 |
| `core/camdata.py` | key/value pairs out of a camData `.txt` or `.rtf`, RTF stripped pragmatically | 62 |
| `core/exports.py` | the QC log's five sheets and the studio tracker's rows to paste | 378 |
| `core/render.py` | executing a job and a batch of them: atomic writes, the plate and view branches, pool, progress, cancel | 631 |
| `core/qc.py` | rule registry: phase A, `RuleSettings`, `preflight`, phase B | 1416 |
| `core/settings.py` | what the app remembers between launches, as JSON. Takes the path; never works out where it is | 111 |
| `ui/app.py` | the QApplication, its names, the theme, and `run()` | 49 |
| `ui/main_window.py` | UI_SPEC section 1's frame: menus and their macOS roles, toolbar, bottom dock, status bar, the three empty states and the batch page, window state, the autosaver, the batch lifecycle (New, Open, Save, the two roots, Add Turnover and Scan), every dialog it opens, and the metadata dock with the three signals that refresh it | 1039 |
| `ui/color_session.py` | the window's half of PRD section 6 step 4: which turnover the ingest is for, the rate its EDL is read at, what `core/clf.py` is handed, and the report the editor is shown | 129 |
| `ui/run_controller.py` | what one Run does either side of the pool: pre-flight, the blocked turnovers, planning, the four surfaces it reports through on a timer, applying the records, the two spreadsheets, section 7's banner text, and the bounded wait that lets a window close mid run without dropping its results | 339 |
| `ui/shot_model.py` | the batch as a two level tree: section 2's columns, section 3's dot and tints, the In/Out display mode, what the four editable cells commit, where a given row sits, and how far a live run has got with it | 760 |
| `ui/shot_list.py` | the view, the two line cell, the Progress column's slim bar, the search filter, the cell editor, Tab across the editable columns, the skip prompt, what is selected, and selecting a row somebody pointed at from the Issues dock | 410 |
| `ui/batch_bar.py` | the batch name, the delivery root button, the three state In/Out toggle and the search box | 104 |
| `ui/paths.py` | the one place that asks `QStandardPaths` where the app's own files live | 33 |
| `ui/autosave.py` | the debounced write of an edited batch, and what it does with one that has no file yet | 97 |
| `ui/scanner.py` | `core/scan.py` on a `QThread`: one result per folder, a copied probe cache, cancel between folders, and a shutdown that waits | 184 |
| `ui/runner.py` | `core/render.py`'s pool on a `QThread`: the jobs over, the records back, progress forwarded onto the UI thread, a `RunProgress` that turns it into a percentage, a throughput and an ETA, the words for the job in flight, and a shutdown that waits | 383 |
| `ui/run_strip.py` | UI_SPEC section 7.1's band above the list: the batch's thin bar, the line saying what step the run is on, and section 7's completion banner. Three states and only ever one of them | 128 |
| `ui/metadata.py` | UI_SPEC section 12's field list as a value: a selection into `Section`s of `Field`s, what a multiple selection agrees on, and the `key: value` text Copy all puts on the clipboard. No Qt and no I/O | 561 |
| `ui/metadata_pane.py` | the pane that draws it: one elided line per field, collapsible sections that remember what was shut, a copy button per path, and a rule ID that clicks through to the Issues dock | 343 |
| `ui/issues.py` | UI_SPEC section 6: every QC result in the batch as a table, with the rule ID in its own column, a double-click that selects the shot, and `select_result` for the pane's links | 184 |
| `__main__.py` | `proingest scan`, `run` and `qc` CLI, `--rules` overrides, and the UI when there is no subcommand | 440 |

Not built yet: the rest of `proingest/ui/`, which is M5.6 onward. **`core/stringout.py` will not be built**: M6 is dropped
(PRD FR-9). `naming.stringout_mp4` and `naming.normalize_shooter` are therefore reachable
from tests only; they are kept deliberately, because the stringout name is now something a
human types and the tool can still check it, exactly as with the lens grid.

Entry points worth knowing:

- `scan.scan_batch(folders) -> Batch` is the whole ingest side.
- `planner.plan_batch(batch, delivery_root) -> list[DeliverableJob]` resolves versions
  and records the plan on each row. A job carries source, destination, `.part` temp
  path, frame range, target size and audio source: enough for a worker process, by
  design.
- `exr.write_frame(path, pixels, timecode_frames, fps, colorspace)` is the only way a
  delivery frame is written.
- `render.render_job(job, colorspace=..., on_frame=..., cancelled=...) -> Deliverable`
  produces one deliverable. It either lands complete or leaves nothing: no `.part`, no
  destination. The two hooks are plain callables, so they test synchronously. It runs
  `qc.run_phase_b` after the rename, so a returned Deliverable is already verified.
- `qc.run_phase_b(job, deliverable) -> list[QCResult]` verifies one written deliverable
  against the job that planned it. The job is the expectation, the file is the claim, and
  nothing in it raises: an unreadable deliverable is reported, not thrown.
- `render.execute(jobs, ...) -> list[Deliverable]` runs them in a process pool and
  returns one record per job in job order, whatever happened to it. `apply_results`
  writes those records back onto the rows that planned them.
- `ffmpeg.decode_frames(source, source_size, in_frame, out_frame, ...)` is a generator of
  `(h, w, 3)` float32 RGB frames. `source` is whatever goes after `-i`, so a sequence passes
  `media.printf_pattern_for(first_frame)`. `ffmpeg.decode_command(...)` builds the same
  command without running it, which is what the tests assert against.

---

## 5. Milestones

| id | milestone | state |
|---|---|---|
| M1 | Core: parse, resolve, probe, model, batch file, scan CLI | complete, 348 tests |
| M2 | Naming and planning: type table, versioning, layout | complete, 66 tests |
| M3 | Render | complete, 172 tests |
| M4 | QC: all rules both phases, xlsx exports, `qc` CLI | complete, 175 tests |
| M4.5 | Color pipeline, core only. Source log in, CLF applied, ACEScg out, the viewing LUT | complete, 111 tests |
| M4.6 | Per shot source encoding: read from the clip metadata, the input transform table, the input transform out of the graded chains, QC-046 to QC-048 | complete, all five chunks (OQ-37 answered; OQ-46 wants confirming) |
| M5 | UI: the list, the FR-14 metadata pane, settings, log. **No viewers** | **complete, all twelve chunks** |
| M6 | ~~Stringout with burn-ins~~ | **dropped 2026-09-11**, the color session exports it |
| M7 | Packaging: PyInstaller app, dmg, the frozen smoke test, both CI jobs | **complete 2026-09-13, 19 tests.** Built and smoke tested on Linux before pushing; Gatekeeper is OQ-9 and still unanswered |
| M8 | Polish, performance on a real turnover, docs | not started |
| M9 | The user guide: install, quickstart, a section per surface, screenshots (PRD FR-17) | **4 of 5**: the harness and all three pages of prose. M9.5 wants OQ-49 and the Mac |

M4 detail. The milestone had no chunk table until M4.1; this is it:

| chunk | scope | state |
|---|---|---|
| M4.1 | phase A registry, `RuleSettings`, `preflight`, `--rules` | done, 91 tests |
| M4.2 | phase B verification, QC-1xx, wired into `render_job` | done, 47 tests |
| M4.3 | `core/exports.py`, the xlsx sheets, `proingest qc <batch>`, QC-053 | done, 37 tests |

M4.5 detail, respecified 2026-09-11, M4.5.1 built the same evening. It is **smaller than that
morning's version**: the AD notes model is gone entirely, the viewers and their frame fetch went
with it, and what M4.5.2 reads is the color session's package rather than the shooters'.

| chunk | scope | state |
|---|---|---|
| M4.5.1 | OCIO in, `core/color.py` rebuilt as a pipeline, studio log to ACEScct to ACEScg | done, 24 tests |
| M4.5.2 | `core/clf.py`: the final EDL read for conform, In/Out and CDL; the CLF matched per row, loaded and hashed | done, 42 tests. OQ-30 and OQ-33 built to their defaults |
| M4.5.3 | The viewing LUT: CLF plus ACES output transform baked to one `.cube` per shot | done, 11 tests. OQ-29's open half built to its default |
| M4.5.4 | `render` plate/view split, `lut3d` encode, `exr.py` AP1 constants and the new header attributes | done, 34 tests. OQ-42 and OQ-43 recorded |
| ~~M4.5.5~~ | ~~`core/preview.py`, single frame fetch with cache~~ **dropped 2026-09-11 with the viewers** | n/a |

Two constants in `exr.py` changed in M4.5.4 and they matter: `CHROMATICITIES` went from sRGB to
AP1, and `COLORSPACE_ATTRIBUTE`'s value from `scene_linear_sRGB` to `ACEScg`, which is now a
constant rather than a parameter. A test asserts red sits at 0.713, 0.293 rather than reading
the constant back, because a regression to Rec.709's 0.64 is exactly what a test that reads the
constant cannot see.

M4.6 detail, specified and built 2026-09-12. It is small because M4.5 already
threads the source encoding per shot; what is missing is where the string comes from and what
happens when it cannot be resolved.

| chunk | scope | state |
|---|---|---|
| M4.6.1 | `ShotRow.source_encoding` (additive, like `clf_path`), read per row rather than from one Settings value. **No mode**: `DEFAULT_SOURCE_ENCODING` stops being a batch-wide authority | **done, 882 tests.** The constant is deleted rather than redefined |
| M4.6.2 | **Take the input transform out of the graded chains.** `ShotColor.plate_transforms` drops `input_transform` when a CLF is present, `WORKING_SPACE` and `plate_transform` collapse into one source-to-ACEScg leg, and `view_lut` bakes the CLF and the output transform only | **done, 876 tests.** OQ-47 found on the way |
| M4.6.3 | The mapping table in `core/color.py`: what a shooter writes to one OCIO color space, extensible by a row, refusing the unrecognised and the ambiguous | **done, 897 tests.** `INPUT_TRANSFORMS` and `resolve_encoding` |
| M4.6.4 | Read the encoding at scan time from the carrier OQ-44 names, and QC-046, QC-047 and QC-048 | **done, 924 tests.** OQ-44 built to its default: `Input Color Space`, clip metadata first, container tags second |
| M4.6.5 | `proingest/source_encoding_origin` in the EXR header, and the source encoding column in the QC log beside the CLF one | **done, 934 tests.** `models.SourceEncodingOrigin`, and the header's name and the log's name are deliberately different strings |

**M4.6.2 was the chunk to get right and it was the only one that changes a delivered plate.**
It returned `[input_transform, clf]`, which under the answered OQ-37 converts twice: the CLF
already starts at the source encoding. That is a wrong image that passes every check, so it
landed with tests that pin **which** transforms a chain contains rather than only what it
produces. See the M4.6.2 note in section 1.

**One question is still open and it is the one that decides M4.6.2's direction: OQ-46**, whether
a given session's CLF really does contain the conversion. The user's answer to OQ-37 says it
does. Confirm it against one real export before a delivery depends on it, which is the same
exercise as OQ-31. QC-048 exists so that a run records which chain it used rather than leaving
it to be re-derived later.

**M4.6.3 is required whatever OQ-46 says**, because the user asked for multiple input transforms
selected by the file metadata and because the aux still needs one regardless: a color chart is
delivered ungraded, never gets the CLF, and still has to reach ACEScg.

**M5 is not blocked by any of this, and it got smaller on 2026-09-12.** An earlier version of
this note told M5 to carry a source encoding mode control from the start. **There is no mode**,
so there is no control: the Settings Color group carries the color session location, the input
transform table and its overrides, the ACES config version and the output transform, and nothing
about which encoding a batch is in.

M5 detail, specified 2026-09-12 against `docs/UI_SPEC.md`, which is the spec for every
row of it. The order is "the window, then the list, then what the list can do, then what a
batch can do", so each chunk has something a person can look at:

| chunk | scope | state |
|---|---|---|
| M5.1 | The shell: `ui/app.py`, `ui/main_window.py`, `ui/theme.qss`, `ui/paths.py`, `core/settings.py`, and the offscreen Qt test harness | **done, 975 tests** |
| M5.2 | The shot list: a model over a `Batch`, section 2's columns, turnover group headers, the three state In/Out display, the status dot and row tints, the search box | **done, 1061 tests.** Read only until M5.3, and **without the frozen columns**, which are M5.9 |
| M5.3 | Editing: shot code, In, Out and Notes in their cells, section 5's input parsing, Ctrl+K skip, per row revalidation, autosave | **done, 1125 tests.** A commit re-runs the row's rules only, and `ui/autosave.py` holds the edits of a batch that has no file yet |
| M5.4 | Batch lifecycle: New, Open, Save, Add Turnover against the source root, the scan off the UI thread, the Issues dock | **done, 1199 tests.** The scan is a `QThread` with a copied probe cache; `Scan` re-tries only the turnovers with no rows (OQ-48) |
| M5.5 | Run and progress: the worker pool driven from the window, the Progress column, the status bar, Stop, the completion banner | **done, 1249 tests.** `ui/runner.py` is a `QThread` over `render.execute`; one 200 ms timer draws everything a run shows; the run writes both spreadsheets |
| M5.6 | The metadata pane, FR-14 and UI_SPEC section 12 | **done, 1344 tests.** `ui/metadata.py` is the field list as a value and `ui/metadata_pane.py` draws it; a right dock, three update signals, and a **Color** section section 12.2 did not have |
| M5.7.1 | The color session reaches the model: `clf.ingest`, `Turnover.color_session_edl`, `ShotRow.approved` and `ShotRow.cdl`, and QC-008, QC-009, QC-019, QC-039 and QC-045 | **done, 1377 tests** |
| M5.7.2 | The Settings page, PRD FR-12, **including the Color group** | **done, 1408 tests.** `ui/settings_form.py` is the field list as a value and `ui/settings_dialog.py` draws it; Output and Advanced are listed and disabled |
| M5.7.3 | `Ingest Color Session` in the window, and what it reports | **done, 1427 tests.** One turnover at a time, the chooser opening where FR-12 remembers, and the report the CLI prints |
| M5.8 | The Log tab and the rotating log file, FR-13 | **done, all three chunks** |
| M5.9 | The frozen left columns: the overlaid second view sharing the model and the selection | **done, 1536 tests.** `FrozenColumns` in `ui/shot_list.py`; one model and one selection between the two views, and the edit is routed rather than the focus followed |
| M5.10 | The run's strip above the list: the thin batch progress bar and the line of text naming the step being done (UI_SPEC 7.1) | **done, 1266 tests.** `ui/run_strip.py` is three states in one band, and the line names the longest running job rather than the newest message |
| M5.11 | A hover tooltip on every toolbar button, saying what it does and, when it is disabled, why (UI_SPEC section 1) | **done, 1509 tests.** `ui/toolbar_help.py` is the wording as a value; one note lands on an **enabled** button, which is Run with no session ingested |

M5.8 detail, specified 2026-09-13 against FR-13. It is three chunks because the
requirement is three things and the first one is not a UI task at all:

| chunk | scope | state |
|---|---|---|
| M5.8.1 | `core/logsetup.py`, the rotating file, and the bridge that gets a **worker process**'s ffmpeg command lines into it | **done, 1443 tests.** `ui/paths.log_dir()`, and `execute` owns a log queue per run |
| M5.8.2 | The Log tab itself: the second tab of the bottom dock, filtered by level, by text and by the selected row | **done, 1467 tests.** `ui/log_view.py`, a locked ring buffer between the handler and the widget, drained on a timer |
| M5.8.3 | The Settings page's **Advanced** section: the log level, and the ffmpeg path override travelling to a worker on the same init channel | **done, 1483 tests.** `settings_form.apply_to_process`, and `ffmpeg.set_override` |

**M5.4 settled four things that should not be re-derived.**

- **Where the scan runs: a `QThread` owned by the window, with a worker `QObject` moved
  onto it** (`ui/scanner.py`). Core stays Qt-free, which is the rule the render pool
  already obeys. Three things cross the boundary and each is handed over rather than
  shared: the worker gets a **copy** of the probe cache and emits a copy back per folder,
  the `Turnover` and its rows are built there and never touched again, and the batch
  itself never goes near the worker. Cancellation is checked between folders only,
  because `scan_turnover` is one call into core that cannot be interrupted part way and
  threading a flag through five core functions to change that would be a worse trade.
- **`Add Turnover` scans the folder it is given straight away; `Scan` re-tries only the
  turnovers that came back with no rows.** A folder that is added and shows nothing until
  a second button is pressed is a dead click, and a turnover that has rows is never
  re-scanned because a scan rebuilds rows and the rows carry the editor's In, Out, shot
  code, notes and skip reasons. The useful version of a re-scan is a merge that keeps the
  overrides, and that is **OQ-48**, new and unasked for.
- **The file a batch is first saved as is what names it.** Found by driving the window
  rather than by a test: a batch made by New is called `untitled`, and the batch name is
  what `exports.report_names` builds the QC log and tracker filenames from. A name
  somebody has already given is never overwritten.
- **A new batch has no file, and closing with edits in hand asks.** Save writes the batch
  itself rather than routing through the autosaver, because Save is the one write the
  editor is waiting on and a failure has to be reported rather than logged and left
  pending. `AutoSaver.adopt` is how the autosaver learns where the file went.
- **`Batch.source_root` is on the batch, not in the settings** (UI_SPEC section 13), like
  `delivery_root` already was, so a second batch on another drive does not move the
  first one's starting point. `AppSettings.last_folder` is the fallback for a chooser
  with no batch to ask, and **nothing anywhere guesses at a Drive mount**.

**The tests grew a `DrivenWindow`**, a `MainWindow` subclass whose every dialog is
overridden to an answer that changes nothing. It is not tidiness: an offscreen modal is a
hung suite rather than a failed assertion, so a test that forgot to stub one would not
fail, it would stop - which is exactly what happened the first time a test opened a batch
whose delivery root did not exist.

**M5.5 settled four more, and they are about where a run's state lives.**

- **The pool is driven from a `QThread` and the jobs are what cross it.** Same shape as
  the scan, same rule: core stays Qt-free and the batch never goes near the worker.
  Pre-flight, planning and `apply_results` all write to the batch, so all three stay on
  the UI thread; `execute` gets a list of `DeliverableJob` and hands back a list of
  `Deliverable`.
- **One 200 ms timer draws everything a run shows.** Progress messages only update a
  `RunProgress`; the status bar, the row bars and the status dots are repainted on the
  timer. A repaint per message is a message per frame per worker.
- **Rendering is a state only a live run can report**, because the statuses on a row are
  not written back until the run ends. `ShotListModel.state_for` is where the run's
  answer and the row's meet, and a live run outranks the recorded status in the Progress
  cell for the same reason.
- **The run writes the two spreadsheets.** Section 7's banner says where they went, so
  the run is what has to put them there. No show to file them under is a refusal, not a
  guess: the banner says nothing was written.

**M5.9 was last on purpose and the reason held.** UI_SPEC section 2 freezes Status, Shot and
Elem while the rest scrolls, and QTreeView has no such thing: it takes a second view overlaid
on the first, sharing the model, the selection and the scroll. Editing, filtering and
selection were all built before it, which is what let it be built once instead of twice - the
two things it had to be fitted around, `ShotListView.moveCursor` and the cell editor, were
both already there to be handed the work rather than reimplemented. The chunk note in section
1 says what it cost and what it settled.

**M5.7.1 is where the color work finished.** The five rules that read `core/clf.py` are
wired, and what a batch knows about its color session is `Turnover.color_session_edl`
rather than a Settings value (OQ-50). Nothing in core had to change for M5.7.2 or M5.7.3
beyond `IngestReport.counts` and `notices()`, which are the words both surfaces report an
ingest in, kept in one place so the CLI and the window cannot drift.

M7 detail, built 2026-09-13. Five files in `build/` and two CI jobs.

| chunk | scope | state |
|---|---|---|
| M7.1 | `build/entry.py`: the frozen entry point and its `freeze_support()` call | done |
| M7.2 | `build/bundle.py` and `build/proingest.spec`: what goes in the bundle, and a shim | done, 19 tests |
| M7.3 | `build/build.py`: PyInstaller, the dmg, the size report | done |
| M7.4 | `build/smoke_test.py`: drive a frozen build through a whole turnover | done |
| M7.5 | `package-linux` and `package-macos` CI jobs, dmg uploaded as an artifact | done |

**Eight things in it that should not be re-derived.**

- **`multiprocessing.freeze_support()` is a no-op on macOS, and the line is still load
  bearing.** CPython's `BaseContext.freeze_support` has a body gated on
  `sys.platform == "win32"`; anyone who checks `build/entry.py` against the standard library
  will conclude the call does nothing and delete it. PyInstaller's `pyi_rth_multiprocessing`
  runtime hook **rebinds the name** to its own implementation, gated on nothing, and that hook
  runs before the entry script. Both halves were proved rather than assumed: the frozen binary
  handed `--multiprocessing-fork` by hand reaches `spawn_main` and dies on the bogus file
  descriptor, and the same argument from source is rejected by argparse with a usage line.
  Two things now hold it, a unit test on the call's position and a smoke test step that fails
  if that usage line comes back.
- **OpenTimelineIO was the one dependency freezing actually breaks, and it needs all three
  kinds of help.** Adapters are found through `importlib.metadata` entry points and JSON plugin
  manifests, so the bundle carries otio's and the CMX3600 adapter's `.dist-info`, their
  manifests, **and their `.py` sources**. The sources are not caution: otio's loader tries
  `importlib.import_module("opentimelineio.adapters.<name>")` and falls back to reading the
  path in the manifest off disk, and the EDL adapter is named `cmx_3600` while living in
  `otio_cmx3600_adapter`, so **for that adapter only the fallback ever works**. Everything
  else - PySide6, numpy, OpenEXR, xxhash, OpenColorIO - needed nothing at all, and OCIO needed
  no data files because the ACES config is compiled into the wheel.
- **The spec file is a shim and that is the point.** A `.spec` is executed rather than
  imported, so `ruff`, `mypy` and the suite never see one, which makes it the worst possible
  home for a decision: a mistake in it does not fail a build, it ships an app with a file
  missing. Everything with a judgement in it is in `build/bundle.py`, which all three do see,
  and `mypy` now runs over `build/` as well as `proingest` and `tests`.
- **`build/` needed an `__init__.py`.** Without one the folder is a namespace package,
  `bundle` is reachable as both `bundle` and `build.bundle` depending on who imports it, and
  `mypy` refuses to check a file it can reach under two names. Every script and the spec now
  import it the same way, `from build import bundle`, with the repo root on the path.
- **The Linux build is not a product, it is a test of the spec.** Nothing ships from it. It
  exists because a lost hidden import or an uncollected manifest fails a Linux build exactly
  as it fails a macOS one, and `MAC_SESSION.md` names discovering that on a rented Mac as the
  expensive way to learn it. The whole thing was built and smoke tested here before the CI
  jobs were written, which is why M7 landed green rather than being pushed hopefully.
- **The dmg is `hdiutil`, not `create-dmg`, and PACKAGING.md used to say otherwise.** The only
  part of create-dmg the tool wanted was drag-to-install, and that is one `/Applications`
  symlink in a staging folder. Doing it this way means the runner installs nothing through
  Homebrew to package a build, and there was never a background image in this repo for
  create-dmg to place.
- **The ffmpeg pair is collected as `binaries`, not as `datas`.** PyInstaller lays binaries out
  the way the `.app` needs and re-signs them ad-hoc after rewriting their load commands, which
  the arm64 kernel requires of anything it executes. That replaces their Developer ID
  signatures, which costs nothing while the app itself is unsigned (OQ-9). They are collected
  on macOS only: they are arm64 Mach-O and `core/ffmpeg.py` skips them elsewhere, so a Linux
  build would be carrying 132 MB it could never run. `build/build.py` refuses a macOS build
  when they are absent, because PyInstaller would only warn and the app would install, start,
  and fail on its first probe.
- **Size: 251 MB installed on macOS and a 110 MB dmg**, measured by CI on the arm64 runner;
  236 MB installed on Linux for comparison. PRD section 8 budgets under 300 MB for the
  *installer*, so the dmg is what it is read against and it sits at about a third of it. The
  build prints both into the run summary and prints the verdict, and does not fail on it: what
  to drop when PySide6 gains a megabyte is a person's decision, not a red `main`. The packaged
  app answered `--version` in 0.8s against PRD section 8's five second first launch, on a runner
  rather than the target.

**One thing M7 left open, and one it answered.** There is **no application icon**, so the
bundle carries PyInstaller's default.

**OQ-52 is answered: the identifier names nobody.** It was raised as a placeholder because
PACKAGING.md specified `com.<studio>.proingest` and no studio name exists in this repository.
The user then settled it the other way on 2026-09-13: **the studio is not to be named in
anything that ships.** That needs no compromise, because an identifier only has to be unique
and permanent, and **Apple does not verify that whoever registers one owns the domain in it** -
the reverse-DNS form is collision avoidance, not a claim that has to be true. So it is
`io.github.shango.proingest`, the standard form for a project whose only namespace is its
repository. What still matters is the second half of the original question: **do not change it
once a build has reached the editor**, because macOS keys folder access grants and its own
application register off it, and because notarizing under OQ-9 would bake it in. Settings,
window state and logs are unaffected either way, since `ui/paths.py` builds those from the
application name.

M9 detail, asked for 2026-09-12 and specified against PRD FR-17. It is the first milestone
whose deliverable is not code, and it is deliberately separate from M8.4: M8.4 is what the
studio keeps about the **build**, and M9 is what somebody reads to **use the tool**.

| chunk | scope | state |
|---|---|---|
| M9.1 | Install guide: the dmg, the quarantine bit and Gatekeeper (OQ-9), first run, where settings and logs live | **built 2026-09-14**. `docs/guide/install.md` |
| M9.2 | Quickstart: one turnover from Add Turnover to the exports, about a page | **built 2026-09-14**, 4 tests. `docs/guide/quickstart.md`. Images wait on the Mac |
| M9.3 | The reference guide, one section per surface: the list and its columns, editing, the Issues dock, the run, Settings, the log, the metadata pane | **built 2026-09-14**. `docs/guide/reference.md`, with the button table pinned to `ui/toolbar_help.py` by test |
| M9.4 | The screenshot harness: builds a demo batch, grabs the window, writes the files the guide references. Drafted on Linux, **shipped set taken on the Mac** | **built 2026-09-13**, 8 tests. `python build/screenshots.py`, seven pictures. Images on the Mac |
| M9.5 | The document itself: one source, printed to PDF and pasteable into Google Docs whole (OQ-49) | last |

**Three things about M9 that are decisions rather than tasks.**

- **The screenshots come from a harness, not from a person with a screenshot key.** A guide
  illustrated by hand is a guide that goes stale silently the first time a column moves. A
  script that builds a demo batch and calls `QWidget.grab()` makes a changed interface a
  re-run. It also fixes the data problem: the demo batch is the synthetic `MELT` show the
  fixtures already build, so no production shot code, shooter name or Drive path is in a
  document that gets emailed around.
- **The shipped images have to come from the Mac** even though the harness runs headless on
  Linux, because a guide showing a Linux font stack and Linux window furniture is a guide to a
  tool the editor does not have. Linux images are fine for drafting the layout. `MAC_SESSION.md`
  carries the line.
- **One source, not two exports.** OQ-49 asks the user which form they want and the default is
  one HTML file in the repo with the images embedded: it prints to PDF and pastes into Google
  Docs whole, images included, which is the only shape that satisfies "a pdf **or** a file that
  can be pasted into google docs" without maintaining two.

M3 detail:

| chunk | scope | state |
|---|---|---|
| M3.1 | `exr.write_frame`, `exr.read_pixels`, `core/resize.py` | done, 45 tests |
| M3.2 | container decode to numpy frames in `core/ffmpeg.py` | done, 25 tests |
| M3.3 | `core/render.py`: execution, atomic writes, checksums, copies | done, 35 tests |
| M3.4 | pool, progress, cancellation, `proingest run` CLI | done, 30 tests |
| M3.5 | ref mp4 encode, audio muxed, frame count verified | done, 23 tests |

The stringout moved off this table: it is M6 and always was. The M3.5 row said "ref
mp4 and stringout" and that was a mistake in the row, not a change of plan.

Tests by file: qc 195, ui_shell 130, naming 115, shot_model 92, render 75, clf 73,
planner 66, metadata 57, frames 55, media 46, models 45, shot_list 43, ffmpeg 43,
color 40, timeline 37, exr 37, scan 36, cli 32, runner 29, settings_page 28, exports 28, bundle 19,
issues 22, batchfile 18, resize 16, settings 16, camdata 12, scanner 11, autosave 11.
1408 in total, counted rather than carried forward.

---

## 6. Decisions taken

**The color pipeline (respecified 2026-09-11, nothing built).**

`docs/COLOR_AND_FORMAT.md` section 1 is the spec and is not repeated here. What belongs here is
why each choice was made, so it is not relitigated by someone reading only the code.

**This spec has been rewritten twice in one day and both rewrites were the user correcting a
premise, not a design changing its mind.** Section 1 of this file has the table. The mechanics
were right both times; what was wrong was who authors color and when.

- **Color is authored in a Resolve session, not in this tool, and that deletes a feature
  rather than moving one.** The morning's spec had four per clip sliders as an AD notes layer
  on top of the shooter's CDL. The AD's notes now go into the color session with the AD in the
  room, and come back in the CLF. Two places to author a grade is two answers to a question
  that can only have one, and the session is the one with the colorist and the reference
  monitor. QC-037 and OQ-32 retired with the sliders.
- **The plate is graded, which reverses 2026-09-11 on its own terms.** That spec refused a
  graded plate because a baked grade stops matching when the grade moves in the DI. This
  workflow finishes the DI **before** the turnover is ingested, so there is no later grade for
  the plate to stop matching, and the objection expires rather than being overruled. The half
  of it that survives is a requirement on the CLF, not a reason to refuse: it must end in scene
  linear ACEScg with **no display rendering**, or the delivered EXR is display referred and says
  it is linear. QC-039. That failure is invisible on a monitor and expensive in a comp, which is
  why it is an error and why the tool probes rather than trusting a filename.
- **The CLF is applied and the CDL is recorded, and carrying both is not redundancy.** They come
  out of the same session and they answer different questions. A CDL can say only slope, offset
  and power per channel plus one saturation, so a grade containing a curve, a log wheel or a hue
  versus saturation curve, all ordinary primary tools, would arrive silently incomplete; the CLF
  carries all of it, which is why it is the thing applied. The CDL goes in the EXR header as the
  readable version, for the person or the facility that has neither the session nor an OCIO
  install. **Where they disagree the CLF is what is in the pixels**, and the header says so.
- **The CLF hash is what identifies the grade.** A re-exported and redelivered CLF has a
  different hash, so the deliverables rendered from the old one stay findable afterwards. That
  is the whole reason a graded plate is auditable at all.
- **One studio standard log encoding, and it is worth defending.** The user's first description
  of the workflow said "log encoded ProRes per shot", which was read as camera original, and a
  whole per shot IDT apparatus was specified: a sidecar IDT field, a Resolve to OpenColorIO
  name map, QC-038 on an unknown name, two open questions. The user corrected it within the
  hour and all of that was deleted. **One encoding on every file means one input transform
  forever**, and the camera specific work stays in the shooter's Resolve project where the
  camera metadata actually is. If a future session finds itself building a table of IDT names,
  it has taken a wrong turn. Which encoding it is, is OQ-39; ACEScct makes the transform
  identity, because the color session's CLF starts there.
- **The viewers are gone, and the trimming they were attached to is not.** The user removed the
  three viewers hours after specifying them that morning. The thing they existed for, judging
  a cut point on a picture, moved to the color session, which has the AD in the room, a real
  viewer and a calibrated monitor. What stayed is In/Out editing in the list, deliberately, as
  **the quick one-off**: the trim that would otherwise mean asking Ben to reopen Resolve and
  export a new EDL for one shot. That framing matters more than the feature, because it is the
  difference between an exception and a second editing surface.
- **A trim is safe against the grade, and that is why the exception is affordable.** A CDL is
  one set of numbers for the whole shot rather than a curve over time, so moving In or Out
  carries it unchanged. The single caveat is that extending into the handles applies the
  approved grade to frames nobody saw in the session.
- **QC-045 is new rather than QC-035 being redefined.** There are now three In/Out states worth
  distinguishing: what the shooters delivered, what Ben and the AD approved, and what actually
  rendered. QC-035 already meant the first against the last and is implemented, so it keeps its
  meaning; QC-045 reports the middle against the last, at warning severity, because a delivered
  shot that is not the shot the AD signed off is a louder fact than an editorial trim. The QC
  log's Shots sheet carries all three columns.
- **The list is the only surface that writes to a row again.** No viewers, no color controls,
  no editable metadata pane. That was the original design, was briefly untrue on 2026-09-11 when
  the viewers were given trim buttons, and is true again. It is worth stating because FR-5 spent
  a day carrying an explicit exception to it.
- **The stringout is dropped and M6 with it.** The color session exports a reference QT with
  the look and burn-ins. Three artifacts claiming to be the stringout is two too many. What it
  gives up is real and is recorded in PRD FR-9: the tool's would have been the only one cut to
  the **edited** In/Out, since the session's QT and the shooters' offline are both cut to the
  turnover as delivered. If the vendor turns out to need that, it comes back as a milestone.
- **Rendering now depends on something that is not media.** A batch scans and reviews without a
  color session and cannot render final deliverables without one (QC-008, QC-009). That is a
  new shape for the user flow, written into PRD section 6 as its own step, and it is why Run
  can be blocked by something with nothing wrong with the pictures.
- **QC IDs were retired rather than repurposed.** QC-006, QC-007, QC-017, QC-037, QC-140 and
  QC-141 stay in the table marked RETIRED with what they used to mean. Reusing an ID would make
  an old log line resolve to the wrong rule, and the whole reason the IDs are stable is that
  they turn up in spreadsheets that outlive the code.
- **OpenImageIO stays out.** The proposed workflow wrote EXRs with OIIO. `core/exr.py` already
  writes AP1 chromaticities, DWAA, timecode and arbitrary named attributes through the
  `OpenEXR` bindings, with 45 tests behind it, so OIIO would be a second large dependency
  inside a 300 MB installer budget in exchange for no capability. DWAA 45 stays the default
  over PIZ for the same kind of reason, and is OQ-36 rather than closed.
- **Tetrahedral interpolation is specified, not defaulted.** Trilinear is the default in
  several tools, it is visibly worse on saturated color, and it is a one word difference that
  nobody notices being wrong. It is stated for both the OCIO transform and the ffmpeg `lut3d`.

These carry over from 2026-09-11 unchanged, because they never depended on where the grade came
from:

- **ACEScg over scene linear Rec.709, because of negatives.** Converting a wide gamut camera
  image into 709 primaries pushes saturated color out of gamut, where it becomes negative
  float, and negatives misbehave in comp. Resizing a linear image in too small a gamut
  manufactures them on its own, and this tool resizes every plate to HD. AP1 is wide enough
  that the question does not arise. ACES has an entire Reference Gamut Compression spec because
  of this problem; picking AP1 avoids needing it.
- **The viewing LUT now has one consumer, and it survives anyway.** It was justified as one
  definition shared by the encoder and the on-screen viewers, so the two could not drift, which
  was a good argument until the viewers were removed. What holds it up now is duller and still
  sufficient: ffmpeg has no OCIO filter and does have `lut3d`, so baking the transform to a cube
  is how an OCIO result reaches the encoder at all, and it is what keeps the reference a single
  pass with no frames crossing into Python. If a viewer returns in v02, the cube is the thing to
  hand it, and the original argument comes back with it.
- **The view branch stays bounded until the final encode**, because everything before the
  output transform happens in ACEScct. swscale clamps float to 0..1, so this is what lets
  ffmpeg keep doing the reference resize in a single pass with no frames crossing into Python.
  The plate branch is unbounded and resizes in numpy, which is what `resize.py` is for.
- **OCIO's packaging objection was checked and does not exist.** 5.7 MB arm64 wheel, built-in
  configs so nothing ships on disk, Windows wheel available for v02. The alternative considered
  was `color-science`; OCIO wins because it also loads a CLF and does ACES properly rather
  than just the curves.

**Phase B verification, where it runs and what it keeps (M4.2).**

- **It runs inside the worker, right after the atomic rename.** `render_job` calls
  `qc.run_phase_b` before it returns, so a Deliverable that comes back `done` has been
  checked and a caller never has to remember to verify. The two rules that cannot run
  there, QC-150 and QC-151, run in `render.apply_results`: one asks whether a whole row
  landed and the other reads every name in the batch, and a worker sees one job.
- **A failed check keeps the file and writes a `.failed` sidecar.** That is the opposite
  of a render failure, which leaves nothing at all, and the difference is deliberate: a
  file that failed a check is evidence someone has to be able to open, a file that was
  never finished is garbage. The marker is the one `batchfile.reconcile_with_filesystem`
  already looked for, so a crash straight after the check still reopens as failed.
- **`run_phase_b` takes the job as well as the deliverable.** ARCHITECTURE.md calls it
  `qc.run_phase_b(job)`; QC-106 and QC-120 compare against checksums the writer recorded,
  which a job cannot know. The useful consequence is that every check can be cornered by
  handing it a job that disagrees with a real file, which is how QC-111 to QC-114 are
  tested without fabricating a broken encode.
- **One result per rule for a sequence, naming the first offender.** A sequence whose
  every frame is the wrong compression is one defect. 240 identical rows would bury the
  rest of the report, and the name of one bad frame is what someone actually needs.
- **QC-111 decodes rather than reading the index.** The render already compared
  `container_frame_count`; an index can claim 240 over a file that stops at 12, and the
  delivered reference is what the vendor plays. QC-115 reads the box order for the same
  reason: `-movflags +faststart` is a request, and a trailing moov plays locally and
  stalls over a Drive link.
- **QC-121 is an error only for extracted audio.** A wav source is delivered as a byte
  copy per COLOR_AND_FORMAT section 3, so a 24 bit source delivers 24 bit by design and
  failing it would fail a deliverable that is exactly what the spec asks for. QC-044
  already warned about it at scan time. `docs/QC_RULES.md` said error unconditionally and
  was corrected.
- **`file_digest` moved from `render.py` to `qc.py`**, where the checks that compare
  against it live. `render.file_digest` stays as the same object under the old name, so
  nothing that called it had to change.

**The phase A rule registry, and what scopes a rule (M4.1).**

- **Rules are scoped by what the row is, in one place.** `qc.is_picture_row` and
  `qc.is_plate` decide it and nothing else does. An aux still is a single frame at its
  own size, so the resolution, range, handle, duration and timecode rules skip it; only
  the plate owes audio (QC-040) and side files (QC-050, QC-051), because only the plate
  delivers them. Firing QC-033 on every color chart in a turnover would bury the
  warnings the editor is actually meant to read.
- **Every threshold lives in `qc.RuleSettings`, never as a literal at the point of use.**
  It maps one to one onto FR-12's Rules section, round-trips through
  `Batch.settings_overrides["rules"]`, and **refuses an unknown key**: a typo in a
  settings file that silently changed nothing is the failure mode that costs a whole
  delivery. `proingest scan --rules <json>` is the headless way in until M5's Settings
  page exists, and it saves what it read into the batch so a later run or QC applies the
  same numbers the scan did.
- **The rules that touch the disk are a separate pass, `qc.preflight`.** Model rules
  re-run after every edit and must stay cheap; QC-022, 052, 054, 057, 062 and 063 cost
  stat calls, an EXR header read and an ffmpeg invocation, and their answers change
  without the model changing. `proingest run` calls preflight once, prints what it found,
  and stops only on a batch-scope error: a turnover with no lens grid is a warning the
  editor reads, not a reason to render nothing.
- **QC-022 is pure even though it lives in preflight.** `check_source_codec` takes the
  decoder set as an argument, so it tests headless like every other rule; preflight is
  merely the only caller that knows to ask ffmpeg. An ffmpeg that will not answer yields
  an empty set and the rule falls silent, because failing every row in the batch over a
  build detail is worse than missing one undecodable file.
- **QC-062 is batch scope and tolerates a root that does not exist.** `docs/QC_RULES.md`
  said row scope and was corrected. There is one delivery root, the run creates every
  folder under it, and a per-row check is N stat calls on a network mount for one answer.
  The write probe goes to the nearest existing ancestor, because the root itself is
  usually the thing about to be created.
- **Fixture media had to stop pretending to be clean.** A 64x36 four frame turnover
  legitimately fails QC-023, QC-030 and QC-033 now, and the honest fix was to give the
  tests real settings (`tests/fixtures/media.py::SMALL_RULES`) rather than to soften the
  rules. `make_turnover(side_files=True)` writes the HDRI and camData a plate is supposed
  to arrive with, off by default so the side file tests can still place their own.

**Apple Silicon only, Windows 11 a v02 intention (OQ-24, confirmed 2026-09-10).**

- The arm64 bundle stands. No universal2 build, no second lock entry, no installer budget
  spent on an Intel Mac that is not in scope.
- **No runtime architecture guard, deliberately.** macOS refuses to launch an arm64-only
  `.app` on Intel with a better message than this tool could print. The leak is running
  from source on an Intel Mac: `resolve_tool` tests `is_file`, not whether this machine
  can execute the file, so the first ffprobe call fails with `Exec format error`. A
  developer's problem on a machine confirmed not to exist.
- The v02 Windows build will have to revisit `BUNDLED_PLATFORM`, which is pinned to
  `darwin`, and `_platform_binary`, which already knows about `.exe`. That is why the
  `.exe` branch stays rather than being cleaned away as dead.

**Audio runs cut point to cut point (OQ-27, answered 2026-09-10).**

- If a clip has audio the wav starts where the picture starts and ends where it ends.
  `render._audio_skip` assumed exactly that and is confirmed rather than changed.
- **The half that mattered was "ends with".** The wav does not run past the delivered
  range, so extending Out into the handles outruns it, and FR-5 says extending Out is how
  a shot gets longer. `-shortest` ends the output at whichever stream finishes first, so
  that truncated the picture: 24 frames asked for, 12 delivered, measured. The M3.5 frame
  count check caught it, but it would have failed a legitimate render.
- `-af apad,atrim=duration=<seconds>` is one idiom, not two options, and **neither half
  is about the other stream**. The pad makes the audio endless, so a wav the picture
  outruns becomes silence, which is the honest answer for a shot extended past the sound;
  the trim cuts one that overruns back to the delivered range. Both directions are pinned
  by tests. **It was `apad` and `-shortest` until 2026-09-12**, and `-shortest` is a
  heuristic: it lets audio buffer ahead of a video stream still inside a filtergraph, by
  a margin that varies with the ffmpeg version. M4.5.4 put a `lut3d` in that graph and
  ffmpeg 9.0.1 delivered 0.98 seconds of sound against a third of a second of picture.
  The duration is computed from integer frames and the exact rational rate, divided only
  at the ffmpeg boundary, so 23.976 cannot drift over a long shot.
- QC-043 now has an expectation rather than a guess, and the same warning means two
  different things: before an edit a malformed turnover, after an edit the editor's own
  trim, since the wav deliverable is a byte copy and is never trimmed.

**The lens grid is manual in v01 (OQ-20, answered 2026-09-10).**

- It arrives as **a folder in the turnover package**, not a clip on the timeline, and the
  editor moves it to the delivery root and renames its files themselves. The tool neither
  plans nor writes one.
- **The folder half is what dissolved the question.** All three undecided things assumed a
  timeline clip. The scan iterates clips, so it will never meet a lens grid and the QC-010
  it was supposedly going to raise cannot happen; and with no deliverable planned there is
  no show to file it under and nothing to version. That entry was carried for weeks on a
  premise nobody had checked.
- Not silent, in two places, because the studio's sheet marks the lens grid **Required**
  and an unreminded manual step is a forgotten one. QC-054 is reworded from "clip" to
  "folder" and stays a warning for a turnover that has none; **QC-057 is new**, info, for
  a turnover that has one. Neither is implemented: both are M4 with the rest of the
  registry.
- `naming.lens_grid_png` and `naming.parse_lens_grid_name` stay, built and tested. They
  are the spelling the editor now types by hand, and a tool that can check a name it no
  longer writes costs nothing to keep.

**The tool asks where the files are; it does not look (OQ-25, answered 2026-09-10).**

- The editor points at a **source root** and a **delivery root**, a folder chooser each, and
  both happen to be on a Google Drive mount. Nothing probes
  `~/Library/CloudStorage/GoogleDrive-*/My Drive` or `/Volumes/GoogleDrive` any more, and
  first run detects nothing. A dialog opens at the last used folder.
- **This deleted planned work rather than adding any.** The discovery only ever existed in
  the docs, written from Google's published conventions rather than from a machine anyone
  had seen, and no code was built for it. The CLI already takes a turnover folder and a
  `--delivery-root`, which is the same shape. UI_SPEC section 13 has the spec; the metadata
  pane stayed section 12 so the cross-references in four files still point at it.
- A wrong default is worse than none: probing would have opened the dialog somewhere
  plausible and empty on a machine where the guess missed.
- **"Source root" was read as the folder turnovers are added from, not as a replacement for
  picking them.** Multi-turnover batches are untouched and adding one from outside the root
  just moves the root. Flagged to the user as an assumption; it is a two line change.
- **It does not settle FR-2.** See section 9: a Windows shooter's OTIO carries `G:\...`
  paths regardless of where the editor's Drive is mounted.

**The reference encode is one ffmpeg pass over the source, not a decode and re-feed.**

- The raw path pulls frames into this process because it has to: EXR output goes through
  the OpenEXR bindings, and swscale would clamp float to 0-1 on the way. An mp4 has no
  such need. x264 wants every frame anyway, so decoding into numpy first would copy 95 MB
  a frame across a pipe to hand straight back. `ffmpeg.encode_reference` runs one command.
- **The price is paid in two places, and both are real.** A reference reports no progress
  between its start and its finish, and a cancelled run waits for an encode already in
  flight rather than stopping it. Both are in section 9; neither is worth a frame-by-frame
  pipe, and `-progress pipe:1` would buy the first back on its own if it is ever wanted.
- The seek is `decode_command`'s, unchanged: `-start_number` for a sequence, the
  frame-counting `trim` for a container, never `-ss`. Section 7 has the two traps that
  come with using it for an encode rather than a decode.
- **Superseded by M4.5.4:** the transfer used to come from `color.display_transform`, which
  returned a linear-to-sRGB filter or None. There is no such function now. The color that
  reaches ffmpeg is one baked cube applied with `lut3d`, built by `render._view_lut` from the
  shot's own chain. The scale still runs before it, so the downscale sees the log values, which
  are bounded the way swscale needs them (COLOR_AND_FORMAT sections 1 and 4).
- Audio is a second input, AAC 192k, cut to the picture with `apad,atrim`, and **seeked by
  the in-point offset** so the sound stays with a trimmed picture. That the wav starts
  where the picture media starts is an assumption, logged as OQ-27.

**Witness cam is a normal deliverable (confirmed by the user 2026-09-10).**

- The spec PDF lists the two `wit` raw rows with a bare filename, no frame range and no
  subfolder columns, where every other raw sequence row has all three. It reads as though
  witness cam were a single file, or delivered under some different rule. It is not. `wit`
  is treated exactly like any other clip on the timeline: the same four picture
  deliverables as `cp`, `el` and `re`, no audio, and a sequence for its raw outputs.
- **Nothing was built for this.** The planner type table already gave every element type
  the four picture deliverables, so the answer matched what was there. The value is in not
  re-deriving it: the PDF gap looks like it means something, and the next reader who finds
  it would go looking. NAMING_SPEC section 3 and the OQ-5 row now say so, and
  `tests/test_planner.py::TestTypeTable` pins both halves.
- The 2161/2162 heights in that table are still real typos, treated as 3840x2160.

**Platform: v01 is macOS on Apple Silicon (changed 2026-09-10).**

- The primary user is on a Mac. Windows moved to the v02 backlog, swapping places with the
  macOS build that was sitting there. Confirmed with the user: macOS only for v01, Apple
  Silicon, **no Apple Developer account**, and **no Mac available to build or test on**.
- **The switch was cheap, and the reason is worth keeping.** Core never imports Qt, uses
  `pathlib` throughout, and had no win32 API anywhere; the process pool already used the
  spawn context on every platform; `media.url_to_path` already handled both `file:///G:/...`
  and `/Volumes/...`. The whole of M1 to M3.4 needed exactly one code change, the
  `sys.platform` guard in section 3. Everything else was docs. The discipline in CLAUDE.md
  paid for itself here.
- **ffmpeg had to be re-sourced entirely.** gyan.dev publishes Windows builds only, which
  was checked rather than assumed: 419 assets across the 100 most recent releases, none
  macOS. v01 now bundles the martin-riedl.de macOS arm64 GPL v3 build of ffmpeg 9.0.1.
  `build/ffmpeg.lock.json` went to schema 2 to describe per-download archives, because the
  new source ships ffmpeg and ffprobe as separate zips rather than one archive with members.
  Full rationale and the rejected alternatives are in `proingest/resources/ffmpeg/PROVENANCE.md`.
- **The bundled ffmpeg features were verified by reading the binary, not by running it**, since
  an arm64 Mach-O will not execute on this machine. The configure line, the symbol table and
  the linked frameworks confirm libx264, libzimg, libfreetype and `h264_videotoolbox` are
  compiled in. That is strong evidence, not proof the encoder opens on real hardware. OQ-23.
- **NVENC is gone and is not being replaced in M3.** `has_nvenc()` is dead code. VideoToolbox
  is the macOS equivalent but has no CRF and an uncalibrated `-q:v` scale, so shipping it
  would mean shipping a quality setting nobody has measured. Software x264 CRF 18 is what the
  spec pins and it is deterministic, which QC-106 depends on. Hardware encode is an M5
  Settings toggle at the earliest.
- **Gatekeeper is the one place macOS is genuinely worse.** OQ-9 was a shrug on Windows (a
  SmartScreen warning) and is a blocker here: an unsigned, un-notarized, quarantined `.app`
  is refused outright. The bundled ffmpeg binaries are themselves Developer ID signed with
  the hardened runtime (`CS_RUNTIME`, read out of their code directory), so they are fine;
  ProIngest's own bundle is the problem. Decide before handover, not at handover.

**Color (OQ-17, answered by the studio 2026-09-10). SUPERSEDED 2026-09-11, twice.**
Kept as the record of what M3 was built against and why its reference encodes looked the way
they did. The live policy is COLOR_AND_FORMAT section 1: a studio standard log source, a CLF
per shot applied, a graded ACEScg plate. **Nothing in this block is still in the code.** The
display referred premise it describes lived under a fence in `core/color.py` until M4.5.4
deleted it along with `TestSupersededDisplayEncode`.

- Everything the shooters deliver today, **EXRs included, has the sRGB curve baked in**.
  The source is display referred, not scene referred. The EXRs are expected to become
  scene linear sRGB later, so `core/color.py` holds a two-value setting rather than a
  constant, defaulting to `srgb_display`.
- The reference encode is the thing that depends on it, and it is inverted from what
  the docs originally assumed: a baked source gets **no** transfer, a scene linear
  source gets the linear-to-sRGB curve. Both outputs are tagged the same (`bt709`
  primaries and matrix, `iec61966-2-1` transfer); only the work to get there differs.
  Getting this backwards does not fail loudly, it just washes out or crushes every
  reference deliverable. Read it from `color.display_transform`, never re-derive it.
- Raw EXR output is untransformed either way and states which it is in
  `proingest/colorspace`. The attribute labels the file; it never claims a conversion.
- The HD downscale runs on the delivered values, curve and all. Resampling in linear
  light would be defensible for a display referred source, but ffmpeg's `scale` on the
  container path is gamma-unaware, so linearizing only the EXR path would make the two
  paths disagree.

**Frame rate.**

- **The timeline rate is authoritative.** Shooters set all footage to 24 fps in Resolve
  before exporting, so the timeline is what the media is played at. `MediaInfo.rate` is
  that effective rate and drives all frame math and timecode conversion.
  `MediaInfo.stated_rate` records what the media itself claims, purely so QC-026 can
  report a disagreement. Nothing computes with it.
- A frame count is counted at the file's own rate, because a file holds the frames it
  holds.
- Timecode counts at `nominal_rate(fps)` (23.976 counts at 24). The float fps is a
  playback rate and never enters frame math.

**Versioning.**

- Version is scoped to the **shot folder**, not the individual deliverable. NAMING_SPEC
  section 4 said "per shot" and section 7 said "the kind being planned", which
  contradicted each other; section 4 won because it is the half that explains why
  (partial version sets confuse downstream), and section 7 was corrected. Consequence:
  a shot whose `cp01` shipped at v01 starts its `pl01` at v02.
- Version is resolved at plan time, immediately before a run, never at scan time.
  `plan_batch` replaces each row's deliverable list, so recorded render state belongs
  to the version that produced it.

**Running a batch (M3.4).**

- **The pool uses the spawn context on every platform**, not just where it is forced.
  macOS, now the target, spawns by default, so spawning on the Linux dev machine too
  means the pickling constraints are identical in testing and in the field. A job that
  only works under fork would otherwise pass every test here and fail on the user's
  machine. This was written when Windows was the target and needed no change when it
  stopped being one, which is the whole argument for the choice.
- **A failed job is a result, not an exception.** `execute` returns one Deliverable per
  job whatever happened: `done`, `failed` carrying QC-100, or `skipped` when cancelled.
  One bad row must not stop a 100 shot run. Results come back in job order, not
  completion order, so a caller can line them up against what it planned.
- **QC-100 is new**: "render did not complete". Every other QC-1xx is NA when it fires,
  because there is no file to check. It is also the exception to the phase B rule that a
  failed deliverable keeps its file with a `.failed` marker: a render failure leaves
  nothing at all, by design.
- Progress and cancellation cross the process boundary as a `multiprocessing.Queue` and
  `Event` handed over in `initargs`. That is the only way: a Queue cannot be pickled
  through a task submission, only inherited at process creation. `render_job` itself
  takes two plain callables instead, so it stays free of multiprocessing and both hooks
  are unit-testable without a pool.
- `on_progress` is called on a drain thread in the **calling** process, so a UI callback
  marshals to the main thread the way it normally would.
- `DEFAULT_WORKERS` is 4, capped rather than one per core: each worker may run its own
  ffmpeg and ffmpeg is already multi-threaded, so more mostly buys contention. Tuning it
  against a real turnover is M8.

**Rendering (M3.3).**

- **A deliverable either exists complete or does not exist.** Every job writes to
  `job.temp` and renames on success, and every failure path discards the temp. A render
  failure therefore leaves nothing at all. That is deliberately different from a phase B
  QC failure, which QC_RULES says keeps the file for inspection with a `.failed` marker:
  a file that failed a check is evidence, a file that was never finished is garbage.
- **An occupied destination is refused, never overwritten.** The planner resolves a free
  version immediately before the run, so a destination that already exists means a
  concurrent run or a bug. A delivered frame is not ours to replace.
- `Deliverable.frame_checksums` holds the per frame xxhash64 QC-106 needs; `checksum`
  stays the whole file digest a single file gets. The field is additive with a default,
  so `SCHEMA_VERSION` stays 1: bumping it would reject every existing `.pibatch` with no
  migration, for a field an older file simply does not have.
- `DeliverableJob` gained `source_size`, `rate`, `source_start_frame` and
  `source_start_timecode`. Reprobing in the worker was the alternative, and it would let
  the render disagree with the scan about the source.
- Source timecode counts from the **media start**, not from the In point:
  `frames.timecode_frames_for(source_frame, source_start, source_start_timecode)`. A
  sub range starting at 1004 of a sequence that starts at 1001 carries start TC plus 3.

**Model and structure.**

- Models are plain dataclasses with explicit dict conversion, not pydantic, so core
  stays dependency-light and `mypy --strict` clean.
- Shot number and element index stay strings so leading zeros survive.
- Job kinds reuse `naming.parse_output_name`'s vocabulary, so QC-151 in M4 is a direct
  equality between the planned kind and the parsed filename rather than a translation
  table. `tests/test_planner.py::TestOutputNamesReadBack` already asserts it.
- Audio format is left flexible on purpose. Sample rate, bit depth and channel count
  are not constrained; what matters is whether it syncs, which is QC-043.
- `core/qc.py` exists early holding only the rate and sync rules. Rules there are pure
  functions of the model and re-run after every edit; `apply_row_rules` owns only the
  IDs it produces, so results raised during the scan survive. `planner` follows the
  same discipline for QC-056 and QC-060.

---

## 7. Findings worth keeping

**The status dot was never drawn, and the suite was green.** Found on 2026-09-13 by
building M9.4's screenshot harness and looking at the picture it took. `QTreeView` takes
its indentation out of the **first column**, not out of the row, and a shot row sits two
indents in: one for its turnover's branch arrow and one for itself. The status column was
30 pixels and the indent is 20, so `visualRect` for a shot's status cell came back with a
**negative width** and Qt drew nothing - no dot in any of section 3's seven states, and
nothing to click for section 3's "clicking the dot focuses the Issues dock" either.
Every test that asked the *model* for the decoration got its pixmap, which is why nothing
failed. `STATUS_WIDTH` is now derived from `INDENT` and the dot's size, `INDENT` is set on
both views explicitly because Qt's default is the style's to choose and a Mac that
indented further would take the room away again, and three tests assert the view's
geometry rather than the model's answer. **The general lesson is the one M9.4 was built
on**: a headless suite can assert everything about a widget except that it is visible, and
a harness that takes a picture is the cheapest thing that closes that gap.

**Three ways a reference encode goes wrong without failing.**

- **A sequence input has no frame rate, and image2 invents 25.** Every reference built
  from an EXR or DPX sequence would play 4% fast with nothing in the log. `-framerate` is
  passed before the input from the timeline rate, as an exact rational: 23.976 is
  24000/1001, and a decimal there drifts against the timecode.
- **`trim` keeps the source timestamps.** The first delivered frame lands at its original
  offset, so the mp4 opens with a gap that long. Measured on four frames at 24: 0.25s of
  container against 0.17s of picture. `setpts=PTS-STARTPTS` follows every trim.
- **ffmpeg exits 0 when the source runs out before the range does.** Asked for 100 frames
  of a 4 frame plate it writes 4, says nothing, and the deliverable would be recorded as
  done. The raw path already counted what it wrote; the encode now reads `nb_frames` back
  off the container (`ffmpeg.container_frame_count`, the index rather than a decode, which
  on a 4k reference is the difference between nothing and minutes) and refuses a short
  file. Pinned by a test.

**A mov's timecode track rides along into the reference.** `-map 0:v:0 -an` drops the
audio but the mp4 muxer still writes a `tmcd` data stream from the source timecode. That
is useful rather than not, but a test asserting "one stream" will fail on it.

**OpenEXR bindings.**

- `OpenEXR.File(header, channels)` takes the header **first**.
- **DWAA is lossy.** At level 45 a frame comes back about 0.1% off proportionally at
  every brightness (0.5 -> 0.0005 out, 64.0 -> 0.0625 out). "Pixels in, pixels out"
  means no color transform, not a byte copy. QC-106 hashes the written file rather
  than comparing pixels, which is sound because the encoder is byte-deterministic for
  identical input. Both facts are tested.
- The bindings **cannot write a `Rational` attribute**, so `framesPerSecond` cannot be
  written correctly. An int or string is accepted under that name but is the wrong
  attribute type for a reader expecting a rate, so output carries a per-frame
  `timeCode` and no rate. Reading a rate still works, which is all QC-026 needs.
- `chromaticities` wants an **8-tuple** (red, green, blue, white). The binding's error
  message says "expected a 6-tuple", which is wrong and cost a few minutes.
- `OpenEXR.TimeCode` has no four-argument constructor: build an empty one and assign
  `hours`, `minutes`, `seconds`, `frame`.

**ffmpeg and ffprobe.**

- ffmpeg *does* have an `exr` encoder, contrary to what CLAUDE.md said. It only offers
  none/rle/zip1/zip16 and no `timeCode` attribute, so the OpenEXR bindings are still
  the right call. CLAUDE.md corrected.
- ffprobe reports `r_frame_rate` 25/1 for a single EXR frame, which is a guess. Sequence
  rate therefore comes from the EXR header first, then the timeline, then ffprobe.
- ffprobe exits 0 on a corrupt EXR and reports a 0x0 stream, logging the real complaint
  to stderr only. QC-014 cannot rely on the exit code, so zero dimensions mean
  unreadable.
- **swscale takes float pixel formats and clamps them to 0-1.** An earlier note here said
  it could not carry float at all, which is wrong and understates the danger: it accepts
  `gbrpf32le` in and out and silently flattens everything above 1.0 to white and
  everything below 0.0 to black. Measured: 4.0 in, 1.0 out; -0.5 in, 0.0 out. That is the
  real reason the EXR path resamples in numpy, and it becomes a live hazard the day the
  shooters switch to scene linear. The container path is safe because every container
  format the spec accepts is integer and already bounded.

**CLI progress (M3.4).**

- Per-job progress lines redrawn in place are unreadable the moment two workers run:
  they interleave into a wall of text, and `\r` does nothing useful in a redirected log.
  The CLI prints **one aggregate line** (deliverables done, frames done, percent) and
  only on a tty; a redirected run gets the per-deliverable result lines alone, which is
  what a log wants. Found by running it, not by testing it, and now pinned by tests.

**Writing through ffmpeg (M3.3).**

- **An ffmpeg output written to a `.part` path must state `-f` explicitly.** ffmpeg infers
  the muxer from the extension, and `.wav.part` tells it nothing: it fails with "Unable to
  choose an output format". The atomic write discipline and format inference are in direct
  conflict, and every ffmpeg written deliverable hits this, so M3.5's mp4 encodes need
  `-f mp4` for the same reason. Found by a test, not by reading.

**Decoding (M3.2).**

- `gbrpf32le` is planar and stores **G, then B, then R**. RGB is planes 2, 0, 1. Nothing
  errors if this is wrong; red and blue simply swap, on every deliverable. There is a flat
  color fixture and a test that pins it.
- **Frame seeking.** A container seeks with `trim=start_frame=<in>:end_frame=<out+1>`, whose
  end is exclusive. It counts frames after the decoder has reordered them, so it is exact on
  a long GOP h.264 source; verified against a full decode. `-ss` is never used: it takes a
  float number of seconds and lands on the wrong frame at 23.976. A sequence uses
  `-start_number`, which is a real seek and never opens the frames ahead of the range.
- `-fps_mode passthrough` is required. Without it ffmpeg is free to duplicate or drop frames
  to hit a constant rate, which would quietly break the 1:1 source-to-output mapping that
  COLOR_AND_FORMAT section 6 defines.
- `-map 0:v:0 -an` is required too: a source with audio otherwise reaches the rawvideo muxer
  as a second stream.
- ffmpeg's stderr goes to a temp file, not a pipe. A decode that complains once per frame can
  write more than a pipe buffer holds, and nothing is draining it while frames are being read.
- The decode is a generator and owns the process. Its `finally` kills and reaps, so abandoning
  a shot part way through does not leave ffmpeg running. That is why it is annotated
  `Generator`, not `Iterator`: closing it is part of the contract.

**Resampling (OQ-7, answered by building it).**

- `core/resize.py` is antialiased Lanczos-3 in numpy. Checked directly against
  `scale=...:flags=lanczos`: on a hard edge the two outputs are **identical**, on a
  gradient they differ by under one 8 bit level, and on full-bandwidth random noise
  they diverge (mean 7/255) because swscale quantizes its kernel into fixed point.
  Structured content, which is what a plate is, agrees. Both comparisons are tests.
- scipy was rejected: `ndimage.zoom` is a cubic spline with no antialiasing, so a 2:1
  reduction of fine texture aliases instead of averaging, and it is a large dependency
  against a 300 MB installer budget.

**Timeline.**

- An EDL states no frame rate anywhere in the file. The otio adapter silently assumes
  24, so the project rate is passed explicitly, and a timecode mismatch is reported as
  QC-025 rather than a generic QC-002 parse failure.
- otio rejects a drop-frame timecode at a non-drop rate with a generic parse error, so
  drop frame is detected from the EDL text before parsing and reported as QC-027.
- The CMX3600 adapter left otio core at 0.17 and is now `otio-cmx3600-adapter`. FR-1
  needs it for the EDL fallback, so it is a real dependency.

**Side files.**

- They were matched on the name fragment alone, so a `..._HDRI_preview.jpg` could be
  picked up and then delivered under an `.exr` name, because delivery renames without
  converting. The scan now filters to the extensions NAMING_SPEC section 2 states
  (`*HDRI*.exr`, `*camData*.txt|rtf`).

**Qt, two defaults that do not do what the spec assumes.**

- **`QTreeView` ships with tab key navigation off; `QTableView` ships with it on.** With
  it off, Tab moves focus out of the view entirely and `moveCursor` is never asked, so
  UI_SPEC section 4's walk across the editable cells only worked while a cell editor
  happened to be open (the delegate asks for the next item itself). `ShotListView` turns
  it on and a test pins it. Found by driving a real window, which is the second finding
  in two chunks that no test would have produced.
- **An editor commits on a queued connection, not when Return is pressed.**
  `QAbstractItemDelegate` posts `_q_commitDataAndCloseEditor` so the editor can validate
  its own contents first, so the model still holds the old value for the rest of that
  event loop turn. Nothing in the suite depends on it, because the tests commit through
  `setData` the way the delegate does; it is written down so that a test which sends
  Return and asserts immediately is recognised as testing Qt's scheduling rather than
  the code.

---

## 8. Repo conventions and session-specific facts

- **Three things are deliberately untracked**, all at the user's request: `docs/ROADMAP.md`
  and `docs/ROADMAP.docx`, a manager-facing plan, and the whole of `preview/`. The ROADMAP
  All three are in `.gitignore`, and all three are still on disk. The ROADMAP pair was
  held by convention alone until a `git add docs/` swept it in, so it is enforced now.
  Stage files by name anyway: `git add -A` and `git add <dir>` are both how this happens.
  The .docx was generated from the .md with `python-docx`; no converter is kept in the
  repo, so if the .md changes and a new .docx is wanted, write one and throw it away.
- **Build track artifact**, a readable M1-M8 status board for the user:
  https://claude.ai/code/artifact/c0e6b8ac-6673-4e28-833d-7d85b5f7273a
  Source is `build-track.html` at the repo root, which *is* tracked. It is a generated
  view of this file, not spec. To update it, edit that file and republish it with the
  artifact URL above passed as `url`.
- **Interface preview**, a front-end mock of `docs/UI_SPEC.md` for showing producers what
  the tool will look like before M5 exists:
  https://claude.ai/code/artifact/a9efaeb7-f890-4f24-a6a3-4bd92ad844eb
  Source is `preview/index.html`, one file, React from a CDN, no build step. **The folder
  is untracked**, so the artifact and the copy on this machine are the only versions of it;
  a fresh clone will not have it. Its data is entirely invented and it is wired to nothing
  in `proingest/`. It is a picture of the
  spec, never a statement of behaviour: if the two disagree, `docs/UI_SPEC.md` wins and the
  mock is stale. `preview/README.md` lists which parts are taken from the spec and which
  are made up.
- Commit messages: say what changed and why, name the rule or doc section involved, and
  flag anything a reader would otherwise have to rediscover. No em dashes anywhere,
  in any file (user's global rule).
- Definition of done for a feature is in `CLAUDE.md`: core function with unit tests,
  wired into the UI with a manual test note, new QC rule IDs added to
  `docs/QC_RULES.md`, `docs/OPEN_QUESTIONS.md` updated for anything assumed.

---

## 9. Open items

Nothing blocks the next task. These are live, in rough priority order:

- **The Settings page offers no input transform overrides and no output quality, and both
  are for the same reason.** Every one of them is applied inside a **spawned worker**, so
  the value has to travel on the `DeliverableJob` rather than be read from a settings file
  the worker does not have. That is real plumbing and it is a chunk of its own; the page
  lists the two sections and says so rather than offering a control that would do nothing.
  FR-12 asks for the overrides, so this is a deferral rather than a decision.

- **Pre-flight and planning run on the UI thread, and nobody has measured them on a real
  turnover.** Both write to the batch, which is why they are not on the worker thread, and
  both touch the disk: pre-flight stats the delivery root and asks ffmpeg for its decoders
  once, and planning lists one delivery folder per shot code to resolve the version. On
  fixtures it is instant; on a hundred shot batch over a Drive mount it is a window that
  does not paint for as long as those listings take. Measure it in M8 with the rest of the
  network mount work, and if it has to move, what moves is a copy of what planning needs
  rather than the batch (the M5.5 note in section 1 has the shape).

- **Closing the window during a run waits for the jobs in flight.** `closeEvent` cancels
  the pool and then waits up to two minutes, because a `QThread` still running when its
  owner is collected is a crash on the way out. A cancelled job stops at its next frame
  boundary, so the wait is usually a frame; the exception is a reference encode, which
  cannot be interrupted at all and can be a whole 4k encode per worker. Nothing asks the
  editor first, which is worth a sheet on the Mac pass rather than a guess from here.

- **The rendering dot is not animated.** UI_SPEC section 3 asks for an accent dot that
  moves; the dots are drawn once per state and cached, which is what keeps a hundred shot
  repaint cheap, and an animated one needs a repaint timer and a cache key that carries a
  phase. The state is live and the color is right; only the movement is missing.

- ~~QC-039's probe cannot separate a dark C-Log3 grade from a display rendering (OQ-47).~~
  **Closed 2026-09-13.** The probe compares two samples near the top of the log range rather
  than white against a fixed floor, and the floor is a ratio of 1.4. Its note is in section 1
  under the M4.5 CLF decisions, the rule's own definition is in `QC_RULES.md`, and the numbers
  were re-measured rather than taken from the question - which moved the lower sample from the
  0.9 it proposed to 0.8, because 0.9 leaves the darkest plate grade at 1.35 against a display
  rendering's 1.016 and no floor near 1.4 separates those.

- **Where the source encoding comes from is built, and the field name is a guess.** The
  encoding is read at scan time from `Input Color Space` on the clip, or
  from the container's tags, resolved through the input transform table, reported by
  QC-046, QC-047 and QC-048, and recorded with its origin in the header and the QC log
  (M4.6.5). **The field name is Resolve's own column name and nothing has
  confirmed Resolve exports it** (OQ-44): one real export from the shooters either confirms it
  or moves one string in `scan.py`. Until then a real turnover may scan with QC-046 on every
  row, which is loud and harmless and exactly what it is for.

- **QC-046's error scope has a seam in it between the scan and the ingest.** It is an error
  on an aux still and lesser elsewhere, as `QC_RULES.md` specifies. A row with no CLF and no
  encoding also has nothing to render through, and the rules cannot say so at scan time because
  no row has a CLF until a session has been ingested. The render refuses that chain and QC-100 carries the reason. Section 1
  has the whole of it.

- **A row whose clip names no encoding cannot render an ungraded plate, and that is
  deliberate.** `color.DEFAULT_SOURCE_ENCODING` is deleted (M4.6.1) rather than given a new
  value, because OQ-39 dissolved: there is no batch-wide source encoding to fall back on.
  A graded row is unaffected, since the CLF is the whole chain there. A row with no CLF, and
  an aux still on any row, now has nothing to convert with and `ShotColor.plate_transforms`
  refuses rather than passing log pixels through under an ACEScg header. **Since M4.6.4 the scan fills the row in**, so this
  is the clip that named nothing rather than every clip.

- **No color session has ever exported for this tool (OQ-31).** Every claim in
  COLOR_AND_FORMAT section 1 about what arrives is a specification, not an observation, until
  one session has run end to end on one shot. That single exercise answers OQ-29, OQ-30, OQ-33
  and OQ-39 at the same time, and it is the cheapest thing on this list: it needs one graded shot,
  not a whole turnover.

- **A scanned turnover cannot be re-scanned without losing the edits on it (OQ-48).**
  `Scan` re-tries only the turnovers with no rows. There is deliberately no way to re-scan
  one that has them, because a scan rebuilds rows from the timeline and the rows carry In,
  Out, shot code, notes and the skip reasons. The version worth building is a merge that
  keeps the overrides and reports what moved underneath them, which wants QC-035's snapshot
  machinery; nobody has asked for it, and in the workflow as described a turnover is
  re-delivered rather than re-scanned.

- **The Issues dock's Fix column is text and nothing else.** UI_SPEC section 6 says
  "Locate media" opens a file picker and writes a path override into the batch. That is a
  batch edit made from outside the list, and section 1 says the list is the only thing that
  writes to the model, so the two want reconciling before one of them is built past a hint.

- **A reference encode reports no progress and cannot be cancelled mid-encode.** It is one
  ffmpeg process, so the job goes from started to done with nothing in between, and a
  cancelled run finishes the encodes already in flight before it stops. Worst case is the
  length of one 4k encode per worker. `-progress pipe:1` parsed off stdout would give
  per-frame progress, and a `Popen` with a poll on the cancel flag would give the kill;
  neither is built because neither is worth it until someone has watched a real 100 shot
  run. Section 6 has the reasoning.
- **The reference path resamples through swscale, which clamps float to 0-1.** This is load
  bearing rather than a hazard, and COLOR_AND_FORMAT section 1 depends on it: ffmpeg sees the
  log source going in and display sRGB coming out, both bounded, and the unbounded stretch is
  inside the cube. **The plate branch must never go near it**, which is why `core/resize.py`
  exists and why M4.5.4 kept the two branches apart rather than letting the plate borrow the
  reference's resize. What is worth measuring once is OQ-43: the log resize happens before the
  transform rather than after it.
- **The delivered EXR header is missing three fields the spec lists.**
  `proingest/tool_version`, the shot ID and the frame range are in COLOR_AND_FORMAT's EXR
  metadata list and are not written; the color provenance and the `timeCode` attribute are.
  They are cheap, they need only what the job already carries, and nothing has asked for them,
  so the doc now says "not yet written" rather than describing them as built.

- ~~A frozen `.app` needs `multiprocessing.freeze_support()` and there is no entry point to
  put it in yet.~~ **Built in M7**, in `build/entry.py`, which exists for that one line. The
  reasoning was right and the mechanism was not what this entry assumed: see M7's detail in
  section 5, because CPython's `freeze_support` does nothing at all on macOS and the line
  works anyway.

- **QC-024, a letterboxed source, is the one phase A rule that cannot be a model
  function.** QC-023 now catches a source that is not 3840x2160, but a source that *is*
  3840x2160 with black bars baked into it looks identical in a header. Detecting it means
  decoding a frame and measuring the black rows and columns, which is a scan-time cost on
  a network mount and false-positives on a genuinely dark plate. Nothing is built and
  nothing pretends to be. Worth doing next to the color space heuristic below, since
  both want the same "read one frame during the scan" machinery.
- **Letterboxing a non 16:9 source is still not implemented, and the toggle for it now
  exists.** QC-023 blocks such a row, which is the half that mattered: `render._fit` can
  no longer squash a plate without anyone being told. COLOR_AND_FORMAT section 4 says the
  row is letterboxed when a Settings toggle allows it, and M5.7.2 put `allow_non_4k` on
  the Rules page - so turning it on downgrades QC-023 to a warning and **still resamples**,
  which is now a control the editor can reach rather than a value only a JSON file held.
  The letterbox itself is the work that is left.
- **QC-111 decodes every delivered reference, twice over on a 100 shot run.**
  `ffmpeg.count_frames` runs `-count_frames`, which is a full decode, and it runs inside
  the worker for each of the two references per row. On tiny fixtures it is free; on a
  240 frame 4k reference it is not, and nobody has measured it on real media. The cheap
  alternative, the container's own index, is already checked by the render and is exactly
  the check QC-111 exists to not trust. Measure it in M8 before deciding, and if it has
  to go, make it a setting rather than a silent downgrade.
- **QC-053 and QC-061 are the two phase A rules with nothing behind them.** QC-053
  (camData parsed, N key/value pairs) needs the parser that fills the exports' Camera
  Data sheet, so it lands with M4.3 and OQ-11. QC-061 (a complete QC-passing set exists,
  row skipped) needs a Force re-render setting and a planner that can be told to respect
  it; the planner raises QC-060 today and always writes the next version.
- **OQ-21, alpha from a container source.** The EXR path preserves a source alpha;
  the container path decodes `gbrpf32le` and drops it. Two things are undecided and neither
  can be settled from the docs: what counts as a *real* alpha rather than the opaque one a
  codec always carries, and whether a plate consolidated out of Resolve ever legitimately has
  one. `MediaInfo` records no alpha field, so nothing could set a flag even if the decoder
  took one. Decoding `gbrapf32le` instead is a one line change once there is something to
  switch on.
- **Nothing detects what a turnover's pixels actually are.** The source encoding comes from
  Settings and the file is decoded as whatever it is told (QC-018 only compares the container's
  own tags, which are usually absent or wrong). A source that is not the studio standard
  therefore renders silently wrong. A cheap heuristic exists, since a log signal and a display
  referred one have very different histograms, but it needs the scan to read a frame's pixels
  rather than just a header. Worth a warning eventually; it is not what QC-018 does today.
- **The metadata pane (FR-14) is new scope, added 2026-09-10 at the user's request.** It was
  not in any doc before: the closest thing was the bottom dock's Deliverables tab, which
  describes outputs rather than the source. Spec is `docs/UI_SPEC.md` section 12, field list
  taken from what `core/models.py` actually holds rather than invented. Three decisions in it
  are worth not relitigating: it is **read only**, because the list already owns every edit
  under FR-5 and two writable surfaces over one model means two places for validation to
  disagree; it **never takes focus**, because Tab has a job in the list already; and it
  deliberately **does not repeat the list columns**, only the fields that have none. Nothing
  in core needs to change for it, which is why it costs M5 time and nothing before that.
  Which fields actually earn their place is OQ-26, and it wants a real review session.
- **One M5 decision still unlogged.** Progress on the app icon is now a macOS Dock tile
  rather than a Windows taskbar button; Qt 6 exposes no API for either, so it needs a small
  `NSDockTile` shim through PyObjC in `ui/platform_mac.py`. It is decoration, and the status
  bar carries the same information if it is never built. The other one was the frozen left
  columns and their overlaid second view, which is built and written up (M5.9).
- **OQ-2 (tracker columns) is still open** and wants a real turnover; it has a default
  template loaded from a file, so it blocks nothing. OQ-3's container half is settled and its
  encoding half became OQ-39.
- **A Mac is still needed, but for less than before.** CI now runs the suite on arm64 macOS
  every push (section 3), which was the larger half of OQ-22. What a runner still cannot do:
  judge whether a reference encode looks right, exercise the Dock and menu-bar behaviour in
  UI_SPEC section 11, or run M8 against turnovers that live on the editor's Drive. M7
  packaging is not wired up because `build/build.py` and `proingest.spec` do not exist yet;
  it belongs on the same runner when they do. Renting an hourly Mac is the cheap answer for
  the M5 UI work where someone has to actually look at it.
- **A Windows shooter's media paths are still unresolved in practice.** OQ-25 removed the
  mount question but not this half of it: an OTIO written on Windows carries `G:\...`
  paths that mean nothing on the editor's Mac. `scan._resolve_media` already falls back to
  a filename search over the chosen source root, which needs no configuration and should
  cover it; the FR-2 path map is the belt to that pair of braces. Which one actually does
  the work is a real turnover question, now on the Mac session list.
- **The old Windows binaries are still in `proingest/resources/ffmpeg/`** as `ffmpeg.exe`
  and `ffprobe.exe`, 446 MB of untracked dead weight. Nothing references them any more and
  the lock file no longer knows how to fetch them. Safe to delete; left in place because
  deleting 446 MB the user might want is not this session's call.
- A real end-to-end run against a shooter's turnover has never happened. That is M8,
  and it is where reality will disagree with the spec.
