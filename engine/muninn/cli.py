"""The ``muninn`` command: everything the engine can do, from a terminal.

The app's window does not use this file (it talks to ``muninn serve``). The
command line exists to try things by hand, to script a dry run, and to be able
to finish or check an import if the window ever fails.

``plan`` never writes anything. Commands that write say so and want ``--yes``.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime
from pathlib import Path

from . import PROTOCOL_VERSION, __version__
from .config import apply_profile, find_profile, load_profile
from .datafolder import DataFolder
from .engine import Engine, Scan
from .errors import MuninnError
from .planner import MODE_BACKUP, MODE_CLEAN, Plan, PlanOptions


def profile_dirs(data_dir: Path | None = None) -> list[Path]:
    """Where named profiles are looked for: $MUNINN_PROFILES, the data folder, the checkout."""
    out: list[Path] = []
    env = os.environ.get("MUNINN_PROFILES")
    if env:
        out += [Path(p) for p in env.split(os.pathsep) if p]
    if data_dir is not None:
        out.append(Path(data_dir) / "profiles")
    checkout = Path(__file__).resolve().parents[2] / "profiles"
    if checkout.is_dir():
        out.append(checkout)
    seen: set[Path] = set()
    unique = []
    for folder in out:              # the same folder may be named twice: keep the first
        key = folder.expanduser().resolve()
        if key not in seen:
            seen.add(key)
            unique.append(folder)
    return unique


def human(n: float) -> str:
    for unit in ("bytes", "KB", "MB", "GB", "TB"):
        if n < 1000 or unit == "TB":
            return f"{n:.0f} {unit}" if unit == "bytes" else f"{n:.1f} {unit}"
        n /= 1000
    return f"{n:.1f} TB"


def _local(iso: str) -> str:
    """A ledger time (UTC) on this computer's clock, to the minute."""
    try:
        return datetime.fromisoformat(iso).astimezone().strftime("%Y-%m-%d %H:%M")
    except ValueError:
        return iso[:16]


def _say(text: str = "") -> None:
    print(text)


def _progress(label: str):
    state = {"last": ""}

    def show(data: dict) -> None:
        if not sys.stderr.isatty():
            return
        if "files_total" in data:
            text = (f"{label}: {data.get('files_done', 0)}/{data['files_total']} files, "
                    f"{human(data.get('bytes_done', 0))} of {human(data.get('bytes_total', 0))}")
        else:
            text = f"{label}: {data.get('phase', '')} {data.get('done', '')}/{data.get('total', '')}"
        if text != state["last"]:
            state["last"] = text
            sys.stderr.write("\r" + text.ljust(78))
            sys.stderr.flush()
    return show


def _end_progress() -> None:
    if sys.stderr.isatty():
        sys.stderr.write("\r" + " " * 78 + "\r")


# ---- shared pieces ----------------------------------------------------------------

def _root(engine: Engine, given: str | None) -> Path:
    if given:
        return Path(given).expanduser()
    sources = engine.list_sources()
    if len(sources) == 1:
        return Path(sources[0].root)
    if not sources:
        raise MuninnError("No card is connected. Give a folder, or plug a card in.")
    names = ", ".join(str(s.root) for s in sources)
    raise MuninnError(f"More than one card is connected ({names}). Say which one.")


def _scan(engine: Engine, args) -> Scan:
    scan = engine.scan(_root(engine, args.root), _progress("Reading the card"))
    _end_progress()
    return scan


def _options(args, mode: str) -> PlanOptions:
    culled = {"yes": True, "no": False}.get(getattr(args, "culled", None) or "")
    old = True if getattr(args, "include_old", False) else (
        False if getattr(args, "leave_old", False) else None)
    return PlanOptions(mode=mode, already_culled=culled, include_old=old,
                       bring_back=list(getattr(args, "bring_back", None) or []),
                       leave_out=list(getattr(args, "leave_out", None) or []),
                       recopy_all=bool(getattr(args, "all", False)),
                       skip_learning=bool(getattr(args, "skip_learning", False)),
                       to="backup" if getattr(args, "to_backup_drive", False) else "working",
                       into=getattr(args, "into", None))


