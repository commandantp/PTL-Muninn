import Foundation
import os
import ServiceManagement

/// "Open Muninn when a memory card goes in", and keeping it through updates (decision 61).
///
/// macOS keeps the switch, with the app it belongs to: when the app is replaced by a newer
/// one it can forget it, and the switch is then off without anyone having turned it off. So
/// Muninn remembers the person's choice too, and at each start puts back what was lost.
/// Apple also asks for the watcher to be registered again whenever its program changed, or
/// "it may not launch": that is done once for each new version.
///
/// What a person chose always wins: turned off in Muninn, or in System Settings, it stays off.

/// macOS's side of it. A double takes its place in `--card-switch-check`.
protocol CardService {
    var status: SMAppService.Status { get }
    func register() throws
    func unregister() async throws
    /// Does macOS still run a watcher from before the app was replaced? It does until the
    /// person logs out, even when it has forgotten the switch.
    func stillRuns() async -> Bool
}

struct MacCardService: CardService {
    static let label = "com.pierretlambert.muninn.cards"
    private var service: SMAppService { SMAppService.agent(plistName: Self.label + ".plist") }

    var status: SMAppService.Status { service.status }
    func register() throws { try service.register() }
    func unregister() async throws { try await service.unregister() }

    func stillRuns() async -> Bool {
        await Task.detached {
            let ask = Process()
            ask.executableURL = URL(fileURLWithPath: "/bin/launchctl")
            ask.arguments = ["print", "gui/\(getuid())/\(Self.label)"]
            ask.standardOutput = FileHandle.nullDevice
            ask.standardError = FileHandle.nullDevice
            guard (try? ask.run()) != nil else { return false }
            ask.waitUntilExit()
            return ask.terminationStatus == 0
        }.value
    }
}

@MainActor
final class CardSwitch {
    enum Outcome: Equatable { case nothing, off, refused, renewed, failed(String) }

    static let wantedKey = "opensOnCard", buildKey = "opensOnCardBuild", appKey = "opensOnCardApp"

    private let service: CardService
    /// Where the choice is remembered. None for a trial: then nothing is put back either.
    private let store: UserDefaults?
    private let app: String
    private let build: String
    private let waits: [UInt64]         // seconds before each try
    /// Taken away and put back at this moment: the switch is on for the person.
    private(set) var renewing = false

    init(service: CardService = MacCardService(), store: UserDefaults?,
         app: String = Install.here.path,
         build: String = Bundle.main.object(forInfoDictionaryKey: "CFBundleVersion") as? String ?? "",
         waits: [UInt64] = [0, 1, 4]) {
        self.service = service
        self.store = store
        self.app = app
        self.build = build
        self.waits = waits
    }

    /// The switch of the app the person uses: the one in Applications, or the one it was
    /// turned on in. A trial, a build of a developer or the copy on a disk image neither
    /// remembers anything nor registers itself.
    static func ofThisApp(remember: Bool) -> CardSwitch {
        let trial = ["MUNINN_DATA_DIR", "MUNINN_MOVE_TO"].contains {
            ProcessInfo.processInfo.environment[$0] != nil
        }
        return CardSwitch(store: remember && !trial ? .standard : nil)
    }

    private var isOurs: Bool {
        Install.isInApplications(URL(fileURLWithPath: app)) || store?.string(forKey: Self.appKey) == app
    }

    var isOn: Bool { renewing || service.status == .enabled || service.status == .requiresApproval }
    /// Turned off in System Settings, or not allowed there yet.
    var waitsForApproval: Bool { !renewing && service.status == .requiresApproval }

    private func remember(_ wanted: Bool, registered: Bool = false) {
        store?.set(wanted, forKey: Self.wantedKey)
        if wanted { store?.set(app, forKey: Self.appKey) }
        if registered { store?.set(build, forKey: Self.buildKey) }
    }

    /// The person turns the switch.
    func set(_ on: Bool) async throws {
        if on {
            try service.register()
            remember(true, registered: true)
        } else {
            // Remembered first: whatever macOS answers, it is not put back at the next start.
            remember(false)
            try await service.unregister()
        }
    }

    /// Once at each start: puts back a switch that an update lost, and registers the new
    /// version's watcher.
    func atStart() async -> Outcome {
        guard let store, isOurs else { return .nothing }
        let wanted = store.object(forKey: Self.wantedKey) as? Bool
        switch service.status {
        case .requiresApproval:
            // Off in System Settings. If an update loses that too, it must not come back on.
            remember(false)
            return .refused
        case .enabled:
            if wanted == true, store.string(forKey: Self.buildKey) == build { return .nothing }
        default:
            // Versions before 1.0.3 remembered nothing. The watcher they left running tells.
            var on = wanted ?? false
            if wanted == nil { on = await service.stillRuns() }
            guard on else {
                remember(false)
                return .off
            }
        }
        return await renew()
    }

    private func renew() async -> Outcome {
        remember(true)          // before anything is taken away: a start cut short is made up for
        renewing = true
        defer { renewing = false }
        var problem = ""
        for wait in waits {
            if wait > 0 { try? await Task.sleep(nanoseconds: wait * 1_000_000_000) }
            if Task.isCancelled { return .nothing }
            // Also ends the watcher of the older version. Nothing to take away is no problem.
            try? await service.unregister()
            if Task.isCancelled { return .nothing }
            do { try service.register() } catch { problem = error.localizedDescription }
            switch service.status {
            case .enabled:
                remember(true, registered: true)
                return .renewed
            case .requiresApproval:
                remember(false)
                return .refused
            default: continue
            }
        }
        return .failed(problem)     // still wanted: the next start tries again
    }
}

