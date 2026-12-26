import AppKit
import SwiftUI

/// The drives, the folders and the names Muninn uses. Nothing is decided here: each
/// change is sent to the engine, which answers with what is wrong and with where a
/// sample photo and clip would go. What has to be filled in is marked in amber.
///
/// A first setup is two screens, the drives and then the files and folders. Later, the
/// gear opens everything on one screen.
struct SettingsScreen: View {
    @ObservedObject var model: AppModel

    /// 1 and 2 are the two screens of a first setup. 0 is the whole of the settings.
    private var step: Int { model.firstSetup ? model.setupStep : 0 }

    private var title: String {
        switch step {
        case 1: return t("setup.drives.title")
        case 2: return t("setup.structure.title")
        default: return t("settings.title")
        }
    }

    private var subtitle: String {
        switch step {
        case 1: return t("setup.drives.subtitle")
        case 2: return ""
        default: return t("settings.subtitle")
        }
    }

    var body: some View {
        Page(title: title, subtitle: subtitle) {
            Fits {
                VStack(alignment: .leading, spacing: 20) {
                    switch step {
                    case 1:
                        Section { drives }
                    case 2:
                        Section { structure }
                    default:
                        Section(title: t("settings.section.drives")) { drives }
                        Section(title: t("settings.section.tree")) { structure }
                        more
                    }
                }
                .padding(.trailing, 12).padding(.bottom, 6)
            }
            .id(step)       // the second screen starts at its top
        } actions: {
            ActionButton(model: model, title: t("common.back"), tag: "config", quiet: true) {
                model.closeSettings()
            }
            // A long form keeps its two buttons at its two edges; the short first step
            // keeps them together, like the questions.
            if step != 1 { Spacer() }
            if step == 1 {
                ActionButton(model: model, title: t("common.continue"), tag: "next") {
                    model.setupStep = 2
                }
                .disabled(!model.drivesChosen)
                .opacity(model.drivesChosen ? 1 : 0.45)
                .keyboardShortcut(.defaultAction)
            } else {
                if !model.settingsError.isEmpty {
                    Text(model.settingsError).font(.system(size: 12)).foregroundStyle(Theme.amber)
                        .lineLimit(2).multilineTextAlignment(.trailing)
                } else if !model.canSave {
                    Text(t("settings.fix")).font(.system(size: 12)).foregroundStyle(Theme.amber)
                }
                ActionButton(model: model, title: step == 2 ? t("common.continue") : t("common.save"),
                             tag: "save") { model.saveSettings() }
                    .disabled(!model.canSave)
                    .opacity(model.canSave ? 1 : 0.45)
            }
        }
        .disabled(model.working)
        .onChange(of: model.draft) { model.draftChanged() }
    }

    // ---- sections ----------------------------------------------------------------------

    @ViewBuilder private var drives: some View {
        DriveRow(model: model, label: t("settings.working"), help: t("settings.working.help"),
                 role: "working", field: "working_drive", choice: $model.draft.working,
                 canBeNone: false)
        DriveRow(model: model, label: t("settings.backup"), help: t("settings.backup.help"),
                 role: "backup", field: "backup_drive", choice: $model.draft.backup,
                 canBeNone: true)
        // What the backup drive is for: asked only once one is chosen. What it gets (the
        // card as it is, or each import in the same folders, decision 49), then when.
        if !model.draft.backup.isEmpty {
            let byImport = model.draft.backupLayout == "import"
            let working = model.draft.working.label
            VStack(alignment: .leading, spacing: 5) {
                HStack(spacing: 10) {
                    Text(t("settings.backup_layout")).font(.system(size: 13)).foregroundStyle(Theme.muted)
                        .frame(width: 168, alignment: .leading)
                    PickMenu(label: Self.gets(model.draft.backupLayout)) {
                        ForEach(["card", "import"], id: \.self) { choice in
                            Button(Self.gets(choice)) { model.draft.backupLayout = choice }
                        }
                    }
                    Spacer(minLength: 0)
                }
                HStack(spacing: 10) {
                    Text(t(byImport ? "settings.backup_card.import" : "settings.backup_card"))
                        .font(.system(size: 13)).foregroundStyle(Theme.muted)
                        .frame(width: 168, alignment: .leading)
                    PickMenu(label: Self.wanted(model.draft.backupCard)) {
                        ForEach(["ask", "always", "never"], id: \.self) { choice in
                            Button(Self.wanted(choice)) { model.draft.backupCard = choice }
                        }
                    }
                    Spacer(minLength: 0)
                }
                Text(byImport ? t("settings.backup_layout.help", ["working": working])
                              : t("settings.backup_card.help", ["folder": model.draft.cardBackups]))
                    .font(.system(size: 12)).foregroundStyle(Theme.muted)
                    .fixedSize(horizontal: false, vertical: true)
                    .padding(.leading, 178)
            }
        }
        // When Muninn says "Safe to format": said where the two drives are chosen.
        HStack(alignment: .top, spacing: 8) {
            Image(systemName: "checkmark.shield").font(.system(size: 13, weight: .semibold))
                .foregroundStyle(Theme.teal).padding(.top, 1).accessibilityHidden(true)
            Text(t(model.draft.backup.isEmpty ? "settings.safe.note.unset" : "settings.safe.note"))
                .font(.system(size: 12)).foregroundStyle(Theme.muted)
                .fixedSize(horizontal: false, vertical: true)
        }
        .padding(.top, 2)
    }

    private static func gets(_ choice: String) -> String {
        choice == "import" ? t("settings.backup_layout.import") : t("settings.backup_layout.card")
    }

    private static func wanted(_ choice: String) -> String {
        switch choice {
        case "always": return t("settings.backup_card.always")
        case "never": return t("settings.backup_card.never")
        default: return t("settings.backup_card.ask")
        }
    }

    /// Three parts: how files are named, then the folders, drawn as the drive will look
    /// after an import, then what a clean import takes. The words that can go between
    /// braces are explained inside the first two.
    @ViewBuilder private var structure: some View {
        let layout = model.shown["layout"]
        // "This is Pierre T. Lambert's setup" is true of the first setup only: afterwards
        // the settings are the person's own.
        if layout.isNull || step == 2 {
            Text(layout.isNull ? t("settings.example.none") : t("settings.tree.intro"))
                .font(.system(size: 12.5))
                .foregroundStyle(layout.isNull ? Theme.amber : Theme.muted)
                .fixedSize(horizontal: false, vertical: true)
        }
        VStack(alignment: .leading, spacing: 8) {
            Fold(title: t("settings.names.title"), open: opens("names"))
            if isOpen("names") { FileNames(model: model) }
        }
        VStack(alignment: .leading, spacing: 8) {
            Fold(title: t("settings.folders.title"), open: opens("folders"))
            if isOpen("folders") { FolderTree(model: model) }
        }
        VStack(alignment: .leading, spacing: 8) {
            Fold(title: t("settings.takes.title"), open: opens("takes"))
            if isOpen("takes") { CleanImportTakes(model: model) }
        }
    }

