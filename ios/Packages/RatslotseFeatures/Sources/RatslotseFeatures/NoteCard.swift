import LocalAuthentication
import RatslotseAPI
import RatslotseDesign
import SwiftUI

/// „Meine Notiz" am Beschluss (Schalter `notizen`, Plan
/// `docs/plan-notizen-app.md` § 3). Dieselben vier Zustände wie im Web:
/// ohne Konto, einrichten, gesperrt, offen. Verschlüsselt wird in
/// `NotesCrypto`; der Server sieht nur Blobs.
struct NoteCard: View {
    let model: AppModel
    let targetKind: String
    let targetKey: String
    /// „Beschluss" oder „Punkt" — für die Sätze der Karte.
    var wofuer = "Beschluss"
    /// What the card belongs to, for the head of the shared notes.
    var title: String?
    /// The item's title as the council's system has it (`NoteUpload.title`).
    var itemTitle: String?

    /// Gemeinsame Notizen zu diesem Ziel (Schalter `notizen-teilen`) — sie
    /// öffnen sich als Blatt mit dem Code des Webs (`EmbeddedNotesView`).
    @State private var gemeinsam: SharedOpen?
    @State private var zaehler: (notes: Int, invitations: Int)?

    private struct SharedOpen: Identifiable {
        let dk: Data
        let keyVersion: Int
        let openNote: String?
        var id: String { openNote ?? "overview" }
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack {
                Text("Meine Notiz").font(RatsFont.body(16, weight: .semibold)).foregroundStyle(RatsColor.text)
                Spacer()
                // Kein „Sperren" mehr: Die App sperrt von selbst (AppModel.notesAutoLock).
                if model.user == nil {
                    Text("MIT KONTO").font(RatsFont.mono(10)).foregroundStyle(RatsColor.muted)
                }
            }
            if model.user == nil {
                Text("Mit einem Konto kannst du dir zu diesem \(wofuer) etwas notieren — nur für dich lesbar.")
                    .font(RatsFont.body(14)).foregroundStyle(RatsColor.secondary)
            } else {
                NotesLockGate(model: model, wofuer: wofuer) { dk, keyVersion in
                    VStack(alignment: .leading, spacing: 10) {
                        NoteEditor(note: model.noteDraft(targetKind: targetKind, targetKey: targetKey, title: itemTitle),
                                   dk: dk, keyVersion: keyVersion,
                                   privacy: "Nur du kannst diese Notiz lesen. Sie wird auf deinem Gerät verschlüsselt, Ratslotse sieht nur den verschlüsselten Text.")
                            .id("\(targetKind)|\(targetKey)|\(keyVersion)|\(itemTitle ?? "")")
                        if model.feature("notizen-teilen") {
                            gemeinsamKnopf(dk: dk, keyVersion: keyVersion)
                        }
                    }
                }
            }
            // Before setting up and while locked it says what one gets; an open
            // note carries the small lock instead (`NotePrivacySign`).
            if model.user == nil || model.notesKeyVersion == nil {
                Label {
                    Text("Wird auf deinem Gerät verschlüsselt, bevor sie gespeichert wird. Ratslotse sieht nur den verschlüsselten Text.")
                } icon: { RatsIcon(.lock, size: 12) }
                    .font(RatsFont.body(12)).foregroundStyle(RatsColor.muted)
            }
        }
        .ratsCard()
        .sheet(item: $gemeinsam) { offen in
            SharedNotesSheet(model: model, dk: offen.dk, keyVersion: offen.keyVersion,
                             targetKind: targetKind, targetKey: targetKey, title: title, itemTitle: itemTitle,
                             openNote: offen.openNote) { n, i in
                zaehler = (n, i)
            }
            .ratsLargeSheet()
        }
    }

    /// The way to the shared notes, with what waits there. After joining
    /// through an invite, the note opens by itself (`pendingSharedNote`).
    private func gemeinsamKnopf(dk: Data, keyVersion: Int) -> some View {
        Button {
            gemeinsam = SharedOpen(dk: dk, keyVersion: keyVersion, openNote: nil)
        } label: {
            HStack(spacing: 10) {
                RatsIcon(.users, size: 16).foregroundStyle(RatsColor.primary)
                VStack(alignment: .leading, spacing: 1) {
                    Text("Gemeinsame Notizen")
                        .font(RatsFont.body(14, weight: .semibold)).foregroundStyle(RatsColor.text)
                    Text(zaehlerText)
                        .font(RatsFont.body(12)).foregroundStyle(RatsColor.secondary)
                }
                Spacer(minLength: 8)
                RatsIcon(.chevronRight, size: 14).foregroundStyle(RatsColor.muted)
            }
            .padding(12)
            .background(RatsColor.stage, in: RoundedRectangle(cornerRadius: 12, style: .continuous))
            .contentShape(Rectangle())
        }
        .buttonStyle(RatsPlainButtonStyle())
        .task(id: targetKey) { await zaehlen() }
        .onAppear { einladungOeffnen(dk: dk, keyVersion: keyVersion) }
        .onChange(of: model.pendingSharedNote) { _, _ in einladungOeffnen(dk: dk, keyVersion: keyVersion) }
    }

    private var zaehlerText: String {
        guard let zaehler else { return "Zu mehreren schreiben, live" }
        var teile: [String] = []
        if zaehler.notes > 0 { teile.append(zaehler.notes == 1 ? "1 Notiz" : "\(zaehler.notes) Notizen") }
        if zaehler.invitations > 0 { teile.append(zaehler.invitations == 1 ? "1 Einladung" : "\(zaehler.invitations) Einladungen") }
        return teile.isEmpty ? "Zu mehreren schreiben, live" : teile.joined(separator: " · ")
    }

    private func zaehlen() async {
        let r: SharedNotesSummary? = try? await model.api.get(
            "/api/shared-notes", query: [URLQueryItem(name: "target_kind", value: targetKind),
                                         URLQueryItem(name: "target_key", value: targetKey),
                                         URLQueryItem(name: "title", value: itemTitle)].filter { $0.value != nil })
        if let r { zaehler = (r.notes.count, r.invitations.filter { !$0.alreadyMember }.count) }
    }

    private func einladungOeffnen(dk: Data, keyVersion: Int) {
        guard let p = model.pendingSharedNote, p.targetKind == targetKind, p.targetKey == targetKey else { return }
        model.pendingSharedNote = nil
        gemeinsam = SharedOpen(dk: dk, keyVersion: keyVersion, openNote: p.noteID)
    }
}

