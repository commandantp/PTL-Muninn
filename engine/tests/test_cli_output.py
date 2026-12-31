"""What the ``muninn`` command prints when its output goes to a file or to another program.

Windows then gives it a small set of characters, not all of Unicode. The tests ask for that
same set, so they check it on every system.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ENGINE_DIR = Path(__file__).resolve().parents[1]
PHOTO = "Été 日本 🎞.ARW"         # cp1252 has the first word only


@pytest.fixture
def plan(tmp_path):
    """Run ``muninn plan --list`` on a card with that photo, its output in cp1252."""
    folder = tmp_path / "card" / "DCIM" / "100PHOTO"
    folder.mkdir(parents=True)
    (folder / PHOTO).write_bytes(bytes(range(256)) * 16)
    (tmp_path / "drive").mkdir()
    profile = tmp_path / "profile.json"
    profile.write_text(json.dumps({"working_drive": {"path": str(tmp_path / "drive")}}),
                       encoding="utf-8")
    env = dict(os.environ, PYTHONPATH=str(ENGINE_DIR), PYTHONIOENCODING="cp1252", PYTHONUTF8="0")

    def muninn(*args) -> str:
        done = subprocess.run(
            [sys.executable, "-m", "muninn", "--data-dir", str(tmp_path / "data"), *args],
            env=env, capture_output=True)
        assert done.returncode == 0, done.stderr.decode("cp1252", "replace")
        return done.stdout.decode("cp1252")

    muninn("setup", "--profile", str(profile))
    return lambda *more: muninn("plan", str(tmp_path / "card"), "--into", "", "--list", *more)


def test_a_name_the_output_cannot_write_does_not_stop_the_command(plan):
    out = plan()
    assert "DCIM/100PHOTO/Été " in out          # what can be written still is
    assert "Nothing was written." in out        # and the command went to its end


def test_json_stays_json_when_the_output_cannot_write_a_name(plan):
    items = json.loads(plan("--json"))["items"]
    assert [i["rel"] for i in items] == [f"DCIM/100PHOTO/{PHOTO}"]
