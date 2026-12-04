# Testing Ask on Ben's Mac (phase 0)

One session on Ben's Mac, before the real installer is built (ASSISTANT_TASKS phase 0). It
answers what only his Mac can: whether the model runs inside the app (V1, V2), what an
installer opened from Drive can see (V3 to V5), whether the app can read the model from his
Drive folder (V6), and how fast and how heavy Ask is beside Resolve (V7).

The test build is 0.5.62: ProIngest 0.5.59 plus Ask, the plate metadata CSV (OQ-120; a
`<shot>_metadata_v01.csv` in each shot folder a run delivers plates into), and the color facts
Ask reads (ASSISTANT_TASKS phase 11: what each grade does, frame 1001 of each plate described,
`inspect_frame`, the qc ingest log's Color column), so it can stay as Ben's everyday ProIngest
afterwards. Keep the 0.5.59 dmg in case.

## Before: you, about 30 minutes plus the upload

1. Push the `ask-phase0` branch; the **Ask phase 0** workflow builds the two files. Then:

   ```
   gh run list --repo shango/ProIngest --workflow "Ask phase 0" --limit 1
   gh run download <run id> --repo shango/ProIngest -D ~/Downloads/ask-test
   ```

2. Make one folder in Google Drive, **ProIngest Ask test**, and put four files in it:
   - `ProIngest-0.5.62.dmg` (from the download)
   - `ProIngest-Install-Test.pkg` (from the download)
   - `Qwen3.6-35B-A3B-4bit-38740b8.proingest-model` (20.4 GB, from `~/ProIngest-model` on the
     dev machine; SHA-256 in ASSISTANT_PLAN 5.2)
   - `DaVinci_Resolve_21_Reference_Manual.pdf` (from `~/ProIngest-manual`, or Blackmagic's site)

3. Send Ben the steps below.

## Ben's steps, about an hour, most of it waiting

**First**, in Google Drive on your Mac, make the **ProIngest Ask test** folder available
offline, and wait until it has finished downloading. One file in it is 20 GB.

**1. The test installer.** Double-click **ProIngest-Install-Test.pkg** in that folder. If macOS
stops it, take a screenshot of the message, then try System Settings, Privacy & Security, where
an **Open Anyway** button may appear; screenshot that too. Go through the installer. It installs
a small test app only; it does not touch ProIngest.

**2. The new ProIngest.** Install **ProIngest-0.5.62.dmg** the way you always do (the guide's
install page, including the Terminal line).

**3. Open ProIngest.** A strip at the bottom should say **Setting up Ask** and count up to about
20 GB. Leave it running; it takes a while. Screenshot any message macOS shows about folders or
Google Drive. When it says **Ask is ready, in the Details panel**, there is an **Ask** tab in
the Details panel, after Issues, Log, Deliverables and CSV View.

If nothing happens: **ProIngest** menu, **Settings**, the **Ask** page, **Install Model...**,
and pick the model file in the **ProIngest Ask test** folder.

**4. Try it.** In the Ask tab, ask "What does ProIngest do?" and then something about a real
turnover you have open. Note anything that seems wrong or slow.

**5. The timing check, with Resolve open.** Open DaVinci Resolve on a normal project, as when you
work. Then open Terminal, paste this line, and press Return:

```
P=/Applications/ProIngest.app/Contents/MacOS/ProIngest; { sw_vers; sysctl -n hw.model hw.memsize; $P --ask-mlx-check; $P --ask-selftest; $P --ask-bench; } 2>&1 | tee ~/Desktop/ask-test.txt
```

It takes about ten minutes and writes **ask-test.txt** on your Desktop. While it runs, Resolve
should stay usable; note if it does not.

**6. Send back:**
- **ask-test.txt** from your Desktop
- the file **install-test.txt**: in Finder, Go, Go to Folder, paste
  `/Library/Application Support/ProIngest` and send that one file
- the screenshots
- in ProIngest, **File**, **Save Logs as CSV...**, and send what it saves

When it is all sent you can drag **ProIngest Install Test** from Applications to the Trash.

## What each answer settles

| Step | Settles | Where it is recorded |
|---|---|---|
| 1 | V3 (`$1` is the real folder?), V5 (Open Anyway for an unsigned pkg) | plan section 4, task 0.3 |
| 1 | V4: is the installed test app quarantined (`xattr -l` on it, when someone is at the Mac) | task 0.3 |
| 3 | V6: the app reads the model from the Drive folder at first launch, and any prompt | task 0.4 |
| 3, 5 | V1, V2: mlx loads in the frozen app on Ben's macOS (`--ask-mlx-check`, `--ask-selftest`) | tasks 0.1, 0.2 |
| 5 | V7: load time, first token and speed at 4k and 12k tokens, thinking off and on, memory | task 0.5 |
| 3 | the manual is indexed (the log line "the Resolve manual is indexed") | task 2.13 |

Then task 0.6: write the results into ASSISTANT_PLAN sections 3 and 4 and close the V rows.
