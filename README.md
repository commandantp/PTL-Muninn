<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="branding/muninn-icon/E-rune-in-a-glowing-card/logo/PTL-Muninn-logo-white-text.png">
    <img alt="PTL Muninn" src="branding/muninn-icon/E-rune-in-a-glowing-card/logo/PTL-Muninn-logo-navy-text.png" width="360">
  </picture>
</p>

<p align="center">
  <b>A Mac app that copies your camera's memory card, checks every file,<br>and tells you honestly when the card is safe to format.</b>
</p>

<p align="center">
  <a href="#install">Install</a> ·
  <a href="#how-to-use-it">How to use it</a> ·
  <a href="#things-to-know-before-you-trust-it-with-your-photos">Limitations</a> ·
  <a href="#roadmap">Roadmap</a> ·
  <a href="https://github.com/commandantp/PTL-Muninn/issues/new?template=bug_report.yml">Report a problem</a> ·
  <a href="#contributing">Contributing</a> ·
  <a href="https://go.pierretlambert.com/muninn-coffee">Buy me a coffee ☕️</a>
</p>

<p align="center">
  <img src="docs/screens/10-card.png" width="32%" alt="A card is read: what is new on it, and the two ways to bring it in">
  <img src="docs/screens/18-done-safe.png" width="32%" alt="The import is done: where the files went, and Safe to format">
  <img src="docs/screens/31-inbox-to-cull.png" width="32%" alt="With no card in: the photos to cull and the videos to organize">
</p>

Named after Muninn, one of Odin's two ravens, whose name means "memory".

## Why

The card is full, the trip is not over, and you need to know one thing: can I
format it? Dragging files in the Finder does not tell you whether every copy is
good, which photos you already imported last week, or whether your backup holds
everything. Muninn checks all of that for you, and it says "Don't format the
card yet" until it can prove otherwise.

## What it does

- **Reads the card and never writes to it.** The card is opened read-only.
- **Shows what is new.** Photos and videos you already imported are recognized
  by their content, not their name, so a renamed file is still known.
- **Two ways to bring a card in:**
  - **Clean import.** New photos go to `Photos Inbox/To Cull`, renamed with
    their date (`20261204-IMG_1234.DNG`). If you already rated photos in the
    camera, those can go straight to `To Import`. Videos go to
    `Videos Inbox/To Organize/<day>/<camera>`. Sidecar files (XMP, WAV and
    others) travel with their photo or clip.
  - **Field backup.** The whole card, copied as it is, into
    `Card Backups/<date> <card name>`. Handy on a trip when you want a safe copy
    now and will sort later. When the same card comes back, only the new files
    are copied.
- **Checks every copy.** Each file is written, flushed to the drive, read back
  from the destination and compared with the card (SHA-256) before it gets its
  final name. A bad copy is made again once. If it fails twice, it is reported,
  never hidden.
- **Copies the card to your backup drive.** After an import, the card is copied
  to a second drive, by itself or when you say so (a setting: ask, always or
  never). Either the card as it is, in `Card Backups`, or the files of the
  import in the same folders and names as on the working drive, so a mirror
  (FreeFileSync, for example) of the working drive onto the backup drive finds
  them already in place.
- **Says when the card is safe to format,** and only then: every photo and video
  of the card has a checked copy on your working drive and a checked copy on
  your backup drive that Muninn can see right now.
- **Survives interruptions.** Pull the card or the drive, quit the app, or lose
  power in the middle of a copy: nothing is lost or doubled, and Muninn offers
  to continue where it stopped.
- **Keeps the Mac awake during a copy.** The screen can turn off, but the Mac
  does not go to sleep by itself before the last file is checked. Closing the
  lid still puts it to sleep.
- **Asks instead of guessing.** If the card still holds photos from days you
  already imported that you never brought in, Muninn asks whether you want
  them. If it finds a file it does not know, it names it.
- **Helps after the import.** With no card in, the window shows your inbox:
  photos to cull, photos to import, videos to organize. "Clear the rest" moves
  what is left in `To Cull` to `To delete`. It moves files, it never erases them.
