"""Test doubles: a fake computer with drives that can be pulled, and fake cards.

Nothing here touches a real drive. Every "drive" is a folder inside pytest's
temporary directory, and every "photo" is a small file of repeatable noise with
a unique 16-byte header that stands in for its camera metadata.
"""

from __future__ import annotations

import errno
import os
import random
import sys
from datetime import date
from pathlib import Path
from typing import BinaryIO

from muninn.config import Settings, deep_merge
from muninn.engine import Engine
from muninn.model import Meta, SourceFile
from muninn.platform import PlatformAdapter, Volume, get_adapter

HEADER = 16

# The time of a file that has no date on the card. Windows says 1601 for it; the disks of
# the other systems do not all go back that far, so an early day stands for it there.
UNDATED = -11_644_473_599 if sys.platform == "win32" else -315_619_200


class SimulatedCrash(BaseException):
    """Stands in for a crash or a force quit: nothing gets a chance to tidy up."""


class FaultyFile:
    """Wraps a file and fails after a number of bytes, like a drive being pulled."""

    def __init__(self, inner: BinaryIO, fail_after: int, code: int = errno.EIO, on_fail=None):
        self.inner, self.left, self.code, self.on_fail = inner, fail_after, code, on_fail

    def _spend(self, n: int) -> None:
        if n > self.left:
            if self.on_fail:
                # A pulled drive takes its open files with it. Windows would not let the folder that
                # plays the drive be renamed away while one of them is open.
                self.inner.close()
                self.on_fail()
            raise OSError(self.code, os.strerror(self.code))
        self.left -= n

    def read(self, n: int = -1) -> bytes:
        data = self.inner.read(n)
        self._spend(len(data))
        return data

    def write(self, data) -> int:
        self._spend(len(data))
        return self.inner.write(data)

    def __getattr__(self, name):
        return getattr(self.inner, name)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.inner.close()
        return False


class FakeAdapter(PlatformAdapter):
    """A computer whose drives are folders, each with its own disk ID."""

    name = "fake"

    def __init__(self):
        super().__init__()
        self.volumes: dict[str, Volume] = {}
        self.protected: set[str] = set()
        self.fail_read: dict[str, int] = {}     # file name -> bytes before the read fails
        self.fail_write: dict[str, int] = {}    # final or temp file name -> bytes before failing
        self.fail_code = errno.EIO
        self.on_fail = None                     # callable run at the moment a read or write fails
        self.verify_reads: list[str] = []

    def add(self, name: str, path: Path, uuid: str, read_only: bool = False) -> Volume:
        path.mkdir(parents=True, exist_ok=True)
        vol = Volume(mount_point=path, name=name, uuid=uuid, device=os.stat(path).st_dev,
                     read_only=read_only, size=10**12, free=10**11)
        self.volumes[name] = vol
        return vol

    def unplug(self, name: str) -> Path:
        """Pull a drive: its folder vanishes from where it was mounted."""
        vol = self.volumes.pop(name)
        hidden = vol.mount_point.with_name(vol.mount_point.name + ".unplugged")
        os.rename(vol.mount_point, hidden)
        return hidden

    def replug(self, name: str, hidden: Path, uuid: str) -> Volume:
        target = hidden.with_name(hidden.name.removesuffix(".unplugged"))
        os.rename(hidden, target)
        return self.add(name, target, uuid)

    def default_data_dir(self) -> Path:
        raise AssertionError("tests always pass a data folder")

    def list_volumes(self) -> list[Volume]:
        return [v for v in self.volumes.values() if v.mount_point.is_dir()]

    def free_space(self, path: Path) -> int:
        return 10**11

    def is_protected(self, path: Path, st) -> bool:
        return Path(path).name in self.protected

    def pid_alive(self, pid: int) -> bool:
        return get_adapter().pid_alive(pid)      # the processes are real ones

    def open_read(self, path: Path) -> BinaryIO:
        f = open(path, "rb", buffering=0)
        limit = self.fail_read.get(Path(path).name)
        return FaultyFile(f, limit, self.fail_code, self.on_fail) if limit is not None else f

    def open_write_exclusive(self, path: Path) -> BinaryIO:
        f = open(path, "xb", buffering=0)
        limit = self.fail_write.get(Path(path).name)
        if limit is None and self.fail_write.get("*") is not None:
            limit = self.fail_write.pop("*")       # "*" = the next file written, once
        return FaultyFile(f, limit, self.fail_code, self.on_fail) if limit is not None else f

    def open_verify(self, path: Path) -> BinaryIO:
        self.verify_reads.append(str(path))
        return open(path, "rb", buffering=0)


