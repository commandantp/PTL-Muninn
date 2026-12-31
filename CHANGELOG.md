# Changelog

What changed in PTL Muninn, newest first.

## Unreleased

- The desktop inbox links to photos in their final folders. Settings show
  the engine's camera and project examples, and offer a problem report.
- Replay the welcome and two setup screens from desktop Settings without
  losing unsaved choices. The ten-second flight uses the Mac logo and timing.
- Windows release builds can install signed updates after confirmation.
  Preview builds still link to GitHub for manual installation.
- Windows can open Muninn when a card appears and check for new Windows
  installers on GitHub. Both options start off. The desktop raven now follows
  reading and copying, with support for reduced motion.

- **A window for Windows and Linux**, in `desktop/`: the same engine, the same
  steps and the same seven languages as on the Mac. TabouretLudique tried it on
  Windows 11 with two real memory cards; on Linux it has not yet been tried
  with one.
- **On Windows and Linux, the computer stays awake while files are copied**,
  resumed or compared. The screen may still turn off, and closing the lid of a
  laptop still puts it to sleep.

## 1.0.4 (2026-12-31)

- **A file the card cannot describe now keeps the card from being called safe
  to format.** On a damaged card, asking for a file's size or date can fail.
  Before, Muninn left such a file out without a word, and "Safe to format"
  could say yes although that photo had never been copied. Now Muninn says
  that a file on the card could not be read, and the card is not safe to
  format. Found and fixed by @TabouretLudique.
- **Muninn croaks when a card is done.** A short raven's call, once every file
  was copied and checked, and after the copy to the backup drive when that
  copy starts by itself. If a file could not be read or copied, or the import
  stopped, it stays silent. A switch in Settings, under More, turns it off.
- **The Mac stays awake during a copy.** Before, a Mac left alone could go to
  sleep in the middle of a long import, and the copy waited until it woke up.
  The screen still turns off as usual, and closing the lid still puts the Mac
  to sleep. Suggested by @sebus066.
- **A file without a date no longer stops the copy of a card.** Cameras leave
  some of their own files undated, and on some systems one of them was enough
  to stop everything. Fixed by @TabouretLudique.
- **The engine runs on Windows, from a terminal.** There is no app for Windows
  yet. This first step is by @TabouretLudique, with two smaller fixes: the
  command goes on when a file's name has letters its output cannot write, and
  ExifTool no longer shares the input the window writes to.

## 1.0.3 (2026-12-21)

- **Muninn now keeps its settings and history in the standard Mac location.
  Nothing to do.** They were in a folder named PTLMuninn in Pictures. The first
  time this version opens, it copies them to Library, Application Support, and
  checks the copy before using it. The time after, the old folder is renamed
  "PTLMuninn (old, safe to delete)". If you put anything else in that folder,
  it keeps its name and nothing in it is touched. Your photos are not affected.
- **When Muninn can't open its import history, it says so.** Before, the
  window said only "That did not work", with "unable to open database file" in
  the technical details. Now it says that your photos are not affected, and
  offers to try again or to start with a new history. Nothing is erased, and
  your settings are kept when they can be read. The technical details say what
  Muninn could and could not do in that folder.
- **"Open Muninn when a memory card goes in" stays on after an update.** macOS
  keeps that switch, and could forget it when the app was replaced by a newer
  one. Muninn now remembers your choice and turns it back on by itself. If you
  turned it off, in Muninn or in System Settings, it stays off.
- **Show data folder**, in Settings, under More, shows that folder in the
  Finder.

## 1.0.2 (2026-12-18)

- **When macOS does not let Muninn open a folder, Muninn tells you which one,
  and where to allow it.** Before, a working drive in Documents, on the
  Desktop or in Downloads that macOS kept closed gave only "That did not
  work", with "Operation not permitted" in the technical details, or looked
  like a drive that was not connected, and a card macOS kept closed was not
  seen at all. Now Muninn names the folder or the card, says where to turn it
  on (System Settings, Privacy & Security, Files & Folders, or Full Disk
  Access), and has a button that opens that place. An import that macOS stops
  can be continued once it is allowed. macOS's questions about your folders
  are also clearer, in the seven languages.
