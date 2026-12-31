#!/usr/bin/env python3
"""The engine on a computer whose drives are folders, for trials of the window.

    pretend.py <folder>     holds carte/ (a card), travail/ and sauvegarde/ (two drives)

It never looks at the real drives of this computer. Take a folder away, or rename it, and
the drive is unplugged.
"""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent.parent
sys.path[:0] = [str(HERE / "engine"), str(HERE / "engine" / "tests")]

from helpers import FakeAdapter                     # noqa: E402
from muninn import datafolder, server               # noqa: E402
from muninn.platform.base import Volume             # noqa: E402

root = Path(sys.argv[1]).resolve()


class Pretend(FakeAdapter):
    def list_volumes(self):
        found = [("EOS_DIGITAL", "carte", "6464-3530", "exFAT", True), ("GEKO 1-1", "travail", "A1", "ext4", False),
                 ("Archive", "sauvegarde", "B2", "ext4", True)]
        return [Volume(mount_point=root / folder, name=name, uuid=uuid, fs_type=fs, removable=out, protocol="USB",
                       size=2 * 10**12, free=9 * 10**11, device=n + 1)
                for n, (name, folder, uuid, fs, out) in enumerate(found) if (root / folder).is_dir()]


datafolder.get_adapter = Pretend
sys.exit(server.serve(root / "donnees"))