- **Makes project folders when you ask.** "New project folder" creates an empty
  folder such as `2026-12-00-Lisbon`, with a `Photos/RAW` folder and a `Videos`
  folder inside, from the home screen or while a card is in. An import writes
  into it only when you send the card there (see below). Your project folders
  follow your own template:
  - a name with the date as you like it (`{yy}{mm}{dd}`, a real day of your
    choice) and a `/` to put each one inside another folder, such as one per
    year (`{yyyy}/{yy}{mm}{dd}-{project}`);
  - as many folders inside as you want, such as `EXPORTS` or
    `PROJECT FILES/MUSIC`, made empty in every new project folder;
  - words of your own, such as `{client}` or `{site}`: add them in the
    settings, and "New project folder" asks for each one, filled with what you
    typed last time. A word left empty is left out of the name.

  A template like `{YY}{MM}{DD}_{PROJECT}_{CLIENT}_{SITE}` works as written,
  capitals included.
- **Imports where it is needed.** Each clean import asks where the card goes: the project you used last time
  (already chosen, so it stays two clicks), the main inbox, another project
  folder, or a new one made on the spot. In the project, the photos wait in a
  `Photos Inbox` of their own, with the same To Cull and To Import folders as
  the main inbox, or go straight into its photo folder if you choose so
  (Muninn then only adds new files there), and the clips go into its video
  folder. The home screen lists the projects that got
  new files until you hide them for now. Turn "Ask where to import" off in
  the settings and everything goes to the main inbox, with no question.
- **Fits your layout.** Folder names, file name patterns, what counts as a pick
  (stars, color labels, the pick flag, photos protected in the camera) and
  how videos are split by camera are all settings.
- **Opens when a card goes in, if you like.** With "Open Muninn when a memory
  card goes in" on (Settings, More), a small helper of the app waits for a
  drive with a camera's DCIM folder, of any size, and opens Muninn. Your other
  drives do not open it. macOS lists it among the items allowed in the
  background, and it can be turned off there too.
- **Shows the room on both drives** before you choose, and says when a drive
  is too small for the import, a field backup or the copy of the card.
- **Speaks seven languages:** English, French, Spanish, German, Japanese,
  Simplified Chinese and Brazilian Portuguese.
- **Has a raven for company.** The raven of the logo waits on the card, flies
  along the copy, lands on the card when the import is done, and flies home
  into the logo once the card is ejected. It never says anything the checks
  did not, never gets in the way of a click, and with Reduce Motion it does
  not move at all.

## Where your files go

With the default settings (every name below can be changed):

```
Working drive
├── Photos Inbox
│   ├── To Cull              new photos, renamed: 20261204-IMG_1234.DNG
│   ├── To Import            photos you already rated or marked in the camera
│   └── To delete            what "Clear the rest" moved out of To Cull
├── Videos Inbox
│   └── To Organize
│       └── 2026-12-04
│           └── CAM-B200     one folder per camera
├── Card Backups
│   └── 2026-12-04 Camera card   a field backup: the card as it is
└── 2026-12-00-Lisbon            a project folder, made only when you ask
    ├── Photos/RAW               for the photos you keep (Muninn adds here only if you choose)
    ├── Videos                   clips of an import sent to this project
    └── Photos Inbox             photos of an import sent here, to cull

Backup drive
└── Card Backups
    └── 2026-12-04 Camera card   the card as it is, checked

Backup drive, set to "Each import, in the same folders"
├── Photos Inbox/To Cull         the same folders and names as on the working drive
└── Videos Inbox/To Organize     each file copied from the card and checked
```

If you mirror the working drive onto the backup drive with FreeFileSync,
choose "Each import, in the same folders" and mirror top folder onto top
folder. A mirror deletes what is only on the backup drive, older card copies
in `Card Backups` included.

## What Muninn never does

- It never writes to your memory card.
- It never erases a photo. "Clear" means "move to `To delete`", and you empty
  that folder yourself.
- It never replaces a file that is already there.
- It never writes into your Lightroom folder and never touches a photo catalog.
  The one exception is yours to choose: an import you send into a project can
  add its photos to that project's photo folder, new files only.
- It never sends anything about your photos, cards, drives or settings. The
  one thing it asks the internet, once a day in the app you download, is
  whether a newer version is out (see Updates below); you can turn that off.

## Install

**Windows x64 preview.** See the [desktop build and testing notes](desktop/README.md).
The instructions below are for macOS.

