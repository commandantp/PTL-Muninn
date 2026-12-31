"""Second part of smoke.py, run by the packaged interpreter."""

import sys
from contextlib import closing
from pathlib import Path

from muninn.config import Settings
from muninn.engine import Engine
from muninn.planner import PlanOptions


def check_resume(root):
    card, absent = root / "carte", root / "absent"
    drive, data = root / "reprise", root / "session"
    drive.mkdir()
    settings = Settings({"working_drive": {"path": str(drive)}, "import": {"ask_where": False}})
    originals = sorted(p.read_bytes() for p in card.rglob("*.JPG"))

    def unplug(stage, _):
        if stage == "item_done" and card.exists():
            card.rename(absent)

    with closing(Engine(data, settings=settings, hook=unplug)) as engine:
        scan = engine.scan(card)
        result = engine.run(engine.plan(scan, PlanOptions(mode="clean_import")))
        assert result["state"] == "interrupted" and result["reason_code"] == "source_gone", result
        assert result["done"] == 1 and result["left"] == 2, result
        assert not engine.source_present(scan)

    absent.rename(card)
    with closing(Engine(data, settings=settings)) as engine:
        waiting, = engine.recover()
        assert waiting["id"] == result["id"] and waiting["left"] == 2, waiting
        assert not engine.safe_to_format(engine.scan(card))["safe"]
        resumed = engine.resume(waiting["id"])
        assert resumed["state"] == "completed" and resumed["left"] == 0, resumed
        assert not engine.recover()

    assert sorted(p.read_bytes() for p in card.rglob("*.JPG")) == originals
    assert sorted(p.read_bytes() for p in drive.rglob("*") if p.is_file()) == originals
    print("Source removed after one photo, restarted and resumed without duplicates")


if __name__ == "__main__":
    check_resume(Path(sys.argv[1]))
