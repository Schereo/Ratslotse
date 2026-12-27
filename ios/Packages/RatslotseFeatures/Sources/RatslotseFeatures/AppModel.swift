import Foundation
import Network
import Observation
import RatslotseAPI
import UIKit
import UserNotifications

public enum SessionState: Sendable, Equatable {
    case loading
    case loggedOut
    /// Wartet auf die eigene E-Mail-Bestätigung.
    case pending(User)
    /// Von einem Admin abgeschaltet. Eigener Fall, weil die App sonst zum
    /// Bestätigen einer längst bestätigten Adresse auffordert.
    case disabled(User)
    case active(User)
}

public enum AuthPresentation: Sendable, Equatable, Identifiable {
    case login
    case register
    case forgotPassword
    case resetPassword(token: String)
    /// Der Nachtrag nach „Mit Apple anmelden": Apple liefert den Namen nur bei
    /// der allerersten Autorisierung und nur, wenn man ihn nicht verbirgt —
    /// das Pflichtfeld der Registrierung erreicht diese Konten also nie.
    /// Steht hier und nicht als eigener Schirm, weil es dieselbe Bühne ist:
    /// Man ist gerade angekommen und noch nicht durch.
    case displayName

    public var id: String {
        switch self {
        case .login: "login"
        case .register: "register"
        case .forgotPassword: "forgot"
        case .resetPassword: "reset"
        case .displayName: "name"
        }
    }
}

public enum AppAppearance: String, CaseIterable, Sendable, Identifiable {
    case system
    case light
    case dark

    public var id: String { rawValue }
}

enum CouncilSection: String, CaseIterable, Identifiable, Sendable {
    case decisions = "Beschlüsse"
    case sessions = "Sitzungen"
    case map = "Mein Viertel"

    var id: String { rawValue }
}

struct LocationFilter: Equatable, Sendable {
    let slug: String
    let name: String
}

enum TabletPage: String, Sendable, Equatable {
    case analysis
    case subscriptions
    case saved
    case quiz
}

@MainActor
@Observable
public final class AppModel {
    public let api: APIClient
    public let sse: SSEClient
    public let router: AppRouter

    public var session: SessionState = .loading
    public var selectedTab: AppTab = .today
    var councilSection: CouncilSection = .decisions
    var tabletPage: TabletPage?
    public var navigation: [AppRoute] = []
    /// Eingeschaltete Feature-Schalter aus `/api/app-config`. Ein Schalter
    /// sagt, ob etwas schon so weit ist — keine Rechteprüfung (kern/features.py).
    public var features: Set<String> = []
    public func feature(_ key: String) -> Bool { features.contains(key) }

    /// Der entsperrte Notiz-Schlüssel dieser Sitzung (Plan
    /// `docs/plan-notizen-app.md`). Im Speicher, bis die App ihn nach einer
    /// Weile im Hintergrund von selbst vergisst; auf dem Gerät nur hinter
    /// Face ID (`NoteKeyVault`). Abmelden räumt beides.
    public private(set) var notesKey: Data?
    /// Which version of the server's keys `notesKey` is.
    public private(set) var notesKeyVersion: Int?
    /// Liegt der Schlüssel hinter Face ID auf diesem Gerät? Dann öffnet ein
    /// Blick die Notizen — ohne Passkey-Abfrage, ohne Passphrase.
    public private(set) var notesOnDevice = false
    /// An invite to a shared note waiting to be shown (`/notiz-einladung`).
    var noteInvite: NoteInviteRequest?
    /// After joining: open this shared note at its agenda item or decision —
    /// the `NoteCard` there picks it up.
    var pendingSharedNote: PendingSharedNote?
    private let noteVault = NoteKeyVault()
    private var notesBackgroundedAt: Date?
    /// So lange darf die App im Hintergrund liegen, bevor die Notizen wieder
    /// zu sind — kurz genug für ein liegengelassenes iPhone, lang genug, um
    /// zwischendurch etwas nachzuschlagen.
    static let notesAutoLock: TimeInterval = 5 * 60

    /// Offen — und auf diesem Gerät hinter Face ID gemerkt, wo es einen
    /// Gerätecode gibt (es gibt kein Merken ohne Schutz mehr).
    ///
    /// `owner`: the account the key was opened for. Face ID, a passkey and the
    /// passphrase take seconds; if the session ended meanwhile, the key must
    /// not end up with whoever signs in next.
    public func setNotesKey(_ dk: Data, version: Int, owner: Int?) {
        guard let owner, owner == user?.id else { return }
        openNotes(dk, version: version)
        notesOnDevice = noteVault.save(NoteDataKey(key: dk, version: version), owner: owner)
    }

    private func openNotes(_ dk: Data, version: Int) {
        notesKey = dk
        notesKeyVersion = version
        sendPendingNotes()
    }

    /// The open key, if it is the one the server's keys are about. For
    /// everything that writes: text sealed with an older key nobody opens.
    public func notesKey(version: Int) -> Data? {
        notesKeyVersion == version ? notesKey : nil
    }

    /// The server has other keys than this device („Neu anfangen" elsewhere):
    /// the old one opens nothing any more.
    public func dropOutdatedNotesKey(current version: Int) {
        if notesKey != nil, let mine = notesKeyVersion, mine < version { dropNotesKey() }
    }

    /// The wrapped keys the server last sent — for unlocking without a network.
    @ObservationIgnored var knownNoteKeys: NoteKeysState?

    /// The same, but a key stored without a number (before 23.12.2026) first
    /// proves itself on what is sealed with it: it may be the only way in left
    /// on this device. Without an answer from the server it stays.
    func settleNotesKey(current version: Int) async {
        if let dk = notesKey, notesKeyVersion == 0 {
            let owner = user?.id
            guard let list: NoteList = try? await api.get("/api/notes") else { return }
            var fits = list.notes.contains { n in
                n.keyVersion == version && n.document(dk: dk) != nil
            }
            // Only shared notes: their keys are wrapped with it.
            if !fits, feature("notizen-teilen") {
                guard let shared: SharedNoteKeys = try? await api.get("/api/shared-notes") else { return }
                fits = shared.notes.contains {
                    $0.key_version == version && NotesCrypto.decrypt(
                        iv: $0.key_iv, ciphertext: $0.key_ct, dk: dk, aad: NotesCrypto.sharedKeyAAD) != nil
                }
            }
            if fits { setNotesKey(dk, version: version, owner: owner); return }
        }
        dropOutdatedNotesKey(current: version)
    }

