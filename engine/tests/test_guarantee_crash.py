"""Guarantee: an import cut short by a crash is picked up again, with nothing lost or doubled."""

import os
import signal
import subprocess
import sys
from pathlib import Path

import pytest

from helpers import SimulatedCrash, World

NAMES = [f"A7V0000{n}.ARW" for n in range(1, 6)]
EXPECTED = [f"Photos Inbox/To Cull/20261204-{n}" for n in NAMES]
STAGES = ["item_start", "temp_written", "verified", "finalized", "item_done"]


def _five_photos(world):
    return {n: world.card.photo(n, f"2026-12-04T10:00:0{i}.000", size=60_000).read_bytes()
            for i, n in enumerate(NAMES)}


def _assert_all_there_once(world, originals=None):
    assert world.files_under(world.work) == EXPECTED            # no temporary file, no "-2"
    for name in NAMES:
        data = (world.card_root / "DCIM/100MSDCF" / name).read_bytes()
        if originals:
            assert data == originals[name]                      # the card was not touched
        assert (world.work / "Photos Inbox/To Cull" / f"20261204-{name}").read_bytes() == data
    rows = world.engine.ledger.db.execute(
        "SELECT state, COUNT(*) AS n FROM copies GROUP BY state").fetchall()
    assert [(r["state"], r["n"]) for r in rows] == [("verified", 5)]


def _crash_on_third(stage):
    def hook(name, ctx):
        if name == stage and ctx["rel"].endswith(NAMES[2]):
            raise SimulatedCrash(stage)
    return hook


@pytest.mark.parametrize("stage", STAGES)
def test_a_crash_at_any_moment_can_be_resumed(world, stage):
    originals = _five_photos(world)
    world.restart(_crash_on_third(stage))
    with pytest.raises(SimulatedCrash):
        world.import_card()

    # The app is opened again.
    world.restart()
    (waiting,) = world.engine.recover()
    assert waiting["state"] == "interrupted"
    assert waiting["left"] == (2 if stage == "item_done" else 3)
    result = world.engine.resume(waiting["id"])

    assert result["state"] == "completed" and result["left"] == 0 and result["failed"] == 0
    _assert_all_there_once(world, originals)
    assert world.engine.recover() == []


@pytest.mark.parametrize("stage", ["mid_write", "temp_written", "verified", "finalized"])
def test_a_real_kill_of_the_process_can_be_resumed(tmp_path, stage):
    child = Path(__file__).with_name("crash_child.py")
    done = subprocess.run([sys.executable, str(child), str(tmp_path), stage],
                          capture_output=True, text=True, timeout=120)
    killed = signal.SIGTERM if os.name == "nt" else -9
    assert done.returncode == killed, done.stderr        # it really was killed, mid-run

    world = World(tmp_path)                               # a new process on the same folders
    assert (world.data / "engine.lock").exists()          # the dead run left its lock behind
    before = world.files_under(world.work)
    assert EXPECTED[0] in before and EXPECTED[1] in before
    if stage in ("mid_write", "temp_written", "verified"):
        assert any(f.endswith(".partial") for f in before)   # and half a file, hidden

    (waiting,) = world.engine.recover()
    result = world.engine.resume(waiting["id"])
    assert result["state"] == "completed" and result["failed"] == 0
    _assert_all_there_once(world)
    world.engine.close()


def test_a_second_crash_during_the_resume_is_also_survived(world):
    originals = _five_photos(world)
    world.restart(_crash_on_third("temp_written"))
    with pytest.raises(SimulatedCrash):
        world.import_card()

    def hook(name, ctx):
        if name == "verified" and ctx["rel"].endswith(NAMES[3]):
            raise SimulatedCrash("again")

    world.restart(hook)
    (waiting,) = world.engine.recover()
    with pytest.raises(SimulatedCrash):
        world.engine.resume(waiting["id"])

    world.restart()
    (waiting,) = world.engine.recover()
    assert world.engine.resume(waiting["id"])["state"] == "completed"
    _assert_all_there_once(world, originals)


