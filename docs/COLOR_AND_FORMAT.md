# Color and Format

## 1. Color policy (v01)

**Color is decided before the tool runs. The final grade session delivers one final EDL, which
is the cut, and one AMF per EDL event with the CLFs it names, which is the color. The tool
converts each clip into ACES2065-1 through the AMF's input transform, applies the AMF's looks in
order, converts to linear ACEScg, and goes on through the AMF's own output transform, for the
plates and the references alike. The plate is delivered graded and display referred (2026-11-06),
and a graded picture is raised from gamma 2.2 to 2.35 after the output transform (2026-12-01).**

### 2026-12-04: what a grade does is measured and recorded, and nothing checks it

ASSISTANT_PLAN 6.8 (user, 2026-12-03: "provide as much data as possible about the clips before and
after an export"), built in `core/colorfacts.py`. Three measurements, none of them a QC rule:

- **At scan, what the grade files do** (`Grade.effect`): gray steps three stops either side of 18%
  gray, in ACEScct, through the clip's CLFs or CDL and back to ACEScct, against the same steps
  without them. In ACEScct a grade is close to a slope and an offset per channel: the slope is
  contrast (below and above 18% gray apart, for a grade that is a curve), the offset at 18% gray is
  brightness in stops, and red over blue there is warm or cool. A CLF made for Rec.709 code values
  is measured through the clip's own encoding. The config's gamut compression is left out: it is
  not the colorist's.
- **In the render, the first delivered frame** (`Deliverable.picture`): for a plate and a graded
  still, frame 1001's Rec.709 luma at 10, 50 and 90%, mean red over blue, and the share clipped at
  black and at white, in the delivered display code values, from a copy about 480 pixels wide.
  The grade is not measured again on the frame: the chain applies the files exactly.
- **On demand, two frames compared** (`frame_effect`, for Ask's `inspect_frame`): both back to
  ACEScct, a line through the channels' mean for contrast and brightness, the near gray pixels for
  warm or cool, so a change in saturation does not read as a cast.

The words and their steps are OQ-122. turnover170 (OQ-121) is the case that asked for them.

### 2026-12-01: graded output is raised to gamma 2.35, and a graded still is delivered like a plate

**User, 2026-12-01: everything Ben grades goes out "in sRGB with a gamma just .15 over 2.2", and
on the reference stills, "If the stills have been graded, yes".** This builds the adjustment
tested on 2026-11-12 and closes the 5/255 gap OQ-91 measured against Ben's Resolve export.

- **The lift.** After the output transform, a graded clip's display code values are re-encoded
  from gamma 2.2 to 2.35: `v ** (2.2 / 2.35)` (`color.gamma_lift`, an OCIO `ExponentTransform`).
  Black and white stay where they are and every level between rises, mid gray by about 5/255.
  `Test_Media/gamma_test/INCA3001_pl02_1090_gamma2p35.exr` is exactly this, and left 2.6/255
  against Ben's export where plain 2.2 left 5/255.
- **What is lifted** (`ShotColor.lifted`): a clip whose AMF names a CLF or a CDL (`graded`, the
  rule QC-009 uses), seen through `Gamma 2.2 Rec.709 - Display`, whose transfer is the 2.2 the
  lift starts from. That is the plates, the mp4 references, a graded still and the stringout's
  pictures of them. **Not lifted:** an ungraded clip (no AMF, or an AMF with the Reference Gamut
  Compress alone), a clip through any other display, and a source that keeps its code values
  (`passes_through`, 2026-11-25).
- **Always on**, no Settings switch (user, 2026-12-01).
- **A graded reference still** carries its clip's whole color (`planner._aux_plan`) and is
  rendered through `view_transforms` like a plate: graded, display referred, lifted, with the
  plate's header. An ungraded still is unchanged: the input transform alone, linear ACEScg. This
  supersedes "The one picture the grade is never applied to" below for a graded still.
- **The header** says `proingest/gamma` = `2.35` on a lifted frame, and nothing on any other.
- **The stringout** shows a landed still whose header names a display as it is, as it does a
  plate. A still landed in ACEScg (ungraded, or delivered before this) still goes through its
  clip's chain there.
- **The mp4's transfer tag still says gamma 2.2** (`bt470m`): H.264 has no code for 2.35, and
  the pixels are what is meant to match Ben's export.
- **To confirm at the Mac** (MAC_SESSION): a graded plate against Ben's Resolve export of the same
  frame, by eye and by the numbers.

### 2026-11-25: a Rec.709 clip with no color files is delivered as it is

**User, 2026-11-25: "There will be cases where a pl element is in Ben's timeline and it's already in Rec 709. There will be no color correction files to match. In those cases, just make an exr sequence that is our standard exr, but from the Rec 709 files."**

- The clip has no AMF, so its encoding is the CSV's `Input Color Space` (below). Resolve's names for Rec.709 (`Rec.709 (Scene)`, `Rec.709 Gamma 2.4`, `Rec.709-A`) are not in the config, and the clip was QC-047, held. `color.csv_encoding` reads a name that starts `Rec.709` or `Rec709`, says neither linear nor log, and is not already a config name, as `color.DEFAULT_VIEW` undone: the encoding of a display referred render (`inverse_view`, turnover144's chart below).
- A plate goes out through that same view, so the two cancel: `ShotColor.view_transforms` gives no transform at all when the source is the inverse of the plate's own view and there is no look. The EXR holds the source's code values exactly, with the standard name, DWAA, timecode and header.
- A name that says 2.4 or 1886 (`Rec.709 Gamma 2.4`) is the Rec.1886 display undone (`color.REC1886_VIEW`), and with no AMF `clf.shot_color` sends a display referred source out in its own display, so the header names the transfer its code values are in. With an AMF its output transform decides, as in Resolve.
- **An aux still in Rec.709 named only by the CSV is held (QC-047)** until its curve is confirmed: `Rec.709 (Scene)` is the camera curve, not a display render, and a chart converted through the wrong one still looks like a chart.
- **A CLF is placed by its descriptors** (user, 2026-11-25: "there will still be a clf file with a pl that is rec709"; `color.clf_on_source`). ACES2065-1, or nothing stated, is applied in ACES2065-1 as every Resolve CLF so far is. Rec.709 in and out is applied to the source's own code values, before the input transform, and only on a Rec.709 source; with no other look the plate is the source through that CLF and nothing else. Anything else is QC-076.
- An AMF that names no input transform leaves the CSV's `Input Color Space` standing, so a Rec.709 plate with an AMF and a CLF is not held by QC-046. The CSV's own words are kept on the row and in the EXR header (`proingest/csv_input_color_space`).
- Assumed (OQ-110): a `Rec.709 Gamma 2.4` clip keeps its code values rather than being re-encoded for a Gamma 2.2 display, `Rec.709-A` reads as Gamma 2.2, and an AMF, when one grades the clip, still decides.

### 2026-11-06: a plate is display referred, through the AMF's output transform

**Decided 2026-11-06 (user, confirmed with the camera department lead): delivered plates are
"display referred, sRGB gamma 2.2", no longer scene linear ACEScg.** This supersedes every line
below that calls a plate scene linear ACEScg. Ben's Resolve export of turnover150's `C2103` is
what a plate is to match.

- The chain is unchanged as far as ACEScg, then a plate goes on through the output transform the
  clip's AMF names, the same leg a reference has always had (`ShotColor.view_transforms`, exact,
  never baked). `Gamma 2.2 Rec.709 - Display` through `ACES 2.0 - SDR 100 nits (Rec.709)`,
  `Output.Academy.Rec709-D65_100nit_in_Rec709-D65_Gamma2pt2.a2.v1`, is the spec's "sRGB gamma 2.2":
  sRGB and Rec.709 share primaries, and `sRGB - Display` is the piecewise curve, a different
  transform. A clip with no AMF or an output transform the config lacks takes `color.DEFAULT_VIEW`,
  which is this one (QC-079).
- The header says so: `chromaticities` are Rec.709, `proingest/colorspace` is the display and
  `proingest/view` the view. A plate has nothing above the display range: highlight detail is
  gone from the deliverable, and it cannot be recovered from it.
- **A reference still stays linear ACEScg, never graded** (assumed, OQ-91). An HDRI's EXR is not
  the tool's to deliver (OQ-79, 0.5.53).
- The stringout shows a display referred plate as it is, and still gives a plate delivered
  before this change, whose header says `ACEScg`, its output transform, so an old delivery is
  not tone mapped twice.
- **Measured on `C2103` frame 115 against Ben's EXR:** the range now matches (0.025 to 0.873
  against 0.025 to 0.887), and the tool sits about 5/255 darker on average, 15/255 at the 99th
  percentile. About a 2% gain on the source code values accounts for most of it, and its cause
  is not known (OQ-91).

### 2026-09-28: the color is each clip's AMF and the CLFs it names

**Decided by the user on 2026-09-28, superseding the CDL policy below.** Turnover097
(`turnover097_09_28_26_danielluckett/collected files`, untracked) is the sample it was built
against. A turnover is now:

| file | what the tool reads from it |
|---|---|
| the **EDL** | **the cut**: the approved In/Out of every event, and its retimes. Any `*ASC_SOP` / `*ASC_SAT` lines are **not read** |
| the **metadata CSV** | **identity**: `File Name`, `Shot`, `Shot Type`; and, **since 2026-10-07, `Input Color Space` for a clip no AMF grades** (below). `Gamma Notes` and `Color Space Notes` are not read |
| **one AMF per EDL event**, from Ben's Resolve session | **the color**: the input transform, the looks in order, and the output transform (`core/amf.py`) |
| the **CLFs** each AMF names, beside it | the grade, one file per corrector node, checked against the md5 the AMF recorded |

The `.otio` and `.drt` Resolve may write beside them are ignored. **There is no fallback**: there
will be no older turnovers, so the CDL path and the CSV encoding path are gone from the code
rather than kept behind a switch.

**An AMF is matched to its event by the timeline index in its file name.** Resolve appends it
before the export's timestamp (`..._C4261_1_2026-09-28_180306Z.amf` is index 1), and it is the EDL
event number less one, verified on all 15 of turnover097. The AMF carries no timecode, so that
index is the only thing that tells two uses of one clip apart. The AMF must also **name the row's
file**, as `<aces:file>` or as an `<aces:sequence>` pattern whose range covers it. Two AMFs
claiming one event is QC-075, an error that holds that clip; an AMF that is not readable, or whose
name carries no index, is a QC-075 warning on the turnover and matches nothing.

**A clip with no AMF is ungraded** (user, 2026-10-07: "If there is no CLF, AMF or CDL, assume
ungraded"): no AMF for its event, or the one at its index naming another file (QC-075 info). It is
read as the CSV's `Input Color Space`, which Resolve writes for every clip (`Apple Log` in
turnovers 134 and 135, a color space the pinned config has by that name), converted to ACEScg
through the input transform alone, and its references are seen through `color.DEFAULT_VIEW`, ACES
2.0 SDR 100 nits (Rec.709) on a Gamma 2.2 Rec.709 display, the output transform every AMF in those
turnovers names. QC-009 says "Clip ungraded in Resolve project". An AMF with no CLF and no CDL is
ungraded the same way. **Only a clip with no AMF and no `Input Color Space` is held** (QC-046),
because then nothing says what color it is in; so is one whose AMF names a CLF that is missing or
changed (QC-076), since that grade cannot be recreated. Turnover135, one AMF for its 18 clips,
renders for the first time this way.

**Every transform ID is resolved through the pinned config and nothing else.** The config lists,
per color space, look and view transform, the AMF transform IDs it implements
(`interchange: amf_transform_ids`), so the answer is the config's own and there is no table in the
tool to go stale. What turnover097 uses:

| AMF element | transform ID (after `urn:ampas:aces:transformId:v2.0:`) | resolves to in `studio-config-v4.0.0_aces-v2.0_ocio-v2.5` |
|---|---|---|
| `inputTransform` | `CSC.Sony.SLog3_SGamut3Cine_to_ACES.a2.v1` | color space `S-Log3 S-Gamut3.Cine` |
| `lookTransform` | `Look.Academy.ReferenceGamutCompress.a2.v1` | look `ACES 1.3 Reference Gamut Compression` |
| `lookTransform` | a CLF by file name, with its md5 | the file, read by OCIO as it is |
| `outputTransform` | `Output.Academy.Rec709-D65_100nit_in_Rec709-D65_Gamma2pt2.a2.v1` | display `Gamma 2.2 Rec.709 - Display`, view `ACES 2.0 - SDR 100 nits (Rec.709)` |

**A display referred render's input transform is an inverse output transform** (turnover144,
2026-10-14): `<aces:inputTransform>` holds `<aces:inverseOutputTransform>` and in it
`InvOutput.Academy.Rec709-D65_100nit_in_Rec709-D65_Gamma2pt2.a2.v1`, on Ben's `colorChart Render.mov`,
a ProRes he rendered out of the Gamma 2.2 Rec.709 view. The config lists that ID on the same
display and view transform as the forward one, so it resolves to the view undone, an OCIO
`DisplayViewTransform` in the inverse direction into ACES2065-1 (`color.inverse_view`,
`amf.input_encoding_for`). Seen back through the same view, turnover144's delivered chart matches
the render's code values to 0.16/255 on average and 1.1/255 at the 99th percentile. Before
0.5.42 the inverse was not read, and the chart was QC-046 and held.

