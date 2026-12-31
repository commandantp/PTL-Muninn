import AppKit
import SwiftUI

/// An error of the engine, of the window or of macOS, said in the chosen language
/// (decision 55). The sentence comes from the error's code and, where one code covers
/// several cases, from the word the engine adds as `details.ui_reason`
/// (docs/PROTOCOL.md). The English message is never read for it: it is kept as it is,
/// with the code, for "Technical details".
@MainActor
enum Failures {
    /// The cases the engine names with `details.ui_reason`, and the sentence of each.
    /// A word that is not here is not trusted: the code decides.
    static let reasons: [String: String] = [
        "working_unset": "settings.drive.needed",
        "backup_unset": "failure.ui.backup_unset",
        "duplicate_drives": "failure.ui.duplicate_drives",
        "card_missing": "failure.ui.card_missing",
        "wrong_card": "failure.ui.wrong_card",
        "wrong_destination": "failure.ui.wrong_destination",
        "folder_create": "failure.ui.folder_create",
        "folder_exists": "project.taken",
        "backup_only": "failure.ui.backup_only",
        "same_drive": "issue.same_drive",
        "project_required": "failure.ui.project_required",
        "project_invalid": "failure.ui.project_invalid",
        "project_reserved": "failure.ui.project_reserved",
        "project_missing": "failure.ui.project_missing",
        "project_disabled": "failure.ui.project_disabled",
        "month": "failure.ui.month",
        "day": "failure.ui.day",
        "settings_read": "failure.ui.settings_read",
        "settings_unknown": "failure.ui.settings_unknown",
        "profile_missing": "failure.ui.profile_missing",
        "profile_invalid": "failure.ui.profile_invalid",
        "path": "issue.path",
        "pattern": "issue.pattern",
        "run_missing": "failure.ui.run_missing",
    ]

    /// The codes of docs/PROTOCOL.md, and the window's own, when no case is named.
    static let codes: [String: String] = [
        "volume_not_found": "failure.ui.volume_not_found",
        "volume_mismatch": "failure.ui.volume_mismatch",
        "source_gone": "failure.ui.source_gone",
        "no_card": "failure.ui.source_gone",
        "destination_gone": "failure.ui.destination_gone",
        "destination_full": "failure.ui.destination_full",
        "destination_exists": "failure.ui.destination_exists",
        "source_changed": "failure.ui.source_changed",
        "verify_failed": "failure.ui.verify_failed",
        "cancelled": "failure.ui.cancelled",
        "busy": "failure.ui.busy",
        "needs_answer": "failure.ui.needs_answer",
        "config": "failure.ui.config",
        "no_engine": "failure.ui.no_engine",
        "no_python": "failure.ui.no_python",
        "own_python": "failure.ui.own_python",
        "engine_stopped": "failure.ui.engine_stopped",
    ]

    /// What happened and what to do, in the chosen language. `error`, `internal`,
    /// `bad_request`, a code this window does not know, and an error with no code at all
    /// (one from an older run, or from macOS) say that it did not work, and point to the
    /// technical details.
    static func sentence(code: String, details: JSONValue) -> String {
        t(key(code: code, details: details), ["folder": details["path"].string])
    }

    /// The same, from a code and a case word alone (a drive of the settings says both).
    static func sentence(code: String, reason: String) -> String {
        t(key(code: code, details: .object(["ui_reason": .string(reason)])))
    }

    /// The name of the sentence: for the checks, which hold each case to its sentence.
    static func key(code: String, details: JSONValue) -> String {
        // macOS said no (decision 59): the folder is named when the engine knows it.
        if code == "not_permitted" {
            return details["path"].string.isEmpty ? "failure.ui.not_permitted_any" : "failure.ui.not_permitted"
        }
        // Muninn's own data does not open (decision 60): a new history is an answer, or only
        // waiting is (another copy of Muninn has it open, or the disk is full).
        if code == "history" {
            return startsNewHistory(code: code, details: details) ? "failure.ui.history" : "failure.ui.history_wait"
        }
        if let key = reasons[details["ui_reason"].string] { return key }
        // Settings that are not complete: the first issue, as the settings screen says it.
        if let first = details["issues"].array.first {
            let key = "issue." + first["code"].string
            if L10n.shared.keys.contains(key) { return key }
        }
        return codes[code] ?? "failure.ui.unknown"
    }

