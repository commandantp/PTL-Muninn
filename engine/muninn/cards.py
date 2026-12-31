"""Reading a card: which files are photos, clips, sidecars or camera housekeeping.

Nothing in this module writes. A "source" is a card or any folder laid out like
one (a field backup, a copy made for testing).
"""

from __future__ import annotations

import os
import re
import stat
from pathlib import Path, PurePosixPath

from .errors import SourceGone, not_permitted, refused
from .model import (KIND_AUX, KIND_PHOTO, KIND_SIDECAR, KIND_VIDEO, Source, SourceFile)
from .platform import PlatformAdapter

RAW_EXTS = {"ARW", "SRF", "SR2", "CR2", "CR3", "CRW", "NEF", "NRW", "RAF", "RW2", "ORF", "PEF",
            "DNG", "SRW", "X3F", "3FR", "IIQ", "GPR", "ERF", "RWL"}
IMAGE_EXTS = {"JPG", "JPEG", "HIF", "HEIF", "HEIC", "PNG", "TIF", "TIFF", "AVIF"}
PHOTO_EXTS = RAW_EXTS | IMAGE_EXTS
VIDEO_EXTS = {"MP4", "MOV", "MXF", "MTS", "M2TS", "AVI", "M4V", "360", "INSV", "BRAW", "R3D",
              "CRM"}
# Files that travel with a photo or clip of the same name: ratings and edits (XMP), Camera
# Raw's mask data (ACR), other editors' settings, a clip's separate sound (WAV).
SIDECAR_EXTS = {"XMP", "HIF_XMP", "ACR", "DOP", "PP3", "WAV"}
# Among them, the files a photo app writes again each time a rating or an edit changes.
# One whose older content is gone from the working drive is not counted as a lost file.
EDIT_EXTS = {"XMP", "ACR", "DOP", "PP3"}
# Proxies, thumbnails and telemetry written next to clips by action cams and drones.
AUX_EXTS = {"LRV", "THM", "LRF", "SRT"}
# What cameras write for themselves: databases, indexes, settings, firmware.
HOUSEKEEPING_EXTS = {"DAT", "BIN", "IND", "INP", "INT", "BNP", "BDM", "MPL", "CPI", "CTG", "TBL",
                     "XML", "TXT", "LOG", "DB", "FIR", "SAV", "INF", "INI", "JSON", "HTM", "HTML",
                     "SCR", "MRK", "DPS", "B00", "D00", "CPC", "CPG", "BIM", "SMI", "PPN", "IDX"}
HOUSEKEEPING_DIRS = {"PRIVATE", "AVF_INFO", "MISC", "LOST.DIR", "AVCHD", "MP_ROOT"}
_PROXY_DIRS = {"THMBNL", ".THUMBNAILS", "MISC", "SUB"}
UNRECOGNISED_BIG = 1024 * 1024

# Never part of a card's content: written by the computer, not the camera.
JUNK_DIRS = {".spotlight-v100", ".trashes", ".fseventsd", ".temporaryitems",
             ".documentrevisions-v100", "system volume information", "$recycle.bin"}
JUNK_FILES = {".ds_store", "thumbs.db", "desktop.ini", ".metadata_never_index"}

_CLIP_XML = re.compile(r"^(?P<clip>.+)M\d\d$", re.IGNORECASE)
_DOUBLE_EXT = re.compile(r"^(?P<stem>.+)\.(?P<ext>[A-Za-z0-9]{2,5})$")


def looks_like_card(root: Path) -> bool:
    """True for a folder laid out by a camera (DCIM, or Sony's PRIVATE/M4ROOT).

    The card watcher of the app (`app/Sources/MuninnCards/main.swift`) holds the same
    rule, to open the window when a card goes in: change both together.

    A drive macOS will not let Muninn open raises NotPermitted: it cannot be told.
    """
    try:
        names = {n.upper() for n in os.listdir(root)}
    except OSError as exc:
        if refused(exc):
            raise not_permitted(exc, root, step="look for a card") from exc
        return False
    if "DCIM" in names:
        return True
    return "PRIVATE" in names and (Path(root) / "PRIVATE" / "M4ROOT").is_dir()