/// Die vier Zustände der Notizen vor dem Inhalt: ohne Konto (das prüft der
/// Aufrufer), einrichten, gesperrt, offen — und erst offen kommt `content`
/// mit dem Datenschlüssel. „Meine Notiz" und die Einladung zu einer
/// gemeinsamen Notiz (`NoteInviteSheet`) teilen sich das.
struct NotesLockGate<Content: View>: View {
    let model: AppModel
    var wofuer = "Beschluss"
    /// The sentence above setting up, where the default (a note of one's
    /// own) does not fit — an invite, for one.
    var einleitung: String?
    @ViewBuilder let content: (Data, Int) -> Content

    /// Until this place has asked the server itself, what another one was told
    /// a moment ago holds: paging from item to item would flicker otherwise.
    @State private var keys: NoteKeysState?
    @State private var fehler: String?

    var body: some View {
        Group {
            if let fehler {
                VStack(alignment: .leading, spacing: 8) {
                    Text(fehler).font(RatsFont.body(14)).foregroundStyle(RatsColor.secondary)
                        .fixedSize(horizontal: false, vertical: true)
                    Button("Nochmal versuchen") { Task { await laden() } }
                        .font(RatsFont.body(14, weight: .medium)).foregroundStyle(RatsColor.primary)
                        .frame(minHeight: 44)
                }
            } else if let keys = keys ?? model.knownNoteKeys {
                if let k = keys.keys, keys.configured {
                    if let dk = model.notesKey(version: k.keyVersion) {
                        content(dk, k.keyVersion)
                    } else {
                        NoteUnlock(model: model, keys: k, passkeys: keys.passkeys ?? []) { neu in self.keys = neu }
                    }
                } else {
                    NoteSetup(model: model, wofuer: wofuer, einleitung: einleitung) { neu in self.keys = neu }
                }
            } else {
                ProgressView()
            }
        }
        // Again when the key changes: „Neu anfangen" on another page of the
        // app leaves this one with keys the server no longer has.
        .task(id: [model.user?.id, model.notesKeyVersion]) { await laden() }
    }

