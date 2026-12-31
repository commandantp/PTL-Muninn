"""The engine: scan a source, plan, run, resume, and say what is safe.

Everything the interface can ask for goes through the ``Engine`` class. It holds
no interface code, so the same calls serve the command line, the SwiftUI app
(through ``muninn serve``) and the automated tests.
"""

from __future__ import annotations

import calendar
import csv
import errno
import json
import os
import re
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path, PurePosixPath
from typing import Callable, Iterator, Mapping

from . import cards
from .config import (LEDGER_FILE, RECEIPTS_DIR, Settings, any_month_folder_levels, load_settings,
                     month_folder_levels, pattern_has_day, pattern_words, save_settings)
from .copier import DESTINATION, SOURCE, copy_verified, side_of, tagged, temp_name, verify_existing
from .errors import (Busy, Cancelled, ConfigError, DestinationExists, DestinationFull,
                     DestinationGone, MuninnError, NeedsAnswer, NotPermitted,
                     SourceChanged, SourceGone, UploadAuthError, UploadError, VerifyError,
                     VolumeMismatch, VolumeNotFound, not_permitted, refused)
from .hashing import ALGO, hash_file, quick_fingerprint
from .ledger import Ledger
from .metadata import (ExifToolReader, MetadataReader, NullReader, merge_marks,
                       parse_sony_clip_xml, parse_xmp_sidecar)
from .model import KIND_PHOTO, KIND_SIDECAR, KIND_VIDEO, Meta, Source, SourceFile
from .picks import pick_reasons
from .planner import (MODE_BACKUP, MODE_CLEAN, Plan, PlanOptions, build_plan, card_label,
                      plan_needs_bytes, project_folder_name, project_subfolders, room_fits,
                      typed_words)
from .platform import PlatformAdapter, Volume, get_adapter
from .uploader import (MODE_CLOUD_UPLOAD, ROLE_CLOUD, UploadItem, UploadPlan, endpoint_url,
                       resolve_auth, target_key, upload_file)

LOCK_FILE = "engine.lock"
VERIFY_ATTEMPTS = 2
# The files that could not be copied a run lists by name; `failed` counts them all.
FAILURES_SHOWN = 200
# After this many files in a row fail to read or write, stop instead of grinding on.
MAX_FAILURES_IN_A_ROW = 5

ProgressFn = Callable[[dict], None]
CancelFn = Callable[[], bool]
HookFn = Callable[[str, dict], None]


@dataclass
class Scan:
    source: Source
    files: list[SourceFile]
    warnings: list[str] = field(default_factory=list)

    @property
    def primaries(self) -> list[SourceFile]:
        return [f for f in self.files if f.is_primary]

    @property
    def unrecognised(self) -> list[SourceFile]:
        return [f for f in self.files if f.unrecognised]

    def summary(self) -> dict:
        prim = self.primaries
        captures = sorted(f.meta.capture for f in prim if f.meta.capture)
        return {
            "source": self.source.to_json(),
            "label": card_label(self.source, self.files),
            "files": len(self.files),
            "photos": sum(1 for f in prim if f.kind == KIND_PHOTO),
            "videos": sum(1 for f in prim if f.kind == KIND_VIDEO),
            "bytes": sum(f.size for f in self.files),
            "cameras": sorted({f.meta.model for f in prim if f.meta.model}),
            "from": captures[0][:10] if captures else "",
            "to": captures[-1][:10] if captures else "",
            "warnings": self.warnings,
            "unrecognised": [{"rel": f.rel, "size": f.size} for f in self.unrecognised[:20]],
            "unrecognised_count": len(self.unrecognised),
        }


