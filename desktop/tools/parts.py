#!/usr/bin/env python3
"""Gather what goes inside the app: the engine, a Python, ExifTool, the profiles.

    python3 desktop/tools/parts.py [windows | linux]

Fills desktop/src-tauri/parts/, which the installers carry. Every download is pinned and
checked against its SHA-256 before it is opened. To move to a newer version, change the
version and the SHA-256 together, from the projects' own published checksums:
  Python:   https://github.com/astral-sh/python-build-standalone/releases (SHA256SUMS)
  ExifTool: https://exiftool.org/checksums.txt
"""

import hashlib
import io
import shutil
import sys
import tarfile
import urllib.request
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
REPOSITORY = HERE.parent
PARTS = HERE / "src-tauri" / "parts"
CACHE = HERE / "src-tauri" / "target" / "downloads"

PYTHON = "https://github.com/astral-sh/python-build-standalone/releases/download/20261208/cpython-3.14.11%2B20261208-{}-install_only_stripped.tar.gz"
EXIFTOOL = "https://sourceforge.net/projects/exiftool/files/{}/download"
EXIFTOOL_VERSION = "13.71"
DOWNLOADS = {
    "windows": ((PYTHON.format("x86_64-pc-windows-msvc"),
                 "aade01f9a22fdc7a96afed11132b89334676f0e5ce4f57554b3d4bff6080e6a2"),
                (EXIFTOOL.format(f"exiftool-{EXIFTOOL_VERSION}_64.zip"),
                 "5f3fbd6803f8e5850aa7c998e3d482b7c3cd6bd2729d642cfa3d7fd85953bd09")),
    "linux": ((PYTHON.format("x86_64-unknown-linux-gnu"),
               "93d340a59969c47302e6f8e2a4fd8014d01f83996062dc3c3881a6f57ed86d3e"),
              (EXIFTOOL.format(f"Image-ExifTool-{EXIFTOOL_VERSION}.tar.gz"),
               "1311af6c025f3bb998a73c874a29df5684e99b2aa2f6c6cac975fa5d287bff85")),
}
# Not used by the engine: windows, installers, demos, headers.
LEFT_OUT = {"tkinter", "idlelib", "turtledemo", "ensurepip", "lib2to3", "pydoc_data", "test", "tests",
            "site-packages", "__pycache__", "include", "libs", "share", "tcl", "Scripts", "pkgconfig"}
LEFT_OUT_STARTS = ("tcl8", "tcl9", "tk8", "tk9", "itcl", "thread2", "thread3", "tdbc", "libtcl", "libtk", "_tkinter")


def fetch(address: str, sha256: str) -> bytes:
    kept = CACHE / sha256
    if kept.is_file():
        data = kept.read_bytes()
    else:
        print("Downloading", address)
        ask = urllib.request.Request(address, headers={"User-Agent": "curl/8"})
        with urllib.request.urlopen(ask, timeout=120) as answer:
            data = answer.read()
    got = hashlib.sha256(data).hexdigest()
    if got != sha256:
        raise SystemExit(f"{address}\n  is not the expected file: {got}")
    CACHE.mkdir(parents=True, exist_ok=True)
    kept.write_bytes(data)
    return data


def skip(folder: str, names: list) -> set:
    return {n for n in names if n in LEFT_OUT or n.lower().startswith(LEFT_OUT_STARTS)}


def main() -> None:
    system = sys.argv[1] if len(sys.argv) > 1 else {"win32": "windows", "linux": "linux"}.get(sys.platform, "")
    if system not in DOWNLOADS:
        raise SystemExit(__doc__)
    python, exiftool = (fetch(*one) for one in DOWNLOADS[system])
    shutil.rmtree(PARTS, ignore_errors=True)
    raw = PARTS / "raw"
    raw.mkdir(parents=True)

    with tarfile.open(fileobj=io.BytesIO(python)) as tar:
        tar.extractall(raw, filter="data")
    if system == "windows":
        shutil.copytree(raw / "python", PARTS / "python", ignore=skip)
        with zipfile.ZipFile(io.BytesIO(exiftool)) as z:
            z.extractall(raw / "exiftool")
        [folder] = (raw / "exiftool").iterdir()
        folder.rename(PARTS / "exiftool")
        # With "(-k)" in its name it waits for a key at the end.
        (PARTS / "exiftool" / "exiftool(-k).exe").rename(PARTS / "exiftool" / "exiftool.exe")
    else:
        shutil.copytree(raw / "python" / "lib", PARTS / "python" / "lib", ignore=skip)
        (PARTS / "python" / "bin").mkdir()
        shutil.copy2((raw / "python" / "bin" / "python3").resolve(), PARTS / "python" / "bin" / "python3")
        with tarfile.open(fileobj=io.BytesIO(exiftool)) as tar:
            tar.extractall(raw, filter="data")
        source = raw / f"Image-ExifTool-{EXIFTOOL_VERSION}"
        (PARTS / "exiftool").mkdir()
        for name in ("exiftool", "README"):
            shutil.copy2(source / name, PARTS / "exiftool" / name)
        shutil.copytree(source / "lib", PARTS / "exiftool" / "lib")
    shutil.rmtree(raw)

    shutil.copytree(REPOSITORY / "engine" / "muninn", PARTS / "engine" / "muninn", ignore=skip)
    shutil.copytree(REPOSITORY / "profiles", PARTS / "profiles")
    size = sum(p.stat().st_size for p in PARTS.rglob("*") if p.is_file())
    print(f"{PARTS}: {size / 1e6:.0f} MB for {system}")


if __name__ == "__main__":
    main()
