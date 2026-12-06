import Foundation

// MARK: - The majority calculator (`GET /api/tools/majorities`)

/// Which factions and groups together hold a majority — in the council and in
/// every committee. Permission `council_tools` (role *Ratsmitglied*).
///
/// **Everything is computed on the server** (`web/backend/app/majorities.py`):
/// the threshold, the selection, the coalitions, the overview across all
/// bodies. The app only draws it — like the web
/// (`components/werkzeuge/mehrheitsrechner.tsx`). A second calculation here
/// would be a second truth about who has a majority.
public struct MajorityCalculator: Decodable, Sendable, Equatable {
    public let bodies: [MajorityBodyOption]
    /// `nil` until the committee seats have been fetched once (weekly run).
    public let body: MajorityBody?
    public let blocks: [MajorityBlock]
    public let advisory: [MajorityAdvisory]
    public let selection: MajoritySelection
    public let coalitions: [MajorityCoalition]
    public let partners: [MajorityPartner]
    public let overview: [MajorityOverview]
    public let asOf: String?

    enum CodingKeys: String, CodingKey {
        case bodies, body, blocks, advisory, selection, coalitions, partners, overview
        case asOf = "as_of"
    }
}

public struct MajorityBodyOption: Decodable, Sendable, Equatable, Identifiable {
    public var id: String { key }
    public let key: String
    public let name: String
    public let short: String
    public let kind: String
    public let votes: Int
}

public struct MajorityBody: Decodable, Sendable, Equatable {
    public let key: String
    public let name: String
    public let short: String
    /// `council`, `administrative` or `committee`.
    public let kind: String
    public let votes: Int
    public let majority: Int
    public let notes: [String]
    /// Could all factions together reach the majority? Not in the youth
    /// welfare committee, where most votes sit with members without a seat
    /// in the council.
    public let reachable: Bool
    public let sourceURL: String

    enum CodingKeys: String, CodingKey {
        case key, name, short, kind, votes, majority, notes, reachable
        case sourceURL = "source_url"
    }
}

public struct MajorityBlock: Decodable, Sendable, Equatable, Identifiable {
    public var id: String { key }
    public let key: String
    public let short: String
    public let label: String
    /// `faction`, `group`, `single`, `mayor` or `external`.
    public let kind: String
    public let color: String
    public let colorDark: String
    public let seats: Int
    /// Members without a council seat (`external`) count towards the
    /// threshold but are no block one can choose.
    public let selectable: Bool
    public let members: [String]
    public let parties: [String]
    public let functions: [MajorityFunction]

    enum CodingKeys: String, CodingKey {
        case key, short, label, kind, color, seats, selectable, members, parties, functions
        case colorDark = "color_dark"
    }
}

public struct MajorityFunction: Decodable, Sendable, Equatable {
    public let label: String
    public let seats: Int
}

public struct MajorityAdvisory: Decodable, Sendable, Equatable {
    public let name: String
    public let role: String
    public let key: String?
    public let short: String?
    public let color: String
    public let colorDark: String

    enum CodingKeys: String, CodingKey {
        case name, role, key, short, color
        case colorDark = "color_dark"
    }
}

public struct MajoritySelection: Decodable, Sendable, Equatable {
    public let include: [String]
    public let exclude: [String]
    public let seats: Int
    public let missing: Int
    public let hasMajority: Bool
    public let maxSeats: Int
    public let possible: Bool

    enum CodingKeys: String, CodingKey {
        case include, exclude, seats, missing, possible
        case hasMajority = "has_majority"
        case maxSeats = "max_seats"
    }
}

public struct MajorityCoalition: Decodable, Sendable, Equatable {
    public let blocks: [String]
    public let seats: Int
    public let surplus: Int
    /// The blocks this coalition adds to the current selection.
    public let added: [String]
}

public struct MajorityPartner: Decodable, Sendable, Equatable {
    public let key: String
    public let seats: Int
    public let total: Int
    /// Closes the gap on its own.
    public let completes: Bool
    public let coalitions: Int
}

public struct MajorityOverview: Decodable, Sendable, Equatable, Identifiable {
    public var id: String { key }
    public let key: String
    public let short: String
    public let kind: String
    public let votes: Int
    public let majority: Int
    public let seats: Int
    public let hasMajority: Bool
    public let missing: Int
    public let possible: Bool
    public let reachable: Bool

    enum CodingKeys: String, CodingKey {
        case key, short, kind, votes, majority, seats, missing, possible, reachable
        case hasMajority = "has_majority"
    }
}

// MARK: - The selection

/// What a block is set to: in (`dabei`) or out (`ohne`).
public enum MajorityChoice: String, Sendable {
    case dabei, ohne
}

/// The calculator's selection — the same rules as `lib/werkzeuge.ts` on the
/// web, so a shared link means the same thing in both places.
public struct MajoritySelectionState: Sendable, Equatable {
    /// `nil` = the council (the server's default body).
    public var body: String?
    public var dabei: [String]
    public var ohne: [String]

    public init(body: String? = nil, dabei: [String] = [], ohne: [String] = []) {
        self.body = body
        self.dabei = dabei.filter { !ohne.contains($0) }
        self.ohne = ohne
    }

