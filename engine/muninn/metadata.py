"""What the camera recorded: body, capture time, and the marks that make a pick.

Three readers, all read-only:

* ``parse_xmp_sidecar`` and ``parse_sony_clip_xml`` read small text files in
  plain Python.
* ``ExifToolReader`` asks ExifTool about photos and clips, in batches.

The engine only depends on the ``MetadataReader`` shape, so tests can supply
their own reader and never need ExifTool.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Callable, Iterable, Protocol

from .model import KIND_VIDEO, Meta, SourceFile

EXIF_TAGS = [
    "Make", "Model", "SerialNumber", "InternalSerialNumber", "BodySerialNumber",
    "CameraSerialNumber", "DeviceManufacturer", "DeviceModelName", "DeviceSerialNo",
    "DateTimeOriginal", "SubSecTimeOriginal", "OffsetTimeOriginal", "CreateDate", "SubSecTime",
    "MediaCreateDate", "CreationDate", "CreationDateValue", "Rating", "Label", "Pick",
]

_DATE = re.compile(
    r"(?P<y>\d{4})[:\-](?P<mo>\d{2})[:\-](?P<d>\d{2})[ T](?P<h>\d{2}):(?P<mi>\d{2}):(?P<s>\d{2})"
    r"(?:[.,](?P<frac>\d{1,6}))?\s*(?P<tz>Z|[+\-]\d{2}:?\d{2})?")


class MetadataReader(Protocol):
    def read(self, files: list[SourceFile],
             progress: Callable[[int, int], None] | None = None) -> dict[str, Meta]:
        """Return a Meta for each file, keyed by its ``rel`` path."""


def parse_camera_date(value: object, subsec: object = None, offset: object = None
                      ) -> tuple[str, bool, str]:
    """Turn a camera date into ("2026-12-04T10:22:31.123", has_subsec, "+HH:MM").

    The camera's own wall-clock time is kept as written: the engine never shifts
    it to the computer's time zone.
    """
    if value is None:
        return "", False, ""
    m = _DATE.search(str(value))
    if not m or m.group("y") == "0000":
        return "", False, ""
    frac = m.group("frac")
    if not frac and subsec not in (None, ""):
        digits = re.sub(r"\D", "", str(subsec))
        frac = digits or None
    text = f"{m.group('y')}-{m.group('mo')}-{m.group('d')}T{m.group('h')}:{m.group('mi')}:{m.group('s')}"
    has_sub = False
    if frac:
        text += "." + (frac + "000")[:3]
        has_sub = True
    tz = m.group("tz") or (str(offset).strip() if offset not in (None, "") else "")
    if tz == "Z":
        tz = "+00:00"
    if tz and re.fullmatch(r"[+\-]\d{4}", tz):
        tz = tz[:3] + ":" + tz[3:]
    if tz and not re.fullmatch(r"[+\-]\d{2}:\d{2}", tz):
        tz = ""
    return text, has_sub, tz


def mtime_capture(mtime_ns: int) -> str:
    """Last resort when a file carries no date: its file time, on this computer's clock.

    Cards (FAT, exFAT) store the camera's wall-clock time with no zone, and the
    computer reads it as local time, so local time gives back what the camera wrote.
    """
    return datetime.fromtimestamp(mtime_ns / 1e9).strftime("%Y-%m-%dT%H:%M:%S")


# ---- small text sidecars -------------------------------------------------------

_XMP_RATING = re.compile(r"xmp:Rating\s*(?:=\s*[\"'](?P<a>-?\d+)[\"']|>\s*(?P<b>-?\d+)\s*<)")
_XMP_LABEL = re.compile(r"xmp:Label\s*(?:=\s*\"(?P<a>[^\"]*)\"|=\s*'(?P<c>[^']*)'|>(?P<b>[^<]*)<)")
_XMP_PICK = re.compile(r"xmpDM:pick\s*(?:=\s*[\"'](?P<a>-?\d+)[\"']|>\s*(?P<b>-?\d+)\s*<)")


def parse_xmp_sidecar(path: Path) -> Meta:
    """Rating, color label and Lightroom flag from an .xmp sidecar."""
    meta = Meta()
    try:
        text = Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return meta
    m = _XMP_RATING.search(text)
    if m:
        meta.rating = int(m.group("a") or m.group("b"))
    m = _XMP_LABEL.search(text)
    if m:
        meta.label = (m.group("a") or m.group("c") or m.group("b") or "").strip()
    m = _XMP_PICK.search(text)
    if m:
        meta.pick = int(m.group("a") or m.group("b"))
    return meta


_SONY_DATE = re.compile(r"<CreationDate\s+value=\"(?P<v>[^\"]+)\"")
_SONY_DEVICE = re.compile(r"<Device\s+(?P<attrs>[^>]*)>")
_ATTR = re.compile(r"(\w+)=\"([^\"]*)\"")


def parse_sony_clip_xml(path: Path) -> Meta:
    """Recording time (camera local time, with zone) and body from a Sony clip's M01.XML."""
    meta = Meta()
    try:
        text = Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return meta
    m = _SONY_DATE.search(text)
    if m:
        meta.capture, meta.subsec, meta.offset = parse_camera_date(m.group("v"))
        if meta.capture:
            meta.time_source = "xml"
    m = _SONY_DEVICE.search(text)
    if m:
        attrs = dict(_ATTR.findall(m.group("attrs")))
        meta.make = attrs.get("manufacturer", "")
        meta.model = attrs.get("modelName", "")
        meta.serial = attrs.get("serialNo", "")
    return meta


