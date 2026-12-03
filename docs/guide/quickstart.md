# Quickstart

One turnover, from opening ProIngest to the delivered files. Shortcuts are written the way the
Mac draws them: **⌘R** is the Command key and R. The reference section has the details.

## Before you start

The turnover folder needs:

- the media
- your **`.edl`** from Resolve, which gives each shot its In and Out
- your **metadata `.csv`**, which gives each clip its shot code and shot type
- **one `.amf` per clip** with the `.clf` files it names, which carry the grade

The EDL and the CSV are required. A clip with no AMF is delivered ungraded (QC-009).

You also need a folder to deliver into.

## The seven steps

![The window before a batch is open](img/empty-state.png)

**1. Add the turnover.** Press **New batch** and pick the turnover folder. The scan starts by
itself and the shots appear as they are found. Add more turnovers with **Add Turnover**, or
drag their folders onto the window.

**2. Read the list.**

![The shot list](img/shot-list.png)

One row per shot, grouped by turnover. The dot is the shot's state: gray is ready, amber is a
warning, red is held back. Hover a row to see why. The last line under each turnover is its
stringout. **⌘I** shows everything known about the selected shot.

**3. See what needs fixing.** The **Issues** tab lists every problem. Double-click one to jump
to its shot.

![The Issues tab](img/issues-dock.png)

Click **Fix-it report**, just above the tabs, for the same list in plain words: a page in your
browser saying what to change in Resolve or in the folder, one item per cause.

**CSV View** shows every clip your CSV and EDL name, with its AMF and CLF. Anything missing is
in red.

![The CSV View tab](img/csv-view.png)

**4. Fix it and re-scan.** Export the corrected file from Resolve into the turnover folder and
press **Scan**. Your trims, skips and notes are kept.

**5. Adjust shots, if you need to.** Shot, In, Out and Notes are yours to edit: click and type.
In and Out take a frame number, a timecode, or `+12` and `-8`. **⌘T** switches between frames,
source timecode and record timecode. **⌘K** skips a shot. Everything saves itself; **⌘S** names
the batch the first time.

**6. Set the delivery folder.** Click **Set delivery root...** in the bar above the list. It is
amber until you do, and the batch remembers it.

**7. Run.** Press **⌘R**.

![A run in progress](img/run-in-progress.png)

The bar above the list is the whole batch, each row fills its own bar, and the status bar shows
the time left. **⌘.** stops; what has finished is kept. When it ends, a banner links to the
reports folder.

## What you get

Under the delivery folder, one `<show>/<shot>/` folder per shot:

| | |
|---|---|
| plates | 4K and HD EXR sequences, graded, frames numbered from 1001 |
| references | 4K and HD H.264 mp4s, with the shot's audio |
| audio | the wav, cut to the delivered range |
| plate metadata | `<shot>_metadata_v01.csv`, a row per plate with its metadata from Resolve, for the plate tracker. A value nobody filled in is left empty |
| reference stills | one 4K EXR each for the color chart, gray ball, mirror ball and size reference, graded like the plates if you graded them |

And in `<show>/_reports/`: the **QC log** and the **shot tracker** spreadsheets, a **stringout**
mp4 per turnover, and the Fix-it report when you make one.

## When something goes wrong

- **A grayed button** says why when you hover it.
- **A red shot** is held back until it is fixed: the Fix-it report says what to change. Fix it,
  re-scan, and Run again. Every other shot renders without waiting for it.
- **A failed render** is named in the Issues tab. Fix the cause, right-click the shot,
  **Re-scan**, and Run again.
- **Run will not start** only when the delivery folder cannot be written to (QC-062).
- **To ask for help**, choose **Save Logs as CSV...** from the File menu and send the file.