def damage(path: Path, at: int = 100) -> None:
    """Flip one byte of a file, in place."""
    with open(path, "r+b") as f:
        f.seek(at)
        b = f.read(1)
        f.seek(at)
        f.write(bytes([b[0] ^ 0xFF]))


class FakeReader:
    """Metadata by content: the first 16 bytes of a test file name its Meta."""

    def __init__(self):
        self.by_header: dict[bytes, Meta] = {}
        self.calls = 0

    def read(self, files: list[SourceFile], progress=None) -> dict[str, Meta]:
        self.calls += 1
        out = {}
        for f in files:
            with open(f.path, "rb") as fh:
                meta = self.by_header.get(fh.read(HEADER))
            if meta is not None:
                out[f.rel] = Meta(**{k: getattr(meta, k) for k in meta.__dataclass_fields__})
        return out


class Card:
    """Builds a card's folders and files, and tells the fake reader what they are."""

    def __init__(self, root: Path, reader: FakeReader, seed: int = 1):
        self.root = root
        self.reader = reader
        self.rng = random.Random(seed)
        self.counter = seed * 1000
        root.mkdir(parents=True, exist_ok=True)

    def _write(self, rel: str, size: int, meta: Meta | None, body: bytes | None = None) -> Path:
        self.counter += 1
        header = f"{self.counter:016d}".encode()
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = body if body is not None else self.rng.randbytes(max(size - HEADER, 0))
        path.write_bytes(header + payload)
        if meta is not None:
            self.reader.by_header[header] = meta
        return path

    def photo(self, name: str, capture: str = "2026-12-04T10:00:00.123", *, folder: str = "DCIM/100MSDCF",
              size: int = 4096, model: str = "ILCE-7M5", serial: str = "S7V001", make: str = "SONY",
              rating: int | None = None, label: str = "", subsec: bool = True,
              body: bytes | None = None) -> Path:
        meta = Meta(make=make, model=model, serial=serial, capture=capture, subsec=subsec,
                    offset="-10:00", time_source="exif", rating=rating, label=label)
        return self._write(f"{folder}/{name}", size, meta, body)

    def xmp(self, photo_name: str, rating: int | None = None, label: str = "", pick: int | None = None,
            folder: str = "DCIM/100MSDCF") -> Path:
        stem = photo_name.rsplit(".", 1)[0]
        attrs = ""
        if rating is not None:
            attrs += f' xmp:Rating="{rating}"'
        if label:
            attrs += f' xmp:Label="{label}"'
        if pick is not None:
            attrs += f' xmpDM:pick="{pick}"'
        text = ('<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF><rdf:Description'
                f'{attrs}/></rdf:RDF></x:xmpmeta>\n')
        path = self.root / folder / f"{stem}.xmp"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def sony_clip(self, name: str = "C0012.MP4", capture: str = "2026-12-04T10:22:31", *,
                  size: int = 20000, model: str = "ILCE-7M5", serial: str = "S7V001") -> Path:
        stem = name.rsplit(".", 1)[0]
        # The clip itself only knows a UTC time; the XML next to it has the camera's local time.
        meta = Meta(make="Sony", model=model, serial=serial, capture="2026-12-04T20:22:31",
                    time_source="quicktime")
        path = self._write(f"PRIVATE/M4ROOT/CLIP/{name}", size, meta)
        xml = ('<?xml version="1.0" encoding="UTF-8"?><NonRealTimeMeta>'
               f'<CreationDate value="{capture}-10:00"/>'
               f'<Device manufacturer="Sony" modelName="{model}" serialNo="{serial}"/>'
               '</NonRealTimeMeta>')
        (self.root / "PRIVATE/M4ROOT/CLIP" / f"{stem}M01.XML").write_text(xml, encoding="utf-8")
        thumbs = self.root / "PRIVATE/M4ROOT/THMBNL"
        thumbs.mkdir(parents=True, exist_ok=True)
        (thumbs / f"{stem}T01.JPG").write_bytes(self.rng.randbytes(300))
        return path

    def gopro_clip(self, name: str = "GX011519.MP4", capture: str = "2026-12-04T15:00:00",
                   size: int = 20000) -> Path:
        meta = Meta(make="GoPro", model="HERO12 Black", serial="", capture=capture,
                    time_source="quicktime")
        path = self._write(f"DCIM/100GOPRO/{name}", size, meta)
        stem = name.rsplit(".", 1)[0]
        (self.root / "DCIM/100GOPRO" / f"{stem}.LRV").write_bytes(self.rng.randbytes(500))
        (self.root / "DCIM/100GOPRO" / f"{stem}.THM").write_bytes(self.rng.randbytes(200))
        return path

    def housekeeping(self) -> None:
        for rel in ("PRIVATE/SONY/SONYCARD.IND", "AVF_INFO/AVIN0001.INP", "PRIVATE/M4ROOT/MEDIAPRO.XML"):
            p = self.root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(self.rng.randbytes(256))


