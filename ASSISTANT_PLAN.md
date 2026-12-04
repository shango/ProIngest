# Plan: Ask, the AI assistant in ProIngest (macOS only)

Written 2026-12-02, rewritten the same day after the user chose the model and set the install and
behavior requirements. **Nothing is built.** The work is tracked in `ASSISTANT_TASKS.md` (repo root),
which is the handoff record for this feature: read its progress log first.

Its two knowledge sources are written and pushed: `docs/RESOLVE_FIXES.md` (what a scan finds) and
`docs/FAILED_RUNS.md` (what a run finds).

## 1. The user's decisions, in their words (2026-12-02)

- **What it is for**: "help walk ben through pro-ingest issues. ie. mis-named files, source clips of
  the wrong type, missing shot types, etc."
- **macOS only**: "This only needs to exist in the macos version." An exception to CLAUDE.md's
  parity rule, written into CLAUDE.md and `docs/OPEN_QUESTIONS.md` in the first commit that builds
  anything.
- **Ben's Mac**: "M4 Max with 64gb."
- **Scope**: "read the logs of a failed run and discuss it with Ben. It should be aware of the
  contents of the turnover folder, csv, amf, clf files, source video files, etc. It should be able
  to interactively troubleshoot a failed run as well as fix anything that can be simply fixed by
  editing a file name or csv."
- **No images**: "I don't believe that the model we choose needs to take images."
- **The model**: "ok, 3.6": Qwen3.6-35B-A3B, 4-bit MLX.
- **Install**: "keep this entire package a simple install for the user with a model file that user
  would have in the install folder. The app install should discover the model file and complete the
  install automatically."
- **With or without the model**: "this new version of the app should be able to operate with or
  without the model install. Without the model, it would operate with the non-ai system."
- **What it knows** (2026-12-02, with links to `samuelgursky/davinci-resolve-mcp`): "At the very least,
  this model should be aware of the Davinci Resolve manuals as well as the ProIngest app and it's
  mission. It should be aware of the shooters and that they trim resolve projects and feed them to
  Ben, etc."
- **It speaks first after a failure**: "If the tool has a failed export, or portion fails to export,
  the model should initiate the conversation with acknowledgement of an issue, then some things to
  try or a solution. It should suggest actions to take, or things to check. If the model recognizes
  that it can help to control a tool or made an edit to a file, it should make the suggestion."

## 2. Requirements

- **A1. Without the model, the app is today's app.** No Ask tab, no model process, no new prompt,
  nothing loaded; every existing test and the smoke test pass unchanged. The same build serves both.
- **A2. With the model, Ask appears by itself.** Nothing to configure.
- **A3. One install for Ben.** He receives one folder holding the installer and the model file. He
  runs the installer; the model is found and installed without his pointing at it.
- **A4. macOS on Apple Silicon only.** On Windows, on an Intel Mac and on macOS below 14 (mlx's
  floor, section 3) the app behaves as A1.
- **A5. It speaks first after a failed run** (section 6.4), and otherwise answers when asked.
- **A6. It suggests; Ben decides.** Every change to a file and every action in the app is a card
  Ben confirms. Nothing is changed by the model directly.
- **A7. It changes only what the notes allow** (section 6.3) and only through core code that makes
  a backup, writes atomically and logs the change.
- **A8. Facts from tools, not memory.** It reads the finding, its fix note and the files before it
  answers, and says when it does not know.
- **A9. Local and offline.** The model runs on the Mac. Nothing it reads leaves the Mac; the runtime
  is told not to reach the network.
- **A10. Core stays Qt-free and testable headless** (CLAUDE.md); everything but the model itself is
  tested on Linux CI with a scripted stand-in.

## 3. Facts checked (2026-12-02)

**The model.** `mlx-community/Qwen3.6-35B-A3B-4bit`, revision
`38740b847e4cb78f352aba30aa41c76e08e6eb46` (2026-04-16): 20.43 GB in all, four safetensors shards,
`model_type` `qwen3_5_moe`, 4-bit affine with group size 64 (gates at 8-bit), converted by mlx-vlm
0.4.4, license Apache 2.0. Its base, `Qwen/Qwen3.6-35B-A3B` (revision
`345d467b117d1fd5eda9b879a5988de9ae5f47a7`), carries the `LICENSE` file the mlx build lacks; Apache
2.0 asks that a copy go with the weights. 35B parameters, 3B active per token; context 262,144.
Thinking is on by default and turned off with `enable_thinking: False`; `preserve_thinking` keeps
earlier turns' reasoning, which the card recommends for agents. The chat template uses
`<tool_call>` / `<function=`. Sampling from the card: thinking, general: temperature 1.0, top_p
0.95, top_k 20, presence_penalty 1.5; non-thinking, general: temperature 0.7, top_p 0.8, top_k 20,
presence_penalty 1.5; repetition_penalty 1.0 always.

