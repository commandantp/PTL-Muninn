"""Guarantee: "Safe to format" is never shown unless a checked second copy really exists.

The rule (decision 34): every photo and video of the card was read back and compared on
the working drive when the card was brought in, and has a checked copy, of the card as it
is, that is seen on the backup drive right now. The backup drive is another drive.
"""

import errno
import os
import shutil

from helpers import World, damage

CULL = "Photos Inbox/To Cull"
MONTH = "2026-12-00-Polynesia"
PHOTOS = "DCIM/100MSDCF"


def _import(world):
    """Two photos and a clip, imported onto the working drive."""
    world.month()
    world.card.photo("A7V00001.ARW", "2026-12-04T10:00:00.000", size=30_000)
    world.card.photo("A7V00002.ARW", "2026-12-04T10:00:01.000", size=30_000)
    world.card.sony_clip("C0001.MP4")
    scan, _, result = world.import_card()
    assert result["state"] == "completed" and result["done"] == 3
    return scan


def _safe(world, scan=None):
    report = world.engine.safe_to_format(scan or world.engine.scan(world.card_root))
    # Every reason has its code, in the same order, so an interface in another language
    # can say each of them and never drops one. And a reason always means "not safe".
    assert len(report["why"]) == len(report["reasons"])
    assert all(w["code"] and isinstance(w["count"], int) for w in report["why"])
    assert not (report["safe"] and report["why"])
    return report


def _both(world):
    """Imported onto the working drive, then the card copied as it is to the backup drive."""
    scan = _import(world)
    _, plan, result = world.copy_card()
    assert result["state"] == "completed" and result["failed"] == 0
    world.copy = world.backup / plan.summary["folder"]
    assert _safe(world, scan)["safe"] is True
    return scan


def test_a_card_that_was_never_imported_is_not_safe(world):
    world.card.photo("A7V00001.ARW")
    report = _safe(world)
    assert report["safe"] is False
    assert report["counts"]["never_imported"] == 1


def test_one_copy_is_not_enough(world):
    scan = _import(world)
    report = _safe(world, scan)
    assert report["safe"] is False
    assert report["counts"]["no_second_copy"] == 3
    assert report["reasons"] == ["3 files have no checked copy on the backup drive"]
    assert report["why"] == [{"code": "no_second_copy", "count": 3}]


def test_files_put_on_the_backup_drive_by_another_tool_do_not_count(world):
    """Only a copy Muninn made, read back and compared counts. Files that merely sit on
    the backup drive, at the right place and with the right size, prove nothing."""
    scan = _import(world)
    shutil.copytree(world.card_root, world.backup / "Card Backups/2026-12-05 CARD")
    shutil.copytree(world.work, world.backup, dirs_exist_ok=True)
    report = _safe(world, scan)
    assert report["safe"] is False and report["counts"]["no_second_copy"] == 3


def test_safe_once_the_card_was_copied_to_the_backup_drive_and_read_back(world):
    scan = _import(world)
    before = len(world.adapter.verify_reads)
    _, plan, result = world.copy_card()
    report = _safe(world, scan)
    assert report["safe"] is True and report["reasons"] == []
    assert report["counts"]["covered"] == 3 == report["counts"]["on_card"]
    # Every file of the second copy was read back from the backup drive itself.
    read_back = world.adapter.verify_reads[before:]
    assert len(read_back) == result["done"] == len(world.files_under(world.card_root))
    assert all(str(world.backup) in r for r in read_back)


def test_a_damaged_second_copy_does_not_count(world):
    scan = _both(world)
    damage(world.copy / PHOTOS / "A7V00002.ARW")
    # The damage keeps the size: only reading the file finds it.
    backup_run = max(int(r["id"]) for r in world.engine.ledger.sessions())
    assert world.engine.verify_session(backup_run)["bad"] == 1
    report = _safe(world, scan)
    assert report["safe"] is False and report["counts"]["no_second_copy"] == 1


def test_a_copy_that_was_damaged_while_it_was_written_never_counts(world):
    """The copy is compared with the card before it gets its name. One that does not read
    back identical is thrown away, so it can never be counted."""
    scan = _import(world)

    def hook(stage, ctx):
        if stage == "temp_written" and ctx["rel"].endswith("A7V00002.ARW"):
            damage(ctx["path"])

    world.restart(hook)
    _, plan, result = world.copy_card()
    assert result["state"] == "completed_with_errors" and result["failed"] == 1
    assert not (world.backup / plan.summary["folder"] / PHOTOS / "A7V00002.ARW").exists()
    report = _safe(world, scan)
    assert report["safe"] is False and report["counts"]["no_second_copy"] == 1


