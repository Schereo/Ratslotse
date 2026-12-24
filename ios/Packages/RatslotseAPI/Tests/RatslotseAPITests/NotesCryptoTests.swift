import Foundation
import Testing
@testable import RatslotseAPI

/// Dieselben Testvektoren wie `web/frontend/lib/notiz-krypto.test.ts` — der
/// Vertrag zwischen Web und App (Plan `docs/plan-notizen-app.md` § 2).
/// Eingaben: DK = 32 × 0x11, Salz = 16 × 0x22, Code = 20 × 0x33,
/// IV = 12 × 0x44, 600.000 Runden.
struct NotesCryptoTests {
    static let pass = "korrekt Pferd Batterie Heftklammer"
    static let salt = "IiIiIiIiIiIiIiIiIiIiIg=="
    static let wrappedPassphrase = "KZBQ5RLifL4peGycImj2c/TFMBLLQD6pyJn5xC+fiNRbFyGjeDlT9A=="
    static let wrappedRecovery = "9HwcefHPWDI9QlFn+K8vRoyz3naFbfeXB9Ea5l/dfpcD/68sZgdhgw=="
    static let code = "6CSK-6CSK-6CSK-6CSK-6CSK-6CSK-6CSK-6CSK"
    static let iv = "RERERERERERERERE"
    static let ciphertext = "t2c8CzJMBg3L3v7+QIwFjf+vogGYRlCkozaPQw77GOslQbf6gzCYHfo/jpJlYbwJEEk5"
    static let ziel = NotesCrypto.aad(targetKind: "agenda_item", targetKey: "4654|Ö 11.1", kind: "note")
    /// Genau die Bytes von `JSON.stringify({ text: … })` im Web.
    static let klar = Data(#"{"text":"Nachfragen: Kosten 2027?"}"#.utf8)

    static func fill(_ n: Int, _ b: UInt8) -> Data { Data(repeating: b, count: n) }
    static func hex(_ s: String) -> Data {
        var d = Data()
        var i = s.startIndex
        while i < s.endIndex {
            let j = s.index(i, offsetBy: 2)
            d.append(UInt8(s[i..<j], radix: 16)!)
            i = j
        }
        return d
    }

    /// The version travels with the key on the device. Without it, an iPhone
    /// with an old key wrote notes under the server's new version that nobody
    /// could open. Entries from before then hold the 32 bytes only.
    @Test func schluesselMitVersionImSchluesselbund() throws {
        let dk = Data(repeating: 0x11, count: 32)
        for version in [1, 2, 70_000] {
            let k = NoteDataKey(key: dk, version: version)
            #expect(NoteDataKey(stored: k.stored) == k)
        }
        #expect(NoteDataKey(stored: dk) == NoteDataKey(key: dk, version: 0))
        #expect(NoteDataKey(stored: Data(dk.prefix(31))) == nil)
    }

    @Test func pbkdf2NachRFC7914() {
        let out = NotesCrypto.passphraseKek("passwd", salt: Data("salt".utf8), iterations: 1)
        // RFC 7914 § 11 nennt 64 Byte; die ersten 32 sind dieselben.
        #expect(out == Self.hex("55ac046e56e3089fec1691c22544b605f94185216dde0465e68b9d57c20dacbc"))
    }

    @Test func aesKwNachRFC3394() {
        let kek = Self.hex("000102030405060708090A0B0C0D0E0F101112131415161718191A1B1C1D1E1F")
        let daten = Self.hex("00112233445566778899AABBCCDDEEFF000102030405060708090A0B0C0D0E0F")
        let erwartet = Self.hex("28C9F404C4B810F4CBCCB35CFB87F8263F5786E2D80ED326CBC7F0E71A99F43BFB988B9B7A02DD21")
        #expect(NotesCrypto.wrap(daten, kek: kek) == erwartet)
        #expect(NotesCrypto.unwrap(erwartet, kek: kek) == daten)
    }

    @Test func dieselbenBytesWieImWeb() throws {
        let r = try #require(NotesCrypto.setup(passphrase: Self.pass, dk: Self.fill(32, 0x11),
                                               salt: Self.fill(16, 0x22), code: Self.fill(20, 0x33)))
        #expect(r.keys.salt == Self.salt)
        #expect(r.keys.wrapped_passphrase == Self.wrappedPassphrase)
        #expect(r.keys.wrapped_recovery == Self.wrappedRecovery)
        #expect(r.recoveryCode == Self.code)
        let n = try #require(NotesCrypto.encrypt(Self.klar, dk: r.dk, aad: Self.ziel, iv: Self.fill(12, 0x44)))
        #expect(n.iv == Self.iv)
        #expect(n.ciphertext == Self.ciphertext)
    }

    @Test func eineImWebGeschriebeneNotizLesen() throws {
        let dk = try #require(NotesCrypto.unlock(passphrase: Self.pass, salt: Self.salt, iterations: 600_000,
                                                 wrappedPassphrase: Self.wrappedPassphrase))
        #expect(NotesCrypto.decrypt(iv: Self.iv, ciphertext: Self.ciphertext, dk: dk, aad: Self.ziel) == Self.klar)
        #expect(NotesCrypto.unlock(passphrase: "korrekt Pferd Batterie", salt: Self.salt, iterations: 600_000,
                                   wrappedPassphrase: Self.wrappedPassphrase) == nil)
    }

    @Test func wiederherstellungUndNeuePassphrase() throws {
        let dk = try #require(NotesCrypto.unlock(recoveryCode: "6csk 6csk-6CSK6CSK 6CSK-6CSK-6CSK-6CSK",
                                                 salt: Self.salt, wrappedRecovery: Self.wrappedRecovery))
        #expect(NotesCrypto.unlock(recoveryCode: "6CSK-6CSK-6CSK-6CSK-6CSK-6CSK-6CSK-6CSM",
                                   salt: Self.salt, wrappedRecovery: Self.wrappedRecovery) == nil)
        let neu = try #require(NotesCrypto.rewrap(dk: dk, passphrase: "ganz neue Passphrase", salt: Self.salt))
        let wieder = try #require(NotesCrypto.unlock(passphrase: "ganz neue Passphrase", salt: Self.salt,
                                                     iterations: 600_000, wrappedPassphrase: neu))
        #expect(NotesCrypto.decrypt(iv: Self.iv, ciphertext: Self.ciphertext, dk: wieder, aad: Self.ziel) == Self.klar)
    }

    @Test func umgehaengteNotizBleibtZu() throws {
        let dk = Self.fill(32, 0x11)
        let fremd = NotesCrypto.aad(targetKind: "agenda_item", targetKey: "4654|Ö 9", kind: "note")
        #expect(NotesCrypto.decrypt(iv: Self.iv, ciphertext: Self.ciphertext, dk: dk, aad: fremd) == nil)
    }

    /// Same case as on the web: an item may move in its agenda, a note never to
    /// another session or decision.
    @Test func theServerMovesANoteWithinItsSessionOnly() throws {
        func open(_ key: String, _ kind: String = "agenda_item", asked: (kind: String, key: String)? = nil,
                  sealed: String? = #","sealed_key":"4654|Ö 11.1""#) throws -> String? {
            let json = #"{"target_kind":"\#(kind)","target_key":"\#(key)"\#(sealed ?? ""),"kind":"note","iv":"\#(Self.iv)","#
                + #""ciphertext":"\#(Self.ciphertext)","key_version":1,"version":1,"updated_at":"2026-12-24"}"#
            return try JSONDecoder().decode(NoteEntry.self, from: Data(json.utf8))
                .document(dk: Self.fill(32, 0x11), asked: asked)?.text
        }
        #expect(try open("4654|Ö 12.1") == "Nachfragen: Kosten 2027?")
        #expect(try open("4715|Ö 11.1") == nil)
        #expect(try open("4654", "decision") == nil)
        // The app asked for another session: the answer does not decide.
        #expect(try open("4654|Ö 12.1", asked: ("agenda_item", "4715|Ö 12.1")) == nil)
        // A server from before 12/2026.
        #expect(try open("4654|Ö 11.1", sealed: nil) == "Nachfragen: Kosten 2027?")
    }

    @Test func codeHinUndZurueck() {
        let roh = NotesCrypto.random(20)
        let code = NotesCrypto.encodeRecovery(roh)
        #expect(code.count == 39)
        #expect(NotesCrypto.parseRecovery(code) == roh)
        #expect(NotesCrypto.parseRecovery("UUUU-UUUU-UUUU-UUUU-UUUU-UUUU-UUUU-UUUU") == nil)
    }
}

