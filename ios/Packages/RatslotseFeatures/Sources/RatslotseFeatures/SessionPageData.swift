import Foundation
import RatslotseAPI
import RatslotseDesign

/// Everything the session page draws, worked out once from the answer: the
/// course in stages, results per item, what runs right now. The page on the
/// phone, the two columns on the iPad and the course strip all read from here,
/// so they cannot say different things.
struct SessionPageData {
    /// Four states of the same session, like on the web (`sessionPhase`).
    enum Phase {
        case before, live, past, minutes
    }

    let detail: SessionDetail
    let course: SessionCourse
    let results: SessionResults
    let phase: Phase
    let now: Date
    /// The state from the broadcast while it is fresh.
    let liveState: LiveState?
    private let agenda: [String: AgendaItem]
    private let runningKeys: Set<String>

    init(detail: SessionDetail, now: Date) {
        self.detail = detail
        self.now = now
        course = detail.course ?? SessionCourse(plain: detail.agendaItems)
        results = SessionResults(detail: detail)
        agenda = Dictionary(detail.agendaItems.map { ($0.itemNumber, $0) }, uniquingKeysWith: { first, _ in first })
        let live = detail.liveState.flatMap { LiveStateText.isFresh($0, now: now) ? $0 : nil }
        liveState = live
        runningKeys = LiveStateText.runningKeys(
            live, agendaKeys: detail.agendaItems.filter { $0.isPublic != 0 }.map { LiveStateText.itemKey($0.itemNumber) })
        phase = Self.phase(detail, live: live, now: now)
    }

    private static func phase(_ detail: SessionDetail, live: LiveState?, now: Date) -> Phase {
        if detail.hasProtocol { return .minutes }
        if live != nil { return .live }
        guard let start = SessionClock.start(day: detail.sessionDate, time: detail.sessionTime) else { return .past }
        if now < start { return .before }
        if detail.liveState?.finished == true { return .past }
        // The server closes the window (`council/live.py`); the cap only
        // catches an answer without it.
        let end = detail.liveUntil.flatMap { SessionClock.start(day: detail.sessionDate, time: $0) }
            ?? start.addingTimeInterval(3 * 3600)
        return now < end ? .live : .past
    }

    /// The council is broadcast: while it sits, the state comes anew every 20 s.
    /// Pages ask after each pause, not before — before the first one the session
    /// is not there yet, and one opened early only turns live later.
    var hasNews: Bool { phase == .live && Committee.isCouncil(detail.committee) }

    func item(_ number: String) -> SessionCourse.Item? { course.items[number] }
    func agendaItem(_ number: String) -> AgendaItem? { agenda[number] }

    /// How the item ended, in words: the text of the decision, until the
    /// minutes the report of the evening (as in `session-page.tsx`). What the
    /// agenda says beforehand knows the proposal alone.
    func outcomeText(_ number: String) -> String? {
        results[number]?.text ?? agenda[number]?.reportText
    }

    func isRunning(_ number: String) -> Bool {
        runningKeys.contains(LiveStateText.itemKey(number))
    }

    /// The item the broadcast is at; the last one of a block of formalities.
    var running: String? { itemNumbers.last(where: isRunning) }

    /// In the order of the agenda.
    var itemNumbers: [String] { course.stages.flatMap(\.itemNumbers) }

    var important: [String] { itemNumbers.filter { course.items[$0]?.important == true } }

    /// „MONTAG · 21. DEZ. 2026 · 18:00 UHR", with „HEUTE" and „MORGEN".
    var kicker: String {
        let day: String
        switch SessionClock.dayWord(day: detail.sessionDate, now: now) {
        case "Heute": day = "Heute"
        case "Morgen": day = "Morgen"
        default: day = RatsDate.weekdayName(detail.sessionDate) ?? ""
        }
        return [day.isEmpty ? nil : day,
                RatsDate.short(detail.sessionDate),
                detail.sessionTime.map { "\($0.prefix(5)) Uhr" }].compactMap { $0 }.joined(separator: " · ")
    }

    /// „46 öffentlich · 9 nichtöffentlich".
    var counts: String {
        [course.publicCount > 0 ? "\(course.publicCount) öffentlich" : nil,
         course.closedCount > 0 ? "\(course.closedCount) nichtöffentlich" : nil].compactMap { $0 }.joined(separator: " · ")
    }

