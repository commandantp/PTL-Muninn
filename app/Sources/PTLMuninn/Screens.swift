import AppKit
import QuartzCore
import SwiftUI

/// The one window. Each screen shows what the engine said and sends back what was chosen.
/// Every sentence comes from `t(...)`, so the window can be read in another language.
struct RootView: View {
    @ObservedObject var model: AppModel
    @ObservedObject private var words = L10n.shared
    /// Fixes the moving parts at one moment, for still pictures.
    var still: Double? = nil
    /// For a still picture of a copy: how far through its loop the raven is.
    var stillLoop: Double? = nil
    /// A still picture has one size. The window itself opens at `usual`, can be made
    /// larger, and never smaller than `least`, the size the screens were first drawn for.
    var fixed: CGSize? = nil
    /// For films: the raven's landing on the done screen, `time` seconds in, from `from`.
    var landingAt: (time: Double, from: CGPoint)? = nil
    /// For films: the bar of a copy, followed on the film's clock as the window follows it.
    var filmFlight: BarFlight? = nil
    static let usual = CGSize(width: 720, height: 820)
    static let least = CGSize(width: 560, height: 640)
    /// In a very wide window the screens stay a column in the middle.
    static let widest = 860.0
    /// The window's points, for the raven that goes from one screen to the next.
    static let space = "root"

    /// Where the copy's raven last was, and the raven's director: which moment plays.
    /// Held, not watched: only the raven's layer is drawn again when it changes.
    @State private var spot = RavenSpot()
    @State private var stage: RavenStage
    @State private var active = NSApplication.shared.isActive
    @State private var visible = true
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    /// For films: Reduce Motion as if it were on.
    var stillMotion = false

    init(model: AppModel, still: Double? = nil, stillLoop: Double? = nil, fixed: CGSize? = nil,
         landingAt: (time: Double, from: CGPoint)? = nil, filmFlight: BarFlight? = nil,
         stage: RavenStage? = nil, stillMotion: Bool = false) {
        self.model = model
        self.still = still
        self.stillLoop = stillLoop
        self.fixed = fixed
        self.landingAt = landingAt
        self.filmFlight = filmFlight
        self.stillMotion = stillMotion
        let director = stage ?? RavenStage()
        if let landingAt, stage == nil {
            director.filmLanding(from: landingAt.from, at: landingAt.time)
        }
        _stage = State(initialValue: director)
    }

    var body: some View {
        VStack(spacing: 0) {
            if model.screen == .welcome {
                WelcomeScreen(model: model, still: still)
            } else if model.screen == .starting {
                StartingScreen(still: still)
            } else if model.screen == .move {
                // Before the engine starts: no drives and no gear to show yet.
                MoveScreen(model: model)
                    .padding(.horizontal, 30)
                    .padding(.vertical, 12)
                Credit().padding(.bottom, 5)
            } else {
                Header(model: model)
                content
                    .padding(.horizontal, 30)
                    .padding(.bottom, 12)
                Credit().padding(.bottom, 5)
            }
        }
        .id(words.language)         // a new language draws every sentence again
        .coordinateSpace(name: Self.space)
        .environment(\.ravenSpot, spot)
        .environment(\.barFlight, filmFlight)
        .environment(\.ravenStage, stage)
        // The ravens, over everything: on the pictures the screens drew, and between them.
        .overlayPreferenceValue(RavenPlacesKey.self) { anchors in
            GeometryReader { proxy in
                RavenLayer(stage: stage, places: RavenPlaces(anchors, proxy), screen: model.screen,
                           outcome: model.doneOutcome)
            }
        }
        // The mouse over the window, and only over it: a raven that stands may look at it.
        .onContinuousHover(coordinateSpace: .named(Self.space)) { phase in
            switch phase {
            case .active(let point): stage.cursorMoved(point)
            case .ended: stage.cursorMoved(nil)
            }
        }
        // A new screen: the moment the change brings, if it can be seen moving. A flight
        // to the done screen, Huginn, the raven going home on an eject, the raven flying to
        // the card being read. Anything else ends what played.
        .onChange(of: model.screen) { before, now in
            let ejected = model.ejected != stage.ejectsSeen
            stage.ejectsSeen = model.ejected
            let fromCopy = before == .running && now == .done
            stage.screenChanged(from: before, to: now, .init(
                ejected: ejected && now == .noCard,
                spot: still == nil ? spot.point : nil,
                duetEligible: fromCopy && DuetCheck.eligible(runs: [model.before, model.result], safe: model.safe),
                outcome: model.doneOutcome))
        }
        // "Clear the rest" or "Hide for now" answered: nothing left to do brings the guardian,
        // a project put aside with more to do a nod. Told once the change of screen that came
        // with it was told, whatever their order.
        .onChange(of: model.inboxCleared) { _, _ in
            DispatchQueue.main.async {
                stage.inboxCleared(finished: model.homeClear, hid: model.lastSorting == .hide)
            }
        }
        .onAppear {
            stage.ejectsSeen = model.ejected
            stage.setReduceMotion(reduceMotion || stillMotion)
            stage.setShown(still == nil && active && visible)
        }
        .onChange(of: reduceMotion) { _, on in stage.setReduceMotion(on || stillMotion) }
        .background(WindowVisibility { seen in
            visible = seen
            stage.setShown(still == nil && active && visible)
        })
        .onReceive(NotificationCenter.default.publisher(
            for: NSApplication.didResignActiveNotification)) { _ in
            active = false
            stage.setShown(false)
        }
        .onReceive(NotificationCenter.default.publisher(
            for: NSApplication.didBecomeActiveNotification)) { _ in
            active = true
            stage.setShown(still == nil && visible)
        }
        .frame(maxWidth: Self.widest)
        .frame(minWidth: fixed?.width ?? Self.least.width, idealWidth: fixed?.width ?? Self.usual.width,
               maxWidth: fixed?.width ?? .infinity,
               minHeight: fixed?.height ?? Self.least.height, idealHeight: fixed?.height ?? Self.usual.height,
               maxHeight: fixed?.height ?? .infinity)
        .background(Theme.background)
        .background(WindowSetup())
        .foregroundStyle(Theme.text)
        .preferredColorScheme(.dark)
        // Back from Lightroom or Finder: what moved meanwhile is looked for at once.
        .onReceive(NotificationCenter.default.publisher(
            for: NSApplication.didBecomeActiveNotification)) { _ in model.lookAgain() }
    }

    @ViewBuilder private var content: some View {
        switch model.screen {
        case .starting, .move, .welcome: EmptyView()
        case .settings: SettingsScreen(model: model)
        case .noCard: HomeScreen(model: model)
        case .clear: ClearScreen(model: model)
        case .project: ProjectScreen(model: model)
        case .pick: PickScreen(model: model)
        case .reading: ReadingScreen(model: model, still: still)
        case .card: CardScreen(model: model)
        case .question: QuestionScreen(model: model)
        case .running: RunningScreen(model: model, still: still, stillLoop: stillLoop)
        case .comparing: ComparingScreen(model: model, still: still, stillLoop: stillLoop)
        case .done: DoneScreen(model: model)
        case .stopped: StoppedScreen(model: model)
        case .failure: FailureScreen(model: model)
        }
    }
}

// ---- shared pieces -----------------------------------------------------------------

/// The title bar takes the window's own dark color, so the window reads as one surface.
struct WindowSetup: NSViewRepresentable {
    func makeNSView(context: Context) -> NSView { Probe() }
    func updateNSView(_ nsView: NSView, context: Context) {}

    final class Probe: NSView {
        override func viewDidMoveToWindow() {
            guard let window else { return }
            window.titlebarAppearsTransparent = true
            window.backgroundColor = NSColor(Theme.background)
            window.isMovableByWindowBackground = true
        }
    }
}

struct Header: View {
    @ObservedObject var model: AppModel

    /// Settings can be opened whenever nothing is being read or copied.
    private var showsGear: Bool {
        switch model.screen {
        case .noCard, .card, .question, .done, .stopped, .failure: return true
        default: return false
        }
    }

    private var showsDrives: Bool {
        model.screen != .settings && model.screen != .starting
    }

    /// The free space of each drive is said on the card's screen and on the done screen,
    /// where it is what the next choice needs.
    private var showsFree: Bool { model.screen == .card || model.screen == .done }

    var body: some View {
        HStack(spacing: 10) {
            if let logo = Assets.logo {
                Image(nsImage: logo).resizable().interpolation(.high)
                    .aspectRatio(contentMode: .fit).frame(height: 34)
                    .ravenPlace(.logo)
                    .overlay(alignment: .topLeading) { LogoTap() }
            } else {
                Text("PTL Muninn").font(.system(size: 16, weight: .semibold))
            }
            Spacer()
            if showsDrives {
                ForEach(Array(model.drives.enumerated()), id: \.offset) { _, drive in
                    // On the screens about a card: what is free on each drive, under it.
                    let free = showsFree ? model.freeSpace(drive) : nil
                    DrivePill(name: Words.driveName(drive["name"].string),
                              connected: drive["connected"].bool,
                              free: free.map { t("card.room.free", ["size": Words.bytes($0)]) },
                              short: free != nil && model.lacksRoom(drive["role"].string))
                }
            }
            if showsGear {
                Button { model.openSettings() } label: {
                    Group {
                        if model.busy == "settings" {
                            ProgressView().controlSize(.small)
                        } else {
                            Image(systemName: "gearshape").font(.system(size: 15, weight: .medium))
                        }
                    }
                    .foregroundStyle(Theme.muted)
                    .frame(width: 30, height: 28)
                    .background(Theme.panel, in: RoundedRectangle(cornerRadius: 8))
                    .overlay(RoundedRectangle(cornerRadius: 8).stroke(Theme.border, lineWidth: 1))
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .disabled(model.working)
                .help(t("common.settings"))
                .accessibilityLabel(t("common.settings"))
            }
        }
        .padding(.horizontal, 30).padding(.top, 12).padding(.bottom, 8)
        .ravenPlace(.header)
    }
}

/// A click on the raven of the logo, and only on its tile: the rune comes alive a moment.
/// No sign of it anywhere, and nothing changes but the picture.
struct LogoTap: View {
    @Environment(\.ravenStage) private var stage

