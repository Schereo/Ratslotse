import Foundation

/// The deep-research report as blocks (`council/report_plan.py`, Recherche Plus).
///
/// The server sends the blocks as data — stream frame `blocks`, stored under
/// `sources.bausteine` — next to the Markdown version of the same report.
/// This file turns the model's raw data into blocks that are safe to draw:
/// known kinds only, empty blocks dropped, titles and anchors in the same
/// order as the `## ` headings of the Markdown version. It mirrors
/// `web/frontend/lib/bausteine.ts`; whoever changes a rule there changes it
/// here.
///
/// Nothing is calculated that the server already worked out (Verfahrensstand,
/// vote, the reading aids of a table). What IS calculated here depends on
/// today — „in 2 Wochen“, „vor 6 Monaten“ — and must not be stored.
public struct ReportBlock: Sendable, Identifiable, Equatable {
    public enum Kind: String, Sendable, CaseIterable {
        case answer, verdict, figures, timeline, agenda, positions, table, section
        case nextSteps = "next_steps"
        case gap, procedure, vote
    }

    /// Position among the visible blocks.
    public let id: Int
    public let kind: Kind
    public let title: String
    public let data: [String: JSONValue]

    /// The blocks worth drawing. `raw` is model output: nothing is guaranteed.
    public static func visible(from raw: JSONValue?) -> [ReportBlock] {
        var out: [ReportBlock] = []
        for value in raw?.array ?? [] {
            guard let fields = value.object,
                  let kind = Kind(rawValue: fields["typ"]?.string ?? "") else { continue }
            let data = fields["daten"]?.object ?? [:]
            guard hasContent(kind, data) else { continue }
            let untitled = kind == .answer || kind == .verdict
            let title = untitled ? "" : firstNonEmpty(ReportText.plain(fields["titel"]), defaultTitle(kind))
            out.append(ReportBlock(id: out.count, kind: kind, title: title, data: data))
        }
        return out
    }

    /// Same defaults as the server's Markdown version (`report_plan._md_*`).
    private static func defaultTitle(_ kind: Kind) -> String {
        switch kind {
        case .nextSteps: "Wie es weitergeht"
        case .procedure: "Verfahrensstand"
        case .vote: "Abstimmung"
        default: ""
        }
    }

    private static func firstNonEmpty(_ a: String, _ b: String) -> String { a.isEmpty ? b : a }

    private static func hasContent(_ kind: Kind, _ d: [String: JSONValue]) -> Bool {
        switch kind {
        case .answer, .section, .gap: !ReportText.plain(d["text"]).isEmpty
        case .verdict: !ReportText.plain(d["text"]).isEmpty || !ReportText.plain(d["urteil"]).isEmpty
        case .figures: !ReportText.rows(d["zahlen"]).isEmpty
        case .timeline, .procedure: !ReportText.rows(d["stationen"]).isEmpty
        case .agenda, .nextSteps: !ReportText.rows(d["punkte"]).isEmpty
        case .positions: !ReportText.rows(d["positionen"]).isEmpty
        case .table: !(d["spalten"]?.array ?? []).isEmpty && (d["zeilen"]?.array ?? []).contains { $0.array != nil }
        case .vote: !ReportText.plain(d["titel"]).isEmpty && ReportOutcome.code(d["ergebnis"]) != nil
        }
    }
}

// MARK: - Reading model output

public enum ReportText {
    /// A field as cleaned text: strings, numbers and lists of them, whitespace collapsed.
    public static func plain(_ value: JSONValue?) -> String {
        switch value {
        case .string(let s): return s.split(whereSeparator: \.isWhitespace).joined(separator: " ")
        case .number(let n):
            return n == n.rounded() && abs(n) < 1e15 ? String(Int(n)) : String(n)
        case .array(let items): return items.map { plain($0) }.filter { !$0.isEmpty }.joined(separator: " ")
        default: return ""
        }
    }

    /// The object rows of a list field.
    public static func rows(_ value: JSONValue?) -> [[String: JSONValue]] {
        (value?.array ?? []).compactMap(\.object)
    }

