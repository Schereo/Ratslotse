import Foundation
import Testing
@testable import RatslotseAPI

private func frame(_ json: String) throws -> SSEEvent {
    try JSONDecoder().decode(SSEEvent.self, from: Data(json.utf8))
}

private func trail(_ frames: [String]) throws -> [SearchTrailEntry] {
    try frames.reduce(into: [SearchTrailEntry]()) { entries, json in
        entries = SearchTrail.advanced(entries, by: try frame(json))
    }
}

/// `text` öffnet einen Eintrag, `detail` ohne `text` ist sein Ergebnis — so
/// schickt es `council/search_trail.py`.
@Test func textOpensAnEntryAndDetailCompletesIt() throws {
    let entries = try trail([
        #"{"type":"step","step":"expand","text":"Frage einordnen"}"#,
        #"{"type":"step","step":"expand","detail":"Suchbegriffe: Radweg, Fahrradstraße"}"#,
        #"{"type":"step","step":"search","text":"Beschlüsse durchsuchen"}"#,
        #"{"type":"step","step":"search","detail":"12 Beschlüsse gefunden"}"#,
        #"{"type":"step","step":"search","text":"Anlagen durchsuchen"}"#,
    ])

    #expect(entries.map(\.text) == ["Frage einordnen", "Beschlüsse durchsuchen", "Anlagen durchsuchen"])
    #expect(entries.map(\.detail) == ["Suchbegriffe: Radweg, Fahrradstraße", "12 Beschlüsse gefunden", nil])
    #expect(entries.map(\.id) == [0, 1, 2])
}

/// Zwei Einträge derselben Phase hintereinander bleiben zwei Einträge: Die
/// Phase sagt nur, wo in der Pipeline man ist.
@Test func entriesOfTheSamePhaseStaySeparate() throws {
    let entries = try trail([
        #"{"type":"step","step":"search","text":"Beschlüsse durchsuchen"}"#,
        #"{"type":"step","step":"search","text":"Treffer auf Lücken prüfen"}"#,
    ])
    #expect(entries.count == 2)
}

/// Prod vor dem Suchweg schickt nur die Phase. Dann steht je Phase ein
/// Eintrag da — einmal, auch wenn der Rahmen doppelt kommt.
@Test func aServerWithoutTheTrailGetsOneEntryPerPhase() throws {
    let entries = try trail([
        #"{"type":"step","step":"expand"}"#,
        #"{"type":"step","step":"search"}"#,
        #"{"type":"step","step":"search"}"#,
        #"{"type":"step","step":"answer"}"#,
    ])
    #expect(entries.map(\.text) == ["Frage einordnen", "Beschlüsse durchsuchen", "Antwort schreiben"])
    #expect(entries.allSatisfy { $0.detail == nil })
}

/// Ein Ergebnis ohne offenen Eintrag und eine unbekannte Phase ändern nichts.
@Test func strayFramesChangeNothing() throws {
    #expect(try trail([#"{"type":"step","step":"search","detail":"3 Anlagen"}"#]).isEmpty)
    #expect(try trail([#"{"type":"step","step":"rerank"}"#]).isEmpty)
    #expect(try trail([#"{"type":"step"}"#]).isEmpty)
}

/// Beim Live-Streaming der Ratsdebatten aktualisiert das Backend das Ergebnis
/// desselben Schritts mehrfach — der Eintrag bleibt einer, nur das Detail wächst mit.
@Test func repeatedDetailFramesUpdateLastEntryInPlace() throws {
    let entries = try trail([
        #"{"type":"step","step":"search","text":"Wortbeiträge nach Fraktionen durchsuchen"}"#,
        #"{"type":"step","step":"search","detail":"24 Wortbeiträge gefunden"}"#,
        #"{"type":"step","step":"summarize","text":"Positionen je Fraktion zusammenfassen"}"#,
        #"{"type":"step","step":"summarize","detail":"24 Wortbeiträge · 3 Fraktionen: SPD, Grüne, CDU"}"#,
        #"{"type":"step","step":"summarize","detail":"1 von 3 Fraktionen zusammengefasst: SPD"}"#,
        #"{"type":"step","step":"summarize","detail":"3 Fraktionen: SPD, Grüne, CDU"}"#,
    ])
    #expect(entries.map(\.text) == [
        "Wortbeiträge nach Fraktionen durchsuchen",
        "Positionen je Fraktion zusammenfassen",
    ])
    #expect(entries.map(\.detail) == [
        "24 Wortbeiträge gefunden",
        "3 Fraktionen: SPD, Grüne, CDU",
    ])
}