def merge_marks(into: Meta, other: Meta) -> None:
    """Fold the marks of a sidecar (or of a sibling file) into ``into``. Marks only add up."""
    if other.rating is not None:
        if into.rating is None or other.rating < 0 or (into.rating >= 0 and other.rating > into.rating):
            into.rating = other.rating
    if other.label and not into.label:
        into.label = other.label
    if other.pick is not None:
        if into.pick is None or other.pick < 0 or (into.pick >= 0 and other.pick > into.pick):
            into.pick = other.pick
    into.protected = into.protected or other.protected


# ---- ExifTool --------------------------------------------------------------------

class ExifToolReader:
    """Reads photos and clips with ExifTool. Only ever passes read options."""

    def __init__(self, exiftool: str, batch: int = 150, timeout: int = 600):
        self.exiftool = exiftool
        self.batch = batch
        self.timeout = timeout

    def read(self, files: list[SourceFile],
             progress: Callable[[int, int], None] | None = None) -> dict[str, Meta]:
        out: dict[str, Meta] = {}
        total = len(files)
        done = 0
        for start in range(0, total, self.batch):
            chunk = files[start:start + self.batch]
            by_path = {os.path.realpath(f.path): f for f in chunk}
            for record in self._run([str(f.path) for f in chunk]):
                src = record.get("SourceFile")
                f = by_path.get(os.path.realpath(src)) if src else None
                if f is not None:
                    out[f.rel] = meta_from_exif(record, is_video=(f.kind == KIND_VIDEO))
            done += len(chunk)
            if progress:
                progress(done, total)
        return out

    def _run(self, paths: Iterable[str]) -> list[dict]:
        with tempfile.NamedTemporaryFile("w", suffix=".args", delete=False, encoding="utf-8") as tmp:
            for p in paths:
                tmp.write(p + "\n")
            argfile = tmp.name
        cmd = [self.exiftool, "-json", "-n", "-fast", "-charset", "filename=utf8",
               "-api", "largefilesupport=1"]
        cmd += [f"-{tag}" for tag in EXIF_TAGS]
        cmd += ["-@", argfile]
        try:
            # Not our own input: `serve` waits for the window there, and Windows would freeze
            # ExifTool until a request comes.
            res = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True,
                                 timeout=self.timeout)
        except (OSError, subprocess.SubprocessError):
            return []
        finally:
            try:
                os.unlink(argfile)
            except OSError:
                pass
        try:
            data = json.loads(res.stdout.decode("utf-8", errors="replace") or "[]")
        except json.JSONDecodeError:
            return []
        return data if isinstance(data, list) else []


def _first(record: dict, *names: str) -> object:
    for name in names:
        value = record.get(name)
        if value not in (None, "", 0) or (value == 0 and name in ("Rating", "Pick")):
            return value
    return None


def meta_from_exif(record: dict, is_video: bool = False) -> Meta:
    meta = Meta()
    meta.make = str(_first(record, "Make", "DeviceManufacturer") or "").strip()
    meta.model = str(_first(record, "Model", "DeviceModelName") or "").strip()
    serial = _first(record, "SerialNumber", "BodySerialNumber", "CameraSerialNumber",
                    "DeviceSerialNo", "InternalSerialNumber")
    meta.serial = str(serial).strip() if serial is not None else ""
    if is_video:
        candidates = [("CreationDateValue", "xml"), ("DateTimeOriginal", "exif"),
                      ("CreationDate", "quicktime"), ("CreateDate", "quicktime"),
                      ("MediaCreateDate", "quicktime")]
    else:
        candidates = [("DateTimeOriginal", "exif"), ("CreateDate", "exif")]
    for tag, source in candidates:
        if record.get(tag) in (None, ""):
            continue
        subsec = record.get("SubSecTimeOriginal") if tag == "DateTimeOriginal" else None
        capture, has_sub, tz = parse_camera_date(record.get(tag), subsec,
                                                 record.get("OffsetTimeOriginal"))
        if capture:
            meta.capture, meta.subsec, meta.offset, meta.time_source = capture, has_sub, tz, source
            break
    rating = record.get("Rating")
    if isinstance(rating, (int, float)) or (isinstance(rating, str) and rating.strip("-").isdigit()):
        meta.rating = int(float(rating))
    label = record.get("Label")
    if label not in (None, ""):
        meta.label = str(label).strip()
    pick = record.get("Pick")
    if isinstance(pick, (int, float)) or (isinstance(pick, str) and pick.strip("-").isdigit()):
        meta.pick = int(float(pick))
    return meta


class NullReader:
    """Used when ExifTool is missing: every file falls back to its file time."""

    def read(self, files: list[SourceFile], progress=None) -> dict[str, Meta]:
        return {}
