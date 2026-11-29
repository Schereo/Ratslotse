import Foundation

/// One entry of the search trail of a question: what "Frag den Rat" is doing
/// and, once it is known, what came of it.
public struct SearchTrailEntry: Sendable, Equatable, Identifiable {
    /// Position in the trail. Entries are only ever appended, so it is stable.
    public let id: Int
    /// The phase the entry belongs to (`expand`, `search`, `answer`).
    public let step: String
    public let text: String
    public var detail: String?

    public init(id: Int, step: String, text: String, detail: String? = nil) {
        self.id = id
        self.step = step
        self.text = text
        self.detail = detail
    }
}

/// The search trail of the ask stream (since 11/2026).
///
/// The server builds the texts (`council/search_trail.py`) and sends them in
/// the familiar `step` frame: `text` opens an entry, `detail` without `text`
/// is the result of the entry opened last. The app only shows them, so a new
/// step needs no build. The same rules as the web (`lib/qa-schritte.ts`).
public enum SearchTrail {
    /// What a server from before the trail gets: it sends the bare phase, and
    /// each phase becomes one entry without a result.
    static let phaseTexts: [String: String] = [
        "expand": "Frage einordnen",
        "search": "Beschlüsse durchsuchen",
        "answer": "Antwort schreiben",
    ]

    /// The trail after one more `step` frame. Pure, so it can be tested
    /// without a simulator.
    public static func advanced(
        _ entries: [SearchTrailEntry], by event: SSEEvent
    ) -> [SearchTrailEntry] {
        let step = event.step ?? ""
        let text = (event.text ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        let detail = (event.detail ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        if !text.isEmpty {
            return entries + [SearchTrailEntry(
                id: entries.count, step: step, text: text,
                detail: detail.isEmpty ? nil : detail
            )]
        }
        if !detail.isEmpty {
            guard var last = entries.last else { return entries }
            last.detail = detail
            return Array(entries.dropLast()) + [last]
        }
        guard !step.isEmpty, entries.last?.step != step,
              let legacy = phaseTexts[step]
        else { return entries }
        return entries + [SearchTrailEntry(id: entries.count, step: step, text: legacy)]
    }
}