Download **[PTL-Muninn.dmg](https://github.com/commandantp/PTL-Muninn/releases/latest/download/PTL-Muninn.dmg)**
from the latest release, open it and drag PTL Muninn into Applications. The app
is signed and notarized by Apple, runs on Apple Silicon and Intel, and carries
its own Python and ExifTool: there is nothing else to install. If you open it
straight from the disk image or from Downloads instead, Muninn offers to move
itself into Applications, then opens again from there and ejects the disk image.

**You need:**

- A Mac with macOS 14 Sonoma or newer.
- A **working drive**, where your photos are imported and edited. A second,
  **backup drive** is strongly recommended: without one, Muninn never says
  "Safe to format".

The first time, macOS asks whether Muninn may read removable volumes. Allow it:
that is how Muninn sees your cards. If your working drive is a folder in
Documents, on the Desktop, in Downloads or on a network drive, macOS asks about
that folder too, once, when you choose it. Allow that as well.

**If you clicked "Don't Allow",** macOS remembers it, even after you delete and
reinstall Muninn, and does not ask again. Muninn then names the folder it could
not open and has a button to the right place: open System Settings, Privacy &
Security, Files & Folders, and turn on PTL Muninn. If it is not listed there,
turn it on in Full Disk Access.

**If it does not install or open,** or shows an error you don't understand,
please [report it with this form](https://github.com/commandantp/PTL-Muninn/issues/new?template=bug_report.yml).
Copy the exact message (or drag a screenshot in), and give your macOS version
and your Mac's model. Posting needs a free GitHub account.

### Build it yourself

To build the app from this repository instead, which takes a few minutes, you
also need Python 3.11 or newer and [ExifTool](https://exiftool.org). The Python
that comes with macOS is version 3.9, which is too old.

1. Install Apple's command line tools:
   ```bash
   xcode-select --install
   ```
2. Install [Homebrew](https://brew.sh), then Python and ExifTool:
   ```bash
   brew install python exiftool
   ```
3. Download this repository and build the app:
   ```bash
   git clone https://github.com/commandantp/PTL-Muninn.git
   cd PTL-Muninn
   app/build.sh
   ```
4. Drag `app/build/PTL Muninn.app` into your Applications folder and open it.

### Updates

The app you download looks for a newer version once a day, on this
repository's GitHub releases, and asks before installing it. You can check at
once with **PTL Muninn, Check for Updates…**, or turn the daily check off in
Settings, More. Every update is signed: Muninn refuses one that was not made
by its author. The check sends GitHub what any download does (your Mac's
address and the request), and nothing about your photos or drives. An app you
build yourself never checks: build again to update it.

## How to use it

**The first time**

1. **Choose your drives.** The working drive is required. The backup drive can
   be left on "None" and added later.
2. **Choose your structure.** File names and folders, filled in with the
   defaults above. Change them or keep them. Everything can be changed later
   with the gear button, along with the language.
3. **Put a card in.** Muninn offers to read what is already on your working
   drive (its inboxes and project folders) so that photos you imported before
   are not offered again. Reading writes nothing.

Later, in the settings (the gear button): "Ask where to import" (Settings, 3)
can be turned off to send every clean import to the main inbox without a
question, "In a project, photos go to" (Settings, 2) says where its photos
land, and "Open Muninn when a memory card goes in" (Settings, More) opens the
app for you. "Play a raven's croak when a card is done", there too, can be
turned off.

**Each card**

1. Put the card in. Muninn reads it and shows **New on this card**: the new
   photos and videos, what is already imported, and what is older. Under it,
   the free room on the working drive and the backup drive, with a warning if
   a drive is too small.
2. Choose **Clean import** or **Field backup**. Nothing is copied before you
   choose.
3. For a clean import, Muninn first asks **Where should this card go?**
   (unless "Ask where to import" is off): the project of your last import (chosen
   already), the main inbox, another project, or a new project folder made on
   the spot.
4. Muninn may then ask up to two questions: whether to bring in older photos
   it never saw, and, if some photos are already rated or marked, whether you
   already culled this card in the camera (not asked for a project, where
   every photo goes to the same folder).
5. Watch the copy. Each file is copied, checked, then named.
6. The last screen lists the folders that were filled (click one to open it in
   the Finder), starts or offers the copy to the backup drive, and gives the
   verdict: **Safe to format** or **Don't format the card yet**, with the
   reason.
7. Eject the card. The window goes back to your inbox, with a row for each
   project that got new files. Click **Hide for now** once you have culled it.

**Where Muninn keeps its own files.** Its settings, its ledger (a small database
of every file it has seen and every copy it made) and a receipt for each run
are in `~/Library/Application Support/PTL Muninn`. **Show data folder**, in
Settings, under More, opens it in the Finder (the Library folder is hidden by
default). To remove Muninn, delete the app and that folder. Your photos are never
stored there.

Until version 1.0.2 that folder was `~/Pictures/PTLMuninn`. Version 1.0.3 moves
what is in it by itself, then renames it "PTLMuninn (old, safe to delete)", unless
it holds anything that is not Muninn's.

## Things to know before you trust it with your photos

Muninn is new (version 1.0). I built it and tested it with my own cards and
with early testers. Treat it like any new tool that handles your photos: for
the first few cards, keep your usual copy as well and look at the result.

- **"Safe to format" needs the backup drive plugged in.** Muninn checks the copy
  on the backup drive at the moment you ask. With that drive at home, it says
  "Don't format the card yet", on purpose. With no backup drive in the
  settings, it never says safe.
- **After the import, Muninn does not watch your working drive.** Culling,
  moving or editing photos there does not change the verdict, by design. The
  other side of this: if you delete a photo from the working drive by mistake
  and the backup drive still has it, Muninn still says safe, and after you
  format the card that photo exists only on the backup drive.
- **Muninn does not follow a cull inside a project.** A project stays on the
  home screen until you hide it for now; the next import into it brings it
  back. How far the cull is, on the home screen, counts the main inbox only.
- **Photos sent straight into a project's photo folder are already there.**
  If you chose that setting, import them in Lightroom with Add, not Move, or
  Lightroom may make duplicates.
- **Only files on connected drives count.** Muninn does not read Lightroom,
  Capture One or any other catalog, and a cloud copy never counts as a copy.
- **Dates come from the camera's clock.** If the camera's clock is wrong, the
  file names and day folders will be too. A file with no date uses its file
  time, and the screen says so.
- **The working drive is read once.** Photos you add there later with another
  tool are not known to Muninn, so a card that still holds them would offer
  them again. `muninn seed <folder>` reads a folder again.
- **One card at a time.** With two cards connected, Muninn takes the first one
  it finds.
- **No undo yet.** Each run writes a receipt that lists every file it created.
- **Mac only**, for now.

## Roadmap

Ideas, not promises. If one matters to you, open an issue or send a pull
request.

- **A Windows version (and Linux).** The engine is plain Python with no
  third-party packages, and everything specific to one system lives in one file:
  `engine/muninn/platform/macos.py`, and `windows.py` beside it. The engine runs
  on Windows from a terminal, and `linux.py` is its adapter for Linux. A first
  window for both is in [`desktop/`](desktop/README.md), tried with real cards on Windows,
  not yet on Linux. The window only talks to the engine through a documented
  protocol ([PROTOCOL.md](docs/PROTOCOL.md)), so any toolkit can drive it.
- Choosing between two cards.
- Undoing a run from its receipt.
- Reading a photo catalog as a hint only (it would never count as a copy).
- Trying more cameras.
- More languages.

## Make it your own

Fork it, change it, use it your way. A personal setup is a profile, not code:
[`profiles/example.json`](profiles/example.json) shows a layout that differs
from the defaults (other folder names, other file names, other drives). You can
also change all of it from the settings screen without touching a file.

If you publish your own version, keep it open source under the same license
([GPL-3.0](LICENSE)), and please give it another name and icon, so people know
which one they are using.

## Contributing

Contributions are welcome: bug reports, reports on cameras that work or don't,
translations, a Windows adapter, fixes.

- **Found a bug?** [Report it with this form](https://github.com/commandantp/PTL-Muninn/issues/new?template=bug_report.yml): what you
  did, what you expected, what the screen said, your macOS version, your Mac
  and your camera model. Please don't attach your ledger or receipts: they
  list your file names and folders.
- **Want to change the code?** Read [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
  and [CLAUDE.md](CLAUDE.md) first. The rules that matter most:
  - Never write to a memory card, never erase a photo, never write into the
    Lightroom folder (except the one setting, decision 46, which only adds).
  - Nothing personal in the engine: drive names, folders and paths belong in
    profiles.
  - Mac-specific code stays in `engine/muninn/platform/macos.py`. The rest of
    the engine uses only the Python standard library.
  - The window holds no import logic. It asks the engine.
  - A change to copying, the ledger, the plan or "Safe to format" comes with a
    test for the failure it guards against. The six guarantee test files are
    the contract: don't weaken them to make a change pass.
- **Translations** live in `app/Resources/Localizable.xcstrings`.
  `python3 app/check_strings.py --report` shows what each language still lacks.

## For developers

| folder | what |
| --- | --- |
| `engine/` | the Python engine (`muninn` package) and its tests. Works without the window |
| `app/` | the SwiftUI window, which talks to the engine |
| `profiles/` | setups as JSON, one file per person |
| `docs/` | [architecture](docs/ARCHITECTURE.md), [decisions](docs/DECISIONS.md), [protocol](docs/PROTOCOL.md), [ideas set aside](docs/FUTURE.md), [pictures of every screen](docs/screens). What changed in each version: [CHANGELOG.md](CHANGELOG.md) |
| `branding/` | the icon and the logo |

**The engine, from a terminal.** It needs Python 3.11 or newer and, for dates
and ratings, ExifTool.

```bash
cd engine
uv venv && uv pip install -e ".[dev]"
.venv/bin/python -m pytest
.venv/bin/python -m muninn --help
```

`muninn plan` is a dry run: it reads the card and says where every file would
go, and writes nothing. `import --yes` and `backup --yes` copy, `safe` says
whether the card can be formatted, and `resume` continues a run that was cut
short. `--into FOLDER` sends a clean import into a project folder of the
working drive (`--into ""` for the main inbox). To try it without touching a real drive, give `--data-dir` a scratch
folder and use a profile whose `working_drive` is a `path` instead of a drive
name.

**The app.** `app/build.sh` builds `app/build/PTL Muninn.app`, with the window,
the engine, the profiles and `muninn-cards` (the small helper that opens
Muninn when a card goes in) in one bundle. `--card <folder>` makes it read a
folder laid out like a card instead of a real card, and `--snapshot <folder>`
draws every screen into PNG files.

**The download.** `app/package.sh` builds the app that carries its own Python
and ExifTool, for Apple Silicon and Intel, signs and notarizes it, and puts it
in a disk image. `app/publish.sh` attaches the disk image to a GitHub release.
See [docs/RELEASING.md](docs/RELEASING.md).

**The guarantees, and where they are tested:**

| guarantee | tests |
| --- | --- |
| A personal setup is a profile, not another app | `engine/tests/test_profile.py` |
| A drive pulled mid-transfer loses nothing | `engine/tests/test_guarantee_unplug.py` |
| A new photo is never taken for an imported one | `engine/tests/test_guarantee_identity.py` |
| An import cut by a crash is recovered | `engine/tests/test_guarantee_crash.py` |
| Checksums verify the files on the destination | `engine/tests/test_guarantee_checksums.py` |
| "Safe to format" needs a checked copy on the backup drive | `engine/tests/test_guarantee_safe_to_format.py` |

## Support

Something not working? [Report a problem](https://github.com/commandantp/PTL-Muninn/issues/new?template=bug_report.yml).

Muninn is free. If it saves you a card, or an evening, you can
[buy me a coffee ☕️](https://go.pierretlambert.com/muninn-coffee).

## License

Copyright (C) 2026 Pierre T. Lambert. Muninn is free software under the
[GNU General Public License v3.0](LICENSE). Use it, copy it, change it, share
it. If you share a changed version, share its source code under the same
license, so it stays open for everyone.

## Credits

Made by Pierre T. Lambert, with love. Dates and ratings are read with
[ExifTool](https://exiftool.org) by Phil Harvey. Updates come through
[Sparkle](https://sparkle-project.org). The croak is
[a raven of Yellowstone](https://www.nps.gov/yell/learn/photosmultimedia/sounds-raven.htm),
recorded by David Restivo, National Park Service (public domain).
