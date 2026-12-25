"""Settings: one JSON file per person, built from a profile.

Nothing about one person's setup is written in the code. The defaults below are
neutral (no drive names). A *profile* is a JSON file with the same shape that
overrides them; the repository's ``profiles`` folder holds some. Applying a
profile writes ``settings.json`` in the data folder, and that file is what the
engine reads from then on.
"""

from __future__ import annotations

import copy
import json
import os
import re
import string
from pathlib import Path
from typing import Any

from .errors import ConfigError

SCHEMA = 1
SETTINGS_FILE = "settings.json"
LEDGER_FILE = "ledger.sqlite"
RECEIPTS_DIR = "receipts"

DEFAULTS: dict[str, Any] = {
    "schema": SCHEMA,
    "profile_name": "",
    "profile_note": "",              # one line that says whose setup this is, for the app
    # A drive is found by its disk ID ("uuid") when known, else by name. "path"
    # lets a plain folder play the part of a drive.
    "working_drive": {"name": "", "uuid": "", "path": ""},
    # The drive that gets a copy of each card (import.backup_layout says how). Empty:
    # there is none.
    "backup_drive": {"name": "", "uuid": "", "path": ""},
    "cloud": {
        "method": "none",
        "freefilesync_job": "",
        "synced_folder": "",
        "api": {
            "mode": "presigned",          # presigned | direct
            "presign_url": "",
            "complete_url": "",
            "upload_url": "",
            "method": "PUT",              # PUT | POST
            "body": "multipart",          # multipart | raw (direct mode only)
            "file_field": "file",         # multipart file field (direct multipart)
            "auth_env": "",               # env var name holding token; never stored in settings
            "auth_header": "Authorization",
            "auth_prefix": "Bearer ",
            "headers": {},                # extra static headers for API endpoints
            "presign_fields": {
                "filename": "{filename}",
                "contentType": "{content_type}",
                "fileSize": "{size}",
            },
            "upload_url_field": "uploadUrl",
            "remote_key_field": "key",
            "complete_fields": {
                "key": "{remote_key}",
                "filename": "{filename}",
                "fileSize": "{size}",
                "contentType": "{content_type}",
                "sha256": "{sha256}",
            },
            "extra_fields": {},           # extra multipart form fields (direct multipart)
            "picks_only": False,
            "extensions": [],             # e.g. ["JPG", "JPEG", "PNG"]; [] = all extensions
            "max_file_mb": 0,             # 0 = no limit
            "timeout_seconds": 120,
            "allow_insecure_http": False,
        },
    },
    # The software that holds your picks, and where its catalog is. Muninn never writes
    # to a catalog. "software" is one of LIBRARY_SOFTWARE.
    "library": {"software": "none", "catalog": "", "check_picks": False,
                "backup_catalog": False, "backup_drive": ""},
    "safe_to_format": {
        # 0 = the copy on the backup drive must be seen on the connected drive right now.
        "trust_recorded_days": 0,
    },
    "picks": {
        "stars_min": 1,                  # 0 turns stars off
        "color_labels": True,
        "ignored_labels": [],            # label names that do not count
        "lightroom_flag": True,
        "protected_in_camera": True,
    },
    "folders": {
        "inbox": "Photos Inbox",
        "to_cull": "To Cull",
        "to_import": "To Import",
        "to_delete": "To delete",
        # Where clips arrive: <videos_inbox>/<to_organize>/<day>/<camera>.
        "videos_inbox": "Videos Inbox",
        "to_organize": "To Organize",
        "day_folder": "{yyyy}-{mm}-{dd}",
        # A project folder is made empty, on request, and an import never writes in it.
        # False: there are none, and nothing offers to make one.
        "project_folders": True,
        "month_folder": "{yyyy}-{mm}-00-{project}",
        "month_from": "capture",         # capture | today
        # The two folders a new project folder is given.
        "lightroom": "Photos/RAW",       # for the photos you keep: Muninn writes here only
                                         # for import.project_photos = photo_folder (adds only)
        "project_videos": "Videos",      # for the clips you organized
        # More folders made empty in every new project folder, such as "Exports" or
        # "Photos/Edits". Each takes the words of the project folder's name.
        "project_extra": [],
        # Words of your own for project folders, such as {location}: each is asked in
        # "New project folder", next to {project}. {"name": "location", "example": "XX-COUNTRY"}
        "project_words": [],
        "card_backups": "Card Backups",
        # The folder of one field backup inside it. The date is the day of the backup;
        # {card_name} is the card's own name, or its camera brand ("Sony card").
        "card_backup_folder": "{yyyy}-{mm}-{dd} {card_name}",
    },
    "names": {
        # Rename on import, per kind. False: the file keeps the name the camera gave it,
        # and the pattern stays in the settings for the day it is switched on again.
        "rename_photos": True,
        "photo": "{yyyymmdd}-{current_filename}",
        "rename_videos": True,
        "video": "{yyyymmdd}-{current_filename}",
        # The XML file a camera writes next to a clip travels with it when true.
        "keep_clip_xml": False,
    },
    "video_cameras": {
        "mode": "per_camera",          # together | action_apart | per_camera
        "action_makes": ["GoPro", "DJI", "Insta360"],
        "subfolders": {},                # camera model -> folder name
    },
    "import": {
        "ask_already_culled": True,
        # Marked photos of a culled card go straight into the To Import folder. True
        # files them by month inside it.
        "picks_by_month": False,
        "old_photos": "ask",             # ask | leave_out | include
        # Before the first import, read what is already on the working drive, so photos
        # imported before Muninn are not offered again: ask | never
        "learn_working_drive": "ask",
        # How a file is recognised as already imported: "sample" compares the size and
        # three samples of the content, "full" also reads the whole file again.
        "confirm_known": "sample",
        # After a card was brought in, copy it to the backup drive: ask | always | never
        "backup_card": "ask",
        # What the backup drive gets (decision 49): the card as it is, in a folder of
        # Card Backups (card), or the files the import brought in, in the same folders
        # and under the same names as on the working drive (import), so that a mirror
        # of the working drive onto the backup drive finds them in place.
        "backup_layout": "card",
        # "Ask where to import": each clean import asks for the inboxes or a project
        # folder, whose own folders then get the photos and the clips. Needs project folders.
        # On by default since decision 56.
        "ask_where": True,
        # Where the photos of an import sent into a project go: a Photos Inbox inside it
        # (inbox), or straight into its photo folder, folders.lightroom (photo_folder),
        # which then only gets new files (decision 46). Clips go to its video folder.
        "project_photos": "inbox",
    },
    # Not used: whether Muninn opens when a card goes in is kept by macOS (decision 44).
    "app": {"open_on_card_insert": False},
}

