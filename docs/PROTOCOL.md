# Interface to engine protocol

Version 3. The only implementation is `engine/muninn/server.py`. The tests in
`engine/tests/test_protocol.py` drive it exactly the way the app does.

The window (SwiftUI) holds no import logic. It starts the engine as a child
process and exchanges JSON with it. Any other interface (a Windows window, a
web page, a script) can do the same without touching the engine.

## Transport

- The interface starts `python -m muninn [--data-dir DIR] serve`.
- Requests go to the engine's **stdin**, answers and events come from its **stdout**.
- UTF-8, **one JSON object per line** (JSON Lines). No line is ever anything else.
- **stderr** is a log for humans. It is never parsed.
- Environment: `MUNINN_PROFILES` (optional) is a list of folders where named
  profiles are looked for.

One request runs at a time, in the order received. The two exceptions are
`cancel` and `ping`, which are answered at once, even in the middle of a copy.

## Messages

Request:

```json
{"id": 7, "method": "scan", "params": {"root": "/Volumes/Untitled"}}
```

`id` is chosen by the interface (number or string) and comes back on the
answer. `params` may be left out.

Answer, success:

```json
{"id": 7, "ok": true, "result": {"scan_id": "scan-1", "photos": 482}}
```

Answer, failure:

```json
{"id": 7, "ok": false, "error": {"code": "source_gone", "message": "Untitled is not connected", "details": {}}}
```

`message` is a plain sentence that can be shown as it is. `code` is for the
interface to decide what to do.

Event (only while a request is running, always before its answer):

```json
{"event": "progress", "id": 7, "data": {"phase": "copy", "files_done": 12, "files_total": 150}}
```

A line that is not valid JSON, or has no `method`, gets an answer with
`"id": null` and the code `bad_request`. The engine keeps listening.

## Lifetime

- The engine opens the ledger on the first request. Without `--data-dir`, that
  is also when Muninn's own data moves, once, from the folder it was in until
  1.0.2 to the one the system gives an app (decision 60). A move that fails is
  no error: the engine goes on with the old folder and tries again the next
  time it is started. `hello` says which folder is in use (`data_dir`).
- When the data folder or the ledger cannot be opened, every request answers
  with the code `history`, and each new request tries again.
- `shutdown` ends it after answering.
- **If stdin closes** (the window quit or crashed), the engine stops the run in
  progress and exits with code 0. The run is recorded as `cancelled`, every
  finished file stays, and `hello` lists it under `unfinished` next time.
- If the engine itself is killed, the next `hello` finds the run it left and
  lists it the same way.

## Error codes

| code | meaning |
| --- | --- |
| `bad_request` | unknown method, missing parameter, unknown `scan_id` or `plan_id` |
| `config` | the settings or a profile are wrong; `details.problems` and `details.issues`, or `details.keys` |
| `no_card` | no card is connected and no `root` was given |
| `choose_card` | several cards are connected; `details.sources` lists them |
| `volume_not_found` | a drive of the settings is not connected; `details.drive` says which, `working drive` or `backup drive`, so the window can say it in its own language |
| `volume_mismatch` | a drive with the right name but another disk ID is connected. Nothing is written to it |
| `source_gone` | the card was pulled, or another card is in the reader |
| `destination_gone` | the destination drive was pulled or is not the one the run started on |
| `destination_full` | no room left |
| `not_permitted` | macOS did not let Muninn open a folder, a drive or a card (`EPERM`, "Operation not permitted"): a privacy setting of the Mac, not a missing drive. `details.path` is the folder macOS refused, or `""` when Python did not say; `details.step` is what Muninn was doing (`open the working drive`, `open the backup drive`, `look for a card`, `read the card`, `check the drive`, `copy`, `make the project folder`, or the name of the method); `details.where` is the place in the engine (`file:line in function`) when the error came from no known step. A drive or a card adds `details.drive` or `details.source`. The window names the folder and offers System Settings, Privacy & Security, Files & Folders (decision 59) |
| `history` | Muninn's own data folder, or the ledger in it, cannot be opened (decision 60). `details.path` is the folder, `details.reason` what SQLite or the system said; `message` adds what can be seen of the folder and done in it, for a report. `details.can_start_new` is true when `new_history` is an answer: not for a folder given with `--data-dir`, nor when another Muninn holds the ledger or the disk is full |
| `needs_answer` | `run` was called on a plan with open questions; `details.needs` |
| `busy` | another run holds the lock |
| `cancelled` | the request was stopped by `cancel` (for requests other than `run` and `resume`) |
| `error` | any other refusal, explained by `message` |
| `internal` | a bug. The traceback is on stderr |

### The case behind a code: `details.ui_reason`

Where one code covers several cases, `details.ui_reason` names the case with a
word that does not change. The window says the case in its own language from
that word and the code, and never reads `message`, which stays the English
sentence for logs and for "Technical details". An error with no case to tell
has no `ui_reason`. A word is added only where the case is certain: a card
that cannot be read is not a missing card, and has none.

