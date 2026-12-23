GH2YARG v2.9 | Windows 10/11 x64 | Offline
=========================================
Double-click the executable. Python and 7-Zip are bundled; standard
Windows PowerShell and Windows Forms required. No first-run downloads.
All source files and archives remain unchanged.

NEW IN V2.4: EXPANDED FORMATS AND TARGETED RETRY
FSB5 named or interleaved PCM/MPEG banks; PCM is written as lossless WAV.
GH5/WoR compiled NOTE and matching split PAK/PAB files are parsed with bounds
and checksum checks. Unknown codecs and ambiguous layouts still fail safely.
Damaged vocal notes/phrases are held for review rather than guessed.
Import songs > Retry failed / held reruns only the prior report's failed or
held entries, using the same source and output. Successful songs, source
files and historical reports are preserved. Missing retry sources are listed
in the new JSON report. This format expansion is not an in-game test.

NEW IN V2.0: APP ICON AND CONVERSION RECOVERY
Original guitar-pick icon on desktop windows, Start menu shortcuts and tray.
Instrumental-only charts no longer require vocal phrases when no authored
vocal notes exist. Optional unreadable section labels are omitted with a
warning. Exact checksum chart selection supports unambiguous alternative PAKs
and ordinary .pak filenames. Missing or ambiguous required data still fails.
Source files and verified existing output are never overwritten.

NEW IN V1.9: SAFER BACKGROUND IMPORTS
Background imports exclude configured repair and scheduled backup folders,
including those inside download folders. A watch root cannot be a repair
backup. Inaccessible directories are reported and do not complete the initial
baseline scan. Pause cooperatively stops between songs in multi-song archives;
restart or resume safely rechecks committed outputs instead of duplicating
them. Newly imported or repaired songs enter the health queue immediately,
without waiting for the next full library inventory. Existing settings and
SQLite queues are retained through the versioned monitor handover.

NEW IN V1.8: SIGNED UPDATES AND RELEASE AUTOMATION
The updater pins an RSA public key and verifies a SHA-256 digital signature
over the version, package name, byte size and package hash BEFORE extraction.
Both GitHub and local folder updates require a valid signature. Never share
the private release key. The GitHub release workflow uses a repository Actions
secret, builds from the pinned v1.7 payload plus tracked source changes, runs
tests, signs the release manifest and publishes only a complete stable release.
The GitHub tag parser accepts vX.Y and X.Y. Existing v1.7 is unsigned and
cannot establish trust; install v1.8 directly once hosted testing is complete.

NEW IN V1.7: GUIDED SETUP, UPDATE RECOVERY AND BACKUP POLICY
First launch guides you to a separate source and destination directory.
GHWTDE originals remain unchanged; nested source/output paths are rejected.
Add the destination folder to YARG's song locations. No older version needed.
Enable the trusted public GitHub release channel during setup. Missing releases
are reported separately from connection failures; online checks run after launch.
An update is staged for next launch, preserving the prior app. A failed startup
before the new UI reports ready triggers rollback; monitor handover is scheduled
only after the new window is ready. No cancellation of active conversions needed.
Scheduled backups can optionally retain 1–365 recent snapshots (0 keeps all);
a configurable free-space reserve pauses work instead of filling the drive.
Retention removes only expired backup manifests and their unshared objects.
Audio candidate matching uses energy, zero crossings and waveform detail with
better resampling and alignment. It remains advisory, never an automatic merge.
Live Windows UI/monitor and hosted release installation require verification.

NEW IN V1.6: HOSTED RELEASE CHANNEL AND SCHEDULED CARE
Open Maintenance > Application updates and enable GitHub updates to trust
the dedicated repository shane1762/GH2YARG-Releases. The app checks its
latest stable vX.Y GitHub release for the matching .release.json and
.update.zip assets, validates exact sizes and SHA256, stages, self-checks,
and activates on the next Start menu launch. The previous version is
retained. No account token is needed for public releases. A trusted
repository owner controls the executable payload: SHA256 is not a
publisher signature. No remote updates occur until a release is published.
Local folder updates remain supported.

