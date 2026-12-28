import Foundation
import Observation
import RatslotseAPI

/// What a note field holds and where it stands with the server — an object of
/// its own, because a save outlives both the keystroke that started it and
/// the field. Tied to the field's task, the next keystroke cancelled a
/// request the server had already answered, and the save after it ran into
/// a "conflict" with the person's own text.
///
/// Two kinds share it: „Meine Notiz" and „Mein Mitschrieb", which also holds
/// what happened to the item (`outcome`).
///
/// `AppModel` keeps the drafts (`noteDraft(targetKind:targetKey:title:kind:)`): text the
/// server does not have yet survives leaving the page, the automatic lock and
/// a new key — and, sealed on the device (`NotePending`), the end of the app.
@MainActor
@Observable
final class NoteDraft {
    nonisolated static let note = "note"
    nonisolated static let transcript = "transcript"

    /// What stands in the field: text, and in a transcript the outcome.
    var document = NoteDocument(text: "")
    var text: String {
        get { document.text }
        set { document.text = newValue }
    }
    /// How the last trip to the server went; what the field shows is `line`.
    private enum Trip: Equatable { case none, saving, deleted, tooLong, problem(String) }
    private var trip = Trip.none
    /// When the server last took this text (UTC, as it sends it).
    private var savedAt: String?
    private(set) var geladen = false
    private(set) var konflikt = false
    /// There is a note, but this key does not open it.
    private(set) var unlesbar = false
    /// Something from this field reached the server in this run of the app.
    private(set) var written = false

    @ObservationIgnored private var gespeichert = NoteDocument(text: "")
    @ObservationIgnored private var version = 0
    /// Set up anew elsewhere: nothing sealed with this key goes out any more.
    @ObservationIgnored private var neuerSchluessel = false
    /// What this field has sent since the last confirmed save. If exactly that
    /// lies on the server, it is no other device's text (an answer got lost on
    /// the way). Older texts do not count: another device that cut the note
    /// back to one of them meant to.
    @ObservationIgnored private var gesendet: Set<NoteDocument> = []
    /// On its way, or the answer got lost: the server may hold something else
    /// than `gespeichert` — or nothing any more, if it was a deletion.
    @ObservationIgnored private var ungewiss = false
    @ObservationIgnored private var geloescht = false
    @ObservationIgnored private var laeuft: Task<Void, Never>?

    @ObservationIgnored private let api: APIClient
    @ObservationIgnored private var dk = Data()
    @ObservationIgnored private var keyVersion = 0
    @ObservationIgnored private let targetKind: String
    @ObservationIgnored private let targetKey: String
    /// The item's title in the council's system. Number and title together say
    /// which item is meant: another one may carry the number by tomorrow.
    @ObservationIgnored private let title: String?
    @ObservationIgnored let kind: String
    @ObservationIgnored private let defaults: UserDefaults
    @ObservationIgnored private let ablage: String
    /// Where the text waited before the title was part of it (until 12/2026).
    @ObservationIgnored private let alteAblage: String

    init(api: APIClient, owner: Int, defaults: UserDefaults, targetKind: String, targetKey: String, title: String? = nil,
         kind: String = NoteDraft.note) {
        self.api = api
        self.defaults = defaults
        self.kind = kind
        // A note keeps the key it had before there were transcripts: what is
        // waiting on a device under it still finds its field.
        alteAblage = NotePending.key(owner: owner, target: "\(targetKind)|\(targetKey)" + (kind == Self.note ? "" : "|\(kind)"))
        ablage = alteAblage + (title.map { "#\($0)" } ?? "")
        self.targetKind = targetKind
        self.targetKey = targetKey
        self.title = title
    }

    /// Something here the server does not have (or nobody knows whether it does).
    var offen: Bool { geladen && (document != gespeichert || ungewiss || konflikt) }

    /// The line below the field.
    enum Line: Equatable {
        case saving
        case saved(at: String?)
        case deleted
        case problem(String)
    }

    /// „Saved" only while the server holds exactly the text in the field:
    /// until 28.12.2026 „Gespeichert" stayed for a second and a half after the
    /// next keystroke (the web has the same rule, `statusZeile`).
    var line: Line? {
        // Read first: `gespeichert` and `ungewiss` are not observed, but they
        // never change without one of these.
        let (trip, offen, savedAt) = (trip, offen, savedAt)
        if case .problem(let text) = trip { return .problem(text) }
        guard geladen, !konflikt else { return nil }
        if offen { return trip == .tooLong ? .problem("Nicht gespeichert: Der Text ist zu lang.") : .saving }
        if trip == .deleted { return .deleted }
        return unlesbar || savedAt == nil ? nil : .saved(at: savedAt.flatMap(Self.when))
    }

