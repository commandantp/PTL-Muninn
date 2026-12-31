import AppKit
import SwiftUI

/// The pictures and films of Muninn's landing page: the window's own screens and raven, drawn
/// with the made-up answers of a card any photographer could have, never a drive or a
/// folder of ours: a card from 4 December 2026 with 412 photos and 18 clips, a
/// "Working SSD" and a "Backup SSD", the projects Lisbon and Moorea. Nothing is read or
/// written but `folder`. `PTLMuninn --landing <folder>`; MUNINN_LANDING_ONLY="hero,inbox"
/// makes only those. Films are written as numbered pictures, 30 a second, in
/// `<folder>/frames/<name>/`, to be made into MP4 and WebM files.
extension Snapshots {
    static func landing(into folder: String) {
        let out = prepare(folder)
        Updates.shared.available = true
        Updates.shared.automatic = true
        Updates.shared.canCheck = true
        Updates.shared.version = "1.0.0"
        let only = (ProcessInfo.processInfo.environment["MUNINN_LANDING_ONLY"] ?? "")
            .split(separator: ",").map(String.init)
        func wanted(_ name: String) -> Bool { only.isEmpty || only.contains(name) }
        let size = RootView.usual
        let pace = 30.0

        func write(_ rep: NSBitmapImageRep?, _ url: URL) {
            guard let data = rep?.representation(using: .png, properties: [:]) else { return }
            try? data.write(to: url)
        }
        func still(_ name: String, _ model: AppModel, at time: Double = 0.4) {
            write(draw(RootView(model: model, still: time, fixed: size), size: size),
                  out.appendingPathComponent(name + ".png"))
            print(name + ".png")
        }
        /// A film, picture by picture, on its own clock.
        func frames(_ name: String, seconds: Double, _ frame: (Double) -> RootView) {
            let dir = out.appendingPathComponent("frames").appendingPathComponent(name)
            try? FileManager.default.removeItem(at: dir)
            try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
            let count = Int((seconds * pace).rounded())
            for i in 0..<count {
                write(draw(frame(Double(i) / pace), wait: 0.03, size: size),
                      dir.appendingPathComponent(String(format: "%05d.png", i)))
            }
            print("frames/\(name): \(count) pictures")
        }
        /// Once, at the first picture at or after `time`.
        var done = Set<String>()
        func at(_ key: String, _ t: Double, _ time: Double, _ work: () -> Void) {
            if t >= time, !done.contains(key) {
                done.insert(key)
                work()
            }
        }
        /// A new stage on the film's clock, its dice fixed, no feather, Huginn's memory apart.
        func stage() -> RavenStage {
            let s = RavenStage()
            s.filmTime = 0
            s.dice = Dice(seed: 7)
            s.featherChance = 0
            let store = UserDefaults(suiteName: "muninn-landing")!
            store.removePersistentDomain(forName: "muninn-landing")
            s.ledger = DuetLedger(store: store)
            return s
        }
        func root(_ model: AppModel, _ s: RavenStage, still: Double? = nil) -> RootView {
            RootView(model: model, still: still, fixed: size, stage: s)
        }

        // ---- the screens ---------------------------------------------------------------

        if wanted("new-card") { still("new-card", Shoot.model(.card)) }
        if wanted("where") {
            still("where", Shoot.model(.question) {
                $0.settings = Shoot.settings(askWhere: true)
                $0.plan = Shoot.plan(needs: Shoot.whereNeed(Shoot.projects[0]))
                $0.whereChoice = Shoot.projects[0]["folder"].string
            })
        }
        if wanted("which-project") {
            still("which-project", Shoot.model(.pick) {
                $0.settings = Shoot.settings(askWhere: true)
                $0.projects = Shoot.projects
                $0.picked = Shoot.projects[1]
            })
        }
        if wanted("new-project") {
            still("new-project", Shoot.model(.project) {
                $0.settings = Shoot.settings(template: true)
                $0.projectWord = "Moorea"
                $0.projectMonth = "2026-12"
                $0.projectDay = 4
                $0.projectValues = ["client": "CoralGardeners"]
                $0.projectShown = Shoot.newProject
            })
        }
        if wanted("inbox") {
            still("inbox", Shoot.model(.noCard) {
                $0.settings = Shoot.settings(askWhere: true)
                $0.overview = Shoot.overview(cull: 236, videos: 12, projects: Shoot.homeProjects)
            })
        }

        // ---- the import, from the card going in to "Safe to format" ---------------------

        if wanted("hero") {
            let waiting = Shoot.model(.noCard) { $0.overview = Shoot.overview(cull: 0, imports: 0) }
            let reading = Shoot.model(.reading) { $0.readTotal = Shoot.cardFiles }
            let card = Shoot.model(.card)
            let clicked = Shoot.model(.card) {
                $0.working = true
                $0.busy = "clean_import"
            }
            // "Ask where to import", on as the app comes: the project of the last import
            // is chosen already, and its button pressed.
            let lisbon = Shoot.projects[0]
            func asking(_ pressed: Bool) -> AppModel {
                Shoot.model(.question) {
                    $0.plan = Shoot.plan(needs: Shoot.whereNeed(lisbon))
                    $0.whereChoice = lisbon["folder"].string
                    $0.working = pressed
                    $0.busy = pressed ? "import" : ""
                }
            }
            let question = asking(false), answered = asking(true)
            let importing = Shoot.model(.running) { $0.runIsOfPlan = true }
            let backingUp = Shoot.model(.running) {
                $0.mode = "field_backup"
                $0.copyTo("backup")
                $0.runIsOfPlan = true
                $0.plan = JSONValue.parse("""
                    {"plan_id": "plan-2", "ready": true, "needs": [],
                     "summary": {"photos": \(Shoot.photos), "videos": \(Shoot.clips), "files": \(Shoot.cardFiles)}}
                    """)
                // A copy that follows another starts its own bar, as in the window.
                $0.transfer = 1
            }
            let safe = Shoot.safeDone(into: lisbon)
            let s = stage()
            let importFlight = BarFlight(), backupFlight = BarFlight()
            let cardIn = 1.0, cardShown = 2.6, click = 4.6, asked = 5.0, answer = 7.0
            let copyStart = 7.4, importLength = 6.0
            // "Always": the copy of the card to the backup drive starts as the import ends,
            // on the same screen (`AppModel.carryOut`).
            let backupStart = copyStart + importLength + 0.35, backupLength = 3.6
            let doneAt = backupStart + backupLength + 0.35
            let end = doneAt + safe.landingLength + 4.0
            frames("hero", seconds: end) { t in
                s.filmTime = t
                if t < cardIn { return root(waiting, s) }
                if t < cardShown {
                    at("in", t, cardIn) { s.screenChanged(from: .noCard, to: .reading, .init()) }
                    let since = s.act?.since ?? cardIn
                    s.filmOrbitTime = t - since
                    reading.readDone = Int(min(Double(Shoot.cardFiles), (t - cardIn) * 320))
                    return root(reading, s, still: (t - since) / OrbitPath.period)
                }
                if t < asked {
                    at("card", t, cardShown) { s.screenChanged(from: .reading, to: .card, .init()) }
                    return root(t < click ? card : clicked, s)
                }
                if t < copyStart {
                    at("where", t, asked) { s.screenChanged(from: .card, to: .question, .init()) }
                    return root(t < answer ? question : answered, s)
                }
                if t < backupStart {
                    at("copy", t, copyStart) { s.screenChanged(from: .question, to: .running, .init()) }
                    importing.progress = Shoot.importProgress(t - copyStart, length: importLength)
                    return RootView(model: importing, still: t, fixed: size, filmFlight: importFlight, stage: s)
                }
                if t < doneAt {
                    backingUp.progress = Shoot.backupProgress(t - backupStart, length: backupLength)
                    return RootView(model: backingUp, still: t, fixed: size, filmFlight: backupFlight, stage: s)
                }
                at("done", t, doneAt) {
                    // Huginn is an easter egg, never on the page: Muninn lands alone.
                    s.screenChanged(from: .running, to: .done, .init(
                        spot: RavenSpot.lastSeen, duetEligible: false, outcome: safe.doneOutcome))
                }
                return root(safe, s)
            }
        }

        // ---- optional: all caught up, the eject, the welcome, the raven alone -------------

        if wanted("all-caught-up") {
            let inbox = Shoot.model(.noCard) {
                $0.overview = Shoot.overview(cull: 0, bin: 398, kept: 14)
                $0.homeNote = t("home.cleared", ["n": 398, "folder": "To delete"])
            }
            let s = stage()
            frames("all-caught-up", seconds: 3.4) { t in
                s.filmTime = t
                at("cleared", t, 0.4) { s.filmCleared(finished: true, hid: false) }
                return root(inbox, s)
            }
        }
        if wanted("eject-home") {
            let safe = Shoot.safeDone()
            let after = Shoot.model(.noCard) {
                $0.overview = Shoot.overview(cull: Shoot.photos, videos: Shoot.clips)
            }
            let s = stage()
            frames("eject-home", seconds: 3.0) { t in
                s.filmTime = t
                if t < 0.6 { return root(safe, s) }
                at("eject", t, 0.6) {
                    s.screenChanged(from: .done, to: .noCard, .init(ejected: true, outcome: safe.doneOutcome))
                }
                return root(after, s)
            }
        }
        if wanted("welcome-raven") {
            // From just before he lands on the drive to the rune glowing in the card again:
            // the head turned to you and the blink (WelcomeRavenFlight), 2.3 to 6.1 s.
            let welcome = Shoot.model(.welcome)
            frames("welcome-raven", seconds: 3.8) { t in
                RootView(model: welcome, still: (2.3 + t) / WelcomeFilm.length, fixed: size)
            }
        }
        if wanted("raven-perched") {
            ravenAlone(into: out)
        }
    }

