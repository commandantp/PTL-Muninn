#!/bin/bash
# Makes the two guides from notice.fr.html and notice.en.html, with Chrome.
cd "$(dirname "$0")" || exit 1
chrome=${CHROME:-/Applications/Google Chrome.app/Contents/MacOS/Google Chrome}
make() {
    "$chrome" --headless --disable-gpu --user-data-dir="$(mktemp -d)" --no-pdf-header-footer --print-to-pdf="$2" "file://$PWD/$1" 2>/dev/null & local made=$!
    for _ in $(seq 1 30); do kill -0 $made 2>/dev/null || break; sleep 1; done
    kill $made 2>/dev/null; ls -la "$2"
}
make notice.fr.html Notice-PTL-Muninn-FR.pdf & make notice.en.html User-Guide-PTL-Muninn-EN.pdf & wait