    /// A part is open unless it was folded. One that holds something to correct is
    /// always open: what is marked in amber must be seen.
    private func isOpen(_ part: String) -> Bool {
        let wrong = model.shown["issues"].array.contains {
            let field = $0["field"].string
            switch part {
            case "names": return field.hasPrefix("names.") && field != "names.keep_clip_xml"
            case "takes": return field.hasPrefix("picks.") || field == oldPhotosField
                || field == "names.keep_clip_xml"
            default: return field.hasPrefix("folders.") || field.hasPrefix("video_cameras")
                || field == projectPhotosField
            }
        }
        return wrong || !model.folded.contains(part)
    }

    private func opens(_ part: String) -> Binding<Bool> {
        Binding(get: { isOpen(part) },
                set: { if $0 { model.folded.remove(part) } else { model.folded.insert(part) } })
    }

    private var more: some View {
        Section(title: t("settings.section.more")) {
            // Applied at once, like the language: it is this Mac's, not the engine's.
            VStack(alignment: .leading, spacing: 5) {
                Switch(on: Binding(get: { model.opensOnCard }, set: { model.setOpensOnCard($0) }),
                       label: t("settings.card_opens"))
                Text(t("settings.card_opens.help")).font(.system(size: 12)).foregroundStyle(Theme.muted)
                    .fixedSize(horizontal: false, vertical: true)
                    .padding(.leading, 40)
                if model.opensOnCardWaits {
                    HStack(alignment: .firstTextBaseline, spacing: 12) {
                        SignLine(symbol: "exclamationmark.triangle", text: t("settings.card_opens.waits"),
                                 tone: Theme.amber)
                        LinkButton(title: t("settings.card_opens.system_settings")) { model.openLoginItems() }
                    }
                    .padding(.leading, 40)
                }
                if !model.opensOnCardProblem.isEmpty {
                    SignLine(symbol: "exclamationmark.triangle",
                             text: model.opensOnCardProblem,
                             tone: Theme.amber)
                        .padding(.leading, 40)
                }
            }
            .padding(.bottom, 4)
            Switch(on: Binding(get: { model.croaks }, set: { model.setCroaks($0) }), label: t("settings.croak"))
                .padding(.bottom, 4)
            UpdatesSwitch()
            HStack(spacing: 10) {
                Text(t("language.label")).font(.system(size: 13)).foregroundStyle(Theme.muted)
                    .frame(width: 168, alignment: .leading)
                LanguageMenu()
                Spacer(minLength: 0)
            }
            LinkButton(title: t("settings.link.welcome")) { model.tourSetup() }
            if !model.dataDir.isEmpty {
                // Where Muninn keeps its own files, hidden in the Finder's Library (decision 60).
                VStack(alignment: .leading, spacing: 7) {
                    Text(t("settings.kept_in", ["path": model.dataDir + "/settings.json"]))
                        .font(.system(size: 11)).foregroundStyle(Theme.muted.opacity(0.8))
                        .textSelection(.enabled)
                        .fixedSize(horizontal: false, vertical: true)
                    Button { model.showDataFolder() } label: {
                        HStack(spacing: 6) {
                            Image(systemName: "folder").font(.system(size: 11.5, weight: .semibold))
                                .accessibilityHidden(true)
                            Text(t("settings.data.show"))
                        }
                    }
                    .buttonStyle(SmallButton())
                    .help(model.dataDir)
                }
            }
        }
    }
}

/// "Check for updates automatically" (decision 47), applied at once: Sparkle keeps it in
/// this app's defaults. Shown only in an app that can update itself.
private struct UpdatesSwitch: View {
    @ObservedObject private var updates = Updates.shared

    var body: some View {
        if updates.available {
            VStack(alignment: .leading, spacing: 5) {
                HStack(spacing: 14) {
                    Switch(on: Binding(get: { updates.automatic }, set: { updates.setAutomatic($0) }),
                           label: t("settings.updates"))
                    LinkButton(title: t("settings.updates.check_now")) { updates.checkNow() }
                        .disabled(!updates.canCheck)
                }
                Text(t("settings.updates.help", ["version": updates.version]))
                    .font(.system(size: 12)).foregroundStyle(Theme.muted)
                    .fixedSize(horizontal: false, vertical: true)
                    .padding(.leading, 40)
            }
            .padding(.bottom, 4)
        }
    }
}

private struct Section<Content: View>: View {
    var title = ""
    @ViewBuilder var content: Content

    var body: some View {
        VStack(alignment: .leading, spacing: 9) {
            if !title.isEmpty {
                Text(title.uppercased(with: L10n.shared.locale))
                    .font(.system(size: 11, weight: .bold)).kerning(0.8)
                    .foregroundStyle(Theme.teal)
            }
            content
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }
}

/// The heading of a part of the settings. A press folds the part away, or opens it.
private struct Fold: View {
    var title: String
    @Binding var open: Bool

    var body: some View {
        Button { open.toggle() } label: {
            HStack(spacing: 9) {
                Image(systemName: open ? "chevron.down" : "chevron.right")
                    .font(.system(size: 11, weight: .bold)).foregroundStyle(Theme.amber)
                    .frame(width: 14).accessibilityHidden(true)
                Text(title).font(.system(size: 14, weight: .bold)).foregroundStyle(Theme.text)
                Spacer(minLength: 0)
            }
            .padding(.horizontal, 12).padding(.vertical, 9)
            .background(Theme.panel, in: RoundedRectangle(cornerRadius: 9))
            .overlay(RoundedRectangle(cornerRadius: 9).stroke(Theme.border, lineWidth: 1))
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .help(open ? t("settings.fold.close") : t("settings.fold.open"))
        .accessibilityValue(open ? t("settings.fold.close") : t("settings.fold.open"))
    }
}

private struct LinkButton: View {
    var title: String
    var action: () -> Void

    var body: some View {
        Button(action: action) {
            Text(title).font(.system(size: 13, weight: .semibold)).foregroundStyle(Theme.amber)
                .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
    }
}

/// The words that can go between braces in a name, and what each one becomes.
private struct Legend: View {
    var lines: [(String, String)]

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            ForEach(Array(lines.enumerated()), id: \.offset) { _, entry in
                line(entry.0, entry.1)
            }
        }
        .font(.system(size: 11.5))
        .padding(.horizontal, 12).padding(.vertical, 9)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(Theme.panelRaised.opacity(0.45), in: RoundedRectangle(cornerRadius: 10))
    }