| code | `ui_reason` | when |
| --- | --- | --- |
| `volume_not_found` | `working_unset`, `backup_unset` | no drive of that role is set |
| `volume_mismatch` | `duplicate_drives` | two connected drives have the drive's name |
| `source_gone` | `card_missing` | the card a run needs is not connected |
| `source_gone` | `wrong_card` | another card is in its reader |
| `destination_gone` | `wrong_destination` | the drive there is not the one the run started on |
| `destination_gone` | `folder_create` | a project folder could not be made |
| `destination_exists` | `folder_exists` | a folder of that name is already there |
| `config` | `backup_only` | only `field_backup` can go to the backup drive |
| `config` | `backup_unset` | no backup drive is set |
| `config` | `same_drive` | the backup drive is on the working drive |
| `config` | `project_required`, `project_invalid`, `project_reserved`, `project_missing`, `project_disabled` | a project folder: none given, not a folder of the working drive, one of Muninn's own, not there, or project folders are off |
| `config` | `month`, `day` | the month or the day of a project folder cannot be read |
| `config` | `settings_read`, `settings_unknown` | the settings file cannot be read, or has settings Muninn does not know |
| `config` | `profile_missing`, `profile_invalid` | no profile of that name, or one that cannot be read |
| `config` | `path`, `pattern` | a folder setting holds `..`, or a name holds a word Muninn does not know |
| `error` | `card_missing` | the card asked for by `source` is not connected |
| `error` | `run_missing` | no run has that number |

A `config` error from settings that are not complete (`set_settings`, `plan`)
carries `details.issues` instead: the same `{field, code, message}` as the
issues of `preview`, so the window says the first as on the settings screen.

`run` and `resume` do not fail when a drive is pulled or the run is cancelled.
They answer normally, with `state` set to `interrupted` or `cancelled`.

## Methods

### Session

`hello` → `{protocol, engine, pid, platform, data_dir, exiftool, problems, issues, profile, unfinished}`

