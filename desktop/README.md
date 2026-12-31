# PTL Muninn for Windows and Linux

One window for both systems, made with [Tauri](https://tauri.app). It drives the same
engine as the Mac app, through the same protocol (`docs/PROTOCOL.md`), with the same
sentences in the same seven languages. It holds no import logic.

The user guide, in PDF: [English](notice/User-Guide-PTL-Muninn-EN.pdf), [français](notice/Notice-PTL-Muninn-FR.pdf).
`notice/faire.sh` makes both.

| Windows | Linux |
| --- | --- |
| ![The window on Windows](pictures/windows.png) | ![The window on Linux](pictures/linux.png) |

| Folder | What it is |
| --- | --- |
| `ui/` | The page: `model.js` (what happens, as in `AppModel.swift`), `screens.js` (what is drawn), `words.js` (languages, sizes, days), `raven_rig.js` (the raven of the Mac app, part by part: a port of `RavenRig` in `WelcomeRaven.swift`, change both together), `raven.js` and `welcome.js` (what it does). No library, no build step. |
| `strings.json` | The few sentences that differ from the Mac app, in the seven languages. `tools/strings.py` writes `ui/strings.js` from it and from `app/Resources/Localizable.xcstrings`: run it after a change to either. |
| `src-tauri/` | The app: starts the engine, opens and chooses folders, takes the card out, keeps the computer awake during a copy, opens the report of a problem. |
| `tools/parts.py` | Puts the engine, a Python and ExifTool in the app. Pinned and checked. |
| `tools/dev.py` | The page in a browser, on a pretend computer whose drives are folders. |
| `tools/smoke.py` | An import and a simulated source removal followed by a restart and resume with the installed engine (see also `tools/resume_smoke.py`). |
| `tools/open.sh` | Opens the installed window on Linux and checks that the engine starts and stops with it. |

What only a system can say is in `engine/muninn/platform/windows.py` and `linux.py`.

## Build

On the system the app is for, with Rust, Node and Python 3.12 or later:

    python desktop/tools/parts.py
    cd desktop && npx @tauri-apps/cli@2 build

`.github/workflows/desktop.yml` does it on both, tests the engine, installs the app and
opens it.

## Windows preview

The x64 installer is in `src-tauri/target/release/bundle/nsis/`. It installs
for the current user. This build is unsigned and Windows may warn at launch.
Try it with expendable files and check both copies independently before
erasing a card. See [issue 3](https://github.com/commandantp/PTL-Muninn/issues/3)
about cards that share an identifier.

After setup, Settings has two opt-in controls. Card detection runs in the
background at sign-in until disabled or uninstalled. Update checks run daily
while the window is open. In preview builds the version button opens GitHub for manual installation.
Release builds with a configured updater key ask before installing a signed
Windows update. See [Windows release instructions](../docs/RELEASING.md#windows-x64).
Only stable releases with an x64 setup executable are offered.

The desktop raven uses the Mac flight outline. The welcome follows the Mac’s ten-second film. Reading, copy and
landing use the same wing geometry as the welcome. On a perch the raven reacts
to the pointer, hops on click and falls asleep when idle. Ejection sends it
back to the logo. Reduced motion disables these interactions. The choreography
differs from SwiftUI.

Run `python desktop/src-tauri/test_windows.py` for the helper tests and
`cargo test --release` in `desktop/src-tauri` for the native tests.
