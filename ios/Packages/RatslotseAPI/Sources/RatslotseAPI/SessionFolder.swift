import Foundation

// MARK: - The session folder (`GET /api/tools/session-folders`)

/// The sessions one can open the folder of.
public struct SessionFolders: Codable, Sendable {
    /// Coming sessions whose agenda is out, one's own committees first.
    public let upcoming: [SessionFolderChoice]
    /// The latest past ones — only while `upcoming` is empty.
    public let recent: [SessionFolderChoice]
}

public struct SessionFolderChoice: Codable, Sendable, Identifiable {
    public let ksinr: Int
    public let committee: String
    public let sessionDate: String
    public let sessionTime: String?
    /// Does the council member behind the account sit there?
    public let own: Bool

    public var id: Int { ksinr }

    enum CodingKeys: String, CodingKey {
        case ksinr, committee, own
        case sessionDate = "session_date"
        case sessionTime = "session_time"
    }
}

/// One session as one document to prepare from
/// (`web/backend/app/session_folder.py`): every item with what is to be
/// decided, what it costs, what motions ask for, what is still open, and which
/// page of which document says so.
public struct SessionFolder: Codable, Sendable {
    public let ksinr: Int
    public let committee: String
    public let sessionDate: String
    public let sessionTime: String?
    public let location: String?
    public let summary: String?
    public let closedCount: Int
    public let items: [Item]

    enum CodingKeys: String, CodingKey {
        case ksinr, committee, location, summary, items
        case sessionDate = "session_date"
        case sessionTime = "session_time"
        case closedCount = "closed_count"
    }

    public struct Item: Codable, Sendable, Identifiable {
        public let itemNumber: String
        /// The heading the agenda puts over it („Sport"), else `nil`.
        public let stage: String?
        /// As the council's system has it. Folders kept on the device before
        /// 12/2026 have none.
        public let title: String?
        public let shortTitle: String
        public let typeLabel: String?
        public let important: Bool
        public let importantReason: String?
        public let costLabel: String?
        public let summary: String?
        /// `nil` for formalities, question time and announcements.
        public let facts: Facts?

        public var id: String { itemNumber }

        enum CodingKeys: String, CodingKey {
            case stage, title, important, summary, facts
            case itemNumber = "item_number"
            case shortTitle = "short_title"
            case typeLabel = "type_label"
            case importantReason = "important_reason"
            case costLabel = "cost_label"
        }
    }

    public struct Facts: Codable, Sendable {
        public let templateNumber: String?
        public let applicant: String?
        public let office: String?
        /// The proposal in its own words — only without a dossier.
        public let proposal: String?
        public let sections: [Section]
        public let amendments: [Amendment]
        public let history: [Station]
        public let nextStops: [SessionCourse.NextStop]
        public let documents: [Document]

        enum CodingKeys: String, CodingKey {
            case applicant, office, proposal, sections, amendments, history, documents
            case templateNumber = "template_number"
            case nextStops = "next_stops"
        }
    }

    public struct Section: Codable, Sendable {
        public let key: String
        public let title: String
        /// The template says there is nothing („keine Kosten").
        public let none: Bool
        public let statements: [Statement]
    }

    /// One sentence; `listNo` and `page` say where it stands, `url` opens it.
    public struct Statement: Codable, Sendable, Hashable {
        public let text: String
        public let kind: String
        public let date: String?
        public let listNo: Int?
        public let page: Int?
        public let url: String?

        enum CodingKeys: String, CodingKey {
            case text, kind, date, page, url
            case listNo = "list_no"
        }
    }

    public struct Amendment: Codable, Sendable {
        public let applicants: [String]
        public let label: String
        /// `amendment`, or `motion` — the one that put the item on the agenda.
        public let docType: String
        public let text: String?
        public let reason: String?
        public let outcome: String?
        public let listNo: Int
        public let url: String

        enum CodingKeys: String, CodingKey {
            case applicants, label, text, reason, outcome, url
            case docType = "doc_type"
            case listNo = "list_no"
        }
    }

    /// An earlier session that dealt with the matter.
    public struct Station: Codable, Sendable {
        public let ksinr: Int
        public let committee: String
        public let sessionDate: String
        public let itemNumber: String
        public let outcome: String?
        public let vote: String?
        public let text: String?

        enum CodingKeys: String, CodingKey {
            case ksinr, committee, outcome, vote, text
            case sessionDate = "session_date"
            case itemNumber = "item_number"
        }
    }

    public struct Document: Codable, Sendable {
        public let listNo: Int
        public let label: String
        public let url: String
        public let docType: String?
        public let pages: Int?

        enum CodingKeys: String, CodingKey {
            case label, url, pages
            case listNo = "list_no"
            case docType = "doc_type"
        }
    }
}

