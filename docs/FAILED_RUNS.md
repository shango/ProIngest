# When a run fails

How to read a run that did not deliver everything: what ProIngest shows, where the log says why,
and what to do for each kind of failure. The companion to `docs/RESOLVE_FIXES.md`, which covers
what a scan finds; this page covers what a **run** finds: the delivery folder (QC-062), the files a
run writes (QC-100 to QC-151), the stringout (QC-142 to QC-144) and the plate metadata CSV
(QC-145).

Written 2026-12-02 (user: "start on the failed run notes"), as the second source for the assistant
that will talk Ben through a turnover (memory `llm-assistant-mac-only`). Every message quoted here
is from the code as of 0.5.59 or from a saved log of Ben's; a step nobody has confirmed says
**not verified**. **When a run's failure message or a QC-1xx rule changes, change this page in the
same commit.**

**The Fix-it report does not list any of this.** It reads only the rules in `fixit.ADVICE`, all of
them found at scan, so a failed render, a failed check on a written file and a failed stringout are
not in it. The log, the shot list and the QC log are where a failed run shows.

## What a failed run looks like

- **The banner** above the list at the end: `Batch complete: 27 done, 1 failed, 2 skipped. Exports
  written to ...`, or `Run stopped: ...` when Stop was pressed. The counts are files, not shots.
- **The shot's dot is red and its row is tinted red** (`docs/UI_SPEC.md` section 3). Hovering the dot
  lists the rule IDs and messages.
- **The Deliverables tab** of the Details dock, with the shot selected, lists each file with status
  `failed` and the rule IDs it failed.
- **The QC log** (`qc_ingest_log_<batch>_<date>.xlsx` in `<delivery root>/<show>/_reports/`): the
  **Issues** sheet has a line per finding, its Effect column reading `<file name>: failed`; the
  **Deliverables** sheet has PASS, FAIL or NA under each QC-1xx rule for every file.

### What happens to a file that fails

- **It is never delivered under its name.** Every file is written to `<name>.part` in the shot's
  folder, checked there, and only renamed once it passes. One that fails a check is deleted; one
  that failed to render leaves nothing (QC-100).
- **The files of the shot that did pass stay delivered.**
- **The shot then waits.** The next Run leaves it alone, and when every shot is done or waiting, Run
  says `Nothing to render: every shot is complete, skipped or waiting for a Re-scan`. Fix the cause,
  then right-click the shot (or its turnover heading) and choose **Re-scan**: the next Run renders
  the whole shot again, at the next version if any of it was delivered (`docs/UI_SPEC.md` section
  15b).
- **A stopped run is not a failure.** Pressing Stop leaves the unfinished files `skipped` and says so
  under QC-150, and the next Run finishes them at the same version with no Re-scan.
- **Only an unwritable delivery folder stops a run** (QC-062). Every other failure is one file of one
  shot, and the rest of the batch renders.

## Reading the log