- **When the Python inside Muninn cannot start, Muninn says why.** Before,
  Muninn then looked for another Python on the Mac and, finding none, only
  said that Python 3.11 or later was missing; on a Mac without Apple's
  developer tools, macOS could even offer to install them. Now the window says
  that the Python inside Muninn could not start, and its technical details
  give the reason: how it ended and the last lines it wrote. No other Python
  is tried and no macOS dialog opens.
- **Report a problem.** Beside "Technical details" on the failure screen, and
  in the Help menu: it opens the form to report a problem on GitHub in your
  browser, with Muninn's version, macOS and your Mac already filled in, and on
  the failure screen the message and its technical details. Muninn sends
  nothing itself: you read the form, add to it, and post it.

## 1.0.1 (2026-12-14)

- **A project's Photos Inbox has To Cull and To Import, like the main one.**
  An import into a project put its photos at the top of the project's Photos
  Inbox. They now go to its To Cull folder, and when the card has rated or
  marked photos, Muninn asks whether it was already culled, as for the main
  inbox: if so, those photos wait in the project's To Import folder. Photos
  sent straight into the project's photo folder are not affected. Photos an
  earlier import left at the top of a project's Photos Inbox stay where they
  are.

## 1.0.0 (2026-12-14)

- **Muninn asks where each card goes, from the start.** "Ask where to import"
  is now on by default: after Clean import, Muninn asks **Where should this
  card go?** with the project of your last import chosen already. Turn it off
  in Settings, 3 to send everything to the main inbox without a question.
  Settings you saved before keep their choice.
- **The raven goes home when the card is ejected.** Once macOS has ejected
  the card, the raven takes off, flies back to the header and becomes the
  logo again, and a golden light goes once round its card. After a short
  rest there it flies out again to the inbox, or to the card that waits.
  Nothing plays if the eject failed or the card was pulled out, and nothing
  in the window waits for it.
- **The raven stands on the inbox.** Whenever the inbox shows, with work
  waiting or all caught up, the raven is already there. When your own "Clear
  the rest" or "Hide for now" leaves nothing to do (also the last project when
  you work in projects only), it makes one small circle over the inbox and
  lands again.
- **The raven waits with you.** It stands on the gray card while Muninn waits
  for a card and flies from there to the card being read, then lands on the
  card's picture, and, like any raven, has a few habits of its own.
- **A card with nothing new shows the card too**, above its title, with the
  raven on it. What the screen says about copies and formatting is unchanged.
- With Reduce Motion on, every raven simply stands where it would land.
- **A drive that is not connected is named, in your language.** When the
  working drive or the backup drive is away, the screen says which one, and
  offers to plug it in or change it in Settings, with a Settings button.
- The settings no longer explain how to set up a FreeFileSync mirror.
- **Every error is said in your language.** A card that is missing or another
  card in its place, two drives with one name, a project folder that cannot be
  used, settings that cannot be read: each has its own sentence in all seven
  languages, with Settings beside Try again where Settings can set it right.
  The engine's own words fold away under "Technical details", for a report.
- **The six translations were reviewed** by Pierre: clearer, shorter actions
  across the welcome, the setup, the card, the inbox and the settings.

- **The copy's bar glides.** The bar and its raven now move at sixty pictures
  a second and follow the copy smoothly between two words of the engine,
  never ahead of what is copied; when the copy waits, they wait. The raven's
  wings go from beating to gliding without a jerk, and its loop half way is a
  little softer and clear of the words above it.
