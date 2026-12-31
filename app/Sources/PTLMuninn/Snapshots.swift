import AppKit
import ImageIO
import SwiftUI

/// Draws every screen with made-up answers into PNG files, to check the look without
/// a card or a drive: `PTLMuninn --snapshot <folder> [--language fr]`. `--film <folder>`
/// draws the moving pictures as GIF files. Nothing here talks to the engine.
@MainActor
enum Snapshots {
    static func render(into folder: String) {
        let out = prepare(folder)
        // The pictures show an app that can update itself, as the one people download.
        Updates.shared.available = true
        Updates.shared.automatic = true
        Updates.shared.canCheck = true
        Updates.shared.version = "0.1.0"
        // MUNINN_SNAPSHOT_ONLY="05-settings-own,43-": only the pictures whose names start so.
        let only = (ProcessInfo.processInfo.environment["MUNINN_SNAPSHOT_ONLY"] ?? "")
            .split(separator: ",").map(String.init)
        // MUNINN_SNAPSHOT_SIZE="560x640": every picture in a window of that size (the smallest
        // the app allows), instead of the usual one.
        let size = (ProcessInfo.processInfo.environment["MUNINN_SNAPSHOT_SIZE"] ?? "")
            .split(separator: "x").compactMap { Double($0) }
        let window = size.count == 2 ? CGSize(width: size[0], height: size[1]) : RootView.usual
        for (name, model) in samples() where only.isEmpty || only.contains(where: { name.hasPrefix($0) }) {
            // The welcome shows its raven in flight; every other screen its moment at 0.4.
            let still = model.screen == .welcome ? 0.14 : 0.4
            guard let rep = draw(RootView(model: model, still: still, fixed: window), size: window),
                  let data = rep.representation(using: .png, properties: [:]) else { continue }
            try? data.write(to: out.appendingPathComponent(name + ".png"))
            print(name)
            // A screen that scrolls is also drawn whole, in a window taller than the real one:
            // the settings are longer than the second step of a first setup.
            let tall = CGSize(width: RootView.usual.width, height: model.firstSetup ? 1560 : 2140)
            guard model.screen == .settings,
                  let whole = draw(RootView(model: model, still: still, fixed: tall), size: tall),
                  let all = whole.representation(using: .png, properties: [:]) else { continue }
            try? all.write(to: out.appendingPathComponent(name + "-whole.png"))
        }
    }

    /// The moving pictures, drawn at the speed of the window: the welcome, the card and the
    /// working drive being read, and a copy from the card.
    static func film(into folder: String) {
        let out = prepare(folder)
        /// Seconds into a film, for the wings of a raven in flight.
        func seconds(_ i: Int) -> Double { Double(i) / Double(fps) }
        // MUNINN_FILM_ONLY="welcome": only the films whose names start so.
        let only = (ProcessInfo.processInfo.environment["MUNINN_FILM_ONLY"] ?? "")
            .split(separator: ",").map(String.init)
        func wanted(_ name: String) -> Bool { only.isEmpty || only.contains { name.hasPrefix($0) } }

        // The welcome: the whole film once, ten seconds, from the rune in the card back to
        // it. Beside it, the moment the raven looks at you (3.5 seconds in), still.
        if wanted("welcome") {
            // MUNINN_FILM_AT="2.9,3.5": only the welcome's picture at these seconds, alone and
            // larger (MUNINN_FILM_CLOSE pixels a point, 4 if not given), as welcome-at-2.90.png.
            if let at = ProcessInfo.processInfo.environment["MUNINN_FILM_AT"] {
                let times = at.split(separator: ",").compactMap { Double($0) }
                let scale = ProcessInfo.processInfo.environment["MUNINN_FILM_CLOSE"].flatMap(Double.init) ?? 4
                for time in times {
                    closeUp(time, scale: scale, to: out.appendingPathComponent(String(format: "welcome-at-%.2f.png", time)))
                }
                print("welcome-at-*.png")
                return
            }
            let welcome = model(.welcome)
            let frames = Int(WelcomeFilm.length) * welcomeFps
            gif(out.appendingPathComponent("welcome.gif"), frames, fps: welcomeFps) { i in
                RootView(model: welcome, still: Double(i) / Double(frames), fixed: RootView.usual)
            }
            if let rep = draw(RootView(model: welcome, still: 0.35, fixed: RootView.usual)),
               let data = rep.representation(using: .png, properties: [:]) {
                try? data.write(to: out.appendingPathComponent("welcome-glance.png"))
                print("welcome-glance.png")
            }
            // MUNINN_FILM_CLOSE=<scale>: the welcome's picture alone, `scale` pixels a point,
            // each frame a PNG in welcome-close/, for a closer look at the raven.
            if let scale = ProcessInfo.processInfo.environment["MUNINN_FILM_CLOSE"].flatMap(Double.init) {
                closeUp(into: out.appendingPathComponent("welcome-close"), frames, scale: scale)
            }
        }
        // A copy as it looks in the window, sixty pictures a second: the engine's words come
        // every 80 ms or so, unevenly on a slow stretch, with three waits (`EngineFeed.film`),
        // and the bar follows them as the window's does (`BarFlight`). Forward flight, the
        // loop half way, the slow stretch, the end, then the raven's way to the done screen.
        if wanted("smooth") {
            let feed = EngineFeed.film
            let flight = BarFlight()
            let copying = model(.running) { $0.runIsOfPlan = true }
            let done = samples().first { $0.0 == "17-done" }!.1
            let pace = 60
            let copied = Int((feed.length + 0.3) * Double(pace))
            let landing = Int((1.0 + 1.15 + 1.2) * Double(pace))
            var from = CGPoint(x: 640, y: 470)
            var notes = "seconds,said,shown\n"
            mp4(out.appendingPathComponent("copying-60fps.mp4"), copied + landing, fps: pace) { i in
                guard i < copied else {
                    if i == copied { from = RavenSpot.lastSeen ?? from }
                    return RootView(model: done, fixed: RootView.usual,
                                    landingAt: (Double(i - copied) / Double(pace), from))
                }
                let time = Double(i) / Double(pace)
                if let word = feed.word(at: time) {
                    copying.progress = feed.progress(word)
                    notes += String(format: "%.4f,%.6f,", time, word.bytesDone / feed.bytesTotal)
                }
                let root = RootView(model: copying, still: time, fixed: RootView.usual, filmFlight: flight)
                return root
            } after: { i in
                if i < copied { notes += String(format: "%.6f\n", flight.shown) }
            }
            // What the engine said and what the bar showed, picture by picture.
            try? notes.write(to: out.appendingPathComponent("copying-60fps.csv"), atomically: true, encoding: .utf8)
            // The first twelve seconds again with the bar drawn as the engine's words come, as
            // it was before: to compare.
            let raw = model(.running) { $0.runIsOfPlan = true }
            mp4(out.appendingPathComponent("copying-60fps-as-before.mp4"), 12 * pace, fps: pace) { i in
                let time = Double(i) / Double(pace)
                if let word = feed.word(at: time) { raw.progress = feed.progress(word) }
                return RootView(model: raw, still: time, fixed: RootView.usual)
            }
        }
        // The raven's moments, each as the window shows it, sixty pictures a second
        // (`RavenFilms`): MUNINN_FILM_ONLY="raven" for all of them, "raven04" for one.
        ravenFilms(into: out, wanted: wanted)
        guard wanted("reading") || wanted("copying") || wanted("landing") || wanted("comparing") else { return }

        // The card being read: two turns of the raven round it (3.4 seconds each).
        let reading = model(.reading) { $0.readTotal = 1216 }
        gif(out.appendingPathComponent("reading.gif"), 136) { i in
            reading.readDone = 60 + i * 8
            return RootView(model: reading, still: Double(i) / 68, fixed: RootView.usual)
        }

        // The working drive being read: the month folders one after the other.
        let months = ["2026-03-00-Polynesia", "2026-04-00-Japan", "2026-04-00-Polynesia",
                      "2026-05-00-Polynesia", "2026-06-00-Polynesia", "2026-07-00-Polynesia",
                      "2026-08-00-Chicago", "2026-09-00-Polynesia"]
        let learning = model(.reading) { $0.learning = true; $0.readTotal = 1000 }
        gif(out.appendingPathComponent("reading-drive.gif"), 136) { i in
            let done = 2 + Double(i) / 136 * Double(months.count)     // of 12 folders
            learning.readDone = Int(done / 12 * 1000)
            learning.learningFolder = months[min(Int(done) - 2, months.count - 1)]
            return RootView(model: learning, still: Double(i) / 68, fixed: RootView.usual)
        }

        // A copy from the card, from start to end, then a short rest on the full bar. Each
        // file goes through the three steps at a pace the eye can follow, every step lit for
        // half a second or more: drawn file by file, they flashed by.
        let copying = model(.running) { $0.runIsOfPlan = true }
        let total = 11_001_827_488.0
        let run = 144
        gif(out.appendingPathComponent("copying.gif"), run + 24) { i in
            let k = min(i, run - 1)
            let done = Double(k) / Double(run - 1)
            let cycle = k % 48
            let phase = i >= run - 1 ? "name" : cycle < 22 ? "copy" : cycle < 36 ? "check" : "name"
            // The loop starts as the copy passes the middle and takes 1.8 seconds.
            let turn = min(max(Double(k - run / 2) / (BarFlight.loopTime * Double(fps)), 0), 1)
            copying.progress = JSONValue.parse("""
                {"phase": "\(phase)", "file": "DCIM/100PHOTO/IMG_\(8650 + (k / 48) * 151).DNG",
                 "files_done": \(Int(done * 517)), "files_total": 517,
                 "bytes_done": \(Int(done * total)), "bytes_total": \(Int(total))}
                """)
            return RootView(model: copying, still: seconds(i), stillLoop: turn, fixed: RootView.usual)
        }

        // Files the working drive had are compared with the card: the raven crosses the bar.
        if wanted("comparing") {
            let comparing = samples().first { $0.0 == "22-card-comparing" }!.1
            gif(out.appendingPathComponent("comparing.gif"), 80) { i in
                comparing.progress = JSONValue.parse("""
                    {"phase": "verify", "done": \(52 + i), "total": 146,
                     "file": "DCIM/100PHOTO/IMG_\(4211 + i).DNG"}
                    """)
                return RootView(model: comparing, still: seconds(i), fixed: RootView.usual)
            }
        }

        // The end of a copy, then the raven flying from the bar to the done screen's card and
        // landing on it: with the copy of the card still to make (calm), once it is safe (a
        // circle first), and while files wait to be compared (restrained).
        if wanted("landing") || wanted("copying") {
            let ending = model(.running) { $0.runIsOfPlan = true }
            func end(_ i: Int) -> RootView {
                let done = min(0.9 + Double(i) / 18 * 0.1, 1)
                ending.progress = JSONValue.parse("""
                    {"phase": "copy", "file": "DCIM/100PHOTO/IMG_912\(i % 10).DNG",
                     "files_done": \(Int(done * 517)), "files_total": 517,
                     "bytes_done": \(Int(done * total)), "bytes_total": \(Int(total))}
                    """)
                return RootView(model: ending, still: 40 + seconds(i), fixed: RootView.usual)
            }
            // Where the bar's raven is at the end: the landing starts there.
            _ = draw(end(20))
            let from = RavenSpot.lastSeen ?? CGPoint(x: 640, y: 470)
            let outcomes: [(String, String)] = [("copying-to-done", "17-done"),
                                                ("landing-safe", "18-done-safe"),
                                                ("landing-to-compare", "17-done-to-compare")]
            for (film, sample) in outcomes where wanted(film) || wanted("landing") || film == "copying-to-done" {
                let done = samples().first { $0.0 == sample }!.1
                let flight = Double(done.doneOutcome.celebrates ? 1.3 : 1.0) + 1.15
                let after = Int((flight + 0.9) * Double(fps))
                gif(out.appendingPathComponent(film + ".gif"), 20 + after) { i in
                    if i < 20 { return end(i) }
                    return RootView(model: done, fixed: RootView.usual, landingAt: (seconds(i - 20), from))
                }
            }
            // The landing and the head turn, close: the card and the raven alone, larger.
            for (film, outcome) in [("landing-close", DoneOutcome.backupPending),
                                    ("landing-close-safe", DoneOutcome.verified)] {
                closeFilm(out.appendingPathComponent(film + ".gif"), frames: 64) { i in
                    LandingScene(time: 0.55 + seconds(i) * 0.75, outcome: outcome)
                }
            }
        }

    }