Set your backup directory and enable Scheduled care in Maintenance.
The background monitor backs up three songs at a time when idle, saves
progress after each song, and resumes after restart. Choose an interval
of 1-30 days. Prior snapshots are retained if any files fail. Enable
verified repair to use content-addressed backup objects as repair sources;
damaged original files remain in the recovery vault. YARG must be closed
for repair; no automatic deletion or restoration of deliberately missing
songs. Background task center shows monitor, backup, health, update and
recent import states. Update checks occur on launch and periodically.

The analytics and maintenance reports flag encoding variants when exact
chart bytes, drum layout, stem roles and durations agree. This is only
candidate evidence. With deep audio checks enabled, decoded energy and
zero-crossing similarity are added when supported (optional locally
installed FFmpeg for compressed formats; native PCM WAV fallback).
No candidates are automatically archived. Automatic batch worker limits
now recheck temporary free space between submissions.

NEW IN V1.5: CARE CENTER AND LOCAL APPLICATION UPDATES
The Maintenance page now has verified incremental backup and restore of
missing songs, retry requests, health history and cross-title exact
chart/audio matches. Backups retain snapshots and deduplicate identical
song objects; they do not overwrite existing songs on restore. Close YARG
before restoring. Choose a separate backup drive or folder. Backups may
take substantial time and disk space. Cross-title matches are candidates
only, never archived automatically. Verify all songs to populate hashes.
The Song browser can play a 30-second preview or one available stem from
loose folders, using Windows media codecs; SNG preview is not supported.
The import worker setting 0 selects 1-4 workers based on CPU count and
temporary disk space. Explicit worker counts remain available.
Temporary failures use delayed retries, permanent source problems wait
for a changed source or manual retry, and unknown errors have a bounded
three-attempt retry policy.

The executable installs a per-user desktop copy and Start menu shortcut.
Use the GH2YARG shortcut for later launches. The Maintenance page permits
an opt-in dedicated trusted local release folder. The updater checks that
folder on launch and periodically while the desktop is open. Future
releases require GH2YARG_vX.Y.update.zip (application payload at its root)
and GH2YARG_vX.Y.release.json with version, package, size and SHA256.
The updater validates the copy, rejects unsafe ZIP entries, self-checks
the staged app, and selects it on the next shortcut launch. The previous
desktop version is retained and a failed startup can roll back. SHA256
detects corruption, not publisher identity: only trust a private dedicated
release folder, never a general download folder. The v1.5 local-only limitation is superseded by the opt-in v1.6 GitHub channel.
Windows live shortcut, playback and updater integration require testing.

NEW IN V1.4: NATIVE ANALYTICS AND LARGE LIBRARIES
Open Analytics in the sidebar (or from the tray) to see library totals,
verified vs unchecked songs, warnings/corrupt songs, duplicate groups,
instrument and difficulty coverage, drum layouts, top artists, and
filterable song findings. Select a finding to see technical details and
audio measurements. Missing and unknown chart coverage are distinct;
audio flags are review suggestions, not proof of corruption. Use Verify
all songs for complete audio and chart checks. Native reports do not
require a browser.

Search and filters use a paginated SQLite index with cached metadata.
The program migrates the existing v1.3 inventory cache and checks changed
files on refresh. Automatic refresh is less frequent for large libraries;
health checks yield between songs and avoid repeatedly rechecking exact
duplicate candidates. Explicit Verify all songs still performs full checks.
A synthetic 10,000-song Linux backend benchmark measured 3.95s vs 1.76s
for cached catalog refresh; actual Windows performance and full verification
times vary. The catalog index uses local disk space; no network is needed.