    private func laden() async {
        #if DEBUG
        // Visual QA ohne Backend (`RATSLOTSE_DEBUG_NOTES=einrichten|gesperrt`,
        // wie die übrigen `RATSLOTSE_DEBUG_*`-Schalter in NativeRootView).
        if let stand = ratsDebugValue("RATSLOTSE_DEBUG_NOTES") {
            if let owner = model.user?.id { model.restoreNotesKey(owner: owner) }
            let json = stand == "einrichten" ? #"{"configured":false,"keys":null}"#
                : #"{"configured":true,"keys":{"key_version":1,"kdf":"pbkdf2-sha256","iterations":600000,"salt":"IiIiIiIiIiIiIiIiIiIiIg==","wrapped_passphrase":"KZBQ5RLifL4peGycImj2c/TFMBLLQD6pyJn5xC+fiNRbFyGjeDlT9A==","wrapped_recovery":"9HwcefHPWDI9QlFn+K8vRoyz3naFbfeXB9Ea5l/dfpcD/68sZgdhgw==","updated_at":"2026-11-10T17:00:00"}}"#
            keys = try? JSONDecoder().decode(NoteKeysState.self, from: Data(json.utf8))
            return
        }
        #endif
        guard let owner = model.user?.id else { return }
        model.restoreNotesKey(owner: owner)
        do {
            let state: NoteKeysState = try await model.api.get("/api/notes/keys")
            if let version = state.keys?.keyVersion { await model.settleNotesKey(current: version) }
            keys = state
            model.knownNoteKeys = state
            fehler = nil
        } catch {
            // Loaded before: an open field does not give way to an error.
            guard !Task.isCancelled, keys == nil else { return }
            // Without a network the keys from before open just as well — the
            // sheet of a shared note is covered by the lock, and what was
            // written in it offline is still only in there.
            if let known = model.knownNoteKeys { keys = known; return }
            fehler = (error as? APIError)?.message ?? "Notizen lassen sich gerade nicht laden."
        }
    }
}

private let feld = RoundedRectangle(cornerRadius: 12, style: .continuous)

private struct NoteSetup: View {
    let model: AppModel
    var wofuer = "Beschluss"
    var einleitung: String?
    let fertig: (NoteKeysState) -> Void
    @State private var offen = false
    @State private var p1 = ""
    @State private var p2 = ""
    @State private var entwurf: (keys: NotesCrypto.WrappedKeys, recoveryCode: String, dk: Data)?
    @State private var abgetippt = ""
    @State private var arbeit = false
    @State private var fehler: String?

    /// Mit Passkey statt Passphrase (Schalter `passkey-anmeldung`, ab iOS 18):
    /// nichts zu merken. Der Passkey der Anmeldung genügt, sonst einer aus
    /// dem Konto, sonst ein neuer — wie das Notiz-Schloss im Web.
    private var mitPasskey: Bool { model.passkeysEnabled && PasskeyAuthenticator.supportsPRF }

