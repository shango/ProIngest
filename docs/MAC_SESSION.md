# Mac session plan

## Why this file exists

The dev machine is Linux and the target is macOS on Apple Silicon. Almost everything is
verifiable without a Mac: CI runs the full suite on an arm64 runner on every push, and any
deliverable the tool produces (mp4, xlsx, EXR) can be inspected on any machine. What is left
is a small residue that needs a person looking at a screen, or the real turnover data.

This file is that residue. It exists so that a paid Mac session is **execution, not
exploration**. An hour of unplanned poking about costs more than the machine does.

**Getting the repo running on the machine is `docs/MAC_SETUP.md`, not this file.** Do that
first, including the ffmpeg binaries and the PATH line that stops the media tests skipping
themselves, and start here once `python -m proingest` opens a window.

**The rule, also in `CLAUDE.md`:** if you write something whose behaviour can only be
confirmed on a Mac, add a line here in the same commit. A checklist assembled at the end from
memory is the thing this is meant to prevent.

## What never needs a Mac

Do not rent for any of these. Listed because the instinct to rent is usually wrong.

- **Building the `.app`.** CI compiles it, and since M7 that is a fact rather than a plan: the
  `package-macos` job builds the bundle and the dmg on an arm64 runner every push and uploads
  the image as a run artifact. Download it; do not build it.
- **Whether the bundle works at all.** `build/smoke_test.py` runs in that job and drives the
  packaged binary through a whole turnover - scan, a two worker render, both spreadsheets. A
  missing hidden import, an uncollected otio plugin manifest or a broken worker pool fails CI.
  What it cannot judge is anything with a window in it, which is what the checklist below is.
- **Measuring the installed size.** `build/build.py` prints it and the dmg's size into the run
  summary on every build, against PRD section 8's budget.
- **Judging encode quality.** A reference mp4 is a normal file. Download the CI
  artifact and watch it on Linux or Windows.
- **Spreadsheets, QC rules, naming, frame math, the batch file.** Pure logic, fully covered by
  the suite.
- **Most of the UI.** Qt is cross-platform: the shot list, delegates, keyboard model,
  validation coloring, docks, metadata pane and theme are all built and iterated locally.
  Only the platform-specific surface below needs a Mac.

## The 0.5.0 build, in order (2026-09-23)

What the review of 2026-09-23 changed, checked on the editor's Mac with the real folder. The old
chunk 7 of `docs/TO_A_WORKING_BUILD.md`, in the order that wastes least.

- [ ] **Gamma 2.35 on graded output (2026-12-01).** Run a turnover Ben graded, then open one
      plate frame beside Ben's Resolve export of the same frame (as with `C2103`, OQ-91). The two
      should now look the same brightness; measured on 2026-11-12 the lift leaves about 2.6/255.
      Check a graded color chart too: it should come out graded, like the plate, and an ungraded
      one should look as before (linear, dark in a viewer with no view transform).
- [ ] **The Resolve steps in `docs/RESOLVE_FIXES.md` (2026-12-02), in Ben's Resolve.** Note his
      Resolve version. Then the five marked "not verified": (1) R5, what Project Settings, Color
      Management calls the camera menu ("ACES Input Device Transform" or "ACES Input Transform")
      and the Media Pool right-click item that sets it for one clip; (2) R1, which Metadata Groups
      entry holds Shot and Shot Type; (3) R8, the Deliver settings that give an HDRI pre-render in
      sRGB Linear, ungraded; (4) QC-079, the ACES Output Device Transform item that writes
      `Rec709-D65_100nit_in_Rec709-D65_Gamma2pt2`; (5) QC-082, what makes an AMF export carry a
      CDL instead of a CLF. Also confirm **Timelines > Export > AMF > Dailies Request** writes the
      CLFs beside the AMFs, which the manual does not say.
- [ ] **The version in view (2026-09-29, 0.5.17).** Open the app: the title bar reads `ProIngest 0.5.17`
      and so does the right end of the status bar, and the status bar one still reads it after a Scan
      and a Save. Say whether the title also shows in full screen (macOS hides the title bar there).
- [ ] **Fix-it report (2026-10-06).** Scan turnover135, click **Fix-it report** under the shot
      list: the page opens in the default browser (Safari or whichever is set), not in the app,
      and the file is in the delivery root's `_reports/`. Check it reads in both light and dark
      mode, and that the link is greyed during a scan.
- [ ] **The AMF's CDL as the grade (2026-10-06, 0.5.23).** Run turnover134 once Ben's fixes are
      in. Open `SECA0009_pl01_ref_HD_v01.mp4` beside Ben's own Resolve playback of the same frame:
      the brightness and color should match. The tool applies the CDL in ACEScg, unclamped, as
      the AMF states; CI proves the maths, only Ben's screen says it is what Resolve does.
- [ ] **No unverified Fix-it claims (2026-10-12, 0.5.40).** Rescan the INCA turnover with
      `DJI_0293_S005.mov`: its line says which file gave 'Rec.709 (Scene)' (the CSV's Input Color
      Space column, naming any AMF it passed over), and never "Reported by the clip's AMF".
- [ ] **The Fix-it report by clip name (2026-10-12, 0.5.39).** Open turnover134's Fix-it report in
      Safari: each clip line starts with its timeline name in code type, then its shot and
      `at <timecode> on the timeline`, and a message shared by several clips appears once above
      them. Jump Resolve's playhead to one of the timecodes: that clip is there.
- [ ] **Turnover150 (2026-10-30, 0.5.53).** Scan `turnover150_10_08_26_ericscheid-footage` and
      Build Stringout from its heading: it is written (it failed with `start_frame` out of range
      before), event 002 (`C2098.MP4`) shows the same frames as Resolve's timeline, and events
      013 (`C2112`) and 021 (`C2075`), each shot's second color chart, show their charts rather
      than black. No QC-086 on the three HDRI renders. Run it: each of INCA3001, 3004 and 3005
      gets `<shot>_pl01_HDRI01_v01.mp4` and no EXR, and the tracker's HDRI column names that mp4.
      Checked on Windows from G: by script on 2026-10-30, not in the app window.
