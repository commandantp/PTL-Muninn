"""The Linux adapter: which drives it sees, and how it writes and reads.

What the system says is played by files in a temporary folder, so most of this runs
anywhere. The few tests that ask Linux itself are skipped elsewhere.
"""

from __future__ import annotations

import os
import sys

import pytest

if sys.platform == "win32":
    pytest.skip("the Linux adapter needs a POSIX system", allow_module_level=True)

from muninn.platform import linux
from muninn.platform.linux import DirectFile, LinuxAdapter, is_drive, parse_mounts

on_linux = pytest.mark.skipif(sys.platform != "linux", reason="asks Linux itself")


def line(point, source="/dev/sdb1", fs="exfat", device="8:17", options="rw,nosuid", root="/"):
    return f"99 28 {device} {root} {point} {options} shared:5 - {fs} {source} rw\n"


@pytest.fixture
def machine(tmp_path, monkeypatch):
    """A computer with one USB card, written as Linux writes it."""
    # The card of the test is in the temporary folder, where no drive is looked for.
    monkeypatch.setattr(linux, "SYSTEM_TREES", tuple(t for t in linux.SYSTEM_TREES if t not in ("/tmp", "/var")))
    card = tmp_path / "media" / "EOS DIGITAL"
    card.mkdir(parents=True)
    dev = tmp_path / "dev"
    (dev / "disk" / "by-uuid").mkdir(parents=True)
    (dev / "disk" / "by-label").mkdir()
    disk = tmp_path / "sys" / "devices" / "pci0" / "usb3" / "3-1" / "block" / "sdb"
    (disk / "sdb1").mkdir(parents=True)
    (disk / "removable").write_text("0\n")
    (disk / "sdb1" / "partition").write_text("1\n")
    (tmp_path / "sys" / "block").mkdir()
    (tmp_path / "sys" / "block" / "8:17").symlink_to(disk / "sdb1")

    adapter = LinuxAdapter()
    adapter.mountinfo = tmp_path / "mountinfo"
    adapter.disks = dev / "disk"
    adapter.sys_block = tmp_path / "sys" / "block"
    adapter.card = card
    adapter.mountinfo.write_text(line(str(card).replace(" ", "\\040")))
    return adapter


def name_card(adapter, monkeypatch, uuid="", label=""):
    """Give the card of the fixture its links in /dev/disk."""
    target = adapter.disks.parent / "sdb1"
    target.touch()
    real = os.path.realpath
    monkeypatch.setattr(linux.os.path, "realpath",
                        lambda p: str(target) if str(p) == "/dev/sdb1" else real(p))
    for kind, name in (("by-uuid", uuid), ("by-label", label)):
        if name:
            (adapter.disks / kind / name).symlink_to(target)


def test_a_card_is_described(machine, monkeypatch):
    name_card(machine, monkeypatch, uuid="6464-3530", label="EOS\\x20DIGITAL")
    [vol] = machine.list_volumes()
    assert (vol.mount_point, vol.name, vol.uuid) == (machine.card, "EOS DIGITAL", "6464-3530")
    assert (vol.fs_type, vol.protocol, vol.removable, vol.read_only) == ("exFAT", "USB", True, False)
    assert vol.size > 0


def test_a_serial_number_of_zeros_is_no_disk_id(machine, monkeypatch):
    name_card(machine, monkeypatch, uuid="0000-0000")
    assert machine.list_volumes()[0].uuid == ""


def test_a_card_mounted_read_only_says_so(machine):
    machine.mountinfo.write_text(line(str(machine.card).replace(" ", "\\040"), options="ro,nosuid"))
    assert machine.list_volumes()[0].read_only


def test_a_drive_mounted_twice_is_listed_once(machine):
    machine.mountinfo.write_text(machine.mountinfo.read_text() * 2)
    assert len(machine.list_volumes()) == 1


def test_a_drive_just_pulled_out_is_not_listed(machine):
    machine.card.rmdir()
    assert machine.list_volumes() == []


@pytest.mark.parametrize("point, source, fs, listed", [
    ("/run/media/me/CARD", "/dev/sdb1", "exfat", True),
    ("/media/me/CARD", "/dev/mmcblk0p1", "vfat", True),
    ("/mnt/photos", "/dev/sda2", "ext4", True),
    ("/home/me/Photos", "/dev/sdc1", "ext4", True),
    ("/", "/dev/nvme0n1p2", "ext4", False),
    ("/home", "/dev/nvme0n1p3", "btrfs", False),
    ("/boot/efi", "/dev/nvme0n1p1", "vfat", False),
    ("/run/user/1000/doc", "/dev/fuse", "fuse", False),
    ("/snap/core/1", "/dev/loop3", "squashfs", False),
    ("/mnt/nas", "nas:/photos", "nfs4", False),
    ("/media/me/disc", "/dev/sr0", "iso9660", False),
])
def test_which_mounts_are_drives(point, source, fs, listed):
    [mount] = parse_mounts(line(point, source, fs))
    assert is_drive(mount) is listed


def test_a_line_that_cannot_be_read_is_left_out():
    assert parse_mounts("nonsense\n\n36 35 98:0\n" + line("/mnt/a"))[0].point == "/mnt/a"


@pytest.mark.parametrize("size", [0, 1, 511, 512, 4096, linux.BLOCK - 1, linux.BLOCK,
                                  linux.BLOCK + 1, 2 * linux.BLOCK + 777])
def test_a_file_is_read_back_whole(tmp_path, size):
    data = os.urandom(size)
    path = tmp_path / "x.bin"
    path.write_bytes(data)
    out = bytearray()
    with DirectFile(path) as f:
        while chunk := f.read(100_003):
            out += chunk
    assert bytes(out) == data


def test_a_file_that_is_not_there(tmp_path):
    with pytest.raises(FileNotFoundError):
        LinuxAdapter().open_verify(tmp_path / "no")


def test_a_rename_never_replaces(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    a.write_text("new")
    b.write_text("old")
    with pytest.raises(FileExistsError):
        LinuxAdapter().rename_noreplace(a, b)
    assert (a.read_text(), b.read_text()) == ("new", "old")
    LinuxAdapter().rename_noreplace(a, tmp_path / "c")
    assert (tmp_path / "c").read_text() == "new" and not a.exists()


def test_the_data_folder(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    assert LinuxAdapter().default_data_dir() == tmp_path / "PTLMuninn"
    monkeypatch.setenv("XDG_DATA_HOME", "relative")
    assert LinuxAdapter().default_data_dir().parts[-3:] == (".local", "share", "PTLMuninn")


@on_linux
def test_the_computer_itself_can_be_read():
    for vol in LinuxAdapter().list_volumes():
        assert vol.mount_point.is_absolute() and vol.name