    var body: some View {
        if !offen {
            VStack(alignment: .leading, spacing: 10) {
                Text(einleitung ?? "Notiere dir, was du zu diesem \(wofuer) wissen oder nachfragen willst. Nur du kannst es lesen.")
                    .font(RatsFont.body(14)).foregroundStyle(RatsColor.secondary)
                if mitPasskey {
                    Button { Task { await mitPasskeyEinrichten() } } label: {
                        RatsLabel(arbeit ? "Wartet auf den Passkey …" : "Mit Passkey einrichten", .key)
                    }
                    .buttonStyle(PrimaryButtonStyle())
                    .disabled(arbeit)
                    if let fehler { Text(fehler).font(RatsFont.body(13)).foregroundStyle(RatsColor.danger) }
                    // Keine Passphrase als zweiter Weg: Auf einem Gerät mit
                    // Passkeys verwirrt sie nur (Tim, 04.12.2026).
                } else {
                    Button("Notizen einrichten") { offen = true }.buttonStyle(PrimaryButtonStyle())
                }
            }
        } else if let entwurf {
            VStack(alignment: .leading, spacing: 10) {
                Text("Dein Wiederherstellungscode. Schreib ihn auf. Wer Passphrase und Code verliert, verliert die Notizen — niemand kann sie zurückholen.")
                    .font(RatsFont.body(14)).foregroundStyle(RatsColor.bodyText)
                Text(entwurf.recoveryCode).font(RatsFont.mono(14)).textSelection(.enabled)
                    .frame(maxWidth: .infinity).padding(10).background(RatsColor.stage, in: feld)
                    .accessibilityLabel("Wiederherstellungscode \(entwurf.recoveryCode)")
                TextField("Zur Sicherheit einmal abtippen", text: $abgetippt)
                    .textInputAutocapitalization(.characters).autocorrectionDisabled()
                    .font(RatsFont.mono(14)).padding(10).overlay(feld.stroke(RatsColor.border))
                if let fehler { Text(fehler).font(RatsFont.body(13)).foregroundStyle(RatsColor.danger) }
                Button(arbeit ? "Speichert …" : "Notizen einrichten") {
                    Task { await einrichten(entwurf) }
                }
                .buttonStyle(PrimaryButtonStyle())
                .disabled(arbeit || NotesCrypto.parseRecovery(abgetippt) != NotesCrypto.parseRecovery(entwurf.recoveryCode))
            }
        } else {
            VStack(alignment: .leading, spacing: 10) {
                Text("Deine Notizen schließt eine eigene Notiz-Passphrase auf — nicht dein Anmeldepasswort.")
                    .font(RatsFont.body(14)).foregroundStyle(RatsColor.bodyText)
                SecureField("Notiz-Passphrase (mindestens 10 Zeichen)", text: $p1)
                    .textContentType(.newPassword).padding(10).overlay(feld.stroke(RatsColor.border))
                SecureField("Noch einmal", text: $p2)
                    .textContentType(.newPassword).padding(10).overlay(feld.stroke(RatsColor.border))
                Button(arbeit ? "Rechnet …" : "Weiter") {
                    arbeit = true
                    let pass = p1
                    Task.detached {
                        let r = NotesCrypto.setup(passphrase: pass)
                        await MainActor.run { entwurf = r; arbeit = false }
                    }
                }
                .buttonStyle(PrimaryButtonStyle())
                .disabled(arbeit || p1.count < 10 || p1 != p2)
                .opacity(arbeit || p1.count < 10 || p1 != p2 ? 0.55 : 1)
            }
        }
    }

    private func mitPasskeyEinrichten() async {
        guard let owner = model.user?.id else { return }
        arbeit = true
        defer { arbeit = false }
        fehler = nil
        do {
            let passkey = try await model.obtainNotesPasskey(owner: owner)
            fertig(try await model.setupNotesWithPasskey(credentialId: passkey.credentialId, kek: passkey.kek))
        } catch {
            fehler = PasskeyError.message(for: error)
        }
    }

    private func einrichten(_ e: (keys: NotesCrypto.WrappedKeys, recoveryCode: String, dk: Data)) async {
        let owner = model.user?.id
        arbeit = true
        defer { arbeit = false }
        do {
            let state: NoteKeysState = try await model.api.send("/api/notes/keys", method: .put, body: e.keys)
            // The server assigns the version (higher than any earlier one).
            let version = state.keys?.keyVersion ?? e.keys.key_version
            model.setNotesKey(e.dk, version: version, owner: owner)
            fertig(await model.attachPendingNotesPasskey(dk: e.dk, keyVersion: version) ?? state)
        } catch {
            fehler = (error as? APIError)?.message ?? "Einrichten hat nicht geklappt."
        }
    }
}

/// Öffnen, in der Reihenfolge, in der es am wenigsten kostet: ein Blick aufs
/// Gerät (Face ID, wenn der Schlüssel hier liegt), sonst ein Passkey, sonst —
/// nur wo es keinen Passkey-Weg gibt — die Passphrase aus dem Web. Der
/// Notfall-Code klappt als letzter Ausweg auf.
private struct NoteUnlock: View {
    let model: AppModel
    let keys: NoteKeys
    var passkeys: [NotePasskey] = []
    let neueKeys: (NoteKeysState) -> Void
    @State private var pass = ""
    @State private var mitCode = false
    @State private var code = ""
    @State private var arbeit = false
    @State private var fehler: String?