def test_an_incomplete_second_copy_does_not_count(world):
    """The backup drive is pulled in the middle of the copy of the card."""
    scan = _import(world)

    def hook(stage, ctx):
        if stage == "item_start" and ctx["rel"].endswith("A7V00002.ARW"):
            world.hidden = world.adapter.unplug("BACKUP")

    world.restart(hook)
    _, _, result = world.copy_card()
    assert result["state"] == "interrupted"
    world.adapter.replug("BACKUP", world.hidden, "B-UUID")
    world.restart()
    report = _safe(world, scan)
    assert report["safe"] is False and report["copies"] == 1
    assert report["counts"]["no_second_copy"] == 2       # the first photo only got there
    # Continued to its end, it counts.
    assert world.engine.resume(result["id"])["state"] == "completed"
    assert _safe(world, scan)["safe"] is True


def test_not_safe_when_the_backup_drive_is_not_connected(world):
    scan = _both(world)
    world.adapter.unplug("BACKUP")
    report = _safe(world, scan)
    assert report["safe"] is False and report["counts"]["no_second_copy"] == 3
    assert report["copies"] == 1
    # The reason says what is true: the copies were made, and cannot be seen now.
    assert report["counts"]["backup_away"] == 3
    assert report["why"] == [{"code": "backup_away", "count": 3}]


def test_unless_you_chose_to_trust_a_recent_check(tmp_path):
    world = World(tmp_path, profile={"safe_to_format": {"trust_recorded_days": 7}})
    scan = _both(world)
    world.adapter.unplug("BACKUP")
    assert _safe(world, scan)["safe"] is True
    world.engine.close()


def test_not_safe_when_the_second_copy_was_deleted_since(world):
    scan = _both(world)
    (world.copy / "PRIVATE/M4ROOT/CLIP/C0001.MP4").unlink()
    report = _safe(world, scan)
    assert report["safe"] is False and report["counts"]["no_second_copy"] == 1


def test_not_safe_when_the_second_copy_changed_size_since(world):
    scan = _both(world)
    (world.copy / PHOTOS / "A7V00001.ARW").write_bytes(b"short")
    assert _safe(world, scan)["safe"] is False


def test_not_safe_when_the_copies_are_on_a_drive_that_is_no_longer_the_backup_drive(world):
    scan = _both(world)
    world.settings.data["backup_drive"] = {"name": "OTHER", "uuid": "O-UUID", "path": ""}
    world.adapter.add("OTHER", world.tmp / "OTHER", "O-UUID")
    report = _safe(world, scan)
    assert report["safe"] is False and report["counts"]["no_second_copy"] == 3
    world.settings.data["backup_drive"] = {"name": "", "uuid": "", "path": ""}
    assert _safe(world, scan)["safe"] is False


def test_a_copy_of_the_card_on_the_working_drive_is_not_a_second_copy(world):
    scan = _import(world)
    world.import_card(mode="field_backup")              # same drive: one drive dies, both go
    report = _safe(world, scan)
    assert report["safe"] is False and report["counts"]["no_second_copy"] == 3


def test_the_backup_drive_can_never_be_the_working_drive(world):
    """Settings written by hand that name the working drive as the backup drive: the two
    copies would sit on one drive. The copy is refused, and nothing ever counts twice."""
    scan = _import(world)
    world.import_card(mode="field_backup")
    world.settings.data["backup_drive"] = {"name": "WORK", "uuid": "W-UUID", "path": ""}
    report = _safe(world, scan)
    assert report["safe"] is False and report["copies"] == 0


def test_a_copy_on_the_backup_drive_alone_is_not_safe(world):
    world.card.photo("A7V00001.ARW", size=30_000)
    scan, _, _ = world.copy_card()
    report = _safe(world, scan)
    assert report["safe"] is False and report["counts"]["no_working_copy"] == 1
    # Brought onto the working drive too, it is.
    world.import_card()
    assert _safe(world, scan)["safe"] is True


def test_a_photo_added_to_the_card_afterwards_makes_it_unsafe_again(world):
    _both(world)
    world.card.photo("A7V00003.ARW", "2026-12-05T08:00:00.000", size=30_000)
    report = _safe(world)
    assert report["safe"] is False and report["counts"]["never_imported"] == 1