- **The raven lands on the card when a copy ends.** It leaves the copy's bar,
  flies to the card above the done screen's title, lands on its top edge,
  folds its wings and looks at you. The card's badge says what became of it:
  green only when the card is safe to format, amber while a copy is still to
  make, an hourglass while files wait to be compared, a triangle when files
  could not be copied. The screen can be used at once; with Reduce Motion on
  the raven simply stands there.
- **The raven flies like a bird.** On the copying, reading and comparing
  screens it beats, glides, leans into its turns and its feather tips follow a
  moment late. Where it is on the bar is still exactly the copy's progress.
- **Each drive's free space is under its name**, on the card screen and the
  done screen, in amber when it lacks room for what is offered.
- **The files that could not be copied are named.** "Show files" lists each
  one with where it is on the card and why, as Muninn recorded it.
- **"Copy the card" is the done screen's main button** when that copy is still
  to make.
- **The card screen** shows the card above its title, offers Clean import
  first, and says when the older photos can be reviewed during the import.
  Lines that only said "none" are gone.
- **The inbox hides its empty folders** behind "Show empty folders", says
  "All caught up" when nothing is left to sort, and calls the kept photos
  "Photos in their final folders".
- **"Mark as done" is now "Hide for now"** on the projects of the inbox: the
  project comes back with its next import, and its files stay where they are.

- **The welcome's raven comes to life.** On the welcome screen, the raven of
  the logo leaves the card, flies to the drive and lands on it, turns its
  head to you and blinks, then flies back into the card and is the logo
  again. It moves only while the window is in front, and with Reduce Motion
  on it is one still picture. The words and buttons of the welcome do not
  change.
- **The older photos can be seen by name.** On the question about older
  photos, "Show the ... by day and camera" now lets you click a day: it opens
  to list that day's files as the card names them, those not on the working
  drive and those already there. Every day starts closed.
- **The backup drive can get each import, in the same folders.** Settings,
  Drives, "What it gets": the card as it is (as before, and still the
  default), or each import, in the same folders and under the same names as
  on the working drive. A FreeFileSync mirror of the working drive onto the
  backup drive then finds the files already in place; a line in amber says how
  to set it up, and that a mirror deletes older card copies. Each file is
  still copied from the card and checked, and "Safe to format" works as before.
- **A new project folder is shown as a tree.** The box under "Which project
  is this folder for?" shows each folder once, with the folders inside it one
  step in: one Project Files with Edit, Music and the rest under it, instead
  of "Project Files / Edit", "Project Files / Music" on lines of their own.
- **Muninn updates itself.** The app you download looks for a newer version
  once a day and asks before installing it. "Check for Updates…" is in the
  PTL Muninn menu, and Settings, More has the switch "Check for updates
  automatically" with "Check now". Every update is signed, and one that is not
  is refused. Nothing about your photos or drives is sent.
- **Opened from the disk image, Muninn offers to move itself into
  Applications.** "Move to Applications" copies it there (an older version
  goes to the Trash), opens it again from there, and ejects the disk image.
  From Downloads, the copy left there goes to the Trash. "Leave it here" is
  not asked again.
- **In a project, photos can go straight into its photo folder.** A new menu
  in Settings, 2. Folder structure, under the folders of a project folder:
  "In a project, photos go to" a Photos Inbox inside the project (as before),
  or straight into the project's photo folder. Muninn only adds new photos
  there, and never replaces or deletes one. The line under it warns that
  Lightroom's Move into that folder could then make duplicates. Videos always
  go straight into the project's video folder.
- **Import into a project.** A new setting in Settings, 3. What a clean import
  takes: "Ask where to import". When it is on, each clean import asks where
  the card goes: the project you used last time (chosen already, so it stays
  two clicks), the main inbox, another project folder (with a search, or any
  folder from Finder), or a new project, made and then imported into. In a
  project, the photos wait in a Photos Inbox of their own (or go straight into
  the photo folder, see above), and the clips go into the project's video
  folder. The home screen lists the projects that got new files until you
  mark them as done. Off by default: nothing changes until you turn it on.
