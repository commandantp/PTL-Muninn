"""The interface-to-engine protocol, driven the way the app drives it: a child process,
JSON Lines on its stdin and stdout. See docs/PROTOCOL.md."""

import json
import os
import random
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ENGINE_DIR = Path(__file__).resolve().parents[1]


class Client:
    def __init__(self, data_dir: Path, **extra_env):
        env = dict(os.environ, PYTHONPATH=str(ENGINE_DIR), **extra_env)
        self.proc = subprocess.Popen(
            [sys.executable, "-m", "muninn", "--data-dir", str(data_dir), "serve"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            env=env)
        self.next_id = 0
        self.events: list[dict] = []

    def send(self, method: str, **params) -> int:
        self.next_id += 1
        self.proc.stdin.write(json.dumps({"id": self.next_id, "method": method,
                                          "params": params}) + "\n")
        self.proc.stdin.flush()
        return self.next_id

    def read(self) -> dict:
        line = self.proc.stdout.readline()
        assert line, "the engine closed its output: " + self.proc.stderr.read()
        return json.loads(line)                 # every line must be one JSON object

    def wait(self, rid: int, on_event=None) -> dict:
        while True:
            msg = self.read()
            if "event" in msg:
                self.events.append(msg)
                if on_event:
                    on_event(msg)
            elif msg.get("id") == rid:
                return msg

    def call(self, method: str, **params) -> dict:
        msg = self.wait(self.send(method, **params))
        assert msg["ok"], msg
        return msg["result"]

    def fail(self, method: str, **params) -> dict:
        msg = self.wait(self.send(method, **params))
        assert not msg["ok"], msg
        return msg["error"]

    def close(self) -> int:
        try:
            self.proc.stdin.close()
        except OSError:
            pass
        code = self.proc.wait(timeout=30)
        self.proc.stdout.close()
        self.proc.stderr.close()
        return code


def _card(root: Path, count: int = 3, size: int = 50_000) -> Path:
    rng = random.Random(4)
    folder = root / "DCIM" / "100MSDCF"
    folder.mkdir(parents=True)
    for n in range(count):
        (folder / f"A7V{n:05d}.ARW").write_bytes(rng.randbytes(size))
    return root


@pytest.fixture
def client(tmp_path):
    c = Client(tmp_path / "data")
    yield c
    c.close()


def _ready(client, tmp_path, **card):
    work = tmp_path / "work"
    work.mkdir()
    # A clean import goes to the inboxes without a question: "Ask where to import", on
    # by default (decision 56), is turned on by the tests about it.
    client.call("set_settings", patch={"working_drive": {"path": str(work)},
                                       "import": {"ask_where": False}})
    return work, _card(tmp_path / "card", **card)


def test_hello_says_who_is_there_and_what_is_missing(client):
    hello = client.call("hello")
    assert hello["protocol"] == 3 and hello["engine"]
    assert hello["problems"] == ["no working drive is set"]
    assert hello["unfinished"] == []
    assert set(hello) >= {"platform", "data_dir", "exiftool", "pid", "profile"}


def test_scan_plan_run_and_safe_to_format(client, tmp_path):
    work, card = _ready(client, tmp_path)
    assert client.call("hello")["problems"] == []

    scan = client.call("scan", root=str(card))
    assert scan["photos"] == 3 and scan["videos"] == 0 and scan["scan_id"]

    plan = client.call("plan", scan_id=scan["scan_id"], options={}, items=True)
    assert plan["ready"] and plan["needs"] == [] and plan["mode"] == "clean_import"
    assert plan["summary"]["photos_new"] == 3
    assert len(plan["items"]) == 3 and all(i["action"] == "copy" for i in plan["items"])
    assert list(work.iterdir()) == []                         # a plan writes nothing

    result = client.call("run", plan_id=plan["plan_id"])
    assert result["state"] == "completed" and result["done"] == 3 and result["left"] == 0
    progress = [e for e in client.events if e["event"] == "progress" and "files_total" in e["data"]]
    assert progress and all(e["id"] == client.next_id for e in progress)
    assert client.events[-1]["data"] == {"session": result["id"], "phase": "finished",
                                         "state": "completed", "reason": ""}
    copied = sorted(p.name for p in (work / "Photos Inbox" / "To Cull").iterdir())
    assert len(copied) == 3 and all(name.endswith(".ARW") for name in copied)
    assert Path(result["receipt"]).is_file()
    # The run says which folders it filled, for the screen that offers to open them.
    [folder] = result["folders"]
    assert Path(folder.pop("root")).samefile(work)
    assert folder == {"path": "Photos Inbox/To Cull", "photos": 3, "videos": 0, "edits": 0,
                      "files": 3}
    # No backup drive is set: the run does not ask for a copy of the card.
    assert result["card_copy"] is None

    report = client.call("safe_to_format", scan_id=scan["scan_id"])
    assert report["safe"] is False                            # one copy only
    assert report["counts"]["no_second_copy"] == 3
    assert report["copies"] == 1
    # And, drive by drive, how many of the card's files have a checked copy there.
    assert report["places"][0] == {"role": "working", "name": str(work), "connected": True,
                                   "files": 3, "of": 3}
    assert all(p["files"] == 0 for p in report["places"][1:])

    again = client.call("plan", scan_id=scan["scan_id"], options={})
    assert again["summary"]["photos_new"] == 0 and again["summary"]["already_imported"] == 3
    assert client.call("sessions")["sessions"][0]["id"] == result["id"]


def test_a_file_that_could_not_be_copied_is_named_with_why(client, tmp_path):
    work, card = _ready(client, tmp_path)
    scan = client.call("scan", root=str(card))
    plan = client.call("plan", scan_id=scan["scan_id"], options={})
    unreadable = card / "DCIM" / "100MSDCF" / "A7V00001.ARW"
    unreadable.chmod(0)                                  # the card refuses this one file
    try:
        result = client.call("run", plan_id=plan["plan_id"])
    finally:
        unreadable.chmod(0o644)
    assert result["state"] == "completed_with_errors" and result["failed"] == 1
    [failure] = result["failures"]
    assert failure["file"] == "A7V00001.ARW"
    assert failure["path"] == "DCIM/100MSDCF/A7V00001.ARW"
    assert failure["code"] == "read_failed" and failure["reason"]
    # The others are copied, and a run with nothing wrong lists nothing.
    assert result["done"] == 2
    again = client.call("plan", scan_id=client.call("scan", root=str(card))["scan_id"], options={})
    assert client.call("run", plan_id=again["plan_id"])["failures"] == []


def test_a_plan_counts_photos_and_videos_apart_and_carries_the_skip_answer(client, tmp_path):
    work, card = _ready(client, tmp_path)
    scan = client.call("scan", root=str(card))
    plan = client.call("plan", scan_id=scan["scan_id"], options={})
    kinds = plan["summary"]["by_kind"]
    assert set(kinds) == {"photo", "video"}
    assert set(kinds["photo"]) == {"new", "with_marks", "already_imported", "old_left_out",
                                   "seen_not_kept", "lost_track", "changed", "unreadable"}
    assert kinds["photo"]["new"] == 3 and kinds["video"]["new"] == 0
    assert plan["summary"]["files_coming"] == 3 == plan["summary"]["files_coming_with_old"]
    assert plan["summary"]["coming"] == {"photos": 3, "videos": 0, "sidecars": 0, "files": 3}
    assert plan["summary"]["coming_with_old"] == plan["summary"]["coming"]
    assert plan["options"]["remember_skip"] is False

    # "No, skip them" travels with the plan and the run takes it.
    skip = client.call("plan", scan_id=scan["scan_id"],
                       options={"include_old": False, "remember_skip": True})
    assert skip["ready"] and skip["options"]["remember_skip"] is True
    assert list(work.iterdir()) == []                         # a plan writes nothing
    assert client.call("run", plan_id=skip["plan_id"])["state"] == "completed"
    after = client.call("plan", scan_id=scan["scan_id"], options={})
    assert after["summary"]["by_kind"]["photo"] == {**kinds["photo"], "new": 0,
                                                    "already_imported": 3}


def test_safe_to_format_looks_at_the_card_as_it_is_now(client, tmp_path):
    work, card = _ready(client, tmp_path)
    scan = client.call("scan", root=str(card))
    plan = client.call("plan", scan_id=scan["scan_id"])
    client.call("run", plan_id=plan["plan_id"])
    (card / "DCIM/100MSDCF/A7V99999.ARW").write_bytes(b"shot after the import" * 100)
    report = client.call("safe_to_format", scan_id=scan["scan_id"])
    assert report["counts"]["on_card"] == 4 and report["counts"]["never_imported"] == 1


def test_the_window_is_told_when_the_card_is_pulled_out(client, tmp_path):
    """A screen that shows a card asks this, and leaves when the card is gone."""
    work, card = _ready(client, tmp_path)
    scan = client.call("scan", root=str(card))
    assert client.call("source_present", scan_id=scan["scan_id"]) == {"present": True}
    away = card.with_name("pulled out")
    card.rename(away)
    assert client.call("source_present", scan_id=scan["scan_id"]) == {"present": False}
    away.rename(card)
    assert client.call("source_present", scan_id=scan["scan_id"]) == {"present": True}
    assert client.fail("source_present", scan_id="scan-404")["code"] == "bad_request"


def test_errors_carry_a_code_and_a_sentence(client, tmp_path):
    assert client.fail("no_such_thing")["code"] == "bad_request"
    assert client.fail("plan", scan_id="scan-404")["code"] == "bad_request"
    error = client.fail("scan", root=str(tmp_path / "nowhere"))
    assert error["code"] == "source_gone" and error["message"]
    assert client.fail("set_settings", patch={"folderz": {}})["code"] == "config"
    assert client.fail("apply_profile", profile="nobody")["code"] == "config"

    client.proc.stdin.write("this is not json\n")
    client.proc.stdin.flush()
    msg = client.read()
    assert msg["id"] is None and msg["error"]["code"] == "bad_request"
    assert client.call("ping") == {"busy": False}             # and it is still listening


def test_a_drive_that_is_not_connected_is_named_by_its_role(client, tmp_path):
    """The window says which drive is away in its own language: it needs the role."""
    work, card = _ready(client, tmp_path)
    scan = client.call("scan", root=str(card))
    work.rename(tmp_path / "work-unplugged")
    error = client.fail("plan", scan_id=scan["scan_id"], options={})
    assert error["code"] == "volume_not_found" and error["message"]
    assert error["details"]["drive"] == "working drive"


def test_an_error_says_its_case_as_a_word_the_window_can_translate(client, tmp_path):
    """`details.ui_reason` names the case where one code covers several; the window
    says it in its own language and never reads the English sentence."""
    _ready(client, tmp_path)
    gone = client.fail("scan", source="vol:NOT-HERE")
    assert gone["code"] == "error" and gone["details"]["ui_reason"] == "card_missing"
    assert client.fail("resume", session=404)["details"]["ui_reason"] == "run_missing"
    unknown = client.fail("set_settings", patch={"folderz": {}})
    assert unknown["code"] == "config" and unknown["details"]["ui_reason"] == "settings_unknown"
    wrong = client.fail("set_settings", patch={"names": {"photo": "{nope}"}})
    assert wrong["code"] == "config" and "ui_reason" not in wrong["details"]
    # The name lost {current_filename}: the window says it as on the settings screen.
    assert [(i["field"], i["code"]) for i in wrong["details"]["issues"]] == [("names.photo",
                                                                            "name")]
    assert wrong["details"]["problems"] == [i["message"] for i in wrong["details"]["issues"]]
    # A folder that is not there is not a card to put back: no reason.
    nowhere = client.fail("scan", root=str(tmp_path / "nowhere"))
    assert nowhere["code"] == "source_gone" and "ui_reason" not in nowhere["details"]


@pytest.mark.skipif(not hasattr(os, "chflags"), reason="needs the Mac's file flags")
def test_macos_saying_no_is_named_with_the_folder_and_stops_the_run(client, tmp_path):
    """A real "Operation not permitted" (EPERM) from macOS: a working drive whose folder is
    locked (the uchg flag) can be read but nothing can be made in it. The run stops with
    `not_permitted`, not file after file failing, and a project folder names the folder
    (decision 59). The drives and the sources answer with `problem_path` and `refused`."""
    import stat
    work, card = _ready(client, tmp_path)
    drives = client.call("drives")["drives"]
    assert drives[0]["problem_path"] == "" and drives[0]["connected"]
    assert client.call("sources")["refused"] == []
    scan = client.call("scan", root=str(card))
    plan = client.call("plan", scan_id=scan["scan_id"], options={})
    os.chflags(work, stat.UF_IMMUTABLE)
    try:
        result = client.call("run", plan_id=plan["plan_id"])
        assert result["state"] == "interrupted" and result["reason_code"] == "not_permitted"
        assert result["failed"] == 0 and result["left"] == 3
        assert "macOS did not let Muninn open" in result["reason"]
        error = client.fail("project_folder", project="Bali", month="2026-12", create=True)
        assert error["code"] == "not_permitted", error
        assert error["details"]["path"].startswith(str(work)) and error["details"]["step"]
    finally:
        os.chflags(work, 0)
    assert list(work.iterdir()) == []                         # nothing was written


def test_a_plan_with_an_open_question_cannot_run(client, tmp_path):
    work, card = _ready(client, tmp_path)
    (card / "DCIM/100MSDCF/A7V00000.xmp").write_text(
        '<x:xmpmeta><rdf:Description xmp:Rating="3"/></x:xmpmeta>', encoding="utf-8")
    scan = client.call("scan", root=str(card))
    plan = client.call("plan", scan_id=scan["scan_id"])
    assert not plan["ready"] and [n["type"] for n in plan["needs"]] == ["already_culled"]
    error = client.fail("run", plan_id=plan["plan_id"])
    assert error["code"] == "needs_answer" and error["details"]["needs"] == ["already_culled"]
    plan = client.call("plan", scan_id=scan["scan_id"], options={"already_culled": True})
    assert plan["ready"] and plan["summary"]["to_import"] == 1


def test_clips_are_planned_into_the_videos_inbox_with_no_question(client, tmp_path):
    """An import never asks about a project: a card of clips is ready at once, whatever
    folders the working drive has, and the plan names no folder to make."""
    work, card = _ready(client, tmp_path)
    clip = card / "PRIVATE/M4ROOT/CLIP"
    clip.mkdir(parents=True)
    (clip / "C0001.MP4").write_bytes(b"a clip" * 1000)
    scan = client.call("scan", root=str(card))
    plan = client.call("plan", scan_id=scan["scan_id"], items=True)
    assert plan["ready"] and plan["needs"] == [] and "new_folders" not in plan
    (video,) = [i for i in plan["items"] if i["kind"] == "video"]
    assert video["dest"].startswith("Videos Inbox/To Organize/")
    # An answer an older window would send is not an error, and changes nothing.
    again = client.call("plan", scan_id=scan["scan_id"], options={"places": {"2026-12": "X"}})
    # The free space is the disk's, which anything else on the Mac can change meanwhile.
    def counts(p): return {k: v for k, v in p["summary"].items() if k != "free_space"}
    assert again["ready"] and counts(again) == counts(plan)


def test_a_project_folder_is_made_on_request_and_never_replaced(client, tmp_path):
    work, _ = _ready(client, tmp_path)
    shown = client.call("project_folder", project="Lisbon", month="2026-12")
    months = shown.pop("months")
    assert "2026-12" in months and months == sorted(months) and len(months) >= 10
    assert shown == {"name": "2026-12-00-Lisbon", "month": "2026-12", "root": str(work),
                     "day": 0, "days": 0, "exists": False, "existing": [], "created": False,
                     "subfolders": ["2026-12-00-Lisbon/Photos/RAW", "2026-12-00-Lisbon/Videos"],
                     "words": []}
    assert list(work.iterdir()) == []                               # asking wrote nothing

    made = client.call("project_folder", project="Lisbon", month="2026-12", create=True)
    assert made["created"] and made["exists"] and made["existing"] == ["2026-12-00-Lisbon"]
    assert (work / "2026-12-00-Lisbon/Photos/RAW").is_dir()
    assert (work / "2026-12-00-Lisbon/Videos").is_dir()
    # A second project the same month: the first one is named, and stays as it is.
    second = client.call("project_folder", project="Porto", month="2026-12")
    assert second["exists"] is False and second["existing"] == ["2026-12-00-Lisbon"]
    error = client.fail("project_folder", project="Lisbon", month="2026-12", create=True)
    assert error["code"] == "destination_exists"
    assert client.fail("project_folder", project="X", month="December")["code"] == "config"
    # With no month, it is this month. With no project, the month alone.
    assert client.call("project_folder")["name"].endswith("-00")

    # A name that holds a day takes the day that is sent, and says the days of the month.
    client.call("set_settings", patch={"folders": {"month_folder": "{yyyy}-{mm}-{dd}-{project}",
                                                   "project_videos": "{project} Videos"}})
    dated = client.call("project_folder", project="Porto", month="2026-11", day=28)
    assert dated["name"] == "2026-11-28-Porto" and (dated["day"], dated["days"]) == (28, 30)
    assert dated["subfolders"] == ["2026-11-28-Porto/Photos/RAW", "2026-11-28-Porto/Porto Videos"]
    assert client.call("project_folder", project="Porto", month="2026-11")["day"] == 1
    assert client.fail("project_folder", project="Porto", month="2026-11", day=31)["code"] == "config"
    assert client.fail("project_folder", project="Porto", day="soon")["code"] == "bad_request"
    assert not (work / "2026-11-28-Porto").exists()

    # A "/" in the name: the project folder lies inside a folder, and `name` is the
    # path to it inside the drive.
    saved = client.call("set_settings",
                        patch={"folders": {"month_folder": "{yyyy}/{yy}{mm}{dd}-{project}"}})
    assert saved["issues"] == []
    assert client.call("preview", place="Lisbon")["layout"]["project_folder"].startswith("2026/26")
    nested = client.call("project_folder", project="Porto", month="2026-11", day=28, create=True)
    assert nested["name"] == "2026/261128-Porto" and nested["created"] is True
    assert nested["subfolders"] == ["2026/261128-Porto/Photos/RAW", "2026/261128-Porto/Porto Videos"]
    assert (work / "2026/261128-Porto/Porto Videos").is_dir()
    again = client.fail("project_folder", project="Porto", month="2026-11", day=28, create=True)
    assert again["code"] == "destination_exists"
    assert client.call("project_folder", project="Faro", month="2026-11")["existing"] \
        == ["2026/261128-Porto"]
    wrong = client.call("preview", patch={"folders": {"month_folder": "{yyyy}/../{project}"}})
    assert [(i["field"], i["code"]) for i in wrong["issues"]] == [("folders.month_folder", "path")]

    # More folders in every new project folder: lines of the settings. A line being
    # typed is shown line for line, and a line left empty is not saved.
    more = {"folders": {"project_extra": ["Exports", " ", "Photos/Edits ", "{project} Audio"]}}
    typing = client.call("preview", place="Lisbon", patch=more)
    assert typing["issues"] == []
    assert [rel.split("/")[-1] for rel in typing["layout"]["project_extra"]] \
        == ["Exports", "", "Edits", "Lisbon Audio"]
    saved = client.call("set_settings", patch=more)
    assert saved["settings"]["folders"]["project_extra"] == ["Exports", "Photos/Edits",
                                                              "{project} Audio"]
    plus = client.call("project_folder", project="Faro", month="2026-11", day=2, create=True)
    assert plus["subfolders"] == [
        "2026/261102-Faro/Photos/RAW", "2026/261102-Faro/Faro Videos", "2026/261102-Faro/Exports",
        "2026/261102-Faro/Photos/Edits", "2026/261102-Faro/Faro Audio"]
    assert all((work / rel).is_dir() for rel in plus["subfolders"])
    assert not (work / "2026/261128-Porto/Exports").exists()     # the one made before: as it was
    bad = {"folders": {"project_extra": ["Exports", "../Up", "{card_name}"]}}
    assert [(i["field"], i["code"]) for i in client.call("preview", patch=bad)["issues"]] == [
        ("folders.project_extra.1", "path"), ("folders.project_extra.2", "pattern")]
    assert client.fail("set_settings", patch=bad)["code"] == "config"

    # Words of your own: asked with the project, remembered for the next folder.
    template = {"folders": {
        "month_folder": "{YY}{MM}{DD}_{PROJECT}_{XX-LOCATION}_{SITE}",
        "lightroom": "RAW_{yy}{mm}{dd}_{project}_{xx-location}_{site}", "project_videos": "VIDEO",
        "project_extra": ["EXPORTS", "PROJECT FILES/EDIT"],
        "project_words": [{"name": "xx-location", "example": "XX-COUNTRY"}, {"name": "site"},
                          {"name": "unused"}]}}
    assert client.call("set_settings", patch=template)["issues"] == []
    asked = client.call("project_folder", project="Lisbon", month="2026-11", day=3)
    assert asked["name"] == "261103_Lisbon"
    assert asked["words"] == [{"name": "xx-location", "example": "XX-COUNTRY", "value": ""},
                              {"name": "site", "example": "", "value": ""}]
    made = client.call("project_folder", project="Lisbon", month="2026-11", day=3, create=True,
                       words={"xx-location": "PT-PORTUGAL", "site": "Belem"})
    assert made["name"] == "261103_Lisbon_PT-PORTUGAL_Belem"
    assert made["subfolders"][0] == made["name"] + "/RAW_261103_Lisbon_PT-PORTUGAL_Belem"
    again = client.call("project_folder", project="Porto", month="2026-11", day=4)
    assert [w["value"] for w in again["words"]] == ["PT-PORTUGAL", "Belem"]
    assert made["name"] in again["existing"]
    assert client.fail("project_folder", project="Porto", words=["site"])["code"] == "bad_request"
    wrong = client.call("preview", patch={"folders": {"project_words": [{"name": "my word"},
                                                                        {"name": "project"}]}})
    # The two words are refused, and so the names that used the words they replaced.
    assert [(i["field"], i["code"]) for i in wrong["issues"]] == [
        ("folders.project_words.0", "word"), ("folders.project_words.1", "word"),
        ("folders.lightroom", "pattern"), ("folders.month_folder", "pattern")]

    client.call("set_settings", patch={"folders": {"project_folders": False}})
    assert client.fail("project_folder", project="Porto", create=True)["code"] == "config"
    assert not (work / "2026-12-00-Porto").exists()


def test_the_copy_of_the_card_to_the_backup_drive_is_asked_for_and_guarded(client, tmp_path):
    """The copy itself is tested on the engine, with two drives. Here: how it is asked
    for, and that a folder on the working drive's own disk is never taken for a second one."""
    work, card = _ready(client, tmp_path)
    scan = client.call("scan", root=str(card))
    backup = {"mode": "field_backup", "to": "backup"}
    assert client.fail("plan", scan_id=scan["scan_id"], options=backup)["code"] == "config"

    same = client.fail("set_settings", patch={"backup_drive": {"path": str(work)}})
    assert same["code"] == "config"                          # the working drive itself: refused
    extra = tmp_path / "extra"
    extra.mkdir()
    saved = client.call("set_settings", patch={"backup_drive": {"path": str(extra)}})
    assert saved["issues"] == []
    assert [d["role"] for d in client.call("drives")["drives"]] == ["working", "backup"]

    # Another folder of the same disk: the saved settings cannot tell, the connected
    # drives can. A settings screen is told before anything is saved, and the plan refuses.
    shown = client.call("preview")
    assert [(i["field"], i["code"]) for i in shown["issues"]] == [("backup_drive", "same_drive")]
    assert client.call("drives")["drives"][1]["problem_code"] == "same_drive"
    error = client.fail("plan", scan_id=scan["scan_id"], options=backup)
    assert error["code"] == "config" and "same drive" in error["message"]
    clean = {"mode": "clean_import", "to": "backup"}
    assert client.fail("plan", scan_id=scan["scan_id"], options=clean)["code"] == "config"
    first = client.call("plan", scan_id=scan["scan_id"], options={"mode": "field_backup"})
    assert first["dest_root"] == str(work)                   # without `to`, the working drive
    assert list(extra.iterdir()) == []


def test_cancel_stops_a_run_which_can_then_be_continued(client, tmp_path):
    work, card = _ready(client, tmp_path, count=150, size=200_000)
    scan = client.call("scan", root=str(card))
    plan = client.call("plan", scan_id=scan["scan_id"])
    run_id = client.send("run", plan_id=plan["plan_id"])
    sent = []

    def on_event(event):
        if not sent and event["data"].get("files_done", 0) >= 2:
            sent.append(client.send("cancel", id=run_id))

    answers = {}
    while run_id not in answers:
        msg = client.read()
        if "event" in msg:
            on_event(msg)
        else:
            answers[msg["id"]] = msg
    result = answers[run_id]["result"]
    assert sent, "the run finished before anything could be cancelled"
    assert result["state"] == "cancelled" and 0 < result["done"] < 150 and result["left"] > 0
    assert result["reason_code"] == "cancelled"
    if sent[0] not in answers:
        assert client.wait(sent[0])["result"] == {"cancelled": True}

    (waiting,) = client.call("unfinished")["unfinished"]
    assert waiting["id"] == result["id"] and waiting["to"] == "working"
    # A new plan of the same card says so instead of starting over on top of it.
    blocked = client.call("plan", scan_id=scan["scan_id"])
    assert [n["type"] for n in blocked["needs"]] == ["unfinished_run"]

    done = client.call("resume", session=result["id"])
    assert done["state"] == "completed" and done["done"] == 150
    files = sorted(p.name for p in (work / "Photos Inbox" / "To Cull").iterdir())
    assert len(files) == 150 and not any(f.startswith(".") for f in files)


def test_when_the_window_goes_away_the_run_stops_and_is_offered_again(tmp_path):
    client = Client(tmp_path / "data")
    work, card = _ready(client, tmp_path, count=150, size=200_000)
    scan = client.call("scan", root=str(card))
    plan = client.call("plan", scan_id=scan["scan_id"])
    client.send("run", plan_id=plan["plan_id"])
    while True:
        msg = client.read()
        if "event" in msg and msg["data"].get("files_done", 0) >= 2:
            break
    assert client.close() == 0                    # stdin closed: the engine stops by itself

    second = Client(tmp_path / "data")
    (waiting,) = second.call("hello")["unfinished"]
    assert waiting["state"] == "cancelled" and waiting["left"] > 0
    assert second.call("resume", session=waiting["id"])["state"] == "completed"
    assert len(list((work / "Photos Inbox" / "To Cull").iterdir())) == 150
    second.call("shutdown")
    assert second.close() == 0


def test_a_profile_is_listed_once_even_when_its_folder_is_named_twice(tmp_path):
    folder = ENGINE_DIR.parent / "profiles"
    c = Client(tmp_path / "data", MUNINN_PROFILES=os.pathsep.join([str(folder), str(folder)]))
    try:
        ids = [p["id"] for p in c.call("list_profiles")["profiles"]]
    finally:
        c.close()
    assert sorted(ids) == sorted(set(ids)) and "example" in ids


def test_a_run_says_whether_the_card_is_to_be_copied_to_the_backup_drive(client, tmp_path):
    """The engine decides, from the settings: the window copies the card, offers it, or
    does nothing. A folder on the working drive's own disk is never a backup drive."""
    work, card = _ready(client, tmp_path)
    backup = tmp_path / "backup"
    backup.mkdir()
    client.call("set_settings", patch={"backup_drive": {"path": str(backup)},
                                       "import": {"backup_card": "always"}})
    assert client.fail("set_settings", patch={"import": {"backup_card": "sometimes"}}
                       )["code"] == "config"
    scan = client.call("scan", root=str(card))
    plan = client.call("plan", scan_id=scan["scan_id"], options={})
    result = client.call("run", plan_id=plan["plan_id"])
    assert result["state"] == "completed"
    assert result["card_copy"] == {"wanted": "always", "layout": "card", "name": str(backup), "connected": False,
                                   "problem_code": "config"}
    safe = client.call("safe_to_format", scan_id=scan["scan_id"])
    assert safe["copies"] == 1 and safe["safe"] is False
    assert [(p["role"], p["files"], p["of"]) for p in safe["places"]] == [
        ("working", 3, 3), ("backup", 0, 3)]
    assert safe["why"] == [{"code": "no_second_copy", "count": 3}]
    assert list(backup.iterdir()) == []
    for gone in ("verify_second_copies", "archive_plan", "archive_run"):
        assert client.fail(gone)["code"] == "bad_request"


def test_the_backup_drive_can_get_the_import_in_its_folders(client, tmp_path):
    """Decision 49: what the backup drive gets is a setting, and every answer about the
    copy says which it is. The copy itself is tested on the engine, with two drives."""
    work, card = _ready(client, tmp_path)
    backup = tmp_path / "backup"
    backup.mkdir()
    assert client.call("get_settings")["settings"]["import"]["backup_layout"] == "card"
    assert client.fail("set_settings", patch={"import": {"backup_layout": "mirror"}}
                       )["code"] == "config"
    client.call("set_settings", patch={"backup_drive": {"path": str(backup)},
                                       "import": {"backup_layout": "import"}})
    scan = client.call("scan", root=str(card))
    room = client.call("room", scan_id=scan["scan_id"], options={"already_culled": False})
    assert [d["role"] for d in room["drives"]] == ["working", "backup"]
    plan = client.call("plan", scan_id=scan["scan_id"], options={})
    result = client.call("run", plan_id=plan["plan_id"])
    assert result["layout"] == "" and result["to"] == "working"
    assert result["card_copy"]["layout"] == "import"
    # The backup folder is on the working drive's own disk here: refused, as with the card.
    copy = client.fail("plan", scan_id=scan["scan_id"],
                       options={"mode": "field_backup", "to": "backup"})
    assert copy["code"] == "config" and "same drive" in copy["message"]
    assert list(backup.iterdir()) == []


def test_the_room_of_each_drive_is_known_before_anything_starts(client, tmp_path):
    work, card = _ready(client, tmp_path)
    scan = client.call("scan", root=str(card))
    room = client.call("room", scan_id=scan["scan_id"], options={"already_culled": False})
    working = room["drives"][0]
    assert working["role"] == "working" and working["connected"] and working["free"] > 0
    assert set(working["ways"]) == {"clean_import", "field_backup"}
    assert working["ways"]["clean_import"]["needed"] == scan["bytes"]
    assert working["ways"]["clean_import"]["fits"] is True
    assert list(work.iterdir()) == []                         # asking writes nothing
    assert client.fail("room", scan_id="scan-nope")["code"] == "bad_request"


def test_a_new_setup_asks_where_each_clean_import_goes(client, tmp_path):
    """Decision 56: "Ask where to import" is on until it is turned off."""
    assert client.call("get_settings")["settings"]["import"]["ask_where"] is True
    work = tmp_path / "work"
    work.mkdir()
    client.call("set_settings", patch={"working_drive": {"path": str(work)}})
    scan = client.call("scan", root=str(_card(tmp_path / "card")))
    plan = client.call("plan", scan_id=scan["scan_id"], options={})
    assert plan["needs"][0] == {"type": "where", "choice": "", "project": None}
    assert list(work.iterdir()) == []                         # asking writes nothing


def test_an_import_into_a_project_and_its_row_until_mark_as_done(client, tmp_path):
    work, card = _ready(client, tmp_path)
    scan = client.call("scan", root=str(card))
    assert "where" not in [n["type"] for n in
                           client.call("plan", scan_id=scan["scan_id"], options={})["needs"]]
    client.call("set_settings", patch={"import": {"ask_where": True}})
    assert client.fail("set_settings", patch={"import": {"ask_where": "yes"}})["code"] == "config"
    made = client.call("project_folder", project="Lisbon", month="2026-12", create=True)
    plan = client.call("plan", scan_id=scan["scan_id"], options={})
    assert plan["needs"][0] == {"type": "where", "choice": "", "project": None}

    listed = client.call("projects")
    assert [(p["folder"], p["layout"], p["photos"], p["inbox"], p["videos"])
            for p in listed["projects"]] == [
        (made["name"], "template", "Photos Inbox/To Cull", "Photos Inbox", "Videos")]
    other = work / "Client reels"
    other.mkdir()
    one = client.call("projects", folder=str(other))["projects"]
    assert one[0]["layout"] == "other"
    assert one[0]["new"] == ["Photos Inbox/To Cull", "Videos Inbox"]
    assert client.fail("projects", folder=str(tmp_path))["code"] == "config"
    assert client.fail("plan", scan_id=scan["scan_id"], options={"into": "Nowhere"})["code"] == "config"

    plan = client.call("plan", scan_id=scan["scan_id"], options={"into": made["name"]})
    assert plan["ready"] and plan["summary"]["into"]["folder"] == made["name"]
    ran = client.call("run", plan_id=plan["plan_id"])
    assert ran["state"] == "completed" and ran["into"] == made["name"]
    assert [f["path"] for f in ran["folders"]] == [f"{made['name']}/Photos Inbox/To Cull"]
    assert len(list((work / made["name"] / "Photos Inbox/To Cull").iterdir())) == 3
    assert list((work / made["name"] / "Photos/RAW").iterdir()) == []
    rows = client.call("overview", look=False)["projects"]
    assert [(r["folder"], r["photos"], r["videos"]) for r in rows] == [(made["name"], 3, 0)]
    assert client.call("plan", scan_id=scan["scan_id"], options={})["needs"][0]["choice"] == made["name"]

    assert client.call("project_done", folder=made["name"]) == {"folder": made["name"], "done": True}
    assert client.call("overview", look=False)["projects"] == []
    client.call("project_done", folder=made["name"], done=False)
    assert len(client.call("overview", look=False)["projects"]) == 1
    assert client.fail("project_done")["code"] == "bad_request"
    assert client.fail("project_done", folder=made["name"], done="no")["code"] == "bad_request"


def test_a_project_inbox_has_the_to_cull_and_to_import_folders_of_the_main_one(client, tmp_path):
    """Decision 57: into a project, a card with marked photos is asked whether it was
    culled, and its marked photos then wait in the project's To Import folder."""
    work, card = _ready(client, tmp_path)
    (card / "DCIM/100MSDCF/A7V00000.xmp").write_text(
        '<x:xmpmeta><rdf:Description xmp:Rating="3"/></x:xmpmeta>', encoding="utf-8")
    client.call("set_settings", patch={"import": {"ask_where": True}})
    made = client.call("project_folder", project="Lisbon", month="2026-12", create=True)
    scan = client.call("scan", root=str(card))
    plan = client.call("plan", scan_id=scan["scan_id"], options={"into": made["name"]})
    assert [n["type"] for n in plan["needs"]] == ["already_culled"]
    plan = client.call("plan", scan_id=scan["scan_id"],
                       options={"into": made["name"], "already_culled": True})
    assert plan["ready"] and (plan["summary"]["to_cull"], plan["summary"]["to_import"]) == (2, 1)
    ran = client.call("run", plan_id=plan["plan_id"])
    inbox = f"{made['name']}/Photos Inbox"
    assert [(f["path"], f["photos"]) for f in ran["folders"]] == [
        (f"{inbox}/To Cull", 2), (f"{inbox}/To Import", 1)]
    assert not (work / "Photos Inbox").exists()


def test_photos_straight_into_the_project_photo_folder_when_the_settings_say_so(client, tmp_path):
    """``import.project_photos`` = "photo_folder" (decision 46): the projects listing and
    the run name the project's photo folder, which only gets new files."""
    work, card = _ready(client, tmp_path)
    assert client.fail("set_settings", patch={"import": {"project_photos": "RAW"}})["code"] == "config"
    client.call("set_settings", patch={"import": {"ask_where": True, "project_photos": "photo_folder"}})
    assert client.call("get_settings")["settings"]["import"]["project_photos"] == "photo_folder"
    made = client.call("project_folder", project="Lisbon", month="2026-12", create=True)
    raw = work / made["name"] / "Photos/RAW"
    (raw / "kept.ARW").write_bytes(b"culled before")
    listed = client.call("projects")["projects"]
    assert [(p["photos"], p["videos"]) for p in listed] == [("Photos/RAW", "Videos")]
    scan = client.call("scan", root=str(card))
    plan = client.call("plan", scan_id=scan["scan_id"], options={"into": made["name"]})
    ran = client.call("run", plan_id=plan["plan_id"])
    assert ran["state"] == "completed"
    assert [f["path"] for f in ran["folders"]] == [f"{made['name']}/Photos/RAW"]
    assert len(list(raw.iterdir())) == 4 and (raw / "kept.ARW").read_bytes() == b"culled before"
    assert not (work / made["name"] / "Photos Inbox").exists()


def test_reading_the_working_drive_first(client, tmp_path):
    work, card = _ready(client, tmp_path)
    raw = work / "2026-11-00-Hawaii" / "Photos" / "RAW"
    raw.mkdir(parents=True)
    shutil.copy(sorted(card.rglob("*.ARW"))[0], raw / "filed-long-ago.ARW")

    scan = client.call("scan", root=str(card))
    plan = client.call("plan", scan_id=scan["scan_id"])
    assert plan["ready"] is False
    assert plan["needs"][0] == {"type": "learn_drive", "folders": 1, "names": ["2026-11-00-Hawaii"]}
    assert client.call("plan", scan_id=scan["scan_id"], options={"skip_learning": True})["ready"]

    assert client.call("learn") == {"folders": 1, "files": 1, "added": 1, "known": 0}
    learn = [e["data"] for e in client.events if e["data"].get("phase") == "learn"]
    assert learn and learn[0]["folder"] == "2026-11-00-Hawaii" and learn[0]["folders_total"] == 1

    plan = client.call("plan", scan_id=scan["scan_id"])
    assert plan["ready"] and plan["needs"] == []
    assert plan["summary"]["already_imported"] == 1 and plan["summary"]["photos_new"] == 2
    assert sorted(p.name for p in work.rglob("*") if p.is_file()) == ["filed-long-ago.ARW"]

    # Known by a quick look is said as such, apart from the photos never brought in,
    # and the full comparison turns it into a checked copy.
    safe = client.call("safe_to_format", scan_id=scan["scan_id"])
    assert safe["counts"]["quick_look"] == 1 and safe["counts"]["never_imported"] == 3
    assert safe["why"][:2] == [{"code": "never_imported", "count": 2},
                               {"code": "quick_look", "count": 1}]
    assert safe["places"][0]["files"] == 0
    client.events.clear()
    assert client.call("confirm_copies", scan_id=scan["scan_id"]) == {
        "looked_at": 1, "confirmed": 1, "different": 0}
    steps = [e["data"] for e in client.events if e["data"].get("phase") == "verify"]
    assert (steps[0]["done"], steps[0]["total"]) == (0, 1)      # later ones may be spaced out
    safe = client.call("safe_to_format", scan_id=scan["scan_id"])
    assert safe["counts"]["quick_look"] == 0 and safe["places"][0]["files"] == 1
    assert sorted(p.name for p in work.rglob("*") if p.is_file()) == ["filed-long-ago.ARW"]


def test_profiles_say_whose_they_are_and_what_they_would_do(tmp_path):
    """The first start shows each setup with where a photo and a clip would go."""
    folder = ENGINE_DIR.parent / "profiles"
    c = Client(tmp_path / "data", MUNINN_PROFILES=str(folder))
    try:
        profiles = {p["id"]: p for p in c.call("list_profiles")["profiles"]}
        assert profiles["example"]["name"] == "Example" and profiles["example"]["note"]
        shown = c.call("preview", profile="example", place="Lisbon")
        assert shown["working_drive"] == "MY SSD" and shown["backup_drive"] == "MY BACKUP"
        layout = shown["layout"]
        assert layout["photo"].startswith("Inbox/Unsorted/") and layout["photo"].endswith(
            "_DSC00001.ARW")
        assert layout["video"].startswith("Footage Inbox/Unsorted/")
        assert layout["day_folder"] in layout["video"].split("/")[1:-1]
        assert layout["project_folder"].endswith(" Lisbon")
        assert layout["project_subfolders"] == [layout["project_folder"] + "/Photos/RAW",
                                                layout["project_folder"] + "/Footage"]
        # Looking at a profile does not apply it.
        assert c.call("get_settings")["settings"]["working_drive"]["name"] == ""
        assert not (tmp_path / "data" / "settings.json").exists()
    finally:
        c.close()


def test_preview_follows_a_change_before_it_is_saved(client, tmp_path):
    _ready(client, tmp_path)
    before = client.call("preview")["layout"]["photo"]
    after = client.call("preview", patch={"names": {"photo": "{yyyy}_{current_filename}"},
                                          "folders": {"to_cull": "Sort me"}})["layout"]["photo"]
    assert before.startswith("Photos Inbox/To Cull/")
    assert after.startswith("Photos Inbox/Sort me/") and "_DSC00001.ARW" in after
    # The word was first written {name}: typed that way, it gives the same example.
    older = client.call("preview", patch={"names": {"photo": "{yyyy}_{name}"},
                                          "folders": {"to_cull": "Sort me"}})
    assert older["issues"] == [] and older["layout"]["photo"] == after
    assert client.call("preview")["layout"]["photo"] == before          # nothing was saved
    assert client.fail("preview", patch={"foldrs": {}})["code"] == "config"
    # The two folders of a project folder are the two settings, and nothing else: a
    # videos folder that was renamed does not leave the old one behind.
    renamed = client.call("preview", place="Lisbon", patch={"folders": {
        "project_videos": "Footage", "lightroom": "Stills"}})["layout"]
    assert renamed["project_subfolders"] == [renamed["project_folder"] + "/Stills",
                                             renamed["project_folder"] + "/Footage"]
    plain = client.call("preview", patch={"folders": {"month_folder": "{yyyy}-{mm}"}})["layout"]
    assert plain["project_folder"].count("-") == 1
    # With no project folders, the screen is told so and has none to draw.
    none = client.call("preview", patch={"folders": {"project_folders": False}})["layout"]
    assert none["project_folders"] is False and none["project_folder"] == ""
    assert none["project_subfolders"] == [] and none["video"].startswith("Videos Inbox/")
    assert client.fail("preview", patch={"folders": {"videos": "Videos"}})["code"] == "config"


def test_preview_shows_where_marked_photos_and_a_field_backup_go(client, tmp_path):
    """Marked photos of a culled card go straight into To Import unless the settings ask
    for months inside it, and a field backup's folder is named by a pattern of the settings."""
    _ready(client, tmp_path)
    layout = client.call("preview", place="Lisbon")["layout"]
    assert layout["pick"].split("/")[:-1] == ["Photos Inbox", "To Import"]
    day = layout["day"]                                   # the day of the sample files
    assert layout["card_backup"].startswith(f"Card Backups/{day} ")
    by_month = client.call("preview", place="Lisbon",
                           patch={"import": {"picks_by_month": True}})["layout"]
    assert by_month["pick"].split("/")[:-1] == ["Photos Inbox", "To Import", day[:7] + "-00"]
    named = client.call("preview", patch={"folders": {
        "card_backup_folder": "{card_name} {yyyymmdd}"}})["layout"]
    assert named["card_backup"].endswith(" " + day.replace("-", ""))
    wrong = client.call("preview", patch={"folders": {"card_backup_folder": "{card}"}})
    assert wrong["layout"] is None
    assert [(i["field"], i["code"]) for i in wrong["issues"]] == [
        ("folders.card_backup_folder", "pattern")]
    assert client.fail("set_settings",
                       patch={"folders": {"card_backup_folder": " "}})["code"] == "config"


def test_a_pattern_muninn_cannot_use_is_named_and_never_saved(client, tmp_path):
    """A name pattern with an unknown word between braces would stop an import halfway.
    The setup screen is told which setting it is, and the engine refuses to save it."""
    _ready(client, tmp_path)
    shown = client.call("preview", patch={"names": {"photo": "{year}-{current_filename}"}})
    assert shown["layout"] is None
    assert [(i["field"], i["code"]) for i in shown["issues"]] == [("names.photo", "pattern")]
    assert "year" in shown["issues"][0]["message"]
    for patch in ({"names": {"photo": "{year}-{current_filename}"}},
                  {"names": {"video": "{yyyymmdd}"}},
                  {"folders": {"month_folder": "{yyyy}-{month}-{place}"}},
                  {"folders": {"day_folder": "{yyyy}-{mm}-{"}}, {"folders": {"inbox": ""}}):
        assert client.fail("set_settings", patch=patch)["code"] == "config", patch
    kept = client.call("get_settings")
    assert kept["issues"] == []
    assert kept["settings"]["names"]["photo"] == "{yyyymmdd}-{current_filename}"
    assert client.call("preview")["layout"]["photo"].startswith("Photos Inbox/To Cull/")


def test_a_setup_being_looked_at_says_which_of_its_drives_are_here(client, tmp_path):
    """The setup screen marks a drive that is not connected before anything is saved."""
    _ready(client, tmp_path)
    here = tmp_path / "second"
    here.mkdir()
    shown = client.call("preview", patch={
        "working_drive": {"name": "", "uuid": "", "path": str(tmp_path / "nowhere")},
        "backup_drive": {"path": str(here)}})
    by_role = {d["role"]: d for d in shown["drives"]}
    assert by_role["working"]["connected"] is False
    assert by_role["working"]["problem_code"] == "volume_not_found"
    assert by_role["backup"]["connected"] is True and by_role["backup"]["problem_code"] == ""
    # The setup in use did not move.
    now = {d["role"]: d for d in client.call("drives")["drives"]}
    assert now["working"]["connected"] is True and "backup" not in now
    assert client.call("preview", patch={"working_drive": {"name": "", "uuid": "", "path": ""}}
                       )["issues"][0] == {"field": "working_drive", "code": "missing",
                                          "message": "no working drive is set"}


def test_the_overview_without_a_card(client, tmp_path):
    work, card = _ready(client, tmp_path)
    scan = client.call("scan", root=str(card))
    plan = client.call("plan", scan_id=scan["scan_id"], options={})
    client.call("run", plan_id=plan["plan_id"])

    view = client.call("overview")
    assert sorted(view) == ["inbox", "moved", "projects", "sorted", "videos_inbox", "working"]
    assert view["projects"] == []           # "Ask where to import" is off
    assert view["videos_inbox"] == {"path": "Videos Inbox/To Organize", "photos": 0, "videos": 0,
                                    "others": 0, "from": "", "to": ""}
    assert view["working"]["connected"] and view["working"]["root"] == str(work)
    assert view["moved"] == {"checked": 3, "moved": 0, "cleared": 0, "missing": 0, "back": 0}
    assert [f["key"] for f in view["inbox"]["folders"]] == ["to_cull", "to_import", "to_delete"]
    assert view["inbox"]["photos"] == 3 and view["sorted"]["waiting"] == 3
    assert client.call("overview", look=False)["moved"] is None
    # A clip that waits to be organized is counted from the folder, with its day.
    clip = card / "PRIVATE/M4ROOT/CLIP"
    clip.mkdir(parents=True)
    (clip / "C0001.MP4").write_bytes(b"a clip" * 1000)
    scan = client.call("scan", root=str(card))
    client.call("run", plan_id=client.call("plan", scan_id=scan["scan_id"])["plan_id"])
    waiting = client.call("overview")["videos_inbox"]
    assert waiting["videos"] == 1 and waiting["photos"] == 0
    # Settings the window sends for what a clean import takes are accepted, and a wrong
    # one is named.
    saved = client.call("set_settings", patch={
        "names": {"rename_photos": False, "rename_videos": True, "keep_clip_xml": True},
        "picks": {"stars_min": 3, "color_labels": False}, "import": {"old_photos": "leave_out"}})
    assert saved["settings"]["names"]["rename_photos"] is False and saved["issues"] == []
    assert client.call("preview")["layout"]["photo"].endswith("/DSC00001.ARW")
    wrong = client.call("preview", patch={"picks": {"stars_min": 9}})
    assert [(i["field"], i["code"]) for i in wrong["issues"]] == [("picks.stars_min", "choice")]
    assert client.fail("set_settings", patch={"names": {"date_undated_videos": True}})["code"] == "config"


def test_cloud_api_upload_and_resume_over_protocol(tmp_path):
    """plan_upload, run_upload and resume over JSON Lines, keeping Safe to format off."""
    import http.server
    import threading

    secret = "protocol-upload-token-123"
    received: dict[str, bytes] = {}
    fail_once = {"armed": True}
    lock = threading.Lock()

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, format, *args):  # noqa: A002
            pass

        def _json(self, code, data):
            raw = json.dumps(data).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)))
            if self.headers.get("Authorization") != f"Bearer {secret}":
                self._json(401, {"error": "unauthorized"})
                return
            if self.path == "/presign":
                self._json(200, {"uploadUrl": f"http://127.0.0.1:{port}/put/{body['filename']}",
                                 "key": f"k/{body['filename']}"})
            elif self.path == "/complete":
                self._json(200, {"ok": True})
            else:
                self._json(404, {"error": "not found"})

        def do_PUT(self):
            raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            assert "Authorization" not in self.headers
            with lock:
                if fail_once["armed"] and self.path.endswith("A7V00001.ARW"):
                    fail_once["armed"] = False
                    self._json(500, {"error": "temporary"})
                    return
                received[self.path] = raw
            self.send_response(200)
            self.send_header("Content-Length", "0")
            self.end_headers()

    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = httpd.server_address[1]
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    c = Client(tmp_path / "data", MUNINN_CLOUD_TOKEN=secret)
    try:
        work, card = _ready(c, tmp_path, count=2, size=12_000)
        c.call("set_settings", patch={
            "cloud": {
                "method": "api",
                "api": {
                    "mode": "presigned",
                    "presign_url": f"http://127.0.0.1:{port}/presign",
                    "complete_url": f"http://127.0.0.1:{port}/complete",
                    "auth_env": "MUNINN_CLOUD_TOKEN",
                },
            },
        })
        scan = c.call("scan", root=str(card))
        plan = c.call("plan_upload", scan_id=scan["scan_id"], items=True)
        assert plan["mode"] == "cloud_upload" and plan["summary"]["to_upload"] == 2
        assert received == {}

        first = c.call("run_upload", plan_id=plan["plan_id"])
        assert first["kind"] == "cloud_upload" and first["state"] == "completed_with_errors"
        assert first["done"] == 1 and first["failed"] == 1

        resumed = c.call("resume", session=first["id"])
        assert resumed["state"] == "completed" and resumed["done"] == 2
        assert len(received) == 2
        assert c.call("safe_to_format", scan_id=scan["scan_id"])["safe"] is False
    finally:
        c.close()
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=5)
