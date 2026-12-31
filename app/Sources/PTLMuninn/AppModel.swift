import AppKit
import os
import ServiceManagement
import SwiftUI

/// A drive as the settings name it: a volume by name and disk ID, or a plain folder.
struct DriveChoice: Equatable {
    var name = ""
    var uuid = ""
    var path = ""

    init() {}

    init(path: String) { self.path = path }

    init(_ json: JSONValue) {
        name = json["name"].string
        uuid = json["uuid"].string
        path = json["path"].string
    }

    var isEmpty: Bool { name.isEmpty && uuid.isEmpty && path.isEmpty }
    var label: String { path.isEmpty ? name : URL(fileURLWithPath: path).lastPathComponent }
    var json: [String: Any] { ["name": name, "uuid": uuid, "path": path] }
}

/// A word of your own for project folders, such as {location}: its name, and an example
/// shown in its empty box when "New project folder" asks for it.
struct ProjectWord: Equatable {
    var name = ""
    var example = ""
}

/// What the settings screen lets a person change, before it is saved.
struct SettingsDraft: Equatable {
    var working = DriveChoice()
    /// The second drive, which gets a copy of each card. Empty: none.
    var backup = DriveChoice()
    /// After a clean import, copy the card to the backup drive: "ask", "always", "never".
    var backupCard = "ask"
    /// What the backup drive gets: the card as it is ("card"), or the files of each
    /// import in the same folders as on the working drive ("import", decision 49).
    var backupLayout = "card"
    var inbox = ""
    var toCull = ""
    var toImport = ""
    /// Where clips arrive, and the folder inside it that says they are still to organize.
    var videosInbox = ""
    var toOrganize = ""
    /// The name pattern of one day of videos inside it.
    var dayFolder = ""
    /// Project folders: whether there are any, the pattern of their name, and the two
    /// folders a new one is given.
    var projectFolders = true
    var monthFolder = ""
    var lightroom = ""
    var projectVideos = ""
    /// More folders made in every new project folder: one line each, as typed.
    var projectExtra: [String] = []
    /// Words of your own for project folders, asked with the project.
    var projectWords: [ProjectWord] = []
    var cardBackups = ""
    /// The name pattern of one field backup folder inside it.
    var backupFolder = ""
    /// Rename on import, per kind, and the pattern used when it is on.
    var renamePhotos = true
    var photoName = ""
    var renameVideos = true
    var videoName = ""
    /// Which cameras get a folder of their own inside a day of videos.
    var cameraFolders = "per_camera"
    /// What a clean import takes: what makes a photo a marked one, what is done with
    /// photos older than the last import, and whether a clip's XML file travels with it.
    var starsMin = 1
    var colorLabels = true
    var flag = true
    var locked = true
    var oldPhotos = "ask"
    var keepClipXML = false
    var askWhere = true
    /// Where the photos of an import sent into a project go: "inbox" or "photo_folder".
    var projectPhotos = "inbox"

    init() {}

    init(_ settings: JSONValue) {
        working = DriveChoice(settings["working_drive"])
        backup = DriveChoice(settings["backup_drive"])
        let wanted = settings["import"]["backup_card"].string
        backupCard = wanted.isEmpty ? "ask" : wanted
        backupLayout = settings["import"]["backup_layout"].string == "import" ? "import" : "card"
        let folders = settings["folders"]
        inbox = folders["inbox"].string
        toCull = folders["to_cull"].string
        toImport = folders["to_import"].string
        videosInbox = folders["videos_inbox"].string
        toOrganize = folders["to_organize"].string
        dayFolder = folders["day_folder"].string
        projectFolders = folders["project_folders"].bool
        monthFolder = folders["month_folder"].string
        lightroom = folders["lightroom"].string
        projectVideos = folders["project_videos"].string
        projectExtra = folders["project_extra"].strings
        projectWords = folders["project_words"].array.map {
            ProjectWord(name: $0["name"].string, example: $0["example"].string)
        }
        cardBackups = folders["card_backups"].string
        backupFolder = folders["card_backup_folder"].string
        let names = settings["names"]
        renamePhotos = names["rename_photos"].bool
        photoName = names["photo"].string
        renameVideos = names["rename_videos"].bool
        videoName = names["video"].string
        keepClipXML = names["keep_clip_xml"].bool
        cameraFolders = settings["video_cameras"]["mode"].string
        let picks = settings["picks"]
        starsMin = picks["stars_min"].int
        colorLabels = picks["color_labels"].bool
        flag = picks["lightroom_flag"].bool
        locked = picks["protected_in_camera"].bool
        let old = settings["import"]["old_photos"].string
        oldPhotos = old.isEmpty ? "ask" : old
        askWhere = settings["import"]["ask_where"].bool
        let into = settings["import"]["project_photos"].string
        projectPhotos = into.isEmpty ? "inbox" : into
    }
}

/// What the window shows. It holds no import logic: every fact comes from the engine,
/// and every decision the engine needs is passed back as it was answered.
@MainActor
final class AppModel: ObservableObject {
    enum Screen: Equatable {
        case starting, move, welcome, settings
        case noCard, clear, project, pick, reading, card, question, running, comparing, done, stopped
        case failure
    }