def test_a_photo_changed_on_the_card_afterwards_makes_it_unsafe_again(world):
    _both(world)
    damage(world.card_root / PHOTOS / "A7V00002.ARW")
    assert _safe(world)["safe"] is False


def test_what_is_done_on_the_working_drive_after_the_import_does_not_change_the_answer(world):
    """Decision 34. A cull, a move, an edit, a clip thrown away: Muninn does not follow
    them for this answer. The copy on the backup drive is the one it looks at again."""
    scan = _both(world)
    shutil.move(world.work / CULL / "20261204-A7V00001.ARW",
                world.work / MONTH / "Photos/RAW/Moorea-0001.ARW")          # kept, renamed
    (world.work / "Videos Inbox/To Organize/2026-12-04/20261204-C0001.MP4").unlink()
    with open(world.work / CULL / "20261204-A7V00002.ARW", "ab") as f:      # saved again
        f.write(b"edited")
    assert _safe(world, scan)["safe"] is True
    world.engine.reconcile()
    report = _safe(world, scan)
    assert report["safe"] is True and report["copies"] == 2
    # And the same card with the backup drive away is not safe: that copy is the proof.
    world.adapter.unplug("BACKUP")
    assert _safe(world, scan)["safe"] is False


def test_the_working_drive_does_not_have_to_be_connected(world):
    scan = _both(world)
    world.adapter.unplug("WORK")
    assert _safe(world, scan)["safe"] is True


def test_a_working_copy_found_damaged_stops_counting(world):
    world.month()
    world.card.photo("A7V00001.ARW", "2026-12-04T10:00:00.000", size=30_000)
    scan, _, result = world.import_card()
    world.copy_card()
    assert _safe(world, scan)["safe"] is True
    damage(world.work / CULL / "20261204-A7V00001.ARW")
    assert world.engine.verify_session(result["id"])["bad"] == 1
    report = _safe(world, scan)
    assert report["safe"] is False and report["counts"]["no_working_copy"] == 1


def test_photos_you_cleared_do_not_need_a_copy(world):
    scan = _import(world)
    # After the cull: one photo was kept and filed by Lightroom, the other left in To Cull.
    kept = world.work / MONTH / "Photos/RAW/20261204-A7V00001.ARW"
    shutil.move(world.work / CULL / "20261204-A7V00001.ARW", kept)
    assert world.engine.reconcile()["moved"] == 1
    assert world.engine.clear_rest() == {"moved": 1, "to": "Photos Inbox/To delete"}
    assert (world.work / "Photos Inbox/To delete/20261204-A7V00002.ARW").exists()   # not erased
    report = _safe(world, scan)
    assert report["safe"] is False                       # the two kept files have one copy
    assert report["counts"]["not_kept"] == 1 and report["counts"]["no_second_copy"] == 2
    world.copy_card()
    report = _safe(world, scan)
    assert report["safe"] is True
    assert report["counts"]["not_kept"] == 1 and report["counts"]["covered"] == 2


def test_a_copy_known_only_by_a_quick_look_does_not_count_until_read_in_full(world):
    photo = world.card.photo("A7V00001.ARW", "2026-11-09T10:00:00.000", size=30_000)
    raw = world.work / "2026-11-00-Hawaii/Photos/RAW"
    raw.mkdir(parents=True)
    (raw / "20261109-A7V00001.ARW").write_bytes(photo.read_bytes())     # there before Muninn
    world.engine.seed(world.work / "2026-11-00-Hawaii")
    scan = world.engine.scan(world.card_root)
    world.copy_card()
    report = _safe(world, scan)
    assert report["safe"] is False and report["counts"]["no_working_copy"] == 1

    assert world.engine.confirm_copies(scan) == {"looked_at": 1, "confirmed": 1, "different": 0}
    assert _safe(world, scan)["safe"] is True