    var body: some View {
        GeometryReader { proxy in
            let tile = LogoGeometry.tile(in: CGRect(origin: .zero, size: proxy.size))
            Color.clear
                .contentShape(Rectangle())
                .frame(width: tile.width, height: tile.height)
                .offset(x: tile.minX, y: tile.minY)
                .onTapGesture { stage?.logoTapped() }
        }
        .accessibilityHidden(true)
    }
}

struct DrivePill: View {
    var name: String
    var connected: Bool
    /// "1.24 TB free", centered under the pill. Only for a drive that is here and whose
    /// free space the engine gave: never an old number for a drive that went away.
    var free: String? = nil
    /// The drive lacks room for a way the screen offers: its free space is said in amber.
    var short = false

    var body: some View {
        HStack(spacing: 6) {
            Circle().fill(connected ? Theme.green : Color.clear)
                .overlay(Circle().stroke(connected ? Theme.green : Theme.borderStrong, lineWidth: 1.5))
                .frame(width: 8, height: 8)
            Text(name).font(.system(size: 12, weight: .medium))
                .foregroundStyle(connected ? Theme.text : Theme.muted)
                .lineLimit(1).truncationMode(.middle).frame(maxWidth: 120)
                .fixedSize(horizontal: true, vertical: false)
        }
        .padding(.horizontal, 10).padding(.vertical, 5)
        .background(Theme.panel, in: RoundedRectangle(cornerRadius: 8))
        .overlay(RoundedRectangle(cornerRadius: 8).stroke(Theme.border, lineWidth: 1))
        // Under the pill, outside the header's height: the header stays as compact, and the
        // pills stay in line with the gear.
        .overlay(alignment: .bottom) {
            if let free {
                Text(free).font(.system(size: 10.5, weight: short ? .semibold : .medium))
                    .monospacedDigit()
                    .foregroundStyle(short ? Theme.amber : Theme.muted.opacity(0.85))
                    .lineLimit(1).fixedSize()
                    .offset(y: 15)
            }
        }
        .accessibilityElement(children: .combine)     // "GEKO 1-1, 1.24 TB free"
    }
}

/// Who made this, at the bottom of every screen.
struct Credit: View {
    var large = false
    @State private var over = false

    var body: some View {
        HStack(spacing: 7) {
            Text(t("credit.made_by")).italic()
            Text("·")
            Button { NSWorkspace.shared.open(Credits.coffee) } label: {
                Text(t("credit.coffee")).italic().underline(over)
            }
            .buttonStyle(.plain)
            .onHover { over = $0 }
        }
        .font(.system(size: large ? 12.5 : 10))
        .foregroundStyle(Theme.muted)
        // Under the working screens it stays out of the way, emoji included, and comes
        // forward when the pointer is on it.
        .opacity(large || over ? 1 : 0.5)
        .frame(maxWidth: .infinity)
    }
}

enum Credits {
    /// Where "Buy me a coffee" leads.
    static let coffee = URL(string: "https://go.pierretlambert.com/muninn-coffee")!
}

/// The languages the window can speak. One that is not written yet is shown as coming.
struct LanguageMenu: View {
    @ObservedObject private var words = L10n.shared

    var body: some View {
        Menu {
            ForEach(L10n.languages) { language in
                let ready = words.isReady(language.code)
                Button {
                    words.language = language.code
                } label: {
                    Text(ready ? language.name : t("language.soon", ["language": language.name]))
                }
                .disabled(!ready)
            }
        } label: {
            HStack(spacing: 6) {
                Image(systemName: "globe").font(.system(size: 12))
                Text(L10n.languages.first { $0.code == words.language }?.name ?? "English")
                    .font(.system(size: 13, weight: .medium))
                Image(systemName: "chevron.up.chevron.down").font(.system(size: 9, weight: .semibold))
            }
            .foregroundStyle(Theme.text)
            .padding(.horizontal, 11).padding(.vertical, 7)
            .background(Theme.panel, in: RoundedRectangle(cornerRadius: 8))
            .overlay(RoundedRectangle(cornerRadius: 8).stroke(Theme.border, lineWidth: 1))
            .contentShape(Rectangle())
        }
        .menuStyle(.button)
        .buttonStyle(.plain)
        .menuIndicator(.hidden)
        .fixedSize()
        .accessibilityLabel(t("language.label"))
    }
}

/// A title, one line under it, the body, and the buttons right under it. A screen
/// shorter than the window sits a little above its middle; a longer one fills it and its
/// body scrolls. The buttons are in the middle, the one that goes on at the right; a
/// `Spacer` among them sends them to the two edges, for a long form.
struct Page<Content: View, Actions: View>: View {
    var title: String
    var subtitle: String = ""
    /// A small picture above the title, for a question that has one.
    var mark: AnyView? = nil
    /// A small picture just before the title, on its line, for a result.
    var lead: AnyView? = nil
    /// The title and its line as a result says them, smaller, with or without `lead`.
    var result = false
    @ViewBuilder var content: Content
    @ViewBuilder var actions: Actions

    var body: some View {
        let small = result || lead != nil
        Lifted {
          VStack(alignment: .leading, spacing: 0) {
            // The picture, the title and its line sit in the middle of the window.
            VStack(spacing: 0) {
                if let mark { mark.padding(.bottom, small ? 10 : 14) }
                HStack(alignment: .center, spacing: 12) {
                    if let lead { lead }
                    Text(title).font(.system(size: small ? 26 : 30, weight: .bold))
                        .multilineTextAlignment(.center)
                        .fixedSize(horizontal: false, vertical: true)
                }
                if !subtitle.isEmpty {
                    Text(subtitle).font(.system(size: small ? 13.5 : 15))
                        .foregroundStyle(Theme.muted)
                        .multilineTextAlignment(.center)
                        .fixedSize(horizontal: false, vertical: true)
                        .padding(.top, small ? 6 : 8)
                }
            }
            .frame(maxWidth: .infinity)
            content.padding(.top, small ? 16 : 20)
            if Actions.self != EmptyView.self {
                HStack(spacing: 12) { actions }
                    .frame(maxWidth: .infinity)
                    .padding(.top, 26)
            }
          }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .padding(.top, 18)
    }
}

struct Fact: View {
    var text: String
    var tone: Color = Theme.teal
    var size: CGFloat = 14

    var body: some View {
        HStack(alignment: .firstTextBaseline, spacing: 9) {
            Circle().fill(tone).frame(width: 5, height: 5).offset(y: -3)
            Text(text).font(.system(size: size)).foregroundStyle(Theme.muted)
                .fixedSize(horizontal: false, vertical: true)
        }
    }
}

/// "+ 30 sidecar files": the small files (XMP, ACR and the like) that travel with the
/// photos and videos of an import. "" when there are none.
@MainActor func sidecars(_ coming: JSONValue) -> String {
    coming["sidecars"].int > 0 ? t("import.sidecars", ["n": coming["sidecars"].int]) : ""
}

/// What an import brings in, as the lines of an answer: the photos and videos, then
/// the sidecar files when there are some.
@MainActor func coming(_ coming: JSONValue) -> [String] {
    [t("older.imports", ["what": counted(photos: coming["photos"].int, videos: coming["videos"].int,
                                         files: coming["files"].int)])]
        + (coming["sidecars"].int > 0 ? [sidecars(coming)] : [])
}

/// One way to bring a card in: its sign, its name, one line, and how much it is.
struct ModeLabel<Sign: View>: View {
    var title: String
    var detail: String
    var meta: String = ""
    /// A second, smaller line under `meta`: what comes on top of it.
    var more: String = ""
    var busy = false
    @ViewBuilder var sign: Sign

    var body: some View {
        HStack(alignment: .center, spacing: 14) {
            sign.foregroundStyle(Theme.amber).frame(width: 32, height: 30)
                .accessibilityHidden(true)
            VStack(alignment: .leading, spacing: 3) {
                Text(title).font(.system(size: 17, weight: .bold)).foregroundStyle(Theme.text)
                Text(detail).font(.system(size: 13)).foregroundStyle(Theme.muted)
                    .fixedSize(horizontal: false, vertical: true)
            }
            Spacer(minLength: 6)
            if busy {
                ProgressView().controlSize(.small)
            } else if !meta.isEmpty {
                VStack(alignment: .trailing, spacing: 2) {
                    Text(meta).font(.system(size: 12, weight: .medium)).foregroundStyle(Theme.muted)
                        .lineLimit(1).fixedSize()
                    if !more.isEmpty {
                        Text(more).font(.system(size: 11)).foregroundStyle(Theme.muted.opacity(0.8))
                            .lineLimit(1).fixedSize()
                    }
                }
            }
        }
        .contentShape(Rectangle())
    }
}

/// A button that shows it was heard: while the engine answers it turns a small wheel,
/// and the other buttons step back.
struct ActionButton: View {
    @ObservedObject var model: AppModel
    var title: String
    var tag: String
    /// A small sign before the words. While the engine answers, the wheel takes its place.
    var symbol: String? = nil
    var quiet = false
    var action: () -> Void