    private func line(_ words: String, _ meaning: String) -> some View {
        HStack(alignment: .firstTextBaseline, spacing: 10) {
            Text(words).font(.system(size: 11.5, weight: .medium, design: .monospaced))
                .foregroundStyle(Theme.amber)
                .frame(width: 232, alignment: .leading)
            Text(meaning).foregroundStyle(Theme.muted)
                .fixedSize(horizontal: false, vertical: true)
        }
    }
}

/// Words of your own for project folders: a name between braces, such as {client}, and
/// an example shown in its empty box when "New project folder" asks for it. None is
/// given: each is one a person adds.
private struct OwnWords: View {
    @ObservedObject var model: AppModel
    /// How many words there can be: "New project folder" still shows whole.
    static let most = 6

    var body: some View {
        VStack(alignment: .leading, spacing: 7) {
            ForEach(Array(model.draft.projectWords.indices), id: \.self) { i in
                line(i)
            }
            HStack(alignment: .top, spacing: 10) {
                if model.draft.projectWords.count < Self.most {
                    Button(t("settings.words.add")) { model.draft.projectWords.append(ProjectWord()) }
                        .buttonStyle(SmallButton())
                        .fixedSize()
                }
                Text(t("settings.words.hint")).font(.system(size: 11.5)).foregroundStyle(Theme.muted)
                    .fixedSize(horizontal: false, vertical: true)
                    .padding(.top, 5)
            }
        }
        .padding(.horizontal, 12).padding(.vertical, 9)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(Theme.panelRaised.opacity(0.45), in: RoundedRectangle(cornerRadius: 10))
    }

    private func line(_ i: Int) -> some View {
        let model = self.model
        let issue = model.issue("folders.project_words.\(i)")
        func text(_ key: WritableKeyPath<ProjectWord, String>) -> Binding<String> {
            Binding(get: { i < model.draft.projectWords.count ? model.draft.projectWords[i][keyPath: key] : "" },
                    set: { if i < model.draft.projectWords.count { model.draft.projectWords[i][keyPath: key] = $0 } })
        }
        return VStack(alignment: .leading, spacing: 3) {
            HStack(spacing: 4) {
                Text("{").foregroundStyle(Theme.amber)
                box(text(\.name), t("settings.words.name"), width: 150, marked: !issue.isNull)
                Text("}").foregroundStyle(Theme.amber)
                box(text(\.example), t("settings.words.example"), width: 170, marked: false)
                    .padding(.leading, 8)
                Button {
                    if i < model.draft.projectWords.count { model.draft.projectWords.remove(at: i) }
                } label: {
                    Image(systemName: "xmark").font(.system(size: 9.5, weight: .semibold))
                        .foregroundStyle(Theme.muted)
                        .frame(width: 22, height: 27).contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .help(t("settings.words.remove"))
                .accessibilityLabel(t("settings.words.remove"))
            }
            .font(.system(size: 13, weight: .medium, design: .monospaced))
            if !issue.isNull {
                Text(Sentences.issue(issue)).font(.system(size: 11.5)).foregroundStyle(Theme.amber)
                    .fixedSize(horizontal: false, vertical: true)
            }
        }
    }

    private func box(_ text: Binding<String>, _ prompt: String, width: Double, marked: Bool) -> some View {
        TextField("", text: text, prompt: Text(prompt).foregroundStyle(Theme.borderStrong))
            .textFieldStyle(.plain)
            .font(.system(size: 12.5, design: .monospaced))
            .padding(.horizontal, 8).padding(.vertical, 5)
            .frame(width: width)
            .background(Theme.background, in: RoundedRectangle(cornerRadius: 7))
            .overlay(RoundedRectangle(cornerRadius: 7)
                .stroke(marked ? Theme.amber : Theme.border, lineWidth: marked ? 1.5 : 1))
            .accessibilityLabel(prompt)
    }
}

/// The settings field of what is done with older photos. Written in two pieces so that
/// `check_strings.py` does not take it for a sentence of the "import" family.
private let oldPhotosField = "import" + ".old_photos"
/// Where the photos of an import sent into a project go: shown in 2. Folder structure.
private let projectPhotosField = "import" + ".project_photos"

/// On or off, drawn like the rest of the window.
struct Switch: View {
    @Binding var on: Bool
    var label: String

    var body: some View {
        Button { on.toggle() } label: {
            HStack(spacing: 8) {
                Capsule().fill(on ? Theme.amber : Theme.background)
                    .overlay(Capsule().stroke(on ? Theme.amber : Theme.borderStrong, lineWidth: 1))
                    .frame(width: 32, height: 18)
                    .overlay(alignment: on ? .trailing : .leading) {
                        Circle().fill(on ? Theme.amberInk : Theme.muted)
                            .frame(width: 12, height: 12).padding(.horizontal, 3)
                    }
                Text(label).font(.system(size: 12.5)).foregroundStyle(on ? Theme.text : Theme.muted)
                    .fixedSize(horizontal: false, vertical: true)
            }
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .accessibilityLabel(label)
        .accessibilityValue(t(on ? "settings.switch.on" : "settings.switch.off"))
        .accessibilityAddTraits(.isButton)
    }

}

/// A menu that looks like the rest of the window.
struct PickMenu<Items: View>: View {
    var label: String
    var marked = false
    /// Smaller, for a menu inside the tree.
    var small = false
    @ViewBuilder var items: Items

    var body: some View {
        Menu { items } label: {
            HStack(spacing: 6) {
                Text(label).font(.system(size: small ? 11.5 : 13, weight: .medium)).lineLimit(1)
                    .truncationMode(.middle)
                Image(systemName: "chevron.up.chevron.down")
                    .font(.system(size: small ? 8 : 9, weight: .semibold))
            }
            .foregroundStyle(Theme.text)
            .padding(.horizontal, small ? 8 : 11).padding(.vertical, small ? 4 : 7)
            .background(small ? Theme.background : Theme.panel, in: RoundedRectangle(cornerRadius: 8))
            .overlay(RoundedRectangle(cornerRadius: 8)
                .stroke(marked ? Theme.amber : Theme.border, lineWidth: marked ? 1.5 : 1))
            .contentShape(Rectangle())
        }
        .menuStyle(.button)
        .buttonStyle(.plain)
        .menuIndicator(.hidden)
        .fixedSize()
    }
}

/// One drive of the setup: a connected drive, or a folder that plays the part of one.
private struct DriveRow: View {
    @ObservedObject var model: AppModel
    var label: String
    var help: String
    var role: String
    var field: String
    @Binding var choice: DriveChoice
    var canBeNone: Bool

