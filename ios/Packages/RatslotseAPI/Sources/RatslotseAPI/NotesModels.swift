import Foundation
import LocalAuthentication
import Security

// Verschlüsselte Notizen (`/api/notes`, Plan `docs/plan-notizen-app.md`).
// Der Server kennt nur Blobs; die Felder unten sind genau die des Vertrags
// (`NoteKeysState`, `NoteEntry`, `NoteList` in `api/openapi.json`).

/// Seit 11/2026 sind Passphrase und Notfall-Code freiwillig: Notizen lassen
/// sich allein mit einem Passkey einrichten (WebAuthn-PRF). Dann sind beide
/// Verpackungen `nil`, und der Datenschlüssel steckt nur in
/// `NoteKeysState.passkeys` (`Passkeys.swift`).
public struct NoteKeys: Codable, Sendable, Equatable {
    public let keyVersion: Int
    public let kdf: String
    public let iterations: Int
    public let salt: String
    public let wrappedPassphrase: String?
    public let wrappedRecovery: String?
    public let updatedAt: String

    enum CodingKeys: String, CodingKey {
        case kdf, iterations, salt
        case keyVersion = "key_version"
        case wrappedPassphrase = "wrapped_passphrase"
        case wrappedRecovery = "wrapped_recovery"
        case updatedAt = "updated_at"
    }
}

/// Ein Passkey als Schlüssel zu den Notizen: Kennung (Base64url), das Salz,
/// zu dem er über PRF sein Geheimnis liefert, und der damit verpackte
/// Datenschlüssel. Anmelde-Passkeys tragen das feste `Passkeys.loginSaltB64`.
public struct NotePasskey: Codable, Sendable, Equatable {
    public let id: Int
    public let credentialId: String
    public let prfSalt: String
    public let wrappedKey: String
    public let label: String
    public let createdAt: String

    enum CodingKeys: String, CodingKey {
        case id, label
        case credentialId = "credential_id"
        case prfSalt = "prf_salt"
        case wrappedKey = "wrapped_key"
        case createdAt = "created_at"
    }
}

public struct NoteKeysState: Codable, Sendable, Equatable {
    public let configured: Bool
    public let keys: NoteKeys?
    /// Optional, weil ältere Server das Feld nicht schicken.
    public let passkeys: [NotePasskey]?
}

public struct NoteEntry: Codable, Sendable, Equatable {
    public let targetKind: String
    public let targetKey: String
    /// The key the text was sealed for: an item may have another number by now
    /// than when the note was written. Older servers leave it out.
    public let sealedKey: String?
    public let kind: String
    public let iv: String
    public let ciphertext: String
    public let keyVersion: Int
    public let version: Int
    public let updatedAt: String
    /// Nur in der Liste aller Notizen: wozu sie gehört, in Worten.
    public let target: NoteTarget?

    enum CodingKeys: String, CodingKey {
        case kind, iv, ciphertext, version, target
        case targetKind = "target_kind"
        case targetKey = "target_key"
        case sealedKey = "sealed_key"
        case keyVersion = "key_version"
        case updatedAt = "updated_at"
    }

    /// The note, opened — `nil` if this key does not open it. `asked`: the
    /// target the app wanted; whoever knows it does not go by the answer.
    ///
    /// `sealedKey` is the server's word and counts only within the same
    /// session: an item may move in its agenda, a note never to another session
    /// or decision (as on the web, `lib/notizen.ts::noteAad`).
    public func document(dk: Data, asked: (kind: String, key: String)? = nil) -> NoteDocument? {
        let target = asked ?? (targetKind, targetKey)
        let place = { (key: String) in key.prefix { $0 != "|" } }
        let sealed = sealedKey.flatMap { place($0) == place(target.key) ? $0 : nil } ?? target.key
        return NotesCrypto.decrypt(iv: iv, ciphertext: ciphertext, dk: dk,
                                   aad: NotesCrypto.aad(targetKind: target.kind, targetKey: sealed, kind: kind))
            .flatMap { try? JSONDecoder().decode(NoteDocument.self, from: $0) }
    }
}