    private struct SharedNoteKeys: Decodable, Sendable {
        struct Note: Decodable, Sendable { let key_iv, key_ct: String; let key_version: Int }
        let notes: [Note]
    }

    /// Drafts of notes per account and target. In memory only; what is saved
    /// goes with the lock, what is not stays until it is.
    @ObservationIgnored private var noteDrafts: [String: NoteDraft] = [:]

    func noteDraft(targetKind: String, targetKey: String, title: String?, kind: String = NoteDraft.note) -> NoteDraft {
        let owner = user?.id ?? 0
        let id = "\(owner)|\(targetKind)|\(targetKey)|\(kind)|\(title ?? "")"
        if let draft = noteDrafts[id] { return draft }
        let draft = NoteDraft(api: api, owner: owner, defaults: defaults, targetKind: targetKind, targetKey: targetKey,
                              title: title, kind: kind)
        noteDrafts[id] = draft
        return draft
    }

    /// Text written without a connection in an earlier run of the app goes out
    /// as soon as the notes are open. Not only when its page opens again: the
    /// item may stand under another number by then.
    private func sendPendingNotes() {
        guard let owner = user?.id, let dk = notesKey, let version = notesKeyVersion else { return }
        for t in NotePending.targets(owner: owner, keyVersion: version, in: defaults) {
            let draft = noteDraft(targetKind: t.kind, targetKey: t.key, title: t.title, kind: t.note)
            Task {
                await draft.oeffnen(dk: dk, keyVersion: version)
                draft.sichern()
            }
        }
    }

    /// Signing out and „Neu anfangen": this account's, in memory and on the
    /// device. Another account's stay for when it signs in again.
    private func forgetNoteDrafts(owner: Int?) {
        guard let owner else { return }
        noteDrafts = noteDrafts.filter { !$0.key.hasPrefix("\(owner)|") }
        NotePending.clear(owner: owner, in: defaults)
    }

    /// Where „Alle als Datei sichern" writes. Readable text: gone with the lock.
    static let notesExportFile = FileManager.default.temporaryDirectory.appendingPathComponent("ratslotse-notizen.json")

    /// What stands on the device in plain text for sharing. Also at the start:
    /// the app may have been ended with the share sheet open.
    private static func clearReadableNotes() {
        try? FileManager.default.removeItem(at: notesExportFile)
        FolderPaper.clear()
    }

    public func restoreNotesKey(owner: Int) {
#if DEBUG
        // Visual QA: a notes key without typing a passphrase (`simctl`
        // cannot type) — `RATSLOTSE_DEBUG_NOTES_KEY=<base64>`.
        if notesKey == nil, let raw = ratsDebugValue("RATSLOTSE_DEBUG_NOTES_KEY"), let dk = Data(base64Encoded: raw) {
            openNotes(dk, version: 1)
            return
        }
        if ratsDebugValue("RATSLOTSE_DEBUG_NOTES_ON_DEVICE") != nil { notesOnDevice = true; return }
#endif
        guard notesKey == nil else { return }
        switch noteVault.stand(owner: owner) {
        case .legacy:
            // Von vor 12/2026, offen gemerkt: einmal noch ohne Rückfrage
            // öffnen und dabei hinter Face ID verlegen.
            if let dk = noteVault.loadLegacy(owner: owner) {
                openNotes(dk.key, version: dk.version)
                notesOnDevice = noteVault.save(dk, owner: owner)
                if !notesOnDevice { noteVault.delete(owner: owner) }
            }
        case .protected:
            notesOnDevice = true
        case .none:
            notesOnDevice = false
        }
    }

    /// Öffnen mit Face ID, Touch ID oder Gerätecode. `false`, wenn abgebrochen
    /// oder der Schlüssel nicht mehr da ist.
    public func unlockNotesOnDevice() async -> Bool {
        guard let owner = user?.id else { return false }
        let vault = noteVault
        let dk = await Task.detached { vault.load(owner: owner, reason: "Deine Notizen öffnen") }.value
        guard user?.id == owner else { return false }
        guard let dk else {
            notesOnDevice = vault.stand(owner: owner) == .protected
            return false
        }
        openNotes(dk.key, version: dk.version)
        return true
    }

    /// Automatisch sperren: Nach `notesAutoLock` im Hintergrund vergisst die
    /// App den Schlüssel; auf dem Gerät bleibt er hinter Face ID liegen.
    func notesScenePhase(active: Bool) {
        if !active {
            if notesBackgroundedAt == nil { notesBackgroundedAt = Date() }
            return
        }
        if let since = notesBackgroundedAt, Date().timeIntervalSince(since) > Self.notesAutoLock {
            notesKey = nil
            noteDrafts = noteDrafts.filter { $0.value.offen }
            Self.clearReadableNotes()
        }
        notesBackgroundedAt = nil
        // Without a connection when it was written: now perhaps with one.
        // Only this account's — the token is the one signed in now.
        if let owner = user?.id {
            for (id, draft) in noteDrafts where id.hasPrefix("\(owner)|") { draft.sichern() }
            sendPendingNotes()
        }
    }

    /// Vergessen, auch auf dem Gerät — nach „Neu anfangen".
    public func forgetNotesKey() {
        forgetNoteDrafts(owner: angemeldetesKonto?.id)
        dropNotesKey()
    }

    private func dropNotesKey() {
        notesKey = nil
        knownNoteKeys = nil
        notesKeyVersion = nil
        notesOnDevice = false
        if let owner = user?.id { noteVault.delete(owner: owner) }
    }

