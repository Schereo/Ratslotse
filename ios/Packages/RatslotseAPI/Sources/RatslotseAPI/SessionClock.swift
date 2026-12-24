import Foundation

/// Wann eine Sitzung beginnt — als echter Zeitpunkt, nicht als Uhrzeit des
/// Telefons.
///
/// Das Ratsinfo nennt Tag und Uhrzeit in Oldenburger Ortszeit ohne Zone
/// („2026-10-08", „17:00:00"). Bis 10/2026 las die App das mit der Zeitzone
/// des **Geräts**: Wer in Lissabon den Kalendereintrag anlegte, bekam die
/// Sitzung eine Stunde zu früh, in New York sechs Stunden. Hier ist die Zone
/// fest Europe/Berlin — dieselbe, in der die Sitzung stattfindet; der
/// Kalender rechnet sie dann selbst in die Zone des Geräts um.
///
/// Ohne SwiftUI und EventKit, damit es in den Paket-Tests in Sekunden läuft.
public enum SessionClock {
    public static let zone = TimeZone(identifier: "Europe/Berlin")!

    /// Uhrzeit, wenn das Ratsinfo keine nennt.
    public static let fallbackTime = "17:00"

    private static let parser: DateFormatter = {
        let f = DateFormatter()
        f.calendar = Calendar(identifier: .gregorian)
        f.locale = Locale(identifier: "en_US_POSIX")
        f.timeZone = zone
        f.dateFormat = "yyyy-MM-dd HH:mm"
        return f
    }()

    /// `day` darf ein ISO-Datum oder ein Zeitstempel sein (es zählen die
    /// ersten zehn Zeichen), `time` „HH:mm" oder „HH:mm:ss". `nil`, wenn sich
    /// daraus kein Zeitpunkt lesen lässt.
    public static func start(day: String, time: String?) -> Date? {
        let uhr = time.map { String($0.trimmingCharacters(in: .whitespaces).prefix(5)) }
            .flatMap { $0.isEmpty ? nil : $0 } ?? fallbackTime
        return parser.date(from: "\(day.prefix(10)) \(uhr)")
    }

    /// Wie weit ein Sitzungstag entfernt ist, in Worten: „Heute", „Morgen",
    /// „Übermorgen", „Diese Woche", „Nächste Woche", „In 3 Wochen" — `nil`
    /// für einen vergangenen Tag oder ein unlesbares Datum.
    ///
    /// Für „Steht an" auf den Themenkarten, wie `terminWort` im Web
    /// (`web/frontend/lib/termin.ts`): Ein nacktes Datum lässt rechnen, ob das
    /// diese oder nächste Woche ist (Tim, 21.12.2026). Gezählt wird in
    /// Kalenderwochen ab Montag, nicht in Tagen durch sieben — am Freitag ist
    /// der Montag in drei Tagen „Nächste Woche", der Donnerstag in sechs Tagen
    /// auch. „Heute" ist der Tag in Oldenburg, nicht in der Zone des Geräts.
    public static func dayWord(day: String, now: Date = Date()) -> String? {
        let parts = day.prefix(10).split(separator: "-").compactMap { Int($0) }
        guard parts.count == 3 else { return nil }
        var local = Calendar(identifier: .gregorian)
        local.timeZone = zone
        let today = local.dateComponents([.year, .month, .day], from: now)
        guard let heute = dayNumber(today.year, today.month, today.day),
              let ziel = dayNumber(parts[0], parts[1], parts[2]) else { return nil }
        let tage = ziel - heute
        switch tage {
        case ..<0: return nil
        case 0: return "Heute"
        case 1: return "Morgen"
        case 2: return "Übermorgen"
        default: break
        }
        switch (monday(ziel) - monday(heute)) / 7 {
        case 0: return "Diese Woche"
        case 1: return "Nächste Woche"
        case let wochen: return "In \(wochen) Wochen"
        }
    }

    /// Tage seit 1970-01-01 für einen Kalendertag, ohne Uhrzeit und Zone.
    private static func dayNumber(_ year: Int?, _ month: Int?, _ day: Int?) -> Int? {
        guard let year, let month, let day, month >= 1, month <= 12, day >= 1, day <= 31 else { return nil }
        var utc = Calendar(identifier: .gregorian)
        utc.timeZone = TimeZone(identifier: "UTC")!
        guard let date = utc.date(from: DateComponents(year: year, month: month, day: day)) else { return nil }
        return Int((date.timeIntervalSince1970 / 86_400).rounded(.down))
    }

    /// Montag derselben Kalenderwoche, als Tageszahl — 1970-01-01 war ein
    /// Donnerstag, `(t + 3) % 7` ist 0 am Montag.
    private static func monday(_ t: Int) -> Int {
        t - (((t + 3) % 7) + 7) % 7
    }
}