def test_photos_known_by_a_quick_look_are_said_apart_from_photos_never_brought_in(world):
    """A photo that was on the working drive before Muninn is not "never imported": the
    answer says it is there, known by a quick look, and what is missing is the full
    comparison. Said wrongly, a person cannot tell what to do about it."""
    old = world.card.photo("A7V00001.ARW", "2026-11-09T10:00:00.000", size=30_000)
    world.card.photo("A7V00002.ARW", "2026-12-04T10:00:00.000", size=30_000)     # never seen
    raw = world.work / "2026-11-00-Hawaii/Photos/RAW"
    raw.mkdir(parents=True)
    (raw / "20261109-A7V00001.ARW").write_bytes(old.read_bytes())       # there before Muninn
    world.engine.seed(world.work / "2026-11-00-Hawaii")
    scan = world.engine.scan(world.card_root)

    report = _safe(world, scan)
    assert report["safe"] is False and report["copies"] == 0
    assert report["counts"]["never_imported"] == 2 and report["counts"]["quick_look"] == 1
    assert {"code": "never_imported", "count": 1} in report["why"]
    assert {"code": "quick_look", "count": 1} in report["why"]
    # It is on the working drive, so what the backup drive lacks is said for it too.
    assert {"code": "no_second_copy", "count": 1} in report["why"]
    assert report["examples"]["quick_look"] == ["DCIM/100MSDCF/A7V00001.ARW"]
    assert report["places"][0]["files"] == 0            # known is not checked

    # With the card on the backup drive, it is still not "on the backup drive only".
    world.copy_card()
    report = _safe(world, scan)
    assert report["counts"]["no_working_copy"] == 2 and report["counts"]["quick_look"] == 1
    assert {"code": "no_working_copy", "count": 1} in report["why"]
    assert {"code": "quick_look", "count": 1} in report["why"]
    assert not [w for w in report["why"] if w["code"] == "no_second_copy"]

    # With the backup drive away, its copy cannot be seen: said as such, not as missing.
    hidden = world.adapter.unplug("BACKUP")
    report = _safe(world, scan)
    assert {"code": "quick_look", "count": 1} in report["why"]
    assert {"code": "backup_away", "count": 1} in report["why"]
    assert not [w for w in report["why"] if w["code"] == "no_second_copy"]
    world.adapter.replug("BACKUP", hidden, "B-UUID")

    # The full comparison makes it a checked copy, and the count goes away.
    assert world.engine.confirm_copies(scan)["confirmed"] == 1
    report = _safe(world, scan)
    assert report["counts"]["quick_look"] == 0 and report["places"][0]["files"] == 1
    assert not [w for w in report["why"] if w["code"] == "quick_look"]


def test_a_copy_that_a_full_comparison_finds_different_stops_counting_as_imported(world):
    """Same size and same samples, another content in between: the quick look took it
    for the card's photo. Left as "already imported", the card's photo would never be
    brought in and the card could never be formatted. The card offers it again."""
    photo = world.card.photo("A7V00001.ARW", "2026-11-09T10:00:00.000", size=400_000)
    raw = world.work / "2026-11-00-Hawaii/Photos/RAW"
    raw.mkdir(parents=True)
    data = bytearray(photo.read_bytes())
    data[150_000] ^= 0xFF                               # between two samples
    there = raw / "20261109-A7V00001.ARW"
    there.write_bytes(bytes(data))
    world.engine.seed(world.work / "2026-11-00-Hawaii")
    scan = world.engine.scan(world.card_root)
    assert _safe(world, scan)["counts"]["quick_look"] == 1  # taken for the same photo
    assert world.engine.plan(scan).summary["photos_new"] == 0

    assert world.engine.confirm_copies(scan) == {"looked_at": 1, "confirmed": 0, "different": 1}
    report = _safe(world, scan)
    assert report["safe"] is False and report["places"][0]["files"] == 0
    assert report["counts"]["quick_look"] == 0 and report["counts"]["never_imported"] == 1
    assert world.engine.plan(scan).summary["photos_new"] == 1
    assert there.read_bytes() == bytes(data)            # the file on the drive is not touched
    # Asked again, there is nothing left to compare.
    assert world.engine.confirm_copies(scan)["looked_at"] == 0


def test_a_known_photo_that_was_moved_since_is_not_called_different(world):
    """Moved or renamed in Finder after the drive was read: the comparison cannot find
    it where it was. That is not a different file, and the photo is not offered again."""
    photo = world.card.photo("A7V00001.ARW", "2026-11-09T10:00:00.000", size=30_000)
    raw = world.work / "2026-11-00-Hawaii/Photos/RAW"
    raw.mkdir(parents=True)
    (raw / "20261109-A7V00001.ARW").write_bytes(photo.read_bytes())
    world.engine.seed(world.work / "2026-11-00-Hawaii")
    scan = world.engine.scan(world.card_root)
    (raw / "20261109-A7V00001.ARW").rename(raw / "renamed.ARW")

    assert world.engine.confirm_copies(scan) == {"looked_at": 1, "confirmed": 0, "different": 0}
    assert _safe(world, scan)["counts"]["quick_look"] == 1  # still known, still to compare


