import Foundation
import Testing
@testable import RatslotseAPI

private func json(_ text: String) throws -> JSONValue {
    try JSONDecoder().decode(JSONValue.self, from: Data(text.utf8))
}

private let today = ReportDates.day("04.12.2026")!

/// Unknown and empty blocks fall away; titles follow the server's Markdown
/// version, so the app shows what the web shows.
@Test func visibleBlocksDropUnknownAndEmptyOnes() throws {
    let blocks = ReportBlock.visible(from: try json("""
        [{"typ":"verdict","titel":"soll weg","daten":{"urteil":"nein","text":"Kein Verbot [5]."}},
         {"typ":"timeline","titel":"Verlauf","daten":{"stationen":[{"datum":"2025","text":"Bericht"}]}},
         {"typ":"erfunden","titel":"x","daten":{"text":"y"}},
         {"typ":"figures","titel":"Leer","daten":{"zahlen":[]}},
         {"typ":"table","titel":"Ohne Zeilen","daten":{"spalten":["a"],"zeilen":"kaputt"}},
         {"typ":"next_steps","daten":{"punkte":[{"text":"Haushalt"}]}},
         {"typ":"vote","daten":{"titel":"Wärmeplan","ergebnis":"accepted"}},
         {"typ":"vote","daten":{"titel":"Ohne Ergebnis"}},
         null, "Text"]
        """))
    #expect(blocks.map(\.kind) == [.verdict, .timeline, .nextSteps, .vote])
    #expect(blocks.map(\.title) == ["", "Verlauf", "Wie es weitergeht", "Abstimmung"])
    #expect(ReportBlock.visible(from: nil).isEmpty)
    #expect(ReportBlock.visible(from: try json(#"{"typ":"answer"}"#)).isEmpty)
}

@Test func aSourceIsAppendedOnceAndNeverTwice() {
    #expect(ReportText.withSource("Antrag abgelehnt.", .string("18358")) == "Antrag abgelehnt. [18358]")
    #expect(ReportText.withSource("Antrag abgelehnt [18358].", .string("[18358]")) == "Antrag abgelehnt [18358].")
    #expect(ReportText.withSource("Laut Protokoll dagegen.", .string("Protokoll vom 15.12.2025")) == "Laut Protokoll dagegen.")
    #expect(ReportText.withSource("Bau begonnen.", .string("Pressemitteilung vom 02.10.2026"))
        == "Bau begonnen. (Pressemitteilung vom 02.10.2026)")
    #expect(ReportText.withSource("Text", .string("")) == "Text")
    #expect(ReportText.withSource("Text", .number(20954)) == "Text [20954]")
}

@Test func tonesVerdictsAndOutcomes() {
    #expect(["dafür", "dagegen", "gespalten", "offen", ""].map { ReportTone.stance(.string($0)) }
        == [.positive, .negative, .mixed, .neutral, .neutral])
    #expect(ReportTone.verdict(.string("Nein"))?.label == "Nein")
    #expect(ReportTone.verdict(.string("vielleicht")) == nil)
    #expect(["beschlossen", "einstimmig abgelehnt", "an den Ausschuss verwiesen", "zur Kenntnis genommen", "beraten"]
        .map { ReportOutcome.fromWords(.string($0)) } == ["accepted", "rejected", "postponed", "noted", nil])
    #expect(ReportOutcome.code(.string("accepted")) == "accepted")
    #expect(ReportOutcome.code(.string("erfunden")) == nil)
}

/// The distances depend on today and are computed on the device — the same
/// steps as in the web app (`abstandText`, `seitText`).
@Test func distancesAheadAndBack() {
    #expect(["04.12.2026", "2026-12-05", "10.12.2026", "21.12.2026", "22.02.2027", "03.12.2026", "offen"]
        .map { ReportDates.ahead($0, now: today) }
        == ["heute", "morgen", "in 6 Tagen", "in 2 Wochen", "in 3 Monaten", "", ""])
    #expect(["04.12.2026", "03.12.2026", "20.11.2026", "01.06.2026", "15.12.2025", "15.04.2024", "05.12.2026"]
        .map { ReportDates.ago($0, now: today) }
        == ["heute", "gestern", "vor 2 Wochen", "vor 6 Monaten", "vor einem Jahr", "vor 3 Jahren", ""])
    #expect(ReportDates.german("2025-08-21") == "21.08.2025")
    #expect(ReportDates.german("Sommer 2025") == "Sommer 2025")
}