_QUESTIONS = {
    "where": "Where should this card go? --into FOLDER for a project folder, --into \"\" for "
             "the inboxes",
    "already_culled": "Already culled this card? Answer with --culled yes or --culled no",
    "old_photos": "Older photos Muninn has never seen: --include-old or --leave-old",
    "learn_drive": "The working drive holds photos Muninn has not read yet: run muninn learn "
                   "first, or go on with --skip-learning",
    "space": "Not enough room on the working drive",
    "destination_inside_source": "The destination is inside the card",
    "destination_read_only": "The working drive cannot be written to",
    "unfinished_run": "An earlier run of this card was cut short: muninn resume {session}, "
                      "or muninn abandon {session}",
}


def _show_plan(plan: Plan, listing: bool) -> None:
    s = plan.summary
    where = plan.dest_volume.name if plan.dest_volume and plan.dest_volume.name else plan.dest_root
    if plan.mode == MODE_BACKUP:
        _say(f"Field backup of {s['label']} to {where}/{s['folder']}")
        _say(f"  {s['files_to_copy']} files to copy ({human(s['bytes_to_copy'])}), "
             f"{s['already_backed_up']} already backed up")
    else:
        _say(f"Clean import of {s['label']} to {where}")
        _say(f"  New: {s['photos_new']} photos, {s['videos_new']} videos "
             f"({s['files_to_copy']} files, {human(s['bytes_to_copy'])})")
        if s["from"]:
            _say(f"  Shot from {s['from']} to {s['to']}" + (
                f" with {', '.join(s['cameras'])}" if s["cameras"] else ""))
        _say(f"  To Cull: {s['to_cull']}   To Import (your picks): {s['to_import']}   "
             f"shots with a mark: {s['photo_shots_with_marks']}")
        notes = [("already_imported", "already imported"), ("seen_not_kept", "seen before, not kept"),
                 ("old_left_out", "older, never imported, left out"),
                 ("lost_track", "imported before, copy not found"),
                 ("changed", "changed on the card since the last import"),
                 ("unreadable", "could not be read"), ("unrecognised", "of a kind Muninn does not know"),
                 ("renamed_for_conflict", "saved under a -2 name")]
        for key, text in notes:
            if s.get(key):
                _say(f"  {s[key]} {text}")
    for need in plan.needs:
        text = _QUESTIONS.get(need["type"], need["type"]).format(**{
            "session": need.get("session", "")})
        extra = ""
        if need["type"] == "old_photos":
            extra = f" ({need['count']} files, {need['from']} to {need['to']})"
        elif need["type"] == "already_culled":
            extra = f" ({need['picks']} shots carry a star, a label or a flag)"
        _say(f"  ? {text}{extra}")
    if listing:
        _say()
        for item in plan.items:
            if item.action in ("copy", "adopt"):
                _say(f"  {item.rel}  ->  {item.dest_rel}" + (
                    "  (pick)" if item.is_pick else "") + (
                    "  (already there, will be compared)" if item.action == "adopt" else ""))
            elif item.action == "blocked":
                _say(f"  {item.rel}  ->  (waiting: {item.reason})")
            else:
                _say(f"  {item.rel}  --  {item.reason}")
    _say("  Ready to run." if plan.ready else "  Not ready: answer the questions above.")


def _show_result(result: dict) -> None:
    _say(f"Run {result['id']}: {result['state']}. {result['done']} of {result['files']} files "
         f"copied and checked" + (f", {result['failed']} failed" if result["failed"] else "") + ".")
    if result["reason"]:
        _say(f"  {result['reason']}")
    if result.get("replaced"):
        _say(f"  {result['replaced']} files took the place of their older version.")
    if result["receipt"]:
        _say(f"  Receipt: {result['receipt']}")
    if result["left"]:
        _say(f"  {result['left']} left. Continue with: muninn resume {result['id']}")