    /// The raven standing as on the done screen's card, alone on a clear background, two
    /// pixels a point; and the moment after he lands (his head turned to you, a blink) as
    /// numbered pictures with their clear background, for a WebM with alpha.
    private static func ravenAlone(into out: URL) {
        let box = CGSize(width: 680, height: 640)
        let card = CGRect(x: 80, y: 580, width: 600 * 580 / 780, height: 600)
        let landing = RavenLanding(from: CGPoint(x: box.width + 200, y: 0), card: card, outcome: .verified)
        func picture(_ pose: RavenPose) -> CGImage? {
            let renderer = ImageRenderer(content: RavenFigure(pose: pose)
                .frame(width: box.width, height: box.height))
            renderer.scale = 2
            renderer.isOpaque = false
            return renderer.cgImage
        }
        func png(_ image: CGImage?, _ url: URL) {
            guard let image else { return }
            let rep = NSBitmapImageRep(cgImage: image)
            try? rep.representation(using: .png, properties: [:])?.write(to: url)
        }
        // Standing, as after the landing, when he has looked at you.
        png(trimmed(picture(landing.pose(landing.arrive + 0.75))), out.appendingPathComponent("raven-perched.png"))
        print("raven-perched.png")
        let dir = out.appendingPathComponent("frames").appendingPathComponent("raven-perched")
        try? FileManager.default.removeItem(at: dir)
        try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        let from = landing.arrive + 0.2, count = 54
        for i in 0..<count {
            png(picture(landing.pose(from + Double(i) / 30)),
                dir.appendingPathComponent(String(format: "%05d.png", i)))
        }
        print("frames/raven-perched: \(count) pictures")
    }