class Engine:
    def __init__(self, data_dir: Path | None = None, adapter: PlatformAdapter | None = None,
                 settings: Settings | None = None, reader: MetadataReader | None = None,
                 today: Callable[[], date] = date.today, hook: HookFn | None = None,
                 in_memory_ledger: bool = False):
        self.adapter = adapter or get_adapter()
        self.data_dir = Path(data_dir) if data_dir else self.adapter.default_data_dir()
        self.settings = settings or load_settings(self.data_dir)
        self.today = today
        self.hook = hook
        self._reader = reader
        self._active: set[int] = set()      # runs this very engine is carrying out now
        self._inside_memo: dict[tuple[str, str], str] = {}
        self.ledger = Ledger(None if in_memory_ledger else self.data_dir / LEDGER_FILE)

    def close(self) -> None:
        self.ledger.close()

    # ---- tools and drives ----------------------------------------------------------

    @property
    def reader(self) -> MetadataReader:
        if self._reader is None:
            tool = self.adapter.find_tool("exiftool")
            self._reader = ExifToolReader(tool) if tool else NullReader()
        return self._reader

    def has_exiftool(self) -> bool:
        return not isinstance(self.reader, NullReader)

    def resolve_drive(self, spec: dict, what: str) -> tuple[Path, Volume | None]:
        """Find a drive of the settings among what is connected. Disk ID first, then name."""
        path, name, uuid = spec.get("path") or "", spec.get("name") or "", spec.get("uuid") or ""
        label = name or path or what
        if path:
            root = Path(path).expanduser()
            self._allowed(root, what)
            if not root.is_dir():
                raise VolumeNotFound(f"{label} is not connected", drive=what)
            vol = self.adapter.volume_for_path(root)
            if uuid and vol is not None and vol.uuid and vol.uuid != uuid:
                raise VolumeMismatch(f"{label} sits on a different drive than the one in your "
                                     f"settings", drive=what)
            return root, vol
        volumes = self.adapter.list_volumes()
        if uuid:
            for v in volumes:
                if v.uuid == uuid:
                    self._allowed(v.mount_point, what)
                    return v.mount_point, v
            if any(v.name == name for v in volumes):
                raise VolumeMismatch(
                    f"A drive named {name} is connected, but it is not the one in your settings "
                    f"(different disk ID). Nothing was written to it.", drive=what)
            raise VolumeNotFound(f"{label} is not connected", drive=what)
        if not name:
            raise VolumeNotFound(f"No {what} is set", drive=what,
                                 ui_reason="backup_unset" if what.startswith("backup")
                                 else "working_unset")
        matches = [v for v in volumes if v.name == name]
        if len(matches) == 1:
            self._allowed(matches[0].mount_point, what)
            return matches[0].mount_point, matches[0]
        if len(matches) > 1:
            raise VolumeMismatch(f"Two drives named {name} are connected", drive=what,
                                 ui_reason="duplicate_drives")
        raise VolumeNotFound(f"{label} is not connected", drive=what)

    @staticmethod
    def _allowed(root: Path, what: str) -> None:
        """Raise NotPermitted when macOS will not let Muninn open a drive or its folder.

        Opening it is also what makes macOS ask, once, for a folder in Documents, Desktop or
        Downloads, on a network drive or an external one: right when it is chosen, not in
        the middle of an import (decision 59). Any other error is left to the checks that
        follow, which tell a drive that is not there.
        """
        try:
            with os.scandir(root) as entries:
                next(entries, None)
        except OSError as exc:
            if refused(exc):
                raise not_permitted(exc, root, step=f"open the {what}", drive=what) from exc

    def working_drive(self) -> tuple[Path, Volume | None]:
        return self.resolve_drive(self.settings["working_drive"], "working drive")

    def bind_drives(self) -> list[str]:
        """Remember the disk ID of each drive of the settings that is connected right now."""
        changed: list[str] = []
        specs = [("working drive", self.settings.data["working_drive"])]
        if self.settings.has_backup_drive():
            specs.append(("backup drive", self.settings.data["backup_drive"]))
        for what, spec in specs:
            if spec.get("uuid") or spec.get("path"):
                continue
            try:
                _, vol = self.resolve_drive(spec, what)
            except MuninnError:
                continue
            if vol is not None and vol.uuid:
                spec["uuid"] = vol.uuid
                changed.append(f"{spec.get('name')}: {vol.uuid}")
        if changed:
            save_settings(self.data_dir, self.settings)
        return changed

    def drives_status(self, settings: Settings | None = None) -> list[dict]:
        """Each drive of the settings and whether it is connected now. With ``settings``
        it answers for a setup that is only being looked at, not the one in use."""
        settings = settings or self.settings
        out = []
        specs = [("working", settings["working_drive"])]
        if settings.has_backup_drive():
            specs.append(("backup", settings["backup_drive"]))
        for role, spec in specs:
            entry = {"role": role, "name": spec.get("name") or spec.get("path") or "",
                     "connected": False, "problem": "", "problem_code": "", "problem_reason": "",
                     "problem_path": ""}
            try:
                root, vol = self.resolve_drive(spec, f"{role} drive")
                entry.update(connected=True, root=str(root), free=self.adapter.free_space(root),
                             key=vol.key if vol else "")
            except MuninnError as exc:
                entry.update(problem=str(exc), problem_code=exc.code,
                             problem_reason=exc.details.get("ui_reason", ""),
                             problem_path=exc.details.get("path", "") if exc.code == NotPermitted.code
                             else "")
            if role == "backup" and self.backup_on_working(settings):
                # It is there, and no copy can go to it: it protects nothing.
                entry.update(problem=_SAME_DRIVE, problem_code="same_drive")
            out.append(entry)
        return out

    def backup_on_working(self, settings: Settings | None = None) -> bool:
        """The backup drive is connected and sits on the same disk as the working drive:
        the same volume, or a folder of it. Only the connected drives can tell."""
        settings = settings or self.settings
        if not settings.has_backup_drive():
            return False
        try:
            root, vol = self.resolve_drive(settings["backup_drive"], "backup drive")
            working_root, working = self.resolve_drive(settings["working_drive"], "working drive")
        except MuninnError:
            return False
        if vol and working:
            return vol.key == working.key
        return os.path.realpath(root) == os.path.realpath(working_root)

    def list_sources(self, refused_cards: list[dict] | None = None) -> list[Source]:
        """Connected cards: drives laid out by a camera that are not one of your own drives.

        A drive macOS will not let Muninn open cannot be told to be a card. When it could be
        one (removable, FAT or exFAT, as cards are), it goes into ``refused_cards`` with its
        name and place, so that the window says why that card does not show (decision 59).
        """
        mine: set[str] = set()
        for entry in self.drives_status():
            if entry.get("key"):
                mine.add(entry["key"])
        out = []
        for vol in self.adapter.list_volumes():
            if vol.key in mine:
                continue
            try:
                card = cards.looks_like_card(vol.mount_point)
            except NotPermitted:
                if refused_cards is not None and _could_be_a_card(vol):
                    refused_cards.append({"name": vol.name, "root": str(vol.mount_point)})
                continue
            if card:
                out.append(cards.make_source(vol.mount_point, self.adapter))
        return out

    def source_present(self, scan: Scan) -> bool:
        """Whether the card that was read is still in: the same card, at the same place.

        For a screen that shows a card and has to leave when the card is pulled out.
        Reads the top of the card only.
        """
        try:
            self._check_source(Path(scan.source.root), scan.source.id)
        except SourceGone:
            return False
        return True

    # ---- scan ----------------------------------------------------------------------

    def scan(self, root: Path, progress: ProgressFn | None = None,
             cancel: CancelFn | None = None) -> Scan:
        """Read a card (or a folder holding one). Reads only."""
        source = cards.make_source(Path(root), self.adapter)
        files = cards.walk_source(source)
        scan = Scan(source=source, files=files)
        by_rel = {f.rel: f for f in files}
        total = len(files)
        for n, f in enumerate(files, 1):
            if cancel and cancel():
                raise Cancelled("stopped")
            try:
                f.quick_fp = quick_fingerprint(f.path, f.size, self.adapter.open_read)
            except OSError as exc:
                if not self._alive(source.root):
                    raise SourceGone(f"{source.label} was disconnected", source=source.id) from exc
                scan.warnings.append(f"could not read {f.rel}: {exc.strerror or exc}")
            if progress and (n % 25 == 0 or n == total):
                progress({"phase": "read", "done": n, "total": total})

        # What the ledger already knows spares a pass through ExifTool.
        to_read: list[SourceFile] = []
        for f in files:
            if not f.is_primary or not f.quick_fp:
                continue
            row = self.ledger.find_file(f.quick_fp, f.size)
            if row is not None and row["capture"] and \
                    self.ledger.status_of(int(row["id"])) in ("imported", "cleared", "left_out"):
                f.file_id = int(row["id"])
                f.meta = Meta(make=row["make"], model=row["model"], serial=row["serial"],
                              capture=row["capture"], subsec=bool(row["subsec"]),
                              offset=row["tz_offset"], time_source=row["time_source"])
            else:
                to_read.append(f)
        metas = self.reader.read(
            to_read, (lambda d, t: progress({"phase": "metadata", "done": d, "total": t}))
            if progress else None)
        for f in to_read:
            f.meta = metas.get(f.rel) or Meta()

        for f in files:
            if f.kind != KIND_SIDECAR or f.parent_rel not in by_rel:
                continue
            parent = by_rel[f.parent_rel]
            if f.ext == "XML":
                clip = parse_sony_clip_xml(f.path)
                if clip.capture:        # the camera's own local time, with its zone
                    parent.meta.capture, parent.meta.subsec = clip.capture, clip.subsec
                    parent.meta.offset, parent.meta.time_source = clip.offset, "xml"
                parent.meta.make = parent.meta.make or clip.make
                parent.meta.model = parent.meta.model or clip.model
                parent.meta.serial = parent.meta.serial or clip.serial
            else:
                merge_marks(parent.meta, parse_xmp_sidecar(f.path))
        for f in files:
            if f.is_primary:
                try:
                    f.meta.protected = self.adapter.is_protected(f.path, os.stat(f.path))
                except OSError:
                    pass
        return scan

    # ---- plan ----------------------------------------------------------------------

    def plan(self, scan: Scan, options: PlanOptions | None = None) -> Plan:
        """Where every file would go. Writes nothing."""
        options = options or PlanOptions()
        problems = self.settings.problems()
        if problems:
            raise ConfigError("Settings are not complete: " + "; ".join(problems),
                              issues=self.settings.issues())
        root, vol = self._destination(options)
        place_of = None
        if options.mode == MODE_BACKUP and _went_to_backup(options):
            # The copy on the backup drive: the card as it is, or the import's folders, as
            # the settings say. Written into the options, so that the run keeps it.
            layout = options.layout or self.settings["import"]["backup_layout"]
            options = PlanOptions.from_json({**options.to_json(), "layout": layout})
            if layout == "import":
                place_of = self._import_place_finder(vol)
        into = None
        if options.mode == MODE_CLEAN and options.into:
            # Into a project: the folder is checked, and kept as a path inside the drive.
            folder = self._inside_drive(root, options.into)
            options = PlanOptions.from_json({**options.to_json(), "into": folder})
            target = self._target(root, folder, {})
            into = {"folder": folder,
                    "photos": (*folder.split("/"), *target["photos"].split("/")),
                    "videos": (*folder.split("/"), *target["videos"].split("/")),
                    "inbox": ((*folder.split("/"), *target["inbox"].split("/"))
                              if target["inbox"] else None)}
        plan = build_plan(scan.source, scan.files, self.settings, self.ledger, self.adapter,
                          root, vol, options, self.today(), into, place_of)
        if into:
            plan.summary["into"] = target
        if options.mode == MODE_CLEAN and options.into is None and self.settings.asks_where():
            # "Ask where to import": the inboxes or a project, before anything else
            # about the photos (whether the card was culled is asked after it, for the
            # main inbox or the project's own: decision 57).
            plan.needs.insert(0, self._where_need(root))
        if vol is not None and vol.read_only:
            plan.needs.append({"type": "destination_read_only"})
        if (options.mode == MODE_CLEAN and not options.skip_learning
                and self.settings["import"]["learn_working_drive"] == "ask"):
            unread = self.unread_folders()
            if unread:
                # Photos imported before Muninn are only known once their folders were
                # read. Asked first: every other number of the plan depends on it.
                plan.needs.insert(0, {"type": "learn_drive", "folders": len(unread),
                                      "names": unread[:24]})
        for s in self.ledger.sessions(states=["running", "interrupted", "cancelled"]):
            left = self._unfinished(int(s["id"]))
            if s["source_id"] == scan.source.id and left:
                # Continue it or give it up first, so its half-done files are settled
                # before anything new is planned on top of them.
                plan.needs.append({"type": "unfinished_run", "session": int(s["id"]),
                                   "kind": s["kind"], "left": left})
        return plan

    def room(self, scan: Scan, options: PlanOptions | None = None) -> dict:
        """The room each way of bringing the card in needs on each drive, and the room
        that is free there, known before anything starts: on the working drive a clean
        import (with ``options``, as answered so far) and a field backup, on the backup
        drive the copy of the card as it is (``card_copy``), or of what the imports bring
        in, in their folders (``import_copy``, decision 49). From plans that write nothing.
        A drive that is not connected, or a way that cannot be planned, has no number."""
        asked = options or PlanOptions()
        clean = PlanOptions.from_json({**asked.to_json(), "mode": MODE_CLEAN, "to": "working"})
        copy = PlanOptions(mode=MODE_BACKUP, to="backup")
        # With the import's folders (decision 49), the backup drive gets what the clean
        # import brings in, plus what earlier imports brought in that it lacks.
        by_import = self.settings["import"]["backup_layout"] == "import"
        ways = {"working": {"clean_import": [clean], "field_backup": [PlanOptions(mode=MODE_BACKUP)]},
                "backup": {"import_copy": [clean, copy]} if by_import else {"card_copy": [copy]}}
        out = []
        for drive in self.drives_status():
            entry = {"role": drive["role"], "name": drive["name"],
                     "connected": drive["connected"] and not drive["problem"],
                     "free": int(drive.get("free") or 0), "ways": {}}
            if entry["connected"]:
                for way, plans in ways[drive["role"]].items():
                    try:
                        needed = sum(plan_needs_bytes(self.plan(scan, opts)) for opts in plans)
                    except MuninnError:
                        continue
                    entry["ways"][way] = {"needed": needed, "fits": room_fits(needed, entry["free"])}
            out.append(entry)
        return {"drives": out}

    def _destination(self, options: PlanOptions) -> tuple[Path, Volume | None]:
        """Where a plan writes: the working drive, or the backup drive for the copy of
        the card. That copy is a run of its own, made from the card."""
        if not _went_to_backup(options):
            return self.working_drive()
        if options.mode != MODE_BACKUP:
            raise ConfigError("Only a copy of the card as it is can go to the backup drive",
                              ui_reason="backup_only")
        return self.backup_drive()

    def backup_drive(self) -> tuple[Path, Volume | None]:
        """The backup drive of the settings. It must be another drive than the working one."""
        if not self.settings.has_backup_drive():
            raise ConfigError("No backup drive is set", ui_reason="backup_unset")
        root, vol = self.resolve_drive(self.settings["backup_drive"], "backup drive")
        if self.backup_on_working():
            raise ConfigError(_SAME_DRIVE, ui_reason="same_drive")
        return root, vol

    def _backup_key(self) -> str:
        """The backup drive of the settings, when it is connected now and a different
        drive from the working one. "" otherwise: no copy counts as the second one."""
        try:
            _, vol = self.backup_drive()
        except MuninnError:
            return ""
        return vol.key if vol else ""

    def _import_place_finder(self, backup_volume: Volume | None) -> Callable[[object], str]:
        """For the copy on the backup drive with the import's folders (decision 49): where
        the import put a file, inside the working drive. The copy is the one that was read
        back and found identical when the card was brought in, on a drive that is not the
        backup drive (the first copy of "Safe to format"); a copy on the working drive of
        the settings comes first. The place is where its run wrote it (``items.dest_rel``),
        not where it is now: a photo moved since into the Lightroom folder is not followed
        there, so this copy never writes into a folder the import did not write into. A
        mirror of the working drive moves it later, as it would any file. "" when there is
        none."""
        try:
            _, working = self.working_drive()
        except MuninnError:
            working = None
        working_key = working.key if working else ""
        backup_key = backup_volume.key if backup_volume else ""

        def place_of(file_row) -> str:
            copies = [c for c in self.ledger.copies_of(int(file_row["id"]))
                      if c["role"] in ("working", "field_backup")
                      and c["state"] not in ("cleared", "replaced")
                      and not (backup_key and c["volume_key"] == backup_key)
                      and self._was_checked(c, file_row)]
            if not copies:
                return ""
            copies.sort(key=lambda c: (c["volume_key"] != working_key, c["role"] != "working",
                                       c["state"] == "missing", int(c["id"])))
            for copy in copies:
                item = self.ledger.item(int(copy["item_id"])) if copy["item_id"] else None
                if item is not None and item["dest_rel"]:
                    return str(item["dest_rel"])
            return ""
        return place_of

    def _card_copy(self, session) -> dict | None:
        """After a run from a card onto the working drive: is the card to be copied to the
        backup drive? None when there is no backup drive, or when the run was that copy
        itself. ``wanted`` is the setting: ask, always or never. ``layout`` says what the
        copy is: the card as it is, or the import's folders (decision 49)."""
        if not self.settings.has_backup_drive():
            return None
        if _went_to(session) in ("backup", "cloud"):
            return None
        spec = self.settings["backup_drive"]
        out = {"wanted": self.settings["import"]["backup_card"],
               "layout": self.settings["import"]["backup_layout"],
               "name": spec.get("name") or spec.get("path") or "",
               "connected": False, "problem_code": ""}
        try:
            _, vol = self.backup_drive()
            out["connected"] = True
            if vol is not None and vol.name:
                out["name"] = vol.name
        except MuninnError as exc:
            out["problem_code"] = exc.code
        return out

    # ---- run -----------------------------------------------------------------------

    def run(self, plan: Plan, progress: ProgressFn | None = None,
            cancel: CancelFn | None = None) -> dict:
        """Carry out a plan. Every step is journaled so the run can be resumed."""
        if not plan.ready:
            raise NeedsAnswer("The plan still has open questions",
                              needs=[n["type"] for n in plan.needs])
        with self._lock():
            volume_key = plan.dest_volume.key if plan.dest_volume else ""
            volume_name = plan.dest_volume.name if plan.dest_volume else ""
            self._check_dest(plan.dest_root, volume_key)
            with self.ledger.tx():
                sid = self.ledger.create_session(
                    plan.mode, plan.source.id, card_label(plan.source, [i.file for i in plan.items if i.file]),
                    str(plan.source.root), plan.options.to_json())
                seq = 0
                for item in plan.items:
                    if item.action not in ("copy", "adopt") or item.file is None:
                        continue
                    fid = self.ledger.upsert_file(item.file)
                    item.file.file_id = fid
                    self.ledger.record_sighting(fid, plan.source.id, item.rel, item.file.mtime_ns)
                    # "adopt" = a file that looks the same is already under that name. The
                    # run reads both in full: equal, it is recorded as the checked copy;
                    # not equal, the card's file is copied next to it under a free name.
                    self.ledger.add_item(sid, seq, fid, item.rel, item.size, item.file.mtime_ns,
                                         item.role, str(plan.dest_root), volume_key, volume_name,
                                         item.dest_rel, adopt=item.action == "adopt")
                    seq += 1
                if plan.mode == MODE_CLEAN and plan.options.remember_skip:
                    self._remember_skipped(plan)
                if plan.mode == MODE_CLEAN and plan.options.into is not None:
                    # Offered first the next time "Ask where to import" asks.
                    self.ledger.set_note("last_where", plan.options.into)
            if (plan.mode == MODE_CLEAN and not plan.options.skip_learning
                    and self.settings["import"]["learn_working_drive"] == "ask"):
                # Nothing unread is left at this point, so the folders this run fills
                # hold only what the ledger knows: they never need reading.
                self.ledger.add_learned(volume_key, self._month_folders(plan.dest_root))
            return self._execute(sid, Path(plan.source.root), progress, cancel)

    def _remember_skipped(self, plan: Plan) -> int:
        """The older photos a plan leaves out, recorded as not kept. Only for the answer
        "No, skip them", and only once the run it belongs to starts: an answer followed
        by Back records nothing. A photo with a copy already is never touched."""
        n = 0
        for item in plan.items:
            f = item.file
            if (item.status != "old" or item.action != "skip" or f is None
                    or not f.is_primary or not f.quick_fp):
                continue
            fid = self.ledger.upsert_file(f)
            self.ledger.record_sighting(fid, plan.source.id, item.rel, f.mtime_ns)
            if self.ledger.status_of(fid) != "imported":
                self.ledger.set_decision(fid, "left_out")
                n += 1
        return n

    def plan_upload(self, scan: Scan, *, picks_only: bool | None = None,
                    extensions: list[str] | None = None, max_file_mb: float | None = None,
                    include_all: bool = False) -> UploadPlan:
        """Plan which files of a scan would be uploaded via ``cloud.api`` (dry run)."""
        if self.settings["cloud"]["method"] != "api":
            raise ConfigError(
                "Cloud API upload is not configured (set cloud.method to 'api')",
                ui_reason="cloud_unset",
            )
        cloud_issues = [i for i in self.settings.issues() if i["field"].startswith("cloud.")]
        if cloud_issues:
            raise ConfigError("; ".join(i["message"] for i in cloud_issues),
                              issues=cloud_issues, ui_reason="cloud_config")
        api = self.settings["cloud"]["api"]
        endpoint = endpoint_url(api)
        tkey = target_key(api)
        use_picks = bool(api.get("picks_only")) if picks_only is None else bool(picks_only)
        raw_exts = api.get("extensions") if extensions is None else extensions
        allowed_exts = {str(e).strip().lstrip(".").upper() for e in (raw_exts or []) if str(e).strip()}
        limit_mb = float(api.get("max_file_mb") or 0) if max_file_mb is None else float(max_file_mb)
        max_bytes = int(limit_mb * 1024 * 1024) if limit_mb > 0 else 0

        items: list[UploadItem] = []
        for f in scan.primaries:
            name = PurePosixPath(f.rel).name
            if not f.quick_fp:
                items.append(UploadItem(f.rel, name, f.size, f.kind, "skip", "unreadable",
                                        "could not be read", f))
                continue
            if not include_all:
                row = self.ledger.find_file(f.quick_fp, f.size)
                if row is not None and any(
                    c["role"] == ROLE_CLOUD and c["volume_key"] == tkey and c["state"] == "verified"
                    for c in self.ledger.copies_of(int(row["id"]))
                ):
                    items.append(UploadItem(f.rel, name, f.size, f.kind, "skip", "already_uploaded",
                                            "already uploaded to this endpoint", f))
                    continue
            if use_picks and not pick_reasons(f.meta, self.settings):
                items.append(UploadItem(f.rel, name, f.size, f.kind, "skip", "not_pick",
                                        "not marked as a pick", f))
                continue
            if allowed_exts and f.ext.upper() not in allowed_exts:
                items.append(UploadItem(f.rel, name, f.size, f.kind, "skip", "filtered_ext",
                                        f"extension .{f.ext} excluded", f))
                continue
            if max_bytes > 0 and f.size > max_bytes:
                items.append(UploadItem(f.rel, name, f.size, f.kind, "skip", "too_large",
                                        f"larger than {limit_mb:g} MB limit", f))
                continue
            items.append(UploadItem(f.rel, name, f.size, f.kind, "upload", "new", "", f))

        return UploadPlan(
            source=scan.source,
            endpoint=endpoint,
            target_key=tkey,
            mode=str(api.get("mode") or "presigned"),
            items=items,
            options={
                "picks_only": use_picks,
                "extensions": sorted(allowed_exts),
                "max_file_mb": limit_mb,
                "include_all": bool(include_all),
            },
        )

    def run_upload(self, plan: UploadPlan, progress: ProgressFn | None = None,
                   cancel: CancelFn | None = None,
                   environ: Mapping[str, str] | None = None) -> dict:
        """Carry out a cloud upload plan. Never writes to the source or counts for format safety."""
        if self.settings["cloud"]["method"] != "api":
            raise ConfigError(
                "Cloud API upload is not configured (set cloud.method to 'api')",
                ui_reason="cloud_unset",
            )
        api = self.settings["cloud"]["api"]
        # Fail fast on missing auth env var before creating a session in the ledger.
        resolve_auth(api, environ)
        with self._lock():
            with self.ledger.tx():
                sid = self.ledger.create_session(
                    MODE_CLOUD_UPLOAD,
                    plan.source.id,
                    card_label(plan.source, [i.file for i in plan.items if i.file]),
                    str(plan.source.root),
                    plan.options,
                )
                for seq, item in enumerate(plan.to_upload):
                    if item.file is None:
                        continue
                    fid = self.ledger.upsert_file(item.file)
                    item.file.file_id = fid
                    self.ledger.record_sighting(fid, plan.source.id, item.rel, item.file.mtime_ns)
                    self.ledger.add_item(
                        sid, seq, fid, item.rel, item.size, item.file.mtime_ns,
                        ROLE_CLOUD, plan.endpoint, plan.target_key, plan.endpoint,
                        item.filename,
                    )
            return self._execute_upload(sid, Path(plan.source.root), progress, cancel, environ)

    def resume(self, session_id: int, progress: ProgressFn | None = None,
               cancel: CancelFn | None = None,
               environ: Mapping[str, str] | None = None) -> dict:
        """Pick up a run that was cut short, from the journal."""
        session = self.ledger.get_session(session_id)
        if session is None:
            raise MuninnError(f"There is no run number {session_id}", ui_reason="run_missing")
        if session["state"] == "running" and self.adapter.pid_alive(int(session["pid"])) \
                and int(session["pid"]) != os.getpid():
            raise Busy("That run is still going")
        with self._lock():
            source_root = self._find_source(session)
            self.ledger.reopen_session(session_id)
            if session["kind"] == MODE_CLOUD_UPLOAD:
                return self._execute_upload(session_id, source_root, progress, cancel, environ)
            return self._execute(session_id, source_root, progress, cancel)

    def recover(self) -> list[dict]:
        """Mark runs that died (crash, power cut, force quit) as interrupted and list them."""
        for s in self.ledger.sessions(states=["running"]):
            pid = int(s["pid"])
            if int(s["id"]) in self._active:
                continue
            if pid == os.getpid() or not self.adapter.pid_alive(pid):
                self.ledger.finish_session(int(s["id"]), "interrupted",
                                           "the app stopped before this run finished")
        return [self.session_info(int(s["id"]))
                for s in self.ledger.sessions(states=["interrupted", "cancelled"])
                if self._unfinished(int(s["id"]))]

    def abandon(self, session_id: int) -> dict:
        """Give up on a run that was cut short. What it finished stays; its leftovers go.

        A file that was fully checked and named just before the stop is kept and
        recorded. Hidden temporary files are removed. Nothing that was finished is
        touched, and the files that were not copied are simply offered again by the
        next plan.
        """
        session = self.ledger.get_session(session_id)
        if session is None:
            raise MuninnError(f"There is no run number {session_id}", ui_reason="run_missing")
        if session_id in self._active or (
                session["state"] == "running" and int(session["pid"]) != os.getpid()
                and self.adapter.pid_alive(int(session["pid"]))):
            raise Busy("That run is still going")
        kept = dropped = 0
        with self._lock():
            pending = [i for i in self.ledger.items(session_id)
                       if i["state"] not in ("done", "skipped")]
            if session["kind"] != MODE_CLOUD_UPLOAD:
                for root, key in {(i["dest_root"], i["dest_volume_key"]) for i in pending}:
                    self._check_dest(Path(root), key)   # leftovers can only be removed if it is here
            for it in pending:
                if session["kind"] == MODE_CLOUD_UPLOAD:
                    self.ledger.update_item(int(it["id"]), state="skipped", temp_rel="",
                                            error="run given up")
                    dropped += 1
                    continue
                dest_root = Path(it["dest_root"])
                if it["temp_rel"]:
                    old_temp = dest_root.joinpath(*PurePosixPath(it["temp_rel"]).parts)
                    if os.path.lexists(old_temp):
                        os.unlink(old_temp)
                dest = dest_root.joinpath(*PurePosixPath(it["dest_rel"]).parts)
                if (it["state"] == "verified" and it["dst_hash"] and os.path.lexists(dest)
                        and verify_existing(dest, it["dst_hash"], int(it["src_size"]),
                                            adapter=self.adapter)):
                    self._finish_item(session_id, it, it["dest_rel"], it["src_hash"], it["dst_hash"])
                    kept += 1
                else:
                    self.ledger.update_item(int(it["id"]), state="skipped", temp_rel="",
                                            error="run given up")
                    dropped += 1
            self.ledger.finish_session(session_id, "abandoned", "given up by you",
                                       session["receipt"] or "")
        return {"session": session_id, "kept": kept, "dropped": dropped}

    def _unfinished(self, session_id: int) -> int:
        counts = self.ledger.session_counts(session_id)
        return sum(n for state, n in counts.items() if state not in ("done", "skipped"))

    def session_info(self, session_id: int) -> dict:
        s = self.ledger.get_session(session_id)
        if s is None:
            raise MuninnError(f"There is no run number {session_id}", ui_reason="run_missing")
        counts = self.ledger.session_counts(session_id)
        total = sum(counts.values())
        return {
            "id": int(s["id"]), "kind": s["kind"], "to": _went_to(s), "layout": _layout(s),
            "into": _into(s["options"]),
            "state": s["state"], "reason": s["reason"],
            "source_id": s["source_id"], "label": s["source_label"],
            "started_at": s["started_at"], "finished_at": s["finished_at"],
            "files": total, "done": counts.get("done", 0), "failed": counts.get("failed", 0),
            "left": total - counts.get("done", 0) - counts.get("skipped", 0),
            "receipt": s["receipt"],
            "folders": self._session_folders(session_id),
            "failures": self._session_failures(session_id),
        }

    def _session_failures(self, session_id: int) -> list[dict]:
        """Each file of a run that could not be copied: its name, where it is on the source,
        why, as a word (`code`, see `_failure_code`) and in the engine's own English
        (`reason`). At most `FAILURES_SHOWN` of them; `failed` counts them all."""
        return [{"file": PurePosixPath(r["src_rel"]).name, "path": r["src_rel"],
                 "code": r["error_code"], "reason": r["error"]}
                for r in self.ledger.failed_items(session_id, FAILURES_SHOWN)]

    def _session_folders(self, session_id: int) -> list[dict]:
        """Where the files of a run are, one line per folder a person would open: the
        inbox folders of the photos, the folder where clips wait to be organized, the
        folder of a card backup. Only files that were copied, checked and named are counted,
        so the numbers are what is really there, not what was planned."""
        folders: dict[tuple[str, str], dict] = {}
        for it in self.ledger.session_files(session_id):
            if it["state"] != "done":
                continue
            path = self._open_folder(it["role"], it["dest_rel"])
            row = folders.setdefault((it["dest_root"], path), {
                "root": it["dest_root"], "path": path, "photos": 0, "videos": 0, "edits": 0,
                "files": 0})
            row["files"] += 1
            if it["kind"] == KIND_PHOTO:
                row["photos"] += 1
            elif it["kind"] == KIND_VIDEO:
                row["videos"] += 1
            elif _is_edit(it["kind"], it["ext"]):
                row["edits"] += 1
        inbox = "/".join(self.settings.folder("inbox")) + "/"
        # The inbox first; then, after an import into a project, its photos before its clips.
        return sorted(folders.values(),
                      key=lambda r: (not r["path"].startswith(inbox),
                                     not r["path"].startswith(inbox) and r["photos"] == 0,
                                     r["path"]))

    def _open_folder(self, role: str, dest_rel: str) -> str:
        """The folder a person opens to find that file, inside its drive."""
        parts = PurePosixPath(dest_rel).parts

        def under(base: tuple[str, ...], more: int = 0) -> str:
            if len(parts) > len(base) + more and parts[:len(base)] == tuple(base):
                return "/".join(parts[:len(base) + more])
            return ""

        # A card backup is one folder. The copy on the backup drive with the import's
        # folders (decision 49) opens where the import's own files do.
        found = under(self.settings.folder("card_backups"), 1) if role == "field_backup" else ""
        if not found:
            inbox = self.settings.folder("inbox")
            found = (under((*inbox, *self.settings.folder("to_cull")))
                     or under((*inbox, *self.settings.folder("to_import"))))
            found = found or under(self._videos_waiting())
        return found or "/".join(parts[:-1])

    def _videos_waiting(self) -> tuple[str, ...]:
        """The folder where clips arrive and wait to be organized, inside the drive."""
        return (*self.settings.folder("videos_inbox"), *self.settings.folder("to_organize"))

    def _find_source(self, session) -> Path:
        source_id = session["source_id"]
        if source_id.startswith("vol:"):
            wanted = source_id[4:]
            for vol in self.adapter.list_volumes():
                if vol.uuid == wanted:
                    return vol.mount_point
            raise SourceGone(f"Put the card {session['source_label']} back in to continue",
                             source=source_id, ui_reason="card_missing")
        root = Path(session["source_root"])
        if not root.is_dir():
            raise SourceGone(f"{root} is not there", source=source_id)
        return root

    def _execute(self, sid: int, source_root: Path, progress: ProgressFn | None,
                 cancel: CancelFn | None) -> dict:
        self._active.add(sid)
        try:
            return self._run_items(sid, source_root, progress, cancel)
        finally:
            self._active.discard(sid)

    def _execute_upload(self, sid: int, source_root: Path, progress: ProgressFn | None,
                        cancel: CancelFn | None,
                        environ: Mapping[str, str] | None = None) -> dict:
        self._active.add(sid)
        try:
            return self._run_upload_items(sid, source_root, progress, cancel, environ)
        finally:
            self._active.discard(sid)

    def _run_upload_items(self, sid: int, source_root: Path, progress: ProgressFn | None,
                          cancel: CancelFn | None,
                          environ: Mapping[str, str] | None = None) -> dict:
        session = self.ledger.get_session(sid)
        api_cfg = self.settings["cloud"]["api"]
        all_items = self.ledger.items(sid)
        todo = [i for i in all_items if i["state"] not in ("done", "skipped")]
        total_files = len(all_items)
        total_bytes = sum(int(i["src_size"]) for i in all_items)
        state = {
            "files_done": total_files - len(todo),
            "bytes_done": sum(int(i["src_size"]) for i in all_items
                              if i["state"] in ("done", "skipped")),
        }
        outcome, reason, why = "completed", "", ""
        failures_in_a_row = 0

        def emit(phase: str, rel: str, extra_bytes: int = 0) -> None:
            if progress:
                progress({"session": sid, "phase": phase, "file": rel,
                          "files_done": state["files_done"], "files_total": total_files,
                          "bytes_done": state["bytes_done"] + extra_bytes,
                          "bytes_total": total_bytes})

        for it in todo:
            if cancel and cancel():
                outcome, reason, why = "cancelled", "stopped by you", "cancelled"
                break
            item_id = int(it["id"])
            try:
                self._check_source(source_root, session["source_id"])
                src = source_root.joinpath(*PurePosixPath(it["src_rel"]).parts)
                filename = PurePosixPath(it["src_rel"]).name
                file_row = self.ledger.get_file(int(it["file_id"]))
                meta_vals = {
                    "capture": file_row["capture"] if file_row else "",
                    "make": file_row["make"] if file_row else "",
                    "model": file_row["model"] if file_row else "",
                }
                self.ledger.update_item(item_id, state="copying",
                                        attempts=int(it["attempts"]) + 1, error="", error_code="")
                sent_so_far = {"n": 0}

                def on_bytes(delta: int) -> None:
                    sent_so_far["n"] += delta
                    emit("upload", it["src_rel"], sent_so_far["n"])

                emit("upload", it["src_rel"], 0)
                result = upload_file(
                    src,
                    filename=filename,
                    size=int(it["src_size"]),
                    api_cfg=api_cfg,
                    meta=meta_vals,
                    opener=self.adapter.open_read,
                    progress=on_bytes,
                    cancel=cancel,
                    environ=environ,
                )
                with self.ledger.tx():
                    self.ledger.set_full_hash(int(it["file_id"]), result.sha256, ALGO)
                    self.ledger.add_copy(
                        int(it["file_id"]),
                        ROLE_CLOUD,
                        it["dest_volume_key"],
                        it["dest_volume_name"],
                        it["dest_root"],
                        result.remote_key,
                        int(it["src_size"]),
                        result.sha256,
                        ALGO,
                        "verified",
                        session_id=sid,
                        item_id=item_id,
                    )
                    self.ledger.update_item(
                        item_id,
                        state="done",
                        dest_rel=result.remote_key,
                        src_hash=result.sha256,
                        dst_hash=result.sha256,
                        error="",
                        error_code="",
                    )
                failures_in_a_row = 0
            except Cancelled:
                self.ledger.update_item(item_id, state="pending", error="stopped by you",
                                        error_code="cancelled")
                outcome, reason, why = "cancelled", "stopped by you", "cancelled"
                break
            except (UploadAuthError, SourceGone, NotPermitted, ConfigError) as exc:
                outcome, reason, why = "interrupted", str(exc), exc.code
                self.ledger.update_item(item_id, state="failed", error=str(exc),
                                        error_code=exc.code)
                break
            except (UploadError, MuninnError, OSError) as exc:
                self.ledger.update_item(item_id, state="failed", error=_describe(exc),
                                        error_code=_failure_code(exc))
                failures_in_a_row += 1
                if failures_in_a_row >= MAX_FAILURES_IN_A_ROW:
                    outcome, why = "interrupted", "failures_in_a_row"
                    reason = (f"{failures_in_a_row} files in a row could not be uploaded: "
                              f"{_describe(exc)}")
                    break
            state["files_done"] += 1
            state["bytes_done"] += int(it["src_size"])
            emit("name", it["src_rel"])

        counts = self.ledger.session_counts(sid)
        if outcome == "completed" and counts.get("failed"):
            outcome, why = "completed_with_errors", "some_failed"
            reason = _count(counts["failed"], "file", "files") + " could not be uploaded"
        receipt = ""
        try:
            receipt = str(self.write_receipt(sid))
        except OSError:
            pass
        self.ledger.finish_session(sid, outcome, reason, receipt)
        info = self.session_info(sid)
        info["reason_code"] = why
        info["card_copy"] = None
        if progress:
            progress({"session": sid, "phase": "finished", "state": outcome, "reason": reason})
        return info

    def _run_items(self, sid: int, source_root: Path, progress: ProgressFn | None,
                   cancel: CancelFn | None) -> dict:
        session = self.ledger.get_session(sid)
        all_items = self.ledger.items(sid)
        todo = [i for i in all_items if i["state"] not in ("done", "skipped")]
        total_files = len(all_items)
        total_bytes = sum(int(i["src_size"]) for i in all_items)
        state = {"files_done": total_files - len(todo),
                 "bytes_done": sum(int(i["src_size"]) for i in all_items
                                   if i["state"] in ("done", "skipped"))}
        outcome, reason, why = "completed", "", ""
        failures_in_a_row = 0

        def emit(phase: str, rel: str, extra_bytes: int = 0) -> None:
            if progress:
                progress({"session": sid, "phase": phase, "file": rel,
                          "files_done": state["files_done"], "files_total": total_files,
                          "bytes_done": state["bytes_done"] + extra_bytes,
                          "bytes_total": total_bytes})

        for it in todo:
            if cancel and cancel():
                outcome, reason, why = "cancelled", "stopped by you", "cancelled"
                break
            try:
                self._copy_item(sid, it, source_root, session["source_id"], emit, cancel)
                failures_in_a_row = 0
            except Cancelled:
                outcome, reason, why = "cancelled", "stopped by you", "cancelled"
                break
            except (SourceGone, DestinationGone, DestinationFull, NotPermitted) as exc:
                # macOS refusing the drive is not one bad file: every next one would be refused.
                outcome, reason, why = "interrupted", str(exc), exc.code
                self.ledger.update_item(int(it["id"]), error=str(exc))
                break
            except (MuninnError, OSError) as exc:
                self.ledger.update_item(int(it["id"]), state="failed", error=_describe(exc),
                                        error_code=_failure_code(exc))
                failures_in_a_row += 1
                if failures_in_a_row >= MAX_FAILURES_IN_A_ROW:
                    outcome, why = "interrupted", "failures_in_a_row"
                    reason = f"{failures_in_a_row} files in a row could not be copied: {_describe(exc)}"
                    break
            state["files_done"] += 1
            state["bytes_done"] += int(it["src_size"])
            emit("name", it["src_rel"])

        counts = self.ledger.session_counts(sid)
        if outcome == "completed" and counts.get("failed"):
            outcome, why = "completed_with_errors", "some_failed"
            reason = _count(counts["failed"], "file", "files") + " could not be copied"
        receipt = ""
        try:
            receipt = str(self.write_receipt(sid))
        except OSError:
            pass
        self.ledger.finish_session(sid, outcome, reason, receipt)
        info = self.session_info(sid)
        info["reason_code"] = why       # the reason as a word, for another language
        info["card_copy"] = self._card_copy(session)
        if progress:
            progress({"session": sid, "phase": "finished", "state": outcome, "reason": reason})
        return info

    def _copy_item(self, sid: int, it, source_root: Path, source_id: str,
                   emit: Callable[..., None], cancel: CancelFn | None) -> None:
        item_id = int(it["id"])
        dest_root = Path(it["dest_root"])
        self._hook("item_start", item=item_id, rel=it["src_rel"])
        # Before every file: is this still the same card, and still the same drive?
        self._check_source(source_root, source_id)
        self._check_dest(dest_root, it["dest_volume_key"])
        src = source_root.joinpath(*PurePosixPath(it["src_rel"]).parts)
        dest_rel = it["dest_rel"]
        dest = dest_root.joinpath(*PurePosixPath(dest_rel).parts)
        temp = temp_name(sid, item_id)
        temp_rel = (PurePosixPath(dest_rel).parent / temp).as_posix()

        # Leftovers of an earlier attempt at this very file.
        if it["temp_rel"]:
            old_temp = dest_root.joinpath(*PurePosixPath(it["temp_rel"]).parts)
            try:
                if os.path.lexists(old_temp):
                    os.unlink(old_temp)
            except OSError as exc:
                raise self._classify(tagged(exc, DESTINATION), source_root, dest_root, source_id)
        if os.path.lexists(dest):
            if it["state"] == "verified" and it["dst_hash"] and verify_existing(
                    dest, it["dst_hash"], int(it["src_size"]), adapter=self.adapter):
                # The run stopped right after naming the file: it is ours and it is whole.
                self._finish_item(sid, it, dest_rel, it["src_hash"], it["dst_hash"])
                return
            if it["adopt"] and self.ledger.find_copy(it["dest_volume_key"], dest_rel) is None:
                try:
                    src_hash, _ = hash_file(src, opener=self.adapter.open_read, cancel=cancel)
                except OSError as exc:
                    raise self._classify(tagged(exc, SOURCE), source_root, dest_root, source_id)
                try:
                    same = verify_existing(dest, src_hash, int(it["src_size"]),
                                           adapter=self.adapter)
                except OSError as exc:
                    raise self._classify(tagged(exc, DESTINATION), source_root, dest_root, source_id)
                if same:
                    self._finish_item(sid, it, dest_rel, src_hash, src_hash)
                    self._hook("item_done", item=item_id, rel=it["src_rel"])
                    return
            # A file is under that name and it is not this one: it is never replaced.
            dest_rel = self._next_free(dest_root, dest_rel)
            dest = dest_root.joinpath(*PurePosixPath(dest_rel).parts)
            temp_rel = (PurePosixPath(dest_rel).parent / temp).as_posix()
        try:
            st = os.stat(src)
        except OSError as exc:
            raise self._classify(tagged(exc, SOURCE), source_root, dest_root, source_id)
        if st.st_size != int(it["src_size"]) or st.st_mtime_ns != int(it["src_mtime_ns"]):
            raise SourceChanged(f"{it['src_rel']} changed on the card since the plan was made")

        self.ledger.update_item(item_id, state="copying", temp_rel=temp_rel, dest_rel=dest_rel,
                                attempts=int(it["attempts"]) + 1, error="", error_code="")
        copied = {"n": 0}

        def on_progress(phase: str, nbytes: int) -> None:
            if phase == "copy":
                copied["n"] += nbytes
                emit("copy", it["src_rel"], copied["n"])
            else:
                emit("check", it["src_rel"], copied["n"])

        def on_verified(digest: str, size: int) -> None:
            self.ledger.update_item(item_id, state="verified", src_hash=digest, dst_hash=digest)

        verify_failures = renames = 0
        while True:
            copied["n"] = 0
            try:
                result = copy_verified(
                    src, dest, adapter=self.adapter, temp=temp, progress=on_progress,
                    cancel=cancel, on_verified=on_verified,
                    hook=lambda stage, path: self._hook(stage, item=item_id, rel=it["src_rel"],
                                                        path=str(path)))
                break
            except VerifyError:
                # A copy that does not read back identical is thrown away and made again.
                verify_failures += 1
                self.ledger.update_item(item_id, state="copying", src_hash="", dst_hash="")
                if verify_failures >= VERIFY_ATTEMPTS:
                    raise
            except DestinationExists:
                # Something took the name since the plan: never replace it, take the next name.
                renames += 1
                if renames > 50:
                    raise
                dest_rel = self._next_free(dest_root, dest_rel)
                dest = dest_root.joinpath(*PurePosixPath(dest_rel).parts)
                self.ledger.update_item(item_id, dest_rel=dest_rel, state="copying",
                                        temp_rel=(PurePosixPath(dest_rel).parent / temp).as_posix())
            except OSError as exc:
                raise self._classify(exc, source_root, dest_root, source_id)
        self._finish_item(sid, it, dest_rel, result.src_hash, result.dst_hash)
        self._hook("item_done", item=item_id, rel=it["src_rel"])

    def _finish_item(self, sid: int, it, dest_rel: str, src_hash: str, dst_hash: str) -> None:
        with self.ledger.tx():
            self.ledger.update_item(int(it["id"]), state="done", src_hash=src_hash,
                                    dst_hash=dst_hash, temp_rel="", dest_rel=dest_rel, error="",
                                    error_code="")
            self.ledger.set_full_hash(int(it["file_id"]), src_hash, ALGO)
            self.ledger.add_copy(int(it["file_id"]), it["role"], it["dest_volume_key"],
                                 it["dest_volume_name"], it["dest_root"], dest_rel,
                                 int(it["src_size"]), dst_hash, ALGO, "verified", sid,
                                 int(it["id"]),
                                 root_rel=self._inside(it["dest_root"], it["dest_volume_key"]))

    @staticmethod
    def _next_free(dest_root: Path, dest_rel: str) -> str:
        p = PurePosixPath(dest_rel)
        head, _, tail = p.name.partition(".")
        n = 2
        while True:
            name = f"{head}-{n}" + (f".{tail}" if tail else "")
            candidate = (p.parent / name).as_posix()
            if not os.path.lexists(dest_root.joinpath(*PurePosixPath(candidate).parts)):
                return candidate
            n += 1

    # ---- guards --------------------------------------------------------------------

    @staticmethod
    def _alive(root: Path) -> bool:
        try:
            os.listdir(root)
            return True
        except OSError as exc:
            if refused(exc):
                raise not_permitted(exc, root, step="check the drive") from exc
            return False

    def _check_source(self, source_root: Path, source_id: str) -> None:
        if not self._alive(source_root):
            raise SourceGone("The card was disconnected. Put it back in and continue.",
                             source=source_id, ui_reason="card_missing")
        if source_id.startswith("vol:"):
            vol = self.adapter.volume_for_path(source_root)
            if vol is None or vol.uuid != source_id[4:]:
                # Another card only when one is seen there; anything else stays unsaid.
                raise SourceGone("A different card is in the reader. Put the first one back in.",
                                 source=source_id,
                                 **({"ui_reason": "wrong_card"} if vol is not None else {}))

    def _check_dest(self, dest_root: Path, volume_key: str) -> None:
        if not self._alive(dest_root):
            raise DestinationGone(f"{dest_root.name or dest_root} was disconnected. "
                                  f"Plug it back in and continue.")
        if volume_key:
            vol = self.adapter.volume_for_path(dest_root)
            if vol is None or vol.key != volume_key:
                raise DestinationGone(f"{dest_root.name or dest_root} is not the drive this run "
                                      f"started on. Nothing more was written.",
                                      ui_reason="wrong_destination")

    def _classify(self, exc: OSError, source_root: Path, dest_root: Path,
                  source_id: str = "") -> Exception:
        """Tell a pulled drive from one bad file, and both from macOS saying no."""
        if refused(exc):
            return not_permitted(exc, step="copy")
        if exc.errno == errno.ENOSPC:
            return DestinationFull("The destination drive is full")
        if not self._alive(source_root):
            return SourceGone("The card was disconnected. Put it back in and continue.",
                              ui_reason="card_missing")
        if not self._alive(dest_root):
            return DestinationGone(f"{dest_root.name or dest_root} was disconnected. "
                                   f"Plug it back in and continue.")
        if exc.errno == errno.EROFS:
            return DestinationGone("The destination drive became read-only")
        return exc

    def _hook(self, stage: str, **ctx) -> None:
        if self.hook:
            self.hook(stage, ctx)

    @contextmanager
    def _lock(self) -> Iterator[None]:
        """Only one run at a time per data folder."""
        self.data_dir.mkdir(parents=True, exist_ok=True)
        path = self.data_dir / LOCK_FILE
        for _ in range(2):
            try:
                fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
                os.write(fd, str(os.getpid()).encode())
                os.close(fd)
                break
            except FileExistsError:
                try:
                    pid = int(path.read_text().strip() or "0")
                except (OSError, ValueError):
                    pid = 0
                if pid and pid != os.getpid() and self.adapter.pid_alive(pid):
                    raise Busy("Another import is running")
                try:
                    os.unlink(path)       # left behind by a run that died
                except OSError:
                    pass
        else:
            raise Busy("Another import is running")
        try:
            yield
        finally:
            try:
                os.unlink(path)
            except OSError:
                pass

    # ---- receipts ------------------------------------------------------------------

    def write_receipt(self, session_id: int) -> Path:
        """One CSV per run: every file, from where, to where, its checksum."""
        s = self.ledger.get_session(session_id)
        folder = self.data_dir / RECEIPTS_DIR
        folder.mkdir(parents=True, exist_ok=True)
        try:        # the day on this computer's clock, not the UTC day of the ledger
            day = datetime.fromisoformat(s["started_at"]).astimezone().date().isoformat()
        except ValueError:
            day = s["started_at"][:10]
        kind = ("cloud upload" if s["kind"] == MODE_CLOUD_UPLOAD
                else "field backup" if s["kind"] == MODE_BACKUP else "import")
        path = folder / f"{day} {s['source_label']} {kind} {session_id}.csv"
        tmp = path.with_suffix(".csv.tmp")
        with open(tmp, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["file", "from", "to", "bytes", "sha256", "state", "note"])
            for it in self.ledger.items(session_id):
                w.writerow([PurePosixPath(it["src_rel"]).name,
                            f"{s['source_label']}/{it['src_rel']}",
                            f"{it['dest_volume_name'] or Path(it['dest_root']).name}/{it['dest_rel']}",
                            it["src_size"], it["dst_hash"], it["state"], it["error"]])
        os.replace(tmp, path)
        return path

    # ---- safe to format ------------------------------------------------------------

    def safe_to_format(self, scan: Scan) -> dict:
        """Is every file of this card safe somewhere else? Says "no" whenever it cannot prove it.

        "Safe" needs, for every photo and clip on the card, either your recorded
        decision not to keep it, or both of these (decision 34):

        - a copy that was read back and compared when the card was brought in, on the
          working drive;
        - a checked copy of the card as it is on the backup drive, which is another
          drive, seen there right now.

        What happens to a file on the working drive after it was brought in (a cull, a
        move, an edit) does not change the answer. The copy on the backup drive is the
        one nobody works on, and it is the one that is looked at again. A recorded copy
        on a backup drive that is not connected does not count, unless the settings say
        to trust recent checks.
        """
        trust_days = int(self.settings["safe_to_format"].get("trust_recorded_days") or 0)
        report: dict = {"safe": False, "reasons": [], "why": [],
                        "counts": {"on_card": 0, "kept": 0, "not_kept": 0, "never_imported": 0,
                                   "unreadable": 0, "unrecognised": 0, "no_working_copy": 0,
                                   "no_second_copy": 0, "backup_away": 0, "quick_look": 0,
                                   "covered": 0}}
        counts = report["counts"]
        mounted = self._mounted_roots()
        places = {d["role"]: {"role": d["role"], "name": d["name"], "connected": d["connected"],
                              "files": 0} for d in self.drives_status()}
        spec = self.settings["backup_drive"]
        here = self._backup_key()           # connected now, and not the working drive
        known = here or ("uuid:" + spec["uuid"] if spec.get("uuid") else "")
        # Away, and known by its disk ID: its recorded copies can be trusted for a while,
        # when the settings say so.
        backup_key = here or (known if trust_days > 0 else "")
        # The backup drive is not connected: said apart, for the files it holds a copy of.
        away = (self.settings.has_backup_drive() and not here
                and not places.get("backup", {}).get("connected"))

        def on_backup(copy) -> bool:
            if known:
                return copy["volume_key"] == known
            if spec.get("path"):        # a backup drive given as a folder, away now
                return Path(copy["root"]) == Path(spec["path"]).expanduser()
            return bool(spec.get("name")) and copy["volume_name"] == spec["name"]
        examples: dict[str, list[str]] = {"never_imported": [], "no_working_copy": [],
                                          "no_second_copy": [], "unrecognised": [],
                                          "quick_look": []}
        # Files with no checked first copy that are on the working drive all the same,
        # known by a quick look: said apart from the ones that were never brought in.
        quick = {"never_imported": 0, "no_working_copy": 0, "no_second_copy": 0,
                 "backup_away": 0}
        # Photos and clips, plus anything Muninn has no rule for: a file it would never
        # import must not be forgotten when the card is wiped.
        for f in [*scan.primaries, *scan.unrecognised]:
            counts["on_card"] += 1
            if not f.quick_fp:
                counts["unreadable"] += 1
                continue
            row = self.ledger.find_file(f.quick_fp, f.size)
            if row is None:
                bucket = "unrecognised" if f.unrecognised else "never_imported"
                counts[bucket] += 1
                _note(examples[bucket], f.rel)
                continue
            if row["decision"] in ("cleared", "left_out"):
                counts["not_kept"] += 1
                continue
            every = self.ledger.copies_of(int(row["id"]))
            copies = [c for c in every if c["role"] in ("working", "field_backup")]
            # The first copy: proven when the card was brought in, on a drive that is not
            # the backup drive. Where the file went since is not looked at.
            first = any(self._was_checked(c, row) for c in copies if not on_backup(c))
            # The second copy: the card as it is, on the backup drive, seen right now.
            second = bool(backup_key) and any(
                c["role"] == "field_backup" and c["volume_key"] == backup_key
                and self._copy_counts(c, row, mounted, trust_days) for c in copies)
            if first and "working" in places:
                places["working"]["files"] += 1
            if second and "backup" in places:
                places["backup"]["files"] += 1
            if not first and not second:
                bucket = "never_imported"
            elif not first:
                bucket = "no_working_copy"
            elif not second:
                bucket = "no_second_copy"
            else:
                bucket = "covered"
            counts[bucket] += 1
            # It was on the working drive before Muninn: recognised by a sample of its
            # content, never compared in full (decision 15). Not a checked copy, and not
            # a photo that was never brought in either.
            by_look = not first and any(
                c["role"] == "seeded" and c["state"] == "unverified" and not on_backup(c)
                for c in every)
            if by_look:
                counts["quick_look"] += 1
                quick[bucket] += 1
                _note(examples["quick_look"], f.rel)
            unseen = not second and away and any(
                c["role"] == "field_backup" and on_backup(c) and self._was_checked(c, row)
                for c in copies)
            if bucket == "no_second_copy" and unseen:
                counts["backup_away"] += 1      # part of no_second_copy: the copy cannot be seen
            if by_look and not second:
                # It is on the working drive, so what the backup drive lacks is said for
                # it too, with the files that were imported.
                quick["backup_away" if unseen else "no_second_copy"] += 1
            if bucket != "never_imported":
                counts["kept"] += 1
            if bucket != "covered":
                _note(examples[bucket], f.rel)
        # One line per drive of the settings: the working drive, then the backup drive when
        # there is one. `files` of `of`: how many of the card's files to keep have their
        # checked copy there.
        keep = counts["on_card"] - counts["not_kept"]
        report["places"] = [{**p, "of": keep} for p in places.values()]
        report["examples"] = examples

        def because(code: str, count: int, sentence: str) -> None:
            # The sentence is for people who read English; the code and the number let an
            # interface say the same thing in another language. One of each, same order.
            report["reasons"].append(sentence)
            report["why"].append({"code": code, "count": count})

        if scan.warnings or counts["unreadable"]:
            n = counts["unreadable"] or len(scan.warnings)
            because("unreadable", n, _count(n, "file", "files") + " on the card could not be read")
        never = counts["never_imported"] - quick["never_imported"]
        if never:
            because("never_imported", never, _count(
                never, "photo or video on this card has",
                "photos or videos on this card have") + " no checked copy")
        if counts["quick_look"]:
            because("quick_look", counts["quick_look"], _count(
                counts["quick_look"], "file was", "files were")
                + " already on the working drive, recognised by a quick look and not yet"
                  " compared in full with the card")
        if counts["unrecognised"]:
            because("unrecognised", counts["unrecognised"], _count(
                counts["unrecognised"], "file on this card is of a kind Muninn does not know and was",
                "files on this card are of a kind Muninn does not know and were") + " not imported")
        if not counts["on_card"]:
            because("empty_card", 0, "No photos or videos were found on this card")
        only_backup = counts["no_working_copy"] - quick["no_working_copy"]
        if only_backup:
            because("no_working_copy", only_backup, _count(
                only_backup, "file is on the backup drive and was",
                "files are on the backup drive and were") + " never brought onto the working drive")
        missing = counts["no_second_copy"] - counts["backup_away"] + quick["no_second_copy"]
        if missing:
            because("no_second_copy", missing, _count(missing, "file has", "files have")
                    + " no checked copy on the backup drive")
        unseen = counts["backup_away"] + quick["backup_away"]
        if unseen:
            because("backup_away", unseen, _count(unseen, "file was", "files were")
                    + " copied to the backup drive, which is not connected")
        report["safe"] = (not report["reasons"]
                          and counts["covered"] + counts["not_kept"] == counts["on_card"])
        # What an interface shows as "Safe copies, N of 2". Two means safe, nothing less.
        # One means every file of the card was checked on the working drive.
        first_done = (counts["on_card"] > 0 and not scan.warnings and counts["covered"]
                      + counts["no_second_copy"] + counts["not_kept"] == counts["on_card"])
        report["copies"] = 2 if report["safe"] else 1 if first_done else 0
        return report

    @staticmethod
    def _was_checked(copy, file_row) -> bool:
        """A copy that was read back and found identical to the card's file. It still
        counts after the file moved, and stops counting once a later reading found it
        damaged."""
        if not copy["verified_at"] or not copy["hash"] or copy["state"] == "failed":
            return False
        return not file_row["full_hash"] or copy["hash"] == file_row["full_hash"]

    def _mounted_roots(self) -> dict[str, Path]:
        """volume key -> where that drive is mounted now."""
        return {v.key: v.mount_point for v in self.adapter.list_volumes()}

    def _copy_counts(self, copy, file_row, mounted: dict[str, Path], trust_days: int) -> bool:
        """A copy counts when it was checked by checksum and can be seen right now."""
        if copy["state"] != "verified" or not copy["verified_at"] or not copy["hash"]:
            return False
        if file_row["full_hash"] and copy["hash"] != file_row["full_hash"]:
            return False
        root = self._copy_root(copy, mounted)
        if root is not None:
            target = root.joinpath(*PurePosixPath(copy["rel"]).parts)
            try:
                return os.stat(target).st_size == int(copy["size"])
            except OSError:
                return False
        if trust_days > 0:
            try:
                checked = datetime.fromisoformat(copy["checked_at"] or copy["verified_at"])
            except ValueError:
                return False
            return datetime.now(timezone.utc) - checked <= timedelta(days=trust_days)
        return False

    def _inside(self, root: str | Path, key: str) -> str:
        """Where a folder sits inside its drive: "" for the drive's own top folder."""
        memo_key = (str(root), key)
        if memo_key in self._inside_memo:
            return self._inside_memo[memo_key]
        mount = self._mounted_roots().get(key) if key.startswith("uuid:") else None
        if mount is None:
            return ""
        try:
            rel = Path(os.path.realpath(root)).relative_to(Path(os.path.realpath(mount))).as_posix()
        except ValueError:
            rel = ""
        self._inside_memo[memo_key] = "" if rel == "." else rel
        return self._inside_memo[memo_key]

    def _copy_root(self, copy, mounted: dict[str, Path]) -> Path | None:
        """Where the drive of that copy is now, or None when it is not connected."""
        key = copy["volume_key"]
        if key.startswith("uuid:"):
            mount = mounted.get(key)
            if mount is None:
                return None
            # The folder may sit inside the drive, and the drive may be mounted elsewhere
            # than last time: the folder is found from where the drive is now.
            inside = copy["root_rel"]
            if inside:
                return mount.joinpath(*PurePosixPath(inside).parts)
            root = Path(copy["root"])       # rows written before root_rel existed
            return root if mount in root.parents else mount
        root = Path(copy["root"])
        if not root.is_dir():
            return None
        vol = self.adapter.volume_for_path(root)
        return root if vol is not None and vol.key == key else None

    # ---- checking copies that already exist ----------------------------------------

    def verify_session(self, session_id: int, progress: ProgressFn | None = None) -> dict:
        """Read every copy of a run again and compare it with its recorded checksum."""
        mounted = self._mounted_roots()
        ok = bad = missing = 0
        rows = self.ledger.db.execute("SELECT * FROM copies WHERE session_id=? ORDER BY id",
                                      (session_id,)).fetchall()
        for n, c in enumerate(rows, 1):
            root = self._copy_root(c, mounted)
            target = root.joinpath(*PurePosixPath(c["rel"]).parts) if root else None
            now = self.ledger.clock()
            if target is None or not os.path.lexists(target):
                missing += 1
                if root is not None:
                    self.ledger.update_copy(int(c["id"]), state="missing", checked_at=now)
            elif c["hash"] and verify_existing(target, c["hash"], int(c["size"]),
                                               adapter=self.adapter):
                ok += 1
                self.ledger.update_copy(int(c["id"]), state="verified", checked_at=now,
                                        verified_at=now)
            else:
                bad += 1
                self.ledger.update_copy(int(c["id"]), state="failed", checked_at=now)
            if progress:
                progress({"phase": "verify", "done": n, "total": len(rows)})
        return {"session": session_id, "ok": ok, "bad": bad, "missing": missing}

    def confirm_copies(self, scan: Scan, progress: ProgressFn | None = None,
                       cancel: CancelFn | None = None) -> dict:
        """Check, byte for byte, copies the ledger only knows by their content sample.

        That is the case of photos that were on the working drive before Muninn
        existed. The card's file and the copy are both read in full; when the
        checksums are equal the copy becomes a verified one. A copy that is there and
        is not the card's file stops counting as one, so the card offers its file again
        as new: nothing on the drive is touched. A copy that is no longer where it was
        is left for `reconcile` to find.
        """
        mounted = self._mounted_roots()
        confirmed = different = 0
        read: dict[int, str] = {}       # the card's files read in full here, once each
        todo = []
        for f in scan.primaries:
            row = self.ledger.find_file(f.quick_fp, f.size) if f.quick_fp else None
            if row is None:
                continue
            for c in self.ledger.copies_of(int(row["id"])):
                if c["state"] == "unverified" and self._copy_root(c, mounted) is not None:
                    todo.append((f, row, c))
        if progress and todo:
            progress({"phase": "verify", "done": 0, "total": len(todo)})
        for n, (f, row, c) in enumerate(todo, 1):
            if cancel and cancel():
                raise Cancelled("stopped")
            root = self._copy_root(c, mounted)
            target = root.joinpath(*PurePosixPath(c["rel"]).parts)
            digest = row["full_hash"] or read.get(int(row["id"]), "")
            try:
                if not digest:
                    digest, _ = hash_file(f.path, opener=self.adapter.open_read, cancel=cancel)
                    read[int(row["id"])] = digest
                same = verify_existing(target, digest, f.size, adapter=self.adapter,
                                       cancel=cancel)
            except OSError as exc:
                # A drive pulled in the middle is not "a different file": say which went.
                told = self._classify(exc, Path(scan.source.root), root, scan.source.id)
                if told is exc:
                    raise
                raise told from exc
            if not same and not self._alive(root):
                raise DestinationGone(f"{root.name or root} was disconnected. "
                                      f"Plug it back in and compare again.")
            now = self.ledger.clock()
            if same:
                with self.ledger.tx():
                    self.ledger.set_full_hash(int(row["id"]), digest, ALGO)
                    self.ledger.update_copy(int(c["id"]), state="verified", hash=digest,
                                            hash_algo=ALGO, verified_at=now, checked_at=now,
                                            role="working" if c["role"] == "seeded" else c["role"])
                confirmed += 1
            elif c["role"] == "seeded" and os.path.lexists(target):
                # There, and not the card's file: it was only ever taken for it. A copy
                # that was checked when the card was brought in is never taken away
                # here: what happened to it since is not this comparison's to judge.
                self.ledger.update_copy(int(c["id"]), state="failed", checked_at=now)
                different += 1
            if progress:
                progress({"phase": "verify", "done": n, "total": len(todo), "file": f.rel})
        return {"looked_at": len(todo), "confirmed": confirmed, "different": different}

    def mark_left_out(self, scan: Scan, rels: list[str]) -> int:
        """Record that you chose not to keep these files, so they stop blocking the card."""
        wanted = set(rels)
        n = 0
        with self.ledger.tx():
            for f in scan.files:
                if f.rel in wanted and (f.is_primary or f.unrecognised) and f.quick_fp:
                    fid = self.ledger.upsert_file(f)
                    self.ledger.record_sighting(fid, scan.source.id, f.rel, f.mtime_ns)
                    if self.ledger.status_of(fid) != "imported":
                        self.ledger.set_decision(fid, "left_out")
                        n += 1
        return n

    # ---- after the cull ------------------------------------------------------------

    def reconcile(self, progress: ProgressFn | None = None) -> dict:
        """Find working copies that moved (Lightroom's Move, a rename) and read them again.

        A file is recognised by its content, wherever it went and whatever it is
        called now. One found in the "To delete" folder counts as cleared by you.
        One found nowhere is marked missing and listed apart: it is never assumed
        to have been thrown away.
        """
        root, vol = self.working_drive()
        key = vol.key if vol else ""
        rows = self.ledger.db.execute(
            "SELECT c.*, f.quick_fp AS quick_fp, f.full_hash AS file_hash, f.kind AS file_kind,"
            " f.ext AS file_ext FROM copies c"
            " JOIN files f ON f.id=c.file_id WHERE c.role IN ('working','seeded')"
            " AND c.volume_key=? AND c.state IN ('verified','unverified','missing')", (key,)).fetchall()
        gone = [c for c in rows
                if not os.path.lexists(root.joinpath(*PurePosixPath(c["rel"]).parts))]
        gone_ids = {int(c["id"]) for c in gone}
        result = {"checked": len(rows), "moved": 0, "cleared": 0, "missing": 0, "back": 0}
        for c in rows:
            if c["state"] == "missing" and int(c["id"]) not in gone_ids:
                self.ledger.update_copy(int(c["id"]), state="verified" if c["hash"] else "unverified")
                result["back"] += 1
        if not gone:
            return result
        by_size: dict[int, list] = {}
        for c in gone:
            by_size.setdefault(int(c["size"]), []).append(c)
        to_delete = "/".join((*self.settings.folder("inbox"), *self.settings.folder("to_delete")))
        found: dict[int, str] = {}
        for rel in self._working_files(root, key):
            target = root.joinpath(*PurePosixPath(rel).parts)
            try:
                size = os.stat(target).st_size
            except OSError:
                continue
            candidates = [c for c in by_size.get(size, []) if int(c["id"]) not in found]
            if not candidates:
                continue
            try:
                fp = quick_fingerprint(target, size, self.adapter.open_read)
            except OSError:
                continue
            for c in candidates:
                if c["quick_fp"] == fp:
                    found[int(c["id"])] = rel
                    break
        now = self.ledger.clock()
        for c in gone:
            rel = found.get(int(c["id"]))
            if rel is None and _is_edit(c["file_kind"], c["file_ext"]):
                # A photo app writes an edit file (an XMP) again at each change: its older
                # content being gone is not a loss.
                self.ledger.update_copy(int(c["id"]), state="replaced", checked_at=now)
                continue
            if rel is None:
                self.ledger.update_copy(int(c["id"]), state="missing", checked_at=now)
                result["missing"] += 1
                continue
            target = root.joinpath(*PurePosixPath(rel).parts)
            whole = bool(c["file_hash"]) and verify_existing(
                target, c["file_hash"], int(c["size"]), adapter=self.adapter)
            if rel.startswith(to_delete + "/"):
                with self.ledger.tx():
                    self.ledger.update_copy(int(c["id"]), rel=rel, state="cleared", checked_at=now)
                    self.ledger.set_decision(int(c["file_id"]), "cleared")
                result["cleared"] += 1
            else:
                self.ledger.update_copy(
                    int(c["id"]), rel=rel, checked_at=now,
                    state="verified" if whole else "unverified",
                    verified_at=now if whole else c["verified_at"])
                result["moved"] += 1
        return result

    def _working_files(self, root: Path, volume_key: str = "") -> Iterator[str]:
        """Files in the two inboxes and in every project folder of the working drive:
        those that lie where the settings put project folders now, and those the
        ledger read or made under an earlier name of the settings.
        With no project folders in the settings, a file that left an inbox can be
        anywhere: every folder at the top of the drive is looked at, except the card
        backups."""
        backups = root.joinpath(*self.settings.folder("card_backups"))
        spots = [root.joinpath(*self.settings.folder("inbox")),
                 root.joinpath(*self.settings.folder("videos_inbox"))]
        if self.settings["folders"]["project_folders"]:
            ways = any_month_folder_levels(self.settings["folders"]["month_folder"])
            names = {*self._project_folders(root, ways), *self.ledger.learned(volume_key)}
            spots += [root.joinpath(*name.split("/")) for name in sorted(names)]
            # Each folder once, and not again as part of a folder it lies in.
            spots = [s for i, s in enumerate(spots)
                     if s not in spots[:i] and s != backups and backups not in s.parents
                     and not any(o in s.parents for o in spots)]
        else:
            try:
                for name in sorted(os.listdir(root)):
                    here = root / name
                    if (name.startswith(".") or here in spots or here == backups
                            or not here.is_dir()):
                        continue
                    spots.append(here)
            except OSError:
                return
        for spot in spots:
            for dirpath, dirnames, filenames in os.walk(spot):
                dirnames[:] = [d for d in dirnames if not d.startswith(".")
                               and Path(dirpath, d) != backups]
                for name in filenames:
                    if name.startswith("."):
                        continue
                    yield Path(dirpath, name).relative_to(root).as_posix()

    def clear_rest(self) -> dict:
        """Move what is left in To Cull to To delete. Nothing is erased: you empty that folder."""
        root, vol = self.working_drive()
        key = vol.key if vol else ""
        inbox = self.settings.folder("inbox")
        cull_rel = "/".join((*inbox, *self.settings.folder("to_cull")))
        delete_rel = "/".join((*inbox, *self.settings.folder("to_delete")))
        cull_dir = root.joinpath(*PurePosixPath(cull_rel).parts)
        moved = 0
        with self._lock():
            self._check_dest(root, key)
            if not cull_dir.is_dir():
                return {"moved": 0, "to": delete_rel}
            for dirpath, dirnames, filenames in os.walk(cull_dir):
                dirnames[:] = sorted(d for d in dirnames if not d.startswith("."))
                for name in sorted(filenames):
                    if name.startswith("."):
                        continue
                    src = Path(dirpath, name)
                    rel = src.relative_to(root).as_posix()
                    inside = src.relative_to(cull_dir).as_posix()
                    new_rel = f"{delete_rel}/{inside}"
                    dest = root.joinpath(*PurePosixPath(new_rel).parts)
                    if os.path.lexists(dest):
                        new_rel = self._next_free(root, new_rel)
                        dest = root.joinpath(*PurePosixPath(new_rel).parts)
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    self.adapter.rename_noreplace(src, dest)
                    moved += 1
                    copy = self.ledger.find_copy(key, rel)
                    if copy is not None:
                        with self.ledger.tx():
                            self.ledger.update_copy(int(copy["id"]), rel=new_rel, state="cleared",
                                                    checked_at=self.ledger.clock())
                            self.ledger.set_decision(int(copy["file_id"]), "cleared")
        return {"moved": moved, "to": delete_rel}

    # ---- the inbox, with no card connected ----------------------------------------------

    def overview(self, look: bool = True, progress: ProgressFn | None = None) -> dict:
        """What waits in the inbox, with no card connected.

        Reads the working drive and writes nothing on it. With ``look`` it first finds
        the files that moved since the last time (``reconcile``), which only updates the
        ledger.
        """
        out: dict = {
            "working": {"name": self.settings["working_drive"].get("name")
                        or self.settings["working_drive"].get("path") or "",
                        "connected": False, "problem_code": "", "root": ""},
            "moved": None, "inbox": None, "videos_inbox": None, "sorted": None, "projects": [],
        }
        try:
            root, vol = self.working_drive()
        except MuninnError as exc:
            out["working"]["problem_code"] = exc.code
            return out
        key = vol.key if vol else ""
        out["working"].update(connected=True, root=str(root))
        if vol is not None and vol.name:
            out["working"]["name"] = vol.name
        if look:
            out["moved"] = self.reconcile(progress)

        def held(parts: tuple[str, ...]) -> dict:
            """What a folder holds now, and the days its files were taken."""
            days = self.ledger.db.execute(
                "SELECT MIN(f.capture) AS a, MAX(f.capture) AS b FROM copies c JOIN files f"
                " ON f.id=c.file_id WHERE c.volume_key=? AND c.role IN ('working','seeded')"
                " AND c.state IN ('verified','unverified','cleared') AND f.capture<>''"
                " AND f.kind IN ('photo','video') AND substr(c.rel, 1, ?)=?",
                (key, len("/".join(parts)) + 1, "/".join(parts) + "/")).fetchone()
            return {"path": "/".join(parts), **_count_media(root.joinpath(*parts)),
                    "from": (days["a"] or "")[:10], "to": (days["b"] or "")[:10]}

        inbox = self.settings.folder("inbox")
        folders = [{"key": name, **held((*inbox, *self.settings.folder(name)))}
                   for name in ("to_cull", "to_import", "to_delete")]
        waiting = folders[0]["photos"] + folders[1]["photos"]
        out["inbox"] = {"path": "/".join(inbox), "folders": folders, "photos": waiting,
                        "videos": folders[0]["videos"] + folders[1]["videos"]}
        # The clips that wait to be organized, counted from what is in the folder now.
        out["videos_inbox"] = held(self._videos_waiting())
        out["sorted"] = self._sorted(key, folders)
        out["projects"] = self._projects_with_new_files(root) if self.settings.asks_where() else []

        return out

    def _sorted(self, key: str, folders: list[dict]) -> dict:
        """How far the cull is, for the imports that still have photos in the inbox, or
        for the last import when the inbox is empty: how many photos wait, how many were
        kept (they left the inbox for a month folder), how many were cleared."""
        inbox = "/".join(self.settings.folder("inbox")) + "/"
        waiting_in = tuple(f["path"] + "/" for f in folders if f["key"] != "to_delete")
        rows = self.ledger.db.execute(
            "SELECT i.session_id, i.dest_rel, c.rel, c.state, f.kind, f.decision, s.options"
            " FROM items i JOIN copies c ON c.item_id=i.id JOIN files f ON f.id=i.file_id"
            " JOIN sessions s ON s.id=i.session_id WHERE s.kind=? AND i.role='working'"
            " AND i.state='done' AND c.volume_key=? AND f.kind IN ('photo','video')"
            " ORDER BY i.session_id", (MODE_CLEAN, key)).fetchall()
        by_run: dict[int, list] = {}
        for r in rows:
            # An import into a project has its own row on the home screen, not this one.
            if not _into(r["options"]):
                by_run.setdefault(int(r["session_id"]), []).append(r)

        def waits(r) -> bool:
            return r["state"] in ("verified", "unverified") and r["rel"].startswith(waiting_in)

        chosen = [sid for sid, items in by_run.items() if any(waits(r) for r in items)]
        open_ = bool(chosen)
        if not chosen and by_run:
            chosen = [max(by_run)]
        out = {"imports": len(chosen), "open": open_, "waiting": 0, "kept": 0, "cleared": 0,
               "missing": 0, "videos": 0, "folders": []}
        homes: dict[str, int] = {}
        for sid in chosen:
            for r in by_run[sid]:
                if r["kind"] == KIND_VIDEO:
                    out["videos"] += r["state"] in ("verified", "unverified")
                elif not r["dest_rel"].startswith(inbox):
                    continue
                elif r["state"] == "cleared" or r["decision"] == "cleared":
                    out["cleared"] += 1
                elif r["state"] == "missing":
                    out["missing"] += 1
                elif waits(r):
                    out["waiting"] += 1
                elif r["state"] in ("verified", "unverified") and not r["rel"].startswith(inbox):
                    out["kept"] += 1
                    home = str(PurePosixPath(r["rel"]).parent)
                    homes[home] = homes.get(home, 0) + 1
        out["folders"] = [{"path": p, "photos": n} for p, n in sorted(homes.items())]
        return out

    # ---- importing into a project ---------------------------------------------------------

    def projects(self, folder: str = "") -> dict:
        """The project folders of the working drive, for "Which project?": those a name of
        the settings gives and those an import went into, the last imported into first,
        then the newest made. Each with where an import would put its photos and clips.
        With ``folder`` (one chosen in Finder, say), that folder alone. Writes nothing."""
        root, _ = self.working_drive()
        imports = self._project_imports()
        if folder:
            return {"root": str(root),
                    "projects": [self._target(root, self._inside_drive(root, folder), imports)]}
        names: set[str] = set()
        if self.settings["folders"]["project_folders"]:
            names.update(self._project_folders(
                root, any_month_folder_levels(self.settings["folders"]["month_folder"])))
        names.update(rel for rel in imports if root.joinpath(*rel.split("/")).is_dir())
        entries = [self._target(root, rel, imports) for rel in names]

        def made(entry: dict) -> float:
            try:
                st = os.stat(root.joinpath(*entry["folder"].split("/")))
            except OSError:
                return 0.0
            return float(getattr(st, "st_birthtime", st.st_mtime))

        entries.sort(key=lambda e: (e["last_import"], made(e), e["folder"]), reverse=True)
        return {"root": str(root), "projects": entries}

    def project_done(self, folder: str, done: bool = True) -> dict:
        """"Mark as done" on a project of the home screen: its row goes away until the
        next import into it brings it back. ``done=False`` (Undo) puts it back as it was.
        Only the ledger changes: nothing on the drive."""
        folder = "/".join(PurePosixPath(str(folder or "").strip("/")).parts)
        if not folder:
            raise ConfigError("No project folder was given", ui_reason="project_required")
        key = f"project_done:{folder}"
        with self.ledger.tx():
            if done:
                last = self.ledger.db.execute("SELECT MAX(id) AS n FROM sessions").fetchone()["n"]
                self.ledger.set_note(f"project_done_before:{folder}", self.ledger.note(key))
                self.ledger.set_note(key, str(last or 0))
            else:
                self.ledger.set_note(key, self.ledger.note(f"project_done_before:{folder}"))
        return {"folder": folder, "done": done}

    def _inside_drive(self, root: Path, folder: str) -> str:
        """A folder of the working drive, given as a path inside it or as a full path, as
        a path inside it. Refused: a folder elsewhere, the drive itself, one that is not
        there, and the inboxes and the card backups or anything inside them."""
        text = str(folder or "").strip()
        given = Path(text)
        if given.is_absolute():
            try:
                parts = Path(os.path.realpath(given)).relative_to(os.path.realpath(root)).parts
            except ValueError:
                raise ConfigError(f"{text} is not on the working drive",
                                  ui_reason="project_invalid") from None
        else:
            parts = PurePosixPath(text).parts
        if not parts or any(p in ("", ".", "..") or p.startswith("/") for p in parts):
            raise ConfigError(f"{text or 'No folder'} is not a folder of the working drive",
                              ui_reason="project_invalid" if text else "project_required")
        rel = "/".join(parts)
        for key in ("inbox", "videos_inbox", "card_backups"):
            own = self.settings.folder(key)
            if tuple(parts[:len(own)]) == tuple(own):
                raise ConfigError(f"{rel} is one of Muninn's own folders, not a project",
                                  ui_reason="project_reserved")
        if not root.joinpath(*parts).is_dir():
            raise ConfigError(f"There is no folder called {rel} on the working drive",
                              ui_reason="project_missing")
        return rel

    def _target(self, root: Path, folder: str, imports: dict) -> dict:
        """Where an import into that folder puts its photos and its clips, as paths inside
        the folder. The photos wait in a Photos Inbox at its top (``folders.inbox``),
        to be culled from there, in the same To Cull and To Import folders as the main
        inbox (decision 57): ``photos`` is its To Cull folder and ``inbox`` the Photos
        Inbox itself. With ``import.project_photos`` set to "photo_folder" they go
        straight into the project's photo folder (``folders.lightroom``), the one
        exception to decision 9 (decision 46): the copy only ever adds a file there,
        under a name that is free, and ``inbox`` is "". The clips go into the project's
        video folder (``folders.project_videos``), or a Videos Inbox at its top for a
        folder laid out another way. Both are found whatever words filled their names.
        ``layout`` is "template" when both folders of a project folder are there.
        ``new``: the folders that are not there yet, made by the run."""
        here = root.joinpath(*folder.split("/"))
        found = {kind: _find_inside(here, str(self.settings["folders"][key]))
                 for kind, key in (("photos", "lightroom"), ("videos", "project_videos"))}
        layout = "template" if found["photos"] and found["videos"] else "other"
        straight = (layout == "template"
                    and self.settings["import"].get("project_photos") == "photo_folder")
        inbox = "" if straight else "/".join(self.settings.folder("inbox"))
        photos = found["photos"] if straight else "/".join(
            (*self.settings.folder("inbox"), *self.settings.folder("to_cull")))
        videos = found["videos"] or "/".join(self.settings.folder("videos_inbox"))
        return {"folder": folder, "name": PurePosixPath(folder).name, "layout": layout,
                "photos": photos, "inbox": inbox, "videos": videos,
                "new": [p for p in (photos, videos) if not here.joinpath(*p.split("/")).is_dir()],
                "last_import": imports.get(folder, {}).get("last", "")}

    def _project_imports(self) -> dict[str, dict]:
        """For each folder a clean import went into: when the last one started, and the
        photos and clips brought there since its last "Mark as done" (``photos``,
        ``videos``, and ``since``, when the last of those imports started)."""
        out: dict[str, dict] = {}
        for s in self.ledger.db.execute(
                "SELECT id, options, started_at FROM sessions WHERE kind=? ORDER BY id",
                (MODE_CLEAN,)).fetchall():
            folder = _into(s["options"])
            if not folder:
                continue
            entry = out.setdefault(folder, {"last": "", "photos": 0, "videos": 0, "since": ""})
            entry["last"] = s["started_at"]
            done_at = self.ledger.note(f"project_done:{folder}")
            if done_at and int(s["id"]) <= int(done_at or 0):
                continue
            n = dict(self.ledger.db.execute(
                "SELECT f.kind, COUNT(*) FROM items i JOIN files f ON f.id=i.file_id"
                " WHERE i.session_id=? AND i.role='working' AND i.state='done'"
                " AND f.kind IN ('photo','video') GROUP BY f.kind", (int(s["id"]),)).fetchall())
            if n:
                entry["photos"] += int(n.get(KIND_PHOTO, 0))
                entry["videos"] += int(n.get(KIND_VIDEO, 0))
                entry["since"] = s["started_at"]
        return out

    def _projects_with_new_files(self, root: Path) -> list[dict]:
        """The rows of the home screen: each project an import brought photos or clips
        into since its last "Mark as done", the last imported first."""
        rows = [{"folder": folder, "name": PurePosixPath(folder).name, "photos": e["photos"],
                 "videos": e["videos"], "last": e["since"]}
                for folder, e in self._project_imports().items()
                if e["photos"] + e["videos"] and root.joinpath(*folder.split("/")).is_dir()]
        return sorted(rows, key=lambda r: r["last"], reverse=True)

    def _where_need(self, root: Path) -> dict:
        """The question "Where should this card go?": what to offer first (``choice``: ""
        for the inboxes, or the folder of the last import), and the project of the
        last import into a project, if it is still there."""
        imports = self._project_imports()
        project = None
        for folder, entry in sorted(imports.items(), key=lambda kv: kv[1]["last"], reverse=True):
            if root.joinpath(*folder.split("/")).is_dir():
                project = self._target(root, folder, imports)
                break
        last = self.ledger.note("last_where")
        choice = last if last == "" or (project and last == project["folder"]) else ""
        return {"type": "where", "choice": choice, "project": project}

    # ---- what the ledger knows before the first import -----------------------------

    def _project_folders(self, root: Path, ways: list[list[re.Pattern]]) -> list[str]:
        """The folders of the working drive that lie where a project folder's name puts
        them, as paths inside the drive. ``ways`` is one regular expression per folder
        on the way down (see ``config._folder_levels``): a name with a "/" in it puts
        project folders inside other folders. The two inboxes and the card backups are
        never one, nor is anything inside them, and a folder inside a project folder
        is part of it, not another."""
        apart = [tuple(self.settings.folder(k)) for k in ("inbox", "videos_inbox", "card_backups")]
        found: set[tuple[str, ...]] = set()
        # Each folder is listed once, whatever the number of ways.
        listed: dict[tuple[str, ...], list[str]] = {}

        def folders_in(parts: tuple[str, ...]) -> list[str]:
            if parts not in listed:
                try:
                    listed[parts] = [n for n in os.listdir(root.joinpath(*parts))
                                     if not n.startswith(".") and root.joinpath(*parts, n).is_dir()]
                except OSError:
                    listed[parts] = []
            return listed[parts]

        for way in ways:
            here: list[tuple[str, ...]] = [()]
            for rx in way:
                here = [parts + (n,) for parts in here for n in folders_in(parts) if rx.match(n)]
            found.update(p for p in here if p)
        return sorted("/".join(p) for p in found
                      if not any(p[:len(a)] == a for a in apart)
                      and not any(p[:n] in found for n in range(1, len(p))))

    def _month_folders(self, root: Path) -> list[str]:
        """The project folders of the working drive, and the two inboxes."""
        names: list[str] = []
        if self.settings["folders"]["project_folders"]:
            names = self._project_folders(
                root, any_month_folder_levels(self.settings["folders"]["month_folder"]))
        for key in ("inbox", "videos_inbox"):
            name = "/".join(self.settings.folder(key))
            if name not in names:
                names.append(name)
        return names

    # ---- project folders, made on request ------------------------------------------------

    def project_folder(self, project: str = "", month: str = "", create: bool = False,
                       day: int = 0, words: dict | None = None) -> dict:
        """The project folder of a month, and with ``create`` its making.

        A project folder is made empty, with its two folders, when a person asks for
        one. An import never makes one, and writes in one only when it is asked to go
        there (``PlanOptions.into``). Nothing that exists is ever replaced: a name
        that is taken is refused.

        When a name of the settings holds a day (``{dd}`` or ``{yyyymmdd}``), the
        folder takes ``day``: today when it is left out and the month is this one,
        else the first of the month.

        The words of your own (``folders.project_words``) that the names use are
        asked too: ``words`` gives them, such as {"location": "PT-PORTUGAL"}. Left out,
        each takes what was typed for it the last time a folder was made.
        """
        folders = self.settings["folders"]
        if not folders["project_folders"]:
            raise ConfigError("Project folders are switched off in the settings",
                              ui_reason="project_disabled")
        today = self.today()
        try:
            year, mon = (int(x) for x in month.split("-")) if month else (today.year, today.month)
            date(year, mon, 1)
        except ValueError as exc:
            raise ConfigError(f"A month is written like 2026-12, not {month!r}",
                              ui_reason="month") from exc
        # The days a screen can offer: none when no name of the settings holds a day.
        named = [str(folders[k]) for k in ("month_folder", "lightroom", "project_videos")]
        named += self.settings.extra_folders()
        days = calendar.monthrange(year, mon)[1] if any(pattern_has_day(p) for p in named) else 0
        # The words of your own that a name uses, in the order of the settings.
        used = set().union(*(pattern_words(p) for p in named))
        asked = [w for w in self.settings.own_words()
                 if w["name"] in self.settings.word_names() and w["name"] in used]
        given = {str(k).strip().lower(): str(v or "") for k, v in (words or {}).items()}
        typed = typed_words(project, {
            w["name"]: given.get(w["name"], "") if words is not None
            else self.ledger.note(f"project_word:{w['name']}") for w in asked})
        typed.pop("project")
        if not days:
            day = 0
        elif not day:
            day = today.day if (year, mon) == (today.year, today.month) else 1
        elif not 1 <= day <= days:
            raise ConfigError(f"{year:04d}-{mon:02d} has no day {day}", ui_reason="day")
        # A path inside the drive: one name, or more when the pattern holds a "/".
        name = project_folder_name(self.settings, year, mon, project, day, typed)
        root, vol = self.working_drive()
        here = root.joinpath(*name.split("/"))
        existing = self._project_folders(root, month_folder_levels(folders["month_folder"], year, mon))
        # The months a screen can offer: the last six, this one, and the next three.
        now = self.today().year * 12 + self.today().month - 1
        months = sorted({f"{n // 12:04d}-{n % 12 + 1:02d}" for n in range(now - 6, now + 4)}
                        | {f"{year:04d}-{mon:02d}"})
        out = {"name": name, "month": f"{year:04d}-{mon:02d}", "months": months,
               "day": day, "days": days, "root": str(root),
               "exists": os.path.lexists(here), "existing": existing,
               "subfolders": project_subfolders(self.settings, name, year, mon, day, project,
                                                words=typed),
               # The words of your own to ask, with what they hold now.
               "words": [{"name": w["name"], "example": w["example"], "value": typed[w["name"]]}
                         for w in asked],
               "created": False}
        if not create:
            return out
        if out["exists"]:
            raise DestinationExists(f"There is already a folder called {name}", name=name,
                                    ui_reason="folder_exists")
        key = vol.key if vol else ""
        with self._lock():
            self._check_dest(root, key)
            try:
                # The folders above it are made when they are not there yet. The folder
                # itself must be new: nothing that exists is ever written into.
                here.mkdir(parents=True)
                for rel in out["subfolders"]:
                    root.joinpath(*PurePosixPath(rel).parts).mkdir(parents=True, exist_ok=True)
            except FileExistsError as exc:
                raise DestinationExists(f"There is already a folder called {name}",
                                        name=name, ui_reason="folder_exists") from exc
            except OSError as exc:
                if exc.errno == errno.ENOSPC:
                    raise DestinationFull("The working drive is full") from exc
                if refused(exc):
                    raise not_permitted(exc, here, step="make the project folder") from exc
                raise DestinationGone(f"The folder could not be made on {root.name or root}: "
                                      f"{exc.strerror or exc}", ui_reason="folder_create") from exc
            # Made by Muninn and empty: there is nothing in it to read first.
            self.ledger.add_learned(key, [name])
            # What was typed for each word is offered again the next time.
            for w in asked:
                self.ledger.set_note(f"project_word:{w['name']}", typed[w["name"]])
        out.update(exists=True, created=True, existing=sorted({*existing, name}))
        return out

    def unread_folders(self) -> list[str]:
        """Folders of the working drive that hold photos or clips the ledger never read."""
        try:
            root, vol = self.working_drive()
        except MuninnError:
            return []
        done = set(self.ledger.learned(vol.key if vol else ""))
        return [n for n in self._month_folders(root)
                if n not in done and _holds_media(root.joinpath(*n.split("/")))]

    def learn_working_drive(self, progress: ProgressFn | None = None) -> dict:
        """Read, once, the photos and clips already on the working drive. Writes nothing there.

        After this a card that still holds photos imported before Muninn does not
        offer them again. Each folder is remembered once it was read in full.
        """
        root, vol = self.working_drive()
        key = vol.key if vol else ""
        names = self.unread_folders()
        total = {"folders": len(names), "files": 0, "added": 0, "known": 0}
        for i, name in enumerate(names):
            def inner(event: dict, i: int = i, name: str = name) -> None:
                if progress:
                    progress({"phase": "learn", "folder": name, "folders_done": i,
                              "folders_total": len(names), "step": event.get("phase", ""),
                              "done": event.get("done", 0), "total": event.get("total", 0)})
            out = self.seed(root.joinpath(*name.split("/")), inner)
            for k in ("files", "added", "known"):
                total[k] += out[k]
            self.ledger.add_learned(key, [name])
        return total

    def seed(self, folder: Path, progress: ProgressFn | None = None) -> dict:
        """Teach the ledger about photos and clips that are already on the working drive.

        Reads only. Each file is recorded by its content sample, so a later card that
        still holds the same file is recognised whatever either copy is called.
        """
        root, vol = self.working_drive()
        folder = Path(folder)
        source = Source(root=folder, id=f"seed:{folder}", label=folder.name)
        files = [f for f in cards.walk_source(source) if f.is_primary]
        for n, f in enumerate(files, 1):
            try:
                f.quick_fp = quick_fingerprint(f.path, f.size, self.adapter.open_read)
            except OSError:
                f.quick_fp = ""
            if progress and (n % 50 == 0 or n == len(files)):
                progress({"phase": "read", "done": n, "total": len(files)})
        files = [f for f in files if f.quick_fp]
        metas = self.reader.read(files, (lambda d, t: progress({"phase": "metadata", "done": d,
                                                                 "total": t})) if progress else None)
        added = known = 0
        key = vol.key if vol else ""
        with self.ledger.tx():
            for f in files:
                f.meta = metas.get(f.rel) or Meta()
                rel = f.path.relative_to(root).as_posix()
                before = self.ledger.find_file(f.quick_fp, f.size)
                fid = self.ledger.upsert_file(f)
                if before is not None and self.ledger.find_copy(key, rel) is not None:
                    known += 1
                    continue
                self.ledger.add_copy(fid, "seeded", key, vol.name if vol else "", str(root), rel,
                                     f.size, "", "", "unverified",
                                     root_rel=self._inside(root, key))
                added += 1
            try:
                self.ledger.add_learned(key, [folder.relative_to(root).as_posix()])
            except ValueError:
                pass                # a folder outside the working drive is not remembered
        return {"folder": str(folder), "files": len(files), "added": added, "known": known}


