"""Muninn's own folder moves once to the place the system gives an app (decision 60).

What these tests guard: no import is ever forgotten by the move, the old folder is only
read, anything that goes wrong leaves Muninn working on the old folder with nothing said,
and "safe to delete" is only ever written on a folder whose whole content was copied.
"""

import errno
import io
import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from helpers import SimulatedCrash, World, damage
from muninn import datafolder
from muninn.config import save_settings
from muninn.datafolder import MOVED_NOTE, DataFolder
from muninn.engine import Engine
from muninn.errors import HistoryUnavailable, MuninnError
from muninn.ledger import Ledger

OLD_NAME = "Muninn (old, safe to delete)"
NAMES = [f"A7V0000{n}.ARW" for n in range(1, 4)]
DEAD = 2 ** 22 + 12345                      # no process has that number


class Moved(World):
    """A computer where Muninn was used before the move: its data is in the old place."""

    def __init__(self, tmp: Path, **more):
        self.place = tmp / "Library" / "Muninn data"
        self.former = tmp / "Pictures" / "Muninn"
        self.former.mkdir(parents=True)
        super().__init__(tmp, **more)
        self.adapter.default_data_dir = lambda: self.place
        self.adapter.former_data_dir = lambda: self.former
        self.log = io.StringIO()
        self.folder = None

    def new_engine(self, hook=None) -> Engine:
        self.data = self.former
        return super().new_engine(hook)

    def used(self) -> "Moved":
        """Two photos imported with the version before, which was then closed."""
        for i, name in enumerate(NAMES[:2]):
            self.card.photo(name, f"2026-12-04T10:00:0{i}.000")
        save_settings(self.former, self.settings)
        _, _, result = self.import_card()
        assert result["state"] == "completed" and result["done"] == 2
        self.engine.close()
        return self

    def start(self, given: Path | None = None) -> Engine:
        """Muninn is opened again, in a new process."""
        self.engine.close()
        self.folder = DataFolder(given, self.adapter, self.make, self.log)
        self.engine = self.folder.open()
        return self.engine

    def make(self, folder: Path) -> Engine:
        return Engine(data_dir=folder, adapter=self.adapter, reader=self.reader,
                      today=lambda: self.today, hook=self.hook)

    def retire(self, name=OLD_NAME):
        return self.folder.retire(self.engine, name)

    def leftovers(self) -> list[str]:
        parent = self.place.parent
        return [n for n in os.listdir(parent) if n != self.place.name] if parent.is_dir() else []


@pytest.fixture
def mac(tmp_path):
    w = Moved(tmp_path)
    yield w
    w.engine.close()


def snapshot(folder: Path) -> dict:
    """Every file of a folder: its bytes and its date."""
    return {p.relative_to(folder).as_posix(): (p.read_bytes(), p.stat().st_mtime_ns)
            for p in sorted(folder.rglob("*")) if p.is_file()}


def offered(mac) -> int:
    """How many photos of the card are new: none, as long as the history is remembered."""
    return mac.engine.plan(mac.engine.scan(mac.card_root)).to_json()["summary"]["photos_new"]


# ---- the move ------------------------------------------------------------------------


def test_the_first_start_moves_everything_and_only_reads_the_old_folder(mac):
    mac.used()
    (mac.former / "profiles").mkdir()
    (mac.former / "profiles" / "mine.json").write_text("{}")
    (mac.former / ".DS_Store").write_bytes(b"finder")
    before = snapshot(mac.former)

    engine = mac.start()

    assert engine.data_dir == mac.place and mac.folder.moved_now
    assert snapshot(mac.former) == before                   # not a byte, not a date
    assert mac.leftovers() == []
    assert engine.settings["working_drive"]["name"] == "WORK"
    assert offered(mac) == 0                                # both photos are remembered
    new = snapshot(mac.place)
    assert new["settings.json"] == before["settings.json"]
    assert new["profiles/mine.json"] == before["profiles/mine.json"]
    (receipt,) = [k for k in before if k.startswith("receipts/")]
    assert new[receipt] == before[receipt]
    # The run says where its receipt is now, not where it was.
    (run,) = engine.ledger.sessions()
    assert run["receipt"] == str(mac.place / receipt) and Path(run["receipt"]).is_file()