/// Die Gegenprobe über Kreuz: echte Antworten von `/api/notes` (lokaler Server,
/// 10.11.2026), die Notizen darin im BROWSER geschrieben — mit WebCrypto, über
/// die Karte „Meine Notiz“ und den Mitschrieb. Die App decodiert die Antworten
/// mit ihren Modellen und entschlüsselt sie mit `NotesCrypto`. Passphrase der
/// Probe: „Lotti liest mit 2026“ (erfundenes Konto aus `scripts/saat_konten.py`).
struct NotesCrossCheckTests {
    func fixture<T: Decodable>(_ name: String, as: T.Type) throws -> T {
        let url = try #require(Bundle.module.url(forResource: name, withExtension: "json", subdirectory: "Fixtures"))
        return try JSONDecoder().decode(T.self, from: Data(contentsOf: url))
    }

    @Test func eineImBrowserGeschriebeneNotizInDerAppLesen() throws {
        let state = try fixture("notes-keys", as: NoteKeysState.self)
        let keys = try #require(state.keys)
        #expect(state.configured && keys.kdf == "pbkdf2-sha256" && keys.iterations == 600_000)
        let verpackt = try #require(keys.wrappedPassphrase)
        let dk = try #require(NotesCrypto.unlock(passphrase: "Lotti liest mit 2026", salt: keys.salt,
                                                 iterations: keys.iterations, wrappedPassphrase: verpackt))
        let list = try fixture("notes-list", as: NoteList.self)

        let notiz = try #require(list.notes.first { $0.kind == "note" })
        let klar = try #require(NotesCrypto.decrypt(
            iv: notiz.iv, ciphertext: notiz.ciphertext, dk: dk,
            aad: NotesCrypto.aad(targetKind: notiz.targetKind, targetKey: notiz.targetKey, kind: notiz.kind)))
        let doc = try JSONDecoder().decode(NoteDocument.self, from: klar)
        #expect(notiz.targetKey == "4654|Ö 11.1")
        #expect(doc.text.hasPrefix("Pieper fragt nach Tempo 30"))

        // Auch der Mitschrieb (Art `transcript`) ist mit demselben Schlüssel lesbar.
        struct Mitschrieb: Decodable { let text: String; let outcome: String? }
        let m = try #require(list.notes.first { $0.kind == "transcript" })
        let mk = try #require(NotesCrypto.decrypt(
            iv: m.iv, ciphertext: m.ciphertext, dk: dk,
            aad: NotesCrypto.aad(targetKind: m.targetKind, targetKey: m.targetKey, kind: m.kind)))
        let md = try JSONDecoder().decode(Mitschrieb.self, from: mk)
        #expect(md.outcome == "accepted" && md.text == "Verwaltung will im Dezember berichten.")

        // Eine falsche Passphrase scheitert auch an echten Daten.
        #expect(NotesCrypto.unlock(passphrase: "Lotti liest mit 2025", salt: keys.salt,
                                   iterations: keys.iterations, wrappedPassphrase: verpackt) == nil)
    }

    @Test func nurMitPasskeyEingerichtetBrichtNichts() throws {
        // So antwortet der Server seit 11/2026, wenn im Web nur ein Passkey
        // eingerichtet wurde: keine Passphrase, kein Code, eine Passkey-Liste.
        let json = #"{"configured":true,"keys":{"key_version":1,"kdf":"pbkdf2-sha256","iterations":600000,"salt":"IiIiIiIiIiIiIiIiIiIiIg==","wrapped_passphrase":null,"wrapped_recovery":null,"updated_at":"2026-11-11T17:00:00"},"passkeys":[{"id":3,"credential_id":"Q3JlZGVudGlhbC0xxxxxxxx","prf_salt":"BwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwc=","wrapped_key":"CwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCws=","label":"iPhone","created_at":"2026-11-11T17:00:00"}]}"#
        let state = try JSONDecoder().decode(NoteKeysState.self, from: Data(json.utf8))
        #expect(state.configured && state.keys?.wrappedPassphrase == nil && state.keys?.wrappedRecovery == nil)
        #expect(state.passkeys?.map(\.label) == ["iPhone"])
        // Ein älterer Server ohne `passkeys` geht auch.
        let alt = #"{"configured":false,"keys":null}"#
        #expect(try JSONDecoder().decode(NoteKeysState.self, from: Data(alt.utf8)).passkeys == nil)
    }

    @Test func eineInDerAppGeschriebeneNotizHaeltDieFormDesServers() throws {
        // Was die App hochlädt, muss der Server annehmen: IV 12 Byte, Geheimtext
        // Base64, höchstens 16 KB (`web/backend/app/routers/notes.py`).
        let dk = NotesCrypto.random(32)
        let klar = try JSONEncoder().encode(NoteDocument(text: String(repeating: "ä", count: 8000)))
        let blob = try #require(NotesCrypto.encrypt(klar, dk: dk, aad: Data("decision|8525|note".utf8)))
        #expect(Data(base64Encoded: blob.iv)?.count == 12)
        #expect((Data(base64Encoded: blob.ciphertext)?.count ?? .max) <= 16 * 1024)
        let upload = NoteUpload(iv: blob.iv, ciphertext: blob.ciphertext, keyVersion: 1, version: 0)
        let json = try #require(try JSONSerialization.jsonObject(with: JSONEncoder().encode(upload)) as? [String: Any])
        #expect(Set(json.keys) == ["iv", "ciphertext", "key_version", "version"])
    }
}