_MODES = {"together", "action_apart", "per_camera"}
_CLOUD = {"none", "freefilesync", "synced_folder", "api"}
LIBRARY_SOFTWARE = ("none", "lightroom_classic", "capture_one", "on1", "dxo", "lightcraft")


def deep_merge(base: dict, override: dict) -> dict:
    """Return ``base`` with ``override`` laid over it. Lists and scalars are replaced."""
    out = copy.deepcopy(base)
    for key, value in (override or {}).items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = deep_merge(out[key], value)
        else:
            out[key] = copy.deepcopy(value)
    return out


def split_rel(rel: str) -> tuple[str, ...]:
    """Split a folder setting such as ``Photos/RAW`` into its parts (always ``/`` in settings)."""
    parts = tuple(p for p in re.split(r"[\\/]+", rel.strip()) if p not in ("", "."))
    for p in parts:
        if p == "..":
            raise ConfigError(f"A folder setting cannot contain '..': {rel!r}", ui_reason="path")
    return parts


_DRIVE_KEYS = ("name", "uuid", "path")
# Folder settings of earlier versions that are read once and no longer kept.
_OLD_FOLDERS = ("videos", "new_month_subfolders", "not_picked")


def _upgraded(data: dict) -> dict:
    """Settings written by an earlier version, in today's shape.

    Since decision 34 there is one backup drive, and no archive drive. The extra field
    backup drive of an earlier version becomes it when it was switched on, else the
    first archive drive does. The rule of "Safe to format" is no longer a setting.
    """
    safe = data.get("safe_to_format")
    old_rule = isinstance(safe, dict) and "rule" in safe
    folders = data.get("folders")
    old_folders = isinstance(folders, dict) and any(k in folders for k in _OLD_FOLDERS)
    names = data.get("names")
    old_names = isinstance(names, dict) and "date_undated_videos" in names
    if not old_rule and not old_folders and not old_names and not any(
            k in data for k in ("lightroom", "archive_drives", "extra_field_copy")):
        return data
    data = copy.deepcopy(data)
    if old_names:
        # "Add the date to videos" was the switch for renaming videos, under another name.
        names = data["names"]
        was = names.pop("date_undated_videos")
        names.setdefault("rename_videos", bool(was))
    if old_folders:
        # Clips went to a holding folder inside the month, "Videos/To Organize". They now
        # arrive in a Videos Inbox at the top of the drive: the first part of the old
        # setting is the videos folder of a project, the rest the name of what waits.
        folders = data["folders"]
        try:
            parts = split_rel(str(folders.get("videos") or ""))
        except ConfigError:
            parts = ()
        if parts:
            folders.setdefault("project_videos", parts[0])
        if len(parts) > 1:
            folders.setdefault("to_organize", "/".join(parts[1:]))
        for key in _OLD_FOLDERS:
            folders.pop(key, None)
    if old_rule:
        data["safe_to_format"].pop("rule")
    extra, archives = data.pop("extra_field_copy", None), data.pop("archive_drives", None)
    if "backup_drive" not in data:
        chosen = None
        if isinstance(extra, dict) and extra.get("enabled") and any(
                extra.get(k) for k in _DRIVE_KEYS):
            chosen = extra
        elif isinstance(archives, list) and archives and isinstance(archives[0], dict):
            chosen = archives[0]
        if chosen is not None:
            data["backup_drive"] = {k: str(chosen.get(k) or "") for k in _DRIVE_KEYS}
    old = data.pop("lightroom", None)
    if isinstance(old, dict) and "library" not in data:
        catalog = str(old.get("catalog_folder") or "")
        data["library"] = {
            "software": "lightroom_classic" if catalog else "none", "catalog": catalog,
            "check_picks": bool(old.get("check_picks")),
            "backup_catalog": bool(old.get("backup_catalog")),
            "backup_drive": str(old.get("backup_drive") or ""),
        }
    return data


