# The window, part by part

Read the part you need. Shortcuts are written the way the Mac draws them: **⌘R** is the
Command key and R.

## The layout

![The shot list](img/shot-list.png)

- **The toolbar** along the top.
- **The batch bar** under it: the batch name, the delivery folder, the Frames and timecode
  buttons, and the search box.
- **The shot list** in the middle.
- **The metadata pane** on the right. **⌘I** shows and hides it.
- **Fix-it report**, a link above the tabs.
- **The tabs** along the bottom: Issues, Log, Deliverables and CSV View.

## The toolbar

Hover a button for the same sentence. A grayed button says why it is grayed.

| button | what it does |
|---|---|
| **New** | Starts an empty batch, offering to save the one on screen first. |
| **Open...** | Opens a saved .pibatch file in place of what is on screen. |
| **Save** | Writes the batch to its .pibatch file, asking where the first time. |
| **Add Turnover** | Adds a turnover folder and scans it straight away. |
| **Scan** | Re-scans every turnover, keeping trims, skips and notes by File Name. |
| **Run** | Renders every shot that is not skipped, then writes both spreadsheets. |
| **Stop** | Stops the run. What is in flight finishes; nothing further starts. |
| **Export** | Writes the QC log and the shot tracker without rendering. |
| **Settings** | Opens the settings page: thresholds, naming, color and logging. |

While a scan or a run is going, the batch is locked: nothing can be edited until it ends.

## The shot list

One row per shot, grouped under a heading for each turnover. **Space** on a heading collapses
it. **⌘F** jumps to the search box, which narrows the list to matching shot codes.

The columns you can edit are **Shot**, **In**, **Out** and **Notes**. The rest are read from the
media: Elem (the element, such as `pl01` or `cp01`), Source, Res, FPS, Dur, Max (the length
available, handles included), Audio, Ver and Progress. The dot, Shot and Elem stay in place
when you scroll sideways.

### The dot

| dot | means |
|---|---|
| gray | ready, not delivered yet |
| amber | a warning; it still renders |
| red | held back until it is fixed and re-scanned, or its render failed. A shot over the EXR length limit (QC-089) is red too, and still renders |
| hollow | skipped |
| blue | rendering |
| green | delivered |

Hover a row for the reasons. Click the dot to jump to its lines in the Issues tab.

### The stringout line

The last line under each turnover is its stringout: an mp4 of the whole cut, made by every Run
and filed in `_reports`. Right-click it, or the heading, and choose **Build Stringout** to make
one now.

### Right-click

| on | you get |
|---|---|
| a shot | **Re-scan**, which reads its files again and renders it at the next Run, and **Skip Shot** |
| a turnover heading | **Re-scan**, **Skip Turnover**, **Build Stringout**, and **New Folder Location...** for a folder that has moved |

**Cancel Re-run** appears on a shot marked by Re-scan, and puts it back as the last run left it.

## Editing a shot

Click a cell and type. **Tab** and **Shift+Tab** move between the four editable cells. **Enter**
keeps the change and **Escape** undoes it.

In and Out take:

| you type | it means |
|---|---|
| `1024` | that frame |
| `01:00:12:04` | that timecode |
| `+12` or `-8` | that many frames from where it is now |

A value that cannot be read turns red and changes nothing.

The **Frames**, **Source TC** and **Record TC** buttons set what In and Out show; **⌘T** cycles
them. The one not showing sits underneath in smaller text.

**⌘K** skips a shot and asks why. A skipped shot is not delivered, and the reason goes in the
QC log.

Every change saves itself. A new batch asks for a name on **⌘S** or when you close the window.

## The metadata pane

![The metadata pane](img/metadata-pane.png)

Everything known about the selected shot that has no column: codec, timecode, file sizes, color,
the turnover and the file paths. Read only. **Copy** beside a path copies it, and **Copy all**
copies the whole pane. Select several shots and anything that differs between them reads
`mixed`.

## The Issues tab

![The Issues tab](img/issues-dock.png)

Every problem found, with its shot, rule number, severity and message, and a fix where there is
one. Double-click a line to select its shot. Rule numbers never change meaning; the full list is
`docs/QC_RULES.md`.

## The Fix-it report

Click **Fix-it report** above the tabs. It writes a page into `_reports` and opens it in your
browser. For each turnover it says how many things there are to fix, then lists them: what to
change in Resolve or in the turnover folder, and every clip each one applies to. When you have
fixed them, re-scan the turnover.

## The CSV View tab

![The CSV View tab](img/csv-view.png)

Every clip your metadata CSV lists or your EDL cuts, for the turnover selected in the list, with
its shot, shot type, timeline position, AMF and CLF. A problem is in red or amber, in words
(`missing`, `cp02, twice`, `not in CSV`); hover it for what to do.

- **Refresh View** reads the folder again after you fix a file.
- **Show all columns** adds the CSV's other columns.
- The arrows and the list beside Refresh View move between turnovers.
- When your CSV or EDL has changed since the scan, a line says so with **Re-scan** beside it.

## The Log tab

![The Log tab](img/log-tab.png)

Everything ProIngest did, including every ffmpeg command in full. Filter it by level, by text, or
to the selected shot. **⌘C** copies the selected lines.

**Save Logs as CSV...**, at the right of the filter bar and in the File menu, writes every log to
one file. When something goes wrong, that is the file to send.

## The Deliverables tab

The files the selected shots deliver: name, kind, resolution, version, status, size and path.
Double-click a line to open its folder.

## The run

![A run in progress](img/run-in-progress.png)

**⌘R** asks for the delivery folder if there is none, then renders several files at once.

- **The bar above the list** is the whole batch, and the line under it names what is happening.
- **Each row's Progress** is that shot's files, as `3/5`.
- **The status bar** shows the percentage, frames per second and the time left.

**⌘.** stops. Files already rendering finish, which can take a minute; nothing new starts.

Each file is checked before it takes its final name, so a crash or a failed check never leaves a
file that looks finished. The next Run picks up where the last left off: a delivered shot is
left alone, and **Re-scan** renders it again at the next version.

## Settings

![The settings page](img/settings.png)

| section | what is in it |
|---|---|
| General | how many files render at once, and a path rewrite for media exported on another computer |
| Rules | the limits the checks use: shortest and longest shot, longest EXR shot, handles, resolution, audio sync |
| Color | read only: color comes from each clip's AMF |
| Naming | the pattern shot codes are read with |
| Output | the reference mp4's quality and the EXR compression |
| Metadata CSV | the columns of each shot's plate metadata CSV, one per line, in order |
| Advanced | how much is logged, and where the log file is |

A change to a limit re-checks the open batch at once. Each batch keeps the limits it was made
with, so changing them later does not re-judge a batch that has shipped.

## Every shortcut

| key | does |
|---|---|
| **⌘N** | new batch |
| **⌘O** | open a batch |
| **⌘S** | save the batch |
| **⌘F** | jump to the search box |
| **⌘I** | show or hide the metadata pane |
| **⌘T** | cycle Frames, Source TC, Record TC |
| **⌘K** | skip the current shot |
| **⌘R** | run |
| **⌘.** | stop |
| **⌘C** | copy the selected lines, in the Log tab |
| Tab, Shift+Tab | the next and previous editable cell |
| Enter, Escape | keep, undo |
| Space | collapse or expand a turnover heading |
| Arrows | up and down the shots |
