"""Windows-only desktop preferences. Run with the bundled Python in isolated mode."""

import ctypes
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
import winreg
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
NAME = "PTL Muninn Cards"
ARGS = [str(HERE / "python" / "pythonw.exe"), "-I", "-B", str(HERE / "windows.py"), "watch"]
COMMAND = subprocess.list2cmdline(ARGS)
RELEASES = "https://api.github.com/repos/commandantp/PTL-Muninn/releases"


def enabled():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN) as key:
            return winreg.QueryValueEx(key, NAME)[0] == COMMAND
    except FileNotFoundError:
        return False


def configure(on):
    if on == enabled():
        return on
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN) as key:
        if on:
            if len(COMMAND) > 260:
                raise ValueError("The startup command is too long")
            winreg.SetValueEx(key, NAME, 0, winreg.REG_SZ, COMMAND)
            try:
                subprocess.Popen(ARGS, cwd=HERE)
            except OSError:
                winreg.DeleteValue(key, NAME)
                raise
        else:
            winreg.DeleteValue(key, NAME)
    return enabled()


def drives():
    # A reader can keep its drive letter even when empty.
    kernel = ctypes.windll.kernel32
    mask = kernel.GetLogicalDrives()
    for i in range(26):
        if not mask & (1 << i):
            continue
        root = chr(65 + i) + ":\\"
        if kernel.GetDriveTypeW(root) in (2, 3):
            serial = ctypes.c_uint()
            if kernel.GetVolumeInformationW(root, None, 0, ctypes.byref(serial), None, None, None, 0):
                yield root, serial.value


def card_inserted(previous, current, sources):
    added = {root for root, serial in current - previous}
    return bool(added) and any(str(item.root).upper() in added for item in sources())


def watch():
    from ctypes import wintypes
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateMutexW.restype = wintypes.HANDLE
    mutex = kernel.CreateMutexW(None, False, r"Local\PTLMuninnCards")
    if not mutex or ctypes.get_last_error() == 183:
        return
    kernel.SetErrorMode(1)  # No empty-reader dialog.
    sys.path.insert(0, str(HERE / "engine"))
    os.environ["MUNINN_PROFILES"] = str(HERE / "profiles")
    from muninn.engine import Engine

    def sources():
        engine = Engine(in_memory_ledger=True)
        try:
            return engine.list_sources()
        finally:
            engine.close()

    previous = set()
    while enabled():
        current = set(drives())
        try:
            if card_inserted(previous, current, sources) and enabled():
                subprocess.Popen([str(HERE / "ptl-muninn.exe")], cwd=HERE)
            previous = current
        except (OSError, ValueError):
            pass  # A card may disappear while its folders are being read.
        time.sleep(2)


def newer_windows_release(releases, installed):
    def version(text):
        return tuple(map(int, text.lstrip("v").split(".")))

    candidates = []
    for release in releases:
        tag = release["tag_name"]
        if release["draft"] or release["prerelease"] or not re.fullmatch(r"v?\d+\.\d+\.\d+", tag):
            continue
        if version(tag) > version(installed) and any(
                a["name"].lower().endswith("x64-setup.exe") for a in release["assets"]):
            candidates.append(tag)
    return max(candidates, key=version, default="")


def updates(installed):
    request = urllib.request.Request(RELEASES, headers={"User-Agent": "PTL-Muninn-Windows"})
    with urllib.request.urlopen(request, timeout=12) as response:
        return newer_windows_release(json.load(response), installed)


if __name__ == "__main__":
    action = sys.argv[1]
    if action == "watch":
        watch()
    elif action == "updates":
        print(json.dumps(updates(sys.argv[2])))
    elif action == "status":
        print(json.dumps(enabled()))
    elif action in ("enable", "disable"):
        print(json.dumps(configure(action == "enable")))