    /// Quietly at the foot of a row: the template, where the matter was
    /// before, its documents — and where it goes next.
    /// Where the documents stand below the row anyway, they are not counted.
    func footnote(_ number: String, countsDocuments: Bool = true) -> String? {
        guard let item = course.items[number] else { return nil }
        let row = agenda[number]
        var parts: [String] = []
        if phase != .minutes {
            let earlier = priorStations(item)
            if earlier.count == 1 {
                parts.append("vorher \(Committee.short(earlier[0].committee)) \(shortDay(earlier[0].sessionDate))")
            } else if earlier.count > 1 {
                parts.append("vorher in \(earlier.count) Sitzungen")
            }
        }
        let next = onwardStops(item)
        if !next.isEmpty {
            parts.append("danach " + next.map {
                "\(Committee.short($0.committee)) \(shortDay($0.sessionDate))\($0.isPublic ? "" : ", nichtöffentlich")"
            }.joined(separator: ", "))
        }
        if countsDocuments, phase != .minutes, let documents = row?.attachments.count, documents > 0 {
            parts.append(documents == 1 ? "1 Unterlage" : "\(documents) Unterlagen")
        }
        return parts.isEmpty ? nil : parts.joined(separator: " · ")
    }

    /// The stations before this session. They come ordered by day and time:
    /// the committee at 16:00 counts for the council at 18:00.
    private func priorStations(_ item: SessionCourse.Item) -> [SessionCourse.Station] {
        if let here = item.journey.firstIndex(where: { $0.ksinr == detail.ksinr }) {
            return Array(item.journey[..<here])
        }
        return item.journey.filter { $0.sessionDate < detail.sessionDate }
    }

    /// The next public stop and, where it is another, the council that decides
    /// (`onwardStops` in `lib/session-page.ts`). Once the minutes are there,
    /// only what is still ahead.
    private func onwardStops(_ item: SessionCourse.Item) -> [SessionCourse.NextStop] {
        let today = Self.isoDay(now)
        let stops = (item.nextStops ?? []).filter { phase != .minutes || $0.sessionDate.prefix(10) >= today }
        let open = stops.filter(\.isPublic)
        guard let first = open.first else { return Array(stops.prefix(1)) }
        guard let council = open.first(where: { Committee.isCouncil($0.committee) }), council != first else { return [first] }
        return [first, council]
    }

    /// „14.12." — with the year where it is not the session's.
    private func shortDay(_ iso: String) -> String {
        let parts = iso.prefix(10).split(separator: "-")
        guard parts.count == 3 else { return iso }
        let day = "\(parts[2]).\(parts[1])."
        return iso.prefix(4) == detail.sessionDate.prefix(4) ? day : "\(day)\(parts[0])"
    }

    static func isoDay(_ date: Date) -> String {
        let formatter = DateFormatter()
        formatter.calendar = Calendar(identifier: .gregorian)
        formatter.locale = Locale(identifier: "en_US_POSIX")
        formatter.timeZone = SessionClock.zone
        formatter.dateFormat = "yyyy-MM-dd"
        return formatter.string(from: date)
    }

    /// „in etwa 8 Wochen" — an estimate should not sound more exact than it is.
    /// `nil` once the day is over.
    func roughlyIn(_ iso: String) -> String? {
        guard let target = SessionClock.start(day: iso, time: "12:00"),
              let today = SessionClock.start(day: Self.isoDay(now), time: "12:00") else { return nil }
        let days = Int((target.timeIntervalSince(today) / 86_400).rounded())
        if days < 0 { return nil }
        if days <= 4 { return "in den nächsten Tagen" }
        let weeks = Int((Double(days) / 7).rounded())
        return weeks <= 1 ? "in etwa einer Woche" : "in etwa \(weeks) Wochen"
    }
}

/// The sign of an agenda item — `council/course.py::ICONS`, the same table as
/// `web/frontend/lib/course-icons.ts` (`tests/test_course.py` holds all three).
enum CourseIcon {
    static let glyphs: [String: RatsGlyph] = [
        "formalities": .listChecks,
        "citizen_question": .messageCircleQuestion,
        "inquiries": .messagesSquare,
        "announcement": .megaphone,
        "sign": .signpost,
        "bike": .bike,
        "bus": .bus,
        "ticket": .ticket,
        "speed": .gauge,
        "route": .route,
        "parking": .squareParking,
        "closure": .ban,
        "building": .building2,
        "housing": .home,
        "plan": .map,
        "greenery": .leaf,
        "water": .droplets,
        "energy": .wind,
        "waste": .trash2,
        "money": .euro,
        "environment": .flaskConical,
        "renovation": .wrench,
        "personnel": .userPlus,
        "statute": .fileText,
        "airfield": .plane,
        "school": .graduationCap,
        "daycare": .baby,
        "sport": .quiz,
        "culture": .drama,
        "social": .heartHandshake,
        "report": .clipboardList,
        "motion": .filePen,
    ]

    static func glyph(_ key: String?) -> RatsGlyph { key.flatMap { glyphs[$0] } ?? .fileText }
}