/// Titel, Gremium und Datum des Punkts oder Beschlusses einer Notiz
/// (`NoteTarget` im Vertrag) — öffentliche Ratsdaten.
public struct NoteTarget: Codable, Sendable, Equatable {
    public let title: String
    public let committee: String?
    public let sessionDate: String?

    enum CodingKeys: String, CodingKey {
        case title, committee
        case sessionDate = "session_date"
    }
}

public struct NoteList: Codable, Sendable {
    public let notes: [NoteEntry]
}

/// Was die App beim Speichern schickt (`NoteIn` im Backend).
public struct NoteUpload: Encodable, Sendable {
    public let iv: String
    public let ciphertext: String
    public let key_version: Int
    public let version: Int
    /// The item's title as the council's system has it: if the agenda was
    /// renumbered since the page was loaded, the server finds the item by it.
    public let title: String?

    public init(iv: String, ciphertext: String, keyVersion: Int, version: Int, title: String? = nil) {
        self.iv = iv
        self.ciphertext = ciphertext
        self.key_version = keyVersion
        self.version = version
        self.title = title
    }
}

/// Neue Passphrase (`NoteKeysIn` ohne `wrapped_recovery`).
public struct NoteKeysRewrap: Encodable, Sendable {
    public let key_version: Int
    public let kdf: String
    public let iterations: Int
    public let salt: String
    public let wrapped_passphrase: String

    public init(keyVersion: Int, iterations: Int, salt: String, wrappedPassphrase: String) {
        key_version = keyVersion
        kdf = NotesCrypto.kdf
        self.iterations = iterations
        self.salt = salt
        wrapped_passphrase = wrappedPassphrase
    }
}

/// A new emergency code (`PUT /api/notes/keys/recovery`, `RecoveryIn`): the
/// data key wrapped with the code — the code itself never leaves the device.
public struct NoteRecoveryUpdate: Encodable, Sendable {
    public let key_version: Int
    public let wrapped_recovery: String

    public init(keyVersion: Int, wrappedRecovery: String) {
        key_version = keyVersion
        wrapped_recovery = wrappedRecovery
    }
}

/// Starting over (`DELETE /api/notes/keys`): how many notes went with it.
public struct NotesDeleted: Decodable, Sendable, Equatable {
    public let deleted: Int
}

/// Das Dokument einer Notiz. Kodiert genau wie `JSON.stringify({ text })` im
/// Web — die Schlüssel sind dieselben, die Reihenfolge spielt beim Lesen keine Rolle.
public struct NoteDocument: Codable, Sendable, Hashable {
    public var text: String
    /// Only in a transcript („Mein Mitschrieb"): what happened to the item, as
    /// its owner saw it — accepted, rejected, postponed, noted. Never the
    /// official result.
    public var outcome: String?

    public init(text: String, outcome: String? = nil) {
        self.text = text
        self.outcome = outcome
    }

    public var isEmpty: Bool {
        outcome == nil && text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
    }
}

/// The data key and the version the server gave it. The two belong together:
/// after „Neu anfangen" elsewhere the server has a new key under a higher
/// version, and what this device sealed with the old one nobody could open.
public struct NoteDataKey: Sendable, Equatable {
    public let key: Data
    public let version: Int

    public init(key: Data, version: Int) {
        self.key = key
        self.version = version
    }

    /// In the keychain: the 32 bytes of the key, then the version (big
    /// endian). Entries from before 23.12.2026 have the key only: version 0,
    /// which fits no key of the server's. Counted as 1, a key from before
    /// „Neu anfangen" passed for the new one — both were version 1 then.
    public var stored: Data { key + withUnsafeBytes(of: UInt64(version).bigEndian) { Data($0) } }

    public init?(stored: Data) {
        guard stored.count == 32 || stored.count == 40 else { return nil }
        let bytes = Data(stored)
        key = bytes.prefix(32)
        version = bytes.count == 32 ? 0 : Int(bytes.suffix(8).reduce(UInt64(0)) { $0 << 8 | UInt64($1) })
    }
}