    /// „19:32 Uhr", on another day „23. Dezember, 19:32 Uhr".
    static func when(_ utc: String) -> String? {
        guard let date = ISO8601DateFormatter().date(from: String(utc.prefix(19)) + "Z") else { return nil }
        let de = Locale(identifier: "de_DE")
        let time = date.formatted(.dateTime.locale(de).hour(.twoDigits(amPM: .omitted)).minute(.twoDigits)) + " Uhr"
        if Calendar.current.isDateInToday(date) { return time }
        let sameYear = Calendar.current.isDate(date, equalTo: .now, toGranularity: .year)
        let day = sameYear ? date.formatted(.dateTime.locale(de).day().month(.wide))
            : date.formatted(.dateTime.locale(de).day().month(.wide).year())
        return "\(day), \(time)"
    }

    var ungespeichert: Bool { offen && !konflikt && !neuerSchluessel }

    /// The field appears — also when coming back to it. Text that has not
    /// been saved goes out first; only an unchanged field takes what the
    /// server has.
    func oeffnen(dk: Data, keyVersion: Int) async {
        anstellen { [self] in
            if self.keyVersion != keyVersion { wechseln(dk: dk, keyVersion: keyVersion) }
            if ungespeichert { await senden() } else if !offen { await laden() }
        }
        await laeuft?.value
    }

    /// Another key: every note under the old one is gone. The person's own
    /// text comes along and goes out as a new note.
    private func wechseln(dk: Data, keyVersion: Int) {
        let mitnehmen = offen && !document.isEmpty
        self.dk = dk
        self.keyVersion = keyVersion
        gespeichert = NoteDocument(text: "")
        version = 0
        gesendet = []
        ungewiss = false
        geloescht = false
        neuerSchluessel = false
        konflikt = false
        unlesbar = false
        trip = .none
        savedAt = nil
        if !mitnehmen {
            document = NoteDocument(text: "")
            geladen = false
        }
        ablegen()
    }

    /// Keep what the server does not have; clear it once it does. Right after
    /// every keystroke — sealing 16 KB takes no time.
    func ablegen() {
        guard geladen else { return }
        if alteAblage != ablage { NotePending.remove(alteAblage, from: defaults) }
        guard offen else { NotePending.remove(ablage, from: defaults); return }
        guard let klar = try? JSONEncoder().encode(document),
              let blob = NotesCrypto.encrypt(klar, dk: dk, aad: aad) else { return }
        NotePending(iv: blob.iv, ciphertext: blob.ciphertext, base: version, keyVersion: keyVersion,
                    target: .init(kind: targetKind, key: targetKey, title: title, note: kind))
            .write(ablage, to: defaults)
    }

    /// Text from an earlier run of the app.
    private func wiederfinden() -> (document: NoteDocument, base: Int)? {
        guard let p = NotePending.read(ablage, from: defaults) ?? NotePending.read(alteAblage, from: defaults), p.keyVersion == keyVersion,
              let klar = NotesCrypto.decrypt(iv: p.iv, ciphertext: p.ciphertext, dk: dk, aad: aad),
              let doc = try? JSONDecoder().decode(NoteDocument.self, from: klar) else { return nil }
        return (doc, p.base)
    }

    private func holen() async throws -> (eintrag: NoteEntry?, klartext: NoteDocument?) {
        let list: NoteList = try await api.get(
            "/api/notes", query: [URLQueryItem(name: "target_kind", value: targetKind),
                                  URLQueryItem(name: "target_key", value: targetKey)] + titleQuery)
        let n = list.notes.first { $0.kind == kind }
        return (n, n?.document(dk: dk, asked: (targetKind, targetKey)))
    }

    private var titleQuery: [URLQueryItem] { title.map { [URLQueryItem(name: "title", value: $0)] } ?? [] }

    private var aad: Data { NotesCrypto.aad(targetKind: targetKind, targetKey: targetKey, kind: kind) }