def make_source(root: Path, adapter: PlatformAdapter) -> Source:
    root = Path(root)
    vol = adapter.volume_for_path(root)
    real_root = Path(os.path.realpath(root))
    at_mount = vol is not None and Path(os.path.realpath(vol.mount_point)) == real_root
    if vol is not None and at_mount and vol.uuid:
        return Source(root=root, id=f"vol:{vol.uuid}", label=vol.name or root.name,
                      volume_key=vol.key, volume_name=vol.name, is_card=True,
                      read_only=vol.read_only)
    return Source(root=root, id=f"path:{real_root}", label=root.name,
                  volume_key=vol.key if vol else "", volume_name=vol.name if vol else "",
                  is_card=False)


def split_ext(name: str) -> tuple[str, str]:
    if "." not in name.strip("."):
        return name, ""
    stem, ext = name.rsplit(".", 1)
    return stem, ext.upper()


def classify(rel: str) -> str:
    """Photo, video, sidecar or aux, from where the file sits and what it is called."""
    parts = [p.upper() for p in PurePosixPath(rel).parts]
    _, ext = split_ext(parts[-1])
    parent = parts[-2] if len(parts) >= 2 else ""
    if "PRIVATE" in parts[:-1]:
        # Sony keeps clips in PRIVATE/M4ROOT/CLIP, proxies in SUB, thumbnails in THMBNL.
        if parent == "CLIP" and ext in VIDEO_EXTS:
            return KIND_VIDEO
        if parent == "CLIP" and ext == "XML":
            return KIND_SIDECAR
        if parent == "STREAM" and ext in {"MTS", "M2TS"}:
            return KIND_VIDEO
        return KIND_AUX
    if any(p in {"THMBNL", ".THUMBNAILS", "MISC"} for p in parts[:-1]):
        return KIND_AUX
    if ext in AUX_EXTS:
        return KIND_AUX
    if ext in PHOTO_EXTS:
        return KIND_PHOTO
    if ext in VIDEO_EXTS:
        return KIND_VIDEO
    if ext in SIDECAR_EXTS:
        return KIND_SIDECAR
    if ext == "XML":
        # Many cameras write an XML next to each clip. It is that clip's file only when
        # a clip of its name sits beside it (see `attach_sidecars`); any other XML is
        # what the camera keeps for itself.
        return KIND_SIDECAR
    return KIND_AUX


def unrecognised(rel: str, size: int) -> bool:
    """True for a file Muninn has no rule for and that does not look like camera housekeeping.

    Such a file is never imported, so it must never be forgotten either: it is
    listed, and it keeps "Safe to format" off until you decide about it.
    """
    parts = [p.upper() for p in PurePosixPath(rel).parts]
    _, ext = split_ext(parts[-1])
    if classify(rel) != KIND_AUX and ext != "XML":      # an XML with no clip is housekeeping
        return False
    folders = parts[:-1]
    if ext in AUX_EXTS or any(p in _PROXY_DIRS for p in folders):
        return False
    top = folders[0] if folders else ""
    parent = folders[-1] if folders else ""
    if top == "PRIVATE":
        # Camera databases and settings live here; a clip folder should hold only clips.
        return parent in {"CLIP", "STREAM"} and ext not in HOUSEKEEPING_EXTS
    if top == "DCIM":
        return ext not in HOUSEKEEPING_EXTS
    if top in HOUSEKEEPING_DIRS:
        return False
    return ext not in HOUSEKEEPING_EXTS and size >= UNRECOGNISED_BIG


def file_time(st: os.stat_result) -> int:
    """The time of a file on the card, in nanoseconds: 0 when the card gives no date.

    A camera leaves some of its own files undated. Windows then says 1601, which Python
    cannot turn into a day there and which is too far back for the ledger.
    """
    return max(st.st_mtime_ns, 0)


