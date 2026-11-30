# Plan: the Fix-it report, rewritten for Ben

Written 2026-11-30 and **built the same day**, uncommitted on `fixit-orange`; `PROGRESS.md`
section 1 says what was built and what was assumed. Kept for the reasoning and for section 6.5,
which is still open.

**The user's answers (2026-11-30):** A, yes, Ben runs ProIngest. B, "I don't have that answer", so
the table went in as proposed. E, "The input color space is set by the project, ben doesn't look
at it or understand it": the color items point at Project Settings, Color Management, ACES Input
Transform instead of a clip setting. F, "lensgrid is defunct I believe. But if it's discovered,
it's ben delivering by hand": QC-090. C and D were not answered and are built as recommended.

## 1. Why

Turnover182's Fix-it report (0.5.57, 2026-11-27) listed fourteen held clips under the
heading "A clip's input color space is unknown to the tool", each with a two line entry
and a long AMF file name. All fourteen had one cause: one setting in Resolve.

The user's words, 2026-11-30, in order:

- "That message in the report is so cryptic. It should have simply said, this looks like
  the wrong type listed in the metadata."
- "NO problem with showing the transform ID. The first sentence in the report is what
  made no sense."
- "This report is to be read by the editor, yet the wording sounds like it's meant for
  someone else."
- "Ben is colorist and editor. He is the one who runs Resolve and does all the exports.
  It's up to him to discover and fix all issues. He is not technical and is scared off by
  a huge list of errors even though they are all due to one issue."

So the report has three faults, and they are separate:

