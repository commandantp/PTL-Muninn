"""Plain data the engine passes around."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

KIND_PHOTO = "photo"
KIND_VIDEO = "video"
KIND_SIDECAR = "sidecar"     # travels with a photo (.xmp) or describes a clip (its .XML)
KIND_AUX = "aux"             # thumbnails, proxies, camera databases: field backup only


@dataclass
class Meta:
    """What the camera recorded about one file."""

    make: str = ""
    model: str = ""
    serial: str = ""
    capture: str = ""         # camera's local time, "2026-12-04T10:22:31.123"; "" = unknown
    subsec: bool = False      # the time carries a real fraction of a second
    offset: str = ""          # "+HH:MM" when the camera wrote its time zone
    time_source: str = ""     # exif | xml | quicktime | file
    rating: int | None = None
    label: str = ""
    pick: int | None = None   # Lightroom flag: 1 picked, -1 rejected
    protected: bool = False

    @property
    def camera_key(self) -> str:
        return self.serial or self.model

    @property
    def ymd(self) -> tuple[int, int, int] | None:
        if len(self.capture) >= 10:
            try:
                return int(self.capture[0:4]), int(self.capture[5:7]), int(self.capture[8:10])
            except ValueError:
                return None
        return None

    def to_json(self) -> dict:
        return {
            "make": self.make, "model": self.model, "serial": self.serial,
            "capture": self.capture, "subsec": self.subsec, "offset": self.offset,
            "time_source": self.time_source, "rating": self.rating, "label": self.label,
            "pick": self.pick, "protected": self.protected,
        }


@dataclass
class SourceFile:
    """One file found on a card or in a source folder. Nothing here is ever written back."""

    rel: str                   # path inside the source, with forward slashes
    path: Path
    size: int
    mtime_ns: int
    kind: str
    ext: str                   # upper case, no dot
    stem: str                  # file name without its extension
    meta: Meta = field(default_factory=Meta)
    quick_fp: str = ""
    parent_rel: str = ""       # for a sidecar: the photo or clip it belongs to
    file_id: int | None = None  # ledger line, once known
    unrecognised: bool = False  # not a photo, clip or sidecar, and not known camera housekeeping
    refused: OSError | None = None  # why the card gives its name and nothing else; no size then

    @property
    def name(self) -> str:
        return PurePosixPath(self.rel).name

    @property
    def dir_rel(self) -> str:
        parent = str(PurePosixPath(self.rel).parent)
        return "" if parent == "." else parent

    @property
    def is_primary(self) -> bool:
        return self.kind in (KIND_PHOTO, KIND_VIDEO)


@dataclass
class Source:
    """A card, or a folder that holds a card's files (a field backup, a copy)."""

    root: Path
    id: str                    # "vol:<disk ID>" for a card, "path:<folder>" otherwise
    label: str
    volume_key: str = ""
    volume_name: str = ""
    is_card: bool = False
    read_only: bool = False

    def to_json(self) -> dict:
        return {"id": self.id, "label": self.label, "root": str(self.root),
                "is_card": self.is_card, "volume_name": self.volume_name}
