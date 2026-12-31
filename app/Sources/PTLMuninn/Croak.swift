import AppKit

/// "Croa croa" when a card is done (decision 62): heard from across the room, so it is a
/// promise. It comes only when every file of the import, and of the copy of the card that
/// followed it, was copied and checked. A run that failed, even for one file, or that was
/// stopped, stays silent, and so does a card with something on it that could not be read:
/// silence means "come and look".
@MainActor
final class Croak {
    static let file = "raven-croak.wav"
    static let onKey = "croaks"

    /// Whether these runs (the import, then the copy that followed it, either may be null)
    /// earned it: each one complete, with nothing failed and nothing left. `safe` is what the
    /// engine says of the card after them. A file it could not read never enters a run, so no
    /// run counts it as failed: only this answer names it.
    nonisolated static func earned(by runs: [JSONValue], safe: JSONValue) -> Bool {
        let runs = runs.filter { !$0.isNull }
        return !runs.isEmpty && runs.allSatisfy {
            $0["state"].string == "completed" && $0["failed"].int == 0 && $0["left"].int == 0
        } && safe["counts"]["unreadable"].int == 0
            && !safe["why"].array.contains { $0["code"].string == "unreadable" }
    }

    /// The person's choice, in this app's own defaults. On until they turn it off.
    static func isOn(in store: UserDefaults = .standard) -> Bool {
        store.object(forKey: onKey) as? Bool ?? true
    }

    static func set(_ on: Bool, in store: UserDefaults = .standard) { store.set(on, forKey: onKey) }

    /// Kept here: a sound nobody holds stops at once.
    private let sound = Assets.url(Croak.file).flatMap { NSSound(contentsOf: $0, byReference: false) }

    var length: TimeInterval { sound?.duration ?? 0 }

    @discardableResult
    func play(volume: Float = 1) -> Bool {
        guard let sound else { return false }
        sound.stop()
        sound.volume = volume
        return sound.play()
    }
}
