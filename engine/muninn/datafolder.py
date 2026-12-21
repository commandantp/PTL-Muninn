"""Where Muninn keeps its own files, and their one move to that place (decision 60).

The settings, the ledger and the receipts live in the folder the system gives an app for
its own data (``PlatformAdapter.default_data_dir``). Before 1.0.3 they lived somewhere else
(``former_data_dir``). They are moved once, by the window's engine, without a word:

1. Muninn's own files are copied beside the new place, under a temporary name.
2. The copy is compared with the original, byte for byte, and opened.
3. It gets its final name in one step. From then on that folder is the one in use.

The old folder is only read. If anything goes wrong before step 3, Muninn goes on with the
old folder and tries again the next time it opens. The next time it opens after step 3,
once the new folder has opened well, the old one gets a name that says it can be deleted
(``retire``), and only if it holds nothing but what was copied: a photo, a file Muninn does
not know, or an import made since with an older Muninn, and it keeps its name.

A folder given by hand (``--data-dir``, ``MUNINN_DATA_DIR``) is used as it is: nothing is
moved and nothing is renamed. The command line moves nothing either: it uses the folder
in use (``current``).
"""

from __future__ import annotations

import json
import os
import shutil
import stat
import sys
import traceback
from datetime import date
from pathlib import Path
from typing import Callable, TextIO

from .config import LEDGER_FILE, RECEIPTS_DIR, SETTINGS_FILE, load_settings
from .engine import LOCK_FILE, Engine
from .errors import HistoryUnavailable, MuninnError
from .hashing import CHUNK, hash_file
from .ledger import Ledger, history_unavailable
from .platform import PlatformAdapter, get_adapter

PROFILES_DIR = "profiles"
# What Muninn writes in its data folder. The ledger's "-wal" file holds the last changes
# when Muninn did not close well: without it, the newest imports would be forgotten.
OWN_FILES = (SETTINGS_FILE, LEDGER_FILE, LEDGER_FILE + "-wal", LEDGER_FILE + "-journal")
OWN_FOLDERS = (RECEIPTS_DIR, PROFILES_DIR)
# What may lie beside them and is worth nothing: made again when it is needed.
PASSING = {LOCK_FILE, LEDGER_FILE + "-shm", SETTINGS_FILE.replace(".json", ".json.tmp"),
           ".DS_Store", ".localized"}
MOVED_NOTE = "moved_from"           # in the new ledger: what was copied, and from where
MOVING = ".moving-"                 # the temporary name of a copy, before the process number

Listing = dict[str, tuple[int, int]]        # path in the folder -> size, time of last change


class StaysThere(MuninnError):
    """A reason to leave the data where it is for now."""


def _absent(path: Path) -> bool:
    """Is there certainly nothing under that name? A refusal is not an answer."""
    try:
        os.lstat(path)
        return False
    except (FileNotFoundError, NotADirectoryError):
        return True
    except OSError:
        return False


def _holds_data(folder: Path) -> bool:
    """Has Muninn kept its data there? Yes also when the system does not let us look: a
    history that cannot be seen is never taken for no history."""
    return not all(_absent(folder / name) for name in (LEDGER_FILE, SETTINGS_FILE))


