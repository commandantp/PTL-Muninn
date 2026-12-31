#!/bin/sh
# Builds "PTL Muninn.app" into app/build/. The app carries the engine, the profiles and
# the sentences of the window, and uses the Python of this Mac (3.11 or newer) and
# ExifTool from Homebrew. app/package.sh builds on it the app that carries its own Python
# and ExifTool, signed, in a disk image.
#
#   MUNINN_UNIVERSAL=1      the window for Apple Silicon and Intel in one file
#   MUNINN_BUILD_NUMBER=n   the build number the Mac sees (CFBundleVersion), 1 if not given
#   MUNINN_APP=path         where to make the app, instead of build/PTL Muninn.app
#   MUNINN_FEED_URL=url     the feed of updates (SUFeedURL), with
#   MUNINN_UPDATE_KEY=key   the public EdDSA key the updates are signed with (SUPublicEDKey):
#                           only then does the app look for updates (decision 47)
#   MUNINN_OFFER_MOVE=1     the app offers to move itself into Applications (decision 48)
# app/package.sh sets the last three from packaging/update.env. A build without them never
# looks for updates and never offers to move: it is the one for the pictures and the trials.
set -eu
cd "$(dirname "$0")"

python3 check_strings.py

# Sparkle, downloaded once, checked against the SHA-256 of packaging/deps.env, unpacked into
# build/cache/sparkle: the framework the window is built with, and the tools of a release.
. packaging/deps.env
SPARKLE_ZIP="build/cache/Sparkle-$SPARKLE_VERSION-spm.zip"
sum() { shasum -a 256 "$1" | cut -d' ' -f1; }
if [ ! -f "$SPARKLE_ZIP" ] || [ "$(sum "$SPARKLE_ZIP")" != "$SPARKLE_SHA256" ]; then
    mkdir -p build/cache
    echo "Downloading Sparkle $SPARKLE_VERSION"
    curl -fL --retry 3 -o "$SPARKLE_ZIP.part" "$SPARKLE_URL"
    mv "$SPARKLE_ZIP.part" "$SPARKLE_ZIP"
fi
if [ "$(sum "$SPARKLE_ZIP")" != "$SPARKLE_SHA256" ]; then
    rm -f "$SPARKLE_ZIP"
    echo "Sparkle is not the file that was checked. Nothing was built." >&2
    exit 1
fi
if [ "$(cat build/cache/sparkle/VERSION 2>/dev/null)" != "$SPARKLE_VERSION" ]; then
    rm -rf build/cache/sparkle
    mkdir -p build/cache/sparkle
    ditto -x -k "$SPARKLE_ZIP" build/cache/sparkle
    echo "$SPARKLE_VERSION" > build/cache/sparkle/VERSION
fi
if [ "${MUNINN_UNIVERSAL:-0}" = 1 ]; then SWIFT_ARCHS="--arch arm64 --arch x86_64"; else SWIFT_ARCHS=""; fi
# shellcheck disable=SC2086
swift build -c release $SWIFT_ARCHS
# shellcheck disable=SC2086
BIN=$(swift build -c release $SWIFT_ARCHS --show-bin-path)

VERSION=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' ../engine/muninn/__init__.py)
APP="${MUNINN_APP:-build/PTL Muninn.app}"
# The bundle is erased and made again: never under an app that is open, which would
# then read the sentences and the engine of another version.
if pgrep -f "$APP/Contents/MacOS/PTLMuninn" >/dev/null 2>&1; then
    echo "PTL Muninn is open. Quit it, then run this again." >&2
    exit 1
fi
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources/engine" "$APP/Contents/Resources/profiles" \
    "$APP/Contents/Library/LaunchAgents" "$APP/Contents/Frameworks"

cp "$BIN/PTLMuninn" "$APP/Contents/MacOS/PTLMuninn"
# The card watcher, and what macOS needs to start it at login once the setting is on.
cp "$BIN/MuninnCards" "$APP/Contents/MacOS/muninn-cards"
cp Resources/com.pierretlambert.muninn.cards.plist "$APP/Contents/Library/LaunchAgents/"
cp Resources/AppIcon.icns Resources/logo-white.png Resources/raven-croak.wav \
   Resources/Localizable.xcstrings \
   "$APP/Contents/Resources/"