    /// What the engine says about this drive of the draft.
    private var status: JSONValue {
        model.shown["drives"].array.first { $0["role"].string == role } ?? .null
    }

    private var missing: Bool { !model.issue(field).isNull }
    /// macOS will not let Muninn open it (decision 59): said as such, never as away.
    private var refused: Bool { !choice.isEmpty && status["problem_code"].string == "not_permitted" }
    private var away: Bool { !choice.isEmpty && !status.isNull && !status["connected"].bool && !refused }

    var body: some View {
        VStack(alignment: .leading, spacing: 5) {
            HStack(spacing: 10) {
                Text(label).font(.system(size: 13)).foregroundStyle(Theme.muted)
                    .frame(width: 168, alignment: .leading)
                PickMenu(label: choice.isEmpty ? t(canBeNone ? "settings.drive.none" : "settings.drive.choose")
                         : choice.label, marked: missing || away || refused) {
                    ForEach(Array(model.volumes.enumerated()), id: \.offset) { _, volume in
                        Button(volume["name"].string) {
                            var picked = DriveChoice()
                            picked.name = volume["name"].string
                            picked.uuid = volume["uuid"].string
                            choice = picked
                        }
                    }
                    Divider()
                    Button(t("settings.drive.folder")) { chooseFolder() }
                    if canBeNone {
                        Button(t("settings.drive.none")) { choice = DriveChoice() }
                    }
                }
                if !choice.isEmpty && !status.isNull {
                    Circle().fill(status["connected"].bool ? Theme.green : Color.clear)
                        .overlay(Circle().stroke(status["connected"].bool ? Theme.green : Theme.amber,
                                                 lineWidth: 1.5))
                        .frame(width: 8, height: 8)
                }
                Spacer(minLength: 0)
            }
            Text(note).font(.system(size: 12))
                .foregroundStyle(missing || away || refused ? Theme.amber : Theme.muted)
                .fixedSize(horizontal: false, vertical: true)
                .padding(.leading, 178)
            if refused && !missing {
                PrivacyLink().padding(.leading, 178).padding(.top, 2)
            }
        }
    }

    private var note: String {
        if missing {
            return role == "working" ? t("settings.drive.needed") : Sentences.issue(model.issue(field))
        }
        if refused {
            let path = status["problem_path"].string
            return t("failure.ui.not_permitted", ["folder": path.isEmpty ? choice.label : path])
        }
        if away { return t("settings.drive.away", ["drive": choice.label]) }
        return help
    }

    private func chooseFolder() {
        let panel = NSOpenPanel()
        panel.canChooseDirectories = true
        panel.canChooseFiles = false
        panel.canCreateDirectories = true
        panel.allowsMultipleSelection = false
        panel.prompt = t("settings.drive.use_folder")
        if panel.runModal() == .OK, let url = panel.url {
            var picked = DriveChoice()
            picked.path = url.path
            choice = picked
        }
    }
}

/// How photos and videos are named when they are imported: one box each, and under each
/// box what the engine makes of it for a file of the day of the example.
private struct FileNames: View {
    @ObservedObject var model: AppModel

    var body: some View {
        let layout = model.shown["layout"]
        let day = Words.day(layout["day"].string)
        let renames = model.draft.renamePhotos || model.draft.renameVideos
        return VStack(alignment: .leading, spacing: 10) {
            Text(t("settings.names.lead")).font(.system(size: 12.5)).foregroundStyle(Theme.muted)
                .fixedSize(horizontal: false, vertical: true)
            if renames {
                Legend(lines: [("{current_filename}", t("settings.legend.name")),
                               ("{yyyy} {yy} {mm} {dd} {yyyymmdd}", t("settings.legend.date"))])
            }
            box(symbol: "photo", label: t("card.kind.photos"), field: "names.photo",
                on: $model.draft.renamePhotos, text: $model.draft.photoName,
                kept: t("settings.names.kept.photo"),
                example: layout.isNull ? "" : t("settings.names.example.photo",
                                                ["day": day, "name": made("photo")]))
            box(symbol: "film", label: t("card.kind.videos"), field: "names.video",
                on: $model.draft.renameVideos, text: $model.draft.videoName,
                kept: t("settings.names.kept.video"),
                example: layout.isNull ? "" : t("settings.names.example.video",
                                                ["day": day, "name": made("video")]))
            if renames {
                VStack(alignment: .leading, spacing: 3) {
                    Text(t("settings.names.sidecars"))
                    Text(t("settings.names.skip"))
                }
                .font(.system(size: 11.5)).foregroundStyle(Theme.muted)
                .fixedSize(horizontal: false, vertical: true)
            }
        }
        .padding(.horizontal, 12).padding(.vertical, 10)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(Theme.panel, in: RoundedRectangle(cornerRadius: 10))
        .overlay(RoundedRectangle(cornerRadius: 10).stroke(Theme.border, lineWidth: 1))
    }

    /// The file name the engine makes for the example, without its folders.
    private func made(_ key: String) -> String {
        Words.whole(model.shown["layout"][key].string.split(separator: "/").last.map(String.init) ?? "")
    }

    /// One kind: its switch, "Rename on import", and the box to type how, shown only
    /// while the switch is on.
    private func box(symbol: String, label: String, field: String, on: Binding<Bool>,
                     text: Binding<String>, kept: String, example: String) -> some View {
        let issue = model.issue(field)
        return HStack(alignment: .top, spacing: 8) {
            Image(systemName: symbol).font(.system(size: 13, weight: .medium))
                .foregroundStyle(Theme.teal).frame(width: 18, height: 20)
                .accessibilityHidden(true)
            Text(label).font(.system(size: 12.5, weight: .semibold))
                .frame(width: 62, alignment: .leading).padding(.top, 2)
            VStack(alignment: .leading, spacing: 5) {
                Switch(on: on, label: t("settings.names.rename")).padding(.top, 1)
                if !on.wrappedValue {
                    Text(kept).font(.system(size: 11.5)).foregroundStyle(Theme.muted)
                        .fixedSize(horizontal: false, vertical: true).padding(.leading, 2)
                } else {
                    pattern(label: label, issue: issue, text: text, example: example)
                }
            }
            Spacer(minLength: 0)
        }
    }