    @Published var screen: Screen = .starting
    @Published var message = ""                 // the English sentence of a failure, as it came
    /// The failure on screen: its code and details, as the engine sent them (the code of
    /// the window's own errors; empty for one from macOS). The screen says it in the chosen
    /// language from these (`Failures`); `message` is for "Technical details".
    @Published var failureCode = ""
    @Published var failureDetails: JSONValue = .null
    /// "Technical details" unfolded on the failure screen. Folded again at each failure.
    @Published var technicalDetailsOpen = false
    @Published var drives: [JSONValue] = []
    /// Cards macOS will not let Muninn open (`refused` of `sources`, decision 59): named on
    /// the screen with no card, with where to allow them.
    @Published var refusedCards: [JSONValue] = []
    @Published var volumes: [JSONValue] = []    // every drive connected now
    @Published var settings: JSONValue = .null
    @Published var dataDir = ""
    /// "Open Muninn when a memory card goes in": whether macOS starts the card watcher
    /// (`muninn-cards`) at login. It belongs to this Mac, not to the settings of the engine,
    /// and macOS keeps it: the switch reads it from there.
    @Published var opensOnCard = false
    /// The person turned the watcher off in System Settings: it waits for their approval.
    @Published var opensOnCardWaits = false
    /// What macOS answered when the watcher could not be turned on or off.
    @Published var opensOnCardProblem = ""
    /// "Play a raven's croak when a card is done" (decision 62): this Mac's too.
    @Published var croaks = true
    /// Plays the croak. Only the real window has one: trials count, pictures are silent.
    var croak: (() -> Void)?
    /// Keeps the Mac awake during a copy or a comparison (decision 63).
    let awake = Awake()
    @Published var scan: JSONValue = .null
    @Published var plan: JSONValue = .null
    @Published var readDone = 0
    @Published var readTotal = 0
    @Published var progress: JSONValue = .null
    /// One more for each copy or comparison started: the bar of one is not the bar of the next.
    @Published var transfer = 0
    /// One more each time macOS ejected the card at your click, and only then: the raven
    /// goes back into the logo. A card pulled out, or an eject that failed, does not count.
    @Published private(set) var ejected = 0
    /// One more each time "Clear the rest" or "Hide for now" was done: the raven may come
    /// to guard an inbox with nothing left to sort, or nod at a project put aside.
    @Published private(set) var inboxCleared = 0
    /// Which of the two it was, the last time.
    private(set) var lastSorting = Sorting.clear
    enum Sorting { case clear, hide }
    @Published var result: JSONValue = .null
    /// The run on screen was started from the plan in `plan`, not picked up again.
    @Published var runIsOfPlan = false
    @Published var safe: JSONValue = .null
    /// The room each way of bringing the card in needs on each drive, and what is free
    /// there: asked when the card is read, before anything starts.
    @Published var room: JSONValue = .null
    @Published var note = ""                    // a short line under the buttons
    @Published var working = false              // a small request is in flight
    @Published var busy = ""                    // the button that was clicked, until the answer
    @Published var learning = false             // the working drive is being read, not a card
    @Published var learningFolder = ""
    /// With no card in: what waits in the inbox and where the kept photos went, as the
    /// engine counted it.
    @Published var overview: JSONValue = .null
    /// The import, or the field backup, that the copy of the card on screen follows. The
    /// done screen then says both: what was imported, and where the copy of the card is.
    @Published var before: JSONValue = .null
    /// A short line on the screen with no card, after "Clear the rest" or a new folder.
    @Published var homeNote = ""
    /// The folder that line is about, inside the working drive, when it can be opened.
    @Published var homeNoteFolder = ""
    /// "New project folder": the word typed, the month chosen, and what the engine
    /// makes of them (the folder's name, whether it is taken, what else that month has).
    /// The day is chosen only when a name of the settings holds one: the engine says so.
    @Published var projectWord = ""
    @Published var projectMonth = ""
    @Published var projectDay = 0
    /// The words of your own that the names use, as typed on that screen. The engine
    /// starts each with what was typed for it the last time.
    @Published var projectValues: [String: String] = [:]
    @Published var projectShown: JSONValue = .null
    private var projectTask: Task<Void, Never>?
    /// The screen "New project folder" was opened from: the one to come back to.
    private var projectFrom: Screen = .noCard
    /// "New project" on "Where should this card go?": the folder is made, then the card
    /// is imported into it.
    @Published var projectForImport = false

    /// "Where should this card go?": the answer chosen, "" for the main inbox or a
    /// project folder (a path inside the working drive). The engine says which to offer.
    @Published var whereChoice = ""
    /// "Which project?": the project folders the engine found, the words searched for,
    /// and the one chosen, with where the card would go in it.
    @Published var projects: [JSONValue] = []
    @Published var projectsRoot = ""
    @Published var projectSearch = ""
    @Published var picked: JSONValue = .null
    /// On the home screen, the project just hidden for now, until Undo or another click.
    @Published var doneProject: JSONValue = .null
    /// On the question about older photos: the list of days is open.
    @Published var daysOpen = false
    /// On the done screen: the files that could not be copied are listed by name.
    @Published var failuresOpen = false
    /// On the home screen: the inbox folders that hold nothing are shown too.
    @Published var emptyFoldersOpen = false
    /// The days of that list that show their files by name ("day camera"), none at first.
    @Published var dayFiles: Set<String> = []
    /// The parts of the settings that are folded away ("names", "folders", "takes").
    /// Behind the gear they start folded; in a first setup the names and the folders
    /// are the screen, and stay open.
    @Published var folded: Set<String> = []

    // The settings screen.
    @Published var draft = SettingsDraft()
    @Published var shown: JSONValue = .null     // the engine's view of the draft: example, drives, issues
    @Published var firstSetup = false
    /// "Move Muninn to your Applications folder?" (decision 48): the disk image the app is
    /// opened from (its mount folder), or nil when it is in a folder such as Downloads; the
    /// name of that folder; whether an older PTL Muninn in Applications goes to the Trash;
    /// and what went wrong when it could not move itself.
    @Published var moveDisk: String? = nil
    @Published var moveFolder = ""
    @Published var moveReplaces = false
    @Published var moveProblem = ""
    /// The first setup is two screens: the drives (1), then the files and folders (2).
    @Published var setupStep = 1
    /// The welcome and the two setup screens, seen again from the gear with the settings
    /// in use. Nothing is new to set up, so a drive that is away does not hold it back.
    @Published var tour = false
    @Published var settingsError = ""

    var mode = "clean_import"
    /// A folder laid out like a card, read instead of looking for a card (trials and tests).
    var cardFolder: String?
    /// A trial of the screens with no card in: a card that is connected is left alone.
    var ignoreCards = false
    /// Trials and still pictures do not touch what the app remembers between two openings.
    var remember = true
    private var welcomeDone = UserDefaults.standard.bool(forKey: "welcomeSeen")
    private var options: [String: Any] = [:]
    private var skipLearning = false            // "Skip" on the read-the-drive question
    private var client: EngineClient?
    private var runRequest: Int?
    private var watcher: Task<Void, Never>?
    private var cardWatcher: Task<Void, Never>?
    private var unmounts: NSObjectProtocol?
    private var previewTask: Task<Void, Never>?
    private var returnTo: Screen = .noCard
    private var looking = false                 // the overview is being asked for

    // ---- start -------------------------------------------------------------------

    func start(skipWelcome: Bool = false) {
        if skipWelcome { welcomeDone = true }
        if Install.offers {
            moveDisk = Install.diskImage(holding: Install.here)
            moveFolder = Install.folderName
            moveReplaces = Install.replacesOlder
            screen = .move
            switch ProcessInfo.processInfo.environment["MUNINN_MOVE_ANSWER"] {
            case "move": moveApp()
            case "leave": leaveAppHere()
            default: break
            }
            return
        }
        startEngine()
    }

    /// "Move to Applications": the copy opens, this one quits.
    func moveApp() {
        do {
            let copy = try Install.move()
            Install.relaunch(copy, ejecting: moveDisk, trashing: moveDisk == nil ? Install.here : nil)
        } catch let problem as Install.Problem {
            moveProblem = problem.sentence
        } catch {
            moveProblem = Install.Problem.other(error.localizedDescription).sentence
            FileHandle.standardError.write(Data("move: \(error.localizedDescription)\n".utf8))
        }
    }

    /// "Leave it here": not asked again for this place.
    func leaveAppHere() {
        Install.leaveHere()
        screen = .starting
        Updates.shared.start()
        startEngine()
    }

    private func startEngine() {
        keepOpensOnCard()
        Task {
            do {
                // Away from the window: the start test can wait for macOS to check the app.
                let location = try await Task.detached(priority: .userInitiated) {
                    try EngineLocation.find()
                }.value
                client = try EngineClient(location)
                watchTheCard()
                await refresh()
            } catch {
                fail(error)
            }
        }
    }

    func quit() { client?.stop() }