def test_imports_still_in_the_ledgers_journal_are_not_lost(mac):
    """SQLite keeps the last changes in a second file until Muninn is closed well. A copy
    of the ledger alone would forget the newest imports."""
    mac.used()
    still_open = Ledger(mac.former / "ledger.sqlite")       # a Muninn that never closed
    still_open.set_note("newest", "import")
    wal = mac.former / "ledger.sqlite-wal"
    assert wal.stat().st_size > 0
    alone = mac.tmp / "alone.sqlite"
    alone.write_bytes((mac.former / "ledger.sqlite").read_bytes())
    db = sqlite3.connect(alone)
    assert db.execute("SELECT * FROM meta WHERE key='newest'").fetchone() is None
    db.close()

    engine = mac.start()
    assert engine.data_dir == mac.place and engine.ledger.note("newest") == "import"
    still_open.close()


def test_a_run_that_was_cut_short_is_continued_after_the_move(mac):
    for i, name in enumerate(NAMES):
        mac.card.photo(name, f"2026-12-04T10:00:0{i}.000")
    save_settings(mac.former, mac.settings)

    def crash(stage, ctx):
        if stage == "temp_written" and ctx["rel"].endswith(NAMES[1]):
            raise SimulatedCrash(stage)
    mac.restart(crash)
    with pytest.raises(SimulatedCrash):
        mac.import_card()

    engine = mac.start()
    assert engine.data_dir == mac.place
    (waiting,) = engine.recover()
    result = engine.resume(waiting["id"])
    assert result["state"] == "completed" and result["failed"] == 0
    assert len(mac.files_under(mac.work)) == 3 and offered(mac) == 0


def test_a_new_person_starts_in_the_new_place(mac):
    mac.engine.close()
    for path in sorted(mac.former.rglob("*"), reverse=True):
        path.unlink()
    mac.former.rmdir()
    engine = mac.start()
    assert engine.data_dir == mac.place and (mac.place / "ledger.sqlite").exists()
    assert not mac.former.exists() and not mac.folder.moved_now
    assert mac.retire() is None


def test_an_empty_old_folder_is_no_history(mac):
    """A Mac where the old folder could be made but the ledger could not."""
    mac.engine.close()
    for path in mac.former.iterdir():
        path.unlink()
    assert mac.start().data_dir == mac.place


# ---- what goes wrong stays in the old folder ---------------------------------------------


def _full_disk(mac, monkeypatch):
    mac.adapter.fail_code = errno.ENOSPC
    mac.adapter.fail_write["ledger.sqlite"] = 1000


def _bad_copy(mac, monkeypatch):
    real = mac.adapter.open_verify

    def flip(path):
        if Path(path).name == "ledger.sqlite":
            damage(Path(path), 5000)
        return real(path)
    monkeypatch.setattr(mac.adapter, "open_verify", flip)


def _changes_meanwhile(mac, monkeypatch):
    real = DataFolder._copy_file

    def copy(self, src, dst):
        real(self, src, dst)
        if src.name == "ledger.sqlite":
            os.utime(src, ns=(1, 1))
    monkeypatch.setattr(DataFolder, "_copy_file", copy)


def _no_rename(mac, monkeypatch):
    def refuse(src, dst):
        raise PermissionError(errno.EPERM, os.strerror(errno.EPERM), str(dst))
    monkeypatch.setattr(mac.adapter, "rename_noreplace", refuse)


def _import_running(mac, monkeypatch):
    (mac.former / "engine.lock").write_text(str(os.getppid()))
    monkeypatch.setattr(mac.adapter, "pid_alive",
                        lambda pid: pid == os.getppid() and (mac.former / "engine.lock").exists())