    private func pattern(label: String, issue: JSONValue, text: Binding<String>,
                         example: String) -> some View {
        Group {
            VStack(alignment: .leading, spacing: 3) {
                TextField("", text: text)
                    .textFieldStyle(.plain)
                    .font(.system(size: 12.5, design: .monospaced))
                    .padding(.horizontal, 8).padding(.vertical, 5)
                    // As wide as the name in it, so that a pattern is never cut.
                    .frame(width: min(max(Double(text.wrappedValue.count) * 7.6 + 26, 110), 330))
                    .background(Theme.background, in: RoundedRectangle(cornerRadius: 7))
                    .overlay(RoundedRectangle(cornerRadius: 7)
                        .stroke(issue.isNull ? Theme.border : Theme.amber, lineWidth: issue.isNull ? 1 : 1.5))
                    .accessibilityLabel(label)
                if !issue.isNull {
                    Text(Sentences.issue(issue)).font(.system(size: 11.5)).foregroundStyle(Theme.amber)
                        .fixedSize(horizontal: false, vertical: true).padding(.leading, 2)
                } else if !example.isEmpty {
                    Text(example).font(.system(size: 11).italic()).foregroundStyle(Theme.teal)
                        .fixedSize(horizontal: false, vertical: true).padding(.leading, 2)
                }
            }
        }
    }
}

/// What a clean import takes from a card: what makes a photo a rated or marked one, what
/// is done with what is older than the last import, and the XML files of clips. A field
/// backup takes the whole card whatever is chosen here, and the part says so first.
private struct CleanImportTakes: View {
    @ObservedObject var model: AppModel

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            HStack(alignment: .top, spacing: 8) {
                Image(systemName: "info.circle").font(.system(size: 13, weight: .semibold))
                    .foregroundStyle(Theme.amber).padding(.top, 1).accessibilityHidden(true)
                Text(t("settings.takes.lead")).font(.system(size: 12.5)).foregroundStyle(Theme.text)
                    .fixedSize(horizontal: false, vertical: true)
            }
            // "Ask where to import": the main inbox or a project folder, each time.
            group(symbol: "signpost.right", title: t("settings.where.title"),
                  help: t("settings.where.help", ["inbox": Words.whole(model.draft.inbox),
                                                  "videos": Words.whole(model.draft.videosInbox),
                                                  "section": t("settings.folders.title")])) {
                Switch(on: $model.draft.askWhere, label: t("settings.where.ask"))
                HStack(spacing: 6) {
                    Image(systemName: "folder").font(.system(size: 11)).accessibilityHidden(true)
                    Text(t(model.draft.projectFolders ? "settings.where.uses" : "settings.where.off",
                           ["section": t("settings.folders.title")]))
                        .font(.system(size: 11.5))
                        .fixedSize(horizontal: false, vertical: true)
                }
                .foregroundStyle(model.draft.projectFolders || !model.draft.askWhere ? Theme.muted : Theme.amber)
            }
            group(symbol: "star", title: t("settings.takes.marked"),
                  help: t("settings.takes.marked.help", [
                    "to_import": Words.whole(model.draft.toImport)])) {
                HStack(spacing: 8) {
                    Text(t("settings.takes.stars")).font(.system(size: 12.5))
                        .foregroundStyle(model.draft.starsMin > 0 ? Theme.text : Theme.muted)
                    PickMenu(label: Self.stars(model.draft.starsMin),
                             marked: !model.issue("picks.stars_min").isNull, small: true) {
                        ForEach([1, 2, 3, 4, 5, 0], id: \.self) { n in
                            Button(Self.stars(n)) { model.draft.starsMin = n }
                        }
                    }
                }
                Switch(on: $model.draft.colorLabels, label: t("settings.takes.labels"))
                Switch(on: $model.draft.flag, label: t("settings.takes.flag"))
                Switch(on: $model.draft.locked, label: t("settings.takes.locked"))
            }
            group(symbol: "clock.arrow.circlepath", title: t("settings.takes.old"),
                  help: t("settings.takes.old.help")) {
                PickMenu(label: Self.old(model.draft.oldPhotos),
                         marked: !model.issue(oldPhotosField).isNull, small: true) {
                    ForEach(["ask", "leave_out", "include"], id: \.self) { choice in
                        Button(Self.old(choice)) { model.draft.oldPhotos = choice }
                    }
                }
            }
            group(symbol: "doc.text", title: t("settings.takes.xml.title"),
                  help: t("settings.takes.xml.help")) {
                Switch(on: $model.draft.keepClipXML, label: t("settings.takes.xml"))
            }
        }
        .padding(.horizontal, 12).padding(.vertical, 10)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(Theme.panel, in: RoundedRectangle(cornerRadius: 10))
        .overlay(RoundedRectangle(cornerRadius: 10).stroke(Theme.border, lineWidth: 1))
    }

    private func group<Content: View>(symbol: String, title: String, help: String,
                                      @ViewBuilder content: () -> Content) -> some View {
        HStack(alignment: .top, spacing: 8) {
            Image(systemName: symbol).font(.system(size: 13, weight: .medium))
                .foregroundStyle(Theme.teal).frame(width: 18, height: 18)
                .accessibilityHidden(true)
            VStack(alignment: .leading, spacing: 7) {
                Text(title).font(.system(size: 12.5, weight: .semibold))
                    .fixedSize(horizontal: false, vertical: true)
                content()
                Text(help).font(.system(size: 11.5)).foregroundStyle(Theme.muted)
                    .fixedSize(horizontal: false, vertical: true)
            }
            Spacer(minLength: 0)
        }
    }

    private static func stars(_ n: Int) -> String {
        n > 0 ? t("settings.takes.stars.n", ["n": n]) : t("settings.takes.stars.off")
    }

    private static func old(_ choice: String) -> String {
        switch choice {
        case "leave_out": return t("settings.takes.old.leave_out")
        case "include": return t("settings.takes.old.include")
        default: return t("settings.takes.old.ask")
        }
    }
}

/// One line of the tree: the drive or a folder.
private struct TreeRow: Identifiable {
    /// `question` is no folder: a choice asked in the tree, above the folders it decides.
    /// `add` is no folder either: the line that adds one more folder to a project folder.
    /// `photos`: where the photos of an import sent into a project go (decision 46).
    enum Kind { case drive, folder, question, add, photos }
    var id: String
    var level: Int
    var kind: Kind
    /// The setting behind this line, when its name can be changed here.
    var field: String? = nil
    var text: Binding<String>? = nil
    /// What is shown when the name cannot be changed: the engine's example.
    var name = ""
    var hint = ""
    /// The name the engine makes of a pattern, or the real name of a folder that is
    /// shown under a stand-in such as "Camera A". Shown under the line.
    var example = ""
    /// The line of a day of videos also holds the choice of camera folders.
    var cameras = false
    /// A folder the person added: a cross next to its name takes the line away.
    var remove: (() -> Void)? = nil
}

/// The working drive after an import, as a tree. Each folder and file name that is a
/// setting is typed in place; the names beside them are the engine's own example, so the
/// tree cannot promise a layout an import would not make.
/// "In a project, photos go to": a Photos Inbox inside the project, to cull, with the To
/// Cull and To Import folders of the main inbox (decision 57), or straight
/// into its photo folder, where Muninn only adds new files (decision 46). Clips always go
/// to its video folder. Used when an import is sent into a project ("Ask where to import").
private struct ProjectPhotos: View {
    @ObservedObject var model: AppModel

