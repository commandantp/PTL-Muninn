import Foundation
import IOKit.pwr_mgt

/// Keeps the Mac from going to sleep by itself while files are copied or compared
/// (decision 63). The screen turns off as usual, and closing the lid still puts the Mac to
/// sleep. It is let go as soon as the work ends, however it ends.
@MainActor
final class Awake {
    /// What `pmset -g assertions` shows beside the app's name.
    nonisolated static let reason = "Copying or checking files from a memory card"

    /// How macOS is asked, and told that it is over. A double takes their place in the check.
    private let begin: () -> NSObjectProtocol
    private let end: (NSObjectProtocol) -> Void
    private var activity: NSObjectProtocol?
    /// The works going on. The copy that follows an import by itself runs inside it, so the
    /// Mac has no moment to fall asleep between the two.
    private(set) var works = 0

    init(begin: @escaping () -> NSObjectProtocol = {
             ProcessInfo.processInfo.beginActivity(options: .userInitiated, reason: Awake.reason)
         },
         end: @escaping (NSObjectProtocol) -> Void = { ProcessInfo.processInfo.endActivity($0) }) {
        self.begin = begin
        self.end = end
    }

    func hold() {
        works += 1
        if activity == nil { activity = begin() }
    }

    func letGo() {
        works = max(works - 1, 0)
        guard works == 0, let held = activity else { return }
        activity = nil
        end(held)
    }
}

/// `PTLMuninn --awake-check`: asked once and let go once, and what macOS itself says of it.
/// It opens no window and writes nothing.
@MainActor
enum AwakeCheck {
    static func run() -> Int32 {
        var passed = 0, failed = 0
        func check(_ what: String, _ ok: Bool) {
            if ok { passed += 1 } else { failed += 1; print("NOT OK: \(what)") }
        }

        var begun = 0, ended = 0
        let counted = Awake(begin: { begun += 1; return NSObject() }, end: { _ in ended += 1 })
        check("nothing is asked before a copy", begun == 0)
        counted.hold()
        check("asked as the import starts", begun == 1 && ended == 0)
        counted.hold()
        counted.letGo()
        check("one request for the import and the copy after it", begun == 1 && ended == 0 && counted.works == 1)
        counted.letGo()
        check("let go at the end", ended == 1 && counted.works == 0)
        counted.letGo()
        check("let go once only", ended == 1 && counted.works == 0)
        counted.hold()
        counted.letGo()
        check("asked again for the next card", begun == 2 && ended == 2)

        let real = Awake()
        check("macOS holds nothing for us at rest", settled { $0.isEmpty })
        real.hold()
        check("macOS keeps the Mac awake, and lets the screen turn off (\(held()))",
              settled { $0 == ["PreventUserIdleSystemSleep"] })
        real.letGo()
        check("macOS may put the Mac to sleep again (\(held()))", settled { $0.isEmpty })

        print("awake check: \(passed) passed, \(failed) failed")
        return failed == 0 ? 0 : 1
    }

    /// macOS writes its list a moment later: two seconds are given to it.
    private static func settled(_ expected: ([String]) -> Bool) -> Bool {
        for _ in 0..<40 {
            if expected(held()) { return true }
            Thread.sleep(forTimeInterval: 0.05)
        }
        return false
    }

    /// What this process keeps from happening, in macOS's own words.
    private static func held() -> [String] {
        var list: Unmanaged<CFDictionary>?
        guard IOPMCopyAssertionsByProcess(&list) == kIOReturnSuccess,
              let all = (list?.takeRetainedValue() as NSDictionary?) as? [NSNumber: [[String: Any]]]
        else { return [] }
        return (all[NSNumber(value: getpid())] ?? [])
            .filter { $0["AssertName"] as? String == Awake.reason }
            .compactMap { $0["AssertType"] as? String }
    }
}