class Settings:
    """Read access to the settings with the defaults filled in."""

    def __init__(self, data: dict | None = None):
        self.data = deep_merge(DEFAULTS, _upgraded(data or {}))
        # The word a person types for a month folder was first called {place}. A settings
        # file written then still works: it is read as {project}.
        folders = self.data["folders"]
        folders["month_folder"] = str(folders["month_folder"]).replace("{place}", "{project}")
        # The name a file has when it arrives was first written {name}. A settings file
        # written then still works: it is read as {current_filename}.
        names = self.data["names"]
        for key in ("photo", "video"):
            names[key] = str(names[key]).replace("{name}", "{current_filename}")

    def __getitem__(self, key: str) -> Any:
        return self.data[key]

    def get(self, dotted: str, default: Any = None) -> Any:
        cur: Any = self.data
        for part in dotted.split("."):
            if not isinstance(cur, dict) or part not in cur:
                return default
            cur = cur[part]
        return cur

    def folder(self, key: str) -> tuple[str, ...]:
        return split_rel(self.data["folders"][key])

    def extra_folders(self) -> list[str]:
        """The folders a new project folder is given besides its two, as they were
        typed and in their order. An entry left empty stays in its place, so that a
        screen can tell which line is which."""
        extra = self.data["folders"].get("project_extra")
        return [str(e) for e in extra] if isinstance(extra, list) else []

    def asks_where(self) -> bool:
        """Each clean import asks where it goes: the inboxes or a project folder."""
        return self.data["import"].get("ask_where") is True and bool(
            self.data["folders"]["project_folders"])

    def own_words(self) -> list[dict]:
        """The words of your own for project folders, in their order: each a name in
        lower case, such as "location", and an example shown in its empty box. A line
        whose name is left empty stays in its place, so that a screen can tell which
        line is which."""
        words = self.data["folders"].get("project_words")
        out = []
        for w in words if isinstance(words, list) else []:
            w = w if isinstance(w, dict) else {"name": w}
            out.append({"name": str(w.get("name") or "").strip().strip("{}").strip().lower(),
                        "example": str(w.get("example") or "").strip()})
        return out

    def word_names(self) -> list[str]:
        """The names of the words of your own that can be used, each once."""
        out: list[str] = []
        for w in self.own_words():
            name = w["name"]
            if WORD_NAME.match(name) and name not in RESERVED_WORDS and name not in out:
                out.append(name)
        return out

    def tidy(self) -> "Settings":
        """The settings as they are saved: a line of ``project_extra`` that was left
        empty is not kept, nor a word of your own with no name."""
        folders = self.data["folders"]
        folders["project_extra"] = [e.strip() for e in self.extra_folders() if e.strip()]
        folders["project_words"] = [w for w in self.own_words() if w["name"]]
        return self

    def to_json(self) -> dict:
        return copy.deepcopy(self.data)

    def has_backup_drive(self) -> bool:
        """Is a backup drive chosen? It is known by a name, a disk ID or a folder."""
        return any(self.data["backup_drive"].get(k) for k in _DRIVE_KEYS)

    def problems(self) -> list[str]:
        """What is wrong or missing, in plain words. Empty when the settings can be used."""
        return [issue["message"] for issue in self.issues()]

    def issues(self) -> list[dict]:
        """What is wrong or missing: the setting it is about, a code a screen can put in
        its own words, and the plain sentence. Empty when the settings can be used."""
        out: list[dict] = []
        d = self.data

        def add(field: str, code: str, message: str) -> None:
            out.append({"field": field, "code": code, "message": message})

        if d.get("schema") != SCHEMA:
            add("schema", "schema", f"settings schema {d.get('schema')!r} is not {SCHEMA}")
        wd = d["working_drive"]
        if not (wd.get("name") or wd.get("uuid") or wd.get("path")):
            add("working_drive", "missing", "no working drive is set")
        backup = d["backup_drive"]
        if self.has_backup_drive() and (
                any(backup.get(k) and backup.get(k) == wd.get(k) for k in ("uuid", "path")) or (
                    backup.get("name") and backup.get("name") == wd.get("name")
                    and not (backup.get("uuid") and wd.get("uuid")))):
            add("backup_drive", "same_drive", "the backup drive is the working drive")
        if d["video_cameras"]["mode"] not in _MODES:
            add("video_cameras.mode", "choice",
                "video_cameras.mode must be together, action_apart or per_camera")
        if d["import"]["old_photos"] not in {"ask", "leave_out", "include"}:
            add("import.old_photos", "choice",
                "import.old_photos must be ask, leave_out or include")
        if d["import"]["learn_working_drive"] not in {"ask", "never"}:
            add("import.learn_working_drive", "choice",
                "import.learn_working_drive must be ask or never")
        if d["import"]["backup_card"] not in {"ask", "always", "never"}:
            add("import.backup_card", "choice", "import.backup_card must be ask, always or never")
        if d["import"].get("backup_layout") not in {"card", "import"}:
            add("import.backup_layout", "choice", "import.backup_layout must be card or import")
        if not isinstance(d["import"].get("ask_where"), bool):
            add("import.ask_where", "choice", "import.ask_where must be true or false")
        if d["import"].get("project_photos") not in {"inbox", "photo_folder"}:
            add("import.project_photos", "choice",
                "import.project_photos must be inbox or photo_folder")
        if d["import"]["confirm_known"] not in {"sample", "full"}:
            add("import.confirm_known", "choice", "import.confirm_known must be sample or full")
        if d["cloud"]["method"] not in _CLOUD:
            add("cloud.method", "choice",
                "cloud.method must be none, freefilesync, synced_folder or api")
        elif d["cloud"]["method"] == "api":
            self._check_cloud_api(add, d["cloud"].get("api") or {})
        if d["library"]["software"] not in LIBRARY_SOFTWARE:
            add("library.software", "choice",
                "library.software must be one of " + ", ".join(LIBRARY_SOFTWARE))
        if not isinstance(d["folders"]["project_folders"], bool):
            add("folders.project_folders", "choice", "folders.project_folders must be true or false")
        for key in ("rename_photos", "rename_videos", "keep_clip_xml"):
            if not isinstance(d["names"][key], bool):
                add(f"names.{key}", "choice", f"names.{key} must be true or false")
        stars = d["picks"]["stars_min"]
        if isinstance(stars, bool) or not isinstance(stars, int) or not 0 <= stars <= 5:
            add("picks.stars_min", "choice", "picks.stars_min must be a number from 0 to 5")
        for key in ("color_labels", "lightroom_flag", "protected_in_camera"):
            if not isinstance(d["picks"][key], bool):
                add(f"picks.{key}", "choice", f"picks.{key} must be true or false")
        if d["folders"]["month_from"] not in {"capture", "today"}:
            add("folders.month_from", "choice", "folders.month_from must be capture or today")
        for key in ("inbox", "to_cull", "to_import", "to_delete", "videos_inbox", "to_organize",
                    "lightroom", "project_videos", "card_backups"):
            try:
                if not split_rel(str(d["folders"][key])):
                    add(f"folders.{key}", "empty", f"folders.{key} is empty")
            except ConfigError as exc:
                add(f"folders.{key}", "path", str(exc))
        if not isinstance(d["folders"]["project_words"], list):
            add("folders.project_words", "choice", "folders.project_words must be a list of words")
        seen: set[str] = set()
        for i, w in enumerate(self.own_words()):
            # A word of your own: letters, digits, "-" and "_", not one of Muninn's.
            name = w["name"]
            if name and (not WORD_NAME.match(name) or name in RESERVED_WORDS or name in seen):
                add(f"folders.project_words.{i}", "word",
                    f"{name!r} cannot be a word: use letters, digits, - and _, and not a "
                    "word Muninn already has")
            seen.add(name)
        # The words a project folder's names can hold: the date, the project, and yours.
        typed = {"project": "x", **{n: "x" for n in self.word_names()}}
        for key in ("lightroom", "project_videos"):
            # The two folders of a project folder take the words of its name.
            if "{" in str(d["folders"][key]):
                self._check_pattern(add, f"folders.{key}", str(d["folders"][key]), typed)
        if not isinstance(d["folders"]["project_extra"], list):
            add("folders.project_extra", "choice", "folders.project_extra must be a list of folders")
        for i, extra in enumerate(self.extra_folders()):
            # One more folder of a project folder. A line left empty is no folder.
            try:
                split_rel(extra)
            except ConfigError as exc:
                add(f"folders.project_extra.{i}", "path", str(exc))
            if "{" in extra:
                self._check_pattern(add, f"folders.project_extra.{i}", extra, typed)
        for key in ("month_folder", "day_folder"):
            pattern = str(d["folders"][key])
            if "{" not in pattern:
                add(f"folders.{key}", "placeholder",
                    f"folders.{key} needs date placeholders such as {{yyyy}}")
            else:
                self._check_pattern(add, f"folders.{key}", pattern,
                                    typed if key == "month_folder" else {})
        try:
            # A "/" in a project folder's name puts it inside another folder.
            split_rel(str(d["folders"]["month_folder"]))
        except ConfigError as exc:
            add("folders.month_folder", "path", str(exc))
        backup = str(d["folders"]["card_backup_folder"])
        if not backup.strip():
            add("folders.card_backup_folder", "empty", "folders.card_backup_folder is empty")
        else:
            self._check_pattern(add, "folders.card_backup_folder", backup, {"card_name": "x"})
        for key in ("photo", "video"):
            if d["names"][f"rename_{key}s"] is False:
                continue        # not used while renaming is off: checked when it is switched on
            pattern = str(d["names"][key])
            if "current_filename" not in pattern_words(pattern):
                add(f"names.{key}", "name", f"names.{key} must contain {{current_filename}}")
            else:
                self._check_pattern(add, f"names.{key}", pattern, {"current_filename": "x"})
        return out

    @staticmethod
    def _check_cloud_api(add, api: dict) -> None:
        from .uploader import validate_url

        if not isinstance(api, dict):
            add("cloud.api", "choice", "cloud.api must be an object")
            return
        mode = api.get("mode")
        if mode not in {"presigned", "direct"}:
            add("cloud.api.mode", "choice", "cloud.api.mode must be presigned or direct")
        if str(api.get("method") or "").upper() not in {"PUT", "POST"}:
            add("cloud.api.method", "choice", "cloud.api.method must be PUT or POST")
        if api.get("body") not in {"multipart", "raw"}:
            add("cloud.api.body", "choice", "cloud.api.body must be multipart or raw")
        allow_http = api.get("allow_insecure_http")
        if not isinstance(allow_http, bool):
            add("cloud.api.allow_insecure_http", "choice",
                "cloud.api.allow_insecure_http must be true or false")
            allow_http = False
        if not isinstance(api.get("picks_only"), bool):
            add("cloud.api.picks_only", "choice", "cloud.api.picks_only must be true or false")
        if mode == "presigned":
            try:
                validate_url(str(api.get("presign_url") or ""), allow_insecure_http=allow_http)
            except ConfigError as exc:
                add("cloud.api.presign_url", "url", str(exc))
            complete_url = str(api.get("complete_url") or "").strip()
            if complete_url:
                try:
                    validate_url(complete_url, allow_insecure_http=allow_http)
                except ConfigError as exc:
                    add("cloud.api.complete_url", "url", str(exc))
            if not str(api.get("upload_url_field") or "").strip():
                add("cloud.api.upload_url_field", "empty",
                    "cloud.api.upload_url_field cannot be empty")
        elif mode == "direct":
            try:
                validate_url(str(api.get("upload_url") or ""), allow_insecure_http=allow_http)
            except ConfigError as exc:
                add("cloud.api.upload_url", "url", str(exc))
        max_mb = api.get("max_file_mb")
        if isinstance(max_mb, bool) or not isinstance(max_mb, (int, float)) or max_mb < 0:
            add("cloud.api.max_file_mb", "choice",
                "cloud.api.max_file_mb must be zero or a positive number")
        timeout = api.get("timeout_seconds")
        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or timeout <= 0:
            add("cloud.api.timeout_seconds", "choice",
                "cloud.api.timeout_seconds must be a positive number")
        exts = api.get("extensions")
        if not isinstance(exts, list) or not all(isinstance(x, str) for x in exts):
            add("cloud.api.extensions", "choice",
                "cloud.api.extensions must be a list of file extensions")
        for key in ("headers", "presign_fields", "complete_fields", "extra_fields"):
            if not isinstance(api.get(key), dict):
                add(f"cloud.api.{key}", "choice", f"cloud.api.{key} must be an object")
        for key in ("auth_header", "auth_prefix"):
            val = str(api.get(key) or "")
            if "\r" in val or "\n" in val:
                add(f"cloud.api.{key}", "header", f"cloud.api.{key} must not contain line breaks")
        headers = api.get("headers")
        if isinstance(headers, dict):
            for hk, hv in headers.items():
                if "\r" in str(hk) or "\n" in str(hk) or "\r" in str(hv) or "\n" in str(hv):
                    add("cloud.api.headers", "header",
                        "cloud.api.headers must not contain line breaks")

    @staticmethod
    def _check_pattern(add, field: str, pattern: str, extra: dict) -> None:
        """A pattern with a word Muninn does not know between braces cannot be used: it
        is found here, when the setting is typed, and not in the middle of an import."""
        try:
            format_date_pattern(pattern, 2000, 1, 1, **extra)
        except (ConfigError, ValueError) as exc:
            add(field, "pattern", f"{field}: {exc}")