An input ID the config lacks is QC-047, and an AMF with none is QC-046. An output ID the config
lacks is QC-079.

**A reference is labelled for the display it was rendered for** (2026-09-28): Rec.709 primaries
and matrix, and the transfer of the AMF's display: `iec61966-2-1` for `sRGB - Display`, `bt470m`
(the standard's code for a 2.2 curve) for `Gamma 2.2 Rec.709 - Display`, `bt709` for
`Rec.1886 Rec.709 - Display` (`ffmpeg.REFERENCE_TRANSFERS`). Before this every reference was
labelled sRGB, which with a gamma 2.2 rendering would send it through the wrong curve in any
player that reads the tag. A display that is not Rec.709 (P3, HDR) is QC-079: an 8 bit Rec.709 mp4
is not an encode for it. The stringout is labelled for the turnover's display the same way. The label is set twice, as
the `-color_trc` option and as a `setparams` filter at the end of the chain, because ffmpeg 6.1
honours the first and the bundled 9.0.1 wrote no transfer at all from it (CI, 2026-09-28). Whether
QuickTime honours the 2.2 label is a Mac check. A look ID the config lacks is ignored with a warning (QC-077).

**The chain.** Every look is applied in ACES2065-1, because that is where the AMF puts them: the
Reference Gamut Compress is a look the config defines there, and each of Resolve's CLFs takes
ACES2065-1 in and gives it back, carrying its own trip from AP0 to AP1, into ACEScct, through one
33 point 3D LUT and back out. So the tool converts into ACES2065-1 once, applies what the AMF
lists in its order, and converts out once. **There is no working space of its own**: the
`color.WORKING_SPACE` constant (ACEScct) is gone from the tool.

```
source encoding  ->  ACES2065-1  ->  the AMF's looks, in order  ->  linear ACEScg
 (AMF input)         (tool)          (RGC, then each CLF node)      (tool)
                                                                 ->  the AMF's display/view  plate and reference
```

- **The reference follows the AMF** (user, 2026-09-28), no longer a fixed sRGB: turnover097's
  references are Gamma 2.2 Rec.709 through the ACES 2.0 SDR 100 nit view.
- **The aux stills stay ungraded**: `colorChart`, `greyBall`, `mirrorBall` and `sizeRef` get the
  input transform alone, straight to ACEScg.
- **A look marked `applied="true"`** is already in the media and is skipped.
- **A clip whose AMF names no CLF** is one Ben left ungraded: QC-009, **info** since 2026-09-28,
  and it renders through its input transform and the Reference Gamut Compress alone.
- **A clip no AMF grades** renders ungraded through the CSV's `Input Color Space` (QC-009), and
  is held by QC-046 only when the CSV gives no `Input Color Space` either, so nothing names an
  input transform. QC-008, which held a turnover with no AMF, is retired (2026-10-07).
- **An HDRI row** (`Shot Type` `HDRI`) delivers its pre-render as an mp4, and not its EXR, which
  Ben delivers by hand (user, 2026-10-30; it was copied byte for byte from 2026-10-07). No check
  runs on it (QC-080). Its AMF is read only for the grade the stringout gives
  its pre-render: Ben renders the event, pan included, in **sRGB Linear**, ungraded, so the
  stringout reads it as `Linear Rec.709 (sRGB)` in place of an input transform (turnover097's and
  turnover134's HDRI AMFs name none), then the AMF's CLF and output transform. A linear source
  gets a 1D shaper (`x ** (1/2.4)`) ahead of its 33 point cube, which would otherwise put one
  sample in the darkest 3% (`color.shaper_lut`, ffmpeg `lut1d`). **So does a plate's reference
  whose AMF reads the plate as scene linear** (ACES2065-1, ACEScg, Linear Rec.709: whatever the
  config's `encoding` calls `scene-linear`, `color.is_scene_linear`; review, 2026-11-08). The
  shaper's domain ends at linear 1.0, and ffmpeg's scaler clamps float there too (section 7),
  so a reference from a linear source clips what is above 1.0; the plate, read with OpenEXR,
  keeps it.

**What a grade may contain** (user, 2026-09-28): **primaries plus simple sky secondaries**, in as
many corrector nodes as the shot needs. Anything a CLF or an AMF look cannot carry - a look ID the
config lacks, an embedded CDL, anything that is neither an ID nor a CLF - is **ignored with a
warning** (QC-077). A CLF that is missing, has a different md5 from the one the AMF recorded, or
that OCIO cannot read is an error (QC-076), because the grade is the colorist's and a node is
never dropped quietly. **What the tool cannot detect**: a window, a blur or any other spatial
operation in a Resolve node does not survive into a CLF's 3D LUT, and nothing in the AMF or the
CLF says one was there. Playing a reference mp4 beside Ben's own Resolve playback of the same clip is the only check for it.

A **Resolve export preset** is read from the AMF's description: `Dailies Request` is noted on the
row (QC-078, info), and whichever preset arrives is used.

**Not verified**, and to be read as such:

- **That the tool's render matches Resolve's own.** Ben provides no rendered frame to compare
  against, and the graded EXR in the repo root (`SECA0003_pl01_colorChart_01_raw_4k_v01.exr`) is
  Turnover121's and not comparable.
- **How Resolve names an EXR sequence plate** in the CSV against the AMF's `<aces:sequence>`
  pattern. Only single-frame HDRI sequences have been seen.
- **What the `VFX Request` preset writes differently** from `Dailies Request`.

What changed in code: `core/amf.py` (new) reads an AMF and resolves its IDs through the config;
`clf.ShotColor` carries the resolved input space, the looks as names and CLF paths, the AMF's
name and the display and view; `scan._Grades` reads every AMF in the folder once and
`scan._grade_of` turns one into a `Grade` and its findings; `color` lost `WORKING_SPACE`,
`INPUT_TRANSFORMS`, `to_working`, `from_working`, `cdl_transform` and the fixed `DISPLAY` and
`VIEW`, and gained `to_aces`, `to_plate`, `look_transform`, `clf_transform` and
`output_transform(display, view)`; `metacsv` no longer reads the
color columns and marks HDRI rows; the EXR header's seven `proingest/cdl_*` attributes are gone
(see EXR metadata below).

**How to read the rest of this section.** Everything below this heading was written for the CDL
in the EDL, and before that for a grade file that was the whole conversion. What still holds: the
two color stages, the aux still delivered ungraded, the view branch collapsing into one LUT, the
plate branch unbounded, the EXR writer. What does **not** hold, and is left as history: the CDL,
ACEScct as the tool's working space, the input transform table and the CSV's `Gamma Notes` +
`Color Space Notes` as the carrier of the encoding, and the fixed sRGB display. Where the live
sections below have been corrected, the correction is dated 2026-09-28.

### 2026-09-18, later the same day: the grade is the CDL in the EDL, applied in ACEScct

*Superseded 2026-09-28 by the section above: the CDL is no longer read, and ACEScct left the
tool. Kept as the record.*

> **Corrected 2026-09-21/22.** Three things below are superseded and are left in place as the
> record of how the plan moved. **(1) There are no per-shot grade files**: the `.cube` from
> Generate LUT is gone and the CDL is the only grade carrier. **(2) The encoding is not in
> `Input Color Space`**: the shooters write it into the Media Pool fields `Gamma Notes` and
> `Color Space Notes`, which reach the tool through Ben's metadata CSV. `Input Color Space`
> remains correct where this document describes what **Ben** sets in his own session, because
> that is a Resolve clip property. **(3) Sources are not ProRes 4444**: they are camera native as
> Copy with trim wrote them, or, where the camera system records RAW, debayered to a basic file
> type with no colors baked in. See `docs/WORKFLOW.md`.

**Decided by the user on 2026-09-18, after the cube correction below and superseding it.** The
grade travels as the `*ASC_SOP` and `*ASC_SAT` lines on each event of the final EDL, the tool
applies it in **ACEScct**, and the clip's metadata names the input transform that gets it there.
ACEScct is the standard the colorist's session is set to. The chain for a graded plate:

```
source encoding  ->  ACEScct  ->  the CDL  ->  linear ACEScg
   (metadata)       (tool)      (session)       (tool)
```

**Why the CDL rather than a cube that contains everything.** Resolve's CDL export writes the
primary corrections of **the first node** of each clip and nothing else. That decides the shape
of the session: the colorist grades in node one of a **color managed** session, Resolve
applies the camera input transform outside the node graph from the clip's `Input Color Space`,
and the CDL is a set of numbers that mean something only in the timeline space they were set
in. So the tool has to convert into that space itself, apply the numbers, and convert out. The
morning's setup, an unmanaged session with two Color Space Transform nodes bracketing the grade
so a cube would contain the whole conversion, is the opposite arrangement and would export an
identity CDL; the two cannot both be asked for.

What the CDL buys: one export per turnover instead of one per shot, no per-shot file naming and
no pairing by shot code for the normal case, exact arithmetic rather than a sampled grid, a
grade a human can read and diff, and the removal of the risk OQ-54 called the whole risk, which
was whether a cube contained the conversion. What it costs: **the input transform table is now
load bearing on every plate**, not only the aux still, so QC-046 and QC-047 block a plate as
they block a chart; the tool has to hold the working space, which is a constant
(`color.WORKING_SPACE`) rather than a setting because a value that disagreed with the session
would grade wrong silently; and the grade the CDL can carry is the wheels of node one, Lift
approximated, with Luma Mix at 0. **The cube survives as the per-shot exception**: Generate LUT
on a clip in that same managed session gives the clip's node graph ACEScct in and out, and
where a cube names a shot it takes the CDL's place in the same slot. It is how a curve or a
second node reaches a plate when a shot needs one.

What changed in code: `color.to_working`, `color.from_working` and `color.cdl_transform`
supply the two legs and the middle; `ShotColor.plate_transforms` builds the three-leg chain, or
one leg where there is no grade; `clf.has_grade` is the one definition of graded (a CDL on the
event or a cube) that the ingest report, QC-008, QC-009 and QC-048 share; QC-039's probe
measures the **step** between two samples at the top of ACEScct through the cube alone, because
a grade-only cube is log in and log out and the old ratio would have refused every one; the EXR
header's `proingest/cdl_note` says whether the CDL was applied and where, or was a record beside
a cube; and `.cube` is optional in the package (`tests/fixtures/color.make_session` writes none).
`docs/COLOR_SESSION_EXPORT.md` is rewritten for the colorist and OQ-55 is the test export.

**How to read the rest of this section.** It was written across 2026-09-11 and 2026-09-12 for
a grade file that was the whole conversion, and most of it still holds: the two color stages,
the metadata naming the source encoding, the input transform table and its three rules, the
aux still, the view branch collapsing into one LUT, the EXR header. Three passages are
**superseded and left in place as history**, each marked at its heading: the tool applying no
input transform ahead of a grade file, the chain diagram's grade-file leg, and ACEScct having
left the chain. Where the text below says "grade file" of the thing the tool applies, read
"the CDL, or the cube that stands in for it, in ACEScct".

### 2026-09-18, morning: the grade file is a cube, because Resolve writes no CLF

*Superseded the same day by the section above; kept because the fact it records is true and
the setup it asks for is not.*

Every version of this document before today said the session exports **a CLF per shot**. On
2026-09-18 the user pointed out that there is no evidence Resolve exports one, and there is
none: the Resolve manual lists CLF among the LUT formats it **reads**, and its Generate LUT
command writes 17, 33 or 65 point `.cube` files and nothing else. Resolve also writes no `.cdl`
or `.ccc`; the CDL travels as comment lines in an exported EDL, which is what this document
always said and what the tool reads.

**So the per-shot grade file is a 65 point `.cube` from Generate LUT.** Everything below that
says "grade file" used to say "CLF", and the code keeps the old name (`core/clf.py`,
`ShotRow.clf_path`, the `proingest/clf` EXR attribute) because the mechanism did not move:
OpenColorIO loads a cube through the same file transform, the file is paired to a shot by the
shot code in its name, and QC-039 probes it for where it lands exactly as before. A `.clf` is
still accepted in the same role, for a session that has a way to make one.

**What a cube contains depends on how the session is set up, and that is the whole risk.**
Generate LUT bakes the clip's node graph: Primaries, Custom Curves and the compatible
ResolveFX including Color Space Transform, and nothing outside the graph. So the contract on
the grade file below - starts at the source encoding, ends in linear ACEScg, no display
rendering - is met by putting the two Color Space Transforms **inside** the node graph and
the viewing transform **outside** it. `docs/COLOR_SESSION_EXPORT.md` is that setup written
for the colorist, and one test export against it is OQ-54. A cube is a sampled transform
where a CLF could be an analytic one; at 65 points on a log input that is well within what a
primary grade needs, and it is why the export asks for 65 rather than 33.

This **supersedes the policy written earlier on 2026-09-11**, which itself superseded OQ-17.
Both carry the same date, which is worth noticing before trusting a file by its timestamp alone.
That morning's version had
the shooters delivering ACEScct, the CDL read out of an EDL, an ungraded plate with the CDL
carried in the header, and four color controls in the tool for the AD's notes. The pipeline
mechanics from it survive almost intact. What changed is where color is authored and when,
and that moves enough to be worth rewriting rather than amending.

### Two color stages, and only the second one reaches a deliverable

**Offline.** Shooters deliver a string-out and a CDL with it. The CDL is a starting point and
a record of what the shooter intended, nothing more. **The tool never renders a deliverable
from it.**

**Final.** The AD meeting decides the look, and that decision goes into a color session in
DaVinci Resolve, where Ben works with the AD. That session exports an **updated final EDL**
carrying the conform and the trims, and, since 2026-09-28, **one AMF per event with the CLFs it
names**. The tool conforms from the EDL and **applies what the AMF lists**. Final color is applied before every export, the references and the
plates alike.

The consequence to be clear about: **a batch cannot produce final deliverables until the
color session for it exists.** Scanning, review and In/Out work all happen without it, because
they are about frames rather than pixels. Rendering waits. That is a change of shape in the
user flow and it is written up in PRD section 6.

### The color session

These are constraints on the session, not descriptions of it. The pipeline below is only
correct if they hold.

| | |
|---|---|
| color science | DaVinci YRGB Color Managed, **ACES 2.0** (user, 2026-09-25; 1.3 until then) |
| timeline color space | **no longer the tool's concern** (2026-09-28). It was ACEScct by standard from 2026-09-18, because the tool replayed the CDL there. Each CLF now carries its own trip into the working space and back (ACEScct in turnover097) |
| input color space, per clip | **the clip's camera encoding**, set by Ben in his session. It reaches the tool as the AMF's input transform ID, resolved through the pinned config (2026-09-28). The CSV's `Gamma Notes` + `Color Space Notes` carried it from 2026-09-21 and are no longer read |
| grade | **primaries plus simple sky secondaries** (user, 2026-09-28), in any number of corrector nodes, each leaving as a CLF. From 2026-09-21 to 2026-09-28 it was the wheels of node one, which is what a CDL export carries |
| viewing | the AMF's output transform, which the references follow (2026-09-28) |

**ACEScct is back in the chain as of 2026-09-18** (*and out of the tool again on 2026-09-28: it
now lives inside each CLF, and the tool converts through ACES2065-1*). The 2026-09-12 version of this document took
it out, because a grade file that started at the source encoding needed no working space. A
CDL is different in kind: it is arithmetic on code values and means something only in the
space it was set in, so the tool has to know that space and convert into it. It is a constant
rather than a setting (`color.WORKING_SPACE`) because a value here that disagreed with the
session would replay the grade in the wrong space without an error.

*The next three paragraphs were written for a per-shot grade file and then the CDL. Since
2026-09-28 the rule is primaries plus simple sky secondaries, and what a CLF cannot carry is
ignored with a warning (QC-077); a spatial operation cannot be detected at all.*

**Primary only is a hard requirement rather than a stylistic preference.** A grade file is a static
transform of a pixel value. A window, a qualifier or a tracked secondary is a function of where
the pixel is or what is around it, and none of that survives being written to one. A session
that used one would export a grade file that silently omits it, and the tool would deliver a grade
that is not the grade that was approved.

Everything else a primary can do, the grade file carries: curves, log wheels and hue versus saturation
curves included. **That is the whole reason the grade file is the thing applied rather than the CDL.**
A CDL can say only slope, offset and power per channel plus one saturation, so a grade built
with a curve in it would arrive silently incomplete. The CDL still travels, and it has a job
(see EXR metadata below), but it is a record rather than the transform.

The practical safeguard is Ben's own Resolve playback of the same clip. (This read "the session
also exports the stringout"; it does not, the tool builds it: user, 2026-09-29.) **If a reference
mp4 from this tool does not match that playback, something did not survive**,
and that is the comparison to make the first time this runs (OQ-31).

The session exports these, and since 2026-09-28 the tool uses them like this:

| export | what it is for |
|---|---|
| the **updated final EDL** | the conform: timecode and the **approved In/Out** from Ben and the AD's trims. Any `*ASC_SOP` / `*ASC_SAT` lines in it are not read (2026-09-28). Supersedes the shooters' EDL entirely |
| **one AMF per EDL event**, and the **CLFs** it names | **the whole of the color**: input transform, looks in order, output transform (the section above) |
| the **metadata CSV** | identity: `File Name`, `Shot`, `Shot Type`; `Input Color Space` for a clip with no AMF (2026-10-07) |
| the **stringout** | with the look and burn-ins. It is what the tool's own references should be checked against |

*The table this replaced (2026-09-18) listed a 65 point `.cube` per shot from Generate LUT as the
whole of what the tool applied, and the CDL in the EDL. Both are gone, and the next paragraph is
history with them.*

**The CDL and the grade file both come from this session and they have different jobs**, which is worth
stating plainly because carrying two grade artifacts looks redundant until it is not. The grade file is
applied, because it carries everything a primary grade can contain. The CDL is recorded, in the
EDL and in the EXR header, because it is the form a human or another facility's tool can read,
compare and talk about without an OCIO install. **Where they disagree the grade file is what is in the
pixels**, and the tool never applies both.

**That EDL carries the approved cut as well as the approved color**, because Ben and the AD
trim in the same session. It is the tool's authority on In and Out. The tool keeps its own
In/Out editing for the one-off trim that is not worth asking for a new EDL (PRD FR-5), and
reports any row that used it (QC-045).

**A trim does not disturb the grade.** The AMF's looks are one static transform for the whole shot rather
than an animated one, so moving In or Out carries it unchanged. The one thing to know is that
extending into the handles applies the approved grade to frames nobody looked at in the session.
For a static primary that is almost always right, and it is the reason the tool's trimming is
described as a one-off rather than a re-edit facility.

### What arrives

| | |
|---|---|
| picture | **camera native**, one file per timeline clip, as Copy with trim wrote it: camera filename, camera timecode, handles both sides, nothing recompressed. Where the camera system records RAW, a **debayered basic file type with no colors baked in**. RAW itself never arrives |
| encoding | **named per clip by its AMF's input transform** (2026-09-28), resolved through the pinned config. Camera native log is the expectation; DaVinci Wide Gamut / DaVinci Intermediate is one more input transform, not a separate mode. A turnover may mix them. From 2026-09-21 to 2026-09-28 it was `Gamma Notes` + `Color Space Notes` in Ben's CSV |
| grade | **the looks in each clip's AMF**: the Reference Gamut Compress, then a CLF per corrector node (2026-09-28). The CDL on each EDL event was the grade from 2026-09-18 and is no longer read |
| conform | Ben's EDL: timecode and the approved In/Out. Identity comes from his CSV, not from the EDL or any filename |

### One mechanism: the clip's metadata names the source encoding

*Since 2026-09-28 the "metadata" is the clip's AMF, and its input transform ID is resolved by the
config itself. The one-mechanism, no-mode rule below still holds; the CSV columns it names do not.*

**Decided 2026-09-12, and simplified the same evening.** The expectation is **camera native
log**: each shooter delivers in whatever their camera shoots, and **writes that encoding into
the clip's metadata**. This reverses the 2026-09-11 decision that there is one studio standard
log encoding on every file.

**There is no mode.** A first version of this section gave Settings a switch between "camera
log" and "studio standard", which was the wrong shape: **DaVinci Wide Gamut / DaVinci
Intermediate is not a mode, it is one more input transform**, and a clip encoded in it says so
in its metadata like every other clip. A shooter working from a house template and a shooter
delivering S-Log3 are the same case with different strings. So:

**Read at scan time from Ben's metadata CSV** (corrected 2026-09-21), from **two** named
columns joined in order: `Gamma Notes` then `Color Space Notes`, giving `S-Log3 S-Gamut3.Cine`
and the like. The shooters type both by hand. The file itself carries nothing - Copy with trim
strips the camera's own metadata, verified on `Turnover199` - so there is no second carrier to
fall back to, and an empty field is no field. Matching after casefolding and stripping
punctuation is provably safe (no two color spaces in the pinned config collide under it); a
name that still does not resolve is QC-047 and is never guessed at. What is stored on the
row is **what was written, verbatim**: the table resolves it at plan time, and QC-047 has to be
able to quote back what somebody typed.

- **One mechanism.** The clip's metadata names the source encoding, always. Nothing in Settings
  overrides it and nothing has to be switched before a turnover is scanned.
- **`DaVinci Intermediate WideGamut` is a row in the table**, alongside the camera logs, not a
  special path.
- **A turnover may mix them freely**, including one shooter on a house template and two on their
  cameras, which is a real possibility this design now costs nothing to support.

What that deletes: the Settings mode, the batch-wide encoding value it selected, and the need
to get either right before scanning. **QC-038 retires with them.** What survives is the table
below, which was always the real work.

### ~~The tool applies no input transform ahead of a grade file~~ Superseded 2026-09-18

*Superseded: the tool applies the input transform into ACEScct ahead of the CDL on every plate,
and the bill this section lists as deleted is back, which is why the input transform table is
load bearing everywhere and QC-046 and QC-047 are errors on every plate. Kept as history.*

**Answered 2026-09-12.** The colorist builds each shot's grade file starting from whatever that shot
is encoded in, camera log or DaVinci Wide Gamut alike. **So the tool converts nothing before the
grade.** It decodes the source to float and applies the grade file, and the grade file is the entire transform
from what arrived to linear ACEScg.

This is OQ-37, asked and answered, and what it buys is worth listing because an earlier version
of this section spent a page on the bill it deletes:

- **A plate does not depend on the mapping table being right.** The tool does not turn "S-Log3"
  into a color space in order to render one, so a wrong table entry cannot reach a plate. **The
  table is still built**, because the aux still uses it and because a row with no grade file uses it.
- **The tool and Resolve cannot disagree about what a camera log is**, because only one of them
  converts. That was the invisible failure and it is gone rather than mitigated.
- **A camera nobody has mapped still delivers its plates.** A fourth camera arrives, the
  colorist grades from its log, and the tool applies the result. Its aux stills still need a
  table row, so "more may be added" is a row rather than a code change.
- **ACEScct leaves the chain entirely**, and with it the one stage that existed only to get from
  the source to where the grade began.

**On a plate the source encoding is therefore provenance, not a transform.** It goes in the EXR
header so a delivered frame says what it was made from, it is what QC-018 compares the
container's own tags against, and it is what QC-021 checks the delivery format against. A wrong
one is a header that lies, which is worth catching and is not a wrong picture.

### The input transform is a table, keyed on the metadata

*Superseded 2026-09-28: there is no table. The AMF names an ACES transform ID and the pinned
config lists the IDs it implements (`interchange: amf_transform_ids`), so the config's own answer
is used and `color.INPUT_TRANSFORMS` is gone. The rules below (never a near match, one entry or an
error) are what the config's lookup gives by construction. Kept as history.*

**Required 2026-09-12.** The tool carries **multiple input transforms and picks one per shot
from what the clip's metadata says**, rather than one transform named in Settings. That is the
whole of OQ-34 and it is now a build requirement rather than a question: a table from the
string a shooter wrote to one OpenColorIO color space, extensible as cameras are added, and
**refusing anything it cannot resolve to exactly one entry** rather than reaching for the
nearest.

Three rules on that table, and none of them are style:

- **It is a table, not a search.** No prefix matching, no fuzzy matching, no "contains". A name
  that is not an entry is an error (QC-047). The failure this prevents is a near miss, which
  produces a plausible looking wrong image that nothing downstream notices.
- **An entry names a curve and a gamut together**, because a curve alone does not identify a
  color space: "S-Log3" matches four entries in the pinned config. The table's keys are
  therefore whatever the shooters are actually told to write (OQ-44), and the safest instruction
  is the Resolve input transform name verbatim.
- **Adding a camera is adding a row.** "More may be added" is the reason this is a table at all,
  and a new camera must not need a code path.

**Built 2026-09-12 as `color.INPUT_TRANSFORMS` and `color.resolve_encoding`** (M4.6.3). Two
things about the shape are worth knowing before adding to it. The config's own color space
names, its aliases and any casing resolve **without a row**, and what comes back is the
config's own spelling, so the table carries only the names OpenColorIO does not already know:
`c-log3`, `bm film` and `davinci wide gamut` today. And **`S-Log3` has no row on purpose**,
because it names four color spaces here; it resolves to nothing and the error names all four.
Keys are compared with their case and their spacing normalised, which is still an exact lookup:
a Resolve export and a shooter's typing differ that way far more often than they disagree about
which camera shot the clip.

### Where that transform is applied, and where it must not be

**This is the one place in the pipeline where doing the obvious thing twice produces a wrong
image**, so it is stated as a rule rather than left to a diagram.

| chain | into ACES2065-1 | looks | out to ACEScg | why (2026-09-28) |
|---|---|---|---|---|
| plate | applied, from the AMF's input transform | **the AMF's looks in order**: the Reference Gamut Compress, then each CLF | applied | every look is defined in, or takes and returns, ACES2065-1 |
| reference | applied | the same | applied | the same chain plus **the AMF's output transform** |
| **aux still** | one leg, source encoding straight to ACEScg | **never** | | delivered ungraded by design |
| an AMF with no look left to apply | one leg, the same | none | | the same pixels in one transform |

*Until 2026-09-28 this table put the CDL, or a cube in its place, between a leg into ACEScct and a
leg out of it. That is history.*

**Applying both is the failure to design against.** A grade file that begins at camera log, fed pixels
that have already been converted to a working space, produces an image that is wrong in a way
that looks like a grade decision. Nothing errors, every check passes, and the mistake is
invisible until a compositor tries to work against it. That is the same class of failure as
QC-039 and it deserves the same treatment.

**Whether the grade contains the input transform was OQ-46, and it is decided rather than
inferred** (2026-09-18): it does not. Since 2026-09-28 the AMF says so explicitly, listing the
input transform apart from its looks (with `applied="false"` on all of them in turnover097), so
the tool converts into ACES2065-1 itself on every plate. QC-048 records the chain on
every row so a delivery can still be audited afterwards.

### The aux still is why the table is load bearing even so

**An aux still is delivered ungraded** (see below) and never gets the shot's grade file, so it is the
**one picture the tool transforms on its own authority**, whatever the grade file contains. That alone
is enough to require the table, which is why the requirement stands independently of OQ-46.

It is also the sharpest place to be wrong. The aux names are `colorChart`, `mirrorBall`,
`greyBall` and `sizeRef`, and every one of them exists so a compositor can match against a
known quantity. **A mis-converted color chart still looks exactly like a chart**, and the
artist matching against it has no way to tell. So an unresolvable encoding blocks that
deliverable (QC-047) rather than converting it approximately.

Two consequences worth being explicit about:

- **Every plate needs its encoding resolved to render**, since 2026-09-18: the looks are applied
  in ACES2065-1 (ACEScct until 2026-09-28) and the encoding is what gets the clip there. So QC-046 and QC-047 are errors on
  every row the tool transforms, plate and aux still alike, and info only on a BTS frame. This
  bullet used to say the opposite, for a grade file that started at the source encoding, and
  ended "if OQ-46 comes back the other way, they become errors everywhere". It did.
- **The aux still is the one deliverable whose color the colorist does not underwrite.**
  Everything else is the session's work and can be checked against the session's own stringout.
  Asking the session to hand the stills over already converted would delete the tool's last
  transform of its own: OQ-45, recorded and not decided.

### The three encodings expected today

*Written for a string a shooter typed. Since 2026-09-28 the AMF names a transform ID; turnover097
uses `CSC.Sony.SLog3_SGamut3Cine_to_ACES.a2.v1`, which the config resolves to `S-Log3
S-Gamut3.Cine`. The table below is what the config carries, and is still true of it.*

The shooters named on 2026-09-12 are **S-Log3, C-Log3 and BM Film**, and **more may be added**.
Since 2026-09-18 this table matters for **every plate**, because the tool converts from the
source encoding into ACEScct ahead of the CDL. All three exist in the pinned config:

| written as | the color space in the pinned config | the catch |
|---|---|---|
| S-Log3 | `S-Log3 S-Gamut3.Cine`, `S-Log3 S-Gamut3`, or either Venice variant | **four candidates.** The curve name alone does not choose one, so the gamut has to be written too |
| C-Log3 | `CanonLog3 CinemaGamut D55` | the only C-Log3 the config carries. A Canon shot in BT.2020 gamut rather than Cinema Gamut has no color space here |
| BM Film | `BMDFilm WideGamut Gen5` | **Gen 5 only.** Gen 4 and the older "Blackmagic Design Film" are absent |

Each of the three was built through `color.input_transform` against the pin on 2026-09-12 and
each produced a processor, so this is checked rather than assumed. **What is not checked is
that the string a shooter types lands on the right row of that table**, and that is what is
left of OQ-34.

"more may be added" is why the mapping is a table rather than three branches, and why an
unrecognised name blocks an aux still rather than converting it approximately: a fourth camera
turning up should stop that one deliverable, not convert a color chart through whatever the
last camera used. Since 2026-09-18 a plate on that same row **does not render either**, for the
same reason.

**The source encoding is recorded on every deliverable**, and since 2026-09-18 it names the
transform the tool applied on a plate as well as on a still. A plate that does not say what it
was made from cannot be checked against the session that made it. `proingest/source_encoding` names it and `proingest/source_encoding_origin` says which
carrier it was read from, which since 2026-09-28 is always `AMF`.

### The chain

One decode, one transform stack, then a branch at the point where the two deliverables stop
wanting the same thing. Redrawn 2026-09-28 for the AMF:

```
camera native or debayered log, encoding named by the clip's AMF (one file per clip)
        |
        |  decode to float RGB, color tags overridden, range confirmed
        |
     source encoding -> ACES2065-1       (tool: color.to_aces, the AMF's input transform)
        |
     the AMF's looks, in order           (session: color.look_transform for the Reference
        |                                 Gamut Compress, color.clf_transform per CLF node)
        |
     ACES2065-1 -> linear ACEScg         (tool: color.to_plate)
        |
   +----+--------------------------------------------+
   |                                                  |
 PLATE branch                                     VIEW branch
   |                                                  |
 (linear ACEScg)                                  (linear ACEScg)
   |                                                  |
 the AMF's output transform (2026-11-06)          the AMF's output transform
   |                                              (color.output_transform(display, view))
 EXR: display referred, Rec.709, graded           ... looks and output transform
                                                      collapsed into one 3D LUT
                                                      |
                                                  ffmpeg lut3d, tetrahedral, resize bounded
                                                      |
                                                  mp4: the AMF's display (turnover097:
                                                  Gamma 2.2 Rec.709)

the AUX STILL branch, and the only one with a transform of its own:

 aux still -> source encoding -> linear ACEScg    (color.input_transform; never a look)
```

`ShotColor.plate_transforms` builds the plate branch and `ShotColor.view_transforms` is the same
list plus the output transform, so the two branches cannot disagree about anything up to linear
ACEScg. Until 2026-09-28 this diagram converted into ACEScct, applied the CDL there, came back
out, and viewed every reference on a fixed `sRGB - Display`.

**Every transform is a single OCIO `GroupTransform`, interpolated tetrahedrally.** Not a
sequence of separate applications, and not trilinear. Tetrahedral is stated here because the
default in several tools is trilinear, it is visibly worse on saturated color, and it is a
one word difference that nobody notices being wrong.

Three properties carry over from the previous policy unchanged, because the reasoning behind
them did not depend on where the grade came from.

**The plate branch is unbounded and no scene linear pixel goes through swscale.** Scene linear
values run past 1.0 and swscale clamps float to 0..1, so `core/resize.py` exists for the HD
downscale of a source that is already scene linear, which is an EXR sequence. A log source is
bounded, so its downscale happens in the ffmpeg decode, **before** the transform rather than
after it as the diagram draws it: the property that matters survives either way, and the
difference between resampling in log and resampling in linear is OQ-43.

**The view branch stays bounded everywhere ffmpeg can see it.** Corrected twice on 2026-09-12.
It used to say everything before the output transform happens in ACEScct, which stopped being
true when the grade file became the thing applied and stopped being true a second time when ACEScct
left the chain altogether. What the property actually rests on is the LUT's own ends, which is
why it survived both corrections unharmed. ffmpeg reads the log source, bounded 0..1, applies one cube and gets the display encoding
(the AMF's since 2026-09-28), bounded again; the unbounded stretch in between is inside the cube, where OCIO handles it and
swscale never sees it. swscale clamps float to 0..1, and that is what would otherwise cost the
reference its single pass.

**The whole view branch collapses into one 3D LUT per shot**, generated in core by
`color.view_lut`: source log in, the AMF's display out, with the looks and the
AMF's output transform inside it. **This is how an OCIO
transform gets into ffmpeg**, which has no OCIO filter and does have `lut3d`, and it is what
keeps the reference a single fast pass with no frames pulled through Python.

An earlier version of this section justified the LUT differently, as one definition shared by
the encoder and the on-screen viewers so the two could not drift. **The viewers are gone**
(PRD FR-16), so the LUT now has exactly one consumer and that argument no longer applies. It is
recorded because the argument was a good one and will be tempting again if a viewer ever
returns in v02: the cube is the thing to hand it.

A 3D LUT is accurate here because its input domain is log, which is where LUTs are meant to be
authored, and its output is display referred and therefore bounded. **The plate branch cannot
use one**, because scene linear output is unbounded; that path applies the GroupTransform to
float pixels directly.

**The grade sits between the tool's two legs and nowhere else.** Since 2026-09-28 the legs are
into and out of ACES2065-1, and between them are the AMF's looks in the AMF's order, because
Resolve's CLFs take ACES2065-1 in and give it back. Applying a CLF in a different space, or
applying one twice, is a plausible looking wrong image rather than an error, which is why
`ShotColor.plate_transforms` builds the whole chain and a caller cannot assemble half of one.
From 2026-09-18 the slot held the CDL, applied in ACEScct; QC-039, which probed a cube there,
stays retired.

**The one-leg conversion from the source encoding straight to ACEScg still exists in
`core/color.py`** (`input_transform`), for the two chains with no look in them: an aux still,
which must never have one, and a clip whose AMF leaves no look to apply.

### The plate is graded, and what that costs

The morning's policy delivered an ungraded plate and carried the CDL in the header. The
argument for it was that a grade baked into a plate can clip highlights the comp needs, and
that work done against a graded plate stops matching the moment the grade moves in the DI.

**The second half of that argument no longer applies**, because this workflow finishes the DI
before the turnover is ingested. There is no later grade for the plate to stop matching. The
first half still applies, and it becomes a requirement on the grade file rather than a reason to
refuse:

**The grade file must end in scene linear ACEScg and must contain no display rendering.** A grade file whose
chain includes an ACES output transform, a film emulation, or any tone curve that lands in a
display range produces a file that is display referred and says it is linear. That file grades
and comps wrong, and it looks completely normal until someone tries to work on it. The tool
probes for it and raises QC-039, because the alternative is trusting a filename.

*QC-039 was retired on 2026-09-21 and stays retired. Since 2026-09-28 the grade files are
Resolve's CLFs, which take ACES2065-1 in and give it back, and the tool converts to ACEScg after
them; nothing probes a CLF for a display rendering inside it.*

Within that constraint a grade authored in a log working space and landing in linear keeps its
float headroom. Values above 1.0 survive it.

### The one picture the grade is never applied to

*Since 2026-12-01 this holds only for an ungraded still: a still Ben graded is delivered like a
plate (user: "If the stills have been graded, yes"; the dated section at the top).*

**An aux still is delivered ungraded.** The aux names are `colorChart`, `mirrorBall`, `greyBall`
and `sizeRef`, and every one of them is a reference a comp matches lighting or color against. A
creative grade applied to a color chart destroys the only thing the chart is delivered for, and
it does it invisibly: the chart still looks like a chart. So an aux still gets the input
transform and lands in linear ACEScg like every other EXR the tool writes, and never the shot's
grade file. It is the single exception to "the tool applies the grade file to everything it writes", and it is
enforced in `planner._aux_plan` rather than left to the renderer.

### EXR metadata

The header carries provenance, because a graded plate is only auditable if the file says what
was done to it.

- `chromaticities` states **Rec.709** primaries on a plate since 2026-11-06, and **AP1** on a
  reference still. On a display other than Rec.709 or sRGB it is left out rather than guessed.
- `proingest/colorspace` states the AMF's display on a plate, with `proingest/view` beside it,
  and `ACEScg` on a reference still. The stringout reads it to tell a plate from before
  2026-11-06, which says `ACEScg`.
- `proingest/gamma` is `2.35` on a frame raised from the display's gamma 2.2 after the output
  transform: a graded clip's, since 2026-12-01. Absent on every other frame.
- `proingest/source_encoding` names the color space the source was read as: the config color
  space the clip's AMF input transform resolved to (2026-09-28), the leg the tool applied into
  ACES2065-1, on a plate as on an aux still. It is what the plate was made from, so the file can
  be checked against the session that made it.
- `proingest/source_encoding_origin` says which carrier named it, and since 2026-09-28 that is
  always `AMF`. It is written **only beside an encoding**, so the header never states a source
  for a name it does not carry: a clip whose AMF named no input transform (QC-046) leaves both
  out. Until 2026-09-28 the values were `clip metadata` or `container tag` (OQ-44).
- `proingest/amf` names the AMF the color came from, by file name (2026-09-28). Plates only: an
  aux still carries the encoding and nothing about a grade.
- `proingest/looks` lists the looks applied, **in the AMF's order**, joined with `; `: a config
  look by its name (`ACES 1.3 Reference Gamut Compression`), a CLF by its file name. **Absent**
  on a plate rendered through its input transform alone. With the source encoding it is the
  whole chain, and a human compares it against the AMF.
- **Gone 2026-09-28**: the seven `proingest/cdl_*` attributes (`cdl_slope`, `cdl_offset`,
  `cdl_power`, `cdl_saturation`, `cdl_asc_sop`, `cdl_asc_sat`, `cdl_note`), which from
  2026-09-18 recorded the CDL that was applied in ACEScct. `proingest/clf` and
  `proingest/clf_hash`, for a cube in the CDL's place, went on 2026-09-21. The AMF's md5 of each
  CLF is checked at scan (QC-076) and is not written to the header.
- **The frame's own number as timecode**, in the standard `timeCode` attribute: frame 1001 is `00:00:41:17` at 24 (user, 2026-09-25). **The camera's timecode stays behind**: it is read to match Ben's EDL and reported in the QC log, and no deliverable carries it. The reference mp4 starts at the same `00:00:41:17`. **Not yet written:**
  `proingest/tool_version`, the shot ID and the frame range, from the proposal's header list.
  They are spec rather than code until something asks for them.

### OpenColorIO

Transforms come from **OpenColorIO**, not from hand written curves and matrices.
`Config.CreateFromBuiltinConfig(...)` carries the ACES transforms inside the wheel, so **no
config files ship**. The macOS arm64 wheel is 5.7 MB, which is nothing against the 300 MB
budget in PRD section 8, and a Windows wheel exists for v02. Since 2026-09-28
`ColorSpaceTransform` supplies the two legs around the looks and the aux still's one,
`LookTransform` is a config look (the Reference Gamut Compress) applied in ACES2065-1,
`FileTransform` loads each CLF as it is, tetrahedrally, and `DisplayViewTransform` is the AMF's
output transform. OCIO 2.5 reads Resolve's `.clf`. `CDLTransform` is no longer used.

The session is ACES 2.0, so the config is pinned to an ACES 2.0 built-in config rather than
tracking `studio-config-latest`. Matching the color session matters more than being current,
and a dependency bump must not change what the references look like. OQ-29.

The pin is **`studio-config-v4.0.0_aces-v2.0_ocio-v2.5`** (from 2026-09-25, when the user found the
session on ACES 2.0; it was `studio-config-v2.2.0_aces-v1.3_ocio-v2.4`), and it lives in
`core/color.BUILTIN_CONFIG` where nothing else restates it. The studio config rather than the
cg one for two reasons: it carries the camera vendor log encodings, which is what OQ-39 may
yet name, and it carries the full set of view transforms the viewing LUT is baked from. The move
from 1.3 left the plate branch bit for bit the same (measured on frame 30 of `C0148.MP4`); only
the view changed. **Since 2026-09-28 the output transform is the clip's AMF's**, resolved
through the config (`amf.display_view_for`): the display whose color space lists the output ID
and the view on it built from the view transform that lists it. Turnover097's is **`ACES 2.0 -
SDR 100 nits (Rec.709)` on `Gamma 2.2 Rec.709 - Display`**. One the config lacks is QC-079.
Until then it was fixed in `color.VIEW` on `sRGB - Display`, on the user's belief rather than
read off Ben's project (OQ-29); the AMF is that reading.

**The stringout's pictures are baked (2026-10-08).** The stringout cuts each event from the
delivered HD EXR seen through its clip's output transform. Evaluated exactly, ACES 2.0's output
transform cost 838 ms an HD frame on CPU, 98% of a stringout's time. The chain is now baked into
one 65 point 3D LUT sampled in ACEScct (`color.baked_processor`), as the references are baked
into a cube in their log encoding, and applied by OCIO at about 27 ms a frame. Measured on
turnover135's plates against the exact chain: 0.06/255 on average, 1.4/255 at worst; greys from
black to linear 50 stay under 1/255. The worst case is a very bright, very saturated green, about
9/255, where ACES 2.0's gamut compression bends sharply. The plates and every delivered EXR are
untouched: they never see the view. Baked LUTs are built on a second copy of the config with
OCIO's processor cache off, because the cache handed a second in-memory LUT the first one's
processor.

### The EXR writer stays as it is

The proposal writes EXRs via OpenImageIO. **This keeps the `OpenEXR` Python bindings**, which
is what `core/exr.py` already uses and what CLAUDE.md's ground rules pin. Nothing in the
proposal's header list needs OIIO: the bindings write arbitrary named attributes, AP1
chromaticities, DWAA and timecode already, with 45 tests behind them. OIIO would be a second
large dependency inside a 300 MB installer budget in exchange for no capability. Compression
stays **DWAA at level 45** per section 3; PIZ is a defensible option for a graded final plate
and is recorded as OQ-36 rather than built.

## 2. Source formats accepted

The studio sets the delivery spec and the shooters work to it, so this is a specification
rather than a survey of what might turn up. **The container is fixed; the encoding is per clip
and its AMF says which** (section 1). A turnover may carry several encodings, including a
mix of camera logs and a house wide gamut, and nothing has to be told which in advance.

**Expected**, and what every QC rule is written around:

- **Whatever the camera recorded**, in the log encoding its AMF names, one file per timeline
  clip, with handles both sides, copied with trim and **not recompressed**. Where the camera
  system records RAW, a debayered basic file type with no colors baked in.
- **RAW never arrives.** ffmpeg decodes no RAW format - BRAW, REDCODE, ARRIRAW, X-OCN, Cinema RAW
  Light, ProRes RAW - so a RAW file in a turnover is refused rather than mis-rendered.
- **8 bit and 4:2:0 are a warning** (user, 2026-09-28). They were allowed with a warning from
  2026-09-19, made must-fix on 2026-09-25, and are a warning again: QC-020 reports them and the
  run goes ahead. QC-021 stays rebased on what really arrives rather than on a ProRes 4444 intermediate
  that is never made.

4:4:4 matters more on a log source than it would on a display referred one. Subsampled chroma
in a log signal is stretched when the signal is linearised, and it shows on saturated edges.

**Accepted with a warning**, because it decodes correctly and delivers usable work:

- ProRes 422 HQ or any 4:2:2 10 bit variant carrying the same encoding. QC-021, for the chroma
  reason above.
- An EXR sequence already in ACEScg or ACES2065-1. Nothing is wrong with it; it simply is not
  what the shooters are asked to deliver, so it is flagged as an unexpected delivery rather
  than a defect.

- 8 bit anything, and any 4:2:0 source. QC-020. Neither carries a log signal well: it bands
  when it is linearised. It is reported, not refused.

**The tool does not read the color space off the container, it overrides it.** No standard
transfer tag names any camera log or wide gamut log encoding, and a container that does carry tags is as
likely to carry the wrong ones. **The authority is the clip's AMF** (its metadata until
2026-09-28), and the decode is forced to match what it names.
The distinction worth keeping is between a *color tag*, which a container writes because it
must write something, and a *named metadata field a shooter filled in deliberately*: the tool
overrides the first and trusts the second. QC-018 fires when the file's own tags contradict the
encoding in use, which is information rather than a veto. **Range is confirmed rather than assumed**: a log signal
carried as YCbCr and decoded at the wrong range gives crushed blacks and clipped whites that
look very nearly right.

## 3. Output formats

| output | spec |
|---|---|
| raw EXR | OpenEXR 2 scanline, DWAA compression level 45, half float RGB (alpha dropped unless source has real alpha, then RGBA), data window = display window, frame numbers start 1001 (OQ-35). **Display referred through the AMF's output transform, Rec.709 chromaticities, graded with the looks of the clip's AMF** (2026-11-06), with the source encoding, the AMF's file name and the looks applied carried in the header (section 1) |
| ref mp4 4k | 3840x2160, H.264 High, yuv420p, CRF 18 (x264 `-preset slow`, always software: there is no hardware encoding setting, see below), keyint 24, `-movflags +faststart`, AAC 192k if audio associated. **Only a plate's reference carries sound** (2026-09-23): a cp or el is delivered silent even when its own file has a track |
| ref mp4 HD | same, 1920x1080 |
| audio | PCM 16 bit, same sample rate and channel count, no resampling. Cut to the delivered range and sped up with the picture (1.001 for a 24000/1001 source, D2 of `docs/REVIEW_2026-09-23.md`), padded with silence where the range runs past the recorded sound. Only a row with no range is delivered as-is: a wav source byte for byte, audio in a container extracted whole. QC-044 if the source was not 16 bit |
| HDRI | **not delivered by the tool** since 2026-10-30 (Ben delivers the EXR by hand); its pre-render is delivered as an mp4 and shown on the stringout, graded (QC-080, QC-083) |
| BTS stills, camData | **not delivered by the tool** (2026-09-22) |
| lens grid | not written in v01; moved and renamed by hand (OQ-20) |

**Two of those numbers are editable as of M5.12** and only two: the EXR compression level and
the reference's CRF, in Settings' Output section (`UI_SPEC.md` section 9). The page opens on
the values above, reads them from `core/exr.py` and `core/ffmpeg.py` rather than carrying a
second copy, and says what the spec is beside each field. They are settings because the tool
must not hardcode a delivery cost a slow line or a picky vendor can force a change to;
**they remain what this document pins**, so a turnover delivered at anything else is a
decision somebody made rather than a default that drifted. Everything else in the table -
the preset, the codec, the pixel format, the keyint, the chromaticities, half float - is not
editable and is not meant to be.

### Hardware encoding on macOS

NVENC was the Windows hardware encoder and **does not exist on macOS**. The macOS equivalent is
`h264_videotoolbox`, which the bundled build carries (PROVENANCE.md).

- **Every reference is software x264 at CRF 18** (`ffmpeg._x264`). It is deterministic, it is
  what this spec pins, and it is what every QC threshold was written against. **Hardware
  encoding is not built**: there is no Settings toggle and nothing calls `h264_videotoolbox`
  (review, 2026-11-08; nobody has asked for it). The rest of this section is what building it
  would have to respect, should it ever be asked for.
- VideoToolbox has no CRF. On Apple Silicon it takes a constant-quality `-q:v` on a 1 to 100
  scale where higher is better, which is **not** convertible to a CRF number by any published
  formula. `-q:v 65` is the starting point, not a specification.
- **That number is uncalibrated and must not be trusted until it is measured** on the target
  Mac against x264 CRF 18 on a real plate. Until then Settings should describe it as an
  approximation. OQ-23.
- Detection is a trial encode of a few frames, not a string match on `-encoders`. A codec
  compiled into the binary can still fail to open a session on the actual hardware, and the
  reference deliverables are not the place to discover that.

## 4. Resolution rules

- 4k deliverables are exactly 3840x2160. HD deliverables are exactly 1920x1080.
- Source must be 3840x2160 for a normal plate. Anything else: QC-023 error, row blocked, unless the user enables "allow non-4k source" in Settings, in which case the tool letterboxes/pillarboxes into 3840x2160 with black. No cropping ever. The picture is resized to the largest even size of its own shape inside the target and centred on an even pixel (`resize.fit_inside`, `resize.letterbox_offset`). In an EXR the bars are added after the color chain, so they are linear zero rather than a log code value pushed through it; in a reference they are added after the conversion to 4:2:0. Non-square pixels are not handled: `MediaInfo` does not carry the sample aspect ratio, and no source so far has one.
- HD is produced by Lanczos downscale (`scale=1920:1080:flags=lanczos`), no sharpening. It is a second decode of the source, not a second output of the 4k one. Section 7 says why.
- Aspect other than 16:9 is QC-023 as above.

## 5. Frame rate and timecode

- **Project fps is 24 and the tool asserts it** (user, 2026-09-21). An EDL states no frame rate - CMX 3600 has no field for one and otio's reader takes the rate as an argument - and the `.drt` that could have stated one is not read. So the rate is a setting defaulting to 24 rather than a fact read from a file, and QC-025 is retired with the timeline file it checked.
- Shooters set every clip to the project rate in Resolve before export, so **the timeline rate is authoritative**. It is what the media is actually played at and what all frame math and timecode conversion use.
- A clip's media may still carry a rate of its own: an EXR sequence states one in its `framesPerSecond` header, a container in its stream. After a conform that value can be stale camera metadata. It is recorded as `MediaInfo.stated_rate` and compared against the project rate for QC-026, but nothing computes with it. Computing with a stale rate would misread the source timecode and block every row.
- A frame count is a property of the file, so it is always counted at the file's own rate, never at the timeline's. A 30 fps container conformed to 24 still holds the frames it holds.
- QC-026 therefore fires when the media states a rate and that rate differs from the project rate. Media that states no rate, such as a DPX sequence, cannot disagree. No retiming is ever performed. See OQ-19 on severity.
- Timecode is non-drop only. The `FCM:` line is not read; an event with drop-frame (`;`) timecode makes the EDL unreadable, QC-002, since a 24 fps project cannot carry it.
- Source TC = media start timecode from the container or EXR header plus frame offset. If the media has no timecode, source TC is displayed as frames only and QC-028 warning is raised. **Source TC is an input only** (2026-09-25): it matches EDL events to clips and is reported in the QC log. Every deliverable's timecode is its own frame number, from 1001.

## 6. Frame math

Definitions, all integers:

- `src_start`: first frame index of the media (0 for containers, first sequence number for sequences)
- `src_len`: total frames in media
- `in`, `out`: inclusive source frame indices chosen for the deliverable
- `duration = out - in + 1`
- `max_available_out = src_start + src_len - 1`

Output frame numbering: output frame `1001 + k` corresponds to source frame `in + k` for `k` in `[0, duration)`.

Editing:
- Absolute frame typed into In/Out is a source frame index.
- Timecode typed is converted with the source start TC (or record start TC when the toggle is on record).
- Relative offset `+n`/`-n` adds to the current value.
- Constraints enforced live: `src_start <= in <= out <= max_available_out`. Violations show max available and color the row (QC-031, QC-032) but the value is kept so the editor sees what they typed.

## 7. EXR writing pipeline

```
ffmpeg -i <src> -f rawvideo -pix_fmt gbrpf32le - | numpy frames
    -> OCIO GroupTransform (input -> ACES2065-1 -> the AMF's looks -> ACEScg -> the AMF's display; or the source-to-ACEScg leg for an aux still), tetrahedral
    -> float16 -> OpenEXR (DWAA, level 45)
```

- **The color stage is in numpy, between the decode and the write**, and it is the whole of
  what section 1 calls the plate branch. It is applied to unbounded float **after** the HD
  downscale, on every path: a container is scaled by ffmpeg in the decode, a log picture
  that is bounded, and an EXR's frames by `core/resize.py` in linear, unclamped. Section 1
  says why that order is safe (OQ-43).

- One ffmpeg decode per resolution (4k pass writes 4k EXRs; HD pass adds the Lanczos scale filter). Two passes are simpler than a filtergraph split and cost one extra decode, acceptable at this scale.
- **The frame range is a frame seek, never a time seek.** A container seeks with the `trim` filter, `trim=start_frame=<in>:end_frame=<out+1>`, whose end is exclusive; it counts frames after the decoder has put them back in display order, so a long GOP source lands exactly. A sequence seeks with `-start_number <in>`, which never opens the frames before the range. `-ss` takes a float number of seconds and would land on the wrong frame at 23.976.
- `gbrpf32le` is planar and stores G, then B, then R, so RGB is planes 2, 0 and 1. It carries no alpha, which is OQ-21: the EXR source path preserves a source alpha and the container path cannot yet, because nothing records whether a container has a real one.
- EXR source sequences skip ffmpeg and are read with OpenEXR directly, then downscaled by `core/resize.py`, an antialiased Lanczos-3 in numpy. They have to: ffmpeg's `scale` accepts a float pixel format but **clamps the values to 0-1**, so routing a scene linear EXR through it would flatten every highlight above 1.0 to white without a word. The container path is unaffected because every container format section 2 accepts is integer and already bounded. That is the same filter the container path gets from `flags=lanczos`, so the two paths do not disagree: on a hard edge they are identical, and on smooth content they are within one 8 bit level. OQ-7, resolved.
- **A source EXR is read as its display window**, the size ffprobe reports and every job is sized from. A CG render that stores only a bounding box of its data (a data window smaller than the display window, offset inside it) has the box placed where it belongs, zero around it, and anything outside the display window cut off (`exr.read_pixels`; review, 2026-11-08). Read as the data window alone, it was stretched across the whole frame.
- **DWAA is lossy.** At level 45 a written frame comes back about a tenth of a percent off the value that went in, proportionally, at every brightness. The plate carries a color transform by design (section 1), so a delivered frame was never going to equal its source; DWAA means it does not even equal the float that was handed to the writer. QC therefore never compares a rendered frame to its source by equality.
- The encoder is deterministic: the same pixels and header produce the same bytes, which is what makes the QC-106 per-frame hash meaningful across a re-render.
- `framesPerSecond` is **not** written on output. The OpenEXR Python bindings cannot write a `Rational` attribute, and writing an int or a string under that name would be the wrong attribute type for any reader expecting a rate. Delivered frames carry a per-frame `timeCode` instead, which the bindings do write correctly.
- Checksum (xxhash64) of each written frame is recorded in the batch and the QC log.
- The writer does not read each frame back. QC-103 opens every frame of the finished sequence anyway, and the sequence is not renamed off its `.part` name until that passes, so a second read at write time would double the IO to learn nothing new.