- **Muninn can open when a memory card goes in.** A new switch in Settings,
  More: "Open Muninn when a memory card goes in". A small helper of the app
  waits for a drive with a camera's DCIM folder (or Sony's PRIVATE/M4ROOT), of
  any size, and opens Muninn, or brings it to the front. Other drives do not
  open it. It is off until you turn it on.
- **The room on both drives, before you choose.** When a card is read, its
  screen shows how much room is free on the working drive and the backup
  drive. A drive that is too small for the import, a field backup or the copy
  of the card says so right there, before anything starts, instead of after
  the photos are imported.
- **Words of your own in project folders.** In the settings, "Add a word"
  adds a word such as `{client}`, with an example. Use it between braces in
  the name of your project folders or in their folders, and "New project
  folder" asks for it under the project, filled with what you typed last time.
  A word left empty is left out of the name. Words between braces are now read
  whatever their case, so `{YY}{MM}{DD}_{PROJECT}` works as written. Step 2 of
  a first setup shows these words too, so a settings file that brings a
  template shows them before the drives are saved.
- **More folders in every new project folder.** In the settings, under the
  two folders of a project folder, "Add a folder" adds a line, such as
  `Exports` or `Project Files/Edit`. Every new project folder is made with
  them, empty. Folders that already exist are not touched.
- **A project folder inside a folder.** A "/" in the name of your project
  folders, as in `{yyyy}/{yy}{mm}{dd}-{project}`, now puts each project folder
  inside another folder, here one per year. The folder above is made when it
  is not there yet. The "/" was taken out of the name before. The settings
  list "/" and `{yy}` with the other words.
- **New project folder** is now on the card's screens too: when a card is
  read, and after an import. You come back to the same screen once the folder
  is made.
- **A day in a project folder's name** (`{dd}` or `{yyyymmdd}`) is now a real
  day. It was written `00`. The screen offers the days of the month, today
  first. A name with no day in it is unchanged.
- **The two folders inside a project folder** take the same words as its name,
  so `Photos/{project} RAW` becomes `Photos/Lisbon RAW`. They were made as
  typed, braces included. The settings show what each one becomes.
- **Photos that were already on the working drive** are now said as such.
  "Safe copies" shows them apart ("146 files already here, to compare") with a
  button, "Compare with the card", that reads each one in full on the working
  drive and on the card. Identical ones become checked copies. One that is not
  the card's file stops counting as imported, and the card offers it again as
  new. Nothing is copied or changed on either side, and the comparison can be
  stopped. Before, these photos were counted as "with no checked copy here"
  and the card could never reach "Safe to format" from the window.

## 0.1.0 (2026-12-09): first version

- **Clean import**: new photos go to `Photos Inbox/To Cull`, or to `To Import`
  when they were already rated or marked on the card; clips go to
  `Videos Inbox/To Organize`. Photos and clips can be renamed by date on the
  way in, each switched on or off.
- **Field backup**: the whole card, copied as it is, into `Card Backups`.
  When the card comes back, only what is new is copied.
- **Backup drive**: an exact copy of the card on a second drive after an
  import, by itself or when you say so.
- **Checked copies**: every file is read back and compared by SHA-256 before
  it gets its name. A run cut short (card or drive pulled, app quit) picks up
  where it stopped, with nothing lost or doubled.
- **Safe to format**: said only when every photo and clip of the card has a
  checked copy on two drives.
- **Older photos**: photos on the card that are older than the last import and
  were never imported are found and asked about. A photo already imported is
  recognised by its content, even after it was renamed.
- **Project folders** made on request, and settings for the drives, the
  folder structure and the file names. A setup is a profile file: no drive
  name or path in the code.
- **Seven languages**: English, French, Spanish, German, Japanese, Simplified
  Chinese and Brazilian Portuguese.
- macOS 14 or newer.
