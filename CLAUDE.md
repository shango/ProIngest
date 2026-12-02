# CLAUDE.md - ProIngest

## What this is
A single-user desktop app for macOS and Windows (PySide6, Python 3.11+) that ingests VFX shot turnovers. It reads a CMX 3600 EDL and a Resolve metadata CSV, both exported by the colorist, matches their rows to media in a turnover folder on a Google Drive mount, lets the VFX editor adjust In/Out per shot, then transcodes and names all deliverables per the studio spec, runs automated QC, and exports spreadsheets.

Read `PROGRESS.md` section 1 first: it is the handoff record, it says what is built, what is next and what was decided, and it is written to be picked up cold. Then `docs/WORKFLOW.md`, which is who does what in twenty lines. Then `PRD.md` and the docs it points to.

The docs are the spec. `PROGRESS.md` is the state. When code and docs disagree, fix one and say which; when `PROGRESS.md` disagrees with either, it is the one that is stale.

**Update `PROGRESS.md` in the same commit as the work it describes.** A handoff written from memory at the end of a session is the thing it exists to prevent.

## Ground rules
- Core logic lives in `proingest/core/` and must not import Qt. The UI in `proingest/ui/` is a thin layer over core. Everything in core must be testable headless.
- No rendering inside the UI thread. Long work runs in a worker process pool and reports progress through queues/signals.
- Frame math is integer only. Never store or compare timecode as floats. Integers throughout, and timecode is converted only at the boundary (`core/frames.py`). The project rate is 24 and is asserted, not read: an EDL states no frame rate.
- Every deliverable is written atomically: render to a temp name in the destination folder, verify, then rename. A crash must never leave a file that looks finished.
- Every check in `docs/QC_RULES.md` has a stable rule ID (e.g. `QC-012`). Log messages, row warnings, and spreadsheet exports reference the ID.
- Output names come only from `proingest/core/naming.py`. No string formatting of filenames anywhere else.
- Settings have sane defaults and are editable in the Settings page. Do not hardcode frame-length limits, handle expectations, or paths.
- ffmpeg and ffprobe are called as subprocesses through `proingest/core/ffmpeg.py`. Never shell out from elsewhere. All commands are logged verbatim so the user can reproduce a render.
- EXR output uses the `OpenEXR` Python bindings (3.2+ numpy API), not ffmpeg. ffmpeg does have an `exr` encoder, but it only offers none/rle/zip1/zip16 compression and cannot write the DWAA the spec requires, nor a `timeCode` header attribute.
- Write tests alongside features. Synthetic test media is generated with ffmpeg in a pytest fixture, never committed.
- Two targets: macOS on Apple Silicon, and Windows 11 x64 since 2026-10-28 (OQ-89), in parity: one codebase, no feature on one and not the other. **One exception: Ask**, the assistant (`ASSISTANT_PLAN.md`, OQ-111), is macOS on Apple Silicon only (user, 2026-12-02: "This only needs to exist in the macos version"). It lives in `proingest/core/assistant/`, Qt-free like the rest of core; the app without a model, and on Windows, is the app without Ask. Only the model process imports `mlx`. Use `pathlib` everywhere. Assume paths may be on a slow network mount; avoid repeated stat calls in loops (scan once, cache).
- Never hardcode a platform path. There is no `G:`, and the Google Drive mount is not detected either: the user points at a source root and a delivery root and both are remembered (OQ-25, `docs/UI_SPEC.md` section 13). Settings and logs go to `~/Library/Application Support/ProIngest` and `~/Library/Logs/ProIngest` on macOS, `%APPDATA%\ProIngest` on Windows, both answered by `QStandardPaths` in `ui/paths.py`. See `docs/PACKAGING.md`.
- CI runs the full suite on an arm64 macOS runner and an x64 Windows runner, and packages both, so most work needs neither machine. If you write something whose behaviour can only be confirmed by a person on a Mac, add a line to `docs/MAC_SESSION.md` **in the same commit**; on Windows, `docs/WINDOWS_SESSION.md`. A checklist assembled later from memory is what that file exists to prevent.

## Style
- Python 3.11, type hints everywhere, `ruff` and `mypy --strict` clean.
- Dataclasses or pydantic for data models; batch files are JSON with a schema version.
- Short functions, explicit names. Comments explain why, not what.
- No em dashes in UI strings or docs.
- US English everywhere, code and docs alike: "color", "colorist", never "colour" (user, 2026-10-29: a US company, and the British spelling confuses people).

## Commands
```
bash build/mac_build.sh      # a fresh Mac clone: environment, ffmpeg, checks, app, dmg (docs/MAC_SETUP.md)
./ProIngest.command          # run from the folder, no build; double-clickable in Finder
uv sync --extra dev          # installs exactly what uv.lock pins; or: pip install -e .[dev]
pytest -n auto                # the whole suite in parallel, as CI runs it
pytest -n auto -m "not slow"  # the everyday run; slow tests render full-size plates
ruff check . && ruff format --check . && mypy proingest tests build
python -m proingest          # run the app
python build/bump.py         # next patch version in every place it is written; or bump.py 0.6.0
python build/fetch_ffmpeg.py # the bundled binaries for this platform, untracked (macOS and Windows)
python build/fetch_ffmpeg.py --verify        # are they the pinned build
python build/fetch_ffmpeg.py --from ~/Downloads  # install ones downloaded by hand
python build/build.py        # PyInstaller app; a dmg on macOS, a setup exe on Windows (docs/PACKAGING.md)
python build/smoke_test.py dist/ProIngest/ProIngest   # drive a frozen build end to end
python build/screenshots.py   # the user guide's pictures; the shipped set is taken on a Mac
python build/guide_docx.py    # the user guide as one .docx, pictures embedded; after the screenshots
```

## Definition of done for a feature
1. Core function with unit tests
2. Wired into UI with a manual test note in the PR description
3. QC rule IDs added to `docs/QC_RULES.md` if new checks were introduced
4. `docs/OPEN_QUESTIONS.md` updated if you had to assume something