    // ---- drawing -----------------------------------------------------------------------

    static func prepare(_ folder: String) -> URL {
        _ = NSApplication.shared
        NSApp.appearance = NSAppearance(named: .darkAqua)
        let out = URL(fileURLWithPath: folder)
        try? FileManager.default.createDirectory(at: out, withIntermediateDirectories: true)
        return out
    }

    static func draw(_ root: RootView, wait: TimeInterval = 0.2,
                             size: CGSize = RootView.usual) -> NSBitmapImageRep? {
        let view = NSHostingView(rootView: root)
        view.frame = NSRect(origin: .zero, size: size)
        let window = NSWindow(contentRect: view.frame, styleMask: [.borderless],
                              backing: .buffered, defer: false)
        window.isReleasedWhenClosed = false
        window.appearance = NSAppearance(named: .darkAqua)
        window.contentView = view
        view.layoutSubtreeIfNeeded()
        RunLoop.main.run(until: Date().addingTimeInterval(wait))
        // The window goes once drawn: left open, it would draw itself again each time the
        // model it shows changes, for every picture of a film.
        defer {
            window.contentView = nil
            window.orderOut(nil)
        }
        guard let rep = view.bitmapImageRepForCachingDisplay(in: view.bounds) else { return nil }
        view.cacheDisplay(in: view.bounds, to: rep)
        return rep
    }

    /// The films run at the speed of the window, 50 ms a picture. MUNINN_FILM_FPS draws
    /// the welcome at another pace, for a closer look.
    static let fps = 20
    private static let welcomeFps = Int(ProcessInfo.processInfo.environment["MUNINN_FILM_FPS"] ?? "") ?? fps

