import Foundation

/// The „Kurs der Sitzung" as the server works it out (`council/course.py`):
/// the agenda in stages, and per item its kind, its sign and whether it
/// matters. The app only draws it — like the web's session page.
public struct SessionCourse: Codable, Sendable, Hashable {
    /// Agenda rows, headings and sealed items included.
    public let publicCount: Int
    public let closedCount: Int
    /// Items of substance: without formalities, question time and the like.
    public let substantiveCount: Int
    /// What the session is about — before the minutes what is up, after them
    /// what came out.
    public let summary: String?
    public let nextSession: NextSession?
    public let nextScheduled: ScheduledSession?
    public let protocolEstimate: ProtocolEstimate?
    public let stages: [Stage]
    /// By item number („Ö 8.7"). Headings and the closed part are not in here.
    public let items: [String: Item]

    enum CodingKeys: String, CodingKey {
        case summary, stages, items
        case publicCount = "public_count"
        case closedCount = "closed_count"
        case substantiveCount = "substantive_count"
        case nextSession = "next_session"
        case nextScheduled = "next_scheduled"
        case protocolEstimate = "protocol_estimate"
    }

    public struct Stage: Codable, Sendable, Hashable {
        /// start · section · motions · urgent · closed · end … — a string, so
        /// that a new kind does not tip the decoding.
        public let kind: String
        public let name: String
        public let nameMedium: String?
        public let nameShort: String?
        public let subtitle: String?
        public let range: String
        public let count: Int
        public let cells: [Cell]

        enum CodingKeys: String, CodingKey {
            case kind, name, subtitle, range, count, cells
            case nameMedium = "name_medium"
            case nameShort = "name_short"
        }

        public var isClosed: Bool { kind == "closed" }
        /// The items of the stage in the order of the agenda.
        public var itemNumbers: [String] { cells.flatMap(\.items) }

        public init(kind: String, name: String, nameMedium: String?, nameShort: String?,
                    subtitle: String?, range: String, count: Int, cells: [Cell]) {
            self.kind = kind
            self.name = name
            self.nameMedium = nameMedium
            self.nameShort = nameShort
            self.subtitle = subtitle
            self.range = range
            self.count = count
            self.cells = cells
        }
    }

    /// One buoy: mostly a single item; the formalities at the start share one
    /// („Ö 1–3"), the closed part is one without items.
    public struct Cell: Codable, Sendable, Hashable {
        public let label: String
        public let title: String?
        public let items: [String]

        public init(label: String, title: String?, items: [String]) {
            self.label = label
            self.title = title
            self.items = items
        }
    }

    public struct Item: Codable, Sendable, Hashable {
        public let shortTitle: String
        public let type: String
        public let typeLabel: String?
        /// A key from `council/course.py::ICONS`.
        public let icon: String
        public let applicant: String?
        public let important: Bool
        public let importantReason: String?
        /// In how many earlier sessions of this committee it was postponed.
        public let postponed: Int
        public let formality: Bool
        /// Is there a page of its own (`/council/punkt`)?
        public let ownPage: Bool
        public let journey: [Station]
        public let nextOnAgenda: LaterAgenda?
        public let nextStops: [NextStop]?
        public let amendmentsLabel: String?
        public let costLabel: String?

        enum CodingKeys: String, CodingKey {
            case type, icon, applicant, important, postponed, formality, journey
            case shortTitle = "short_title"
            case typeLabel = "type_label"
            case importantReason = "important_reason"
            case ownPage = "own_page"
            case nextOnAgenda = "next_on_agenda"
            case nextStops = "next_stops"
            case amendmentsLabel = "amendments_label"
            case costLabel = "cost_label"
        }

        init(plain item: AgendaItem) {
            shortTitle = item.title
            type = "other"
            typeLabel = nil
            icon = "statute"
            applicant = nil
            important = false
            importantReason = nil
            postponed = 0
            formality = false
            ownPage = true
            journey = []
            nextOnAgenda = nil
            nextStops = nil
            amendmentsLabel = nil
            costLabel = nil
        }
    }

    public struct Station: Codable, Sendable, Hashable {
        public let ksinr: Int
        public let committee: String
        public let sessionDate: String
        public let itemNumber: String
        public let outcome: String?

        enum CodingKeys: String, CodingKey {
            case ksinr, committee, outcome
            case sessionDate = "session_date"
            case itemNumber = "item_number"
        }
    }

    public struct LaterAgenda: Codable, Sendable, Hashable {
        public let ksinr: Int
        public let sessionDate: String
        public let itemNumber: String

        enum CodingKeys: String, CodingKey {
            case ksinr
            case sessionDate = "session_date"
            case itemNumber = "item_number"
        }
    }

    /// Where a matter goes after this session.
    public struct NextStop: Codable, Sendable, Hashable {
        public let committee: String
        public let sessionDate: String
        public let isPublic: Bool

        enum CodingKeys: String, CodingKey {
            case committee
            case sessionDate = "session_date"
            case isPublic = "public"
        }
    }

    public struct NextSession: Codable, Sendable, Hashable {
        public let ksinr: Int
        public let sessionDate: String
        public let sessionTime: String?

        enum CodingKeys: String, CodingKey {
            case ksinr
            case sessionDate = "session_date"
            case sessionTime = "session_time"
        }
    }