- [ ] **The LDRI (2026-10-08, 0.5.37).** Once Ben sends a turnover with an LDRI (`Shot Type`
      `LDRI`, a JPG or PNG, its pre-render `<image> Render 1.mov` on the timeline), scan and run it.
      Its stringout event plays the pre-render exactly as Ben's Resolve timeline shows it, with no
      grade; **since 2026-10-30 the shot folder gets only `<shotcode>_pl01_LDRI01_v01.mp4`**, its
      pre-render, and no copy of the image (Ben delivers it by hand); the tracker's HDRI cell for
      that shot is empty. Move the pre-render out and re-scan: QC-083, the event is black and no
      mp4 is delivered. No sample has one yet.
- [ ] **The stringout optimised (2026-10-08, 0.5.36).** Build turnover135's stringout from the
      app with Workers at 4 and time it: 3m00s on the Linux dev box (26m15s in 0.5.35). Activity
      Monitor shows several ProIngest processes busy at once early on, then several ffmpeg. Open it
      beside a 0.5.35 stringout of the same turnover: the same picture and color (the views are
      now a baked LUT, measured at 0.06/255 off on average). Confirm nothing appears in the
      delivery root's `_reports` but the stringout itself while it builds (the scratch files now
      go to the Mac's temp folder), and that the bundled ffmpeg has `utvideo`
      (`ffmpeg -encoders | grep utvideo`).
- [ ] **The stringout's time left (2026-10-07, 0.5.35).** Build a stringout: its line's Notes
      cell says "Estimating time left", then "About ... left" after the first event, counting
      down each second and re-estimating at each event; it clears when the line turns green.
- [ ] **The HDRI pre-render on the timeline (2026-10-07, 0.5.34).** Build turnover134's and
      turnover135's stringouts. Each HDRI event plays Ben's `... Render.mov` and looks exactly as it
      does on Ben's Resolve timeline (shown as it is: its AMF has no CLF and no CDL, and reads it
      back through Rec.709 Gamma 2.2). 135 delivers `SECA0012/13/14_pl01_HDRI_01_v01.exr` byte for
      byte; 134, whose EXRs are not in the folder, delivers no HDRI and its QC log says "HDRI EXR File
      Missing from turnover folder, omitted from delivery" on SECA0009, 10 and 11.
      Open the Fix-it report for 134: each HDRI line reads `Looking for` the EXR's full path in the
      turnover folder and `Reported by` the HDRI render's name in the EDL (with its timecode) and
      the CSV; the paths wrap rather than run off the page in Safari.
- [ ] **The QC overhaul (2026-10-07, 0.5.33).** Scan turnover135: only the four SECA0012
      reference stills are red (their files are not in the folder); the camera clips are not.
      Press Run: no must-fix dialog, the red rows stay unrendered, everything else renders, and the
      SECA0012/13/14 plates look like ungraded Apple Log brought to Rec.709 (no grade, nothing
      clipped). Open the QC log: the Issues sheet says "Clip ungraded in Resolve project" on those
      plates and "held this shot back" on the four stills. Point the delivery root at a read-only
      folder and Run: a popup, "The run cannot start", and nothing renders. Right-click a heading:
      no Accept As Is.
- [ ] **Style frames and the stringout line (2026-10-07, 0.5.32).** Once Ben sends a turnover
      with a `styleFrame` PNG or JPG before a plate, build its stringout: the frame holds for its
      EDL length before the plate, looks as it does in Preview (no grade, no color shift), and
      reads `SECA0009_styleFrame` bottom right with no `Frame:` at bottom left. In the shot list,
      the `Stringout` line under the turnover shows a moving bar and a percentage while it builds,
      then a green ball; move the PNG out of the folder, Scan, build again: red, and hovering the
      ball says which event is black.
- [ ] **The stringout from the EXRs (2026-10-07, 0.5.27).** Run a turnover and open its
      stringout beside a plate's HD reference mp4: the same picture, brightness and color, and
      the plate's sound in sync. A color chart is graded, with its clip's looks, though its delivered EXR is not.
      CI proves it builds; only the eye says the two color paths agree.
- [ ] **The HDRI pre-render (2026-10-07, 0.5.26). Once Ben renders an HDRI's timeline event
      into a turnover as a video under the EXR's name, build the stringout and compare the HDRI
      event with his Resolve playback of it: same pan, same brightness and color, no banding in
      the shadows. The tool reads the render as sRGB Linear and applies the HDRI's AMF; only his
      screen says that matches Resolve. Check the delivered `..._pl01_HDRI_01_v01.exr` is the
      same size as the EXR in the turnover.
- [ ] **Expiry (2026-10-05, 0.5.23).** With the Mac's
      date set a month past the dmg's build day (System Settings > General > Date & Time, turn off
      "Set automatically"), launch: the "Update ProIngest" modal shows, and New, Open and a Finder
      drop are each refused with it. Set the date back to six days before: the status bar says
      when it expires. Put the clock back to automatic afterwards. CI tests the logic; only the
      Mac shows the frozen app finds its stamp.
- [ ] **Burn-in boxes (2026-10-05, 0.5.22).** Build a stringout: every burn-in, the insets'
      labels too, sits on a faint black box a little larger than the text, and the three along the
      bottom are one height. CI proves the filter runs; only the eye says it reads.