def _show_safe(report: dict) -> None:
    c = report["counts"]
    _say("SAFE TO FORMAT" if report["safe"] else "DO NOT FORMAT THIS CARD YET")
    _say(f"  {c['on_card']} photos and clips on the card: {c['covered']} checked on the working "
         f"drive and on the backup drive, {c['not_kept']} you chose not to keep")
    for reason in report["reasons"]:
        _say(f"  - {reason}")
    for key, rels in report.get("examples", {}).items():
        for rel in rels[:3]:
            _say(f"      {key.replace('_', ' ')}: {rel}")


# ---- commands ---------------------------------------------------------------------

def cmd_setup(engine: Engine, args) -> int:
    path = find_profile(args.profile, profile_dirs(engine.data_dir))
    engine.settings = apply_profile(engine.data_dir, load_profile(path))
    bound = engine.bind_drives()
    _say(f"Profile {engine.settings['profile_name'] or path.stem} applied: "
         f"{engine.data_dir / 'settings.json'}")
    for line in bound:
        _say(f"  Disk ID noted for {line}")
    for problem in engine.settings.problems():
        _say(f"  ! {problem}")
    return 0


def cmd_settings(engine: Engine, args) -> int:
    _say(json.dumps(engine.settings.to_json(), indent=2, ensure_ascii=False))
    return 0


def cmd_drives(engine: Engine, args) -> int:
    for d in engine.drives_status():
        state = f"connected, {human(d['free'])} free" if d["connected"] else d["problem"]
        _say(f"{d['role']:8} {d['name']}: {state}")
    for s in engine.list_sources():
        _say(f"card     {s.label}: {s.root}")
    return 0


def cmd_scan(engine: Engine, args) -> int:
    scan = _scan(engine, args)
    s = scan.summary()
    if args.json:
        _say(json.dumps(s, indent=2, ensure_ascii=False))
        return 0
    _say(f"{s['label']}: {s['photos']} photos, {s['videos']} videos, {s['files']} files, "
         f"{human(s['bytes'])}")
    if s["from"]:
        _say(f"  Shot from {s['from']} to {s['to']} with {', '.join(s['cameras']) or 'unknown'}")
    for w in s["warnings"]:
        _say(f"  ! {w}")
    for u in s["unrecognised"]:
        _say(f"  ? not a kind Muninn knows: {u['rel']} ({human(u['size'])})")
    if not engine.has_exiftool():
        _say("  ! ExifTool was not found: dates come from the files' own times")
    return 0


def _plan(engine: Engine, args, mode: str) -> tuple[Scan, Plan]:
    scan = _scan(engine, args)
    return scan, engine.plan(scan, _options(args, mode))


def cmd_plan(engine: Engine, args) -> int:
    _, plan = _plan(engine, args, MODE_BACKUP if args.field_backup else MODE_CLEAN)
    if args.json:
        _say(json.dumps(plan.to_json(with_items=args.list), indent=2, ensure_ascii=False))
    else:
        _show_plan(plan, args.list)
        _say("Nothing was written.")
    return 0


def _run(engine: Engine, args, mode: str) -> int:
    scan, plan = _plan(engine, args, mode)
    _show_plan(plan, False)
    if not plan.ready:
        return 2
    if not args.yes:
        _say("Nothing was written. Add --yes to run it.")
        return 0
    result = engine.run(plan, _progress("Copying"))
    _end_progress()
    _show_result(result)
    if mode == MODE_CLEAN:
        _show_safe(engine.safe_to_format(scan))
    return 0 if result["state"] == "completed" else 1


def cmd_import(engine: Engine, args) -> int:
    return _run(engine, args, MODE_CLEAN)


def cmd_backup(engine: Engine, args) -> int:
    return _run(engine, args, MODE_BACKUP)