def _holds_media(folder: Path) -> bool:
    """Is there at least one photo or clip somewhere under this folder?"""
    for _, dirnames, filenames in os.walk(folder):
        dirnames[:] = [d for d in dirnames if d.lower() not in cards.JUNK_DIRS]
        for name in filenames:
            if name.startswith("."):
                continue
            if cards.classify(name) in (KIND_PHOTO, KIND_VIDEO):
                return True
    return False


def _count_media(folder: Path) -> dict:
    """The photos and videos in a folder and under it, by the kind their name says."""
    out = {"photos": 0, "videos": 0, "others": 0}
    for _, dirnames, filenames in os.walk(folder):
        dirnames[:] = [d for d in dirnames if not d.startswith(".")]
        for name in filenames:
            if name.startswith("."):
                continue
            kind = cards.classify(name)
            out["photos" if kind == KIND_PHOTO else "videos" if kind == KIND_VIDEO
                else "others"] += 1
    return out


_SAME_DRIVE = ("The backup drive is on the working drive: "
               "a second copy on the same drive protects nothing")


def _run_options(session) -> dict:
    try:
        options = json.loads(session["options"] or "{}")
    except ValueError:
        options = {}
    return options if isinstance(options, dict) else {}


def _went_to_backup(options: PlanOptions) -> bool:
    return options.to in ("backup", "extra")           # "extra": its name before decision 34


