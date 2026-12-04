import RatslotseAPI
import RatslotseDesign
import SwiftUI

/// „Notizen" in the account (feature `notizen`): the keys to one's own notes —
/// passkeys, emergency code, passphrase — plus export, lock and starting over.
/// The same card as `components/notiz/notizen-verwalten.tsx` on the web;
/// until 12/2026 the app could only use the notes, not manage them.
///
/// **Nothing here leaves the device unencrypted.** Every step that needs the
/// data key gets it from the unlocked session, a notes passkey or the old
/// passphrase — and sends back only new wrappings of it.
struct NotesManagementView: View {
    let model: AppModel
    @Environment(\.dismiss) private var dismiss

    @State private var state: NoteKeysState?
    @State private var loadError: String?
    @State private var oldPassphrase = ""
    @State private var newPassphrase = ""
    @State private var busy = false
    @State private var message: String?
    @State private var code: String?
    @State private var resetOpen = false
    @State private var export: URL?

    private static let minPassphrase = 10

    var body: some View {
        NavigationStack {
            VStack(spacing: 0) {
                RatsSheetHeader("Notizen", leadingTitle: "Fertig", leadingAction: { dismiss() })
                ScrollView {
                    VStack(alignment: .leading, spacing: 18) {
                        RatsModalIntro(
                            kicker: "Verschlüsselt",
                            title: "Deine Notizen",
                            message: "Sie werden auf deinem Gerät verschlüsselt. Hier verwaltest du die Schlüssel dazu.",
                            symbol: .lock
                        )
                        if let state, state.configured, let keys = state.keys {
                            if needsOld(keys) {
                                // Once, not at every panel: every change below
                                // needs the data key, and without the session
                                // or a passkey only the old passphrase opens it.
                                VStack(alignment: .leading, spacing: 6) {
                                    Text("Zum Ändern brauchst du deine bisherige Passphrase.")
                                        .font(RatsFont.body(13))
                                        .foregroundStyle(RatsColor.secondary)
                                    oldPassphraseField
                                }
                            }
                            passkeysPanel(state, keys: keys)
                            codePanel(keys)
                            passphrasePanel(keys)
                            actionsPanel(state)
                            resetPanel
                        } else if state != nil {
                            Text("Noch nicht eingerichtet. Das geht an jedem Tagesordnungspunkt und Beschluss unter „Meine Notiz“.")
                                .font(RatsFont.body(14))
                                .foregroundStyle(RatsColor.secondary)
                                .fixedSize(horizontal: false, vertical: true)
                        } else if let loadError {
                            ErrorCard(message: loadError) { Task { await load() } }
                        } else {
                            ProgressView().tint(RatsColor.primary).frame(maxWidth: .infinity)
                        }
                        if let message {
                            Text(message)
                                .font(RatsFont.body(13))
                                .foregroundStyle(RatsColor.secondary)
                                .fixedSize(horizontal: false, vertical: true)
                                .accessibilityAddTraits(.updatesFrequently)
                        }
                    }
                    .frame(maxWidth: 560, alignment: .leading)
                    .padding(18)
                }
                .background(RatsColor.page)
            }
            .toolbar(.hidden, for: .navigationBar)
            .task { await load() }
        }
    }

    // MARK: Panels

    /// How many ways lead to the notes — the last one stays.
    private func ways(_ state: NoteKeysState, _ keys: NoteKeys) -> Int {
        (state.passkeys?.count ?? 0) + (keys.wrappedPassphrase == nil ? 0 : 1) + (keys.wrappedRecovery == nil ? 0 : 1)
    }