    /// The picture cut to what is drawn in it, with a little room round it.
    private static func trimmed(_ image: CGImage?) -> CGImage? {
        guard let image,
              let context = CGContext(data: nil, width: image.width, height: image.height,
                                      bitsPerComponent: 8, bytesPerRow: image.width * 4,
                                      space: CGColorSpace(name: CGColorSpace.sRGB)!,
                                      bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue),
              let raw = context.data else { return image }
        context.draw(image, in: CGRect(x: 0, y: 0, width: image.width, height: image.height))
        let bytes = raw.assumingMemoryBound(to: UInt8.self)
        // Rows from the top, as `cropping` counts them.
        var minX = image.width, minY = image.height, maxX = -1, maxY = -1
        for y in 0..<image.height {
            for x in 0..<image.width where bytes[y * image.width * 4 + x * 4 + 3] > 8 {
                minX = min(minX, x); maxX = max(maxX, x)
                minY = min(minY, y); maxY = max(maxY, y)
            }
        }
        guard maxX >= minX else { return image }
        let room = 8
        let rect = CGRect(x: max(minX - room, 0), y: max(minY - room, 0),
                          width: min(maxX + room, image.width - 1) - max(minX - room, 0) + 1,
                          height: min(maxY + room, image.height - 1) - max(minY - room, 0) + 1)
        return image.cropping(to: rect)
    }
}