def _went_to(session) -> str:
    """Which destination a run writes to: "cloud" for a cloud upload, "backup" for the
    copy onto the backup drive, "working" for every other run."""
    if session["kind"] == MODE_CLOUD_UPLOAD:
        return "cloud"
    return "backup" if _run_options(session).get("to") in ("backup", "extra") else "working"


def _layout(session) -> str:
    """How a run onto the backup drive laid the copy out: "card" (the card as it is) or
    "import" (the import's folders, decision 49). "" for a run onto the working drive."""
    if _went_to(session) != "backup":
        return ""
    return "import" if _run_options(session).get("layout") == "import" else "card"


def _is_edit(kind: str, ext: str) -> bool:
    """An edit file: what a photo app writes next to a photo, and writes again at each
    change of a rating or an edit (an XMP, and the like)."""
    return kind == KIND_SIDECAR and ext in cards.EDIT_EXTS


def _count(n: int, one: str, many: str) -> str:
    """"1 file", "3 files": the sentences are shown to people as they are."""
    return f"{n} {one if n == 1 else many}"


def _note(bucket: list[str], rel: str, limit: int = 5) -> None:
    if len(bucket) < limit:
        bucket.append(rel)


def _failure_code(exc: BaseException) -> str:
    """Why one file could not be copied, as a word a window can say in its own language:
    `read_failed` (the original could not be read), `write_failed` (the copy could not be
    written or read back on the drive), `verify_failed` (the copy read back different, every
    time), `source_changed`, `destination_exists`, or "" when it is not known."""
    if isinstance(exc, MuninnError):
        return exc.code
    return {SOURCE: "read_failed", DESTINATION: "write_failed"}.get(side_of(exc) or "", "")