def test_the_comparison_never_takes_away_a_copy_that_was_checked_at_import(world):
    """Decision 33. A photo Muninn imported and checked, then changed on the drive: the
    comparison is for copies that were never checked. This one keeps counting, and the
    card does not offer the photo again."""
    scan = _both(world)
    copy = world.engine.ledger.db.execute(
        "SELECT id FROM copies WHERE role='working' AND rel LIKE '%A7V00002.ARW'").fetchone()
    world.engine.ledger.update_copy(int(copy["id"]), state="unverified")
    damage(world.work / CULL / "20261204-A7V00002.ARW", at=20_000)

    out = world.engine.confirm_copies(scan)
    assert out["confirmed"] == 0 and out["different"] == 0
    report = _safe(world, scan)
    assert report["safe"] is True and report["counts"]["quick_look"] == 0
    assert world.engine.plan(scan).summary["photos_new"] == 0


def test_a_working_drive_pulled_during_the_comparison_is_not_called_a_different_file(world):
    import pytest
    from muninn.errors import DestinationGone
    photo = world.card.photo("A7V00001.ARW", "2026-11-09T10:00:00.000", size=30_000)
    raw = world.work / "2026-11-00-Hawaii/Photos/RAW"
    raw.mkdir(parents=True)
    (raw / "20261109-A7V00001.ARW").write_bytes(photo.read_bytes())
    world.engine.seed(world.work / "2026-11-00-Hawaii")
    scan = world.engine.scan(world.card_root)

    real = world.engine._mounted_roots
    def pulled():
        roots = real()
        world.adapter.unplug("WORK")
        return roots
    world.engine._mounted_roots = pulled
    with pytest.raises(DestinationGone):
        world.engine.confirm_copies(scan)


def test_a_file_that_could_not_be_read_keeps_the_card_unsafe(world):
    world.card.photo("A7V00001.ARW", size=30_000)
    world.card.photo("A7V00002.ARW", "2026-12-04T10:00:01.000", size=30_000)
    world.adapter.fail_read["A7V00002.ARW"] = 1_000
    scan, _, _ = world.import_card()
    world.copy_card()
    report = _safe(world, scan)
    assert report["safe"] is False and report["counts"]["unreadable"] == 1


def test_a_file_the_card_lists_but_says_nothing_about_is_not_forgotten(world, monkeypatch):
    # Its name is in the folder, and asking for its size fails: a damaged card, or on
    # Windows a path that is too long. Left out in silence, it would be wiped with the card.
    world.card.photo("A7V00001.ARW", "2026-12-04T10:00:00.000")
    world.card.photo("A7V00002.ARW", "2026-12-04T10:00:01.000")
    real_stat = os.stat

    def stat(path, *args, **kwargs):
        if str(path).endswith("A7V00002.ARW"):
            raise OSError(errno.EIO, "Input/output error", str(path))
        return real_stat(path, *args, **kwargs)

    with monkeypatch.context() as broken:
        broken.setattr(os, "stat", stat)
        scan, plan, result = world.import_card()
        assert result["done"] == 1 and plan.summary["unreadable"] == 1
        world.copy_card()
        report = _safe(world)
    assert report["safe"] is False
    assert report["counts"]["unreadable"] == 1 and report["counts"]["covered"] == 1
    assert report["why"] == [{"code": "unreadable", "count": 1}]
    assert scan.warnings == [f"could not read {PHOTOS}/A7V00002.ARW: Input/output error"]


def test_a_file_of_a_kind_muninn_does_not_know_keeps_the_card_unsafe(world):
    scan = _import(world)
    odd = world.card_root / PHOTOS / "A7V00009.XYZ"
    odd.write_bytes(b"some new camera format" * 100)
    scan = world.engine.scan(world.card_root)
    assert [f.rel for f in scan.unrecognised] == [f"{PHOTOS}/A7V00009.XYZ"]
    # Even with the whole card, that file included, on the backup drive: it was never
    # brought onto the working drive.
    world.copy_card()
    report = _safe(world, scan)
    assert report["safe"] is False
    assert report["counts"]["unrecognised"] + report["counts"]["no_working_copy"] == 1
    # Camera housekeeping does not get in the way.
    world.card.housekeeping()
    assert len(world.engine.scan(world.card_root).unrecognised) == 1
    # You can say you do not need it.
    world.engine.mark_left_out(scan, [odd.relative_to(world.card_root).as_posix()])
    assert _safe(world)["safe"] is True


