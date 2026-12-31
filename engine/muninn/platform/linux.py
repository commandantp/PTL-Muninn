"""Linux adapter. Every Linux-only call and every Linux path of the engine lives here.

Only the standard library is used. What is mounted comes from ``/proc``, and what a drive
is from ``/dev/disk`` and ``/sys``: no program to install, no administrator.
"""

from __future__ import annotations

import ctypes
import errno
import fcntl
import io
import mmap
import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from .base import PlatformAdapter, Volume

O_DIRECT = getattr(os, "O_DIRECT", 0)
BLOCK = 1 << 20         # a multiple of any sector size, as reading around the cache requires
AT_FDCWD = -100
RENAME_NOREPLACE = 1
# What a file system says when it does not know how to do it, and not that it went wrong.
UNSUPPORTED = {errno.EINVAL, errno.ENOSYS, errno.EOPNOTSUPP, errno.ENOTTY}

# Mount points that belong to the system. Drives are met under /media, /run/media and /mnt,
# or wherever /etc/fstab puts them.
SYSTEM_EXACT = {"/", "/home"}
SYSTEM_TREES = ("/boot", "/efi", "/usr", "/var", "/snap", "/nix", "/etc", "/proc", "/sys", "/dev",
                "/run", "/tmp", "/root", "/opt", "/srv", "/ostree", "/sysroot")
NOT_SYSTEM = ("/run/media",)
NOT_DRIVES = {"squashfs", "iso9660", "udf", "swap"}
FS_NAMES = {"vfat": "FAT", "msdos": "FAT", "exfat": "exFAT", "fuseblk": "NTFS", "ntfs3": "NTFS"}


@dataclass(frozen=True)
class Mount:
    device: str         # "8:17"
    root: str           # the folder of the drive that is mounted: "/" for the whole of it
    point: str
    options: frozenset
    fs_type: str
    source: str         # "/dev/sdb1"


def _octal(text: str) -> str:
    """/proc writes a space of a name as \\040."""
    raw = re.sub(rb"\\([0-7]{3})", lambda m: bytes([int(m[1], 8)]), os.fsencode(text))
    return os.fsdecode(raw)


def _hexed(text: str) -> str:
    """/dev/disk writes a space of a name as \\x20."""
    raw = re.sub(rb"\\x([0-9a-fA-F]{2})", lambda m: bytes([int(m[1], 16)]), os.fsencode(text))
    return raw.decode("utf-8", "replace")


def parse_mounts(text: str) -> list[Mount]:
    """The lines of ``/proc/self/mountinfo`` (see ``man 5 proc``)."""
    out = []
    for line in text.splitlines():
        left, dash, right = line.partition(" - ")
        a, b = left.split(" "), right.split(" ")
        if not dash or len(a) < 6 or len(b) < 2:
            continue
        out.append(Mount(device=a[2], root=_octal(a[3]), point=_octal(a[4]),
                         options=frozenset(a[5].split(",")), fs_type=b[0], source=_octal(b[1])))
    return out


def _inside(path: str, tree: str) -> bool:
    return path == tree or path.startswith(tree + "/")


def is_drive(mount: Mount) -> bool:
    """A drive a person plugs in or works on, as opposed to a part of the system."""
    if not mount.source.startswith("/dev/") or mount.source.startswith("/dev/loop"):
        return False
    if mount.fs_type in NOT_DRIVES:
        return False
    if any(_inside(mount.point, tree) for tree in NOT_SYSTEM):
        return True
    return mount.point not in SYSTEM_EXACT and not any(_inside(mount.point, t) for t in SYSTEM_TREES)


class DirectFile(io.RawIOBase):
    """A file read from the drive itself, not from what Linux kept in memory of it.

    Linux then only reads whole sectors into aligned memory, so the file is read by blocks
    into a page of our own and handed out from there. From start to end only.
    """

    def __init__(self, path: Path):
        super().__init__()
        self._fd = -1
        self._start = self._end = 0
        self._at_end = False
        try:
            self._fd = os.open(path, os.O_RDONLY | O_DIRECT)
        except OSError as exc:
            if exc.errno not in UNSUPPORTED:
                raise
            self._fd = os.open(path, os.O_RDONLY)
            self._forget()
        self._block = mmap.mmap(-1, BLOCK)      # memory from mmap starts on a page

    def readable(self) -> bool:
        return True

    def _forget(self) -> None:
        """The next best thing: ask Linux to drop what it holds. The file was synced before."""
        advise = getattr(os, "posix_fadvise", None)
        if advise is not None:
            try:
                advise(self._fd, 0, 0, os.POSIX_FADV_DONTNEED)
            except OSError:
                pass

    def _fill(self) -> None:
        try:
            got = os.readv(self._fd, [self._block])
        except OSError as exc:
            # Some file systems open the file that way and refuse to read it.
            flags = fcntl.fcntl(self._fd, fcntl.F_GETFL)
            if exc.errno not in UNSUPPORTED or not flags & O_DIRECT:
                raise
            fcntl.fcntl(self._fd, fcntl.F_SETFL, flags & ~O_DIRECT)
            self._forget()
            got = os.readv(self._fd, [self._block])
        self._start, self._end = 0, got
        self._at_end = got == 0
        if 0 < got < BLOCK and got % 512:       # only the end of a file is not a whole sector
            self._at_end = True

    def readinto(self, buffer) -> int:
        if self._start == self._end and not self._at_end:
            self._fill()
        out = memoryview(buffer).cast("B")
        n = min(len(out), self._end - self._start)
        out[:n] = self._block[self._start:self._start + n]
        self._start += n
        return n

    def close(self) -> None:
        if not self.closed and self._fd >= 0:
            os.close(self._fd)
            self._fd = -1
            if hasattr(self, "_block"):
                self._block.close()
        super().close()