    public func choice(for key: String) -> MajorityChoice? {
        if dabei.contains(key) { return .dabei }
        if ohne.contains(key) { return .ohne }
        return nil
    }

    /// A tap on "dabei" or "ohne": moves the block there — or, if it was
    /// already there, back to open.
    public func toggling(_ key: String, to target: MajorityChoice) -> Self {
        var next = self
        let was = choice(for: key)
        next.dabei.removeAll { $0 == key }
        next.ohne.removeAll { $0 == key }
        if was != target {
            if target == .dabei { next.dabei.append(key) } else { next.ohne.append(key) }
        }
        return next
    }

    /// Takes over a coalition: its blocks are in, "ohne" stays.
    public func adopting(_ blocks: [String]) -> Self {
        var next = self
        next.dabei = blocks.filter { !ohne.contains($0) }
        return next
    }

    public var isEmpty: Bool { dabei.isEmpty && ohne.isEmpty }

    /// The API query (`body`, `include`, `exclude`).
    public var apiQuery: [URLQueryItem] {
        var items: [URLQueryItem] = []
        if let body { items.append(URLQueryItem(name: "body", value: body)) }
        if !dabei.isEmpty { items.append(URLQueryItem(name: "include", value: dabei.joined(separator: ","))) }
        if !ohne.isEmpty { items.append(URLQueryItem(name: "exclude", value: ohne.joined(separator: ","))) }
        return items
    }

    /// The web address with this selection (`?gremium=&dabei=&ohne=`) — for
    /// sharing; the page there opens with the same selection.
    public func webURL(host: String = "ratslotse.de") -> URL? {
        var components = URLComponents()
        components.scheme = "https"
        components.host = host
        components.path = "/werkzeuge/mehrheiten"
        var items: [URLQueryItem] = []
        if let body { items.append(URLQueryItem(name: "gremium", value: body)) }
        if !dabei.isEmpty { items.append(URLQueryItem(name: "dabei", value: dabei.joined(separator: ","))) }
        if !ohne.isEmpty { items.append(URLQueryItem(name: "ohne", value: ohne.joined(separator: ","))) }
        components.queryItems = items.isEmpty ? nil : items
        return components.url
    }
}

// MARK: - The seat arc

/// One seat in the half circle, in a 2 × 1 box (centre at x = 1, y = 1).
public struct MajoritySeat: Sendable, Equatable {
    public let x: Double
    public let y: Double
    public let r: Double
    public let row: Int
}

public enum MajorityArc {
    /// How many rows the arc needs — few seats stand in one row
    /// (`reihenFuer` in `lib/werkzeuge.ts`).
    public static func rows(for seats: Int) -> Int {
        if seats <= 16 { return 1 }
        if seats <= 30 { return 2 }
        return 3
    }

    /// The seats of a half circle, ordered from left to right across all rows
    /// — the same geometry as `halbkreis` in `lib/wahlabend.ts`, so the app
    /// and the web seat everyone in the same place.
    public static func seats(_ n: Int, rows: Int, inner: Double) -> [MajoritySeat] {
        guard n > 0, rows > 0 else { return [] }
        let radii = (0..<rows).map { i in
            rows == 1 ? 1 : inner + Double(i) * (1 - inner) / Double(rows - 1)
        }
        let sum = radii.reduce(0, +)
        var perRow = radii.map { Int((Double(n) * $0 / sum).rounded(.down)) }
        var rest = n - perRow.reduce(0, +)
        var i = rows - 1
        while rest > 0 {
            perRow[i] += 1
            rest -= 1
            i = (i - 1 + rows) % rows
        }
        let rowGap = rows > 1 ? (1 - inner) / Double(rows - 1) : 0.3
        var points: [(seat: MajoritySeat, angle: Double)] = []
        for (row, r) in radii.enumerated() {
            let m = perRow[row]
            let arc = Double.pi * r / Double(max(m, 1))
            let radius = min(rowGap, arc) * 0.34
            for j in 0..<m {
                let angle = Double.pi * (1 - (Double(j) + 0.5) / Double(m))
                points.append((MajoritySeat(x: 1 + r * cos(angle), y: 1 - r * sin(angle),
                                            r: radius, row: row), angle))
            }
        }
        return points
            .sorted { $0.angle != $1.angle ? $0.angle > $1.angle : $0.seat.row < $1.seat.row }
            .map(\.seat)
    }

    /// Who sits where: what is in (or previewed) on the left, so the middle
    /// line shows whether it is enough; what is out on the far right. Within
    /// each group the server's order stays (`sitzReihenfolge`).
    public static func seatingOrder(_ blocks: [MajorityBlock], front: [String],
                                    back: [String]) -> [MajorityBlock] {
        func rank(_ b: MajorityBlock) -> Int { front.contains(b.key) ? 0 : back.contains(b.key) ? 2 : 1 }
        return blocks.enumerated()
            .sorted { rank($0.element) != rank($1.element) ? rank($0.element) < rank($1.element) : $0.offset < $1.offset }
            .map(\.element)
    }
}

/// "Grüne", "Grüne und SPD", "Grüne, SPD und Linke".
public func germanList(_ names: [String]) -> String {
    guard names.count > 1 else { return names.first ?? "" }
    return names.dropLast().joined(separator: ", ") + " und " + names[names.count - 1]
}