    public struct ScheduledSession: Codable, Sendable, Hashable {
        public let sessionDate: String
        public let sessionTime: String?

        enum CodingKeys: String, CodingKey {
            case sessionDate = "session_date"
            case sessionTime = "session_time"
        }
    }

    public struct ProtocolEstimate: Codable, Sendable, Hashable {
        public let expected: String
        public let latest: String
        /// „next_session": the minutes are approved in a session that is in
        /// the calendar.
        public let basis: String
        public let approvalDate: String

        enum CodingKeys: String, CodingKey {
            case expected, latest, basis
            case approvalDate = "approval_date"
        }
    }

    /// Only the stages — for the tests of what is worked out from them.
    init(stages: [Stage]) {
        self.stages = stages
        publicCount = 0
        closedCount = 0
        substantiveCount = 0
        summary = nil
        nextSession = nil
        nextScheduled = nil
        protocolEstimate = nil
        items = [:]
    }

    /// An agenda without a course (an older server): one stage, every public
    /// row a plain item — so the page has one way to draw it.
    public init(plain agenda: [AgendaItem]) {
        let open = agenda.filter { $0.isPublic != 0 }
        publicCount = open.count
        closedCount = agenda.count - open.count
        substantiveCount = open.count
        summary = nil
        nextSession = nil
        nextScheduled = nil
        protocolEstimate = nil
        stages = open.isEmpty ? [] : [Stage(
            kind: "section", name: "Tagesordnung", nameMedium: nil, nameShort: nil, subtitle: nil,
            range: [open.first?.itemNumber, open.last?.itemNumber].compactMap { $0 }.joined(separator: " – "),
            count: open.count,
            cells: open.map { Cell(label: $0.itemNumber, title: nil, items: [$0.itemNumber]) })]
        items = Dictionary(open.map { ($0.itemNumber, Item(plain: $0)) }, uniquingKeysWith: { first, _ in first })
    }
}

/// A provisional result, read from the broadcast or the video recording.
public struct SessionVideoResult: Codable, Sendable, Hashable {
    public let itemNumber: String
    public let outcome: String
    public let vote: String?

    enum CodingKeys: String, CodingKey {
        case outcome, vote
        case itemNumber = "item_number"
    }
}

/// Results per agenda item — the same rules as `lib/ergebnisse.ts` on the web:
/// the minutes first, and provisional results only while there are none.
public struct SessionResults: Sendable, Equatable {
    public struct Entry: Sendable, Equatable {
        public let outcome: String
        public let vote: String?
        public let provisional: Bool
        public let decisionID: Int?
        /// What was decided, in plain words — only from the minutes.
        public let text: String?

        init(outcome: String, vote: String?, provisional: Bool, decisionID: Int?, text: String? = nil) {
            self.outcome = outcome
            self.vote = vote
            self.provisional = provisional
            self.decisionID = decisionID
            self.text = text
        }

        /// Written down in one's own transcript — drawn like a provisional one.
        public init(own outcome: String) {
            self.init(outcome: outcome, vote: nil, provisional: true, decisionID: nil)
        }
    }

    private var minutes: [String: Entry] = [:]
    private var video: [String: Entry] = [:]

    public init(detail: SessionDetail) {
        self.init(decisions: detail.decisions, videoResults: detail.videoResults ?? [], hasProtocol: detail.hasProtocol)
    }

    public init(decisions: [DecisionSummary], videoResults: [SessionVideoResult], hasProtocol: Bool) {
        for decision in decisions where decision.kind == "decision" {
            guard let number = decision.itemNumber, let outcome = decision.outcome else { continue }
            let key = Self.minutesKey(number)
            guard minutes[key] == nil else { continue }
            minutes[key] = Entry(outcome: outcome, vote: decision.vote, provisional: false, decisionID: decision.id,
                                 text: [decision.simpleSummary, decision.summary].compactMap { $0 }.first { !$0.isEmpty })
        }
        guard !hasProtocol else { return }
        for result in videoResults {
            let key = Self.videoKey(result.itemNumber)
            guard video[key] == nil else { continue }
            video[key] = Entry(outcome: result.outcome, vote: result.vote, provisional: true, decisionID: nil)
        }
    }

    public subscript(itemNumber: String) -> Entry? {
        minutes[Self.minutesKey(itemNumber)] ?? video[Self.videoKey(itemNumber)]
    }

    public var hasProvisional: Bool { !video.isEmpty }

    /// The minutes carry no prefix: „Ö 6.1" → „6.1".
    static func minutesKey(_ number: String) -> String {
        let trimmed = number.trimmingCharacters(in: .whitespaces)
        guard let space = trimmed.firstIndex(of: " "),
              trimmed[..<space].allSatisfy(\.isLetter) else { return trimmed }
        return trimmed[space...].trimmingCharacters(in: .whitespaces)
    }

    /// Only the official markers fall away: „DZT 1" is not „Ö 1" — shortened
    /// to the same key, an urgent motion's result once hung on the quorum.
    static func videoKey(_ number: String) -> String {
        let trimmed = number.trimmingCharacters(in: .whitespaces)
        guard let first = trimmed.first, "ÖöNn".contains(first),
              trimmed.dropFirst().first == " " else { return trimmed }
        return trimmed.dropFirst(2).trimmingCharacters(in: .whitespaces)
    }
}