def settings_path(data_dir: Path) -> Path:
    return Path(data_dir) / SETTINGS_FILE


def load_settings(data_dir: Path) -> Settings:
    path = settings_path(data_dir)
    if not path.exists():
        return Settings({})
    try:
        return Settings(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, json.JSONDecodeError) as exc:
        raise ConfigError(f"Cannot read {path}: {exc}", ui_reason="settings_read") from exc


def save_settings(data_dir: Path, settings: Settings) -> Path:
    """Write settings.json safely: a new file takes the old one's place in one step."""
    data_dir = Path(data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    path = settings_path(data_dir)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(settings.to_json(), indent=2, ensure_ascii=False) + "\n",
                   encoding="utf-8")
    os.replace(tmp, path)
    return path


def load_profile(path: Path) -> dict:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ConfigError(f"Cannot read profile {path}: {exc}",
                          ui_reason="profile_invalid") from exc
    if not isinstance(data, dict):
        raise ConfigError(f"Profile {path} is not a JSON object", ui_reason="profile_invalid")
    return data


# Parts of the settings whose keys are free (camera names, headers, API field maps).
_FREE_FORM = {
    "video_cameras.subfolders",
    "cloud.api.headers",
    "cloud.api.presign_fields",
    "cloud.api.complete_fields",
    "cloud.api.extra_fields",
}


