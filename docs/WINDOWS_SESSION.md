# Windows session plan

## Why this file exists

The Windows build was made on 2026-10-28 for parity with the Mac app (OQ-89). The dev
machine is Linux, and CI runs the full suite, builds the installer, installs it and drives
the installed app through a whole turnover on a `windows-latest` runner on every push. What
CI cannot do is look at a window, or touch the editor's Google Drive. This file is that
residue, the Windows twin of `docs/MAC_SESSION.md`.

**The rule, as for the Mac:** if you write something whose behaviour can only be confirmed by
a person on Windows, add a line here in the same commit.

## What never needs a Windows machine

- **Building the installer.** The `package-windows` job builds `ProIngest-Setup-<version>.exe`
  and uploads it as `ProIngest-windows-x64`. Download it; do not build it.
- **Whether the app works at all.** That job smoke tests the build and then the copy the setup
  installed: a scan, a two worker render, both spreadsheets.
- **Encode quality, spreadsheets, naming, QC.** The same code and the same ffmpeg release as
  the Mac, and the same suite runs on the Windows runner.

## The checklist

Run it with a real turnover on a Windows 11 machine with Google Drive for desktop.

### Installing (2026-10-28, 0.5.50)

- [ ] Download the artifact zip from the CI run, unzip it, double-click
      `ProIngest-Setup-<version>.exe`. SmartScreen should say "Windows protected your PC";
      **More info**, then **Run anyway**. Note the exact wording if it differs, for the guide.
- [ ] The setup asks for no administrator password and installs into
      `%LOCALAPPDATA%\Programs\ProIngest`. A Start menu entry named ProIngest opens the app.
- [ ] Settings land in `%APPDATA%\ProIngest\settings.json` and the log in
      `%APPDATA%\ProIngest\logs\proingest.log` (Settings shows the log folder).
- [ ] Double-click the Start menu entry again while it is open: a box says ProIngest is
      already open, and no second window appears.
- [ ] Install the next version over it: it upgrades in place, with settings kept. Then
      uninstall from Settings > Apps: the folder in `Programs` goes, `%APPDATA%\ProIngest`
      stays.

### The window (2026-10-28, 0.5.50)

- [ ] The window, the shot list and the Settings page read correctly at 100% and at 150%
      display scaling. The menu bar is in the window, as Windows does it, with About, Settings
      and Quit under the ProIngest menu (OQ-89, item 7). Say if Windows users expect File >
      Exit instead.
- [ ] The monospaced values in Settings (the library names) show in Consolas, not a
      proportional fallback.
- [ ] Ctrl+R runs, Ctrl+. stops, Ctrl+K skips, Ctrl+F finds.
- [ ] A turnover folder dragged in from Explorer is added, several at once.
- [ ] Opening a delivery folder from the app opens it in Explorer.
- [ ] No console window flashes up during a scan or a render.

### Google Drive and paths (2026-10-28, 0.5.50)

- [ ] A turnover on the `G:` drive (Google Drive for desktop) scans, and a render to a
      delivery root on `G:` finishes with every deliverable renamed from its `.part`. Drive
      for desktop can hold a file open while it uploads; a rename that fails shows as a
      render error naming the file, so note any.
- [ ] Since the 2026-11-08 review a refused rename or removal is tried again for about four
      seconds before it fails, and a failed one leaves no `.part` behind. Render to `G:`
      while Drive is uploading the shot folder: no `.part` is left in it afterwards, and a
      second Run does not fail with "left from an earlier run" unless a file really is held.
- [ ] A turnover folder whose name has an apostrophe, a comma or brackets renders burn-ins
      and LUTs (the filter path escape, fixed 2026-10-28 on both platforms).
- [ ] A delivery path longer than 260 characters: PyInstaller's manifest declares the app
      long path aware, but Windows honours that only when `LongPathsEnabled` is set in the
      registry. Note whether a deep delivery root fails, and how.