def walk_source(source: Source) -> list[SourceFile]:
    """Every file of the source, sorted, with its kind. Reads names and sizes only."""
    root = Path(source.root)
    if not root.is_dir():
        raise SourceGone(f"{source.label} is not connected", source=source.id)
    files: list[SourceFile] = []

    def on_error(err: OSError) -> None:
        if refused(err):
            raise not_permitted(err, root, step="read the card", source=source.id) from err
        raise SourceGone(f"Cannot read {source.label}: {err}", source=source.id) from err

    for dirpath, dirnames, filenames in os.walk(root, onerror=on_error):
        dirnames[:] = sorted(d for d in dirnames if d.lower() not in JUNK_DIRS)
        for name in sorted(filenames):
            low = name.lower()
            if low in JUNK_FILES or low.startswith("._"):
                continue
            full = Path(dirpath) / name
            try:
                st = os.stat(full)
            except OSError as err:
                if not root.is_dir():
                    raise SourceGone(f"{source.label} was disconnected", source=source.id) from err
                # Kept in the list, as a file that could not be read: one that is left out
                # in silence would be wiped with a card called safe to format.
                rel = full.relative_to(root).as_posix()
                stem, ext = split_ext(name)
                files.append(SourceFile(rel=rel, path=full, size=0, mtime_ns=0,
                                        kind=classify(rel), ext=ext, stem=stem, refused=err,
                                        unrecognised=unrecognised(rel, UNRECOGNISED_BIG)))
                continue
            if not stat.S_ISREG(st.st_mode):
                continue
            rel = full.relative_to(root).as_posix()
            stem, ext = split_ext(name)
            files.append(SourceFile(rel=rel, path=full, size=st.st_size, mtime_ns=file_time(st),
                                    kind=classify(rel), ext=ext, stem=stem,
                                    unrecognised=unrecognised(rel, st.st_size)))
    files.sort(key=lambda f: f.rel)
    attach_sidecars(files)
    return files


def attach_sidecars(files: list[SourceFile]) -> None:
    """Link each sidecar to its photo or clip. A sidecar with no owner becomes aux."""
    primaries: dict[tuple[str, str], list[SourceFile]] = {}
    for f in files:
        if f.is_primary:
            primaries.setdefault((f.dir_rel.lower(), f.stem.lower()), []).append(f)
    for f in files:
        if f.kind != KIND_SIDECAR:
            continue
        owner = _find_owner(f, primaries)
        if owner is None:
            f.kind = KIND_AUX
            f.unrecognised = f.ext == "WAV"      # sound with no clip is still a recording
        else:
            f.parent_rel = owner.rel


def owner_stems(stem: str) -> list[str]:
    """The base names a sidecar may belong to, in lower case: "a7v08750" for
    "A7V08750.xmp", and for "A7V08750.ARW.xmp" too."""
    out = [stem.lower()]
    double = _DOUBLE_EXT.match(stem)                  # "A7V08750.ARW.xmp"
    if double and double.group("ext").upper() in PHOTO_EXTS | VIDEO_EXTS:
        out.append(double.group("stem").lower())
    return out


def _find_owner(sidecar: SourceFile, primaries: dict) -> SourceFile | None:
    directory = sidecar.dir_rel.lower()
    if sidecar.ext == "XML":
        # A clip's XML carries the clip's name, alone ("MVI_0001.XML") or followed by
        # M and two digits ("C0001M01.XML"). It never belongs to a photo.
        clip = _CLIP_XML.match(sidecar.stem)
        candidates = ([clip.group("clip").lower()] if clip else []) + [sidecar.stem.lower()]
        for cand in candidates:
            clips = [f for f in primaries.get((directory, cand), ()) if f.kind == KIND_VIDEO]
            if clips:
                return sorted(clips, key=lead_order)[0]
        return None
    for cand in owner_stems(sidecar.stem):
        group = primaries.get((directory, cand))
        if group:
            return sorted(group, key=lead_order)[0]
    return None


def lead_order(f: SourceFile) -> tuple[int, str]:
    """RAW first, then other photos, then clips: the file that names and dates its group."""
    if f.ext in RAW_EXTS:
        return (0, f.rel)
    if f.kind == KIND_PHOTO:
        return (1, f.rel)
    return (2, f.rel)


def group_key(f: SourceFile) -> tuple[str, str, str]:
    """Files of one shot (RAW + JPEG + sidecars) share a folder, a base name and a kind."""
    return (f.dir_rel.lower(), f.stem.lower(), f.kind)
