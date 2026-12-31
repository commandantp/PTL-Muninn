# Working on PTL Muninn

If `docs/SESSION_LOG.md` exists, read it first: it says where the last session
stopped. It is a working diary kept on the maintainer's computer and is not in
the repository (see `.gitignore`). Read `CLAUDE.local.md` too if it exists.

## Every session

1. If you keep `docs/SESSION_LOG.md`, add an entry before you finish: what was
   done, what was checked and how, what is not done, what to do next. A change
   people will notice also gets a line in `CHANGELOG.md`.
2. Update `docs/ARCHITECTURE.md` when a part changes shape, and
   `docs/DECISIONS.md` when an important choice is made. Important ones only.
   An option that was thought through and set aside goes in `docs/FUTURE.md`.
3. Update `docs/PROTOCOL.md` in the same change as `engine/muninn/server.py`,
   with a test in `engine/tests/test_protocol.py`.
4. Run the tests: `cd engine && .venv/bin/python -m pytest`.

## Rules that must not be broken

- **Never write to a real memory card.** The engine opens the card for reading
  only. Tests and trials use temporary folders or a copy of the card's files.
- **Never run an import or a field backup onto a real drive** of the person
  you work with unless they asked for that run. `muninn plan` is always fine:
  it writes nothing.
- **Never write into the Lightroom folder** (`Photos/RAW`), never touch a
  Lightroom catalog, never erase a photo. "Clear" means move to `To delete`.
  One exception, approved by Pierre on 2026-12-11 ("Okay, I agree with your
  proposal to have the settings"): with `import.project_photos` set to
  `photo_folder`, an import sent into a project adds its photos to that
  project's photo folder. New files only, never a replacement or a removal
  (decision 46, tested in `engine/tests/test_import_into_project.py`).
- **Nothing personal in the engine.** Drive names, folder names and paths
  belong in `profiles/*.json`. `engine/tests/test_profile.py` checks it.
- **Mac-specific code lives in `engine/muninn/platform/macos.py` only**, and
  Windows-specific code in `engine/muninn/platform/windows.py` only, and
  Linux-specific code in `engine/muninn/platform/linux.py` only. The
  rest of the engine uses the Python standard library and no other package.
- **The window holds no import logic.** If a screen needs to know something,
  the engine answers it through the protocol.
- A change to copying, the ledger, the plan or "Safe to format" comes with a
  test for the failure it guards against. The six guarantee test files are the
  contract; do not weaken them to make a change pass.

## Languages: all seven, kept together

Every sentence exists in all seven languages. From now on:

- Write a new or changed sentence in all seven languages in the same change.
  Reuse the words in the table under **Words** in `docs/ARCHITECTURE.md`, so a
  backup drive or a final folder has one name per language on every screen.
- When an English sentence changes its meaning or its words between braces,
  change its six translations too. Never leave a translation that says
  something else.
- `app/check_strings.py` fails on any language, and names a sentence that
  lacks a translation.
- After a change to a screen, look at its pictures in each language
  (`PTLMuninn --snapshot <folder> --language fr`): a longer sentence must
  still fit, and a warning about copies or formatting must still be exact.

## Words used in the code

- **source**: a card, or a folder laid out like one.
- **working drive**: where photos and clips are imported (GEKO 1-1 in
  `profiles/ptl.json`).
- **ledger**: the SQLite file that remembers every file seen and every copy.
- **run** (`session` in the code): one import or one field backup.
- **plan**: where every file would go. A dry run.
- **pick**: a photo with a star, a color label, a flag, or locked in camera.