    /// Mit einem der Notiz-Passkeys entsperren (Schalter `passkey-anmeldung`,
    /// ab iOS 18 — davor liefert das Gerät kein PRF).
    private var passkeyWeg: Bool {
        model.passkeysEnabled && PasskeyAuthenticator.supportsPRF && !passkeys.isEmpty
    }
    private var blickWeg: Bool { model.notesOnDevice || passkeyWeg }
    /// Die Passphrase nur, wenn sonst nichts öffnet — eingerichtet im Web,
    /// ohne Passkey.
    private var passphraseWeg: Bool { keys.wrappedPassphrase != nil && !blickWeg }

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            if blickWeg {
                Button { Task { await mitBlick() } } label: {
                    HStack(spacing: 8) {
                        if arbeit { ProgressView().tint(RatsColor.primaryText) } else { RatsIcon(.lock, size: 15) }
                        Text("Mit \(DeviceUnlock.name) öffnen")
                    }
                    .frame(maxWidth: .infinity)
                }
                .buttonStyle(PrimaryButtonStyle())
                .disabled(arbeit)
            } else if passphraseWeg {
                SecureField("Passphrase", text: $pass)
                    .textContentType(.password)
                    .font(RatsFont.body(15))
                    .padding(.horizontal, 12)
                    .frame(minHeight: 44)
                    .background(RatsColor.stage, in: feld)
                    .overlay(feld.stroke(RatsColor.border))
                    .onSubmit { Task { await mitPassphrase() } }
                Button { Task { await mitPassphrase() } } label: {
                    Text(arbeit ? "Rechnet …" : "Öffnen").frame(maxWidth: .infinity)
                }
                .buttonStyle(PrimaryButtonStyle())
                .disabled(arbeit || pass.isEmpty)
            } else if keys.wrappedRecovery == nil {
                Text(PasskeyAuthenticator.supportsPRF
                     ? "Deine Notizen öffnet ein Passkey, den es hier noch nicht gibt. Öffne sie im Browser."
                     : "Deine Notizen öffnet ein Passkey. In der App geht das ab iOS 18 — bis dahin im Browser.")
                    .font(RatsFont.body(14)).foregroundStyle(RatsColor.secondary)
                    .fixedSize(horizontal: false, vertical: true)
            }
            if keys.wrappedRecovery != nil {
                if mitCode || (!blickWeg && !passphraseWeg) {
                    TextField("Notfall-Code", text: $code)
                        .textInputAutocapitalization(.characters).autocorrectionDisabled()
                        .font(RatsFont.mono(14))
                        .padding(.horizontal, 12)
                        .frame(minHeight: 44)
                        .background(RatsColor.stage, in: feld)
                        .overlay(feld.stroke(RatsColor.border))
                    Button { Task { await mitNotfallCode() } } label: {
                        Text(arbeit ? "Rechnet …" : "Mit Notfall-Code öffnen").frame(maxWidth: .infinity)
                    }
                    .buttonStyle(SecondaryButtonStyle())
                    .disabled(arbeit || code.isEmpty)
                } else {
                    Button("Kein Zugang? Notfall-Code") { mitCode = true; fehler = nil }
                        .font(RatsFont.body(13, weight: .medium))
                        .foregroundStyle(RatsColor.primary)
                        .frame(maxWidth: .infinity, minHeight: 36)
                }
            }
            if let fehler {
                Text(fehler).font(RatsFont.body(13)).foregroundStyle(RatsColor.danger)
                    .fixedSize(horizontal: false, vertical: true)
            }
        }
    }

    /// Erst das Gerät (liegt der Schlüssel hier?), dann ein Passkey.
    private func mitBlick() async {
        arbeit = true
        defer { arbeit = false }
        fehler = nil
        let owner = model.user?.id
        if model.notesOnDevice, await model.unlockNotesOnDevice() {
            await model.settleNotesKey(current: keys.keyVersion)
            if model.notesKey(version: keys.keyVersion) != nil { return }
            if !passkeyWeg {
                fehler = "Der Schlüssel auf diesem Gerät ist veraltet. Öffne deine Notizen einmal neu."
                return
            }
        }
        guard passkeyWeg else {
            if !model.notesOnDevice { fehler = "Das hat nicht geklappt." }
            return
        }
        do {
            let dk = try await model.unlockNotesWithPasskey(passkeys)
            await offen(dk, owner: owner)
        } catch {
            fehler = PasskeyError.message(for: error)
        }
    }

    /// Offen — und liegt ein Anmelde-Passkey aus dieser Sitzung bereit, kommt
    /// er dazu: Die nächste Anmeldung öffnet die Notizen dann von selbst.
    private func offen(_ dk: Data, owner: Int?) async {
        guard let owner, owner == model.user?.id else { return }
        model.setNotesKey(dk, version: keys.keyVersion, owner: owner)
        if let state = await model.attachPendingNotesPasskey(dk: dk, keyVersion: keys.keyVersion) { neueKeys(state) }
    }

    private func mitPassphrase() async {
        guard let wrappedPassphrase = keys.wrappedPassphrase, !pass.isEmpty else { return }
        arbeit = true
        defer { arbeit = false }
        fehler = nil
        let (p, k, owner) = (pass, keys, model.user?.id)
        let dk: Data? = await Task.detached {
            NotesCrypto.unlock(passphrase: p, salt: k.salt, iterations: k.iterations, wrappedPassphrase: wrappedPassphrase)
        }.value
        guard let dk else { fehler = "Diese Passphrase passt nicht."; return }
        pass = ""
        await offen(dk, owner: owner)
    }

    private func mitNotfallCode() async {
        guard let wrappedRecovery = keys.wrappedRecovery else { return }
        arbeit = true
        defer { arbeit = false }
        fehler = nil
        let (c, k, owner) = (code, keys, model.user?.id)
        let dk: Data? = await Task.detached {
            NotesCrypto.unlock(recoveryCode: c, salt: k.salt, wrappedRecovery: wrappedRecovery)
        }.value
        guard let dk else { fehler = "Dieser Code passt nicht."; return }
        code = ""
        await offen(dk, owner: owner)
    }
}