@pytest.mark.parametrize("trouble", [_full_disk, _bad_copy, _changes_meanwhile, _no_rename,
                                     _import_running])
def test_a_move_that_fails_is_silent_and_tried_again(mac, monkeypatch, trouble):
    mac.used()
    with monkeypatch.context() as during:
        trouble(mac, during)
        engine = mac.start()                                # no error reaches the window
        assert engine.data_dir == mac.former and not mac.folder.moved_now
        assert not mac.place.exists() and mac.leftovers() == []
        assert mac.retire() is None and mac.former.exists()
        assert "for now" in mac.log.getvalue()
        assert offered(mac) == 0
    mac.adapter.fail_write.clear()
    (mac.former / "engine.lock").unlink(missing_ok=True)

    assert mac.start().data_dir == mac.place                # the next time it opens
    assert offered(mac) == 0


def test_a_damaged_history_is_not_moved(mac):
    mac.used()
    ledger = mac.former / "ledger.sqlite"
    size = ledger.stat().st_size
    with open(ledger, "r+b") as f:                          # the pages after the first ones
        f.seek(8192)
        f.write(b"\xff" * (size - 8192))
    mac.engine = mac.make(mac.tmp / "elsewhere")            # something for the fixture to close
    mac.folder = DataFolder(None, mac.adapter, mac.make, mac.log)
    try:
        opened = mac.folder.open()
        assert opened.data_dir == mac.former
        opened.close()
    except HistoryUnavailable as exc:
        assert exc.details["path"] == str(mac.former)
    assert not mac.place.exists() and mac.leftovers() == []


def test_a_kill_in_the_middle_leaves_nothing_in_use(mac, monkeypatch):
    mac.used()
    parent = mac.place.parent
    half = parent / f"{mac.place.name}.moving-{DEAD}"
    half.mkdir(parents=True)
    (half / "settings.json").write_text("{")
    busy = parent / f"{mac.place.name}.moving-{os.getppid()}"       # another one, at work
    busy.mkdir()
    other = parent / "Muninn data.moving-house"                    # not one of ours
    other.mkdir()
    monkeypatch.setattr(mac.adapter, "pid_alive", lambda pid: pid == os.getppid())

    assert mac.start().data_dir == mac.place and offered(mac) == 0
    assert sorted(mac.leftovers()) == sorted([busy.name, other.name])


def test_a_folder_that_is_a_link_is_left_as_someone_arranged_it(mac):
    mac.used()
    elsewhere = mac.tmp / "Synced"
    os.rename(mac.former, elsewhere)
    try:
        mac.former.symlink_to(elsewhere, target_is_directory=True)
    except OSError as exc:
        if getattr(exc, "winerror", None) == 1314:
            pytest.skip("Windows account lacks permission to create symbolic links")
        raise
    assert mac.start().data_dir == mac.former
    assert not mac.place.exists()


def test_the_new_folder_wins_once_it_is_in_use(mac):
    """Whatever the old folder becomes afterwards, it is not read again."""
    mac.used()
    mac.start()
    (mac.former / "ledger.sqlite").write_bytes(b"not a ledger")
    assert mac.start().data_dir == mac.place and offered(mac) == 0


# ---- the old folder's name ---------------------------------------------------------------


def test_the_old_folder_is_renamed_the_second_time_it_opens(mac):
    mac.used()
    before = snapshot(mac.former)
    mac.start()
    assert mac.retire() is None and mac.former.exists()     # the first time: not yet

    mac.start()
    old = mac.retire()
    assert old == mac.former.with_name(OLD_NAME) and snapshot(old) == before
    assert not mac.former.exists() and offered(mac) == 0
    assert mac.retire() is None                             # once

    # An older Muninn makes the folder again: it is not renamed, nor moved.
    mac.former.mkdir()
    (mac.former / "settings.json").write_text("{}")
    mac.start()
    assert mac.retire() is None and mac.former.exists() and mac.engine.data_dir == mac.place