def _could_be_a_card(vol: Volume) -> bool:
    """A drive that may be a camera card: removable, and FAT or exFAT as cameras format them.
    A Time Machine disk or a Mac drive that macOS keeps closed is not one."""
    fs = vol.fs_type.lower()
    return vol.removable and ("fat" in fs or "msdos" in fs)


def _describe(exc: BaseException) -> str:
    if isinstance(exc, OSError) and exc.strerror:
        return f"{exc.strerror} ({exc.filename})" if exc.filename else exc.strerror
    return str(exc) or exc.__class__.__name__


def _into(options: str) -> str:
    """The project folder a run went into, from the options it was started with."""
    try:
        return str(json.loads(options or "{}").get("into") or "")
    except (ValueError, AttributeError):
        return ""


def _find_inside(folder: Path, pattern: str) -> str:
    """The folder inside a project folder that a name of the settings gives, whatever the
    words and the date that filled it, as a path inside the project folder, or "" when
    there is none."""
    if not pattern.strip():
        return ""

    def folders_in(parts: tuple[str, ...]) -> list[str]:
        try:
            return sorted(n for n in os.listdir(folder.joinpath(*parts))
                          if not n.startswith(".") and folder.joinpath(*parts, n).is_dir())
        except OSError:
            return []

    for way in any_month_folder_levels(pattern):
        here: list[tuple[str, ...]] = [()]
        for rx in way:
            here = [p + (n,) for p in here for n in folders_in(p) if rx.match(n)]
        if here and here[0]:
            return "/".join(here[0])
    return ""

