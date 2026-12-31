"""Guarantee: a drive pulled in the middle of a transfer loses nothing and can be resumed."""

import errno
import subprocess
import sys

import pytest

from muninn.errors import Busy

NAMES = [f"A7V0000{n}.ARW" for n in range(1, 6)]
EXPECTED = [f"Photos Inbox/To Cull/20261204-{n}" for n in NAMES]


def _five_photos(world):
    return {n: world.card.photo(n, f"2026-12-04T10:00:0{i}.000", size=60_000).read_bytes()
            for i, n in enumerate(NAMES)}


def _assert_all_there_once(world, originals):
    assert world.files_under(world.work) == EXPECTED            # no .partial, no "-2"
    for name, data in originals.items():
        assert (world.work / "Photos Inbox/To Cull" / f"20261204-{name}").read_bytes() == data
    rows = world.engine.ledger.db.execute(
        "SELECT state, COUNT(*) AS n FROM copies GROUP BY state").fetchall()
    assert [(r["state"], r["n"]) for r in rows] == [("verified", 5)]


def test_card_pulled_in_the_middle_of_a_file(world):
    originals = _five_photos(world)
    hidden = []

    def hook(stage, ctx):
        if stage == "item_start" and ctx["rel"].endswith("A7V00003.ARW"):
            world.adapter.fail_read["A7V00003.ARW"] = 20_000         # dies 20 KB into file 3
            world.adapter.on_fail = lambda: hidden.append(world.adapter.unplug("CARD"))

    world.restart(hook)
    _, _, result = world.import_card()

    assert result["state"] == "interrupted"
    assert "card" in result["reason"].lower() and result["reason_code"] == "source_gone"
    assert result["done"] == 2 and result["left"] == 3
    # The two finished photos are whole; the third has no file under any name.
    assert world.files_under(world.work) == EXPECTED[:2]

    # The card goes back in and the run picks up where it stopped.
    world.adapter.fail_read.clear()
    world.adapter.on_fail = None
    world.adapter.replug("CARD", hidden[0], "C-UUID")
    world.restart()
    (waiting,) = world.engine.recover()
    assert waiting["id"] == result["id"] and waiting["left"] == 3
    resumed = world.engine.resume(result["id"])
    assert resumed["state"] == "completed" and resumed["left"] == 0
    _assert_all_there_once(world, originals)


def test_working_drive_pulled_in_the_middle_of_a_file(world):
    originals = _five_photos(world)
    hidden = []
    seen = {"n": 0}

    def hook(stage, ctx):
        if stage == "item_start":
            seen["n"] += 1
            if seen["n"] == 3:
                world.adapter.fail_write["*"] = 20_000               # the next write dies midway
                world.adapter.on_fail = lambda: hidden.append(world.adapter.unplug("WORK"))

    world.restart(hook)
    _, _, result = world.import_card()

    assert result["state"] == "interrupted"
    assert "disconnected" in result["reason"] and result["reason_code"] == "destination_gone"
    assert result["done"] == 2

    # Plugged back in: the half-written temporary file is still on it, from the pull.
    world.adapter.on_fail = None
    work = world.adapter.replug("WORK", hidden[0], "W-UUID").mount_point
    leftovers = [f for f in world.files_under(work) if f.endswith(".partial")]
    assert len(leftovers) == 1

    world.restart()
    resumed = world.engine.resume(result["id"])
    assert resumed["state"] == "completed"
    _assert_all_there_once(world, originals)


def test_nothing_is_written_to_a_different_drive_with_the_same_name(world):
    _five_photos(world)
    seen = {"n": 0}

    def hook(stage, ctx):
        if stage == "item_start":
            seen["n"] += 1
            if seen["n"] == 2:
                # The working drive is pulled and another drive with the same name appears.
                world.adapter.unplug("WORK")
                world.adapter.add("WORK", world.work, "SOMEONE-ELSE")

    world.restart(hook)
    _, _, result = world.import_card()
    assert result["state"] == "interrupted"
    assert result["done"] == 1
    assert world.files_under(world.work) == []          # the look-alike drive stays empty


def test_card_swapped_for_another_card(world):
    _five_photos(world)
    seen = {"n": 0}

    def hook(stage, ctx):
        if stage == "item_start":
            seen["n"] += 1
            if seen["n"] == 2:
                world.adapter.unplug("CARD")
                other = world.adapter.add("CARD", world.card_root, "OTHER-CARD").mount_point
                (other / "DCIM/100MSDCF").mkdir(parents=True)
                (other / "DCIM/100MSDCF/A7V00002.ARW").write_bytes(b"a different card" * 100)

    world.restart(hook)
    _, _, result = world.import_card()
    assert result["state"] == "interrupted"
    assert "card" in result["reason"].lower()
    assert world.files_under(world.work) == EXPECTED[:1]


def test_a_full_drive_stops_the_run_without_a_half_file(world):
    originals = _five_photos(world)
    seen = {"n": 0}

    def hook(stage, ctx):
        if stage == "item_start":
            seen["n"] += 1
            if seen["n"] == 4:
                world.adapter.fail_code = errno.ENOSPC
                world.adapter.fail_write["*"] = 10_000

    world.restart(hook)
    _, _, result = world.import_card()
    assert result["state"] == "interrupted" and "full" in result["reason"]
    assert result["reason_code"] == "destination_full"
    assert world.files_under(world.work) == EXPECTED[:3]

    world.adapter.fail_code = errno.EIO
    world.restart()
    assert world.engine.resume(result["id"])["state"] == "completed"
    _assert_all_there_once(world, originals)


def test_one_unreadable_file_does_not_stop_the_others(world):
    originals = _five_photos(world)
    del originals["A7V00002.ARW"]
    # A bad spot deep in one large file: the quick look at scan time passes (it reads
    # 192 KB in three samples), the full read during the copy does not.
    world.card.photo("A7V00002.ARW", "2026-12-04T10:00:01.000", size=400_000)
    world.adapter.fail_read["A7V00002.ARW"] = 250_000

    _, _, result = world.import_card()

    assert result["state"] == "completed_with_errors" and result["failed"] == 1
    assert world.files_under(world.work) == [e for e in EXPECTED if "A7V00002" not in e]


def test_two_runs_cannot_write_at_the_same_time(world):
    _five_photos(world)
    scan = world.engine.scan(world.card_root)
    plan = world.engine.plan(scan)
    other = world.new_engine()
    (world.data).mkdir(exist_ok=True)
    running = subprocess.Popen([sys.executable, "-c", "input()"], stdin=subprocess.PIPE)
    (world.data / "engine.lock").write_text(str(running.pid))
    try:
        with pytest.raises(Busy):
            other.run(plan)
    finally:
        running.communicate(b"\n")
        other.close()
    assert world.files_under(world.work) == []