    func refresh() async {
        guard let client else { return }
        do {
            // The name the folder Muninn used until 1.0.2 gets, once its data has moved and the
            // new folder has opened a second time (decision 60). Nothing is said about it.
            let hello = try await client.call("hello", ["old_folder_name": t("settings.data.old_name")])
            dataDir = hello["data_dir"].string
            if !welcomeDone {
                screen = .welcome
                return
            }
            if !hello["problems"].array.isEmpty {
                // Not set up yet: one screen to choose the drives, with everything else
                // already filled in.
                try await loadSettings(client)
                returnTo = .welcome
                firstSetup = true; folded = ["takes"]
                setupStep = 1
                screen = .settings
                return
            }
            settings = try await client.call("get_settings")["settings"]
            drives = try await client.call("drives")["drives"].array
            await lookForCard()
        } catch {
            fail(error)
        }
    }

    // ---- the first start -----------------------------------------------------------

    func finishWelcome() {
        if tour {
            // Seen again from the gear: on to the two setup screens, with what the
            // settings screen held when the tour began.
            firstSetup = true; folded = ["takes"]
            setupStep = 1
            screen = .settings
            draftChanged()
            return
        }
        welcomeDone = true
        if remember { UserDefaults.standard.set(true, forKey: "welcomeSeen") }
        request("start") { _ in await self.refresh() }
    }

    func showWelcome() {
        previewTask?.cancel()
        screen = .welcome
    }

    /// From the gear: the welcome, then the drives, then the files and folders, the way a
    /// first start shows them.
    func tourSetup() {
        previewTask?.cancel()
        tour = true
        screen = .welcome
    }

    /// Leave the tour for the settings it was opened from.
    func endTour() {
        tour = false
        firstSetup = false
        screen = .settings
        draftChanged()
    }

    // ---- settings ------------------------------------------------------------------

    func openSettings() {
        guard screen != .settings else { return }
        let from = screen
        request("settings") { client in
            try await self.loadSettings(client)
            self.returnTo = from
            self.firstSetup = false
            self.folded = ["names", "folders", "takes"]
            self.screen = .settings
        }
    }

    private func loadSettings(_ client: EngineClient) async throws {
        let got = try await client.call("get_settings")
        settings = got["settings"]
        dataDir = got["data_dir"].string
        // The drives a person can choose: those plugged in, without the cards.
        let cards = Set(try await client.call("sources")["sources"].array.map { $0["root"].string })
        volumes = try await client.call("drives")["volumes"].array.filter {
            $0["removable"].bool && !cards.contains($0["mount_point"].string)
        }
        draft = SettingsDraft(settings)
        settingsError = ""
        readOpensOnCard()
        shown = try await client.call("preview", ["patch": patch(), "place": t("example.project")])
    }

    // ---- opening on a card ---------------------------------------------------------------

    private lazy var cardSwitch = CardSwitch.ofThisApp(remember: remember)
    private var cardSwitchStart: Task<Void, Never>?

    func readOpensOnCard() {
        opensOnCard = cardSwitch.isOn
        opensOnCardWaits = cardSwitch.waitsForApproval
    }

    /// The switch as the person left it, also after an update (decision 61). Nothing is said.
    private func keepOpensOnCard() {
        guard remember, cardSwitchStart == nil else { return }
        cardSwitchStart = Task {
            let outcome = await cardSwitch.atStart()
            Logger(subsystem: "com.pierretlambert.muninn", category: "cards")
                .notice("opening on a card, at start: \(String(describing: outcome), privacy: .public)")
            if screen == .settings { readOpensOnCard() }
        }
    }

    /// Turned on or off at once, like the language: nothing to save.
    func setOpensOnCard(_ on: Bool) {
        opensOnCardProblem = ""
        opensOnCard = on
        Task {
            // What the start is still doing must not undo it.
            cardSwitchStart?.cancel()
            await cardSwitchStart?.value
            do { try await cardSwitch.set(on) } catch {
                // macOS says why in its own language: the window says it in the chosen one.
                FileHandle.standardError.write(Data("opening on a card: \(error.localizedDescription)\n".utf8))
                opensOnCardProblem = t("failure.ui.auto_open")
            }
            readOpensOnCard()
        }
    }

    /// Muninn croaks once as it is turned on, so the person knows what they chose.
    func setCroaks(_ on: Bool) {
        croaks = on
        if remember { Croak.set(on) }
        if on { croak?() }
    }

    func openLoginItems() { SMAppService.openSystemSettingsLoginItems() }

    /// The draft as a change to the settings. A backup drive left on "None" is sent
    /// empty: the engine then knows of no backup drive.
    private func patch() -> [String: Any] {
        return [
            "working_drive": draft.working.json,
            "backup_drive": draft.backup.json,
            "import": ["backup_card": draft.backupCard, "backup_layout": draft.backupLayout,
                       "old_photos": draft.oldPhotos,
                       "ask_where": draft.askWhere, "project_photos": draft.projectPhotos],
            "picks": ["stars_min": draft.starsMin, "color_labels": draft.colorLabels,
                      "lightroom_flag": draft.flag, "protected_in_camera": draft.locked],
            "folders": ["inbox": draft.inbox, "to_cull": draft.toCull, "to_import": draft.toImport,
                        "videos_inbox": draft.videosInbox, "to_organize": draft.toOrganize,
                        "day_folder": draft.dayFolder,
                        "project_folders": draft.projectFolders,
                        "month_folder": draft.monthFolder, "lightroom": draft.lightroom,
                        "project_videos": draft.projectVideos,
                        // A line left empty is sent too: the engine answers line for
                        // line, and keeps no empty one when it saves.
                        "project_extra": draft.projectExtra,
                        "project_words": draft.projectWords.map {
                            ["name": $0.name, "example": $0.example]
                        },
                        "card_backups": draft.cardBackups,
                        "card_backup_folder": draft.backupFolder],
            "names": ["rename_photos": draft.renamePhotos, "photo": draft.photoName,
                      "rename_videos": draft.renameVideos, "video": draft.videoName,
                      "keep_clip_xml": draft.keepClipXML],
            "video_cameras": ["mode": draft.cameraFolders],
        ]
    }

    /// The draft changed: ask the engine, a moment later, what it would do with it.
    func draftChanged() {
        settingsError = ""
        previewTask?.cancel()
        previewTask = Task { [weak self] in
            try? await Task.sleep(nanoseconds: 250_000_000)
            guard let self, !Task.isCancelled, let client = self.client else { return }
            if let answer = try? await client.call(
                "preview", ["patch": self.patch(), "place": t("example.project")]),
               !Task.isCancelled {
                self.shown = answer
            }
        }
    }

    /// What the engine finds wrong with one setting of the draft, or `.null`.
    func issue(_ field: String) -> JSONValue {
        shown["issues"].array.first { $0["field"].string == field } ?? .null
    }

    /// The working drive of the draft is chosen but not connected, as the engine sees it.
    var workingAway: Bool {
        let status = shown["drives"].array.first { $0["role"].string == "working" } ?? .null
        return !draft.working.isEmpty && !status.isNull && !status["connected"].bool
    }