def test_an_empty_card_is_not_called_safe(world):
    world.card.housekeeping()
    report = _safe(world)
    assert report["safe"] is False
    assert report["reasons"] == ["No photos or videos were found on this card"]
    assert report["why"] == [{"code": "empty_card", "count": 0}]


def test_an_import_that_was_cut_short_is_not_safe(world):
    world.month()
    for n in range(1, 4):
        world.card.photo(f"A7V0000{n}.ARW", f"2026-12-04T10:00:0{n}.000", size=30_000)

    def hook(stage, ctx):
        if stage == "item_start" and ctx["rel"].endswith("A7V00003.ARW"):
            world.adapter.unplug("CARD")

    world.restart(hook)
    scan, _, result = world.import_card()
    assert result["state"] == "interrupted"
    world.adapter.add("CARD", world.card_root.with_name("CARD.unplugged"), "C-UUID")
    world.adapter.replug("CARD", world.card_root.with_name("CARD.unplugged"), "C-UUID")
    world.restart()
    assert _safe(world)["counts"]["never_imported"] == 1
    # The import is given up, and the whole card is copied to the backup drive: the third
    # photo is there, and it was still never checked on the working drive.
    world.engine.abandon(result["id"])
    world.copy_card()
    report = _safe(world)
    assert report["safe"] is False and report["counts"]["no_working_copy"] == 1
    assert report["copies"] == 0


def test_the_number_of_safe_copies_is_two_only_when_safe(world):
    """The window shows "Safe copies, N of 2": the number may never run ahead of the facts."""
    world.month()
    world.card.photo("A7V00001.ARW", "2026-12-04T10:00:00.000", size=30_000)
    world.card.photo("A7V00002.ARW", "2026-12-04T10:00:01.000", size=30_000)
    assert _safe(world)["copies"] == 0            # nothing imported yet
    _, _, result = world.import_card()
    assert result["state"] == "completed" and result["done"] == 2
    report = _safe(world)
    assert report["copies"] == 1 and report["safe"] is False
    shutil.copytree(world.card_root, world.backup / "Card Backups/by hand")
    assert _safe(world)["copies"] == 1            # a second copy nobody compared is not one
    world.copy_card()
    report = _safe(world)
    assert report["copies"] == 2 and report["safe"] is True
    damage(world.work / CULL / "20261204-A7V00002.ARW")
    assert world.engine.verify_session(result["id"])["bad"] == 1
    report = _safe(world)
    assert report["safe"] is False and report["copies"] == 0


def test_folders_inside_a_drive_count_like_the_drive_itself(tmp_path):
    """The working folder and the backup may each be a folder inside a drive, not its top.

    Found by a trial on a real disk image: the copies were looked for at the top of the
    drive, never found, and the card could never become safe.
    """
    inside = tmp_path / "WORK" / "Pictures" / "Muninn"
    backups = tmp_path / "BACKUP" / "Backups" / "Cards"
    world = World(tmp_path, profile={
        "working_drive": {"name": "", "uuid": "", "path": str(inside)},
        "backup_drive": {"name": "", "uuid": "", "path": str(backups)}})
    world.work = inside
    backups.mkdir(parents=True)
    scan = _import(world)
    report = _safe(world, scan)
    assert report["copies"] == 1 and report["counts"]["no_second_copy"] == 3

    _, plan, _ = world.copy_card()
    assert plan.dest_root == backups
    report = _safe(world, scan)
    assert report["safe"] is True and report["copies"] == 2

    # The backup drive comes back mounted somewhere else: its folder is still found.
    hidden = world.adapter.unplug("BACKUP")
    assert _safe(world, scan)["safe"] is False
    moved = hidden.with_name("BACKUP 1")
    hidden.rename(moved)
    world.adapter.add("BACKUP", moved, "B-UUID")
    world.settings.data["backup_drive"]["path"] = str(moved / "Backups" / "Cards")
    assert world.restart().safe_to_format(scan)["safe"] is True
