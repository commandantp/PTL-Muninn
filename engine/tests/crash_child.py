"""Run by test_guarantee_crash.py in its own process, which then kills itself for real.

Usage: crash_child.py <folder> <stage>
"""

import os
import signal
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from helpers import World  # noqa: E402

NAMES = [f"A7V0000{n}.ARW" for n in range(1, 6)]


def main() -> None:
    tmp, stage = Path(sys.argv[1]), sys.argv[2]
    seen = {"n": 0}

    def die() -> None:
        # No cleanup, no goodbye: a real crash. Windows has no SIGKILL; there, os.kill ends the
        # process at once for any signal.
        os.kill(os.getpid(), getattr(signal, "SIGKILL", signal.SIGTERM))

    def hook(name, ctx):
        if stage == "mid_write":
            if name == "item_start" and ctx["rel"].endswith(NAMES[2]):
                world.adapter.fail_write["*"] = 20_000
                world.adapter.on_fail = die
        elif name == stage and ctx["rel"].endswith(NAMES[2]):
            die()

    world = World(tmp, hook=hook)
    for i, name in enumerate(NAMES):
        world.card.photo(name, f"2026-12-04T10:00:0{i}.000", size=60_000)
    world.import_card()
    sys.exit(3)                                     # should never get here


if __name__ == "__main__":
    main()