NATIVE LIBRARY WORKSPACE
The sidebar provides Overview, Import songs, Import results, Song browser,
Duplicate management, Analytics, Automation, Library health, Notifications, Maintenance and Help. Select a
source with the folder/archive buttons or drop one folder or archive
into the Source field. Advanced options keeps technical configuration
out of the usual import workflow. Input paths and options are saved
locally in ui-settings.json on start or close. Import results includes
search, status filters, selected-song diagnostics, and a Previous
report button for the selected output folder. Background monitoring
has separate settings and activity tabs and can keep running when the
main application closes. Health checks and maintenance retain the
monitor's selected YARG library and existing safeguards.

UPGRADING: Launch v1.6 while the previous monitor is running. It stages
its files, requests a graceful stop, waits for the current conversion
to finish, and restarts monitoring with existing settings and queue.
The old tray is replaced and the existing login shortcut updated.
A stopped or paused monitor stays stopped or paused. If the new worker
fails, it attempts to restore the previous worker. If an active worker
cannot be identified or does not stop in 30 minutes, upgrade is deferred.
Check Automation or Notifications for upgrade state. Never forcibly
terminate a conversion worker. Windows handover has simulated tests,
but requires live Windows confirmation.

Guided setup suggests existing YARG library folders; confirm your actual
folder. The Song browser is a native Windows Forms page with search,
artist/instrument/health filters, artwork, and chart difficulty details.
It automatically inventories the selected library when opened and refreshes
while visible on library/monitor changes or periodically. Unchanged song
inventory is cached locally; use Verify all songs for full validation.
Loose folders and SNG headers are supported, including bounded embedded
SNG artwork without unpacking audio. SNG chart coverage needs verification.

Duplicate management is a native Windows Forms page. Candidate groups
appear before a full audit. Verify candidates checks source bytes in the
background, without requiring the monitor. Compare variants side by side,
select which version to keep, and explicitly select alternate versions.
Suggest exact duplicates verifies candidates if necessary and selects only
matching chart, audio, drum layout and verified identity. Confirm the
archive plan in the app; files move to the existing recovery vault only
if YARG is closed and both live tree fingerprints still match. Recovery
history supports undo without the monitor. Pending selections are preserved
on automatic refresh but cleared when you explicitly refresh. Source
conversion reports also have native results and duplicate comparison; a
preferred-source plan can be applied to the next GH conversion without
moving source files. Legacy HTML analytics reports remain available as
optional exports. No browser is required for catalog, analytics or duplicate management.

MODE 1: CONVERT GHWTDE SONGS
Use the existing v0.6 conversion and scan-only workflows. Select a
source folder or ZIP/RAR/7z and a separate output/report destination.
Recursive folders and archives inside archives are supported up to five
levels. Supported GHWTDE FSB4 banks: single-entry clear or supported
name-encrypted interleaved MPEG Layer III stereo frames. Other codecs,
encryption and console banks not generally supported.
Review library / duplicates opens the local offline HTML report.
Keep all unique versions by default; export a preferred-version plan,
load it, and convert. Alternate exclusions only occur when selected
preferred source succeeds and both fingerprints remain unchanged.
Native YARG folders are inventoried in conversion mode, not copied.

MODE 2: ORGANIZE / REPAIR YARG SONGS
Select existing YARG/Clone Hero song folders or ZIP/RAR/7z collections,
or the output of a GHWTDE conversion. Select "YARG / Clone Hero / SNG - organize and validate" in the mode dropdown and "Advanced options" to configure:
  - Artist / song, artist / album / song, or flat song folder layout.
  - Keep original, standard four-lane, or five-lane GH drum charts.
  - Optional backup directory to search for known-good exact bytes.
  - Batch overrides: artist, album, genre, year, charter, icon.
    Blank fields leave existing values untouched. All songs selected
    by the source input receive the same explicitly supplied overrides.