    /// `ersetzen`: the person asked for the server's version.
    private func laden(ersetzen: Bool = false) async {
        let vorher = document
        do {
            let (n, klar) = try await holen()
            // Written while this was loading: that stays, and goes out against
            // the version it was written on.
            guard ersetzen || !geladen || document == vorher else { return }
            let entwurf = geladen ? nil : wiederfinden()
            unlesbar = n != nil && klar == nil
            version = n?.version ?? 0
            gespeichert = klar ?? NoteDocument(text: "")
            document = gespeichert
            gesendet = []
            ungewiss = false
            geloescht = false
            konflikt = false
            trip = .none
            savedAt = n?.updatedAt
            geladen = true
            if let entwurf, entwurf.document != gespeichert {
                // Goes out by itself, like typed text. If another version
                // came in between, the base stays the old one: then it asks,
                // also the next time.
                document = entwurf.document
                konflikt = entwurf.base != version
                version = entwurf.base
            }
            ablegen()
        } catch {
            trip = .problem(kind == Self.transcript ? "Dein Mitschrieb lässt sich gerade nicht laden." : "Die Notiz lässt sich gerade nicht laden.")
        }
    }

    /// „Diese Fassung laden".
    func uebernehmen() { anstellen { [self] in await laden(ersetzen: true) } }

    /// „Meine behalten".
    func behalten() {
        anstellen { [self] in
            // Den aktuellen Stand holen, nur um seine Version zu kennen.
            guard let da = try? await holen() else {
                trip = .problem("Nicht gespeichert — Verbindung prüfen.")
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
        let geschickt = document
        let vorherUngewiss = ungewiss
        // From here on the server may hold either: whoever undoes a word now
        // has something unsaved again.
        ungewiss = true
        trip = .saving
        do {
            if geschickt.isEmpty {
                // Only the version this field knows: another device may have
                // added to the note since.
                if version > 0 || !gesendet.isEmpty {
                    geloescht = true
                    try await api.sendVoid(pfad, method: .delete,
                                           query: [URLQueryItem(name: "version", value: String(version)),
                                                   URLQueryItem(name: "key_version", value: String(keyVersion))] + titleQuery)
                }
                version = 0
                savedAt = nil
                trip = .deleted
            } else {
                let klar = try JSONEncoder().encode(geschickt)
                guard let blob = NotesCrypto.encrypt(klar, dk: dk, aad: aad) else { trip = .problem("Nicht gespeichert."); return }
                gesendet.insert(geschickt)
                let entry: NoteEntry = try await api.send(pfad, method: .put, body: NoteUpload(
                    iv: blob.iv, ciphertext: blob.ciphertext, keyVersion: keyVersion, version: version, title: title))
                version = entry.version
                savedAt = entry.updatedAt
                trip = .none
                written = true
            }
            gespeichert = geschickt
            gesendet = []
            ungewiss = false
            geloescht = false
            unlesbar = false
            ablegen()
        } catch let e as APIError where e.statusCode == 409 {
            await abgewiesen(nochmal: nochmal)
        } catch let e as APIError where e.statusCode == 413 || e.statusCode == 422 {
            ungewiss = vorherUngewiss
            trip = .tooLong
        } catch {
            trip = .problem("Nicht gespeichert — Verbindung prüfen.")
        }
    }

    /// 409: other keys, our own text, our own deletion — or really another
    /// device's version.
    private func abgewiesen(nochmal: Bool) async {
        if let state: NoteKeysState = try? await api.get("/api/notes/keys"), state.keys?.keyVersion != keyVersion {
            neuerSchluessel = true
            trip = .problem("Nicht gespeichert: Deine Notizen wurden auf einem anderen Gerät neu eingerichtet. Kopier dir den Text zur Sicherheit und öffne die Seite neu.")
            return
        }
        if nochmal {
            guard let da = try? await holen() else {
                trip = .problem("Nicht gespeichert — Verbindung prüfen.")
                return
            }
            let eigener = da.klartext.map(gesendet.contains) ?? false
            if eigener || (da.eintrag == nil && geloescht) {
                version = da.eintrag?.version ?? 0
                geloescht = false
                await senden(nochmal: false)
                return
            }
        }
        ungewiss = false
        geloescht = false
        konflikt = true
        trip = .none
    }

    private var pfad: String { "/api/notes/\(targetKind)/\(targetKey)/\(kind)" }
}