def _a_photo(mac):
    (mac.former / "IMG_0001.JPG").write_bytes(b"a photo")


def _a_folder(mac):
    (mac.former / "Photos Inbox").mkdir()


def _a_newer_import(mac):
    Ledger(mac.former / "ledger.sqlite").set_note("newer", "x")


def _another_receipt(mac):
    (mac.former / "receipts" / "later.csv").write_text("file\n")


def _the_working_drive(mac):
    mac.engine.settings.data["working_drive"] = {"path": str(mac.former), "name": "", "uuid": ""}


@pytest.mark.parametrize("held", [_a_photo, _a_folder, _a_newer_import, _another_receipt,
                                  _the_working_drive])
def test_a_folder_with_anything_else_in_it_is_never_called_safe_to_delete(mac, held):
    mac.used()
    mac.start()
    mac.start()
    held(mac)
    assert mac.retire() is None and mac.former.exists()
    assert not mac.former.with_name(OLD_NAME).exists()
    assert "keeps its name" in mac.log.getvalue()


def test_photos_that_were_there_from_the_start_are_neither_moved_nor_renamed(mac):
    """Someone chose Muninn's own folder, in Pictures, as the place for their photos."""
    mac.used()
    _a_folder(mac)
    (mac.former / "Photos Inbox" / "A.ARW").write_bytes(b"raw")
    mac.start()
    assert mac.engine.data_dir == mac.place and not (mac.place / "Photos Inbox").exists()
    mac.start()
    assert mac.retire() is None
    assert (mac.former / "Photos Inbox" / "A.ARW").read_bytes() == b"raw"


def test_a_name_that_is_taken_or_refused_changes_nothing(mac, monkeypatch):
    mac.used()
    mac.start()
    mac.start()
    for wrong in (None, "", "  ", 7, "../elsewhere", "a/b", ".hidden", mac.former.name, " x"):
        assert mac.retire(wrong) is None and mac.former.exists()
    taken = mac.former.with_name(OLD_NAME)
    taken.mkdir()
    (taken / "mine.txt").write_text("mine")
    assert mac.retire() is None and mac.former.exists()
    assert os.listdir(taken) == ["mine.txt"]
    with monkeypatch.context() as during:
        _no_rename(mac, during)
        assert mac.retire("Another name") is None and mac.former.exists()
    assert mac.retire("Another name") == mac.former.with_name("Another name")   # and again later


def test_an_old_folder_deleted_by_hand_is_forgotten(mac):
    mac.used()
    mac.start()
    os.rename(mac.former, mac.tmp / "Trash")
    mac.start()
    assert mac.retire() is None
    assert json.loads(mac.engine.ledger.note(MOVED_NOTE))["done"] == ""


# ---- a history that cannot be opened ---------------------------------------------------------


def _fails(mac) -> HistoryUnavailable:
    mac.engine.close()
    mac.folder = DataFolder(None, mac.adapter, mac.make, mac.log)
    with pytest.raises(HistoryUnavailable) as caught:
        mac.folder.open()
    return caught.value


def _unopenable(folder: Path) -> None:
    """What SQLite answers "unable to open database file" to."""
    (folder / "ledger.sqlite").unlink()
    (folder / "ledger.sqlite").mkdir()


def test_an_old_history_that_does_not_open_is_said_not_forgotten(mac):
    mac.used()
    _unopenable(mac.former)
    error = _fails(mac)
    assert error.code == "history" and error.details["can_start_new"] is True
    assert error.details["path"] == str(mac.former)
    assert "unable to open database file" in error.details["reason"]
    # What a report needs: the folder, the file, and what can be done in it.
    said = str(error)
    for fact in ("folder: d", "ledger.sqlite: d", "read the ledger: no", "write in the folder: yes"):
        assert fact in said, said
    assert not mac.place.exists() and mac.leftovers() == []
    assert not [n for n in os.listdir(mac.former) if n.startswith(".muninn-trial")]


