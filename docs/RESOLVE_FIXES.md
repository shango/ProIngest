# Fixing what ProIngest finds

How to fix each thing the Fix-it report lists: why it usually happens, what to do in Resolve or in
the turnover folder, and whether it can be fixed without going back to Resolve. One section per QC
rule that `fixit.ADVICE` covers, plus the shot with no plate (`fixit.NO_PLATE`).

Written 2026-12-02 (user: "start on the per-rule Resolve fix notes"), as step 1 of the assistant
that will talk Ben through a turnover (memory `llm-assistant-mac-only`). It is meant to be read by
Ben, by that assistant, and by whoever rewords the Fix-it report next. **When a rule is added to
`fixit.ADVICE`, add its section here in the same commit.**

## How to read it

- **Every Resolve step is quoted from the DaVinci Resolve 21 Reference Manual**, with its page
  ([PDF](https://documents.blackmagicdesign.com/UserManuals/DaVinci_Resolve_21_Reference_Manual.pdf),
  the edition published with 21.0.3). The shooters run 21.1; Ben's version is not recorded.
- **"Seen in turnovers"** marks something learned from real turnovers rather than from the manual.
- **"Not verified"** marks a step nobody has confirmed. Do not present it as fact; check it at the
  Mac first (`docs/MAC_SESSION.md`).
- **The last step of every fix is the same**: re-scan the turnover in ProIngest (right-click its
  heading, **Re-scan**, `docs/UI_SPEC.md` section 15b) and check the item is gone from the Fix-it
  report. It is not repeated under each rule.
- **"Without Resolve"** says whether the fix can be made by renaming or moving a file in the turnover
  folder, or by editing one cell of the metadata CSV. **A CSV edit is lost at Ben's next export**
  unless the same change is made in Resolve, so it is a stopgap for this delivery, never the whole fix.

## Steps used by many fixes

### R1. Change a clip's Shot or Shot Type

Manual pages 419 to 420.

1. Select the clip in the Media Pool, on the Media or Edit page. Its fields show in the Metadata
   Editor.
2. In the **Metadata Groups** menu at the top right of the Metadata Editor, choose **All Groups**
   so **Shot** and **Shot Type** are showing. Which smaller group holds them is not verified.
3. Type the new value. For one clip it is saved at once.
4. For several clips at once: select them all, edit the field, then click **Save** at the bottom of
   the Metadata Editor.

Then export the metadata CSV again (R2).

### R2. Export the metadata CSV

Manual page 4250.

1. **File > Export Metadata From > Media Pool** (every clip in the Media Pool), or **File > Export
   Metadata From > Selected Clips** (only the selected ones).
2. Save it into the turnover folder, **replacing the old CSV**. The folder must hold exactly one
   `.csv` (QC-001).

A clip missing from the CSV is not delivered (QC-068), so with **Selected Clips**, check every clip
on the timeline is selected.

### R3. Export the EDL

Manual page 4244.

1. On the Edit page, select the timeline in the Media Pool.
2. **Only one video track is exported**: the one whose destination control (the first control at
   the left of the track header) is on. A clip on another track is not in the EDL.
3. Right-click the timeline in the Media Pool, **Timelines > Export > AAF/XML/EDL**.
4. Choose **EDL Files** in the menu at the bottom of the dialog, save into the turnover folder,
   **replacing the old EDL**. The folder must hold exactly one `.edl` (QC-001).

### R4. Export the AMFs (the color)

Manual pages 256 to 258.

1. Right-click the timeline in the Media Pool, **Timelines > Export > AMF**.
2. Choose **Dailies Request**. It writes one AMF per clip and lets you choose the folder.
3. Choose the turnover folder and click **Save**.

- The project must use ACES 1.3 or later with ACEScc or ACEScct (manual page 256).
- **Seen in turnovers, not in the manual:** a grade file (`.clf`) is written beside the AMFs for each
  corrector node, named `<clip>_<index>_ClipGraph_CorrectorNode_<n>.clf`. Both have to be in the
  folder. Turnover161 used a `Still` preset the manual does not list; ProIngest reads both.
- **Do not rename an AMF.** ProIngest finds each clip's AMF by the number in its name (QC-075).
- **Let Google Drive finish syncing before a scan.** Turnover161 was scanned with the new EDL in the
  folder and no AMF yet, and every clip waited for color.
- Old AMFs from an earlier export confuse the match. Remove them before exporting again.

### R5. Set the camera a clip was shot on

Manual pages 253 to 254, and 257.

- **For the whole project:** Project Settings, Color Management, the **ACES Input Device
  Transform** menu, set to the camera most of the media came from.
- **For one clip shot on a different camera:** in the Media Pool, right-click the clip, or open
  **Clip Attributes** from the same menu. The manual says a different input transform can be set
  there; it does not name the menu item.
- **Not verified:** the menu's label. The manual calls it "ACES Input Device Transform" on page 253
  and "ACES Input Transform" on page 257, and the Fix-it report says the latter
  (`fixit.COLOR_SETTING`). Check Ben's Resolve.

Then export the AMFs again (R4). The camera reaches ProIngest only through the AMF.

### R6. Relink a clip to the file in the turnover folder

Manual pages 415 to 416.

1. Select the clips in the Media Pool, right-click, **Relink Selected Clips**.
2. Choose the turnover folder. Resolve matches by file name and timecode.
3. If some are not found, let it do the deep search it offers.

Then export the metadata CSV (R2), so its `File Name` is the file that is in the folder.

### R7. Export the ALE

Manual page 4248.

1. On the Edit page, right-click the timeline in the Media Pool, **Timelines > Export > ALE**.
2. Name it, save it into the turnover folder **from the same timeline as the EDL**, replacing any old
   ALE. The folder must hold at most one.

The ALE is what tells ProIngest which cut is which clip when timecode cannot: cameras without time
of day, or two cameras on one clock (`docs/WORKFLOW.md` step 15).

### R8. Render an HDRI or LDRI pre-render

What it has to be (`docs/COLOR_SESSION_EXPORT.md` section 3): the event, pan included, rendered into
the turnover folder **under the EXR's name as a video** (`xxxx_001.mp4` beside `xxxx_001.exr`), in
**sRGB Linear, ungraded**.

- On the Deliver page, select the timeline, choose the Render Settings, click **Add to Render Queue**,
  then click **Start Render** (manual pages 4212 to 4213). (Page 650, cited here before 2026-12-03,
  is the Photo page's still export, whose button is **Render All**.)
- **Not verified:** the Deliver page settings that give sRGB Linear and no grade. Not written up yet.

## Rule by rule

The heading is the one Ben sees on the Fix-it report, in its one-clip form.

### To fix in Resolve

#### QC-001. The EDL or the metadata CSV is not in the turnover folder.

Why:
- It was not exported, or it was exported somewhere else. ProIngest looks only in the turnover
  folder itself, not in folders inside it.
- **There are two.** An old EDL or CSV was left beside the new one. The heading says "not in the
  folder", but the detail line says "holds 2 EDL files". Two cuts are not something to choose
  between.
- The folder could not be opened at all: Google Drive dropped out.

Fix: export the missing one (R3, R2). If there are two, move the old one out of the folder.

Without Resolve: **yes, when there are two**. Move the older copy out of the folder. Its date
tells which is older.

#### QC-002. The EDL or the metadata CSV did not export cleanly.

Why:
- The copy is incomplete, usually Google Drive still syncing.
- **The EDL has drop-frame timecode** (a `;` in its timecodes). The project is 24 fps, where
  drop-frame cannot exist. The detail line says so.

Fix: let Drive finish, then export it again (R3 or R2). For drop-frame, turn off **Use drop frame
timecode** in Project Settings, Master Settings, Timeline Format (manual page 144; a timeline
with its own settings has its own copy) and export the EDL again.

Without Resolve: no.

#### QC-004. The EDL or the metadata CSV has no clips in it.

Why: exported from an empty or wrong timeline, or **Selected Clips** with nothing selected.

Fix: export again from the timeline with the clips on it (R3), and the CSV from the Media Pool (R2).

Without Resolve: no.

#### QC-010. A clip's Shot or Shot Type looks wrong.

Why:
- **Shot** is blank, or is not a shot code (letters then four digits, `SECA0012`).
- **Shot Type** is not one ProIngest delivers. The usual ones:
  - `re01` is now `recon01` (user, 2026-10-27).
  - A witness cam names its plate: `pl01_wit01`, not `wit01` (user, 2026-10-23).
  - A typo in a still's name. The Fix-it report lists every value that is allowed.

Fix: correct it (R1), then export the CSV (R2).

Without Resolve: **yes, one CSV cell**: `Shot` or `Shot Type` on that clip's row. A wrong shot code
can also be corrected in ProIngest's own list, in the Shot Code column, which leaves the CSV alone
(`docs/NAMING_SPEC.md` section 6). Either way, make the same change in Resolve.

#### QC-011. Two clips have the same Shot Type number.

Why: two clips of one shot are both `pl01`, say, so both would be delivered under one name. `pl`
and `pl01` count as the same. Often the second is another take.

Fix: renumber one (`pl02`) as the report shows (R1, R2). If it is a take that should not be
delivered, clear its Shot Type instead.

Without Resolve: **yes, one CSV cell**, the `Shot Type` of one of the two rows.

#### QC-046. A clip has no color information.

Why: no AMF was found for the clip, and the CSV says nothing about its color either.
- The AMFs were not exported, or went to another folder.
- Drive had not finished syncing (turnover161).
- The AMF was renamed.
- The AMF names no camera.

Fix: export the AMFs into the turnover folder (R4). If they are already there, set the camera (R5)
and export them again.

Without Resolve: no. An AMF is never edited by hand.

#### QC-047. A clip's camera color setting looks wrong.

Why: the AMF names a camera color space ProIngest does not have, which almost always means the wrong
camera was chosen in Resolve. The report shows what the AMF says and, when it has one, what the CSV
says.
- **Seen on turnover182:** iPhone clips in original Apple Log. The AMFs said
  `AppleLog_WideGamut`, which reads as Apple Log 2. The CSV said `Apple Log`.
- A reference still whose CSV says Rec.709 is held here too. Which Rec.709 curve it is cannot be
  told from Resolve's name.

Fix: check the camera (R5), then export the AMFs again (R4).

Without Resolve: no.

#### QC-065. The two Shot Type columns do not match.

Why: the project had a custom field also called **Shot Type** beside Resolve's own, and the CSV
carries both. **The project no longer uses custom fields (user, 2026-12-02)**, so this should stop
once the custom field is gone from the project.

Fix: make them the same (R1, R2), or remove the custom field from the project.

Without Resolve: **yes, one CSV cell**. Make the two columns agree on that row.

#### QC-066. A clip has a Shot Type but is not on the timeline.

Why: a CSV exported from the Media Pool lists every clip in it, and the EDL only the clips that
are cut.
- An unused take. This is said once as a note and stops nothing.
- The clip is on a video track the EDL export left out (R3, step 2).
- For an HDRI or LDRI pre-render it does stop the delivery: the pre-render is what is delivered.

Fix: put it on the timeline's exported track and export the EDL (R3), or clear its Shot Type (R1, R2).

Without Resolve: **yes, to drop it**. Clear that row's `Shot Type` cell.

#### QC-067. A cut on the timeline could be more than one clip.

Why: ProIngest matches a cut to its clip by timecode. Two cameras on one clock overlap, or one clip
is used twice over the same range.

Fix: export the ALE with the EDL (R7). It names each cut's clip. Failing that, use each clip once per
range and export the EDL again (R3).

Without Resolve: no.

#### QC-068. A clip on the timeline is not in the metadata CSV.

Why: the CSV was exported with **Selected Clips** and missed it, or the clip was never given a Shot
and Shot Type. **Seen on turnover161:** two HDRIs were cut and left out of the CSV.

Fix: give it a Shot and Shot Type (R1; `HDRI` for an HDRI), then export the CSV from the Media Pool
(R2).

Without Resolve: no. A new CSV row needs more than one cell.

#### QC-071. The ALE does not match the EDL.

Why: more than one ALE in the folder, or an ALE from another timeline or an earlier cut, so its
clip count differs from the EDL's.

Fix: export the ALE again from the timeline the EDL came from (R7), or remove it.

Without Resolve: **yes, to remove it**. Move the extra or old ALE out of the folder.

#### QC-072. Two different clips have the same still name.

Why: two charts of one shot are both a bare `colorChart`. **Seen on turnover161:** told apart only in
the CSV's Angle column, which ProIngest does not read. Only the first is delivered.

Fix: if both are wanted, make the second `colorChart02` as the report shows (R1, R2).

Without Resolve: **yes, one CSV cell**, the second clip's `Shot Type`.

#### QC-075. An AMF does not match its clip.

Why:
- AMFs from an earlier export are still in the folder, so several name the clip.
- An AMF was renamed. The number in its name is how its cut is found.
- An AMF names a different file from the clip its cut belongs to.

Fix: move the old AMFs out, then export them again from the timeline (R4).

Without Resolve: **partly**. Moving stale AMFs out of the folder is a file move. Never rename an AMF.

#### QC-076. A grade file (CLF) is missing or has changed.

Why: the CLF is not in the folder (not copied, or Drive still syncing), it was changed after the
export, or it will not open. The AMF records each CLF's fingerprint, so an edited CLF no longer
matches.

Fix: export the clip's AMF and CLF again, together (R4).

Without Resolve: no.

#### QC-077. Part of a clip's grade is not applied. (worth a look)

Why: the AMF carries a look ProIngest does not have, or a CDL beside a CLF (the CLF is used).
**Cannot be detected at all:** a window or blur inside a node does not survive into the CLF.

Fix: compare the shot's reference mp4 with Resolve's playback. If it looks right, nothing to do.

Without Resolve: nothing to change.

#### QC-079. The project's output color setting is not one ProIngest has. (worth a look)

Why: the AMF names a display ProIngest cannot make references for (P3, HDR), so they are made for
Rec.709, gamma 2.2.

Fix: check **ACES Output Device Transform** in Project Settings, Color Management (manual page
254). The turnovers so far name `Output.Academy.Rec709-D65_100nit_in_Rec709-D65_Gamma2pt2.a2.v1`. Which
item in that menu writes it is **not verified**.

Without Resolve: nothing to change.

#### QC-082. A clip has no grade file (CLF). (worth a look)

Why: the AMF carries the grade as a CDL instead of a CLF. **Seen on turnover134:** every camera clip.
A CDL holds primaries only.

Fix: none needed for primaries. For anything more, a CLF is needed. **Not verified:** what makes
Resolve write a CDL instead of a CLF.

Without Resolve: nothing to change.

### To fix in the turnover folder

#### QC-012. A clip is not in the turnover folder.

Why: no file in the folder has the CSV's `File Name`.
- The copy is incomplete.
- **The file was renamed after the export.** Seen on turnover167:
  `distortionChart_35mm.MP4` became `SonyA7iii_Sony20-70_lensgrid_35mm.MP4`.
- It sits in a folder called `proxy`, which is never searched.

Fix: copy it in. Or, if it was renamed, relink the clip in Resolve to the file in the folder (R6) and
export the CSV (R2).

Without Resolve: **yes, if it was renamed**. Rename the file back to the CSV's `File Name`.

#### QC-013. Two files in the folder match one clip.

Why: a second copy with the same name, usually in a folder inside the turnover folder.

Fix: move the extra copy out.

Without Resolve: **yes**, a file move.

#### QC-014. A file in the folder will not open.

Why: an incomplete copy (Drive still syncing) or a damaged file.

Fix: copy it into the folder again.

Without Resolve: only by copying it again.

#### QC-015. An image sequence has frames missing.

Why: an incomplete copy. The detail line names the missing frames.

Fix: copy the sequence in again.

Without Resolve: only by copying it again.

#### QC-022. A clip is in a format that cannot be read.

Why: a codec ProIngest's ffmpeg cannot decode.

Fix: supply it as ProRes. **Not verified:** how to make that ProRes in Resolve with no grade and no
color change. Until it is written up, ask the shooter for one.

Without Resolve: no.

#### QC-041. More than one sound file matches a plate.

Why: two `.wav` files carry the plate's name.

Fix: keep one per plate and move the other out.

Without Resolve: **yes**, a file move.

#### QC-083. An HDRI or LDRI render is not in the folder.

Why: the pre-render was not made, was rendered elsewhere, or two files have its name.

Fix: render it into the turnover folder (R8) and relink the timeline to it (R6).

Without Resolve: **yes, if it is only misplaced**. Move it into the turnover folder, or remove the
second file with its name.

### Worth a look: delivered, nothing stops

Each of these is delivered as it is. Fix only if it is not what was meant.

#### QC-020. A plate is 8 bit or 4:2:0.

The camera recorded 8 bit or 4:2:0, common on phones and H.264 cameras. Color edges may band.
Supply a 10 bit 4:2:2 version if one exists. Nothing to change in Resolve.

#### QC-023. A clip is not UHD (3840 x 2160).

Delivered fitted inside UHD with black bars, never stretched or cropped. Nothing to change.

#### QC-026. A clip is not 24 fps.

A 25 or 30 fps file is delivered frame for frame at 24, so it plays slower. 23.976 is not reported.
The shooters set every clip to 24 in Resolve (`docs/WORKFLOW.md` step 3).

#### QC-027. A clip has drop-frame timecode.

The file's own timecode, not the EDL's. Delivered. Check its timecode reads right.

#### QC-028. A clip has no timecode.

Fine if the camera recorded none. Keep the ALE with the EDL (R7): without timecode it is what names
the clip's cut.

#### QC-030. A cut has few or no handles.

The file has fewer spare frames past the cut than Settings expects. The detail says which side.
Handles come from the shooters' consolidation, so a file with none cannot give more. If the cut
itself is too tight, extend it on the timeline and export the EDL (R3).

#### QC-033. A plate is shorter than usual. / QC-034. A plate is longer than usual.

Plates only, against Settings' limits (120 and 240 frames by default). Delivered as cut. Trim it on
the timeline and export the EDL (R3), or change the limit in Settings.

#### QC-089. An EXR shot is over the frame limit.

Shown red, and still delivered as cut. Settings' **Longest EXR shot**, 250 frames by default. Same
fixes as QC-034.

#### QC-040. A plate has no sound.

No `.wav` beside it and none inside the file. Fine if shot without sound.

#### QC-042. A plate's sound file cannot be read.

Delivered without sound. Copy the `.wav` in again.

#### QC-043. A plate's sound is a different length from the cut.

More than a frame out. Usually the wrong `.wav`. After a trim in ProIngest it is expected, and the
detail says which.

#### QC-073. A clip is retimed or reversed.

Delivered at normal speed. A freeze (speed 0) is delivered as a held frame and is not reported.

#### QC-064. Some clips have no Shot Type, so they are skipped.

Fine for alternate takes. To deliver one, give it a Shot and Shot Type (R1, R2).

Without Resolve: **yes, CSV cells**: `Shot` and `Shot Type` on its row.

#### QC-090. A lens grid is on the timeline.

ProIngest does not deliver lens grids (user, 2026-11-30). Deliver it by hand.

#### No plate. A shot has reference clips but no plate.

Not a QC rule (`fixit.NO_PLATE`). Usually a mistyped Shot. **Seen on turnover134:** a mirror ball
typed `SECA0001` for `SECA0011`. Check the Shot on these clips (R1, R2). Fine if the shot has no plate
in this turnover.

Without Resolve: **yes, one CSV cell**, the clip's `Shot`.

## What this page does not cover yet

- **A failed run.** The rules here are found at scan. A render, a check or a stringout that fails in
  a run (QC-062, QC-1xx) is in `docs/FAILED_RUNS.md`, with how to read the run's log.
- **The steps marked "not verified"**: R5's menu label, R8's Deliver settings, QC-022's ProRes, and
  QC-079's and QC-082's Resolve settings. Each wants checking in Ben's Resolve.
