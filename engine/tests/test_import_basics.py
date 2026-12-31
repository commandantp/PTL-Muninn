"""The everyday path: a card goes in, photos land in the inbox, clips in their month."""

import os

from helpers import UNDATED
from muninn.planner import PlanOptions


def test_clean_import_puts_photos_in_to_cull_and_clips_in_their_day_folder(world):
    world.month()
    world.card.photo("A7V08750.ARW", "2026-11-24T08:12:33.418")
    world.card.photo("A7V08751.ARW", "2026-12-04T09:00:00.001")
    world.card.sony_clip("C0012.MP4", "2026-12-04T10:22:31")
    world.card.housekeeping()

    scan, plan, result = world.import_card()

    assert plan.ready
    assert result["state"] == "completed"
    assert world.files_under(world.work / "Photos Inbox") == [
        "To Cull/20261124-A7V08750.ARW",
        "To Cull/20261204-A7V08751.ARW",
    ]
    assert world.files_under(world.work / "Videos Inbox") == [
        "To Organize/2026-12-04/20261204-C0012.MP4",
    ]
    assert world.files_under(world.work / "2026-12-00-Polynesia") == []    # never written in
    # Nothing is ever written into the Lightroom folder, and nothing on the card changed.
    assert world.files_under(world.work / "2026-12-00-Polynesia" / "Photos") == []
    assert result["failed"] == 0 and result["left"] == 0


def test_copies_are_identical_and_keep_the_camera_file_time(world):
    world.month()
    src = world.card.photo("A7V00001.ARW", size=300_000)
    world.import_card()
    dest = world.work / "Photos Inbox" / "To Cull" / "20261204-A7V00001.ARW"
    assert dest.read_bytes() == src.read_bytes()
    assert dest.stat().st_mtime_ns == src.stat().st_mtime_ns


def test_a_photo_without_any_date_is_imported_with_the_rest(world):
    world.card.photo("A7V00001.ARW")
    undated = world.card.photo("A7V00002.ARW", "")
    os.utime(undated, (UNDATED, UNDATED))

    _, plan, result = world.import_card()

    assert plan.ready and result["state"] == "completed" and result["failed"] == 0
    copies = sorted((world.work / "Photos Inbox" / "To Cull").iterdir())
    assert undated.read_bytes() in [c.read_bytes() for c in copies] and len(copies) == 2


def test_the_card_is_only_read(world):
    world.month()
    world.card.photo("A7V00001.ARW")
    world.card.xmp("A7V00001.ARW", rating=2)
    world.card.sony_clip()
    world.card.housekeeping()
    before = {rel: (world.card_root / rel).stat().st_mtime_ns
              for rel in world.files_under(world.card_root)}
    contents = {rel: (world.card_root / rel).read_bytes() for rel in before}

    world.import_card(already_culled=False)
    world.engine.run(world.engine.plan(world.engine.scan(world.card_root),
                                       PlanOptions(mode="field_backup")))

    after = world.files_under(world.card_root)
    assert after == sorted(before)
    for rel in after:
        assert (world.card_root / rel).read_bytes() == contents[rel]
        assert (world.card_root / rel).stat().st_mtime_ns == before[rel]


def test_a_second_import_of_the_same_card_copies_nothing(world):
    world.month()
    world.card.photo("A7V00001.ARW")
    world.card.sony_clip()
    world.import_card()
    scan = world.engine.scan(world.card_root)
    plan = world.engine.plan(scan)
    assert [i for i in plan.items if i.action == "copy"] == []
    assert plan.summary["already_imported"] == 2


def test_a_dry_run_writes_nothing(world):
    world.month()
    world.card.photo("A7V00001.ARW")
    before = world.files_under(world.work)
    scan = world.engine.scan(world.card_root)
    plan = world.engine.plan(scan)
    assert plan.summary["photos_new"] == 1
    assert world.files_under(world.work) == before
    assert world.engine.ledger.db.execute("SELECT COUNT(*) FROM files").fetchone()[0] == 0


def test_an_older_ledger_is_brought_up_to_date_without_losing_anything(tmp_path):
    import sqlite3

    from muninn.ledger import SCHEMA_VERSION, Ledger

    path = tmp_path / "ledger.sqlite"
    first = Ledger(path)
    first.db.execute("INSERT INTO meta (key, value) VALUES ('kept', 'yes')")
    first.close()
    # Make it look like the first version: no root_rel column, schema 1.
    db = sqlite3.connect(path)
    db.execute("ALTER TABLE copies DROP COLUMN root_rel")
    db.execute("UPDATE meta SET value='1' WHERE key='schema'")
    db.commit()
    db.close()

    again = Ledger(path)
    assert "root_rel" in {r["name"] for r in again.db.execute("PRAGMA table_info(copies)")}
    meta = dict(again.db.execute("SELECT key, value FROM meta").fetchall())
    assert meta == {"schema": str(SCHEMA_VERSION), "kept": "yes"}
    again.close()



def test_a_card_that_was_pulled_out_or_swapped_is_no_longer_in(world):
    """The screen that shows a card leaves when this turns false: the card it read is
    gone, even when another card sits in the reader under the same name."""
    world.card.photo("A7V00001.ARW", "2026-12-04T10:00:00.000")
    scan = world.engine.scan(world.card_root)
    assert world.engine.source_present(scan)

    hidden = world.adapter.unplug("CARD")
    assert not world.engine.source_present(scan)

    # Another card goes in at the same place: it is not the card that was read.
    world.adapter.add("CARD", world.card_root, "OTHER-UUID")
    assert not world.engine.source_present(scan)

    # The first card comes back.
    world.adapter.volumes.pop("CARD")
    world.card_root.rmdir()
    world.adapter.replug("CARD", hidden, "C-UUID")
    assert world.engine.source_present(scan)
