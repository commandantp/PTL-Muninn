"""Windows adapter. Every Windows-only call and every Windows path of the engine lives here.

Only the standard library is used: Windows is asked directly, through ``ctypes``.
"""

from __future__ import annotations

import ctypes
import io
import mmap
import os
import shutil
import subprocess
import time
from ctypes import wintypes
from pathlib import Path
from typing import BinaryIO

from .base import PlatformAdapter, Volume

DRIVE_REMOVABLE, DRIVE_FIXED = 2, 3
FILE_READ_ONLY_VOLUME = 0x00080000
SEM_FAILCRITICALERRORS = 0x0001

GENERIC_READ = 0x80000000
FILE_SHARE_ALL = 0x7                    # others may read, write, rename and delete
OPEN_EXISTING = 3
FILE_FLAG_NO_BUFFERING = 0x20000000
FILE_FLAG_SEQUENTIAL_SCAN = 0x08000000
INVALID_HANDLE = ctypes.c_void_p(-1).value

MOVEFILE_WRITE_THROUGH = 0x8
IOCTL_STORAGE_QUERY_PROPERTY = 0x002D1400
PROCESS_QUERY_LIMITED_INFORMATION, SYNCHRONIZE = 0x1000, 0x00100000
WAIT_TIMEOUT = 0x102

ERROR_ACCESS_DENIED = 5
ERROR_SHARING_VIOLATION = 32
ERROR_HANDLE_EOF = 38
ERROR_INVALID_PARAMETER = 87

# STORAGE_BUS_TYPE, for the buses a card or a drive is met on, in the words macOS uses.
BUSES = {3: "ATA", 4: "FireWire", 7: "USB", 11: "SATA", 12: "Secure Digital", 13: "MMC", 17: "NVMe"}
PULLED_OUT = {"FireWire", "USB", "Secure Digital", "MMC"}

SHARING_WAIT = 5.0      # seconds an antivirus or an indexer is given to let go of a new file
BLOCK = 1 << 20         # a multiple of any sector size, as reading around the cache requires

_k32 = ctypes.WinDLL("kernel32", use_last_error=True)


def _declare(name: str, result, *arguments):
    function = getattr(_k32, name)
    function.restype, function.argtypes = result, arguments
    return function


_LPDWORD = ctypes.POINTER(wintypes.DWORD)
_GetLogicalDrives = _declare("GetLogicalDrives", wintypes.DWORD)
_GetDriveType = _declare("GetDriveTypeW", wintypes.UINT, wintypes.LPCWSTR)
_GetVolumeInformation = _declare(
    "GetVolumeInformationW", wintypes.BOOL, wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD,
    _LPDWORD, _LPDWORD, _LPDWORD, wintypes.LPWSTR, wintypes.DWORD)
_GetVolumePathName = _declare(
    "GetVolumePathNameW", wintypes.BOOL, wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD)
_SetThreadErrorMode = _declare("SetThreadErrorMode", wintypes.BOOL, wintypes.DWORD, _LPDWORD)
_CreateFile = _declare(
    "CreateFileW", wintypes.HANDLE, wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
    wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE)
_ReadFile = _declare("ReadFile", wintypes.BOOL, wintypes.HANDLE, wintypes.LPVOID, wintypes.DWORD,
                     _LPDWORD, wintypes.LPVOID)
_DeviceIoControl = _declare(
    "DeviceIoControl", wintypes.BOOL, wintypes.HANDLE, wintypes.DWORD, wintypes.LPVOID,
    wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD, _LPDWORD, wintypes.LPVOID)
_MoveFileEx = _declare("MoveFileExW", wintypes.BOOL, wintypes.LPCWSTR, wintypes.LPCWSTR,
                       wintypes.DWORD)
_OpenProcess = _declare("OpenProcess", wintypes.HANDLE, wintypes.DWORD, wintypes.BOOL,
                        wintypes.DWORD)
_WaitForSingleObject = _declare("WaitForSingleObject", wintypes.DWORD, wintypes.HANDLE,
                                wintypes.DWORD)
_CloseHandle = _declare("CloseHandle", wintypes.BOOL, wintypes.HANDLE)


def _error(path: object = None) -> OSError:
    """The last thing Windows refused, as the OSError Python would have raised."""
    code = ctypes.get_last_error()
    return OSError(None, ctypes.FormatError(code).strip(), None if path is None else str(path), code)


# ---- asking about drives ----------------------------------------------------------------