TEST_PROFILE = {
    "profile_name": "test",
    "working_drive": {"name": "WORK", "uuid": "W-UUID"},
    "backup_drive": {"name": "BACKUP", "uuid": "B-UUID"},
    # The tests were written with the clips of ordinary cameras together in the day's
    # folder. One folder per camera, the default since, has its own tests.
    "video_cameras": {"mode": "action_apart"},
    # And with a clean import going to the inboxes without a question. "Ask where to
    # import", on by default since decision 56, has its own tests.
    "import": {"ask_where": False},
}


class World:
    """A fake computer: a working drive, a backup drive, a card, and an engine."""

    def __init__(self, tmp: Path, profile: dict | None = None, hook=None,
                 today: date = date(2026, 12, 5)):
        self.tmp = tmp
        self.adapter = FakeAdapter()
        self.reader = FakeReader()
        self.work = tmp / "WORK"
        self.backup = tmp / "BACKUP"
        self.card_root = tmp / "CARD"
        self.data = tmp / "data"
        self.adapter.add("WORK", self.work, "W-UUID")
        self.adapter.add("BACKUP", self.backup, "B-UUID")
        self.adapter.add("CARD", self.card_root, "C-UUID")
        self.card = Card(self.card_root, self.reader)
        self.settings = Settings(deep_merge(TEST_PROFILE, profile or {}))
        self.today = today
        self.hook = hook
        self.engine = self.new_engine()

    def new_engine(self, hook=None) -> Engine:
        """A fresh engine on the same data folder, as after quitting and reopening the app."""
        return Engine(data_dir=self.data, adapter=self.adapter, settings=self.settings,
                      reader=self.reader, today=lambda: self.today, hook=hook or self.hook)

    def restart(self, hook=None) -> Engine:
        self.engine.close()
        self.engine = self.new_engine(hook)
        return self.engine

    def month(self, name: str = "2026-12-00-Polynesia") -> Path:
        path = self.work / name
        (path / "Photos" / "RAW").mkdir(parents=True, exist_ok=True)
        (path / "Videos").mkdir(parents=True, exist_ok=True)
        return path

    def import_card(self, **options):
        from muninn.planner import PlanOptions
        scan = self.engine.scan(self.card_root)
        plan = self.engine.plan(scan, PlanOptions(**options))
        return scan, plan, self.engine.run(plan)

    def files_under(self, root: Path) -> list[str]:
        out = []
        for dirpath, _, names in os.walk(root):
            for n in names:
                out.append(Path(dirpath, n).relative_to(root).as_posix())
        return sorted(out)

    def copy_card(self, **options):
        """The card as it is, copied to the backup drive: a run of its own."""
        return self.import_card(mode="field_backup", to="backup", **options)