def unknown_keys(data: dict, known: dict | None = None, prefix: str = "") -> list[str]:
    """Keys of a profile that the settings do not have: almost always a typing mistake."""
    known = DEFAULTS if known is None else known
    out: list[str] = []
    for key, value in data.items():
        dotted = f"{prefix}{key}"
        if key not in known:
            out.append(dotted)
        elif isinstance(value, dict) and isinstance(known[key], dict) and dotted not in _FREE_FORM:
            out.extend(unknown_keys(value, known[key], dotted + "."))
    return out


def find_profile(name_or_path: str, folders: list[Path] | None = None) -> Path:
    """A profile by path, or by name ("ptl") in the given folders."""
    direct = Path(name_or_path).expanduser()
    if direct.suffix.lower() == ".json" and direct.is_file():
        return direct
    for folder in folders or []:
        candidate = Path(folder) / f"{name_or_path}.json"
        if candidate.is_file():
            return candidate
    raise ConfigError(f"There is no profile called {name_or_path!r}", ui_reason="profile_missing")


def apply_profile(data_dir: Path, profile: dict) -> Settings:
    """Create or update settings.json from a profile and return the result."""
    wrong = unknown_keys(profile)
    if wrong:
        raise ConfigError("The profile has settings Muninn does not know: " + ", ".join(wrong),
                          ui_reason="settings_unknown")
    current = load_settings(data_dir).to_json() if settings_path(data_dir).exists() else {}
    merged = Settings(deep_merge(current, profile))
    merged.data["schema"] = SCHEMA
    save_settings(data_dir, merged)
    return merged