1. **Wrong reader.** `proingest/core/fixit.py` opens with "Written for the colorist
   rather than the editor". It speaks of "the editor" as a second person who runs the
   tool ("the editor can re-scan the turnover", "waiting on the editor", "tell the editor
   which camera this is") and of "the tool" as something the reader does not use. Ben is
   both people.
2. **Symptom headings.** Headings say what the tool could not do ("is unknown to the
   tool", "The tool cannot tell which cut is which clip") instead of what looks wrong in
   Ben's own work and where to change it.
3. **Volume without shape.** The page counts clips, not causes, and lists every clip in
   full. One wrong setting reads as a page of errors.

## 2. Who Ben is (the reader model)

- Colorist and editor. Runs Resolve, makes every export (EDL, metadata CSV, AMFs, CLFs).
- Finds and fixes every issue himself. There is nobody to hand a technical question to.
- Not technical. Knows Resolve's own words for things (clip, timeline, Input Color Space,
  Shot, Shot Type, export). Does not know OCIO, ACES transform IDs, "config", "row",
  "QC rule", "held".
- Scared off by a long list. Needs to see first how few things there are to do.

**Assumed, to confirm with the user (question A in section 8):** Ben also runs ProIngest
himself, so "re-scan the turnover in ProIngest" is an instruction to him and not to a
colleague.

## 3. What does not change

- The QC rules, their IDs, severities and what holds a clip. This is wording and layout.
- `docs/QC_RULES.md` rule text, the QC log spreadsheet and the Log tab. They keep the
  technical message and the rule ID.
- The page stays one self-contained HTML file: no scripts, no fonts, nothing from the
  network. The fold in section 5.3 uses `<details>`, which needs no script.
- Rule IDs stay off the page (user, 2026-10-06).
- The transform ID stays on the page (user, 2026-11-30).
- Every clip is still named (user, 2026-10-07: "If it's every clip, list each clip in
  the fixit item"). It may sit inside a fold; it is never dropped.

## 4. Voice rules

Every sentence on the page is checked against these. They go in the module docstring of
`fixit.py` so the next person who adds a rule sees them.

1. **Speak to Ben directly.** Imperatives: "Set...", "Export...", "Check...". Never "the
   editor", "the colorist", "the user", "Ben".
2. **Say "ProIngest", never "the tool"**, and only when the sentence needs a subject.
   Prefer a sentence with no subject: "It cannot be converted" over "ProIngest cannot
   convert it".
3. **The heading says what looks wrong in his work**, in Resolve's words, as he would
   say it to a colleague. Not what the software failed to do.
4. **The next line says what to do and where**, one sentence, ending with what to export
   again if anything.
5. **One thing per item.** If two sentences say the same thing, cut one (user,
   2026-10-12, memory `fixit-lines-no-obvious`).
6. **No words he would have to look up**: config, transform, encoding, row, event index,
   parse, held, QC. "Transform ID" may appear only in the detail line under an item.
7. **Things first, clips second.** Count what there is to do before counting what is
   affected.
8. **Say what is fine.** A turnover with two ready clips says so.
9. **No blame and no alarm.** "looks wrong", "is missing", "does not match". Not
   "invalid", "error", "failed", "cannot be used".
10. US English, no em dashes (CLAUDE.md).

## 5. The page, redesigned

### 5.1 Shape

Per turnover, top to bottom:

```
Turnover 182
turnover182_10_06_26_sethcarroll-footage

2 things to fix.  15 of 17 clips are waiting on them. 2 are ready.

TO FIX
  1  The input color space looks wrong on 14 clips.            [In Resolve]
     Check the Input Color Space on these clips, then export their AMFs again.
     The AMFs say: ...CSC.Apple.AppleLog_WideGamut_to_ACES.a2.v1
     The metadata CSV says: Apple Log
     > 14 clips. Show them

  2  One clip has a Shot Type that is not delivered.           [In Resolve]
     ...
     Distortion Grid-24mm.mov - at 01:02:27:17 on the timeline

THEN
  Export the EDL, metadata CSV and AMFs again into the same folder, and re-scan the
  turnover in ProIngest.

WORTH A LOOK - nothing here stops the delivery
  > 4 notes. Show them
```

Differences from today:

- **A count of things to fix leads**, as a sentence, before the list.
- **Items are numbered** so the page reads as a short to-do list.
- **"Then" is said once per turnover**, not as a footer in small gray type. Today's footer
  keeps only "Made by ProIngest <version> on <date>".
- **Where the fix happens is a tag on the item** ("In Resolve", "In the turnover
  folder"), not a section heading. Blocking items are one list, ordered Resolve first,
  folder second, as now. This removes two of the three headings.
- **"Worth a look" is folded by default** when a turnover has anything to fix, and open
  when it has nothing to fix. Its heading says it stops nothing. (Question C.)
- The per-item line "Stops these clips from being delivered." goes: everything under "To
  fix" stops delivery, and the heading count already said so. "Does not stop the
  delivery." goes for the same reason.

### 5.2 One item per cause

Today an item is one rule, and clips with different details sit in groups inside it
(`clip_groups`). Fourteen clips with one transform ID and one clip with another are one
item with two groups.

Change: **an item is one rule and one shared detail.** Two different unknown color
spaces are two things to fix, because they are two settings to change. The key in
`_turnover_report`'s `items` dict becomes `(rule_id, detail)` for rules whose `Advice`
says `detail="message"` or `"handles"`, and stays `rule_id` for rules with no detail.

Exceptions, where the detail is particular to each clip and must not split the item
(each clip keeps its own line of detail, as now): QC-011 and QC-072 (the detail names
the pair and the number to use), QC-012/013/014/015/022/083 (the detail names a file),
QC-029/031 style messages that quote frame numbers, QC-033/034/089 (frame counts),
QC-043 (lengths). Add a field to `Advice`, `per_clip: bool = False`, set true on these,
and group by detail only when it is false. Read every rule's message in `qc.py` and
`scan.py` before setting the flag; do not guess from the rule's name.

"N things to fix" is the number of blocking items after this grouping.

### 5.3 Folding

- A list of more than `FOLD_ABOVE = 4` clips under one item goes inside
  `<details><summary>14 clips. Show them</summary>...</details>`. Four or fewer are
  listed in the open. (Question D.)
- Inside the fold each clip is one line: its timeline name, its shot and kind, its
  timecode. The per-clip "Reported by the AMF (long file name)" line is **dropped when
  the item's detail already names the source** (QC-046, QC-047, QC-082, QC-075). It
  stays for the file findings (QC-012 and friends), where the path is the point.
- Headings are plural-aware: "on 14 clips", "One clip has...". `Advice` gets a
  `title_one` and `title_many` pair, or a single title with a `{clips}` placeholder
  filled by a small helper. Pick whichever reads better across the table in section 6;
  do not build a general pluralizer.

### 5.4 Saying what the tool already knows

For the color space item, the tool holds two facts it does not show together today:

- what the AMF says (`row.grade.input_transform`), and
- what the metadata CSV says (`row.csv_input_color_space`, added 2026-11-25).

Show both, each on its own line, when both exist and the AMF's is the one not
recognized. On turnover182 the older CSV said `Apple Log` and the AMF said
`AppleLog_WideGamut`, which is the whole diagnosis in two lines, and it needs no
knowledge of what either means.

Do **not** add a guess such as "this looks like Apple Log 2". That is an inference the
tool cannot verify (user rule, memory `verified-facts-only`).

A possible later step, **not in this build** and needing the user's yes: read the
media's own color tags from the probe and show a third line, "The file is tagged
BT.2020". Check first whether `models.MediaInfo` keeps the probe's `color_primaries`;
if it does not, this is a schema change and is out of scope.

### 5.5 The summary for several turnovers

`_summary` (two or more turnovers) keeps its one line per turnover and changes its
words to the same order: "2 things to fix, 15 of 17 clips waiting", "Nothing to fix".

## 6. The wording, rule by rule

Proposed text for every entry in `fixit.ADVICE`, plus the fixed strings. **The user
reviews this table before it is built** (question B): wording is the product here, and
two of today's three corrections came from wording that passed review by tests alone.

Headings are shown in their many-clip form; the one-clip form follows the same sentence.
"Now" is today's text.

### 6.1 To fix, in Resolve

| rule | now | proposed heading | proposed what-to-do |
|---|---|---|---|
| QC-001 | The EDL or the metadata CSV is missing. | The EDL or the metadata CSV is not in the turnover folder. | Export both from the timeline into the folder. |
| QC-002 | The EDL or the metadata CSV cannot be read. | The EDL or the metadata CSV did not export cleanly. | Export it again from the timeline. |
| QC-004 | The EDL or the metadata CSV is empty. | The EDL or the metadata CSV has no clips in it. | Export it again from the timeline that has the clips on it. |
| QC-010 | A clip's Shot or Shot Type cannot be used. | The Shot or Shot Type looks wrong on N clips. | Correct it in the clip's metadata. Shot looks like SECA0012. Shot Type is one of: (list as now). |
| QC-011 | Two clips have the same Shot Type number. | Two clips have the same Shot Type number. | Both would be delivered under one name. Renumber one as shown. |
| QC-046 | A clip has no input color space. | N clips have no input color space. | Set the Input Color Space on these clips, then export their AMFs again. |
| QC-047 | A clip's input color space looks wrong. (changed 2026-11-30) | The input color space looks wrong on N clips. | Check the Input Color Space on these clips, then export their AMFs again. |
| QC-065 | The two Shot Type columns disagree. | The two Shot Type columns do not match on N clips. | Make them the same in the clip's metadata. |
| QC-066 | A clip with a Shot Type is not in the cut. | N clips have a Shot Type but are not on the timeline. | Put them on the timeline, or clear their Shot Type. |
| QC-067 | The tool cannot tell which cut is which clip. | A cut on the timeline could be more than one clip. | Use each clip once per range, with no two clips at the same timecode. |
| QC-068 | A clip on the timeline is not in the metadata CSV. | N clips on the timeline are not in the metadata CSV. | Add them to the metadata export with a Shot and Shot Type (HDRI for an HDRI). |
| QC-071 | The ALE does not match the EDL. | The ALE does not match the EDL. | Export the ALE again from the same timeline, or remove it. |
| QC-072 | Two different clips have the same still name. | Two different clips have the same still name. | Only one is delivered. If both are wanted, renumber one as shown. |
| QC-075 | An AMF cannot be used. | The AMFs do not match the clips. | Export the AMFs again from the timeline, one per clip. |
| QC-076 | A CLF an AMF names is missing or changed. | A grade file (CLF) is missing or has changed on N clips. | Export the clip's AMF and CLF again, together. |
| QC-077 | Part of a clip's AMF is not applied. | Part of the grade is not applied on N clips. | Check these shots still look right. |
| QC-082 | A clip's AMF names no CLF. | N clips have no grade file (CLF). | The CDL was used as the grade. Fine for primaries only; otherwise export the CLF. |

Notes for the builder:

- QC-047's heading has three sources (an AMF's transform, a CSV name, a Rec.709 still,
  see `fixit._color_space_detail` and `qc._rec709_still`). The one heading must read
  true for all three; "looks wrong" does.
- QC-010's list of Shot Types is long. Put it on its own line under the instruction,
  or fold it; do not cut it (it was added because Ben asked what was allowed).
- **"Input Color Space" may not be what Ben's Resolve calls it.** In an ACES color
  managed project the clip's right-click item may read "ACES Input Transform". The
  metadata CSV column is `Input Color Space`. This is not verified. Ask the user
  (question E) and use Resolve's exact words; until answered, keep "Input Color Space"
  because the CSV column is real and he exports it.

### 6.2 To fix, in the turnover folder

| rule | now | proposed heading | proposed what-to-do |
|---|---|---|---|
| QC-012 | A clip is not in the turnover folder. | N clips are not in the turnover folder. | Copy them in, or relink the timeline to the camera originals. |
| QC-013 | Two files match one clip. | Two files in the folder match one clip. | Remove the extra copy. |
| QC-014 | A file cannot be opened. | N files in the folder will not open. | Copy them into the folder again. |
| QC-015 | An image sequence has missing frames. | An image sequence has frames missing. | Copy it in again. |
| QC-022 | A clip's format cannot be read. | N clips are in a format that cannot be read. | Supply them as ProRes. |
| QC-041 | Several sound files match a plate. | More than one sound file matches a plate. | Keep one per plate. |
| QC-083 | An HDRI or LDRI render is missing. | An HDRI or LDRI render is not in the folder. | Render it into the turnover folder and relink the timeline to it. |

### 6.3 Worth a look

All of these already say "Delivered..." or "Fine if...". Keep them; make the headings
plural-aware and change only these:

| rule | now | proposed |
|---|---|---|
| QC-020 | A plate is 8 bit or 4:2:0. / Delivered, but color edges may band. Supply a 10 bit 4:2:2 version if there is one. | keep |
| QC-079 | An AMF names an unknown viewing setup. / References were made for Rec.709. Check the project's output color space. | The output color space is not one ProIngest has. / The references were made for Rec.709. Check the project's output color space. |
| QC-064 | Some clips have no Shot Type, so they are skipped. | keep |
| NO_PLATE | A shot has reference clips but no plate. | keep |

### 6.4 Fixed strings

| name | now | proposed |
|---|---|---|
| lede | What needs changing before ProIngest can deliver this turnover. Anything that stops a clip from being delivered comes first in each list. | What to change in Resolve or the turnover folder before this turnover can be delivered. |
| `NOTHING_TO_FIX` | Nothing to fix. Every clip in this turnover is ready to deliver. | keep |
| `EDITOR_HOLDS` | Nothing to fix. The clips held back are waiting on the editor. | Nothing to fix in Resolve. N clips have an In or Out to correct in ProIngest. |
| `FOLDER_MOVED` | Nothing to fix in Resolve. The turnover folder is not where the editor's batch last found it, so nothing in it is delivered until the editor points the batch at it again. | Nothing to fix in Resolve. The turnover folder has moved. Point ProIngest at its new place and re-scan. |
| `_status` | 15 of 17 clips held back / Every clip held back / Nothing held back | 15 of 17 clips are waiting. 2 are ready. / Every clip is waiting. / Every clip is ready. |
| footer | ...and the editor can re-scan the turnover. | Made by ProIngest <version> on <date>. (the instruction moves to "Then") |
| `DUPLICATE_ROW` | it is also on another row that has a Shot Type, so this blank row can go | it is listed twice in the metadata, once with a Shot Type, so the blank one can go |
| link tooltip, `main_window._fixit_bar` | What Ben needs to fix, as a page for the browser that can be s... | What to fix before this can be delivered, as a page that opens in the browser. |

Rename `EDITOR_HOLDS` to `PROINGEST_HOLDS`; the name is the old reader model.

### 6.5 The detail lines

The detail under an item is the QC result's own message (`_plain(result.message)`),
written in `qc.py` and `scan.py` for the Issues dock and the QC log. Those messages say
"the tool" and "the config" in places, for example
`the AMF's input transform <id> is not one the tool knows` (`qc.py`, QC-047).

Do not rewrite `qc.py` messages wholesale: the QC log and tests quote them. Instead:

- For QC-047, build the detail in `fixit._color_space_detail` from the row's own fields
  (section 5.4) and stop passing the QC message through.
- For every other rule with `detail="message"`, read the message as it would appear on
  the page for a real turnover (the `TestTurnover161` fixture in `tests/test_fixit.py`
  and the turnover182 shape in section 7) and list any that break rules 1, 2 or 6 of
  section 4. Fix those at the source in `qc.py`/`scan.py` if the new sentence is also
  right for the QC log; otherwise translate in `fixit.py`. Report the list to the user
  before changing more than five messages.

## 7. Tests

In `tests/test_fixit.py`, using the existing fixtures (`turnover`, `scanned`,
`fixtures.make_meta_csv`):

1. **`TestTurnover182`**: rebuild the shape from fixture media. Fourteen clips whose
   AMFs name one input transform the config lacks, a CSV that says `Apple Log` for
   them, one clip with an unrecognized Shot Type, two clean clips. Assert on the page:
   - "2 things to fix" and "15 of 17 clips are waiting. 2 are ready." (adjust counts to
     the fixture).
   - the color item appears once, with the heading of section 6.1, the transform ID
     once, the CSV's `Apple Log` once.
   - `<details>` wraps its fourteen clips and all fourteen names are in the page.
   - no "Reported by the AMF" line inside that item.
   Check how the existing AMF fixtures are written (`tests/fixtures/`) before adding a
   helper; one that writes an AMF with a chosen input transform may already exist.
2. **Two different unknown transforms are two things to fix** (section 5.2).
3. **Four clips are listed in the open, five are folded.**
4. **A per-clip rule (QC-012, three missing files) stays one item** with three lines.
5. **The voice test**: over every `Advice.title`, `Advice.explain` and fixed string,
   none contains "the tool", "the editor", "the colorist", "config" or "Ben" (case
   insensitive). This is the test that would have caught fault 1.
6. **Worth a look is folded when there is something to fix, open when there is not.**
7. Update, do not delete, the tests that pin today's strings: `_status` at
   `tests/test_fixit.py` lines 57, 85, 333, 354, 379, 387, 397; `FOLDER_MOVED` and
   `EDITOR_HOLDS` at 356 and 389; "Reported by the metadata CSV" at 219; the
   `TestTurnover161` page assertions. Each keeps its intent.

Then `pytest -n auto -m "not slow"`, `ruff check .`, `ruff format --check .`,
`mypy proingest tests build`. Write one real page from the turnover161 folder in the
repo root (`turnover161_10_28_26_ericscheid/`, untracked) with the CLI and read it in a
browser or as text; a test passing is not the same as the page reading well.

## 8. Questions for the user, before or during the build

Ask in prose, one at a time, not as a picker (memory `discuss-before-question-pickers`).

- **A. Does Ben run ProIngest himself?** The plan assumes yes ("re-scan the turnover in
  ProIngest" is said to him). If someone else runs it and sends him the page, the
  "Then" line and `PROINGEST_HOLDS` need a different last step.
- **B. The wording table in section 6.** Read it and strike or rewrite anything that
  does not sound like how you would say it to Ben.
- **C. Should "Worth a look" be folded** when there are things to fix? Recommended: yes.
- **D. Fold a clip list at more than four clips?** Recommended: yes, four.
- **E. What does Ben's Resolve call the clip setting**: "Input Color Space" or "ACES
  Input Transform"? The instruction should use the words on his screen.
- **F. The lens grid on turnover182.** `Distortion Grid-24mm.mov` carried Shot Type
  `lensgrid` and was reported as held ("which is not a clip type the tool delivers").
  `docs/WORKFLOW.md` says a lens grid is recognized so it can be passed over, and that
  Ben delivers it by hand. If that still holds, a typed `lensgrid` should be silent or
  a note under "Worth a look", not a thing to fix. This is a rule change, not wording,
  so it is not in this build unless the user says so.

## 9. Build order

Each step ends green (tests, ruff, mypy) and is one commit on `fixit-orange`.

1. **Voice and fixed strings** (sections 4, 6.4): module docstring, `EDITOR_HOLDS`
   rename, `FOLDER_MOVED`, footer, lede, link tooltip, voice test (test 5).
2. **The wording table** (6.1 to 6.3), after question B, with plural-aware headings.
3. **One item per cause** (5.2): `Advice.per_clip`, the grouping key, tests 2 and 4.
4. **The count line and "Then"** (5.1, `_status`, `_summary`).
5. **Folding** (5.3), tests 3 and 6.
6. **The color space detail** (5.4, 6.5) and `TestTurnover182` (test 1).
7. **The detail-line audit** (6.5), reported before it is changed.
8. **Docs, in the same commit as the step they describe** (CLAUDE.md): `PROGRESS.md`
   section 1; `docs/UI_SPEC.md` section 6.3 (it still says "for Ben, the colorist", the
   old status strings, and "The editor's own findings ... are not Ben's");
   `docs/WORKFLOW.md` line 3 ("**Ben** (color)") and step 19 ("Let the editor make the
   occasional one-off trim"); `docs/OPEN_QUESTIONS.md` for A, E and F if assumed.
   The page's look on a Mac and on Windows is a line each in `docs/MAC_SESSION.md` and
   `docs/WINDOWS_SESSION.md` (a `<details>` fold in Safari and in Edge).
9. Bump, push and hand off as usual (memory `release-handoff`) when the user asks.

## 10. Later, not this build

- **The same voice in the app.** The Issues dock, the row tooltips and the CSV View
  tooltips show `qc.py` messages to the same person. Once the page is right, the same
  rules apply there. Scope it separately; it touches many more tests.
- **The Fix-it link could say the count** ("Fix-it report: 2 things to fix"), so the
  number is seen before the page is opened.
- **Apple Log 2.** Not needed for turnover182 (section 11). When a real Apple Log 2
  turnover arrives, the pinned config needs the color space added; the working
  prototype is described in section 11.

## 11. State of the tree and what was learned on 2026-11-30

Uncommitted on `fixit-orange`, on top of the 2026-11-25 Rec.709 work that was already
uncommitted:

- `ffmpeg.BURN_IN_BOX` is black at 40% (was 30%); `ffmpeg.INSET_BORDER`, a 2 px gray
  `drawbox` inside each picture in picture. Tests, `docs/UI_SPEC.md` and `PROGRESS.md`
  updated.
- `fixit.ADVICE["QC-047"]` heading and advice reworded (section 6.1, "now" column).
  `PROGRESS.md` records it with the turnover182 findings.
- A first pass at sections 5.1 to 5.3 (a count line, a `<details>` fold, the fixed
  strings) was written and **removed again** when the user asked for a plan first. It
  worked as a `_to_fix(report)` helper counting `item.blocks` and a fold inside
  `_group_html`; this plan supersedes it.

Turnover182, as read from
`G:\Shared drives\VFX_Ingest\_published_turnovers\turnover182_10_06_26_sethcarroll`
(from WSL the drive is reached through `powershell.exe`, it is not mounted):

- Every camera clip's AMF names `CSC.Apple.AppleLog_WideGamut_to_ACES.a2.v1`. The pinned
  config has `CSC.Apple.AppleLog_BT2020_to_ACES.a2.v1` only.
- The clips are iPhone 16 Pro, Blackmagic Camera app, ProRes 422 LT, tagged BT.2020
  primaries. The only CSV in that folder is an older copy (`old/Copy of turnover145
  Media Metadata.csv`) and says `Apple Log` for them. So the footage is original Apple
  Log, and the AMFs' transform looks like the wrong Input Color Space set in Resolve.
  The report's "Fix in Resolve" was the right call; its words were the problem.
- Not confirmed: the turnover's current EDL, CSV and AMFs are not in that folder, and
  whether some Resolve version writes that ID for plain Apple Log is not ruled out.
- `AppleLog_WideGamut` reads as Apple Log 2 (Apple Log's curve in Apple Wide Gamut,
  iPhone 17 Pro). Its ACES ID is `CSC.Apple.AppleLog2_to_ACES.a2.v1`
  (github.com/ampas/aces-input-and-colorspaces, `apple/`); it is in the OCIO studio
  config from OCIO 2.6. A color space for it was prototyped in `color.py` (OCIO's
  `CURVE - APPLE_LOG_to_LINEAR` builtin, then a Bradford matrix from Apple Wide Gamut
  to AP0) and matched OCIO's published test value, then removed: accepting the ID
  would have rendered this footage in the wrong gamut.
