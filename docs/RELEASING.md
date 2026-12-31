# Making the download

How the PTL Muninn that anyone can download is made: one app that carries its own
Python and ExifTool, signed with Pierre's Developer ID, notarized by Apple, in a
disk image to drag to Applications, attached to a GitHub release with the feed
the apps already installed read to update themselves (decision 47).

## Once per Mac: the certificate and the notary password

Both are Pierre's to make: they belong to his Apple developer account.

1. **A Developer ID Application certificate.** It is what macOS checks before it
   opens an app downloaded from a website. The "Apple Development" certificates
   already on the Mac are for apps run from Xcode and cannot be notarized.
   In Xcode: Settings, Accounts, the Apple ID, the team (P.T. Lambert LLC or the
   personal team, the one with the paid membership), Manage Certificates, the
   + button, **Developer ID Application**. Only the account holder of the team
   can make one. Check:
   ```bash
   security find-identity -v -p codesigning | grep "Developer ID Application"
   ```
2. **A notary profile.** On https://account.apple.com, Sign-In and Security,
   App-Specific Passwords, make one named "notarytool". Then, in Terminal, with
   the Apple ID and the team ID of the certificate (the letters in brackets):
   ```bash
   xcrun notarytool store-credentials muninn-notary --apple-id YOUR_APPLE_ID --team-id YOUR_TEAM_ID
   ```
   It asks for the app-specific password and keeps it in the keychain.

## The update key

Every update is signed with an EdDSA key, so that an app already installed only
takes an update that Pierre made. It was made once, on 2026-12-11, on Pierre's
Mac, with Sparkle's tool (`app/build.sh` downloads Sparkle into
`app/build/cache/sparkle`):

```bash
app/build/cache/sparkle/bin/generate_keys
```

The private half stays in the login keychain of that Mac. The public half is
written in `app/packaging/update.env`, and from there into every copy of the
app: it can never change for the apps already out.

**Keep a copy of the private half**, outside this Mac, in a password manager.
Without it no update can reach the apps already installed; people would have
to download the next version by hand. To make the copy, into a file to put in
the password manager and then delete:

```bash
app/build/cache/sparkle/bin/generate_keys -x muninn-update-key.txt
```

On another Mac, bring it back with `generate_keys -f muninn-update-key.txt`.
`generate_keys -p` prints the public half, to check it against `update.env`.

## Each version

1. Raise `__version__` in `engine/muninn/__init__.py` (the app takes its
   version from there), name the "Since ..." section of `CHANGELOG.md` after
   it (`## 1.1.0 (2027-01-15)`: those are the words of the update window),
   commit, and push.