    var body: some View {
        let busy = model.working && model.busy == tag
        let label = HStack(spacing: 8) {
            if busy {
                ProgressView().controlSize(.small)
                    .environment(\.colorScheme, quiet ? .dark : .light)
            } else if let symbol {
                Image(systemName: symbol).font(.system(size: 13, weight: .semibold))
                    .accessibilityHidden(true)
            }
            Text(title)
        }
        Group {
            if quiet {
                Button(action: action) { label }.buttonStyle(QuietButton())
            } else {
                Button(action: action) { label }.buttonStyle(PrimaryButton())
            }
        }
        .opacity(model.working && !busy ? 0.45 : 1)
    }
}

/// "Safe copies, N of 2" and the sentence that goes with it. The number is the engine's.
struct SafePanel: View {
    @ObservedObject var model: AppModel
    /// On a screen with little room, the drives are drawn small with their words beside.
    var compact = false

    var body: some View {
        let copies = model.safe["copies"].int
        let safe = model.safe["safe"].bool
        let why = model.safe["why"]
        let reasons = model.safe["reasons"].strings
        let notKept = model.safe["counts"]["not_kept"].int
        let places = model.safe["places"].array
        // The backup drive by its name, or nothing when none is chosen.
        let backup = places.first { $0["role"].string == "backup" }
            .map { Words.driveName($0["name"].string) } ?? ""
        Panel(padding: compact ? 12 : 16) {
            VStack(alignment: .leading, spacing: compact ? 6 : 8) {
                HStack(spacing: 8) {
                    Text(t("safe.copies")).font(.system(size: 13, weight: .semibold))
                        .foregroundStyle(Theme.muted)
                    Text(t("safe.of_two", ["n": copies])).font(.system(size: 13, weight: .semibold))
                    if places.isEmpty {
                        ForEach(0..<2, id: \.self) { i in
                            Circle().fill(i < copies ? Theme.green : Color.clear)
                                .overlay(Circle().stroke(i < copies ? Theme.green : Theme.borderStrong,
                                                         lineWidth: 1.5))
                                .frame(width: 12, height: 12)
                        }
                    }
                    Spacer(minLength: 12)
                }
                // One drawing per drive: the working drive, then the backup drive when
                // one is chosen. The engine counted what each one holds.
                if places.count > 1 || (model.quickLook > 0 && !places.isEmpty) {
                    // Two drives: two columns, one per drive, row facing row, so that what
                    // is on one and not on the other is read across. A working drive alone
                    // is drawn the same way when it has files to compare: the row and its
                    // button need the room.
                    let unseen = model.reason("backup_away")
                    HStack(alignment: .top, spacing: compact ? 8 : 10) {
                        ForEach(Array(places.enumerated()), id: \.offset) { _, place in
                            PlaceColumn(place: place,
                                        unseen: place["role"].string == "backup" ? unseen : 0,
                                        quick: place["role"].string == "working" ? model.quickLook : 0,
                                        compare: place["role"].string == "working" && model.offersCompare
                                            ? { model.compare() } : nil,
                                        compact: compact)
                        }
                    }
                    .fixedSize(horizontal: false, vertical: true)
                    .padding(.vertical, compact ? 0 : 2)
                } else if !places.isEmpty {
                    HStack(alignment: .top, spacing: 8) {
                        ForEach(Array(places.enumerated()), id: \.offset) { _, place in
                            let have = place["files"].int, of = place["of"].int
                            let here = place["connected"].bool
                            PlaceTile(name: Words.driveName(place["name"].string),
                                      note: !here ? t("place.away")
                                          : have == 0 ? t("place.none")
                                          : have >= of ? t("place.full")
                                          : t("place.part", ["n": have, "total": of]),
                                      full: here && of > 0 && have >= of, here: here,
                                      compact: compact)
                        }
                    }
                    .padding(.vertical, compact ? 0 : 2)
                }
                // The verdict in a box of its own, with a shield: amber to warn, green when
                // the card can be formatted. What was decided against is not looked for,
                // and the box says so.
                Notice(symbol: safe ? "checkmark.shield.fill" : "exclamationmark.shield.fill",
                       tone: safe ? Theme.green : Theme.amber,
                       title: safe ? t("safe.yes") : t("safe.no"),
                       lines: reasons.prefix(3).enumerated().map { i, reason in
                           Sentences.why(why[i], fallback: reason, drive: model.driveName,
                                         backup: backup)
                       } + (notKept > 0 ? [t("safe.not_kept", ["n": notKept])] : []))
                    .padding(.top, compact ? 2 : 4)
                if !model.note.isEmpty {
                    Text(model.note).font(.system(size: 13)).foregroundStyle(Theme.text)
                        .fixedSize(horizontal: false, vertical: true)
                }
            }
        }
    }
}

/// "Eject card", with the sign of the key that does it.
struct EjectButton: View {
    @ObservedObject var model: AppModel

    var body: some View {
        Button { model.ejectCard() } label: {
            HStack(spacing: 8) {
                Image(systemName: "eject").font(.system(size: 13, weight: .semibold))
                    .accessibilityHidden(true)
                Text(t("common.eject"))
            }
        }
        .buttonStyle(QuietButton())
    }
}

/// How far a reading is: a plain line that fills up.
struct Meter: View {
    var fraction: Double

    var body: some View {
        let done = min(max(fraction, 0), 1)
        GeometryReader { geo in
            ZStack(alignment: .leading) {
                Capsule().fill(Theme.panelRaised)
                Capsule().fill(Theme.amber).frame(width: max(6, geo.size.width * done))
            }
        }
        .frame(height: 6)
        .accessibilityElement()
        .accessibilityValue(Text("\(Int(done * 100)) %"))
    }
}

// ---- screens -------------------------------------------------------------------------

/// The moment before the engine has answered: the picture of the welcome, in the middle
/// of the window, and two words under it.
struct StartingScreen: View {
    var still: Double? = nil

    var body: some View {
        VStack(spacing: 0) {
            Spacer(minLength: 0)
            RavenFlight(phase: still)
                .frame(width: 420, height: 128)
                .accessibilityHidden(true)
            BigLogo().padding(.top, 26)
            Text(t("starting.title"))
                .font(.system(size: 19, weight: .medium))
                .padding(.top, 14)
            Text(t("starting.subtitle"))
                .font(.system(size: 14)).foregroundStyle(Theme.muted)
                .padding(.top, 5)
            Spacer(minLength: 0)
        }
        .multilineTextAlignment(.center)
        .padding(.bottom, 44)       // a little above the middle, where the eye puts the center
        .frame(maxWidth: .infinity, maxHeight: .infinity)
    }
}

struct NoCardScreen: View {
    @ObservedObject var model: AppModel

    var body: some View {
        Page(title: t("nocard.title"), subtitle: t("nocard.subtitle")) {
            VStack(spacing: 18) {
                CardGlyph(color: Theme.borderStrong)
                    .frame(width: 84, height: 113)
                    .ravenPlace(.waiting)
                    .frame(maxWidth: .infinity).padding(.vertical, 18)
                // Connected or not is said by the drives at the top right. Only what they
                // cannot say is written here: a drive that is not the one that was chosen.
                ForEach(Array(model.drives.enumerated()), id: \.offset) { _, drive in
                    let name = Words.driveName(drive["name"].string)
                    if drive["problem_code"].string == "not_permitted" {
                        Fact(text: Failures.sentence(code: "not_permitted",
                                                     details: .object(["path": drive["problem_path"]])),
                             tone: Theme.amber)
                    } else if !drive["connected"].bool
                        && (name.isEmpty || drive["problem_code"].string == "volume_mismatch")
                        && !drive["problem"].string.isEmpty {
                        Fact(text: Failures.sentence(code: drive["problem_code"].string,
                                                     reason: drive["problem_reason"].string),
                             tone: Theme.amber)
                    }
                }
                // A card that macOS keeps closed cannot be read: it is named, not left out.
                ForEach(Array(model.refusedCards.enumerated()), id: \.offset) { _, card in
                    Fact(text: t("failure.ui.not_permitted", ["folder": card["name"].string]), tone: Theme.amber)
                }
                if model.refusedCards.count > 0
                    || model.drives.contains(where: { $0["problem_code"].string == "not_permitted" }) {
                    PrivacyLink()
                }
            }
        } actions: {
            // On a working drive nothing was imported to yet, a project folder can be
            // made all the same.
            if model.overview["working"]["connected"].bool
                && (model.hasProjectFolders || !model.homeNote.isEmpty) {
                VStack(spacing: 14) {
                    if model.hasProjectFolders { NewProjectButton(model: model) }
                    HomeNote(model: model)
                }
                .frame(maxWidth: .infinity)
                .disabled(model.working)
            }
        }
    }
}

struct ReadingScreen: View {
    @ObservedObject var model: AppModel
    /// Fixes the raven's wings at one moment, for still pictures.
    var still: Double? = nil

    var body: some View {
        let drive = model.driveName
        Page(title: model.learning ? t("reading.drive.title", ["drive": drive]) : t("reading.card.title"),
             subtitle: model.learning ? t("reading.drive.subtitle", ["drive": drive])
                : t("reading.card.subtitle"),
             // What is read, drawn large, and the raven flying around it.
             mark: model.learning
                ? AnyView(RavenOrbit(phase: still, width: 150, height: 96) {
                    DriveGlyph(color: Theme.amber)
                })
                : AnyView(RavenOrbit(phase: still, width: 96, height: 129) { CardGlyph() })) {
            VStack(spacing: 10) {
                Meter(fraction: model.readTotal > 0
                      ? Double(model.readDone) / Double(model.readTotal) : 0)
                    .frame(maxWidth: 360)
                if model.learning {
                    Text(model.learningFolder).font(.system(size: 14)).foregroundStyle(Theme.muted)
                        .lineLimit(1).truncationMode(.middle)
                } else if model.readTotal > 0 {
                    Text(t("progress.files", ["done": model.readDone, "n": model.readTotal]))
                        .font(.system(size: 14)).foregroundStyle(Theme.muted)
                }
            }
            .frame(maxWidth: .infinity)
        } actions: { EmptyView() }
    }
}

/// What the card holds, photos on one side and videos on the other, then the two ways
/// to bring it in. Every number is the engine's.
struct CardScreen: View {
    @ObservedObject var model: AppModel

