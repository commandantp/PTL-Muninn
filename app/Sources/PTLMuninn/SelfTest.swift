import Foundation

/// Drives the very model the window uses, with no window. For trials on scratch folders:
///
///     MUNINN_DATA_DIR=/tmp/data PTLMuninn --selftest --card /tmp/card --do clean_import
///
/// A first start, as a new person meets it (welcome, the drives, the files and folders):
///
///     ... --selftest --welcome --working /tmp/work --backup-drive /tmp/backup --card /tmp/card
///
/// `--backup-drive F` sets the backup drive and `--backup-card ask|always|never` what
/// happens after an import, and `--cameras MODE` the camera folders. After `--do ...`, `--card-copy`
/// clicks "Copy the card" on the done screen; with `always` the copy starts by itself.
///
/// The screens with no card in, on a setup that was imported to before:
///
///     ... --selftest --home [--clear] [--new-project WORD [--month YYYY-MM] [--day D]] [--trial-volume NAME]
///
/// `--home` leaves a connected card alone and says what the inbox holds. `--clear`
/// does "Clear the rest". `--new-project` makes a project folder as the button does,
/// then asks for the same one again, which must be refused. With `--card` and no
/// `--home`, the folder is made from the first screen the card leads to (the question
/// about the working drive, or the card screen), and the window must come back to it.
///
/// A card pulled out while it is on screen: `--pull-card` waits on the card screen, or
/// on the done screen after `--do`, until the card's folder is gone, and the window must
/// then show the inbox. Whoever runs the trial renames the scratch folder; the trial
/// never touches it. `--pull-card eject` presses "Eject card" once the folder is gone,
/// and `--pull-card settings` has the settings open meanwhile and closes them after.
/// `--pull-card project` has "New project folder" open meanwhile: it must stay open, and
/// "Back" must then lead to the inbox, not to a card that is gone.
///
/// `--eject` presses "Eject card" on the done screen, for a card that is the disk image
/// named with `--trial-volume` only.
///
/// `--compare` clicks "Compare" on the card screen, for the files the working drive
/// already held: it reads the card and the working drive and writes on neither, and it
/// needs MUNINN_DATA_DIR, so that a trial never changes a real ledger. With
/// `--cancel-after N` it is stopped after N files.
///
/// `--new-history` presses "Start with a new history" when the import history does not
/// open. The data folder in use is always said. To try the move of the data (decision 60),
/// start it with HOME set to a scratch folder and no MUNINN_DATA_DIR.
///
/// Without `--do` it only reads and plans. With `--do` it refuses any drive under
/// /Volumes unless that volume is named with `--trial-volume` (a disk image made for it).
@MainActor
enum SelfTest {
    static func run(_ args: [String]) async -> Int32 {
        func value(_ flag: String) -> String? {
            guard let i = args.firstIndex(of: flag), i + 1 < args.count else { return nil }
            return args[i + 1]
        }
        let model = AppModel()
        model.remember = false
        model.cardFolder = value("--card")
        model.ignoreCards = args.contains("--home")
        let cancelAfter = value("--cancel-after").flatMap { Int($0) }
        model.start(skipWelcome: !args.contains("--welcome"))
        await settle(model)
        if model.screen == .welcome {
            say("welcome screen")
            model.finishWelcome()
            try? await Task.sleep(nanoseconds: 200_000_000)
            await settle(model)
        }
        if model.screen == .settings, model.firstSetup {
            func issues() -> [String] {
                model.shown["issues"].array.map { $0["field"].string + " " + $0["code"].string }
            }
            say("setup needed, screen \(model.setupStep) of 2: the drives")
            say("before any choice: can continue \(model.drivesChosen), issues \(issues())")
            // What a person does on this screen: choose a folder for each drive.
            if let folder = value("--working") { model.draft.working = DriveChoice(path: folder) }
            if let folder = value("--backup-drive") { model.draft.backup = DriveChoice(path: folder) }
            if let wanted = value("--backup-card") { model.draft.backupCard = wanted }
            model.draftChanged()
            try? await Task.sleep(nanoseconds: 900_000_000)
            say("drives: working \(model.draft.working.label), backup \(model.draft.backup.label), "
                + "copy the card: \(model.draft.backupCard), issues \(issues())")
            guard model.drivesChosen else { return fail(model, "the drives cannot be continued from") }
            model.setupStep = 2
            say("setup, screen \(model.setupStep) of 2: file and folder structure")
            if let mode = value("--cameras") {
                model.draft.cameraFolders = mode
                model.draftChanged()
                try? await Task.sleep(nanoseconds: 900_000_000)
            }
            say("camera folders: \(model.draft.cameraFolders), issues \(issues())")
            say("example photo: " + model.shown["layout"]["photo"].string)
            say("example video: " + model.shown["layout"]["video"].string)
            guard model.canSave else { return fail(model, "the setup cannot be saved") }
            model.saveSettings()
            try? await Task.sleep(nanoseconds: 200_000_000)
            await settle(model)
        }
        if model.screen == .question, model.need["type"].string == "learn_drive" {
            say("the drive has \(model.need["folders"].int) folders Muninn has not read: "
                + (args.contains("--learn") ? "reading them" : "skipped"))
            // This screen asks one thing: no project folder is made from it.
            say("on question: new project folder offered \(model.offersProject)")
            if args.contains("--learn") { model.learn() } else { model.skipLearn() }
            try? await Task.sleep(nanoseconds: 200_000_000)
            await settle(model)
        }
        if let word = value("--new-project"), !args.contains("--home") {
            guard await projectWithCard(model, word: word, month: value("--month"),
                                        day: value("--day").flatMap { Int($0) }) else {
                return fail(model, "the project folder was not made from the card's screen")
            }
        }
        if model.screen == .failure, args.contains("--new-history") {
            say("failure: \(model.failureCode): \(model.failureTitle). \(model.failureSentence)")
            guard Failures.startsNewHistory(code: model.failureCode, details: model.failureDetails) else {
                return fail(model, "no new history is offered: " + model.message)
            }
            model.startNewHistory()
            try? await Task.sleep(nanoseconds: 200_000_000)
            await settle(model)
        }
        say("screen: \(model.screen)")
        say("data folder: \(model.dataDir)")
        if model.screen == .failure {
            // What the failure screen says, and what its technical details add.
            say("failure: \(model.failureCode): \(model.failureSentence)")
            let extra = Failures.extra(code: model.failureCode, details: model.failureDetails)
            if !extra.isEmpty { say(extra) }
            return fail(model, model.message)
        }
        if args.contains("--home") {
            return await home(model, args, trial: value("--trial-volume"))
        }
        guard model.screen == .card else { model.quit(); return 0 }

        let s = model.plan["summary"]
        say("card: \(model.scan["label"].string), \(model.scan["files"].int) files, "
            + "\(Words.bytes(model.scan["bytes"].double))")
        say("new: \(s["photos_new"].int) photos, \(s["videos_new"].int) videos; "
            + "already imported \(s["already_imported"].int); older \(s["old_left_out"].int); "
            + "unrecognised \(s["unrecognised"].int)")
        let photos = s["by_kind"]["photo"], videos = s["by_kind"]["video"]
        say("photos: \(photos["new"].int) new, \(photos["with_marks"].int) rated or marked, "
            + "\(photos["already_imported"].int) imported, \(photos["old_left_out"].int) older, "
            + "\(photos["seen_not_kept"].int) not kept")
        say("videos: \(videos["new"].int) new, \(videos["already_imported"].int) imported, "
            + "\(videos["old_left_out"].int) older, \(videos["seen_not_kept"].int) not kept")
        say("files coming: \(s["files_coming"].int), with the older ones \(s["files_coming_with_old"].int)")
        say("questions: \(model.plan["needs"].array.map { $0["type"].string })")
        say("destination: \(model.plan["dest_root"].string) (\(model.driveName))")
        say("safe copies: \(model.safe["copies"].int) of 2, safe: \(model.safe["safe"].bool), "
            + "\(reasons(model))")
        places(model)
        guard let action = value("--do") else {
            if args.contains("--compare") { return await compared(model, cancelAfter) }
            if args.contains("--pull-card") { return await pulled(model, value("--pull-card") ?? "") }
            model.quit()
            return 0
        }

        let dest = model.plan["dest_root"].string
        // A trial never writes to a drive by accident: a plain folder, or the one volume
        // named on the command line with --trial-volume.
        let allowed = value("--trial-volume").map { dest.hasPrefix("/Volumes/\($0)/") } ?? false
        guard ProcessInfo.processInfo.environment["MUNINN_DATA_DIR"] != nil,
              !dest.isEmpty, allowed || !dest.hasPrefix("/Volumes/") else {
            return fail(model, "--do is for scratch folders only: set MUNINN_DATA_DIR and use a "
                        + "setup whose working drive is a plain folder. Destination: \(dest)")
        }
        var cardCopy = args.contains("--card-copy")
        // The same rule for the backup drive, which a run may write to by itself when
        // the settings say "always": a plain folder, never a real drive.
        let backup = model.backupDrive["root"].string
        if !model.backupDrive.isNull {
            let trial = value("--trial-volume").map { (backup + "/").hasPrefix("/Volumes/\($0)/") } ?? false
            // A backup drive that is away could be plugged in during the trial: then
            // nothing may be set to copy to it.
            let quiet = !cardCopy && model.settings["import"]["backup_card"].string != "always"
            guard backup.isEmpty ? quiet : trial || !backup.hasPrefix("/Volumes/") else {
                return fail(model, "--do is for a backup drive that is a plain folder or the "
                            + "volume named with --trial-volume. Backup drive: "
                            + (backup.isEmpty ? model.backupName + ", not connected" : backup))
            }
        } else if cardCopy {
            return fail(model, "--card-copy needs a backup drive in the settings")
        }
        // The croak is counted, never heard: once for each operation that went well.
        var croaks = 0
        model.croak = { croaks += 1 }
        if !model.unfinishedRun.isNull {
            say("continuing run \(model.unfinishedRun["session"].int)")
            model.resume(model.unfinishedRun["session"].int)
        } else {
            model.choose(action)
        }
        var cancelSent = false
        var resumed = false
        var comebacks = 0
        var answeredPlan = ""
        var phases = Set<String>()
        let deadline = Date().addingTimeInterval(1800)
        while Date() < deadline {
            try? await Task.sleep(nanoseconds: 20_000_000)
            switch model.screen {
            case .question:
                let planID = model.plan["plan_id"].string
                if model.working || planID == answeredPlan { continue }
                answeredPlan = planID
                guard answer(model) else {
                    return fail(model, "no automatic answer for \(model.need["type"].string)")
                }
            case .running:
                phases.insert(model.progress["phase"].string)
                guard model.awake.works > 0 else { return fail(model, "the Mac could go to sleep during the copy") }
                if let n = cancelAfter, !cancelSent, model.progress["files_done"].int >= n {
                    cancelSent = true
                    say("cancel sent at \(model.progress["files_done"].int) of "
                        + "\(model.progress["files_total"].int) files")
                    model.cancel()
                }
            case .stopped:
                let r = model.result
                say("stopped: \(r["state"].string), \(r["done"].int) of \(r["files"].int) done, "
                    + "\(r["left"].int) left, reason: \(Sentences.stop(r, drive: model.driveName))")
                guard croaks == 0 else { return fail(model, "it croaked for a run that stopped") }
                guard await maySleep(model) else { return fail(model, "the Mac is kept awake after a run that stopped") }
                if cancelSent, !resumed {
                    resumed = true
                } else if args.contains("--resume-when-back"), comebacks < 3 {
                    // A drive was pulled: wait until its folder is there again, then continue.
                    comebacks += 1
                    say("waiting for \(dest) to come back")
                    while !FileManager.default.fileExists(atPath: dest), Date() < deadline {
                        try? await Task.sleep(nanoseconds: 200_000_000)
                    }
                    try? await Task.sleep(nanoseconds: 1_000_000_000)
                    say("it is back, continuing")
                } else {
                    return fail(model, "the run stopped by itself")
                }
                model.resume(r["id"].int)
            case .done:
                if model.working { continue }
                let r = model.result
                say("phases seen: \(phases.subtracting([""]).sorted())")
                // After an import followed by the copy of the card, the screen says both.
                for (what, run) in [("done", model.before), ("card copied", r)] where !run.isNull {
                    let name = model.before.isNull ? "done" : what
                    say("\(name): \(run["kind"].string) to the \(run["to"].string) drive, "
                        + "\(run["state"].string), \(run["done"].int) of \(run["files"].int) files, "
                        + "\(run["failed"].int) failed, receipt \(run["receipt"].string)")
                    for f in run["folders"].array {
                        say("folder: \(f["root"].string) / \(f["path"].string): \(f["photos"].int) photos, "
                            + "\(f["videos"].int) videos, \(f["files"].int) files")
                    }
                }
                let copy = r["card_copy"]
                say("copy of the card: " + (copy.isNull ? "not asked"
                    : "\(copy["wanted"].string), \(copy["name"].string) "
                        + (copy["connected"].bool ? "connected" : "not connected")))
                say("safe copies: \(model.safe["copies"].int) of 2, safe: \(model.safe["safe"].bool), "
                    + "\(reasons(model))")
                places(model)
                let earned = Croak.earned(by: [model.before, r], safe: model.safe) ? 1 : 0
                say("croaks: \(croaks)")
                guard croaks == earned else { return fail(model, "the croak should have come \(earned) times") }
                croaks = 0
                guard await maySleep(model) else { return fail(model, "the Mac is kept awake after the copy") }
                if cardCopy, model.before.isNull, !copy.isNull {
                    cardCopy = false
                    phases = []
                    say("clicking Copy the card: \(model.backupName)")
                    model.copyCard()
                    try? await Task.sleep(nanoseconds: 200_000_000)
                    while model.working { try? await Task.sleep(nanoseconds: 50_000_000) }
                    say("destination: \(model.plan["dest_root"].string) (\(model.targetName))")
                    continue
                }
                say("Huginn could come: \(DuetCheck.eligible(runs: [model.before, r], safe: model.safe))")
                if args.contains("--pull-card") { return await pulled(model, value("--pull-card") ?? "") }
                if args.contains("--eject") { return await ejected(model, trial: value("--trial-volume")) }
                model.quit()
                return r["failed"].int + model.before["failed"].int == 0 ? 0 : 1
            case .failure:
                return fail(model, model.message)
            default:
                break
            }
        }
        return fail(model, "timed out")
    }