2. Build, sign and notarize:
   ```bash
   app/package.sh
   ```
   It builds the window for Apple Silicon and Intel, downloads Python and
   ExifTool the first time (each file is checked against the SHA-256 written in
   `app/packaging/deps.env`), puts them inside the app, checks that the engine
   starts with them, signs every piece from the inside out, sends the app to
   Apple, staples the ticket, makes the disk image, and sends and staples that
   too. Notarizing takes a few minutes each time. At the end:
   `app/build/dist/PTL-Muninn-<version>.dmg`, with its SHA-256 beside it.
   The icon of that `.dmg` file is only on this Mac: a download from GitHub
   loses it (GitHub keeps only the file's data), so people see macOS's plain
   disk image icon in Downloads, and the Muninn icon once the disk is open.
   It refuses files that are not committed. Keep the Mac awake and unlocked
   until it ends: with the screen locked, `notarytool` cannot read its saved
   profile and stops with "No Keychain password item found" (seen on
   2026-12-11). Unlock and run it again; the profile does not need to be
   stored again.
3. Try the disk image: open it, drag the app to Applications, open it, read a
   card. Then try it the same way in a fresh macOS user account (System
   Settings, Users & Groups), which has never opened Muninn and has none of
   this Mac's settings, before publishing: that is the Mac of someone who
   downloads it.
4. Publish:
   ```bash
   app/publish.sh            # a draft, seen only on GitHub until published there
   app/publish.sh --public   # public at once
   ```
   It signs the disk image with the update key (macOS may ask whether
   `sign_update` may use the key in the keychain: choose Always Allow), checks
   the signature, and writes `appcast.xml`, which goes into the release next
   to the disk image. It refuses a disk image that is not notarized, an app
   whose update key or feed is not the one of `update.env`, a commit that is
   not on GitHub, a version that already has a release or no section in
   `CHANGELOG.md`, and a public release of a private repository. It asks
   before it sends anything.

   Once the release is public, the apps already installed find it within a
   day, or at once with "Check for Updates…". A draft is never offered.

Sparkle compares the build number (`CFBundleVersion`), which is the number of
commits on main when the app was built. Never rewrite the history of main: the
number would go down, and the apps out would not take that update.

## When the app's Python does not start

Since 1.0.2 the window says so with the reason ("The Python inside the app did
not start: ...", code `own_python`), and "Report a problem" opens the form
with the technical details filled in (decision 58). To see the same reason on
someone's Mac, ask them to run this in Terminal: it only prints the version of
the app's own Python, and changes nothing.

```bash
PYTHONHOME="/Applications/PTL Muninn.app/Contents/Resources/python" "/Applications/PTL Muninn.app/Contents/MacOS/muninn-engine" -c 'import sys; print(sys.version)'
```

A working copy prints `3.14.11 ...`. An error, `Killed: 9` or a macOS dialog
instead is the reason. Without `PYTHONHOME` the app's Python cannot find its
library and fails on every Mac ("Failed to import encodings module"): that is
not the problem.

## The link for the website

The disk image is sent as `PTL-Muninn.dmg`, a name that never changes, so this
link always gives the newest public version:

    https://github.com/commandantp/PTL-Muninn/releases/latest/download/PTL-Muninn.dmg

The repository must be public for people to download from it, and for the
apps to find their updates: the feed is at

    https://github.com/commandantp/PTL-Muninn/releases/latest/download/appcast.xml

## Trial builds

- With no Developer ID certificate, `app/package.sh` signs the app for this Mac
  only and names the disk image `...-not-notarized.dmg`. It opens on this Mac,
  and macOS refuses it on any other.
- `MUNINN_SIGN_IDENTITY="Apple Development: ..."` signs with that certificate
  and the hardened runtime, without notarizing: the closest trial to the real
  thing before the Developer ID certificate exists.
- `MUNINN_SKIP_NOTARIZE=1` signs with the Developer ID and sends nothing to
  Apple.
- `MUNINN_FEED_URL=... MUNINN_UPDATE_KEY=...` builds an app that reads
  another feed and trusts another key: for a trial update, with a key made
  for the trial (never the one of the releases). On 2026-12-11 a trial app
  read a feed served on this Mac (`python3 -m http.server`), and
  `PTLMuninn --update-trial check` then `--update-trial install` found,
  checked and installed a newer copy of itself; the same disk image signed
  with another key was refused. Give a trial copy a bundle identifier of its
  own: Sparkle keeps what it learns in the defaults of that identifier.
- `MUNINN_UPDATE_FEED=<url>`, when the app is opened, makes it read that feed
  instead of its own; the updates it offers must still be signed with the
  app's key.
- `MUNINN_MOVE_TO=<folder>` makes that folder stand for Applications, and
  `MUNINN_MOVE_ANSWER=move` or `leave` answers "Move Muninn to your
  Applications folder?" at once (decision 48).
- `MUNINN_TEST_INTEL=1` also runs the Intel half of the engine through Rosetta.
  macOS then warns that "PTL Muninn" includes a component that will not open in
  macOS 28: that warning is about the trial, not the app. On an Apple Silicon
  Mac the app never uses Rosetta.

## What is inside the app

```
PTL Muninn.app/Contents/
├── MacOS/PTLMuninn                    the window
├── MacOS/muninn-cards                 opens Muninn when a memory card goes in (off until turned on)
├── MacOS/muninn-engine                Python 3.14, Apple Silicon and Intel
├── Frameworks/python-lib-dynload/     the compiled modules of Python
├── Frameworks/Sparkle.framework/      the updater (without its sandbox services)
├── Resources/python/lib/python3.14/   the standard library (lib-dynload points to Frameworks)
├── Resources/engine/muninn/           the engine, compiled once at build time
├── Resources/exiftool/                ExifTool, run with the Perl of macOS
├── Resources/profiles/                the setups
├── Resources/THIRD-PARTY-NOTICES.txt  the licenses of Python, ExifTool and Sparkle
├── Resources/Sparkle-LICENSE.txt      Sparkle's license in full
└── Library/LaunchAgents/              how macOS starts muninn-cards at login, once the switch is on
```

The window starts `muninn-engine` with `PYTHONHOME` on the standard library of
the app, the user's own Python packages ignored, and the folder of the app's
ExifTool first in `PATH` (`EngineLocation` in `EngineClient.swift`). A build
from `app/build.sh` has none of this and uses the Python of the Mac, as before.

To move to a newer Python or ExifTool: change the version, the address and the
SHA-256 together in `app/packaging/deps.env`, from the checksums each project
publishes, and run `app/package.sh`.

## Windows x64

The standard build produces an unsigned preview. It checks GitHub only at
the user's request or when they opt into daily checks. The version button
opens the releases page. It cannot run an installer from a release.

For an official Windows release, use a dedicated Tauri signing key. Keep it
outside the checkout. The public key embedded in the installed app must match
the key used to sign the next release. Keep a protected backup. Tauri update
signatures are distinct from Windows Authenticode and the Mac Sparkle key.

1. On a Windows x64 build machine with MSVC, Rust, Python 3.12+ and Node,
   match the version in the desktop Cargo package, lock file and Tauri config
   to the release. Use the same stable tag as the Mac build, such as
   `v1.0.3`. Run the desktop tests and `python desktop/tools/parts.py windows`.
2. For the first release only, use `npx @tauri-apps/cli@2.13.1 signer generate -w <path>`.
   Protect the private key with a password. Provide its contents in
   `TAURI_SIGNING_PRIVATE_KEY` and the password in
   `TAURI_SIGNING_PRIVATE_KEY_PASSWORD` through your release environment.
3. Run `python desktop/tools/release_windows.py <path>.pub dist/windows-1.0.3`
   with the actual public key and a new output directory. The script builds
   the x64 installer, creates a version-bound signature, writes the feed and
   verifies the output against the public key. It never uploads anything.
4. Only after the verification succeeds, attach the .exe, .exe.sig and
   windows.json from that folder to the same draft GitHub release as the
   Mac assets. Keep the filenames intact. The signing.json file is local
   build configuration. Before publishing, test installation, import, backup,
   restart and uninstall on a disposable Windows machine. Keep the feed on
   each subsequent latest release, even when only the Mac build changes.

Installed signed builds check
`https://github.com/commandantp/PTL-Muninn/releases/latest/download/windows.json`.
The user must confirm before download and installation. The app checks
that the offered version still matches, the installer is a project release
asset and Tauri verifies the file and signed version. An invalid feed or
signature stops the update. Never substitute a test key for the release key.
