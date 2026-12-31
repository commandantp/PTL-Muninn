"""``muninn serve``: the engine behind the app's window.

The interface starts this as a child process and talks to it in JSON Lines: one
JSON object per line, requests on stdin, answers and events on stdout. The full
contract is in ``docs/PROTOCOL.md``; this file is its only implementation.

One request runs at a time, in the order received, on a single worker thread
(which also owns the ledger). The reader thread only queues requests and raises
the "stop" flag of a running one, so ``cancel`` is heard in the middle of a copy.
"""

from __future__ import annotations

import itertools
import json
import os
import queue
import sys
import threading
import time
import traceback
from pathlib import Path
from typing import Any, Callable, TextIO

from . import PROTOCOL_VERSION, __version__, cards
from .config import (Settings, apply_profile, deep_merge, find_profile, load_profile,
                     save_settings, unknown_keys)
from .datafolder import DataFolder
from .engine import Engine, Scan
from .errors import ConfigError, MuninnError, not_permitted, refused
from .planner import Plan, PlanOptions, preview_layout
from .uploader import UploadPlan

PROGRESS_EVERY = 0.08       # seconds between two progress events of the same request
KEEP = 8                    # scans and plans remembered at once


class BadRequest(MuninnError):
    code = "bad_request"


def _where(exc: BaseException) -> str:
    """The line of the engine where an error came from: file, line and function."""
    frames = traceback.extract_tb(exc.__traceback__)
    ours = [f for f in frames if "muninn" in Path(f.filename).parts] or frames
    if not ours:
        return ""
    last = ours[-1]
    return f"{Path(last.filename).name}:{last.lineno} in {last.name}"