# ---- patterns ----------------------------------------------------------------

DATE_WORDS = frozenset({"yyyy", "yy", "mm", "dd", "yyyymmdd"})
# Words Muninn has of its own: a word of the settings cannot take one of these names.
RESERVED_WORDS = DATE_WORDS | {"project", "card_name", "current_filename", "place", "name"}
# A word of the settings: letters (in any language), digits, "-" and "_", starting
# with a letter. {client}, {xx-location}, {région}.
WORD_NAME = re.compile(r"^[^\W\d_][\w-]*$")
# What joins a word to the rest of a name. A word left empty is dropped with it.
JOINERS = " -_."
_BRACED = re.compile(r"\{([^{}]*)\}")


def any_case(pattern: str) -> str:
    """Words between braces are read whatever their case: {YYYY} is {yyyy}."""
    return _BRACED.sub(lambda m: "{" + m.group(1).strip().lower() + "}", pattern)


def date_values(year: int, month: int, day: int = 0) -> dict:
    return {"yyyy": f"{year:04d}", "yy": f"{year % 100:02d}", "mm": f"{month:02d}",
            "dd": f"{day:02d}", "yyyymmdd": f"{year:04d}{month:02d}{day:02d}"}


def format_date_pattern(pattern: str, year: int, month: int, day: int = 0, **extra: str) -> str:
    values = date_values(year, month, day)
    values.update({k.lower(): v for k, v in extra.items()})
    try:
        return any_case(pattern).format(**values)
    except (KeyError, IndexError) as exc:
        raise ConfigError(f"Unknown placeholder in pattern {pattern!r}: {exc}",
                          ui_reason="pattern") from exc