**The runtime.** mlx-lm 0.32.2 (2026-10-16; Python 3.11 or later):
- `mlx_lm/models/qwen3_5_moe.py` loads this build and **drops the vision weights**
  (`vision_tower`, `model.visual`), so the image part costs nothing at run time.
- `load(path)` takes a local folder; `stream_generate(model, tokenizer, prompt, max_tokens, ...)`
  streams; `make_sampler(temp, top_p, min_p, top_k)` and
  `make_logits_processors(repetition_penalty, presence_penalty, ...)` cover the card's settings.
- The tool parser is chosen from the chat template (`tokenizer_utils._infer_tool_parser`):
  `qwen3_coder` for this template; it exposes `tool_call_start` `<tool_call>`, `tool_call_end`
  `</tool_call>` and `parse_tool_call`.
- Depends on `mlx>=0.32.2`, `transformers>=5.7.0` (its tokenizer), `numpy`, `sentencepiece`,
  `pillow`, `protobuf`, `pyyaml`, `jinja2`. The server extra is not needed.
- Open issues: #1061 (malformed tool calls near 20k prompt tokens with repetition_penalty 1.3; a
  replay on Qwen3.6 found no structural faults) and #1293 (no tool calls from `mlx_lm.server`, not
  reproduced on main). Neither affects a design that keeps repetition_penalty at 1.0, keeps the
  prompt well under 20k tokens and calls the parser itself.