    /// Ein Anmelde-Passkey, dessen Notiz-Schlüssel bereitliegt, aber noch
    /// nicht verpackt ist (`AppModel+Passkeys.swift`). Nur im Speicher.
    var pendingNotesPasskey: PendingNotesPasskey?
    /// Ob `/api/app-config` schon geantwortet hat (oder gescheitert ist). Ein
    /// Deep-Link beim Kaltstart kommt oft VOR der Antwort — bis dahin heißt ein
    /// leeres `features` „weiß noch nicht", nicht „aus".
    public var featuresLoaded = false
    /// Lottis Blatt soll über „Heute" aufgehen — gesetzt von `/dashboard?lotti=1`
    /// (`AppRoute.assistant`), eingelöst oder verworfen von `LottiHost`. Eine
    /// Bitte und kein sofortiges Öffnen, weil der Link beim Kaltstart vor
    /// `/api/app-config` und vor der Anmeldung ankommt.
    var lottiRequested = false
    /// Ein Beschlussort von der Stadtkarte (Ebene „Themen-Orte"), den die
    /// Beschluss-Suche als Filter übernehmen soll — wie `punktHref` im Web,
    /// das auf `/council?location=…` zeigt. Die Suche liest ihn beim Erscheinen
    /// und setzt ihn zurück.
    var pendingLocationFilter: LocationFilter?
    public var authPresentation: AuthPresentation?
    public var questionPrefill = ""
    /// Eine Frage, die auf der Heute-Seite getippt und abgeschickt wurde:
    /// „Frag den Rat“ stellt sie beim Öffnen sofort, statt sie nur ins Feld
    /// zu legen (Tim, 09.09.2026 — vorher wechselte ein Tipp in die Kachel
    /// nur die Ansicht).
    public var pendingQuestion: String?
    public var questionShareToken: String?
    public var isOffline = false
    public var updateRequired = false
    public var updateNotice: String?
    public var alertMessage: String?
    /// Zählt bestätigte Kartenaktionen (Merken aus dem Kontextmenü) — der
    /// Auslöser für das Erfolgs-Feedback in der Hand.
    public var actionFeedback = 0
    public var hasRecoverableResearch = false
    public var onboardingStep: Int?
    public var badgeSnapshot: BadgeSnapshot?
    public var badgeCelebration: EarnedBadge?
    public var appearance: AppAppearance
    public var activeConversationID: Int?

    private let network = NetworkMonitor()
    private let defaults: UserDefaults
    private var pendingPushToken: String?
    /// The kind of mail the app was opened from (`?von=` on a mail link),
    /// until the next area report carries it — see `reportActivityArea()`.
    private var pendingMailOrigin: String?
    private var conversationSavingPreferenceOverride: Int?
    private var badgeCelebrationQueue: [EarnedBadge] = []

    private static let onboardingDoneKey = "ratslotse.onboarding.done"
    private static let onboardingStepKey = "ratslotse.onboarding.step"
    private static let legacyIntroKey = "ratslotse.intro.done"
    private static let pushPrimerSnoozeKey = "ratslotse.push-primer.snoozed-until"
    private static let appearanceKey = "ratslotse.appearance"
    private static let activeConversationKeyPrefix = LocalAccountData.activeConversationPrefix
    private static let cachedUserKey = "ratslotse.account.offline-user"

    public init(
        api: APIClient = APIClient(),
        sse: SSEClient = SSEClient(),
        router: AppRouter = AppRouter(),
        defaults: UserDefaults = .standard
    ) {
        self.api = api
        self.sse = sse
        self.router = router
        self.defaults = defaults
        appearance = AppAppearance(rawValue: defaults.string(forKey: Self.appearanceKey) ?? "") ?? .system
        activeConversationID = nil
        if defaults.object(forKey: Self.onboardingDoneKey) != nil
            || defaults.object(forKey: Self.legacyIntroKey) != nil {
            onboardingStep = nil
        } else {
            onboardingStep = min(3, max(0, defaults.integer(forKey: Self.onboardingStepKey)))
        }
        network.onStatusChange = { [weak self] available in
            Task { @MainActor in self?.isOffline = !available }
        }
        network.start()
        Self.clearReadableNotes()
        // Ein 401 mitten in der Sitzung meldet der Client hier — einmal, s.
        // `APIClient.onUnauthorized`.
        let client = api
        Task {
            await client.onUnauthorized { [weak self] in await self?.sessionExpired() }
        }
    }

    public var user: User? {
        switch session {
        case .pending(let user), .active(let user): user
        default: nil
        }
    }

    public func setAppearance(_ appearance: AppAppearance) {
        self.appearance = appearance
        defaults.set(appearance.rawValue, forKey: Self.appearanceKey)
    }

    var conversationSavingPreference: Int? {
        conversationSavingPreferenceOverride ?? user?.savesConversations
    }

    public func bootstrap() async {
        let hasStoredToken = await api.restoreAccessToken() != nil
        let offlineUser = hasStoredToken ? cachedUserForOffline() : nil
        // Render the last verified shell immediately. Configuration and
        // account refresh continue below without holding the launch screen.
        if let offlineUser { applyLocalUser(offlineUser) }

        do {
            let config: AppConfiguration = try await api.get("/api/app-config")
            updateNotice = config.notice
            features = Set(config.features)
            featuresLoaded = true
            let build = Int(Bundle.main.object(forInfoDictionaryKey: "CFBundleVersion") as? String ?? "0") ?? 0
            if config.minBuild > build {
                updateRequired = true
                session = .loggedOut
                return
            }
        } catch {
            // Compatibility config is a safeguard, never a launch dependency.
        }
        featuresLoaded = true

        guard hasStoredToken else {
            session = .loggedOut
            return
        }
        do {
            let me: User = try await api.get("/api/auth/me")
            try await accept(user: me)
        } catch let error as APIError where error.isUnauthorized {
            try? await api.setAccessToken(nil)
            defaults.removeObject(forKey: Self.cachedUserKey)
            session = .loggedOut
        } catch {
            // Keep the last verified local account active while the server is
            // unreachable. The access token itself remains exclusively in the
            // Keychain and a real 401 still logs the account out above.
            if let offlineUser {
                applyLocalUser(offlineUser)
            } else {
                session = .loggedOut
                if !isOffline { alertMessage = error.localizedDescription }
            }
        }
    }