    /// A first setup goes straight on to the card, so its working drive has to be here.
    /// Later, a setup can be saved while the drive is away.
    var canSave: Bool {
        !shown.isNull && shown["issues"].array.isEmpty && !(firstSetup && workingAway && !tour)
    }

    /// The first screen of a first setup is done when the working drive is chosen and
    /// connected, and the engine finds nothing wrong with the drives.
    var drivesChosen: Bool {
        let fields = ["working_drive", "backup_drive"]
        return !shown.isNull && !draft.working.isEmpty && (!workingAway || tour)
            && fields.allSatisfy { issue($0).isNull }
    }

    func saveSettings() {
        previewTask?.cancel()
        request("save") { client in
            do {
                let saved = try await client.call("set_settings", ["patch": self.patch()])
                _ = try await client.call("bind_drives")
                self.settings = saved["settings"]
            } catch let error as EngineError where error.code == "config" {
                self.settingsError = Failures.sentence(code: error.code, details: error.details)
                return
            }
            self.firstSetup = false
            self.tour = false
            switch self.returnTo {
            case .card, .question:
                self.options = [:]
                self.mode = "clean_import"
                try await self.showCard(client)
            case .done, .stopped:
                self.drives = try await client.call("drives")["drives"].array
                self.safe = try await client.call("safe_to_format",
                                                  ["scan_id": self.scan["scan_id"].string])
                self.screen = self.returnTo
            default:
                await self.refresh()
            }
        }
    }

    func closeSettings() {
        if firstSetup && setupStep == 2 {       // back to the drives
            setupStep = 1
            return
        }
        previewTask?.cancel()
        if firstSetup {                         // a first setup, or the tour of it
            showWelcome()
        } else {
            screen = returnTo
            if screen == .noCard { watchForCard() }
        }
    }

    // ---- the card ----------------------------------------------------------------

    func lookForCard() async {
        guard let client else { return }
        if let folder = cardFolder {
            await read(folder)
            return
        }
        do {
            let answer = ignoreCards ? JSONValue.null : try await client.call("sources")
            refusedCards = answer["refused"].array
            let sources = answer["sources"].array
            if let first = sources.first {
                watcher?.cancel()
                await read(first["root"].string)
            } else {
                await showHome(client)
            }
        } catch {
            fail(error)
        }
    }

    /// The screens that show a card at rest: what is on it, a question about it, what an
    /// import did. A run, a reading and a stop that waits for the card are not among them.
    private static let cardScreens: [Screen] = [.card, .question, .pick, .done]

    /// While a card is on screen, ask the engine now and then whether it is still in,
    /// and at once when the Mac says a drive went away.
    private func watchTheCard() {
        cardWatcher?.cancel()
        cardWatcher = Task { [weak self] in
            while !Task.isCancelled {
                try? await Task.sleep(nanoseconds: 1_500_000_000)
                guard let self, !Task.isCancelled else { return }
                await self.leaveIfCardGone()
            }
        }
        if unmounts == nil {
            unmounts = NSWorkspace.shared.notificationCenter.addObserver(
                forName: NSWorkspace.didUnmountNotification, object: nil, queue: .main) { [weak self] _ in
                Task { @MainActor in await self?.leaveIfCardGone() }
            }
        }
    }

    /// A card that was pulled out takes the window back to the screen with no card: the
    /// inbox. The engine says whether the card that was read is still in.
    func leaveIfCardGone() async {
        let shown = screen == .settings ? returnTo : screen == .project ? projectFrom : screen
        guard Self.cardScreens.contains(shown), !working, !learning, let client else { return }
        let id = scan["scan_id"].string
        guard !id.isEmpty,
              let answer = try? await client.call("source_present", ["scan_id": id]),
              !answer["present"].isNull, !answer["present"].bool else { return }
        // The answer took a moment: only if the same card is still shown and nothing began.
        guard scan["scan_id"].string == id, !working, !learning else { return }
        if screen == .settings {
            // The settings stay open; closing them leads to the inbox, counted now.
            if Self.cardScreens.contains(returnTo) {
                returnTo = .noCard
                await loadOverview(client)
            }
            return
        }
        if screen == .project {
            // The folder can still be made: leaving this screen then leads to the inbox.
            projectFrom = .noCard
            return
        }
        guard Self.cardScreens.contains(screen) else { return }
        before = .null
        await showHome(client)
    }

    private func watchForCard() {
        watcher?.cancel()
        watcher = Task { [weak self] in
            var tick = 0
            while !Task.isCancelled {
                try? await Task.sleep(nanoseconds: 2_500_000_000)
                guard let self, !Task.isCancelled, self.screen == .noCard,
                      let client = self.client else { return }
                if !self.ignoreCards, let answer = try? await client.call("sources") {
                    if self.refusedCards != answer["refused"].array {
                        self.refusedCards = answer["refused"].array
                    }
                    if let first = answer["sources"].array.first {
                        guard self.screen == .noCard else { return }
                        await self.read(first["root"].string)
                        return
                    }
                }
                if let found = try? await client.call("drives")["drives"].array {
                    self.drives = found
                }
                // Every ten seconds the inbox and the drives are counted again. A count
                // that changed means files moved: the engine then finds where they went.
                tick += 1
                guard tick % 4 == 0, !self.working, !self.looking else { continue }
                if let now = try? await client.call("overview", ["look": false]),
                   self.screen == .noCard {
                    if now["inbox"] != self.overview["inbox"]
                        || now["videos_inbox"] != self.overview["videos_inbox"] {
                        await self.loadOverview(client)
                    } else {
                        self.overview = now
                    }
                }
            }
        }
    }

    // ---- with no card: the inbox -------------------------------------------------------

    /// Ask the engine what waits in the inbox and where the kept photos went. It first
    /// looks for the photos that moved since the last time. It writes nothing on a drive.
    private func loadOverview(_ client: EngineClient) async {
        looking = true
        if let got = try? await client.call("overview", ["look": true]) { overview = got }
        looking = false
    }

    /// The screen with no card in: the inbox, the safe copies, and the wait for a card.
    private func showHome(_ client: EngineClient) async {
        homeNote = ""
        homeNoteFolder = ""
        await loadOverview(client)
        screen = .noCard
        watchForCard()
    }

    /// The inbox, with no card in, says all caught up.
    var inboxCaughtUp: Bool { screen == .noCard && overview.inboxCaughtUp }

    /// With no card in, nothing waits on the home screen: not in the inbox, its clips or a
    /// project. After an import into projects only, the inbox was never sorted: this is
    /// still the end of the work there.
    var homeClear: Bool { screen == .noCard && overview.homeClear }

    /// The window came back to the front, after a cull in another app: look again now.
    func lookAgain() {
        // Back from Privacy & Security: a folder macOS refused is asked about again.
        if screen == .settings,
           shown["drives"].array.contains(where: { $0["problem_code"].string == "not_permitted" }) {
            draftChanged()
            return
        }
        guard screen == .noCard, !working, !looking, let client else { return }
        Task { await loadOverview(client) }
    }