def _roots() -> list[str]:
    mask = _GetLogicalDrives()
    return [f"{chr(65 + n)}:\\" for n in range(26) if mask >> n & 1]


def _root_of(path: str) -> str | None:
    """The top folder of the drive a path sits on ("E:\\"), the path being there or not."""
    root = ctypes.create_unicode_buffer(32768)
    return root.value if _GetVolumePathName(path, root, len(root)) else None


def _drive_type(root: str) -> int:
    return _GetDriveType(root)


def _information(root: str) -> tuple[str, int, str, int] | None:
    """(label, serial number, file system, flags), or None when nothing is in the drive."""
    label, fs = ctypes.create_unicode_buffer(261), ctypes.create_unicode_buffer(261)
    serial, longest, flags, before = (wintypes.DWORD() for _ in range(4))
    # An empty card reader must answer "nothing here", not open a window that says so.
    _SetThreadErrorMode(SEM_FAILCRITICALERRORS, ctypes.byref(before))
    try:
        if not _GetVolumeInformation(root, label, len(label), ctypes.byref(serial),
                                     ctypes.byref(longest), ctypes.byref(flags), fs, len(fs)):
            return None
    finally:
        _SetThreadErrorMode(before.value, None)
    return label.value, serial.value, fs.value, flags.value


def _bus(root: str) -> str:
    """How the drive is connected ("USB", "Secure Digital", ...), or "" when unknown."""
    if root[1:] != ":\\":
        return ""
    # No access is asked for, only the question: that needs no administrator.
    handle = _CreateFile(f"\\\\.\\{root[:2]}", 0, FILE_SHARE_ALL, None, OPEN_EXISTING, 0, None)
    if handle == INVALID_HANDLE:
        return ""
    try:
        query = ctypes.create_string_buffer(12)     # StorageDeviceProperty, standard query
        answer = ctypes.create_string_buffer(1024)  # STORAGE_DEVICE_DESCRIPTOR
        size = wintypes.DWORD()
        if not _DeviceIoControl(handle, IOCTL_STORAGE_QUERY_PROPERTY, query, len(query),
                                answer, len(answer), ctypes.byref(size), None) or size.value < 32:
            return ""
        return BUSES.get(int.from_bytes(answer.raw[28:32], "little"), "")
    finally:
        _CloseHandle(handle)


def _usage(root: str) -> tuple[int, int]:
    try:
        usage = shutil.disk_usage(root)
    except OSError:
        return 0, 0
    return usage.total, usage.free


def _device(root: str) -> int:
    try:
        return os.stat(root).st_dev
    except OSError:
        return 0


# ---- reading around the file cache --------------------------------------------------------


class UnbufferedFile(io.RawIOBase):
    """A file read from the drive itself, not from what Windows kept in memory of it.

    Windows then only reads whole sectors into aligned memory, so the file is read by
    blocks into a page of our own and handed out from there. From start to end only.
    """

    def __init__(self, path: Path):
        super().__init__()
        self._path = path
        self._start = self._end = 0         # what is left to hand out of the block
        self._at_end = False
        self._handle = _CreateFile(str(path), GENERIC_READ, FILE_SHARE_ALL, None, OPEN_EXISTING,
                                   FILE_FLAG_NO_BUFFERING | FILE_FLAG_SEQUENTIAL_SCAN, None)
        if self._handle == INVALID_HANDLE:
            raise _error(path)
        self._block = mmap.mmap(-1, BLOCK)  # memory from mmap starts on a page

    def readable(self) -> bool:
        return True

    def _fill(self) -> None:
        got = wintypes.DWORD()
        memory = (ctypes.c_char * BLOCK).from_buffer(self._block)
        try:
            if not _ReadFile(self._handle, memory, BLOCK, ctypes.byref(got), None):
                if ctypes.get_last_error() != ERROR_HANDLE_EOF:
                    raise _error(self._path)
        finally:
            del memory                      # or the block could not be closed
        self._start, self._end = 0, got.value
        self._at_end = got.value < BLOCK    # only the end of the file cuts a block short

    def readinto(self, buffer) -> int:
        if self._start == self._end and not self._at_end:
            self._fill()
        out = memoryview(buffer).cast("B")
        n = min(len(out), self._end - self._start)
        out[:n] = self._block[self._start:self._start + n]
        self._start += n
        return n

    def close(self) -> None:
        if not self.closed and getattr(self, "_handle", INVALID_HANDLE) != INVALID_HANDLE:
            _CloseHandle(self._handle)
            self._handle = INVALID_HANDLE
            self._block.close()
        super().close()