// MARK: - What stands on the sheet of an item

/// The rows of a sheet in their order — the same for the display and for
/// paper, and the same as on the web (`components/werkzeuge/session-folder.tsx`).
public struct FolderRow: Sendable {
    public enum Content: Sendable {
        case text(String)
        case statements([Group])
        case motions([SessionFolder.Amendment])
        case nextStops([SessionCourse.NextStop])
        case history([SessionFolder.Station])
        case documents([SessionFolder.Document])
    }

    public struct Group: Sendable {
        /// „Deckung", „Nicht Teil des Beschlusses" — `nil` where the row's
        /// label says it all.
        public let label: String?
        public let statements: [SessionFolder.Statement]
    }

    public let label: String
    /// What one must not overlook: why it matters, what is still open.
    public let accent: Bool
    public let content: Content
}

public extension SessionFolder.Item {
    var rows: [FolderRow] {
        guard let facts else { return [] }
        var rows: [FolderRow] = []
        func add(_ label: String, accent: Bool = false, _ content: FolderRow.Content) {
            rows.append(FolderRow(label: label, accent: accent, content: content))
        }
        if let importantReason { add("Warum wichtig", accent: true, .text(importantReason)) }
        if let proposal = facts.proposal { add("Beschlussvorschlag", .text(proposal)) }
        rows += facts.sections.prefix(1).flatMap(\.rows)
        let amendments = facts.amendments.filter { $0.docType != "motion" }
        if !amendments.isEmpty { add(amendments.count == 1 ? "Änderungsantrag" : "Änderungsanträge", .motions(amendments)) }
        let motions = facts.amendments.filter { $0.docType == "motion" }
        if !motions.isEmpty { add(motions.count == 1 ? "Antrag dazu" : "Anträge dazu", .motions(motions)) }
        rows += facts.sections.dropFirst().flatMap(\.rows)
        if !facts.nextStops.isEmpty { add("Geht danach in", .nextStops(facts.nextStops)) }
        if !facts.history.isEmpty { add("Bisher", .history(facts.history)) }
        if !facts.documents.isEmpty { add("Unterlagen", .documents(facts.documents)) }
        return rows
    }
}

private extension SessionFolder.Section {
    /// Dates and open questions get rows of their own: they are what one looks
    /// for in the meeting.
    var rows: [FolderRow] {
        if none { return [FolderRow(label: title, accent: false, content: .text("Laut Vorlage keine."))] }
        var runs: [(kind: String, statements: [SessionFolder.Statement])] = []
        for statement in statements {
            if runs.last?.kind == statement.kind {
                runs[runs.count - 1].statements.append(statement)
            } else {
                runs.append((statement.kind, [statement]))
            }
        }
        let words = ["not_included": "Nicht Teil des Beschlusses", "coverage": "Deckung"]
        let plain = runs.filter { $0.kind != "dates" && $0.kind != "open" }
            .map { FolderRow.Group(label: words[$0.kind], statements: $0.statements) }
        return (plain.isEmpty ? [] : [FolderRow(label: title, accent: false, content: .statements(plain))])
            + runs.filter { $0.kind == "dates" || $0.kind == "open" }.map {
                FolderRow(label: $0.kind == "dates" ? "Termine" : "Noch offen", accent: $0.kind == "open",
                          content: .statements([FolderRow.Group(label: nil, statements: $0.statements)]))
            }
    }
}

public extension SessionFolder {
    /// The agenda in lines: an item of its own, or the formalities between two
    /// of them side by side — six lines „Genehmigung der Tagesordnung …" push
    /// everything else down.
    var agendaLines: [[Item]] {
        var lines: [[Item]] = []
        for item in items {
            if item.facts == nil, let last = lines.last?.first, last.facts == nil, last.stage == item.stage {
                lines[lines.count - 1].append(item)
            } else {
                lines.append([item])
            }
        }
        return lines
    }

    /// Items with a sheet of their own.
    var sheets: [Item] { items.filter { $0.facts != nil } }
}

/// Labels in the council information system often start with the date of the
/// file: „20241025 DIE GRÜNEN …" reads as „DIE GRÜNEN …" (`ohneDatum` on the web).
func withoutDate(_ label: String) -> String {
    let short = label
        .replacingOccurrences(of: #"^\s*\d{4}[-. ]?\d{2}[-. ]?\d{2}\.?\s*(?:[-–]\s*)?"#, with: "", options: .regularExpression)
        .replacingOccurrences(of: #"^\s*\d{6}\s+"#, with: "", options: .regularExpression)
        .trimmingCharacters(in: .whitespaces)
    return short.isEmpty ? label : short
}

public extension SessionFolder.Document { var title: String { withoutDate(label) } }
public extension SessionFolder.Amendment { var title: String { withoutDate(label) } }