    /// A small scene drawn larger (3 pixels a point), as a GIF at the films' pace: for a
    /// closer look at the raven. Drawn at three quarters of its speed.
    private static func closeFilm<V: View>(_ url: URL, frames: Int, _ frame: (Int) -> V) {
        guard let ffmpeg else { return }
        let dir = FileManager.default.temporaryDirectory
            .appendingPathComponent("muninn-close-" + UUID().uuidString)
        try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: dir) }
        for i in 0..<frames {
            let renderer = ImageRenderer(content: frame(i))
            renderer.scale = 3
            guard let image = renderer.cgImage,
                  let data = NSBitmapImageRep(cgImage: image).representation(using: .png, properties: [:])
            else { continue }
            try? data.write(to: dir.appendingPathComponent(String(format: "%04d.png", i)))
        }
        let task = Process()
        task.executableURL = URL(fileURLWithPath: ffmpeg)
        task.arguments = ["-v", "error", "-y", "-framerate", String(fps),
                          "-i", dir.appendingPathComponent("%04d.png").path,
                          "-vf", "split[a][b];[a]palettegen=stats_mode=diff[p];"
                              + "[b][p]paletteuse=dither=bayer:bayer_scale=5:diff_mode=rectangle",
                          "-loop", "0", url.path]
        guard (try? task.run()) != nil else { return }
        task.waitUntilExit()
        if task.terminationStatus == 0 { print(url.lastPathComponent) }
    }

    /// The welcome's picture alone, larger, with room above it for the arc.
    private static func closeUp(into folder: URL, _ frames: Int, scale: Double) {
        try? FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        for i in 0..<frames {
            closeUp(WelcomeFilm.length * Double(i) / Double(frames), scale: scale,
                    to: folder.appendingPathComponent(String(format: "%04d.png", i)))
        }
        print("welcome-close/")
    }

    private static func closeUp(_ time: Double, scale: Double, to url: URL) {
        let renderer = ImageRenderer(content: WelcomeScene(time: time)
            .frame(width: 420, height: 128)
            .padding(EdgeInsets(top: 56, leading: 12, bottom: 8, trailing: 12))
            .background(Theme.background))
        renderer.scale = scale
        guard let image = renderer.cgImage,
              let data = NSBitmapImageRep(cgImage: image).representation(using: .png, properties: [:])
        else { return }
        try? data.write(to: url)
    }

    static let ffmpeg = ["/opt/homebrew/bin/ffmpeg", "/usr/local/bin/ffmpeg"]
        .first { FileManager.default.isExecutableFile(atPath: $0) }

    /// Draws `frames` pictures and puts them together. With ffmpeg the colours are chosen once
    /// for the whole film, so flat areas keep their colour from one frame to the next;
    /// without it, ImageIO writes the GIF.
    private static func gif(_ url: URL, _ frames: Int, fps pace: Int? = nil, _ frame: (Int) -> RootView) {
        let fps = pace ?? Self.fps
        guard let ffmpeg else { return plainGif(url, frames, frame) }
        let dir = FileManager.default.temporaryDirectory
            .appendingPathComponent("muninn-film-" + UUID().uuidString)
        try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: dir) }
        for i in 0..<frames {
            guard let rep = draw(frame(i), wait: 0.05),
                  let data = rep.representation(using: .png, properties: [:]) else { continue }
            try? data.write(to: dir.appendingPathComponent(String(format: "%04d.png", i)))
        }
        // MUNINN_FILM_FRAMES=<folder>: the pictures of each film are kept there too.
        if let keep = ProcessInfo.processInfo.environment["MUNINN_FILM_FRAMES"] {
            let to = URL(fileURLWithPath: keep).appendingPathComponent(url.deletingPathExtension().lastPathComponent)
            try? FileManager.default.createDirectory(at: to.deletingLastPathComponent(), withIntermediateDirectories: true)
            try? FileManager.default.removeItem(at: to)
            try? FileManager.default.copyItem(at: dir, to: to)
        }
        let task = Process()
        task.executableURL = URL(fileURLWithPath: ffmpeg)
        task.arguments = ["-v", "error", "-y", "-framerate", String(fps),
                          "-i", dir.appendingPathComponent("%04d.png").path,
                          "-vf", "scale=720:-1:flags=lanczos,split[a][b];[a]palettegen=stats_mode=diff[p];"
                              + "[b][p]paletteuse=dither=bayer:bayer_scale=5:diff_mode=rectangle",
                          "-loop", "0", url.path]
        guard (try? task.run()) != nil else { return plainGif(url, frames, frame) }
        task.waitUntilExit()
        if task.terminationStatus == 0 { print(url.lastPathComponent) }
    }

    /// Draws `frames` pictures and puts them together as a film of `fps` pictures a second,
    /// each as large as the window draws it. `after` is told once each picture is drawn.
    static func mp4(_ url: URL, _ frames: Int, fps: Int, size: CGSize = RootView.usual, _ frame: (Int) -> RootView,
                            after: (Int) -> Void = { _ in }) {
        guard let ffmpeg else { return print("no ffmpeg: \(url.lastPathComponent) not made") }
        let dir = FileManager.default.temporaryDirectory
            .appendingPathComponent("muninn-film-" + UUID().uuidString)
        try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: dir) }
        for i in 0..<frames {
            if let rep = draw(frame(i), wait: 0.03, size: size),
               let data = rep.representation(using: .png, properties: [:]) {
                try? data.write(to: dir.appendingPathComponent(String(format: "%05d.png", i)))
            }
            after(i)
        }
        if let keep = ProcessInfo.processInfo.environment["MUNINN_FILM_FRAMES"] {
            let to = URL(fileURLWithPath: keep).appendingPathComponent(url.deletingPathExtension().lastPathComponent)
            try? FileManager.default.createDirectory(at: to.deletingLastPathComponent(), withIntermediateDirectories: true)
            try? FileManager.default.removeItem(at: to)
            try? FileManager.default.copyItem(at: dir, to: to)
        }
        let task = Process()
        task.executableURL = URL(fileURLWithPath: ffmpeg)
        task.arguments = ["-v", "error", "-y", "-framerate", String(fps),
                          "-i", dir.appendingPathComponent("%05d.png").path,
                          "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2",
                          "-c:v", "libx264", "-preset", "slow", "-crf", "15", "-pix_fmt", "yuv420p",
                          "-r", String(fps), "-movflags", "+faststart", url.path]
        guard (try? task.run()) != nil else { return }
        task.waitUntilExit()
        if task.terminationStatus == 0 { print(url.lastPathComponent) }
    }

    private static func plainGif(_ url: URL, _ frames: Int, _ frame: (Int) -> RootView) {
        guard let file = CGImageDestinationCreateWithURL(url as CFURL, "com.compuserve.gif" as CFString,
                                                         frames, nil) else { return }
        CGImageDestinationSetProperties(file, [kCGImagePropertyGIFDictionary:
            [kCGImagePropertyGIFLoopCount: 0]] as CFDictionary)
        for i in 0..<frames {
            guard let image = draw(frame(i), wait: 0.05)?.cgImage,
                  let small = shrink(image, width: 720, height: 820) else { continue }
            CGImageDestinationAddImage(file, small, [kCGImagePropertyGIFDictionary:
                [kCGImagePropertyGIFDelayTime: 1.0 / Double(fps)]] as CFDictionary)
        }
        if CGImageDestinationFinalize(file) { print(url.lastPathComponent) }
    }

    private static func shrink(_ image: CGImage, width: Int, height: Int) -> CGImage? {
        guard let context = CGContext(data: nil, width: width, height: height, bitsPerComponent: 8,
                                      bytesPerRow: 0, space: CGColorSpace(name: CGColorSpace.sRGB)!,
                                      bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)
        else { return nil }
        context.interpolationQuality = .high
        context.draw(image, in: CGRect(x: 0, y: 0, width: width, height: height))
        return context.makeImage()
    }

    // ---- made-up answers ---------------------------------------------------------------

    // What is free on each drive, as the engine says it when the drives are read: an away
    // drive says nothing (0).
    private static let drives = JSONValue.parse("""
        [{"role": "working", "name": "GEKO 1-1", "connected": true, "free": 1240000000000},
         {"role": "backup", "name": "DRAGON 2-1", "connected": false, "free": 0,
          "problem": "DRAGON 2-1 is not connected", "problem_code": "volume_not_found"}]
        """).array

    private static let bothDrives = both(backupFree: 812_000_000_000)

    private static func both(backupFree: Double) -> [JSONValue] {
        JSONValue.parse("""
            [{"role": "working", "name": "GEKO 1-1", "connected": true, "free": 1240000000000},
             {"role": "backup", "name": "DRAGON 2-1", "connected": true, "free": \(Int(backupFree))}]
            """).array
    }

    /// The two drives of the settings, the working drive connected or not, the backup not.
    private static func awayDrives(working: Bool) -> [JSONValue] {
        JSONValue.parse("""
            [{"role": "working", "name": "GEKO 1-1", "connected": \(working), "free": \(working ? 1240000000000 : 0)},
             {"role": "backup", "name": "DRAGON 2-1", "connected": false, "free": 0}]
            """).array
    }

    private static let workingOnly = JSONValue.parse("""
        [{"role": "working", "name": "GEKO 1-1", "connected": true, "free": 1240000000000}]
        """).array

    private static let volumes = JSONValue.parse("""
        [{"name": "GEKO 1-1", "uuid": "534D35B3"}, {"name": "DRAGON 2-1", "uuid": "9C1"},
         {"name": "LIBRARY LIZARD 1", "uuid": "77"}]
        """).array

    /// A clean import that ended well: the photos in the inbox, the video in its month.
    /// `copy` is what the engine says about copying the card to the backup drive after.
    private static func imported(copy: String = "null") -> JSONValue {
        JSONValue.parse("""
            {"id": 3, "kind": "clean_import", "to": "working", "state": "completed", "files": 517,
             "done": 517, "failed": 0, "left": 0, "card_copy": \(copy),
             "folders": [{"root": "/Volumes/GEKO 1-1", "path": "Photos Inbox/To Cull",
                          "photos": 486, "videos": 0, "files": 516},
                         {"root": "/Volumes/GEKO 1-1", "path": "Videos Inbox/To Organize",
                          "photos": 0, "videos": 1, "files": 1}]}
            """)
    }

    /// What the engine says after a run onto the working drive, with a backup drive set.
    private static func cardCopy(_ wanted: String = "ask", here: Bool = true) -> String {
        "{\"wanted\": \"\(wanted)\", \"name\": \"DRAGON 2-1\", \"connected\": \(here), "
            + "\"problem_code\": \"\(here ? "" : "volume_not_found")\"}"
    }

    /// The card copied as it is to the backup drive: one folder, every file of the card.
    private static let cardCopied = JSONValue.parse("""
        {"id": 4, "kind": "field_backup", "to": "backup", "state": "completed", "files": 1216,
         "done": 1216, "failed": 0, "left": 0, "card_copy": null,
         "folders": [{"root": "/Volumes/DRAGON 2-1", "path": "Card Backups/2026-12-04 Camera card",
                      "photos": 1037, "videos": 1, "files": 1216}]}
        """)

    /// The files of the import copied to the backup drive, in the same folders (decision 49).
    private static let importCopied = JSONValue.parse("""
        {"id": 4, "kind": "field_backup", "to": "backup", "layout": "import", "state": "completed",
         "files": 517, "done": 517, "failed": 0, "left": 0, "card_copy": null,
         "folders": [{"root": "/Volumes/DRAGON 2-1", "path": "Photos Inbox/To Cull",
                      "photos": 486, "videos": 0, "files": 516},
                     {"root": "/Volumes/DRAGON 2-1", "path": "Videos Inbox/To Organize",
                      "photos": 0, "videos": 1, "files": 1}]}
        """)

    /// The sample settings with the backup drive getting the files of each import, in the
    /// same folders as on the working drive (decision 49).
    private static var importCopySettings: JSONValue {
        var all = settings.any as? [String: Any] ?? [:]
        var imports = all["import"] as? [String: Any] ?? [:]
        imports["backup_layout"] = "import"
        all["import"] = imports
        return JSONValue(all)
    }

    /// The room on the two drives, as the engine counts it when the card is read.
    /// With no free room given, the backup drive is away, as in `drives`.
    private static func room(backupFree: Double = 0, backupFits: Bool = true) -> JSONValue {
        let backup = backupFree > 0
            ? #"{"role": "backup", "name": "DRAGON 2-1", "connected": true, "free": \#(Int(backupFree)), "ways": {"card_copy": {"needed": 33507695816, "fits": \#(backupFits)}}}"#
            : #"{"role": "backup", "name": "DRAGON 2-1", "connected": false, "free": 0, "ways": {}}"#
        return JSONValue.parse("""
            {"drives": [
              {"role": "working", "name": "GEKO 1-1", "connected": true, "free": 1240000000000,
               "ways": {"clean_import": {"needed": 11001827488, "fits": true},
                        "field_backup": {"needed": 33507695816, "fits": true}}},
              \(backup)]}
            """)
    }

    private static let scan = JSONValue.parse("""
        {"scan_id": "scan-1", "label": "Camera card", "files": 1216, "photos": 1037, "videos": 1,
         "bytes": 33507695816, "from": "2025-11-27", "to": "2026-12-04",
         "source": {"root": "/Volumes/Untitled"}}
        """)

    private static func plan(_ needs: String, summary: String = """
        {"photos_new": 486, "videos_new": 1, "photo_shots_with_marks": 5, "already_imported": 146,
         "old_left_out": 405, "blocked": 1, "files_to_copy": 516, "bytes_to_copy": 11001827488, "sidecars": 30,
         "by_kind": {"photo": {"new": 486, "with_marks": 5, "already_imported": 146, "old_left_out": 405,
                                "seen_not_kept": 0, "lost_track": 0, "changed": 0, "unreadable": 0},
                      "video": {"new": 1, "with_marks": 0, "already_imported": 0, "old_left_out": 0,
                                "seen_not_kept": 0, "lost_track": 0, "changed": 0, "unreadable": 0}},
         "photos_on_card": 1037, "videos_on_card": 1, "files_coming": 517, "files_coming_with_old": 926,
         "coming": {"photos": 486, "videos": 1, "sidecars": 30, "files": 517},
         "coming_with_old": {"photos": 891, "videos": 1, "sidecars": 34, "files": 926},
         "from": "2025-12-18", "to": "2026-12-04"}
        """) -> JSONValue {
        JSONValue.parse("""
            {"plan_id": "plan-1", "ready": false, "dest_root": "/Volumes/GEKO 1-1",
             "dest_volume": {"name": "GEKO 1-1"}, "needs": \(needs), "summary": \(summary)}
            """)
    }

    /// What each drive holds of a card with `of` files to keep: the working drive has
    /// them all unless `working` says less, and the backup drive, when one is chosen,
    /// is given as connected and files.
    private static func places(of: Int, backup: (Bool, Int)? = (false, 0), working: Int? = nil) -> String {
        var rows = ["{\"role\": \"working\", \"name\": \"GEKO 1-1\", \"connected\": true, "
                    + "\"files\": \(working ?? of), \"of\": \(of)}"]
        if let (here, files) = backup {
            rows.append("{\"role\": \"backup\", \"name\": \"DRAGON 2-1\", \"connected\": \(here), "
                        + "\"files\": \(files), \"of\": \(of)}")
        }
        return "[" + rows.joined(separator: ", ") + "]"
    }

    private static func safe(_ copies: Int, _ why: String, notKept: Int = 0,
                             places: String = "[]") -> JSONValue {
        // The counts the screens read, taken from the reasons.
        let reasons = JSONValue.parse(why).array
        func count(_ code: String) -> Int { reasons.first { $0["code"].string == code }?["count"].int ?? 0 }
        let away = count("backup_away")
        return JSONValue.parse("""
            {"safe": \(copies == 2), "copies": \(copies), "why": \(why),
             "counts": {"not_kept": \(notKept), "no_second_copy": \(count("no_second_copy") + away),
                        "backup_away": \(away), "quick_look": \(count("quick_look"))},
             "places": \(places),
             "reasons": \(why.replacingOccurrences(of: "\"code\"", with: "\"said\""))}
            """)
    }

    private static let layout = """
        {"day": "2026-12-04", "day_folder": "2026-12-04",
         "photo": "Photos Inbox/To Cull/20261204-IMG_0001.DNG",
         "pick": "Photos Inbox/To Import/20261204-IMG_0002.DNG",
         "video": "Videos Inbox/To Organize/2026-12-04/CAM-B200/20261204-CLIP0001.MP4",
         "action_video": "Videos Inbox/To Organize/2026-12-04/ACTION-1/20261204-ACTN0001.MP4",
         "card_backup": "Card Backups/2026-12-04 Camera card",
         "project_folders": true, "project_folder": "2026-12-00-Lisbon",
         "project_subfolders": ["2026-12-00-Lisbon/Photos/RAW", "2026-12-00-Lisbon/Videos"]}
        """

    private static let settings = JSONValue.parse("""
        {"working_drive": {"name": "GEKO 1-1", "uuid": "534D35B3"},
         "backup_drive": {"name": "DRAGON 2-1", "uuid": "9C1"},
         "import": {"backup_card": "ask", "old_photos": "ask"},
         "picks": {"stars_min": 1, "color_labels": true, "lightroom_flag": true,
                   "protected_in_camera": true},
         "folders": {"inbox": "Photos Inbox", "to_cull": "To Cull", "to_import": "To Import",
                     "videos_inbox": "Videos Inbox", "to_organize": "To Organize",
                     "day_folder": "{yyyy}-{mm}-{dd}",
                     "project_folders": true, "month_folder": "{yyyy}-{mm}-00-{project}",
                     "lightroom": "Photos/RAW", "project_videos": "Videos",
                     "card_backups": "Card Backups",
                     "card_backup_folder": "{yyyy}-{mm}-{dd} {card_name}"},
         "names": {"rename_photos": true, "photo": "{yyyymmdd}-{current_filename}",
                   "rename_videos": true, "video": "{yyyymmdd}-{current_filename}",
                   "keep_clip_xml": false},
         "video_cameras": {"mode": "per_camera"}}
        """)

    static func model(_ screen: AppModel.Screen, _ fill: (AppModel) -> Void = { _ in }) -> AppModel {
        let m = AppModel()
        m.remember = false
        m.drives = drives
        m.scan = scan
        m.plan = plan("[]")
        m.room = room()
        m.settings = settings
        m.dataDir = "/Users/you/Library/Application Support/PTL Muninn"
        fill(m)
        m.screen = screen
        return m
    }

    static func samples() -> [(String, AppModel)] {
        [
            ("00-starting", model(.starting)),
            // Opened from the disk image: the question before anything else (decision 48).
            ("00-move-from-disk-image", model(.move) {
                $0.moveDisk = "/Volumes/PTL Muninn"
                $0.moveFolder = "PTL Muninn"
            }),
            // Opened from Downloads, with an older version in Applications.
            ("00-move-from-downloads", model(.move) {
                $0.moveFolder = "Downloads"
                $0.moveReplaces = true
            }),
            ("00-move-failed", model(.move) {
                $0.moveDisk = "/Volumes/PTL Muninn"
                $0.moveFolder = "PTL Muninn"
                $0.moveProblem = t("move.failed.open")
            }),
            ("01-welcome", model(.welcome)),
            // The welcome seen again from the gear: it can be left the way it was reached.
            ("01-welcome-again", model(.welcome) { $0.tour = true }),
            // A first setup, screen 1: the drives. Nothing is chosen yet.
            ("02-setup-drives", model(.settings) {
                $0.firstSetup = true
                $0.setupStep = 1
                $0.volumes = volumes
                var draft = SettingsDraft(settings)
                draft.working = DriveChoice()
                draft.backup = DriveChoice()
                $0.draft = draft
                $0.shown = JSONValue.parse("""
                    {"layout": \(layout), "drives": [{"role": "working", "name": "", "connected": false}],
                     "issues": [{"field": "working_drive", "code": "missing", "message": "no working drive is set"}]}
                    """)
            }),
            // The same screen once the drives are chosen: Continue can be clicked.
            ("03-setup-drives-chosen", model(.settings) {
                $0.firstSetup = true
                $0.setupStep = 1
                $0.volumes = volumes
                $0.draft = SettingsDraft(settings)
                $0.shown = JSONValue.parse("""
                    {"layout": \(layout), "issues": [],
                     "drives": [{"role": "working", "name": "GEKO 1-1", "connected": true},
                                {"role": "backup", "name": "DRAGON 2-1", "connected": true}]}
                    """)
            }),
            // The same screen when the folder chosen in Documents is one macOS does not let
            // Muninn open (decision 59): named, with where to allow it, one click away.
            ("03-setup-folder-refused", model(.settings) {
                $0.firstSetup = true
                $0.setupStep = 1
                $0.volumes = volumes
                var draft = SettingsDraft(settings)
                draft.working = DriveChoice(path: "/Users/you/Documents/Photos")
                draft.backup = DriveChoice()
                $0.draft = draft
                $0.shown = JSONValue.parse("""
                    {"layout": \(layout), "issues": [],
                     "drives": [{"role": "working", "name": "/Users/you/Documents/Photos", "connected": false,
                                 "problem": "macOS did not let Muninn open /Users/you/Documents/Photos (Operation not permitted); step: open the working drive",
                                 "problem_code": "not_permitted", "problem_path": "/Users/you/Documents/Photos"}]}
                    """)
            }),
            // A first setup, screen 2: the files and folders.
            ("04-setup-structure", model(.settings) {
                $0.firstSetup = true
                $0.setupStep = 2
                $0.volumes = volumes
                $0.draft = SettingsDraft(settings)
                $0.shown = JSONValue.parse("""
                    {"layout": \(layout), "issues": [],
                     "drives": [{"role": "working", "name": "GEKO 1-1", "connected": true},
                                {"role": "backup", "name": "DRAGON 2-1", "connected": false}]}
                    """)
            }),
            // A first setup from a settings file that brings a template: its words of
            // their own and its folders are there to see before the drives are saved.
            ("04-setup-structure-own-words", model(.settings) {
                $0.firstSetup = true
                $0.setupStep = 2
                $0.volumes = volumes
                var draft = SettingsDraft(settings)
                draft.monthFolder = "{YY}{MM}{DD}_{PROJECT}_{CLIENT}_{SITE}"
                draft.projectExtra = ["EXPORTS", "PROJECT FILES/EDIT"]
                draft.projectWords = [ProjectWord(name: "client", example: "Client"),
                                      ProjectWord(name: "site", example: "")]
                $0.draft = draft
                let named = layout
                    .replacingOccurrences(of: #""project_subfolders""#,
                                          with: #""project_extra": ["2026-12-00-Lisbon/EXPORTS", "2026-12-00-Lisbon/PROJECT FILES/EDIT"], "project_subfolders""#)
                    .replacingOccurrences(of: "2026-12-00-Lisbon", with: "261211_Lisbon_Client_SITE")
                $0.shown = JSONValue.parse("""
                    {"layout": \(named), "issues": [],
                     "drives": [{"role": "working", "name": "GEKO 1-1", "connected": true},
                                {"role": "backup", "name": "DRAGON 2-1", "connected": false}]}
                    """)
            }),
            // As the gear opens them: the file names and the folders folded away.
            ("05-settings-folded", model(.settings) {
                $0.folded = ["names", "folders", "takes"]
                $0.volumes = volumes
                $0.draft = SettingsDraft(settings)
                $0.shown = JSONValue.parse("""
                    {"layout": \(layout), "issues": [],
                     "drives": [{"role": "working", "name": "GEKO 1-1", "connected": true},
                                {"role": "backup", "name": "DRAGON 2-1", "connected": false}]}
                    """)
            }),
            // The backup drive gets the files of each import, in the same folders: what that
            // means.
            ("05-settings-backup-same-folders", model(.settings) {
                $0.folded = ["names", "folders", "takes"]
                $0.volumes = volumes
                $0.draft = SettingsDraft(importCopySettings)
                $0.shown = JSONValue.parse("""
                    {"layout": \(layout), "issues": [],
                     "drives": [{"role": "working", "name": "GEKO 1-1", "connected": true},
                                {"role": "backup", "name": "DRAGON 2-1", "connected": false}]}
                    """)
            }),
            // Muninn opens when a card goes in (More): on, and turned off since in System Settings.
            ("05-settings-card-opens", model(.settings) {
                $0.folded = ["names", "folders", "takes"]
                $0.volumes = volumes
                $0.draft = SettingsDraft(settings)
                $0.opensOnCard = true
                $0.shown = JSONValue.parse("""
                    {"layout": \(layout), "issues": [],
                     "drives": [{"role": "working", "name": "GEKO 1-1", "connected": true},
                                {"role": "backup", "name": "DRAGON 2-1", "connected": false}]}
                    """)
            }),
            ("05-settings-card-opens-waits", model(.settings) {
                $0.folded = ["names", "folders", "takes"]
                $0.volumes = volumes
                $0.draft = SettingsDraft(settings)
                $0.opensOnCard = true
                $0.opensOnCardWaits = true
                $0.shown = JSONValue.parse("""
                    {"layout": \(layout), "issues": [],
                     "drives": [{"role": "working", "name": "GEKO 1-1", "connected": true},
                                {"role": "backup", "name": "DRAGON 2-1", "connected": false}]}
                    """)
            }),
            // The folders alone: the words between braces are explained inside the box.
            ("05-settings-folders", model(.settings) {
                $0.folded = ["names", "takes"]
                $0.volumes = volumes
                $0.draft = SettingsDraft(settings)
                $0.shown = JSONValue.parse("""
                    {"layout": \(layout), "issues": [],
                     "drives": [{"role": "working", "name": "GEKO 1-1", "connected": true},
                                {"role": "backup", "name": "DRAGON 2-1", "connected": false}]}
                    """)
            }),
            // A project folder inside the folder of its year, and words in its two folders.
            ("05-settings-project-inside-a-folder", model(.settings) {
                $0.folded = ["names", "takes"]
                $0.volumes = volumes
                var draft = SettingsDraft(settings)
                draft.monthFolder = "{yyyy}/{yy}{mm}{dd}-{project}"
                draft.lightroom = "Photos/{project} RAW"
                $0.draft = draft
                let inside = layout
                    .replacingOccurrences(of: "2026-12-00-Lisbon/Photos/RAW", with: "2026/261204-Lisbon/Photos/Lisbon RAW")
                    .replacingOccurrences(of: "2026-12-00-Lisbon", with: "2026/261204-Lisbon")
                $0.shown = JSONValue.parse("""
                    {"layout": \(inside), "issues": [],
                     "drives": [{"role": "working", "name": "GEKO 1-1", "connected": true},
                                {"role": "backup", "name": "DRAGON 2-1", "connected": false}]}
                    """)
            }),
            // More folders in every new project folder: three were added, one with a word.
            ("05-settings-more-folders", model(.settings) {
                $0.folded = ["names", "takes"]
                $0.volumes = volumes
                var draft = SettingsDraft(settings)
                draft.projectExtra = ["Exports", "Photos/Edits", "{project} Audio"]
                $0.draft = draft
                let more = layout.replacingOccurrences(
                    of: #""project_subfolders""#,
                    with: #""project_extra": ["2026-12-00-Lisbon/Exports", "2026-12-00-Lisbon/Photos/Edits", "2026-12-00-Lisbon/Lisbon Audio"], "project_subfolders""#)
                $0.shown = JSONValue.parse("""
                    {"layout": \(more), "issues": [],
                     "drives": [{"role": "working", "name": "GEKO 1-1", "connected": true},
                                {"role": "backup", "name": "DRAGON 2-1", "connected": false}]}
                    """)
            }),
            // Two words of their own for project folders, one used in the name.
            ("05-settings-own-words", model(.settings) {
                $0.folded = ["names", "takes"]
                $0.volumes = volumes
                var draft = SettingsDraft(settings)
                draft.monthFolder = "{yy}{mm}{dd}_{project}_{client}_{site}"
                draft.projectWords = [ProjectWord(name: "client", example: "Client"),
                                      ProjectWord(name: "site", example: "")]
                $0.draft = draft
                let named = layout
                    .replacingOccurrences(of: "2026-12-00-Lisbon", with: "261211_Lisbon_Client_SITE")
                $0.shown = JSONValue.parse("""
                    {"layout": \(named), "issues": [],
                     "drives": [{"role": "working", "name": "GEKO 1-1", "connected": true},
                                {"role": "backup", "name": "DRAGON 2-1", "connected": false}]}
                    """)
            }),
            // What a clean import takes, alone.
            ("05-settings-clean-import", model(.settings) {
                $0.folded = ["names", "folders"]
                $0.volumes = volumes
                $0.draft = SettingsDraft(settings)
                $0.shown = JSONValue.parse("""
                    {"layout": \(layout), "issues": [],
                     "drives": [{"role": "working", "name": "GEKO 1-1", "connected": true},
                                {"role": "backup", "name": "DRAGON 2-1", "connected": false}]}
                    """)
            }),
            // "Ask where to import", on: each clean import asks for the inbox or a project.
            // "In a project, photos go to": straight into the photo folder, with the warning.
            ("05-settings-project-photos", model(.settings) {
                $0.folded = ["names", "takes"]
                $0.volumes = volumes
                $0.settings = straightSettings
                $0.draft = SettingsDraft(straightSettings)
                $0.shown = JSONValue.parse("""
                    {"layout": \(layout), "issues": [],
                     "drives": [{"role": "working", "name": "GEKO 1-1", "connected": true},
                                {"role": "backup", "name": "DRAGON 2-1", "connected": false}]}
                    """)
            }),
            ("05-settings-ask-where", model(.settings) {
                $0.folded = ["names", "folders"]
                $0.volumes = volumes
                var draft = SettingsDraft(settings)
                draft.askWhere = true
                $0.draft = draft
                $0.shown = JSONValue.parse("""
                    {"layout": \(layout), "issues": [],
                     "drives": [{"role": "working", "name": "GEKO 1-1", "connected": true},
                                {"role": "backup", "name": "DRAGON 2-1", "connected": false}]}
                    """)
            }),
            // Renaming switched off for videos: the box to type in is gone.
            ("05-settings-rename-off", model(.settings) {
                $0.folded = ["folders", "takes"]
                $0.volumes = volumes
                var draft = SettingsDraft(settings)
                draft.renameVideos = false
                $0.draft = draft
                $0.shown = JSONValue.parse("""
                    {"layout": \(layout), "issues": [],
                     "drives": [{"role": "working", "name": "GEKO 1-1", "connected": true},
                                {"role": "backup", "name": "DRAGON 2-1", "connected": false}]}
                    """)
            }),
            ("05-settings", model(.settings) {
                $0.volumes = volumes
                $0.draft = SettingsDraft(settings)
                $0.shown = JSONValue.parse("""
                    {"layout": \(layout), "issues": [],
                     "drives": [{"role": "working", "name": "GEKO 1-1", "connected": true},
                                {"role": "backup", "name": "DRAGON 2-1", "connected": false}]}
                    """)
            }),
            // With no backup drive: the row stays on None and nothing asks about the card.
            ("05-settings-no-backup-drive", model(.settings) {
                $0.folded = ["names", "folders", "takes"]
                $0.volumes = volumes
                var draft = SettingsDraft(settings)
                draft.backup = DriveChoice()
                $0.draft = draft
                $0.drives = workingOnly
                $0.shown = JSONValue.parse("""
                    {"layout": \(layout), "issues": [],
                     "drives": [{"role": "working", "name": "GEKO 1-1", "connected": true}]}
                    """)
            }),
            ("06-settings-wrong-name", model(.settings) {
                $0.volumes = volumes
                var draft = SettingsDraft(settings)
                draft.photoName = "{year}-{current_filename}"
                $0.draft = draft
                $0.shown = JSONValue.parse("""
                    {"layout": null,
                     "drives": [{"role": "working", "name": "GEKO 1-1", "connected": true},
                                {"role": "backup", "name": "DRAGON 2-1", "connected": true}],
                     "issues": [{"field": "names.photo", "code": "pattern", "message": "names.photo: 'year'"}]}
                    """)
            }),
            // Another layout, as the engine answers it: the tree follows the settings.
            ("07-settings-another-layout", model(.settings) {
                $0.volumes = JSONValue.parse("""
                    [{"name": "MY SSD", "uuid": "11"}, {"name": "MY BACKUP", "uuid": "12"}]
                    """).array
                $0.draft = SettingsDraft(JSONValue.parse("""
                    {"working_drive": {"name": "MY SSD", "uuid": "11"},
                     "backup_drive": {"name": "MY BACKUP", "uuid": "12"},
                     "import": {"backup_card": "always", "old_photos": "leave_out"},
                     "picks": {"stars_min": 3, "color_labels": false, "lightroom_flag": true,
                               "protected_in_camera": false},
                     "folders": {"inbox": "Inbox", "to_cull": "Unsorted", "to_import": "To Import",
                                 "videos_inbox": "Footage Inbox", "to_organize": "Unsorted",
                                 "day_folder": "{yyyymmdd}", "project_folders": false,
                                 "month_folder": "{yyyy}-{mm} {project}",
                                 "lightroom": "Photos/RAW", "project_videos": "Footage",
                                 "card_backups": "Card Backups",
                     "card_backup_folder": "{yyyy}-{mm}-{dd} {card_name}"},
                     "names": {"rename_photos": true, "photo": "{yyyy}-{mm}-{dd}_{current_filename}",
                               "rename_videos": false, "video": "{yyyymmdd}-{current_filename}",
                               "keep_clip_xml": true},
                     "video_cameras": {"mode": "together"}}
                    """))
                $0.shown = JSONValue.parse("""
                    {"layout": {"day": "2026-12-04", "day_folder": "20261204",
                                "photo": "Inbox/Unsorted/2026-12-04_IMG_0001.DNG",
                                "pick": "Inbox/To Import/2026-12-04_IMG_0002.DNG",
                                "video": "Footage Inbox/Unsorted/20261204/CLIP0001.MP4",
                                "action_video": "Footage Inbox/Unsorted/20261204/ACTN0001.MP4",
                                "card_backup": "Card Backups/2026-12-04 Camera card",
                                "project_folders": false, "project_folder": "",
                                "project_subfolders": []},
                     "issues": [],
                     "drives": [{"role": "working", "name": "MY SSD", "connected": true},
                                {"role": "backup", "name": "MY BACKUP", "connected": true}]}
                    """)
            }),
            // A working drive nothing was imported to yet: a project folder can be made.
            ("08-no-card", model(.noCard) { $0.overview = overview(cull: 0, imports: 0) }),
            // A card macOS keeps closed to Muninn (decision 59): named, with where to allow it.
            ("08-no-card-card-refused", model(.noCard) {
                $0.overview = overview(cull: 0, imports: 0)
                $0.refusedCards = JSONValue.parse(#"[{"name": "EOS_DIGITAL", "root": "/Volumes/EOS_DIGITAL"}]"#).array
            }),
            ("09-reading", model(.reading) { $0.readDone = 512; $0.readTotal = 1216 }),
            ("10-card", model(.card)),
            // The backup drive is too small for the copy of the card: said before the
            // import, not found out after it.
            ("10-card-backup-drive-full", model(.card) {
                $0.drives = both(backupFree: 20_400_000_000)
                $0.room = room(backupFree: 20_400_000_000, backupFits: false)
            }),
            // Both drives here, with room for this card.
            ("10-card-both-drives", model(.card) {
                $0.drives = bothDrives
                $0.room = room(backupFree: 812_000_000_000)
            }),
            // Older photos the clean import will show day by day (the settings ask).
            ("10-card-older-photos", model(.card) {
                $0.drives = bothDrives
                $0.room = room(backupFree: 812_000_000_000)
                $0.plan = older
            }),
            // A project folder was just made from the card screen, before the import.
            ("10-card-project-made", model(.card) {
                $0.homeNote = t("home.project_made", ["folder": "2026-12-00-Lisbon"])
                $0.homeNoteFolder = "2026-12-00-Lisbon"
            }),
            ("11-card-clicked", model(.card) { $0.working = true; $0.busy = "clean_import" }),
            // A card with a little of everything, to see the two boxes at their fullest.
            ("11-card-everything", model(.card) {
                $0.plan = plan("[]", summary: """
                    {"photos_new": 12, "videos_new": 3, "blocked": 0, "files_to_copy": 17,
                     "old_left_out": 40, "unrecognised": 2, "files_coming": 17, "files_coming_with_old": 57,
                     "coming": {"photos": 12, "videos": 3, "sidecars": 2, "files": 17},
                     "coming_with_old": {"photos": 52, "videos": 3, "sidecars": 2, "files": 57},
                     "photos_on_card": 763, "videos_on_card": 14, "from": "2026-11-02", "to": "2026-12-04",
                     "by_kind": {"photo": {"new": 12, "with_marks": 2, "already_imported": 300,
                                           "old_left_out": 40, "seen_not_kept": 405, "lost_track": 3,
                                           "changed": 1, "unreadable": 2},
                                 "video": {"new": 3, "with_marks": 0, "already_imported": 10,
                                           "old_left_out": 0, "seen_not_kept": 1, "lost_track": 0,
                                           "changed": 0, "unreadable": 0}}}
                    """)
            }),
            ("12-older-photos", model(.question) { $0.plan = older }),
            ("12-older-photos-clicked", model(.question) {
                $0.plan = older
                $0.working = true
                $0.busy = "no"
            }),
            ("12-older-photos-days", model(.question) {
                $0.daysOpen = true
                $0.plan = older
            }),
            // A day opened: its files by name, those not there and those already in.
            ("12-older-photos-day-files", model(.question) {
                $0.daysOpen = true
                $0.dayFiles = ["2026-02-08 CAM-A100"]
                $0.plan = older
            }),
            ("13-already-culled", model(.question) {
                $0.plan = plan("""
                    [{"type": "already_culled", "picks": 5}]
                    """)
            }),
            // Into a project: its own Photos Inbox has the same two folders (decision 57).
            ("13-already-culled-into-project", model(.question) {
                let asked = plan("""
                    [{"type": "already_culled", "picks": 5}]
                    """)
                var whole = asked.any as? [String: Any] ?? [:]
                var summary = whole["summary"] as? [String: Any] ?? [:]
                summary["into"] = lisbon.any
                whole["summary"] = summary
                $0.plan = JSONValue(whole)
            }),
        ] + rest() + home()
    }

    /// The days of the older photos, with the files of each as a camera names them:
    /// day, camera, on the card, already on the working drive, older.
    private static let olderDays: [(String, String, Int, Int, Int)] = [
        ("2025-11-27", "CAM-A100", 7, 2, 5),
        ("2026-01-11", "CAM-A100", 3, 1, 2),
        ("2026-01-24", "CAM-A100", 8, 1, 7),
        ("2026-02-08", "CAM-A100", 51, 18, 33),
        ("2026-03-29", "CAM-A100", 8, 1, 7),
        ("2026-04-12", "CAM-A100", 9, 3, 6),
        ("2026-04-13", "CAM-A100", 1, 0, 1),
        ("2026-05-02", "CAM-A100", 17, 7, 10),
        ("2026-07-04", "CAM-A100", 1, 0, 1),
        ("2026-07-18", "CAM-A100", 26, 9, 17),
        ("2026-07-19", "CAM-A100", 49, 25, 24),
        ("2026-08-23", "CAM-B200", 8, 7, 1),
        ("2026-09-06", "CAM-B200", 28, 0, 28),
        ("2026-09-20", "CAM-B200", 48, 6, 42),
        ("2026-10-03", "CAM-B200", 45, 13, 32),
        ("2026-10-17", "CAM-B200", 46, 12, 34),
        ("2026-10-25", "CAM-B200", 195, 27, 155)]

    private static let older: JSONValue = {
        var number = ["CAM-A100": 1204, "CAM-B200": 3310]
        let days = olderDays.map { day, camera, onCard, already, older -> String in
            let prefix = camera == "CAM-B200" ? "IMG_" : "PIC_"
            var start = number[camera] ?? 1
            // The kept ones spread over the day, the others are the older ones.
            let kept = Set((0..<already).map { $0 * onCard / max(already, 1) })
            var olderFiles: [String] = [], keptFiles: [String] = []
            for i in 0..<onCard {
                let name = "\"DCIM/100PHOTO/\(prefix)\(String(format: "%04d", start % 10000)).DNG\""
                start += 1
                if kept.contains(i) { keptFiles.append(name) } else { olderFiles.append(name) }
            }
            number[camera] = start
            return "{\"day\": \"\(day)\", \"camera\": \"\(camera)\", \"on_card\": \(onCard), "
                + "\"already\": \(already), \"older\": \(older), "
                + "\"older_files\": [\(olderFiles.prefix(older).joined(separator: ", "))], "
                + "\"already_files\": [\(keptFiles.joined(separator: ", "))]}"
        }
        return plan("""
            [{"type": "old_photos", "count": 405, "from": "2025-11-27", "to": "2026-10-25",
              "known_on_drive": 8885, "days": [\(days.joined(separator: ", "))]}]
            """)
    }()

    /// A file that could not be copied, as the engine names it: the `i`th of a few, with the
    /// engine's word for why and its own sentence.
    /// The failure screen when the ledger does not open, as the engine says it.
    private static func noHistory(_ m: AppModel) {
        m.scan = .null
        m.message = """
            Muninn could not open its import history in /Users/you/Pictures/PTLMuninn: OperationalError: \
            unable to open database file (SQLITE_CANTOPEN)
            folder: drwxr-xr-x uid 501 flags 0x0; ledger.sqlite: -rw-r--r-- uid 501 flags 0x0 7303168 bytes; \
            list the folder: yes; read the ledger: yes; write in the folder: no (Operation not permitted); \
            Muninn runs as uid 501
            """
        m.failureCode = "history"
        m.failureDetails = JSONValue.parse(#"{"path": "/Users/you/Pictures/PTLMuninn", "can_start_new": true}"#)
    }

    private static func failure(_ i: Int, _ code: String) -> String {
        let name = String(format: "IMG_%04d.DNG", 2 + i * 37)
        let reason = code == "read_failed" ? "[Errno 5] Input/output error: '/Volumes/Untitled/DCIM/100PHOTO/\(name)'"
            : "[Errno 28] No space left on device"
        return #"{"file": "\#(name)", "path": "DCIM/100PHOTO/\#(name)", "code": "\#(code)", "reason": "\#(reason)"}"#
    }

    /// An import where `n` files could not be copied: they are named, with why.
    private static func failedImport(_ n: Int = 1, _ fill: (AppModel) -> Void = { _ in }) -> AppModel {
        let codes = ["read_failed", "read_failed", "verify_failed", "read_failed", "source_changed",
                     "read_failed", "write_failed"]
        let listed = (0..<n).map { failure($0, codes[$0 % codes.count]) }.joined(separator: ", ")
        return model(.done) {
            $0.drives = bothDrives
            $0.result = JSONValue.parse("""
                {"id": 3, "kind": "clean_import", "to": "working", "state": "completed_with_errors",
                 "files": 517, "done": \(517 - n), "failed": \(n), "left": \(n), "card_copy": \(cardCopy()),
                 "folders": [{"root": "/Volumes/GEKO 1-1", "path": "Photos Inbox/To Cull",
                              "photos": \(481 - n), "videos": 0, "files": \(510 - n)},
                             {"root": "/Volumes/GEKO 1-1", "path": "Photos Inbox/To Import",
                              "photos": 5, "videos": 0, "files": 6},
                             {"root": "/Volumes/GEKO 1-1",
                              "path": "Videos Inbox/To Organize",
                              "photos": 0, "videos": 1, "files": 1}],
                 "failures": [\(listed)]}
                """)
            $0.safe = safe(0, """
                [{"code": "never_imported", "count": \(n)}, {"code": "no_second_copy", "count": \(633 - n)}]
                """, notKept: 405, places: places(of: 633, backup: (true, 0), working: 633 - n))
            fill($0)
        }
    }

    /// A card whose photos and videos were all imported or decided against.
    private static let nothingNew = plan("[]", summary: """
        {"photos_new": 0, "videos_new": 0, "already_imported": 633, "old_left_out": 0,
         "blocked": 0, "files_to_copy": 0, "bytes_to_copy": 0,
         "photos_on_card": 1037, "videos_on_card": 1, "files_coming": 0,
         "coming": {"photos": 0, "videos": 0, "sidecars": 0, "files": 0},
         "by_kind": {"photo": {"new": 0, "with_marks": 0, "already_imported": 632,
                               "old_left_out": 0, "seen_not_kept": 405},
                     "video": {"new": 0, "with_marks": 0, "already_imported": 1,
                               "old_left_out": 0, "seen_not_kept": 0}}}
        """)

    static func rest() -> [(String, AppModel)] {
        [
            ("16-copying", model(.running) {
                $0.runIsOfPlan = true
                $0.progress = JSONValue.parse("""
                    {"phase": "check", "file": "DCIM/100PHOTO/IMG_8712.DNG", "files_done": 161,
                     "files_total": 517, "bytes_done": 3897000000, "bytes_total": 11001827488}
                    """)
            }),
            // The copy of the card as it is, onto the backup drive, after an import.
            ("16-copying-the-card", model(.running) {
                $0.drives = bothDrives
                $0.mode = "field_backup"
                $0.copyTo("backup")
                $0.runIsOfPlan = true
                $0.plan = JSONValue.parse("""
                    {"plan_id": "plan-2", "ready": true, "needs": [],
                     "summary": {"photos": 1037, "videos": 1, "files": 1216}}
                    """)
                $0.progress = JSONValue.parse("""
                    {"phase": "copy", "file": "DCIM/100PHOTO/IMG_8431.DNG", "files_done": 402,
                     "files_total": 1216, "bytes_done": 11080000000, "bytes_total": 33507695816}
                    """)
            }),
            // An import is done and the settings say "ask": the copy of the card is offered.
            ("17-done", model(.done) {
                $0.drives = bothDrives
                $0.result = imported(copy: cardCopy())
                $0.safe = safe(1, """
                    [{"code": "no_second_copy", "count": 633}]
                    """, notKept: 405, places: places(of: 633, backup: (true, 0)))
            }),
            // The same with the backup drive getting the files of each import: they are
            // offered, in the same folders.
            ("17-done-same-folders", model(.done) {
                $0.settings = importCopySettings
                $0.drives = bothDrives
                $0.result = imported(copy: cardCopy())
                $0.safe = safe(1, """
                    [{"code": "no_second_copy", "count": 633}]
                    """, notKept: 405, places: places(of: 633, backup: (true, 0)))
            }),
            // The card also holds photos the working drive already had: the comparison is
            // offered above the copy of the card.
            ("17-done-to-compare", model(.done) {
                $0.drives = bothDrives
                $0.result = imported(copy: cardCopy())
                $0.safe = safe(0, """
                    [{"code": "quick_look", "count": 146}, {"code": "no_second_copy", "count": 633}]
                    """, notKept: 405, places: places(of: 633, backup: (true, 0), working: 487))
            }),
            // The same with the backup drive away: it is asked for, and nothing can be clicked.
            ("17-done-backup-drive-away", model(.done) {
                $0.result = imported(copy: cardCopy(here: false))
                $0.safe = safe(1, """
                    [{"code": "no_second_copy", "count": 633}]
                    """, notKept: 405, places: places(of: 633))
            }),
            // With no backup drive in the settings: one copy, and why it stays one.
            ("17-done-no-backup-drive", model(.done) {
                $0.drives = workingOnly
                $0.result = imported()
                $0.safe = safe(1, """
                    [{"code": "no_second_copy", "count": 633}]
                    """, notKept: 405, places: places(of: 633, backup: nil))
            }),
            // The import, then the copy of the card: the screen says both, and the card
            // is safe to format.
            ("18-done-safe", model(.done) {
                $0.drives = bothDrives
                $0.before = imported(copy: cardCopy("always"))
                $0.result = cardCopied
                $0.mode = "field_backup"
                $0.copyTo("backup")
                $0.safe = safe(2, "[]", notKept: 405, places: places(of: 633, backup: (true, 633)))
            }),
            // The import, then its files on the backup drive in the same folders.
            ("18-done-safe-same-folders", model(.done) {
                $0.settings = importCopySettings
                $0.drives = bothDrives
                $0.before = imported(copy: cardCopy("always"))
                $0.result = importCopied
                $0.mode = "field_backup"
                $0.copyTo("backup")
                $0.safe = safe(2, "[]", notKept: 405, places: places(of: 633, backup: (true, 633)))
            }),
            ("18-done-one-failed", failedImport()),
            // The same, the list of the files opened: each with where it is on the card and why.
            ("18-done-one-failed-open", failedImport { $0.failuresOpen = true }),
            // Seven files failed: the list scrolls, the buttons stay in view.
            ("18-done-some-failed-open", failedImport(7) { $0.failuresOpen = true }),
            // The import went well, then two files of the copy of the card failed: no green.
            ("18-done-copy-failed", model(.done) {
                $0.drives = bothDrives
                $0.before = imported(copy: cardCopy("always"))
                $0.result = JSONValue.parse("""
                    {"id": 4, "kind": "field_backup", "to": "backup", "state": "completed_with_errors",
                     "files": 1216, "done": 1214, "failed": 2, "left": 2, "card_copy": null,
                     "folders": [{"root": "/Volumes/DRAGON 2-1", "path": "Card Backups/2026-12-04 Camera card",
                                  "photos": 1035, "videos": 1, "files": 1214}],
                     "failures": [\(failure(1, "write_failed")), \(failure(2, "write_failed"))]}
                    """)
                $0.mode = "field_backup"
                $0.copyTo("backup")
                $0.safe = safe(1, """
                    [{"code": "no_second_copy", "count": 2}]
                    """, notKept: 405, places: places(of: 633, backup: (true, 631)))
            }),
            ("19-done-field-backup", model(.done) {
                $0.drives = bothDrives
                $0.mode = "field_backup"
                $0.result = JSONValue.parse("""
                    {"id": 4, "kind": "field_backup", "to": "working", "state": "completed", "files": 1216,
                     "done": 1216, "failed": 0, "left": 0, "card_copy": \(cardCopy()),
                     "folders": [{"root": "/Volumes/GEKO 1-1", "path": "Card Backups/2026-12-04 Camera card",
                                  "photos": 1037, "videos": 1, "files": 1216}]}
                    """)
                $0.safe = safe(1, """
                    [{"code": "no_second_copy", "count": 1038}]
                    """, places: places(of: 1038, backup: (true, 0)))
            }),
            // The card copied to the backup drive from the card screen, with no import before.
            ("19-done-card-copied", model(.done) {
                $0.drives = bothDrives
                $0.mode = "field_backup"
                $0.copyTo("backup")
                $0.result = cardCopied
                $0.safe = safe(2, "[]", notKept: 405, places: places(of: 633, backup: (true, 633)))
            }),
            ("20-stopped", model(.stopped) {
                $0.result = JSONValue.parse("""
                    {"id": 3, "state": "interrupted", "files": 517, "done": 161, "failed": 0, "left": 356,
                     "reason": "GEKO 1-1 is not connected", "reason_code": "destination_gone"}
                    """)
            }),
            // A run that macOS stopped partway (decision 59): what to allow, then Continue.
            ("20-stopped-not-permitted", model(.stopped) {
                $0.result = JSONValue.parse("""
                    {"id": 3, "state": "interrupted", "files": 517, "done": 161, "failed": 0, "left": 356,
                     "reason": "macOS did not let Muninn open /Volumes/GEKO 1-1/Photos Inbox/To Cull/IMG_4211.DNG (Operation not permitted); step: copy",
                     "reason_code": "not_permitted"}
                    """)
            }),
            ("21-card-unfinished", model(.card) {
                $0.plan = plan("""
                    [{"type": "unfinished_run", "session": 3, "kind": "clean_import", "left": 356}]
                    """)
            }),
            ("22-card-nothing-new", model(.card) {
                $0.plan = nothingNew
                $0.safe = safe(1, """
                    [{"code": "no_second_copy", "count": 633}]
                    """, notKept: 405, places: places(of: 633))
            }),
            // The card was copied to the backup drive, which is away now: nothing to
            // copy again, the drive has to be seen.
            ("22-card-backup-drive-away", model(.card) {
                $0.plan = nothingNew
                $0.safe = safe(1, """
                    [{"code": "backup_away", "count": 633}]
                    """, notKept: 405, places: places(of: 633))
            }),
            // The same card with the backup drive plugged in: the copy can be clicked.
            ("22-card-nothing-new-copy", model(.card) {
                $0.room = room(backupFree: 812_000_000_000)
                $0.drives = bothDrives
                $0.plan = nothingNew
                $0.safe = safe(1, """
                    [{"code": "no_second_copy", "count": 633}]
                    """, notKept: 405, places: places(of: 633, backup: (true, 0)))
            }),
            // Photos that were on the working drive before, known by a quick look: they
            // are said apart, and a click compares them in full with the card.
            ("22-card-to-compare", model(.card) {
                $0.drives = bothDrives
                $0.plan = nothingNew
                $0.safe = safe(0, """
                    [{"code": "quick_look", "count": 146}, {"code": "no_second_copy", "count": 633}]
                    """, notKept: 405, places: places(of: 633, backup: (true, 0), working: 487))
            }),
            ("22-card-comparing", model(.comparing) {
                $0.drives = bothDrives
                $0.safe = safe(0, """
                    [{"code": "quick_look", "count": 146}]
                    """, places: places(of: 633, backup: (true, 0), working: 487))
                $0.progress = JSONValue.parse("""
                    {"phase": "verify", "done": 52, "total": 146, "file": "DCIM/100PHOTO/IMG_4211.DNG"}
                    """)
            }),
            // After it: they count, and a line says what was found.
            ("22-card-compared", model(.card) {
                $0.drives = bothDrives
                $0.plan = nothingNew
                $0.safe = safe(1, """
                    [{"code": "no_second_copy", "count": 633}]
                    """, notKept: 405, places: places(of: 633, backup: (true, 0)))
                $0.note = t("compare.same", ["n": 146, "drive": "GEKO 1-1"])
            }),
            // And once the card is on both drives.
            ("22-card-safe", model(.card) {
                $0.drives = bothDrives
                $0.plan = nothingNew
                $0.safe = safe(2, "[]", notKept: 405, places: places(of: 633, backup: (true, 633)))
            }),
            // The working drive is not connected, as Pierre found it: said in the chosen
            // language, with the two ways on (plug it in, or Settings).
            ("23-failure", model(.failure) {
                $0.drives = awayDrives(working: false)
                $0.message = "GEKO 1-1 is not connected"
                $0.failureCode = "volume_not_found"
                $0.failureDetails = JSONValue.parse(#"{"drive": "working drive"}"#)
            }),
            ("23-failure-backup-drive-away", model(.failure) {
                $0.drives = awayDrives(working: true)
                $0.message = "DRAGON 2-1 is not connected"
                $0.failureCode = "volume_not_found"
                $0.failureDetails = JSONValue.parse(#"{"drive": "backup drive"}"#)
            }),
            // Any other failure: in the chosen language, from its code and case word
            // (decision 55). Where Settings can set it right, Settings is offered too.
            ("23-failure-other", model(.failure) {
                $0.message = "Two drives named GEKO 1-1 are connected"
                $0.failureCode = "volume_mismatch"
                $0.failureDetails = JSONValue.parse(#"{"drive": "working drive", "ui_reason": "duplicate_drives"}"#)
            }),
            ("23-failure-wrong-card", model(.failure) {
                $0.message = "A different card is in the reader. Put the first one back in."
                $0.failureCode = "source_gone"
                $0.failureDetails = JSONValue.parse(#"{"source": "vol:C", "ui_reason": "wrong_card"}"#)
            }),
            // A failure with no case to tell, its technical details unfolded: the code and
            // the engine's own words, as they came.
            ("23-failure-unknown-details", model(.failure) {
                $0.message = "KeyError: 'dest_root'"
                $0.failureCode = "internal"
                $0.failureDetails = JSONValue.parse("{}")
                $0.technicalDetailsOpen = true
            }),
            // macOS did not let Muninn open the folder chosen in Documents (decision 59): the
            // folder is named, with where to allow it and a button to that place.
            ("23-failure-not-permitted", model(.failure) {
                $0.drives = awayDrives(working: false)
                $0.message = "macOS did not let Muninn open /Users/you/Documents/Photos (Operation not permitted); step: open the working drive"
                $0.failureCode = "not_permitted"
                $0.failureDetails = JSONValue.parse("""
                    {"path": "/Users/you/Documents/Photos", "step": "open the working drive", "where": "",
                     "drive": "working drive"}
                    """)
            }),
            // Its technical details, unfolded: the folder and the step, as the engine said them.
            ("23-failure-not-permitted-details", model(.failure) {
                $0.drives = awayDrives(working: false)
                $0.message = "macOS did not let Muninn open /Users/you/Documents/Photos (Operation not permitted); step: open the working drive"
                $0.failureCode = "not_permitted"
                $0.failureDetails = JSONValue.parse("""
                    {"path": "/Users/you/Documents/Photos", "step": "open the working drive", "where": "",
                     "drive": "working drive"}
                    """)
                $0.technicalDetailsOpen = true
            }),
            // macOS said no and Python gave no folder: the step and the place in the engine.
            ("23-failure-not-permitted-no-folder", model(.failure) {
                $0.message = "macOS did not let Muninn do it (Operation not permitted); step: drives, at server.py:412 in do_drives"
                $0.failureCode = "not_permitted"
                $0.failureDetails = JSONValue.parse("""
                    {"path": "", "step": "drives", "where": "server.py:412 in do_drives"}
                    """)
                $0.technicalDetailsOpen = true
            }),
            // Muninn's own data does not open (decision 60): try again, or a new history.
            ("23-failure-history", model(.failure) { noHistory($0) }),
            ("23-failure-history-details", model(.failure) {
                noHistory($0)
                $0.technicalDetailsOpen = true
            }),
            // Another copy of Muninn holds it: a new history would not help.
            ("23-failure-history-wait", model(.failure) {
                noHistory($0)
                $0.message = "Muninn could not open its import history in /Users/you/Library/Application Support/PTL Muninn: OperationalError: database is locked (SQLITE_BUSY)"
                $0.failureDetails = JSONValue.parse(#"{"can_start_new": false}"#)
            }),
            // No card in play: nothing is said about one.
            ("23-failure-no-python", model(.failure) {
                $0.scan = .null
                $0.message = "Python 3.11 or newer was not found on this Mac."
                $0.failureCode = "no_python"
            }),
            // The app's own Python did not start (decision 58): the reason in the technical
            // details, unfolded, with the end of what Python wrote, and "Report a problem".
            // The words are those of a copy whose library was taken away on purpose.
            ("23-failure-own-python", model(.failure) {
                $0.scan = .null
                $0.message = "The Python inside the app did not start: exit status 1; "
                    + "ModuleNotFoundError: No module named 'encodings'"
                $0.failureCode = "own_python"
                $0.failureDetails = .object([
                    "python": .string("/Applications/PTL Muninn.app/Contents/MacOS/muninn-engine"),
                    "status": .number(1), "signal": .null, "timed_out": .bool(false),
                    "stderr": .string("""
                        Could not find platform independent libraries <prefix>
                        Python path configuration:
                          PYTHONHOME = '/Applications/PTL Muninn.app/Contents/Resources/python'
                          sys.path = [
                            '/Applications/PTL Muninn.app/Contents/Resources/python/lib/python3.14',
                          ]
                        Fatal Python error: Failed to import encodings module
                        Python runtime state: core initialized
                        ModuleNotFoundError: No module named 'encodings'

                        Current thread 0x00000001efa0d780 (most recent call first):
                          <no Python frame>
                        """),
                ])
                $0.technicalDetailsOpen = true
            }),
            // "Ask where to import" is on: the project of the last import is chosen already.
            ("44-where-last-project", model(.question) {
                $0.plan = plan(whereNeed(choice: lisbon["folder"].string, project: lisbon))
                $0.whereChoice = lisbon["folder"].string
            }),
            // With the photos going straight into the project's photo folder (decision 46).
            ("44-where-photo-folder", model(.question) {
                $0.settings = straightSettings
                $0.plan = plan(whereNeed(choice: lisbonStraight["folder"].string, project: lisbonStraight))
                $0.whereChoice = lisbonStraight["folder"].string
            }),
            // The first time: no import went into a project yet, the main inbox is chosen.
            ("44-where-first-time", model(.question) {
                $0.plan = plan(whereNeed(choice: "", project: .null))
                $0.whereChoice = ""
            }),
            // "Another project": the project folders, and where the card goes in the one chosen.
            ("45-which-project", model(.pick) {
                $0.projects = projectList
                $0.picked = projectList[1]
            }),
            // A folder laid out another way: an inbox for each kind, made by the import.
            ("45-which-project-other-layout", model(.pick) {
                $0.projects = projectList
                $0.picked = projectList[4]
            }),
            // "New project": the folder is made, then the card goes into it.
            ("46-new-project-import", model(.project) {
                $0.projectForImport = true
                $0.projectWord = "Lisbon"
                $0.projectMonth = "2026-12"
                $0.projectDay = 11
                $0.projectShown = project("2026-12-11-Lisbon", day: 11,
                                          inside: ["Photos/Lisbon RAW", "Lisbon Videos"])
            }),
            ("46-new-project-import-photo-folder", model(.project) {
                $0.settings = straightSettings
                $0.projectForImport = true
                $0.projectWord = "Lisbon"
                $0.projectMonth = "2026-12"
                $0.projectDay = 11
                $0.projectShown = project("2026-12-11-Lisbon", day: 11,
                                          inside: ["Photos/Lisbon RAW", "Lisbon Videos"])
            }),
            // Done: the photos and the clip are in the project's own folders.
            ("47-done-into-project", model(.done) {
                $0.drives = bothDrives
                $0.result = JSONValue.parse("""
                    {"id": 5, "kind": "clean_import", "to": "working", "into": "2026-12-11-Lisbon",
                     "state": "completed", "files": 517, "done": 517, "failed": 0, "left": 0,
                     "card_copy": \(cardCopy()),
                     "folders": [{"root": "/Volumes/GEKO 1-1", "path": "2026-12-11-Lisbon/Photos Inbox/To Cull",
                                  "photos": 486, "videos": 0, "files": 516},
                                 {"root": "/Volumes/GEKO 1-1", "path": "2026-12-11-Lisbon/Lisbon Videos",
                                  "photos": 0, "videos": 1, "files": 1}]}
                    """)
                $0.safe = safe(1, """
                    [{"code": "no_second_copy", "count": 633}]
                    """, notKept: 405, places: places(of: 633, backup: (true, 0)))
            }),
            ("24-read-the-drive-first", model(.question) {
                $0.plan = plan("""
                    [{"type": "learn_drive", "folders": 12, "names": ["2026-01-00-France"]}]
                    """)
            }),
            ("25-reading-the-drive", model(.reading) {
                $0.learning = true
                $0.learningFolder = "2026-06-00-Polynesia"
                $0.readDone = 430
                $0.readTotal = 1000
            }),
            // The rarer screens: a copy stopped with Cancel, and the three things that keep
            // an import from starting.
            ("26-stopped-by-you", model(.stopped) {
                $0.result = JSONValue.parse("""
                    {"id": 3, "state": "cancelled", "files": 517, "done": 161, "failed": 0, "left": 356,
                     "reason": "cancelled", "reason_code": "cancelled"}
                    """)
            }),
            ("27-one-thing-first", model(.question) {
                $0.plan = plan("""
                    [{"type": "unfinished_run", "session": 3, "kind": "clean_import", "left": 356}]
                    """)
            }),
            ("28-not-enough-room", model(.question) {
                $0.plan = plan("""
                    [{"type": "space", "needed": 11001827488, "free": 4200000000}]
                    """)
            }),
            ("29-drive-read-only", model(.question) {
                $0.plan = plan("""
                    [{"type": "destination_read_only"}]
                    """)
            }),
            ("30-drive-inside-card", model(.question) {
                $0.plan = plan("""
                    [{"type": "destination_inside_source"}]
                    """)
            }),
        ]
    }

    // ---- with no card in: the inbox ----------------------------------------------------

    /// What the engine answers to `overview`: the three folders of the inbox and where
    /// the kept photos are.
    static func overview(cull: Int, picks: Int = 0, bin: Int = 0, kept: Int = 0,
                                 imports: Int = 1, videos: Int = 0,
                                 projects: [JSONValue] = []) -> JSONValue {
        let month = "2025-12-00-Polynesia"
        let rows = String(data: try! JSONSerialization.data(withJSONObject: projects.map(\.any)),
                          encoding: .utf8)!
        return JSONValue.parse("""
            {"working": {"name": "GEKO 1-1", "connected": true, "problem_code": "",
                         "root": "/Volumes/GEKO 1-1"},
             "moved": null,
             "inbox": {"path": "Photos Inbox", "photos": \(cull + picks), "videos": 0, "folders": [
                {"key": "to_cull", "path": "Photos Inbox/To Cull", "photos": \(cull), "videos": 0,
                 "others": 0, "from": "\(cull > 0 ? "2025-12-14" : "")", "to": "\(cull > 0 ? "2025-12-18" : "")"},
                {"key": "to_import", "path": "Photos Inbox/To Import", "photos": \(picks), "videos": 0,
                 "others": 0, "from": "", "to": ""},
                {"key": "to_delete", "path": "Photos Inbox/To delete", "photos": \(bin), "videos": 0,
                 "others": 0, "from": "", "to": ""}]},
             "videos_inbox": {"path": "Videos Inbox/To Organize", "photos": 0, "videos": \(videos),
                              "others": 0, "from": "\(videos > 0 ? "2025-12-14" : "")",
                              "to": "\(videos > 0 ? "2025-12-18" : "")"},
             "sorted": {"imports": \(imports), "open": \(cull + picks > 0), "waiting": \(cull + picks),
                        "kept": \(kept), "cleared": \(bin), "missing": 0, "videos": 1,
                        "folders": \(kept > 0 ? "[{\"path\": \"\(month)/Photos/RAW\", \"photos\": \(kept)}]" : "[]")},
             "projects": \(rows)}
            """)
    }

    /// The projects of the home screen: what came into each since it was marked as done.
    private static let homeProjects = JSONValue.parse("""
        [{"folder": "2026-12-11-Lisbon", "name": "2026-12-11-Lisbon", "photos": 486, "videos": 1,
          "last": "\(ISO8601DateFormatter().string(from: Date()))"},
         {"folder": "2026-12-04-Porto", "name": "2026-12-04-Porto", "photos": 812, "videos": 14,
          "last": "2026-12-04T18:20:00+00:00"}]
        """).array

    /// "Where should this card go?", as the engine asks it.
    private static func whereNeed(choice: String, project: JSONValue) -> String {
        let shown = project.isNull ? "null" : String(data: try! JSONSerialization.data(
            withJSONObject: project.any), encoding: .utf8)!
        return #"[{"type": "where", "choice": "\#(choice)", "project": \#(shown)}]"#
    }

    /// Project folders as the engine lists them for "Which project?".
    private static let projectList = JSONValue.parse("""
        [{"folder": "2026-12-11-Lisbon", "name": "2026-12-11-Lisbon", "layout": "template",
          "photos": "Photos Inbox/To Cull", "inbox": "Photos Inbox", "videos": "Lisbon Videos", "new": [],
          "last_import": "\(ISO8601DateFormatter().string(from: Date()))"},
         {"folder": "2026-12-04-Porto", "name": "2026-12-04-Porto", "layout": "template",
          "photos": "Photos Inbox/To Cull", "inbox": "Photos Inbox", "videos": "Porto Videos", "new": [],
          "last_import": "2026-12-04T18:20:00+00:00"},
         {"folder": "2026-11-28-Sintra", "name": "2026-11-28-Sintra", "layout": "template",
          "photos": "Photos Inbox/To Cull", "inbox": "Photos Inbox", "videos": "Sintra Videos", "new": [],
          "last_import": "2026-11-28T20:00:00+00:00"},
         {"folder": "2026-11-15-Madeira", "name": "2026-11-15-Madeira", "layout": "template",
          "photos": "Photos Inbox/To Cull", "inbox": "Photos Inbox", "videos": "Madeira Videos", "new": ["Photos Inbox/To Cull"], "last_import": ""},
         {"folder": "Client reels", "name": "Client reels", "layout": "other",
          "photos": "Photos Inbox/To Cull", "inbox": "Photos Inbox", "videos": "Videos Inbox",
          "new": ["Photos Inbox/To Cull", "Videos Inbox"], "last_import": ""}]
        """).array

    private static var lisbon: JSONValue { projectList[0] }

    /// Lisbon when the photos go straight into the project's photo folder.
    private static var lisbonStraight: JSONValue {
        var project = lisbon.any as? [String: Any] ?? [:]
        project["photos"] = "Photos/Lisbon RAW"
        project["inbox"] = ""
        return JSONValue(project)
    }

    /// The sample settings with the photos of an import sent into a project going
    /// straight into its photo folder (decision 46).
    private static var straightSettings: JSONValue {
        var all = settings.any as? [String: Any] ?? [:]
        var imports = all["import"] as? [String: Any] ?? [:]
        imports["project_photos"] = "photo_folder"
        imports["ask_where"] = true
        all["import"] = imports
        return JSONValue(all)
    }

    /// What the engine answers about a project folder that is not made yet.
    private static func project(_ name: String, existing: [String] = [], taken: Bool = false,
                                day: Int = 0, inside: [String] = ["Photos/RAW", "Videos"],
                                words: [(String, String, String)] = []) -> JSONValue {
        let listed = existing.map { "\"\($0)\"" }.joined(separator: ", ")
        let asked = words.map { #"{"name": "\#($0.0)", "example": "\#($0.1)", "value": "\#($0.2)"}"# }
            .joined(separator: ", ")
        let folders = inside.map { "\"\(name)/\($0)\"" }.joined(separator: ", ")
        return JSONValue.parse("""
            {"name": "\(name)", "month": "2026-12", "root": "/Volumes/GEKO 1-1",
             "months": ["2026-06", "2026-07", "2026-08", "2026-09", "2026-10", "2026-11", "2026-12",
                        "2027-01", "2027-02", "2027-03"],
             "day": \(day), "days": \(day > 0 ? 31 : 0),
             "exists": \(taken), "existing": [\(listed)],
             "subfolders": [\(folders)], "words": [\(asked)], "created": false}
            """)
    }

    static func home() -> [(String, AppModel)] {
        [
            // Right after an import, the card out: everything waits in To Cull.
            ("31-inbox-to-cull", model(.noCard) {
                $0.overview = overview(cull: 486, videos: 120)
            }),
            // No clip waits: the title is about the photos alone.
            ("31-inbox-photos-only", model(.noCard) {
                $0.overview = overview(cull: 486)
            }),
            // The empty folders opened: To Import and To delete, said empty.
            ("31-inbox-empty-folders-open", model(.noCard) {
                $0.overview = overview(cull: 486)
                $0.emptyFoldersOpen = true
            }),
            // After the cull: the picks left the inbox for their final folder.
            ("32-inbox-culled", model(.noCard) {
                $0.overview = overview(cull: 480, kept: 6, videos: 120)
            }),
            // Culled: the picks wait in To Import, the rest was put in To delete.
            ("32-inbox-picks-and-to-delete", model(.noCard) {
                $0.overview = overview(cull: 0, picks: 12, bin: 468, kept: 6)
            }),
            ("33-clear-the-rest", model(.clear) {
                $0.overview = overview(cull: 480, kept: 6)
            }),
            // Everything sorted: the picks kept, the rest moved to To delete, nothing erased.
            ("34-inbox-all-caught-up", model(.noCard) {
                $0.overview = overview(cull: 0, bin: 480, kept: 6)
                $0.homeNote = t("home.cleared", ["n": 480, "folder": "To delete"])
            }),
            // Nothing in the inbox and nothing sorted yet.
            ("34-inbox-empty", model(.noCard) {
                $0.overview = overview(cull: 0)
            }),
            // "New project folder": the word, the month, and the folder as it will be.
            ("35-new-project-folder", model(.project) {
                $0.projectWord = "Lisbon"
                $0.projectMonth = "2026-12"
                $0.projectShown = project("2026-12-00-Lisbon")
            }),
            // A second project in a month that already has one.
            ("36-new-project-same-month", model(.project) {
                $0.projectWord = "Porto"
                $0.projectMonth = "2026-12"
                $0.projectShown = project("2026-12-00-Porto", existing: ["2026-12-00-Lisbon"])
            }),
            // A name that is taken: nothing is replaced, another word is asked for.
            ("37-new-project-name-taken", model(.project) {
                $0.projectWord = "Lisbon"
                $0.projectMonth = "2026-12"
                $0.projectShown = project("2026-12-00-Lisbon", existing: ["2026-12-00-Lisbon"],
                                          taken: true)
            }),
            // A name that holds a day: the day is chosen too, and the two folders take
            // the words of the name.
            ("40-new-project-day", model(.project) {
                $0.projectWord = "Lisbon"
                $0.projectMonth = "2026-12"
                $0.projectDay = 11
                $0.projectShown = project("2026-12-11-Lisbon", day: 11,
                                          inside: ["Photos/Lisbon RAW", "Lisbon Videos"])
            }),
            // A "/" in the name of the settings: the project folder lies inside the
            // folder of its year, and the box shows both.
            ("41-new-project-inside-a-folder", model(.project) {
                $0.projectWord = "Lisbon"
                $0.projectMonth = "2026-12"
                $0.projectDay = 11
                $0.projectShown = project("2026/261211-Lisbon", existing: ["2026/261204-Porto"], day: 11)
            }),
            // The settings add three folders to every new project folder: the box
            // lists them with the two.
            ("42-new-project-more-folders", model(.project) {
                $0.projectWord = "Lisbon"
                $0.projectMonth = "2026-12"
                $0.projectShown = project("2026-12-00-Lisbon",
                                          inside: ["Photos/RAW", "Videos", "Exports", "Project Files/Edit",
                                                   "Project Files/Music", "Project Files/SFX VFX",
                                                   "Project Files/VO"])
            }),
            // Inside the folder of its year, with folders inside folders: each is shown
            // once, the ones inside it one step in.
            ("42-new-project-folders-in-folders", model(.project) {
                $0.projectForImport = true
                $0.projectWord = "Lisbon"
                $0.projectMonth = "2026-12"
                $0.projectDay = 11
                $0.projectShown = project("2026/261211_Lisbon", day: 11,
                                          inside: ["RAW_261211_Lisbon", "VIDEO", "EXPORTS",
                                                   "PROJECT FILES/EDIT", "PROJECT FILES/MUSIC",
                                                   "PROJECT FILES/SFX", "PROJECT FILES/VFX",
                                                   "PROJECT FILES/VO"])
            }),
            // Words of their own: a box each, the last client offered again, the site
            // left empty and so left out of the name.
            ("43-new-project-own-words", model(.project) {
                $0.projectWord = "Lisbon"
                $0.projectMonth = "2026-12"
                $0.projectDay = 11
                $0.projectValues = ["client": "Acme", "site": ""]
                $0.projectShown = project("261211_Lisbon_Acme", day: 11,
                                          inside: ["RAW_261211_Lisbon_Acme", "VIDEO", "EXPORTS"],
                                          words: [("client", "Client", "Acme"), ("site", "", "")])
            }),
            // The photos are done: only the clips wait.
            ("39-videos-to-organize", model(.noCard) {
                $0.overview = overview(cull: 0, bin: 480, kept: 6, videos: 120)
            }),
            ("38-project-folder-made", model(.noCard) {
                $0.overview = overview(cull: 486, videos: 120)
                $0.homeNote = t("home.project_made", ["folder": "2026-12-00-Lisbon"])
                $0.homeNoteFolder = "2026-12-00-Lisbon"
            }),
            // "Ask where to import" is on: below the main inbox, the projects that got files.
            ("48-home-projects", model(.noCard) {
                $0.overview = overview(cull: 120, videos: 36, projects: Array(homeProjects))
            }),
            // Long project names: the row keeps "Hide for now" on its line.
            ("48-home-projects-long-names", model(.noCard) {
                let long = JSONValue.parse("""
                    [{"folder": "2026-12-11-Lisbon-Commercial-Shoot-For-The-Tourism-Board-Day-Two",
                      "name": "2026-12-11-Lisbon-Commercial-Shoot-For-The-Tourism-Board-Day-Two",
                      "photos": 1486, "videos": 31, "last": "\(ISO8601DateFormatter().string(from: Date()))"}]
                    """).array
                $0.overview = overview(cull: 120, videos: 36, projects: long + [homeProjects[1]])
            }),
            // After "Hide for now": the row went, with Undo.
            ("48-home-project-done", model(.noCard) {
                $0.overview = overview(cull: 120, videos: 36, projects: [homeProjects[0]])
                $0.doneProject = homeProjects[1]
            }),
            // The main inbox is empty: the title is about the projects alone.
            ("48-home-projects-only", model(.noCard) {
                $0.overview = overview(cull: 0, bin: 480, kept: 6, projects: [homeProjects[0]])
            }),
        ]
    }
}