    /// Nothing keeps the Mac awake once the work has ended.
    private static func maySleep(_ model: AppModel) async -> Bool {
        for _ in 0..<50 where model.awake.works > 0 { try? await Task.sleep(nanoseconds: 20_000_000) }
        return model.awake.works == 0
    }

    /// "Eject card" on the done screen, as a click does it: only for the disk image named
    /// with --trial-volume, never a real card. macOS must eject it, the window must count
    /// the eject (the raven goes home only then) and show the inbox.
    private static func ejected(_ model: AppModel, trial: String?) async -> Int32 {
        let root = model.scan["source"]["root"].string
        guard let trial, root == "/Volumes/\(trial)" || root.hasPrefix("/Volumes/\(trial)/") else {
            return fail(model, "--eject is for the disk image named with --trial-volume only. Card: \(root)")
        }
        let before = model.ejected
        model.ejectCard()
        try? await Task.sleep(nanoseconds: 500_000_000)
        let counted = model.ejected == before + 1
        say("eject: screen \(model.screen), counted: \(counted), "
            + "card still mounted: \(FileManager.default.fileExists(atPath: root))")
        model.quit()
        return counted && model.screen == .noCard ? 0 : 1
    }

    /// The card on screen is pulled out: the window has to go back to the inbox by itself,
    /// or when "Eject card" is pressed on a card that is already gone, or when the
    /// settings that were open are closed.
    /// "Compare" on the card screen, as a click does it, then what the window says.
    private static func compared(_ model: AppModel, _ cancelAfter: Int?) async -> Int32 {
        guard ProcessInfo.processInfo.environment["MUNINN_DATA_DIR"] != nil else {
            return fail(model, "--compare is for a scratch setup only: set MUNINN_DATA_DIR")
        }
        say("known by a quick look: \(model.quickLook), comparison offered: \(model.offersCompare)")
        guard model.offersCompare else { return fail(model, "nothing to compare") }
        model.compare()
        var cancelSent = false
        var seen = 0
        let deadline = Date().addingTimeInterval(1800)
        try? await Task.sleep(nanoseconds: 20_000_000)
        while model.screen == .comparing, Date() < deadline {
            seen = max(seen, model.progress["done"].int)
            if let n = cancelAfter, !cancelSent, model.progress["done"].int >= n {
                cancelSent = true
                say("cancel sent at \(model.progress["done"].int) of \(model.progress["total"].int)")
                model.cancel()
            }
            try? await Task.sleep(nanoseconds: 20_000_000)
        }
        say("screen: \(model.screen), progress seen up to \(seen)")
        if model.screen == .failure { return fail(model, model.message) }
        say("note: \(model.note.isEmpty ? "none" : model.note)")
        say("known by a quick look: \(model.quickLook), comparison offered: \(model.offersCompare)")
        if model.screen == .card {
            let s = model.plan["summary"]
            say("new: \(s["photos_new"].int) photos, already imported \(s["already_imported"].int)")
        }
        say("safe copies: \(model.safe["copies"].int) of 2, safe: \(model.safe["safe"].bool), "
            + "\(reasons(model))")
        places(model)
        model.quit()
        return 0
    }

