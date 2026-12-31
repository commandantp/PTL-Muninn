# Decisions

Important decisions only, newest last. Each says what was decided and why, so
it can be questioned later without digging. Add one when a choice would be
expensive to rediscover; do not log small things here.

## 1. SwiftUI window + Python engine, joined by a documented protocol (2026-12-06)

Pierre's call. The engine is plain Python so the import logic can run on any
system and be tested without a window. The window is native so it feels like a
Mac app. They only meet in [PROTOCOL.md](PROTOCOL.md).

## 2. The engine uses only the Python standard library (2026-12-06)

SHA-256, SQLite, JSON and file handling are all in the standard library. No
package to install, update or audit, and nothing that only exists for one
system. ExifTool is the one outside program, and the engine degrades without it.

## 3. A personal setup is a profile, never code (2026-12-06)

Must-have 1. Drive names, folder names, naming patterns and rules live in
`profiles/*.json`. The defaults in the code name no drive. Tests fail if the
core mentions a drive name, a person or a Mac path, and a second profile is
run through the same engine to prove the point.

## 4. "Already imported" is decided by content, and only while the copy is there (2026-12-06)

Must-have 3. Name, size and date are never enough: cards get reformatted and
counters restart. A file counts as imported only when its content fingerprint
matches the ledger and its copy is on the working drive now.

- Same camera, same instant, different content is status `changed` and is copied.
- A file whose copy has vanished is `lost_track`, shown apart, never "imported".
- The fingerprint is the size plus three 64 KB samples. For camera files that
  is as good as the whole file, and it keeps a returning 64 GB card instant.
  `import.confirm_known: "full"` reads every known file in full before skipping
  it, for anyone who wants that.
- A file already sitting under the planned name is only taken as the copy
  after both are read in full; otherwise the card's file is copied next to it.

## 5. Older photos never seen are a question, not a silent skip (2026-12-06)

A photo older than the last import that the ledger has never met may be an old
leftover or may come from the other card slot. The plan asks
(`import.old_photos: "ask"`). Left out, such photos still keep "Safe to format"
off until you say you do not need them.

Changed on 2026-12-07, see decision 16: "older" is now measured against this
card's own photos, not against the last import.

## 6. Checksums compare the card with what the destination drive gives back (2026-12-06)

Must-have 5. The copy is flushed to the drive (F_FULLFSYNC on macOS), then read
back from the destination around the file cache, and its SHA-256 is compared
with the bytes read from the card. Comparing against what was sent would prove
nothing. A file only gets its final name after that check.

## 7. Every step of a run is journaled (2026-12-06)

Must-haves 2 and 4. One rule covers a pulled card, a pulled drive, a full
drive, a crash and a power cut: nothing is "done" until the journal says so,
and every unfinished step can be redone safely. Temporary files carry the run
and file number so a leftover is always recognised as ours. A final name is
never replaced; a stranger under that name makes ours take `-2`.

## 8. "Safe to format" must be proven at the moment of asking (2026-12-06)

Must-have 6. It needs a checked copy on the working drive and a checked copy on
a second drive, both seen on connected drives now.

What does **not** count: a copy nobody read back; a copy on the same drive
(a field backup next to the working copy, a "backup" folder); a copy on a drive
that is not connected (unless `safe_to_format.trust_recorded_days` is set); a
cloud copy (not checkable yet); a card with a file that could not be read; a
card with a file of a kind Muninn does not know; an empty scan.

Sidecars (`.xmp`) are checked when copied but are not part of this test,
because Lightroom rewrites them and a changed sidecar must not block a card.

## 9. Muninn never writes into the Lightroom folder and never erases (2026-12-06)

Photos go to `Photos Inbox`; Lightroom's Move fills `Photos/RAW`. Muninn may
create that folder empty for a new month. "Keep the rest" moves leftovers to
`To delete`; emptying it is yours.

One exception, chosen by the person (decision 46): with "In a project, photos
go to" set to the photo folder, an import sent into a project adds its photos
to that project's photo folder. New files only: nothing there is replaced or
removed.

## 10. A cut short run must be settled before a new plan (2026-12-06)

A new plan on top of half-finished files could double them. The plan returns
`unfinished_run` until the run is continued (`resume`) or given up (`abandon`,
which removes the hidden half files and keeps what was fully checked).

## 11. Unknown files on a card are named, never ignored (2026-12-06)

A file that is not a photo, clip, sidecar or known camera housekeeping (an
unknown extension in `DCIM`, a recovery file in a clip folder, a large stray
file) is listed and blocks "Safe to format" until you decide. A new camera
format must not be wiped unnoticed.

## 12. Dates are the camera's wall clock (2026-12-06)

Capture times are kept as the camera wrote them, never shifted to the
computer's zone. A Sony clip takes its time from the `M01.XML` note (local time
with zone), since the clip itself only holds UTC. A file with no date uses its
file time on this computer's clock and says so.

## 13. A copy is found from where its drive is now (2026-12-06)

A copy is recorded with its drive's ID, the folder it sits in, and where that
folder is inside the drive (`root_rel`). Asking "is this copy there right now"
starts from where the drive is mounted today, so a working folder or a backup
folder inside a drive counts like the drive itself, and a drive that comes back
under another mount name is still found. The ledger's schema number went to 2;
an older ledger gets the new column when it is opened, nothing else changes.

## 14. What the window shows is the engine's, down to the sentence (2026-12-06)