    /// The title of the failure screen, above the sentence.
    static func title(code: String) -> String {
        code == "history" ? t("failure.history.title") : t("failure.title")
    }

    /// "Start with a new history" is offered beside Try again, when the engine says it can.
    static func startsNewHistory(code: String, details: JSONValue) -> Bool {
        code == "history" && details["can_start_new"].bool
    }

    /// Settings is offered beside Try again when what is wrong can be changed there.
    static func offersSettings(code: String) -> Bool {
        ["volume_not_found", "volume_mismatch", "config", "not_permitted"].contains(code)
    }

    /// "Open Privacy & Security" is offered where macOS refused a folder (decision 59).
    static func opensPrivacy(code: String) -> Bool {
        code == "not_permitted"
    }

    /// What "Technical details" adds under the code and the message. For the app's own
    /// Python that did not start (decision 58): which file was started, and the last lines it
    /// wrote on standard error, where Python and macOS say why.
    static func extra(code: String, details: JSONValue) -> String {
        guard code == "own_python" else { return "" }
        let lines = details["stderr"].string.split(whereSeparator: \.isNewline)
            .filter { !$0.trimmingCharacters(in: .whitespaces).isEmpty }
            .suffix(12).map { String($0.prefix(160)) }
        return (["python: " + details["python"].string] + lines).joined(separator: "\n")
    }

    /// "Technical details" as the fold shows them: the code, the message, and what `extra` adds.
    static func technical(code: String, message: String, details: JSONValue) -> String {
        [code, message, extra(code: code, details: details)].filter { !$0.isEmpty }.joined(separator: "\n")
    }
}

/// System Settings, Privacy & Security, Files & Folders: where a folder macOS refused
/// to Muninn is allowed again. Full Disk Access is one line below it in the same list.
enum Privacy {
    static let filesAndFolders =
        URL(string: "x-apple.systempreferences:com.apple.preference.security?Privacy_FilesAndFolders")!

    static func open() {
        NSWorkspace.shared.open(filesAndFolders)
    }
}

/// "Open Privacy & Security", small, under a sentence that says macOS refused a folder.
struct PrivacyLink: View {
    var body: some View {
        Button { Privacy.open() } label: {
            HStack(spacing: 6) {
                Image(systemName: "lock.shield")
                    .font(.system(size: 11.5, weight: .semibold)).accessibilityHidden(true)
                Text(t("common.open_privacy")).font(.system(size: 12.5, weight: .semibold))
            }
            .foregroundStyle(Theme.teal)
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
    }
}

/// "Technical details": folded away, the code and the message as they came, in a box
/// that can be selected and copied. For whoever has to find out what happened.
struct TechnicalDetails: View {
    var code: String
    var message: String
    var extra = ""
    @Binding var open: Bool
    /// "Report a problem", beside the fold, when the screen offers it (decision 58).
    var report: (() -> Void)? = nil

