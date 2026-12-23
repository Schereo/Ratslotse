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
                        NoteEditor(model: model, dk: dk, keyVersion: keyVersion, targetKind: targetKind, targetKey: targetKey)
                            .id("\(targetKind)|\(targetKey)|\(keyVersion)")
                        if model.feature("notizen-teilen") {
                            gemeinsamKnopf(dk: dk, keyVersion: keyVersion)
                        }
                    }
                }
            }
            Label {
                Text("Wird auf deinem Gerät verschlüsselt, bevor sie gespeichert wird. Ratslotse sieht nur den verschlüsselten Text.")
            } icon: { RatsIcon(.lock, size: 12) }
                .font(RatsFont.body(12)).foregroundStyle(RatsColor.muted)
        }
        .ratsCard()
        .sheet(item: $gemeinsam) { offen in
            SharedNotesSheet(model: model, dk: offen.dk, keyVersion: offen.keyVersion,
                             targetKind: targetKind, targetKey: targetKey, title: title,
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
                                         URLQueryItem(name: "target_key", value: targetKey)])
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

    @State private var keys: NoteKeysState?
    @State private var fehler: String?

    var body: some View {
        Group {
            if let fehler {
                Text(fehler).font(RatsFont.body(14)).foregroundStyle(RatsColor.secondary)
            } else if let keys {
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
            if let version = state.keys?.keyVersion { model.dropOutdatedNotesKey(current: version) }
            keys = state
            fehler = nil
        } catch {
            guard !Task.isCancelled else { return }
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
        arbeit = true
        defer { arbeit = false }
        do {
            let state: NoteKeysState = try await model.api.send("/api/notes/keys", method: .put, body: e.keys)
            // The server assigns the version (higher than any earlier one).
            let version = state.keys?.keyVersion ?? e.keys.key_version
            model.setNotesKey(e.dk, version: version)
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
        if model.notesOnDevice, await model.unlockNotesOnDevice() {
            if model.notesKey(version: keys.keyVersion) != nil { return }
            model.dropOutdatedNotesKey(current: keys.keyVersion)
        }
        guard passkeyWeg else {
            if !model.notesOnDevice { fehler = "Das hat nicht geklappt." }
            return
        }
        do {
            let dk = try await model.unlockNotesWithPasskey(passkeys)
            await offen(dk)
        } catch {
            fehler = PasskeyError.message(for: error)
        }
    }

    /// Offen — und liegt ein Anmelde-Passkey aus dieser Sitzung bereit, kommt
    /// er dazu: Die nächste Anmeldung öffnet die Notizen dann von selbst.
    private func offen(_ dk: Data) async {
        model.setNotesKey(dk, version: keys.keyVersion)
        if let state = await model.attachPendingNotesPasskey(dk: dk, keyVersion: keys.keyVersion) { neueKeys(state) }
    }

    private func mitPassphrase() async {
        guard let wrappedPassphrase = keys.wrappedPassphrase, !pass.isEmpty else { return }
        arbeit = true
        defer { arbeit = false }
        fehler = nil
        let (p, k) = (pass, keys)
        let dk: Data? = await Task.detached {
            NotesCrypto.unlock(passphrase: p, salt: k.salt, iterations: k.iterations, wrappedPassphrase: wrappedPassphrase)
        }.value
        guard let dk else { fehler = "Diese Passphrase passt nicht."; return }
        pass = ""
        await offen(dk)
    }

    private func mitNotfallCode() async {
        guard let wrappedRecovery = keys.wrappedRecovery else { return }
        arbeit = true
        defer { arbeit = false }
        fehler = nil
        let (c, k) = (code, keys)
        let dk: Data? = await Task.detached {
            NotesCrypto.unlock(recoveryCode: c, salt: k.salt, wrappedRecovery: wrappedRecovery)
        }.value
        guard let dk else { fehler = "Dieser Code passt nicht."; return }
        code = ""
        await offen(dk)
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

private struct NoteEditor: View {
    @State private var note: NoteDraft
    @Environment(\.scenePhase) private var scenePhase

    init(model: AppModel, dk: Data, keyVersion: Int, targetKind: String, targetKey: String) {
        _note = State(initialValue: NoteDraft(api: model.api, dk: dk, keyVersion: keyVersion,
                                              targetKind: targetKind, targetKey: targetKey))
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            if note.unlesbar {
                Text("Diese Notiz lässt sich mit dem jetzigen Schlüssel nicht lesen. Was du schreibst, ersetzt sie.")
                    .font(RatsFont.body(13)).foregroundStyle(RatsColor.secondary)
                    .fixedSize(horizontal: false, vertical: true)
            }
            TextEditor(text: $note.text)
                .font(RatsFont.body(14)).frame(minHeight: 110).padding(6)
                .overlay(feld.stroke(RatsColor.border))
                .disabled(!note.geladen)
                .accessibilityLabel("Meine Notiz")
            if note.konflikt {
                VStack(alignment: .leading, spacing: 6) {
                    Text("Auf einem anderen Gerät wurde diese Notiz inzwischen geändert.").font(RatsFont.body(13))
                    HStack {
                        Button("Diese Fassung laden") { Task { await note.laden() } }
                        Button("Meine behalten") { note.behalten() }
                    }
                    .font(RatsFont.body(13, weight: .medium)).foregroundStyle(RatsColor.primary)
                }
                .padding(10).background(RatsColor.warningTint, in: feld)
            }
            if let status = note.status {
                Text(status).font(RatsFont.mono(10)).foregroundStyle(RatsColor.muted)
                    .fixedSize(horizontal: false, vertical: true)
            }
        }
        .task { await note.laden() }
        .task(id: note.text) {
            // 1,5 s Ruhe nach dem Tippen, dann verschlüsselt hinaus.
            guard note.ungespeichert else { return }
            try? await Task.sleep(for: .milliseconds(1500))
            guard !Task.isCancelled else { return }
            note.sichern()
        }
        // Wer in dieser Pause weiterging, verlor den letzten Satz.
        .onDisappear { note.sichern() }
        .onChange(of: scenePhase) { _, neu in if neu == .background { note.sichern() } }
    }
}

/// What the field holds and where it stands with the server — an object of
/// its own, because a save outlives both the keystroke that started it and
/// the field. Tied to the field's task, the next keystroke cancelled a
/// request the server had already answered, and the save after it ran into
/// a "conflict" with the person's own text.
@MainActor
@Observable
private final class NoteDraft {
    var text = ""
    private(set) var status: String?
    private(set) var geladen = false
    private(set) var konflikt = false
    /// There is a note, but this key does not open it.
    private(set) var unlesbar = false

    @ObservationIgnored private var gespeichert = ""
    @ObservationIgnored private var version = 0
    /// Set up anew elsewhere: nothing sealed with this key goes out any more.
    @ObservationIgnored private var neuerSchluessel = false
    /// What this field has sent. If exactly that lies on the server, it is
    /// no other device's text (an answer got lost on the way).
    @ObservationIgnored private var gesendet: Set<String> = []
    @ObservationIgnored private var laeuft: Task<Void, Never>?

    @ObservationIgnored private let api: APIClient
    @ObservationIgnored private let dk: Data
    @ObservationIgnored private let keyVersion: Int
    @ObservationIgnored private let targetKind: String
    @ObservationIgnored private let targetKey: String

    init(api: APIClient, dk: Data, keyVersion: Int, targetKind: String, targetKey: String) {
        self.api = api
        self.dk = dk
        self.keyVersion = keyVersion
        self.targetKind = targetKind
        self.targetKey = targetKey
    }

    var ungespeichert: Bool { geladen && !konflikt && !neuerSchluessel && text != gespeichert }

    private func holen() async throws -> (eintrag: NoteEntry?, klartext: String?) {
        let list: NoteList = try await api.get(
            "/api/notes", query: [URLQueryItem(name: "target_kind", value: targetKind),
                                  URLQueryItem(name: "target_key", value: targetKey)])
        let n = list.notes.first { $0.kind == "note" }
        let klar = n.flatMap { NotesCrypto.decrypt(iv: $0.iv, ciphertext: $0.ciphertext, dk: dk, aad: aad) }
            .flatMap { try? JSONDecoder().decode(NoteDocument.self, from: $0) }?.text
        return (n, klar)
    }

    private var aad: Data { NotesCrypto.aad(targetKind: targetKind, targetKey: targetKey, kind: "note") }

    func laden() async {
        do {
            let (n, klar) = try await holen()
            unlesbar = n != nil && klar == nil
            version = n?.version ?? 0
            gespeichert = klar ?? ""
            text = gespeichert
            gesendet = []
            konflikt = false
            status = nil
            geladen = true
        } catch {
            status = "Die Notiz lässt sich gerade nicht laden."
        }
    }

    func behalten() {
        anstellen { [self] in
            // Den aktuellen Stand holen, nur um seine Version zu kennen.
            guard let da = try? await holen() else {
                status = "Nicht gespeichert — Verbindung prüfen."
                return
            }
            version = da.eintrag?.version ?? 0
            konflikt = false
            await senden()
        }
    }

    func sichern() {
        guard ungespeichert else { return }
        anstellen { [self] in if ungespeichert { await senden() } }
    }

    /// One after the other: the next save builds on the version of the last.
    private func anstellen(_ arbeit: @escaping @MainActor () async -> Void) {
        let vorher = laeuft
        laeuft = Task { await vorher?.value; await arbeit() }
    }

    private func senden(nochmal: Bool = true) async {
        let geschickt = text
        status = "Speichert …"
        do {
            if geschickt.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
                // Only the version this field knows: another device may have
                // added to the note since.
                if version > 0 || !gesendet.isEmpty {
                    try await api.sendVoid(pfad, method: .delete,
                                           query: [URLQueryItem(name: "version", value: String(version))])
                }
                version = 0
                gesendet = []
                status = "Gelöscht"
            } else {
                let klar = try JSONEncoder().encode(NoteDocument(text: geschickt))
                guard let blob = NotesCrypto.encrypt(klar, dk: dk, aad: aad) else { status = "Nicht gespeichert."; return }
                gesendet.insert(geschickt)
                let entry: NoteEntry = try await api.send(pfad, method: .put, body: NoteUpload(
                    iv: blob.iv, ciphertext: blob.ciphertext, keyVersion: keyVersion, version: version))
                version = entry.version
                status = "Gespeichert"
            }
            gespeichert = geschickt
            unlesbar = false
        } catch let e as APIError where e.statusCode == 409 {
            await abgewiesen(nochmal: nochmal)
        } catch {
            status = "Nicht gespeichert — Verbindung prüfen."
        }
    }

    /// 409: other keys, our own text, or really another device's.
    private func abgewiesen(nochmal: Bool) async {
        if let state: NoteKeysState = try? await api.get("/api/notes/keys"), state.keys?.keyVersion != keyVersion {
            neuerSchluessel = true
            status = "Nicht gespeichert: Deine Notizen wurden auf einem anderen Gerät neu eingerichtet. Kopier dir den Text und öffne die Seite neu."
            return
        }
        if nochmal, let da = try? await holen(), let n = da.eintrag, let klar = da.klartext, gesendet.contains(klar) {
            version = n.version
            await senden(nochmal: false)
            return
        }
        konflikt = true
        status = nil
    }

    private var pfad: String { "/api/notes/\(targetKind)/\(targetKey)/note" }
}