Organizer copies validated songs into new output folders. It does not
move/delete/overwrite source or existing destination songs. Collision
suffixes preserve differing content. Identical media and companion files
skip on repeat runs. Scan-only mode previews the planned destinations,
repairs and metadata/drum edits using scratch storage; no song output.
Native source missing song.ini is discovered via chart/manifest markers.
No in-place edits; use Start to run a batch or the monitor below.

MODE 3: BACKGROUND MONITOR
Click "Background monitor..." in the main window. Choose one or more
download/import folders (default: Downloads), and the existing YARG
song-library directory. Choose artist grouping and drum layout. Default
is keep original; choose four-lane or five-lane when desired.
  - Save & start copies the bundled offline worker to the current user's
    LocalAppData\GH2YARG\MonitorApp-v14, then starts it in background.
  - Optional start when signing in creates a current-user Startup shortcut.
    No administrator permissions, network calls or dependency downloads.
  - Close either window and the worker keeps running. Stop ends processing
    after the active song; pause stops further packages. To disable login
    startup, stop, uncheck it and save & start, then stop again.
  - By default, files present at first scan are ignored. To process them,
    check Import existing files on first scan or click Queue existing.
  - Checks ZIP, RAR, 7z, SNG and loose song directories recursively.
    Detects GHWTDE versus native YARG songs automatically.
  - Waits for at least two observations and the configured stability
    interval (default 30 seconds); rejects common partial-download names.
    Stable snapshot copied into scratch space before reading.
  - Only new or changed candidates are processed; SQLite saves the queue
    and state across restarts. Three failed attempts max, with backoff.
    Retry failed manually when you have corrected a problem.
  - Chart/audio/metadata/companion byte-identical imports are skipped,
    even across different existing library folder layouts. Different
    versions are retained; no automatic deletion. Library metadata
    index refreshes every five minutes; exact match bytes are verified.
  - Detailed logs: LocalAppData\GH2YARG\Monitor\events.jsonl and
    per-song audit reports in library folder _GH2YARG. The native organizer
    can recover matching backup bytes and report unresolved errors.
  - Original downloads stay untouched. Only validated copies publish.
    YARG may need its normal song-library rescan to display new songs.
  - No requirement to leave YARG running. Six-lane drum chart development
    is not part of this release. Four- and five-lane rules are unchanged.
  - To uninstall monitor: stop it, disable login startup as above, then
    remove MonitorApp-v14 if desired. Keep Monitor for queue and logs.

V1.0: SYSTEM TRAY, SNG, HEALTH AND REFRESH
  - If an older monitor is running, v1.4 attempts an automatic graceful upgrade. Check Background
    monitor > Save & start; the prior monitor queue is retained.
  - Right-click GH2YARG's notification-area icon to open settings,
    pause/resume, check health, review duplicates, retry, open folders,
    request a refresh or stop. Tray runs independently of main window.
  - SNGPKG v1 packages are extracted without re-encoding audio, including
    SNGs nested inside supported archives. Choose Organize / repair YARG
    songs for manual SNG import, or use background monitor automatically.
    Invalid version, metadata, paths, indexes and truncated data rejected.
    Reference: https://github.com/mdsitton/SngFileFormat/blob/main/README.md
  - Incremental, read-only check of library folder and existing SNGs:
    default weekly; each idle monitor cycle audits at most one song.
    Select Check library health now in tray for immediate queued checks.
    Report includes corruption, missing files, coverage and duplicates.
    Checks entire selected library over time; no in-place repair or deletion.
    Reports: LocalAppData\GH2YARG\Monitor\health\library.html,
    health.json, duplicates.json, duplicates.csv, summary.json.
  - Compare versions by MIDI note/marker timing, pitches, durations,
    tempo/time signature events, lyrics, harmony tracks, drum layout,
    difficulty coverage, exact audio hashes and technical stem properties.
    Differences do not establish musical accuracy; never delete variants.
  - Optional automatic next-launch refresh: after successful imports,
    it waits until YARG.exe is not detected by Windows tasklist and backs
    up known songcache.bin files under LocalLow\YARC\YARG (root,
    release, nightly). YARG should rebuild missing cache on normal launch.
    No in-game refresh, injection, automatic restart, or changes to scores,
    settings or song files. Unknown process status or cache paths defer.
    Last cache backup is songcache.gh2yarg.bak in the same directory.
    Enable checkbox in monitor; tray also permits manual refresh request.
    Refresh behavior must still be verified on your specific Windows build.
  - Windows tray, startup and YARG gameplay are not live-tested here.