- [ ] Save logs to CSV from the File menu, and open it in Excel: the header block names
      Windows and ffmpeg `9.0.1-essentials_build-www.gyan.dev`.

### Review fixes (2026-11-08)

- [ ] Double-click a line in the Deliverables tab: **one** Explorer window opens on its
      folder, not two. Double-click an Issues line: the list selects that shot once.
- [ ] Bump the version with `python build/bump.py` and run `git diff --stat`: only the
      version lines change, with no whole-file line ending churn.
- [ ] A stringout with a missing media card whose path is long (a turnover on `G:` a few
      folders deep): the path on the card breaks after a `\`, never mid-name (review,
      2026-11-08; before that only `/` was a break).
- [ ] Save a new batch as `melt_10.30` in the Save dialog: the file is `melt_10.30.pibatch`,
      the batch bar names it `melt_10.30`, and no other batch in the folder is overwritten.
- [ ] Stop and close during the stringout, and a crash mid run (review, 2026-11-08, OQ-96,
      OQ-97): Stop during a run's stringout step stops it with nothing left behind and the
      reports written; closing during it closes with no crash dialog; ending the task in Task
      Manager mid render, then reopening the batch on `G:`, shows the landed files done and
      Run finishes the rest at v01.
- [ ] The CSV View tab (2026-11-11): scan a turnover on `G:`, open Details, CSV View: one line
      per clip, six columns, problems in red or amber with a dot and a tooltip; Show all
      columns adds the CSV's columns and scrolls sideways; nothing freezes while it reads.
      Scrolled sideways, File Name stays at the left, its rows level with the rest at 100%
      and 150% display scaling. Delete an AMF in Explorer and press Refresh View: that
      clip's AMF turns red `missing` with no re-scan. With two turnovers, ◀, ▶ and the
      list page between them and move the shot list's selection; the list is readable.
      Re-export a CSV and press Refresh View: the amber changed-since-scan line shows, and
      Re-scan clears it.
- [ ] The polish pass (2026-11-11): the scroll bars are thin and dark, not the light gray
      Windows ones; tooltips and every dropdown list are dark; Run is filled blue when it can
      run; the bands between the docks drag and turn blue on hover; at 150% scaling the CSV
      View's chevrons are sharp.
- [ ] The review of 2026-11-11: with the day's `qc_ingest_log_...xlsx` open in Excel, Export
      again: after a few seconds of retrying it reports a failure (note what it says), and no
      `.xlsx.part` is left in `_reports`. With the batch file in a Drive folder mid sync, edits autosave.
- [ ] The review of 2026-11-11, chunk D: clone the repository on Windows with Git's default
      `core.autocrlf=true`, run `python build/fetch_ffmpeg.py --verify`: it passes, and
      `git ls-files --eol proingest/resources/ffmpeg` shows `w/lf` for `LICENSE.ffmpeg.txt`.
      With `settings.json` open in an editor that locks it, change a setting and Apply: it is
      saved after a moment, or fails once with no `settings.json.part` left beside it.
- [ ] The review of 2026-11-11, chunk E: a chooser whose start folder (the delivery root, the
      last folder browsed) has been deleted opens somewhere sensible, not an error; and closing
      during a scan of a G: folder with the network pulled takes about 5 seconds, not 50.
- [ ] A worker that dies mid run (review 2026-11-11, chunk C): start a Run of several shots,
      and in Task Manager end one `ProIngest` worker process while references are encoding.
      Every `ffmpeg.exe` of the other workers ends within a second or two (their kill-on-close
      job), and the retried jobs land rather than fail QC-100 over a held `.part`. Press Stop
      mid reference encode: its `ffmpeg.exe` ends at once and the row reads stopped, not failed.
- [ ] The Fix-it report's folds (2026-11-30): open a Fix-it report with more than four clips under
      one thing to fix in Edge, the default browser: the clips are folded under "N clips. Show
      them" and open on a click, and "Worth a look" is folded under the fixes.
