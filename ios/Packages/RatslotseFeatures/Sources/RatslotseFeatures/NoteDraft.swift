import Foundation
import Observation
import RatslotseAPI

/// What a note field holds and where it stands with the server — an object of
/// its own, because a save outlives both the keystroke that started it and
/// the field. Tied to the field's task, the next keystroke cancelled a
/// request the server had already answered, and the save after it ran into
/// a "conflict" with the person's own text.
///
/// `AppModel` keeps the drafts (`noteDraft(targetKind:targetKey:)`): text the
/// server does not have yet survives leaving the page, the automatic lock and
/// a new key — and, sealed on the device (`NotePending`), the end of the app.
@MainActor
@Observable
final class NoteDraft {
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
    /// What this field has sent since the last confirmed save. If exactly that
    /// lies on the server, it is no other device's text (an answer got lost on
    /// the way). Older texts do not count: another device that cut the note
    /// back to one of them meant to.
    @ObservationIgnored private var gesendet: Set<String> = []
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
    @ObservationIgnored private let defaults: UserDefaults
    @ObservationIgnored private let ablage: String

    init(api: APIClient, owner: Int, defaults: UserDefaults, targetKind: String, targetKey: String) {
        self.api = api
        self.defaults = defaults
        ablage = NotePending.key(owner: owner, target: "\(targetKind)|\(targetKey)")
        self.targetKind = targetKind
        self.targetKey = targetKey
    }

    /// Something here the server does not have (or nobody knows whether it does).
    var offen: Bool { geladen && (text != gespeichert || ungewiss || konflikt) }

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
        let mitnehmen = offen && !leer(text)
        self.dk = dk
        self.keyVersion = keyVersion
        gespeichert = ""
        version = 0
        gesendet = []
        ungewiss = false
        geloescht = false
        neuerSchluessel = false
        konflikt = false
        unlesbar = false
        status = nil
        if !mitnehmen {
            text = ""
            geladen = false
        }
        ablegen()
    }

    /// Keep what the server does not have; clear it once it does. Right after
    /// every keystroke — sealing 16 KB takes no time.
    func ablegen() {
        guard geladen else { return }
        guard offen else { defaults.removeObject(forKey: ablage); return }
        guard let klar = try? JSONEncoder().encode(NoteDocument(text: text)),
              let blob = NotesCrypto.encrypt(klar, dk: dk, aad: aad) else { return }
        NotePending(iv: blob.iv, ciphertext: blob.ciphertext, base: version, keyVersion: keyVersion)
            .write(ablage, to: defaults)
    }

    /// Text from an earlier run of the app.
    private func wiederfinden() -> (text: String, base: Int)? {
        guard let p = NotePending.read(ablage, from: defaults), p.keyVersion == keyVersion,
              let klar = NotesCrypto.decrypt(iv: p.iv, ciphertext: p.ciphertext, dk: dk, aad: aad),
              let doc = try? JSONDecoder().decode(NoteDocument.self, from: klar) else { return nil }
        return (doc.text, p.base)
    }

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

    private func leer(_ t: String) -> Bool { t.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty }

    /// `ersetzen`: the person asked for the server's version.
    private func laden(ersetzen: Bool = false) async {
        let vorher = text
        do {
            let (n, klar) = try await holen()
            // Written while this was loading: that stays, and goes out against
            // the version it was written on.
            guard ersetzen || !geladen || text == vorher else { return }
            let entwurf = geladen ? nil : wiederfinden()
            unlesbar = n != nil && klar == nil
            version = n?.version ?? 0
            gespeichert = klar ?? ""
            text = gespeichert
            gesendet = []
            ungewiss = false
            geloescht = false
            konflikt = false
            status = nil
            geladen = true
            if let entwurf, entwurf.text != gespeichert {
                // Goes out by itself, like typed text. If another version
                // came in between, the base stays the old one: then it asks,
                // also the next time.
                text = entwurf.text
                konflikt = entwurf.base != version
                version = entwurf.base
            }
            ablegen()
        } catch {
            status = "Die Notiz lässt sich gerade nicht laden."
        }
    }

    /// „Diese Fassung laden".
    func uebernehmen() { anstellen { [self] in await laden(ersetzen: true) } }

    /// „Meine behalten".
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
        let vorherUngewiss = ungewiss
        // From here on the server may hold either: whoever undoes a word now
        // has something unsaved again.
        ungewiss = true
        status = "Speichert …"
        do {
            if leer(geschickt) {
                // Only the version this field knows: another device may have
                // added to the note since.
                if version > 0 || !gesendet.isEmpty {
                    geloescht = true
                    try await api.sendVoid(pfad, method: .delete,
                                           query: [URLQueryItem(name: "version", value: String(version)),
                                                   URLQueryItem(name: "key_version", value: String(keyVersion))])
                }
                version = 0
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
            gesendet = []
            ungewiss = false
            geloescht = false
            unlesbar = false
            ablegen()
        } catch let e as APIError where e.statusCode == 409 {
            await abgewiesen(nochmal: nochmal)
        } catch let e as APIError where e.statusCode == 413 || e.statusCode == 422 {
            ungewiss = vorherUngewiss
            status = "Nicht gespeichert: Der Text ist zu lang."
        } catch {
            status = "Nicht gespeichert — Verbindung prüfen."
        }
    }

    /// 409: other keys, our own text, our own deletion — or really another
    /// device's version.
    private func abgewiesen(nochmal: Bool) async {
        if let state: NoteKeysState = try? await api.get("/api/notes/keys"), state.keys?.keyVersion != keyVersion {
            neuerSchluessel = true
            status = "Nicht gespeichert: Deine Notizen wurden auf einem anderen Gerät neu eingerichtet. Kopier dir den Text zur Sicherheit und öffne die Seite neu."
            return
        }
        if nochmal {
            guard let da = try? await holen() else {
                status = "Nicht gespeichert — Verbindung prüfen."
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
        status = nil
    }

    private var pfad: String { "/api/notes/\(targetKind)/\(targetKey)/note" }
}