    /// "New project folder" with a card in, as the button does it: asked from the screen
    /// the model is on, made, and the window must be back on that screen with its line.
    private static func projectWithCard(_ model: AppModel, word: String, month: String?,
                                        day: Int?) async -> Bool {
        guard ProcessInfo.processInfo.environment["MUNINN_DATA_DIR"] != nil else {
            say("--new-project is for a scratch setup only: set MUNINN_DATA_DIR")
            return false
        }
        func wait() async {
            try? await Task.sleep(nanoseconds: 200_000_000)
            while model.working { try? await Task.sleep(nanoseconds: 50_000_000) }
        }
        let from = model.screen
        say("on \(from): new project folder offered \(model.offersProject)")
        guard model.offersProject else { return false }
        model.askProject()
        await wait()
        guard model.screen == .project else { return false }
        let root = model.projectShown["root"].string
        guard !root.isEmpty, !root.hasPrefix("/Volumes/") else {
            say("--new-project is for scratch folders only. Working drive: \(root)")
            return false
        }
        model.projectWord = word
        if let month { model.projectMonth = month }
        if let day { model.projectDay = day }
        model.projectChanged()
        try? await Task.sleep(nanoseconds: 700_000_000)
        let p = model.projectShown
        say("project folder: \(p["name"].string) in \(p["month"].string), day \(p["day"].int) "
            + "of \(p["days"].int), taken \(p["exists"].bool), inside \(p["subfolders"].strings)")
        model.createProject()
        await wait()
        say("after create: screen \(model.screen), \(model.homeNote)")
        return model.screen == from && !model.homeNote.isEmpty
    }