/// Wie das Gerät öffnet — für die Knöpfe: „Mit Face ID öffnen".
enum DeviceUnlock {
    static var name: String {
        let context = LAContext()
        _ = context.canEvaluatePolicy(.deviceOwnerAuthentication, error: nil)
        switch context.biometryType {
        case .faceID: return "Face ID"
        case .touchID: return "Touch ID"
        case .opticID: return "Optic ID"
        default: return "Gerätecode"
        }
    }
}

/// The field of a note or a transcript: saves by itself, asks when another
/// device was faster. What it holds lives in `NoteDraft`.
struct NoteEditor: View {
    let dk: Data
    let keyVersion: Int
    let name: String
    var placeholder: String?
    var minHeight: CGFloat = 110
    /// Who can read this, behind the small lock below the field; `nil`: no lock.
    var privacy: String?
    var typing: (Bool) -> Void = { _ in }
    @State private var note: NoteDraft
    @FocusState private var focused: Bool
    @Environment(\.scenePhase) private var scenePhase

    init(note: NoteDraft, dk: Data, keyVersion: Int, placeholder: String? = nil, minHeight: CGFloat = 110,
         privacy: String? = nil, typing: @escaping (Bool) -> Void = { _ in }) {
        self.dk = dk
        self.keyVersion = keyVersion
        name = note.kind == NoteDraft.transcript ? "Mein Mitschrieb" : "Meine Notiz"
        self.placeholder = placeholder
        self.minHeight = minHeight
        self.privacy = privacy
        self.typing = typing
        _note = State(initialValue: note)
    }