@Test func timelineAxisLeafAndWindow() {
    let axis = ReportDates.axis(["27.02.2023", "15.04.2024", "28.10.2024", "13.11.2024"])
    #expect(axis?.map(\.short) == ["27.02.", "15.04.", "28.10.", "13.11."])
    #expect(axis?.map(\.newYear) == [true, true, false, false])
    #expect(axis?.map(\.gap) == [2, 1, 0, 0])
    #expect(ReportDates.axis(["27.02.2023", "2024"]) == nil)
    #expect(ReportDates.leaf("21.12.2026") == ReportDates.Leaf(day: 21, month: "Dez", year: 2026))
    #expect(ReportDates.leaf("2028/2029") == nil)
    #expect(ReportDates.windowPosition(from: "2026-11-24", to: "2026-12-14", now: today) == 0.5)
    #expect(ReportDates.windowPosition(from: "2026-12-05", to: "2026-12-14", now: today) == nil)
}

@Test func keyFigureCountsInItsOwnFormat() {
    let ha = ReportNumber.parts("rund 3,3 ha")
    #expect(ha?.prefix == "rund")
    #expect(ha?.suffix == "ha")
    #expect(ha?.formatted(3.3) == "3,3")
    let euro = ReportNumber.parts("1.250.000 €")
    #expect(euro?.value == 1_250_000)
    #expect(euro?.formatted(1_250_000) == "1.250.000")
    #expect(ReportNumber.parts("2027") == nil)
    #expect(ReportNumber.parts("einstimmig") == nil)
}

/// The reading aids come from the server; the app shows the same strings and
/// drops an analysis that does not fit the table any more.
@Test func tableTakesTheServersReadingAids() throws {
    let data = try json("""
        {"spalten":["Seit","Grundsteuer B","Gewerbesteuer"],
         "zeilen":[["1980","300 %","370 %"],["1984","330 %","370 %"],["2025","539 %","439 %"]],
         "beleg":"Statistisches Jahrbuch",
         "auswertung":{"abstand":[null,"+4 Jahre","+41 Jahre"],
           "spalten":[null,
             {"min":[0],"max":[2],"delta":[null,{"text":"+30 Pkt.","richtung":1},{"text":"+209 Pkt.","richtung":1}]},
             {"min":[0,1],"max":[2],"delta":[null,{"text":"±0","richtung":0},{"text":"+69 Pkt.","richtung":1}]}]}}
        """).object!
    let table = ReportTable(data: data)
    #expect(table.numeric == [false, true, true])
    #expect(table.gaps == ["", "+4 Jahre", "+41 Jahre"])
    #expect(table.analysis[1]?.highest == [2])
    #expect(table.analysis[2]?.lowest == [0, 1])
    #expect(table.analysis[2]?.changes[1] == ReportTable.Change(text: "±0", direction: 0))
    #expect(table.hasStrips && table.hasMarks && table.usesPoints)
    #expect(!table.hasStrip(before: 0) && table.hasStrip(before: 1))

    var kaputt = data
    kaputt["auswertung"] = try json(#"{"abstand":[null],"spalten":[null]}"#)
    let plain = ReportTable(data: kaputt)
    #expect(!plain.hasStrips && !plain.hasMarks)
}

@Test func procedureStationsAndTheCurrentOne() throws {
    let data = try json("""
        {"stationen":[
          {"schritt":"Aufstellungsbeschluss","datum":"2025-08-21","status":"erledigt","ergebnis":"accepted","abstimmung":"einstimmig","beschluss":20202},
          {"schritt":"Veröffentlichung des Entwurfs","datum":"2026-08-27","status":"laeuft","fenster_von":"2026-11-23","fenster_bis":"2026-12-28"},
          {"schritt":"Satzungsbeschluss","datum":"","status":"aussteht"},
          {"schritt":"Unbekannt","status":"erfunden"}]}
        """).object!
    let (stations, current) = ReportProcedureStation.list(data)
    #expect(stations.map(\.status) == [.done, .running, .pending, .pending])
    #expect(current == 1)
    #expect(stations[0].decisionID == 20202)
    #expect(stations[1].windowTo == "2026-12-28")
}