V1.0: SAFE MAINTENANCE AND ANALYTICS
  - System tray > Library analytics opens the offline dashboard after
    the first health pass. See counts, chart coverage, drum layouts,
    corruption findings, audio measurements and duplicate groups.
  - Choose a preferred version and explicitly tick alternatives to
    archive in the dashboard, then export an archive plan. Open System
    tray > Library maintenance / undo > Apply archive plan. Only exact
    matching path fingerprints and same normalized artist/title may be
    archived. Preferred version must pass current validation.
  - Maintenance > Batch verified repair processes failed loose folders
    from the latest library health report. In-place recovery is allowed
    only from exact matching hashes or uniquely matching metadata, and
    the entire staged song must pass audit before publication.
  - Optionally enable Auto-repair verified backup matches with a known
    backup directory in monitor settings. It retries each failed health
    finding once per check, only while YARG is confirmed stopped.
    Unrecoverable files remain intact. SNGs may be archived/restored but
    are not repaired in place. No guesswork or chart regeneration.
  - Every maintenance transaction preserves the original directory or
    SNG in a sibling .gh2yarg-vault-<id> outside the selected YARG library.
    Select the exact YARG song folder as library root, not a drive root,
    and never add the vault or its containing parent as a YARG song root.
    Keep the vault for recovery. No automatic deletion of originals.
    A journal records each operation, status and hashes. Select a
    committed transaction and Undo selected operation to restore it.
    If the current path has changed or is occupied, undo refuses to
    overwrite. The prior replacement is retained in the vault too.
    Interrupted transactions recover when the monitor can confirm YARG
    is closed or via the Recover interrupted transactions button.
    Copy-only imports/conversions do not overwrite originals and are not
    part of the destructive-operation undo history.
  - Audio diagnostics: native PCM WAV duration, peak/RMS, near-silent
    and near-full-scale sample proportions, leading/trailing silence;
    MP3 duration from frame samples; Ogg/Opus duration from granules;
    FLAC duration from STREAMINFO. Optional deep FFmpeg analysis for
    compressed audio if FFmpeg is already on the computer (PATH or
    GH2YARG_FFMPEG environment variable); no download or requirement.
    Without a decoder, compressed waveform metrics are unavailable.
    Near-full-scale samples or silence are clues, not proof of clipping
    or chart synchronization. Stem duration disparities may be intended.
  - Refined 4/5-lane MIDI remap detects double-kick drum tracks and
    rejects contradictory five-lane/pro markers. Original non-drum
    tracks and media are retained; no six-lane development.
  - Live refresh: no verified stable YARG live-rescan API was found.
    Refresh remains safely deferred to next launch; tray shows state.
    No automated keystrokes, forced restart, DLL injection or gameplay
    interruption. Windows tray, GUI and cache rebuild need live testing.

CORRUPTION DETECTION AND REPAIR
  - MIDI chunks/events, track endings and instrument note pairing.
  - Ogg page CRC/sequence/BOS/EOS; detects actual Ogg payload corruption.
  - MP3 frame boundaries/headers (including common ID3 tags), WAV RIFF
    structure; FLAC/M4A/AAC signature-only checks. Not a full offline
    codec decoder. Text .chart inventory only, not full chart syntax.
  - Missing metadata, chart, playable audio; manifest hash mismatches.
  - Recover missing/corrupt files only from matching SHA-256 in original
    source or backup folder when a GH2YARG manifest is available.
  - Without manifest, metadata can be recovered from a unique
    byte-identical chart/audio duplicate. CP1252 metadata and repeated
    identical INI keys are normalized; conflicting keys are not guessed.
  - No safe arbitrary recovery of corrupt audio/MIDI without known-good
    reference bytes. Unresolved corruption is held from publication.
  - Each successfully organized song receives an integrity manifest for
    future recovery; previous reports/manifests retained as provenance.