Call it first. `protocol` is this document's version. `problems` lists what is
missing in the settings, in plain words (empty when ready); `issues` says the
same thing in a form a screen can use (see Settings). `exiftool` is false
when ExifTool was not found (dates then come from the files' own times).
`unfinished` is the list of runs that can be continued (see `resume`).

`hello` takes `{old_folder_name}` (optional): the name, in the person's
language, that says the folder used until 1.0.2 can be deleted ("PTLMuninn
(old, safe to delete)"). The engine gives it to that folder once its data has
moved, not in the process that moved it but in the next one, and only if the
folder holds nothing but what was copied. A rename that is not possible is
never an error.

`new_history` → `{data_dir}`. Only after `history` with `can_start_new`: starts
an empty ledger in the folder the system gives an app, with the settings, the
receipts and the profiles of the other one when they can be read. The data
that cannot be opened is not erased: it stays in the old folder, or is put
aside next to the new one. Call `hello` next. When the ledger is open, it is
refused (`bad_request`).

`ping` → `{busy}`. Answered at once.

`shutdown` → `{}`.

`cancel` `{id}` → `{cancelled}`. Asks the request `id` (default: the running
one) to stop. The stopped request still sends its own answer.

### Settings

`get_settings` → `{settings, problems, issues, data_dir}`

`issues` is a list of `{field, code, message}`, one for each thing wrong or
missing, empty when the settings can be used. `field` is the setting it is
about, written as a path (`working_drive`, `folders.inbox`, `names.photo`,
`import.backup_card`). `code` lets a screen say it in its own language:
`missing` (no working drive is set), `same_drive` (the backup drive is the
working drive), `empty` (a folder has no name), `path` (a
folder name that leaves the drive), `placeholder` (a month or day folder with
no date in it), `name` (a file name pattern without `{current_filename}`), `pattern` (a
pattern with a placeholder Muninn does not know), `choice` (a value that is not
one of the allowed ones), `schema`. `message` is the sentence in English, and
`problems` is the list of these sentences.

The folders of the settings (`folders`), all inside the working drive: the
Photos Inbox (`inbox`, with `to_cull`, `to_import` and `to_delete` inside it),
the Videos Inbox (`videos_inbox`, with `to_organize` inside it, then
`day_folder` for each day), `card_backups` with `card_backup_folder`, and the
project folders: `project_folders` (true or false), the pattern of their name
`month_folder`, and the two folders a new one is given, `lightroom` for the
photos that are kept and `project_videos` for the clips that were organized.
These three take the words `{yyyy}`, `{yy}`, `{mm}`, `{dd}`, `{yyyymmdd}`,
`{project}` and the words of `project_words`; another word between braces in
one of them is an issue with the code `pattern`. Words between braces are read
whatever their case, in every name of the settings: `{YY}` is `{yy}`. A `/` in `month_folder` puts the project folder inside another
folder (`{yyyy}/{yy}{mm}{dd}-{project}`: a folder per year, the project
folders in it); `..` in it is an issue with the code `path`.
`project_extra` is a list of more folders a new project folder is given,
empty, such as `"Exports"` or `"Project Files/Edit"`. Each line takes the same
words and may hold a `/`. It is checked line by line: an issue names the line,
`folders.project_extra.2` for the third, with the code `path` (`..`) or
`pattern`; a line left empty is no issue, and `set_settings` saves no empty
line. Something else than a list is an issue with the code `choice`.
`project_words` is a list of words of your own for project folders, none by
default: `[{"name": "client", "example": "Acme"}]`. A word's name starts with
a letter and holds letters, digits, `-` and `_`, is read in lower case (and
without braces), and is not one of Muninn's (the date words, `project`,
`card_name`, `current_filename`); otherwise, or when it is there twice, the
line is an issue `folders.project_words.0` with the code `word`. The example is
shown in the word's empty box when a project folder is made. `set_settings`
saves no word with no name.
Version 2 had `videos` (a holding folder inside the month) and
`new_month_subfolders`: a settings file that still has them is read into the
new ones, and a patch that names them is refused as unknown.

What a clean import takes and how it names it:

- `names.rename_photos` and `names.rename_videos` (true or false): rename on
  import, per kind. False keeps the name the camera gave, for the file and for
  what travels with it. `names.photo` and `names.video` are the patterns, kept
  while the switch is off, and checked only while it is on. (`names.date_undated_videos` of earlier versions is
  read as `rename_videos`.)
- `names.keep_clip_xml` (true or false): the XML file a camera writes next to
  a clip travels with the clip. It is recognised on any card: an XML in the
  clip's folder that has the clip's name, alone or followed by `M` and two
  digits. False, the default, leaves it on the card, and it does not hold
  back "Safe to format".
- `picks`: what makes a photo a marked one. `stars_min` (0 to 5, 0 turns
  stars off), `color_labels`, `lightroom_flag`, `protected_in_camera` (true
  or false).
- `import.old_photos`: `ask`, `leave_out` or `include`, for photos older than
  the last import.
- `import.ask_where` (true or false, true by default since decision 56): each clean import
  first asks where it goes, the main inbox or a project folder (the need
  `where`, see Importing into a project). It needs `folders.project_folders`.
- `import.project_photos`: `inbox` (the default) or `photo_folder`: where the
  photos of an import sent into a project go (see `projects`, decision 46).

A wrong value is an issue with the code `choice`. A field backup takes the
whole card as it is, whatever these say.

`set_settings` `{patch}` → same. `patch` has the shape of the settings; only
the keys given change. Unknown keys are refused with `config`, and so is a
change that leaves any issue other than the missing working drive
(`details.problems`): a pattern Muninn cannot use is never saved.

`list_profiles` → `{profiles: [{id, name, note, path}]}`. `name` and `note` are
the profile's own `profile_name` and `profile_note`: what a person reads when
choosing a setup.

`preview` `{profile, patch, place}` → `{layout, working_drive, backup_drive, drives, problems, issues}`

Where a sample photo, a pick and two clips would go, and what a new project
folder would be. With no parameter it uses
the settings in use; `profile` (an `id` or a path) shows a profile without
applying it; `patch` lays a change that is not saved yet over either. `place`
is the word to put where the project folder's pattern says `{project}` (a
settings file that still says `{place}` is read the same way). `layout` holds paths
inside the working drive: `day`, `day_folder` (the name of that
day's folder inside the videos, so that a screen drawing the folders as a tree
can tell it from a camera's folder), `photo`, `pick` (a marked photo when the
card was already culled: straight inside the To Import folder, or inside a
folder named after the month there when the setting `import.picks_by_month` is
true), `video` and `action_video` (in the Videos Inbox:
`folders.videos_inbox`, `folders.to_organize`, the day, then the camera when
the settings keep cameras apart), `card_backup` (the folder of one field backup, named
by the pattern `folders.card_backup_folder`, whose words are `{yyyy}`, `{mm}`,
`{dd}`, `{yyyymmdd}` for the day of the backup and `{card_name}` for the
card's name, or its camera brand when it has none), `project_folders` (the
setting `folders.project_folders`), `project_folder` (the name
`project_folder` would give today with `place`, or `""` when the settings
have no project folders) and `project_subfolders` (the two folders it is
given, empty: `folders.lightroom` and `folders.project_videos`, with their
words between braces filled in the same way; a word of `project_words` takes
its example, or its name in capitals), and `project_extra` (each line of
`folders.project_extra` as it would be made, line for line, `""` for a line
that gives no folder). The real planner places the files, on a drive that does not exist, so
the preview cannot differ from an import. Reads and writes nothing.

`issues` and `problems` are those of the settings being looked at, so a
settings screen can mark the field to correct before anything is saved. Here
`issues` also has `backup_drive` / `same_drive` when the backup drive is connected
and sits on the same disk as the working drive (a folder of it, for example): only
the connected drives can tell, so `get_settings` does not say it. `drives` says it
too, as the `problem_code` `same_drive` of the backup drive. When an
issue makes the layout impossible to work out (`pattern`, `placeholder`,
`name`, `empty`, `path`, `choice`), `layout` is `null` and the call still
answers. `drives` has the shape of the `drives` method, for the drives of the
settings being looked at: it says whether each one is connected right now.

`apply_profile` `{profile}` → same as `get_settings`, `issues` included. `profile` is an `id` from
`list_profiles` or the path of a `.json` file. The disk IDs of the connected
drives are recorded at the same time.

`bind_drives` → `{bound}`. Records the disk ID of each drive of the settings
that is connected and has none yet.

### Drives and cards

`drives` → `{drives: [{role, name, connected, problem, problem_code, problem_reason, problem_path, root, free, key}], volumes: [...]}`