    public func login(email: String, password: String) async throws {
        struct Body: Codable, Sendable { let email: String; let password: String }
        let user: User = try await api.send(
            "/api/auth/login", body: Body(email: email, password: password)
        )
        try await accept(user: user)
        authPresentation = nil
    }

    public func register(email: String, password: String, displayName: String?) async throws {
        struct Body: Codable, Sendable {
            let email: String
            let password: String
            let display_name: String?
        }
        let user: User = try await api.send(
            "/api/auth/register",
            body: Body(email: email, password: password, display_name: displayName)
        )
        try await accept(user: user)
        authPresentation = nil
    }

    public func signInWithApple(
        identityToken: String,
        givenName: String?,
        familyName: String?
    ) async throws {
        struct Body: Codable, Sendable {
            let identity_token: String
            let given_name: String?
            let family_name: String?
        }
        let user: User = try await api.send(
            "/api/auth/apple",
            body: Body(identity_token: identityToken, given_name: givenName, family_name: familyName)
        )
        try await accept(user: user)
        // Ohne Namen ist die Anmeldung noch nicht fertig: Der Name ist seit
        // 09/2026 Pflicht, und dieser Weg führt an dem Formular vorbei, das
        // ihn verlangt. Ein Apple-Konto OHNE Namen ist dabei praktisch immer
        // ein frisch entstandenes — der Alt-Bestand trägt einen.
        authPresentation = (user.displayName ?? "").trimmingCharacters(in: .whitespaces).isEmpty
            ? .displayName
            : nil
    }

    /// Anzeigename setzen. Eine Stelle für beide Aufrufer (Konto-Seite und der
    /// Nachtrag nach der Apple-Anmeldung) — der Endpunkt weist einen leeren
    /// Namen ab, also wird hier gar nicht erst einer geschickt.
    public func setDisplayName(_ name: String) async throws {
        struct Body: Codable, Sendable { let display_name: String }
        let sauber = name.trimmingCharacters(in: .whitespaces)
        guard !sauber.isEmpty else { return }
        let _: JSONValue = try await api.send(
            "/api/account/display-name", body: Body(display_name: sauber)
        )
        await refreshAccount()
    }

    public func forgotPassword(email: String) async throws {
        struct Body: Codable, Sendable { let email: String }
        struct Response: Codable, Sendable { let ok: Bool }
        let _: Response = try await api.send("/api/auth/forgot-password", body: Body(email: email))
    }

    public func resetPassword(token: String, password: String) async throws {
        struct Body: Codable, Sendable { let token: String; let new_password: String }
        let user: User = try await api.send(
            "/api/auth/reset-password", body: Body(token: token, new_password: password)
        )
        // Wie beim Bestätigungslink: Eine laufende Sitzung wechselt nie still
        // in ein anderes Konto (das Backend lehnt das inzwischen selbst ab).
        if let angemeldet = angemeldetesKonto?.id, angemeldet != user.id {
            authPresentation = nil
            alertMessage = "Dieser Link gehört zu einem anderen Konto."
            return
        }
        // Ohne Sitzung meldet ein Reset-Link nicht an — das Backend legt dann
        // kein Token bei. Sonst landete eine abgemeldete App im Konto dessen,
        // der den Link verschickt hat (zweite Prüfung 10/2026, F9).
        guard user.accessToken != nil else {
            authPresentation = .login
            alertMessage = "Dein Passwort ist geändert. Bitte melde dich damit an."
            return
        }
        try await accept(user: user)
        authPresentation = nil
    }

    /// Einen Bestätigungslink aus der Mail einlösen.
    ///
    /// **Ein Link meldet niemanden an.** Bis 10/2026 übernahm die App das
    /// Konto aus der Antwort ungefragt — wer seinen eigenen Link herumschickte,
    /// hatte danach die App eines anderen in seinem Konto und las mit, was dort
    /// eingegeben wurde (Sicherheitsprüfung 10/2026, F6/F8). Jetzt gilt: Die
    /// Antwort wird nur übernommen, wenn sie zum angemeldeten Konto gehört und
    /// ein Token trägt — das Backend legt eines nur noch dann bei. Ohne
    /// Anmeldung geht es über den Anmelde-Bildschirm; der Link bleibt dabei
    /// gültig.
    public func verifyEmail(token: String) async {
        struct Body: Codable, Sendable { let token: String }
        let angemeldet = angemeldetesKonto?.id
        do {
            let user: User = try await api.send("/api/auth/verify-email", body: Body(token: token))
            guard let angemeldet, user.id == angemeldet, user.accessToken != nil else {
                alertMessage = "Die Adresse ist bestätigt. Bitte melde dich an."
                if angemeldet == nil { authPresentation = .login }
                return
            }
            try await accept(user: user)
            alertMessage = "Deine E-Mail-Adresse ist bestätigt."
        } catch {
            alertMessage = error.localizedDescription
            if angemeldet == nil { authPresentation = .login }
        }
    }

    /// Das Konto der laufenden Sitzung, gleich in welchem Zustand.
    private var angemeldetesKonto: User? {
        switch session {
        case .pending(let user), .active(let user), .disabled(let user): user
        default: nil
        }
    }

    /// Einen Adresswechsel anstoßen. Bestätigt wird mit dem Passwort, bei
    /// Apple-Konten ohne eigenes Passwort mit einem frischen
    /// Apple-Identity-Token, bei Passkey-Konten mit dem Passkey. Bis der Link
    /// in der neuen Mailbox geklickt ist, ändert sich nichts;
    /// `user.pendingEmail` trägt so lange das Ziel.
    public func changeEmail(newEmail: String, password: String = "",
                            appleIdentityToken: String = "",
                            passkey: PasskeyAssertionCredential? = nil) async throws {
        struct Body: Codable, Sendable {
            let new_email: String
            let current_password: String
            let apple_identity_token: String
            /// Fehlt er, fehlt der Schlüssel ganz (`encodeIfPresent`) — der
            /// Server nimmt dann Passwort oder Apple.
            let passkey: PasskeyAssertionCredential?
        }
        let user: User = try await api.send(
            "/api/account/change-email",
            body: Body(new_email: newEmail, current_password: password,
                       apple_identity_token: appleIdentityToken, passkey: passkey)
        )
        try await accept(user: user)
    }

