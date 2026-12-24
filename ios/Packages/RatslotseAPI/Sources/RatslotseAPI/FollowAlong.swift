import Foundation

/// „Mitlesen": going through a session buoy by buoy while it runs — the same
/// rules as on the web (`lib/mitlesen.ts`). What is here works out which steps
/// there are and which one is up; `FollowAlongView` only draws it.
///
/// A step is a buoy of the course: the formalities together, every item on
/// its own, the closed part last.
public struct FollowAlong: Sendable, Equatable {
    public struct Step: Sendable, Hashable, Identifiable {
        /// The number the step goes by — the first one of the formalities.
        public let key: String
        public let label: String
        public let items: [String]
        public let title: String
        public let stage: Int
        public let stageName: String
        public let isClosed: Bool

        public var id: String { key }
        /// The one item of the step; `nil` for the formalities and the closed part.
        public var item: String? { items.count == 1 ? items[0] : nil }
    }

    /// Where someone is in a session, kept on the device. `follow == false`:
    /// they paged on by themselves, and the broadcast no longer leads.
    public struct Bookmark: Codable, Sendable, Equatable {
        public var active: String?
        public var follow: Bool

        public init(active: String? = nil, follow: Bool = true) {
            self.active = active
            self.follow = follow
        }
    }

    /// Where the step on screen comes from.
    public enum Source: Sendable, Equatable {
        /// No broadcast: one sets the pace.
        case own
        case broadcast
        /// Reading elsewhere while the broadcast moves on.
        case paused
        case over
    }

    public struct Place: Sendable, Equatable {
        public let index: Int
        public let source: Source
        /// Where the broadcast is, also when one reads elsewhere.
        public let broadcastIndex: Int?
    }

    /// The key of the closed part, which has no item number of its own.
    public static let closedKey = "closed"

    public let steps: [Step]

    public init(course: SessionCourse) {
        steps = course.stages.enumerated().flatMap { index, stage in
            stage.cells.compactMap { cell -> Step? in
                if stage.isClosed {
                    return Step(key: Self.closedKey, label: cell.label, items: [], title: stage.name,
                                stage: index, stageName: stage.name, isClosed: true)
                }
                guard let first = cell.items.first else { return nil }
                return Step(key: first, label: cell.label, items: cell.items,
                            title: cell.title ?? course.items[first]?.shortTitle ?? first,
                            stage: index, stageName: stage.name, isClosed: false)
            }
        }
    }

    public func index(of number: String?) -> Int? {
        guard let number else { return nil }
        return steps.firstIndex { $0.key == number || $0.items.contains(number) }
    }

    /// - Parameters:
    ///   - broadcast: the item the broadcast is at, as long as its state is
    ///     fresh; of a block the last one.
    ///   - over: the broadcast has said that the session is finished.
    public func place(_ bookmark: Bookmark, broadcast: String?, over: Bool) -> Place {
        let own = index(of: bookmark.active) ?? 0
        if over { return Place(index: own, source: .over, broadcastIndex: nil) }
        guard let running = index(of: broadcast) else { return Place(index: own, source: .own, broadcastIndex: nil) }
        if bookmark.follow || bookmark.active == nil || own == running {
            return Place(index: running, source: .broadcast, broadcastIndex: running)
        }
        return Place(index: own, source: .paused, broadcastIndex: running)
    }

    /// What is kept while the page follows: the step it is at. When the
    /// broadcast ends or falls silent, one stays there instead of jumping
    /// back to the formalities.
    public func followed(_ place: Place) -> Bookmark? {
        guard place.source == .broadcast, let running = place.broadcastIndex else { return nil }
        return Bookmark(active: steps[running].key, follow: true)
    }

    /// One step on or back. Whoever pages by hand no longer follows; whoever
    /// goes to where the broadcast is, follows again.
    public func move(to target: Int, from place: Place) -> Bookmark {
        let index = min(steps.count - 1, max(0, target))
        guard steps.indices.contains(index) else { return Bookmark() }
        return Bookmark(active: steps[index].key, follow: index == place.broadcastIndex)
    }
}