DRUM CONVERSION
  - Native MIDI drums only. Standard 4-lane to 5-lane: retain colors,
    green to fifth lane; no orange cymbal hits can be inferred.
  - 5-lane to standard 4-lane: red/yellow/blue unchanged; both orange
    and green map to green; a simultaneous green hit relocates to blue
    where possible. Unresolvable collisions are reported.
  - Existing 4-lane Pro to 5-lane uses authored tom markers.
    Pro-to-standard removes pro markers. Four-lane target is standard,
    not newly authored RB Pro. Not reversible; original remains intact.
  - Kicks and other markers kept; all non-drum MIDI chunks and audio
    unchanged. Note overlap clipping/collision relocations/loss reported.
  - .chart drum remap not supported: retains original and reports warning.
  - YARG may provide its own live drum adaptations; these are optional
    permanent chart copies, useful for library portability.
  - MIDI convention reference:
    https://thenathannator.github.io/GuitarGame_ChartFormats/Chart-File-Formats/mid-format/Tracks/Drums/

REPORTS
report.csv/.json, events.jsonl, duplicates.csv/.json, library.html.
Coverage: 13 core slots (four difficulties each for guitar/bass/drums,
plus vocals); empty/missing/unknown distinct; incomplete may be intended.
Recommendations advisory; more notes do not mean better musical charts.
Organizer reports include audit checks, repair details, planned/output
paths, metadata before/after values, drum remap statistics.
See TEST_RESULTS_V10.json and prior regression records. Windows GUI and gameplay not live-tested.

7-Zip 26.06 source and license: https://www.7-zip.org/
Bundled attribution in tools/; Python license in runtime/LICENSE.txt.

Version 2.1: GHWTDE import and background GH imports exclude a verified existing
matching artist + song title (case/whitespace insensitive). Different artists
with the same title are kept. Missing playable guitar, bass, drums or vocals,
unreadable lyrics/phrase boundaries and chart/audio length mismatches are held
in ZIP review archives, never added as playable song folders. Use Import
results > Held for review and Open report folder; monitor archives are in
_GH2YARG/held-monitor. Previously published songs are not modified. Incomplete
source files still need original metadata/audio/chart files. No notes or
lyrics are invented. Existing native organizer behavior is unchanged.

Version 2.2: missing DLC package recovery. The selected import tree and its
archives are indexed by filename/checksum. Missing chart/audio can be recovered
from a local backup or another package sharing a byte-identical media file with
no conflicting overlapping media. An internally verified QB is required for
recovered charts. Metadata comes from a valid local INI backup or independently
matched donor; unidentified but complete media is held for review. Conflicting
files and genuinely unavailable files remain unresolved. Source files are never
changed. Import results / report.json lists missing slots, source paths, hashes,
repairs and rejected donor reasons. Automatic monitor recovers within each
stable folder/archive snapshot; use a batch import for cross-package recovery.

Version 2.3: adds bounded CHNK-compressed PAK reading, additional QB string
record types, and independent recovery of readable practice/lyric rows when
another row is corrupt. Unreadable authored lyric data still requires review.
The original FSB4 route remains the first choice. The fallback supports
MPEG Layer III FSB3/FSB4 full sample headers, explicitly named multiple
samples, mono/stereo frames, and validated zero alignment padding. A bank 3
identified as backing-only may omit optional crowd audio; crowd-only or
unidentified bank 3 audio is held for review without inventing missing audio.
Other codecs, split PAK/PAB layouts, FSB5, and unknown chart formats remain
unsupported; error details are retained for further work.
Technical format references (implementation is standalone):
https://github.com/vgmstream/vgmstream/blob/master/src/meta/fsb.c
https://github.com/AddyMills/Addys-Guitar-Hero-Toolkit/blob/main/pak_extract/pak_definitions.py
https://github.com/AddyMills/Addys-Guitar-Hero-Toolkit/blob/main/pak_extract/PAKExtract.py