    /// Einen schwebenden Adresswechsel verwerfen — der Link wird ungültig.
    public func cancelEmailChange() async throws {
        let user: User = try await api.sendWithoutBody("/api/account/change-email", method: .delete)
        try await accept(user: user)
    }

    /// Die Adresse mit dem sechsstelligen Code aus der Mail bestätigen — für
    /// den Fall, dass die Mail auf einem anderen Gerät liegt. Der Code gehört
    /// zur laufenden Sitzung; ein Link aus der Mail greift dagegen nur dort,
    /// wo man angemeldet ist.
    public func verifyCode(_ code: String) async throws {
        struct Body: Codable, Sendable { let code: String }
        let user: User = try await api.send("/api/auth/verify-code", body: Body(code: code))
        try await accept(user: user)
    }

    public func resendVerification() async throws {
        struct Response: Codable, Sendable { let ok: Bool }
        let _: Response = try await api.sendWithoutBody("/api/auth/resend-verification")
    }

    public func refreshAccount() async {
        do {
            let me: User = try await api.get("/api/auth/me")
            try await accept(user: me)
        } catch let error as APIError where error.isUnauthorized {
            try? await api.setAccessToken(nil)
            defaults.removeObject(forKey: Self.cachedUserKey)
            session = .loggedOut
        } catch {
            if user == nil && !isOffline { alertMessage = error.localizedDescription }
        }
    }

    func setConversationSaving(_ enabled: Bool) async throws {
        struct Body: Codable, Sendable { let an: Bool }
        struct Response: Codable, Sendable {
            let setting: Int

            enum CodingKeys: String, CodingKey {
                case setting = "saves_conversations"
            }
        }

        let response: Response = try await api.send(
            "/api/council/conversations/setting",
            body: Body(an: enabled)
        )
        conversationSavingPreferenceOverride = response.setting
        if !enabled {
            setActiveConversationID(nil)
            lottiConversationID = nil
        }
    }

    /// Lottis laufendes Gespräch — **nicht** das des Ratsgesprächs.
    ///
    /// **Warum getrennt.** Ein Gespräch trägt im Konto eine Art (`kind`:
    /// `ask` oder `lotti`). Wer beide Flächen durch dieselbe Kennung
    /// schickte, hängte Lotti-Runden an ein Ratsgespräch und umgekehrt — die
    /// Liste „Gespräche" zeigte dann Mischwesen, und das Abzeichen log.
    /// Gemerkt wird sie nur für die Laufzeit: Das Blatt ist ein Gespräch über
    /// EINEN Screen, kein Protokoll über Tage.
    var lottiConversationID: Int?

    /// Was Lotti erklären soll — der aktuelle Screen als Web-Route.
    ///
    /// **Keine zweite Tabelle** (`ExplainScreen.from`): Die Abbildung Screen
    /// → Adresse ist dieselbe, die das Teilen benutzt. Hier wird nur
    /// entschieden, WELCHE Route gerade gilt — die oberste der Navigation,
    /// sonst die Seite des Tabs.
    ///
    /// `nil` heißt: Hier gibt es Lotti nicht (Konto, Admin) — dann steht auch
    /// kein Knopf da.
    public var currentExplainScreen: ExplainScreen? {
        if let route = navigation.last { return ExplainScreen.from(route) }
        if let tabletPage {
            switch tabletPage {
            case .analysis: return ExplainScreen.from(.analysis)
            case .subscriptions: return ExplainScreen.from(.subscriptions)
            case .quiz: return ExplainScreen.from(.quiz(area: nil))
            case .saved: return ExplainScreen.from(.saved)
            }
        }
        switch selectedTab {
        case .today: return ExplainScreen.from(.tab(.today))
        case .questions: return ExplainScreen.from(.tab(.questions))
        case .topics: return ExplainScreen.from(.tab(.topics))
        case .account: return nil
        case .council:
            switch councilSection {
            case .decisions: return ExplainScreen(route: "/council?tab=decisions")
            case .sessions: return ExplainScreen(route: "/council?tab=sessions")
            case .map: return ExplainScreen.from(.district(id: nil))
            }
        }
    }

    /// Wovon eine geschobene Seite handelt, sobald sie es geladen hat —
    /// der Beschlusstitel, der Name der Idee, das Gremium der Sitzung.
    /// Gesetzt über `lottiPageTitle(_:for:model:)`.
    public var pageTitles: [AppRoute: String] = [:]

    /// Height of the bar a pushed page has at its bottom (`FollowAlongView`);
    /// Lotti's button floats above it.
    var pageBarHeight: Double = 0

    /// Die Überschrift, die im Lotti-Blatt als „Du bist auf: …" steht.
    ///
    /// Erst der geladene Name der Seite, wie im Web (dort die `h1`); die
    /// Gattung nur, solange er fehlt. Bis 10/2026 stand auf jedem Beschluss
    /// „Du bist auf: Ein Beschluss".
    public var currentScreenTitle: String {
        if let route = navigation.last {
            if let title = pageTitles[route] { return title }
            switch route {
            case .decision: return "Ein Beschluss"
            case .movement: return "Eine Idee aus anderen Städten"
            case .ideas: return "Ideen aus anderen Städten"
            case .sessions: return "Eine Sitzung"
            case .followAlong: return "Mitlesen"
            case .person: return "Eine Person im Rat"
            case .topic: return "Ein Themenfeld"
            case .place: return "Ein Ort in Oldenburg"
            case .district: return "Mein Viertel"
            case .quiz: return "Quiz"
            case .subscriptions: return "Abos"
            case .analysis: return "Auswertung"
            case .saved: return "Merkliste"
            case .majorities: return "Mehrheitsrechner"
            case .sessionFolder: return "Sitzungsmappe"
            case .notes: return "Meine Notizen"
            default: break
            }
        }
        switch selectedTab {
        case .today: return "Heute"
        case .questions: return "Frag den Rat"
        case .topics: return "Meine Themen"
        case .account: return "Mein Konto"
        case .council:
            switch councilSection {
            case .decisions: return "Beschlüsse"
            case .sessions: return "Sitzungen"
            case .map: return "Mein Viertel"
            }
        }
    }