`role` is `working` or `backup`. The backup drive is listed only when the
settings name one (`backup_drive`). When a drive is not usable,
`problem` is the sentence in English and `problem_code` the error code behind
it (`volume_not_found`, `volume_mismatch`, `not_permitted`), for a screen in
another language. `problem_reason` is its `ui_reason` (see Error codes), or
`""`. `problem_path` is the folder macOS refused when `problem_code` is
`not_permitted`, else `""`. A folder that macOS refuses is never said to be
away: the engine opens a drive before it says it is connected.

`sources` → `{sources: [{id, label, root, is_card, volume_name}], refused: [{name, root}]}`.
The cards connected now. `refused` lists the volumes that could be a card
(removable, FAT or exFAT) but that macOS does not let Muninn open, so the window
can name them instead of leaving them out.

`source_present` `{scan_id}` → `{present}`. Whether the card of that scan is
still in: the same card, at the same place. False when it was pulled out, and
when another card took its place. It reads the top of the card only, so a
screen that shows a card can ask every second or two and go back to the screen
with no card when the answer is false.

### Reading a card

`scan` `{root}` or `{source}` or `{}` → `{scan_id, source, label, files, photos, videos, bytes, cameras, from, to, warnings, unrecognised, unrecognised_count}`

Reads only. With no parameter, the only connected card is read. Progress
events: `{phase: "read" | "metadata", done, total}`.

`plan` `{scan_id, options, items}` → `{plan_id, scan_id, mode, ready, needs, summary, dest_root, dest_volume, options, items?}`

Writes nothing. `options`:

| key | meaning |
| --- | --- |
| `mode` | `clean_import` (default) or `field_backup` |
| `already_culled` | `true`, `false`, or left out (not answered) |
| `include_old` | `true`, `false`, or left out |
| `remember_skip` | with `include_old: false`: the person said "No, skip them". When the run of this plan starts, the older photos it leaves out are recorded as not kept, so the card is not asked about them again and they stop holding back "Safe to format". A plan alone records nothing, and neither does a field backup |
| `bring_back` | card paths to import although cleared or lost |
| `leave_out` | card paths to skip this time |
| `recopy_all` | field backup: copy the whole card again |
| `skip_learning` | go on without reading the working drive first (see `learn`) |
| `into` | clean import: where it goes. `""` = the inboxes, as always; a folder of the working drive (a path inside it, or a full path) = into that project (see Importing into a project). Left out: the inboxes, or the question `where` when `import.ask_where` is on |
| `to` | `backup` copies the card to the backup drive of the settings instead of the working drive, with the mode `field_backup`. It is a run of its own, made from the card after the card was brought in (see `card_copy` under Running). What it copies is `layout`. Fails with `config` when no backup drive is set, when it is the working drive, or when the mode is not `field_backup`, and with `volume_not_found` when it is not connected |
| `layout` | with `to: backup`: `card` copies the card as it is into a folder of Card Backups; `import` copies the files the import brought in, from the card, to the same folders and under the same names as on the working drive (decision 49): the place the run that brought each file in gave it, not where a photo app moved it since. A file the import did not take is not copied, and a file already there that is the same (put there by a sync tool) is read in full and taken as the copy (`adopt`); another file under that name is never replaced. Left out: the setting `import.backup_layout`. The plan writes the answer into its `options`, and its `summary` has `layout` and, for `import`, `not_imported` |

Unless it goes into a project (`into`), a clean import never asks where clips
go: they arrive in the Videos Inbox, and no project folder is made or written
in by a run (see `project_folder`). An option this version does not know, such
as the `places` of version 2, is ignored.

`needs` is the list of questions still open. The plan can run when it is empty
(`ready` is true). Each has a `type`:

| type | fields | answer with |
| --- | --- | --- |
| `where` | `choice`, `project` | `options.into` (see Importing into a project) |
| `already_culled` | `picks` | `options.already_culled` |
| `old_photos` | `count`, `from`, `to`, `days[{day, camera, on_card, already, older, older_files, already_files}]`, `known_on_drive` | `options.include_old` |
| `unfinished_run` | `session`, `kind`, `left` | `resume` or `abandon` first. `unfinished` says which drive that run writes to (`to`) |
| `learn_drive` | `folders`, `names` | `learn`, or `options.skip_learning` |
| `space` | `needed`, `free` | free some room |
| `destination_inside_source` | | change the working drive |
| `destination_read_only` | | change the working drive |

An **older** photo (`status` `old`) is one the ledger has never met, taken
before the newest photo *of this same card and camera* that was already
imported or decided on. Only a file of the card itself moves that mark: an
export or another card's photos on the working drive never make a photo older.
`days` gives, for each shooting day that holds older photos, how many files of
that day are on the card, how many are already on the working drive and how
many are the older ones; `older_files` and `already_files` name those files by
their place on the card, in the order they were taken. `known_on_drive` is how many photos and clips the
ledger knows on the working drive, which is what the card was compared with.

`summary` for a clean import: `label`, `photos_new`, `videos_new`,
`photo_shots_with_marks`, `to_cull`, `to_import`, `already_imported`,
`seen_not_kept`, `old_left_out`, `lost_track`, `changed`, `unreadable`,
`unrecognised`, `blocked`, `renamed_for_conflict`, `sidecars`, `files_to_copy`,
`bytes_to_copy`, `from`, `to`, `cameras`, `photos_on_card`, `videos_on_card`,
`other_files_on_card`, `free_space`, `by_kind`, `files_coming`,
`files_coming_with_old`, `coming`, `coming_with_old`.

