#!/usr/bin/env python3
"""Write ui/strings.js: the sentences of the Mac app, with this window's own on top.

The seven languages stay in one place, app/Resources/Localizable.xcstrings. Only what
names the Mac (Finder, System Settings) is said otherwise, in desktop/strings.json.
"""

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
LANGUAGES = ["en", "fr", "es", "de", "ja", "zh-Hans", "pt-BR"]
NEW = {"credit.contribution", "windows.current", "windows.error", "windows.notice", "windows.startup",
       "windows.confirm", "windows.install", "windows.installing", "windows.failed"}      # sentences the Mac app does not have
# Screens this window does not have.
LEFT_OUT = ("move.", "settings.card_opens.",
            "failure.ui.move", "failure.ui.own_python", "common.open_privacy")


def read(entry: dict) -> str | dict | None:
    if "stringUnit" in entry:
        return entry["stringUnit"]["value"]
    plural = entry.get("variations", {}).get("plural")
    return {k: v["stringUnit"]["value"] for k, v in plural.items()} if plural else None


def main() -> None:
    catalog = json.loads((HERE.parent / "app/Resources/Localizable.xcstrings").read_text("utf-8"))
    out = {}
    for key, value in catalog["strings"].items():
        if key.startswith(LEFT_OUT):
            continue
        out[key] = {lang: said for lang in LANGUAGES
                    if (said := read(value.get("localizations", {}).get(lang, {}))) is not None}
    own = json.loads((HERE / "strings.json").read_text("utf-8"))
    for key, said in own.items():
        missing = [lang for lang in LANGUAGES if not said.get(lang)]
        if missing or (key not in out and key not in NEW):
            raise SystemExit(f"strings.json: {key}: {missing or 'unknown key'}")
        out[key] = said
    text = json.dumps(out, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    (HERE / "ui/strings.js").write_text("window.STRINGS=" + text + ";\n", "utf-8")
    print(f"{len(out)} sentences")
    for key, forms in sorted(out.items()):
        for lang in ("en", "fr"):
            text = json.dumps(forms.get(lang, ""), ensure_ascii=False)
            if any(word in text for word in ("macOS", "Finder", "System Settings", "Mac ")):
                print("names the Mac:", key, lang)


if __name__ == "__main__":
    main()
