import Foundation
import RatslotseAPI

/// Text the server has not confirmed yet, sealed with the data key and kept on
/// the device — the counterpart of `web/frontend/lib/note-pending.ts`. In the
/// council hall without a network, with the app closed by iOS or a question
/// left open, the last sentence existed only in memory until 23.12.2026.
///
/// Signing out and „Neu anfangen" delete it, an expired session does not.
struct NotePending: Codable, Equatable {
    let iv: String
    let ciphertext: String
    /// The version of the note this text was written on.
    let base: Int
    let keyVersion: Int

    private static let prefix = "ratslotse.notiz-offen."

    /// One place per account and target.
    static func key(owner: Int, target: String) -> String { "\(prefix)\(owner)|\(target)" }

    static func read(_ key: String, from defaults: UserDefaults) -> NotePending? {
        defaults.data(forKey: key).flatMap { try? JSONDecoder().decode(NotePending.self, from: $0) }
    }

    func write(_ key: String, to defaults: UserDefaults) {
        if let data = try? JSONEncoder().encode(self) { defaults.set(data, forKey: key) }
    }

    static func clear(owner: Int, in defaults: UserDefaults) {
        for key in defaults.dictionaryRepresentation().keys where key.hasPrefix("\(prefix)\(owner)|") {
            defaults.removeObject(forKey: key)
        }
    }
}