**mlx on the Mac.** mlx 0.32.5 needs `mlx-metal`, which holds the Metal library. Wheels exist for
macOS **14**, 15, 26 and 27 only, so **Ask needs macOS 14 or later**; the app itself still states
macOS 12 (`docs/guide/install.md`). The macOS 14 and 15 `mlx-metal` wheels are 45.8 MB, the 26 and
27 ones 80.3 MB. **CI builds on `macos-latest`, which is macOS 26** (`.github/workflows`), so a
plain install there takes the macOS 26 wheel, which will not run on Ben's Mac (a saved log of
2026-11-10 shows macOS 15.7.9). uv selects wheels for an older Mac with `--python-platform
aarch64-apple-darwin` and `MACOSX_DEPLOYMENT_TARGET=14.0` (uv's documentation).

**Freezing mlx.** Projects that froze mlx with PyInstaller report one failure, "Failed to load the
default metallib": mlx looks for `mlx.metallib` only beside the `libmlx.dylib` it loaded, and
PyInstaller's layout separates them. Their fix is a post-build step that puts the metallib beside
the real dylib (not a symlink).

**Installing on macOS.** ProIngest ships unsigned and un-notarized as a drag-install dmg
(`docs/PACKAGING.md`, OQ-9); a dmg runs no code at install, so it cannot discover anything. A
`.pkg` runs a `postinstall` script as root, given the package's path as `$1`. **But the installer
runs scripts in a sandbox**: an Apple developer forum log shows `installd` denied reading a `.pkg` in
`~/Downloads`. macOS 15 removed the right-click override for unsigned software; System Settings,
Privacy & Security, **Open Anyway** remains.

## 4. Not verified, and how each is settled

Each is a task on the Mac before the work that depends on it (`ASSISTANT_TASKS.md` phase 0), with
the fallback already designed so a failure changes a step, not the plan.

| | Question | Settled by | If it fails |
|---|---|---|---|
| V1 | `mlx` and `mlx-lm` run inside the PyInstaller app (metallib placement) | A frozen build loads the model and answers on the Mac | Post-build copy of the metallib beside each `libmlx.dylib`, as other projects did |
| V2 | The macOS 14 wheels built on the macOS 26 runner run on Ben's macOS | CI build run on Ben's Mac | Pin the runner to `macos-15` for the Mac package |
| V3 | A `.pkg` `postinstall` learns its own folder from `$1` (not a sandbox copy) | A test pkg run from `~/Downloads`, from a USB stick and from Google Drive | The app looks in the folders of mounted ProIngest images and offers **Install model...** (section 5.4) |
| V4 | An app installed by the pkg is not quarantined, so the `xattr` step of today's guide goes away | `xattr -l` on the installed app | Keep the guide's `xattr` line |
| V5 | An unsigned pkg opens with Open Anyway on Ben's macOS | Open it on Ben's Mac | Strip quarantine from the pkg, or hand it over by USB (OQ-9's routes) |
| V6 | Reading the model from `~/Downloads` or Google Drive: one consent prompt, then it works | The app's first-launch copy on Ben's Mac | Tell Ben to keep the install folder elsewhere (Desktop excluded), or use Install model... |
| V7 | Speed and memory beside Resolve: load time, first answer time, tokens per second, memory | Measured on Ben's Mac with Resolve open | Thinking off by default; shorter context; unload sooner |
| V8 | Size of the app with mlx, mlx-lm and transformers, against PRD's 300 MB installer budget | `build/build.py`'s size line | Report it; trimming is the user's call (PACKAGING "Size") |
| V9 | Ben's macOS version is 14 or later | Ask the user | Ask stays off (A4) |
| V11 | Ben runs Resolve Studio, and which version (Q10) | Ask the user | No Resolve tools; the CSV edit stays the fix |
| V12 | The frozen app imports `DaVinciResolveScript` from Resolve's install and connects | A frozen build on a Mac with Studio | Run the bridge with Resolve's own Python rules (`PYTHON3HOME`) in a helper, or drop 6.7 |
| V13 | `ExportMetadata` writes the CSV the menu writes (UTF-16, same columns) and `SetMetadata` sets `Shot Type` | Compare both on a test project | Keep the CSV edit; tell Ben the Resolve step |
| V14 | Which clip property is the ACES input transform, and whether the API sets it; how to tell the open project is the turnover's | API calls on a test project | Read-only for color; Ask asks Ben to confirm the project |
| V15 | The manual's text may be indexed from a PDF in the install folder (Q9) | The user | Ship no manual text; Ask cites the pages `RESOLVE_FIXES.md` already gives |
| V10 | Answer quality on real turnovers | The test set, section 8 | Thinking on; tighter tools; Gemma 4 26B-A4B as the alternative |
| V16 | A one-frame EXR render from the Deliver page, with Ben's usual settings, carries the grade, the output transform and the source `timeCode` his `SHOT3008_correct` render had (6.8) | One frame rendered on a Mac and read by `inspect_frame` | Ask gives the frame number to put in the file's name |
| V17 | File > Export > Current Frame as Still (manual p. 359) carries the grade and the output transform | A still and a render of the same frame compared on a Mac | Ask asks for the Deliver page render only |
| V18 | Resolve applying the exported CLFs to an ungraded version reproduces either ProIngest or Ben's grade (6.8, OQ-121) | turnover170's C2153 on a Mac with Resolve | Both tested by hand on the frame; the cause stays open |

## 5. Install

### 5.1 What Ben receives

One folder, handed over on Google Drive or a USB stick:

```
ProIngest 0.6.0/
  ProIngest-0.6.0.pkg                                 the app, about 200 MB (V8)
  Qwen3.6-35B-A3B-4bit-38740b8.proingest-model        the model, about 20.4 GB
  DaVinci_Resolve_21_Reference_Manual.pdf             the manual, as Blackmagic publishes it (Q9)
```

Without the model file the same pkg installs the app without Ask (A1).

### 5.2 The model file

**One file, `<model>-<revision>.proingest-model`**: a zip with no compression (safetensors do not
compress, and stored entries can be streamed out), Zip64 for the size. The extension is ours so
Safari does not unzip it on download and so the app can find it by name. Inside:

- `proingest-model.json`, the manifest: format version 1, model id, revision, the runtime it was
  tested with (mlx-lm version), license, and every file with its size and SHA-256;
- the model folder as `mlx-lm` loads it: `config.json`, the four shards, the index, the tokenizer
  files, `chat_template.jinja`, `generation_config.json`;
- `LICENSE` (Apache 2.0, from `Qwen/Qwen3.6-35B-A3B` at its pinned revision) and a `NOTICE.txt`
  naming the source and what was repackaged.

Made once per model by `build/model_pack.py`, by a developer, not in CI (20 GB): it downloads the
pinned revisions, writes the manifest and the file, and verifies it by reading it back.

**Made 2026-12-03** (task 7.2): `Qwen3.6-35B-A3B-4bit-38740b8.proingest-model`, 20,429,185,257 bytes,
SHA-256 `50dc0ba0ef5f80bd0ea11be5d91422c62d9d3ef3e24af11e01809d023b8d65ca`. Kept on the dev machine in
`~/ProIngest-model`; never committed. The hash checks a copy handed over (`shasum -a 256` on a Mac).

### 5.3 The installer

The Mac package becomes a **`.pkg`** (`pkgbuild` and `productbuild`, both part of macOS, so the CI
runner installs nothing). It installs `ProIngest.app` into `/Applications`. Its `postinstall`
script does one thing: it writes the folder the pkg was opened from (`dirname "$1"`) and the
model files it sees there to `/Library/Application Support/ProIngest/install-source.json`. **It does
not copy the model**: the installer's sandbox may not be allowed to read it (section 3), and a
20 GB copy as root inside Installer cannot show Ben anything useful. Whether the dmg is still built
alongside, for the drag-install some may prefer, is question Q6.

### 5.4 The first launch completes it

The app, running as Ben, finishes the install the first time it opens:

1. It reads `install-source.json`. Failing that, it looks in the folders of mounted ProIngest
   disk images, then beside the app. It never searches the disk.
2. It finds `*.proingest-model` there, checks free space (the model's size plus 1 GB), and copies it
   into `~/Library/Application Support/ProIngest/Models/<model>-<revision>/` through a temp
   folder, checking every file's SHA-256 as it streams, then renames the folder into place.
   Progress is a strip like the run strip: "Setting up Ask: 8.2 of 20.4 GB".
3. A copy that fails or does not match is deleted and says why; the app works without Ask (A1).
4. **Settings, Ask: Install Model...** picks a `.proingest-model` by hand: the fallback, and how a
   later model is installed. **Remove Model** deletes the folder.

Reading from `~/Downloads` or Google Drive may raise one macOS consent prompt (V6); the Info.plist
gains the usage strings that word it.

### 5.5 Detecting the model at launch

Cheap, no hashing: macOS, arm64, version 14 or later; the model folder exists with a manifest whose
format the app knows and whose files are all present at their sizes. If any fails, A1. `mlx` is
imported only in the model process, so a Mac below 14 never loads it.

## 6. Behavior

### 6.1 The panel

An **Ask** tab in the Details dock, beside Issues, Log and Deliverables, present only when 5.5
passes. A conversation: Ben's messages, Ask's answers, and **cards** for suggested actions, each
with what it will do, before and after where there is a before, and **Do it** / **No**. A status line
says "Loading the model..." on first use (V7) and "Thinking..." while it works. **Ask about this**
on a shot's right-click menu and on a finding in the Issues dock starts a conversation from it.
**New conversation** clears it.

### 6.2 What it reads (tools)

In a new `proingest/core/assistant/` package, Qt-free. Answers are short text, never whole files.

| Tool | Answers from |
|---|---|
| `findings(turnover, shot)` | the batch's QC results, scan and run: rule, level, message, effect |
| `fix_notes(rule_id)` | the rule's section of `RESOLVE_FIXES.md` or `FAILED_RUNS.md`, bundled with the app |
| `folder(turnover)` | one listing of the turnover folder, cached (CLAUDE.md: slow mount) |
| `csv_row(turnover, clip)` | `metacsv.read`: the row's cells by column |
| `edl_events(turnover)` | the EDL as the scan read it |
| `color(turnover, clip)` | the AMF and CLFs as the scan resolved them: transforms, CLF names, descriptors |
| `probe(file)` | `ffmpeg.probe_cached` |
| `run_log()` | the log from the last `Run started` on: the `after the run:` lines, `Run finished`, the `running:` line of a failed file |
| `deliverables(shot)` | each file, its status and the rules it failed |

### 6.3 What it may suggest (actions)

Proposed by the model, shown as a card, done by core only when Ben confirms. Core re-checks that
the target is still what the model read (size and time, or the cell's value) and refuses anything
not on this list.

**File changes**, exactly the "Without Resolve: yes" fixes in the two notes pages:

| Change | For |
|---|---|
| Correct a shot code in ProIngest (`ShotRow.shot_code_override`). Preferred to a CSV `Shot` edit: kept per clip in the batch, it survives a re-scan and a new export, and is recorded as QC-036 | QC-010 (a wrong `Shot`), no plate |
| Edit one `Shot Type` cell of the metadata CSV | QC-010 (a wrong `Shot Type`), 011, 064, 065, 066, 072 |
| Rename a clip back to the CSV's `File Name`, within the turnover folder | QC-012, QC-144's missing card |
| Set a file aside, out of the turnover folder (Q1) | QC-001 (two EDLs or CSVs), 013, 041, 071, 075 (stale AMFs) |
| Rename the turnover folder to `turnover###_MM_DD_YY_<shooter>`, then point the batch at it | QC-005, QC-142 (no stringout name) |

**App actions** (the user: "help to control a tool"): **Re-scan** a shot or a turnover, **Build
Stringout**, **Run**, **Save Logs as CSV**, open the Fix-it report, open a folder in Finder. Each goes
through the same window code the menu uses, so its locks and refusals apply.

**Never**: an AMF, a CLF, the EDL, the contents of a media file, anything in the delivery folder,
anything outside the turnover folder but the set-aside place.

**How a file change is made**: a backup of the original beside the batch file
(`<batch>_ask_backups/<time>/`), the new file written to a temp name in the same folder and renamed
over the old (as every deliverable is), one log line `ask: <what> (confirmed)`, then a re-scan of the
turnover, and Ask says what changed in its findings. **A CSV edit keeps every byte but the cell's**:
Resolve's CSV is UTF-16 LE with a BOM, LF line ends, commas and some quoted fields (turnover161's).
A CSV edit is lost at Ben's next export unless he makes it in Resolve too, so the card says so and
Ask gives the Resolve step (R1).

### 6.4 It speaks first after a failed run

When a run ends with anything failed (A5), and Ask is available:

- **The trigger**: the run's end, where `run_controller` already logs `after the run:` and
  `Run finished`, when any of these hold: the run was refused by QC-062; a deliverable is `failed`
  (QC-100 to QC-121, QC-151); QC-150 after a run that was not stopped; a stringout not written
  (QC-142) or with black or missing events (QC-144); the reports not written. A run Ben stopped is
  not a failure.
- **What it does**: the Ask tab comes forward with a message already started: what went wrong, in
  one line ("2 files of SECA0005 were not made."); then what to check or try, from the fix notes and
  the files; then cards for what it can do. One message for the whole run, grouped by cause, never
  a list of every file (memory `ben-is-colorist-and-editor`).
- **Without the model**, nothing changes: the banner and the Issues dock, as today.

Whether it also speaks first after a scan that holds shots back is Q7.

### 6.5 The voice

The Fix-it report's rules (`core/fixit.py`): to Ben, in Resolve's words, no rule IDs unless he asks,
one cause is one thing to fix, the short answer first. It quotes ProIngest's message when that is
the evidence. It never says a fix worked until the re-scan shows it.

### 6.6 What it knows

Three layers, none of them trained into the model:

- **The briefing**, in every conversation's system prompt and kept short: what ProIngest is for and
  who does what, from `docs/WORKFLOW.md`. The shooters shoot, debayer RAW to camera-native log, set
  every clip to 24, fill in `Shot` and `Shot Type`, **Copy with trim** in Media Management and hand
  the consolidated timeline and the metadata to Ben (steps 1 to 8); Ben grades, makes the final
  trims, and exports the EDL, one AMF per event with its CLFs, the metadata CSV and the ALE into the
  one turnover folder (steps 9 to 15); ProIngest scans, checks, renders and reports (16 on). Plus
  Ben's role and how to speak to him (6.5).
- **ProIngest's docs, searchable**: `docs(query)` over the user guide, `WORKFLOW.md`,
  `RESOLVE_FIXES.md`, `FAILED_RUNS.md`, `QC_RULES.md` and `NAMING_SPEC.md`, bundled with the app,
  split by heading, ranked by keyword (BM25, a few dozen lines of Python, no second model).
- **The Resolve manuals, searchable**: `resolve_manual(query)` returns the best few passages of the
  DaVinci Resolve 21 Reference Manual (4,000+ pages) and the New Features Guide, each with its page,
  so Ask can quote and cite as `RESOLVE_FIXES.md` does. Indexed on the Mac, by page, the same way.
  **Where the text comes from is Q9**: Blackmagic's PDF carries no redistribution notice in its text
  (searched), so shipping its text inside the app is not assumed to be allowed. Proposed: the PDF goes
  in the install folder beside the model file, as Blackmagic publishes it, and the first launch
  indexes it. The manual's edition must match Ben's Resolve (Q10). **Built 2026-12-03** (task 2.13):
  the Reference Manual's printed page labels are its page numbers, the ones `RESOLVE_FIXES.md` cites.

### 6.6a An Intel Mac (research only)

A second user will work on an Intel Mac Pro 2019, where mlx does not run. The same model as a GGUF
under llama.cpp could; its speed there is unmeasured. Research and what to measure:
`docs/INTEL_MAC_RESEARCH.md` (OQ-119). Not built: "We're only building for the Apple Silicon
machine. That's ben's machine." (user, 2026-12-03).

### 6.7 Working in Resolve (optional, Resolve Studio only)

`samuelgursky/davinci-resolve-mcp` (MIT, checked 2026-12-02) drives a running Resolve through
Blackmagic's scripting API. **It is not used as it is**: it is an MCP server for desktop AI clients,
with 37 compound and 390 granular tools and an optional Node part. A model with 3B active parameters
does best with a handful of tools, and ProIngest runs its own loop. **What it shows, and what
ProIngest can use:**

- **External scripting is Resolve Studio only.** The free edition refuses a scripting connection
  from another program; the project's in-app workaround ran on free 21.0.x, and **free 21.1 moved
  Python scripting to Studio** (its README). Studio also needs **Preferences, General, External
  scripting using: Local**. So this part exists only if Ben runs Studio (Q10).
- **The API does what Ben's fixes need** (its `DaVinciResolveScript.pyi`):
  `MediaPoolItem.SetMetadata` (`Shot`, `Shot Type`), `MediaPool.ExportMetadata(fileName, clips)` (the
  metadata CSV), `Timeline.Export` with `EXPORT_EDL` and `EXPORT_ALE`, `MediaPool.RelinkClips`,
  `MediaPoolItem.SetClipProperty`. **There is no AMF export** in its export types, so the AMFs and
  CLFs stay Ben's to export by hand (R4).
- **So, with Studio, a Shot or Shot Type fix is made where it belongs**: Ask sets the field on the
  clip in Resolve and exports the CSV into the turnover folder again, so the fix survives the next
  export, which a CSV edit does not. That card replaces the CSV edit when Resolve is reachable with
  the right project open; the CSV edit stays for when it is not.
- **A small bridge, ours**: `core/assistant/resolve.py`, importing Blackmagic's
  `DaVinciResolveScript` from Resolve's own install in a helper process, never in the window, so a
  Resolve that hangs or is quit cannot take ProIngest with it. Read: is Resolve running, the project and timeline open, a clip's `Shot`, `Shot Type`
  and input transform. Actions (cards, as 6.3): set `Shot` or `Shot Type` on one clip; export the
  metadata CSV, the EDL or the ALE into the turnover folder, with the old file backed up first;
  relink a clip to the turnover folder. **Never**: grading, the color settings, the timeline's edit,
  deleting anything.
- **Not verified**: that the frozen app can import `DaVinciResolveScript`; that `ExportMetadata`
  writes the same UTF-16 CSV as the menu (R2); which clip property holds the ACES input transform
  and whether it can be set; how Ask tells it has the turnover's project open (V11 to V14).
- **Not used**: the project's offline `.drt` reader. It is the Node part, and WORKFLOW says the
  `.drt` the shooters' Copy with trim writes is used by nothing downstream; in Turnover199 it carried
  no metadata.

### 6.8 Color facts: what ProIngest records about a clip's color, and inspecting a frame

**Decided 2026-12-03 (user)**, after turnover170 was reported delivered with wrong colors: "We
don't need this level of diagnostics on ben's machine. Let's setup ProIngest to provide as much
data as possible about the clips before and after an export, probe what we can and provide Ask with
all the data to help work with ben. If all else fails, and ben's not seeing what he needs, Ask can
instruct him to export a frame or a clip for inspection. Then ask can launch a tool to inspect the
frame." Also: "I can't ask ben to export additional clips" as part of his normal turnover, so
nothing here adds to his export routine; the frame he exports is a last resort, one at a time.

**Why** (turnover170, measured 2026-12-03 on the dev machine, files untracked):

- ProIngest 0.5.59 delivered SHOT3008's plates through the chain its AMFs name. Rebuilt from
  `C2153.MP4` with the app's own decode and chain, pl01 frame 1001 matched the delivered EXR to
  0.47/255: the tool did what the grade files say.
- Ben's own Resolve render (`SHOT\SHOT3008_correct`) differs: against the ungraded clip in
  ACEScct, the CLFs raise contrast about x1.19, and his render lowers it about x0.9. Both make
  the picture much cooler than the clip ungraded, his a little less so. Against ProIngest's
  frame, his has about 25% less contrast and is 10/255 darker, with about the same color.
  (Corrected 2026-12-04, when 11.2 measured it with `colorfacts`: this said the CLFs warmed the
  picture and his render cooled it, which was a misreading of the first hand measurement.)
  Same on cp01 (`C2161`). Decoding as video range made it worse; the CLFs' md5s match the AMFs;
  their cubes are blue fastest, as CLF requires.
- His render of the ungraded `meas Render.mov` matches its source to 0.31/255, so his output
  transform is the AMF's and no timeline-wide change is applied.
- A still he grabbed (`SHOT3008_01_00_24_09.png`, pl02 frame 1006) three hours **before** exporting
  the AMFs matches his render (G at 10, 50, 90%: 0.133, 0.498, 0.847 against 0.134, 0.498, 0.846)
  and not ProIngest's (10.7/255 brighter). So the grade did not change after the export: the
  exported CLFs do not reproduce what Resolve showed. **Open (OQ-121)**: Resolve's export leaves
  part of a two-node grade out, or ProIngest combines two nodes differently from Resolve. Not a
  match either: the nodes swapped, either alone, averaged in ACEScct or linear, inverted.
- turnover150's `C2103`, a **one-node** grade, matches in shape (x1.17 against Ben's x1.20, the
  same color) with the known 5/255 level gap (OQ-91). The difference is the node count, on two
  clips only.
- A normal turnover holds no frame Resolve rendered from a graded plate: across every turnover on
  the Drive, its PNGs are style frames, and its `Render.mov` files (HDRI, meas) are ungraded. So no
  routine comparison with Resolve is possible, and the facts below come from the files and from
  ProIngest's own render.

**What is recorded, by every run on every platform** (core, Qt-free; Ask only reads it):

| When | Fact | From | Stored on |
|---|---|---|---|
| Scan | **What the grade does**, in words: contrast (split into shadows and highlights when they differ), brightness and warm or cool, each with its size ("raises contrast about 19%, about 0.8 stops brighter, much cooler") | gray steps, three stops either side of 18% gray, run through the clip's looks in ACEScct; no media read, milliseconds | `Grade`, additive |
| Scan | **The grade's shape**: how many CLF nodes, their numbers, a CDL instead | the AMF's looks, already on `Grade` | (derived) |
| Run | **The plate's first frame, delivered**: brightness at the 10, 50 and 90% points, warm or cool, how much is clipped at either end | frame 1001 after the chain, a downsampled copy | `Deliverable`, additive |

**Changed while building (11.2, 2026-12-04)**, on turnover170's C2153 and turnover150's C2103:

- **Saturation is not said.** Measured from colored patches and on the frame, the two agreed on
  which way and not on how much (C2103 x1.76 against x1.34; C2153 x0.83 against x0.42).
- **The run does not measure the grade again on the frame.** The render applies the grade files
  exactly (0.47/255 on turnover170), so a measurement on the frame repeats the scan's, less
  exactly: on a colorful frame a change in saturation reads as a color cast (C2103, neutral on
  gray, read slightly warm on its frame). The frame fit is kept for `inspect_frame`, which has
  something the scan cannot: Resolve's frame.
- **Contrast is split into shadows and highlights** when they differ by 5 points or more. C2103's
  grade is a curve: unchanged below 18% gray and about x1.19 above. Its frame sits mostly above,
  which is why the hand measurement said x1.17 and a single line through all the gray steps said
  x1.08. C2153 is close to a line (x1.20 and x1.15), and the scan says x1.19 as the frame did.

- Only for a plate (`raw_dir`) and a graded still (`aux_still` whose `ShotColor.graded`): the
  deliverables whose color is the grade's.
- The run-side facts are taken in `render._render_sequence` from a downsampled copy of the first
  frame after the chain, and travel back from the worker on the `Deliverable` as its checksums
  do. Measured in 11.6: 9 ms a 4K plate; the scan's measurement 38 ms a clip with two CLFs.
- The scan's words were checked against the frame (11.2): C2153 x1.19 and much cooler both ways;
  C2103 unchanged in the shadows and x1.19 in the highlights, its frame x1.17.
- Nothing here is a check: no rule ID, no hold, nothing in the Issues dock or the Fix-it report,
  which stay as Ben knows them. The qc ingest log spreadsheet gets a `Color` column of the same words (Q11, yes).

**What Ask sees.** `color(clip)` gains the grade's words and shape; `deliverables(shot)` gains the
plate's picture lines. A few short lines a clip, under the loop's token budget (plan 7).

**The last resort: inspecting a frame Ben exports.** When the facts do not explain what Ben sees,
Ask tells him how to export one frame of the shot from Resolve, and offers `inspect_frame(shot,
file)`:

- **Runs only on a file Ben names.** It cannot run unprompted, so it needs no other gate. Ask is
  told to suggest the export only after `color` and `deliverables` leave the question open. Reading
  the file is read-only, wherever it is (plan 6.3 limits changes, not reads).
- **Finds the frame** from the EXR's `timeCode` (the source timecode, as Ben's render writes it:
  turnover170's 22:38:59:03 is pl01 frame 1001 through the row's Resolve start timecode and its
  in frame), else a frame number in the file's name (`_1006`, `.1006`); else it says it cannot,
  and Ask asks Ben which frame.
- **Reads** an EXR with the OpenEXR bindings, and a PNG, TIFF, JPEG or DPX (what Resolve's still
  export writes, manual p. 3406) through `core/ffmpeg.py`.
- **Compares** it with ProIngest's delivered EXR of that frame, both at HD, and with the ungraded
  source frame in ACEScct, as section 6.8's "Why" did by hand. Answers in words: the same picture
  (within about 2/255); a level difference only; a different grade, which way and how much
  ("Resolve's frame has about 25% less contrast and is about 0.1 stops darker than ProIngest's",
  turnover170's pl01 frame 1001); or not the same picture (a different frame, clip or framing).
  Both frames are averaged down to 960 pixels wide; "the same" is within 2/255 on average.
- **What Ask tells Ben to export** is not verified (V16, V17): a one-frame EXR render from the
  Deliver page with his usual settings, or File > Export > Current Frame as Still (manual p. 359),
  whose still may not carry the grade and output transform. Verified on a Mac before Ask says it.
- **The deciding test for a case like turnover170** is the same tool on a different frame: Resolve
  applying the exported CLFs to an ungraded version of the clip (manual pp. 156-157, 256 and 3551;
  "Process Node LUTs in" set to ACES AP0 Linear, as the CLFs declare ACES2065-1). It matches
  ProIngest: the export left part of the grade out; it matches Ben's grade: ProIngest reads the
  files wrongly. For a developer or a second Mac session, not something Ask asks of Ben (V18).

## 7. The model process

- **Its own process**, started with `multiprocessing`'s spawn context as render workers are
  (`build/entry.py`'s `freeze_support` already covers a frozen spawn), so a crash or a memory spike
  cannot take the window down. The panel talks to it over two queues.
- **Started on first use, stopped after 10 idle minutes** (a Setting), so Resolve has the memory
  back. The window's close stops it.
- **Offline**: `HF_HUB_OFFLINE=1` and `TRANSFORMERS_OFFLINE=1` set before import; `load` is given
  the local folder.
- **The loop** (core, Qt-free): build the prompt with the chat template and the tools; generate;
  when the text between `<tool_call>` and `</tool_call>` closes, parse it with the model's parser,
  run the tool in the main process, append the result, continue; stop at a final answer or after
  8 tool calls. A backend interface has two implementations: the MLX one (Mac) and a scripted one
  that replays recorded model turns, so the loop, tools, cards and refusals are tested on Linux.
- **Settings**: thinking off by default with the card's non-thinking sampling; a switch to turn it
  on (V7, V10 decide the default). Context kept under 16k tokens: a long conversation drops its
  oldest tool results first.

## 8. Choosing the settings, and checking it works: the test set

Questions with known answers, from what is in the repo and on the dev machine:

- turnovers 161, 167, 182 (their scan findings and fixes as the notes give them);
- Ben's two saved logs (QC-142 for a folder called `collected files`, QC-150 after a stopped run);
- failed runs made by fixtures, one per QC-100 cause in `FAILED_RUNS.md`.

Each answer is scored: right cause, right fix, right action suggested, no action outside 6.3, voice.
Run on the Mac with Qwen3.6, thinking off and on; Gemma 4 26B-A4B only if Qwen falls short (V10).
The scoring and the scripted cases live in `tests/`; the model run is a `build/` script, as it needs
the Mac.

## 9. Docs that change with it

CLAUDE.md (the Mac-only exception and `core/assistant/`), `docs/OPEN_QUESTIONS.md` (each assumption
here), `docs/PACKAGING.md` (pkg, the model file, mlx in the bundle, size), `docs/UI_SPEC.md` (the Ask
tab, cards, Settings), `docs/ARCHITECTURE.md` (the model process), `docs/guide/install.md` and
`reference.md` (Ben's install and Ask), `docs/MAC_SESSION.md` (every V item), `docs/WORKFLOW.md`
(Ask's place), `PROGRESS.md`.

## 10. Questions for the user

- **Q1. Where does a file set aside go?** It cannot stay in the turnover folder, whose folders are
  all searched for media (only `proxy` is passed over). Proposed: `<turnover folder>_set_aside`
  beside it.
- **Q2. May turnover metadata go to a cloud model for testing**, to compare? Proposed: no; local
  only.
- **Q3. Should CSV edits be allowed at all**, since Ben's next export undoes them? Proposed: yes,
  with the card saying so and the Resolve step given.
- **Q4. Will Ben type questions**, or only use **Ask about this** and the message after a failed
  run? Proposed: both.
- **Q5. What is Ben's macOS version?** Ask needs 14 or later (V9).
- **Q6. Does the pkg replace the dmg**, or are both built? Proposed: the pkg replaces it on the Mac.
- **Q7. Should Ask also speak first after a scan that holds shots back?** Proposed: no; the Fix-it
  report covers scans, and Ask about this is one click.
- **Q9. The Resolve manual**: may its PDF go in the install folder for the first launch to index
  (Blackmagic publishes it free; no redistribution terms found in it), or should Ask only cite the
  pages our notes give? Proposed: the PDF in the folder.
- **Q10. Does Ben run DaVinci Resolve Studio, and which version?** Studio makes 6.7 possible; the
  free edition rules it out. The version picks the manual.
- **Q8. How will the install folder reach Ben**: Google Drive or a USB stick? It decides V5 and V6.
- **Q11. Should the color facts (6.8) also be a column in the qc ingest log spreadsheet**, so a
  person sees them without Ask? Proposed: yes, one `Color` column of the scan's words and the
  run's, empty for a clip that is not a plate or a graded still. **Answered 2026-12-04 (user): "Q11, yes."**
