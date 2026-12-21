import Foundation
import Testing
@testable import RatslotseAPI

/// 17:00 in Oldenburg ist 15:00 UTC im Sommer und 16:00 UTC im Winter —
/// unabhängig davon, in welcher Zone das Gerät gerade steht.
@Test(arguments: [
    ("2026-07-01", "17:00", "2026-07-01T15:00:00Z"),
    ("2026-07-01", "17:00:00", "2026-07-01T15:00:00Z"),
    ("2026-12-03", "16:30", "2026-12-03T15:30:00Z"),
    ("2026-12-03T00:00:00", nil, "2026-12-03T16:00:00Z"),
    ("2026-12-03", "", "2026-12-03T16:00:00Z"),
])
func sessionStartIsBerlinTime(day: String, time: String?, utc: String) throws {
    let erwartet = try #require(ISO8601DateFormatter().date(from: utc))
    #expect(SessionClock.start(day: day, time: time) == erwartet)
}

@Test func unreadableDayGivesNil() {
    #expect(SessionClock.start(day: "irgendwann", time: "17:00") == nil)
}

// MARK: - „Steht an": wie weit ein Sitzungstag weg ist

/// Ein Zeitpunkt in Oldenburger Ortszeit — der Tag zählt dort, nicht im Gerät.
private func berlin(_ day: String, _ time: String) -> Date {
    SessionClock.start(day: day, time: time)!
}

/// Montag, 21.12.2026, mittags — der Tag, an dem Tim danach fragte.
private let montag = berlin("2026-12-21", "12:00")
private let freitag = berlin("2026-12-25", "12:00")

@Test(arguments: [
    ("2026-12-21", "Heute"),
    ("2026-12-22", "Morgen"),
    ("2026-12-23", "Übermorgen"),
    ("2026-12-24", "Diese Woche"),   // Do, 3 Tage
    ("2026-12-27", "Diese Woche"),   // So, 6 Tage
    ("2026-12-28", "Nächste Woche"), // Mo, 7 Tage
    ("2027-01-04", "In 2 Wochen"),   // über den Jahreswechsel
    ("2027-01-14", "In 3 Wochen"),
])
func dayWordCountsCalendarWeeksFromMonday(day: String, word: String) {
    #expect(SessionClock.dayWord(day: day, now: montag) == word)
}

@Test func onFridayNextMondayIsAlreadyNextWeek() {
    #expect(SessionClock.dayWord(day: "2026-12-28", now: freitag) == "Nächste Woche")
    #expect(SessionClock.dayWord(day: "2026-12-31", now: freitag) == "Nächste Woche")
}

@Test func dayWordTurnsAtMidnightInOldenburg() {
    #expect(SessionClock.dayWord(day: "2026-12-22", now: berlin("2026-12-21", "23:59")) == "Morgen")
    #expect(SessionClock.dayWord(day: "2026-12-22", now: berlin("2026-12-22", "00:01")) == "Heute")
}

@Test func dayWordIsNilForThePastOrUnreadable() {
    #expect(SessionClock.dayWord(day: "2026-12-20", now: montag) == nil)
    #expect(SessionClock.dayWord(day: "", now: montag) == nil)
    #expect(SessionClock.dayWord(day: "irgendwann", now: montag) == nil)
}