    private func passkeysPanel(_ state: NoteKeysState, keys: NoteKeys) -> some View {
        let passkeys = state.passkeys ?? []
        return RatsSectionPanel("Passkeys", symbol: .key) {
            if passkeys.isEmpty {
                Text("Noch keiner. Mit einem Passkey entsperrst du deine Notizen per Face ID, Touch ID oder Gerätecode.")
                    .font(RatsFont.body(13))
                    .foregroundStyle(RatsColor.secondary)
                    .fixedSize(horizontal: false, vertical: true)
            }
            ForEach(passkeys, id: \.id) { p in
                HStack(spacing: 12) {
                    VStack(alignment: .leading, spacing: 2) {
                        Text(p.label.isEmpty ? "Passkey" : p.label)
                            .font(RatsFont.body(14, weight: .semibold))
                            .foregroundStyle(RatsColor.text)
                        Text("Seit \(RatsDate.short(p.createdAt) ?? String(p.createdAt.prefix(10)))")
                            .font(RatsFont.body(12))
                            .foregroundStyle(RatsColor.secondary)
                    }
                    Spacer(minLength: 8)
                    Button("Entfernen") { step { try await removePasskey(p) } }
                        .font(RatsFont.body(13, weight: .medium))
                        .foregroundStyle(ways(state, keys) <= 1 ? RatsColor.muted : RatsColor.danger)
                        .disabled(busy || ways(state, keys) <= 1)
                        .frame(minHeight: 44)
                        .accessibilityHint(ways(state, keys) <= 1 ? "Der letzte Schlüssel zu deinen Notizen bleibt." : "")
                }
                if p.id != passkeys.last?.id { Divider().overlay(RatsColor.separator) }
            }
            if model.passkeysEnabled && PasskeyAuthenticator.supportsPRF {
                Button { step { try await addPasskey(keys) } } label: {
                    RatsLabel(busy ? "Wartet auf den Passkey …" : "Passkey hinzufügen", .key)
                        .frame(maxWidth: .infinity)
                }
                .buttonStyle(SecondaryButtonStyle())
                .disabled(busy || (needsOld(keys) && oldPassphrase.isEmpty))
            }
        }
    }

    private func codePanel(_ keys: NoteKeys) -> some View {
        RatsSectionPanel("Notfall-Code", symbol: .shieldCheck) {
            Text(keys.wrappedRecovery == nil
                 ? "Freiwillig: ein Code zum Aufschreiben, falls alle Passkeys einmal weg sind."
                 : "Ist angelegt. Ein neuer ersetzt den alten.")
                .font(RatsFont.body(13))
                .foregroundStyle(RatsColor.secondary)
                .fixedSize(horizontal: false, vertical: true)
            if let shown = code {
                Text(shown)
                    .font(RatsFont.mono(15))
                    .foregroundStyle(RatsColor.text)
                    .textSelection(.enabled)
                    .multilineTextAlignment(.center)
                    .frame(maxWidth: .infinity)
                    .padding(12)
                    .background(RatsColor.stage, in: RoundedRectangle(cornerRadius: 12, style: .continuous))
                    .accessibilityLabel("Notfall-Code \(shown)")
                Text("Nur jetzt zu sehen. Schreib ihn auf.")
                    .font(RatsFont.body(12))
                    .foregroundStyle(RatsColor.secondary)
                Button("Fertig") { code = nil }
                    .buttonStyle(SecondaryButtonStyle())
            } else {
                Button(keys.wrappedRecovery == nil ? "Notfall-Code erstellen" : "Neuen Notfall-Code erzeugen") {
                    step { try await newRecoveryCode(keys) }
                }
                .buttonStyle(SecondaryButtonStyle())
                .disabled(busy || (needsOld(keys) && oldPassphrase.isEmpty))
            }
        }
    }

    private func passphrasePanel(_ keys: NoteKeys) -> some View {
        RatsSectionPanel(keys.wrappedPassphrase == nil ? "Passphrase (freiwillig)" : "Passphrase ändern",
                         symbol: .lock) {
            if keys.wrappedPassphrase == nil {
                Text("Ein Rückfall für Geräte, die keinen Passkey können.")
                    .font(RatsFont.body(13))
                    .foregroundStyle(RatsColor.secondary)
            }
            SecureField("Neue Passphrase (mindestens \(Self.minPassphrase) Zeichen)", text: $newPassphrase)
                .textContentType(.newPassword)
                .padding(10)
                .overlay(RoundedRectangle(cornerRadius: 10, style: .continuous).stroke(RatsColor.border))
            Button(busy ? "Rechnet …" : (keys.wrappedPassphrase == nil ? "Passphrase anlegen" : "Passphrase ändern")) {
                step { try await setPassphrase(keys) }
            }
            .buttonStyle(SecondaryButtonStyle())
            .disabled(busy || newPassphrase.count < Self.minPassphrase
                      || (needsOld(keys) && oldPassphrase.isEmpty))
        }
    }