    var body: some View {
        let words = ["inbox": Words.whole(model.draft.inbox),
                     "to_cull": Words.whole(model.draft.toCull),
                     "to_import": Words.whole(model.draft.toImport),
                     "folder": Words.whole(model.draft.lightroom),
                     "videos": Words.whole(model.draft.projectVideos),
                     "switch": t("settings.where.ask")]
        let straight = model.draft.projectPhotos == "photo_folder"
        VStack(alignment: .leading, spacing: 6) {
            HStack(spacing: 8) {
                Image(systemName: "photo.on.rectangle").font(.system(size: 12, weight: .medium))
                    .foregroundStyle(Theme.teal).frame(width: 18).accessibilityHidden(true)
                Text(t("settings.project_photos.label")).font(.system(size: 12.5, weight: .semibold))
                    .fixedSize(horizontal: false, vertical: true)
                PickMenu(label: t(straight ? "settings.project_photos.folder" : "settings.project_photos.inbox",
                                  words),
                         marked: !model.issue(projectPhotosField).isNull, small: true) {
                    Button(t("settings.project_photos.inbox", words)) { model.draft.projectPhotos = "inbox" }
                    Button(t("settings.project_photos.folder", words)) {
                        model.draft.projectPhotos = "photo_folder"
                    }
                }
            }
            HStack(alignment: .top, spacing: 6) {
                if straight {
                    Image(systemName: "exclamationmark.triangle").font(.system(size: 11))
                        .padding(.top, 1).accessibilityHidden(true)
                }
                Text(t(straight ? "settings.project_photos.folder.help" : "settings.project_photos.inbox.help",
                       words))
                    .font(.system(size: 11.5))
                    .fixedSize(horizontal: false, vertical: true)
            }
            .foregroundStyle(straight ? Theme.amber : Theme.muted)
            .padding(.leading, 26)
        }
    }
}

private struct FolderTree: View {
    @ObservedObject var model: AppModel
    static let indent = 20.0
    /// How many folders can be added to a project folder: with its two, what the box
    /// of "New project folder" still shows whole.
    static let mostExtra = 8

    var body: some View {
        let rows = self.rows
        VStack(alignment: .leading, spacing: 8) {
            // The words that can go between braces, inside the box, as for file names.
            Legend(lines: [("{yyyy} {yy} {mm} {dd} {yyyymmdd}", t("settings.legend.date")),
                           ("{project}", t("settings.legend.project")),
                           ("{card_name}", t("settings.legend.card_name")),
                           ("/", t("settings.legend.slash"))])
            // Words of your own for project folders, such as {client}: in the settings and
            // in the second step of a first setup, where a settings file may bring some.
            if model.draft.projectFolders {
                OwnWords(model: model)
            }
            VStack(alignment: .leading, spacing: 0) {
                ForEach(Array(rows.enumerated()), id: \.element.id) { i, row in
                    TreeLine(model: model, row: row, rails: Self.rails(rows, i),
                             last: !Self.continues(rows, i, level: row.level),
                             parent: i + 1 < rows.count && rows[i + 1].level > row.level)
                }
            }
        }
        .padding(.horizontal, 12).padding(.vertical, 10)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(Theme.panel, in: RoundedRectangle(cornerRadius: 10))
        .overlay(RoundedRectangle(cornerRadius: 10).stroke(Theme.border, lineWidth: 1))
    }

