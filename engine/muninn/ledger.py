"""The ledger: one SQLite file that remembers every file Muninn has ever seen.

It is also the journal of every run. Each step of a copy is written here before
or right after it happens, so a run that is cut short (a pulled drive, a crash,
a power cut) can be picked up exactly where it stopped.

Tables
------
files      one line per distinct file content (quick fingerprint + size)
sightings  where a file was seen on a card or source folder
copies     every copy Muninn made or confirmed, with its drive and checksum
sessions   one line per run (clean import, field backup, ...)
items      the journal: one line per file of a run, with its state
"""

from __future__ import annotations

import errno
import json
import os
import sqlite3
import stat
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Iterator

from .config import LEDGER_FILE
from .errors import HistoryUnavailable
from .model import SourceFile

SCHEMA_VERSION = 4

# Roles that mean "this file is on the working drive".
WORKING_ROLES = ("working", "seeded")
# Copy states that mean the file is believed to be there.
PRESENT_STATES = ("verified", "unverified")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS files (
  id INTEGER PRIMARY KEY,
  quick_fp TEXT NOT NULL,
  size INTEGER NOT NULL,
  kind TEXT NOT NULL,
  ext TEXT NOT NULL DEFAULT '',
  original_name TEXT NOT NULL DEFAULT '',
  make TEXT NOT NULL DEFAULT '',
  model TEXT NOT NULL DEFAULT '',
  serial TEXT NOT NULL DEFAULT '',
  capture TEXT NOT NULL DEFAULT '',
  subsec INTEGER NOT NULL DEFAULT 0,
  tz_offset TEXT NOT NULL DEFAULT '',
  time_source TEXT NOT NULL DEFAULT '',
  full_hash TEXT NOT NULL DEFAULT '',
  hash_algo TEXT NOT NULL DEFAULT '',
  decision TEXT NOT NULL DEFAULT '',
  decided_at TEXT NOT NULL DEFAULT '',
  first_seen_at TEXT NOT NULL,
  UNIQUE (quick_fp, size)
);
CREATE INDEX IF NOT EXISTS files_by_capture ON files (capture, size);

CREATE TABLE IF NOT EXISTS sightings (
  id INTEGER PRIMARY KEY,
  file_id INTEGER NOT NULL REFERENCES files(id),
  source_id TEXT NOT NULL,
  rel TEXT NOT NULL,
  mtime_ns INTEGER NOT NULL,
  seen_at TEXT NOT NULL,
  UNIQUE (source_id, rel, file_id)
);