    private var isTranscript: Bool { note.kind == NoteDraft.transcript }

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            if note.unlesbar {
                Text("\(isTranscript ? "Dieser Mitschrieb" : "Diese Notiz") lässt sich mit dem jetzigen Schlüssel nicht lesen. Was du schreibst, ersetzt \(isTranscript ? "ihn" : "sie").")
                    .font(RatsFont.body(13)).foregroundStyle(RatsColor.secondary)
                    .fixedSize(horizontal: false, vertical: true)
            }
            TextEditor(text: $note.text)
                .font(RatsFont.body(isTranscript ? 16 : 14))
                // The system's own ground is a black box on the dark card.
                .scrollContentBackground(.hidden)
                .frame(minHeight: minHeight).padding(6)
                .overlay(alignment: .topLeading) {
                    if let placeholder, note.text.isEmpty {
                        // Where the text field puts its first line.
                        Text(placeholder)
                            .font(RatsFont.body(isTranscript ? 16 : 14)).foregroundStyle(RatsColor.muted)
                            .padding(.horizontal, 11).padding(.vertical, 14)
                            .allowsHitTesting(false)
                            .accessibilityHidden(true)
                    }
                }
                .overlay(feld.stroke(focused ? RatsColor.primary.opacity(0.5) : RatsColor.border))
                .disabled(!note.geladen)
                .focused($focused)
                .accessibilityLabel(name)
            if note.konflikt {
                VStack(alignment: .leading, spacing: 6) {
                    Text("Auf einem anderen Gerät wurde \(isTranscript ? "dieser Mitschrieb" : "diese Notiz") inzwischen geändert.").font(RatsFont.body(13))
                    HStack {
                        Button("Diese Fassung laden") { note.uebernehmen() }
                        Button("Meine behalten") { note.behalten() }
                    }
                    .font(RatsFont.body(13, weight: .medium)).foregroundStyle(RatsColor.primary)
                }
                .padding(10).background(RatsColor.warningTint, in: feld)
            }
            if note.line != nil || privacy != nil {
                HStack(alignment: .center, spacing: 8) {
                    if let line = note.line { NoteSaveLine(line: line) }
                    Spacer(minLength: 0)
                    if let privacy { NotePrivacySign(text: privacy) }
                }
            }
        }
        .task { await note.oeffnen(dk: dk, keyVersion: keyVersion) }
        .task(id: note.document) {
            note.ablegen()
            // 1,5 s Ruhe nach dem Tippen, dann verschlüsselt hinaus.
            guard note.ungespeichert else { return }
            try? await Task.sleep(for: .milliseconds(1500))
            guard !Task.isCancelled else { return }
            note.sichern()
        }
        .onChange(of: focused) { _, now in typing(now) }
        // Wer in dieser Pause weiterging, verlor den letzten Satz.
        .onDisappear {
            typing(false)
            note.sichern()
        }
        .onChange(of: scenePhase) { _, neu in if neu == .background { note.sichern() } }
    }
}

/// Whether the text in the field is saved — as on the web.
private struct NoteSaveLine: View {
    let line: NoteDraft.Line

    var body: some View {
        HStack(alignment: .firstTextBaseline, spacing: 6) {
            switch line {
            case .saving:
                sign { ProgressView().controlSize(.mini).scaleEffect(0.85) }
                Text("Speichert …")
            case .saved(let at):
                sign { RatsIcon(.check, size: 12).foregroundStyle(RatsColor.success) }
                Text("Aktuelle Version gespeichert" + (at.map { " · \($0)" } ?? ""))
            case .deleted:
                Text("Gelöscht")
            case .problem(let text):
                sign { RatsIcon(.triangleAlert, size: 12) }
                Text(text)
            }
        }
        .font(RatsFont.body(12))
        .foregroundStyle(isProblem ? RatsColor.warning : RatsColor.muted)
        .fixedSize(horizontal: false, vertical: true)
        .accessibilityElement(children: .combine)
    }

    /// One slot for every sign: the spinner is taller than the check, and
    /// without it the line jumped at each keystroke.
    private func sign(@ViewBuilder _ content: () -> some View) -> some View {
        content().frame(width: 12, height: 12)
            .alignmentGuide(.firstTextBaseline) { $0[.bottom] - 2 }
    }

    private var isProblem: Bool { if case .problem = line { true } else { false } }
}

/// The small lock at the bottom right of an open note: a tap says who can
/// read it. Until 28.12.2026 the sentence stood below every note (Tim: „dass
/// es immer so darunter steht, ist bescheuert"); the web has the same sign
/// (`SchlossZeichen`).
struct NotePrivacySign: View {
    let text: String
    @State private var shown = false

    var body: some View {
        Button { shown = true } label: {
            RatsIcon(.lock, size: 14)
                .foregroundStyle(RatsColor.muted)
                .frame(width: 44, height: 44)
                .contentShape(Rectangle())
        }
        .buttonStyle(RatsPlainButtonStyle())
        // 44 points to tap, without 44 points of empty line: the sign ends
        // where the field above it ends.
        .padding(.vertical, -11)
        .padding(.trailing, -13)
        .accessibilityLabel("Wer kann das lesen?")
        .popover(isPresented: $shown) {
            Text(text)
                .font(RatsFont.body(13)).foregroundStyle(RatsColor.text)
                .lineSpacing(2)
                .fixedSize(horizontal: false, vertical: true)
                .frame(width: 250, alignment: .leading)
                .padding(14)
                .presentationCompactAdaptation(.popover)
        }
        #if DEBUG
        // Visual QA: `simctl` cannot tap.
        .task { if ratsDebugValue("RATSLOTSE_DEBUG_NOTE_LOCK") != nil { try? await Task.sleep(for: .seconds(2)); shown = true } }
        #endif
    }
}