    /// The tree is the engine's own example paths, drawn as folders. The names that are
    /// settings can be typed in place; the others are shown as the engine made them.
    private var rows: [TreeRow] {
        let layout = model.shown["layout"]
        func parts(_ key: String) -> [String] { layout[key].string.split(separator: "/").map(String.init) }
        func shown(_ id: String, _ level: Int, _ name: String, _ hint: String) -> TreeRow {
            TreeRow(id: id, level: level, kind: .folder, name: name, hint: hint)
        }
        let pick = parts("pick"), video = parts("video")
        let action = parts("action_video"), backup = parts("card_backup")
        let day = layout["day_folder"].string
        let drive = model.draft.working.isEmpty ? t("settings.tree.drive") : Words.whole(model.draft.working.label)

        var rows = [
            TreeRow(id: "drive", level: 0, kind: .drive, name: drive),
            TreeRow(id: "inbox", level: 1, kind: .folder, field: "folders.inbox",
                    text: $model.draft.inbox, hint: t("settings.tree.inbox")),
            TreeRow(id: "to_cull", level: 2, kind: .folder, field: "folders.to_cull",
                    text: $model.draft.toCull, hint: t("settings.tree.to_cull")),
            TreeRow(id: "to_import", level: 2, kind: .folder, field: "folders.to_import",
                    text: $model.draft.toImport, hint: t("settings.tree.to_import")),
        ]
        // Marked photos are filed by month inside it, when the engine's example says so.
        if pick.count > 3 {
            rows.append(shown("pick_month", 3, pick[pick.count - 2], t("settings.tree.pick_month")))
        }
        // Where clips arrive: the Videos Inbox, and the folder that says what is in it
        // is still to organize.
        rows.append(TreeRow(id: "videos_inbox", level: 1, kind: .folder, field: "folders.videos_inbox",
                            text: $model.draft.videosInbox, hint: t("settings.tree.videos_inbox")))
        rows.append(TreeRow(id: "to_organize", level: 2, kind: .folder, field: "folders.to_organize",
                            text: $model.draft.toOrganize, hint: t("settings.tree.to_organize")))
        // Under it: the day's folder, a camera's folder where there is one, the clip.
        func inside(_ path: [String]) -> [String] {
            guard let at = path.firstIndex(of: day), at < path.count - 1 else { return [] }
            return Array(path[at..<(path.count - 1)])
        }
        let own = inside(video), other = inside(action)
        // A camera's folder is shown as "Camera A", with the name it really gets under it.
        var cameras = 0
        func camera(_ id: String, _ level: Int, _ name: String, _ hint: String) -> TreeRow {
            var row = shown(id, level, cameras == 0 ? t("settings.tree.camera_a")
                                : t("settings.tree.camera_b"), hint)
            row.example = name
            cameras += 1
            return row
        }
        // The day's folder is a pattern typed in place, with the choice of camera folders
        // under it. It is there even when the engine has no example to give, so that a
        // pattern it refused can be corrected.
        let dayRow = TreeRow(id: "day", level: 3, kind: .folder, field: "folders.day_folder",
                             text: $model.draft.dayFolder, hint: t("settings.tree.day"),
                             example: day, cameras: true)
        if own.isEmpty { rows.append(dayRow) }
        for (i, name) in own.enumerated() {
            rows.append(name == day ? dayRow
                        : camera("video_folder_\(i)", 3 + i, name, t("settings.tree.camera")))
        }
        // Where an action camera's clip goes, when that is another folder.
        let same = zip(own, other).prefix { $0 == $1 }.count
        for (i, name) in other.enumerated() where i >= same {
            // With a folder per camera it is one more camera; otherwise the folder that
            // only action cameras and drones get.
            rows.append(camera("action_folder_\(i)", 3 + i, name,
                               own.count > 1 ? t("settings.tree.camera_other") : t("settings.tree.action")))
        }
        // A project folder: made on request, never by an import. Whether there are any is
        // asked first, above it and at the left. Its name is a pattern, and its two
        // folders are settings. With none, the question says what that means.
        rows.append(TreeRow(id: "projects", level: 1, kind: .question,
                            hint: model.draft.projectFolders ? "" : t("settings.tree.projects_off.hint")))
        if model.draft.projectFolders {
            rows.append(TreeRow(id: "month", level: 1, kind: .folder, field: "folders.month_folder",
                                text: $model.draft.monthFolder, hint: t("settings.tree.month"),
                                example: layout["project_folder"].string))
            // The two folders take the words of the name. What they become is the
            // engine's: shown under the one that holds a word between braces.
            let inside = layout["project_subfolders"].strings
            func made(_ i: Int, _ typed: String) -> String {
                guard typed.contains("{"), inside.count == 2 else { return "" }
                return String(inside[i].dropFirst(layout["project_folder"].string.count + 1))
            }
            rows.append(TreeRow(id: "lightroom", level: 2, kind: .folder, field: "folders.lightroom",
                                text: $model.draft.lightroom, hint: t("settings.tree.lightroom"),
                                example: made(0, model.draft.lightroom)))
            rows.append(TreeRow(id: "project_videos", level: 2, kind: .folder,
                                field: "folders.project_videos",
                                text: $model.draft.projectVideos, hint: t("settings.tree.project_videos"),
                                example: made(1, model.draft.projectVideos)))
            // More folders for every new project folder: a line each, with what the
            // engine makes of its words, then the line that adds one. The first setup
            // does not offer it: it is for later, in the settings.
            let more = layout["project_extra"].strings
            let model = self.model
            for i in model.draft.projectExtra.indices {
                let typed = model.draft.projectExtra[i]
                let becomes = typed.contains("{") && i < more.count && !more[i].isEmpty
                    ? String(more[i].dropFirst(layout["project_folder"].string.count + 1)) : ""
                rows.append(TreeRow(
                    id: "extra_\(i)", level: 2, kind: .folder, field: "folders.project_extra.\(i)",
                    text: Binding(
                        get: { i < model.draft.projectExtra.count ? model.draft.projectExtra[i] : "" },
                        set: { if i < model.draft.projectExtra.count { model.draft.projectExtra[i] = $0 } }),
                    example: becomes,
                    remove: { if i < model.draft.projectExtra.count { model.draft.projectExtra.remove(at: i) } }))
            }
            if !model.firstSetup && model.draft.projectExtra.count < FolderTree.mostExtra {
                rows.append(TreeRow(id: "extra_add", level: 2, kind: .add, hint: t("settings.tree.more")))
            }
            // Where the photos of an import sent into a project go. Not in a first setup:
            // like "Ask where to import", it is for later, in the settings.
            if !model.firstSetup {
                rows.append(TreeRow(id: "project_photos", level: 2, kind: .photos))
            }
        }
        rows.append(TreeRow(id: "card_backups", level: 1, kind: .folder, field: "folders.card_backups",
                            text: $model.draft.cardBackups, hint: t("settings.tree.card_backups")))
        // One backup's folder: its name is a pattern, and the engine's example is under it.
        rows.append(TreeRow(id: "backup", level: 2, kind: .folder, field: "folders.card_backup_folder",
                            text: $model.draft.backupFolder, hint: t("settings.tree.backup"),
                            example: backup.count > 1 ? backup[backup.count - 1] : ""))
        return rows
    }

    /// Whether a line of that level follows line `i` before the tree goes back up past it.
    static func continues(_ rows: [TreeRow], _ i: Int, level: Int) -> Bool {
        for row in rows[(i + 1)...] {
            if row.level < level { return false }
            if row.level == level { return true }
        }
        return false
    }

    /// The levels above line `i` whose line runs on past it.
    static func rails(_ rows: [TreeRow], _ i: Int) -> [Int] {
        guard rows[i].level > 1 else { return [] }
        return (1..<rows[i].level).filter { continues(rows, i, level: $0) }
    }
}

private struct TreeLine: View {
    @ObservedObject var model: AppModel
    var row: TreeRow
    var rails: [Int]
    var last: Bool
    var parent: Bool            // lines of the tree hang from it

    private static let middle = 17.5        // where a line meets its row: the middle of the name

    /// How wide a box must be for the name typed in it.
    static func need(_ text: String) -> Double { Double(text.count) * 7.6 + 26 }

    /// A name longer than its usual box: the box takes the line, the words go under it.
    private var wide: Bool { row.text.map { Self.need($0.wrappedValue) > 250 } ?? false }