    private static func pulled(_ model: AppModel, _ how: String) async -> Int32 {
        let root = model.scan["source"]["root"].string
        if how == "settings" {
            model.openSettings()
            try? await Task.sleep(nanoseconds: 200_000_000)
            await settle(model)
            say("screen: \(model.screen), opened from the card")
        }
        if how == "project" {
            model.askProject()
            try? await Task.sleep(nanoseconds: 200_000_000)
            await settle(model)
            say("screen: \(model.screen), opened from the card")
            guard model.screen == .project else { return fail(model, "New project folder did not open") }
        }
        say("waiting for the card to be pulled out: \(root)")
        let deadline = Date().addingTimeInterval(120)
        while FileManager.default.fileExists(atPath: root), Date() < deadline {
            try? await Task.sleep(nanoseconds: 50_000_000)
        }
        let gone = Date()
        say("the card is gone")
        if how == "eject" {
            say("pressing Eject card")
            model.ejectCard()
        }
        if how == "settings" {
            try? await Task.sleep(nanoseconds: 4_000_000_000)
            say("screen: \(model.screen), closing the settings")
            model.closeSettings()
        }
        if how == "project" {
            try? await Task.sleep(nanoseconds: 4_000_000_000)
            say("screen: \(model.screen), going back")
            guard model.screen == .project else {
                return fail(model, "New project folder was closed under the person's hands")
            }
            model.backFromProject()
        }
        while model.screen != .noCard, Date() < gone.addingTimeInterval(20) {
            try? await Task.sleep(nanoseconds: 50_000_000)
        }
        guard model.screen == .noCard else {
            return fail(model, "still on \(model.screen) after the card was pulled out")
        }
        say(String(format: "screen: noCard, %.1f s after the card went", Date().timeIntervalSince(gone)))
        for f in model.overview["inbox"]["folders"].array {
            say("inbox \(f["key"].string): \(f["photos"].int) photos")
        }
        say("eject note: \(model.note.isEmpty ? "none" : model.note)")
        // An eject macOS could not do is not counted: the raven does not go home for it.
        say("ejects counted: \(model.ejected)")
        model.quit()
        return 0
    }