    private var summary: JSONValue { model.plan["summary"] }

    private var nothingNew: Bool { !model.cardHasNew }

    /// The older photos left out will be shown, day by day, before a clean import: the
    /// engine asks about them (settings "ask"). Then the box says so.
    private var reviewsOlder: Bool {
        model.plan["needs"].array.contains { $0["type"].string == "old_photos" }
    }

    private var subtitle: String {
        var parts = [model.scan["label"].string]
        let from = summary["from"].string.isEmpty ? model.scan["from"].string : summary["from"].string
        let to = summary["to"].string.isEmpty ? model.scan["to"].string : summary["to"].string
        if !from.isEmpty { parts.append(Words.days(from, to)) }
        return parts.filter { !$0.isEmpty }.joined(separator: " · ")
    }

    /// What is known about the photos, or the videos, that are not simply new.
    private func rows(_ kind: String) -> [KindRow] {
        let counts = summary["by_kind"][kind]
        let drive = model.driveName
        var out: [KindRow] = []
        func add(_ field: String, _ key: String, _ symbol: String, _ tone: Color = Theme.teal,
                 note: String = "") {
            let n = counts[field].int
            if n > 0 {
                out.append(KindRow(symbol: symbol, text: t(key, ["n": n, "drive": drive]), tone: tone,
                                   note: note))
            }
        }
        add("with_marks", "card.row.rated", "star.fill", Theme.amber)
        add("already_imported", "card.row.imported", "checkmark.circle")
        add("old_left_out", "card.row.older", "clock.arrow.circlepath",
            note: kind == "photo" && reviewsOlder ? t("card.older.review") : "")
        add("seen_not_kept", "card.row.not_kept", "xmark.circle")
        add("lost_track", "card.row.lost", "questionmark.circle", Theme.amber)
        add("changed", "card.row.changed", "arrow.triangle.2.circlepath", Theme.amber)
        add("unreadable", "card.row.unreadable", "exclamationmark.triangle", Theme.amber)
        return out
    }

    private func box(_ kind: String, symbol: String, new: String, plain: String) -> KindBox {
        KindBox(symbol: symbol, count: nothingNew ? nil : summary["by_kind"][kind]["new"].int,
                label: nothingNew ? plain : new, rows: rows(kind))
    }

    private func dim(_ tag: String) -> Double { model.working && model.busy != tag ? 0.45 : 1 }

    /// The name patterns of the settings change the names the camera gave. Only the
    /// sentence under "Clean import" depends on it.
    private var renames: Bool {
        let names = model.settings["names"]
        return (names["rename_photos"].bool && names["photo"].string != "{current_filename}")
            || (names["rename_videos"].bool && names["video"].string != "{current_filename}")
    }

    /// The card is not whole on the backup drive yet, and the settings do not say
    /// "never": the copy is offered here, for as long as the card is in.
    private var offersCopy: Bool {
        !model.backupDrive.isNull && model.lacksCardCopy
            && model.settings["import"]["backup_card"].string != "never"
    }

    var body: some View {
        // The card above the title, as large as the window allows: smaller in a small
        // window, and left out before anything would have to scroll. With nothing new on
        // it, the same card: the raven stands on it as on a card it knows.
        ViewThatFits(in: .vertical) {
            page(card: 44)
            page(card: 34)
            page(card: 26)
            page(card: nil)
        }
    }

    /// The screen, with the card drawn `card` points high over the title.
    private func page(card: CGFloat?) -> some View {
        let run = model.unfinishedRun
        let kinds = summary["by_kind"]
        let unknown = summary["unrecognised"].int
        return Page(title: nothingNew ? t("card.title.nothing") : t("card.title.new"), subtitle: subtitle,
             mark: card.map { height in
                 AnyView(CardGlyph(color: Theme.amber).frame(width: height * 580 / 780, height: height)
                    .ravenCard(height >= 40, known: nothingNew)
                    .accessibilityHidden(true))
             },
             lead: nothingNew ? AnyView(CheckMark()) : nil) {
            Fits {
                VStack(alignment: .leading, spacing: nothingNew ? 10 : 12) {
                    HStack(alignment: .top, spacing: 12) {
                        box("photo", symbol: "photo",
                            new: t("card.photos", ["n": kinds["photo"]["new"].int]),
                            plain: t("card.kind.photos"))
                        box("video", symbol: "video",
                            new: t("card.videos", ["n": kinds["video"]["new"].int]),
                            plain: t("card.kind.videos"))
                    }
                    .fixedSize(horizontal: false, vertical: true)
                    // The room on each drive, before a choice: a drive too small says so.
                    if !nothingNew || offersCopy {
                        RoomLine(model: model, importing: !nothingNew)
                    }
                    if unknown > 0 {
                        SignLine(symbol: "exclamationmark.triangle",
                                 text: t("card.fact.unrecognised", ["n": unknown]), tone: Theme.amber)
                    }
                    if nothingNew && run.isNull && !model.safe.isNull {
                        SafePanel(model: model, compact: true)
                        if offersCopy { CardCopy(model: model, brief: model.offersCompare) }
                    } else if !model.note.isEmpty {
                        // After a comparison that found other files: why they are new.
                        SignLine(symbol: "exclamationmark.triangle", text: model.note,
                                 tone: Theme.amber)
                    }
                }
                .padding(1)         // the outline of the boxes is not cut by the scrolling edge
            }
        } actions: {
            VStack(alignment: .leading, spacing: 10) {
                if !run.isNull {
                    UnfinishedPanel(model: model, run: run)
                } else {
                    let backup = model.busy == "field_backup", clean = model.busy == "clean_import"
                    if !nothingNew {
                        Text(t("card.question")).font(.system(size: 16, weight: .bold))
                            .multilineTextAlignment(.center)
                            .fixedSize(horizontal: false, vertical: true)
                            .frame(maxWidth: .infinity)
                    }
                    if !nothingNew {
                        Button { model.choose("clean_import") } label: {
                            ModeLabel(title: t("card.import.title"),
                                      detail: renames ? t("card.import.detail")
                                          : t("card.import.detail.same_names"),
                                      // The photos and videos, as counted above, then
                                      // apart the small files that travel with them.
                                      meta: counted(photos: summary["coming"]["photos"].int,
                                                    videos: summary["coming"]["videos"].int,
                                                    files: summary["coming"]["files"].int),
                                      more: sidecars(summary["coming"]),
                                      busy: clean) {
                                ZStack {
                                    Image(systemName: "folder").font(.system(size: 26))
                                    Image(systemName: "arrow.down").font(.system(size: 10, weight: .bold))
                                        .offset(y: 2)
                                }
                            }
                        }
                        .buttonStyle(ChoiceButton(strong: true, lit: clean, padding: 14))
                        .opacity(dim("clean_import"))
                    }
                    Button { model.choose("field_backup") } label: {
                        ModeLabel(title: t("card.backup.title"), detail: t("card.backup.detail"),
                                  meta: t("count.files", ["n": model.scan["files"].int]) + " · "
                                      + Words.bytes(model.scan["bytes"].double),
                                  busy: backup) {
                            Image(systemName: "sdcard").font(.system(size: 26))
                        }
                    }
                    .buttonStyle(ChoiceButton(lit: backup, padding: nothingNew ? 11 : 14))
                    .opacity(dim("field_backup"))
                    // A project folder can be made before the card is imported.
                    CardFoot(model: model, eject: nothingNew).padding(.top, nothingNew ? 8 : 4)
                }
            }
            .disabled(model.working)
        }
    }
}

/// A drive too small for a way of bringing the card in, said before a choice: a line for
/// each way that would not fit, as the engine counted the room when the card was read.
/// What is free on each drive is said in the header, under the drive (in amber here).
struct RoomLine: View {
    @ObservedObject var model: AppModel
    /// Something new is on the card: the clean import and the field backup are offered.
    var importing: Bool

    var body: some View {
        // With nothing new, only the copy of the card is left to make: its drive alone.
        let drives = model.room["drives"].array.filter {
            $0["connected"].bool && (importing || $0["role"].string == "backup")
        }
        let lines = drives.flatMap { model.shortWays($0, importing: importing) }
        if !lines.isEmpty {
            VStack(alignment: .leading, spacing: 6) {
                ForEach(lines, id: \.self) { line in
                    SignLine(symbol: "exclamationmark.triangle", text: line, tone: Theme.amber)
                }
            }
        }
    }
}

/// A run of this card that was cut short has to be settled before anything new.
struct UnfinishedPanel: View {
    @ObservedObject var model: AppModel
    var run: JSONValue