CREATE TABLE IF NOT EXISTS sessions (
  id INTEGER PRIMARY KEY,
  kind TEXT NOT NULL,
  source_id TEXT NOT NULL,
  source_label TEXT NOT NULL,
  source_root TEXT NOT NULL,
  state TEXT NOT NULL,
  reason TEXT NOT NULL DEFAULT '',
  options TEXT NOT NULL DEFAULT '{}',
  pid INTEGER NOT NULL DEFAULT 0,
  started_at TEXT NOT NULL,
  finished_at TEXT NOT NULL DEFAULT '',
  receipt TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS items (
  id INTEGER PRIMARY KEY,
  session_id INTEGER NOT NULL REFERENCES sessions(id),
  seq INTEGER NOT NULL,
  file_id INTEGER NOT NULL REFERENCES files(id),
  src_rel TEXT NOT NULL,
  src_size INTEGER NOT NULL,
  src_mtime_ns INTEGER NOT NULL,
  role TEXT NOT NULL,
  dest_root TEXT NOT NULL,
  dest_volume_key TEXT NOT NULL,
  dest_volume_name TEXT NOT NULL DEFAULT '',
  dest_rel TEXT NOT NULL,
  temp_rel TEXT NOT NULL DEFAULT '',
  state TEXT NOT NULL,
  error TEXT NOT NULL DEFAULT '',
  error_code TEXT NOT NULL DEFAULT '',  -- why a file failed, as a word: read_failed, write_failed...
  src_hash TEXT NOT NULL DEFAULT '',
  dst_hash TEXT NOT NULL DEFAULT '',
  attempts INTEGER NOT NULL DEFAULT 0,
  adopt INTEGER NOT NULL DEFAULT 0,
  updated_at TEXT NOT NULL DEFAULT '',
  replaced INTEGER NOT NULL DEFAULT 0  -- 1: this copy took the place of an older edit file
);
CREATE INDEX IF NOT EXISTS items_by_session ON items (session_id, seq);

CREATE TABLE IF NOT EXISTS copies (
  id INTEGER PRIMARY KEY,
  file_id INTEGER NOT NULL REFERENCES files(id),
  role TEXT NOT NULL,
  volume_key TEXT NOT NULL,
  volume_name TEXT NOT NULL DEFAULT '',
  root TEXT NOT NULL,
  rel TEXT NOT NULL,
  size INTEGER NOT NULL,
  hash TEXT NOT NULL DEFAULT '',
  hash_algo TEXT NOT NULL DEFAULT '',
  state TEXT NOT NULL,
  verified_at TEXT NOT NULL DEFAULT '',
  checked_at TEXT NOT NULL DEFAULT '',
  session_id INTEGER,
  item_id INTEGER,
  root_rel TEXT NOT NULL DEFAULT '',  -- where "root" sits inside its drive ('' = the top)
  mtime_ns INTEGER NOT NULL DEFAULT 0 -- a kept file's own time when it was last read (0 = not noted)
);
CREATE INDEX IF NOT EXISTS copies_by_file ON copies (file_id);
CREATE INDEX IF NOT EXISTS copies_by_place ON copies (volume_key, rel);

-- A kept file that was saved again: "newer" is what the file became, "older" what it was.
CREATE TABLE IF NOT EXISTS versions (
  newer INTEGER NOT NULL REFERENCES files(id),
  older INTEGER NOT NULL REFERENCES files(id),
  PRIMARY KEY (newer, older)
);
CREATE INDEX IF NOT EXISTS versions_by_older ON versions (older);
"""


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def look_at(folder: Path, ledger: str) -> str:
    """What can be seen of a data folder that does not open, in one line, for a report:
    who owns it, how large the files are, and whether it can be read and written."""
    def facts(path: Path) -> str:
        try:
            st = os.lstat(path)
        except OSError as exc:
            return exc.strerror or exc.__class__.__name__
        return f"{stat.filemode(st.st_mode)} uid {st.st_uid} flags {getattr(st, 'st_flags', 0):#x}" + (
            f" {st.st_size} bytes" if stat.S_ISREG(st.st_mode) else "")

    def tried(what) -> str:
        try:
            what()
            return "yes"
        except OSError as exc:
            return f"no ({exc.strerror or exc.__class__.__name__})"

    def read() -> None:
        with open(folder / ledger, "rb") as f:
            f.read(16)

    def write() -> None:
        trial = folder / f".muninn-trial-{os.getpid()}"
        os.close(os.open(trial, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
        os.unlink(trial)

    said = [f"folder: {facts(folder)}", f"{ledger}: {facts(folder / ledger)}"]
    said += [f"{ledger + end}: {facts(folder / (ledger + end))}" for end in ("-wal", "-shm")
             if os.path.lexists(folder / (ledger + end))]
    said += [f"list the folder: {tried(lambda: os.listdir(folder))}",
             f"read the ledger: {tried(read)}", f"write in the folder: {tried(write)}"]
    if hasattr(os, "getuid"):
        said.append(f"Muninn runs as uid {os.getuid()}")
    return "; ".join(said)


def history_unavailable(exc: Exception, folder: Path, ledger: str = LEDGER_FILE) -> HistoryUnavailable:
    """The named error for a data folder or a ledger that does not open."""
    name = getattr(exc, "sqlite_errorname", "") or ""
    reason = f"{exc.__class__.__name__}: {exc}" + (f" ({name})" if name else "")
    passing = (name.startswith(("SQLITE_BUSY", "SQLITE_LOCKED", "SQLITE_FULL"))
               or getattr(exc, "errno", None) in (errno.ENOSPC, errno.EDQUOT))
    return HistoryUnavailable(f"Muninn could not open its import history in {folder}: {reason}\n"
                              f"{look_at(folder, ledger)}",
                              passing=passing, path=str(folder), reason=reason)


class Ledger:
    def __init__(self, path: Path | None, clock=utc_now):
        """Open (or create) the ledger. ``path=None`` gives a throwaway ledger in memory.
        Raises HistoryUnavailable, never a bare SQLite error, when it does not open."""
        self.path = Path(path) if path else None
        self.clock = clock
        self.db: sqlite3.Connection | None = None
        try:
            self._open()
        except (sqlite3.Error, OSError) as exc:
            self.close()
            if self.path is None:
                raise
            raise history_unavailable(exc, self.path.parent, self.path.name) from exc

    def _open(self) -> None:
        if self.path is not None:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.db = sqlite3.connect(str(self.path), isolation_level=None, timeout=30)
        else:
            self.db = sqlite3.connect(":memory:", isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys = ON")
        if self.path is not None:
            self.db.execute("PRAGMA journal_mode = WAL")
            # FULL: a finished step survives a power cut, not only a crash.
            self.db.execute("PRAGMA synchronous = FULL")
        self.db.executescript(_SCHEMA)
        row = self.db.execute("SELECT value FROM meta WHERE key='schema'").fetchone()
        if row is None:
            self.db.execute("INSERT INTO meta (key, value) VALUES ('schema', ?)",
                            (str(SCHEMA_VERSION),))
        elif int(row["value"]) < SCHEMA_VERSION:
            self._upgrade(int(row["value"]))

    def _upgrade(self, have: int) -> None:
        """Bring an older ledger up to date. Columns are only ever added, never removed."""
        with self.tx():
            if have < 2:
                cols = {r["name"] for r in self.db.execute("PRAGMA table_info(copies)")}
                if "root_rel" not in cols:
                    self.db.execute("ALTER TABLE copies ADD COLUMN root_rel TEXT NOT NULL DEFAULT ''")
                cols = {r["name"] for r in self.db.execute("PRAGMA table_info(items)")}
                if "adopt" not in cols:
                    self.db.execute("ALTER TABLE items ADD COLUMN adopt INTEGER NOT NULL DEFAULT 0")
            if have < 3:
                cols = {r["name"] for r in self.db.execute("PRAGMA table_info(copies)")}
                if "mtime_ns" not in cols:
                    self.db.execute("ALTER TABLE copies ADD COLUMN mtime_ns INTEGER NOT NULL DEFAULT 0")
                cols = {r["name"] for r in self.db.execute("PRAGMA table_info(items)")}
                if "replaced" not in cols:
                    self.db.execute("ALTER TABLE items ADD COLUMN replaced INTEGER NOT NULL DEFAULT 0")
            if have < 4:
                cols = {r["name"] for r in self.db.execute("PRAGMA table_info(items)")}
                if "error_code" not in cols:
                    self.db.execute("ALTER TABLE items ADD COLUMN error_code TEXT NOT NULL DEFAULT ''")
            self.db.execute("UPDATE meta SET value=? WHERE key='schema'", (str(SCHEMA_VERSION),))

    def learned(self, volume_key: str) -> list[str]:
        """Folders of that drive whose photos and clips the ledger has already read."""
        row = self.db.execute("SELECT value FROM meta WHERE key=?",
                              (f"learned:{volume_key}",)).fetchone()
        return list(json.loads(row["value"])) if row else []

    def add_learned(self, volume_key: str, names: Iterable[str]) -> None:
        have = sorted(set(self.learned(volume_key)) | set(names))
        self.db.execute(
            "INSERT INTO meta (key, value) VALUES (?, ?)"
            " ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (f"learned:{volume_key}", json.dumps(have)))

    def note(self, key: str) -> str:
        """A small fact kept by name, "" when it was never written."""
        row = self.db.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return row["value"] if row else ""

    def set_note(self, key: str, value: str) -> None:
        self.db.execute(
            "INSERT INTO meta (key, value) VALUES (?, ?)"
            " ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))

    def move_receipts(self, old: str, new: str) -> None:
        """The receipts were moved to another folder: each run says where its own is now."""
        self.db.execute("UPDATE sessions SET receipt = ? || substr(receipt, ?)"
                        " WHERE substr(receipt, 1, ?) = ?",
                        (new, len(old) + 1, len(old) + 1, old + os.sep))

    def close(self) -> None:
        if self.db is None:
            return
        try:
            self.db.close()
        except sqlite3.Error:
            pass

    @contextmanager
    def tx(self) -> Iterator[sqlite3.Connection]:
        """One all-or-nothing change."""
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield self.db
        except BaseException:
            self.db.execute("ROLLBACK")
            raise
        else:
            self.db.execute("COMMIT")

    # ---- files ------------------------------------------------------------------

    def find_file(self, quick_fp: str, size: int) -> sqlite3.Row | None:
        return self.db.execute("SELECT * FROM files WHERE quick_fp=? AND size=?",
                               (quick_fp, size)).fetchone()

    def get_file(self, file_id: int) -> sqlite3.Row | None:
        return self.db.execute("SELECT * FROM files WHERE id=?", (file_id,)).fetchone()

    def find_same_shot(self, f: SourceFile) -> list[sqlite3.Row]:
        """Lines that describe the same shot (body, exact time, type) with other content.

        Only used to tell "a new version of a photo we know" from "a new photo".
        It never makes a file count as already imported.
        """
        m = f.meta
        if not m.capture or not m.subsec or not m.camera_key:
            return []
        rows = self.db.execute(
            "SELECT * FROM files WHERE capture=? AND ext=? AND subsec=1", (m.capture, f.ext)
        ).fetchall()
        out = []
        for r in rows:
            same_body = (m.serial and r["serial"] == m.serial) or \
                        (not m.serial and not r["serial"] and r["model"] == m.model)
            if same_body and not (r["quick_fp"] == f.quick_fp and r["size"] == f.size):
                out.append(r)
        return out

    def upsert_file(self, f: SourceFile) -> int:
        row = self.find_file(f.quick_fp, f.size)
        m = f.meta
        if row is not None:
            # Fill in what an earlier, poorer sighting did not know. Never erase.
            self.db.execute(
                "UPDATE files SET make=CASE WHEN make='' THEN ? ELSE make END,"
                " model=CASE WHEN model='' THEN ? ELSE model END,"
                " serial=CASE WHEN serial='' THEN ? ELSE serial END,"
                " capture=CASE WHEN capture='' THEN ? ELSE capture END,"
                " subsec=CASE WHEN capture='' THEN ? ELSE subsec END,"
                " tz_offset=CASE WHEN tz_offset='' THEN ? ELSE tz_offset END,"
                " time_source=CASE WHEN time_source='' THEN ? ELSE time_source END"
                " WHERE id=?",
                (m.make, m.model, m.serial, m.capture, int(m.subsec), m.offset, m.time_source,
                 row["id"]))
            return int(row["id"])
        cur = self.db.execute(
            "INSERT INTO files (quick_fp, size, kind, ext, original_name, make, model, serial,"
            " capture, subsec, tz_offset, time_source, first_seen_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (f.quick_fp, f.size, f.kind, f.ext, f.name, m.make, m.model, m.serial, m.capture,
             int(m.subsec), m.offset, m.time_source, self.clock()))
        return int(cur.lastrowid)

    def set_full_hash(self, file_id: int, digest: str, algo: str) -> None:
        self.db.execute("UPDATE files SET full_hash=?, hash_algo=? WHERE id=?",
                        (digest, algo, file_id))

    def set_decision(self, file_id: int, decision: str) -> None:
        """'' (none), 'cleared' or 'left_out': the person chose not to keep this file."""
        self.db.execute("UPDATE files SET decision=?, decided_at=? WHERE id=?",
                        (decision, self.clock() if decision else "", file_id))

    def record_sighting(self, file_id: int, source_id: str, rel: str, mtime_ns: int) -> None:
        self.db.execute(
            "INSERT INTO sightings (file_id, source_id, rel, mtime_ns, seen_at) VALUES (?,?,?,?,?)"
            " ON CONFLICT (source_id, rel, file_id) DO UPDATE SET seen_at=excluded.seen_at,"
            " mtime_ns=excluded.mtime_ns",
            (file_id, source_id, rel, mtime_ns, self.clock()))

    def status_of(self, file_id: int) -> str:
        """imported | cleared | left_out | lost_track | backed_up | seen."""
        row = self.get_file(file_id)
        if row is None:
            return "seen"
        if row["decision"] in ("cleared", "left_out"):
            return row["decision"]
        copies = self.copies_of(file_id)
        if any(c["role"] in WORKING_ROLES and c["state"] in PRESENT_STATES for c in copies):
            return "imported"
        if any(c["role"] in WORKING_ROLES and c["state"] == "missing" for c in copies):
            return "lost_track"
        if any(c["role"] in WORKING_ROLES and c["state"] == "replaced" for c in copies):
            # It was imported and kept, and the kept file was saved again since: the
            # drive holds its newer version. A card that still holds it does not offer
            # it as new.
            return "imported"
        if any(c["role"] == "field_backup" and c["state"] in PRESENT_STATES for c in copies):
            return "backed_up"
        return "seen"

    def count_on_drive(self, volume_key: str) -> int:
        """How many photos and clips the ledger knows on that drive (imported or read there)."""
        if not volume_key:
            return 0
        marks = ",".join("?" * len(WORKING_ROLES))
        present = ",".join("?" * len(PRESENT_STATES))
        row = self.db.execute(
            f"SELECT COUNT(DISTINCT file_id) AS n FROM copies WHERE volume_key=?"
            f" AND role IN ({marks}) AND state IN ({present})",
            (volume_key, *WORKING_ROLES, *PRESENT_STATES)).fetchone()
        return int(row["n"] or 0)

    # ---- copies -----------------------------------------------------------------

    def copies_of(self, file_id: int) -> list[sqlite3.Row]:
        return self.db.execute("SELECT * FROM copies WHERE file_id=? ORDER BY id",
                               (file_id,)).fetchall()

    def add_copy(self, file_id: int, role: str, volume_key: str, volume_name: str, root: str,
                 rel: str, size: int, digest: str, algo: str, state: str,
                 session_id: int | None = None, item_id: int | None = None,
                 root_rel: str = "", mtime_ns: int = 0) -> int:
        now = self.clock()
        cur = self.db.execute(
            "INSERT INTO copies (file_id, role, volume_key, volume_name, root, rel, size, hash,"
            " hash_algo, state, verified_at, checked_at, session_id, item_id, root_rel, mtime_ns)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (file_id, role, volume_key, volume_name, root, rel, size, digest, algo, state,
             now if state == "verified" else "", now, session_id, item_id, root_rel, mtime_ns))
        return int(cur.lastrowid)

    def update_copy(self, copy_id: int, **fields: Any) -> None:
        if not fields:
            return
        cols = ", ".join(f"{k}=?" for k in fields)
        self.db.execute(f"UPDATE copies SET {cols} WHERE id=?", (*fields.values(), copy_id))

    def find_copy(self, volume_key: str, rel: str) -> sqlite3.Row | None:
        return self.db.execute(
            "SELECT * FROM copies WHERE volume_key=? AND rel=? ORDER BY id DESC LIMIT 1",
            (volume_key, rel)).fetchone()

    # ---- sessions and their journal ---------------------------------------------

    def create_session(self, kind: str, source_id: str, source_label: str, source_root: str,
                       options: dict) -> int:
        cur = self.db.execute(
            "INSERT INTO sessions (kind, source_id, source_label, source_root, state, options,"
            " pid, started_at) VALUES (?,?,?,?,?,?,?,?)",
            (kind, source_id, source_label, source_root, "running",
             json.dumps(options, sort_keys=True), os.getpid(), self.clock()))
        return int(cur.lastrowid)

    def add_item(self, session_id: int, seq: int, file_id: int, src_rel: str, src_size: int,
                 src_mtime_ns: int, role: str, dest_root: str, dest_volume_key: str,
                 dest_volume_name: str, dest_rel: str, adopt: bool = False) -> int:
        cur = self.db.execute(
            "INSERT INTO items (session_id, seq, file_id, src_rel, src_size, src_mtime_ns, role,"
            " dest_root, dest_volume_key, dest_volume_name, dest_rel, state, adopt, updated_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (session_id, seq, file_id, src_rel, src_size, src_mtime_ns, role, dest_root,
             dest_volume_key, dest_volume_name, dest_rel, "planned", int(adopt), self.clock()))
        return int(cur.lastrowid)

    def update_item(self, item_id: int, **fields: Any) -> None:
        fields["updated_at"] = self.clock()
        cols = ", ".join(f"{k}=?" for k in fields)
        self.db.execute(f"UPDATE items SET {cols} WHERE id=?", (*fields.values(), item_id))

    def item(self, item_id: int) -> sqlite3.Row | None:
        return self.db.execute("SELECT * FROM items WHERE id=?", (item_id,)).fetchone()

    def items(self, session_id: int) -> list[sqlite3.Row]:
        return self.db.execute("SELECT * FROM items WHERE session_id=? ORDER BY seq, id",
                               (session_id,)).fetchall()

    def failed_items(self, session_id: int, limit: int) -> list[sqlite3.Row]:
        """The files of a run that could not be copied, in the order of the run."""
        return self.db.execute(
            "SELECT src_rel, error, error_code FROM items WHERE session_id=? AND state='failed'"
            " ORDER BY seq, id LIMIT ?", (session_id, limit)).fetchall()

    def session_files(self, session_id: int) -> list[sqlite3.Row]:
        """Each file of a run with its kind: where it went and how far it got."""
        return self.db.execute(
            "SELECT i.dest_root, i.dest_rel, i.role, i.state, i.replaced, f.kind, f.ext FROM items i"
            " JOIN files f ON f.id = i.file_id WHERE i.session_id=? ORDER BY i.seq, i.id",
            (session_id,)).fetchall()

    def get_session(self, session_id: int) -> sqlite3.Row | None:
        return self.db.execute("SELECT * FROM sessions WHERE id=?", (session_id,)).fetchone()

    def sessions(self, states: Iterable[str] | None = None, limit: int = 50) -> list[sqlite3.Row]:
        if states:
            states = list(states)
            marks = ",".join("?" * len(states))
            return self.db.execute(
                f"SELECT * FROM sessions WHERE state IN ({marks}) ORDER BY id DESC LIMIT ?",
                (*states, limit)).fetchall()
        return self.db.execute("SELECT * FROM sessions ORDER BY id DESC LIMIT ?",
                               (limit,)).fetchall()

    def finish_session(self, session_id: int, state: str, reason: str = "",
                       receipt: str = "") -> None:
        self.db.execute(
            "UPDATE sessions SET state=?, reason=?, finished_at=?, receipt=CASE WHEN ?<>'' THEN ?"
            " ELSE receipt END WHERE id=?",
            (state, reason, self.clock(), receipt, receipt, session_id))

    def reopen_session(self, session_id: int) -> None:
        self.db.execute("UPDATE sessions SET state='running', reason='', pid=?, finished_at=''"
                        " WHERE id=?", (os.getpid(), session_id))

    def session_counts(self, session_id: int) -> dict[str, int]:
        rows = self.db.execute("SELECT state, COUNT(*) AS n FROM items WHERE session_id=?"
                               " GROUP BY state", (session_id,)).fetchall()
        return {r["state"]: int(r["n"]) for r in rows}