/// The landing page's card and drives: made up, the same in every picture and film.
@MainActor
private enum Shoot {
    /// Not "Photo SSD": Muninn is not for photos only (Pierre). In French "SSD de travail".
    static var working: String { L10n.shared.language == "fr" ? "SSD de travail" : "Working SSD" }
    static let backup = "Backup SSD"
    static let workingFree = 1_620_000_000_000, backupFree = 1_310_000_000_000
    /// A card named "Camera card" (no brand on the page: Pierre), which the engine calls by
    /// its own name: 412 raw photos and 18 clips from 4 December 2026, each clip with its
    /// M01.XML.
    static let photos = 412, clips = 18
    static let photoBytes = 412 * 33_500_000, clipBytes = 18 * 522_000_000
    static let importFiles = photos + clips, cardFiles = photos + 2 * clips
    static let importBytes = photoBytes + clipBytes, cardBytes = importBytes + 18 * 6_000

    static func model(_ screen: AppModel.Screen, _ fill: (AppModel) -> Void = { _ in }) -> AppModel {
        let m = AppModel()
        m.remember = false
        m.drives = drives
        m.scan = scan
        m.plan = plan(needs: "[]")
        m.room = room
        m.settings = settings()
        m.dataDir = "/Users/you/Library/Application Support/PTL Muninn"
        fill(m)
        m.screen = screen
        return m
    }

    static let drives = JSONValue.parse("""
        [{"role": "working", "name": "\(working)", "connected": true, "free": \(workingFree)},
         {"role": "backup", "name": "\(backup)", "connected": true, "free": \(backupFree)}]
        """).array

    static let scan = JSONValue.parse("""
        {"scan_id": "scan-1", "label": "Camera card", "files": \(cardFiles), "photos": \(photos),
         "videos": \(clips), "bytes": \(cardBytes), "from": "2026-12-04", "to": "2026-12-04",
         "source": {"root": "/Volumes/Camera card"}}
        """)

    static let room = JSONValue.parse("""
        {"drives": [
          {"role": "working", "name": "\(working)", "connected": true, "free": \(workingFree),
           "ways": {"clean_import": {"needed": \(importBytes), "fits": true},
                    "field_backup": {"needed": \(cardBytes), "fits": true}}},
          {"role": "backup", "name": "\(backup)", "connected": true, "free": \(backupFree),
           "ways": {"card_copy": {"needed": \(cardBytes), "fits": true}}}]}
        """)

    static func plan(needs: String) -> JSONValue {
        JSONValue.parse("""
            {"plan_id": "plan-1", "ready": false, "dest_root": "/Volumes/\(working)",
             "dest_volume": {"name": "\(working)"}, "needs": \(needs), "summary":
            {"photos_new": \(photos), "videos_new": \(clips), "photo_shots_with_marks": 9,
             "already_imported": 0, "old_left_out": 0, "blocked": 0, "files_to_copy": \(importFiles),
             "bytes_to_copy": \(importBytes), "sidecars": 0,
             "by_kind": {"photo": {"new": \(photos), "with_marks": 9, "already_imported": 0, "old_left_out": 0,
                                    "seen_not_kept": 0, "lost_track": 0, "changed": 0, "unreadable": 0},
                          "video": {"new": \(clips), "with_marks": 0, "already_imported": 0, "old_left_out": 0,
                                    "seen_not_kept": 0, "lost_track": 0, "changed": 0, "unreadable": 0}},
             "photos_on_card": \(photos), "videos_on_card": \(clips), "files_coming": \(importFiles),
             "files_coming_with_old": \(importFiles),
             "coming": {"photos": \(photos), "videos": \(clips), "sidecars": 0, "files": \(importFiles)},
             "coming_with_old": {"photos": \(photos), "videos": \(clips), "sidecars": 0, "files": \(importFiles)},
             "from": "2026-12-04", "to": "2026-12-04"}}
            """)
    }