def test_a_refusal_to_look_is_not_taken_for_a_first_start(mac, monkeypatch):
    mac.used()
    real = os.lstat

    def lstat(path, *args, **kwargs):
        if str(path).startswith(str(mac.former)):
            raise PermissionError(errno.EPERM, os.strerror(errno.EPERM), str(path))
        return real(path, *args, **kwargs)
    monkeypatch.setattr(datafolder.os, "lstat", lstat)
    assert DataFolder(None, mac.adapter).current() == mac.former


@pytest.mark.skipif(not hasattr(os, "geteuid") or os.geteuid() == 0, reason="root reads everything")
def test_a_closed_folder_is_said_and_a_new_history_can_be_started(mac):
    mac.used()
    os.chmod(mac.former, 0)
    try:
        assert _fails(mac).details["can_start_new"] is True
        mac.folder.new_history()
        mac.engine = mac.folder.open()
        assert mac.engine.data_dir == mac.place
        assert mac.engine.settings["working_drive"]["name"] == ""       # nothing could be read
    finally:
        os.chmod(mac.former, 0o755)


def test_a_new_history_keeps_the_settings_and_leaves_the_old_folder_alone(mac):
    mac.used()
    _unopenable(mac.former)
    before = snapshot(mac.former)
    _fails(mac)
    mac.folder.new_history()
    mac.engine = mac.folder.open()
    assert mac.engine.data_dir == mac.place
    assert mac.engine.settings["working_drive"]["name"] == "WORK"       # no setup again
    assert mac.engine.ledger.sessions() == []
    assert offered(mac) == 2                                            # it says so: forgotten
    assert snapshot(mac.former) == before
    mac.start()                                                         # and ever after
    assert mac.retire() is None and mac.former.exists()
    assert mac.leftovers() == []


def test_a_new_history_after_the_move_puts_the_other_one_aside(mac):
    mac.used()
    mac.start().close()
    _unopenable(mac.place)
    before = snapshot(mac.place)
    assert _fails(mac).details == {**_fails(mac).details, "path": str(mac.place),
                                   "can_start_new": True}
    for n in (1, 2):                                # twice the same day: two names
        mac.folder.new_history()
        mac.engine = mac.folder.open()
        assert mac.engine.data_dir == mac.place and mac.engine.ledger.sessions() == []
        assert mac.engine.settings["working_drive"]["name"] == "WORK"
        assert len(mac.leftovers()) == n
        mac.engine.close()
    aside = min(mac.leftovers(), key=len)
    assert "not opened" in aside and snapshot(mac.place.parent / aside) == before


def test_a_history_in_use_or_a_full_disk_is_no_reason_to_start_a_new_one(mac):
    mac.used()
    other = sqlite3.connect(mac.former / "ledger.sqlite", isolation_level=None)
    other.execute("PRAGMA locking_mode = EXCLUSIVE")
    other.execute("INSERT INTO meta (key, value) VALUES ('held', 'by another Muninn')")
    real = sqlite3.connect
    try:
        with pytest.MonkeyPatch.context() as quick:
            quick.setattr(sqlite3, "connect", lambda p, **k: real(p, **{**k, "timeout": 0.1}))
            quick.setattr(DataFolder, "_move", lambda self: False)
            error = _fails(mac)
    finally:
        other.close()
    assert "SQLITE_BUSY" in error.details["reason"] and error.details["can_start_new"] is False


# ---- a folder given by hand, and the command line ----------------------------------------------


def test_a_folder_given_by_hand_is_used_as_it_is(mac):
    mac.used()
    given = mac.tmp / "given"
    before = snapshot(mac.former)
    for _ in range(2):
        assert mac.start(given).data_dir == given
        assert mac.retire() is None
    assert snapshot(mac.former) == before and not mac.place.exists()
    with pytest.raises(MuninnError):
        mac.folder.new_history()
    mac.engine.close()
    _unopenable(given)
    with pytest.raises(HistoryUnavailable) as caught:
        mac.folder.open()
    assert caught.value.details["can_start_new"] is False