    /// The screens with no card in: what the engine counted, then "Clear the rest" when
    /// it is asked for. It writes, so it is for scratch folders and the one trial
    /// volume only.
    private static func home(_ model: AppModel, _ args: [String], trial: String?) async -> Int32 {
        guard model.screen == .noCard else {
            return fail(model, "not on the screen with no card: \(model.screen)")
        }
        func tell() {
            let o = model.overview
            say("working drive: \(o["working"]["name"].string), connected \(o["working"]["connected"].bool)")
            for f in o["inbox"]["folders"].array {
                say("inbox \(f["key"].string): \(f["photos"].int) photos, \(f["videos"].int) videos, "
                    + "\(f["others"].int) others, \(f["from"].string) to \(f["to"].string)")
            }
            let s = o["sorted"]
            let clips = model.overview["videos_inbox"]
            say("videos inbox \(clips["path"].string): \(clips["videos"].int) videos, "
                + "\(clips["from"].string) to \(clips["to"].string)")
            say("sorted: \(s["imports"].int) imports, open \(s["open"].bool), \(s["waiting"].int) waiting, "
                + "\(s["kept"].int) kept, \(s["cleared"].int) cleared, \(s["missing"].int) missing")
            for f in s["folders"].array { say("kept in \(f["path"].string): \(f["photos"].int) photos") }
        }
        func wait() async {
            try? await Task.sleep(nanoseconds: 200_000_000)
            while model.working { try? await Task.sleep(nanoseconds: 50_000_000) }
        }
        /// A trial writes to a plain folder, or to the one volume named with --trial-volume.
        func scratch(_ root: String) -> Bool {
            let named = trial.map { (root + "/").hasPrefix("/Volumes/\($0)/") } ?? false
            return !root.isEmpty && (named || !root.hasPrefix("/Volumes/"))
        }
        tell()
        let working = model.overview["working"]["root"].string
        say("project folders: \(model.hasProjectFolders)")
        // "New project folder", as the button does it: asked, shown, made, and refused
        // when asked for again.
        if let i = args.firstIndex(of: "--new-project"), i + 1 < args.count {
            guard ProcessInfo.processInfo.environment["MUNINN_DATA_DIR"] != nil, scratch(working) else {
                return fail(model, "--new-project is for scratch folders only. Working drive: \(working)")
            }
            func shown() {
                let p = model.projectShown
                say("project folder: \(p["name"].string) in \(p["month"].string), day \(p["day"].int) "
                    + "of \(p["days"].int), taken \(p["exists"].bool), "
                    + "that month has \(p["existing"].strings), inside \(p["subfolders"].strings)")
            }
            for round in 1...2 {
                model.askProject()
                await wait()
                guard model.screen == .project else {
                    return fail(model, model.screen == .failure ? model.message : "no project screen")
                }
                model.projectWord = args[i + 1]
                if let m = args.firstIndex(of: "--month"), m + 1 < args.count { model.projectMonth = args[m + 1] }
                if let d = args.firstIndex(of: "--day"), d + 1 < args.count { model.projectDay = Int(args[d + 1]) ?? 0 }
                model.projectChanged()
                try? await Task.sleep(nanoseconds: 700_000_000)
                shown()
                model.createProject()
                await wait()
                if model.screen == .failure { return fail(model, model.message) }
                say(round == 1 ? "after create: screen \(model.screen), \(model.homeNote)"
                    : "asked for again: screen \(model.screen), taken \(model.projectShown["exists"].bool)")
                if round == 2 { model.backHome(); await wait() }
            }
        }
        guard args.contains("--clear") else { model.quit(); return 0 }
        guard ProcessInfo.processInfo.environment["MUNINN_DATA_DIR"] != nil, scratch(working) else {
            return fail(model, "--clear is for scratch folders only. Working drive: \(working)")
        }
        model.askClear()
        await wait()
        guard model.screen == .clear else { return fail(model, "no question before clearing") }
        say("screen: clear, asks before moving")
        model.clearRest()
        await wait()
        if model.screen == .failure { return fail(model, model.message) }
        say("after clear: \(model.homeNote)")
        tell()
        model.quit()
        return 0
    }