    var body: some View {
        let issue = row.field.map { model.issue($0) } ?? .null
        let words = Group {
            if !issue.isNull {
                Text(Sentences.issue(issue)).foregroundStyle(Theme.amber)
                    .fixedSize(horizontal: false, vertical: true)
            } else if !row.hint.isEmpty {
                Text(row.hint).foregroundStyle(Theme.muted)
                    .fixedSize(horizontal: false, vertical: true)
            }
        }
        .font(.system(size: 11.5))
        VStack(alignment: .leading, spacing: 6) {
        if row.kind == .question {
            // A choice, not a folder: at the left, where a folder's picture would be.
            HStack(alignment: .top, spacing: 10) {
                projects.font(.system(size: 11.5))
                words.padding(.top, 5)
                Spacer(minLength: 0)
            }
            .padding(.top, 4)
        } else if row.kind == .photos {
            ProjectPhotos(model: model).padding(.vertical, 5)
        } else if row.kind == .add {
            // One more folder for every new project folder: a new line to type in.
            HStack(alignment: .top, spacing: 8) {
                Image(systemName: icon).font(.system(size: 13, weight: .medium))
                    .foregroundStyle(Theme.teal).frame(width: 18, height: 27)
                    .accessibilityHidden(true)
                Button(t("settings.tree.add")) { model.draft.projectExtra.append("") }
                    .buttonStyle(SmallButton())
                    .fixedSize()
                words.padding(.top, 6)
                Spacer(minLength: 0)
            }
        } else {
        HStack(alignment: .top, spacing: 8) {
            Image(systemName: icon).font(.system(size: 13, weight: .medium))
                .foregroundStyle(row.kind == .drive ? Theme.amber : Theme.teal)
                .frame(width: 18, height: 27)
            if let text = row.text {
                VStack(alignment: .leading, spacing: 3) {
                    HStack(spacing: 2) {
                    TextField("", text: text)
                        .textFieldStyle(.plain)
                        .font(.system(size: 12.5, design: .monospaced))
                        .padding(.horizontal, 8).padding(.vertical, 5)
                        // As wide as the name in it, so that a pattern is never cut. A long
                        // one, such as a template with words of one's own, gets the line.
                        .frame(width: min(max(Self.need(text.wrappedValue), 110), wide ? 430 : 250))
                        .background(Theme.background, in: RoundedRectangle(cornerRadius: 7))
                        .overlay(RoundedRectangle(cornerRadius: 7)
                            .stroke(issue.isNull ? Theme.border : Theme.amber, lineWidth: issue.isNull ? 1 : 1.5))
                        .accessibilityLabel(row.remove == nil ? row.hint : t("settings.tree.more"))
                    // A folder the person added can be taken off the list again.
                    if let remove = row.remove {
                        Button(action: remove) {
                            Image(systemName: "xmark").font(.system(size: 9.5, weight: .semibold))
                                .foregroundStyle(Theme.muted)
                                .frame(width: 22, height: 27).contentShape(Rectangle())
                        }
                        .buttonStyle(.plain)
                        .help(t("settings.tree.remove"))
                        .accessibilityLabel(t("settings.tree.remove"))
                    }
                    }
                    // What the pattern in the box gives, right under it: it follows the typing.
                    if !row.example.isEmpty && issue.isNull {
                        Text(t("settings.tree.example", ["name": Words.whole(row.example)]))
                            .font(.system(size: 11).italic())
                            .foregroundStyle(Theme.teal)
                            .lineLimit(1).fixedSize()
                            .padding(.leading, 2)
                    }
                    // Beside a long name there is no room: what the line is, under it.
                    if wide { words.padding(.top, 2) }
                }
            } else {
                VStack(alignment: .leading, spacing: 0) {
                    Text(Words.whole(row.name))
                        .font(row.kind == .drive ? .system(size: 13.5, weight: .semibold)
                              : .system(size: 12.5, design: .monospaced))
                        .foregroundStyle(row.kind == .drive ? Theme.text : Theme.muted)
                        .padding(.vertical, 5)
                    // A stand-in such as "Camera A": the name the folder really gets.
                    if !row.example.isEmpty {
                        Text(t("settings.tree.example", ["name": Words.whole(row.example)]))
                            .font(.system(size: 11).italic())
                            .foregroundStyle(Theme.teal)
                            .lineLimit(1).fixedSize()
                    }
                }
            }
            if !wide { words.padding(.top, 6) }
            Spacer(minLength: 0)
        }
        // The choice of camera folders: under the day's name, where the tree goes on.
        if row.cameras { cameras.font(.system(size: 11.5)).padding(.leading, 26) }
        }
        }
        .padding(.vertical, 4)
        .padding(.leading, Double(row.level) * FolderTree.indent)
        .background(alignment: .topLeading) {
            GeometryReader { geo in
                Path { path in
                    func x(_ level: Int) -> Double { Double(level - 1) * FolderTree.indent + 9 }
                    if parent {         // from under its own picture down to its first child
                        path.move(to: CGPoint(x: x(row.level + 1), y: 30))
                        path.addLine(to: CGPoint(x: x(row.level + 1), y: geo.size.height))
                    }
                    guard row.level > 0 else { return }
                    for level in rails {
                        path.move(to: CGPoint(x: x(level), y: 0))
                        path.addLine(to: CGPoint(x: x(level), y: geo.size.height))
                    }
                    let own = x(row.level)
                    path.move(to: CGPoint(x: own, y: 0))
                    path.addLine(to: CGPoint(x: own, y: last ? Self.middle : geo.size.height))
                    // A question hangs from nothing: the line only passes beside it.
                    guard row.kind != .question && row.kind != .photos else { return }
                    path.move(to: CGPoint(x: own, y: Self.middle))
                    path.addLine(to: CGPoint(x: Double(row.level) * FolderTree.indent - 1, y: Self.middle))
                }
                .stroke(Theme.borderStrong, lineWidth: 1)
            }
        }
    }

    /// Whether cameras get a folder of their own inside a day of videos. Two choices.
    /// The engine knows a third, a folder for action cameras only: it is listed only
    /// while the settings still say it, so that the menu never shows another choice
    /// than the one in use.
    private var cameras: some View {
        let label = Text(t("settings.cameras.label")).foregroundStyle(Theme.muted).fixedSize()
        let current = model.draft.cameraFolders
        let modes = ["per_camera", "together"] + (current == "action_apart" ? [current] : [])
        let menu = PickMenu(label: Self.cameras(current),
                            marked: !model.issue("video_cameras.mode").isNull, small: true) {
            ForEach(modes, id: \.self) { mode in
                Button(Self.cameras(mode)) { model.draft.cameraFolders = mode }
            }
        }
        // Side by side where there is room, one under the other where there is not.
        return ViewThatFits(in: .horizontal) {
            HStack(spacing: 6) { label; menu }
            VStack(alignment: .leading, spacing: 4) { label; menu }
        }
    }

    /// Whether there are project folders at all. Yes or No.
    private var projects: some View {
        let label = Text(t("settings.projects.label")).foregroundStyle(Theme.muted).fixedSize()
        let on = model.draft.projectFolders
        let menu = PickMenu(label: t(on ? "settings.projects.on" : "settings.projects.off"),
                            marked: !model.issue("folders.project_folders").isNull, small: true) {
            Button(t("settings.projects.on")) { model.draft.projectFolders = true }
            Button(t("settings.projects.off")) { model.draft.projectFolders = false }
        }
        return HStack(spacing: 6) { label; menu }
    }

    private static func cameras(_ mode: String) -> String {
        switch mode {
        case "together": return t("settings.cameras.together")
        case "action_apart": return t("settings.cameras.action_apart")
        default: return t("settings.cameras.per_camera")
        }
    }

    private var icon: String {
        switch row.kind {
        case .drive: return "externaldrive.fill"
        case .folder, .question: return "folder"
        case .add: return "folder.badge.plus"
        case .photos: return "photo.on.rectangle"
        }
    }
}
