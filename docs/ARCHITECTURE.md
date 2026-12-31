# Architecture

Only what matters to understand or change PTL Muninn. Keep it short: when a
part changes shape, change this page in the same session.

## The two halves

```
 SwiftUI window (app/)                     Python engine (engine/muninn/)
 ─────────────────────                     ──────────────────────────────
 screens, buttons, progress   JSON Lines   scan, plan, copy, check, ledger,
 no import logic at all      ◄──────────►  Safe to format, receipts
                             stdin/stdout
```

- The **engine** does all the work and can be used alone, from a terminal
  (`muninn plan`, `muninn import`, ...) or by any interface.
- The **window** starts the engine as a child process (`muninn serve`) and
  talks to it with the protocol in [PROTOCOL.md](PROTOCOL.md). It decides
  nothing about files.
- The tests exercise the engine without the window (`engine/tests/`).

## The engine, module by module

| module | what it does |
| --- | --- |
| `platform/base.py` | the contract with the operating system, with a generic version that only uses the Python standard library |
| `platform/macos.py` | the only Mac-specific file: drives and their disk ID (`diskutil`), writes that really reach the drive, rename without replacing, the default data folder |
| `platform/windows.py` | the only Windows-specific file: drives and their disk ID (the serial number written when a drive is formatted), reading a copy back around the file cache, rename without replacing, the default data folder. Its tests (`tests/test_windows.py`) run on Windows only |
| `platform/linux.py` | the only Linux-specific file: drives and their disk ID (`/proc`, `/dev/disk`, `/sys`), reading a copy back around the file cache, rename without replacing, the default data folder |
| `config.py` | settings: neutral defaults, profiles, checks |
| `cards.py` | which files of a card are photos, clips, sidecars, camera housekeeping, or unknown |
| `metadata.py` | dates and marks, from ExifTool, `.xmp` sidecars and Sony clip notes |
| `picks.py` | what counts as a pick |
| `hashing.py` | SHA-256 of a whole file, and the quick fingerprint (size + three content samples) |
| `datafolder.py` | which folder holds Muninn's own data, its one move from the old place, a new history when it does not open |
| `ledger.py` | the SQLite ledger: every file ever seen, where its copies are, the journal of each run |
| `planner.py` | where every file would go and which questions are open. Writes nothing |
| `copier.py` | one checked copy: write, flush, read back, compare, name |
| `engine.py` | the operations: scan, plan, room, run, resume, abandon, Safe to format, reconcile, seed, the inbox (`overview`, `clear_rest`), project folders (`project_folder`, `projects`, `project_done`) |
| `server.py` | the protocol for the window |
| `cli.py` | the `muninn` command |

Rules that keep it portable:

- The core imports the operating system only through `platform`. A test fails
  if any other module names a Mac path, a drive, or a system-only module.
- No third-party Python package. ExifTool is an external program, found by the
  adapter; without it the engine still runs (dates from file times).
- Paths inside a drive are stored with `/` and joined by `pathlib`.

## Settings and profiles

The code holds defaults with no drive name: the layout of Pierre's setup
(folders, names, picks, rules) without anything that belongs to him. A
**profile** is a JSON file of the same shape (`profiles/ptl.json` is Pierre's
and adds his drives, `profiles/example.json` shows a different layout).
`muninn setup --profile ptl` merges it into `settings.json` in the data
folder. A second person needs their drives chosen in the app, or a second
JSON file, not a second program. A test keeps the defaults and the PTL profile
filing a card the same way.

`Settings.issues()` says what is wrong or missing as `{field, code, message}`,
and `preview` shows where a sample photo and clip would go for any setup, saved
or not, made by the real planner. The settings screen is built on those two:
it marks the field the engine names and shows the engine's example, and holds
no rule of its own. The folders are drawn as a tree of the working drive: the
tree is the example paths of `preview` laid out as folders, with the names that
are settings typed in place, the day folder (`folders.day_folder`) among them,
with the choice of camera folders under it. `day_folder`, `project_folder` and
`project_subfolders` are in the example so that the screen never has to guess
which folder is which. The two file
name patterns are not in the tree: a file gets its name whichever folder it
goes to, so they have their own part above it ("1. File names"), each with the
engine's example for a file of a given day. A camera's folder is drawn as
"Camera A" or "Camera B" with the name the engine gives it as the example: the
name is what the camera writes in its files (a model code, such as CAM-B200), and
Muninn keeps no list of the names cameras are sold under.

Marked photos of a card already culled go straight into the To Import folder
(`import.picks_by_month` puts them in a month folder inside it instead). The
folder of one field backup is named by `folders.card_backup_folder`.

Renaming is switched on or off per kind (`names.rename_photos`,
`names.rename_videos`); off, a file keeps the name the camera gave it. The
small files that travel with a photo or a clip always take its name. The XML
a camera writes next to a clip is that clip's file on any card (an XML of the
clip's name in the clip's folder, alone or followed by `M` and two digits);
it travels only when `names.keep_clip_xml` is on, and left on the card it
does not hold back "Safe to format".

Clips arrive in the Videos Inbox: `folders.videos_inbox`, then
`folders.to_organize`, then one folder per day and, as the settings say, per
camera. An import asks nothing about a project and never writes in a project
folder (decision 35).

A project folder is made on request (`Engine.project_folder`, the method
`project_folder`, `muninn project`): a folder at the top of the working drive
named by the pattern `folders.month_folder`, made empty with its two folders,
`folders.lightroom` and `folders.project_videos`. The three names take the
same words: the date, and `{project}`, a word typed for each folder. It may be
left empty: what joined it to the date is dropped. When one of them holds a
day (`{dd}` or `{yyyymmdd}`) the day is real and chosen: the engine says how
many days the month has and which one it took, today unless another was sent
(decision 39). A "/" in the name puts the project folder inside another
folder: the engine's name is then a path inside the drive, the folders above
are made with it, and the project folders are found where the name puts them
(decision 40). `config.month_folder_parts` makes the name,
`planner.project_subfolders` the two folders and those the settings add
(`folders.project_extra`, decision 41), with the words of your own
(`folders.project_words`, decision 42, filled by `config.fill_folder_part`), and
`config.month_folder_levels` and `any_month_folder_levels` say where project
folders lie, as one regular expression per folder on the way down, which
`Engine._project_folders` follows. A name that is taken is refused, nothing is
ever replaced. `folders.project_folders` false means there are none: nothing can be
made, and `reconcile` then looks for a moved file in every folder at the top
of the working drive except the card backups, instead of the inboxes and the
project folders.

Data folder (settings, ledger, receipts): `~/Library/Application Support/PTL
Muninn` on macOS, `~/.ptl-muninn` elsewhere, or `--data-dir`. Until 1.0.2 it was
`~/Pictures/PTLMuninn`: `datafolder.DataFolder` moves it once, when the window
starts the engine (decision 60). It copies Muninn's own files (with the ledger's
`-wal` file, never the folder as a whole) beside the new place under a temporary
name, compares each with the original, opens the copy, points the runs to their
receipts, then names it in one step. What was copied is noted in the new ledger
(`moved_from`). The next process renames the old folder, if everything in it is
in that note, unchanged. The command line moves nothing: `current()` gives it the
folder in use. A data folder that does not open is `HistoryUnavailable` (code
`history`), raised by `Ledger` with what `look_at` sees of the folder;
`new_history` starts an empty one.