def test_a_file_that_appeared_under_the_same_name_is_never_replaced(world):
    _five_photos(world)
    world.restart(_crash_on_third("temp_written"))
    with pytest.raises(SimulatedCrash):
        world.import_card()

    # While the app was closed, something else took the name the third photo was going to get.
    stranger = world.work / EXPECTED[2]
    stranger.write_bytes(b"not ours")

    world.restart()
    (waiting,) = world.engine.recover()
    assert world.engine.resume(waiting["id"])["state"] == "completed"
    assert stranger.read_bytes() == b"not ours"
    ours = world.work / "Photos Inbox/To Cull/20261204-A7V00003-2.ARW"
    assert ours.read_bytes() == (world.card_root / "DCIM/100MSDCF/A7V00003.ARW").read_bytes()


def test_stopping_with_cancel_can_be_continued(world):
    originals = _five_photos(world)
    seen = {"n": 0}

    def hook(name, ctx):
        if name == "item_done":
            seen["n"] += 1

    world.restart(hook)
    scan = world.engine.scan(world.card_root)
    plan = world.engine.plan(scan)
    result = world.engine.run(plan, cancel=lambda: seen["n"] >= 2)
    assert result["state"] == "cancelled" and result["done"] == 2
    assert world.files_under(world.work) == EXPECTED[:2]

    world.restart()
    assert world.engine.resume(result["id"])["state"] == "completed"
    _assert_all_there_once(world, originals)


def test_a_new_import_waits_until_the_cut_short_one_is_settled(world):
    _five_photos(world)
    world.restart(_crash_on_third("verified"))
    with pytest.raises(SimulatedCrash):
        world.import_card()

    world.restart()
    (waiting,) = world.engine.recover()
    plan = world.engine.plan(world.engine.scan(world.card_root))
    assert not plan.ready
    assert [n for n in plan.needs if n["type"] == "unfinished_run"] == [
        {"type": "unfinished_run", "session": waiting["id"], "kind": "clean_import", "left": 3}]


def test_giving_up_a_run_removes_its_leftovers_and_keeps_what_was_finished(world):
    originals = _five_photos(world)
    world.restart(_crash_on_third("finalized"))       # photo 3 was checked and named, not yet noted
    with pytest.raises(SimulatedCrash):
        world.import_card()

    world.restart()
    (waiting,) = world.engine.recover()
    assert world.engine.abandon(waiting["id"]) == {"session": waiting["id"], "kept": 1, "dropped": 2}
    assert world.files_under(world.work) == EXPECTED[:3]
    assert world.engine.recover() == []

    # The two photos that never made it are simply offered again.
    scan, plan, result = world.import_card()
    assert [i.action for i in plan.items] == ["skip", "skip", "skip", "copy", "copy"]
    assert result["state"] == "completed"
    _assert_all_there_once(world, originals)


def test_giving_up_mid_copy_removes_the_hidden_half_file(world):
    _five_photos(world)
    world.restart(_crash_on_third("temp_written"))
    with pytest.raises(SimulatedCrash):
        world.import_card()
    assert any(f.endswith(".partial") for f in world.files_under(world.work))

    world.restart()
    (waiting,) = world.engine.recover()
    world.engine.abandon(waiting["id"])
    assert world.files_under(world.work) == EXPECTED[:2]


def test_a_lock_left_by_a_dead_run_does_not_block(world):
    _five_photos(world)
    world.data.mkdir(exist_ok=True)
    dead = subprocess.Popen([sys.executable, "-c", "pass"])
    dead.wait()
    (world.data / "engine.lock").write_text(str(dead.pid))
    _, _, result = world.import_card()
    assert result["state"] == "completed"
    assert not (world.data / "engine.lock").exists()