class DataFolder:
    def __init__(self, given: Path | None = None, adapter: PlatformAdapter | None = None,
                 make: Callable[[Path], Engine] | None = None, log: TextIO | None = None):
        self.adapter = adapter or get_adapter()
        self.given = Path(given) if given else None
        self.make = make or (lambda folder: Engine(data_dir=folder, adapter=self.adapter))
        self.log = log or sys.stderr
        self.moved_now = False              # moved by this very process
        self.place = self.given or self.adapter.default_data_dir()
        self.former = None if self.given else self.adapter.former_data_dir()

    def current(self) -> Path:
        """The folder in use now. Moves nothing, writes nothing."""
        if self.former is None or _holds_data(self.place) or not _holds_data(self.former):
            return self.place
        return self.former

    def open(self) -> Engine:
        """The engine on the folder in use, after the move when there is one to make."""
        folder = self.current()
        if folder == self.former and self._move():
            folder = self.place
        try:
            if self.given is None:
                self._readable(folder)
            return self.make(folder)
        except HistoryUnavailable as exc:
            exc.details["can_start_new"] = self.given is None and not exc.passing
            raise

    @staticmethod
    def _readable(folder: Path) -> None:
        """A folder that is there and cannot be read is said, not taken for a first start."""
        try:
            with os.scandir(folder) as entries:
                next(entries, None)
            with open(folder / SETTINGS_FILE, "rb"):
                pass
        except FileNotFoundError:
            pass
        except OSError as exc:
            raise history_unavailable(exc, folder) from exc

    def _say(self, line: str) -> None:
        print(f"muninn: {line}", file=self.log)

    # ---- the move --------------------------------------------------------------------

    def _move(self) -> bool:
        """Move the data to the new place. False when it stays where it was for now."""
        temp = self._temp()
        try:
            self._clean_up()
            self._copy(self.former, temp)
            self._put_in_place(temp)
        except Exception as exc:                # noqa: BLE001 - whatever it is, the old folder works
            shutil.rmtree(temp, ignore_errors=True)
            if not _holds_data(self.place):
                if not isinstance(exc, StaysThere):
                    traceback.print_exc(file=self.log)
                self._say(f"the data stays in {self.former} for now: {exc}")
                return False
            # Another Muninn moved it at the same moment: it is there.
        self.moved_now = True
        self._say(f"the data is now in {self.place}")
        return True

    def _temp(self) -> Path:
        return self.place.with_name(f"{self.place.name}{MOVING}{os.getpid()}")

    def _clean_up(self) -> None:
        """Take away the unfinished copy of a Muninn that was stopped in the middle."""
        start = self.place.name + MOVING
        try:
            names = os.listdir(self.place.parent)
        except OSError:
            return
        for name in names:
            pid = name.removeprefix(start)
            if not name.startswith(start) or not pid.isdigit():
                continue
            if int(pid) == os.getpid() or not self.adapter.pid_alive(int(pid)):
                shutil.rmtree(self.place.with_name(name), ignore_errors=True)

    def _copy(self, source: Path, temp: Path) -> None:
        """A checked copy of Muninn's own files, ready to be used from the new place."""
        if stat.S_ISLNK(os.lstat(source).st_mode):
            raise StaysThere("the folder is a link, put there by someone")
        self._no_run(source)
        before, _ = self._list(source)
        temp.mkdir(parents=True)
        for rel in before:
            self._copy_file(source / rel, temp / rel)
        after, _ = self._list(source)
        if after != before:
            raise StaysThere("it changed while it was being copied")
        load_settings(temp)
        ledger = Ledger(temp / LEDGER_FILE)
        try:
            said = ledger.db.execute("PRAGMA quick_check(1)").fetchone()[0]
            if said != "ok":
                raise StaysThere(f"the copy of the history is not whole: {said}")
            with ledger.tx():
                ledger.move_receipts(str(source / RECEIPTS_DIR), str(self.place / RECEIPTS_DIR))
                ledger.set_note(MOVED_NOTE, json.dumps(
                    {"from": str(source), "at": ledger.clock(),
                     "files": [[rel, *facts] for rel, facts in before.items()]}))
        finally:
            ledger.close()
        self._no_run(source)

    def _no_run(self, folder: Path) -> None:
        """A run in progress writes in the folder until it ends: not the moment to copy it."""
        try:
            pid = int((folder / LOCK_FILE).read_text().strip() or "0")
        except (OSError, ValueError):
            return
        if pid != os.getpid() and self.adapter.pid_alive(pid):
            raise StaysThere("an import is running")

    @staticmethod
    def _list(folder: Path) -> tuple[Listing, list[str]]:
        """Muninn's own files in a data folder, and the names of everything else in it."""
        own: Listing = {}
        other: list[str] = []

        def look(where: Path, inside: str) -> None:
            with os.scandir(where) as entries:
                for entry in sorted(entries, key=lambda e: e.name):
                    rel = inside + entry.name
                    plain = entry.is_file(follow_symlinks=False)
                    if rel in OWN_FILES and not plain:
                        # A ledger that cannot be copied is never left out: the move would
                        # forget every import without a word.
                        raise StaysThere(f"{rel} is not a plain file")
                    if entry.name in PASSING:
                        continue
                    if entry.is_dir(follow_symlinks=False) and (inside or rel in OWN_FOLDERS):
                        look(Path(entry.path), rel + "/")
                    elif plain and (inside or rel in OWN_FILES):
                        st = entry.stat(follow_symlinks=False)
                        own[rel] = (st.st_size, st.st_mtime_ns)
                    else:
                        other.append(rel)
        look(folder, "")
        return own, other

    def _copy_file(self, src: Path, dst: Path) -> None:
        """Copy one file, read it back from the disk and compare. Its date is kept."""
        dst.parent.mkdir(parents=True, exist_ok=True)
        st = os.stat(src)
        with self.adapter.open_read(src) as inp, self.adapter.open_write_exclusive(dst) as out:
            while chunk := inp.read(CHUNK):
                view = memoryview(chunk)
                while view:
                    view = view[out.write(view):]
            self.adapter.sync_file(out)
        os.utime(dst, ns=(st.st_atime_ns, st.st_mtime_ns))
        if hash_file(src, self.adapter.open_read) != hash_file(dst, self.adapter.open_verify):
            raise StaysThere(f"the copy of {src.name} is not the same as the original")

    def _put_in_place(self, temp: Path) -> None:
        """Give the finished copy its name, in one step. It replaces nothing."""
        for folder, _, _ in os.walk(temp):
            self.adapter.sync_dir(Path(folder))
        try:
            os.rmdir(self.place)            # only ever an empty folder
        except OSError:
            pass
        self.adapter.rename_noreplace(temp, self.place)
        self.adapter.sync_dir(self.place.parent)

    # ---- the old folder, afterwards ----------------------------------------------------

    def retire(self, engine: Engine, name: object) -> Path | None:
        """Give the old folder a name that says it can be deleted, and return its new path.

        Not in the process that moved the data: the new folder first has to open once more.
        ``name`` comes from the window, in the person's language. A rename that cannot be
        done is left for the next time and never reported: nothing depends on it.
        """
        if self.former is None or self.moved_now or engine.data_dir != self.place:
            return None
        try:
            if not self._good_name(name):
                return None
            moved = json.loads(engine.ledger.note(MOVED_NOTE) or "{}")
            if moved.get("from") != str(self.former) or "done" in moved:
                return None
            target = None
            if not _absent(self.former):
                if not self._only_copied(engine, moved["files"]):
                    self._say(f"{self.former} keeps its name: it holds more than what was copied")
                    return None
                target = self.former.with_name(str(name))
                self.adapter.rename_noreplace(self.former, target)
            moved["done"] = str(target or "")
            engine.ledger.set_note(MOVED_NOTE, json.dumps(moved))
            return target
        except Exception as exc:            # noqa: BLE001 - only a name: never worth an error
            self._say(f"{self.former} keeps its name for now: {exc}")
            return None

    def _good_name(self, name: object) -> bool:
        return (isinstance(name, str) and bool(name.strip()) and name == name.strip()
                and not name.startswith(".") and "/" not in name and "\0" not in name
                and name != self.former.name)

    def _only_copied(self, engine: Engine, files: list) -> bool:
        """Is everything in the old folder also in the new one, as it was copied?

        "Safe to delete" is only ever said of such a folder. It may have been chosen as the
        working drive, or hold photos, or an older Muninn may have written in it since.
        """
        copied = {rel: (size, mtime) for rel, size, mtime in files}
        self._no_run(self.former)
        own, other = self._list(self.former)
        if other or any(copied.get(rel) != facts for rel, facts in own.items()):
            return False
        inside = os.path.realpath(self.former)
        for drive in ("working_drive", "backup_drive"):
            path = engine.settings[drive].get("path")
            if path:
                here = os.path.realpath(os.path.expanduser(path))
                if here == inside or here.startswith(inside + os.sep):
                    return False
        return True

    # ---- a history that cannot be opened -------------------------------------------------

    def new_history(self) -> None:
        """Start with an empty history, when the one there is cannot be opened.

        Nothing is erased. A history in the old place stays there under its own name; one
        in the new place is put aside, beside it. The settings, the receipts and the
        profiles come along when they can be read, so the drives need not be set up again.
        """
        if self.given is not None:
            raise MuninnError("This data folder was given by hand: nothing is started again in it")
        source, temp = self.current(), self._temp()
        self._clean_up()
        try:
            temp.mkdir(parents=True)
            self._bring_along(source, temp)
            Ledger(temp / LEDGER_FILE).close()
            aside = self._put_aside() if source == self.place else None
            try:
                self._put_in_place(temp)
            except OSError:
                if aside is not None:
                    self.adapter.rename_noreplace(aside, self.place)
                raise
        except (OSError, HistoryUnavailable) as exc:
            said = exc if isinstance(exc, HistoryUnavailable) else history_unavailable(exc, self.place)
            said.details["can_start_new"] = not said.passing
            raise said from exc
        finally:
            shutil.rmtree(temp, ignore_errors=True)
        self._say(f"a new history was started in {self.place}; the other one is in {aside or source}")

    def _bring_along(self, source: Path, temp: Path) -> None:
        """What can still be read beside a history that cannot be opened."""
        try:
            files, _ = self._list(source)
        except (OSError, StaysThere):
            files = {SETTINGS_FILE: (0, 0)}
        for rel in files:
            if rel.startswith(LEDGER_FILE):
                continue
            try:
                self._copy_file(source / rel, temp / rel)
            except (OSError, StaysThere) as exc:
                self._say(f"{rel} could not be brought along: {exc}")
                (temp / rel).unlink(missing_ok=True)
        try:
            load_settings(temp)
        except (MuninnError, ValueError) as exc:
            self._say(f"the settings could not be brought along: {exc}")
            (temp / SETTINGS_FILE).unlink(missing_ok=True)

    def _put_aside(self) -> Path | None:
        if _absent(self.place):
            return None
        base = f"{self.place.name} (not opened, {date.today().isoformat()}"
        for n in range(1, 100):
            aside = self.place.with_name(f"{base})" if n == 1 else f"{base}, {n})")
            try:
                self.adapter.rename_noreplace(self.place, aside)
                return aside
            except FileExistsError:
                continue
        raise FileExistsError(str(self.place))
