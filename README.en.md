# VALCUT · 瓦片

**You get the kills. VALCUT makes the reel.**

[简体中文](README.md) · English · [Download for Windows](https://github.com/Eason-LYU/valcut/releases/latest)

[License](LICENSE) · [Privacy](PRIVACY.md) · [Contributing](CONTRIBUTING.md) · [Code signing policy](CODE_SIGNING.md) · [Windows builds](https://github.com/Eason-LYU/valcut/actions/workflows/windows.yml)

Turn VALORANT replays and live POV recordings into highlight reels on your PC. Review the evidence for each kill, pick clips and export from the original recordings. No manual timestamps required.

## 1.8 Conversational AI Director

Open **Editor → AI Director**. Enter a short instruction and press **Ctrl + Enter**. Quick rules run offline without a model.

1. Try “Slow motion on clip 2 kill 1”, then “Slower”. The same kill changes from 0.7× to 0.5×.
2. Select the first proposal and enter “Swap clip 1 and clip 2” to branch from it. Try “Clip 2 dip transition” or “Music quieter” after choosing your own soundtrack.
3. Preview any version and compare its duration, kill count and order. Apply your preferred version to the timeline. Undo and redo remain available. Preview again and confirm before final export.

Clips are numbered from 1 in the selected version. Expand the checked candidates for replacements such as “Replace clip 2 with candidate 4”. Only unused checked candidates are eligible. The director respects locked elements, omitted kills and protected action. Use one explicit instruction at a time or separate instructions with commas. Local Qwen and Gemma can help with complex searches. Check their interpretation before applying.

Version history lasts for the current editor session. Changing the timeline manually starts a new history on re-entry. Applied edits persist in the draft. For CLI follow-ups, copy `options` and `context` from `director.proposal.json` into `director.request.json` with a new `prompt`. Run `highlights.py --work <folder> director --preview` to render the request's options into `director.preview.mp4`.

## 1.72 Style mixer

Open **Editor → Style mixer**. You can also start from **Style reference → Style mixer** in the main window. Use any of the eight built-in sources, add local 1.7 templates or reuse saved mixes.

1. Select a starting style and click **Fill unlocked**. Choose lead-ins and tails independently for the opening, middle and final third. Try A for the opening, B for the middle and C for the ending. You can also mix sources within each shot.
2. Choose transitions, speed, beat adjustment and music mixing separately. Direct settings appear at the bottom of each list. Beat adjustment can be off or limited to 0.20, 0.35 or 0.52 seconds. It and music mixing require a separately chosen track. Reference audio stays out.
3. Lock favorite choices, then **Shuffle unlocked**. **Save mix as** exports a standalone numeric JSON including locks and built-in source IDs. Custom choices retain their values without the file names. Reopen via **Style reference → Open template**. No original video or template files are needed.
4. Apply in the editor. Ctrl+Z and Ctrl+Y undo and redo the whole change. Selection, cut mode, combat and manual trims stay protected. Handle targets stay within existing material. Single shots use the opening lead-in and final tail. Preview and confirm before export.

Run `highlights.py --work <folder> reference --library` with optional repeated `--add <style.json>`. Use `reference --template <mix.json> --apply` to read the existing request and write a separate `montage.proposal.json`. Review and save as `montage.request.json` to preview. Version 2 stores heads, tails and numeric effect, speed, beat and mix choices. A zero handle keeps the existing edge. A setting of -1 keeps the current choice. Locks govern mixer changes. Manual timeline editing remains available.

## 1.7 Style reference

Choose **Style reference** from the main window. Pick an edited MP4 or WebM and click **Analyze edit**. Optionally select one or more corresponding source videos with **Match originals** first. This does not scan for kills or add media to the bin. **Save / share** writes a named JSON template, by default under styles in your local data folder.

Use **Editor → Style reference → Open template** or analyze a reference in the editor. Apply the result to change the draft. Imported JSON must pass version, field and range checks. Only the template file is needed for sharing.

- Median shot lengths for the three time periods guide opening, middle and closing handles in your shot sequence. Selection, manual trims and round cut mode are preserved. Use continuous mode for uninterrupted action or smart cuts for a faster edit.
- The analyzer samples at 10 fps. Movement, smoke and flashes may resemble transitions. Same-scene jumps can be missed. Low color, end holds and transitions are estimates. Color is descriptive only. Gunfire in mixed audio can register as an attack.
- Only reliable matches contribute to speed statistics. Below 25% coverage or with unknown speed, the current speed stays in place. Presets approximate speed changes. Transition choice uses blur and dip proportions. Frequent cuts near audio attacks suggest peak alignment and ducking. No reference media is added to your edit. Choose your own licensed track separately.
- **Detach timing** removes handle adjustments and keeps the current transition, speed and mixing settings. Ctrl+Z undoes the entire application. Regenerate and confirm a preview before export.

Run `highlights.py --work <folder> reference --video <edit.mp4>` and optionally repeat `--original <source.mp4>`. This creates a local `reference.report.json` and portable `reference.style.json`. Use `reference --template <file.json>` to validate a template. Copy the template object to the `reference` field of `montage.request.json` for pacing. CLI speed, transitions and mixing use the explicit settings.

## 1.6 Smart edit

Select rounds in the editor, optionally add your own track and click **Smart edit**. The editor arranges an opener, a build and a finale, favoring the best ACE for the last round. It enables adaptive speed, motion transitions, peak alignment and music ducking. Ctrl+Z undoes the whole operation. New projects start at normal speed. Without music, only game audio plays.

- Keep the continuous cut to preserve everything between the first and last kill. Adaptive speed looks for movement away from combat and slows a short interval around the last kill. Speed bands, waveforms and markers follow the new timing. Switch back to normal speed for original timing.
- Movement near cuts guides horizontal or vertical blur, dips and cuts. Unclear motion leaves a hard cut. The full frame stays visible. Check kills and HUD in the preview.
- The music lane shows energy changes. Guesses about recurring sections and verses use timbre and loudness. They can be missing or wrong. Peak alignment can skip the beginning of a track. Short tracks never loop. Ducking reacts to the combined game audio, including voice chat.
- Regenerate the preview after edits. Unaffected rounds can be reused. Changes to transitions, beat alignment or output settings may affect other rounds. The editor can clear this project's segment cache. Final export still requires confirmation and uses originals.
- In `montage.request.json`, set `speed` to `normal`, `finish` or `adaptive`. Use `motion` for `effect`. Choose `plain`, `align`, `duck` or `both` for `mix`. Each setting is independent.

## 1.5 AI Director

Open **Editor → AI Director**. Choose Quick rules, local Qwen or local Gemma and generate a plan. Check the interpreted conditions, clip order, approximate duration and skips. **Apply to timeline** rebuilds cuts and can be undone. Replanning respects omitted kills and keeps trims when the cut mode and event selection match. Preview and confirm before exporting.

- Try “About 60 seconds, headshots or 3 kills and up, fast pace, best ACE last.” OR includes complete qualifying rounds plus individual headshots. AND selects headshots inside qualifying rounds. Multi still requires at least three retained kills per round. Use All in review to include singles.
- Try “Today's sniper kills, keep the aim.” Today uses local modification dates and only rounds in the current editor. This experimental filter samples up to five pre-kill frames for a scope, then checks a scoped frame and the feed with a local vision model. It aims for five seconds of lead-in. No-scopes, quick scopes and unreadable icons may be missed. Review the matches.
- Quick rules handle common positive filters without loading a model. The app computes the edit from existing evidence. Timing is approximate and music accents can shift shot starts. Available RAM, GPU memory and CPU cores limit concurrent proxy creation unless you set `--workers`. Audio peaks are reused from the project's `waves` directory.
- CLI users can run `highlights.py --work <folder> director --backend rules` or choose `qwen` or `gemma`. In `director.request.json`, set `prompt` to your brief and `options` to the contents of `montage.request.json`. Review `director.proposal.json`, then use its `options` as the new montage request before previewing.

## 1.4 Editor

Open **Editor** from the library or the review screen. The lower track shows a game audio waveform and gold kill markers. Scrub the ruler or waveform, zoom using + and −, drag edges to trim and drag a clip center to move its entire round. Click a numbered event to jump, × to omit, or ↶ to restore. Original evidence stays intact. Multi requires at least three retained kills. Overlapping events may be inseparable.

Changing pace resets manual trims. Ctrl+Z and Ctrl+Y undo and redo. Valid edits save automatically. After building a preview, press Space to play, Left/Right to step through frames and F11 for full screen. Escape returns to the editor.

## Auto montage

Select recordings in the library and click **Editor** to scan, or use checked rounds in Review. Multi mode requires three or more kills by the same POV in one round. All and dual modes use the checked clips for one montage. Recap uses a clean landscape frame.

1. The automatic order puts strong rounds at the beginning and end. Reorder, remove or restore rounds without altering their internal sequence.
2. Optionally choose a local MP3, WAV, FLAC, M4A, OGG or AAC file at 12%, 25% or 45% gain. Short music fades out while game audio continues. Choose music you have permission to use.
3. Continuous keeps every moment between the first and last kill. Adaptive can shorten pauses. Local transient detection adjusts a safe lead-in by up to 0.52 seconds to align the last kill of a shot with an accent. Shots without suitable accents keep their timing. Choose Auto, brief blur, dip to black or hard cuts. Tight handles always cut directly.
4. Build a preview and click rounds to seek. Preview again after changes. Confirm to export from the original recordings. Matching previews are reused.

The local project stores editable settings and order in `montage.request.json`, timings and effects in `montage.timeline.json`, and playback in `montage.preview.mp4`. From the CLI run `highlights.py --work <project> montage` using the existing request. Append `--confirm-output <new-file.mp4>` after reviewing it.

## Quick start

1. Download the file ending in **Windows-x64-Setup.exe** from [Releases](https://github.com/Eason-LYU/valcut/releases/latest). The installer is unsigned. Check it against the published SHA-256 using Get-FileHash. Choose English or Simplified Chinese during setup. The app follows the Windows display language on first launch. Use **中文 / EN** in the top bar to switch and save your preference.
2. Add one or more recordings or folders to the **Media bin**. Import stores paths and checkboxes only. Removing entries preserves your recordings. Folder scans use the top level only. Replays use the current POV label. Live footage uses the highlighted kill feed entry. If that is missing, choose **Live POV** and enter the exact kill feed name only for a single-player recording.
3. Check the recordings to process and click **Detect kills** after choosing edit options. Only then does VALCUT create proxies and run OCR. Choose **Multi** for at least three kills by the same POV in one round of one file. Five kills get an ACE badge. **Every kill** includes singles, doubles and clips without a reliable score. **Both versions** creates two files from one selection.
4. Eligible clips are preselected with duplicate checks. Inspect timestamps and evidence before confirming export. Play with Space, jump to a kill with 1–9 and move between clips with the arrow keys. Press A to keep or X to skip. **Select unique clips** selects eligible clips and removes suspected duplicates. Check names, rounds and cut points before confirming. A saved draft does not approve a render.
5. Choose **Confirm & export MP4**. The default is 1080p60 with trimmed gaps. Choose **Continuous** for uninterrupted footage from first to last kill. Original and Recap are landscape, Vertical is portrait. Quality options are 1080p30, 1080p60 and 1440p60. The first audio track is encoded as AAC stereo. VALCUT prefers NVENC and can use CPU encoding.

## 1.3 pacing and review

- **Adaptive** (smart, default) adjusts cut handles using changes in ammo, health, central motion and nearby audio transients. Visual cues still work when audio is unavailable. Sustained bursts, fast transfers and short last-player situations can stay together.
- **Classic** uses the 1.2 timing rules. **Continuous** keeps the full span between kills. Recap always uses Continuous. Run detection again on older projects to compare the two trimming methods.
- **Top rated** changes review order only. Hover over the rating for estimated headshots, follow-ups within three seconds, minimum observed pre-kill HP and replay team counts. Start with 10 points, add 12 per kill up to five, 4 per fast follow-up and headshot (each category capped at 12), 6 for HP at or below 40 and 8 for an estimated solo fight against two or more enemies. The total is capped at 100. Missing signals earn no points. Ratings never decide selection, kill counts or export order.
- Unreadable persistent feed rows get another pass. Check flagged recoveries, repeated names, possible revives and banner mismatches. Clones, obscured HUDs and replay skips may still cause errors. Audio, ratings and banners alone cannot add kills.
- candidates.json includes both trim plans and event timing evidence. diagnostics.json reports audio availability and OCR retries. Model review remains opt-in.

Destroying the Phoenix ultimate does not count as a kill. When a real kill follows within 6.1 seconds in the same POV and round, preview and export include the preceding fight. Run detection again for older projects. Existing drafts and exports stay unchanged.

Recommended for Windows 10 or 11 x64 with .NET Framework 4.8 and the [Microsoft Visual C++ x64 runtime](https://aka.ms/vs/17/release/vc_redist.x64.exe). Python and FFmpeg are included. Preview support depends on Windows codecs. HUD changes, hidden names, duplicate names and partial footage can affect detection. Switching the app language does not change OCR, names, evidence or selected clips.

## Optional AI review

Local OCR, HUD detection and timing rules handle scanning and editing. PP-OCRv5 Mobile is included. Use **Settings → Models & review** to download Qwen3-VL 8B Q4 (6.19 GB) or Gemma 4 12B Q4 (7.30 GB) on demand from ModelScope. Pause and resume downloads or verify files with SHA-256. Changing the storage folder leaves existing files in place.

**Review selected** loads the chosen model for a second reading of candidate evidence. It cannot approve clips, edit evidence or change cuts. Use **Review flags & ACEs only** for uncertain, rapid or flagged kills and 5K+ clips. Identical results are cached. Shift-click for a fresh local reading. Skip this step when VRAM is limited.

## Settings

Settings shows the app version and review preferences. Flash selection is session-only. In Storage, choose folders for new projects and proxies, exported videos and existing models. Existing files stay in place. The Task log tab shows the latest 150 task results and times. Logging can be disabled. The media bin and preferences are stored in library.json and preferences.json in the user data folder.

Use **Settings → App updates** to check stable GitHub releases manually. Choose a folder to download a newer installer. After SHA-256 verification, choose **Quit and install** when ready. Unsigned installers use a digest from the same release, which does not authenticate the publisher. There is no startup check or automatic installation.

## Projects and privacy

Installed builds keep data in %LOCALAPPDATA%\VALCUT. Upgrades reuse an existing %LOCALAPPDATA%\POV-Studio folder. The projects folder holds proxies, thumbnails, candidates.json, CSV, an offline review page and timelines. Reopen candidates.json with **Open project**. Reimport a stopped scan to reuse cached work. Updates and uninstallation keep user data, including downloaded models.

Processing is local by default. No upload or publishing runs automatically. Optional Gemini Flash review requires explicit confirmation in the app. It sends selected evidence strips and a few context frames that may show player names. Neither full recordings nor audio are sent. The model download host receives no footage.

## Command line

Run in PowerShell from the installation folder. Replace the sample ID with a real candidate. Set $env:VALCUT_LANG to "en" or "zh" to override the saved language.

~~~powershell
.\run.cmd doctor
.\run.cmd --work D:\Review scan D:\Recordings
.\run.cmd --work D:\Review verify --local qwen --ids K123456
.\run.cmd --work D:\Review approve --ids K123456 --mode multi --style clean --quality standard --cut smart
.\run.cmd --work D:\Review render D:\Exports\VALCUT.mp4
~~~

Options include every or multi, clean / vertical / recap, compact / standard / high and smart / classic / continuous. Use scan --sources-file files.json with a JSON array of absolute paths to scan selected recordings. Scanning supports --workers 1, 2 or 3. Review also supports --local gemma, --focus and --force. After approval, edit timeline.json before rendering. The validation step checks that every approved kill is covered. A desktop export rebuilds the timeline from the current selection.

See [build instructions](BUILD.md#english) and [third-party notices](THIRD-PARTY.md). VALCUT is an independent tool unaffiliated with Riot Games.

## License

Copyright VALCUT contributors. Unless otherwise noted, original VALCUT code and build scripts in this repository are licensed under the [GNU GPL version 3 only](LICENSE) (SPDX GPL-3.0-only), without warranty. Preserve license notices and provide corresponding source as required when distributing modified builds. [Third-party components and optional models](THIRD-PARTY.md) retain their respective terms. This license does not cover user recordings or exported videos. VALCUT is an independent project unaffiliated with Riot Games.
