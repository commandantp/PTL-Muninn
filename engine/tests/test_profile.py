"""Guarantee: one person's setup is a profile (a JSON file), not a different application."""

import json
import re
import subprocess
import sys
from datetime import date
from pathlib import Path, PurePosixPath

import pytest

from helpers import World
from muninn.config import (DEFAULTS, Settings, apply_profile, find_profile, load_profile,
                           load_settings, unknown_keys)
from muninn.engine import Engine
from muninn.errors import ConfigError
from muninn.planner import PlanOptions, preview_layout
from muninn.platform import PlatformAdapter

REPO = Path(__file__).resolve().parents[2]
PACKAGE = REPO / "engine" / "muninn"
PROFILES = REPO / "profiles"
SYSTEM_ONLY = {PACKAGE / "platform" / f"{name}.py" for name in ("macos", "windows", "linux")}
CORE = sorted(p for p in PACKAGE.rglob("*.py") if p not in SYSTEM_ONLY)
DRIVES = ("working_drive", "backup_drive")


def _without_drives(profile: dict) -> dict:
    return {k: v for k, v in profile.items() if k not in DRIVES}


def test_the_core_names_no_drive_no_person_and_no_mac_folder():
    personal = ["GEKO", "DRAGON", "LIZARD", "Pierre", "Polynesia", "PTLMuninn"]
    mac = ["/Volumes", "/Users/", "~/Pictures", "~/Library", "/opt/homebrew", "diskutil",
           "F_FULLFSYNC", "F_NOCACHE", "renamex_np"]
    windows = ["LOCALAPPDATA", "ProgramFiles", "kernel32", "C:\\"]
    linux = ["/proc/", "/dev/disk", "/sys/", "O_DIRECT", "renameat2", "XDG_DATA_HOME"]
    for path in CORE:
        text = path.read_text(encoding="utf-8")
        for word in personal + mac + windows + linux:
            assert word not in text, f"{word!r} is written in {path.relative_to(REPO)}"


def test_only_the_adapter_package_talks_to_the_operating_system():
    mac_modules = re.compile(r"^\s*(?:import|from)\s+(fcntl|ctypes|plistlib|pwd|grp|winreg|msvcrt)\b", re.M)
    for path in CORE:
        text = path.read_text(encoding="utf-8")
        assert not mac_modules.search(text), f"{path.relative_to(REPO)} imports a system module"
        if path.parent.name != "platform":
            assert "sys.platform" not in text and "platform.system" not in text, path.name
            for system in ("macos", "windows", "linux"):
                assert f"platform.{system}" not in text and f"from .{system}" not in text, path.name


def test_the_engine_loads_without_the_mac_adapter():
    code = ("import sys, muninn.engine, muninn.planner, muninn.ledger, muninn.copier, "
            "muninn.cards, muninn.metadata, muninn.config; "
            "sys.exit(1 if 'muninn.platform.macos' in sys.modules else 0)")
    assert subprocess.run([sys.executable, "-c", code], cwd=REPO / "engine").returncode == 0


def test_the_neutral_defaults_belong_to_nobody():
    settings = Settings({})
    assert settings["working_drive"] == {"name": "", "uuid": "", "path": ""}
    assert settings["backup_drive"] == {"name": "", "uuid": "", "path": ""}
    assert settings.has_backup_drive() is False and settings["profile_name"] == ""
    assert settings["video_cameras"]["subfolders"] == {}
    assert settings.problems() == ["no working drive is set"]


@pytest.mark.parametrize("name", sorted(p.stem for p in PROFILES.glob("*.json")))
def test_every_profile_in_the_repository_is_valid(name):
    profile = load_profile(find_profile(name, [PROFILES]))
    assert unknown_keys(profile) == []
    assert Settings(profile).problems() == []


def test_the_ptl_profile_carries_the_whole_personal_setup():
    settings = Settings(load_profile(PROFILES / "ptl.json"))
    assert settings["working_drive"]["name"] == "GEKO 1-1"
    assert settings["backup_drive"]["name"] == "DRAGON 2-1"
    assert settings["folders"]["month_folder"] == "{yyyy}-{mm}-00-{project}"
    assert settings.folder("to_cull") == ("To Cull",)
    assert settings["names"]["video"] == "{yyyymmdd}-{current_filename}"
    assert settings["video_cameras"]["mode"] == "per_camera"
    assert settings["video_cameras"]["subfolders"]["ILCE-7M5"] == "A7V"
    assert settings["safe_to_format"] == {"trust_recorded_days": 0}
    assert settings["import"]["backup_card"] == "ask"