    /// The settings as they come ("Ask where to import" on, decision 56), with the two
    /// drives, the copy of the card made "always", and a project folder named by its day:
    /// "2026-12-04 Lisbon". `template`: the folder of the landing page's example, inside
    /// the folder of its year, with a client.
    static func settings(askWhere: Bool = true, template: Bool = false) -> JSONValue {
        let pattern = template ? "{yyyy}/{yy}{mm}{dd}-{client}-{project}" : "{yyyy}-{mm}-{dd} {project}"
        let words = template ? #"[{"name": "client", "example": "Client"}]"# : "[]"
        return JSONValue.parse("""
            {"working_drive": {"name": "\(working)", "uuid": "5D3A"},
             "backup_drive": {"name": "\(backup)", "uuid": "8B21"},
             "import": {"backup_card": "always", "backup_layout": "card", "old_photos": "ask",
                        "ask_where": \(askWhere), "project_photos": "inbox"},
             "picks": {"stars_min": 1, "color_labels": true, "lightroom_flag": true,
                       "protected_in_camera": true},
             "folders": {"inbox": "Photos Inbox", "to_cull": "To Cull", "to_import": "To Import",
                         "videos_inbox": "Videos Inbox", "to_organize": "To Organize",
                         "day_folder": "{yyyy}-{mm}-{dd}",
                         "project_folders": true, "month_folder": "\(pattern)",
                         "lightroom": "Photos/RAW", "project_videos": "Videos",
                         "project_extra": ["Exports", "Project Files"], "project_words": \(words),
                         "card_backups": "Card Backups",
                         "card_backup_folder": "{yyyy}-{mm}-{dd} {card_name}"},
             "names": {"rename_photos": true, "photo": "{yyyymmdd}-{current_filename}",
                       "rename_videos": true, "video": "{yyyymmdd}-{current_filename}",
                       "keep_clip_xml": false},
             "video_cameras": {"mode": "per_camera"}}
            """)
    }

    /// Today at 18:40, as the engine writes a time.
    static var evening: String {
        let day = Calendar.current.date(bySettingHour: 18, minute: 40, second: 0, of: Date()) ?? Date()
        return ISO8601DateFormatter().string(from: day)
    }

    /// The project folders on the working drive, the last one used first: an earlier card
    /// of the same shoot went into Lisbon today.
    static var projects: [JSONValue] {
        JSONValue.parse("""
            [{"folder": "2026-12-04 Lisbon", "name": "2026-12-04 Lisbon", "layout": "template",
              "photos": "Photos Inbox/To Cull", "inbox": "Photos Inbox", "videos": "Videos", "new": [], "last_import": "\(evening)"},
             {"folder": "2026-11-18 Moorea", "name": "2026-11-18 Moorea", "layout": "template",
              "photos": "Photos Inbox/To Cull", "inbox": "Photos Inbox", "videos": "Videos", "new": [],
              "last_import": "2026-11-21T19:10:00+00:00"},
             {"folder": "2026-10-02 Kyoto", "name": "2026-10-02 Kyoto", "layout": "template",
              "photos": "Photos Inbox/To Cull", "inbox": "Photos Inbox", "videos": "Videos", "new": [],
              "last_import": "2026-10-06T08:30:00+00:00"},
             {"folder": "2026-09-12 Iceland", "name": "2026-09-12 Iceland", "layout": "template",
              "photos": "Photos Inbox/To Cull", "inbox": "Photos Inbox", "videos": "Videos", "new": [],
              "last_import": "2026-09-16T21:00:00+00:00"}]
            """).array
    }

    /// The projects of the home screen with files waiting.
    static var homeProjects: [JSONValue] {
        JSONValue.parse("""
            [{"folder": "2026-12-04 Lisbon", "name": "2026-12-04 Lisbon", "photos": 824, "videos": 36,
              "last": "\(evening)"},
             {"folder": "2026-11-18 Moorea", "name": "2026-11-18 Moorea", "photos": 1284, "videos": 46,
              "last": "2026-11-21T19:10:00+00:00"}]
            """).array
    }