    func backHome() {
        request("back") { client in await self.showHome(client) }
    }

    /// "Clear the rest" is asked once more, with fresh numbers, before anything moves.
    func askClear() {
        request("clear") { client in
            await self.loadOverview(client)
            self.screen = .clear
        }
    }

    /// Move what is left in To Cull to To delete. The engine does it, and erases nothing.
    func clearRest() {
        request("clear") { client in
            let out = try await client.call("clear_rest")
            await self.showHome(client)
            self.homeNote = t("home.cleared", [
                "n": out["moved"].int,
                "folder": URL(fileURLWithPath: out["to"].string).lastPathComponent])
            self.lastSorting = .clear
            self.inboxCleared += 1
        }
    }

    // ---- a new project folder ------------------------------------------------------

    /// The settings say whether there are project folders at all.
    var hasProjectFolders: Bool { settings["folders"]["project_folders"].bool }

    /// With a card in: "New project folder" is offered when the settings have project
    /// folders and the working drive is connected. Not on the question about reading
    /// the working drive: that screen asks one thing.
    var offersProject: Bool {
        hasProjectFolders && screen != .question
            && (drives.first { $0["role"].string == "working" }?["connected"].bool ?? false)
    }

    /// "New project folder": the engine says what this month's folder would be called.
    /// It can be asked for with no card in, and with a card on screen before or after
    /// an import; the screen it was asked from is the one to come back to.
    func askProject(forImport: Bool = false) {
        let from = screen
        request(forImport ? "new" : "project") { client in
            self.projectForImport = forImport
            self.projectWord = ""
            self.projectMonth = ""
            self.projectDay = 0
            self.projectValues = [:]
            self.projectShown = try await client.call("project_folder")
            self.projectMonth = self.projectShown["month"].string
            self.projectDay = self.projectShown["day"].int
            for word in self.projectShown["words"].array {
                self.projectValues[word["name"].string] = word["value"].string
            }
            self.projectFrom = from
            self.screen = .project
        }
    }

    private var projectAsk: [String: Any] {
        ["project": projectWord, "month": projectMonth, "day": projectDay, "words": projectValues]
    }

    /// The box of one word of your own on the "New project folder" screen.
    func projectValue(_ name: String) -> Binding<String> {
        Binding(get: { self.projectValues[name] ?? "" },
                set: { self.projectValues[name] = $0; self.projectChanged() })
    }

    /// The word, the month or the day changed: ask the engine, a moment later, for the
    /// name. A day the new month does not have (the 31st) is refused: the engine then
    /// says which day it takes.
    func projectChanged() {
        projectTask?.cancel()
        projectTask = Task { [weak self] in
            try? await Task.sleep(nanoseconds: 200_000_000)
            guard let self, !Task.isCancelled, let client = self.client else { return }
            var answer = try? await client.call("project_folder", self.projectAsk)
            if answer == nil, self.projectDay != 0, !Task.isCancelled {
                answer = try? await client.call(
                    "project_folder", self.projectAsk.merging(["day": 0]) { $1 })
            }
            if let answer, !Task.isCancelled {
                self.projectShown = answer
                self.projectDay = answer["day"].int
            }
        }
    }

    /// Make the folder. The engine makes it empty and replaces nothing: a name that was
    /// taken meanwhile comes back as the same screen, saying so.
    func createProject() {
        projectTask?.cancel()
        request("create") { client in
            let ask = self.projectAsk
            do {
                let made = try await client.call("project_folder", ask.merging(["create": true]) { $1 })
                if self.projectForImport && self.projectFrom == .question {
                    // "Create and import": the card goes into the folder that was just made.
                    self.projectForImport = false
                    self.options["into"] = made["name"].string
                    try await self.goOn(client)
                    return
                }
                self.projectForImport = false
                await self.leaveProject(client)
                // The line names the folder; "Open in Finder" takes the whole path to it.
                let path = made["name"].string
                self.homeNote = t("home.project_made",
                                  ["folder": String(path.split(separator: "/").last ?? "")])
                self.homeNoteFolder = path
            } catch let error as EngineError where error.code == "destination_exists" {
                self.projectShown = try await client.call("project_folder", ask)
            }
        }
    }

    func backFromProject() {
        projectTask?.cancel()
        projectForImport = false
        request("back") { client in await self.leaveProject(client) }
    }

    /// Back where "New project folder" was asked from. A card that is still in keeps its
    /// screen as it was: a project folder changes nothing about an import.
    private func leaveProject(_ client: EngineClient) async {
        if Self.cardScreens.contains(projectFrom) {
            screen = projectFrom
        } else {
            await showHome(client)
        }
    }

    /// Open a folder of the working drive in Finder. The engine named it.
    func openOnWorking(_ path: String) {
        // With a card in, the inbox was not counted: the root is the one the engine gave
        // for the project folder.
        var root = overview["working"]["root"].string
        if root.isEmpty { root = projectShown["root"].string }
        guard !root.isEmpty else { return }
        NSWorkspace.shared.open(URL(fileURLWithPath: root).appendingPathComponent(path))
    }

    func read(_ root: String) async {
        guard let client else { return }
        before = .null
        screen = .reading
        readDone = 0
        readTotal = 0
        note = ""
        homeNote = ""
        homeNoteFolder = ""
        do {
            scan = try await client.call("scan", ["root": root], onEvent: { [weak self] event in
                Task { @MainActor in
                    self?.readDone = event["done"].int
                    self?.readTotal = event["total"].int
                }
            })
            mode = "clean_import"
            options = [:]
            skipLearning = false
            try await showCard(client)
        } catch let error as EngineError where error.code == "source_gone" {
            // Pulled out while it was being read. With no card, the inbox is the screen
            // to be on; a card that is still in and cannot be read says why.
            let still = ((try? await client.call("sources"))?["sources"].array ?? [])
                .contains { $0["root"].string == root }
            if still { fail(error) } else { await showHome(client) }
        } catch {
            fail(error)
        }
    }

    /// Ask for the plan with everything answered so far.
    private func makePlan(_ client: EngineClient) async throws {
        var opts = options
        opts["mode"] = mode
        if skipLearning { opts["skip_learning"] = true }
        plan = try await client.call("plan", ["scan_id": scan["scan_id"].string, "options": opts])
    }

    /// The first look at a card: what is new, or first the question about the drive.
    private func showCard(_ client: EngineClient) async throws {
        try await makePlan(client)
        drives = try await client.call("drives")["drives"].array
        var opts = options
        if skipLearning { opts["skip_learning"] = true }
        // Only a help to choose: a card is shown without it.
        room = (try? await client.call("room", ["scan_id": scan["scan_id"].string, "options": opts])) ?? .null
        safe = try await client.call("safe_to_format", ["scan_id": scan["scan_id"].string])
        screen = need["type"].string == "learn_drive" ? .question : .card
    }

    // ---- reading the working drive once ----------------------------------------------