def cmd_upload(engine: Engine, args) -> int:
    scan = _scan(engine, args)
    plan = engine.plan_upload(
        scan,
        picks_only=True if args.picks_only else None,
        extensions=args.ext if args.ext else None,
        max_file_mb=args.max_mb,
        include_all=bool(args.all),
    )
    if args.json and not args.yes:
        _say(json.dumps(plan.to_json(with_items=args.list), indent=2, ensure_ascii=False))
        return 0
    s = plan.summary()["summary"]
    _say(f"Cloud upload ({plan.mode}) -> {plan.endpoint}")
    _say(f"  {s['to_upload']} to upload ({human(s['bytes_to_upload'])}), "
         f"{s['already_uploaded']} already uploaded, {s['not_pick']} not picks, "
         f"{s['filtered_ext']} excluded extension, {s['too_large']} too large, "
         f"{s['unreadable']} unreadable")
    if args.list:
        for it in plan.items:
            mark = "upload" if it.action == "upload" else f"skip ({it.status})"
            _say(f"  {mark:24} {it.rel} ({human(it.size)})")
    if not args.yes:
        _say("Nothing was uploaded. Add --yes to run it.")
        return 0
    result = engine.run_upload(plan, _progress("Uploading"))
    _end_progress()
    if args.json:
        _say(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        _show_result(result)
        _say("Note: cloud uploads do not count toward Safe to format.")
    return 0 if result["state"] == "completed" else 1


def cmd_runs(engine: Engine, args) -> int:
    waiting = {s["id"] for s in engine.recover()}
    for row in engine.ledger.sessions(limit=args.limit):
        s = engine.session_info(int(row["id"]))
        mark = "  <- can be continued" if s["id"] in waiting else ""
        _say(f"{s['id']:4} {_local(s['started_at'])} {s['kind']:13} {s['label']:20} "
             f"{s['state']:22} {s['done']}/{s['files']}{mark}")
    return 0


def cmd_resume(engine: Engine, args) -> int:
    session = args.session
    if session is None:
        waiting = engine.recover()
        if not waiting:
            _say("No run is waiting to be continued.")
            return 0
        session = waiting[0]["id"]
    result = engine.resume(int(session), _progress("Copying"))
    _end_progress()
    _show_result(result)
    return 0 if result["state"] == "completed" else 1


def cmd_abandon(engine: Engine, args) -> int:
    out = engine.abandon(args.session)
    _say(f"Run {out['session']} given up: {out['kept']} finished files kept, "
         f"{out['dropped']} not copied. Nothing that was finished was touched.")
    return 0


def cmd_safe(engine: Engine, args) -> int:
    report = engine.safe_to_format(_scan(engine, args))
    if args.json:
        _say(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        _show_safe(report)
    return 0 if report["safe"] else 1


def cmd_confirm(engine: Engine, args) -> int:
    out = engine.confirm_copies(_scan(engine, args), _progress("Comparing"))
    _end_progress()
    _say(f"{out['confirmed']} copies read in full and identical to the card, "
         f"{out['different']} different, of {out['looked_at']} looked at")
    return 0


def cmd_verify(engine: Engine, args) -> int:
    out = engine.verify_session(args.session, _progress("Checking"))
    _end_progress()
    _say(f"Run {out['session']}: {out['ok']} files still match their checksum, "
         f"{out['bad']} do not, {out['missing']} not found")
    return 0 if not out["bad"] else 1


def cmd_reconcile(engine: Engine, args) -> int:
    out = engine.reconcile(_progress("Looking"))
    _end_progress()
    _say(f"{out['checked']} copies looked at: {out['moved']} moved and found again, "
         f"{out['cleared']} in To delete, {out['missing']} not found, {out['back']} back")
    return 0


def cmd_clear_rest(engine: Engine, args) -> int:
    if not args.yes:
        _say("This moves what is left in To Cull to To delete (nothing is erased). Add --yes.")
        return 0
    out = engine.clear_rest()
    _say(f"{out['moved']} files moved to {out['to']}. Empty that folder yourself when you want.")
    return 0


def cmd_inbox(engine: Engine, args) -> int:
    out = engine.overview(progress=_progress("Looking"))
    _end_progress()
    if args.json:
        _say(json.dumps(out, indent=2))
        return 0
    if not out["working"]["connected"]:
        _say(f"{out['working']['name'] or 'The working drive'} is not connected.")
        return 1
    for f in out["inbox"]["folders"]:
        _say(f"{f['path']}: {f['photos']} photos, {f['videos']} videos")
    return 0


def cmd_project(engine: Engine, args) -> int:
    words = None
    if args.word:
        words = {}
        for one in args.word:
            name, _, value = one.partition("=")
            words[name.strip()] = value
    out = engine.project_folder(args.name or "", args.month or "", create=bool(args.yes),
                                day=args.day or 0, words=words)
    if out["created"]:
        _say(f"Made {out['name']} on the working drive, with:")
    elif out["exists"]:
        _say(f"{out['name']} is already on the working drive.")
        return 1
    else:
        _say(f"Would make {out['name']} on the working drive, with:")
    for rel in out["subfolders"]:
        _say(f"  {rel}")
    others = [n for n in out["existing"] if n != out["name"]]
    if others:
        _say(f"Other folders of {out['month']}: {', '.join(others)}")
    if not out["created"]:
        _say("Nothing was written. Add --yes to make it.")
    return 0


def cmd_learn(engine: Engine, args) -> int:
    out = engine.learn_working_drive(_progress("Reading"))
    _end_progress()
    _say(f"{out['folders']} folders read: {out['files']} photos and clips, {out['added']} now "
         f"known, {out['known']} already known. Nothing was written to the drive.")
    return 0


def cmd_seed(engine: Engine, args) -> int:
    out = engine.seed(Path(args.folder).expanduser(), _progress("Reading"))
    _end_progress()
    _say(f"{out['folder']}: {out['files']} photos and clips, {out['added']} now known, "
         f"{out['known']} already known. Nothing was written to the drive.")
    return 0


def cmd_serve(args) -> int:
    from .server import serve
    data_dir = Path(args.data_dir).expanduser() if args.data_dir else None
    return serve(data_dir, profile_dirs(data_dir))


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="muninn", description="PTL Muninn: checked card imports.")
    p.add_argument("--version", action="version",
                   version=f"muninn {__version__} (protocol {PROTOCOL_VERSION})")
    # The window reads the same variable: a trial on scratch folders names its data
    # folder once, and no command of that trial can open the real one by mistake.
    p.add_argument("--data-dir", default=os.environ.get("MUNINN_DATA_DIR") or None,
                   help="where settings, the ledger and receipts live "
                        "(or the variable MUNINN_DATA_DIR)")
    sub = p.add_subparsers(dest="command", required=True)

    def add(name: str, fn, text: str) -> argparse.ArgumentParser:
        sp = sub.add_parser(name, help=text, description=text)
        sp.set_defaults(fn=fn)
        return sp

    def card(sp, questions: bool = False) -> None:
        sp.add_argument("root", nargs="?", help="the card or a folder laid out like one")
        if questions:
            sp.add_argument("--culled", choices=["yes", "no"], help="already culled this card?")
            sp.add_argument("--include-old", action="store_true")
            sp.add_argument("--leave-old", action="store_true")
            sp.add_argument("--skip-learning", action="store_true",
                            help="go on without reading what is already on the working drive")
            sp.add_argument("--bring-back", action="append", metavar="REL")
            sp.add_argument("--leave-out", action="append", metavar="REL")
            sp.add_argument("--into", metavar="FOLDER",
                            help="import into this project folder of the working drive "
                                 "(\"\" for the inboxes)")

    sp = add("setup", cmd_setup, "apply a profile (your drives, folders and names)")
    sp.add_argument("--profile", required=True, help="a profile name (ptl) or a .json file")
    add("settings", cmd_settings, "print the settings in use")
    add("drives", cmd_drives, "which of your drives and cards are connected")
    sp = add("scan", cmd_scan, "read a card and say what is on it (reads only)")
    card(sp)
    sp.add_argument("--json", action="store_true")
    sp = add("plan", cmd_plan, "dry run: where every file would go (writes nothing)")
    card(sp, questions=True)
    sp.add_argument("--field-backup", action="store_true")
    sp.add_argument("--all", action="store_true", help="field backup: copy the whole card again")
    sp.add_argument("--list", action="store_true", help="list every file")
    sp.add_argument("--json", action="store_true")
    sp = add("import", cmd_import, "clean import: photos and clips to their inbox")
    card(sp, questions=True)
    sp.add_argument("--yes", action="store_true", help="really copy")
    sp = add("backup", cmd_backup, "field backup: the whole card, copied as it is")
    card(sp)
    sp.add_argument("--all", action="store_true", help="copy the whole card again")
    sp.add_argument("--to-backup-drive", action="store_true",
                    help="copy the card onto the backup drive, not the working drive")
    sp.add_argument("--yes", action="store_true", help="really copy")
    sp = add("upload", cmd_upload, "upload files via the configured cloud API endpoint")
    card(sp)
    sp.add_argument("--picks-only", action="store_true", help="upload marked picks only")
    sp.add_argument("--ext", action="append", metavar="EXT",
                    help="only upload this extension (repeat for several, e.g. --ext JPG --ext PNG)")
    sp.add_argument("--max-mb", type=float, default=None, metavar="MB",
                    help="skip files larger than this size in MB")
    sp.add_argument("--all", action="store_true",
                    help="include files already uploaded to this endpoint")
    sp.add_argument("--list", action="store_true", help="list every file")
    sp.add_argument("--json", action="store_true")
    sp.add_argument("--yes", action="store_true", help="really upload")
    sp = add("runs", cmd_runs, "past runs, and those that can be continued")
    sp.add_argument("--limit", type=int, default=20)
    sp = add("resume", cmd_resume, "continue a run that was cut short")
    sp.add_argument("session", nargs="?", type=int)
    sp = add("abandon", cmd_abandon, "give up a run that was cut short")
    sp.add_argument("session", type=int)
    sp = add("safe", cmd_safe, "is this card safe to format?")
    card(sp)
    sp.add_argument("--json", action="store_true")
    sp = add("confirm", cmd_confirm, "compare in full the copies known only by a quick look")
    card(sp)
    sp = add("verify", cmd_verify, "read the files of a run again and compare")
    sp.add_argument("session", type=int)
    add("reconcile", cmd_reconcile, "find the files Lightroom moved")
    sp = add("clear-rest", cmd_clear_rest, "move what is left in To Cull to To delete")
    sp.add_argument("--yes", action="store_true")
    sp = add("inbox", cmd_inbox, "what waits in the inbox")
    sp.add_argument("--json", action="store_true")
    sp = add("project", cmd_project, "make an empty project folder on the working drive")
    sp.add_argument("name", nargs="?", help="the project, for example Lisbon (may be left out)")
    sp.add_argument("--month", metavar="YYYY-MM", help="the month of the folder (this month)")
    sp.add_argument("--day", type=int, metavar="D",
                    help="the day, when a name of the settings holds one (today)")
    sp.add_argument("--word", action="append", metavar="NAME=VALUE",
                    help="a word of your own from the settings, such as location=PT (again for more)")
    sp.add_argument("--yes", action="store_true", help="really make it")
    add("learn", cmd_learn, "read once what is already on the working drive")
    sp = add("seed", cmd_seed, "learn the photos already in a folder of the working drive")
    sp.add_argument("folder")
    sub.add_parser("serve", help="talk to the app (JSON Lines on stdin and stdout)"
                   ).set_defaults(fn=None)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "serve":
        return cmd_serve(args)
    engine = None
    try:
        # The folder in use, wherever it is: only the window moves it (decision 60).
        given = Path(args.data_dir).expanduser() if args.data_dir else None
        engine = Engine(data_dir=DataFolder(given).current())
        return int(args.fn(engine, args) or 0)
    except MuninnError as exc:
        _end_progress()
        print(f"muninn: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        _end_progress()
        print("muninn: stopped. A run that was copying can be continued with: muninn resume",
              file=sys.stderr)
        return 130
    finally:
        if engine is not None:
            engine.close()


if __name__ == "__main__":
    sys.exit(main())
