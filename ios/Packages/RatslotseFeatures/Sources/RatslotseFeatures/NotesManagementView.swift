import RatslotseAPI
import RatslotseDesign
import SwiftUI

/// „Zugang zu Notizen" in den Einstellungen (Konto → Sicherheit, Schalter
/// `notizen`): wie die eigenen Notizen aufgehen — Face ID über Passkeys, der
/// Notfall-Code, und nur wo das Gerät keine Passkeys kann, die Passphrase.
///
/// Tim, 04.12.2026: Passkeys, Notfall-Code und Passphrase nebeneinander
/// „wirkt sehr überladen", die Begriffe sagen vielen nichts. Deshalb hier nur
/// der Zugang; die Notizen selbst, ihr Schutz und der Export stehen in „Meine
/// Notizen" (`NotesOverviewView`), und Sperren gibt es nicht mehr als Knopf —
/// die App sperrt von selbst (`AppModel.notesAutoLock`).
///
/// **Nichts verlässt das Gerät unverschlüsselt.** Jeder Schritt, der den
/// Datenschlüssel braucht, holt ihn aus der offenen Sitzung, per Face ID vom
/// Gerät, per Passkey oder mit der alten Passphrase — und schickt nur neue
/// Verpackungen zurück.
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
    @State private var passphraseOpen = false
    @State private var resetOpen = false

    private static let minPassphrase = 10

    /// Passphrase nur, wo es keine Passkeys gibt (vor iOS 18, Schalter aus).
    private var showsPassphrase: Bool {
        !(model.passkeysEnabled && PasskeyAuthenticator.supportsPRF)
    }

    var body: some View {
        NavigationStack {
            VStack(spacing: 0) {
                RatsSheetHeader("Zugang", leadingTitle: "Fertig", leadingAction: { dismiss() })
                ScrollView {
                    VStack(alignment: .leading, spacing: 14) {
                        if let state, state.configured, let keys = state.keys {
                            if let message { banner(message) }
                            faceIDCard(state, keys: keys)
                            codeCard(keys)
                            if showsPassphrase { passphraseCard(keys) }
                            resetPanel
                        } else if state != nil {
                            NotesBoard(kicker: "Notizen", title: "Noch nicht eingerichtet", lotti: .sleeping) {
                                Text("Das geht an jedem Punkt und Beschluss, unter „Meine Notiz“.")
                                    .font(RatsFont.body(14))
                                    .foregroundStyle(RatsColor.bodyText)
                                    .fixedSize(horizontal: false, vertical: true)
                            }
                            if let message { banner(message) }
                        } else if let loadError {
                            ErrorCard(message: loadError) { Task { await load() } }
                        } else {
                            RatsLoadingState(message: "Wird geladen")
                        }
                    }
                    .frame(maxWidth: 560, alignment: .leading)
                    .padding(18)
                    .animation(.easeOut(duration: 0.22), value: resetOpen)
                    .animation(.easeOut(duration: 0.22), value: passphraseOpen)
                    .animation(.easeOut(duration: 0.22), value: code)
                }
                .background(RatsColor.page)
            }
            .toolbar(.hidden, for: .navigationBar)
            .task { await load() }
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

    private func cardHead(_ glyph: RatsGlyph, _ title: String, _ detail: String) -> some View {
        HStack(alignment: .top, spacing: 12) {
            RatsIcon(glyph, size: 16)
                .foregroundStyle(RatsColor.primary)
                .frame(width: 38, height: 38)
                .background(RatsColor.primary.opacity(0.08), in: RoundedRectangle(cornerRadius: 11, style: .continuous))
            VStack(alignment: .leading, spacing: 3) {
                Text(title)
                    .font(RatsFont.title(18))
                    .foregroundStyle(RatsColor.text)
                Text(detail)
                    .font(RatsFont.body(13))
                    .foregroundStyle(RatsColor.secondary)
                    .fixedSize(horizontal: false, vertical: true)
            }
            Spacer(minLength: 0)
        }
    }

    // MARK: Face ID

    /// How many ways lead to the notes — the last one stays.
    private func ways(_ state: NoteKeysState, _ keys: NoteKeys) -> Int {
        (state.passkeys?.count ?? 0) + (keys.wrappedPassphrase == nil ? 0 : 1) + (keys.wrappedRecovery == nil ? 0 : 1)
    }

    private func faceIDCard(_ state: NoteKeysState, keys: NoteKeys) -> some View {
        let passkeys = state.passkeys ?? []
        return VStack(alignment: .leading, spacing: 14) {
            cardHead(.lock, "Mit \(DeviceUnlock.name) öffnen",
                     "Ein Blick genügt — auch auf deinen anderen Geräten mit Passkey. Nach fünf Minuten im Hintergrund gehen die Notizen wieder zu.")
            if !passkeys.isEmpty {
                VStack(spacing: 0) {
                    ForEach(Array(passkeys.enumerated()), id: \.element.id) { index, p in
                        if index > 0 { Rectangle().fill(RatsColor.separator).frame(height: 1) }
                        HStack(spacing: 10) {
                            RatsIcon(.smartphoneNfc, size: 14)
                                .foregroundStyle(RatsColor.muted)
                            VStack(alignment: .leading, spacing: 1) {
                                Text(p.label.isEmpty ? "Passkey" : p.label)
                                    .font(RatsFont.body(14, weight: .semibold))
                                    .foregroundStyle(RatsColor.text)
                                Text("Seit \(RatsDate.short(p.createdAt) ?? String(p.createdAt.prefix(10)))")
                                    .font(RatsFont.body(12))
                                    .foregroundStyle(RatsColor.secondary)
                            }
                            Spacer(minLength: 8)
                            if ways(state, keys) > 1 {
                                Button("Entfernen") { step { try await removePasskey(p) } }
                                    .font(RatsFont.body(13, weight: .medium))
                                    .foregroundStyle(RatsColor.danger)
                                    .disabled(busy)
                                    .frame(minHeight: 40)
                            }
                        }
                        .padding(.vertical, 8)
                    }
                }
                .padding(.horizontal, 12)
                .background(RatsColor.stage, in: RoundedRectangle(cornerRadius: 12, style: .continuous))
            }
            if model.passkeysEnabled && PasskeyAuthenticator.supportsPRF {
                if needsOld(keys) { oldPassphraseField }
                Button { step { try await addPasskey(keys) } } label: {
                    // Das Wort „Passkey" kommt erst im Dialog des Systems.
                    RatsLabel(busy ? "Wartet …" : (!passkeys.isEmpty ? "Weiteres Gerät hinzufügen"
                                                   : model.notesOnDevice ? "Auch für andere Geräte einrichten"
                                                   : "\(DeviceUnlock.name) einrichten"),
                              .plus)
                        .frame(maxWidth: .infinity)
                }
                .buttonStyle(AnyButtonStyle(passkeys.isEmpty, PrimaryButtonStyle(), SecondaryButtonStyle()))
                .disabled(busy || (needsOld(keys) && oldPassphrase.isEmpty))
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .ratsCard()
    }

    // MARK: Emergency code

    private func codeCard(_ keys: NoteKeys) -> some View {
        VStack(alignment: .leading, spacing: 14) {
            HStack(alignment: .top) {
                cardHead(.lifeBuoy, "Notfall-Code", "Falls kein Gerät mehr öffnet.")
                if code == nil {
                    Text(keys.wrappedRecovery == nil ? "Keiner" : "Angelegt")
                        .font(RatsFont.body(11, weight: .semibold))
                        .foregroundStyle(keys.wrappedRecovery == nil ? RatsColor.muted : RatsColor.success)
                        .padding(.horizontal, 8)
                        .padding(.vertical, 4)
                        .background(Capsule().fill(keys.wrappedRecovery == nil ? Color.clear : RatsColor.successTint))
                        .overlay(Capsule().strokeBorder(keys.wrappedRecovery == nil ? RatsColor.border : .clear,
                                                        style: StrokeStyle(lineWidth: 1, dash: [3, 2])))
                }
            }
            if let shown = code {
                Text(shown)
                    .font(RatsFont.mono(16, weight: .semibold))
                    .foregroundStyle(RatsColor.text)
                    .textSelection(.enabled)
                    .multilineTextAlignment(.center)
                    .frame(maxWidth: .infinity)
                    .padding(14)
                    .background(RatsColor.stage, in: RoundedRectangle(cornerRadius: 12, style: .continuous))
                    .overlay(RoundedRectangle(cornerRadius: 12, style: .continuous)
                        .strokeBorder(RatsColor.border, style: StrokeStyle(lineWidth: 1, dash: [4, 3])))
                    .accessibilityLabel("Notfall-Code \(shown)")
                Text("Nur jetzt zu sehen — sicher ablegen, etwa in der App Passwörter.")
                    .font(RatsFont.body(12, weight: .medium))
                    .foregroundStyle(RatsColor.signalInk)
                    .fixedSize(horizontal: false, vertical: true)
                HStack(spacing: 10) {
                    ShareLink(item: "Ratslotse – Notfall-Code für Notizen: \(shown)") {
                        RatsLabel("Sichern", .share).frame(maxWidth: .infinity)
                    }
                    .buttonStyle(PrimaryButtonStyle())
                    Button("Fertig") { code = nil }
                        .buttonStyle(SecondaryButtonStyle())
                }
            } else {
                if needsOld(keys) && keys.wrappedRecovery == nil { oldPassphraseField }
                Button {
                    step { try await newRecoveryCode(keys) }
                } label: {
                    Text(keys.wrappedRecovery == nil ? "Notfall-Code anlegen" : "Neuen anlegen (ersetzt den alten)")
                        .frame(maxWidth: .infinity)
                }
                .buttonStyle(SecondaryButtonStyle())
                .disabled(busy || (needsOld(keys) && oldPassphrase.isEmpty))
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .ratsCard()
    }

    // MARK: Passphrase (only without passkeys)

    private func passphraseCard(_ keys: NoteKeys) -> some View {
        VStack(alignment: .leading, spacing: 12) {
            Button { passphraseOpen.toggle() } label: {
                HStack {
                    cardHead(.key, "Passphrase", keys.wrappedPassphrase == nil
                             ? "Für Geräte ohne Face ID."
                             : "Ist gesetzt.")
                    RatsIcon(.chevronDown, size: 13)
                        .foregroundStyle(RatsColor.muted)
                        .rotationEffect(.degrees(passphraseOpen ? 180 : 0))
                }
                .contentShape(Rectangle())
            }
            .buttonStyle(RatsPlainButtonStyle())
            if passphraseOpen {
                if needsOld(keys) { oldPassphraseField }
                SecureField("Neue Passphrase (mindestens \(Self.minPassphrase) Zeichen)", text: $newPassphrase)
                    .textContentType(.newPassword)
                    .font(RatsFont.body(15))
                    .padding(.horizontal, 12)
                    .frame(minHeight: 44)
                    .background(RatsColor.stage, in: RoundedRectangle(cornerRadius: 10, style: .continuous))
                    .overlay(RoundedRectangle(cornerRadius: 10, style: .continuous).stroke(RatsColor.border))
                Button {
                    step { try await setPassphrase(keys) }
                } label: {
                    Text(busy ? "Rechnet …" : (keys.wrappedPassphrase == nil ? "Anlegen" : "Ändern"))
                        .frame(maxWidth: .infinity)
                }
                .buttonStyle(SecondaryButtonStyle())
                .disabled(busy || newPassphrase.count < Self.minPassphrase
                          || (needsOld(keys) && oldPassphrase.isEmpty))
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .ratsCard()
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
                    Text("Löscht alle Notizen. Das lässt sich nicht rückgängig machen — gedacht für den Fall, dass nichts mehr öffnet.")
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
    /// the notes are open, not with the key on this device, not with a passkey.
    private func needsOld(_ keys: NoteKeys) -> Bool {
        model.notesKey == nil && !model.notesOnDevice && keys.wrappedPassphrase != nil && !passkeyWay(state)
    }

    /// The data key for a change: the open session, the device (Face ID), a
    /// notes passkey, then the old passphrase.
    private func dataKey(_ keys: NoteKeys) async throws -> Data {
        // Only the key these server keys are about: wrapped anew, an older
        // one would replace the way to the notes with one that opens nothing.
        if let dk = model.notesKey(version: keys.keyVersion) { return dk }
        if model.notesOnDevice, await model.unlockNotesOnDevice(), let dk = model.notesKey(version: keys.keyVersion) { return dk }
        await model.settleNotesKey(current: keys.keyVersion)
        if let dk = model.notesKey(version: keys.keyVersion) { return dk }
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
        if let owner = model.user?.id { model.restoreNotesKey(owner: owner) }
        do {
            let loaded: NoteKeysState = try await model.api.get("/api/notes/keys")
            state = loaded
            if let version = loaded.keys?.keyVersion { await model.settleNotesKey(current: version) }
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
        model.setNotesKey(dk, version: keys.keyVersion, owner: owner)
        message = "Eingerichtet."
    }

    private func newRecoveryCode(_ keys: NoteKeys) async throws {
        let dk = try await dataKey(keys)
        guard let salt = Data(base64Encoded: keys.salt) else { throw NotesManagementError("Das hat nicht geklappt.") }
        let raw = NotesCrypto.random(20)
        guard let wrapped = NotesCrypto.wrap(dk, kek: NotesCrypto.recoveryKek(raw, salt: salt)) else {
            throw NotesManagementError("Das hat nicht geklappt.")
        }
        let sent = wrapped.base64EncodedString()
        do {
            state = try await model.api.send(
                "/api/notes/keys/recovery", method: .put,
                body: NoteRecoveryUpdate(keyVersion: keys.keyVersion, wrappedRecovery: sent))
        } catch {
            // Only the answer may be lost: then the old code is void and this
            // one the only one that opens anything.
            if let e = error as? APIError, (400..<500).contains(e.statusCode) { throw error }
            if let now: NoteKeysState = try? await model.api.get("/api/notes/keys") {
                guard now.keys?.wrappedRecovery == sent else { throw error }
                state = now
            } else {
                message = "Ob dieser Code schon gilt, ließ sich nicht prüfen. Heb auch den alten auf."
            }
        }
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
        oldPassphrase = ""
        newPassphrase = ""
        passphraseOpen = false
        message = "Passphrase gespeichert."
    }

    private func resetAll() async throws {
        let result: NotesDeleted = try await model.api.sendWithoutBody("/api/notes/keys", method: .delete)
        model.forgetNotesKey()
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

/// One of two button styles, chosen at run time.
struct AnyButtonStyle<A: ButtonStyle, B: ButtonStyle>: ButtonStyle {
    let first: Bool
    let a: A
    let b: B
    init(_ first: Bool, _ a: A, _ b: B) { self.first = first; self.a = a; self.b = b }

    @ViewBuilder
    func makeBody(configuration: Configuration) -> some View {
        if first { a.makeBody(configuration: configuration) } else { b.makeBody(configuration: configuration) }
    }
}