    var body: some View {
        VStack(spacing: 8) {
            HStack(spacing: 22) {
                Button { open.toggle() } label: {
                    HStack(spacing: 6) {
                        Image(systemName: open ? "chevron.down" : "chevron.right")
                            .font(.system(size: 10, weight: .bold)).accessibilityHidden(true)
                        Text(t("failure.ui.details")).font(.system(size: 12.5, weight: .semibold))
                    }
                    .foregroundStyle(Theme.muted)
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .accessibilityValue(open ? t("settings.fold.close") : t("settings.fold.open"))
                if let report {
                    Button(action: report) {
                        HStack(spacing: 6) {
                            Image(systemName: "exclamationmark.bubble")
                                .font(.system(size: 11.5, weight: .semibold)).accessibilityHidden(true)
                            Text(t("report.button")).font(.system(size: 12.5, weight: .semibold))
                        }
                        .foregroundStyle(Theme.muted)
                        .contentShape(Rectangle())
                    }
                    .buttonStyle(.plain)
                    .help(Report.form)
                }
            }
            if open {
                VStack(alignment: .leading, spacing: 4) {
                    if !code.isEmpty { Text(code).foregroundStyle(Theme.amber) }
                    if !message.isEmpty { Text(message).foregroundStyle(Theme.text.opacity(0.85)) }
                    if !extra.isEmpty { Text(extra).foregroundStyle(Theme.muted) }
                }
                .font(.system(size: 11.5, design: .monospaced))
                .textSelection(.enabled)
                .fixedSize(horizontal: false, vertical: true)
                .frame(maxWidth: 460, alignment: .leading)
                .padding(.horizontal, 12).padding(.vertical, 9)
                .background(Theme.panel, in: RoundedRectangle(cornerRadius: 9))
                .overlay(RoundedRectangle(cornerRadius: 9).stroke(Theme.border, lineWidth: 1))
            }
        }
    }
}

/// Why one file could not be copied, from the engine's word for it. A file of an older
/// run, with no word, says it could not be copied; with nothing at all, nothing is said.
@MainActor
enum FileFailure {
    static func key(code: String, reason: String) -> String {
        switch code {
        case "read_failed": return "done.failure.read_failed"
        case "write_failed": return "done.failure.write_failed"
        case "verify_failed": return "done.failure.verify_failed"
        case "source_changed": return "done.failure.source_changed"
        case "destination_exists": return "done.failure.destination_exists"
        default: return code.isEmpty && reason.isEmpty ? "" : "failure.ui.file_unknown"
        }
    }
}

/// `PTLMuninn --failure-check`: every error, of the engine, of the window and of macOS,
/// said in each of the seven languages, from its code and case word alone. Nothing is
/// written and no window opens.
@MainActor
enum FailureCheck {
    private static var failures: [String] = []
    private static var count = 0

