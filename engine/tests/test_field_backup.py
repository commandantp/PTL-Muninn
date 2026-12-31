"""Field backup: the whole card, copied as it is, checked, and only what is new next time."""

import os

from helpers import UNDATED
from muninn.planner import PlanOptions


def _backup(world, **options):
    return world.import_card(mode="field_backup", **options)


def test_the_whole_card_is_copied_as_it_is(world):
    world.card.photo("A7V00001.ARW")
    world.card.xmp("A7V00001.ARW", rating=2)
    world.card.sony_clip()
    world.card.gopro_clip()
    world.card.housekeeping()
    on_card = world.files_under(world.card_root)

    _, plan, result = _backup(world)

    assert plan.ready and result["state"] == "completed"       # no question is ever asked
    folder = world.work / "Card Backups" / "2026-12-05 CARD"
    assert world.files_under(folder) == on_card                # same names, same folders
    for rel in on_card:
        assert (folder / rel).read_bytes() == (world.card_root / rel).read_bytes()
    assert plan.summary["folder"] == "Card Backups/2026-12-05 CARD"


def test_a_file_without_a_date_is_copied_with_the_rest(world):
    """A camera leaves some of its own files undated: one of them never stops the backup."""
    world.card.photo("A7V00001.ARW")
    undated = world.card_root / "PRIVATE/SONY/SONYCARD.IND"
    undated.parent.mkdir(parents=True)
    undated.touch()
    os.utime(undated, (UNDATED, UNDATED))
    on_card = world.files_under(world.card_root)

    _, plan, result = _backup(world)

    assert plan.ready and result["state"] == "completed"
    assert result["failed"] == 0
    assert world.files_under(world.work / "Card Backups" / "2026-12-05 CARD") == on_card


def test_a_card_with_no_name_is_called_after_its_camera(world):
    world.adapter.unplug("CARD")
    card = world.adapter.add("Untitled", world.tmp / "Untitled", "U-UUID").mount_point
    (card / "DCIM/100MSDCF").mkdir(parents=True)
    from helpers import Card
    Card(card, world.reader, seed=7).photo("A7V00001.ARW")
    scan = world.engine.scan(card)
    plan = world.engine.plan(scan, PlanOptions(mode="field_backup"))
    assert plan.summary["folder"] == "Card Backups/2026-12-05 Sony card"


def test_the_name_of_a_backup_folder_is_a_pattern_of_the_settings(tmp_path):
    """The folder of one field backup follows `folders.card_backup_folder`. The date is the
    day of the backup, {card_name} the card's name. A second backup that would get the
    same name gets (2): a backup never lands in a folder that exists."""
    from helpers import World
    world = World(tmp_path, profile={"folders": {"card_backup_folder": "{card_name} {yyyymmdd}"}})
    world.card.photo("A7V00001.ARW")
    _, plan, result = _backup(world)
    assert plan.summary["folder"] == "Card Backups/CARD 20261205"
    assert result["state"] == "completed"
    world.card.photo("A7V00002.ARW", "2026-12-04T10:00:01.000")
    assert _backup(world)[1].summary["folder"] == "Card Backups/CARD 20261205 (2)"
    world.engine.close()


def test_a_backup_folder_pattern_muninn_cannot_use_is_refused(tmp_path):
    from helpers import World
    for pattern, code in (("{yyyy} {card}", "pattern"), ("  ", "empty")):
        world = World(tmp_path / code, profile={"folders": {"card_backup_folder": pattern}})
        assert [(i["field"], i["code"]) for i in world.settings.issues()] == [
            ("folders.card_backup_folder", code)]
        world.engine.close()


def test_when_the_card_comes_back_only_what_is_new_is_copied(world):
    world.card.photo("A7V00001.ARW")
    _backup(world)
    world.card.photo("A7V00002.ARW", "2026-12-05T08:00:00.000")
    world.today = __import__("datetime").date(2026, 12, 6)
    world.restart()

    _, plan, result = _backup(world)

    assert plan.summary["already_backed_up"] == 1 and result["done"] == 1
    assert world.files_under(world.work / "Card Backups") == [
        "2026-12-05 CARD/DCIM/100MSDCF/A7V00001.ARW",
        "2026-12-06 CARD/DCIM/100MSDCF/A7V00002.ARW"]


def test_a_backup_that_was_deleted_is_made_again(world):
    world.card.photo("A7V00001.ARW")
    _backup(world)
    (world.work / "Card Backups/2026-12-05 CARD/DCIM/100MSDCF/A7V00001.ARW").unlink()
    _, plan, result = _backup(world)
    assert result["done"] == 1


def test_a_second_backup_on_the_same_day_never_mixes_with_the_first(world):
    world.card.photo("A7V00001.ARW")
    _backup(world)
    _, plan, _ = _backup(world, recopy_all=True)
    assert plan.summary["folder"] == "Card Backups/2026-12-05 CARD (2)"
    assert len(world.files_under(world.work / "Card Backups")) == 2


def test_two_cards_of_the_same_camera_on_the_same_day_get_a_folder_each(world):
    """Several cards backed up the same day would all be named "Sony card": the second one
    gets (2), the third (3), and no backup is touched by the next. The same file name on two
    cards (a camera starts its numbers again) is two different photos, and both are kept."""
    from helpers import Card
    world.adapter.unplug("CARD")
    backups = world.work / "Card Backups"
    expected = {}
    for n, folder in ((1, "2026-12-05 Sony card"), (2, "2026-12-05 Sony card (2)"),
                      (3, "2026-12-05 Sony card (3)")):
        root = world.tmp / f"card{n}"
        (root / "DCIM/100MSDCF").mkdir(parents=True)
        world.adapter.add("Untitled", root, f"UUID-{n}")
        photo = Card(root, world.reader, seed=n).photo(
            "A7V00001.ARW", f"2026-12-04T1{n}:00:00.000", body=bytes([n]) * 5000)
        expected[folder] = photo.read_bytes()
        plan = world.engine.plan(world.engine.scan(root), PlanOptions(mode="field_backup"))
        assert plan.summary["folder"] == f"Card Backups/{folder}"
        assert world.engine.run(plan)["state"] == "completed"
        world.adapter.unplug("Untitled")
    assert sorted(p.name for p in backups.iterdir()) == sorted(expected)
    for folder, content in expected.items():
        assert world.files_under(backups / folder) == ["DCIM/100MSDCF/A7V00001.ARW"]
        assert (backups / folder / "DCIM/100MSDCF/A7V00001.ARW").read_bytes() == content


def test_the_clean_import_later_still_brings_the_photos_in(world):
    world.month()
    world.card.photo("A7V00001.ARW")
    world.card.sony_clip()
    _backup(world)
    _, plan, result = world.import_card()
    assert result["done"] == 2
    assert (world.work / "Photos Inbox/To Cull/20261204-A7V00001.ARW").exists()


def test_a_receipt_lists_every_file_with_its_checksum(world):
    import csv
    import hashlib
    src = world.card.photo("A7V00001.ARW")
    _, _, result = _backup(world)
    with open(result["receipt"], newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == 1
    assert rows[0]["file"] == "A7V00001.ARW" and rows[0]["state"] == "done"
    assert rows[0]["sha256"] == hashlib.sha256(src.read_bytes()).hexdigest()
    assert rows[0]["to"].endswith("Card Backups/2026-12-05 CARD/DCIM/100MSDCF/A7V00001.ARW")