def pattern_words(pattern: str) -> set[str]:
    """The words between braces of a pattern, in lower case."""
    try:
        return {name for _, name, _, _ in string.Formatter().parse(any_case(pattern)) if name}
    except ValueError:
        return set()


def pattern_has_day(pattern: str) -> bool:
    """Does the pattern name a day of the month, with ``{dd}`` or ``{yyyymmdd}``?"""
    return bool(pattern_words(pattern) & {"dd", "yyyymmdd"})


def fill_folder_part(raw: str, values: dict, typed: dict) -> str:
    """One folder's name from its pattern, with no "/" in it. ``values`` are the date
    words; ``typed`` the words a person types for a project folder (``project`` and
    the words of the settings). A typed word left empty, or one that is not given, is
    dropped with what joined it to the rest: "{yy}{mm}{dd}_{project}_{site}" with no
    site is "261211_Lisbon"."""
    raw = any_case(raw)
    given = {w: "" for w in pattern_words(raw) - DATE_WORDS}
    given.update({k.lower(): v for k, v in typed.items()})
    dropped = False
    for name, value in given.items():
        if value:
            continue
        less = re.sub(r"[ \-_.]*\{" + re.escape(name) + r"\}", "", raw)
        dropped = dropped or less != raw
        raw = less
    try:
        text = raw.format(**values, **{k: v for k, v in given.items() if v})
    except (KeyError, IndexError) as exc:
        raise ConfigError(f"Unknown placeholder in pattern {raw!r}: {exc}",
                          ui_reason="pattern") from exc
    return text.strip(JOINERS) if dropped else text