    var body: some View {
        Panel {
            VStack(spacing: 10) {
                Text(run["kind"].string == "field_backup" ? t("unfinished.title.backup")
                     : t("unfinished.title.import"))
                    .font(.system(size: 17, weight: .semibold))
                // "4 files left. 3 files done." The second one only when it is known.
                Text(t("unfinished.left", ["n": run["left"].int])
                     + (run["done"].isNull ? "" : " " + t("unfinished.done", ["n": run["done"].int])))
                    .font(.system(size: 14)).foregroundStyle(Theme.muted)
                    .fixedSize(horizontal: false, vertical: true)
                // The one that goes on is at the right.
                HStack(spacing: 12) {
                    ActionButton(model: model, title: t("unfinished.drop"), tag: "drop", quiet: true) {
                        model.giveUp(run["session"].int)
                    }
                    ActionButton(model: model, title: t("common.continue"), tag: "resume") {
                        model.resume(run["session"].int)
                    }
                }
                .padding(.top, 6)
            }
            .multilineTextAlignment(.center)
            .frame(maxWidth: .infinity)
        }
        .overlay(RoundedRectangle(cornerRadius: 14).stroke(Theme.amber, lineWidth: 1.5))
    }
}

struct QuestionScreen: View {
    @ObservedObject var model: AppModel

    var body: some View {
        let need = model.need
        Group {
            switch need["type"].string {
            case "where": WhereQuestion(model: model, need: need)
            case "already_culled": CulledQuestion(model: model)
            case "old_photos": OlderQuestion(model: model, need: need)
            case "unfinished_run": unfinished(need)
            case "learn_drive": learn(need)
            case "space": space(need)
            case "destination_inside_source":
                blocked(t("blocked.inside.title"), t("blocked.inside.detail"))
            case "destination_read_only":
                blocked(t("blocked.readonly.title", ["drive": model.targetName]),
                        t("blocked.readonly.detail"))
            default:
                blocked(t("blocked.unknown.title"), need["type"].string)
            }
        }
        .disabled(model.working)
    }

    private var back: some View {
        ActionButton(model: model, title: t("common.back"), tag: "back", quiet: true) {
            model.backToCard()
        }
    }

    private func learn(_ need: JSONValue) -> some View {
        let drive = model.driveName
        return Page(title: t("learn.title", ["drive": drive]),
                    subtitle: t("learn.subtitle", ["n": need["folders"].int]),
                    mark: AnyView(IconTile.drive)) {
            VStack(alignment: .leading, spacing: 9) {
                Fact(text: t("learn.fact.why"))
                Fact(text: t("learn.fact.reads_only", ["drive": drive]), tone: Theme.green)
                Fact(text: t("learn.fact.time"))
                Fact(text: t("learn.fact.skip"), tone: Theme.amber)
            }
            .frame(maxWidth: .infinity)
        } actions: {
            VStack(spacing: 16) {
                HStack(spacing: 12) {
                    ActionButton(model: model, title: t("common.skip"), tag: "skip", quiet: true) {
                        model.skipLearn()
                    }
                    Button(t("learn.read", ["drive": drive])) { model.learn() }
                        .buttonStyle(PrimaryButton())
                }
            }
        }
    }

    private func unfinished(_ need: JSONValue) -> some View {
        Page(title: t("unfinished.first")) {
            UnfinishedPanel(model: model, run: need)
        } actions: {
            back
        }
    }

    private func space(_ need: JSONValue) -> some View {
        Page(title: t("space.title", ["drive": model.targetName]),
             subtitle: t("space.subtitle", ["needed": Words.bytes(need["needed"].double),
                                            "free": Words.bytes(need["free"].double)]),
             mark: AnyView(IconTile.drive)) {
            EmptyView()
        } actions: {
            back
        }
    }

    private func blocked(_ title: String, _ detail: String) -> some View {
        Page(title: title, subtitle: detail, mark: AnyView(IconTile.drive)) { EmptyView() } actions: {
            back
        }
    }
}

/// "Already culled this card?": two answers, each drawn as where the new photos go. Into
/// a project, its own Photos Inbox has the same two folders (decision 57).
struct CulledQuestion: View {
    @ObservedObject var model: AppModel

    var body: some View {
        let folders = model.settings["folders"]
        let into = model.plan["summary"]["into"]
        let inbox = into.isNull ? folders["inbox"].string
            : readable(into["folder"].string + "/" + into["inbox"].string)
        let clips = into.isNull ? folders["videos_inbox"].string
            : readable(into["folder"].string + "/" + into["videos"].string)
        let kinds = model.plan["summary"]["by_kind"]
        let all = kinds["photo"]["new"].int, marked = kinds["photo"]["with_marks"].int
        let videos = kinds["video"]["new"].int
        let toCull = folders["to_cull"].string, toImport = folders["to_import"].string
        // Under "Yes" the marked photos go to one folder and the rest to the other.
        let apart = [Route(starred: true, count: marked, folder: toImport)]
            + (all > marked ? [Route(count: all - marked, folder: toCull)] : [])
        Page(title: t("culled.title"), subtitle: t("culled.subtitle", ["n": marked, "total": all]),
             mark: AnyView(Stars())) {
            // As on the Option B board: one answer per row, each with where the photos go.
            VStack(spacing: 12) {
                Caption(symbol: "tray", text: t("culled.caption", ["inbox": inbox]))
                    .padding(.top, 10).padding(.bottom, 2)
                RowAnswer(model: model, tag: "no", title: t("common.not_yet"),
                          routes: [Route(count: all, folder: toCull)],
                          detail: t("culled.no.detail", ["to_cull": toCull])) {
                    model.answerCulled(false)
                } picture: {
                    PhotoPile()
                }
                RowAnswer(model: model, tag: "yes", title: t("common.yes"), routes: apart,
                          detail: t("culled.yes.detail", ["to_import": toImport])) {
                    model.answerCulled(true)
                } picture: {
                    PhotoPile(starred: true)
                }
                if videos > 0 {
                    SignLine(symbol: "video", text: t("culled.videos", [
                        "n": videos, "inbox": clips]))
                        .padding(.top, 6)
                }
            }
            .frame(maxWidth: 480)
            .frame(maxWidth: .infinity)
        } actions: {
            ActionButton(model: model, title: t("common.back"), tag: "back", quiet: true) {
                model.backToCard()
            }
        }
    }
}

/// Photos taken before others of this card that were imported, and never imported
/// themselves. A warning, the question, and two answers, each with what it brings in.
/// The days are one button away, with what was compared and what was not.
struct OlderQuestion: View {
    @ObservedObject var model: AppModel
    var need: JSONValue

    private var listed: Bool { model.daysOpen }

    var body: some View {
        let drive = model.driveName
        let summary = model.plan["summary"]
        let kinds = summary["by_kind"]
        let n = need["count"].int
        let oldPhotos = kinds["photo"]["old_left_out"].int, oldVideos = kinds["video"]["old_left_out"].int
        let onlyPhotos = oldVideos == 0, onlyVideos = oldPhotos == 0
        let title = onlyPhotos ? t("older.title.photos", ["n": n])
            : onlyVideos ? t("older.title.videos", ["n": n]) : t("older.title.both", ["n": n])
        let subtitle = onlyPhotos ? t("older.subtitle.photos", ["n": n])
            : onlyVideos ? t("older.subtitle.videos", ["n": n]) : t("older.subtitle.mixed")
        // The same sign as on the card screen's line about them, beside their kind.
        let kind = onlyVideos ? "video" : "photo"
        Page(title: title, subtitle: subtitle,
             lead: AnyView(Image(systemName: "exclamationmark.triangle.fill").font(.system(size: 25))
                .foregroundStyle(Theme.amber).accessibilityHidden(true))) {
            VStack(alignment: .leading, spacing: 0) {
                if listed {
                    VStack(alignment: .leading, spacing: 8) {
                        SignLine(symbol: "checkmark.circle",
                                 text: t("before.checked", ["n": need["known_on_drive"].int, "drive": drive]),
                                 tone: Theme.green)
                        SignLine(symbol: "exclamationmark.triangle",
                                 text: t("before.not_checked", ["drive": drive]), tone: Theme.amber)
                        SignLine(symbol: "chevron.right.circle", text: t("before.files.hint"),
                                 tone: Theme.muted)
                        // As tall as its days, or as the window allows: then it scrolls.
                        DayTable(rows: need["days"].array, drive: drive, open: $model.dayFiles)
                    }
                    .layoutPriority(1)
                } else {
                    either(kinds)
                    Text(t("older.question", ["n": n])).font(.system(size: 19, weight: .bold))
                        .multilineTextAlignment(.center)
                        .fixedSize(horizontal: false, vertical: true)
                        .frame(maxWidth: .infinity)
                        .padding(.top, 18)
                    HStack(alignment: .top, spacing: 12) {
                        PictureAnswer(model: model, tag: "no", title: t("older.no.title", ["n": n]),
                                      numbers: coming(summary["coming"]),
                                      detail: t("older.no.detail", ["n": n]), strong: true) {
                            model.answerOld(include: false)
                        } picture: {
                            Journey(from: .older(kind), to: .notFolder)
                        }
                        PictureAnswer(model: model, tag: "yes", title: t("older.yes.title", ["n": n]),
                                      numbers: coming(summary["coming_with_old"]),
                                      detail: onlyPhotos && kinds["photo"]["new"].int > 0
                                          ? t("older.yes.detail.photos",
                                              ["n": n, "to_cull": model.settings["folders"]["to_cull"].string])
                                          : t("older.yes.detail.plain", ["n": n])) {
                            model.answerOld(include: true)
                        } picture: {
                            Journey(from: .older(kind), to: .folder)
                        }
                    }
                    .fixedSize(horizontal: false, vertical: true)
                    .padding(.top, 12)
                }
                Fact(text: onlyPhotos ? t("older.warning.photos") : t("older.warning.mixed"),
                     tone: Theme.amber, size: 12.5)
                    .padding(.top, 12)
            }
        } actions: {
            ActionButton(model: model, title: t("common.back"), tag: "back", quiet: true) {
                model.backToCard()
            }
            // One button, in one place: it opens the days, then closes them again.
            Button { model.daysOpen.toggle() } label: {
                HStack(spacing: 8) {
                    Image(systemName: listed ? "chevron.up" : "list.bullet")
                        .font(.system(size: 12, weight: .semibold)).accessibilityHidden(true)
                    Text(listed ? t("older.hide") : t("older.show", ["n": n]))
                }
            }
            .buttonStyle(QuietButton())
            .opacity(model.working ? 0.45 : 1)
        }
    }