/// `PTLMuninn --card-switch-check`: the rules above, on a double of macOS. It registers
/// nothing and touches no preference of the app.
@MainActor
enum CardSwitchCheck {
    private final class FakeMac: CardService {
        var status: SMAppService.Status
        var running: Bool
        var allowed = true
        var failures = 0
        var calls: [String] = []
        init(_ status: SMAppService.Status, running: Bool = false) { self.status = status; self.running = running }
        func register() throws {
            calls.append("register")
            if failures > 0 { failures -= 1; throw CocoaError(.fileWriteNoPermission) }
            status = allowed ? .enabled : .requiresApproval
            running = allowed
        }
        func unregister() async throws {
            calls.append("unregister")
            await Task.yield()
            guard status != .notFound else { running = false; throw CocoaError(.fileNoSuchFile) }
            status = .notRegistered
            running = false
        }
        func stillRuns() async -> Bool { running }
        /// macOS forgets the switch of an app that was replaced; the watcher goes on.
        func replaced() { status = .notFound; calls = [] }
        func restarted() { running = status == .enabled }
    }

    static func run() async -> Int32 {
        let suite = "muninn-card-switch-check"
        let store = UserDefaults(suiteName: suite)!
        var failed = 0, passed = 0
        func check(_ what: String, _ ok: Bool) {
            if ok { passed += 1 } else { failed += 1; print("NOT OK: \(what)") }
        }
        func fresh() { store.removePersistentDomain(forName: suite) }
        func app(_ mac: FakeMac, _ build: String, at path: String = "/Applications/PTL Muninn.app",
                 store kept: UserDefaults?) -> CardSwitch {
            CardSwitch(service: mac, store: kept, app: path, build: build, waits: [0, 0, 0])
        }
        let again = ["unregister", "register"]
        defer { fresh() }

        fresh()
        var mac = FakeMac(.notFound)
        check("never turned on: nothing", await app(mac, "55", store: store).atStart() == .off && mac.calls.isEmpty)
        mac.running = true
        check("asked only once", await app(mac, "56", store: store).atStart() == .off && mac.calls.isEmpty)

        fresh()
        mac = FakeMac(.notFound, running: true)
        check("from 1.0.2, forgotten by macOS: put back",
              await app(mac, "56", store: store).atStart() == .renewed && mac.status == .enabled)
        check("the older watcher is ended first", mac.calls == again)
        mac.calls = []
        check("the same version again: nothing", await app(mac, "56", store: store).atStart() == .nothing && mac.calls.isEmpty)
        mac.replaced(); mac.restarted()
        check("the next version, after a restart too: put back",
              await app(mac, "57", store: store).atStart() == .renewed && mac.status == .enabled)

        fresh()
        mac = FakeMac(.enabled, running: true)
        check("from 1.0.2, still known to macOS: the new watcher",
              await app(mac, "56", store: store).atStart() == .renewed && mac.calls == again)

        fresh()
        mac = FakeMac(.notRegistered)
        var it = app(mac, "56", store: store)
        try? await it.set(true)
        check("turned on by hand", it.isOn && mac.calls == ["register"])
        mac.calls = []
        check("then nothing to do at the next start", await app(mac, "56", store: store).atStart() == .nothing && mac.calls.isEmpty)
        try? await it.set(false)
        check("turned off by hand", !it.isOn)
        mac.replaced(); mac.running = true
        check("off stays off after an update", await app(mac, "57", store: store).atStart() == .off && mac.calls.isEmpty)

        fresh()
        mac = FakeMac(.enabled, running: true)
        it = app(mac, "56", store: store)
        _ = await it.atStart()
        mac.status = .requiresApproval; mac.calls = []
        check("turned off in System Settings: said, and left", await it.atStart() == .refused && mac.calls.isEmpty && it.waitsForApproval)
        mac.replaced()
        check("and an update does not turn it back on", await app(mac, "57", store: store).atStart() == .off && mac.calls.isEmpty)
        mac.status = .enabled
        check("allowed there again: on again", await app(mac, "57", store: store).atStart() == .renewed)

        fresh()
        mac = FakeMac(.notFound, running: true); mac.failures = 2
        check("macOS refuses twice: the third try", await app(mac, "56", store: store).atStart() == .renewed && mac.status == .enabled)
        fresh()
        mac = FakeMac(.enabled, running: true); mac.failures = 3
        let gave = await app(mac, "56", store: store).atStart()
        check("macOS refuses each time: said", { if case .failed = gave { return true } else { return false } }())
        mac.restarted()
        check("and the next start puts it back", await app(mac, "56", store: store).atStart() == .renewed && mac.status == .enabled)

        fresh()
        mac = FakeMac(.enabled, running: true)
        it = app(mac, "56", store: store)
        let start = Task { await it.atStart() }
        await Task.yield()
        start.cancel()
        _ = await start.value
        try? await it.set(false)
        check("turned off during the start: off", !it.isOn && mac.status != .enabled)

        fresh()
        mac = FakeMac(.notFound, running: true)
        check("a trial: nothing", await app(mac, "56", store: nil).atStart() == .nothing && mac.calls.isEmpty)
        check("a build elsewhere: nothing",
              await app(mac, "56", at: "/Volumes/PTL Muninn/PTL Muninn.app", store: store).atStart() == .nothing && mac.calls.isEmpty)
        mac = FakeMac(.notRegistered)
        try? await app(mac, "56", at: "/Users/you/Downloads/PTL Muninn.app", store: store).set(true)
        mac.replaced()
        check("left in Downloads and turned on there: put back there",
              await app(mac, "57", at: "/Users/you/Downloads/PTL Muninn.app", store: store).atStart() == .renewed)

        print("card switch check: \(passed) checks passed" + (failed > 0 ? ", \(failed) NOT OK" : ""))
        return failed == 0 ? 0 : 1
    }
}