    /// Follows the conversation named by a closing frame. A dead id must go:
    /// sent along again, it keeps every further round from being stored.
    /// `asker` is the account that asked — an answer may outlast a sign-out.
    func followConversation(_ event: SSEEvent, asker: Int?) {
        guard asker != nil, user?.id == asker else { return }
        if let id = event.conversationID { setActiveConversationID(id) }
        else if event.conversationIsGone { setActiveConversationID(nil) }
    }

    public func setActiveConversationID(_ id: Int?) {
        activeConversationID = id
        guard let user else { return }
        let key = Self.activeConversationKeyPrefix + String(user.id)
        if let id { defaults.set(id, forKey: key) }
        else { defaults.removeObject(forKey: key) }
    }

    public func refreshBadges(celebrate: Bool = true) async {
        guard user?.isActive == true else { return }
        do {
            let snapshot: BadgeSnapshot = try await api.get("/api/badges")
            badgeSnapshot = snapshot
            guard celebrate else { return }
            let queued = Set(badgeCelebrationQueue.map(\.id) + [badgeCelebration?.id].compactMap { $0 })
            badgeCelebrationQueue.append(contentsOf: snapshot.newlyEarned.filter { !queued.contains($0.id) })
            showNextBadgeCelebrationIfNeeded()
        } catch {
            // Abzeichen sind eine motivierende Zusatzfunktion. Ein Fehler darf
            // Anmeldung, Navigation oder die eigentliche Aktion nie blockieren.
        }
    }

    public func reportBadgeEvent(_ type: String, key: String? = nil) async {
        struct Body: Codable, Sendable { let type: String; let key: String? }
        do {
            try await api.sendVoid("/api/badges/event", body: Body(type: type, key: key))
            await refreshBadges()
        } catch {
            // Fire-and-forget wie im Web: Die Nutzerhandlung bleibt maßgeblich.
        }
    }

    /// A UI action without an endpoint of its own — the same names as the
    /// web's `reportUiEvent` (`UI_EVENTS` in `routers/feedback.py`), counted
    /// per account and day. Without an account there is nothing to count.
    public func reportUiEvent(_ kind: String) async {
        guard user != nil else { return }
        struct Body: Codable, Sendable { let kind: String }
        try? await api.sendVoid("/api/activity/event", body: Body(kind: kind))
    }

    /// Ein Ereignis aus Lottis Blatt zählen — je Konto und Tag, sonst nichts.
    ///
    /// Dieselben Namen wie im Web (`ASSISTANT_EVENTS` im Router): `open`,
    /// `nudge_shown`, `nudge_accepted`, `nudge_dismissed`. Ein unbekannter
    /// Name wird vom Server abgewiesen, statt still gezählt zu werden.
    public func reportAssistantEvent(_ kind: String) async {
        struct Body: Codable, Sendable { let kind: String }
        // Fire-and-forget: Ein Zähler darf nichts kosten, auch keine Meldung.
        try? await api.sendVoid("/api/council/assistant/event", body: Body(kind: kind))
    }

    public func markExplorationStep(_ step: String) async {
        struct Body: Codable, Sendable { let steps: [String]; let celebrated: Bool? }
        guard let current: JSONValue = try? await api.get("/api/onboarding") else { return }
        var steps = current.object?["steps"]?.array?.compactMap(\.string) ?? []
        guard !steps.contains(step) else {
            await refreshBadges()
            return
        }
        steps.append(step)
        let _: JSONValue? = try? await api.send(
            "/api/onboarding", body: Body(steps: steps, celebrated: nil)
        )
        await refreshBadges()
    }

    public func dismissBadgeCelebration() {
        badgeCelebration = nil
        showNextBadgeCelebrationIfNeeded()
    }

    private func showNextBadgeCelebrationIfNeeded() {
        guard badgeCelebration == nil, !badgeCelebrationQueue.isEmpty else { return }
        badgeCelebration = badgeCelebrationQueue.removeFirst()
    }

    public func adopt(user: User) async throws {
        try await accept(user: user)
    }

    /// `owner`: whose drafts go, if the account may be gone already (deleted).
    public func logout(owner: Int? = nil) async {
        // Now: a 401 to one of the calls below ends the session on the way
        // (`sessionExpired`), and with it the answer to whose drafts these are.
        let owner = owner ?? angemeldetesKonto?.id
        if let token = pendingPushToken {
            struct Body: Codable, Sendable { let token: String }
            try? await api.sendVoid("/api/push/unregister", body: Body(token: token))
        }
        try? await api.sendVoid("/api/auth/logout")
        try? await api.setAccessToken(nil)
        // Ältere App-Fassungen legten API-Antworten samt Token im
        // gemeinsamen Zwischenspeicher ab; beim Abmelden räumen wir ihn leer.
        URLCache.shared.removeAllCachedResponses()
        // Ebenso das Sitzungs-Cookie, das ältere Fassungen im gemeinsamen
        // Cookie-Speicher abgelegt haben (zweite Prüfung 10/2026, F12).
        let cookieSpeicher = HTTPCookieStorage.shared
        for cookie in cookieSpeicher.cookies ?? [] where cookie.domain.hasSuffix("ratslotse.de") {
            cookieSpeicher.deleteCookie(cookie)
        }
        pendingPushToken = nil
        // Not when the server ends the session: signed in again, the person
        // finds what had not been saved.
        forgetNoteDrafts(owner: owner)
        forgetLocalAccount()
    }