`by_kind` holds the same counts for photos alone and for videos alone, so a
screen can put each number on the side it belongs to:
`{photo: {new, with_marks, already_imported, old_left_out, seen_not_kept,
lost_track, changed, unreadable}, video: {...}}`. `with_marks` counts the new
photo files that carry a pick mark (`photo_shots_with_marks` counts shots: a
RAW and its JPEG are one shot and two files). `files_coming` is what the plan
brings in as it stands, in files, sidecars included; `files_coming_with_old`
is what it would bring in if the older photos it leaves out came too. A small
file that does not travel (a clip's XML, from any camera, unless `names.keep_clip_xml`) is not
counted. `coming` and `coming_with_old` say the same two counts in their parts,
`{photos, videos, sidecars, files}`, so that a screen can say what a total is
made of: 486 photos, 1 video and 30 sidecars are 517 files.

`summary` for a field backup: `label`, `folder`, `files_to_copy`,
`bytes_to_copy`, `photos`, `videos`, `already_backed_up`, `files_on_card`.

With `"items": true`, `items` lists every file:
`{rel, kind, size, status, action, reason, dest, capture, camera, is_pick, pick_reasons, warnings}`.
`status` is `new`, `changed`, `old`, `imported`, `seen_not_kept`, `lost_track`,
`backed_up` or `unreadable`. `action` is `copy`, `adopt` (a file that looks the
same is already there; the run compares both in full), `skip` or `blocked`.

`room` `{scan_id, options}` → `{drives: [{role, name, connected, free, ways}]}`

The room each way of bringing the card in needs, on each drive, known before
anything starts. On the working drive, `ways` has `clean_import` (planned with
`options`, as answered so far) and `field_backup`; on the backup drive,
`card_copy`, the copy of the card as it is, or `import_copy` when
`import.backup_layout` is `import`: what the clean import would bring in, plus
what earlier imports brought in that the backup drive lacks. Each is `{needed, fits}`: the bytes
the plan would copy (0 for what is already there), and whether they fit with
256 MB kept free. A drive that is not connected, or that cannot be used (the
backup drive on the working drive's own disk), has `connected: false` and no
ways; a way that cannot be planned is left out. Writes nothing.

### Running

`run` `{plan_id}` → the run:
`{id, kind, to, layout, into, state, reason, reason_code, source_id, label, started_at, finished_at, files, done, failed, left, receipt, folders, failures, card_copy}`

`to` is the drive the run writes to: `working`, or `backup` for the copy of the card
onto the backup drive. A run that is picked up again says it too. `layout` is
how that copy was made, `card` or `import` (see the plan option), and `""` for a
run onto the working drive.
`into` is the project folder a clean import went into, or `""` (see Importing
into a project).

A plan runs once. `state` is `completed`, `completed_with_errors`,
`interrupted` (a drive was pulled or is full) or `cancelled`. `reason` is a
sentence in English; `reason_code` is the same thing as a word, for an
interface in another language: empty, `cancelled`, `source_gone`,
`destination_gone`, `destination_full`, `not_permitted`, `failures_in_a_row`
or `some_failed`. A run that macOS stops (`not_permitted`) is `interrupted`,
never counted as failed files: once the folder is allowed again, `resume`
picks up where it stopped.

`folders` is where the files of the run are, one entry per folder a person
would open: `[{root, path, photos, videos, edits, files}]`. `path` is inside
the drive mounted at `root`: the inbox folder of the photos (to cull, to
import), the folder where clips wait to be organized, or the folder of a card
backup. A copy on the backup drive with the import's folders opens at the same
folders as the import. Only files that were copied, checked and named are counted, so a run
that was cut short or had a failure shows what is really there. `photos` and
`videos` count photos and clips; `edits` counts the edit files (`.xmp`,
`.acr`, `.dop`, `.pp3`); `files` also counts the other small files that travel
with them. The inbox folders come first.

`failures` names each file of the run that could not be copied, in the order of
the run: `[{file, path, code, reason}]`. `file` is its name and `path` where it
is on the card (or the folder laid out like one). `code` says why as a word, for
an interface in another language: `read_failed` (the original could not be read),
`write_failed` (the copy could not be written or read back on the drive),
`verify_failed` (the copy read back different on every try), `source_changed`
(the file changed while it was copied), `destination_exists`, or `""` when the
cause is not known. `reason` is the engine's own sentence in English. The list
holds at most 200 files; `failed` counts them all. A file copied when the run is
picked up again leaves the list.

`card_copy` says whether the card is now to be copied to the backup
drive: `{wanted, layout, name, connected, problem_code}`, or null when the settings
name no backup drive or when the run was that copy itself. `wanted` is the
setting `import.backup_card`: `always` (the window starts the copy when the run
completed with no failure and the drive is connected), `ask` (it offers it) or
`never`. `layout` is the setting `import.backup_layout`: `card` (the card as
it is) or `import` (the import's folders). The copy is a plan with
`{"mode": "field_backup", "to": "backup"}`, then a `run`. `resume` answers with it too.

Progress events while it runs:

```json
{"session": 3, "phase": "copy", "file": "DCIM/100PHOTO/IMG_0012.DNG",
 "files_done": 11, "files_total": 150, "bytes_done": 371000000, "bytes_total": 2500000000}
```

`phase` is `copy`, `check` or `name` (the three steps the window shows), then
one last event `{"session": 3, "phase": "finished", "state": "completed", "reason": ""}`.
Events are thinned to about twelve a second; the last one is always sent.

`unfinished` → `{unfinished: [run]}`. Runs that were cut short.

`resume` `{session}` → the run, with the same events as `run`.

`abandon` `{session}` → `{session, kept, dropped}`. Gives a cut short run up:
its hidden half files are removed, a file that was fully checked and named is
kept, the rest is offered again by the next plan.

`sessions` `{limit}` → `{sessions: [run]}`. Newest first.

`verify_session` `{session}` → `{session, ok, bad, missing}`. Reads every file
of a run again and compares it with its checksum.

### Safe to format

`safe_to_format` `{scan_id}` → `{safe, copies, reasons, why, counts, places, examples}`

The card is read again first if anything on it changed since the scan.
`safe` is true only when every photo, clip and unknown file on the card has
either your recorded decision not to keep it, or both of these:

- a copy that was read back and compared when the card was brought in, on the
  working drive (a clean import, or a field backup made there);
- a checked copy of the card as it is on the backup drive of the settings,
  which is another drive, seen there right now.

What happens to a file on the working drive after it was brought in (a cull, a
move, an edit, a delete) does not change the answer, and the working drive does
not have to be connected. A working copy stops counting only when a later
reading found it damaged (`verify_session`). The copy on the backup drive is
looked at each time: it must still be there with its size, on the connected
drive. Files another tool put on the backup drive never count.

`copies` is the number to show as "Safe copies, N of 2": 2 only when `safe` is
true, 1 when every file of the card was checked on the working drive, 0
otherwise. `reasons` are sentences in English. `why` has one `{code, count}`
for each of them, in the same order, so an interface in another language can
say every reason and never drops one: `unreadable`, `never_imported`,
`quick_look` (on the working drive since before Muninn, recognised by a sample
of its content and never compared in full with the card: `confirm_copies` does
that), `unrecognised`, `empty_card`, `no_working_copy` (on the backup drive, and never
brought onto the working drive), `no_second_copy` (no checked copy on the
backup drive: none is set, or the card was not copied there) and `backup_away`
(copied to the backup drive, which is not connected now, so the copy cannot be
seen). A code the interface does not know is shown with its sentence. `counts`:
`on_card`, `covered`, `not_kept`, `never_imported`, `no_working_copy`,
`no_second_copy`, `backup_away` (a part of `no_second_copy`), `unreadable`,
`unrecognised`, `kept`, and `quick_look`: the files with no checked first copy
that are on the working drive all the same, known by a quick look. They are a
part of `never_imported` and of `no_working_copy`, and the reasons `why` give
for those two leave them out. One that the backup drive does not hold either
is counted by the reason `no_second_copy` (or `backup_away`) as well, with the
imported files: what each drive lacks is said once per drive.

`places` is the same answer drive by drive, for a screen that draws them:
`[{role, name, connected, files, of}]`. First the working drive, then the
backup drive when the settings name one. `of` is how many files of the card are
to be kept (`on_card` less `not_kept`); `files` is how many of them have their
checked copy there, counted with the same tests as the verdict: a copy of the
card on the working drive's own disk fills no backup drive, and a backup drive
that is not connected holds nothing.

`confirm_copies` `{scan_id}` → `{looked_at, confirmed, different}`. Compares in
full the working copies the ledger only knows by a quick look (photos that were
there before Muninn) with the files on the card. A copy that is identical
becomes a checked copy. One that is there and is not the card's file is counted
in `different` and stops counting as a copy: the next `plan` offers the card's
file as new. That is only for a copy that was never checked: one that was
checked when the card was brought in is left as it is. One that is no longer
where it was is neither, and is left for `reconcile`. It reads the card and the working drive and writes on neither.
Events: `{phase: "verify", done, total, file}`, first with `done` 0. It can be
cancelled: what was compared so far is kept, and the answer is the error
`cancelled`. A drive pulled out meanwhile is `source_gone` or
`destination_gone`, never a "different" file.

`mark_left_out` `{scan_id, rels}` → `{marked}`. Records that you do not want
these files, so they stop blocking the card.

### After the cull

`reconcile` → `{checked, moved, cleared, missing, back}`. Finds the working
copies that were moved or renamed, by their content. It looks in the two
inboxes and in the project folders. When the settings have no project folders
(`folders.project_folders` false), it looks in every folder at the top of the
working drive except the card backups.

`clear_rest` → `{moved, to}`. Moves what is left in To Cull to To delete.
Nothing is erased.

### Project folders

`project_folder` `{project, month, day, words, create}` → `{name, month, months, day, days, root, exists, existing, subfolders, words, created}`

The project folder of a month: a folder of the working drive, named
by the pattern `folders.month_folder`, for example `2026-12-00-Lisbon`.
`project` is the word a person types and may be empty (the folder is then the
date alone); `month` is `"2026-12"`, or left out for this month. Without
`create` it writes nothing: `name` is what the folder would be called, `exists`
whether that name is taken, `existing` the folders of that month that are
there, `months` the months a screen can offer (the last six, this one, the next
three, and the one asked for), `subfolders` the folders it would be given (paths inside the
drive): the two, then those of `folders.project_extra`, each once, in that
order. A line that would leave the project folder, or that gives no name
(only `{project}`, sent with no word), makes no folder. With `create: true` it
makes the folder and all of them, empty.

Words of your own. `words` in the answer lists the words of
`folders.project_words` that the names use, in the order of the settings:
`[{"name": "client", "example": "Acme", "value": "Acme"}]`. `words` in the
question gives what was typed for each, `{"client": "Acme"}`. Left out, each
word takes what was typed for it when a folder was last made; sent, a word
that is not in it is empty. A word left empty is dropped from a name with the
marks that joined it (`{yy}{mm}{dd}_{project}_{client}` with no client is
`261211_Lisbon`). A typed word cannot add a folder: a `/` in it is not a
folder. Once a folder is made, what was typed for each word is remembered.
`words` that is not an object of texts fails with `bad_request`.
Nothing that exists is replaced: a name that is taken fails with
`destination_exists`. Fails with `config` when the settings have no project
folders or when the month cannot be read, and with `volume_not_found` when the
working drive is not connected. An import never makes a project folder, and
writes in one only when it was asked to go there (`into`, see Importing into a
project).

The day. When the pattern of the name, or of one of the two folders, holds
`{dd}` or `{yyyymmdd}`, the folder is of one day: `days` is the number of days
`month` has, and `day` the one the names were made with. That is the `day`
that was sent; with none (or `0`), today when `month` is this month and
otherwise the 1st. A day the month does not have fails with `config`, and a
`day` that is not a number with `bad_request`. When no name holds a day, `day`
and `days` are both `0`, a `day` that is sent changes nothing, and a screen
has no day to offer. `existing` holds the folders of the whole month, whatever
their day. The two folders take the same words as the name: `{project}` is the
word that was typed, and when it is empty what joined it is dropped, in each
part of the path on its own (`Photos/{project} RAW` gives `Photos/RAW`).

Inside a folder. `name` and the entries of `existing` are paths inside the
working drive, with `/` between folders. They are one name unless the pattern
holds a `/`: `{yyyy}/{yy}{mm}{dd}-{project}` gives `2026/261211-Lisbon`, and
`subfolders` then start with that path. With `create: true` the folders above
are made when they are not there yet; the project folder itself must be new.
The word that is typed never adds a folder: a `/` in it is taken out. With no
word, a folder above that would have no name is left out, and a project folder
that would have none is the month (`2026-12`). A screen shows the last part
of `name` as the folder's name and the parts before it as where it lies.

### Importing into a project

With `import.ask_where` on (and `folders.project_folders`), the plan of a clean
import first asks `where`, before anything else about the photos. `choice` is
what to offer first: `""` for the inboxes, or the folder of the last import
when it went into a project. `project` is the last project imported into, as
`projects` describes it, or null. Answered with `options.into`; whatever the
answer, it is offered first the next time. Into a project's `Photos Inbox`,
`already_culled` is asked as in the main inbox, after `where` (decision 57);
into its photo folder (`import.project_photos` = `photo_folder`) it is never
asked: every photo goes to the same folder.

`projects` `{folder}` → `{root, projects: [{folder, name, layout, photos, inbox, videos, new, last_import}]}`

The project folders of the working drive, for a screen that picks one: those
the name of the settings gives, and any other folder an import went into, the
last imported into first, then the newest made. `folder` is a path inside the
drive, `name` its last part. `photos` and `videos` say where an import puts
them, as paths inside that folder. The photos wait in a `Photos Inbox` at its
top (`folders.inbox`), in the same `To Cull` and `To Import` folders as the
main inbox (decision 57): `photos` is its To Cull folder
(`"Photos Inbox/To Cull"`), `inbox` the Photos Inbox itself, and the marked
photos of a card said to be culled go to its To Import folder. With
`import.project_photos` set to `photo_folder`, they go straight into the
project's photo folder (`folders.lightroom`) when the project has both its
folders, and `inbox` is `""`: Muninn only adds files there, under a name that
is free, and never replaces or removes one. The clips go into the project's
video folder (`folders.project_videos`), or a `Videos Inbox` at its top
(`folders.videos_inbox`). Both folders are found whatever words filled them. `layout` is
`"template"` when both folders of a project folder are there, `"other"`
otherwise. `new` lists the folders that are not there yet: the run makes
them. `last_import` is when the last import into it
started, or `""`. With `folder` (a path inside the drive or a full one, such as
a folder chosen in Finder), that folder alone. Writes nothing. Fails with
`config` for a folder that is not on the working drive, not there, or one of
Muninn's own (the two inboxes, the card backups, or a folder inside them), and
with `volume_not_found` when the working drive is not connected. A plan with
such an `into` fails the same way.

`project_done` `{folder, done}` → `{folder, done}`

"Mark as done" on a row of `overview.projects`: the row goes away until an
import into that folder brings it back, counting only what that import brings.
`done: false` (Undo) puts it back as it was. Only the ledger changes.

The plan's `summary.into` is `projects`' description of the folder it goes
into. Safe to format keeps its rule: every photo and clip of the card has a
checked copy on the working drive, wherever it landed, and on the backup drive.

### The inbox, with no card

`overview` `{look}` → `{working, moved, inbox, videos_inbox, sorted, projects}`

What waits in the inbox. Needs no card and no scan. It reads the working drive
and writes nothing on it. With `look` (the default) it first runs `reconcile`,
and `moved` is its answer; with `look: false`, `moved` is null.

- `working` `{name, connected, problem_code, root}`. When the working drive is
  not connected, `inbox`, `videos_inbox` and `sorted` are null.
- `inbox` `{path, photos, videos, folders}`: `folders` has one line each for
  `to_cull`, `to_import` and `to_delete`, `{key, path, photos, videos, others,
  from, to}`, counted from the files that are in the folder now. `photos` and
  `videos` of the inbox are those of To Cull and To Import together.
- `videos_inbox` `{path, photos, videos, others, from, to}`: the folder where
  clips wait to be organized (`folders.videos_inbox` then `folders.to_organize`),
  counted from the files that are in it now, with the days they were taken.
- `sorted` `{imports, open, waiting, kept, cleared, missing, videos, folders}`:
  how far the cull is, for the clean imports that still have photos in the
  inbox (`open` true), or for the last clean import when the inbox is empty.
  `kept` photos left the inbox for another folder; `folders` says where,
  `[{path, photos}]`. Imports into a project are not counted here.
- `projects` `[{folder, name, photos, videos, last}]`: with `import.ask_where`
  on, one row per project an import brought photos or clips into since its last
  `project_done`, the last imported first; `photos` and `videos` add up those
  imports, `last` is when the last one started. Empty when the setting is off.

`learn` → `{folders, files, added, known}`. Reads, once, the photos and clips
already in the project folders and the two inboxes of the working drive, so that photos
imported before Muninn are not offered again. Writes nothing to the drive. A
clean import plan asks for it first (`learn_drive`, always the first need)
while such folders are unread. Progress events:
`{phase: "learn", folder, folders_done, folders_total, step, done, total}`
where `step` is `read` then `metadata` for each folder.

`seed` `{folder}` → `{folder, files, added, known}`. Reads the photos and clips
already in a folder of the working drive so that a card that still holds them
is recognised. Reads only.

`reveal` `{path}` → `{}`. Shows a file in the file manager.

### Cloud API upload

`plan_upload` `{scan_id, picks_only?, extensions?, max_file_mb?, include_all?, items?}`
→ `{plan_id, scan_id, mode: "cloud_upload", api_mode, endpoint, target_key, source, ready, options, summary, items?}`

Plans a cloud upload using `cloud.method = "api"` and `cloud.api` settings (dry run: writes nothing and makes no network requests). Files already uploaded and verified to the same `target_key` are skipped unless `include_all` is `true`.

`run_upload` `{plan_id}` → session summary (same shape as `run`, with `kind: "cloud_upload"` and `card_copy: null`).

Carries out a planned cloud upload, journaling every item in the ledger so an interrupted or cancelled upload can be continued with `resume`. Auth tokens are read from the environment variable named in `cloud.api.auth_env` and never stored in settings, the ledger, or receipts. Progress events use `phase: "upload"` (and `"name"` after each file, then `"finished"`). Cloud copies are recorded with `role: "cloud"` and never count toward `safe_to_format`.

## A whole import, as the window does it

```
→ {"id":1,"method":"hello"}
← {"id":1,"ok":true,"result":{"protocol":1,"problems":[],"unfinished":[], ...}}
→ {"id":2,"method":"scan"}
← {"event":"progress","id":2,"data":{"phase":"read","done":500,"total":1216}}
← {"id":2,"ok":true,"result":{"scan_id":"scan-1","photos":1037,"videos":1, ...}}
→ {"id":3,"method":"plan","params":{"scan_id":"scan-1"}}
← {"id":3,"ok":true,"result":{"plan_id":"plan-2","ready":false,"needs":[{"type":"already_culled","picks":130}], ...}}
→ {"id":4,"method":"plan","params":{"scan_id":"scan-1","options":{"already_culled":false}}}
← {"id":4,"ok":true,"result":{"plan_id":"plan-3","ready":true, ...}}
→ {"id":5,"method":"run","params":{"plan_id":"plan-3"}}
← {"event":"progress","id":5,"data":{"phase":"copy","files_done":0,"files_total":1196, ...}}
← {"event":"progress","id":5,"data":{"session":1,"phase":"finished","state":"completed","reason":""}}
← {"id":5,"ok":true,"result":{"id":1,"state":"completed","done":1196,"left":0, ...}}
→ {"id":6,"method":"safe_to_format","params":{"scan_id":"scan-1"}}
← {"id":6,"ok":true,"result":{"safe":false,"reasons":["1038 files have no checked copy on the backup drive"], ...}}
```

## Changing the protocol

- Adding a method, a field in a result, or an event is not a new version.
  Interfaces must ignore what they do not know.
- Removing or renaming anything, or changing what a field means, raises
  `PROTOCOL_VERSION` in `engine/muninn/__init__.py` and this document.
- Every change here comes with a test in `engine/tests/test_protocol.py`.