    static func whereNeed(_ project: JSONValue) -> String {
        let shown = String(data: try! JSONSerialization.data(withJSONObject: project.any), encoding: .utf8)!
        return #"[{"type": "where", "choice": "\#(project["folder"].string)", "project": \#(shown)}]"#
    }

    /// The engine's own answer for that folder on 4 December 2026 (`project_folder`, asked
    /// in a scratch folder with these settings).
    static let newProject = JSONValue.parse("""
        {"name": "2026/261204-CoralGardeners-Moorea", "month": "2026-12", "root": "/Volumes/\(working)",
         "months": ["2026-06", "2026-07", "2026-08", "2026-09", "2026-10", "2026-11", "2026-12",
                    "2027-01", "2027-02", "2027-03"],
         "day": 4, "days": 31, "exists": false, "existing": [],
         "subfolders": ["2026/261204-CoralGardeners-Moorea/Photos/RAW", "2026/261204-CoralGardeners-Moorea/Videos",
                        "2026/261204-CoralGardeners-Moorea/Exports", "2026/261204-CoralGardeners-Moorea/Project Files"],
         "words": [{"name": "client", "example": "Client", "value": "CoralGardeners"}], "created": false}
        """)

    /// What the engine answers to `overview` with no card in.
    static func overview(cull: Int, bin: Int = 0, kept: Int = 0, imports: Int = 1, videos: Int = 0,
                         projects: [JSONValue] = []) -> JSONValue {
        let rows = String(data: try! JSONSerialization.data(withJSONObject: projects.map(\.any)),
                          encoding: .utf8)!
        return JSONValue.parse("""
            {"working": {"name": "\(working)", "connected": true, "problem_code": "",
                         "root": "/Volumes/\(working)"},
             "moved": null,
             "inbox": {"path": "Photos Inbox", "photos": \(cull), "videos": 0, "folders": [
                {"key": "to_cull", "path": "Photos Inbox/To Cull", "photos": \(cull), "videos": 0,
                 "others": 0, "from": "\(cull > 0 ? "2026-11-28" : "")", "to": "\(cull > 0 ? "2026-12-02" : "")"},
                {"key": "to_import", "path": "Photos Inbox/To Import", "photos": 0, "videos": 0,
                 "others": 0, "from": "", "to": ""},
                {"key": "to_delete", "path": "Photos Inbox/To delete", "photos": \(bin), "videos": 0,
                 "others": 0, "from": "", "to": ""}]},
             "videos_inbox": {"path": "Videos Inbox/To Organize", "photos": 0, "videos": \(videos),
                              "others": 0, "from": "\(videos > 0 ? "2026-11-28" : "")",
                              "to": "\(videos > 0 ? "2026-12-04" : "")"},
             "sorted": {"imports": \(imports), "open": \(cull > 0), "waiting": \(cull),
                        "kept": \(kept), "cleared": \(bin), "missing": 0, "videos": 1,
                        "folders": \(kept > 0 ? "[{\"path\": \"2026-11-18 Moorea/Photos/RAW\", \"photos\": \(kept)}]" : "[]")},
             "projects": \(rows)}
            """)
    }