    /// Let the engine read what is already on the working drive. It writes nothing there.
    func learn() {
        guard let client, !learning else { return }
        learning = true
        learningFolder = ""
        readDone = 0
        readTotal = 0
        homeNote = ""
        homeNoteFolder = ""
        screen = .reading
        Task {
            awake.hold()
            defer { awake.letGo() }
            do {
                _ = try await client.call("learn", [:], onEvent: { event in
                    Task { @MainActor in
                        let folders = max(event["folders_total"].int, 1)
                        let inner = event["total"].double > 0
                            ? event["done"].double / event["total"].double : 0
                        let part = event["step"].string == "metadata" ? 0.5 + inner / 2 : inner / 2
                        self.readTotal = 1000
                        self.readDone = Int((Double(event["folders_done"].int) + part)
                                            / Double(folders) * 1000)
                        self.learningFolder = event["folder"].string
                    }
                })
                learning = false
                try await showCard(client)
            } catch {
                learning = false
                fail(error)
            }
        }
    }

    func skipLearn() {
        skipLearning = true
        request("skip") { client in try await self.showCard(client) }
    }

    // ---- questions ---------------------------------------------------------------

    /// The first question the engine still has, or `.null`.
    var need: JSONValue { plan["needs"][0] }

    /// A run of this card that was cut short, if the engine says there is one.
    var unfinishedRun: JSONValue {
        plan["needs"].array.first { $0["type"].string == "unfinished_run" } ?? .null
    }

    func choose(_ mode: String) {
        self.mode = mode
        options = [:]
        daysOpen = false
        dayFiles = []
        advance(mode)
    }

    func answerCulled(_ yes: Bool) {
        options["already_culled"] = yes
        advance(yes ? "yes" : "no")
    }

    /// "No, skip them" is kept: once the import runs, the engine records the older photos
    /// as not kept, and this card is not asked about them again.
    func answerOld(include: Bool) {
        options["include_old"] = include
        options["remember_skip"] = !include
        advance(include ? "yes" : "no")
    }

    /// Ask the engine for the plan again with what was answered: it runs when nothing is open.
    /// `tag` names the button that was clicked, so it can show that the click was heard.
    func advance(_ tag: String = "") {
        request(tag) { client in try await self.goOn(client) }
    }

    private func goOn(_ client: EngineClient) async throws {
        try await makePlan(client)
        if plan["ready"].bool {
            await run()
        } else {
            busy = ""
            if need["type"].string == "where" { whereChoice = need["choice"].string }
            screen = .question
        }
    }

    // ---- where a clean import goes ------------------------------------------------------

    /// The main inbox (""), or a project folder of the working drive.
    func answerWhere(_ folder: String, tag: String = "import") {
        options["into"] = folder
        advance(tag)
    }

    /// "Another project": the project folders of the working drive, the last used first.
    func askPick() {
        request("another") { client in
            let got = try await client.call("projects")
            self.projects = got["projects"].array
            self.projectsRoot = got["root"].string
            self.projectSearch = ""
            self.picked = self.projects.first ?? .null
            self.screen = .pick
        }
    }

    /// "Choose another folder in Finder…": any folder of the working drive. The engine
    /// says where the card would go in it, or refuses a folder that is not a project.
    func pickInFinder() {
        let panel = NSOpenPanel()
        panel.canChooseDirectories = true
        panel.canChooseFiles = false
        panel.allowsMultipleSelection = false
        panel.canCreateDirectories = false
        panel.prompt = t("pick.choose")
        if !projectsRoot.isEmpty { panel.directoryURL = URL(fileURLWithPath: projectsRoot) }
        guard panel.runModal() == .OK, let url = panel.url else { return }
        note = ""
        request("finder") { client in
            do {
                let got = try await client.call("projects", ["folder": url.path])["projects"][0]
                if !self.projects.contains(where: { $0["folder"] == got["folder"] }) {
                    self.projects.insert(got, at: 0)
                }
                self.projectSearch = ""
                self.picked = got
            } catch let error as EngineError where error.code == "config" {
                self.note = t("pick.refused", ["drive": self.driveName])
            }
        }
    }

    func backFromPick() {
        note = ""
        screen = .question
    }

    /// "Hide for now" on the home screen: the row goes until the next import into it.
    func markProjectDone(_ row: JSONValue) {
        request("done:" + row["folder"].string) { client in
            _ = try await client.call("project_done", ["folder": row["folder"].string, "done": true])
            await self.loadOverview(client)
            self.doneProject = row
            self.lastSorting = .hide
            self.inboxCleared += 1
        }
    }

    func undoProjectDone() {
        let row = doneProject
        guard !row.isNull else { return }
        request("undo") { client in
            _ = try await client.call("project_done", ["folder": row["folder"].string, "done": false])
            await self.loadOverview(client)
        }
    }

    func backToCard() {
        before = .null
        options = [:]
        mode = "clean_import"
        request("back") { client in try await self.showCard(client) }
    }

    // ---- the backup drive --------------------------------------------------------------

    /// The backup drive of the settings in use, or `.null` when there is none.
    var backupDrive: JSONValue {
        drives.first { $0["role"].string == "backup" } ?? .null
    }

    /// The name people know the backup drive by.
    var backupName: String { Words.driveName(backupDrive["name"].string) }

    /// Look again at which drives are connected, quietly: the backup drive may be plugged
    /// in while the screen that offers the copy of the card is open.
    func refreshDrives() async {
        guard let client, !working, screen == .done || screen == .card else { return }
        if let found = try? await client.call("drives")["drives"].array, found != drives {
            drives = found
            if screen == .card,
               let now = try? await client.call("safe_to_format", ["scan_id": scan["scan_id"].string]) {
                safe = now
            }
        }
    }

    /// What is free on a drive, in bytes, as the engine last counted it: when the drives
    /// were read again after a run, or when the card was read. nil when the drive is not
    /// connected or no number was given: a drive that went away never shows an old one.
    func freeSpace(_ drive: JSONValue) -> Double? {
        guard drive["connected"].bool else { return nil }
        if drive["free"].double > 0 { return drive["free"].double }
        let counted = room["drives"].array.first { $0["role"].string == drive["role"].string }
        guard let counted, counted["connected"].bool, counted["free"].double > 0 else { return nil }
        return counted["free"].double
    }

    /// Something new is on the card: the clean import is offered, not only the copy.
    var cardHasNew: Bool {
        let summary = plan["summary"]
        return !(summary["files_to_copy"].int == 0 && summary["blocked"].int == 0
                 && summary["old_left_out"].int == 0)
    }

    /// The ways of bringing the card in that the screen offers and that do not fit on a
    /// drive (`room`, as the engine counted it when the card was read), each said in a
    /// sentence. On the working drive the clean import and the field backup, while there
    /// is something new; on the backup drive the copy of the card, unless the settings say
    /// never.
    func shortWays(_ drive: JSONValue, importing: Bool) -> [String] {
        var keys: [(String, String)] = []
        if drive["role"].string == "working" && importing {
            keys = [("clean_import", "card.room.short.import"), ("field_backup", "card.room.short.backup")]
        } else if drive["role"].string == "backup"
                    && settings["import"]["backup_card"].string != "never" {
            keys = [("card_copy", "card.room.short.copy"), ("import_copy", "card.room.short.import_copy")]
        }
        return keys.compactMap { way, key in
            let one = drive["ways"][way]
            guard !one.isNull, !one["fits"].bool else { return nil }
            return t(key, ["drive": Words.whole(drive["name"].string),
                           "needed": Words.bytes(one["needed"].double),
                           "free": Words.bytes(drive["free"].double)])
        }
    }