    /// A row's text with its source appended — `[id]` as a citation, otherwise
    /// the source in brackets — unless the text already names it. The same
    /// rule as `mitBeleg` in the web app and `report_plan._beleg` on the server.
    public static func withSource(_ line: String, _ source: JSONValue?) -> String {
        var b = plain(source)
        guard !b.isEmpty else { return line }
        if b.range(of: #"^\d{2,7}$"#, options: .regularExpression) != nil { b = "[\(b)]" }
        let ids = matches(#"\[(?:\d+|A\d+)\]"#, in: b)
        if !ids.isEmpty {
            let missing = ids.filter { !line.contains($0) }
            return missing.isEmpty ? line : "\(line) \(missing.joined(separator: " "))".trimmingCharacters(in: .whitespaces)
        }
        if line.lowercased().contains("laut ") { return line }
        return "\(line) (\(b))".trimmingCharacters(in: .whitespaces)
    }

    /// Is the source a citation id (a chip in the sentence) and not a source in words?
    public static func isCitation(_ source: JSONValue?) -> Bool {
        let b = plain(source)
        return b.range(of: #"\[(?:\d+|A\d+)\]|^\d{2,7}$"#, options: .regularExpression) != nil
    }

    static func matches(_ pattern: String, in text: String) -> [String] {
        guard let regex = try? NSRegularExpression(pattern: pattern) else { return [] }
        let ns = text as NSString
        return regex.matches(in: text, range: NSRange(location: 0, length: ns.length)).map { ns.substring(with: $0.range) }
    }
}

/// Stance and verdict → tint (DESIGNSPRACHE § 2, semantic tints).
public enum ReportTone: Sendable, Equatable {
    case positive, negative, mixed, neutral

    /// Stance of a party or person.
    public static func stance(_ value: JSONValue?) -> ReportTone {
        let s = ReportText.plain(value).lowercased()
        if s.isEmpty { return .neutral }
        if s.hasPrefix("dafür") || s == "ja" { return .positive }
        if s.hasPrefix("dagegen") || s == "nein" { return .negative }
        if ["gespalten", "uneinheitlich", "gewandelt"].contains(where: s.contains) { return .mixed }
        return .neutral
    }

    /// Verdict of a yes/no block → label and tint, `nil` for anything else.
    public static func verdict(_ value: JSONValue?) -> (label: String, tone: ReportTone)? {
        switch ReportText.plain(value).lowercased() {
        case "ja": ("Ja", .positive)
        case "nein": ("Nein", .negative)
        case "teilweise": ("Teilweise", .mixed)
        case "offen": ("Noch offen", .neutral)
        default: nil
        }
    }
}

public enum ReportOutcome {
    private static let codes: Set<String> = ["accepted", "rejected", "postponed", "noted", "no_decision", "settled"]

    /// An outcome code from the database (`council_decisions.outcome`), or `nil`.
    public static func code(_ value: JSONValue?) -> String? {
        guard let s = value?.string, codes.contains(s) else { return nil }
        return s
    }

    /// Outcome of an agenda item in words → the code of the outcome badge.
    public static func fromWords(_ value: JSONValue?) -> String? {
        let e = ReportText.plain(value).lowercased()
        if e.isEmpty { return nil }
        if e.contains("abgelehnt") { return "rejected" }
        if e.contains("vertagt") || e.contains("zurückgestellt") || e.contains("verwiesen") { return "postponed" }
        if e.contains("kenntnis") { return "noted" }
        if e.contains("beschlossen") || e.contains("angenommen") || e.contains("zugestimmt") { return "accepted" }
        return nil
    }
}

// MARK: - Dates (computed on the device: they depend on today)

public enum ReportDates {
    private static let calendar: Calendar = {
        var c = Calendar(identifier: .gregorian)
        c.timeZone = TimeZone(identifier: "Europe/Berlin") ?? .current
        return c
    }()

    /// „21.12.2026“ or „2026-12-21“ → the day, or `nil`.
    public static func day(_ value: String) -> Date? {
        let t = value.trimmingCharacters(in: .whitespaces)
        var parts: (y: Int, m: Int, d: Int)?
        if let m = firstMatch(#"^(\d{4})-(\d{2})-(\d{2})"#, t) { parts = (m[0], m[1], m[2]) }
        else if let m = firstMatch(#"^(\d{1,2})\.(\d{1,2})\.(\d{4})"#, t) { parts = (m[2], m[1], m[0]) }
        guard let p = parts, (1...12).contains(p.m), (1...31).contains(p.d) else { return nil }
        return calendar.date(from: DateComponents(year: p.y, month: p.m, day: p.d))
    }

    private static func firstMatch(_ pattern: String, _ text: String) -> [Int]? {
        guard let regex = try? NSRegularExpression(pattern: pattern) else { return nil }
        let ns = text as NSString
        guard let m = regex.firstMatch(in: text, range: NSRange(location: 0, length: ns.length)) else { return nil }
        let values = (1..<m.numberOfRanges).compactMap { Int(ns.substring(with: m.range(at: $0))) }
        return values.count == m.numberOfRanges - 1 ? values : nil
    }

    private static func days(from a: Date, to b: Date) -> Int {
        calendar.dateComponents([.day], from: calendar.startOfDay(for: a), to: calendar.startOfDay(for: b)).day ?? 0
    }

    /// ISO date → „21.08.2025“; anything else stays as it is.
    public static func german(_ value: String) -> String {
        guard let m = firstMatch(#"^(\d{4})-(\d{2})-(\d{2})"#, value) else { return value }
        return String(format: "%02d.%02d.%04d", m[2], m[1], m[0])
    }

    /// How far ahead a date lies: „heute“, „morgen“, „in 6 Tagen“, „in 3
    /// Wochen“, „in 2 Monaten“ — empty for the past or no date.
    public static func ahead(_ value: String, now: Date = .now) -> String {
        guard let d = day(value) else { return "" }
        let n = days(from: now, to: d)
        if n < 0 { return "" }
        if n == 0 { return "heute" }
        if n == 1 { return "morgen" }
        if n < 14 { return "in \(n) Tagen" }
        if n < 60 { return "in \(Int((Double(n) / 7).rounded())) Wochen" }
        return "in \(Int((Double(n) / 30).rounded())) Monaten"
    }

    /// How long ago a date was: „gestern“, „vor 2 Wochen“, „vor 6 Monaten“,
    /// „vor einem Jahr“ — empty for the future or no date.
    public static func ago(_ value: String, now: Date = .now) -> String {
        guard let d = day(value) else { return "" }
        let n = days(from: d, to: now)
        if n < 0 { return "" }
        if n == 0 { return "heute" }
        if n == 1 { return "gestern" }
        if n < 14 { return "vor \(n) Tagen" }
        if n < 60 { return "vor \(Int((Double(n) / 7).rounded())) Wochen" }
        if n < 345 { return "vor \(Int((Double(n) / 30).rounded())) Monaten" }
        let years = Int((Double(n) / 365).rounded())
        return years == 1 ? "vor einem Jahr" : "vor \(years) Jahren"
    }

    public struct Leaf: Sendable, Equatable {
        public let day: Int
        public let month: String
        public let year: Int
    }

    private static let months = ["Jan", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"]

    /// A date as a calendar leaf — `nil` for anything that is no full date.
    public static func leaf(_ value: String) -> Leaf? {
        guard let d = day(value) else { return nil }
        let c = calendar.dateComponents([.year, .month, .day], from: d)
        guard let y = c.year, let m = c.month, let dd = c.day else { return nil }
        return Leaf(day: dd, month: months[m - 1], year: y)
    }

    public static func currentYear(now: Date = .now) -> Int { calendar.component(.year, from: now) }

    public struct Point: Sendable, Equatable {
        /// „27.02.“
        public let short: String
        public let year: Int
        /// First station of its year — the year is set stronger there.
        public let newYear: Bool
        /// Distance to the NEXT station in four steps: under 2 months, under 8, under 20, more.
        public let gap: Int
    }

    /// A timeline's dates for drawing — `nil` unless every station carries a
    /// full date (the model also writes „2025“); then it is drawn plainly.
    public static func axis(_ values: [String]) -> [Point]? {
        let ds = values.map(day)
        guard !ds.isEmpty, !ds.contains(where: { $0 == nil }) else { return nil }
        let dates = ds.compactMap { $0 }
        return dates.enumerated().map { i, d in
            let c = calendar.dateComponents([.year, .month, .day], from: d)
            let months = i < dates.count - 1 ? abs(dates[i + 1].timeIntervalSince(d)) / (30.44 * 86_400) : 0
            let previousYear = i > 0 ? calendar.component(.year, from: dates[i - 1]) : nil
            return Point(
                short: String(format: "%02d.%02d.", c.day ?? 0, c.month ?? 0),
                year: c.year ?? 0,
                newYear: previousYear != c.year,
                gap: months < 2 ? 0 : months < 8 ? 1 : months < 20 ? 2 : 3
            )
        }
    }

    /// Where today lies inside a window, 0–1 — `nil` outside or without both dates.
    public static func windowPosition(from: String, to: String, now: Date = .now) -> Double? {
        guard let a = day(from), let b = day(to), b > a else { return nil }
        let h = calendar.startOfDay(for: now)
        guard h >= a, h <= b else { return nil }
        return h.timeIntervalSince(a) / b.timeIntervalSince(a)
    }
}

// MARK: - Numbers

public enum ReportNumber {
    public struct Parts: Sendable, Equatable {
        public let prefix: String
        public let value: Double
        public let decimals: Int
        public let grouped: Bool
        public let suffix: String

        /// The value on its way up, in the figure's own format.
        public func formatted(_ current: Double) -> String {
            let formatter = NumberFormatter()
            formatter.locale = Locale(identifier: "de_DE")
            formatter.numberStyle = .decimal
            formatter.minimumFractionDigits = decimals
            formatter.maximumFractionDigits = decimals
            formatter.usesGroupingSeparator = grouped
            return formatter.string(from: NSNumber(value: current)) ?? String(current)
        }
    }

    /// The first number in a key figure: „rund 3,3 ha“ → „rund“, 3.3, „ha“.
    /// `nil` for a figure without a number — and for a bare year, which
    /// counting from 0 to 2027 would only make look silly.
    public static func parts(_ text: String) -> Parts? {
        guard let regex = try? NSRegularExpression(pattern: #"(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d+))?"#) else { return nil }
        let ns = text as NSString
        guard let m = regex.firstMatch(in: text, range: NSRange(location: 0, length: ns.length)) else { return nil }
        let whole = ns.substring(with: m.range(at: 1))
        let frac = m.range(at: 2).location == NSNotFound ? "" : ns.substring(with: m.range(at: 2))
        if frac.isEmpty, whole.range(of: #"^(19|20)\d{2}$"#, options: .regularExpression) != nil,
           text.trimmingCharacters(in: .whitespaces) == whole { return nil }
        guard let value = Double(whole.replacingOccurrences(of: ".", with: "") + (frac.isEmpty ? "" : "." + frac)) else { return nil }
        return Parts(
            prefix: ns.substring(to: m.range.location).trimmingCharacters(in: .whitespaces),
            value: value, decimals: frac.count, grouped: whole.contains("."),
            suffix: ns.substring(from: NSMaxRange(m.range)).trimmingCharacters(in: .whitespaces)
        )
    }

    private static let cell = #"^[+−-]?\s*[\d.,]+\s*(%|€|Mio\.?|Mrd\.?|Tsd\.?|ha|m²|m)?(\s*(€|Mio\.? €|Mrd\.? €))?$"#

    /// Which table columns hold numbers — those are set right-aligned. The
    /// first column names the row and stays left even when it is a number.
    public static func numericColumns(count: Int, rows: [[String]]) -> [Bool] {
        (0..<count).map { j in
            guard j > 0 else { return false }
            let cells = rows.map { j < $0.count ? $0[j] : "" }.filter { !$0.isEmpty }
            guard !cells.isEmpty else { return false }
            let numeric = cells.filter { $0.range(of: cell, options: .regularExpression) != nil }.count
            return Double(numeric) / Double(cells.count) >= 0.6
        }
    }
}

// MARK: - Table

/// A table block with the reading aids the server worked out
/// (`council/report_table.py`, `daten.auswertung`).
public struct ReportTable: Sendable, Equatable {
    public struct Change: Sendable, Equatable {
        public let text: String
        /// 1 more, -1 less, 0 unchanged — a direction, no verdict.
        public let direction: Int
    }

    public struct Column: Sendable, Equatable {
        public let lowest: Set<Int>
        public let highest: Set<Int>
        public let changes: [Change?]
    }

    public let columns: [String]
    public let rows: [[String]]
    public let numeric: [Bool]
    /// Per row: how far it lies from the row above („+4 Jahre“), empty without a time column.
    public let gaps: [String]
    /// Per column: marks and changes, `nil` for a column without numbers.
    public let analysis: [Column?]
    public let source: JSONValue?

    public var hasStrips: Bool { gaps.contains { !$0.isEmpty } || analysis.contains { $0?.changes.contains { $0 != nil } ?? false } }
    public var hasMarks: Bool { analysis.contains { !($0?.lowest.isEmpty ?? true) || !($0?.highest.isEmpty ?? true) } }
    public var usesPoints: Bool { analysis.contains { $0?.changes.contains { $0?.text.contains("Pkt.") ?? false } ?? false } }

    public func hasStrip(before row: Int) -> Bool {
        guard gaps.indices.contains(row) else { return false }
        return !gaps[row].isEmpty || analysis.contains { col in
            guard let col, col.changes.indices.contains(row) else { return false }
            return col.changes[row] != nil
        }
    }

    public init(data: [String: JSONValue]) {
        let columns = (data["spalten"]?.array ?? []).map { ReportText.plain($0) }
        let rows = (data["zeilen"]?.array ?? []).compactMap(\.array).map { row in
            (0..<columns.count).map { $0 < row.count ? ReportText.plain(row[$0]) : "" }
        }
        self.columns = columns
        self.rows = rows
        numeric = ReportNumber.numericColumns(count: columns.count, rows: rows)
        source = data["beleg"]

        // The server's analysis — taken only if it still fits the table.
        let raw = data["auswertung"]?.object
        let rawGaps = raw?["abstand"]?.array
        let rawColumns = raw?["spalten"]?.array
        if let rawGaps, let rawColumns, rawGaps.count == rows.count, rawColumns.count == columns.count {
            gaps = rawGaps.map { ReportText.plain($0) }
            analysis = rawColumns.map { value -> Column? in
                guard let fields = value.object else { return nil }
                let index: (JSONValue?) -> Set<Int> = { v in
                    Set((v?.array ?? []).compactMap(\.int).filter { $0 >= 0 && $0 < rows.count })
                }
                var changes: [Change?] = (fields["delta"]?.array ?? []).map { item in
                    guard let o = item.object, !ReportText.plain(o["text"]).isEmpty else { return nil }
                    let d = o["richtung"]?.int ?? 0
                    return Change(text: ReportText.plain(o["text"]), direction: d > 0 ? 1 : d < 0 ? -1 : 0)
                }
                while changes.count < rows.count { changes.append(nil) }
                return Column(lowest: index(fields["min"]), highest: index(fields["max"]),
                              changes: Array(changes.prefix(rows.count)))
            }
        } else {
            gaps = Array(repeating: "", count: rows.count)
            analysis = Array(repeating: nil, count: columns.count)
        }
    }
}

// MARK: - Verfahrensstand

/// One station of a Verfahrensstand, as `council/report_facts.py` fills it.
public struct ReportProcedureStation: Sendable, Equatable, Identifiable {
    public enum Status: String, Sendable {
        case done = "erledigt", running = "laeuft", planned = "geplant", pending = "aussteht"
        case protocolPending = "protokoll_aus", noResult = "ohne_ergebnis"
    }

    public let id: Int
    public let step: String
    public let body: String
    public let date: String
    public let status: Status
    public let outcome: String?
    public let vote: String
    public let decisionID: Int?
    public let kind: String
    public let isPublic: Bool?
    public let windowFrom: String
    public let windowTo: String

    /// The stations and which one is current: the first that is running or
    /// still ahead. `current` is `nil` when everything is done.
    public static func list(_ data: [String: JSONValue]) -> (stations: [ReportProcedureStation], current: Int?) {
        let stations = ReportText.rows(data["stationen"]).enumerated().map { i, z in
            ReportProcedureStation(
                id: i,
                step: ReportText.plain(z["schritt"]),
                body: ReportText.plain(z["gremium"]),
                date: ReportText.plain(z["datum"]),
                status: Status(rawValue: z["status"]?.string ?? "") ?? .pending,
                outcome: ReportOutcome.code(z["ergebnis"]),
                vote: ReportText.plain(z["abstimmung"]),
                decisionID: z["beschluss"]?.int,
                kind: ReportText.plain(z["art"]),
                isPublic: z["oeffentlich"]?.bool,
                windowFrom: ReportText.plain(z["fenster_von"]),
                windowTo: ReportText.plain(z["fenster_bis"])
            )
        }
        let current = stations.firstIndex { [.running, .planned, .pending].contains($0.status) }
        return (stations, current)
    }
}