"Safe copies, N of 2" is `safe_to_format.copies`, the reasons under it are
`reasons`, the line after "Check the second copy now" is the `message` of
`verify_second_copies`. The window only formats dates and sizes. (Since
2026-12-07 the window words these itself from the engine's codes and counts,
see decision 17. The facts are still only the engine's.) A second
interface (Windows, a web page) then says the same things without copying any
rule. The window is checked without a person through its snapshot and trial
modes (see ARCHITECTURE.md), and a trial refuses real drives unless one is
named on purpose.

## 15. The working drive is read once before the first clean import (2026-12-06)

An empty ledger knows nothing, so every photo on a card would look new, also
the ones filed by hand long ago. A clean import plan therefore first asks to
read the month folders and the inbox of the working drive that hold photos
Muninn never read (`learn_drive`). Reading records each file by a sample of its
content and writes nothing to the drive. It can be skipped for one card, or
turned off with `import.learn_working_drive: "never"`. A copy known this way is
"already imported" for the plan but is **not** a checked copy: it does not
count for Safe to format until both files were read in full (`confirm_copies`).
Decision 38 says how the window shows these copies and lets them be compared.

## 16. "Earlier shots" are measured against this card only (2026-12-07)

The first rule called a photo "older" when the ledger had never met it and it
was taken before the newest photo of that camera known anywhere. On Pierre's
drive, exports of one evening carried the camera and time of their photo, and
turned 300 photos never brought in into "older". The rule now is: a card file
is `old` only when the ledger never met it **and** it was taken before the
newest photo of this same card and camera that is already handled. So a card
never brought in is all new whatever its dates, and only what was passed over
on days already brought in is asked about. The question carries one row per
day and camera (`on_card`, `already`, `older`) and how many files of the
working drive it was compared with, so the screen can show what the answer is
based on. The comparison is by content: a renamed file is still recognised.

## 17. The window's words live in one file, and the engine sends codes (2026-12-07)

Seven languages are planned. Every sentence of the window is in
`app/Resources/Localizable.xcstrings` (Apple's String Catalog format, read by
the app itself at start, so the language changes without a restart and a
missing sentence falls back to English). Where the engine used to send only a
sentence, it now sends a code and the numbers next to it: `why` for Safe to
format, `reason_code` for a run that stopped, `issues` for the settings,
`problem_code` for a drive. The window builds the sentence from those, and
shows the engine's English sentence when it meets a code it does not know, so
a reason is never dropped. This costs the rule of decision 14 its last clause
(the sentence is no longer the engine's) and keeps its point: no fact is
decided in the window. Sentences about copies, deletion and formatting carry a
note starting with CRITICAL for the translator, and `app/check_strings.py`
stops the build when a translation loses a number or a drive name. A language
is offered only once nine tenths of the sentences exist in it.

## 18. No photo catalog in version 1 (2026-12-07)

Pierre's decision. Muninn works only from files that are physically on
connected drives. It does not read a Lightroom catalog, nor one of Capture
One, ON1, DxO or LightCraft, and the setup screen offers no such choice. The
reason is trust: a catalog can list a photo whose file is gone, and a photo
on an unplugged drive is not a copy Muninn can check. A catalog may come back
later as a read-only hint (a duplicate that sits on an unplugged drive, an
Inbox not yet imported). It will never be counted as a copy. The `library`
section stays in the settings file, unused, so that such a hint has a place
later without another change of format.

## 19. One setup screen, no list of configurations (2026-12-07)

Pierre's decision, after seeing a first version that offered "Pierre's
personal config", "Example" and "Make your own". A new person does not need to
know his drive names, and a choice between layouts is one question too many
before the first card. So the first start shows a single screen, "Choose your
configuration", where the drives are the only thing to choose and everything
else is already filled in with Pierre's layout. For that the engine's defaults
are his layout without his drives (clips of action cameras go apart, as in his
profile), and a test fails if the defaults and `profiles/ptl.json` stop filing
a card the same way. Profiles stay for the command line and for trials, and
his own setup is still a profile, not code (decision 3).

## 20. A month folder is named after a project, and the project may be empty (2026-12-07)

Pierre's review. The word asked for a new month was called a place; "project"
speaks to more people, and some want no word at all. So the pattern holds
`{project}`, the answer may be empty (the folder is then the date alone, with
what joined the word dropped), and a pattern without `{project}` asks nothing.
A settings file that still says `{place}` is read as `{project}`, so nothing
saved before breaks. Folders already on a drive are recognised with or without
a project.

## 21. Videos: one folder per camera inside each day, and renaming never doubles a date (2026-12-07)

Pierre's review: "Each camera name gets a subfolder, and the video file gets
added yymmdd-current file name." `video_cameras.mode` is `per_camera` by
default and in his profile; the two other modes stay as choices in the tree.
(Later that day he asked for two choices only: one folder per camera, or no
camera folders. The engine still reads `action_apart`, which the tests are
written with and his own saved settings held; the menu lists it only while the
settings say it.)
Renaming is skipped when the name already starts with a date (eight digits and
a dash or an underscore) or already carries what the pattern of the settings
writes around the name for that day. A pattern that is only `{current_filename}` is how a
person says "do not rename". This replaces the note in decision 19 that action
cameras alone go apart.

## 22. The extra field backup is a run of its own (2026-12-07)

The settings can name a second drive for field backups. Copying to it is
asked for after the first backup, and is planned, journaled, checked and
resumed as its own run, not a second destination inside one run: a failure of
one drive never puts the other copy in doubt. The engine refuses a drive that
is the working drive or on the same disk. It counts as the second copy under
the usual rule and under "any second drive", like the archive drive (Pierre,
2026-12-07), and not under "archive only". It must be connected when asked,
like every copy.

## 23. A first setup is two screens (2026-12-07)

Pierre's review of decision 19's single screen: the drives first, then "File
and folder structure". Only the working drive is needed to go on. The Safe to
format rule and the language are not asked on a first start; they are in the
settings, with sensible defaults.

## 24. A skipped older photo is remembered, and the panel names it (2026-12-07)

"No, skip them" on the older photos question records those files as not kept
when the run starts, so the card does not ask again. Only a run records it: a
plan is a dry run, and a field backup takes the whole card anyway. A file not
kept never held "Safe to format" back (decision 8), so a card can now be safe
to format while the skipped photos have no copy at all. That is what Pierre
asked for, and it is said twice in plain words: under the question before he
answers, and on the "Safe to format" panel with the count.

## 25. Two questions, kept apart (2026-12-07)

"Import the older photos too?" is about which files come in. "Already culled
this card?" is about which inbox folder the new photos go to. They stay two
screens with two answers each. Muninn finds by itself that a card was partly
imported; the person is not asked to say so. This is how Pierre's word
"Partially" on the Option B board was read, and he confirmed it on 2026-12-07
("yes muninn seems to find that by itself"): there is no third answer. The numbers both screens show
(photos and videos apart, files coming in) are in the plan's summary, because
the shape of the questions is pinned by the guarantee tests.

## 26. The done screen shows what was counted, not what was planned (2026-12-07)

The folders of a finished run are counted from the files that were copied,
checked and named (`run.folders`): a file that failed is in no row, and a run
cut short shows only what is there. The drives under "Safe copies" are counted
with the same tests as the verdict (`safe_to_format.places`): a copy counts
only where the verdict would count it (read back, matching the card, on a
drive that can be seen now); a backup folder on the working drive's own disk
fills no second drive; a drive the rule does not accept is not drawn. A picture is easier to believe than a
sentence, so it is held to the same proof. Tests: `tests/test_done_facts.py`.

## 27. Marked photos go straight into To Import (2026-12-07)

When Pierre says a card is already culled, its marked photos go directly into
`To Import`, with no month folder inside it. He asked for it: "We put
everything directly in to import by default." Until now they were filed by
month there, which also made an import of a new month ask for its project
before any video needed the month folder. The old layout is still there for a
setup that wants it (`import.picks_by_month`), off by default. Test:
`tests/test_plan.py`.

## 28. The name of a field backup folder is a setting (2026-12-07)

A field backup made a folder named with the day of the backup and the card's
name, and nothing said so or let it be changed. It is now the pattern
`folders.card_backup_folder`, `{yyyy}-{mm}-{dd} {card_name}` unless changed,
typed in the tree like the other folders. The date in it is the day of the
backup, not of the photos: a card holds many days. A name already taken still
gets ` (2)`. Tests: `tests/test_field_backup.py`.

## 29. A screen is one centered block, its buttons under its content (2026-12-07)

When the window grew to 720 by 820, the content stayed at the top and the
buttons at the bottom, with an empty band between them and "Back" and
"Continue" at the two edges. Pierre: "dont make users looks for buttons all
around the screen", "center both and leave contnue to the right to show
progress". So a screen is laid out as one block a little above the middle,
the buttons right under the content, centered as a pair, the one that goes on
at the right. A bigger window adds room around the block, never inside it.
The settings form, which is long and scrolls, keeps Back and Save at the two
edges.

## 30. Muninn makes the archive backup itself, of what was kept (2026-12-07)

Pierre backs up "after culls and when memory card is not in anymore", and
asked how he would know "what is checked and backed up or not". Calling his
own backup script could not answer that: only a copy Muninn made, read back
and compared can be called checked. So the backup to the archive drive is a
run of the engine, like an import.

- **What it takes.** Every file Muninn imported, from any import, that sits in
  a month folder of the working drive now and has no checked copy on the
  archive drive. Videos go as soon as they are imported. A photo still in the
  inbox (To Cull, To Import) is not sent: it waits until it is kept or cleared.
  Card backups and files Muninn did not import are not part of it.
- **Where it goes.** The same place on the archive drive as on the working
  drive.
- **Never replaced, never erased.** A file already there under that name is
  read and compared: identical, it counts and nothing is copied; different,
  the new copy takes another name (`-2`). A photo moved after its backup is
  not copied a second time. Decision 31 makes one exception, for XMP files.
- **What counts.** A copy counts only once it was read back from the archive
  drive and compared. While the archive drive is away the window shows what
  was recorded and says the drive is not connected. A photo or clip whose
  content changed on the working drive since its import is backed up as it is,
  counted apart, and does not make its card safe to format. Decision 32 says
  what happens when it changes after its backup.
- **"Clear the rest"** moves what is left in To Cull to To delete and erases
  nothing. The window asks once more before it, and offers it only once photos
  have left To Cull.

Tests: `tests/test_archive_backup.py`.

## 31. XMP files are backed up, and a changed one replaces the older one (2026-12-08)

A photo app writes an `.xmp` file next to a raw photo at the first rating or
edit, and writes it again at each change. The backup of decision 30 only knew
the files read from the card, so it sent an XMP file once at most and never
again. Asked whether the ones that changed after the import should be backed
up, Pierre: "yes we need the updated ones."

- **What it takes.** A file ending in `.xmp`, `.acr`, `.dop` or `.pp3` that
  stands in the same folder as a photo or clip Muninn imported, in a month
  folder, and carries its name (`A7V08750.xmp` or `A7V08750.ARW.xmp`). The
  window calls them "XMP files". An XMP file next to a photo Muninn did not
  import is not taken, and nothing is taken from the inbox.
- **How a change is seen.** At each look (the home screen, the plan of a
  backup) the engine lists those folders and compares each XMP file's size and
  time with what it noted. A new or changed one is read in full and noted as it
  is now; the note of its older content stops counting. An unchanged one is not
  read again. One written again between the look and the copy is not counted
  until the next look.
- **What counts.** An XMP file is backed up only when the archive drive holds
  that same content under that same file name. The same bytes under another
  name are another photo's.
- **One exception to "never replaced".** On the archive drive, a changed XMP
  file takes the place of the older one under the same name, because a photo
  app only reads the XMP file that carries the photo's name: a `-2` file would
  never be read. The new one is written beside it under a hidden name, read
  back and compared, then moved over it in one step, so a cut at any moment
  leaves one whole XMP file. A photo or a clip is still never replaced.
- **Never over a more recent one.** When the XMP file on the archive drive is
  another one and the more recent of the two (by more than two seconds, which
  covers drives that keep times to the second or to two), it is left as it is.
  The home screen says how many there are. It is the rule of Pierre's own
  backup script: new and changed files are copied, nothing is erased on the
  backup, a file more recent on the backup is left alone.
- **"Safe to format" does not change.** It looks at a card's photos, clips and
  unknown files, never at the small files next to them.
- **Not built, on purpose.** Backing up everything in the month folders,
  whether Muninn imported it or not. Pierre: "it would duplicate freefilesync
  role and our backup.py script". The backup stays what Muninn imported.

Known limits. A photo whose own file was saved again by an editor was not sent
again when this was written: decision 32 changed that. A photo moved or renamed
after its backup keeps its copy where it was
on the archive drive, and its XMP file, once changed, is copied to the new
place. "More recent" is judged by the files' times, so a drive with a wrong
clock can mislead it; the older file is then kept, never lost.

Tests: `tests/test_xmp_backup.py`.

## 32. A photo saved again replaces its older version on the archive drive (2026-12-08)

Some editors write into the photo itself: a JPEG saved again, a DNG whose
edits are written into the file. Until now such a photo was not sent again.
Asked, Pierre: "ah danggit... yes...", then, on keeping both versions on the
archive drive: "We do want to update to the newer versions not just add a new
file. so update with the newer file."

- **How it is seen.** At each look the engine compares the size and the time of
  every kept file (in a month folder, imported by Muninn) with what it noted
  at the last look. One that differs is read in full. Same content: only the
  time is noted. Other content: it is entered as a file of its own, with the
  camera and the moment of the shot, and the line of the older content becomes
  `replaced`. A kept file that did not change is never read again; the first
  look after an import trusts the size and the time the copy kept from the card.
- **It replaces, when it is proven.** On the archive drive the new version
  takes the place of the older one only when the file under that name is
  proven to be that older version: the ledger has a checked copy Muninn put
  there, of content that sat at that very place on the working drive, and the
  file is read and still has that checksum. Then it is the same replacement as
  for an XMP file: hidden name, read back, compared, one move.
- **Never over a more recent one**, by the same rule as decision 31.
- **Anything else is left alone.** A file Muninn did not put there, a file
  another tool changed on the archive drive, another photo that took the name
  in a renaming: none is replaced. The copy takes the next free name (`-2`),
  as before.
- **A save that failed.** An empty file is never taken for a newer version, so
  it is not sent over a good backup.
- **The card.** It does not offer that photo as new: it was imported and
  kept. Whether it is still safe to format was first answered "no", then
  changed the same day: see decision 33.

Known limits. Muninn cannot tell a good save from a damaged one that is not
empty: a file an editor wrote wrongly, with a new time, replaces the backup of
the older version. A file damaged in silence (same size, same time) is not
seen as changed, so it is never sent over a good backup. Once the older
version is replaced it is on no drive of Muninn's any more: an editor that
keeps the original (Lightroom with XMP files) is not affected. A photo moved
and then saved again, before any look in between, is no longer recognised and
shows as missing.

Tests: `tests/test_saved_again.py`.

## 33. A card stays safe to format after its photo was saved again (2026-12-08)

Decision 32 first said such a card was not safe to format, because the drives
no longer hold what the card holds. Pierre: "can we keep it as safe to format
since we already imported and backed up files? updating changes done during
work later shouldn't change that initial backup and archive backup that it is
safe for formatting."

- **The rule.** A kept photo that was saved again is still that photo. For
  "Safe to format", a checked copy of the version it became counts like a copy
  of what the card holds: on the working drive, and as the second copy. The
  older version still whole on the archive drive counts as the second copy
  too, until the next backup replaces it.
- **What does not change.** Two drives, each copy read back and compared, and
  seen right now. A newer version with no second copy, a newer version gone
  from the working drive, a backup that was erased or cut: the card is not
  safe, with the usual reason.
- **How a version is known.** The ledger notes, when it reads a file that was
  saved again, which file it was before (table `versions`). A file that
  changed with no sign of a save (same size, same time) is not a version: it
  may be damage, it is counted under `changed`, and it does not make its card
  safe.
- **A newer version that was cleared** is a photo not kept.

What this gives up, said to Pierre before he chose: once the card is formatted
and the backup holds the newer version, the photo as the camera wrote it is
nowhere. If an editor wrote a damaged file with a new time, that is the
version on both drives.

Tests: `tests/test_saved_again.py`, the part on the card.

## 34. Muninn stops at the card: a backup drive, and no archive (2026-12-08)

Decisions 30 to 33 made Muninn copy what was kept to the archive drive, follow
the XMP files, and replace a photo that was saved again. Two days later Pierre
took it out: "i think that archive backup makes things too complex", "For my
own archive stuff i just keep my own script backup.py that knows MY drive
fully and freefilesync - maybe i was trying to hard to make that tool do too
much", "i dont want it to end up being a repeat of freefilesync that has a lot
of options".

**Why it was complex.** The archive backup copied files after they had been
worked on. Everything a person does to a file after the import then became a
case for Muninn:

- A photo moves when it is kept. Muninn had to look for every file it had
  imported, by its content, before each backup (`reconcile`).
- A rating or an edit writes an XMP file again. The backup had to replace a
  file on the archive drive, and never an older one over a newer one
  (decision 31).
- An editor saves a photo again. The backup had to prove the file on the
  archive drive was its own older version before replacing it (decision 32),
  and "Safe to format" had to count a version the card does not hold
  (decision 33).
- A clip thrown away by hand looked like a lost file, so its card stayed "not
  safe" for good.
- A file moved after its backup stayed at its old place on the archive drive.
  To fix that, Muninn would have had to move files on the archive drive too.

Each fix raised the next case, and every one of them is a rule a sync tool
already has. Pierre has such tools for his own drives.

**What Muninn does now.**

- **Two drives.** The working drive, and one backup drive. The archive drive
  is no longer in the settings.
- **A backup is always a carbon copy of the card.** After a clean import, the
  card is copied as it is to the backup drive, in the folder a field backup
  uses (`Card Backups/2026-12-08 Sony card`), read back and compared. It is
  made from the card, at the end of the import or later while the card is in.
  A setting says: ask, always, never. Pierre chose the carbon copy over a
  second copy of the renamed files: the backup drive never becomes one endless
  "To Cull", an old copy is one folder to throw away, and to get photos back
  the folder is imported like a card.
- **Safe to format.** Every photo and video of the card was checked on the
  working drive when it was imported, and has a checked copy that is seen on
  the backup drive right now. A decision not to keep a file still counts.
- **Muninn stops following files for that answer.** What is culled, moved,
  edited or deleted on the working drive after the import no longer changes
  it. The copy on the backup drive is the one nobody works on, so it is the
  one Muninn checks again.

**What this gives up, said to Pierre before he chose.** "Safe to format" used
to mean that two copies exist right now. If a file disappears from the working
drive by accident after the import, Muninn still says safe as long as the
backup drive has it, and after formatting there is one copy. This is how
other ingest tools work. Pierre: "yes thats fine", also for rewriting
`tests/test_guarantee_safe_to_format.py`, which states the new rule with the
same severity: never imported, one copy, a copy not checked, damaged, cut
short, deleted, on the same drive, or on a drive that is away is not safe.

At home Pierre will often not plug the backup drive. Muninn then says "not
safe yet", and he wants that: "it's also good for me to see i shouldnt format
the card just after that import".

The backup drive takes the whole card the first time (33.5 GB for the card of
that day, against 11 GB imported), then only what is new on it.

The code of decisions 30 to 33 is in the history under the tag
`archive-backup-last`. What could come back one day is in `docs/FUTURE.md`.

Tests: `tests/test_guarantee_safe_to_format.py`, `tests/test_backup_drive.py`.

## 35. Clips wait in a Videos Inbox, and project folders are made on request (2026-12-08)

Until now a clean import put clips straight into the month's folder
(`2026-12-00-Polynesia/Videos/To Organize`), so each import had to know which
folder that was: it asked for the project of a new month, and which folder to
use when a month had two.

Pierre's case showed the flaw: "a person was importing in 2026-01-01-Lisbon.
but now his new card is for a new project for the same month..... what then?"
The import could only offer the folder that was there. A card is also often
several projects at once, and the person at the card reader is not sorting
yet.

**Decided, with Pierre:**

- Clips arrive in `Videos Inbox/To Organize/<day>/<camera>`, the same way
  photos arrive in the Photos Inbox. "To Organize" is there "so we know there
  is an action needed on all the subfolders inside". Both names are settings.
  The Videos Inbox has no "To delete".
- An import asks nothing about a project, makes no project folder, and never
  writes in one. The needs `place` and `month_folder`, the options `places`
  and `month_folders` and `new_folders` are gone (protocol version 3).
- A project folder is made when a person asks for one: a button on the home
  screen, "yes to home screen and keeping it as a user action". It is made
  empty, with the two folders of the settings (`folders.lightroom`,
  `folders.project_videos`). A second project in the same month is a second
  folder next to the first. A name that is taken is refused.
- Project folders can be switched off (`folders.project_folders`). Muninn
  then makes no folder, and looks for a moved file anywhere at the top of the
  working drive, since it cannot know which folders are the person's.
- The separate list `new_month_subfolders` is gone. It was how a renamed
  videos folder left a second "Videos/To Organize" row behind in the settings.

**What it costs.** One more move for clips: from the Videos Inbox to the
project, by hand. Pierre does that sorting anyway, and it is the same as for
photos. No migration was written: "we're still starting from scratch here".
Settings saved before are read into the new names.

## 36. Rename is a switch per kind, and a clip's XML is recognised on any card (2026-12-08)

Pierre: "in 1. file names we need a switch : photos : rename on import on/off
- if on then it shows the field to edit the renaming same for videos". And:
"btw not just sony cameras have clip xmls."

**Decided:**

- `names.rename_photos` and `names.rename_videos`, true or false. Off, the
  file keeps the camera's name and the pattern stays in the settings, unused
  and unchecked, for the day the switch is on again. The older switch
  `names.date_undated_videos` was the same thing for videos under another
  name: it is read as `rename_videos`.
- An XML file is a clip's file when it sits in the clip's folder and has the
  clip's name, alone (`MVI_0001.XML`) or followed by `M` and two digits
  (`C0001M01.XML`). It never belongs to a photo. An XML with no clip of its
  name is what the camera keeps for itself, as before.
- The setting keeps its name, `names.keep_clip_xml`, and is off by default.
  Left on the card, a clip's XML does not hold back "Safe to format": it is a
  note of the camera, not a recording. The copy of the card as it is has it
  either way.
- The settings say it where it is chosen: "These choices are for a clean
  import only. A field backup always copies the whole card as it is."

**What it costs.** With renaming off, two cameras that count from the same
number collide more often. Nothing is overwritten: the second file is saved
as `-2`, as it always was.

Tests: `tests/test_clean_import_takes.py`.

## 37. The download carries its own Python and ExifTool, notarized, in a disk image (2026-12-09)

Pierre said yes to a download from his site: "drag the app to Applications, and
it works right away". He has an Apple developer account (the one of Pierre AI).

**Decided:**

- **Python inside the app**: the python-build-standalone build of CPython 3.14
  (the version the tests run on), not PyInstaller and not a Python.framework.
  The engine stays plain `.py` files run by `python -m muninn serve`, exactly
  as in a build of `app/build.sh`; only where Python comes from changes. The
  Tk windows, IDLE, pip, the demos and the build files are left out.
- **Where the code goes**: Apple wants code in `Contents/MacOS` and
  `Contents/Frameworks` and nothing else there. The interpreter is
  `Contents/MacOS/muninn-engine`, its compiled modules are in
  `Contents/Frameworks/python-lib-dynload`, and the standard library (plain
  files) is in `Contents/Resources/python`, whose `lib-dynload` is a link to
  the Frameworks folder. A check in `app/package.sh` stops the build if any
  code is left among the library.
- **ExifTool inside the app**, version 13.67, run with the Perl of macOS. Its
  license is the one of Perl (the Artistic License or the GPL), which allows
  it to be given with another program; its notice is in the app, in
  `THIRD-PARTY-NOTICES.txt` and ExifTool's own README.
- **Apple Silicon and Intel in one app.** Each piece of code holds both
  versions; on an Apple Silicon Mac the app never uses Rosetta. The Intel half
  is for Macs that stay on macOS 14 to 26.
- **Pinned and checked downloads**: `app/packaging/deps.env` names each file
  and its SHA-256, from the checksums each project publishes. A file that does
  not match stops the build.
- **Signed with the hardened runtime and no exception** (no entitlement is
  needed: the engine only loads libraries signed with the same certificate),
  notarized, the ticket stapled to the app and to the disk image.
- **The disk image** is laid out by Finder (AppleScript) over a light picture:
  over a picture Finder writes the names of the icons in black, even in dark
  mode. If Finder cannot do it, the disk image is made with a plain window.
- **A GitHub release** holds the disk image under a name that never changes,
  `PTL-Muninn.dmg`, so the website links to `releases/latest/download/` once.
  `app/publish.sh` makes a draft unless told `--public`, and asks first.

**What it costs.** 30 MB to download and 100 MB on the disk, where a build of
`app/build.sh` is 10 MB. Each new Python or ExifTool is a change of three lines
in `deps.env`. ExifTool needs the Perl of macOS, which Apple has said it may
remove one day (see `FUTURE.md`).

Tests: none in `engine/tests` (nothing changed in the engine). `app/package.sh`
itself checks the engine with the app's Python and ExifTool, that every piece
of code holds both versions, the signature, and, once notarized, what
Gatekeeper says.

## 38. A photo known by a quick look is said apart, and compared on a click (2026-12-09)

A card with nothing new showed "146 files with no checked copy here" next to
"405 you chose not to keep", and the question was: which files? They were photos
that sat in project folders of the working drive before Muninn: read once
(decision 15), "already imported" for the plan, never a checked copy. The
window said neither what they were nor what to do, and had no button for
`confirm_copies`, so that card could not become safe to format.

- `safe_to_format` counts them as `quick_look` and gives a reason of that
  name. The reasons `never_imported` and `no_working_copy` leave them out.
  What the backup drive lacks is said for them too, so the number in the
  reason is the number in the backup drive's column.
- The working drive's column shows them on a row of their own, "already here,
  to compare", with a button under it. A click leads to a screen of its own
  (`comparing`) with the count, the raven and "Cancel". What was compared
  before a stop is kept.
- A copy that is the card's file becomes a checked working copy. A copy that
  is there and is **not** the card's file (same size, same samples, another
  content) is marked `failed`: it stops counting as imported and the next
  plan offers the card's file as new. This is what `import.confirm_known:
  "full"` already did inside a plan (decision 4). The file on the drive is not
  touched. Left as "already imported", the card's photo would never be brought
  in and the button would be offered for ever. Only a copy that was never
  checked can be marked this way: a copy checked when the card was brought in
  keeps counting whatever happened to it since (decision 33).
- A copy that is no longer where it was is neither: `reconcile` finds where it
  went. A drive pulled out during the comparison is `source_gone` or
  `destination_gone`, never a different file.
- When this row and its button are on screen, the box that offers the copy of
  the card shows its question and its button only, so that the screen still
  fits in every language.

## 39. A project folder's day is a real day, and the folder can be made with a card in (2026-12-11)

Pierre put `{dd}` in the name of his project folders and every new folder came
out with `00`. The name was made from the month alone, so the engine had no
day to give and wrote none. The words he put in the two folders inside
(`Photos/{project} RAW`) were made as typed, braces and all. And the button
was only on the screens with no card, when the moment he wants a project
folder is often with the card in, before the import.

- When the name of a project folder, or of one of its two folders, holds
  `{dd}` or `{yyyymmdd}`, the folder is of one day. `project_folder` takes a
  `day` and says `days` (how many the month has) and `day` (the one it used):
  today for this month, the 1st for another, unless one was sent. The screen
  shows a menu of the days next to the month, in the order the language
  writes a date. With no day in any name there is no menu and nothing changes:
  a `00` typed in the pattern stays the `00` it always was.
- The two folders take the words of the name. An empty `{project}` drops what
  joined it, in each part of the path on its own, as it does in the name.
  Another word (`{card_name}`, `{current_filename}`) is refused when the
  settings are checked, so the tree can never promise a folder that is not
  made.
- The example in the settings is the folder as it would be made today, and
  shows under each of the two folders what its words become.
- "New project folder" is on the screens where a card is at rest: the card
  screen (new photos or none) and the screen after a run. It is not on a
  screen that waits for another answer (the one-time question about reading
  the working drive, older photos, already culled, a run to continue) or on
  one that works. It was on the question about reading the working drive for
  an hour: Pierre saw it there and had it taken off the same day.
  "Back" and "Create folder" return to the screen the button was on, as it
  was; a card pulled out meanwhile leaves the project screen open and "Back"
  then leads to the inbox. A project folder changes nothing about an import:
  the plan on screen stays the plan.
- `_month_name` (photos already marked, filed by month when
  `import.picks_by_month` is on) keeps its `00`: there it names a month, not a
  day.

## 40. A "/" in a project folder's name puts it inside a folder (2026-12-11)

Pierre typed `{yyyy}/{yy}{mm}{dd}-{project}` as the name of his project
folders: a folder per year, and the project folders in it. The "/" was taken
out as a character no file system accepts, which made one folder called
`2026 261211-Lisbon` at the top of the drive.

- The name of a project folder is a path inside the working drive. Each part
  between "/" is filled and made safe on its own. `project_folder` answers
  that path as `name`, makes the folders above when they are missing, and
  still refuses a project folder that exists.
- The word that is typed for a project never adds a folder: only the name in
  the settings says where project folders lie. `..` in that name is refused
  when the settings are checked.
- With no word, a folder above that is left with no name is dropped, and a
  project folder left with none is the month, as before.
- Where project folders are looked for (the folders of a month, the drive read
  once, a file that was moved) follows the name: one regular expression per
  folder on the way down, for the name made with a word and for the name made
  with none. The two inboxes and the card backups are never a project folder,
  whatever the name matches, and a folder inside a project folder is part of
  it.
- Project folders made under an earlier name do not have the look of one any
  more. The ledger remembers every folder it read or made (`learned`), so a
  file moved into one of them is still looked for there. A folder under an
  earlier name that Muninn never read is not: noted in `FUTURE.md`.
- The settings say it in the legend of words, on a line for "/", and `{yy}`
  is listed with the other date words: it always worked and was not shown.
- Photos already marked, filed by month (`import.picks_by_month`), take the
  last part of the name only.

## 41. More folders in every new project folder (2026-12-11)

Pierre asked for a way to have a few more folders made in every new project
folder. The proposal (a line per folder, under the two) was sent the same
day and he said build it.

- `folders.project_extra`: a list, empty by default. Each line is one more
  empty folder of a new project folder. It takes the words of the name
  (`{project}`, the date) and a "/" for a folder inside another, as the two
  folders do. A folder named twice is made once.
- In the settings, under the two folders, "Add a folder" adds a line and a
  cross takes one away. The first setup does not show it: it is for later.
  Eight lines at most, so that the box of "New project folder", which lists
  them all, stays whole on the screen (its lines come closer when it holds
  more than six).
- Taking a line away, or adding one, never touches a project folder that
  exists: only a new one gets the folders of the settings.
- Each line is checked on its own, so the screen can mark the line that is
  wrong. A settings file written by hand can still hold a line with ".." or a
  word Muninn does not know: that line makes no folder, and nothing is ever
  made outside the project folder.
- A clip moved into one of these folders is found again, as in any folder of
  a project folder.

## 42. Words of your own for project folders (2026-12-11)

Pierre asked for words of one's own in the names of project folders: someone
he works with names them `{YY}{MM}{DD}_{PROJECT}_{XX-LOCATION}_{XXX-OFFICE}_{SITE}`,
and someone else might want `{client}`. The proposal was sent the same day,
and he said build it, for project folders only, not for file names.

- `folders.project_words`: a list, empty by default. Muninn ships no word of
  this kind; each is one a person adds, with an example shown in its box.
- The words are in the settings and in the second step of a first setup,
  under the words between braces: a settings file that brings a template
  shows its words before the drives are saved (Pierre did not see them there,
  2026-12-11). A name too long for its box gets the line, and what it is goes
  under it.
- A word goes wherever `{project}` goes: the name of a project folder, its two
  folders, the folders the settings add.
- "New project folder" asks for each word the names use, in a box under the
  project, filled with what was typed for it the last time. A word left empty
  is dropped from the name with the mark that joined it, as `{project}` is.
- Words between braces are read whatever their case, in every name of the
  settings, so a template written in capitals works as written.
- The project folders of a month are found whatever words they were made
  with: every way of leaving words empty is looked for, the folders of the
  drive being listed once.
- Set aside: the same words in file names. They are asked per project folder,
  and a file name is made at import, when no project folder is chosen.

## 43. The room on both drives is known before anything starts (2026-12-11)

Pierre asked whether Muninn checks the free room before an import, then said
yes to checking both drives up front and showing it on the card screen.
Until then the working drive was checked when a run was planned, and the
backup drive only when the copy of the card was planned, after the import.

- The engine answers `room` for a card that was read: for each drive, what is
  free, and for each way of bringing the card in (clean import and field
  backup on the working drive, the copy of the card on the backup drive) what
  it would copy and whether that fits with 256 MB kept free. From plans that
  write nothing, so the numbers are those a run would use.
- The card screen shows each drive with its free room under the two boxes,
  and an amber line for each way that does not fit. With nothing new on the
  card, only the backup drive, for the copy that is still offered.
- Nothing is refused because of it: the import still stops at the question
  about room when it is planned, as before, and a copy of the card that does
  not fit is still offered with that question after the import. The line
  only says it earlier.

## 44. Muninn can open when a memory card goes in (2026-12-11)

Pierre asked for a setting to open the app every time a memory card goes in,
"and it has to be a memory card, not just a SSD". He then settled what a card
is: a drive with a DCIM folder, of any size, since cards now go past 512 GB
("let's keep it simple for now").

- macOS has no way to open an app when a drive is plugged in. A small
  program inside the app, `muninn-cards`, waits for drives and opens the app.
  macOS starts it at login once the switch is on, as a background item of PTL
  Muninn (`SMAppService.agent`), and stops it when the switch is turned off.
- A card is the engine's card: DCIM, or Sony's `PRIVATE/M4ROOT` for a card
  that holds only clips, at the top of a drive on this Mac that is not the
  startup disk. The watcher checks only those names, so it reads nothing on
  the card; the window then asks the engine, as with any card. An SSD with a
  camera's DCIM folder opens Muninn too: it is laid out like a card, and the
  engine would show it as one. A card in the Mac's own slot counts (macOS
  calls that slot internal, so being internal is not a reason to stay closed).
- It watches mounts rather than looking at the drives every few seconds: it
  costs nothing while no drive comes, and a card that stays in does not open
  Muninn again when another drive is mounted later.
- A separate program, not the app started a second time: macOS would take a
  second copy of the app for the app itself, and `build.sh` refuses to rebuild
  while the app runs.
- The switch is the Mac's, not a setting in `settings.json`: macOS keeps it,
  System Settings can turn it off, and a settings file given to someone else
  should not start a program on their Mac. Off by default.
- Not done: opening Muninn for a card that was already in when the Mac
  started, and choosing between two cards (in `docs/FUTURE.md`).

## 45. A clean import can go into a project (2026-12-11)

Pierre approved the mockups of "Import into a project" ("this looks great!
let's do it") and said why it matters: "a great value for the person is that
it imports where needed".

- A setting, "Ask where to import" (`import.ask_where`), off by default (on
  by default since decision 56). Off,
  nothing changes: everything goes to the two inboxes. On (with project
  folders on), each clean import first asks "Where should this card go?": the
  project of the last import, the main inbox, another project, or a new one.
  The last answer is chosen already, so the usual import stays two clicks.
- Into a project, the photos wait in a `Photos Inbox` at the top of the
  project (`folders.inbox`), and the clips go into the project's video folder
  (`folders.project_videos`, found inside the project whatever words and date
  filled its name). The mockup showed the photos going straight into the
  project's photo folder, which is the Lightroom folder (`Photos/RAW`); that
  became a setting of its own (decision 46).
- A folder laid out another way (made before Muninn, or by hand) gets a
  `Photos Inbox` and a `Videos Inbox` at its top. The run makes the folders
  that are missing, and the screen marks them NEW before anything starts.
- "Already culled this card?" is not asked into a project: every photo goes
  to the same folder. (Changed by decision 57: a project's `Photos Inbox` has
  the To Cull and To Import folders of the main one, and the question is
  asked.)
- The inboxes, the card backups and folders inside them cannot be chosen, nor
  a folder outside the working drive. Nothing there is replaced (a test
  checks it), and the names and checks of every copy are the same as in the
  main inbox.
- The home screen lists the projects an import brought files into, with what
  came in since the last "Mark as done". Muninn does not follow a cull inside
  a project, so the person says when it is done; the next import into it
  brings the row back. Videos never keep a row open on their own. "How far
  the cull is" counts only the imports into the main inbox.
- "Safe to format" keeps its one rule: every photo and clip has a checked copy
  on the working drive, wherever it landed, and on the backup drive.

## 46. In a project, the photos can go straight into its photo folder (2026-12-11)

Pierre approved a setting for it: "Okay, I agree with your proposal to have
the settings. I think it's going to be great."

- "In a project, photos go to" (`import.project_photos`), in Settings, 2.
  Folder structure, right under the folders of a project folder: a `Photos
  Inbox` inside the project (`inbox`, the default), or straight into its photo
  folder (`photo_folder`, `folders.lightroom`). Not asked in a first setup;
  like "Ask where to import", it is for later.
- Straight in, Muninn only adds: a photo already there with the same name
  stays as it is and the card's photo gets a name of its own, as everywhere
  else; nothing there is moved, renamed or removed. A test checks both.
- The line under the menu turns amber and says it: Lightroom's Move into that
  folder could then make duplicates, because the photos are there already.
  Import them in Lightroom with Add instead.
- Videos always go straight into the project's video folder, whichever is
  chosen.
- A folder laid out another way (no photo folder found) keeps its `Photos
  Inbox`, whatever the setting says.
- This is the one exception to decision 9, and the rule in `CLAUDE.md` says
  so. The main inbox, "Keep the rest" and Clear are unchanged.

## 47. Muninn updates itself, with Sparkle (2026-12-11)

Pierre approved it as proposed: "Yes, add both to the build this as you
suggested." Until now a new version was a new download (FUTURE, 2026-12-09).

- **Sparkle 2.10.1**, the usual updater of Mac apps outside the App Store,
  pinned in `app/packaging/deps.env` and checked by its SHA-256 like Python and
  ExifTool. Only its framework goes into the app (2.5 MB); its two XPC
  services, which only an app in the sandbox needs, are left out, as Sparkle's
  documentation allows.
- **The feed is on GitHub**, not on Pierre's website: `appcast.xml` is sent by
  `app/publish.sh` with each release, next to `PTL-Muninn.dmg`, and the app
  reads `releases/latest/download/appcast.xml`. GitHub only serves the newest
  *public* release there, so a draft is never offered, and nothing is offered
  while the repository is private. Nothing to keep in step on the website.
- **Every update is signed** with an EdDSA key. The public half is in
  `app/packaging/update.env` and in every copy of the app; the private half is
  in the login keychain of Pierre's Mac (made 2026-12-11 with Sparkle's
  `generate_keys`), and he keeps a copy in his password manager. Sparkle
  refuses an update that the key did not sign (tried: the same disk image
  signed with another key is refused, and the app stays as it was), and
  checks it before unpacking it (`SUVerifyUpdateBeforeExtraction`). The disk
  image is also signed with the Developer ID and notarized, as before.
- **It checks once a day by itself**, without asking first
  (`SUEnableAutomaticChecks`), and asks before installing. The menu has "Check
  for Updates…" and Settings, More has the switch "Check for updates
  automatically" with "Check now". The switch is kept by Sparkle in the app's
  own defaults, like "Open Muninn when a memory card goes in" is kept by macOS:
  it belongs to this Mac, not to the engine's settings.
- **Only the app people download looks for updates**: `app/package.sh` writes
  the feed and the key into its Info.plist. An app built with `app/build.sh`
  alone has neither, so it never contacts GitHub, and its menu has no "Check
  for Updates…".
- **Versions**: Sparkle compares `CFBundleVersion`, the number of commits on
  main at the time of the build (`git rev-list --count HEAD`); people see
  `__version__`. The history must therefore only grow: a rewritten history
  would give a smaller number, and the apps out would not take that update.
- **The words of the update window** are the section of `CHANGELOG.md` named
  after the version; `app/publish.sh` stops if there is none.
- The check sends GitHub what any download sends (the address of the Mac and
  the request), and nothing about photos, drives or settings. The README says
  so.

## 48. Opened from the disk image, Muninn offers to move itself (2026-12-11)

Approved with 47. The disk image still shows the app and an Applications
folder to drag it onto; people who open the app from the disk image or from
Downloads instead now get a first screen, "Move Muninn to your Applications
folder?", before anything else.

- "Move to Applications" copies the app into `/Applications` (an older PTL
  Muninn there goes to the Trash first), opens the copy, and quits; once it
  has quit, the disk image it came from is ejected. From a folder such as
  Downloads, the copy left there goes to the Trash. Nothing is erased.
- "Leave it here" is remembered for that place: the question is not asked
  again for that copy.
- It refuses, in amber, when a PTL Muninn in Applications is open, or when the
  account may not add apps there; it then says to drag the app in Finder.
- Written in the app (`Install.swift`), not with the LetsMove library: about
  two hundred lines, in Muninn's own screen and seven languages, and one
  dependency fewer. It finds the real place of an app that macOS runs from a
  hidden copy (App Translocation), and the copy in Applications loses the mark
  of a download, as when Finder copies it.
- Only the app people download asks (`MuninnOffersMove`, written by
  `app/package.sh`).
- Tried on 2026-12-11 with a test disk image and a test folder in place of
  Applications (`MUNINN_MOVE_TO`): moved, reopened from the new place with the
  engine started, the disk image ejected; refused while the copy in
  "Applications" was open; an older copy replaced; "Leave it here" not asked
  again.

## 49. The backup drive can get each import, in the same folders (2026-12-11)

Decision 34 made the copy on the backup drive a carbon copy of the card, in
`Card Backups/<date> <card name>`. Pierre, testing with a friend who will keep
the backup drive as insurance and mirror the working SSD onto it with
FreeFileSync: "it's insurance that they hope to never open. And I'm gonna have
to have them actually set up a free file sync job for them to back up their
SSD to it too. So it's nice if we start with a similar folder structure for
them on their projects when they import." Then: "You can go straight to build.
It's pretty straightforward. It's basically the same import that goes to the
backup drive."

**What it is.** A setting, `import.backup_layout`, shown in Settings, Drives,
as "What it gets":

- `card`, "The card as it is": decision 34, unchanged, and still the default.
- `import`, "Each import, in the same folders": the copy on the backup drive
  takes the files that were brought onto the working drive, in the same
  folders and under the same names. A FreeFileSync mirror of the working
  drive onto the backup drive then finds them already in place.

**How the copy is made.** It is still a field backup run to the backup drive
(`to: "backup"`), made from the card, read back and compared with the card,
with its own journal and receipt; ask, always or never still says when. Only
the plan changes (`planner._plan_import_copy`):

- Each file of the card goes where its run put it on the working drive
  (`Engine._import_place_finder`, from `items.dest_rel` of its checked copy):
  the inbox, a project folder, or the `Card Backups` folder of a field backup
  on the working drive.
- A file never brought onto the working drive is not copied (`not_imported`),
  and the card then stays "not safe", as it should: that file has one copy.
  A file left out on purpose (cleared, left out) is not copied either, and
  still counts as decided.
- A file already at that place on the backup drive (a mirror got there first)
  is read in full: the same content is taken as the copy, nothing written.
  Different content is never replaced: Muninn's copy gets the next free name
  (`-2`) and the plan says why.
- The room line counts what the import brings in (`import_copy`), not the
  whole card.

**Safe to format does not change.** It still asks for a checked copy, made by
Muninn, seen on the backup drive now. Where that copy sits does not matter.

**The Lightroom folder.** The copy follows the import, not what happened
after it. A photo moved into the Lightroom folder (`Photos/RAW`) before the
copy is copied to the place the import gave it, never into a Lightroom
folder; the mirror moves it later, as it would any file. Only an import sent
into a project's photo folder (decision 46) puts photos into that folder on
the backup drive, because the import itself wrote there: the same new files,
nothing replaced or removed.

**What the settings screen says.** In amber under the menus: mirror the
working drive onto the backup drive, top folder onto top folder, and a mirror
deletes what is only on the backup drive, such as older card copies in
`Card Backups`. Muninn does not run or set up FreeFileSync.

**What it gives up.** After a cull, FreeFileSync moves or deletes files on the
backup drive, and the copy Muninn recorded is no longer where it was. If that
card is read again, it is "not safe" until the copy is made again, which puts
the files back at the import's places for the next mirror to sort. Usually
the card is formatted long before that.

Tested in `engine/tests/test_backup_with_import_folders.py` (same folders and
names, byte for byte, safe; a never imported photo keeps the card not safe; a
file already there is taken, a different one kept; a photo moved into the
Lightroom folder is not followed there; an import into a project's photo
folder; a field backup; the room; the default and a wrong value) and in
`test_protocol.py::test_the_backup_drive_can_get_the_import_in_its_folders`.

## 50. The welcome's raven: one film, drawn from the logo, part by part (2026-12-12)

Pierre handed over a brief, a motion reference in Swift and two preview films
for Muninn's raven, and approved the direction: "Start with the Welcome
animation as our first implementation. Build it natively in SwiftUI,
preserving our existing raven artwork and branding." Only the picture of the
welcome changes; its words, layout and buttons stay as they were, and the
starting screen keeps its short flight.

**What it is.** A ten second film (`WelcomeRaven.swift`): the rune in the
card opens its wings, flies the dotted arc, lands on the drive and turns to
the side, looks at you and blinks, looks back at the card, flies back and
is the rune again, then rests three seconds. Its timing is the reference's
(the leave, the landing, the fold, the head turn and the return at the same
seconds), so what Pierre approved is what plays.

**Why parts of the logo, not pictures.** The raven is the logo's own outline
cut along its landmarks (head, body, tail, two wings). Drawn together at rest
they are the rune line for line, so the first and the last pictures are the
logo exactly. Each part has a side view with the same number of curves and
turns into it round its joint, so the raven never swaps one silhouette for
another, never fades, and no part comes loose. The prototype's pixel
coordinates, renderer and films are not used: every place is measured on the
card and the drive the welcome already draws.

**Better than the reference, where it showed.** A heavier beak, a flat crown
and a thick neck, so the raven reads as a raven from the side; the wings
raised back from the shoulders, so the near one stays clear of the beak and
the eye; a thin gap of the background behind the head and body, so the far
wing never melts into them while it crosses; the head turning as a ball,
the beak shortening and the far eye coming round, until the face is to the
front with both eyes whole (Pierre, on the first previews: "here the face
isnt fully facing us. we need to see the two eyes fully"; it had stopped at
72 degrees); feet held on the drive's edge while the body dips.

**The neck, on the second review.** Pierre: "During the turn toward the
viewer, the head stays high and the throat pinches where it joins the chest.
This makes the neck look longer and thinner than it does in profile." With
photographs of a raven in profile, from the front and at three quarters, and
Jakob Sigurðsson's drawing of Óðinn's ravens for simple silhouettes, he asked
to let the head settle toward the shoulders as it turns, fill the narrow spot
at the throat and smooth the nape into the back, judged at the welcome's real
size before resizing the head or moving the eyes. So: the head settles a
little (down and back) as it turns; a neck part runs from the sides of the
skull into the chest and the back, as wide as the head, the way a raven's
throat feathers do; standing in profile the same part rounds the two corners
where the throat met the chest and the nape met the back; and the beak
shortens a little later than the skull turns, so at three quarters it still
shows while the far eye comes into view. At the real size the head and the
eyes read right, so they kept their size and place.

**The beak, on the third review.** Pierre: "make the perched raven's beak read
as one continuous shape throughout the turn. The amber head outline currently
still contains the profile beak while a separate darker beak is drawn over
it", so an amber tip stuck out from under the darker one at three quarters.
"Keep the long profile beak. As the head turns, foreshorten that same shape
smoothly. Facing forward, give it a broader upper base and a tapered lower tip
with a slight downward hook. Avoid a symmetrical diamond." So once the head
turns, the head's outline closes across the base of the beak, inside it, and
the beak is drawn on its own: a solid made of slices taken from the profile
beak itself, each slice rounded at the top and broadest just below it, turned
with the head, and seen as the outline round all of them. One outline, so
there is never a second edge; from the side it is exactly the profile beak.
From the front its tip dips a little toward you, so it hangs below its broad
base like a raven's. Its darker amber is 60 percent of the way to the
feather's, so it stays part of the face.

**Light on the battery.** One function of the time gives every value, on the
Mac's monotonic clock, starting at 0 each time the welcome is shown. It is
redrawn at most 60 times a second while the raven moves, not at all during
the three seconds of rest (one wait, then again), and it stops while the app
is in the background, the window hidden or the welcome gone. With Reduce
Motion on it is one still picture. No sound, no network, nothing random,
nothing remembered.

**Not yet.** The other screens keep their raven (`RavenBar`, `RavenOrbit`,
`RavenFlight` on the starting screen) until Pierre has seen this one; then the
same parts can serve them. No build is notarized while this work is reviewed.

## 51. The raven on the other screens, and a done screen that says what became of the card (2026-12-12)

Pierre approved the welcome's raven and asked for the next phase: the same
character on the reading, copying and comparing screens and a landing on the
done screen, with a pass on the card, done and inbox screens.

**One raven.** The welcome's rig (`RavenRig`, `RavenPose`) now draws every
raven of the app but the starting screen's short flight. The welcome's timing
moved into an initializer of its own, so any screen can make a pose; its 200
pictures were compared before and after and are identical.

**The badge says what the engine says.** The green shield on the done screen's
card appears only when `safe_to_format` says the card is safe. A file that
failed in the import or in the copy of the card that followed it gives an amber
triangle and no celebration; files that wait to be compared give an hourglass;
otherwise an amber shield, a copy still to make. A run that ended is never
taken to mean the card can be formatted.

**The decoration never touches the copy.** The bar's raven is where the
copy's progress is; wings, roll, lift and loop are its own and cannot move the
bar or wait for it. The landing is drawn over the window, takes no click, and
the done screen can be used from its first moment.

**The names of the files that failed come from the engine.** The ledger now
keeps a short code with each failed file (schema 4), and a run's result lists
up to 200 of them with their path on the card, the code and the engine's own
sentence (`failures`, `docs/PROTOCOL.md`). The window translates the code and
falls back to the engine's sentence; it never makes up a reason.

**"Hide for now"** replaces "Mark as done" on the home screen's project rows,
with the same engine command (`project_done`): the row comes back with the
next import into that project, and no file moves.

## 52. The copy's bar follows the engine smoothly, at sixty pictures a second (2026-12-12)

Pierre found the raven's flight on the copying screen a little choppy. The
engine says how far a copy is about every 80 ms (`PROGRESS_EVERY`), and the bar
jumped to each new value, so it went forward in steps; the raven was drawn at
most 50 times a second.

**The bar shows one value that follows the engine and never passes it**
(`BarFlight`). It moves as a weight on a spring that never bounces: no easing
curve started again at each word (which would speed up and slow down each
time), and no guess at the next word. When the copy waits, the bar rests on
the last word. Set aside: drawing the bar ahead at the copy's measured speed.
It is smoother through a wait, but it would show bytes not yet copied, and
the bar is the truth.

**Sixty pictures a second, of the bar and the raven only**, on the monotonic
clock the welcome uses, paused when the window cannot be seen or the app is
behind another. The bar's raven no longer tells the window where it is through
a preference, which drew the whole window again at each picture.

**The engine is unchanged**: it speaks no more often than before.

Measured (`PTLMuninn --pacing`, the smallest window, a made-up copy at the
engine's rhythm): 60.1 pictures a second, none late by half a picture, at
about 14 % of one processor core, the same as at 50; nothing drawn while the
window is hidden. Over three made-up copies the bar was never ahead of the
engine and never went back, and its largest move between two pictures was
0.44 points where the engine's own steps reach 2.1.

## 53. One director for the raven, and the raven's personality (2026-12-12)

Pierre asked for the raven to become a character across the app: going home
into the logo when the card is ejected, guarding an inbox left with nothing to
sort, a rare second raven (Huginn) when a card is fully protected, a golden
feather now and then, and small moments of personality (curious, shy,
sleeping, impatient, the logo's raven clicked). How each plays is in
`docs/RAVEN_ANIMATIONS.md` and `docs/RAVEN_EASTER_EGGS.md`.

**One director, one layer.** `RavenStage` decides which moment plays;
`RavenLayer`, over the window, draws it where the screens say their pictures
are. Each moment is a pure function of time, so a check or a film can draw any
picture of it, and the screens' own drawing did not change: every screen
without a raven is pixel for pixel what it was.

**A flight wins over play, and nothing waits.** A flight or a celebration
cancels play; a new screen ends what played; nothing is queued for later. One
Muninn at a time, except while Huginn flies with him.

**Only what macOS confirmed.** The raven goes home only after macOS says the
card was ejected (the eject itself is asked for at once, as before); a card
pulled out or a failed eject plays nothing. The guardian comes only after your
own action left nothing to sort, never on launch or on coming back. Huginn
comes only when the engine reports two checked copies on two different
drives, "Safe to format", and no failure or file still waiting; photos you
chose not to keep do not stop him, since "Safe to format" already counts them.
None of it says anything about copies or formatting.

**After an eject the waiting card has no raven for that visit**: the raven
went home into the logo, and two ravens would contradict it. (Changed by
decision 54: he rests in the logo, then flies out to the screen's perch.)

**The logo's raven may be clicked while a raven stands elsewhere**: the logo
plays, the standing raven does not move, so there is still one Muninn in
motion.

**Huginn's memory stays on the Mac.** Three values in the app's own
preferences: whether he came once, when he last came, whether he came for the
last eligible copy. If he could not be shown, he is not counted.

**At rest, nothing is drawn.** Moving moments draw at most sixty pictures a
second on the monotonic clock and only while something moves; the waits
(sleep, a glance) are one-shot wake-ups; the curious raven draws only while its
head turns. Reduce Motion shows still pictures only.

**Either order of the window's notices.** In the running window the layer
sees the new screen before `RootView`'s change of screen reaches the director
(found with `--raven-trial` on 2026-12-12: the flight home then found no
raven and played only the light). The director keeps what the layer saw on
the screen it left (`RavenStage.left`) and settles Huginn's room as soon as
the done screen is laid out, so both orders give the same moment. A new
moment that needs the screen being left reads it there; films call the
director directly and cannot show this, so a new moment is also tried in a
real window.

**Set aside:** a raven that turns its body round to look to its right (its
body faces left; it looks right with its eyes and a cock of the head); sounds;
a setting to turn the easter eggs off.

## 54. The logo is the raven's home, the pictures are his perches (2026-12-12)

Pierre approved the raven's animations and the return to the logo on eject,
then asked for continuity: one Muninn who lives in the logo and goes out to
stand on the pictures of the app, a card with nothing new that he recognizes,
the inbox as a perch whenever it shows, hops along the edge, a nod when a
project is hidden, and the guardian from where he stands. Folded into 0.2.0,
nothing published. How it plays is in `docs/RAVEN_ANIMATIONS.md` and
`docs/RAVEN_EASTER_EGGS.md`.

**Home and perches.** After the flight home he rests in the logo 2.85 s, then
comes out on a curve to the screen's perch: the inbox, the card that waits, or
straight into the flight round a card already in. One one-shot wake-up, set
when the flight home ends; a click on the logo brings him out at once and the
wake-up is gone; a screen with no perch keeps him home until one shows (1 s);
a hidden window cancels it. While he is out, the logo is the brand mark. With
Reduce Motion he simply stands on the perch. No real operation waits for him.

**The inbox is a perch whenever it shows**, with work waiting or not, and he is
already there on a new visit: no entrance on navigation, refresh or launch.
The card that waits is his perch only when the inbox has nothing at all.

**Where his feet may be is measured on the picture** (`Perch`): the flat of a
card's top edge between its rounded and cut corners, the inbox tile between
its rounded corners and clear of its check mark. Where he stands is kept for
the visit and reset on a new screen or picture. Hops (one click) go away from
the pointer, farther with each click in a row, never off the edge; at the edge
he looks down and flies round the picture to its other side (`EdgeFlight`).
This replaces the shy loop of decision 53. No hops while Huginn stands with
him: the pair stays as it landed.

**Four cases on the home screen** (`AppModel.homeClear`, `inboxCaughtUp`):
nothing ever imported (the card that waits), your own action ended the work
(the guardian), coming back to a cleared inbox (he stands there), work waiting
(he stands and looks at it now and then). The guardian is `homeClear`: no
photo, clip or project waits, whether or not the inbox was ever sorted, so
hiding the last project of a projects-only way of working ends the work too.
"All caught up" in the title still needs photos sorted. Hiding a project with
work left brings a nod and nothing else: hiding is not checking, backing up or
culling. The guardian now starts from where he stands (`PerchLoop`) instead of
flying in from the right.

**The card with nothing new shows the card** as the new card's screen does,
in the same three sizes, with the same safety words unchanged; nothing new on
a card never says it is safe to format. After a card is read, a screen with no
picture for him (a question, or a window too small for the card) sends him
home into the logo, without the light that confirms an eject; he never just
disappears.

**Priorities**: card in or out, errors and transfers; then the eject; then the
end of a copy and the guardian; then play; then idle moments. A higher one
ends a lower one; nothing is queued.

**At rest nothing is drawn**, in the logo too: measured with `--raven-trial`
(0.01 to 0.06 % of one processor at rest, nothing drawn while he rests in the
logo). His own glances do not reset the wait before sleep.

**Set aside:** keeping his place on a perch across visits (a new screen puts
him back in the middle, which is calmer and never wrong after a resize); a
flight from one perch to another when the inbox appears or goes while the
screen stays (he simply stands on the new picture, as on any new visit); hops
while Huginn stands with him.

## 55. Every error in the chosen language, from a code and a case word (2026-12-13)

Pierre reviewed every sentence of the window in the six translations (58
sentences reworded, 241 changes in all) and wrote 40 sentences for the errors
that still came in English, with the rule: the window never reads an English
message.

**A code, and a word for the case.** One code can cover several cases: a card
that is gone or another card in its place, a drive that is away or two drives
of one name, a project folder that is missing or one of Muninn's own. The
engine adds `details.ui_reason` where it raises the error, from a short list
written in docs/PROTOCOL.md, and only where the case is certain: a folder that
cannot be read is not a missing card. Settings that are not complete carry
their issues, so the window says the first as the settings screen does. The
window keeps the list it trusts (`Failures.reasons`); an unknown word falls back
to the code, and an unknown code to "Muninn couldn't complete this operation".

**Parsing the English sentence was set aside**: it would break with the first
rewording, and the engine's sentences are for logs and for people who report a
problem. They stay as they are, folded under "Technical details" with the code.

**What macOS says** (an eject, a move to Applications, opening on a card) is
in the Mac's language, not the one chosen in Muninn: the window says its own
sentence and writes macOS's reason to standard error.

Nothing about copying, checking or resuming changed: only how an error is
said, and the words the engine adds to it. Tests: `engine/tests/test_error_reasons.py`,
`test_protocol.py`, and `PTLMuninn --failure-check`.

## 56. "Ask where to import" is on by default (2026-12-14)

Pierre asked for it: a clean import asks "Where should this card go?" unless
the setting is turned off. The question is what makes Muninn import where it
is needed, and the last answer is chosen already, so the usual import stays
two clicks (Clean import, then Import into the project of last time).

- `import.ask_where` is `true` in the engine's defaults, and the window's
  draft starts on too. It still needs project folders: with
  `folders.project_folders` off, nothing is asked.
- Settings saved before keep their value: settings.json holds every setting,
  so a setup made with the old default keeps it off until it is switched on
  in Settings, 3. Nothing rewrites a choice someone may have made.
- The question offers the main inbox as one answer, so turning the setting
  off only saves a click for someone who never imports into a project.
- The tests written before it keep the inboxes without a question
  (`TEST_PROFILE` and the protocol tests' `_ready` turn it off); the default
  has its own tests in `test_import_into_project.py` and `test_protocol.py`.

## 57. A project's Photos Inbox has the To Cull and To Import folders (2026-12-14)

Pierre, after trying 1.0.0: an import into a project put its photos straight
in the project's `_Photos Inbox`, "it didn't put it in To Cull or To Import.
So it skipped those two subfolders that we decided for the structure of our
photos inbox". He wants the project's inbox to follow the main inbox's
folders; straight into the project's photo folder stays as it is.

- Into a project with `import.project_photos` set to `inbox` (the default),
  and into a folder laid out another way, the photos go to
  `<project>/<inbox>/<to_cull>`, and the marked photos of a card said to be
  culled go to `<project>/<inbox>/<to_import>` (by month there too when
  `import.picks_by_month` is on). The same settings, the same names.
- So "Already culled this card?" is asked into a project as in the main
  inbox, after "Where should this card go?", when the card has marked photos
  and `import.ask_already_culled` is on. Into the photo folder
  (`photo_folder`) it is still not asked: marks change nothing there.
- `projects` and `summary.into` give `photos` as the To Cull folder and a new
  `inbox` (the project's Photos Inbox, `""` into the photo folder), so the
  screens name the folder the photos really land in.
- Photos an earlier import left at the top of a project's inbox stay where
  they are: Muninn does not move files on the working drive.
- Shipped as 1.0.1.

## 58. The app's own Python never gives way to another, and says why it did not start (2026-12-17)

A user on an M5 Mac with macOS 27.2.1 could not use 1.0.1 from the disk image:
"an authorization error about Python". A build from source worked. The same
disk image, marked as a Safari download, worked on Pierre's Mac with the same
macOS, so the cause is on that Mac, and the window could not say it: when the
app's own Python failed its start test, the error was thrown away and the
window looked for a Python of the Mac, then said only that Python 3.11 or later
was missing. On a Mac without Apple's command line tools, trying
`/usr/bin/python3` opens Apple's dialog offering to install them.

- **No other Python for the app made by package.sh.** When the app carries its
  own Python and it fails, the window says so (`own_python`,
  `failure.ui.own_python`) and tries nothing else. Another Python is not the
  one the app was made and checked with, and a failure hidden behind it cannot
  be reported. A build of `app/build.sh` still finds the Mac's Python, as
  before.
- **The start test says why.** It reads standard error through a pipe instead
  of throwing it away, keeps its last 2,000 characters, and says how the Python
  ended: an exit status, a signal ("killed by signal 9 (SIGKILL)"), or no
  answer within 60 seconds (it is then stopped). A first start can be slow
  while macOS checks a downloaded app, so the test runs away from the window's
  thread. The message names the ending and the line of standard error that
  says the most; the technical details add the Python's path and the last
  lines it wrote.
- **"Report a problem" only opens a filled form.** On the failure screen,
  beside "Technical details", and in the Help menu, it opens the GitHub issue
  form (`.github/ISSUE_TEMPLATE/bug_report.yml`) in the browser with the
  version, macOS and the Mac filled in, and from the failure screen the
  sentence and the technical details, cut to 1,500 characters so the address
  stays short. The app sends nothing: the person reads what is filled in, and
  posts it or not. Sending a report from the app itself was set aside: it
  would need a server or a token, and a person could not see first what goes
  out.

Tests: `PTLMuninn --failure-check` (the code, the technical details, the
address and its encoding, the cut), and a packaged trial with the app's
Python library taken away on purpose in a copy.

## 59. When macOS refuses a folder, Muninn names it and says where to allow it (2026-12-18)

A user of 1.0.1 on macOS 27.2.1 got "PermissionError: [Errno 1] Operation not
permitted" in the technical details of the failure screen while choosing the
folders, and saw no question from macOS. That is a privacy setting of the Mac:
a folder in Documents, on the Desktop, in Downloads or on a network drive, an
external drive, and a card are each kept closed until the person allows
Muninn, and a "Don't Allow" is remembered by macOS, even after Muninn is
deleted and installed again. The engine got `EPERM` and said it as an
internal error with no folder, or not at all: Python's `Path.is_dir()` turns
it into False, so a refused folder looked like a drive that is not connected,
and a refused card was left out of the cards.

A trial on macOS 27.2.1 with a copy of the app under another identity
(`com.pierretlambert.muninn.tcctest`) showed that macOS asks for a folder in
Documents even without a usage sentence for it, and that a folder only Full
Disk Access opens (in `~/Library`) is refused with no question at all.

- **A code of its own: `not_permitted`.** Only `EPERM` is macOS saying no;
  `EACCES` is the folder's own permissions and stays what it was. The error
  carries the folder (`path`), what Muninn was doing (`step`) and, where it
  came from no known step, the place in the engine (`where`), so the technical
  details always say which step failed, even when Python gave no folder.
- **The engine opens a drive before it says it is there.** `resolve_drive`
  lists the first entry of the folder or the volume. That is also what makes
  macOS ask, right when the folder is chosen, instead of in the middle of an
  import. A refused drive is never "not connected".
- **A card macOS keeps closed is named.** `sources` adds `refused`: the
  volumes that could be a card (removable, FAT or exFAT) that Muninn cannot
  open.
- **A run that macOS stops is interrupted, not failed.** It stops at the first
  refusal with `reason_code` `not_permitted`, counts no file as failed, and
  Continue picks it up once the folder is allowed.
- **The window says it in seven languages, with one button.** The sentence
  names the folder and the place in System Settings (Privacy & Security,
  Files & Folders, and Full Disk Access when it is not listed there), with
  macOS's own names for them in each language. "Open Privacy & Security"
  opens that pane (`x-apple.systempreferences:com.apple.preference.security?Privacy_FilesAndFolders`,
  checked on macOS 27.2.1). Back from System Settings, the settings screen
  asks the engine again.
- **Clearer questions from macOS.** The app carries a sentence for each
  question macOS may ask (removable volumes, Documents, Desktop, Downloads,
  network volumes) in the seven languages (`Resources/*.lproj/InfoPlist.strings`),
  checked by `app/check_strings.py`.

Asking for Full Disk Access up front was set aside: it is far more than
Muninn needs, and macOS never asks for it, so the person would have to find it
alone.

Tests: `engine/tests/test_not_permitted.py` (each step, a refused card, the
run, the project folder, the path the "Choose a folder…" button takes, an
error with no folder), `test_protocol.py` (a real refusal with a locked
folder), `PTLMuninn --failure-check`, and the pictures `03-setup-folder-refused`,
`08-no-card-card-refused`, `20-stopped-not-permitted` and
`23-failure-not-permitted*`.

## 60. Muninn's own data lives in Application Support, and moves there by itself (2026-12-21)

Until 1.0.2 the settings, the ledger and the receipts were in
`~/Pictures/PTLMuninn`. Apple's file guide keeps Pictures for what people make
and says never to put there the files an app manages by itself. Someone tidying
Pictures could throw away the import history, and a security tool that guards
Pictures could close it to Muninn. A user of 1.0.2 got "unable to open database
file" there; the cause on that Mac is not known, and this change is not
presented as its fix. Pierre agreed to the design on 2026-12-21.

- **Automatic, and nothing said.** It is Muninn's internal data: there is
  nothing for a person to decide, and a question about moving files would only
  worry. The release notes have one line about it.
- **Copy, check, switch.** The copy is made beside the new place, compared byte
  for byte, opened, and named in one step, so there is never a half-moved
  folder in use. The ledger's `-wal` file goes with it: it holds the last
  imports when Muninn did not close well. The old folder is only read, never
  even opened with SQLite, which would write in it.
- **Anything that goes wrong leaves the old folder in use**, with a line in the
  log, and the move is tried again at the next start. It waits when a run is in
  progress there, and never happens when that folder is a link someone made.
- **The old folder is renamed at the second start**, once the new one has
  opened again: "PTLMuninn (old, safe to delete)", in the language of the
  window, which sends the name with `hello`. A name that says what to do is
  better than "-old", which leaves people wondering. Deleting it, or moving it
  to the Trash, was set aside.
- **"Safe to delete" is only said of a folder whose whole content was copied.**
  Pictures/PTLMuninn could have been chosen as the working drive, or hold
  photos; an older Muninn opened since could have added imports to it. One file
  or folder that is not in the note of what was copied, or that changed, and
  the folder keeps its name. Only Muninn's own files are ever copied.
- **Going back to 1.0.2 after the rename starts with an empty history**: that
  version looks for the old name. Renaming the folder back is the way out.
- **A history that does not open is said** (code `history`), instead of an
  internal error or, worse, an empty history: a folder that cannot be looked
  into is never taken for a first start. "Start with a new history" erases
  nothing and keeps the settings if they can be read. It is not offered when
  another Muninn has the ledger open or the disk is full, which a new history
  would not solve. The technical details say who owns the folder and what can
  be read and written in it.
- **The command line moves nothing**, so that `muninn plan` still writes
  nothing, and a checkout newer than the installed app does not take its data
  away. `--data-dir` and `MUNINN_DATA_DIR` are used as they are.

Tests: `engine/tests/test_data_folder.py` (each way the move can fail, the
`-wal` file, a run cut short before the move, what forbids the rename, the
three starts through the protocol in a home folder made for the test),
`PTLMuninn --failure-check`, and the pictures `23-failure-history*`.

## 61. Muninn remembers the memory card switch, and puts it back after an update (2026-12-21)

Decision 44 left "Open Muninn when a memory card goes in" to macOS alone. Pierre
asked whether it survives a version change. It did not: his switch was on since
2026-12-11, and when he opened 1.0.3 after replacing the app in Applications,
macOS answered "record not found" for the watcher (its own log, 13:22:22), so
the switch was off. The older version's watcher was still running, so cards
would have opened Muninn until the next restart, and then no longer, without a
word. Whether the in-app update loses it too could not be told (the log does
not go back to one), so the same repair serves both.

- **The choice is remembered in the app's own defaults**, which no update
  touches, and each start puts back what macOS lost. Not in `settings.json`:
  the reasons of decision 44 still hold.
- **For the people who already have the switch on**, no version before this one
  remembered it. The older watcher, still running at the first start after an
  update, tells that it was on. Someone who restarts the Mac between the
  update and that first start has to turn it on once more.
- **Every new version registers its watcher again.** Apple's header asks for it
  when the program changed ("it may not launch"), taking the old one away
  first. Three tries, then the next start tries again.
- **Off stays off.** Turned off in Muninn or in System Settings, it is never put
  back, even when the update makes macOS forget that too.
- macOS may show its own notice, "can run in the background", after an update.
  That is macOS's, and Muninn has no say in it.

Tests: `PTLMuninn --card-switch-check`. What macOS itself does can only be seen
in a real update of an installed app: the log line of `CardSwitch` says what
each start did.

## 62. The raven croaks when a card is done (2026-12-26)

Pierre asked for "a raven sound like croa croa when it is done importing a
card".

- **Only when all went well.** Someone who hears it is not looking at the
  screen and may format the card next. One file that failed, a run that was
  stopped or cut short: silence, which means "come and look". The same for a
  photo or a folder the card could not give: it never enters a run, so no run
  counts it as failed, and the croak asks "Safe to format" whether there is one.
- **Once for the whole operation.** With the copy to the backup drive set to
  "Always", it comes after that copy. A field backup croaks too: silence after
  one would sound like a failure.
- **It does not say "Safe to format".** It says that what was asked is done;
  the done screen still says what the card lacks.
- **A switch, on at first**, in Settings, More: cards are also imported in
  churches and in shared offices. It is this Mac's, so it is in the app's own
  defaults, like the language, and not in `settings.json`. Turning it on plays
  the croak once.
- **A real raven, that anyone may pass on**, since the app is under GPL-3.0.
  Pierre chose the raven of Black Sand Basin in Yellowstone, recorded by David
  Restivo for the National Park Service:
  https://www.nps.gov/yell/learn/photosmultimedia/sounds-raven.htm. The park's
  sound library says its files "are in the public domain" and asks for the
  credit, which is in the README and in the notices of the app. Recordings
  under a non-commercial license (xeno-canto, Animal Diversity Web) or from a
  music subscription were left aside.
- **Its first two croaks**, with their own second between them, which Pierre
  liked better than the last two, closer together. `Resources/raven-croak.wav` is made
  from `yell-RavenBlackSandBasin.mp3` (SHA-256 538acbc5...797fbf13) with
  `ffmpeg -i yell-RavenBlackSandBasin.mp3 -map_metadata -1 -af
  "atrim=3.86:5.56,asetpts=PTS-STARTPTS,highpass=f=200,highpass=f=200,volume=13dB,afade=t=in:d=0.04,afade=t=out:st=1.38:d=0.32"
  -c:a pcm_s16le raven-croak.wav`. The rumble of the hot springs under 200 Hz is
  taken out; nothing else is changed.

Tests: `PTLMuninn --raven-check` (the rule, the switch, the file) and
`--selftest --do`, which counts the croaks of a whole import.

## 63. The Mac stays awake during a copy (2026-12-31)

sebus066, who made a window for Windows and Linux, saw that nothing kept the
Mac awake during a copy. A Mac left alone could go to sleep in the middle of a
long import. Nothing was lost, but the copy waited until someone came back.

- **Only while files are copied, compared or read for the first time**: the
  import, a run that is continued, the copy to the backup drive, "Compare", and
  the one reading of the working drive. Not while a card waits on screen.
- **The screen still turns off.** Only the sleep of the Mac is held back, with
  the request Apple has for work a person started (`.userInitiated`).
- **Closing the lid still puts the Mac to sleep**, and so does "Sleep" in the
  Apple menu: that is the person's choice. The run is then continued as after
  any interruption.
- **On battery too.** A copy that stops halfway helps nobody, and the run can be
  continued if the battery ends.
- **No switch.** It lasts as long as the copy, and nobody has a reason to want
  the copy to stop.
- **In the window, not in the engine**: it is the Mac's, and the engine used
  from a terminal has `caffeinate`.

Tests: `PTLMuninn --awake-check`, and `--selftest --do`, which fails when a
copy runs without it or when it is still held after the end.
