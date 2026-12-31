import AppKit
import SwiftUI

@main
enum Main {
    static func main() {
        let args = CommandLine.arguments
        func value(_ flag: String) -> String? {
            guard let i = args.firstIndex(of: flag), i + 1 < args.count else { return nil }
            return args[i + 1]
        }
        if args.contains("--raven-check") {
            exit(MainActor.assumeIsolated { RavenCheck.run() })
        }
        if args.contains("--failure-check") {
            L10n.shared.remember = false
            exit(MainActor.assumeIsolated { FailureCheck.run() })
        }
        if args.contains("--card-switch-check") {
            Task { @MainActor in exit(await CardSwitchCheck.run()) }
            RunLoop.main.run()
        }
        if args.contains("--awake-check") {
            exit(MainActor.assumeIsolated { AwakeCheck.run() })
        }
        if args.contains("--raven-trial") {
            let seconds = value("--raven-trial").flatMap { Double($0) } ?? 6
            Task { @MainActor in exit(await RavenTrial.run(seconds: seconds)) }
            NSApplication.shared.run()
        }
        if args.contains("--snapshot") || args.contains("--film") || args.contains("--selftest")
            || args.contains("--pacing") || args.contains("--landing") {
            // Pictures and trials leave no trace in what the app remembers.
            L10n.shared.remember = false
            if let language = value("--language") { L10n.shared.language = language }
        }
        if let folder = value("--landing") {
            // The landing page is in English unless a language is asked for.
            if value("--language") == nil { L10n.shared.language = "en" }
            MainActor.assumeIsolated { Snapshots.landing(into: folder) }
            exit(0)
        }
        if let folder = value("--snapshot") {
            MainActor.assumeIsolated { Snapshots.render(into: folder) }
            exit(0)
        }
        if let folder = value("--dmg-background") {
            MainActor.assumeIsolated { DiskImagePicture.render(into: folder) }
            exit(0)
        }
        if let folder = value("--film") {
            MainActor.assumeIsolated { Snapshots.film(into: folder) }
            exit(0)
        }
        if let mode = value("--update-trial") {
            MainActor.assumeIsolated { UpdateTrial.run(mode) }
        }
        if args.contains("--pacing") {
            let seconds = value("--pacing").flatMap { Double($0) } ?? 8
            Task { @MainActor in exit(await Pacing.run(seconds: seconds)) }
            NSApplication.shared.run()
        }
        if args.contains("--selftest") {
            Task { @MainActor in exit(await SelfTest.run(args)) }
            RunLoop.main.run()
        }
        MuninnApp.main()
    }
}

struct MuninnApp: App {
    @NSApplicationDelegateAdaptor(AppDelegate.self) private var delegate
    @StateObject private var model = AppModel()

    var body: some Scene {
        // A new id, so that a window remembered at the first, smaller size opens at the new one.
        WindowGroup("PTL Muninn", id: "main-2") {
            RootView(model: model)
                .onAppear {
                    delegate.model = model
                    model.croaks = Croak.isOn()
                    let voice = Croak()
                    model.croak = { voice.play() }
                    if let i = CommandLine.arguments.firstIndex(of: "--card"),
                       i + 1 < CommandLine.arguments.count {
                        model.cardFolder = CommandLine.arguments[i + 1]
                    }
                    model.start()
                }
        }
        .windowResizability(.contentSize)      // between the smallest size and any larger one
        .defaultSize(width: RootView.usual.width, height: RootView.usual.height)
        .commands {
            CommandGroup(replacing: .newItem) {}
            CommandGroup(after: .appInfo) { CheckForUpdatesItem() }
            // Help: the form to report a problem, filled with the version and the Mac.
            CommandGroup(replacing: .help) { ReportProblemItem() }
        }
    }
}

final class AppDelegate: NSObject, NSApplicationDelegate {
    var model: AppModel?

    func applicationDidFinishLaunching(_ notification: Notification) {
        NSApp.setActivationPolicy(.regular)
        NSApp.appearance = NSAppearance(named: .darkAqua)
        if let icon = Assets.url("AppIcon.icns").flatMap({ NSImage(contentsOf: $0) }) {
            NSApp.applicationIconImage = icon
        }
        NSApp.activate(ignoringOtherApps: true)
        // Updates are looked for once the app is where it stays (decision 47, 48).
        if !Install.offers { MainActor.assumeIsolated { Updates.shared.start() } }
        if let path = ProcessInfo.processInfo.environment["MUNINN_WINDOW_SNAPSHOT"] {
            DispatchQueue.main.asyncAfter(deadline: .now() + 6) { Self.snapshot(to: path) }
        }
    }

    /// For checks without a person at the screen: the live window draws itself into a file.
    private static func snapshot(to path: String) {
        var facts = "windows: \(NSApp.windows.map { "\($0.title) \($0.frame) visible=\($0.isVisible)" })\n"
        if let window = NSApp.windows.first(where: { $0.contentView != nil && $0.frame.width > 100 }),
           let view = window.contentView,
           let rep = view.bitmapImageRepForCachingDisplay(in: view.bounds) {
            view.cacheDisplay(in: view.bounds, to: rep)
            try? rep.representation(using: .png, properties: [:])?
                .write(to: URL(fileURLWithPath: path))
            facts += "drawn: content \(view.bounds)\n"
            for (name, kind) in [("close", NSWindow.ButtonType.closeButton),
                                 ("minimize", .miniaturizeButton), ("zoom", .zoomButton)] {
                let button = window.standardWindowButton(kind)
                facts += "\(name): \(button.map { "hidden=\($0.isHidden) enabled=\($0.isEnabled) at \($0.frame)" } ?? "none")\n"
            }
            facts += "resizable: \(window.styleMask.contains(.resizable)), frame \(window.frame)\n"
        }
        try? facts.write(toFile: path + ".txt", atomically: true, encoding: .utf8)
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }

    /// Closing the window ends the engine: it stops the run in progress cleanly,
    /// and the run can be continued the next time.
    func applicationWillTerminate(_ notification: Notification) {
        MainActor.assumeIsolated { model?.quit() }
    }
}