class Server:
    def __init__(self, make_engine: Callable[[], Engine], inp: TextIO, out: TextIO,
                 profile_dirs: list[Path] | None = None, log: TextIO | None = None,
                 folder: DataFolder | None = None):
        self.make_engine = make_engine
        self.folder = folder
        self.inp, self.out = inp, out
        self.log = log or sys.stderr
        self.profile_dirs = profile_dirs or []
        self.jobs: queue.Queue = queue.Queue()
        self.stops: dict[Any, threading.Event] = {}
        self.current: Any = None
        self.write_lock = threading.Lock()
        self.scans: dict[str, Scan] = {}
        self.plans: dict[str, Plan] = {}
        self.upload_plans: dict[str, UploadPlan] = {}
        self.ids = itertools.count(1)

    # ---- wire ----------------------------------------------------------------------

    def send(self, obj: dict) -> None:
        line = json.dumps(obj, ensure_ascii=False, separators=(",", ":"), default=str)
        with self.write_lock:
            self.out.write(line + "\n")
            self.out.flush()

    def serve(self) -> int:
        worker = threading.Thread(target=self._work, name="muninn-engine", daemon=True)
        worker.start()
        shutting_down = False
        for line in self.inp:
            line = line.strip()
            if not line:
                continue
            try:
                req = json.loads(line)
                if not isinstance(req, dict) or not isinstance(req.get("method"), str):
                    raise ValueError("a request is an object with a method")
            except ValueError as exc:
                self.send({"id": None, "ok": False,
                           "error": {"code": "bad_request", "message": str(exc), "details": {}}})
                continue
            rid, method = req.get("id"), req["method"]
            if method == "cancel":
                target = (req.get("params") or {}).get("id", self.current)
                stop = self.stops.get(target)
                if stop is not None:
                    stop.set()
                self.send({"id": rid, "ok": True, "result": {"cancelled": stop is not None}})
                continue
            if method == "ping":
                self.send({"id": rid, "ok": True, "result": {"busy": self.current is not None}})
                continue
            self.stops[rid] = threading.Event()
            self.jobs.put(req)
            if method == "shutdown":
                shutting_down = True
                break
        if not shutting_down:
            # The window went away (stdin closed). Stop what is running: every step is
            # journaled, so the run is offered again the next time the app opens.
            for stop in list(self.stops.values()):
                stop.set()
            self.jobs.put(None)
        worker.join()
        return 0

    def _work(self) -> None:
        engine: Engine | None = None
        while True:
            req = self.jobs.get()
            if req is None:
                break
            rid, method = req.get("id"), req["method"]
            params = req.get("params") or {}
            self.current = rid
            try:
                if not isinstance(params, dict):
                    raise BadRequest("params must be an object")
                handler = getattr(self, "do_" + method, None)
                if handler is None:
                    raise BadRequest(f"unknown method {method!r}", method=method)
                if engine is None and method != "new_history":
                    engine = self.make_engine()
                result = handler(engine, params, rid)
                self.send({"id": rid, "ok": True, "result": result})
            except MuninnError as exc:
                self.send({"id": rid, "ok": False, "error": {
                    "code": exc.code, "message": str(exc), "details": exc.details}})
            except Exception as exc:                       # noqa: BLE001 - reported, never hidden
                traceback.print_exc(file=self.log)
                if refused(exc):
                    # macOS said no somewhere no step expected it: still named as a refusal,
                    # with the path when Python gave one, and always the step and the line.
                    named = not_permitted(exc, step=method, where=_where(exc))
                    self.send({"id": rid, "ok": False, "error": {
                        "code": named.code, "message": str(named), "details": named.details}})
                else:
                    self.send({"id": rid, "ok": False, "error": {
                        "code": "internal", "message": f"{exc.__class__.__name__}: {exc}",
                        "details": {}}})
            finally:
                self.stops.pop(rid, None)
                self.current = None
            if method == "shutdown":
                break
        if engine is not None:
            engine.close()

    # ---- helpers -------------------------------------------------------------------

    def _progress(self, rid: Any) -> Callable[[dict], None]:
        last = {"t": 0.0}

        def emit(data: dict) -> None:
            now = time.monotonic()
            if data.get("phase") == "finished" or now - last["t"] >= PROGRESS_EVERY:
                last["t"] = now
                self.send({"event": "progress", "id": rid, "data": data})
        return emit

    def _stop(self, rid: Any) -> Callable[[], bool]:
        flag = self.stops.get(rid)
        return flag.is_set if flag is not None else (lambda: False)

    def _keep(self, store: dict, prefix: str, value: Any) -> str:
        key = f"{prefix}{next(self.ids)}"
        store[key] = value
        while len(store) > KEEP:
            store.pop(next(iter(store)))
        return key

    def _scan(self, params: dict) -> Scan:
        key = params.get("scan_id")
        if key not in self.scans:
            raise BadRequest("That scan is no longer known. Scan the card again.", scan_id=key)
        return self.scans[key]

    def _root(self, engine: Engine, params: dict) -> Path:
        if params.get("root"):
            return Path(params["root"]).expanduser()
        sources = engine.list_sources()
        if params.get("source"):
            for s in sources:
                if s.id == params["source"]:
                    return Path(s.root)
            raise MuninnError("That card is not connected", source=params["source"],
                              ui_reason="card_missing")
        if len(sources) == 1:
            return Path(sources[0].root)
        if not sources:
            raise NoCard("No card is connected")
        raise ChooseCard("More than one card is connected",
                         sources=[s.to_json() for s in sources])

    def _settings_json(self, engine: Engine) -> dict:
        return {"settings": engine.settings.to_json(), "problems": engine.settings.problems(),
                "issues": engine.settings.issues(), "data_dir": str(engine.data_dir)}

    # ---- methods -------------------------------------------------------------------

    def do_new_history(self, engine: Engine | None, params: dict, rid: Any) -> dict:
        """"Start with a new history", when `hello` said that the one there is does not open."""
        if engine is not None or self.folder is None:
            raise BadRequest("the import history is open: no new one is started")
        self.folder.new_history()
        return {"data_dir": str(self.folder.current())}

    def do_hello(self, engine: Engine, params: dict, rid: Any) -> dict:
        hello = self._hello(engine)
        if self.folder is not None:         # everything opened: the old folder can be named so
            self.folder.retire(engine, params.get("old_folder_name"))
        return hello

    def _hello(self, engine: Engine) -> dict:
        return {
            "protocol": PROTOCOL_VERSION, "engine": __version__, "pid": os.getpid(),
            "platform": engine.adapter.name, "data_dir": str(engine.data_dir),
            "exiftool": engine.has_exiftool(),
            "problems": engine.settings.problems(),
            "issues": engine.settings.issues(),
            "profile": engine.settings["profile_name"],
            "unfinished": engine.recover(),
        }

    def do_get_settings(self, engine: Engine, params: dict, rid: Any) -> dict:
        return self._settings_json(engine)

    def do_set_settings(self, engine: Engine, params: dict, rid: Any) -> dict:
        patch = params.get("patch")
        if not isinstance(patch, dict):
            raise BadRequest("set_settings needs a patch object")
        wrong = unknown_keys(patch)
        if wrong:
            raise ConfigError("Settings Muninn does not know: " + ", ".join(wrong), keys=wrong,
                              ui_reason="settings_unknown")
        merged = Settings(deep_merge(engine.settings.to_json(), patch))
        issues = [i for i in merged.issues() if i["message"] != "no working drive is set"]
        problems = [i["message"] for i in issues]
        if problems:
            raise ConfigError("; ".join(problems), problems=problems, issues=issues)
        merged.tidy()
        save_settings(engine.data_dir, merged)
        engine.settings = merged
        return self._settings_json(engine)

    def do_list_profiles(self, engine: Engine, params: dict, rid: Any) -> dict:
        out: dict[str, dict] = {}
        for folder in self.profile_dirs:
            for path in sorted(Path(folder).glob("*.json")):
                if path.stem in out:
                    continue            # the first folder wins, as in apply_profile
                try:
                    data = load_profile(path)
                except ConfigError:
                    continue
                out[path.stem] = {"id": path.stem, "name": data.get("profile_name") or path.stem,
                                  "note": str(data.get("profile_note") or ""), "path": str(path)}
        return {"profiles": list(out.values())}

    def do_preview(self, engine: Engine, params: dict, rid: Any) -> dict:
        """Where a sample photo and clips would go: with the settings in use, with a
        profile, or with a change that is not saved yet. Reads and writes nothing."""
        if params.get("profile"):
            path = find_profile(str(params["profile"]), self.profile_dirs)
            profile = load_profile(path)
            wrong = unknown_keys(profile)
            if wrong:
                raise ConfigError("The profile has settings Muninn does not know: "
                                  + ", ".join(wrong), keys=wrong, ui_reason="settings_unknown")
            settings = Settings(profile)
        else:
            settings = engine.settings
        patch = params.get("patch")
        if patch is not None:
            if not isinstance(patch, dict):
                raise BadRequest("preview takes a patch object")
            wrong = unknown_keys(patch)
            if wrong:
                raise ConfigError("Settings Muninn does not know: " + ", ".join(wrong),
                                  keys=wrong, ui_reason="settings_unknown")
            settings = Settings(deep_merge(settings.to_json(), patch))

        def drive(spec: dict) -> str:
            return str(spec.get("name") or spec.get("path") or "")

        issues = settings.issues()
        # Two folders of one disk are one drive: only the connected drives can tell.
        if engine.backup_on_working(settings) and not any(
                i["field"] == "backup_drive" for i in issues):
            issues.append({"field": "backup_drive", "code": "same_drive",
                           "message": "the backup drive is on the working drive"})
        # A pattern that cannot be used is one of the issues: there is no layout to show
        # for it, and the screen says which setting to correct.
        layout = None
        if not any(i["code"] in ("pattern", "placeholder", "name", "empty", "path", "choice")
                   for i in issues):
            layout = preview_layout(settings, str(params.get("place") or "Place"),
                                    engine.today())
        return {
            "layout": layout,
            "working_drive": drive(settings["working_drive"]),
            "backup_drive": drive(settings["backup_drive"]),
            "drives": engine.drives_status(settings),
            "problems": [i["message"] for i in issues],
            "issues": issues,
        }

    def do_apply_profile(self, engine: Engine, params: dict, rid: Any) -> dict:
        path = find_profile(str(params.get("profile") or ""), self.profile_dirs)
        engine.settings = apply_profile(engine.data_dir, load_profile(path))
        engine.bind_drives()
        return self._settings_json(engine)

    def do_bind_drives(self, engine: Engine, params: dict, rid: Any) -> dict:
        return {"bound": engine.bind_drives()}

    def do_drives(self, engine: Engine, params: dict, rid: Any) -> dict:
        return {"drives": engine.drives_status(),
                "volumes": [v.to_json() for v in engine.adapter.list_volumes()]}

    def do_sources(self, engine: Engine, params: dict, rid: Any) -> dict:
        refused_cards: list[dict] = []
        sources = engine.list_sources(refused_cards)
        return {"sources": [s.to_json() for s in sources], "refused": refused_cards}

    def do_source_present(self, engine: Engine, params: dict, rid: Any) -> dict:
        return {"present": engine.source_present(self._scan(params))}

    def do_scan(self, engine: Engine, params: dict, rid: Any) -> dict:
        scan = engine.scan(self._root(engine, params), self._progress(rid), self._stop(rid))
        return {"scan_id": self._keep(self.scans, "scan-", scan), **scan.summary()}

    def do_plan(self, engine: Engine, params: dict, rid: Any) -> dict:
        scan = self._scan(params)
        plan = engine.plan(scan, PlanOptions.from_json(params.get("options")))
        out = plan.to_json(with_items=bool(params.get("items")))
        out["plan_id"] = self._keep(self.plans, "plan-", plan)
        out["scan_id"] = params["scan_id"]
        return out

    def do_room(self, engine: Engine, params: dict, rid: Any) -> dict:
        return engine.room(self._scan(params), PlanOptions.from_json(params.get("options")))

    def do_run(self, engine: Engine, params: dict, rid: Any) -> dict:
        key = params.get("plan_id")
        if key not in self.plans:
            raise BadRequest("That plan is no longer known. Make the plan again.", plan_id=key)
        plan = self.plans.pop(key)        # a plan runs once
        return engine.run(plan, self._progress(rid), self._stop(rid))

    def do_plan_upload(self, engine: Engine, params: dict, rid: Any) -> dict:
        scan = self._scan(params)
        exts = params.get("extensions")
        if exts is not None and not (isinstance(exts, list) and all(isinstance(x, str) for x in exts)):
            raise BadRequest("plan_upload needs extensions as a list of strings")
        max_mb = params.get("max_file_mb")
        if max_mb is not None and (isinstance(max_mb, bool) or not isinstance(max_mb, (int, float))):
            raise BadRequest("plan_upload needs max_file_mb as a number")
        picks_only = params.get("picks_only")
        if picks_only is not None and not isinstance(picks_only, bool):
            raise BadRequest("plan_upload needs picks_only as true or false")
        plan = engine.plan_upload(
            scan,
            picks_only=picks_only,
            extensions=exts,
            max_file_mb=float(max_mb) if max_mb is not None else None,
            include_all=bool(params.get("include_all")),
        )
        out = plan.to_json(with_items=bool(params.get("items")))
        out["plan_id"] = self._keep(self.upload_plans, "upload-", plan)
        out["scan_id"] = params["scan_id"]
        return out

    def do_run_upload(self, engine: Engine, params: dict, rid: Any) -> dict:
        key = params.get("plan_id")
        if key not in self.upload_plans:
            raise BadRequest("That upload plan is no longer known. Make the plan again.",
                             plan_id=key)
        plan = self.upload_plans.pop(key)
        return engine.run_upload(plan, self._progress(rid), self._stop(rid))

    def do_unfinished(self, engine: Engine, params: dict, rid: Any) -> dict:
        return {"unfinished": engine.recover()}

    def do_resume(self, engine: Engine, params: dict, rid: Any) -> dict:
        return engine.resume(int(params["session"]), self._progress(rid), self._stop(rid))

    def do_abandon(self, engine: Engine, params: dict, rid: Any) -> dict:
        return engine.abandon(int(params["session"]))

    def do_sessions(self, engine: Engine, params: dict, rid: Any) -> dict:
        rows = engine.ledger.sessions(limit=int(params.get("limit") or 20))
        return {"sessions": [engine.session_info(int(r["id"])) for r in rows]}

    def do_safe_to_format(self, engine: Engine, params: dict, rid: Any) -> dict:
        scan = self._scan(params)
        # The answer is about the card as it is now, not as it was when it was scanned.
        now = [(f.rel, f.size, f.mtime_ns) for f in cards.walk_source(scan.source)]
        if now != [(f.rel, f.size, f.mtime_ns) for f in scan.files]:
            scan = engine.scan(Path(scan.source.root), self._progress(rid), self._stop(rid))
            self.scans[params["scan_id"]] = scan
        return engine.safe_to_format(scan)

    def do_confirm_copies(self, engine: Engine, params: dict, rid: Any) -> dict:
        return engine.confirm_copies(self._scan(params), self._progress(rid), self._stop(rid))

    def do_verify_session(self, engine: Engine, params: dict, rid: Any) -> dict:
        return engine.verify_session(int(params["session"]), self._progress(rid))

    def do_reconcile(self, engine: Engine, params: dict, rid: Any) -> dict:
        return engine.reconcile(self._progress(rid))

    def do_clear_rest(self, engine: Engine, params: dict, rid: Any) -> dict:
        return engine.clear_rest()

    def do_project_folder(self, engine: Engine, params: dict, rid: Any) -> dict:
        try:
            day = int(params.get("day") or 0)
        except (TypeError, ValueError) as exc:
            raise BadRequest("project_folder needs day as a number") from exc
        words = params.get("words")
        if words is not None and not (isinstance(words, dict)
                                      and all(isinstance(v, str) for v in words.values())):
            raise BadRequest("project_folder needs words as names and texts")
        return engine.project_folder(str(params.get("project") or ""),
                                     str(params.get("month") or ""),
                                     create=bool(params.get("create")), day=day, words=words)

    def do_projects(self, engine: Engine, params: dict, rid: Any) -> dict:
        return engine.projects(str(params.get("folder") or ""))

    def do_project_done(self, engine: Engine, params: dict, rid: Any) -> dict:
        folder = params.get("folder")
        if not isinstance(folder, str) or not folder.strip():
            raise BadRequest("project_done needs folder")
        done = params.get("done", True)
        if not isinstance(done, bool):
            raise BadRequest("project_done needs done as true or false")
        return engine.project_done(folder, done)

    def do_overview(self, engine: Engine, params: dict, rid: Any) -> dict:
        look = params.get("look")
        return engine.overview(True if look is None else bool(look), self._progress(rid))

    def do_mark_left_out(self, engine: Engine, params: dict, rid: Any) -> dict:
        rels = params.get("rels")
        if not isinstance(rels, list):
            raise BadRequest("mark_left_out needs a list of rels")
        return {"marked": engine.mark_left_out(self._scan(params), [str(r) for r in rels])}

    def do_learn(self, engine: Engine, params: dict, rid: Any) -> dict:
        return engine.learn_working_drive(self._progress(rid))

    def do_seed(self, engine: Engine, params: dict, rid: Any) -> dict:
        return engine.seed(Path(str(params["folder"])).expanduser(), self._progress(rid))

    def do_reveal(self, engine: Engine, params: dict, rid: Any) -> dict:
        engine.adapter.reveal(Path(str(params["path"])))
        return {}

    def do_shutdown(self, engine: Engine, params: dict, rid: Any) -> dict:
        return {}


class NoCard(MuninnError):
    code = "no_card"


class ChooseCard(MuninnError):
    code = "choose_card"


def serve(data_dir: Path | None = None, profile_dirs: list[Path] | None = None) -> int:
    """Run the server on this process's stdin and stdout until stdin closes."""
    inp = sys.stdin
    out = sys.stdout
    # Anything a library prints by accident must not corrupt the protocol stream.
    sys.stdout = sys.stderr
    try:
        inp.reconfigure(encoding="utf-8")          # type: ignore[union-attr]
        out.reconfigure(encoding="utf-8")          # type: ignore[union-attr]
    except (AttributeError, ValueError):
        pass
    folder = DataFolder(data_dir)
    return Server(folder.open, inp, out, profile_dirs, folder=folder).serve()