    /// Der Server hat das Token mitten in der Sitzung abgelehnt (401) —
    /// Passwort woanders geändert, Token widerrufen, Konto gelöscht. Dasselbe
    /// Aufräumen wie beim Abmelden, nur ohne die Server-Aufrufe: Das Token
    /// gilt ohnehin nicht mehr. Zweimal gerufen schadet nicht.
    func sessionExpired() async {
        if case .loggedOut = session { return }
        // Beim Start (noch kein Konto im Bild) still — wie bisher in `bootstrap`.
        let warAngemeldet = user != nil
        try? await api.setAccessToken(nil)
        forgetLocalAccount()
        if warAngemeldet { alertMessage = "Du wurdest abgemeldet. Bitte melde dich erneut an." }
    }

    /// Alles, was am Konto hing, aus dem Speicher und vom Gerät — auch beim
    /// Löschen des Kontos, das hierüber abmeldet.
    private func forgetLocalAccount() {
        conversationSavingPreferenceOverride = nil
        // Auch Lottis Gespräch: Ein neues Konto darf nicht in das alte
        // weiterschreiben.
        lottiConversationID = nil
        badgeSnapshot = nil
        badgeCelebration = nil
        badgeCelebrationQueue.removeAll()
        activeConversationID = nil
        tabletPage = nil
        navigation.removeAll()
        defaults.removeObject(forKey: Self.cachedUserKey)
        // Zuletzt angesehene Beschlüsse, Karten-Ebenen, Lottis Anstupser —
        // bis 10/2026 blieben sie für das nächste Konto liegen.
        LocalAccountData.clear(defaults)
        // Der Notiz-Schlüssel gehört dem Konto, nicht dem Gerät.
        notesKey = nil
        knownNoteKeys = nil
        notesKeyVersion = nil
        noteVault.delete()
        Self.clearReadableNotes()
        pendingNotesPasskey = nil
        // A mail link opened under this account must not count for the next.
        pendingMailOrigin = nil
        session = .loggedOut
    }

    public func handle(url: URL) {
        if let origin = router.mailOrigin(of: url) { pendingMailOrigin = origin }
        guard let route = router.route(for: url) else { return }
        handle(route: route)
    }

    // MARK: - Area count per account

    /// The web path of the screen on top — what `reportActivityArea()` sends.
    /// `nil` where the screen is no page of its own.
    var currentActivityPath: String? {
        if let route = navigation.last { return router.activityPath(for: route) }
        if let tabletPage {
            switch tabletPage {
            case .analysis: return router.activityPath(for: .analysis)
            case .subscriptions: return router.activityPath(for: .subscriptions)
            case .quiz: return router.activityPath(for: .quiz(area: nil))
            case .saved: return router.activityPath(for: .saved)
            }
        }
        switch selectedTab {
        case .council:
            switch councilSection {
            case .decisions: return "/council?tab=decisions"
            case .sessions: return "/council?tab=sessions"
            case .map: return router.activityPath(for: .district(id: nil))
            }
        default: return router.activityPath(for: .tab(selectedTab))
        }
    }

    /// Changes with every screen that comes on top, also when the next one
    /// has the same path one level deeper (decision → linked decision), and
    /// with the account — `NativeRootView` reports once per value. Not the
    /// whole session: a refreshed profile is no new visit.
    var activityKey: String {
        guard case .active(let user) = session else { return "" }
        return "\(user.id)|\(navigation.count)|\(currentActivityPath ?? "")"
    }

    /// Tells the server which area the account is in, and once the kind of
    /// mail the app was opened from. Signed in only, like the web
    /// (`lib/aufrufe-melden.ts`): the count belongs to the account and is
    /// named in the privacy policy. A mail link opened while signed out waits
    /// in memory until someone signs in during the same run of the app.
    func reportActivityArea() async {
        guard case .active = session, let path = currentActivityPath else { return }
        struct Body: Encodable, Sendable { let route: String; let von: String? }
        let origin = pendingMailOrigin
        pendingMailOrigin = nil
        do {
            try await api.sendVoid("/api/activity/page", body: Body(route: path, von: origin))
        } catch {
            // Not delivered: the next report carries the origin again.
            if pendingMailOrigin == nil { pendingMailOrigin = origin }
        }
    }

    public func handle(pushPath: String) {
        guard pushPath.hasPrefix("/"), let route = router.route(forPath: pushPath) else { return }
        handle(route: route)
    }

    public func handle(route: AppRoute) {
        tabletPage = nil
        switch route {
        case .tab(let tab):
            selectedTab = tab
            if tab == .council { councilSection = .decisions }
            navigation.removeAll()
        case .assistant:
            // Erst Heute, wie `/dashboard` ohne Parameter — Lotti erklärt
            // dann die Seite, auf der man steht. Ob der Schalter an ist,
            // entscheidet `LottiHost`: Hier ist er beim Kaltstart oft noch
            // gar nicht bekannt.
            handle(route: .tab(.today))
            lottiRequested = true
        case .question(let prefill, let share):
            selectedTab = .questions
            questionPrefill = prefill ?? ""
            questionShareToken = share
            navigation.removeAll()
        case .verifyEmail(let token):
            Task { await verifyEmail(token: token) }
        case .resetPassword(let token): authPresentation = .resetPassword(token: token)
        case .web(let url): UIApplication.shared.open(url)
        // Kein Ziel im Stapel, sondern ein Blatt über allem (`NoteInviteSheet`):
        // Wer eingeladen wurde, landet nach dem Beitreten am Punkt oder
        // Beschluss — dorthin führt erst das Blatt.
        case let .noteInvite(id, address, secret):
            noteInvite = NoteInviteRequest(inviteID: id, address: address, secret: secret)
        // An item belongs to its session: the iPad sidebar marks „Sitzungen",
        // and going back leads there instead of to „Start".
        case .sessions, .agendaItem:
            selectedTab = .council
            councilSection = .sessions
            navigation = [route]
        case let .followAlong(ksinr, _):
            // The way back leads to the agenda, as when one came from there.
            selectedTab = .council
            councilSection = .sessions
            navigation = [.sessions(ksinr: ksinr, tops: []), route]
        default:
            selectedTab = tab(for: route)
            navigation = [route]
        }
    }