    /// Code, details as the engine sends them, and the sentence expected.
    static let cases: [(String, String, String)] = [
        // Drives.
        ("volume_not_found", #"{"drive": "working drive", "ui_reason": "working_unset"}"#, "settings.drive.needed"),
        ("volume_not_found", #"{"drive": "backup drive", "ui_reason": "backup_unset"}"#, "failure.ui.backup_unset"),
        ("volume_not_found", #"{"drive": "working drive"}"#, "failure.ui.volume_not_found"),
        ("volume_mismatch", #"{"drive": "working drive", "ui_reason": "duplicate_drives"}"#, "failure.ui.duplicate_drives"),
        ("volume_mismatch", #"{"drive": "working drive"}"#, "failure.ui.volume_mismatch"),
        // The card: gone, another one, or a folder that cannot be read.
        ("source_gone", #"{"source": "vol:C", "ui_reason": "card_missing"}"#, "failure.ui.card_missing"),
        ("source_gone", #"{"source": "vol:C", "ui_reason": "wrong_card"}"#, "failure.ui.wrong_card"),
        ("source_gone", #"{"source": "/Users/you/nowhere"}"#, "failure.ui.source_gone"),
        ("error", #"{"source": "vol:C", "ui_reason": "card_missing"}"#, "failure.ui.card_missing"),
        ("no_card", "{}", "failure.ui.source_gone"),
        // Where it writes.
        ("destination_gone", "{}", "failure.ui.destination_gone"),
        ("destination_gone", #"{"ui_reason": "wrong_destination"}"#, "failure.ui.wrong_destination"),
        ("destination_gone", #"{"ui_reason": "folder_create"}"#, "failure.ui.folder_create"),
        ("destination_exists", #"{"name": "2026-12-04-Bali", "ui_reason": "folder_exists"}"#, "project.taken"),
        ("destination_exists", #"{"path": "/Volumes/GEKO 1-1/x.ARW"}"#, "failure.ui.destination_exists"),
        ("destination_full", "{}", "failure.ui.destination_full"),
        ("source_changed", "{}", "failure.ui.source_changed"),
        ("verify_failed", "{}", "failure.ui.verify_failed"),
        ("cancelled", "{}", "failure.ui.cancelled"),
        ("busy", "{}", "failure.ui.busy"),
        ("needs_answer", #"{"needs": []}"#, "failure.ui.needs_answer"),
        // Settings, projects and profiles.
        ("config", "{}", "failure.ui.config"),
        ("config", #"{"ui_reason": "backup_only"}"#, "failure.ui.backup_only"),
        ("config", #"{"ui_reason": "backup_unset"}"#, "failure.ui.backup_unset"),
        ("config", #"{"ui_reason": "same_drive"}"#, "issue.same_drive"),
        ("config", #"{"ui_reason": "path"}"#, "issue.path"),
        ("config", #"{"ui_reason": "pattern"}"#, "issue.pattern"),
        ("config", #"{"ui_reason": "project_required"}"#, "failure.ui.project_required"),
        ("config", #"{"ui_reason": "project_invalid"}"#, "failure.ui.project_invalid"),
        ("config", #"{"ui_reason": "project_reserved"}"#, "failure.ui.project_reserved"),
        ("config", #"{"ui_reason": "project_missing"}"#, "failure.ui.project_missing"),
        ("config", #"{"ui_reason": "project_disabled"}"#, "failure.ui.project_disabled"),
        ("config", #"{"ui_reason": "month"}"#, "failure.ui.month"),
        ("config", #"{"ui_reason": "day"}"#, "failure.ui.day"),
        ("config", #"{"ui_reason": "settings_read"}"#, "failure.ui.settings_read"),
        ("config", #"{"keys": ["folderz"], "ui_reason": "settings_unknown"}"#, "failure.ui.settings_unknown"),
        ("config", #"{"ui_reason": "profile_missing"}"#, "failure.ui.profile_missing"),
        ("config", #"{"ui_reason": "profile_invalid"}"#, "failure.ui.profile_invalid"),
        ("config", #"{"problems": ["x"], "issues": [{"field": "names.photo", "code": "name", "message": "x"}]}"#, "issue.name"),
        ("config", #"{"issues": [{"field": "x", "code": "something_new", "message": "x"}]}"#, "failure.ui.config"),
        ("error", #"{"ui_reason": "run_missing"}"#, "failure.ui.run_missing"),
        // The window's own.
        ("no_engine", "null", "failure.ui.no_engine"),
        ("no_python", "null", "failure.ui.no_python"),
        ("own_python", #"{"python": "/Applications/PTL Muninn.app/Contents/MacOS/muninn-engine", "status": 1, "signal": null, "timed_out": false, "stderr": "Fatal Python error: x"}"#, "failure.ui.own_python"),
        ("own_python", #"{"python": "x", "status": null, "signal": 9, "timed_out": false, "stderr": ""}"#, "failure.ui.own_python"),
        ("engine_stopped", "null", "failure.ui.engine_stopped"),
        // macOS refused a folder (decision 59): named when the engine knows it.
        ("not_permitted", #"{"path": "/Users/you/Documents/Photos", "step": "open the working drive"}"#, "failure.ui.not_permitted"),
        ("not_permitted", #"{"path": "", "step": "drives", "where": "server.py:9 in do_drives"}"#, "failure.ui.not_permitted_any"),
        ("not_permitted", #"{"path": "/Volumes/CARD", "ui_reason": "card_missing"}"#, "failure.ui.not_permitted"),
        // Muninn's own data does not open (decision 60).
        ("history", #"{"path": "/Users/you/Pictures/PTLMuninn", "can_start_new": true}"#, "failure.ui.history"),
        ("history", #"{"path": "/Users/you/Pictures/PTLMuninn", "can_start_new": false}"#, "failure.ui.history_wait"),
        ("history", "{}", "failure.ui.history_wait"),
        // No case to tell: a bug, a refusal, a code from a newer engine, an error of an
        // older run with no details, one from macOS, and a case word that is not trusted.
        ("internal", "{}", "failure.ui.unknown"),
        ("bad_request", #"{"scan_id": "scan-9"}"#, "failure.ui.unknown"),
        ("error", "{}", "failure.ui.unknown"),
        ("something_new", "{}", "failure.ui.unknown"),
        ("", "null", "failure.ui.unknown"),
        ("source_gone", #"{"ui_reason": "Put the card back in"}"#, "failure.ui.source_gone"),
    ]

    static func run() -> Int32 {
        let chosen = L10n.shared.language
        for (code, details, expected) in cases {
            let got = Failures.key(code: code, details: JSONValue.parse(details))
            check(got == expected, "\(code) \(details): \(got), not \(expected)")
        }
        check(Failures.offersSettings(code: "volume_mismatch") && Failures.offersSettings(code: "config")
              && !Failures.offersSettings(code: "source_gone"), "Settings beside Try again")
        check(Failures.startsNewHistory(code: "history", details: JSONValue.parse(#"{"can_start_new": true}"#))
              && !Failures.startsNewHistory(code: "history", details: .null)
              && !Failures.startsNewHistory(code: "internal", details: JSONValue.parse(#"{"can_start_new": true}"#)),
              "a new history offered only where the engine says so")
        check(Failures.title(code: "history") == t("failure.history.title")
              && Failures.title(code: "internal") == t("failure.title"), "the title of the failure screen")
        check(Failures.opensPrivacy(code: "not_permitted") && !Failures.opensPrivacy(code: "internal"),
              "Privacy & Security offered where macOS refused")
        check(Privacy.filesAndFolders.absoluteString
              == "x-apple.systempreferences:com.apple.preference.security?Privacy_FilesAndFolders",
              "the Files & Folders pane")
        // A run that macOS stopped names the drive it was writing to.
        check(Sentences.stop(JSONValue.parse(#"{"reason_code": "not_permitted", "reason": "x"}"#),
                             drive: "Working SSD").contains("Working SSD"), "a stop that macOS made")
        // A stopped run with a code of no sentence of its own is said as its failure.
        check(Sentences.stop(JSONValue.parse(#"{"reason_code": "verify_failed", "reason": "x"}"#),
                             drive: "GEKO 1-1") == t("failure.ui.verify_failed"), "a stop with no sentence")
        check(Sentences.stop(JSONValue.parse(#"{"reason_code": "", "reason": "An English reason"}"#),
                             drive: "GEKO 1-1") == t("failure.ui.unknown"), "a stop with no code")
        // One file: its word, an older run's file with none, and nothing at all.
        check(FileFailure.key(code: "read_failed", reason: "x") == "done.failure.read_failed", "file read")
        check(FileFailure.key(code: "", reason: "[Errno 5] Input/output error") == "failure.ui.file_unknown",
              "an older run's file")
        check(FileFailure.key(code: "weird", reason: "") == "failure.ui.file_unknown", "a file, new word")
        check(FileFailure.key(code: "", reason: "").isEmpty, "a file with nothing to say")
        // The app's own Python that did not start: its technical details name the file and
        // keep the end of standard error; other errors add nothing (decision 58).
        let own = JSONValue.parse(#"{"python": "/A/muninn-engine", "stderr": "one\n\ntwo\n"}"#)
        check(Failures.technical(code: "own_python", message: "m", details: own)
              == "own_python\nm\npython: /A/muninn-engine\none\ntwo", "own_python technical details")
        check(Failures.technical(code: "internal", message: "m", details: own) == "internal\nm",
              "technical details of another error")
        // "Report a problem" opens the form with every field encoded, and a long report cut,
        // keeping the sentence, the code and the end of standard error.
        let long = JSONValue.parse(#"{"python": "/A/muninn-engine", "stderr": ""# + String(repeating: "x", count: 150)
                                   + String(repeating: "\\n" + String(repeating: "y", count: 150), count: 11)
                                   + #"\nModuleNotFoundError: No module named 'encodings' & + = é"}"#)
        let filled = Report.fields(failure: (sentence: t("failure.ui.own_python"), code: "own_python",
                                             message: "The Python inside the app did not start: exit status 1",
                                             details: long))
        let url = Report.url(fields: filled)
        let back = URLComponents(url: url, resolvingAgainstBaseURL: false)?.queryItems ?? []
        func field(_ name: String) -> String { back.first { $0.name == name }?.value ?? "" }
        check(url.absoluteString.hasPrefix(Report.form + "?template=bug_report.yml&"), "report form: \(url)")
        check(!url.absoluteString.contains(" ") && !url.absoluteString.contains("+")
              && !url.absoluteString.contains("é"), "report: everything encoded")
        check(field("version") == filled["version"] && field("macos").hasPrefix("macOS ")
              && (field("mac").hasSuffix(", arm64") || field("mac").hasSuffix(", x86_64")),
              "report: the Mac: \(field("version")), \(field("macos")), \(field("mac"))")
        let message = field("message")
        check(message == filled["message"] && message.count <= Report.limit, "report: \(message.count) characters")
        check(message.hasPrefix(t("failure.ui.own_python") + "\n\n" + t("failure.ui.details") + ":\nown_python\n")
              && message.hasSuffix("No module named 'encodings' & + = é"), "report: what is kept")
        check(Report.fields(failure: nil)["message"] == nil, "report from the menu: no message")
        // Every sentence exists in every language, with no value left out, and
        // the language chosen in Muninn wins over the one of macOS.
        let keys = Set(cases.map(\.2) + ["failure.ui.file_unknown", "failure.ui.eject", "failure.ui.move",
                                          "failure.ui.auto_open", "failure.ui.details", "failure.title",
                                          "report.button", "report.menu", "common.open_privacy",
                                          "stop.not_permitted", "failure.history.title",
                                          "failure.history.new", "settings.data.show", "settings.data.old_name"])
        let folder = "/Users/you/Documents/Photos"
        var english: [String: String] = [:]
        for language in ["en", "fr", "es", "de", "ja", "zh-Hans", "pt-BR"] {
            L10n.shared.language = language
            for key in keys.sorted() {
                let said = t(key, ["folder": folder, "drive": "Working SSD"])
                // A word between braces that a value should have filled ({current_filename}
                // is meant: it is the word a name has to keep).
                let unfilled = ["{drive}", "{n}", "{reason}", "{folder}", "{from}", "{to}"].contains(where: said.contains)
                check(!said.isEmpty && said != key && !unfilled, "\(key) in \(language): \(said)")
                if key == "failure.ui.not_permitted" {
                    check(said.contains(folder), "\(key) in \(language) names the folder: \(said)")
                }
                // The name of the old folder: one the engine and the Finder take as it is.
                if key == "settings.data.old_name" {
                    check(said.hasPrefix("PTLMuninn") && said != "PTLMuninn" && !said.contains("/")
                          && !said.contains(":") && said.trimmingCharacters(in: .whitespaces) == said,
                          "\(key) in \(language) is a folder name: \(said)")
                }
                if language == "en" { english[key] = said }
                else if ["failure.ui.unknown", "failure.ui.config", "failure.ui.card_missing", "failure.ui.not_permitted",
                          "failure.ui.not_permitted_any", "common.open_privacy", "failure.ui.history",
                          "failure.history.title", "settings.data.old_name"].contains(key) {
                    check(said != english[key], "\(key) in \(language) is the English")
                }
            }
        }
        L10n.shared.language = chosen
        print(failures.isEmpty ? "failure check: \(count) checks passed"
                               : "failure check: \(failures.count) of \(count) checks failed")
        for f in failures { print("  failed: \(f)") }
        return failures.isEmpty ? 0 : 1
    }

    private static func check(_ ok: Bool, _ what: String) {
        count += 1
        if !ok { failures.append(what) }
    }
}
