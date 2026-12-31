#!/usr/bin/env python3
"""Does the installed app work? Asks the parts of an app folder to read a small card.

    python smoke.py <folder that holds python/, exiftool/ and engine/>

Runs the engine with the Python and the ExifTool of the app and nothing else, plans an
import into a temporary folder, runs it and compares the files.
"""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

app = Path(sys.argv[1]).resolve()
python = app / "python" / ("python.exe" if os.name == "nt" else "bin/python3")
keep = {k: v for k, v in os.environ.items() if k.upper() in ("SYSTEMROOT", "TEMP", "TMP", "HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA")}
path = str(app / "exiftool") + ("" if os.name == "nt" else ":/usr/bin:/bin")
env = {**keep, "PATH": path, "PYTHONPATH": str(app / "engine"), "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"}

# The smallest JPEG ExifTool can read a comment in; its date is the one of the file.
JPEG = bytes.fromhex("ffd8ffe000104a46494600010100000100010000ffdb004300") + b"\x01" * 64 + bytes.fromhex(
    "ffc0000b080001000101011100ffc40014000100000000000000000000000000000009ffc40014100100000000000000000000000000000000ffda0008010100003f0054dfffd9")

with tempfile.TemporaryDirectory(prefix="Été à Lisbonne ") as tmp:
    root = Path(tmp)
    card, drive = root / "carte", root / "disque"
    (card / "DCIM" / "100TEST").mkdir(parents=True)
    drive.mkdir()
    for i in range(3):
        (card / "DCIM" / "100TEST" / f"IMG_000{i}.JPG").write_bytes(JPEG + bytes([i]) * 5000)
    engine = subprocess.Popen([str(python), "-m", "muninn", "--data-dir", str(root / "data"), "serve"],
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=env)
    turn = 0

    def ask(method, **params):
        global turn
        turn += 1
        engine.stdin.write(json.dumps({"id": turn, "method": method, "params": params}).encode() + b"\n")
        engine.stdin.flush()
        while True:
            line = engine.stdout.readline()
            if not line:
                raise SystemExit("the engine stopped")
            answer = json.loads(line)
            if "event" not in answer:
                if not answer["ok"]:
                    raise SystemExit(f"{method}: {answer['error']}")
                return answer["result"]

    ask("hello")
    ask("set_settings", patch={"working_drive": {"name": "", "uuid": "", "path": str(drive)}, "import": {"ask_where": False}})
    print("drives seen:", [(v["name"], v["mount_point"]) for v in ask("drives")["volumes"]])
    print("cards seen:", ask("sources")["sources"])
    scan = ask("scan", root=str(card))
    plan = ask("plan", scan_id=scan["scan_id"], options={"mode": "clean_import"})
    if not plan["ready"]:
        raise SystemExit(f"not ready: {plan['needs']}")
    done = ask("run", plan_id=plan["plan_id"])
    engine.stdin.close()
    engine.wait(20)
    want = sorted(p.read_bytes() for p in card.rglob("*.JPG"))
    got = sorted(p.read_bytes() for p in drive.rglob("*.JPG"))
    if done["state"] != "completed" or want != got:
        raise SystemExit(f"wrong copy: {done}")
    print("3 photos imported, read back and identical")

    # Use the packaged platform adapter again, this time with a deterministic
    # interruption between files. Only the temporary source directory moves.
    subprocess.run([str(python), str(Path(__file__).with_name("resume_smoke.py")), str(root)],
                   check=True, env=env, timeout=60)
