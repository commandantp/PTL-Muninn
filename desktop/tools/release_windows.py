"""Build the signed Windows installer and feed locally. Never upload anything."""

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess

DESKTOP = Path(__file__).resolve().parents[1]
TAURI = DESKTOP / "src-tauri"
BASE = "https://github.com/commandantp/PTL-Muninn/releases/download"


def feed(version, name, signature):
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        raise ValueError("Expected a stable version")
    if name != f"PTL.Muninn_{version}_x64-setup.exe" or not signature.strip():
        raise ValueError("Expected the signed x64 installer")
    return {"version": version, "platforms": {"windows-x86_64": {
        "url": f"{BASE}/v{version}/{name}", "signature": signature.strip()}}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("public_key", type=Path)
    parser.add_argument("output", type=Path, help="A new folder for the release assets")
    args = parser.parse_args()
    key = args.public_key.read_text("ascii").strip()
    if not key or not os.environ.get("TAURI_SIGNING_PRIVATE_KEY"):
        parser.error("Provide the public key and set TAURI_SIGNING_PRIVATE_KEY")
    version = json.loads((TAURI / "tauri.conf.json").read_text("utf8"))["version"]
    args.output.mkdir(parents=True, exist_ok=False)
    config = {"bundle": {"createUpdaterArtifacts": True}, "plugins": {"updater": {"pubkey": key}}}
    # A config file also avoids quoting JSON on the Windows command line.
    config_path = (args.output / "signing.json").resolve()
    config_path.write_text(json.dumps(config), "utf8")
    subprocess.run([shutil.which("npx.cmd") or "npx", "--yes", "@tauri-apps/cli@2.13.1",
                    "build", "--bundles", "nsis", "--config", str(config_path)],
                   cwd=DESKTOP, check=True)
    source = TAURI / "target/release/bundle/nsis" / f"PTL Muninn_{version}_x64-setup.exe"
    sig = source.with_suffix(".exe.sig")
    name = source.name.replace(" ", ".")
    manifest = feed(version, name, sig.read_text("ascii"))
    shutil.copyfile(source, args.output / name)
    shutil.copyfile(sig, args.output / (name + ".sig"))
    (args.output / "windows.json").write_text(json.dumps(manifest, indent=2) + "\n", "utf8")
    subprocess.run(["cargo", "run", "--release", "--locked", "--example", "verify_windows",
                    "--", str(args.output.resolve())], cwd=TAURI, check=True)


if __name__ == "__main__":
    main()