def test_applying_a_profile_writes_settings_and_keeps_what_it_does_not_mention(tmp_path):
    apply_profile(tmp_path, {"working_drive": {"name": "A"}, "picks": {"stars_min": 3}})
    assert json.loads((tmp_path / "settings.json").read_text())["picks"]["stars_min"] == 3
    apply_profile(tmp_path, {"working_drive": {"name": "B"}})
    settings = load_settings(tmp_path)
    assert settings["working_drive"]["name"] == "B" and settings["picks"]["stars_min"] == 3


def test_a_typing_mistake_in_a_profile_is_refused(tmp_path):
    with pytest.raises(ConfigError, match="working_drives"):
        apply_profile(tmp_path, {"working_drives": {"name": "A"}})
    with pytest.raises(ConfigError, match="folders.to_cul"):
        apply_profile(tmp_path, {"folders": {"to_cul": "x"}})
    assert not (tmp_path / "settings.json").exists()


def _card(world):
    world.card.photo("A7V00001.ARW", "2026-12-04T10:00:00.000")
    world.card.sony_clip("C0012.MP4")
    world.card.gopro_clip("GX011519.MP4")


def test_the_ptl_profile_gives_the_ptl_layout(tmp_path):
    world = World(tmp_path, profile=_without_drives(load_profile(PROFILES / "ptl.json")))
    world.month("2026-12-00-Polynesia")
    _card(world)
    world.import_card()
    assert world.files_under(world.work) == [
        "Photos Inbox/To Cull/20261204-A7V00001.ARW",
        "Videos Inbox/To Organize/2026-12-04/A7V/20261204-C0012.MP4",
        "Videos Inbox/To Organize/2026-12-04/GoPro/20261204-GX011519.MP4"]
    assert world.engine.project_folder("Lisbon", "2026-12")["subfolders"] == [
        "2026-12-00-Lisbon/Photos/RAW", "2026-12-00-Lisbon/Videos"]
    world.engine.close()


def test_another_profile_gives_another_layout_with_the_same_engine(tmp_path):
    world = World(tmp_path, profile=_without_drives(load_profile(PROFILES / "example.json")))
    (world.work / "2026-12 Tahiti").mkdir()
    _card(world)
    world.import_card()
    assert world.files_under(world.work) == [
        "Footage Inbox/Unsorted/20261204/GoPro/GX011519.MP4",
        "Footage Inbox/Unsorted/20261204/ILCE-7M5/C0012.MP4",
        "Inbox/Unsorted/2026-12-04_A7V00001.ARW"]
    assert world.engine.project_folder("Tahiti", "2026-12")["subfolders"] == [
        "2026-12 Tahiti/Photos/RAW", "2026-12 Tahiti/Footage"]
    world.engine.close()


def test_a_new_setup_files_a_card_as_the_ptl_profile_does(tmp_path):
    """The app shows a new person one setup screen with only the drives to choose.

    What is already filled in comes from the engine's own defaults, and it has to be the
    layout of the PTL profile: the same folders, names, picks and rules, down to where a
    card's files land. Only the drives, and what belongs to one person's tools, differ:
    the names that person gave to their own cameras are among those.
    """
    profile = load_profile(PROFILES / "ptl.json")
    for section in ("folders", "names", "picks", "safe_to_format", "import"):
        for key, value in profile[section].items():
            assert DEFAULTS[section][key] == value, f"{section}.{key}"
    assert DEFAULTS["video_cameras"]["mode"] == profile["video_cameras"]["mode"]
    assert DEFAULTS["video_cameras"]["action_makes"] == profile["video_cameras"]["action_makes"]
    assert not DEFAULTS["working_drive"]["name"] and not DEFAULTS["backup_drive"]["name"]
    assert [i["field"] for i in Settings({}).issues()] == ["working_drive"]

    landed = []
    ptl = _without_drives(profile)
    ptl["video_cameras"] = {**ptl["video_cameras"], "subfolders": {}}
    new = {"video_cameras": {"mode": DEFAULTS["video_cameras"]["mode"]}}   # not the test world's
    for name, setup in (("new", new), ("ptl", ptl)):
        world = World(tmp_path / name, profile=setup)
        world.month("2026-12-00-Polynesia")
        _card(world)
        world.import_card()
        landed.append(world.files_under(world.work))
        world.engine.close()
    assert landed[0] == landed[1] and len(landed[0]) == 3
    assert "Videos Inbox/To Organize/2026-12-04/ILCE-7M5/20261204-C0012.MP4" in landed[0]