# What macOS shows under its question for a card, a folder in Documents, Desktop or Downloads,
# or a network drive, in the seven languages (decision 59). The window's own sentences stay in
# Localizable.xcstrings.
for strings in Resources/*.lproj/InfoPlist.strings; do
    mkdir -p "$APP/Contents/Resources/$(basename "$(dirname "$strings")")"
    cp "$strings" "$APP/Contents/Resources/$(basename "$(dirname "$strings")")/"
done
USAGE=$(plutil -convert xml1 -o - Resources/en.lproj/InfoPlist.strings \
    | sed -n '/^<dict>$/,/^<\/dict>$/p' | sed '1d;$d')
rsync -a --exclude '__pycache__' ../engine/muninn "$APP/Contents/Resources/engine/"
cp ../profiles/*.json "$APP/Contents/Resources/profiles/"
# Sparkle, as it was checked: ditto keeps its links. Its two XPC services are only for apps
# in the sandbox, which this one is not: Sparkle's documentation says they can go.
SPARKLE_APP="$APP/Contents/Frameworks/Sparkle.framework"
ditto build/cache/sparkle/Sparkle.xcframework/macos-arm64_x86_64/Sparkle.framework "$SPARKLE_APP"
rm -rf "$SPARKLE_APP/XPCServices" "$SPARKLE_APP/Versions/B/XPCServices"

UPDATES=""
if [ -n "${MUNINN_FEED_URL:-}" ] && [ -n "${MUNINN_UPDATE_KEY:-}" ]; then
    UPDATES="    <key>SUFeedURL</key><string>$MUNINN_FEED_URL</string>
    <key>SUPublicEDKey</key><string>$MUNINN_UPDATE_KEY</string>
    <key>SUEnableAutomaticChecks</key><true/>
    <key>SUScheduledCheckInterval</key><integer>86400</integer>
    <key>SUVerifyUpdateBeforeExtraction</key><true/>"
fi
MOVE=""
if [ "${MUNINN_OFFER_MOVE:-0}" = 1 ]; then MOVE="    <key>MuninnOffersMove</key><true/>"; fi

cat > "$APP/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleName</key><string>PTL Muninn</string>
    <key>CFBundleDisplayName</key><string>PTL Muninn</string>
    <key>CFBundleIdentifier</key><string>com.pierretlambert.muninn</string>
    <key>CFBundleDevelopmentRegion</key><string>en</string>
    <key>CFBundleLocalizations</key>
    <array><string>en</string><string>fr</string><string>es</string><string>de</string><string>ja</string><string>zh-Hans</string><string>pt-BR</string></array>
    <key>CFBundleExecutable</key><string>PTLMuninn</string>
    <key>CFBundleIconFile</key><string>AppIcon</string>
    <key>CFBundlePackageType</key><string>APPL</string>
    <key>CFBundleShortVersionString</key><string>$VERSION</string>
    <key>CFBundleVersion</key><string>${MUNINN_BUILD_NUMBER:-1}</string>
    <key>LSMinimumSystemVersion</key><string>14.0</string>
    <key>LSApplicationCategoryType</key><string>public.app-category.photography</string>
    <key>NSHighResolutionCapable</key><true/>
    <key>NSPrincipalClass</key><string>NSApplication</string>
$USAGE
$UPDATES
$MOVE
</dict>
</plist>
PLIST

plutil -lint "$APP/Contents/Info.plist" >/dev/null
# Signed for this Mac only; app/package.sh signs it again with the Developer ID.
{ codesign --force --sign - --identifier com.pierretlambert.muninn.cards "$APP/Contents/MacOS/muninn-cards" &&
  codesign --force --sign - "$SPARKLE_APP/Versions/B/Autoupdate" &&
  codesign --force --sign - "$SPARKLE_APP/Versions/B/Updater.app" &&
  codesign --force --sign - "$SPARKLE_APP" &&
  codesign --force --sign - "$APP"; } >/dev/null 2>&1 || echo "Not signed: the app still runs on this Mac."
echo "Built $APP"