    /// What comes in whichever answer is given.
    @ViewBuilder private func either(_ kinds: JSONValue) -> some View {
        let photos = kinds["photo"]["new"].int, videos = kinds["video"]["new"].int
        let label = Text(t("older.either")).font(.system(size: 13.5)).foregroundStyle(Theme.muted)
        let counts = HStack(spacing: 16) {
            if photos > 0 { KindCount(symbol: "photo", text: t("count.new_photos", ["n": photos])) }
            if videos > 0 { KindCount(symbol: "video", text: t("count.new_videos", ["n": videos])) }
        }
        Group {
            if photos + videos == 0 {
                Text(t("older.nothing_else")).font(.system(size: 13.5)).foregroundStyle(Theme.muted)
            } else {
                // On one line when the language is short enough, on two when it is not.
                ViewThatFits(in: .horizontal) {
                    HStack(spacing: 16) { label; counts }
                    VStack(alignment: .leading, spacing: 6) { label; counts }
                }
            }
        }
        .padding(.horizontal, 14).padding(.vertical, 11)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(Theme.panel, in: RoundedRectangle(cornerRadius: 12))
        .overlay(RoundedRectangle(cornerRadius: 12).stroke(Theme.border, lineWidth: 1))
    }
}

/// The days of the photos in question: how many are on the card, how many of those are
/// on the working drive, how many are not. A click on a day shows those files by name,
/// as the card calls them; every day starts closed.
struct DayTable: View {
    var rows: [JSONValue]
    var drive: String
    /// The days that show their files ("day camera").
    @Binding var open: Set<String>

    var body: some View {
        VStack(spacing: 0) {
            line(t("before.col.day"), t("before.col.camera"), t("before.col.card"),
                 t("before.col.there", ["drive": drive]), t("before.col.not_there"), head: true)
                .padding(.horizontal, 12).padding(.vertical, 7)
            Rectangle().fill(Theme.border).frame(height: 1)
            // The whole list when it fits, else as much as the window allows, scrolling.
            ViewThatFits(in: .vertical) {
                days
                ScrollView { days }
            }
        }
        .background(Theme.panel, in: RoundedRectangle(cornerRadius: 10))
        .overlay(RoundedRectangle(cornerRadius: 10).stroke(Theme.border, lineWidth: 1))
    }

    private var days: some View {
        VStack(spacing: 0) {
            ForEach(Array(rows.enumerated()), id: \.offset) { i, row in
                let key = row["day"].string + " " + row["camera"].string
                let shown = open.contains(key)
                VStack(alignment: .leading, spacing: 0) {
                    Button {
                        if shown { open.remove(key) } else { open.insert(key) }
                    } label: {
                        line(Words.day(row["day"].string), row["camera"].string,
                             number(row["on_card"].int), number(row["already"].int),
                             number(row["older"].int), head: false, shown: shown)
                            .padding(.horizontal, 12).padding(.vertical, 5)
                            .contentShape(Rectangle())
                    }
                    .buttonStyle(.plain)
                    .accessibilityHint(t("before.files.hint"))
                    if shown { files(row) }
                }
                .background(i % 2 == 1 ? Theme.panelRaised.opacity(0.35) : Color.clear)
            }
        }
    }

    /// The files of one day: the older ones, then those already on the working drive.
    private func files(_ row: JSONValue) -> some View {
        VStack(alignment: .leading, spacing: 8) {
            names(row["older_files"].array, label: t("before.col.not_there"),
                  symbol: "exclamationmark.triangle", tone: Theme.amber)
            if !row["already_files"].array.isEmpty {
                names(row["already_files"].array, label: t("before.col.there", ["drive": drive]),
                      symbol: "checkmark.circle", tone: Theme.green)
            }
        }
        .padding(.leading, 12 + 14).padding(.trailing, 12).padding(.top, 2).padding(.bottom, 10)
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    private func names(_ files: [JSONValue], label: String, symbol: String, tone: Color) -> some View {
        HStack(alignment: .firstTextBaseline, spacing: 8) {
            Image(systemName: symbol).font(.system(size: 11, weight: .semibold))
                .foregroundStyle(tone).frame(width: 14).accessibilityHidden(true)
            VStack(alignment: .leading, spacing: 3) {
                Text(label).font(.system(size: 11, weight: .semibold)).foregroundStyle(Theme.muted)
                Text(files.map { ($0.string as NSString).lastPathComponent }.joined(separator: "   "))
                    .font(.system(size: 12, design: .monospaced)).foregroundStyle(Theme.text)
                    .fixedSize(horizontal: false, vertical: true)
                    .textSelection(.enabled)
            }
        }
    }

    private func number(_ n: Int) -> String { n.formatted(.number.locale(L10n.shared.locale)) }

    /// Wide enough for the longest day as the chosen language writes it on one line:
    /// "27 de nov. de 2025" and "2025年11月27日" do not fit the 92 points of "27 Nov 2025".
    private var dayWidth: CGFloat {
        let font = NSFont.monospacedDigitSystemFont(ofSize: 12.5, weight: .regular)
        let widest = rows.map {
            (Words.day($0["day"].string) as NSString).size(withAttributes: [.font: font]).width
        }.max() ?? 0
        return max(92, ceil(widest) + 4)
    }

    private func line(_ day: String, _ camera: String, _ card: String, _ there: String,
                      _ notThere: String, head: Bool, shown: Bool = false) -> some View {
        HStack(alignment: .bottom, spacing: 8) {
            // Opens the day's file names; the heading keeps the room for it.
            Image(systemName: shown ? "chevron.down" : "chevron.right")
                .font(.system(size: 9, weight: .bold)).foregroundStyle(Theme.muted)
                .frame(width: 10).opacity(head ? 0 : 1).accessibilityHidden(true)
                .padding(.bottom, 2)
            Text(day).frame(width: dayWidth, alignment: .leading)
            Text(camera).frame(maxWidth: .infinity, alignment: .leading)
                .lineLimit(1).truncationMode(.tail)
            Text(card).frame(width: 62, alignment: .trailing)
            Text(there).frame(width: 82, alignment: .trailing)
            Text(notThere).frame(width: 82, alignment: .trailing)
                .foregroundStyle(head ? Theme.muted : Theme.amber)
                .fontWeight(head ? .semibold : .bold)
        }
        .font(.system(size: head ? 11 : 12.5, weight: head ? .semibold : .regular))
        .foregroundStyle(head ? Theme.muted : Theme.text)
        .multilineTextAlignment(.trailing)
        .monospacedDigit()
    }
}

struct RunningScreen: View {
    @ObservedObject var model: AppModel
    var still: Double? = nil
    var stillLoop: Double? = nil

    var body: some View {
        let p = model.progress
        let total = p["bytes_total"].double
        let phase = p["phase"].string
        let kinds = model.runKinds
        Page(title: t("running.title", ["drive": model.targetName])) {
            VStack(alignment: .leading, spacing: 0) {
                HStack(spacing: 8) {
                    CardGlyph(color: Theme.teal).frame(width: 12, height: 16)
                        .accessibilityHidden(true)
                    Text(t("running.subtitle"))
                        .font(.system(size: 15)).foregroundStyle(Theme.muted)
                }
                .frame(maxWidth: .infinity)
                .padding(.top, -12)
                Text(big(t("running.files", ["done": p["files_done"].int, "n": p["files_total"].int]),
                         size: 50, rest: 18))
                    .lineLimit(1).minimumScaleFactor(0.6)
                    .frame(maxWidth: .infinity)
                    .padding(.top, 14)
                if !kinds.isEmpty {
                    HStack(spacing: 16) {
                        ForEach(kinds, id: \.symbol) { kind in
                            HStack(spacing: 6) {
                                Image(systemName: kind.symbol).font(.system(size: 13))
                                    .foregroundStyle(Theme.teal).accessibilityHidden(true)
                                Text(kind.text).font(.system(size: 13.5)).foregroundStyle(Theme.muted)
                            }
                        }
                    }
                    .frame(maxWidth: .infinity)
                    .padding(.top, 2)
                }
                RavenBar(fraction: total > 0 ? p["bytes_done"].double / total : 0, time: still,
                         loop: stillLoop)
                    .id(model.transfer)         // a copy that follows another starts its own bar
                    .padding(.top, 12)
                HStack(alignment: .firstTextBaseline) {
                    Text(p["file"].string).font(.system(size: 12.5, design: .monospaced))
                        .foregroundStyle(Theme.muted).lineLimit(1).truncationMode(.middle)
                    Spacer(minLength: 12)
                    if total > 0 {
                        Text(t("progress.bytes", ["done": Words.bytes(p["bytes_done"].double),
                                                  "total": Words.bytes(total)]))
                            .font(.system(size: 13.5, weight: .medium)).lineLimit(1).layoutPriority(1)
                    }
                }
                .padding(.top, 10)
                StepTrack(steps: [("doc.on.doc", t("running.step.copy")),
                                  ("checkmark.shield", t("running.step.check")),
                                  ("tag", t("running.step.name"))],
                          current: ["copy", "check", "name"].firstIndex(of: phase) ?? -1)
                    .padding(.top, 30)
                Text(t("running.note")).font(.system(size: 13)).foregroundStyle(Theme.muted)
                    .multilineTextAlignment(.center)
                    .fixedSize(horizontal: false, vertical: true)
                    .frame(maxWidth: .infinity)
                    .padding(.top, 20)
            }
        } actions: {
            Button(t("common.cancel")) { model.cancel() }.buttonStyle(QuietButton())
        }
    }
}

struct DoneScreen: View {
    @ObservedObject var model: AppModel

