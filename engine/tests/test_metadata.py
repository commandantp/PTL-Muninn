"""Reading dates and marks: small, exact rules."""

import os
import subprocess
import sys
from pathlib import Path

from muninn.cards import classify, unrecognised
from muninn.metadata import (meta_from_exif, merge_marks, parse_camera_date, parse_sony_clip_xml,
                             parse_xmp_sidecar)
from muninn.model import Meta


def test_a_camera_date_is_kept_as_the_camera_wrote_it():
    assert parse_camera_date("2026:12:04 10:30:07", "249", "-09:00") == (
        "2026-12-04T10:30:07.249", True, "-09:00")
    assert parse_camera_date("2026:12:04 10:30:07") == ("2026-12-04T10:30:07", False, "")
    assert parse_camera_date("2026-12-04T10:30:07+0200")[2] == "+02:00"
    assert parse_camera_date("2026:12:04 10:30:07Z")[2] == "+00:00"
    assert parse_camera_date("0000:00:00 00:00:00") == ("", False, "")
    assert parse_camera_date(None) == ("", False, "")


def test_exiftool_fields_become_one_description():
    meta = meta_from_exif({"Make": "SONY", "Model": "ILCE-7M5", "SerialNumber": "02055487",
                           "DateTimeOriginal": "2026:12:04 10:30:07", "SubSecTimeOriginal": 249,
                           "OffsetTimeOriginal": "-09:00", "Rating": 2, "Label": "Red"})
    assert (meta.make, meta.model, meta.serial) == ("SONY", "ILCE-7M5", "02055487")
    assert (meta.capture, meta.subsec, meta.offset) == ("2026-12-04T10:30:07.249", True, "-09:00")
    assert (meta.rating, meta.label) == (2, "Red")
    assert meta.camera_key == "02055487" and meta.ymd == (2026, 12, 4)


def test_exiftool_does_not_share_the_input_the_window_writes_to(tmp_path):
    """`muninn serve` waits for the window's requests on its input. A program started with the
    same input could take one, and on Windows it stays frozen for as long as Muninn waits."""
    script = tmp_path / "tool.py"               # stands in for ExifTool, and reads all it is given
    script.write_text("import json, sys\nprint(json.dumps([{'read': sys.stdin.read()}]))\n")
    if os.name == "nt":
        tool = tmp_path / "exiftool.cmd"
        tool.write_text(f'@"{sys.executable}" "{script}"\n')
    else:
        tool = tmp_path / "exiftool"
        tool.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{script}"\n')
        tool.chmod(0o755)
    code = ("import sys; from muninn.metadata import ExifToolReader; "
            "print(ExifToolReader(sys.argv[1])._run([])); print(sys.stdin.read())")
    done = subprocess.run([sys.executable, "-c", code, str(tool)], input="a request", text=True,
                          capture_output=True, cwd=Path(__file__).resolve().parents[1], timeout=60)
    assert done.stdout.splitlines() == ["[{'read': ''}]", "a request"], done.stderr


def test_marks_are_read_from_an_xmp_sidecar(tmp_path):
    for text, expected in [
        ('<rdf:Description xmp:Rating="3" xmp:Label="Blue" xmpDM:pick="1"/>', (3, "Blue", 1)),
        ("<xmp:Rating>5</xmp:Rating><xmp:Label>Select</xmp:Label>", (5, "Select", None)),
        ('<rdf:Description xmp:Rating="-1"/>', (-1, "", None)),
        ("<rdf:Description/>", (None, "", None)),
    ]:
        path = tmp_path / "a.xmp"
        path.write_text(text)
        meta = parse_xmp_sidecar(path)
        assert (meta.rating, meta.label, meta.pick) == expected
    assert parse_xmp_sidecar(tmp_path / "missing.xmp").rating is None


def test_a_reject_wins_over_stars_and_marks_only_add_up():
    meta = Meta(rating=2)
    merge_marks(meta, Meta(rating=4, label="Red"))
    assert (meta.rating, meta.label) == (4, "Red")
    merge_marks(meta, Meta(rating=1, label="Blue"))
    assert (meta.rating, meta.label) == (4, "Red")
    merge_marks(meta, Meta(rating=-1))
    assert meta.rating == -1


def test_the_sony_clip_note_gives_local_time_zone_and_body(tmp_path):
    path = tmp_path / "C0001M01.XML"
    path.write_text('<NonRealTimeMeta><CreationDate value="2026-12-04T10:22:31-10:00"/>'
                    '<Device manufacturer="Sony" modelName="ILCE-7M5" serialNo="02055487"/>'
                    '</NonRealTimeMeta>')
    meta = parse_sony_clip_xml(path)
    assert (meta.capture, meta.offset, meta.time_source) == ("2026-12-04T10:22:31", "-10:00", "xml")
    assert (meta.make, meta.model, meta.serial) == ("Sony", "ILCE-7M5", "02055487")


def test_what_each_file_on_a_card_is():
    kinds = {
        "DCIM/100MSDCF/A7V00001.ARW": "photo", "DCIM/100MSDCF/A7V00001.JPG": "photo",
        "DCIM/100MSDCF/A7V00001.HIF": "photo", "DCIM/100_PANA/P1000654.RW2": "photo",
        "DCIM/100CANON/IMG_0001.CR3": "photo", "DCIM/100_PANA/P1000653.MP4": "video",
        "PRIVATE/M4ROOT/CLIP/C0001.MP4": "video", "DCIM/100GOPRO/GX010001.MP4": "video",
        "DCIM/100MSDCF/A7V00001.xmp": "sidecar", "DCIM/100MSDCF/A7V00001.acr": "sidecar",
        "PRIVATE/M4ROOT/CLIP/C0001M01.XML": "sidecar",
        "PRIVATE/M4ROOT/SUB/C0001S03.MP4": "aux", "PRIVATE/M4ROOT/THMBNL/C0001T01.JPG": "aux",
        "DCIM/100GOPRO/GL010001.LRV": "aux", "DCIM/100GOPRO/GX010001.THM": "aux",
        "DCIM/DJI_001/DJI_0001.SRT": "aux", "PRIVATE/SONY/SONYCARD.IND": "aux",
        "BODYDATA.DAT": "aux",
    }
    for rel, kind in kinds.items():
        assert classify(rel) == kind, rel


def test_what_muninn_does_not_know_is_said_and_camera_housekeeping_is_not():
    known = ["BODYDATA.DAT", "PRIVATE/DATABASE/DATABASE.BIN", "AVF_INFO/AVIN0001.INP",
             "PRIVATE/PANA_GRP/PAVC/LUMIX/GROUPINF.B00", "PRIVATE/M4ROOT/MEDIAPRO.XML",
             "PRIVATE/SONY/SETTING/7M4/CAMSET/CAMSET01.DAT", "DCIM/100CANON/M0100.CTG",
             "PRIVATE/M4ROOT/SUB/C0001S03.MP4", "DCIM/100GOPRO/GL010001.LRV",
             "DCIM/100MSDCF/A7V00001.ARW"]
    for rel in known:
        assert not unrecognised(rel, 900_000_000), rel
    for rel in ["DCIM/100MSDCF/A7V00001.XYZ", "PRIVATE/M4ROOT/CLIP/C0001.RSV", "recording.aiff"]:
        assert unrecognised(rel, 5_000_000), rel
    assert not unrecognised("notes.rtf", 2_000)        # small and outside the photo folders