/// Der entsperrte Datenschlüssel in der Keychain — nur auf diesem Gerät, nie
/// in iCloud oder im Backup, und seit 12/2026 **nur hinter Face ID, Touch ID
/// oder dem Gerätecode** (`.userPresence`).
///
/// Warum: Bis dahin lag er offen im Schlüsselbund, sobald „Auf diesem Gerät
/// merken" an war — wer das entsperrte iPhone in der Hand hielt, las die
/// Notizen. Dagegen half nur der Knopf „Sperren". Tim (04.12.2026): „Das
/// Sperren sollte automatisch passieren." Jetzt sperrt die App von selbst
/// (`AppModel.notesWentToBackground`), und Öffnen ist ein Blick aufs Gerät.
public struct NoteKeyVault: Sendable {
    private let service: String

    public init(service: String = "de.ratslotse.app.notes") {
        self.service = service
    }

    /// Was auf dem Gerät liegt — ermittelt, ohne nach Face ID zu fragen.
    public enum Stand: Sendable, Equatable {
        case none
        /// Aus der Zeit vor 12/2026: offen lesbar, wird beim nächsten Öffnen
        /// hinter Face ID verlegt.
        case legacy
        case protected
    }

    private func query(_ owner: Int) -> [String: Any] {
        [kSecClass as String: kSecClassGenericPassword,
         kSecAttrService as String: service,
         kSecAttrAccount as String: "konto:\(owner)"]
    }

    private func read(_ owner: Int, context: LAContext) -> (OSStatus, Data?) {
        var q = query(owner)
        q[kSecReturnData as String] = true
        q[kSecMatchLimit as String] = kSecMatchLimitOne
        q[kSecUseAuthenticationContext as String] = context
        var result: CFTypeRef?
        let status = SecItemCopyMatching(q as CFDictionary, &result)
        return (status, result as? Data)
    }

    public func stand(owner: Int) -> Stand {
        let context = LAContext()
        context.interactionNotAllowed = true
        switch read(owner, context: context).0 {
        case errSecSuccess: return .legacy
        case errSecInteractionNotAllowed: return .protected
        default: return .none
        }
    }

    /// Nur einen alten, offen liegenden Schlüssel — ohne Rückfrage.
    public func loadLegacy(owner: Int) -> NoteDataKey? {
        let context = LAContext()
        context.interactionNotAllowed = true
        let (status, data) = read(owner, context: context)
        return status == errSecSuccess ? data.flatMap(NoteDataKey.init(stored:)) : nil
    }

    /// Fragt nach Face ID, Touch ID oder dem Gerätecode. **Blockiert** bis zur
    /// Antwort — nicht auf dem Haupt-Thread aufrufen.
    public func load(owner: Int, reason: String) -> NoteDataKey? {
        let context = LAContext()
        context.localizedReason = reason
        let (status, data) = read(owner, context: context)
        return status == errSecSuccess ? data.flatMap(NoteDataKey.init(stored:)) : nil
    }

    /// `false`, wenn das Gerät keinen Code hat — dann bleibt der Schlüssel nur
    /// bis zum nächsten automatischen Sperren im Speicher.
    @discardableResult
    public func save(_ dk: NoteDataKey, owner: Int) -> Bool {
        let q = query(owner)
        SecItemDelete(q as CFDictionary)
        guard let access = SecAccessControlCreateWithFlags(
            nil, kSecAttrAccessibleWhenPasscodeSetThisDeviceOnly, .userPresence, nil) else { return false }
        var insert = q
        insert[kSecValueData as String] = dk.stored
        insert[kSecAttrAccessControl as String] = access
        insert[kSecAttrSynchronizable as String] = false
        return SecItemAdd(insert as CFDictionary, nil) == errSecSuccess
    }

    /// Ohne `owner`: alle Notiz-Schlüssel dieses Geräts (Abmelden, Konto löschen).
    public func delete(owner: Int? = nil) {
        var q: [String: Any] = [kSecClass as String: kSecClassGenericPassword, kSecAttrService as String: service]
        if let owner { q[kSecAttrAccount as String] = "konto:\(owner)" }
        SecItemDelete(q as CFDictionary)
    }
}