class LinuxAdapter(PlatformAdapter):
    name = "linux"

    # Where the system says it. The tests put a folder of their own here.
    mountinfo = Path("/proc/self/mountinfo")
    disks = Path("/dev/disk")
    sys_block = Path("/sys/dev/block")

    # ---- places -----------------------------------------------------------

    def default_data_dir(self) -> Path:
        base = os.environ.get("XDG_DATA_HOME", "")
        # The rule of the XDG folders: a path that is not absolute is ignored.
        root = Path(base) if base.startswith("/") else Path.home() / ".local" / "share"
        return root / "PTLMuninn"

    # ---- drives -----------------------------------------------------------

    def list_volumes(self) -> list[Volume]:
        """The mounted drives, but for the system's own and network drives.

        A drive mounted at two places is listed once, where it was mounted first. A network
        drive can still be chosen by its path.
        """
        try:
            text = os.fsdecode(self.mountinfo.read_bytes())
        except OSError:
            text = ""
        volumes: list[Volume] = []
        seen: set[tuple[str, str]] = set()
        for mount in parse_mounts(text):
            if not is_drive(mount) or (mount.source, mount.root) in seen:
                continue
            vol = self._describe(mount)
            if vol is not None:
                seen.add((mount.source, mount.root))
                volumes.append(vol)
        return volumes + super().list_volumes()

    def _describe(self, mount: Mount) -> Volume | None:
        point = Path(mount.point)
        try:
            device = os.stat(point).st_dev
        except PermissionError:
            device = 0
        except OSError:
            return None                 # just pulled out: the line is still there for a moment
        size = free = 0
        try:
            usage = shutil.disk_usage(point)
            size, free = usage.total, usage.free
        except OSError:
            pass
        uuid = self._named("by-uuid", mount.source)
        label = _hexed(self._named("by-label", mount.source))
        protocol, removable = self._connection(mount.device)
        return Volume(
            mount_point=point,
            # With no label, the desktop calls the folder by the disk ID: no name for a person.
            name=label or (point.name if point.name.lower() != uuid.lower() else "Untitled"),
            # Some cameras write no serial number: zeros then name no card in particular.
            uuid=uuid if uuid.strip("0-") else "",
            fs_type=FS_NAMES.get(mount.fs_type, mount.fs_type),
            removable=removable,
            read_only="ro" in mount.options,
            protocol=protocol,
            size=size,
            free=free,
            device=device,
        )

    def _named(self, kind: str, source: str) -> str:
        """The name of a drive among the links of /dev/disk/by-uuid or by-label, or ""."""
        real = os.path.realpath(source)
        folder = self.disks / kind
        try:
            names = sorted(os.listdir(folder))
        except OSError:
            return ""
        for name in names:
            if os.path.realpath(folder / name) == real:
                return name
        return ""

    def _connection(self, device: str) -> tuple[str, bool]:
        """How the drive is connected, in the words macOS uses, and whether it can be pulled out."""
        real = Path(os.path.realpath(self.sys_block / device))
        disk = real.parent if (real / "partition").exists() else real
        path = str(disk)
        try:
            removable = (disk / "removable").read_text().strip() == "1"
        except OSError:
            removable = False
        if re.search(r"/usb\d+/", path):
            return "USB", True
        if disk.name.startswith("mmcblk"):
            # A card in the computer's own slot, or memory soldered in: only the first comes out.
            try:
                kind = (disk / "device" / "type").read_text().strip()
            except OSError:
                kind = ""
            return ("Secure Digital", True) if kind == "SD" else ("MMC", removable)
        if disk.name.startswith("nvme"):
            return "NVMe", removable
        return ("SATA", removable) if "/ata" in path else ("", removable)

    # ---- files ------------------------------------------------------------

    def open_verify(self, path: Path) -> BinaryIO:
        return DirectFile(path)                                     # type: ignore[return-value]

    def rename_noreplace(self, src: Path, dst: Path) -> None:
        rename = _renameat2()
        if rename is not None:
            if rename(AT_FDCWD, os.fsencode(src), AT_FDCWD, os.fsencode(dst), RENAME_NOREPLACE) == 0:
                return
            err = ctypes.get_errno()
            if err == errno.EEXIST:
                raise FileExistsError(errno.EEXIST, os.strerror(errno.EEXIST), str(dst))
            if err not in UNSUPPORTED:
                raise OSError(err, os.strerror(err), str(dst))
        super().rename_noreplace(src, dst)

    # ---- desktop niceties ---------------------------------------------------

    def reveal(self, path: Path) -> None:
        """Show the file in its folder; open the folder when the file manager cannot."""
        uri = Path(os.path.abspath(path)).as_uri()
        asked = ["gdbus", "call", "--session", "--dest", "org.freedesktop.FileManager1",
                 "--object-path", "/org/freedesktop/FileManager1",
                 "--method", "org.freedesktop.FileManager1.ShowItems",
                 "['" + uri.replace("'", "%27") + "']", ""]
        for command in (asked, ["xdg-open", str(Path(path).parent)]):
            try:
                if subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                  stderr=subprocess.DEVNULL, timeout=15).returncode == 0:
                    return
            except (OSError, subprocess.SubprocessError):
                continue


def _renameat2():
    """renameat2 of the C library, or None where there is none (glibc before 2.28)."""
    global _RENAME
    if _RENAME is None:
        try:
            function = ctypes.CDLL(None, use_errno=True).renameat2
            function.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p,
                                 ctypes.c_uint]
            function.restype = ctypes.c_int
            _RENAME = function
        except (OSError, AttributeError):
            _RENAME = False
    return _RENAME or None


_RENAME = None