v2.5: Faster repeated imports and best-version recommendations
- Existing, validated song folders are detected before chart/audio conversion.
  Early checks compare title/artist and chart coverage, and are invalidated when
  the existing files change. Stored archives are not assumed to be playable.
- Optional improvement replacement retains the previous song in the Vault.
  Unsafe, ambiguous, different-layout, or incomplete improvements stay for review.
- Duplicate management: choose a drum preference and Apply best to all.
  Verified recommendations are confirmed together; alternatives are archived,
  not permanently deleted. Equal-ranked non-identical versions and unverified
  alternatives are skipped. Source scan choices only affect future conversions.
- Extra FSB audio codecs use the bundled official vgmstream r2168 CLI; no
  first-launch download. Unsupported arrangements are reported, not guessed.
  The upstream binary, dependencies and license notices are provided unchanged
  in tools/vgmstream. Source and upstream notices:
  https://github.com/vgmstream/vgmstream/tree/r2168
  https://github.com/vgmstream/vgmstream/releases/tag/r2168
  FFmpeg sources: https://ffmpeg.org/download.html


v2.6: Keep both drum formats and prefer recently dated charts
- Apply best to all keeps separate winners for four-lane/pro and five-lane
  chart families. Unknown layouts are never automatically discarded except
  exact copies. Same-layout ties without comparable dates remain for review.
- Prefer a newer explicitly dated chart among equally ranked playable versions.
  Date evidence is self-reported authoring metadata, not the song release year
  or file-copy timestamp. Recognizes chart date/created/updated metadata and
  authoring dates declared in GHWTDE ModInfo. Dates are retained on conversion.
- Batch and background import no longer skip an incoming five-lane song just
  because a four-lane song with the same artist/title is present. A newer
  explicitly dated source is imported separately, leaving the old song intact
  until the user confirms a same-layout archive plan.
- Source scan-only plans also keep separate layout winners. Existing recovery
  vault items can be restored through library maintenance history.

v2.7: Safe waiting for a busy destination library
- Manual conversion, scan-only and organizer jobs wait for the existing OS
  output lock and resume automatically. The display shows elapsed wait time.
- Stop safely cancels a queued import without accessing song contents or
  discarding the active operation's report. Background monitor retains its
  nonblocking retry queue.
- OS lock files are persistent; their presence alone does not imply a busy
  library. Never remove a live lock file to force an import. Untagged legacy
  sentinel files are not automatically removed because ownership is uncertain.

v2.8: Optional background monitoring and discovery progress
- Guided setup leaves background download monitoring unchecked. Save settings
  only configures the monitor without starting it; Start at Windows sign-in
  remains a separate opt-in. Existing explicit sign-in settings are retained.
- Automation > Stop & disable auto-start removes only GH2YARG's Startup
  shortcut and requests a safe stop after active work. Start manually again
  from Automation settings when wanted.
- Manual import displays an animated discovery bar during destination indexing,
  source-folder traversal, archive inspection, and conversion queue preparation.
  Live folder, file/entry, archive and candidate counts are discovery estimates,
  not the final conversion total. The current path and elapsed time are shown.
- Stop safely cancels discovery at the next cooperative checkpoint; a currently
  executing archive listing/extraction may need to finish before cancellation.


v2.9: Faster import finalization
- Song results are saved before optional duplicate review generation.
- Finalizing status shows the current stage instead of a misleading 0-second conversion ETA.
- Already-profiled folders are not rehashed for the import duplicate report.
- Optional report errors are recorded without losing conversion results.
