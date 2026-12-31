"""The contract between the engine and the operating system.

The core engine never asks the operating system anything directly: it goes
through a ``PlatformAdapter``. The base class below is a working generic
implementation that only uses the Python standard library, so the engine runs
(and is tested) anywhere. ``macos.py`` overrides the parts where macOS can do
better: listing drives with their disk ID, writing and reading around the
file cache, and renaming without ever replacing a file.
"""

from __future__ import annotations

import os
import shutil
import stat
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO, Iterable


@dataclass(frozen=True)
class Volume:
    """A mounted drive, or a folder that plays the part of one."""

    mount_point: Path
    name: str
    uuid: str = ""        # disk ID; "" when the system gives none
    fs_type: str = ""
    removable: bool = False
    read_only: bool = False
    protocol: str = ""    # "Secure Digital", "USB", ... when known
    size: int = 0
    free: int = 0
    device: int = 0       # st_dev of the mount point

    @property
    def key(self) -> str:
        """What tells two drives apart. Two copies with the same key are on the same drive."""
        return f"uuid:{self.uuid}" if self.uuid else f"dev:{self.device}"

    def to_json(self) -> dict:
        return {
            "name": self.name,
            "mount_point": str(self.mount_point),
            "uuid": self.uuid,
            "fs_type": self.fs_type,
            "removable": self.removable,
            "read_only": self.read_only,
            "protocol": self.protocol,
            "size": self.size,
            "free": self.free,
            "key": self.key,
        }


class PlatformAdapter:
    """Generic adapter: standard library only."""

    name = "generic"

    def __init__(self, extra_roots: Iterable[Path] = ()):
        # Folders the user declared as drives (settings "path" entries).
        self._extra_roots = [Path(p) for p in extra_roots]

    # ---- places -----------------------------------------------------------

    def default_data_dir(self) -> Path:
        """Where settings, the ledger and receipts live unless told otherwise."""
        return Path.home() / ".ptl-muninn"

    def former_data_dir(self) -> Path | None:
        """Where they lived before, when that changed. Read by ``datafolder``, which moves
        them once; None when they never lived anywhere else."""
        return None

    def find_tool(self, name: str) -> str | None:
        return shutil.which(name)

    # ---- drives -----------------------------------------------------------

    def list_volumes(self) -> list[Volume]:
        """Mounted drives. The generic adapter only knows the declared folders."""
        return [v for v in (self._volume_of_root(p) for p in self._extra_roots) if v]

    def _volume_of_root(self, root: Path) -> Volume | None:
        try:
            st = os.stat(root)
        except OSError:
            return None
        size = free = 0
        try:
            usage = shutil.disk_usage(root)
            size, free = usage.total, usage.free
        except OSError:
            pass
        return Volume(mount_point=Path(root), name=Path(root).name, device=st.st_dev,
                      size=size, free=free)

    def volume_for_path(self, path: Path) -> Volume | None:
        """The drive a path sits on: the listed drive with the longest matching mount point."""
        try:
            resolved = Path(os.path.realpath(path))
        except OSError:
            return None
        best: Volume | None = None
        for vol in self.list_volumes():
            mp = Path(os.path.realpath(vol.mount_point))
            if resolved == mp or mp in resolved.parents:
                if best is None or len(str(mp)) > len(str(best.mount_point)):
                    best = vol
        if best is not None:
            return best
        # Not on a listed drive: fall back to the device the path lives on.
        probe = resolved
        while not probe.exists() and probe != probe.parent:
            probe = probe.parent
        try:
            st = os.stat(probe)
        except OSError:
            return None
        return Volume(mount_point=self._device_root(probe, st.st_dev), name="", device=st.st_dev)

    @staticmethod
    def _device_root(path: Path, device: int) -> Path:
        cur = path
        while cur != cur.parent:
            try:
                if os.stat(cur.parent).st_dev != device:
                    break
            except OSError:
                break
            cur = cur.parent
        return cur

    def free_space(self, path: Path) -> int:
        probe = Path(path)
        while not probe.exists() and probe != probe.parent:
            probe = probe.parent
        return shutil.disk_usage(probe).free

    # ---- files ------------------------------------------------------------

    def is_protected(self, path: Path, st: os.stat_result) -> bool:
        """True when the camera locked ("protected") this file: a read-only mark on the file."""
        return not (st.st_mode & stat.S_IWUSR)

    def open_read(self, path: Path) -> BinaryIO:
        return open(path, "rb", buffering=0)

    def open_write_exclusive(self, path: Path) -> BinaryIO:
        """Create a new file for writing. Fails if anything already has that name."""
        return open(path, "xb", buffering=0)

    def open_verify(self, path: Path) -> BinaryIO:
        """Open a freshly written file to read it back for the checksum check."""
        return open(path, "rb", buffering=0)

    def sync_file(self, fileobj: BinaryIO) -> None:
        """Push the file's bytes all the way to the drive."""
        fileobj.flush()
        os.fsync(fileobj.fileno())

    def sync_dir(self, directory: Path) -> None:
        try:
            fd = os.open(directory, os.O_RDONLY)
        except OSError:
            return
        try:
            os.fsync(fd)
        except OSError:
            pass
        finally:
            os.close(fd)

    def rename_noreplace(self, src: Path, dst: Path) -> None:
        """Give ``src`` the name ``dst`` and fail with FileExistsError if ``dst`` exists.

        A hard link cannot replace an existing name, so link-then-unlink is safe on
        file systems that have hard links. Where they do not exist (exFAT, FAT),
        the fallback checks first; the engine holds a lock so nothing else of ours
        can slip in between.
        """
        try:
            os.link(src, dst)
        except FileExistsError:
            raise
        except OSError:
            if os.path.lexists(dst):
                raise FileExistsError(str(dst))
            os.rename(src, dst)
            return
        os.unlink(src)

    # ---- processes ----------------------------------------------------------

    def pid_alive(self, pid: int) -> bool:
        """Is that process still running? Used to tell a live lock from a stale one."""
        if pid <= 0:
            return False
        if os.name == "nt":
            return True     # no safe probe with the standard library: assume it is
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
        except OSError:
            return False
        return True

    # ---- desktop niceties (optional) ---------------------------------------

    def reveal(self, path: Path) -> None:
        raise NotImplementedError("reveal is not available on this platform")