    /// The drive with this role lacks room for something the screen on view offers, and
    /// the screen says so: on the card's screen, a way that does not fit; on the done
    /// screen, the copy of the card while it is still to make.
    func lacksRoom(_ role: String) -> Bool {
        guard let drive = room["drives"].array.first(where: { $0["role"].string == role }),
              drive["connected"].bool else { return false }
        switch screen {
        case .card: return !shortWays(drive, importing: cardHasNew).isEmpty
        case .done: return role == "backup" && lacksCardCopy && !shortWays(drive, importing: false).isEmpty
        default: return false
        }
    }

    /// Some files of the card have no copy on the backup drive, not counting those whose
    /// copy is on it while it is away. The engine gives it as a reason, with the files
    /// the working drive only knows by a quick look.
    var lacksCardCopy: Bool { reason("no_second_copy") > 0 }

    /// How many files one of the engine's reasons is about, or 0 when it is not given.
    func reason(_ code: String) -> Int {
        safe["why"].array.first { $0["code"].string == code }?["count"].int ?? 0
    }

    /// Files of the card the working drive already held, which the engine knows by a
    /// quick look only: not a checked copy until both are read in full. The engine
    /// counted them.
    var quickLook: Int { safe["counts"]["quick_look"].int }

    /// The comparison is offered: there are such files, and the working drive is here.
    var offersCompare: Bool {
        quickLook > 0 && safe["places"].array.contains {
            $0["role"].string == "working" && $0["connected"].bool
        }
    }

    /// Compare in full, with the card, the files the working drive already held. The
    /// engine reads both and writes on neither; a screen of its own says how far it is,
    /// and it can be stopped: what was compared so far is kept.
    func compare() {
        guard let client, !working, screen == .card || screen == .done else { return }
        let back = screen
        let id = scan["scan_id"].string
        progress = .null
        transfer += 1
        note = ""
        homeNote = ""
        homeNoteFolder = ""
        screen = .comparing
        Task {
            awake.hold()
            defer { awake.letGo() }
            do {
                let outcome = try await client.call("confirm_copies", ["scan_id": id], started: { [weak self] id in
                    Task { @MainActor in self?.runRequest = id }
                }, onEvent: { [weak self] event in
                    Task { @MainActor in self?.progress = event }
                })
                runRequest = nil
                let different = outcome["different"].int, same = outcome["confirmed"].int
                if different > 0 {
                    // Files that are not the card's are new again for the plan: the card
                    // is shown with them, and a line says why.
                    before = .null
                    mode = "clean_import"
                    options = [:]
                    try await showCard(client)
                    note = t("compare.different", ["n": different, "drive": driveName])
                } else {
                    await backFromCompare(client, to: back)
                    if same > 0 { note = t("compare.same", ["n": same, "drive": driveName]) }
                }
            } catch let error as EngineError where error.code == "cancelled" {
                runRequest = nil
                await backFromCompare(client, to: back)
            } catch let error as EngineError where error.code == "source_gone" {
                // The card was pulled out: with no card, the inbox is the screen to be on.
                runRequest = nil
                before = .null
                await showHome(client)
            } catch let error as EngineError where error.code == "destination_gone" {
                runRequest = nil
                let drive = driveName
                await backFromCompare(client, to: back)
                note = t("stop.destination_gone", ["drive": drive])
            } catch {
                runRequest = nil
                fail(error)
            }
        }
    }

    /// Back on the screen the comparison was asked from, with what the engine counts now.
    private func backFromCompare(_ client: EngineClient, to back: Screen) async {
        let id = scan["scan_id"].string
        if let now = try? await client.call("safe_to_format", ["scan_id": id]) { safe = now }
        if let found = try? await client.call("drives")["drives"].array { drives = found }
        screen = back
    }

    /// The run on screen went, or goes, to the backup drive.
    var toBackup: Bool { options["to"] as? String == "backup" }

    /// The copy on the backup drive takes the files of the import, in the same folders,
    /// instead of the card as it is (decision 49). The engine plans it from the settings.
    var copiesImport: Bool { settings["import"]["backup_layout"].string == "import" }

    /// For still pictures: the run on screen goes to this drive.
    func copyTo(_ drive: String) { options["to"] = drive }

    /// Copy the card as it is to the backup drive. It is a run of its own, which the
    /// engine plans and checks like any other. After an import, the done screen keeps
    /// what the import did and adds where the copy of the card is.
    func copyCard() {
        if screen == .done, !toBackup { before = result }
        mode = "field_backup"
        options = ["to": "backup"]
        advance("card_copy")
    }

    // ---- running -----------------------------------------------------------------

    private func run() async {
        runIsOfPlan = true
        await carryOut("run", ["plan_id": plan["plan_id"].string])
    }

    func resume(_ session: Int) {
        busy = "resume"
        runIsOfPlan = false
        Task {
            // Which drive that run writes to: the engine knows, the window names it.
            if let client, let waiting = try? await client.call("unfinished")["unfinished"].array,
               let run = waiting.first(where: { $0["id"].int == session }),
               run["to"].string == "backup" {
                mode = "field_backup"
                options = ["to": "backup"]
            }
            await carryOut("resume", ["session": session])
            busy = ""
        }
    }

    private func carryOut(_ method: String, _ params: [String: Any]) async {
        guard let client else { return }
        // Until the copy to the backup drive that may follow by itself has ended too.
        awake.hold()
        defer { awake.letGo() }
        progress = .null
        transfer += 1
        failuresOpen = false
        homeNote = ""
        homeNoteFolder = ""
        screen = .running
        do {
            let outcome = try await client.call(method, params, started: { [weak self] id in
                Task { @MainActor in self?.runRequest = id }
            }, onEvent: { [weak self] event in
                Task { @MainActor in
                    if event["phase"].string != "finished" { self?.progress = event }
                }
            })
            runRequest = nil
            result = outcome
            let state = outcome["state"].string
            if state == "completed" || state == "completed_with_errors" {
                // "Always": the card is copied to the backup drive right after, with no
                // click. The engine said whether it is wanted and whether the drive is here.
                // Not when the backup drive already holds the card.
                safe = try await client.call("safe_to_format", ["scan_id": scan["scan_id"].string])
                let copy = outcome["card_copy"]
                if copy["wanted"].string == "always", copy["connected"].bool, lacksCardCopy,
                   try await startCardCopy(client, after: outcome) {
                    return
                }
                drives = try await client.call("drives")["drives"].array
                screen = .done
                if croaks, Croak.earned(by: [before, outcome], safe: safe) { croak?() }
            } else {
                screen = .stopped
            }
        } catch {
            runRequest = nil
            fail(error)
        }
    }