    private func actionsPanel(_ state: NoteKeysState) -> some View {
        RatsSectionPanel("Auf diesem Gerät", symbol: .fileText) {
            if let export {
                ShareLink(item: export) {
                    RatsLabel("Datei teilen oder sichern", .download)
                        .frame(maxWidth: .infinity)
                }
                .buttonStyle(PrimaryButtonStyle())
            } else {
                Button { step { try await exportAll() } } label: {
                    RatsLabel("Alle Notizen exportieren", .download)
                        .frame(maxWidth: .infinity)
                }
                .buttonStyle(SecondaryButtonStyle())
                .disabled(busy)
            }
            Button("Auf diesem Gerät sperren") {
                model.lockNotes()
                message = "Auf diesem Gerät gesperrt."
            }
            .buttonStyle(SecondaryButtonStyle())
            .disabled(model.notesKey == nil)
        }
    }

    /// Starting over opens in place — no dialog (Tim's rule for the app:
    /// controls unfold at the card, 24.11.2026).
    private var resetPanel: some View {
        VStack(alignment: .leading, spacing: 10) {
            if !resetOpen {
                Button("Neu anfangen …") { resetOpen = true }
                    .font(RatsFont.body(14, weight: .medium))
                    .foregroundStyle(RatsColor.danger)
                    .frame(minHeight: 44)
            } else {
                Text("Löscht alle Notizen und alle Schlüssel. Das lässt sich nicht rückgängig machen — gedacht für den Fall, dass kein Weg mehr zu den Notizen führt.")
                    .font(RatsFont.body(13))
                    .foregroundStyle(RatsColor.text)
                    .fixedSize(horizontal: false, vertical: true)
                HStack(spacing: 10) {
                    Button("Alles löschen") { step { try await resetAll() } }
                        .buttonStyle(SignalButtonStyle())
                        .disabled(busy)
                    Button("Abbrechen") { resetOpen = false }
                        .buttonStyle(SecondaryButtonStyle())
                }
            }
        }
        .padding(.top, 4)
    }

    private var oldPassphraseField: some View {
        SecureField("Bisherige Notiz-Passphrase", text: $oldPassphrase)
            .textContentType(.password)
            .padding(10)
            .overlay(RoundedRectangle(cornerRadius: 10, style: .continuous).stroke(RatsColor.border))
    }

    // MARK: The data key

    /// Can a notes passkey hand out the data key here? Then no passphrase is
    /// asked for.
    private func passkeyWay(_ state: NoteKeysState?) -> Bool {
        model.passkeysEnabled && PasskeyAuthenticator.supportsPRF && !(state?.passkeys ?? []).isEmpty
    }

    /// Is the old passphrase the only way to the data key here? Not while
    /// the notes are open in this session, and not with a notes passkey.
    private func needsOld(_ keys: NoteKeys) -> Bool {
        model.notesKey == nil && keys.wrappedPassphrase != nil && !passkeyWay(state)
    }

    /// The data key for a change: the unlocked session first, then a notes
    /// passkey, then the old passphrase.
    private func dataKey(_ keys: NoteKeys) async throws -> Data {
        if let dk = model.notesKey { return dk }
        if passkeyWay(state), let passkeys = state?.passkeys {
            return try await model.unlockNotesWithPasskey(passkeys)
        }
        guard let wrapped = keys.wrappedPassphrase, !oldPassphrase.isEmpty else {
            throw NotesManagementError("Bitte zuerst die bisherige Passphrase eingeben.")
        }
        let (p, salt, iterations) = (oldPassphrase, keys.salt, keys.iterations)
        let dk: Data? = await Task.detached {
            NotesCrypto.unlock(passphrase: p, salt: salt, iterations: iterations, wrappedPassphrase: wrapped)
        }.value
        guard let dk else { throw NotesManagementError("Die bisherige Passphrase passt nicht.") }
        return dk
    }

    // MARK: Steps

    /// One step with a busy state and a sentence; a cancelled passkey is no error.
    private func step(_ work: @escaping () async throws -> Void) {
        busy = true
        message = nil
        Task {
            defer { busy = false }
            do { try await work() } catch let e as NotesManagementError {
                message = e.text
            } catch {
                message = PasskeyError.message(for: error)
            }
        }
    }

    private func load() async {
        do {
            let loaded: NoteKeysState = try await model.api.get("/api/notes/keys")
            state = loaded
            loadError = nil
        } catch {
            loadError = error.localizedDescription
        }
    }

    private func removePasskey(_ p: NotePasskey) async throws {
        let next: NoteKeysState = try await model.api.sendWithoutBody("/api/notes/passkeys/\(p.id)", method: .delete)
        state = next
        message = "Passkey entfernt."
    }

