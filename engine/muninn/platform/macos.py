"""macOS adapter. Every macOS-only call and every Mac path of the engine lives here."""

from __future__ import annotations

import ctypes
import ctypes.util
import errno
import fcntl
import os
import plistlib
import stat
import subprocess
import time
from pathlib import Path
from typing import BinaryIO, Iterable

from .base import PlatformAdapter, Volume

MOUNT_ROOT = Path("/Volumes")
# A Mac app started from the Finder does not inherit the shell PATH, so tools
# installed with Homebrew have to be looked for where Homebrew puts them.
TOOL_DIRS = ("/opt/homebrew/bin", "/usr/local/bin", "/usr/bin", "/bin")
RENAME_EXCL = 0x00000004
F_FULLFSYNC = getattr(fcntl, "F_FULLFSYNC", 51)
F_NOCACHE = getattr(fcntl, "F_NOCACHE", 48)
UF_IMMUTABLE = getattr(stat, "UF_IMMUTABLE", 0x00000002)


class MacOSAdapter(PlatformAdapter):
    name = "macos"

    def __init__(self, extra_roots: Iterable[Path] = ()):
        super().__init__(extra_roots)
        self._cache: dict[tuple[str, int], tuple[float, Volume]] = {}
        self._libc = None

    # ---- places -----------------------------------------------------------

    def default_data_dir(self) -> Path:
        # Apple's place for the files an app makes and looks after by itself.
        return Path.home() / "Library" / "Application Support" / "PTL Muninn"

    def former_data_dir(self) -> Path | None:
        return Path.home() / "Pictures" / "PTLMuninn"       # until 1.0.2

    def find_tool(self, name: str) -> str | None:
        found = super().find_tool(name)
        if found:
            return found
        for folder in TOOL_DIRS:
            candidate = Path(folder) / name
            if candidate.is_file() and os.access(candidate, os.X_OK):
                return str(candidate)
        return None

    # ---- drives -----------------------------------------------------------

    def list_volumes(self) -> list[Volume]:
        volumes: list[Volume] = []
        try:
            names = sorted(os.listdir(MOUNT_ROOT))
        except OSError:
            names = []
        for name in names:
            mount = MOUNT_ROOT / name
            if name.startswith(".") or mount.is_symlink() or not os.path.ismount(mount):
                continue
            vol = self._describe(mount)
            if vol is not None:
                volumes.append(vol)
        volumes.extend(super().list_volumes())
        return volumes

    def _describe(self, mount: Path) -> Volume | None:
        try:
            st = os.stat(mount)
        except OSError:
            return None
        key = (str(mount), st.st_dev)
        cached = self._cache.get(key)
        if cached and time.monotonic() - cached[0] < 5.0:
            return cached[1]
        info: dict = {}
        try:
            out = subprocess.run(["/usr/sbin/diskutil", "info", "-plist", str(mount)],
                                 capture_output=True, timeout=15)
            if out.returncode == 0:
                info = plistlib.loads(out.stdout)
        except (OSError, subprocess.SubprocessError, plistlib.InvalidFileException):
            info = {}
        vol = Volume(
            mount_point=mount,
            name=str(info.get("VolumeName") or mount.name),
            uuid=str(info.get("VolumeUUID") or ""),
            fs_type=str(info.get("FilesystemName") or info.get("FilesystemType") or ""),
            removable=bool(info.get("RemovableMedia") or info.get("Removable")
                           or info.get("RemovableMediaOrExternalDevice")),
            read_only=not bool(info.get("WritableVolume", True)),
            protocol=str(info.get("BusProtocol") or ""),
            size=int(info.get("TotalSize") or info.get("Size") or 0),
            free=int(info.get("APFSContainerFree") or info.get("FreeSpace") or 0),
            device=st.st_dev,
        )
        self._cache[key] = (time.monotonic(), vol)
        return vol

    # ---- files ------------------------------------------------------------

    def is_protected(self, path: Path, st: os.stat_result) -> bool:
        # A camera's "protect" is the FAT/exFAT read-only attribute. macOS shows it
        # as the user-immutable flag. Not yet confirmed with a real protected photo.
        if getattr(st, "st_flags", 0) & UF_IMMUTABLE:
            return True
        return False

    def open_write_exclusive(self, path: Path) -> BinaryIO:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
        self._nocache(fd)
        return os.fdopen(fd, "wb", buffering=0)

    def open_verify(self, path: Path) -> BinaryIO:
        # F_NOCACHE: the check reads the bytes back from the drive, not from memory.
        fd = os.open(path, os.O_RDONLY)
        self._nocache(fd)
        return os.fdopen(fd, "rb", buffering=0)

    @staticmethod
    def _nocache(fd: int) -> None:
        try:
            fcntl.fcntl(fd, F_NOCACHE, 1)
        except OSError:
            pass

    def sync_file(self, fileobj: BinaryIO) -> None:
        fileobj.flush()
        fd = fileobj.fileno()
        try:
            fcntl.fcntl(fd, F_FULLFSYNC)   # also empties the drive's own write cache
        except OSError:
            os.fsync(fd)

    def rename_noreplace(self, src: Path, dst: Path) -> None:
        libc = self._load_libc()
        if libc is not None:
            res = libc.renamex_np(os.fsencode(src), os.fsencode(dst), RENAME_EXCL)
            if res == 0:
                return
            err = ctypes.get_errno()
            if err == errno.EEXIST:
                raise FileExistsError(str(dst))
            if err not in (errno.ENOTSUP, errno.EINVAL, errno.ENOSYS):
                raise OSError(err, os.strerror(err), str(dst))
        super().rename_noreplace(src, dst)

    def _load_libc(self):
        if self._libc is None:
            try:
                lib = ctypes.CDLL(ctypes.util.find_library("c") or "libc.dylib", use_errno=True)
                lib.renamex_np.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint]
                lib.renamex_np.restype = ctypes.c_int
                self._libc = lib
            except (OSError, AttributeError):
                self._libc = False
        return self._libc or None

    # ---- desktop niceties ---------------------------------------------------

    def reveal(self, path: Path) -> None:
        subprocess.run(["/usr/bin/open", "-R", str(path)], check=False)