    public func registerPushToken(_ token: String) async {
        pendingPushToken = token
        guard case .active = session else { return }
        struct Body: Codable, Sendable { let token: String; let platform: String }
        try? await api.sendVoid("/api/push/register", body: Body(token: token, platform: "ios"))
        await refreshBadges()
    }

    public func requestPushPermission() async -> Bool {
        do {
            let granted = try await UNUserNotificationCenter.current().requestAuthorization(
                options: [.alert, .badge, .sound]
            )
            if granted { UIApplication.shared.registerForRemoteNotifications() }
            return granted
        } catch { return false }
    }

    public func beginOnboarding(with presentation: AuthPresentation = .register) {
        persistOnboarding(step: 1)
        guard user?.isActive != true else { return }
        authPresentation = presentation
    }

    public func advanceOnboarding(to step: Int) async {
        let next = min(3, max(1, step))
        persistOnboarding(step: next)
        await reportOnboarding(step: next)
    }

    public func completeOnboarding() async {
        defaults.set(true, forKey: Self.onboardingDoneKey)
        defaults.set(true, forKey: Self.legacyIntroKey)
        defaults.removeObject(forKey: Self.onboardingStepKey)
        // The regular reminder on "Heute" should not ask again immediately
        // after this flow has already offered the system permission dialog.
        defaults.set(
            Date().addingTimeInterval(7 * 24 * 60 * 60).timeIntervalSince1970 * 1000,
            forKey: Self.pushPrimerSnoozeKey
        )
        onboardingStep = nil
        await reportOnboarding(step: 3, done: true)
        await reportBadgeEvent("tour")
    }

    public func restartOnboarding() {
        defaults.removeObject(forKey: Self.onboardingDoneKey)
        defaults.removeObject(forKey: Self.legacyIntroKey)
        persistOnboarding(step: 0)
    }

    private func accept(user: User) async throws {
        var tokenPersistenceFailed = false
        if let token = user.accessToken {
            do {
                try await api.setAccessToken(token)
            } catch {
                // APIClient setzt den Token vor dem Keychain-Schreibversuch
                // bereits für die laufende Sitzung. Ein lokaler
                // Keychain-Ausfall darf deshalb einen erfolgreichen
                // Server-Login nicht in einen Loginfehler verwandeln.
                tokenPersistenceFailed = true
            }
        }
        if user.isActive { await synchronizeOnboarding() }
        applyLocalUser(user)
        cacheUserForOffline(user)
        if tokenPersistenceFailed {
            alertMessage = "Du bist angemeldet. Die Sitzung konnte auf diesem Gerät jedoch nicht dauerhaft gespeichert werden."
        }
        if user.isActive {
            let settings = await UNUserNotificationCenter.current().notificationSettings()
            if settings.authorizationStatus == .authorized {
                UIApplication.shared.registerForRemoteNotifications()
            }
            if let pendingPushToken { await registerPushToken(pendingPushToken) }
            if let current: JSONValue = try? await api.get("/api/council/deep-research/current") {
                hasRecoverableResearch = current.object?["job"] != .null && current.object?["job"] != nil
            }
            await refreshBadges()
        }
    }

    private func applyLocalUser(_ user: User) {
        conversationSavingPreferenceOverride = nil
        let conversationKey = Self.activeConversationKeyPrefix + String(user.id)
        if user.savesConversations == 1,
           defaults.object(forKey: conversationKey) != nil {
            activeConversationID = defaults.integer(forKey: conversationKey)
        } else {
            activeConversationID = nil
            if user.savesConversations == 0 {
                defaults.removeObject(forKey: conversationKey)
            }
        }
        session = user.isActive ? .active(user) : (user.isDisabled ? .disabled(user) : .pending(user))
    }

    func cacheUserForOffline(_ user: User) {
        guard let encoded = try? JSONEncoder().encode(user),
              var object = try? JSONSerialization.jsonObject(with: encoded) as? [String: Any]
        else { return }
        // Never duplicate the bearer token outside the Keychain.
        object["access_token"] = NSNull()
        guard let safeData = try? JSONSerialization.data(withJSONObject: object) else { return }
        defaults.set(safeData, forKey: Self.cachedUserKey)
    }

    func cachedUserForOffline() -> User? {
        guard let data = defaults.data(forKey: Self.cachedUserKey) else { return nil }
        return try? JSONDecoder().decode(User.self, from: data)
    }

    private func persistOnboarding(step: Int) {
        onboardingStep = step
        defaults.set(step, forKey: Self.onboardingStepKey)
    }

    private func reportOnboarding(step: Int, done: Bool = false) async {
        struct Body: Codable, Sendable { let step: Int; let done: Bool }
        let _: SetupProgress? = try? await api.send(
            "/api/onboarding/setup", body: Body(step: step, done: done)
        )
    }

    private func synchronizeOnboarding() async {
        guard let localStep = onboardingStep,
              let remote: SetupProgress = try? await api.get("/api/onboarding/setup")
        else { return }
        if remote.doneAt != nil {
            defaults.set(true, forKey: Self.onboardingDoneKey)
            defaults.set(true, forKey: Self.legacyIntroKey)
            defaults.removeObject(forKey: Self.onboardingStepKey)
            onboardingStep = nil
        } else if remote.step > localStep {
            persistOnboarding(step: min(3, remote.step))
        } else if localStep > remote.step {
            await reportOnboarding(step: localStep)
        }
    }

    private func tab(for route: AppRoute) -> AppTab {
        switch route {
        case .decision, .movement, .ideas, .sessions, .followAlong, .person, .topic, .place: .council
        case .quiz, .subscriptions: .today
        case .analysis: .council
        case .admin: .account
        default: selectedTab
        }
    }
}

private final class NetworkMonitor: @unchecked Sendable {
    private let monitor = NWPathMonitor()
    private let queue = DispatchQueue(label: "de.ratslotse.network")
    var onStatusChange: (@Sendable (Bool) -> Void)?

    func start() {
        monitor.pathUpdateHandler = { [weak self] path in
            self?.onStatusChange?(path.status == .satisfied)
        }
        monitor.start(queue: queue)
    }

    deinit { monitor.cancel() }
}