def test_the_command_line_uses_the_folder_in_use_and_moves_nothing(mac):
    mac.used()
    before = snapshot(mac.former)
    assert DataFolder(None, mac.adapter).current() == mac.former
    assert snapshot(mac.former) == before and not mac.place.parent.exists()
    mac.start()
    assert DataFolder(None, mac.adapter).current() == mac.place


# ---- on this Mac, through the protocol, in a home folder made for the test -----------------------


ENGINE_DIR = Path(__file__).resolve().parents[1]


def _muninn(home: Path, *args: str, asks: list[dict] | None = None) -> list[dict] | str:
    env = {k: v for k, v in os.environ.items() if not k.startswith("MUNINN_")}
    env.update(HOME=str(home), PYTHONPATH=str(ENGINE_DIR))
    lines = "".join(json.dumps({"id": n, **ask}) + "\n" for n, ask in enumerate(asks or [], 1))
    done = subprocess.run([sys.executable, "-m", "muninn", *args], input=lines, text=True,
                          capture_output=True, env=env, timeout=60)
    assert done.returncode == 0, done.stderr
    return [json.loads(line) for line in done.stdout.splitlines()] if asks else done.stdout


@pytest.mark.skipif(sys.platform != "darwin", reason="the places of macOS")
def test_the_three_starts_as_the_window_makes_them(tmp_path):
    home = tmp_path / "home"
    old = home / "Pictures" / "PTLMuninn"
    new = home / "Library" / "Application Support" / "PTL Muninn"
    work = tmp_path / "work"
    work.mkdir()
    old.mkdir(parents=True)
    (old / "settings.json").write_text(json.dumps({"working_drive": {"path": str(work)}}))
    ledger = Ledger(old / "ledger.sqlite")
    ledger.set_note("before", "the move")
    ledger.close()

    assert str(work) in _muninn(home, "settings")           # the command line: nothing moves
    assert old.is_dir() and not new.exists()

    hello = {"method": "hello", "params": {"old_folder_name": "PTLMuninn (ancien, peut être supprimé)"}}
    for start in (1, 2, 3):
        first, again = _muninn(home, "serve", asks=[hello, hello])      # "Try again" asks twice
        assert first["ok"] and again["ok"], first
        assert first["result"]["data_dir"] == str(new) and first["result"]["problems"] == []
        names = sorted(p.name for p in (home / "Pictures").iterdir())
        assert names == (["PTLMuninn"] if start == 1 else ["PTLMuninn (ancien, peut être supprimé)"])
    moved = Ledger(new / "ledger.sqlite")
    assert moved.note("before") == "the move"
    moved.close()


@pytest.mark.skipif(sys.platform != "darwin", reason="the places of macOS")
def test_start_with_a_new_history_as_the_window_asks_for_it(tmp_path):
    home = tmp_path / "home"
    old = home / "Pictures" / "PTLMuninn"
    (old / "ledger.sqlite").mkdir(parents=True)
    hello = {"method": "hello"}
    failed, still, started, opened, refused = _muninn(
        home, "serve", asks=[hello, hello, {"method": "new_history"}, hello, {"method": "new_history"}])
    for answer in (failed, still):
        assert answer["error"]["code"] == "history"
        assert answer["error"]["details"]["can_start_new"] is True
        assert answer["error"]["details"]["path"] == str(old)
    new = home / "Library" / "Application Support" / "PTL Muninn"
    assert started["result"] == {"data_dir": str(new)}
    assert opened["result"]["data_dir"] == str(new)
    assert refused["error"]["code"] == "bad_request"        # there is a history now: kept
    assert (old / "ledger.sqlite").is_dir()