**Getting it.** **File > Save Logs as CSV...** (also at the right of the Log tab's filter bar) writes
every log file ProIngest has kept into one CSV, which is what to send when asking for help. It starts
with ABOUT rows (ProIngest version, macOS version, Python, ffmpeg, batch), then columns `Time, Level,
Source, Message, File`. The files themselves are in `~/Library/Logs/ProIngest`: `proingest.log` for
today and `proingest-YYYYMMDD.log` for each of the 14 days before.

**What to look for, in the order a run writes it.** Each line's Source column says which part of
ProIngest wrote it.

| Message starts with | Source | What it says |
|---|---|---|
| `Run started: N jobs on N workers` | `proingest.ui.run_controller` | The run began. A job is one file. |
| `running: <command>` | `proingest.core.ffmpeg` | An ffmpeg or ffprobe command, word for word, so it can be run again by hand. The decode of a clip names its source file. |
| `wrote <path>` | `proingest.core.render` | A file passed its checks and was delivered under its name. |
| `<file name> failed post-render QC and was not delivered` | `proingest.core.render` | A file was written, failed a check (QC-101 to QC-121), and was deleted. |
| `after the run: <turnover> / <shot> (<clip>) / <file name>: QC-1xx <message>` | `proingest.core.qc` | Why a file failed. One line per finding, at its own level. |
| `after the run: <turnover>: QC-142 ...` | `proingest.core.qc` | The turnover's stringout was not written. |
| `after the run: QC summary: N errors, N warnings, N info; ...` | `proingest.core.qc` | The count of everything above. |
| `Run finished: Batch complete: N done, N failed, N skipped. ...` | `proingest.ui.run_controller` | The banner's words. `Run finished: Run stopped: ...` after Stop. |

**The `after the run:` lines are the place to start**: the rule ID and the message after it say what
failed. The `after the scan:` lines before them are what the scan found, which is the Fix-it report's
business. `holds this shot back` at the end of a line is a scan error that kept the shot out of the
run, not a failure in it.

**At the Settings log level Warning**, the info lines and the `running:` commands are not written.
The default is Info, which writes them.

## Failure by failure

Each section gives the rule, the words of its message that tell the causes apart, the fix, and
whether it can be fixed by renaming or moving a file or editing the CSV. The last step of every fix
is **Re-scan** on the shot, then Run.

### QC-062. The delivery folder cannot be written to. (stops the run)

A popup, **The run cannot start**, and nothing is rendered. The message after the rule ID:

- `no delivery root is set`: choose one; Run asks for it.
- `nothing on the path to <folder> exists`: the drive holding it is not mounted, often Google Drive
  not running or signed out. Start it, or choose another delivery root.
- `<path> is not a directory`: the chosen path is a file.
- `<path> is not writable: <reason>`: no permission, or a shared drive Ben can view and not edit.

No Re-scan is needed: run again once it is fixed.

### QC-100. A file was not made.

The render stopped before there was a file to check, so every other QC-1xx reads NA for it. The
message is the file name and then the reason; the words that tell the causes apart:

| The message says | Usually | Fix |
|---|---|---|
| `<clip> gave N of M frames from <in>-<out>: ...` or `the source gave no frame at N` or `wanted N frames and the source gave M` | The clip ends before the shot's Out. It was replaced with a shorter or incomplete copy after the scan, or Google Drive had not finished downloading it. | Let Drive finish, or copy the clip into the turnover folder again. If the clip really is shorter, pull the Out in. |
| `... timed out after N s` at the end of the line above | Reading the clip stalled: a slow or dropped network mount. | Check the drive is still mounted and run again. |
| `decoding <clip> failed: <ffmpeg's words>` | The clip is damaged part way through, which the scan's quick read did not reach. | Copy it in again, or export it from Resolve again. |
| `source frame <path> is missing` | A frame of an image sequence was removed or renamed after the scan. | Put the frame back (QC-015 in `docs/RESOLVE_FIXES.md`). |
| `has no source resolution` or `has no frame rate` | The clip opened at scan but its picture size or frame rate could not be read: a damaged file or an unusual format. | Copy it in again. If it repeats, send the saved log. |
| `no audio was produced from <file>` or `extracting audio from <file> failed` | The sound file or the clip's sound cannot be read. | As QC-042: copy the sound file in again. |
| `<path> already exists; the planned version is not free` | A file with that name appeared in the delivery folder after the run was planned: another copy of ProIngest, or a file copied in by hand. | Re-scan: the shot is planned again at the next free version. |
| `<path>.part is left from an earlier run and could not be removed` | Google Drive, or another app, still has a file open from an earlier run. | Wait for Drive to finish syncing, then Re-scan. |
| `No space left on device` | The disk is full (the free space check was retired 2026-11-11, so this is how a full disk shows). | Make room. What Google Drive's mount says when it is full is **not verified**. |
| `the worker stopped: ...` | The render process crashed twice on this file. | Re-scan and run once more. If it happens again, send the saved log. |
| `writing <name> failed: ...`, `could not write <path>: ...`, `the encode reported success and wrote nothing`, `wanted N frames and the encode wrote M` | Writing the file failed: usually a full disk or a mount that dropped. | Check the disk and the mount, then run again. If it repeats, send the saved log. |
| `nothing was written to <path>`, `no phase B checks for a ... job`, `no renderer for a ... job` | A fault in ProIngest, not in the turnover. | Send the saved log. |

Without Resolve: **yes, for a clip**. Copying a clip or a sequence frame into the turnover folder
again is a file copy. Pulling an Out in is a trim in ProIngest. The rest is not a file of Ben's.

### QC-101 to QC-121. A file was made but came out wrong.

Errors: QC-101 to QC-106 (an EXR sequence or still), QC-110 to QC-113 and QC-115 (a reference
mp4), QC-120 and QC-121 (a sound file). Each compares the file just written with what was planned:
frame count, frame numbers, header, size, compression, checksum, frame rate, length.

**None of them is about Ben's turnover.** The clip was read and the file was written; it came out
different from the plan, so ProIngest deleted it. The causes are a write that was cut short (a full
disk, a dropped mount) or a fault in ProIngest. **Fix**: check the disk and the mount, Re-scan, and
run once more. If the same file fails the same rule again, send the saved log and the QC log.

Without Resolve: nothing to fix in the turnover.

### Warnings on a delivered file: QC-107, QC-114, QC-121

The file was delivered; these are worth a look.

- **QC-107**: one EXR frame is under a tenth of the sequence's typical size, which is usually a
  black or empty frame. Look at the clip at that frame in Resolve: a fade to black is fine.
- **QC-114**: a reference mp4 has sound when none was expected, or none when it was. Only a plate's
  reference carries sound.
- **QC-121** as a warning: a sound file was delivered at the bit depth it came in at. Since
  2026-09-23 every scanned shot's sound is cut and written at 16 bit, where this is an error instead.

### QC-150. Not every file of a shot was made.

`N deliverables are not done: <names>`. Seen in Ben's log after a stopped run: `1 deliverables are
not done: SECA0005_cp02_raw_4k_v01`.

- **After Stop**: nothing to fix. The next Run finishes the shot at the same version.
- **After a failure**: the named file has its own QC-100 or QC-1xx line; fix that one.

### QC-151. A delivered file's name does not match its plan.

A fault in ProIngest: names are made in one place and read back to check them. Send the saved log
and the QC log. Nothing in the turnover causes it.

### QC-142. The stringout was not written.

The stringout is built after the files of the run, one per turnover, and is the line under its
heading. A red dot there and `the stringout was not written: <reason>`. The reason:

- `<folder> gives no turnover number, date and shooter, so the stringout has no name`. Seen in Ben's
  log, for a folder called `collected files`. The turnover folder's name must read
  `turnover###_MM_DD_YY_<shooter>`, as `turnover161_10_28_26_ericscheid`; the scan said so as
  QC-005. **Fix**: rename the folder in Finder. ProIngest then no longer finds it (QC-069), so
  right-click its heading, choose **New Folder Location...** and pick the renamed folder, which
  scans it again. Then right-click the heading and choose **Build Stringout**.
- `<folder>'s EDL cuts nothing`: the EDL has no events. Export it again (R3 in
  `docs/RESOLVE_FIXES.md`).
- `no row of <folder> has a shot code, so there is no show to file under`: no clip's Shot reads
  (QC-010 in `docs/RESOLVE_FIXES.md`).
- `could not read <EDL>`, `<EDL> carries no video events`, or a timecode problem in the EDL: the
  EDL cannot be read, as the scan says under QC-002. Export it again (R3 in
  `docs/RESOLVE_FIXES.md`).
- `a process converting the EXRs died: ...`, ffmpeg's words after a segment or the join, or the join
  failing its own check: a fault, a full disk or a dropped mount. Try **Build Stringout** again; if it
  repeats, send the saved log.

Building the stringout again needs no Re-scan: **Build Stringout** on the heading.

Without Resolve: **yes, for the folder name**: a folder rename, then New Folder Location.

### QC-143 and QC-144. Stringout events that are stand-ins or black.

- **QC-143** (info, green dot): events with no delivered EXR, cut from their HD reference or their
  source instead. Nothing to fix; hovering the dot names them.
- **QC-144** (warning, red dot): `events <list> show a missing media card: their files are not in
  the turnover folder` is a clip the CSV names that is not in the folder: fix it as QC-012 in
  `docs/RESOLVE_FIXES.md`. `events <list> have nothing to show and are black` is an event no CSV row
  names: see QC-068 there.

### QC-145. The plate metadata CSV was not written.

Each shot folder a run delivers plates into gets `<shot>_metadata_vNN.csv`, a row per plate, for
the plate tracker. A red dot on the shot's plates and `The plate metadata CSV <name> was not
written: <reason>`. The plates themselves are delivered. The reason is the system's: a full disk,
a dropped Google Drive mount, or a shot folder that cannot be written to. **Fix**: free the space
or wait for Drive, then **Run** again: the next run that ends writes the file again without
rendering the plates.

An empty cell in the file is not a failure: it is a value the metadata CSV did not have. Fill it
in Resolve, export the CSV again, and re-run the shot.

Without Resolve: **yes**, nothing in the turnover causes it.

## What a rename or a CSV edit can fix

| Failure | Fixed by |
|---|---|
| QC-100, a clip shorter than planned, damaged, or missing a frame | Copying the file into the turnover folder again |
| QC-100, a `.part` left over or a version not free | Waiting for Drive, then Re-scan; nothing to edit |
| QC-142, the folder gives no number, date and shooter | Renaming the turnover folder, then New Folder Location |
| QC-144, a missing media card | As QC-012: renaming a file back to the CSV's `File Name` |
| QC-101 to QC-121, QC-151 | Nothing in the turnover; send the log |
| QC-145 | Nothing in the turnover; free the space or wait for Drive, then Run |

**No failed run is fixed by editing the CSV.** A CSV problem shows at scan, in the Fix-it report.

## When nothing here fits

Send two files: the log from **File > Save Logs as CSV...**, and the QC log xlsx from
`<delivery root>/<show>/_reports/`. The log holds every finding and every ffmpeg command, so the
failed render can be run again by hand. **Save the log right after the run**: each day's file is
kept for 14 days.

## Not covered or not verified

- **Neither saved log of Ben's has a QC-100 or a QC-101 to QC-121 failure** (0.5.18 and 0.5.55), so
  every message above for those rules is quoted from the code, not seen in a real run.
- What macOS or Google Drive says when the Drive mount fills up, or drops, part way through a write.
- The Fix-it report says nothing about a failed run. Whether it should is not decided.