/// Die Punkt-Seite in der App: eine echte Antwort von
/// `/api/council/session/4654/item?nr=Ö 11.1` (dieselbe Abschrift wie im
/// Browsertest `29-punkt-seite`) und die Adresse `/council/punkt`.
struct AgendaItemTests {
    @Test func eineEchteAntwortLesen() throws {
        let url = try #require(Bundle.module.url(forResource: "agenda-item-4654-11-1", withExtension: "json", subdirectory: "Fixtures"))
        let d = try JSONDecoder().decode(AgendaItemDetail.self, from: Data(contentsOf: url))
        #expect(d.ksinr == 4654 && d.item.itemNumber == "Ö 11.1")
        #expect(d.courseItem.shortTitle == "Weißenmoorstraße")
        #expect(d.history.count >= 2 && d.history.contains { $0.current })
        #expect(!d.documents.isEmpty)
    }

    @Test func adresseHinUndZurueck() throws {
        let router = AppRouter()
        let route = router.route(for: try #require(URL(string: "https://ratslotse.de/council/punkt?ksinr=4654&top=%C3%96%2011.1")))
        #expect(route == .agendaItem(ksinr: 4654, item: "Ö 11.1"))
        let link = try #require(router.universalLink(for: .agendaItem(ksinr: 4654, item: "Ö 11.1")))
        #expect(router.route(for: link) == .agendaItem(ksinr: 4654, item: "Ö 11.1"))
    }
}