@pytest.mark.parametrize("name", ["ptl", "example"])
def test_the_preview_shows_exactly_what_an_import_does(tmp_path, name):
    """The app shows where a sample photo and clip would go: it must not be a guess."""
    profile = _without_drives(load_profile(PROFILES / f"{name}.json"))
    world = World(tmp_path, profile=profile, today=date(2026, 12, 4))
    shown = preview_layout(Settings(profile), "Lisbon", date(2026, 12, 4))

    world.card.photo("DSC00001.ARW", "2026-12-04T10:00:00.100", model="ILCE-7M4")
    world.card.photo("DSC00002.ARW", "2026-12-04T10:00:05.200", model="ILCE-7M4", rating=5)
    world.card.sony_clip("C0001.MP4", model="ILCE-7M4")
    world.card.gopro_clip("GX010001.MP4")
    world.import_card(already_culled=True)
    assert world.files_under(world.work) == sorted(
        [shown["photo"], shown["pick"], shown["video"], shown["action_video"]])
    # The day folder is named apart, and is where both clips really are: a screen that
    # draws the folders as a tree does not have to guess which one is the day.
    for clip in (shown["video"], shown["action_video"]):
        assert shown["day_folder"] in clip.split("/")[1:-1]
    # The project folder shown is the one "New project folder" makes, with the same two
    # folders inside, and an import put nothing in it.
    assert shown["project_folders"] is True and not (world.work / shown["project_folder"]).exists()
    made = world.engine.project_folder("Lisbon", create=True)
    assert made["name"] == shown["project_folder"]
    assert made["subfolders"] == shown["project_subfolders"] and len(made["subfolders"]) == 2
    for rel in shown["project_subfolders"]:
        assert rel.split("/")[0] == shown["project_folder"] and (world.work / rel).is_dir()
    assert world.files_under(world.work / shown["project_folder"]) == []

    # The backup folder is named after the day and the card: the sample card has no name
    # of its own, the test card is called CARD.
    assert shown["card_backup"] == "Card Backups/2026-12-04 Sony card"
    world.import_card(mode="field_backup")
    assert any(f.startswith("Card Backups/2026-12-04 CARD/") for f in world.files_under(world.work))
    # Making the preview touched nothing.
    assert not (tmp_path / "data" / "settings.json").exists()
    world.engine.close()


def test_settings_from_before_the_library_choice_are_carried_over(tmp_path):
    old = {"working_drive": {"name": "A"},
           "lightroom": {"catalog_folder": "~/Catalogs/Master", "check_picks": True,
                         "backup_catalog": False, "backup_drive": "B"}}
    (tmp_path / "settings.json").write_text(json.dumps(old), encoding="utf-8")
    settings = load_settings(tmp_path)
    assert settings["library"] == {"software": "lightroom_classic", "catalog": "~/Catalogs/Master",
                                   "check_picks": True, "backup_catalog": False,
                                   "backup_drive": "B"}
    assert "lightroom" not in settings.to_json() and settings.problems() == []
    assert Settings({})["library"]["software"] == "none"
    assert Settings({"library": {"software": "aperture"}}).problems() == [
        "no working drive is set",
        "library.software must be one of none, lightroom_classic, capture_one, on1, dxo, "
        "lightcraft"]


def test_it_runs_on_plain_folders_with_the_generic_adapter(tmp_path):
    """No drive names, no Mac: folders play the drives, through the standard library only."""
    card = World(tmp_path / "builder").card           # only used to write test files
    card.photo("IMG_0001.CR3", "2026-12-04T10:00:00.000", make="Canon", model="EOS R5",
               folder="DCIM/100CANON")
    work = tmp_path / "work"
    work.mkdir()
    apply_profile(tmp_path / "data", {"working_drive": {"path": str(work)}})
    reader = card.reader
    engine = Engine(data_dir=tmp_path / "data", adapter=PlatformAdapter(), reader=reader)
    scan = engine.scan(card.root)
    # "Ask where to import" is on by default (decision 56): the main inbox is the answer.
    assert [n["type"] for n in engine.plan(scan, PlanOptions()).needs] == ["where"]
    result = engine.run(engine.plan(scan, PlanOptions(into="")))
    assert result["state"] == "completed"
    assert [p.name for p in (work / "Photos Inbox" / "To Cull").iterdir()] == [
        "20261204-IMG_0001.CR3"]
    engine.close()


def test_settings_cover_everything_a_profile_may_set():
    # A profile is the same shape as the defaults: there is no setting only code can reach.
    assert set(load_profile(PROFILES / "ptl.json")) <= set(DEFAULTS)