- [ ] Download `ProIngest-0.5.0.dmg` from the CI run of the pushed branch (the `package-macos`
      job's artifact) and install it as `docs/guide/install.md` says. Do not build it locally.
- [ ] **The acceptance test.** Point the tool at `Turnover199`. Scan: five rows, each with a shot
      code, a clip type, an encoding, an approved In/Out and a CDL, and **no must-fix** (Run is
      not refused). Run: twelve deliverables land, named to the spec, verified, and both
      spreadsheets are written. The tracker has one line, `TEST0002`.
- [ ] Work the four 2026-09-23 lines at the end of Session 2 below: the reference against its
      wav (chunk B), color against Resolve (chunk G), locks and a moved folder (chunk E), and
      failure and re-run (chunk D).
- [ ] **The stringout on the Mac** (2026-09-25): run a turnover, then open
      `<show>/_reports/turnover###_..._SO_v01.mp4`. The burn-ins draw (the bundled ffmpeg's
      `drawtext` and the bundled Open Sans), sit where Ben's `burn-ins.png` has them, the counter
      starts at 1001 on every shot, and it plays in QuickTime. CI proves the text is drawn only if
      its ffmpeg has `drawtext`; only a Mac shows the shipped one does.
- [ ] **Deliverables start at 1001 in Resolve** (2026-09-25): import a newly rendered EXR
      sequence and its HD reference mp4. Both read `00:00:41:17` at their first frame, and a
      Source Frame burn-in reads 1001. The tests read the headers; only Resolve shows what Ben sees.
- [ ] **Drag and drop from Finder** (2026-09-25): select two turnover folders and a stray file in
      Finder and drop them on an open batch. Both turnovers scan, the file is listed as skipped.
      The tests drive a synthetic drop; only Finder shows the window accepting one.
- [ ] Neither shell script (`build/mac_build.sh`, `ProIngest.command`) has ever run on a Mac;
      CI does the same steps from its own YAML. Run `./ProIngest.command` once from a clone.

## Session 1: a rented Mac, one day, at the end of M5

### Do not rent until all of these are true

- [x] CI is green on `main`.
- [x] M5 is feature-complete and behaves correctly on Linux. (M6, the stringout, was dropped
      on 2026-09-11; this line used to name it.)
- [x] **The M7 packaging job produces a downloadable dmg and its headless smoke test passes.**
      Done 2026-09-13. Renting in order to discover that PyInstaller missed a hidden import is
      the expensive way to learn it, and it is now learned for free on every push.
- [x] Everything on the checklist below is written and pushed. Nothing on it is still in
      progress. **Done 2026-09-14.** `REVIEW.md`'s S1 and S2 closed on the same day and were
      the last code this project had that did not want a Mac, so nothing is half built
      underneath this list.

### Logistics

- Scaleway Apple Silicon: **M1 EUR 0.11/hr, M2 0.17, M4 0.22 to 0.29.** Apple's licence
  forces a **24 hour minimum lease** on every cloud Mac provider, so budget one whole day
  either way. An M1 day is about **EUR 2.64**. Take the M4 if the render tests want the cores.
- Connect over VNC for the UI work.
- **Getting the app across:** download the CI artifact on the Mac itself, or `scp` it. A
  browser download sets `com.apple.quarantine` and Gatekeeper will refuse to open an unsigned
  bundle, so run `xattr -dr com.apple.quarantine ProIngest.app` once. See `PACKAGING.md` and
  OQ-9.
- **Do not develop on the rented box.** Observe, fix locally, push, let CI rebuild, pull the
  new artifact. The rented machine is a test rig, not a workstation, and nothing done on it
  survives.
- Work top to bottom and log the answer next to each line rather than trusting memory.

### Checklist

Append to this as M5 and M6 are built.

- [ ] **Does a dmg that arrives through the Google Drive *mount* carry quarantine?** Ten
      seconds, and it decides whether the editor ever has to open Terminal: put a dmg in a
      shared Drive folder, let it sync, and `xattr -l` it on the mount. A browser download is
      quarantined for certain and AirDrop is too, but a file appearing through a mounted
      filesystem may not be, and this studio already runs that mount for turnovers. If it comes
      back clean, the handover route is Drive and the instructions lose their Terminal step.
- [ ] **`ProIngest.command` opens the window when double-clicked in Finder.** It is the
      route for handing the tool over without building one, and the half only a Mac can
      answer is Finder's: whether a file with the executable bit is offered as something to
      run rather than opened in an editor, and what the quarantine dialog says when the
      folder arrived from somewhere else. The shell in it is the same shell
      `build/mac_build.sh` runs.
- [ ] **`bash build/mac_build.sh` runs start to finish.** It is the first thing typed at the
      machine and the one file here that CI never executes: the workflow does the same steps
      as its own YAML rather than by running the script. Every line in it is a line
      `docs/MAC_SETUP.md` documents and CI proves, so what is being checked is the wrapper -
      that `uv` is found, that the arm64 guard passes, that the `PATH` export reaches the
      suite, and that it ends holding a dmg.
- [ ] **The CI-built bundle launches from the Finder.** Headlessly it already scans, renders
      and reports on every push, so what is being checked here is the half a smoke test cannot
      reach: double-click the app and get a window.
- [ ] **The dmg mounts and reads as a drag-to-install.** `hdiutil` with an `/Applications`
      symlink beside the app, no background image (PACKAGING.md), so the question is whether
      that looks deliberate or unfinished at the volume's default window size.
- [ ] **Press Run and count the Dock icons.** The smoke test proves a spawned worker comes back
      as a worker rather than dying, which is the failure that breaks a render. It cannot prove
      the other half: a child spawned from a *windowed* bundle might still bounce an icon into
      the Dock even though it never builds a window. Watch the Dock through one render.
- [ ] **There is no application icon.** Confirm that what PyInstaller's default looks like in
      the Dock and the Finder is tolerable for v01, or that one needs drawing.
- [ ] About and Preferences appear in the application menu, not a window menu. Needs
      `QAction.AboutRole` and `PreferencesRole`. `UI_SPEC.md` section 11.
- [ ] Cmd+S, Cmd+R, Cmd+F, Cmd+T, Cmd+K, Cmd+I and Cmd+. all fire. Qt maps the portable
      `Ctrl` modifier to Cmd on its own, so this is confirming a belief, not wiring.
      `UI_SPEC.md` section 4.
- [ ] Cmd+, opens Settings. `UI_SPEC.md` section 11.
- [ ] Dock tile progress during a render. Decoration only: if the `NSDockTile` shim is not
      built, the status bar carries the same information. `UI_SPEC.md` section 11.
- [ ] **The frozen left columns hold together at 2x Retina, and the seam is the thing to
      watch.** Built as an overlaid second view (M5.9, `UI_SPEC.md` section 2), so what a
      person has to confirm is that it reads as one list rather than two: the three headers
      lining up with the twelve beside them, the row separators meeting across the seam, and
      the turnover sentence crossing it without a visible join - it is drawn twice, by two
      views, pinned to land in the same place. Scroll right and left, drag Shot wider by its
      header and by the overlay's, wheel over the left three columns, and edit a Shot cell
      with the list scrolled right. A Retina half pixel is the failure this cannot be tested
      for on Linux.
- [ ] **The two line In/Out cell is legible at 2x Retina.** The demoted line is drawn at 85% of
      the cell font (M5.2) and that number was picked against a Linux font stack at 1x. If it
      reads as noise rather than as a second value, the number is one constant in
      `ui/shot_list.py`. `UI_SPEC.md` section 2.
- [ ] **The status dot reads at a glance in all seven states.** Nine pixels, filled or hollow,
      against the row tint behind it (M5.2, `UI_SPEC.md` section 3). Amber on faint amber is
      the pair to look at. **It was not drawn at all until 2026-09-13** - the tree indentation
      took the whole of the status column's width and Qt drew nothing - so this line is now
      about whether it reads, not whether it is there. `INDENT` is set explicitly for the same
      reason: a style that indented further on a Mac would take the room away again, and the
      test that holds it asserts the view's own geometry rather than a picture.
- [ ] **The inline red on a mistyped In or Out is legible against the editor's own background.**
      The cell editor colors what was typed rather than replacing it (M5.3, `UI_SPEC.md`
      section 5), and the red is the same `#cf5a52` as the error dot, chosen against the list's
      dark rows rather than against a macOS line edit, which draws itself in the system palette.
- [ ] **Tab across the editable cells does what an editor expects on a Mac.** Shot, In, Out and
      Notes, wrapping to the next row (M5.3, `UI_SPEC.md` section 4). `QTreeView` ships with tab
      key navigation off and the list turns it on, which means **Tab can no longer move focus out
      of the list**; whether that is right or maddening is a judgement to make while using it.
- [ ] **Ctrl+K's reason prompt is a `QInputDialog` and it has not been looked at.** It should be
      a sheet on the window rather than a free-floating box, and its Cancel should read as
      cancelling the skip rather than cancelling the reason. `UI_SPEC.md` section 4.
- [ ] **The file dialogs are the native ones and they open where an editor expects.** New,
      Open, Save and Add Turnover all go through `QFileDialog`, which is the macOS panel rather
      than Qt's own, and what it does with a starting folder on a Drive mount is not something
      Linux can answer (M5.4, `UI_SPEC.md` sections 11 and 13). Watch in particular that Save
      offers the batch name with the `.pibatch` suffix and does not hide it.
- [ ] **The unsaved-batch prompt on close should be a sheet.** It is a `QMessageBox` today and
      it is the one modal the editor meets without asking for it (M5.4). Check its three buttons
      read the way macOS orders them, and that Cancel really leaves the window open.
- [ ] **The delivery root in the batch bar shows a whole Drive path.** It is a flat button with
      the full path on it (M5.4, `UI_SPEC.md` section 13), and a Google Drive path on a Mac is
      long enough that this is a layout question rather than a styling one.
- [ ] **A real render from the window, watched from start to banner.** Run, the row bars
      filling, the status bar's percent, throughput and ETA, Stop part way through a second
      run, and the banner above the list (M5.5, `UI_SPEC.md` section 7). This is the first
      chunk whose whole point is watching something move, and five repaints a second was
      chosen against a Linux compositor.
- [ ] **The banner's link opens the `_reports` folder in the Finder.** `QDesktopServices`
      on a Drive mount path (M5.5), which is the one thing in that banner Linux cannot
      answer. Check the whole sentence fits at the window's default width, since a Drive
      path is long.
- [ ] **The slim progress bar in the Progress column reads as a bar at 2x Retina.** Four
      pixels tall on the demoted line (M5.5, `ui/shot_list.py`), under a `3/5` count. If it
      disappears into the row separator, the height is one constant.
- [ ] **The strip above the list reads as one band, in all three of its states.** Empty, then
      the four pixel batch bar with its line of words, then the completion banner, and never
      two of them at once (M5.10, `ui/run_strip.py`, `UI_SPEC.md` section 7.1). What Linux
      cannot answer is whether four pixels is still a bar at 2x when it spans the whole window
      rather than a 90 pixel cell, and whether the band jumping in and out at the start and
      end of a run shifts the list under the pointer enough to be annoying.
- [ ] **The step line is legible and does not truncate a deliverable name.** It names jobs like
      `MELT0001_pl01_raw_4k_v01` (M5.10). At the default width on a Mac font stack, check the
      longest name the naming spec can produce still fits.
- [ ] **The metadata pane reads as a column, not a wall.** Select a shot and read down it
      (M5.6, `UI_SPEC.md` section 12). Every value is one elided line, so what Linux cannot
      answer is whether the label column is wide enough on a Mac font stack and whether the
      values are elided so hard at the default width that the pane stops being readable.
      Drag it wider and narrower and decide where the default should sit.
- [ ] **Ctrl+I toggles the pane and Tab still walks the row's cells afterwards.** Click a
      value in the pane to select text, then press Tab (M5.6, section 12.1). Tab must still
      be in the list. This is the one behaviour in the pane that a test asserts by policy
      flags rather than by pressing the key.
- [ ] **The camData section is what to show the AD.** A real turnover's camData in the pane
      is the only place lens, filter and body appear in the window (section 12.2, OQ-26).
      Read it with the editor and settle which fields earn their place, which is the open
      question against this chunk.
- [ ] **The rendering dot is not animated and section 3 asks for it to be.** Look at a run in
      progress and decide whether the static accent dot plus a moving bar is enough, before
      anybody builds a repaint timer for it (`PROGRESS.md` section 9).
- [ ] **Closing the window mid-run waits for the jobs in flight and says nothing.** Up to two
      minutes if a reference encode is going (M5.5). Decide whether that wants a sheet
      explaining itself, or a prompt before the close.
- [ ] **Take the user guide's screenshots** (FR-17, M9.4): `python build/screenshots.py`. The
      harness builds a demo batch and grabs the window, so this is running a script and
      collecting the files rather than posing the app by hand - but the shipped set has to come from **this** machine, because a guide
      illustrated with a Linux font stack and Linux window furniture is a guide to a tool the
      editor does not have. Budget a slot for it late in the day, after the interface has been
      looked at and anything embarrassing has been fixed. **Commit what it writes**:
      `docs/guide/img/` is empty in the repo on purpose, so the quickstart's images are
      broken until this is done and a Linux draft cannot be committed by accident. The
      guide references eight of them by name and `tests/test_guide.py` fails if one is
      renamed, so what is needed here is the files rather than any editing. The fixture
      turnover behind the CSV View picture is made with ffmpeg, so put the bundled pair on
      `PATH` first: `PATH="$PWD/proingest/resources/ffmpeg:$PATH" .venv/bin/python
      build/screenshots.py`. **Then build the Word copy**, `python build/guide_docx.py`,
      which embeds them, and commit `docs/guide/img/` and `docs/guide/ProIngest User
      Guide.docx` together (user, 2026-12-01: "The docs should be a docx format with an img
      folder").
- [ ] **Read `docs/guide/` at the window** (M9.1, M9.2, M9.3) while doing the pass above. All
      three pages were written on Linux from the specs and the code, so what they cannot know is
      whether the quickstart's seven steps are the order a person actually works in and whether
      the reference section describes anything that does not look like that on screen. That is
      the one thing a document like this is wrong about, and it is not visible from here. The
      install page's Gatekeeper section is the other half: **check what the dialog actually
      says** when the dmg is opened after a download, because the page quotes it.
- [ ] Metadata pane: width and section states persist, long paths elide in the middle, values
      copy. `UI_SPEC.md` section 12.
- [ ] Dark theme and font rendering at Retina, including the IBM Plex fallback chain.
- [ ] Window geometry and dock state persist to `~/Library/Application Support/ProIngest`.
- [ ] Geometry saved on one display arrangement reopens **on screen** under another. M5.1
      restores Qt's own blob and Qt clamps it to the current screen; whether that is enough
      when a laptop is undocked can only be seen on a Mac with a second display.
- [ ] Logs land in `~/Library/Logs/ProIngest` and rotate.
- [x] Installed size and dmg size. **Measured by CI on 2026-09-13: 251 MB installed, a 110 MB
      dmg**, about a third of PRD section 8's 300 MB installer budget. Read the number in the run
      summary rather than measuring here; the build reports the verdict and does not fail on it.

  (The stringout burn-in line that used to sit here went with M6 on 2026-09-11, OQ-38.)

## Session 2: the editor's own Mac, free, at handover

Only this machine has the turnovers and the Drive mount, so none of this can be bought.
Treat it as a working session with the editor rather than a delivery.

- [ ] Install, strip quarantine, walk the first-run experience.
- [ ] The editor picks a source root and a delivery root on their Drive mount and both stick
      across a restart. OQ-25 removed the detection, not the need to see this work once.
- [ ] A turnover from a **Windows** shooter resolves its media. **Mostly dissolved 2026-09-21**:
      with no OTIO there are no embedded media paths at all, so matching is by `File Name` from
      the CSV against the folder. What is left to see is whether the filename search over a real
      Drive mount is fast enough, which is M8.2's job rather than this one.
- [ ] Scan a real turnover from each of the three shooters. OQ-1 folder structure, OQ-3 what
      the consolidated media actually is, OQ-4 how stills and BTS are named.
- [ ] **ANSWERED 2026-09-21, no Mac needed.** The encoding is not in `Input Color Space`, which
      is a Resolve clip property rather than a metadata field and never appears in an export. It
      is in **`Gamma Notes` + `Color Space Notes`**, typed by the shooter, reaching the tool
      through the colorist's CSV, and verified to resolve on all five clips of the sample
      turnover. What is still worth doing on a Mac: **open a real turnover and confirm
      `Shot Type` is filled**, since the sample's was empty (OQ-70).
- [ ] **Read what the shooters actually wrote in it.** "S-Log3" on its own resolves to nothing,
      deliberately, because it names four color spaces. If that is what arrives, the outcome is
      an instruction to the shooters rather than a change to the tool: ask for the Resolve input
      transform name verbatim. OQ-34, OQ-44.
- [ ] 100 shots scanned in under 60 seconds from a warm mount. `PRD.md` section 8.
- [ ] **Time QC-111 on a real reference.** It runs `ffmpeg -count_frames`, a full decode, once
      per delivered mp4, and that is two decodes of a 240 frame plate per row on top of the
      encodes. On fixture media it is free; on real media nobody has measured it. If it costs
      real minutes across a hundred shots, the answer is a setting, not a silent downgrade to
      the container index the render already checked. PROGRESS.md section 9.
- [ ] **Look at the Settings page in the real style.** Drawn and checked offscreen on
      Linux, where the spin box arrows do not render at all and the form's label alignment
      against the multi-line path map block is a guess. Cmd+, has to open it, and it has to
      arrive in the application menu rather than a window menu (section 11's roles).
- [ ] **Press Run on a batch whose EDL carries no CDL and watch what the editor does.**
      QC-008 holds that turnover back and the run writes nothing, which is the right refusal and
      may read as a dead button. (A turnover with no EDL at all no longer reaches this: it is
      refused at Add Turnover by QC-001, 2026-09-21.) The Issues dock carries the reason and the
      status bar names the turnover; whether that is enough, or whether Run should say it
      itself, is a judgement to make in front of the real window rather than from a test.
- [ ] **Ingest one real session from the window and read the report.** How many rows matched,
      how many got a grade file, and the three lists a person acts on: no event, trim overwritten, more
      than one grade file naming the shot. It is the first time `clf.ingest` meets an EDL it did not
      write. Watch whether a modal is the right place for it, or whether a long list of
      unmatched rows wants somewhere it can be read twice. OQ-31.
- [ ] **Look at `Ingest Color Session` in the toolbar.** Its label is two and a half times the
      width of every other button, so a once-per-turnover action sits wider than Run. Decide in
      front of the real window whether it should read `Ingest`, remembering that this is a tool
      called ProIngest and `Ingest` alone can be read as the whole job. **The tooltip it needed
      for that now exists** (M5.11), so this is only a judgement about width. Checked offscreen
      on Linux only.
- [ ] A full run end to end, then read the QC log and tracker with the editor. OQ-2 tracker
      columns, OQ-11 camData format.
- [ ] OQ-21 container alpha, explicitly deferred until a real turnover existed.
- [ ] Confirm the lens grid really does arrive as a folder in the package, and watch the editor
      move and rename it once. OQ-20 made that manual for v01; if it is painful, that is the
      argument for building it in v02.
- [ ] Sit with the AD and cut the metadata pane down to what they actually read. OQ-26.
- [ ] Calibrate `h264_videotoolbox -q:v` against x264 CRF 18 on a real plate. CI has already
      proven the encoder opens; this is the half of OQ-23 about how it looks.
- [ ] Agree how future builds reach the editor without acquiring quarantine. OQ-9.
- [ ] **Confirm the log really lands in `~/Library/Logs/ProIngest/proingest.log`** and that the
      folder is created on a first launch. `ui/paths.log_dir()` derives it from Qt's generic data
      location's parent rather than writing `~/Library` out, which is only ever exercised on
      Linux here: both runners and this machine take the other branch, and the test that covers
      the macOS half fakes `sys.platform`. Also read one real run's log and judge whether an
      ffmpeg command line per deliverable is the right density, or whether it wants DEBUG.
- [ ] **Read the Log tab during a real run and judge its density and its width.** Drawn and
      checked offscreen on Linux only. Four columns over a bottom dock is tight, and an ffmpeg
      command line is two hundred characters: watch whether the Message column wants the dock
      taller, whether the table wants a monospace font for command lines, and whether Ctrl+C
      out of it pastes into a terminal cleanly. UI_SPEC section 6.1.
- [ ] **Point the ffmpeg override at a Homebrew build and run one turnover through it.** The
      Settings page's Advanced section (M5.8.3) reaches a render's worker processes, and the
      only proof so far is a symlinked binary in a temp folder on Linux. Worth doing once
      against a real build, because the bundled pair is what every other test uses.
- [ ] **Open a new batch and look at the batch bar's delivery root button.** It is drawn
      amber with an amber border while the batch has no root (`theme.qss`,
      `#delivery_root[unset="true"]`, 2026-09-17), and should draw like the other flat
      buttons once a path is set. The property flip is tested; that the stylesheet re-reads
      it after the unpolish/polish pair, and that amber reads as "unfinished" rather than
      "wrong" on the dark bar, is a judgement for a screen.
- [ ] **Select a delivered shot and read the Deliverables tab** (2026-09-17). Ten columns
      with the path stretched; what a test cannot judge is whether the widths suit a real path
      on a Drive mount and whether the status colors read against the dock. Double-click a
      line: Finder should open the shot's delivery folder.
- [ ] **Hover every toolbar button on the real window and read the tooltips.** Written and
      measured offscreen on Linux, where the shortcut renders as `Ctrl+R` and on the Mac it is
      `⌘R`, so every line is shorter there than the width test assumes. What a test cannot
      judge: whether two lines is right for a greyed button, whether the shortcut belongs on the
      first line or looks like part of the sentence, and whether the note on an enabled Run
      ("no EDL with a CDL has been read yet") reads as helpful or as nagging. UI_SPEC section 1.
- [ ] **Play one reference mp4 against its wav and its EXRs on the Mac** (2026-09-23, chunk B).
  Every real file is 24000/1001 and is now delivered at 24 frame for frame, with the sound sped up
  0.1% by `atempo` to follow it. Measured on Linux with ffmpeg 6.1: `r_frame_rate` 24/1, the same
  frames bit for bit, the wav exactly the plate's length, the mp4 timecode the In frame's. Confirm
  on the bundled 9.0.1 that QC-113 passes, the timecode tag reads the EXR's first `timeCode`, and
  the sound stays in sync to the last frame of a long plate.
- [ ] **Chunk G, color and format (2026-09-23).** Every decode now states its matrix and range, and a
  file with no matrix tag is decoded as BT.709 (D17, provisional). Measured on Linux with ffmpeg
  6.1; the suite's `test_a_pure_red_reference_measures_bt709` and
  `test_an_untagged_bt709_file_decodes_to_its_primary` pin it on CI. By eye on the Mac: open
  `TEST0002_pl01_ref_HD_v01.mp4` beside the same frame in Resolve's viewer and say whether the
  colors agree; saturated reds and greens are where a matrix error shows.
- [ ] **Chunk E, locks and recovery (2026-09-23).** On the Mac, with the real turnover: (1) press Run
  and try to edit a cell, press Ctrl+K, click the delivery root, open Settings: all refused until
  the banner shows. (2) The window stays responsive while "Checking the batch" and "Writing the QC
  log" are on the strip, with the delivery root on the Drive mount. (3) Save the batch, quit, move
  the turnover folder in the Finder, reopen the batch: the header shows QC-069. Right-click the
  header, New Folder Location..., pick the moved folder: the rows come back with their trims and
  skips. (4) Right-click on the frozen left columns of a header works as well as on the rest.
  (5) Close during a run: the window closes within a few seconds of the run stopping.
- [ ] **Chunk D, failure and re-run (2026-09-23).** On the Mac: (1) Run the real turnover twice; the
  second Run says nothing to render and each row carries QC-061. (2) Right-click a shot, Re-scan,
  Run: that shot alone comes back at v02, and its bar emptied the moment Re-scan was chosen.
  Right-click a turnover heading, Re-scan, Run: every shot in it comes back at the next version.
  (3) Force a failure (for instance make the delivery folder read-only part way through, or
  delete a source clip) and check nothing under a final name is left for it and the row names
  the output; put the clip back, Re-scan the shot, and Run writes it again (2026-09-25: Re-scan
  replaced Reset and Re-run). (4) Kill one `ProIngest` worker in Activity Monitor during a run: the run finishes,
  the lost jobs are rendered again, and nothing that had landed is lost.
- [ ] **Save Logs as CSV (2026-09-23).** On the Mac: Log tab, Save Logs as CSV..., save to the
  Desktop. The dialog is the macOS one, the file opens in Numbers or Excel with one record per row
  (an ffmpeg command line whole in one cell), the ABOUT rows name 0.5.4 and the bundled ffmpeg, and
  the records reach back to the oldest dated file in `~/Library/Logs/ProIngest`. The File menu item
  does the same with no batch open.
- [ ] **Color from the AMF (2026-09-28, 0.5.14).** Scan turnover097's `collected files`: every
  C42xx row's metadata pane Color section names S-Log3 S-Gamut3.Cine, its AMF and its CLF nodes, C4271
  shows QC-009 as info, the two HDRIs are skipped with QC-080, and nothing blocks (since 0.5.14 the
  length limits are for pl rows only, so C4261 cp01 and C4271 el01 pass). Run: open a delivered EXR in Nuke and check the header's
  `proingest/amf` and `proingest/looks`; play a pl reference mp4 in QuickTime beside Ben's own
  Resolve playback of the same clip and say whether the grade and the gamma 2.2 display match.
  `ffprobe` should report the reference's `color_transfer` as `bt470m` (gamma 2.2); say whether
  QuickTime shows it the same as Resolve's viewer, since that is what the label is for.
- [x] **Accept As Is (2026-09-28, 0.5.9). Withdrawn 2026-10-07: Accept As Is is gone (OQ-83).** Right-click a turnover heading with a must-fix (a
  clip outside the length limits is the easy one): the menu has a tick box, Accept As Is (Ignore
  QC). Tick it: the heading shows QC-074, Run starts, and that shot renders at its trimmed length.
  Give another shot a hold-back error (move a clip away, QC-012): it is not rendered and the batch
  still runs. Save the batch, reopen it: still ticked. Re-scan the turnover: still ticked.
- [ ] **QC results in the saved log (2026-09-28, 0.5.8).** Scan Turnover121, then Save Logs as
  CSV: each clip's QC-020 is a WARNING row naming the turnover and shot, any info results are INFO,
  and the last `proingest.core.qc` row is the QC summary. Make a row must-fix (point it at a
  missing clip), press Run, and save again: the refusal dialog is an ERROR row, the must-fix reads
  `(blocks the run)`, and the summary is ERROR. The first rows of the session say `ProIngest 0.5.8
  started on macOS-...`.
- [ ] **Turnover121 in the app (2026-09-23, 0.5.4).** Scan the folder with its ALE: 7 rows, no
  errors. The chart and the clean plate each show QC-072. Run it: the cp01 references play five
  seconds of one held frame with no sound in QuickTime, and the SECA0002 color chart is one EXR.
  Worth a look at any pl reference too, to see the 4.886 slope Ben is being asked about.
- [ ] **References on ACES 2.0 (2026-09-25).** Put one pl reference mp4 beside the same frame in
  Ben's session viewer (ACES 2.0, output sRGB) on the same display. The tone and saturation should
  match; a consistent contrast or gamma shift means his display is not sRGB (OQ-29).
- [ ] **Display referred plates (2026-11-06, 0.5.55).** Run one plate and put its 4k EXR beside
  Ben's EXR of the same frame, both shown with no view transform. They should match closely; the
  tool was about 5/255 darker on `C2103` (OQ-91). Note how long the plate takes: the exact chain
  was 3.4 s a 4k frame on Linux, and this Mac's figure decides whether it needs baking.
- [ ] **Shot list keys and the dot (review, 2026-11-08).** Arrow Down from a turnover's last shot
  lands on the next turnover's first shot, past the stringout line and the heading. Click a row's
  status dot: the Details dock comes up on Issues with that shot's first line selected. Type
  `[A-Z` into Settings, Naming: a red line under the field says why, and Apply keeps the old pattern.
- [ ] **A batch name with a dot (review, 2026-11-08).** Save a new batch as `melt_10.30` in the
  Save dialog: the file is `melt_10.30.pibatch`, the batch bar names it `melt_10.30`, and no
  other batch in the folder is overwritten.
- [ ] **Stop and close during the stringout, and a crash mid run (review, 2026-11-08, OQ-96,
  OQ-97).** Run a turnover to the stringout step and press Stop: the stringout line stops within a
  few seconds, no `_SO_` file or `.part` is left, and the banner says Run stopped with the exports
  written. Run again and close the window during the stringout: it closes once the reports are
  written, with no crash report. Then force quit (Activity Monitor) mid render, reopen the batch:
  the files that landed show done, and Run finishes the rest at v01, not v02.
- [ ] **The CSV View tab (2026-11-11).** Scan a turnover, open Details, CSV View: one line per
  clip, six columns, problems in red or amber with a dot and a tooltip; Show all columns adds the
  CSV's columns and scrolls sideways; the text is readable in the dark theme and nothing freezes
  while a Drive folder is read. Scrolled sideways, File Name stays at the left, its rows level
  with the rest down to the last (trackpad and scroll bar both). Delete an AMF in Finder and
  press Refresh View: that clip's AMF turns red `missing` with no re-scan. With two turnovers in
  the batch, ◀ and ▶ and the list page between them and move the shot list's selection, and the
  list is readable in the dark theme. Re-export a turnover's CSV and press Refresh View: an amber
  line says it has changed since the scan; Re-scan clears it.

- [ ] **The polish pass (2026-11-11).** With macOS in Light mode as well as Dark: no light gray
  anywhere (scroll bars, tooltips, the Log tab's level list, Settings' lists, a dialog). Run is
  filled blue when it can run and grey when not. Settings' Render processes field has no arrows
  and still steps with the arrow keys and the wheel. Hover a CSV View cell: the tooltip is dark.
  The bands between the docks drag, and turn blue on hover.
- [ ] **The review of 2026-11-11.** On a real turnover, the CSV View after Refresh View matches
  the shot list line for line (it reads through the scan now); on a Drive folder it takes
  about as long as a re-scan of that turnover the first time and is quick after. Switch
  turnovers quickly while one reads: the table never shows one turnover under another's name.
- [ ] **A bright EXR's reference movie (2026-11-11, left open by the user).** Turn over an EXR
  plate with values above 1.0 (a CG or scene-linear EXR) and run it. In its reference mp4,
  do the bright areas clip to white (expected) or go black (a bug: ffmpeg's scale zeroed
  them on 6.1 in the review)? Note the ffmpeg version from About.
- [ ] **The review of 2026-11-11, chunk E.** (1) Set a batch's delivery root to a folder, then
  delete or unmount it, and click the delivery root: the chooser opens somewhere sensible, not
  an error (it is no longer checked to exist first). (2) Start a scan of a turnover on a Drive
  folder and pull the network (or quit Drive) mid scan, then close the window: it closes within
  about 5 seconds, not 50.
- [ ] **Stop and a dead worker reach ffmpeg (review 2026-11-11, chunk C).** Press Stop while a
  reference mp4 encodes: its `ffmpeg` leaves Activity Monitor at once and the row reads stopped,
  not failed. During a Run, `kill -9` one ProIngest worker: the others' `ffmpeg` processes end
  with them and the retried jobs land.
- [ ] **The Fix-it report's folds (2026-11-30).** Open a Fix-it report with more than four clips under
  one thing to fix (a turnover whose AMFs all name a camera ProIngest lacks will do) in Safari: the
  clips are folded under "N clips. Show them" and open on a click, and "Worth a look" is folded
  under the fixes. Both in light and dark mode.
- [ ] **Ask: where the pkg's note is looked for (2026-12-02, `ui/paths.install_source_files`).**
  In a Python shell from the app's environment with a `QApplication` named `ProIngest`, call
  `paths.install_source_files()`: the list holds
  `/Library/Application Support/ProIngest/install-source.json` (Qt's second `AppDataLocation`
  folder on macOS) and not the user's own `~/Library/Application Support/ProIngest`.
- [ ] **Ask: the real model answers and calls a tool (2026-12-02, `core/assistant/mlx_backend.py`).**
  With the `ask` extra installed (`uv sync --extra dev --extra ask`) and a model folder made by
  `build/model_pack.py` (or the Hugging Face download at the pinned revision), run
  `python -m proingest --ask-selftest <model folder>`. It ends `passed`: the answer streams with no
  `<think>` or `<tool_call>` text in it, and the line `called fix_notes {'rule_id': 'QC-012'}` shows
  the tool call parsed. Note the two times it prints and the memory in Activity Monitor while it
  runs; it gives the memory back when it exits.
- [ ] **Ask in the window (2026-12-02, `ui/ask.py`, `ui/ask_panel.py`; UI_SPEC 6.5).** With the
  `ask` extra and a model installed: (1) the Details dock has an Ask tab; ask "What is wrong with
  this batch?" on a real turnover: the status line says the model is starting, the answer
  streams in readable pieces with no `<think>` or `<tool_call>` text, and the window stays
  responsive while it does. (2) Right-click a shot and a line of the Issues dock: Ask about this
  is there and starts a question. (3) Accept a card (a set aside, or a rename on a copy of a
  turnover): the file moves, the turnover re-scans, the card says what the re-scan found, and a
  backup or a log line `ask: ... (confirmed)` is where UI_SPEC says. (4) Fail a run on purpose
  (a delivery root made read-only): the Ask tab comes forward and speaks first. (5) Leave it
  idle past Settings' minutes (set 1): the model's memory leaves Activity Monitor. (6) Settings,
  Ask: Remove Model takes the tab away and the folder from `~/Library/Application Support/
  ProIngest/Models`; Install Model... with a `.proingest-model` shows the strip, the GB count,
  and Cancel works. Note how the cards and the panel look, light and dark.
- [ ] **Ask's test set on the real model (2026-12-02, `build/ask_eval.py`, task 8.3 and 8.4).**
  With the `ask` extra and the model installed, run
  `python build/ask_eval.py --model <model folder> --out ~/ask-eval`, which asks nine cases twice
  (thinking off and on) and prints a pass or the problems for each, with the seconds it took.
  Copy the JSON files into `tests/ask_recordings/` and commit them, so CI replays them; record the
  pass counts and times in ASSISTANT_PLAN section 8 and choose the default for Think before
  answering (V10).
- [ ] **The plate metadata CSV (2026-12-03, OQ-120, `core/platecsv.py`).** (1) Settings, Metadata CSV: the column list shows in full and scrolls, and an edit survives Apply and a relaunch. (2) Run a real turnover to the Drive delivery root: each shot folder has `<shot>_metadata_v01.csv`, a row per plate, and it opens in Numbers and in the plate tracking tool with the Resolve values filled and the rest empty. (3) In a test Resolve project, add a custom metadata field `Shooter`, import a shooters' CSV with that column, export the metadata CSV and check the column is in it. (4) Retake the guide's Settings screenshot (`build/screenshots.py`), which now has the section.
- [ ] **Ask phase 0 on Ben's Mac (2026-12-03, ASSISTANT_TASKS 0.1 to 0.5).** Follow
  `docs/ASK_TEST_SESSION.md`: the test pkg from a Drive folder, the 0.5.60 dmg with Ask, the model
  read from that folder at first launch, and `--ask-mlx-check`, `--ask-selftest` and `--ask-bench`
  with Resolve open. It settles V1 to V7; the results go into ASSISTANT_PLAN (task 0.6).
- [ ] **The Resolve manual for Ask (2026-12-03, task 2.13).** Put
  `DaVinci_Resolve_21_Reference_Manual.pdf` (Blackmagic's download) beside the model file in the
  install folder, then launch. Within a few minutes the log says "the Resolve manual is indexed" and
  `resolve-manual.json` is in `~/Library/Application Support/ProIngest/Models`; note how long it took.
  The window stays responsive meanwhile. Start a new conversation and ask "How do I export an ALE
  from Resolve?": the answer cites manual page 4248.
- [ ] **Color facts and inspecting a frame (2026-12-04, ASSISTANT_TASKS phase 11, V16 to V18).**
  (1) Ask "why do the colors look wrong on SHOT3008?" on a scanned turnover: the answer uses what
  `color` and `deliverables` say (the grade's nodes, what it does, frame 1001's levels) before
  asking for a frame from Resolve, and gives no export steps. (2) V16: render one frame of a graded
  plate from the Deliver page with Ben's usual settings as an EXR; `inspect_frame` places it by its
  timecode and says how it compares. (3) V17: File > Export > Current Frame as Still (manual
  p. 359) of the same frame; compare the two, and record in ASSISTANT_PLAN 4 whether the still
  carries the grade and the output transform. (4) V18, turnover170: apply the exported C2153 CLFs
  to an ungraded copy of the clip in Resolve (Process Node LUTs in ACES AP0 Linear) and run
  `inspect_frame` on a frame of it: like ProIngest means the export left part of the grade out;
  like Ben's render means ProIngest reads the files wrongly (OQ-121). (5) The qc ingest log's Shots
  sheet has the Color column, readable in Numbers.