class WindowsAdapter(PlatformAdapter):
    name = "windows"

    # ---- places -----------------------------------------------------------

    def default_data_dir(self) -> Path:
        # Not in Pictures, as on the Mac: OneDrive often syncs that folder, and a
        # ledger that is copied and locked while it is written can be damaged.
        base = os.environ.get("LOCALAPPDATA")
        return (Path(base) if base else Path.home() / "AppData" / "Local") / "PTLMuninn"

    def find_tool(self, name: str) -> str | None:
        found = super().find_tool(name)
        if found:
            return found
        # ExifTool's installer uses one of these. It adds itself to the PATH, but a
        # program that was already open does not see it.
        for variable, folder in (("LOCALAPPDATA", "Programs"), ("ProgramFiles", "")):
            base = os.environ.get(variable)
            candidate = Path(base, folder, name, f"{name}.exe") if base else None
            if candidate is not None and candidate.is_file():
                return str(candidate)
        return None

    # ---- drives -----------------------------------------------------------

    def list_volumes(self) -> list[Volume]:
        """The drives with a letter, but for the system's own, CD drives and network drives.

        A network drive that is away can take many seconds to say so. It can still be
        chosen by its path.
        """
        volumes = [self._describe(root) for root in _roots() if self._listed(root)]
        return [v for v in volumes if v is not None] + super().list_volumes()

    @staticmethod
    def _listed(root: str) -> bool:
        system = os.environ.get("SystemDrive", "C:").upper()
        return (root[1:] == ":\\" and root[:2].upper() != system
                and _drive_type(root) in (DRIVE_REMOVABLE, DRIVE_FIXED))

    def _describe(self, root: str) -> Volume | None:
        info = _information(root)
        if info is None:
            return None
        label, serial, fs_type, flags = info
        bus = _bus(root)
        size, free = _usage(root)
        return Volume(
            mount_point=Path(root),
            name=label or "Untitled",
            # The serial number written in the drive when it is formatted. Not the volume's
            # GUID: with a card reader that one can belong to the slot, and stay the same
            # when another card goes in. Only for a listed drive: the engine looks for a disk ID
            # among those, and goes by the path for the others.
            uuid=(f"{serial >> 16:04X}-{serial & 0xFFFF:04X}"
                  if serial and self._listed(root) else ""),
            fs_type=fs_type,
            removable=_drive_type(root) == DRIVE_REMOVABLE or bus in PULLED_OUT,
            read_only=bool(flags & FILE_READ_ONLY_VOLUME),
            protocol=bus,
            size=size,
            free=free,
            device=_device(root),
        )

    def volume_for_path(self, path: Path) -> Volume | None:
        """The drive a path sits on, the system's own included. None when it is not there."""
        if self._extra_roots:
            return super().volume_for_path(path)
        root = _root_of(os.path.realpath(path))
        return self._describe(root) if root else None

    # ---- files ------------------------------------------------------------

    def open_verify(self, path: Path) -> BinaryIO:
        try:
            return UnbufferedFile(path)                             # type: ignore[return-value]
        except OSError as exc:
            if exc.winerror != ERROR_INVALID_PARAMETER:
                raise
            return super().open_verify(path)    # some network drives cannot go around the cache

    def rename_noreplace(self, src: Path, dst: Path) -> None:
        # One step on every file system, exFAT included, and it returns once it is on the drive.
        give_up = time.monotonic() + SHARING_WAIT
        while not _MoveFileEx(str(src), str(dst), MOVEFILE_WRITE_THROUGH):
            exc = _error(dst)
            if exc.winerror != ERROR_SHARING_VIOLATION or time.monotonic() > give_up:
                raise exc
            time.sleep(0.05)

    # ---- processes ----------------------------------------------------------

    def pid_alive(self, pid: int) -> bool:
        if pid <= 0:
            return False
        handle = _OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION | SYNCHRONIZE, False, pid)
        if not handle:
            return ctypes.get_last_error() == ERROR_ACCESS_DENIED   # there, but not ours to look at
        try:
            # A process that ended keeps its number while someone holds on to it.
            return _WaitForSingleObject(handle, 0) == WAIT_TIMEOUT
        finally:
            _CloseHandle(handle)

    # ---- desktop niceties ---------------------------------------------------

    def reveal(self, path: Path) -> None:
        # One string: Explorer wants the quotes after the comma, not around the whole word.
        subprocess.run(f'explorer.exe /select,"{path}"', check=False)
