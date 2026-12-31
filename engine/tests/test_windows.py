"""The Windows adapter, on a real Windows. Skipped everywhere else.

Everything is done on temporary files. The drives of the computer are only asked who
they are; nothing is written on them outside pytest's temporary folder.
"""

import hashlib
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

if sys.platform != "win32":
    pytest.skip("needs Windows", allow_module_level=True)

from muninn.hashing import hash_file  # noqa: E402
from muninn.platform import get_adapter  # noqa: E402
from muninn.platform import windows  # noqa: E402
from muninn.platform.windows import WindowsAdapter  # noqa: E402


@pytest.fixture
def adapter():
    return WindowsAdapter()


# ---- which adapter, and where things live ---------------------------------------------


def test_windows_gets_its_own_adapter():
    assert get_adapter().name == "windows"


def test_the_data_folder_stays_out_of_the_folders_onedrive_syncs(adapter, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", r"C:\Users\someone\AppData\Local")
    assert adapter.default_data_dir() == Path(r"C:\Users\someone\AppData\Local\PTLMuninn")


def test_a_tool_is_found_where_its_installer_puts_it(adapter, monkeypatch, tmp_path):
    monkeypatch.setenv("PATH", "")
    monkeypatch.setenv("ProgramFiles", str(tmp_path / "none"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert adapter.find_tool("exiftool") is None
    tool = tmp_path / "Programs" / "ExifTool" / "exiftool.exe"
    tool.parent.mkdir(parents=True)
    tool.write_bytes(b"")
    assert Path(adapter.find_tool("exiftool")) == tool


# ---- drives ---------------------------------------------------------------------------


def _computer(monkeypatch, drives):
    """A computer with these drives: {root: (type, label, serial, file system, flags)}, or
    None in place of the last four for a card reader with nothing in it."""
    monkeypatch.setattr(windows, "_roots", lambda: list(drives))
    monkeypatch.setattr(windows, "_drive_type", lambda root: drives[root][0])
    monkeypatch.setattr(windows, "_information", lambda root: drives[root][1])
    monkeypatch.setattr(windows, "_bus", lambda root: drives[root][2])
    monkeypatch.setattr(windows, "_usage", lambda root: (1000, 400))
    monkeypatch.setattr(windows, "_device", lambda root: 7)
    monkeypatch.setenv("SystemDrive", "C:")


FIXED, REMOVABLE, REMOTE, CDROM = 3, 2, 4, 5


def test_the_drives_are_listed_with_their_disk_id(adapter, monkeypatch):
    _computer(monkeypatch, {
        "C:\\": (FIXED, ("Windows", 0x11111111, "NTFS", 0), "NVMe"),
        "D:\\": (CDROM, None, ""),
        "E:\\": (REMOVABLE, ("CARD", 0x1A2B3C4D, "exFAT", 0), "Secure Digital"),
        "F:\\": (REMOVABLE, None, "USB"),
        "G:\\": (FIXED, ("WORK", 0x0000BEEF, "NTFS", 0), "USB"),
        "N:\\": (REMOTE, ("nas", 0x22222222, "NTFS", 0), ""),
    })
    card, work = adapter.list_volumes()
    assert (card.name, card.uuid, card.fs_type) == ("CARD", "1A2B-3C4D", "exFAT")
    assert card.mount_point == Path("E:\\") and card.removable and not card.read_only
    assert (card.protocol, card.size, card.free) == ("Secure Digital", 1000, 400)
    # A USB hard drive calls itself fixed. It can still be pulled out.
    assert (work.name, work.uuid, work.removable) == ("WORK", "0000-BEEF", True)


def test_a_drive_without_a_name_or_a_disk_id(adapter, monkeypatch):
    _computer(monkeypatch, {"E:\\": (REMOVABLE, ("", 0, "FAT32", 0), "")})
    (card,) = adapter.list_volumes()
    assert card.name == "Untitled"          # as macOS says it: planner names the card by its camera
    assert card.uuid == ""                  # a zero serial tells no two cards apart


def test_a_read_only_card_says_so(adapter, monkeypatch):
    _computer(monkeypatch, {"E:\\": (REMOVABLE, ("CARD", 1, "exFAT", 0x00080000), "")})
    assert adapter.list_volumes()[0].read_only


def test_a_real_path_is_on_a_real_drive_with_a_disk_id(adapter, tmp_path):
    vol = adapter.volume_for_path(tmp_path / "not" / "made" / "yet")
    assert vol is not None and tmp_path.resolve().is_relative_to(vol.mount_point)
    assert vol.key == adapter.volume_for_path(tmp_path).key
    assert vol.size >= vol.free > 0


def test_a_drive_that_is_not_listed_has_no_disk_id(adapter, monkeypatch):
    # The engine looks for a copy by disk ID among the listed drives. An ID given to a
    # folder of the system drive would make every copy in it look disconnected.
    drives = {"C:\\": (FIXED, ("Windows", 0x11111111, "NTFS", 0), "NVMe"),
              "E:\\": (REMOVABLE, ("CARD", 0x1A2B3C4D, "exFAT", 0), "USB")}
    _computer(monkeypatch, drives)
    monkeypatch.setattr(windows.os.path, "realpath", str)
    monkeypatch.setattr(windows, "_root_of", lambda path: str(path)[:3])
    assert adapter.volume_for_path(Path("C:\\Users\\someone\\Photos")).key == "dev:7"
    listed = {v.key for v in adapter.list_volumes()}
    assert adapter.volume_for_path(Path("E:\\DCIM")).key in listed == {"uuid:1A2B-3C4D"}


def test_a_path_on_a_drive_that_is_not_there_has_no_drive(adapter):
    used = {root[0] for root in windows._roots()}
    letter = next(c for c in "QRSTUVWXYPO" if c not in used)
    assert adapter.volume_for_path(Path(f"{letter}:\\Photos")) is None


# ---- files ----------------------------------------------------------------------------


@pytest.mark.parametrize("size", [0, 1, 4095, 4096, 4097, 1 << 20, (3 << 20) + 5])
def test_the_check_reads_every_byte_around_the_file_cache(adapter, tmp_path, size):
    path = tmp_path / "photo.ARW"
    data = os.urandom(size)
    path.write_bytes(data)
    with adapter.open_verify(path) as f:
        assert isinstance(f, windows.UnbufferedFile)
    assert hash_file(path, opener=adapter.open_verify, chunk=1_000_003) == (
        hashlib.sha256(data).hexdigest(), size)


def test_a_drive_that_refuses_to_go_around_the_cache_is_still_checked(adapter, tmp_path, monkeypatch):
    def refuse(path):
        raise OSError(22, "The parameter is incorrect", str(path), 87)

    path = tmp_path / "photo.ARW"
    path.write_bytes(b"raw")
    monkeypatch.setattr(windows, "UnbufferedFile", refuse)
    with adapter.open_verify(path) as f:
        assert f.read() == b"raw"


def test_checking_a_file_that_is_gone_says_which(adapter, tmp_path):
    with pytest.raises(FileNotFoundError) as err:
        adapter.open_verify(tmp_path / "gone.ARW")
    assert err.value.filename == str(tmp_path / "gone.ARW")


def test_a_photo_locked_in_the_camera_is_seen(adapter, tmp_path):
    path = tmp_path / "locked.ARW"
    path.write_bytes(b"raw")
    assert not adapter.is_protected(path, os.stat(path))
    subprocess.run(["attrib", "+R", str(path)], check=True)
    try:
        assert adapter.is_protected(path, os.stat(path))
    finally:
        path.chmod(0o644)


def test_naming_a_copy_never_replaces_a_file(adapter, tmp_path):
    ours, theirs = tmp_path / ".muninn-1.partial", tmp_path / "photo.ARW"
    ours.write_bytes(b"ours")
    theirs.write_bytes(b"theirs")
    with pytest.raises(FileExistsError):
        adapter.rename_noreplace(ours, theirs)
    assert theirs.read_bytes() == b"theirs" and ours.read_bytes() == b"ours"
    theirs.unlink()
    adapter.rename_noreplace(ours, theirs)
    assert theirs.read_bytes() == b"ours" and not ours.exists()


def test_a_copy_an_antivirus_is_reading_gets_its_name_a_moment_later(adapter, tmp_path):
    src, dst = tmp_path / ".muninn-1.partial", tmp_path / "photo.ARW"
    src.write_bytes(b"ours")
    reader = open(src, "rb")            # opened like most programs do: no renaming meanwhile
    with pytest.raises(PermissionError):
        os.rename(src, dst)
    timer = threading.Timer(0.3, reader.close)
    timer.start()
    try:
        adapter.rename_noreplace(src, dst)
    finally:
        timer.join()
    assert dst.read_bytes() == b"ours"


def test_a_copy_that_stays_open_elsewhere_is_reported_in_the_end(adapter, tmp_path, monkeypatch):
    monkeypatch.setattr(windows, "SHARING_WAIT", 0.2)
    src = tmp_path / ".muninn-1.partial"
    src.write_bytes(b"ours")
    with open(src, "rb"):
        start = time.monotonic()
        with pytest.raises(PermissionError):
            adapter.rename_noreplace(src, tmp_path / "photo.ARW")
        assert time.monotonic() - start < 5


# ---- processes and the desktop --------------------------------------------------------


def test_a_running_process_is_told_from_one_that_ended(adapter):
    child = subprocess.Popen([sys.executable, "-c", "input()"], stdin=subprocess.PIPE)
    assert adapter.pid_alive(child.pid) and adapter.pid_alive(os.getpid())
    child.communicate(b"\n")
    assert not adapter.pid_alive(child.pid)      # even while we still hold its handle
    assert not adapter.pid_alive(0)


def test_a_file_is_shown_in_the_explorer(adapter, monkeypatch):
    ran = []
    monkeypatch.setattr(windows.subprocess, "run", lambda cmd, **kw: ran.append(cmd))
    adapter.reveal(Path(r"E:\Photos Inbox\To Cull"))
    assert ran == [r'explorer.exe /select,"E:\Photos Inbox\To Cull"']