    /// Plan the copy of the card to the backup drive and start it when nothing is in
    /// the way. False when the engine has a question first: the done screen then offers
    /// the copy, and a click shows the question.
    private func startCardCopy(_ client: EngineClient, after outcome: JSONValue) async throws -> Bool {
        let held = (mode: mode, options: options, plan: plan)
        mode = "field_backup"
        options = ["to": "backup"]
        try await makePlan(client)
        guard plan["ready"].bool else {
            (mode, options, plan) = held
            return false
        }
        before = outcome
        await run()
        return true
    }

    func cancel() {
        if let id = runRequest { client?.cancel(id) }
    }

    func giveUp(_ session: Int) {
        request("drop") { client in
            _ = try await client.call("abandon", ["session": session])
            await self.read(self.scan["source"]["root"].string)
        }
    }

    // ---- after -------------------------------------------------------------------

    /// Open one of the folders the run filled. The engine named it.
    func open(_ folder: JSONValue) {
        NSWorkspace.shared.open(URL(fileURLWithPath: folder["root"].string)
            .appendingPathComponent(folder["path"].string))
    }

    /// What the run on screen is copying, by kind, as the plan it started from counted
    /// it. Empty for a run that was picked up again: its plan is no longer here.
    var runKinds: [(symbol: String, text: String)] {
        guard runIsOfPlan else { return [] }
        let s = plan["summary"]
        let whole = mode == "field_backup"
        let photos = whole ? s["photos"].int : s["photos_new"].int
        let videos = whole ? s["videos"].int : s["videos_new"].int
        var out: [(symbol: String, text: String)] = []
        if photos > 0 { out.append(("photo", t("count.photos", ["n": photos]))) }
        if videos > 0 { out.append(("video", t("count.videos", ["n": videos]))) }
        return out
    }

    func ejectCard() {
        let root = scan["source"]["root"].string
        do {
            try NSWorkspace.shared.unmountAndEjectDevice(at: URL(fileURLWithPath: root))
            before = .null
            homeNote = ""
            ejected += 1
            screen = .noCard
            watchForCard()
            lookAgain()
        } catch {
            // A card that was already pulled out cannot be ejected, and needs no eject.
            // macOS says why in its own language: the window says it in the chosen one.
            FileHandle.standardError.write(Data("eject: \(error.localizedDescription)\n".utf8))
            Task {
                await leaveIfCardGone()
                if Self.cardScreens.contains(screen) { note = t("failure.ui.eject") }
            }
        }
    }

    func startOver() {
        request("again") { _ in await self.refresh() }
    }

    /// "Start with a new history", when the one there cannot be opened (decision 60). The
    /// engine erases nothing: it keeps the settings when it can read them, and starts.
    func startNewHistory() {
        request("new_history") { client in
            _ = try await client.call("new_history")
            await self.refresh()
        }
    }

    /// "Show data folder" (Settings, More): the Finder, with Muninn's own folder selected.
    func showDataFolder() {
        NSWorkspace.shared.activateFileViewerSelecting([URL(fileURLWithPath: dataDir)])
    }

    // ---- small helpers -------------------------------------------------------------

    private func request(_ tag: String = "",
                         _ work: @escaping @MainActor (EngineClient) async throws -> Void) {
        guard let client, !working else { return }
        working = true
        busy = tag
        // The line about the last thing done is said once: any other click forgets it.
        homeNote = ""
        homeNoteFolder = ""
        doneProject = .null
        Task {
            do { try await work(client) } catch { self.fail(error) }
            self.working = false
            self.busy = ""
        }
    }

    private func fail(_ error: Error) {
        let engine = error as? EngineError
        message = engine?.message ?? error.localizedDescription
        failureCode = engine?.code ?? ""
        failureDetails = engine?.details ?? .null
        technicalDetailsOpen = false
        screen = .failure
    }

    /// The title of the failure screen: what cannot be done, when the code says it.
    var failureTitle: String { Failures.title(code: failureCode) }

    /// The failure on screen in the chosen language, never the English message.
    var failureSentence: String { Failures.sentence(code: failureCode, details: failureDetails) }

    /// A drive of the settings that is not connected, as the failure screen says it: its role
    /// ("working" or "backup") and its name. Nil for any other failure, or a drive with no name.
    var driveAway: (role: String, name: String)? {
        guard failureCode == "volume_not_found", failureDetails["ui_reason"].string.isEmpty else { return nil }
        let drive = failureDetails["drive"].string
        let role = drive == "backup drive" ? "backup" : drive == "working drive" ? "working" : ""
        guard !role.isEmpty,
              let drive = drives.first(where: { $0["role"].string == role }),
              !drive["name"].string.isEmpty else { return nil }
        return (role, Words.driveName(drive["name"].string))
    }

    /// The drive the run on screen writes to: the working drive, or the backup drive.
    var targetName: String {
        toBackup && !backupDrive.isNull ? backupName : driveName
    }

    /// The name people know the working drive by.
    var driveName: String {
        // The name of the drive in the settings; a plain folder goes by its own name.
        if let working = drives.first(where: { $0["role"].string == "working" }),
           !working["name"].string.isEmpty {
            return Words.driveName(working["name"].string)
        }
        let name = plan["dest_volume"]["name"].string
        return Words.whole(name.isEmpty
                           ? URL(fileURLWithPath: plan["dest_root"].string).lastPathComponent : name)
    }
}

/// What the engine says as a code and a number, put into a sentence of the chosen
/// language. When a code is new to this window, the engine's own sentence is shown.
@MainActor
enum Sentences {
    /// One reason why the card is not safe to format yet.
    /// `backup` is empty when no backup drive is chosen: the sentence then says so.
    static func why(_ item: JSONValue, fallback: String, drive: String, backup: String) -> String {
        var key = "why." + item["code"].string
        if backup.isEmpty, L10n.shared.keys.contains(key + ".unset") { key += ".unset" }
        guard L10n.shared.keys.contains(key) else { return Words.sentence(fallback) }
        return t(key, ["n": item["count"].int, "drive": drive, "backup": backup])
    }

    /// Why a copy stopped before its end. A code with no sentence of its own here is said
    /// as the same error would be on the failure screen.
    static func stop(_ result: JSONValue, drive: String) -> String {
        let key = "stop." + result["reason_code"].string
        guard L10n.shared.keys.contains(key) else {
            return Failures.sentence(code: result["reason_code"].string, details: .null)
        }
        return t(key, ["drive": drive])
    }

    /// What is wrong with one setting, from the engine's code.
    static func issue(_ item: JSONValue) -> String {
        let key = "issue." + item["code"].string
        return L10n.shared.keys.contains(key) ? t(key) : t("failure.ui.config")
    }
}

extension JSONValue {
    /// The value as JSONSerialization wants it, to send a part of an answer back.
    var any: Any {
        switch self {
        case .null: return NSNull()
        case .bool(let b): return b
        case .number(let n): return n
        case .string(let s): return s
        case .array(let a): return a.map(\.any)
        case .object(let o): return o.mapValues(\.any)
        }
    }
}