def _folder_texts(pattern: str, values: dict, typed: dict, alone: str) -> list[str]:
    """One text per folder of a project folder's pattern, the top one first. A "/" in
    the pattern puts a folder inside another. A folder above that comes out empty is
    left out, and the project folder itself is then ``alone``, the month."""
    texts = [fill_folder_part(raw, values, typed) for raw in split_rel(pattern)] or [""]
    if not texts[-1]:
        texts[-1] = alone
    return [t for t in texts if t]


def month_folder_parts(pattern: str, year: int, month: int, project: str = "",
                       day: int = 0, words: dict | None = None) -> list[str]:
    """The name of a month folder, as the folders that lead to it inside the working
    drive: "{yyyy}/{mm} {project}" is ["2026", "12 Lisbon"]. The project is a word the
    person types, and may be left empty: what joined it to the date is then dropped
    ("2026-12-00-" is "2026-12-00"). The words of the settings (``words``) are the same.
    A pattern that names a day takes ``day``."""
    return _folder_texts(pattern, date_values(year, month, day),
                         {**(words or {}), "project": project}, f"{year:04d}-{month:02d}")


# Each way of a pattern says which typed words a folder was made with. Past this many
# typed words in one name, only "all of them" and "none" are looked for.
_MOST_WAYS_WORDS = 7


def _folder_levels(pattern: str, values: dict, pieces: tuple, alone: str) -> list[list[re.Pattern]]:
    """The ways a project folder can lie on the drive: made with every word a person
    types (the project and the words of the settings), with some of them left empty,
    or with none. Each way is one regular expression per folder, the top one first."""
    names = sorted(pattern_words(pattern) - DATE_WORDS)
    marks = {name: f"\x00W{i}\x00" for i, name in enumerate(names)}
    if len(names) <= _MOST_WAYS_WORDS:
        choices = [[bool(n >> i & 1) for i in range(len(names))] for n in range(2 ** len(names))]
        choices.reverse()                       # every word first, none last
    else:
        choices = [[True] * len(names), [False] * len(names)]
    ways: list[list[str]] = []
    for present in choices:
        typed = {name: marks[name] if here else "" for name, here in zip(names, present)}
        way = []
        for text in _folder_texts(pattern, values, typed, alone):
            rx = re.escape(text)
            for mark in marks.values():
                rx = rx.replace(re.escape(mark), ".+")
            for mark, piece in pieces:
                rx = rx.replace(re.escape(mark), piece)
            way.append("^" + rx + "$")
        if way not in ways:
            ways.append(way)
    return [[re.compile(rx, re.IGNORECASE) for rx in way] for way in ways]


def month_folder_levels(pattern: str, year: int, month: int) -> list[list[re.Pattern]]:
    """Where the project folders of that month are, whatever the words typed and
    whatever the day when the pattern names one. See ``_folder_levels``."""
    day = "\x00D\x00"
    values = {"yyyy": f"{year:04d}", "yy": f"{year % 100:02d}", "mm": f"{month:02d}",
              "dd": day, "yyyymmdd": f"{year:04d}{month:02d}{day}"}
    return _folder_levels(pattern, values, ((day, r"\d{2}"),), f"{year:04d}-{month:02d}")


def any_month_folder_levels(pattern: str) -> list[list[re.Pattern]]:
    """Where the project folders of any year, month and project are."""
    marks = {"yyyy": "\x00Y\x00", "yy": "\x00y\x00", "mm": "\x00M\x00", "dd": "\x00D\x00",
             "yyyymmdd": "\x00F\x00"}
    pieces = (("\x00Y\x00", r"\d{4}"), ("\x00y\x00", r"\d{2}"), ("\x00M\x00", r"\d{2}"),
              ("\x00D\x00", r"\d{2}"), ("\x00F\x00", r"\d{8}"))
    return _folder_levels(pattern, marks, pieces, "\x00Y\x00-\x00M\x00")