    private func addPasskey(_ keys: NoteKeys) async throws {
        let dk = try await dataKey(keys)
        guard let owner = model.user?.id else { return }
        let pending = try await model.obtainNotesPasskey(owner: owner)
        guard let wrap = NotePasskeyWrap(credentialId: pending.credentialId, dk: dk, kek: pending.kek,
                                         label: PasskeyAuthenticator.deviceLabel) else {
            throw NotesManagementError("Das hat nicht geklappt.")
        }
        let next: NoteKeysState = try await model.api.send("/api/notes/passkeys",
                                                          body: NotePasskeyAdd(wrap, keyVersion: keys.keyVersion))
        state = next
        oldPassphrase = ""
        message = "Passkey hinzugefügt."
    }

    private func newRecoveryCode(_ keys: NoteKeys) async throws {
        let dk = try await dataKey(keys)
        guard let salt = Data(base64Encoded: keys.salt) else { throw NotesManagementError("Das hat nicht geklappt.") }
        let raw = NotesCrypto.random(20)
        guard let wrapped = NotesCrypto.wrap(dk, kek: NotesCrypto.recoveryKek(raw, salt: salt)) else {
            throw NotesManagementError("Das hat nicht geklappt.")
        }
        let next: NoteKeysState = try await model.api.send(
            "/api/notes/keys/recovery", method: .put,
            body: NoteRecoveryUpdate(keyVersion: keys.keyVersion, wrappedRecovery: wrapped.base64EncodedString()))
        state = next
        oldPassphrase = ""
        code = NotesCrypto.encodeRecovery(raw)
    }

    private func setPassphrase(_ keys: NoteKeys) async throws {
        let dk = try await dataKey(keys)
        let (p, salt, iterations) = (newPassphrase, keys.salt, keys.iterations)
        let wrapped: String? = await Task.detached {
            NotesCrypto.rewrap(dk: dk, passphrase: p, salt: salt, iterations: iterations)
        }.value
        guard let wrapped else { throw NotesManagementError("Das hat nicht geklappt.") }
        let next: NoteKeysState = try await model.api.send(
            "/api/notes/keys", method: .put,
            body: NoteKeysRewrap(keyVersion: keys.keyVersion, iterations: iterations, salt: salt,
                                 wrappedPassphrase: wrapped))
        state = next
        let hadOne = keys.wrappedPassphrase != nil
        oldPassphrase = ""
        newPassphrase = ""
        message = hadOne
            ? "Neue Passphrase gilt. Deine Notizen und die übrigen Schlüssel bleiben, wie sie sind."
            : "Passphrase angelegt — für Geräte ohne Passkey."
    }

    /// All notes decrypted into one JSON file, the same shape as the web's
    /// download — then the share sheet decides where it goes.
    private func exportAll() async throws {
        guard let keys = state?.keys else { return }
        let dk = try await dataKey(keys)
        let list: NoteList = try await model.api.get("/api/notes")
        let rows: [NotesExportRow] = list.notes.map { n in
            let aad = NotesCrypto.aad(targetKind: n.targetKind, targetKey: n.targetKey, kind: n.kind)
            let text = NotesCrypto.decrypt(iv: n.iv, ciphertext: n.ciphertext, dk: dk, aad: aad)
                .flatMap { try? JSONDecoder().decode(NoteDocument.self, from: $0) }?.text
            let target = n.targetKind == "decision"
                ? "Beschluss \(n.targetKey)"
                : "Punkt \(n.targetKey.replacingOccurrences(of: "|", with: " · "))"
            return NotesExportRow(ziel: target, geaendert: n.updatedAt, text: text)
        }
        let encoder = JSONEncoder()
        encoder.outputFormatting = [.prettyPrinted, .withoutEscapingSlashes]
        let url = FileManager.default.temporaryDirectory.appendingPathComponent("ratslotse-notizen.json")
        try encoder.encode(rows).write(to: url, options: [.atomic, .completeFileProtection])
        export = url
        message = rows.count == 1 ? "Eine Notiz bereit." : "\(rows.count) Notizen bereit."
    }

    private func resetAll() async throws {
        let result: NotesDeleted = try await model.api.sendWithoutBody("/api/notes/keys", method: .delete)
        model.lockNotes()
        resetOpen = false
        state = nil
        await load()
        message = result.deleted == 1 ? "Eine Notiz gelöscht." : "\(result.deleted) Notizen gelöscht."
    }
}

private struct NotesManagementError: Error {
    let text: String
    init(_ text: String) { self.text = text }
}

private struct NotesExportRow: Encodable {
    let ziel: String
    let geaendert: String
    let text: String?
}