    /// The answers a trial gives: where the window chose already (or `--into <folder>`,
    /// "" for the main inbox), not culled, older photos left out.
    private static func answer(_ model: AppModel) -> Bool {
        let need = model.need
        say("question: \(need["type"].string) \(need["month"].string)")
        switch need["type"].string {
        case "where":
            let args = CommandLine.arguments
            let given = args.firstIndex(of: "--into").flatMap { $0 + 1 < args.count ? args[$0 + 1] : nil }
            let folder = given ?? model.whereChoice
            say("  into: \(folder.isEmpty ? "the main inbox" : folder)")
            model.answerWhere(folder)
        case "already_culled": model.answerCulled(CommandLine.arguments.contains("--culled"))
        case "old_photos":
            say("  \(need["count"].int) earlier shots over \(need["days"].array.count) day rows, "
                + "\(need["known_on_drive"].int) known on the drive")
            model.answerOld(include: CommandLine.arguments.contains("--include-old"))
        default: return false
        }
        return true
    }

    /// What each drive holds of the card, as the Safe copies box draws it.
    private static func places(_ model: AppModel) {
        for p in model.safe["places"].array {
            say("drive: \(p["name"].string) (\(p["role"].string)), "
                + "\(p["connected"].bool ? "connected" : "not connected"), "
                + "\(p["files"].int) of \(p["of"].int)")
        }
    }

    /// The reasons as the window words them, from the engine's codes.
    private static func reasons(_ model: AppModel) -> [String] {
        let why = model.safe["why"]
        let notKept = model.safe["counts"]["not_kept"].int
        let backup = model.backupDrive.isNull ? "" : model.backupName
        return model.safe["reasons"].strings.enumerated().map { i, reason in
            Sentences.why(why[i], fallback: reason, drive: model.driveName, backup: backup)
        } + (notKept > 0 ? [t("safe.not_kept", ["n": notKept])] : [])
    }

    private static func settle(_ model: AppModel) async {
        let deadline = Date().addingTimeInterval(600)
        while Date() < deadline,
              model.screen == .starting || model.screen == .reading || model.working || model.learning {
            try? await Task.sleep(nanoseconds: 50_000_000)
        }
    }

    private static func say(_ text: String) {
        print(text)
        fflush(stdout)
    }

    private static func fail(_ model: AppModel, _ text: String) -> Int32 {
        say("FAILED: \(text)")
        model.quit()
        return 1
    }
}