    var body: some View {
        // With room for it, the card stands over the title with the raven on it; on a
        // screen with much to say, or when files failed, it is drawn small beside the title.
        if model.doneOutcome == .failed {
            page(card: nil)
        } else {
            ViewThatFits(in: .vertical) {
                page(card: 56)
                page(card: 46)
                page(card: 38)
                page(card: nil)
            }
        }
    }

    /// The screen, with the card `card` points high over the title, or beside it.
    private func page(card: CGFloat?) -> some View {
        // After an import that was followed by the copy of the card, the screen is about
        // the import, and says under it where the copy of the card is.
        let main = model.before.isNull ? model.result : model.before
        let copy = model.before.isNull ? [] : model.result["folders"].array
        // That copy, or the run on its own, may hold the import's files in the import's
        // folders (decision 49): said with photos and videos, like the import.
        let copyByImport = model.result["layout"].string == "import"
        // What failed in the whole sequence: the import, and the copy that followed it.
        let runs = [model.before, model.result].filter { !$0.isNull }
        let failed = runs.reduce(0) { $0 + $1["failed"].int }
        let folders = main["folders"].array
        let backup = main["kind"].string == "field_backup" && main["layout"].string != "import"
        let whole = said(photos: folders.reduce(0) { $0 + $1["photos"].int },
                         videos: folders.reduce(0) { $0 + $1["videos"].int },
                         files: folders.reduce(0) { $0 + $1["files"].int }, backup: backup)
        // The title says what was copied and where: "486 photos and 1 video are now on
        // GEKO 1-1", or "1,216 files copied to GEKO 1-1" after a field backup.
        let count = folders.reduce(0) { $0 + (backup ? $1["files"].int : $1["photos"].int + $1["videos"].int) }
        // Into a project: which one, under the title.
        let into = main["into"].string
        let outcome = model.doneOutcome
        return Page(title: folders.isEmpty ? t("done.title")
                : t(backup ? "done.title.backup" : "done.title.import",
                    ["what": whole, "n": count,
                     "drive": model.before.isNull ? model.targetName : model.driveName]),
             subtitle: into.isEmpty ? "" : t("done.into", ["folder": readable(into)]),
             mark: card.map { AnyView(DoneMark(outcome: outcome, height: $0)) },
             lead: card == nil ? AnyView(DoneMark(outcome: outcome, height: 34, beside: true)) : nil,
             result: true) {
            Fits {
                VStack(alignment: .leading, spacing: 12) {
                    if failed > 0 {
                        FailedFiles(model: model, failed: failed, runs: runs)
                    }
                    if !folders.isEmpty {
                        VStack(alignment: .leading, spacing: 7) {
                            Caption(symbol: "folder", text: t("common.open_finder"))
                                .padding(.bottom, 1)
                            ForEach(Array(folders.enumerated()), id: \.offset) { i, folder in
                                let photos = folder["photos"].int, videos = folder["videos"].int
                                FolderRow(symbol: backup ? "sdcard" : videos == 0 ? "photo"
                                              : photos == 0 ? "video" : "folder",
                                          path: folder["path"].string,
                                          count: said(photos: photos, videos: videos,
                                                      files: folder["files"].int, backup: backup),
                                          strong: i == 0) {
                                    model.open(folder)
                                }
                            }
                        }
                    }
                    if !copy.isEmpty {
                        VStack(alignment: .leading, spacing: 7) {
                            Caption(symbol: "externaldrive",
                                    text: t(copyByImport ? "cardcopy.done.import" : "cardcopy.done",
                                            ["drive": model.backupName]))
                                .padding(.bottom, 1)
                            ForEach(Array(copy.enumerated()), id: \.offset) { _, folder in
                                FolderRow(symbol: copyByImport ? "folder" : "sdcard", path: folder["path"].string,
                                          count: said(photos: folder["photos"].int, videos: folder["videos"].int,
                                                      files: folder["files"].int, backup: !copyByImport)) {
                                    model.open(folder)
                                }
                            }
                        }
                    }
                    // With much to say above it, the drives are drawn small.
                    SafePanel(model: model,
                              compact: folders.count + copy.count > 2 || failed > 0 || offersCopy
                                  || model.offersCompare)
                    if offersCopy { CardCopy(model: model, brief: model.offersCompare) }
                }
                .padding(1)
            }
        } actions: {
            CardFoot(model: model)
        }
        .disabled(model.working)
    }

    /// What a folder holds, in words: its photos and its videos, or its files for a
    /// card backup, which takes every file of the card.
    private func said(photos: Int, videos: Int, files: Int, backup: Bool) -> String {
        var parts: [String] = []
        if !backup {
            if photos > 0 { parts.append(t("count.photos", ["n": photos])) }
            if videos > 0 { parts.append(t("count.videos", ["n": videos])) }
        }
        return parts.isEmpty ? t("count.files", ["n": files]) : listed(parts)
    }

    /// After a run onto the working drive, when a backup drive is chosen: the engine
    /// says whether the copy of the card is wanted. "Never" is about imports; after a
    /// field backup the second copy is always offered.
    private var offersCopy: Bool {
        let copy = model.result["card_copy"]
        guard model.before.isNull, !copy.isNull, !model.backupDrive.isNull,
              model.lacksCardCopy else { return false }
        return copy["wanted"].string != "never" || model.result["kind"].string == "field_backup"
    }
}

/// "1 file could not be copied": the box that says it, with why they are safe still, and
/// a press opens it on the files by name, where each is on the card and why it failed, as
/// the engine recorded it. A reason the engine did not give is not made up.
struct FailedFiles: View {
    @ObservedObject var model: AppModel
    var failed: Int
    /// The import, and the copy of the card that followed it.
    var runs: [JSONValue]

    var body: some View {
        // Each file with the drive its run wrote to, for the reason that names it.
        let files = runs.flatMap { run in
            run["failures"].array.map { (file: $0, drive: run["to"].string == "backup"
                                            ? model.backupName : model.driveName) }
        }
        let open = model.failuresOpen && !files.isEmpty
        VStack(alignment: .leading, spacing: 10) {
            HStack(alignment: .top, spacing: 12) {
                Image(systemName: "exclamationmark.triangle.fill").font(.system(size: 22, weight: .semibold))
                    .foregroundStyle(Theme.amber).frame(width: 28).padding(.top, 1)
                    .accessibilityHidden(true)
                VStack(alignment: .leading, spacing: 4) {
                    Text(t("done.failed.title", ["n": failed])).font(.system(size: 17, weight: .bold))
                        .foregroundStyle(Theme.amber)
                        .fixedSize(horizontal: false, vertical: true)
                    Text(t("done.failed", ["n": failed])).font(.system(size: 13))
                        .foregroundStyle(Theme.text.opacity(0.9))
                        .fixedSize(horizontal: false, vertical: true)
                }
                Spacer(minLength: 8)
                if !files.isEmpty {
                    Button {
                        withAnimation(.easeOut(duration: 0.18)) { model.failuresOpen.toggle() }
                    } label: {
                        HStack(spacing: 5) {
                            Text(open ? t("done.failed.hide") : t("done.failed.show"))
                            Image(systemName: "chevron.right").font(.system(size: 11, weight: .bold))
                                .rotationEffect(.degrees(open ? 90 : 0))
                                .accessibilityHidden(true)
                        }
                        .font(.system(size: 12.5, weight: .semibold)).foregroundStyle(Theme.amber)
                        .lineLimit(1).fixedSize()
                        .contentShape(Rectangle())
                    }
                    .buttonStyle(.plain)
                    .padding(.top, 3)
                    .accessibilityValue(open ? t("done.failed.hide") : t("done.failed.show"))
                }
            }
            if open {
                // A list that scrolls past a few files, so the screen keeps its buttons.
                ScrollView {
                    VStack(alignment: .leading, spacing: 9) {
                        ForEach(Array(files.enumerated()), id: \.offset) { _, item in
                            FailedFile(file: item.file, drive: item.drive)
                        }
                        let listed = files.count
                        if failed > listed {
                            Text(t("done.failed.more", ["n": failed - listed]))
                                .font(.system(size: 12)).foregroundStyle(Theme.muted)
                        }
                    }
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .padding(.vertical, 2)
                }
                .frame(maxHeight: min(CGFloat(files.count) * 52, 156))
                .scrollBounceBehavior(.basedOnSize)
                .padding(.leading, 40)
            }
        }
        .padding(.horizontal, 14).padding(.vertical, 12)
        .background(Theme.amber.opacity(0.13), in: RoundedRectangle(cornerRadius: 12))
        .overlay(RoundedRectangle(cornerRadius: 12).stroke(Theme.amber.opacity(0.55), lineWidth: 1))
    }
}

/// One file that could not be copied: its name, where it is on the card, and why.
struct FailedFile: View {
    var file: JSONValue
    var drive: String