    /// The import done, the copy of the card to the backup drive after it, both checked:
    /// safe to format. `into`: a project the import went into, whose own folders got the
    /// photos and the clips; otherwise the main inbox.
    static func safeDone(into project: JSONValue = .null) -> AppModel {
        let into = project["folder"].string
        let photoFolder = into.isEmpty ? "Photos Inbox/To Cull" : "\(into)/\(project["photos"].string)"
        let clipFolder = into.isEmpty ? "Videos Inbox/To Organize" : "\(into)/\(project["videos"].string)"
        return model(.done) {
            $0.before = JSONValue.parse("""
                {"id": 3, "kind": "clean_import", "to": "working", "into": "\(into)", "state": "completed",
                 "files": \(importFiles), "done": \(importFiles), "failed": 0, "left": 0,
                 "card_copy": {"wanted": "always", "name": "\(backup)", "connected": true, "problem_code": ""},
                 "folders": [{"root": "/Volumes/\(working)", "path": "\(photoFolder)",
                              "photos": \(photos), "videos": 0, "files": \(photos)},
                             {"root": "/Volumes/\(working)", "path": "\(clipFolder)",
                              "photos": 0, "videos": \(clips), "files": \(clips)}]}
                """)
            $0.result = JSONValue.parse("""
                {"id": 4, "kind": "field_backup", "to": "backup", "state": "completed",
                 "files": \(cardFiles), "done": \(cardFiles), "failed": 0, "left": 0, "card_copy": null,
                 "folders": [{"root": "/Volumes/\(backup)", "path": "Card Backups/2026-12-04 Camera card",
                              "photos": \(photos), "videos": \(clips), "files": \(cardFiles)}]}
                """)
            $0.mode = "field_backup"
            $0.copyTo("backup")
            $0.safe = JSONValue.parse("""
                {"safe": true, "copies": 2, "why": [],
                 "counts": {"not_kept": 0, "no_second_copy": 0, "backup_away": 0, "quick_look": 0},
                 "places": [{"role": "working", "name": "\(working)", "connected": true,
                             "files": \(importFiles), "of": \(importFiles)},
                            {"role": "backup", "name": "\(backup)", "connected": true,
                             "files": \(importFiles), "of": \(importFiles)}],
                 "reasons": []}
                """)
        }
    }

    /// What the engine says while the import copies: each file copied, read back and
    /// compared, then named (`Engine._run_items`), every 80 ms, the photos then the clips.
    static func importProgress(_ t: Double, length: Double) -> JSONValue {
        let said = min(max(floor(t / 0.08) * 0.08 / length, 0), 1)
        let photoShare = Double(photoBytes) / Double(importBytes)
        let files = said <= photoShare
            ? Int(said / photoShare * Double(photos))
            : photos + Int((said - photoShare) / (1 - photoShare) * Double(clips))
        let file = files < photos
            ? String(format: "DCIM/100PHOTO/IMG_%04d.DNG", 4211 + files)
            : String(format: "PRIVATE/M4ROOT/CLIP/C%04d.MP4", 37 + min(files - photos, clips - 1))
        return progress(phase(t), file: file, files: files, total: importFiles,
                        bytes: Int(said * Double(importBytes)), of: importBytes)
    }

    /// The same for the card copied as it is to the backup drive.
    static func backupProgress(_ t: Double, length: Double) -> JSONValue {
        let said = min(max(floor(t / 0.08) * 0.08 / length, 0), 1)
        let photoShare = Double(photoBytes) / Double(cardBytes)
        let files = said <= photoShare
            ? Int(said / photoShare * Double(photos))
            : photos + Int((said - photoShare) / (1 - photoShare) * Double(2 * clips))
        let clip = 37 + min((files - photos) / 2, clips - 1)
        let file = files < photos
            ? String(format: "DCIM/100PHOTO/IMG_%04d.DNG", 4211 + files)
            : String(format: (files - photos) % 2 == 0 ? "PRIVATE/M4ROOT/CLIP/C%04d.MP4"
                                                       : "PRIVATE/M4ROOT/CLIP/C%04dM01.XML", clip)
        return progress(phase(t), file: file, files: files, total: cardFiles,
                        bytes: Int(said * Double(cardBytes)), of: cardBytes)
    }

    private static func phase(_ t: Double) -> String { ["copy", "check", "name"][Int(t / 0.6) % 3] }

    private static func progress(_ phase: String, file: String, files: Int, total: Int,
                                 bytes: Int, of all: Int) -> JSONValue {
        JSONValue.parse("""
            {"phase": "\(phase)", "file": "\(file)", "files_done": \(files), "files_total": \(total),
             "bytes_done": \(bytes), "bytes_total": \(all)}
            """)
    }
}

extension AppModel {
    /// How long the done screen's raven takes to land, for a film to hold after it.
    var landingLength: Double { doneOutcome.celebrates ? 2.45 : 2.15 }
}
