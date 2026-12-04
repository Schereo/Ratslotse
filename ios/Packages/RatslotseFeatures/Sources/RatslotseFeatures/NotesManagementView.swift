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
    @State private var noteCount: Int?
    @State private var loadError: String?
    @State private var oldPassphrase = ""
    @State private var newPassphrase = ""
    @State private var busy = false
    @State private var message: String?
    @State private var code: String?
    @State private var open: Way?
    @State private var resetOpen = false
    @State private var export: URL?
    /// Export while only the old passphrase opens the data key: it unfolds
    /// at the row instead of failing.
    @State private var exportAsk = false

    private static let minPassphrase = 10

    /// The three ways to the notes; one unfolds at a time.
    enum Way: Hashable { case passkeys, code, passphrase }

    var body: some View {
        NavigationStack {
            VStack(spacing: 0) {
                RatsSheetHeader("Notizen", leadingTitle: "Fertig", leadingAction: { dismiss() })
                ScrollView {
                    VStack(alignment: .leading, spacing: 14) {
                        if let state, state.configured, let keys = state.keys {
                            board(state, keys: keys)
                            if let message { banner(message) }
                            waysCard(state, keys: keys)
                            deviceCard
                            resetPanel
                        } else if state != nil {
                            NotesBoard(
                                kicker: "Nur für dich",
                                title: "Noch keine Notizen",
                                lotti: .sleeping
                            ) {
                                Text("Einrichten geht an jedem Punkt und Beschluss, unter „Meine Notiz“.")
                                    .font(RatsFont.body(14))
                                    .foregroundStyle(RatsColor.bodyText)
                                    .fixedSize(horizontal: false, vertical: true)
                            }
                            if let message { banner(message) }
                        } else if let loadError {
                            ErrorCard(message: loadError) { Task { await load() } }
                        } else {
                            RatsLoadingState(message: "Notizen werden geladen")
                        }
                    }
                    .frame(maxWidth: 560, alignment: .leading)
                    .padding(18)
                    .animation(.easeOut(duration: 0.22), value: open)
                    .animation(.easeOut(duration: 0.22), value: resetOpen)
                    .animation(.easeOut(duration: 0.22), value: exportAsk)
                }
                .background(RatsColor.page)
            }
            .toolbar(.hidden, for: .navigationBar)
            .task { await load() }
        }
    }

    // MARK: The board

    /// The one number of the page — how many notes — and whether they are
    /// open on this device.
    private func board(_ state: NoteKeysState, keys: NoteKeys) -> some View {
        NotesBoard(kicker: "Nur für dich", title: "Deine Notizen", lotti: nil) {
            HStack(alignment: .lastTextBaseline, spacing: 12) {
                HStack(spacing: 7) {
                    Circle()
                        .fill(model.notesKey == nil ? RatsColor.muted : RatsColor.success)
                        .frame(width: 8, height: 8)
                    Text(model.notesKey == nil ? "Gesperrt" : "Offen auf diesem Gerät")
                        .font(RatsFont.body(13, weight: .semibold))
                        .foregroundStyle(RatsColor.bodyText)
                }
                .padding(.horizontal, 11)
                .padding(.vertical, 6)
                .background(Capsule().fill(RatsColor.card))
                .overlay(Capsule().stroke(RatsColor.boardBorder))
                Spacer(minLength: 0)
            }
        } trailing: {
            if let noteCount {
                VStack(alignment: .trailing, spacing: 0) {
                    Text("\(noteCount)")
                        .font(RatsFont.title(44))
                        .foregroundStyle(RatsColor.primary)
                        .monospacedDigit()
                    Text(noteCount == 1 ? "Notiz" : "Notizen")
                        .font(RatsFont.mono(10, weight: .semibold))
                        .foregroundStyle(RatsColor.secondary)
                }
                .accessibilityElement(children: .combine)
            }
        }
    }

    private func banner(_ text: String) -> some View {
        HStack(alignment: .firstTextBaseline, spacing: 8) {
            RatsIcon(.circleCheck, size: 13)
                .foregroundStyle(RatsColor.success)
            Text(text)
                .font(RatsFont.body(13, weight: .medium))
                .foregroundStyle(RatsColor.text)
                .fixedSize(horizontal: false, vertical: true)
            Spacer(minLength: 0)
        }
        .padding(.horizontal, 14)
        .padding(.vertical, 11)
        .background(RatsColor.successTint, in: RoundedRectangle(cornerRadius: 12, style: .continuous))
        .accessibilityAddTraits(.updatesFrequently)
        .transition(.opacity)
    }

    // MARK: The ways in

    /// How many ways lead to the notes — the last one stays.
    private func ways(_ state: NoteKeysState, _ keys: NoteKeys) -> Int {
        (state.passkeys?.count ?? 0) + (keys.wrappedPassphrase == nil ? 0 : 1) + (keys.wrappedRecovery == nil ? 0 : 1)
    }

    private func waysCard(_ state: NoteKeysState, keys: NoteKeys) -> some View {
        let passkeys = state.passkeys ?? []
        return VStack(alignment: .leading, spacing: 0) {
            MonoKicker("Wege zu deinen Notizen")
                .padding(.bottom, 6)
            wayRow(.passkeys, glyph: .key, title: "Passkeys", detail: "Face ID, Touch ID oder Gerätecode",
                   badge: passkeys.isEmpty ? .missing("Keiner") : .count(passkeys.count)) {
                passkeysDetail(state, keys: keys)
            }
            Rectangle().fill(RatsColor.separator).frame(height: 1)
            wayRow(.code, glyph: .shieldCheck, title: "Notfall-Code", detail: "Zum Aufschreiben",
                   badge: keys.wrappedRecovery == nil ? .missing("Keiner") : .done("Angelegt")) {
                codeDetail(keys)
            }
            Rectangle().fill(RatsColor.separator).frame(height: 1)
            wayRow(.passphrase, glyph: .lock, title: "Passphrase", detail: "Für Geräte ohne Passkey",
                   badge: keys.wrappedPassphrase == nil ? .missing("Keine") : .done("Gesetzt")) {
                passphraseDetail(keys)
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .ratsCard()
    }

    private enum Badge { case count(Int), done(String), missing(String) }

    private func wayRow<Detail: View>(_ way: Way, glyph: RatsGlyph, title: String, detail: String, badge: Badge,
                                      @ViewBuilder content: () -> Detail) -> some View {
        let isOpen = open == way
        return VStack(alignment: .leading, spacing: 0) {
            Button {
                open = isOpen ? nil : way
                if !isOpen { newPassphrase = "" }
            } label: {
                HStack(spacing: 12) {
                    RatsIcon(glyph, size: 15)
                        .foregroundStyle(RatsColor.primary)
                        .frame(width: 36, height: 36)
                        .background(RatsColor.primary.opacity(0.08),
                                    in: RoundedRectangle(cornerRadius: 10, style: .continuous))
                    VStack(alignment: .leading, spacing: 2) {
                        Text(title)
                            .font(RatsFont.body(15, weight: .semibold))
                            .foregroundStyle(RatsColor.text)
                        Text(detail)
                            .font(RatsFont.body(12))
                            .foregroundStyle(RatsColor.secondary)
                            .lineLimit(1)
                            .minimumScaleFactor(0.85)
                    }
                    Spacer(minLength: 6)
                    badgeView(badge)
                    RatsIcon(.chevronDown, size: 13)
                        .foregroundStyle(RatsColor.muted)
                        .rotationEffect(.degrees(isOpen ? 180 : 0))
                }
                .padding(.vertical, 12)
                .contentShape(Rectangle())
            }
            .buttonStyle(RatsPlainButtonStyle())
            .accessibilityHint(isOpen ? "Zuklappen" : "Aufklappen")
            if isOpen {
                VStack(alignment: .leading, spacing: 10) { content() }
                    .padding(.leading, 48)
                    .padding(.bottom, 14)
                    .transition(.opacity.combined(with: .move(edge: .top)))
            }
        }
    }

    @ViewBuilder
    private func badgeView(_ badge: Badge) -> some View {
        switch badge {
        case .count(let n):
            Text("\(n)")
                .font(RatsFont.body(12, weight: .bold))
                .foregroundStyle(RatsColor.primary)
                .frame(minWidth: 24, minHeight: 24)
                .background(Circle().fill(RatsColor.primary.opacity(0.1)))
        case .done(let text):
            HStack(spacing: 4) {
                RatsIcon(.check, size: 11)
                Text(text)
            }
            .font(RatsFont.body(11, weight: .semibold))
            .foregroundStyle(RatsColor.success)
            .padding(.horizontal, 8)
            .padding(.vertical, 4)
            .background(Capsule().fill(RatsColor.successTint))
        case .missing(let text):
            Text(text)
                .font(RatsFont.body(11, weight: .semibold))
                .foregroundStyle(RatsColor.muted)
                .padding(.horizontal, 8)
                .padding(.vertical, 4)
                .overlay(Capsule().strokeBorder(RatsColor.border, style: StrokeStyle(lineWidth: 1, dash: [3, 2])))
        }
    }

    /// Only where a change needs it and nothing else opens the data key —
    /// inside the row that is open, not as a form field above everything.
    @ViewBuilder
    private func oldPassphraseIfNeeded(_ keys: NoteKeys) -> some View {
        if needsOld(keys) { oldPassphraseField }
    }

    @ViewBuilder
    private func passkeysDetail(_ state: NoteKeysState, keys: NoteKeys) -> some View {
        let passkeys = state.passkeys ?? []
        ForEach(passkeys, id: \.id) { p in
            HStack(spacing: 10) {
                VStack(alignment: .leading, spacing: 1) {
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
                    .frame(minHeight: 40)
                    .accessibilityHint(ways(state, keys) <= 1 ? "Der letzte Weg zu deinen Notizen bleibt." : "")
            }
            .padding(.horizontal, 12)
            .padding(.vertical, 6)
            .background(RatsColor.stage, in: RoundedRectangle(cornerRadius: 10, style: .continuous))
        }
        if model.passkeysEnabled && PasskeyAuthenticator.supportsPRF {
            oldPassphraseIfNeeded(keys)
            Button { step { try await addPasskey(keys) } } label: {
                RatsLabel(busy ? "Wartet auf den Passkey …" : "Passkey hinzufügen", .plus)
                    .frame(maxWidth: .infinity)
            }
            .buttonStyle(SecondaryButtonStyle())
            .disabled(busy || (needsOld(keys) && oldPassphrase.isEmpty))
        }
    }

    @ViewBuilder
    private func codeDetail(_ keys: NoteKeys) -> some View {
        if let shown = code {
            Text(shown)
                .font(RatsFont.mono(15))
                .foregroundStyle(RatsColor.text)
                .textSelection(.enabled)
                .multilineTextAlignment(.center)
                .frame(maxWidth: .infinity)
                .padding(12)
                .background(RatsColor.stage, in: RoundedRectangle(cornerRadius: 10, style: .continuous))
                .overlay(RoundedRectangle(cornerRadius: 10, style: .continuous)
                    .strokeBorder(RatsColor.border, style: StrokeStyle(lineWidth: 1, dash: [4, 3])))
                .accessibilityLabel("Notfall-Code \(shown)")
            Text("Nur jetzt zu sehen. Schreib ihn auf.")
                .font(RatsFont.body(12, weight: .medium))
                .foregroundStyle(RatsColor.signalInk)
            Button("Aufgeschrieben") { code = nil }
                .buttonStyle(SecondaryButtonStyle())
        } else {
            oldPassphraseIfNeeded(keys)
            Button {
                step { try await newRecoveryCode(keys) }
            } label: {
                Text(keys.wrappedRecovery == nil ? "Notfall-Code erstellen" : "Neuen Code erzeugen")
                    .frame(maxWidth: .infinity)
            }
            .buttonStyle(SecondaryButtonStyle())
            .disabled(busy || (needsOld(keys) && oldPassphrase.isEmpty))
        }
    }

    @ViewBuilder
    private func passphraseDetail(_ keys: NoteKeys) -> some View {
        oldPassphraseIfNeeded(keys)
        SecureField(keys.wrappedPassphrase == nil ? "Passphrase (mindestens \(Self.minPassphrase) Zeichen)"
                                                  : "Neue Passphrase (mindestens \(Self.minPassphrase) Zeichen)",
                    text: $newPassphrase)
            .textContentType(.newPassword)
            .font(RatsFont.body(15))
            .padding(.horizontal, 12)
            .frame(minHeight: 44)
            .background(RatsColor.stage, in: RoundedRectangle(cornerRadius: 10, style: .continuous))
            .overlay(RoundedRectangle(cornerRadius: 10, style: .continuous).stroke(RatsColor.border))
        Button {
            step { try await setPassphrase(keys) }
        } label: {
            Text(busy ? "Rechnet …" : (keys.wrappedPassphrase == nil ? "Passphrase anlegen" : "Passphrase ändern"))
                .frame(maxWidth: .infinity)
        }
        .buttonStyle(SecondaryButtonStyle())
        .disabled(busy || newPassphrase.count < Self.minPassphrase
                  || (needsOld(keys) && oldPassphrase.isEmpty))
    }

    // MARK: This device

    private var deviceCard: some View {
        VStack(alignment: .leading, spacing: 0) {
            MonoKicker("Auf diesem Gerät")
                .padding(.bottom, 6)
            if let export {
                ShareLink(item: export) {
                    deviceRow(.download, "Datei teilen oder sichern", detail: "Alle Notizen als eine Datei",
                              tint: RatsColor.primary)
                }
                .buttonStyle(RatsPlainButtonStyle())
            } else {
                Button {
                    if let keys = state?.keys, needsOld(keys) {
                        exportAsk.toggle()
                    } else {
                        step { try await exportAll() }
                    }
                } label: {
                    deviceRow(.download, "Alle Notizen exportieren", detail: "Als Datei, zum Sichern",
                              tint: RatsColor.primary, chevron: exportAsk ? .chevronDown : .chevronRight)
                }
                .buttonStyle(RatsPlainButtonStyle())
                .disabled(busy)
                if exportAsk, let keys = state?.keys, needsOld(keys) {
                    VStack(alignment: .leading, spacing: 10) {
                        oldPassphraseField
                        Button { step { try await exportAll() } } label: {
                            Text(busy ? "Rechnet …" : "Exportieren").frame(maxWidth: .infinity)
                        }
                        .buttonStyle(SecondaryButtonStyle())
                        .disabled(busy || oldPassphrase.isEmpty)
                    }
                    .padding(.leading, 48)
                    .padding(.bottom, 14)
                    .transition(.opacity.combined(with: .move(edge: .top)))
                }
            }
            if model.notesKey != nil {
                Rectangle().fill(RatsColor.separator).frame(height: 1)
                Button {
                    model.lockNotes()
                    message = "Auf diesem Gerät gesperrt."
                } label: {
                    deviceRow(.lock, "Sperren", detail: "Beim nächsten Mal neu entsperren",
                              tint: RatsColor.primary, chevron: nil)
                }
                .buttonStyle(RatsPlainButtonStyle())
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .ratsCard()
    }

    private func deviceRow(_ glyph: RatsGlyph, _ title: String, detail: String, tint: Color,
                           chevron: RatsGlyph? = .chevronRight) -> some View {
        HStack(spacing: 12) {
            RatsIcon(glyph, size: 15)
                .foregroundStyle(tint)
                .frame(width: 36, height: 36)
                .background(tint.opacity(0.08), in: RoundedRectangle(cornerRadius: 10, style: .continuous))
            VStack(alignment: .leading, spacing: 2) {
                Text(title)
                    .font(RatsFont.body(15, weight: .semibold))
                    .foregroundStyle(RatsColor.text)
                Text(detail)
                    .font(RatsFont.body(12))
                    .foregroundStyle(RatsColor.secondary)
            }
            Spacer(minLength: 6)
            if let chevron {
                RatsIcon(chevron, size: 13)
                    .foregroundStyle(RatsColor.muted)
            }
        }
        .padding(.vertical, 12)
        .contentShape(Rectangle())
    }

    /// Starting over opens in place — no dialog (Tim's rule for the app:
    /// controls unfold at the card, 24.11.2026).
    private var resetPanel: some View {
        VStack(alignment: .leading, spacing: 12) {
            if !resetOpen {
                Button { resetOpen = true } label: {
                    RatsLabel("Neu anfangen …", .rotateCcw, size: 13)
                        .font(RatsFont.body(14, weight: .medium))
                        .foregroundStyle(RatsColor.danger)
                        .frame(maxWidth: .infinity, minHeight: 44)
                }
                .buttonStyle(RatsPlainButtonStyle())
            } else {
                HStack(alignment: .top, spacing: 10) {
                    RatsIcon(.triangleAlert, size: 15)
                        .foregroundStyle(RatsColor.danger)
                    Text("Löscht alle Notizen und alle Wege dorthin. Das lässt sich nicht rückgängig machen.")
                        .font(RatsFont.body(13, weight: .medium))
                        .foregroundStyle(RatsColor.text)
                        .fixedSize(horizontal: false, vertical: true)
                }
                HStack(spacing: 10) {
                    Button("Alles löschen") { step { try await resetAll() } }
                        .buttonStyle(SignalButtonStyle())
                        .disabled(busy)
                    Button("Abbrechen") { resetOpen = false }
                        .buttonStyle(SecondaryButtonStyle())
                }
            }
        }
        .padding(resetOpen ? 14 : 0)
        .background(resetOpen ? RatsColor.dangerTint : Color.clear,
                    in: RoundedRectangle(cornerRadius: RatsRadius.card, style: .continuous))
        .padding(.top, 4)
    }

    private var oldPassphraseField: some View {
        SecureField("Bisherige Passphrase", text: $oldPassphrase)
            .textContentType(.password)
            .font(RatsFont.body(15))
            .padding(.horizontal, 12)
            .frame(minHeight: 44)
            .background(RatsColor.stage, in: RoundedRectangle(cornerRadius: 10, style: .continuous))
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
        // Remembered on this device counts as open — as at every note.
        if let owner = model.user?.id { model.restoreNotesKey(owner: owner) }
        do {
            let loaded: NoteKeysState = try await model.api.get("/api/notes/keys")
            state = loaded
            loadError = nil
            // Only the number: the notes stay sealed.
            let list: NoteList? = try? await model.api.get("/api/notes")
            noteCount = list?.notes.count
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