    /// Why, in the window's language, from the engine's word for it (`FileFailure`). The
    /// engine's own sentence shows only in the tooltip, as technical details.
    private var reason: String {
        let key = FileFailure.key(code: file["code"].string, reason: file["reason"].string)
        return key.isEmpty ? "" : t(key, ["drive": drive])
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 2) {
            Text(file["file"].string).font(.system(size: 13, weight: .semibold))
                .foregroundStyle(Theme.text).lineLimit(1).truncationMode(.middle)
            Text(file["path"].string).font(.system(size: 11.5, design: .monospaced))
                .foregroundStyle(Theme.muted).lineLimit(1).truncationMode(.middle)
            if !reason.isEmpty {
                Text(reason).font(.system(size: 12)).foregroundStyle(Theme.text.opacity(0.85))
                    .fixedSize(horizontal: false, vertical: true)
            }
        }
        .accessibilityElement(children: .combine)
        // The engine's own words, with the system's error, for whoever wants the detail:
        // technical details, said as such.
        .help(file["reason"].string.isEmpty ? "" : t("failure.ui.details") + "\n" + file["reason"].string)
    }
}

/// "Copy the card to the backup drive?": the whole card as it is, as a second copy.
/// When the drive is away it says so, and looks for it until it is plugged in.
struct CardCopy: View {
    @ObservedObject var model: AppModel
    /// On a screen with much to say above it, the question and its button only. A drive
    /// that is away is still asked for.
    var brief = false

    var body: some View {
        let drive = model.backupName
        let here = model.backupDrive["connected"].bool
        // The card as it is, or the files of the import in the same folders (decision 49).
        let byImport = model.copiesImport
        // The backup drive too small for the copy, as counted when the card was read.
        let short = here && model.screen == .done
            ? model.room["drives"].array.first { $0["role"].string == "backup" && $0["connected"].bool }
                .map { model.shortWays($0, importing: false) } ?? []
            : []
        Panel(padding: 12) {
            HStack(alignment: .center, spacing: 12) {
                VStack(alignment: .leading, spacing: 4) {
                    Text(t(byImport ? "cardcopy.title.import" : "cardcopy.title", ["drive": drive]))
                        .font(.system(size: 15, weight: .semibold))
                        .fixedSize(horizontal: false, vertical: true)
                    if !brief || !here {
                        Text(!here ? t(byImport ? "cardcopy.away.import" : "cardcopy.away", ["drive": drive])
                             : byImport ? t("cardcopy.detail.import", ["working": model.driveName])
                             : t("cardcopy.detail"))
                            .font(.system(size: 13)).foregroundStyle(here ? Theme.muted : Theme.amber)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                    ForEach(short, id: \.self) { line in
                        SignLine(symbol: "exclamationmark.triangle", text: line, tone: Theme.amber)
                    }
                }
                Spacer(minLength: 0)
                // The one thing left to do for a safe card: the screen's main button.
                ActionButton(model: model, title: t(byImport ? "cardcopy.button.import" : "cardcopy.button"),
                             tag: "card_copy", symbol: "sdcard") {
                    model.copyCard()
                }
                .disabled(!here)
                .opacity(here ? 1 : 0.45)
            }
        }
        // The drive can be plugged in now: look for it until it is there.
        .task(id: here) {
            while !here && !Task.isCancelled {
                try? await Task.sleep(nanoseconds: 2_500_000_000)
                await model.refreshDrives()
            }
        }
    }
}

/// While the files the working drive already held are read in full and compared with
/// the card. Nothing is copied: the screen says so, and how far the reading is.
struct ComparingScreen: View {
    @ObservedObject var model: AppModel
    var still: Double? = nil
    var stillLoop: Double? = nil

    var body: some View {
        let p = model.progress
        // Before the engine's first word, the count it gave for the card.
        let total = p["total"].int > 0 ? p["total"].int : model.quickLook
        let done = p["done"].int
        Page(title: t("compare.title")) {
            VStack(alignment: .leading, spacing: 0) {
                HStack(spacing: 8) {
                    CardGlyph(color: Theme.teal).frame(width: 12, height: 16)
                        .accessibilityHidden(true)
                    Text(t("running.subtitle"))
                        .font(.system(size: 15)).foregroundStyle(Theme.muted)
                }
                .frame(maxWidth: .infinity)
                .padding(.top, -12)
                Text(big(t("running.files", ["done": done, "n": total]), size: 50, rest: 18))
                    .lineLimit(1).minimumScaleFactor(0.6)
                    .frame(maxWidth: .infinity)
                    .padding(.top, 14)
                RavenBar(fraction: total > 0 ? Double(done) / Double(total) : 0, time: still,
                         loop: stillLoop)
                    .id(model.transfer)
                    .padding(.top, 12)
                Text(p["file"].string).font(.system(size: 12.5, design: .monospaced))
                    .foregroundStyle(Theme.muted).lineLimit(1).truncationMode(.middle)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .padding(.top, 10)
                Text(t("compare.note", ["drive": model.driveName])).font(.system(size: 13))
                    .foregroundStyle(Theme.muted)
                    .multilineTextAlignment(.center)
                    .fixedSize(horizontal: false, vertical: true)
                    .frame(maxWidth: .infinity)
                    .padding(.top, 30)
            }
        } actions: {
            Button(t("common.cancel")) { model.cancel() }.buttonStyle(QuietButton())
        }
    }
}

struct StoppedScreen: View {
    @ObservedObject var model: AppModel

    var body: some View {
        let r = model.result
        Page(title: r["state"].string == "cancelled" ? t("stopped.title.cancelled") : t("stopped.title.cut"),
             subtitle: Sentences.stop(r, drive: model.targetName),
             mark: gone(r["reason_code"].string)) {
            VStack(alignment: .leading, spacing: 9) {
                Fact(text: t("stopped.fact.done", ["done": r["done"].int, "n": r["files"].int]),
                     tone: Theme.green)
                Fact(text: t("stopped.fact.left", ["n": r["left"].int]))
            }
            .frame(maxWidth: .infinity)
        } actions: {
            // The one that goes on is at the right.
            ActionButton(model: model, title: t("common.later"), tag: "again", quiet: true) {
                model.startOver()
            }
            if Failures.opensPrivacy(code: r["reason_code"].string) {
                ActionButton(model: model, title: t("common.open_privacy"), tag: "privacy", quiet: true) {
                    Privacy.open()
                }
            }
            ActionButton(model: model, title: t("common.continue"), tag: "resume") {
                model.resume(r["id"].int)
            }
        }
    }
}

extension StoppedScreen {
    /// A drive or the card went away in the middle: its drawing, struck through.
    fileprivate func gone(_ code: String) -> AnyView? {
        let card = code == "source_gone"
        guard card || code == "destination_gone" else { return nil }
        return AnyView(IconTile(size: 64) {
            if card {
                CardGlyph(color: Theme.amber).frame(width: 26, height: 35)
                    .overlay(Slash(color: Theme.amber, gap: Theme.panelRaised).padding(-4))
            } else {
                DriveGlyph(color: Theme.amber, dashed: true).frame(width: 40, height: 26)
                    .overlay(Slash(color: Theme.amber, gap: Theme.panelRaised))
            }
        })
    }
}

struct FailureScreen: View {
    @ObservedObject var model: AppModel

    var body: some View {
        // A drive of the settings that is not connected: which one, and the two ways on (plug
        // it in, or choose another in Settings), in the chosen language.
        if let away = model.driveAway {
            let backup = away.role == "backup"
            Page(title: backup ? t("failure.away.backup.title") : t("failure.away.working.title"),
                 subtitle: backup ? t("failure.away.backup", ["drive": away.name])
                                  : t("failure.away.working", ["drive": away.name])) {
                CardUnchanged(model: model)
            } actions: {
                HStack(spacing: 12) {
                    ActionButton(model: model, title: t("common.settings"), tag: "settings", quiet: true) {
                        model.openSettings()
                    }
                    ActionButton(model: model, title: t("common.try_again"), tag: "again") { model.startOver() }
                }
            }
        } else {
            // Any other failure, in the chosen language from its code; the engine's own
            // sentence and the code fold away under "Technical details".
            Page(title: model.failureTitle, subtitle: model.failureSentence) {
                VStack(spacing: 14) {
                    CardUnchanged(model: model)
                    TechnicalDetails(code: model.failureCode, message: model.message,
                                     extra: Failures.extra(code: model.failureCode, details: model.failureDetails),
                                     open: $model.technicalDetailsOpen) {
                        // The title says it for a history that does not open: it goes along.
                        let said = model.failureCode == "history"
                            ? model.failureTitle + "\n" + model.failureSentence : model.failureSentence
                        Report.open(failure: (said, model.failureCode, model.message,
                                              model.failureDetails))
                    }
                }
                .frame(maxWidth: .infinity)
            } actions: {
                HStack(spacing: 12) {
                    if Failures.offersSettings(code: model.failureCode) {
                        ActionButton(model: model, title: t("common.settings"), tag: "settings", quiet: true) {
                            model.openSettings()
                        }
                    }
                    // macOS refused a folder (decision 59): where to allow it, one click away.
                    if Failures.opensPrivacy(code: model.failureCode) {
                        ActionButton(model: model, title: t("common.open_privacy"), tag: "privacy", quiet: true) {
                            Privacy.open()
                        }
                    }
                    if Failures.startsNewHistory(code: model.failureCode, details: model.failureDetails) {
                        ActionButton(model: model, title: t("failure.history.new"), tag: "new_history", quiet: true) {
                            model.startNewHistory()
                        }
                    }
                    ActionButton(model: model, title: t("common.try_again"), tag: "again") { model.startOver() }
                }
            }
        }
    }
}

/// "Nothing on the card was changed": Muninn opens a card for reading only, so it is true
/// of any card. It is said only when a card was being read, where it means something.
private struct CardUnchanged: View {
    @ObservedObject var model: AppModel

    var body: some View {
        if !model.scan.isNull {
            Fact(text: t("failure.fact")).frame(maxWidth: .infinity)
        }
    }
}