## How a file is known (the ledger)

- A file is identified by its **content**: size plus a fingerprint of three
  64 KB samples (the whole file when small). Its name never decides anything.
- After a copy, its full SHA-256 is recorded too.
- Each file has **copies** (role: working, field backup, seeded; state:
  verified, unverified, missing, cleared, failed, replaced) and possibly a
  **decision** (cleared, left out). `replaced` is the copy of an edit file (an
  XMP) that is no longer where it was written: a photo app rewrites those, so
  it is not counted as missing. A `seeded` copy is `unverified`: a photo the
  working drive already held, known by its content sample only ("a quick
  look"). `confirm_copies` reads it and the card's file in full: identical, it
  becomes a `working` copy that is `verified`; there and not identical, it is
  `failed` and the card's file is new again for the plan.
- "Already imported" means: this content has a copy the ledger knows **and**
  that copy can be seen on the working drive now.
- Photos that were on the working drive before Muninn are learned by reading
  its project folders and its two inboxes once (`learn`). A project folder
  Muninn made is empty and is never asked to be read. The plan asks for it first while
  such folders are unread. They are known by sample only: enough to not offer
  them again, not enough to count as a checked copy.
- Each copy records its drive's ID and where its folder sits inside that drive,
  so it is found wherever the drive is mounted.

## How a copy is made

For every file, in this order:

1. Check the card is still the same card and the drive the same drive (disk ID).
2. Write to a hidden temporary file next to the final place.
3. Flush it all the way to the drive.
4. Read it back **from the destination drive** and compare SHA-256 with what
   was read from the card.
5. Note "checked" in the journal, then give the file its final name without
   ever replacing an existing file, keep the camera's file time.
6. Note "done" and record the copy.

A wrong copy is thrown away and made again once; if it is wrong twice the file
is reported as failed and never gets its name.

## The backup drive

The settings name at most two drives: the working drive, and a **backup
drive** (decision 34). The card can be copied as it is, a carbon copy, onto
the backup drive: `plan` with the mode `field_backup` and the option
`to: "backup"`, into `Card Backups/<date> <card name>` there. It is a run of
its own, made from the card, with its own journal and receipt, so it is
resumed and checked like any other, and when the card comes back only what is
new on it is copied. The engine refuses it when the backup drive is the
working drive or a folder on the same disk (`Engine.backup_on_working`).

With `import.backup_layout` set to `import` (decision 49), the same run takes
instead the files that are on the working drive, each from the card to the
place its run gave it there (`Engine._import_place_finder`, from
`items.dest_rel`; `planner._plan_import_copy`): the same folders and names, so
a FreeFileSync mirror of the working drive finds them in place. A file never
imported is not copied; a file already there with the same content is taken
as the copy; one with other content is kept and ours gets the next free name.
The run says `layout: "import"`, and `card_copy.layout` says which copy the
window offers.

After a run onto the working drive, the result says whether that copy is now
wanted (`card_copy`: the setting `import.backup_card`, ask, always or never,
and whether the backup drive is connected). The window does what it says.
Muninn does nothing else with a second drive: it keeps no archive, and it
does not follow a photo once it is imported.

## How an interruption is survived

Every run is a row in `sessions` and every file a row in `items`
(`planned → copying → verified → done`), written before and after each step
with SQLite in WAL mode, `synchronous=FULL`.

- **Drive pulled, drive full**: the run stops as `interrupted`.
- **Crash, force quit, power cut**: the next start finds the run still marked
  running by a dead process and offers it.
- **Resume** goes through the items that are not done: removes the leftover
  temporary file, adopts a file that was checked and named just before the
  stop, copies the rest.
- A new plan of the same card is refused until the cut short run is continued
  or given up.

## Safe to format

Strict by design: the answer is "no" unless it can be proven "yes" right now.
For every photo, clip and unknown file on the card: either your recorded
decision not to keep it, or both of these (decision 34):

- a copy that was read back and found identical **when the card was brought
  in**, on a drive that is not the backup drive. What happened to that file
  since (a cull, a move, an edit) is not looked at, and the working drive does
  not have to be connected;
- a copy on **the backup drive** (the card as it is, or the import's files in
  the same folders, decision 49), made by Muninn, checked then, and seen there
  at the moment of asking.

The report counts the files left out by a recorded decision
(`counts.not_kept`), and the panel names them, so a card is never called safe
without saying what has no copy. A backup drive that is away is said as such
(`backup_away`), not as a missing copy. See [DECISIONS.md](DECISIONS.md) for
what does and does not count.

The report also lists the drives of the settings (`places`): for each one,
how many of the files to keep have their checked copy there, out of how many.
The count uses the same tests as the verdict (decision 26), so the drawing of
the drives never says more than the sentence under it.

## The room on both drives

`Engine.room` (decision 43) answers, for a card that was read, how much each
way of bringing it in needs and whether it fits: a clean import (with the
answers given so far) and a field backup on the working drive, the copy of
the card on the backup drive (`card_copy`), or of what the import brings in
(`import_copy`, decision 49). It builds the same plans a run would use and
writes nothing; `plan_needs_bytes` adds up what a plan copies and `room_fits`
keeps 256 MB free. The window asks it when a card is read and draws a line
under the two boxes for each way that does not fit (`RoomLine` in
`Screens.swift`), and the drive's free space in the header turns amber.
Nothing is refused because of it: a run still stops at its own question about
room when it is planned.

## With no card: the inbox

`Engine.overview` needs no card and no scan. It counts the files that are in
the three folders of the inbox now, and the clips that wait in the Videos
Inbox (`videos_inbox`), and says how far the cull is for the
imports that still have photos there: how many wait, were kept, were cleared,
and where the kept ones are. With `look` it first runs `reconcile`, which only
updates the ledger. `clear_rest` moves what is left in To Cull to To delete.

## Importing into a project

With `import.ask_where` on (decision 45; the default since decision 56),
`Engine.plan` puts a `where` need first for a clean import whose
`PlanOptions.into` is not answered. `into` is
`""` for the main inbox or a folder of the working drive, checked by
`Engine._inside_drive` (on the drive, there, not the inboxes or the card
backups). `Engine._target` says where the photos and the clips go in it: a
`Photos Inbox` at its top for the photos, with the To Cull and To Import
folders of the main inbox (decision 57), or the project's photo folder
(`folders.lightroom`) when `import.project_photos` is `photo_folder` and the
project has both its folders (decision 46), and the folder of
`folders.project_videos` for the clips, or a `Videos Inbox` at its top. Both
are found inside the project by the same patterns that find project folders
(`any_month_folder_levels`). Copying into the photo folder is the same copy
as everywhere: a name already taken gets another, nothing is replaced. The
menu is a row of the folder tree in the settings (`ProjectPhotos`, kind
`.photos`). `build_plan`
takes those paths (`into`): `_plan_clean_import` files the photos in the
project's Photos Inbox (`into["inbox"]`) exactly as in the main one, with the
same question about culling, or sends them all to the photo folder with no
question when `into["inbox"]` is None, and sends the clips to their folder;
the rest of the plan, the copy and the checks are the same.

The ledger keeps where each run went in the run's options (`sessions.options`,
`into`). `Engine.projects` lists the project folders (those of the settings,
and any folder an import went into), the last imported into first. The home
rows (`overview.projects`) add up the photos and clips of the runs into each
project after the run noted by `project_done` (a note `project_done:<folder>`
holding the last run's id; Undo puts back the one before). `_sorted` leaves
these runs out, so "how far the cull is" stays about the main inbox. The
window shows the question (`WhereQuestion`), the list (`PickScreen`, with a
search and an `NSOpenPanel` for any other folder), "Create and import" (the
"New project folder" screen with `projectForImport`), and the home rows with
"Mark as done" and Undo (`ProjectRow`, `DoneToast`), all in `Projects.swift`.

## The window

`app/` is a Swift package (SwiftUI, macOS 14+, no other package). It holds no
import logic: every number on screen is the engine's, and every sentence is
built from the engine's codes and counts.

| file | what it holds |
| --- | --- |
| `EngineClient.swift` | finds a Python and the engine (the app's own Python when it carries one, and then no other), runs its start test (`StartTest`, which says why a Python failed), starts `muninn serve`, sends requests, hands back answers and events |
| `Report.swift` | "Report a problem": the address of the GitHub form, filled with the version, macOS, the Mac and, from the failure screen, what went wrong (`Report`), and the Help menu's item |
| `AppModel.swift` | which screen is shown, the engine's last answers, one method per button, the draft of the settings screen, and `Sentences`, which turns the engine's codes into words |
| `Screens.swift` | the header with the gear button, the "Starting" screen, and the screens of the card flow |
| `Home.swift` | the screens with no card in: the inbox with its three folders and where the kept photos went (`HomeScreen`), the question before "Clear the rest" (`ClearScreen`), and "New project folder" (`ProjectScreen`: a word, a month from the engine's list, a day when the engine says the names hold one, and the folder as the engine names it while it is typed, drawn with the folders it lies in). `CardFoot` puts the same button, "Eject card" and the line about the folder that was made under a card at rest: the card screen and the screen after a run. The model remembers the screen the button was on and comes back to it |
| `Pictures.swift` | the picture pieces the screens share: the box of one kind of file with its big number and its lines, an answer drawn as a picture with its numbers, the small drawings (card, photo, folder, stars), a line with a sign, the steps of a copy as round signs, a folder to open with its count, a drive with its check or its plus, the same drive as a column that says what it holds of the card and what it lacks (`PlaceColumn`, two of them side by side in "Safe copies"; the working drive's column also has the row of the files it already held, with the button that compares them), a tile with a sign over a question (`IconTile`), an answer as a row with where the photos go (`RowAnswer`), a tinted box with a sign for what must be seen (`Notice`), and the two layout helpers `Lifted` and `Fits` |
| `Welcome.swift` | the welcome screen (shown once, and again from the settings) |
| `Projects.swift` | importing into a project: "Where should this card go?" (`WhereQuestion`), the list of project folders with a search and Finder (`PickScreen`), the home rows with "Hide for now" and Undo (`ProjectRow`, `DoneToast`; the engine's `project_done`) |
| `DiskImagePicture.swift` | the picture behind the window of the disk image people download (`PTLMuninn --dmg-background`) |
| `SettingsScreen.swift` | the two drives, what the backup drive gets (the card as it is, or each import in the same folders) and when it is copied, the words between braces, the file names (per kind, a switch "Rename on import" and, while it is on, the box to type how with the engine's example under it), the tree of the working drive (the words between braces inside its box, folders typed in place, the engine's example under each pattern, the choice of camera folders, the Videos Inbox, the project folder with its two folders, the folders added to every new one, the words of your own, "In a project, photos go to" (`ProjectPhotos`) and the choice of having project folders at all), what a clean import takes (with "Ask where to import") (what makes a photo a rated or marked one, older photos and videos, the XML files of clips, under a line that says a field backup takes the whole card), the language |
| `Raven.swift` | the raven, the card and the drive drawn from the icon's outlines: the short flight on the starting screen, the progress bar of a copy (`RavenBar`, drawn by `BarPicture`, following the engine through `BarFlight`), and the turn round the card or the drive while it is read (`RavenOrbit`); the last two draw the welcome's raven |
| `Pacing.swift` | made-up words of the engine in the rhythm of a real copy (`EngineFeed`), for the films and `--pacing`, the trial that measures how evenly the moving ravens are drawn |
| `Landing.swift` | the landing page's pictures and films (`--landing`), with their made-up card and drives |
| `RavenCharacter.swift` | the welcome's raven for the other screens: `RavenFigure` and `RavenSprite` draw a `RavenPose` anywhere (Muninn's amber or Huginn's honey gold, facing either way), `RavenPose.flying` and `.perched` make its poses, `RavenWings` its beats and glides; what became of the card (`DoneOutcome`), the card of the done screen with its badge (`DoneMark`, `DoneCard`), and the raven's flight from one place to a perch (`RavenLanding`) |
| `RavenStage.swift` | the director: which raven moment plays now (`RavenStage`), where the screens' cards, drives, inbox and logo are (`.ravenPlace`, `RavenPlaces`), Huginn's memory (`DuetCheck`, `DuetLedger`), and the one layer over the window that draws every raven but the welcome's, the bar's and the reading circle's (`RavenLayer`) |
| `RavenActs.swift` | the moments themselves, each a pure function of time: perches, takeoff, home to the rune (`HomeFlight`, `SealGlow`, `LogoGeometry`), Huginn and Muninn (`PairFlight`), the flight to the card being read from a perch, the air or the logo (`ReadingFlight`, `OrbitPath`), the logo's play, the perched moments (hop, glance, sleep, waking) and the feather (`FeatherFall`) |
| `RavenPerch.swift` | where his feet may be on each picture (`Perch`: the flat of a card's top edge, the inbox tile), the moments on a perch (a hop along the edge, the nod, a look into the inbox or toward the projects, a look at a card he knows), the flight round the picture from its edge (`EdgeFlight`), the guardian's circle from where he stands (`PerchLoop`), the way out of the logo after an eject (`LogoDeparture`) and onto the card's screen from the flight round it (`OrbitLanding`) |
| `RavenCheck.swift` | `--raven-check`, the rules of every moment checked without a window, and `--raven-trial`, the raven measured in a real window |
| `RavenFilms.swift` | `--film` with `MUNINN_FILM_ONLY=raven`: every raven moment as a 60 fps film, from made-up screens |
| `WelcomeRaven.swift` | the welcome's film (`WelcomeRavenFlight`): the raven of the logo leaves the card, lands on the drive, looks at you and blinks, flies back and is the rune again. The pose of each moment (`RavenPose`), the raven in parts cut from the logo's outline (`RavenRig`), and where the card, the drive and the arc are (`WelcomeStage`) |
| `L10n.swift` | reads the sentences, picks the plural form, keeps the chosen language |
| `Theme.swift` | the PTL dark palette, the button styles, how dates and sizes are written |
| `MuninnApp.swift` | the app itself and its menu ("Check for Updates…"); quitting closes the engine's stdin, which ends it cleanly |
| `Updates.swift` | Sparkle's updater (`Updates`, started only in an app that has a feed and a key), the menu item, and the trials without a person (`--update-trial`) |
| `Install.swift` | "Move Muninn to your Applications folder?" (`MoveScreen`) and the move itself (`Install`): the real place of the app, the copy, the Trash, the relaunch, the eject |
| `CardSwitch.swift` | "Open Muninn when a memory card goes in": the switch as macOS has it, the choice Muninn remembers, what each start puts back (`CardSwitch`), and its check on a double of macOS (`--card-switch-check`) |
| `Croak.swift` | the raven's croak when a card is done: when it is earned (`Croak.earned`), the switch in Settings, More, kept in the app's own defaults, and the sound (`Resources/raven-croak.wav`) |
| `Awake.swift` | keeps the Mac from going to sleep by itself during a copy, a comparison or the first reading of the working drive (`Awake`), and its check, which also asks macOS what it holds (`--awake-check`) |
| `../MuninnCards/main.swift` | the card watcher, a program of its own (`Contents/MacOS/muninn-cards`), below |
| `SelfTest.swift`, `Snapshots.swift` | the two ways to check the window without a person (below) |

**The window's size.** The window opens at 720 by 820 points, can be resized
and zoomed, and is never smaller than 560 by 640. A screen stays a column of
at most 860 points in the middle of a wider window (`RootView.usual`, `least`
and `widest`). The pictures are drawn at the opening size.

**Where a screen sits.** `Page` lays out every screen of the card flow: the
title, the content, then the buttons right under the content, centered, the
one that goes on at the right. A screen shorter than the window sits a little
above the middle (`Lifted`, two fifths of the free height above it), so a
bigger window never opens a band between the content and the buttons. Content
that can be taller than the window is wrapped in `Fits`, which scrolls only
then. The settings form is the one screen with Back and Save at the two edges.

**First start.** Welcome (once per Mac, and again from the settings), then, if
the engine reports that the settings are not ready, the settings screen in
first-setup mode, as two screens. "Step 1: Choose your drives": the working drive is
marked in amber and Continue stays off until it is chosen and connected; the
backup drive can stay on None. Then "Step 2:
Choose your structure": the file names and the tree, filled in from the
engine's defaults, to edit or to leave as they are. There is no list of configurations in the window
(decision 19). After that the gear button opens all of it on one screen, with
the language, from anywhere. There "1. File
names" and "2. Folder structure" start folded (`AppModel.folded`); a part
with something to correct opens by itself.

**Seeing the setup again.** "See the welcome and the setup again" in the
settings walks through the welcome and the two setup screens with the current
settings (`AppModel.tour`). It saves nothing unless Save is pressed, keeps
what was being edited on the settings screen, and never changes whether the
welcome was already seen.

**The free space of each drive** is said under its pill in the header ("1.24 TB
free"), on the card screen and the done screen only: from the drive's `free`
in `drives`, or the same drive in `room`, and only for a drive that is
connected and whose number is known (`AppModel.freeSpace`). `drives` is asked
again after each run and when those two screens open, so no number is kept for
a drive that went away and nothing polls. It is amber when that drive lacks
room for a way the screen offers (`AppModel.lacksRoom`, from `room`); the
sentence that says so stays in the screen.

**The card flow.** The card screen shows the amber card over its title (as
large as the window allows, left out in a small window), a box for photos and
a box for videos (`summary.by_kind`), then the ways to bring the card in:
Clean import first, then Field backup, then "New project folder". A box says
nothing under its number when it has nothing to add, and the older photos say
"You can review these photos during Clean import." when the engine's plan
asks about them (`needs` holds `old_photos`). After Clean
import the engine's questions come one screen each, in the engine's order:
the older photos (a warning title with their count, the question, two picture
answers with the files each one brings in, `files_coming` and
`files_coming_with_old`, and one button that opens the days and turns into
"Hide details and answer"; "No" also sends `remember_skip`),
whether the card was already culled (two rows, each with the count going
to each inbox folder). Nothing is asked about a project. A number shown
in bold is written `**{n}**` in its sentence.

**The copying screen** shows the files done as one big number, the photos
and videos of the plan under it, the raven's bar, and the three steps (Copy,
Check, Name) as round signs, the current one lit from the engine's `phase`.

**The done screen** is drawn from two answers of the engine. `run.folders`
gives one row per folder the run filled, with its photos, videos and files:
the title adds them up and names the drive, and a click on a row opens that folder (the window
joins `root` and `path`, nothing else). `safe_to_format.places` gives one
drawing per drive: a check when it holds a checked copy of every file to keep,
"161 of 633" when it holds some, "No copy yet", or "Not connected". The verdict is a box with a shield,
green for "Safe to format" and amber for "Don't format the card yet"; a file
that could not be copied gets an amber box of its own above the folders
(`FailedFiles`). Its "Show files" opens a list that scrolls past three files:
each file's name, where it is on the card, and why, from the run's `failures`
(the engine's code in the window's language, or the engine's own sentence when
the code is not one the window knows; the full message as a tooltip). Failures
are counted over the import and the copy of the card that followed it. When the screen has much to say (three
folders, or a file that failed), the drives are drawn small with their words
beside them; the card screen with nothing new does the same.

Above the title stands the card of the logo with a badge (`DoneMark`), and
the raven on it. What the badge says comes from the engine
(`AppModel.doneOutcome`): a green shield only when `safe_to_format` says safe;
an amber triangle when a file failed anywhere in the sequence; an hourglass
while files known by a quick look wait to be compared; otherwise an amber
shield, a copy still to make. With much to say, or a failure, the card is
drawn small beside the title and the raven stands over the title's line, so
nothing scrolls because of it. `ViewThatFits` picks the largest card that
fits (`Lifted` says how tall its screen would be when asked).

**The copy of the card.** When the settings name a backup drive, the done
screen follows the run's `card_copy`: with "always" and the drive connected
the copy starts by itself (`AppModel.startCardCopy`), with "ask" a box offers
it (`CardCopy`), with "never" nothing is said after an import. When the drive
is away the box asks for it and looks for it until it is plugged in. After
the copy, the done screen keeps what the import did (`AppModel.before`) and
adds the folders of the copy on the backup drive. With the import's folders
(`AppModel.copiesImport`, decision 49) the box, its button and the done
screen say "the imported files" instead of "the card". The card screen with nothing
new offers the same box for as long as the backup drive lacks files of the
card (`AppModel.lacksCardCopy`, from the engine's counts). The screen names
the drive a run writes to (`AppModel.targetName`), from the run's `to`.

**Words.** `app/Resources/Localizable.xcstrings` holds every sentence, with a
note for the translator. `t("key", ["n": 3, "drive": name])` fills the named
placeholders. `app/check_strings.py` runs at each build: it fails when the
code asks for a sentence that is missing, when a sentence is no longer used,
when a sentence lacks one of the seven languages, when a translation changes
a placeholder or lacks a plural form, or when it holds an em dash.
`python3 app/check_strings.py --report` shows how much of each language is
done.

**Errors, in the chosen language** (decision 55). The window never shows the
engine's English sentence, nor what macOS says in its own language. A drive
of the settings that is not connected is named (`failure.away.*`, from
`volume_not_found` and `details.drive`). Any other error is said by
`Failures` (`Failures.swift`): first the case the engine names with
`details.ui_reason` (a list the window trusts, docs/PROTOCOL.md), then the
first of `details.issues` as the settings screen says it, then the code, and
`failure.ui.unknown` for the rest (`internal`, `bad_request`, `error`, a code
it does not know, an error of an older run with no code). The failure screen
folds the code and the English message away under "Technical details", and
offers Settings when the code is `volume_not_found`, `volume_mismatch`,
`config` or `not_permitted`. When Muninn's own data does not open (`history`,
decision 60) the screen has a title of its own and offers "Start with a new
history" when the engine says `can_start_new`. When macOS refused a folder (`not_permitted`,
decision 59) it names the folder from `details.path` (or says that the
technical details give the step, when Python gave none) and adds "Open Privacy
& Security", which opens System Settings at Files & Folders (`Privacy`); the
settings row of that drive, the screen that waits for a card (a refused drive,
or a card in `sources.refused`) and a run that macOS stopped say it the same
way. Beside "Technical details" stands "Report a problem" (decision 58),
also in the Help menu: it opens the GitHub form in the browser, filled with
the version, macOS and the Mac, and from the failure screen with the sentence
and the technical details (`Report`, cut to 1,500 characters); the app sends
nothing itself. For `own_python` the technical details also name the Python
that was started and the last lines it wrote (`Failures.extra`). "Nothing on the card was changed" is said only when a card was
being read. The same table says why a stopped run stopped when `stop.*` has
no sentence for its code, what is wrong with saved settings, a drive's problem
on the screen that waits for a card (`problem_code`, `problem_reason`), and
why one file failed (`FileFailure`: `failure.ui.file_unknown` for a file with
no word, its English reason only in the tooltip, under "Technical details").
An eject, a move to Applications or opening on a card that macOS refused
says `failure.ui.eject`, `.move` or `.auto_open`; macOS's own reason goes to
standard error. `PTLMuninn --failure-check` holds every case to its
sentence, in the seven languages.

Pierre approved the English on 2026-12-09, and every sentence was then
brought up to date in all seven languages (306 sentences on 2026-12-09). A new or changed
sentence now comes with its six translations in the same change (see
`CLAUDE.md`). A language that falls under nine tenths would be shown as
coming. A new sentence should reuse the words already chosen for the same
things, so the screens stay consistent:

| English | fr | es | de | ja | zh-Hans | pt-BR |
|---|---|---|---|---|---|---|
| Field backup | Sauvegarde terrain | Volcado completo | Kartensicherung | 丸ごとバックアップ | 整卡备份 | Backup completo |
| Clean import | Import propre | Importación limpia | Sauberer Import | 整理して読み込み | 整理导入 | Importação limpa |
| Safe to format | Formatage sans risque | Es seguro formatear | Sicher formatierbar | フォーマットしても安全 | 可以安全格式化 | Seguro para formatar |
| Working drive | disque de travail | disco de trabajo | Arbeitslaufwerk | 作業用ドライブ | 工作硬盘 | disco de trabalho |
| Backup drive | disque de sauvegarde | disco de copia de seguridad | Sicherungslaufwerk | バックアップ用ドライブ | 备份硬盘 | disco de backup |
| Final folder | dossier définitif | carpeta definitiva | Zielordner | 保存先のフォルダ | 最终文件夹 | pasta definitiva |
| Project folder | dossier de projet | carpeta de proyecto | Projektordner | プロジェクトフォルダ | 项目文件夹 | pasta de projeto |
| Sidecar file | fichier annexe | archivo complementario | Begleitdatei | サイドカーファイル | 附属文件 | arquivo complementar |
| Pick | retenue | elegida | Auswahl | 採用 | 精选 | escolhida |
| Culling | tri | selección | aussortieren | 選別 | 选片 | seleção |
| Inbox | dossier d’arrivée | carpeta de entrada | Eingang | インボックス | 收件箱 | pasta de entrada |
| Main inbox | dossier d’arrivée principal | carpeta de entrada principal | allgemeiner Eingang | メインのインボックス | 主收件箱 | pasta de entrada principal |
| Older photos | photos plus anciennes | fotos anteriores | ältere Fotos | 以前の写真 | 较早的照片 | fotos anteriores |
| Rated or marked | notées ou marquées | valoradas o marcadas | bewertet oder markiert | 評価またはマーク済み | 已评分或标记 | avaliadas ou marcadas |
| A quick look (a file known by a sample of its content) | coup d’œil rapide | vistazo rápido | kurzer Blick | 簡易チェック | 快速识别 | olhada rápida |
| Compared in full (with the card) | comparé en entier | comparado por completo | vollständig verglichen | 完全に照合 | 完整比对 | comparado por inteiro |
| Clear inbox (Culling done): a move to To delete, never an erase | Écarter le reste (tri terminé) | Apartar el resto (selección hecha) | Rest beiseitelegen (aussortiert) | 残りを片付ける（選別完了） | 移走其余（选片完成） | Separar o resto (seleção feita) |
| The Applications folder, as Finder names it | Applications | Aplicaciones | Programme | 「アプリケーション」 | “应用程序” | Aplicativos |
| The Trash, as Finder names it | Corbeille | Papelera | Papierkorb | ゴミ箱 | 废纸篓 | Lixo |
| Disk image | image disque | imagen de disco | Disk-Image | ディスクイメージ | 磁盘映像 | imagem de disco |

French uses vous, Spanish (Spain) and German use tú and du, Portuguese uses
você. Since Pierre's review of 2026-12-13, an action or an instruction is said
with an infinitive in French, Spanish and Brazilian Portuguese ("Connecter
GEKO 1-1…", "Insérer une carte"), and in German as an infinitive with the verb
at the end ("Laufwerk anschließen"); Japanese keeps short labels and polite
guidance, Simplified Chinese direct verbs with no needless pronoun. Questions,
descriptions and the safety warnings keep their natural form, and French keeps
vous where it speaks to the person. French text gets a narrow no-break space before ? ! ; and a no-break
space before : and inside « ». Folder names (`To Cull`, `Photos Inbox`) stay
as the user typed them, in every language.

The day column of the earlier shots table measures the longest date as the
chosen language writes it ("27 de nov. de 2025", "2025年11月27日"), with 92
points as the least.

**With no card, the window is on the inbox.** While a card is on screen and
nothing runs (the card screen, a question about it, the done screen, or the
settings opened from one of them), `AppModel.leaveIfCardGone` asks the engine
`source_present` every second and a half, and at once when the Mac says a
drive went away. When the card that was read is gone, or another one took its
place, the window shows the inbox; settings that were open stay open and lead
to the inbox when closed. "Eject card" on a card that is already gone does the
same. A run, a reading of the working drive and a stop that waits for the card
are left alone: they say what happened and what to do. A card pulled out while
it is read leads to the inbox too, unless the card is still listed, in which
case the failure says why it could not be read.

**Photos the working drive already held.** The engine counts the files of
the card that the working drive only knows by a quick look
(`counts.quick_look`, and a reason of that name). The working drive's column
of "Safe copies" shows them on a row of their own, with a small button under
it, "Compare with the card". `AppModel.compare` asks `confirm_copies` and
shows the screen `comparing` (`ComparingScreen`): how many are done, the
raven, and "Cancel", which keeps what was compared so far. Then the window is
back where the click was made, with a line that says what was found. When
some files are not the card's, the engine no longer counts them as imported:
the plan is asked again and the card screen shows them as new, with a line
that says why. A card pulled out leads to the inbox; a working drive pulled
out is said on the screen the click came from. While the row and its button
are shown, `CardCopy` is drawn `brief` (its question and its button), so the
screen still fits in every language.

**A click is always answered.** `AppModel.busy` names the button that was
pressed while the engine works: that button shows a spinner, the others dim.

**The raven.** On the progress bar of a copy it flies from the card to the
drive and makes one loop as the copy passes the middle (`RavenBar`). It is the
welcome's raven seen from above: a few beats, each a little longer or shorter
than the last, then a glide with the wings held out (`RavenWings`: rounds of
6, 4 and 7 beats with glides of 0.85, 0.6 and 1 second, about 11 seconds in
all). Beating and gliding are one movement: the beat slows into the pose of the
glide and leaves it by a slow first stroke down, so the wings never change
speed at once. The feather tips follow a moment late; a slow roll from side to
side, a small lift after each downstroke, and a lean into the loop. The loop
takes 1.8 seconds, leaves the bar and comes back to it slowly, and is a little
lower than it was, clear of the words above.

**The bar between two words of the engine** (`BarFlight`, decision 52). The
engine says how far a copy is about every 80 ms (`PROGRESS_EVERY`). The bar
and its raven show one value that follows what was said as a weight on a
spring that never bounces: about a tenth of a second behind a steady copy, a
little looser when the words come further apart, so it glides from one to the
next. It never passes what the engine said and never guesses ahead: when the
copy waits, it comes to rest on the last word. A file copied again takes it
back. Each copy or comparison has its own (`AppModel.transfer`), and a window
not looked at shows exactly the last word, with no loop for a middle passed
unseen. The counters under the title are the engine's own numbers.

**Sixty pictures a second, of the picture only.** The bar's line and raven are
one `Canvas` (`BarPicture`), and the reading screens' raven one `RavenFigure`:
only they are drawn again, at most 60 times a second (`Pacing.interval`), on a
monotonic clock (`FilmClock`) that counts only while they move. The rest of the
screen is drawn when the engine speaks, as before. The bar's raven tells the
window where it is by writing it into a shared object (`RavenSpot`), not
through a preference, so nothing else is drawn again for it. While a card or
the working drive is read it flies round a big drawing of it (`RavenOrbit`),
faster on the way down, slower on the way up, leaning into both ends. Both
move only while the window can be seen and the app is in front; with Reduce
Motion on they are still and the bar follows the engine word by word.

**One director for the raven's moments** (`RavenStage`, decision 53). The
screens mark where their card, drives, inbox tile and logo are
(`.ravenPlace`, and `.ravenInbox` with what waits there, `.ravenCard` with
whether the card is one he knows); one layer over the window (`RavenLayer`),
taking no click but on the raven itself, draws whatever the director says
plays now: a landing, Huginn and Muninn, the flight home to the logo on an
eject, the rest there and the way out to the screen's perch, the inbox's
guardian, the flight to the card being read, the raven standing at rest on
his perch, his hops and small moments. The logo is his home and the pictures
his perches (decision 54); what he does by himself next is one one-shot
wake-up (`RavenStage.nextWake`), never a clock. `RootView` tells the director what happened (a new screen,
a confirmed eject, a cleared inbox, the pointer, a click); the director never
asks the engine anything. The window may show the new screen to the layer
before the director hears of the change; the director keeps what the layer
saw on the screen it left (`RavenStage.left`), so either order plays the same
moment. Its moments and rules are in `docs/RAVEN_ANIMATIONS.md` and
`docs/RAVEN_EASTER_EGGS.md`.

**From the copy to the done screen** (about two seconds). The bar's raven
says where it is (`RavenSpot`, in the window's points, kept without
redrawing the window). When the screen goes from a copy to the done screen,
the director starts a landing, drawn by `RavenLayer`: the raven climbs from the end
of the bar, turns, comes down on the card from above and to the right (once
round a circle first when the card is safe), spreads its wings and tail to
brake, puts its feet out, lands on the card's top edge, sinks on its legs,
folds its wings, turns its head to you, tilts it and blinks, then stands still
as one picture. Calm when a copy is still to make, restrained while files
wait to be compared, no play when files failed. The done screen is there and
can be used from the first moment. With Reduce Motion on, the window hidden or
the app behind another, the raven simply stands on the card; a new screen ends
a landing at once, and a landing never plays again on an unrelated change.

**The inbox** shows only the folders that hold something (a photo, a clip, a
sidecar or any other file); the empty ones wait behind "Show empty folders"
(`QuietDisclosure`), which is only there when one is empty. A To delete that
holds files is always shown. With nothing left to sort, here or in a project,
after photos were kept or put aside, the title is "All caught up"; with
nothing at all, "Inbox empty".

**The welcome's raven** (`WelcomeRaven.swift`, decision 50). A ten second
film in the welcome's picture, the same 420 by 128 points as before: the rune
glows in the card, opens its wings and flies the dotted arc, lighting it,
lands on the drive's top edge and turns to the side, folds its wings while
the drive warms to amber and its light goes green, turns its head to you,
tilts it and blinks, looks back at the card, crouches and flies back, and is
the rune in the card again at 5.9 seconds. From 6.7 seconds the picture is
the logo, still; the last picture and the first are the same picture.

- `RavenPose(t)` gives every value of one moment from the time alone: where
  the raven is on the arc, its heading, the wing beat (the tips a moment
  late), how far it has turned from seen from above to seen from the side
  (`profile`), the wings folded, the tail spread, the legs, the dip on
  landing, the head turned, tilted, the eyes shut. From 6.7 seconds it is the
  pose of time 0 exactly.
- `RavenRig` cuts the logo's outline (`Raven.outline`) into head, body,
  tail and two wings along its own landmarks, so that drawn together they are
  the rune line for line. Each part has a side view with the same number of
  curves (the raven standing, facing the card: long heavy beak, flat crown,
  thick neck, the tail long), and turns into it point by point round the
  joint it hangs from. The wings stay the logo's own: swept with
  `Raven.moved` in flight, raised as the raven turns, then folded along the
  back; the far one is drawn behind with a thin gap of the background, so it
  never melts into the head. The head turns toward you as a ball until the
  face is to the front (the far eye comes round and both eyes end whole), and
  settles a little into the shoulders as it turns. Once it turns, the beak is
  its own shape: a solid cut into slices along it (`beakSlices`, each with the
  rounded, broad-topped section `beakSection`), turned with the head and seen
  as the outline round all its slices (`hull`). So it is one shape all the way:
  the profile beak, shortening a little later than the skull turns, to a
  broad-topped wedge that tapers down to its tip seen from the front, a little
  darker than the amber (`beakShade`). The head's own outline then closes
  across the beak's base, inside it, so no second beak is ever seen. A neck part (`neckPlain`, `neckProfile`,
  `neckFront`) keeps the head on the body: standing, the throat runs smoothly
  into the chest and the nape into the back; turned, it fills out from the
  sides of the skull to the chest and the back, so the neck never thins to a
  stalk. One darker feather marks the folded wing, and the feet stay on the
  drive's edge while the body dips.
- `WelcomeStage` places the card and the drive where the welcome always had
  them, the rune's middle, and the raven's place on the drive: its feet on
  the drive's top edge, either side of its middle.
- `WelcomeRavenFlight` draws the moment of a monotonic clock (`FilmClock`,
  on `CACurrentMediaTime`) that starts at 0 each time the welcome is shown.
  `TimelineView` redraws it at most 60 times a second while the raven moves,
  and is paused from 6.7 to 10 seconds: one wait, then the film again. It
  stops while the app is in the background, while the window is hidden or
  in the Dock, and when the welcome goes; it then goes on from where it was.
  With Reduce Motion on it is one still picture: the raven in flight over
  the arc, no glow, no timer. The picture cannot be clicked and VoiceOver
  does not read it. A change of language draws the window again, and the
  film starts over.
- `still` (the pictures) draws one moment: 0.14 (the raven in flight) for
  `01-welcome.png`, 0.35 (looking at you) for `welcome-glance.png`.
- The welcome's own timing is `RavenPose.init(_:on:)`; `RavenPose()` is the
  rune at rest, from which `RavenCharacter.swift` makes the other screens'
  poses. The welcome's pictures stayed identical when the raven was shared.

`app/build.sh` puts the window, the engine, the profiles and the sentences
into `app/build/PTL Muninn.app`. The app uses the Mac's Python (3.11 or newer)
and ExifTool from Homebrew. `--card <folder>` makes it read a folder laid out
like a card instead of looking for a card.

`app/package.sh` makes the app people download from it: the same window, built
for Apple Silicon and Intel, with Python 3.14 (`Contents/MacOS/muninn-engine`,
its compiled modules in `Contents/Frameworks`, its library in
`Contents/Resources/python`) and ExifTool (`Contents/Resources/exiftool`)
inside, signed with the hardened runtime, notarized, in a disk image whose
window `DiskImagePicture.swift` draws (`PTLMuninn --dmg-background <folder>`).
`EngineLocation` starts that Python when it is there, with `PYTHONHOME`
on the app's library and the app's ExifTool first in `PATH`; a build of
`app/build.sh` has none of it and finds the Mac's Python as before. Every
Python first passes a start test (`StartTest`, off the window's thread): it
must run and be 3.11 or newer within 60 seconds, and when it fails the test
keeps how it ended (an exit status, a signal, no answer) and the last 2,000
characters of its standard error. When the app's own Python fails it, no
other Python is tried (decision 58): the error `own_python` carries the
reason to the failure screen. Every step,
and how to publish, is in [RELEASING.md](RELEASING.md).

### Windows desktop integration

The Tauri window has four fixed actions for the bundled Windows helper in
`desktop/src-tauri/windows.py`. Status reads the current user's startup entry.
Enabling it starts one background process using pythonw. Disabling it or
uninstalling removes the entry, which tells the process to exit. Every two
seconds it compares local drive letters and volume serials. On an arrival the
engine's list_sources filters out working and backup drives using an in-memory
ledger. Only the window can initiate an import.

The fourth helper action checks GitHub release metadata in previews. A preview
only links to the releases page. The window asks the native app for its version
and whether the build has an updater key. With a key, the native Tauri updater
checks the project's Windows feed. After confirmation it checks the offer again,
downloads and verifies the installer and its signed version before handing off
to NSIS. The page supplies only the accepted version. See docs/RELEASING.md.

### The croak when a card is done

As the done screen comes up, `AppModel` plays the croak once if every run of
the operation (the import, and the copy of the card that followed it by
itself) is `completed` with nothing failed and nothing left, and
`safe_to_format` names nothing `unreadable` on the card; a field backup
counts too (decision 62). With "Always", it comes after the copy, not between
the two. Any other end is silent. `AppModel.croak` is set by the real window
only: pictures are silent, and `--selftest` counts the croaks and fails when
the number is not the one the runs earned. `--raven-check` holds the rule and
the sound file to what is said here.

### Awake during a copy

`AppModel` holds `Awake` around `run` and `resume` (the copy to the backup
drive that follows by itself runs inside the import's hold), `confirm_copies`
and `learn`, and lets it go when they end, well or not (decision 63). It is
one `beginActivity(.userInitiated)` of macOS however many works are nested,
and it ends with the app if the app quits. `--selftest` fails when a copy runs
without it, or when it is still held after the end.

### Opening when a card goes in

macOS cannot open an app when a drive is plugged in. The app carries a second,
small program for it, `muninn-cards` (`app/Sources/MuninnCards`), and
`Contents/Library/LaunchAgents/com.pierretlambert.muninn.cards.plist`, which
tells macOS how to start it. The switch in Settings, More, registers it with
`SMAppService.agent` or takes it away, at once, like the language: it belongs
to this Mac and macOS keeps it, so it is not in `settings.json`, and the
switch reads it back from macOS (System Settings can turn it off; the screen
then says so and opens System Settings).

macOS can forget it when the app is replaced by a newer one, so `CardSwitch`
also keeps the choice in the app's own defaults (`opensOnCard`, with the build
and the place of the app) and looks at each start (decision 61): on for macOS
and this build already registered, nothing; on, and a new build, the watcher is
taken away and registered again, as Apple asks when its program changed; lost,
and the person had it on, the same; off in Muninn or in System Settings,
nothing. Versions before 1.0.3 kept no choice: for them, a watcher that macOS
still runs (`launchctl print`) says it was on. Only the app in Applications, or
the one the switch was turned on in, does this; a trial never does. The log has
one line per start (subsystem `com.pierretlambert.muninn`, category `cards`).

macOS starts the watcher at login. It waits for a mount
(`NSWorkspace.didMountNotification`, which reaches a program without a
window), and when the drive is on this Mac, is not the startup disk, and holds
a DCIM folder or `PRIVATE/M4ROOT` at its top (the engine's own rule,
`cards.looks_like_card`), it opens the app it is in, or brings it to the
front. It reads the names at the top of the drive and nothing else; the
window then asks the engine about the card as always. A card in the Mac's own
slot counts. `muninn-cards --check FOLDER` says what it would do with a
folder; `--dry-run` and `--app` are for trials, and a `MUNINN_DATA_DIR` it is
given goes on to the window, so a trial never opens the window on a real
ledger. `build.sh` and `package.sh` put it in the app and sign it
(`com.pierretlambert.muninn.cards`).

### Updates and the move to Applications

The app people download carries Sparkle (`Contents/Frameworks/Sparkle.framework`)
and, in its Info.plist, the feed and the public key it checks updates with
(decisions 47 and 48). `app/package.sh` writes both from
`app/packaging/update.env`, with `MuninnOffersMove`; `app/build.sh` alone
writes none of them, so the app it builds neither looks for updates nor offers
to move. `app/publish.sh` signs each disk image with the private key (Sparkle's
`sign_update`) and sends `appcast.xml`, written by `app/packaging/appcast.py`
from the version, the build number, the signature and the version's section of
`CHANGELOG.md`, with the release.

When it opens, the app first asks whether it should move itself
(`Install.offers`: a downloaded app, outside `/Applications` and
`~/Applications`, in a place not declined before). The question is a screen of
its own, `.move`, shown before the engine starts. Moving copies the app beside
its new place under a hidden name, gives the copy its final name once it is
whole, then quits; a small shell started from the app waits for it to end,
opens the copy, and ejects the disk image (`hdiutil detach`). Only once the
app stays where it is does it start the updater, which then checks once a day
in the background and asks before installing. The install itself happens when
the app quits, as Sparkle always does.

### How the window is checked

- `PTLMuninn --snapshot <folder> [--language fr]` draws every screen with
  made-up answers into PNG files, and `--film <folder>` writes the four
  animations as GIF files (the welcome's whole film, ten seconds, and
  `welcome-glance.png`, the moment it looks at you). `MUNINN_FILM_ONLY=welcome`
  writes only the welcome's; `MUNINN_FILM_FPS=60` draws it at another pace,
  `MUNINN_FILM_FRAMES=<folder>` keeps every picture, and
  `MUNINN_FILM_CLOSE=4` adds the welcome's picture alone, 4 pixels a point, in
  `welcome-close/`, for a closer look. `MUNINN_FILM_AT=2.9,3.24,3.33` writes only
  that picture at those seconds (`welcome-at-2.90.png`, at the size of
  `MUNINN_FILM_CLOSE`, 4 if not given), in a moment, for stills of one pose.
  `MUNINN_FILM_ONLY=smooth` writes `copying-60fps.mp4`: a copy at 60 pictures
  a second fed with made-up words of the engine in its real rhythm, uneven on a
  slow stretch, with three waits (`EngineFeed.film`), then the landing; beside
  it `copying-60fps.csv`, what was said and what the bar showed, picture by
  picture, and `copying-60fps-as-before.mp4`, its first twelve seconds with the
  bar drawn word by word, to compare.
  `docs/screens/` holds the last set. Look at them
  after any change to a screen, and in each language once it is translated:
  this is how to see that a longer sentence still fits.
- `PTLMuninn --landing <folder>` draws the pictures and films of the landing page with
  the window's own screens and raven, and made-up answers that name no real drive: a
  "Working SSD" ("SSD de travail" in French), a "Backup SSD", a "Camera card" of 412
  photos and 18 clips, Lisbon and Moorea
  (`Landing.swift`). The films come out as numbered pictures, 30 a second, in
  `frames/`, for MP4 and WebM files; `MUNINN_LANDING_ONLY=hero,inbox` makes only those.
  English unless `--language` is given. It reads no card and writes only in `<folder>`.
- `PTLMuninn --failure-check` gives every error case (a code, its details) to
  `Failures` and checks the sentence it picks, then says each in the seven
  languages with no value left out. It opens no window and writes nothing.
- `PTLMuninn --card-switch-check` holds the memory card switch to its rules
  through updates, restarts and refusals, on a double of macOS. It registers
  nothing.
- `PTLMuninn --awake-check` holds "awake during a copy" to its rules on a
  double, then asks macOS what it really keeps from happening: the sleep of the
  Mac, not of the screen, and nothing once it is let go.
- `PTLMuninn --pacing [seconds]` checks the bar against made-up words of the
  engine (never ahead, never back, its largest move per picture), then opens
  the smallest window on the copying screen for a few seconds each: 60
  pictures a second, at most 50, as fast as the screen, and hidden. It prints
  how evenly the pictures came and the share of a processor used. It reads no
  card and writes nothing.
- `PTLMuninn --selftest --card F --pull-card [eject|settings]` waits on the
  card screen (or on the done screen after `--do`) until the folder F is gone,
  and fails unless the window then shows the inbox. Whoever runs it renames
  the scratch folder or unmounts the trial disk image; the trial never touches
  the card.
- `PTLMuninn --selftest --card F [--learn] --compare [--cancel-after N]`
  clicks "Compare with the card" on a scratch setup (it needs
  `MUNINN_DATA_DIR`) and says what the window shows after: the line, what is
  left to compare, the plan and the safe copies.
- `PTLMuninn --selftest --home [--clear]` tries the screens with no card in,
  on a scratch setup that was imported to before: it says what the inbox
  holds, then does "Clear the rest".
- `PTLMuninn --selftest [--card F] [--do clean_import|field_backup]` drives
  `AppModel`, the same code the buttons call, against a real engine and prints
  what each screen would show. `--welcome` starts from the welcome screen.
  When a setup is needed, `--working F` and `--backup-drive F` choose a folder
  for each drive and `--backup-card ask|always|never` when the card is copied,
  as a person would on the setup screen. The backup drive must be on another
  disk than the working folder: a scratch disk image, named with
  `--trial-volume`. `--card-copy` clicks "Copy the card" on the done screen (to try another
  layout, apply a profile to the scratch data folder first with
  `muninn --data-dir D setup --profile example`). `--cancel-after N`
  presses Cancel then Continue, `--resume-when-back` waits for a pulled drive
  and continues. With
  `--do` it refuses any destination under `/Volumes` unless
  `--trial-volume NAME` names it, and needs `MUNINN_DATA_DIR`, so a trial
  never lands on a real drive or in the real ledger.
- Pictures and trials never change what the real app remembers (the language,
  the welcome screen already seen).
- `MUNINN_WINDOW_SNAPSHOT=<file>` makes the running app draw its own window
  into a file after six seconds, with a text file beside it that lists the
  window's frame, its three title bar buttons and whether it can be resized.

## The window for Windows and Linux

`desktop/` holds one window for both systems, a page in a small Tauri app. It drives
the same engine through the same protocol and takes its sentences from the Mac app's
`Localizable.xcstrings`; the few that name the Mac are said otherwise in
`desktop/strings.json`. See `desktop/README.md`.
