import Foundation

// MARK: - Preparing for the next sessions (`GET /api/tools/preparation`)

/// What is coming up in the committees a council member sits in
/// (`web/backend/app/session_preparation.py`). The items of a session come
/// from the session itself, what is known about each stands on its own page.
public struct SessionPreparation: Decodable, Sendable, Equatable {
    /// Who the account belongs to (slug), `nil` until somebody was chosen.
    public let person: String?
    public let people: [CouncilPersonGroup]
    public let sessions: [PreparationSession]
    public let dates: [PreparationDate]
    /// The latest past ones — only while `sessions` is empty.
    public let recent: [PreparationSession]
}

public struct CouncilPersonGroup: Decodable, Sendable, Equatable, Identifiable {
    public var id: String { name }
    public let name: String
    public let members: [CouncilPersonOption]
}

public struct CouncilPersonOption: Decodable, Sendable, Equatable, Identifiable {
    public var id: String { slug }
    public let slug: String
    public let name: String
}

/// A session of one's own committee with its agenda out.
public struct PreparationSession: Decodable, Sendable, Equatable, Identifiable {
    public var id: Int { ksinr }
    public let ksinr: Int
    public let committee: String
    public let sessionDate: String
    public let sessionTime: String?
    /// `chair` or `deputy`.
    public let office: String?
    public let voting: Bool
    /// Items with a page of their own — what there is to prepare.
    public let items: Int
    /// Short titles of the most important items, at most three.
    public let highlights: [String]

    enum CodingKeys: String, CodingKey {
        case ksinr, committee, office, voting, items, highlights
        case sessionDate = "session_date"
        case sessionTime = "session_time"
    }
}

/// The next date of a committee whose agenda is not out yet.
public struct PreparationDate: Decodable, Sendable, Equatable, Identifiable {
    public var id: String { committee }
    public let ksinr: Int?
    public let committee: String
    public let sessionDate: String

    enum CodingKeys: String, CodingKey {
        case ksinr, committee
        case sessionDate = "session_date"
    }
}

/// Whom the account belongs to; `nil` takes it back and has to be sent as such.
public struct CouncilPersonChoice: Encodable, Sendable {
    public let slug: String?
    public init(slug: String?) { self.slug = slug }

    public func encode(to encoder: Encoder) throws {
        var container = encoder.container(keyedBy: CodingKeys.self)
        try container.encode(slug, forKey: .slug)
    }

    enum CodingKeys: String, CodingKey { case slug }
}
