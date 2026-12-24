import CoreLocation
import RatslotseAPI
import RatslotseDesign
import SwiftUI

/// What hangs under an answer: the Eckdaten (`AnswerKeyFactsCard`) and ONE
/// block stay open, the rest is a list with a row per block — the counterpart
/// of `components/answer-blocks.tsx` on the web.
///
/// Until 12/2026 the app opened everything below each other; under a longer
/// matter that was several screens of cards before the next question. Which
/// block stays open the backend decides (`lead_block`,
/// `council/answer_blocks.py`), so app and web agree.
///
/// **Rows open independently.** With only one at a time, closing a long block
/// further up would pull the tapped row out of view.
///
/// Inside a row a block has neither frame nor heading: the row IS the heading.
enum AnswerBlockKey: String, CaseIterable, Hashable {
    /// What the matter is about. The web shows it above the answer; on a phone
    /// it took half the first screen away from it.
    case brief
    case agenda, timeline, parties, chart, money, outlook, map
    case sources, speeches, attachments, press

    var label: String {
        switch self {
        case .brief: "Worum es geht"
        case .agenda: "Tagesordnung"
        case .timeline: "Verlauf"
        case .parties: "Parteien"
        case .chart: "Grafik"
        case .money: "Beträge"
        case .outlook: "Wie es weitergeht"
        case .map: "Karte"
        case .sources: "Beschlüsse"
        case .speeches: "Wortbeiträge"
        case .attachments: "Anlagen"
        case .press: "Pressemitteilungen"
        }
    }

    var glyph: RatsGlyph {
        switch self {
        case .brief: .info
        case .agenda: .listOrdered
        case .timeline: .history
        case .parties: .usersRound
        case .chart: .trendingUp
        case .money: .euro
        case .outlook: .calendarClock
        case .map: .mapPin
        case .sources: .landmark
        case .speeches: .messagesSquare
        case .attachments: .fileText
        case .press: .newspaper
        }
    }

    /// Counted as opened (`UI_EVENTS` in `routers/feedback.py`) — the same
    /// blocks as on the web.
    var countsAsOpened: Bool { ![.sources, .agenda, .brief].contains(self) }
}

// MARK: - What an answer has

/// The blocks an answer can show, read once from its evidence. The backend
/// decides per question which of them it sends; the app shows what came and
/// has no rule of its own by keywords.
struct AnswerBlockContent {
    let index: QuestionCitationIndex
    /// Always open, above everything else.
    let keyFacts: AnswerKeyFacts?
    let lead: AnswerBlockKey?
    /// Blocks about the matter, in the order of the list.
    let insights: [AnswerBlockKey]
    /// Evidence. On a wide iPad the column next to the answer shows it.
    let evidence: [AnswerBlockKey]

    let briefs: [[String: JSONValue]]
    let sessions: [[String: JSONValue]]
    let timeline: AnswerTimelineData?
    /// A history question without a matter of its own: the cited decisions.
    let history: [DecisionSummary]
    let chart: EvidenceChartData?
    let money: [DecisionSummary]
    let planning: [[String: JSONValue]]
    let pins: [QuestionMapPin]
    let speeches: [[String: JSONValue]]
    let attachments: [[String: JSONValue]]
    let press: [[String: JSONValue]]

    /// So many stations the open timeline shows — half a screen; opened from
    /// the list it shows eight, nearly two screens.
    static let openStations = 4

    /// Without a word from the backend (older server, research report).
    /// Parties and map are missing on purpose, as in `council/answer_blocks.py`.
    private static let fallback: [AnswerBlockKey] = [.agenda, .timeline, .chart, .money, .outlook]

    init(answer: String, sources: [DecisionSummary], fields: [String: JSONValue]) {
        func objects(_ key: String) -> [[String: JSONValue]] {
            fields[key]?.array?.compactMap(\.object) ?? []
        }
        let type = fields["qtype"]?.string?.lowercased()
        index = QuestionCitationIndex(text: answer, sources: sources)
        let cited = index.citedSources

        let facts = AnswerKeyFacts(fields["key_facts"])
        briefs = objects("steckbriefe")
        sessions = objects("sessions").filter { !($0["agenda"]?.array ?? []).isEmpty }
        timeline = AnswerTimelineData(fields["timeline"])
        let dated = cited.filter { $0.sessionDate != nil }
            .sorted { ($0.sessionDate ?? "") < ($1.sessionDate ?? "") }
        history = type == "history" && timeline == nil && Set(dated.compactMap(\.sessionDate)).count >= 2 ? dated : []
        chart = EvidenceChartData(fields["chart"])
        money = type == "money" ? cited.filter { ($0.amountEUR ?? 0) > 0 } : []
        planning = objects("planning_procedures")
        pins = questionMapPins(for: cited)
        speeches = objects("debates")
        attachments = objects("attachments")
        press = objects("press_releases")

        func present(_ keys: KeyValuePairs<AnswerBlockKey, Bool>) -> [AnswerBlockKey] {
            keys.compactMap { $0.value ? $0.key : nil }
        }
        let available = present([
            .brief: !briefs.isEmpty,
            .agenda: !sessions.isEmpty,
            .timeline: timeline != nil || !history.isEmpty,
            // A question about one person: the opinions of all parties are noise.
            .parties: type != "person" && ((fields["parties"]?.array ?? []).count >= 2 || !speeches.isEmpty),
            .chart: chart != nil,
            // Not once more what the Eckdaten above already say.
            .money: !Set(money.map(\.id)).isSubset(of: (facts?.amounts ?? []).map(\.id)),
            .outlook: !planning.isEmpty,
            .map: !pins.isEmpty,
        ])
        insights = available
        evidence = present([
            .sources: !sources.isEmpty,
            .speeches: !speeches.isEmpty,
            .attachments: !attachments.isEmpty,
            .press: !press.isEmpty,
        ])

        // Present but null means: no block fits the question. Only a missing
        // field asks for the app's own order.
        if let said = fields["lead_block"] {
            lead = available.first { $0.rawValue == said.string }
        } else {
            lead = Self.fallback.first { available.contains($0) }
        }
        keyFacts = lead == .timeline
            ? facts?.without(shown: (timeline?.stations ?? []).suffix(Self.openStations)) : facts
    }
}

// MARK: - The open block and the list

struct AnswerBlocks: View {
    enum Scope {
        /// Under the answer; `withSources` is false where the sources stand on
        /// their own (shared answer), `withEvidence` false next to the column.
        case answer(withSources: Bool, withEvidence: Bool)
        /// The evidence column of a wide iPad.
        case column
        /// On the page of an item or a decision: evidence only.
        case page
    }

    let content: AnswerBlockContent
    let model: AppModel
    let parties: PartyOpinionsLoader
    var partyRequest: PartyOpinionsRequest?
    let scope: Scope
    var isLive = false
    /// Count „shown“ and „opened“ — for the latest answer of a conversation.
    var counts = false

    @State private var open: Set<AnswerBlockKey> = []
    @State private var hasReported = false
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @Environment(\.answerRowReveal) private var reveal

    private var lead: AnswerBlockKey? {
        if case .answer = scope { content.lead } else { nil }
    }

    private var keyFacts: AnswerKeyFacts? {
        if case .answer = scope { content.keyFacts } else { nil }
    }

    private var keys: [AnswerBlockKey] {
        switch scope {
        case .column:
            return content.evidence.filter { $0 != .sources }
        case .page:
            // The item's own documents first: they carry the answer here.
            return content.evidence.filter { $0 == .attachments } + content.evidence.filter { $0 != .attachments }
        case .answer(let withSources, let withEvidence):
            let rest = content.insights.filter { $0 != content.lead }
            guard withEvidence else { return rest }
            // The decisions first: The footnotes in the text point to them.
            let sources = withSources ? content.evidence.filter { $0 == .sources } : []
            return sources + rest + content.evidence.filter { $0 != .sources }
        }
    }

    /// Loaded and empty: no row. If it is open, it says so.
    private var rows: [AnswerBlockKey] {
        keys.filter { $0 != .parties || !parties.isEmpty || open.contains(.parties) }
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            if let keyFacts {
                AnswerKeyFactsCard(facts: keyFacts, numberByID: content.index.numberByID, model: model)
                    .ratsStaggered(0, enabled: isLive)
            }
            if let lead, lead != .parties || !parties.isEmpty {
                VStack(alignment: .leading, spacing: 12) {
                    MonoKicker(heading(lead), trailing: headingTrailing(lead))
                    block(lead, isLead: true)
                }
                .ratsCard()
                .ratsStaggered(keyFacts == nil ? 0 : 1, enabled: isLive)
            }
            if !rows.isEmpty {
                list.ratsStaggered((keyFacts == nil ? 0 : 1) + (lead == nil ? 0 : 1), enabled: isLive)
            }
        }
        .task(id: partyRequest) {
            if let partyRequest { await parties.load(partyRequest, model: model) }
        }
#if DEBUG
        .task { await openRowsForVisualCheck() }
#endif
    }

    private var list: some View {
        VStack(alignment: .leading, spacing: 0) {
            ForEach(rows, id: \.self) { key in
                VStack(alignment: .leading, spacing: 0) {
                    if key != rows.first {
                        // The line starts at the label, like a native list.
                        Rectangle().fill(RatsColor.separator).frame(height: 1).padding(.leading, 44)
                    }
                    AnswerBlockRow(
                        key: key, hints: hints(key), isLoading: key == .parties && parties.isRunning,
                        isOpen: open.contains(key)
                    ) { toggle(key) }
                    if open.contains(key) {
                        block(key, isLead: false)
                            .padding(.horizontal, 14)
                            .padding(.top, 4)
                            .padding(.bottom, 16)
                            .frame(maxWidth: .infinity, alignment: .leading)
                            .transition(.opacity)
                    }
                }
                .background(alignment: .top) {
                    // What an opened row should at least show. The scroll view
                    // goes to this and not to the whole row: with one taller
                    // than the screen it lands somewhere in its middle.
                    Color.clear.frame(maxHeight: 340).id(rowID(key))
                }
            }
        }
        .background(RatsColor.card)
        .clipShape(RoundedRectangle(cornerRadius: RatsRadius.card, style: .continuous))
        .overlay(
            RoundedRectangle(cornerRadius: RatsRadius.card, style: .continuous)
                .stroke(RatsColor.border, lineWidth: 1)
        )
        .shadow(color: .black.opacity(0.04), radius: 2, y: 1)
        .accessibilityElement(children: .contain)
        .accessibilityLabel("Mehr zu dieser Antwort")
        .onAppear {
            // Only the sources: no list in the sense of the measurement
            // `antwort-aufgeraeumt` — on the web they stand outside of it.
            guard counts, !hasReported, rows.contains(where: { $0 != .sources }) else { return }
            hasReported = true
            Task { await model.reportUiEvent("answer_more_shown") }
        }
    }

    @Namespace private var rowSpace
    private func rowID(_ key: AnswerBlockKey) -> AnswerRowID { AnswerRowID(space: rowSpace, key: key) }

    private func toggle(_ key: AnswerBlockKey) {
        let opens = !open.contains(key)
        withAnimation(reduceMotion ? nil : RatsMotion.flow) {
            if opens { open.insert(key) } else { open.remove(key) }
        }
        guard opens else { return }
        if counts, key.countsAsOpened {
            Task { await model.reportUiEvent("answer_more_\(key.rawValue)") }
        }
        let id = rowID(key)
        Task {
            // Once the row has unfolded; before that the scroll view measures
            // the old height.
            try? await Task.sleep(for: .milliseconds(220))
            reveal?.scroll?(id)
        }
    }

#if DEBUG
    /// `RATSLOTSE_DEBUG_ANSWER_ROWS=timeline,speeches` taps these rows one after
    /// another — `simctl` has no finger.
    private func openRowsForVisualCheck() async {
        guard let raw = ratsDebugValue("RATSLOTSE_DEBUG_ANSWER_ROWS") else { return }
        for key in raw.split(separator: ",").compactMap({ AnswerBlockKey(rawValue: String($0)) }) where keys.contains(key) {
            try? await Task.sleep(for: .seconds(2))
            toggle(key)
        }
    }
#endif

    // MARK: Headings and hints

    private func heading(_ key: AnswerBlockKey) -> String {
        switch key {
        case .parties: "Das sagen die Parteien"
        case .chart: "Zahlen aus der Stadt"
        case .money: "Aus den zitierten Beschlüssen"
        case .map: "Orte aus zitierten Quellen"
        default: key.label
        }
    }

    private func headingTrailing(_ key: AnswerBlockKey) -> String? {
        switch key {
        case .timeline: hints(key).last
        case .parties: parties.isRunning ? nil : hints(key).first
        case .outlook: hints(key).first
        default: nil
        }
    }

    /// How much there is, longest version first — the row takes what fits.
    private func hints(_ key: AnswerBlockKey) -> [String] {
        func counted(_ n: Int, _ one: String, _ many: String) -> String { "\(n) \(n == 1 ? one : many)" }
        switch key {
        case .brief: return content.briefs.first?["name"]?.string.map { [$0] } ?? []
        case .agenda: return []
        case .timeline:
            guard let timeline = content.timeline else { return [] }
            let stations = counted(timeline.count, "Station", "Stationen")
            return timeline.span.isEmpty ? [stations] : ["\(stations) · \(timeline.span)", stations]
        case .parties: return [counted(parties.parties.count, "Position", "Positionen")]
        case .chart: return content.chart.map { [$0.title] } ?? []
        case .money: return []
        case .outlook: return [counted(content.planning.count, "Beratung", "Beratungen")]
        case .map: return [counted(content.pins.count, "Ort", "Orte")]
        case .sources:
            let cited = content.index.citedSources.count
            let found = cited + content.index.uncitedSources.count
            return cited == 0 ? ["\(found) gefunden"]
                : ["\(cited) zitiert · \(found) gefunden", "\(cited) zitiert"]
        case .speeches: return ["\(content.speeches.count)"]
        case .attachments: return ["\(content.attachments.count)"]
        case .press: return ["\(content.press.count) · extern", "\(content.press.count)"]
        }
    }

    // MARK: Contents

    @ViewBuilder
    private func block(_ key: AnswerBlockKey, isLead: Bool) -> some View {
        switch key {
        case .brief: AnswerBriefBlock(rows: content.briefs, model: model)
        case .agenda: AnswerAgendaBlock(sessions: content.sessions, model: model)
        case .timeline:
            if let timeline = content.timeline {
                AnswerTimeline(
                    data: timeline, numberByID: content.index.numberByID, model: model,
                    visible: isLead ? AnswerBlockContent.openStations : 8
                )
            } else {
                AnswerTimeline(
                    data: AnswerTimelineData(decisions: content.history),
                    numberByID: content.index.numberByID, model: model,
                    visible: isLead ? AnswerBlockContent.openStations : 8
                )
            }
        case .parties: PartyOpinionsBlock(loader: parties)
        case .chart: if let chart = content.chart { EvidenceInteractiveChart(chart: chart) }
        case .money: AnswerMoneyBlock(rows: content.money, model: model)
        case .outlook: AnswerPlanningBlock(rows: content.planning)
        case .map: QuestionEvidenceMap(pins: content.pins)
        case .sources: QuestionSourcesList(index: content.index, model: model)
        case .speeches: AnswerSpeechesBlock(rows: content.speeches)
        case .attachments: AnswerAttachmentsBlock(rows: content.attachments)
        case .press: AnswerPressBlock(rows: content.press)
        }
    }
}

/// The identity of a row in the scroll view. The namespace keeps the rows of
/// two answers in one conversation apart.
struct AnswerRowID: Hashable {
    let space: Namespace.ID
    let key: AnswerBlockKey
}

/// Brings a row that was just opened into view — only as far as needed. The
/// conversation owns the scroll view and fills `scroll`. A class, not a
/// closure in the environment: that would count as changed with every word of
/// a streamed answer and redraw all lists above it.
@MainActor
final class AnswerRowReveal {
    var scroll: ((AnswerRowID) -> Void)?
    nonisolated init() {}
}

extension EnvironmentValues {
    @Entry var answerRowReveal: AnswerRowReveal?
}

/// One line of the list: icon, name, how much there is, chevron. The whole
/// line is the target.
private struct AnswerBlockRow: View {
    let key: AnswerBlockKey
    let hints: [String]
    let isLoading: Bool
    let isOpen: Bool
    let action: () -> Void
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    var body: some View {
        Button(action: action) {
            HStack(spacing: 12) {
                RatsIcon(key.glyph, size: 17)
                    .foregroundStyle(isOpen ? RatsColor.primary : RatsColor.secondary)
                    .frame(width: 18)
                Text(key.label)
                    .font(RatsFont.body(15, weight: .medium))
                    .foregroundStyle(RatsColor.text)
                    .layoutPriority(1)
                Spacer(minLength: 4)
                if isLoading {
                    ProgressView().controlSize(.small).accessibilityHidden(true)
                } else if !hints.isEmpty {
                    ViewThatFits(in: .horizontal) {
                        ForEach(hints.dropLast(), id: \.self) { Text($0).lineLimit(1).fixedSize() }
                        Text(hints.last ?? "").lineLimit(1)
                    }
                    .font(RatsFont.body(13))
                    .monospacedDigit()
                    .foregroundStyle(RatsColor.muted)
                }
                RatsIcon(.chevronDown, size: 14)
                    .foregroundStyle(RatsColor.muted)
                    .rotationEffect(.degrees(isOpen ? 180 : 0))
                    .animation(reduceMotion ? nil : RatsMotion.flow, value: isOpen)
            }
            .padding(.horizontal, 14)
            .frame(minHeight: 48)
            .contentShape(Rectangle())
        }
        .buttonStyle(AnswerRowButtonStyle())
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(isLoading ? "\(key.label), wird geladen" : ([key.label] + hints.prefix(1)).joined(separator: ", "))
        .accessibilityValue(isOpen ? "aufgeklappt" : "zugeklappt")
        .accessibilityAddTraits(.isButton)
        .accessibilityAction(.default, action)
    }
}

/// A line inside a card tints instead of shrinking — a scaled row would tear
/// loose from its separators.
private struct AnswerRowButtonStyle: ButtonStyle {
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .background(RatsColor.primary.opacity(configuration.isPressed ? 0.07 : 0))
            .animation(RatsMotion.tap, value: configuration.isPressed)
    }
}

// MARK: - Timeline

/// The course of a matter, built by the backend (`council/akte_suche.py`,
/// `zeitleiste_anzeige`): stations, groups, gaps and pauses arrive in finished
/// words; the app only draws them.
struct AnswerTimelineData {
    enum Kind: String {
        case decision, group, press, announced
    }

    struct Member: Identifiable {
        let id: Int
        let date: String
        let committee: String?
        let decisionID: Int?
    }

    struct Station: Identifiable {
        let id: Int
        let date: String
        var dateEnd: String?
        var kind: Kind
        var outcome: String?
        let title: String
        var committee: String?
        var detail: String?
        var decisionID: Int?
        var url: URL?
        var members: [Member] = []
        var gapLabel: String?
        /// Half a year or more without a new station — a statement of its own.
        var pause = false
    }

    let span: String
    let count: Int
    let stations: [Station]

    /// „Aktueller Stand“ is the latest station with a result or a report — an
    /// announced date is not one yet.
    var current: Int? { stations.lastIndex { $0.kind != .announced } }

    init?(_ value: JSONValue?) {
        guard let root = value?.object else { return nil }
        let rows = (root["stations"]?.array ?? []).compactMap(\.object)
        stations = rows.enumerated().compactMap { offset, row in
            guard let date = row["date"]?.string, let title = row["title"]?.string else { return nil }
            return Station(
                id: offset,
                date: date,
                dateEnd: row["date_end"]?.string,
                kind: Kind(rawValue: row["kind"]?.string ?? "") ?? .decision,
                outcome: row["outcome"]?.string,
                title: title,
                committee: row["committee"]?.string,
                detail: row["detail"]?.string,
                decisionID: row["decision_id"]?.int,
                url: ExterneLinks.beleg(row["url"]?.string),
                members: (row["members"]?.array ?? []).compactMap(\.object).enumerated().map { number, member in
                    Member(
                        id: number, date: member["date"]?.string ?? "",
                        committee: member["committee"]?.string, decisionID: member["decision_id"]?.int
                    )
                },
                gapLabel: row["gap_label"]?.string,
                pause: row["pause"]?.bool ?? false
            )
        }
        guard stations.count >= 2 else { return nil }
        span = root["span"]?.string ?? ""
        count = root["count"]?.int ?? stations.count
    }

    /// The cited decisions in their order, for an answer without a matter.
    init(decisions: [DecisionSummary]) {
        stations = decisions.enumerated().map { offset, decision in
            Station(
                id: offset, date: decision.sessionDate ?? "", kind: .decision, outcome: decision.outcome,
                title: decision.title, committee: decision.committee, decisionID: decision.id
            )
        }
        span = ""
        count = stations.count
    }
}

struct AnswerTimeline: View {
    let data: AnswerTimelineData
    let numberByID: [Int: Int]
    let model: AppModel
    /// So many stations are there at once, the earlier ones behind a button.
    let visible: Int
    @State private var showsAll = false
    @State private var openGroups: Set<Int> = []

    private var hidden: Int { showsAll ? 0 : max(0, data.stations.count - visible) }

    var body: some View {
        let shown = Array(data.stations.dropFirst(hidden))
        let current = data.current
        VStack(alignment: .leading, spacing: 0) {
            if hidden > 0 {
                Button {
                    withAnimation(RatsMotion.flow) { showsAll = true }
                } label: {
                    HStack(spacing: 6) {
                        RatsIcon(.chevronDown, size: 12).rotationEffect(.degrees(180))
                        Text(hidden == 1 ? "1 frühere Station" : "\(hidden) frühere Stationen")
                    }
                    .font(RatsFont.notice(weight: .semibold))
                    .foregroundStyle(RatsColor.primary)
                    .frame(minHeight: 44)
                    .contentShape(Rectangle())
                }
                .buttonStyle(RatsPlainButtonStyle())
                .padding(.leading, 22)
                .padding(.vertical, -6)
            }
            ForEach(Array(shown.enumerated()), id: \.element.id) { offset, station in
                let next = offset + 1 < shown.count ? shown[offset + 1] : nil
                ReportRailRow(
                    index: offset, isLast: next == nil,
                    dot: station.id == current ? .latest : station.kind == .announced ? .planned : .hollow,
                    dashed: next?.pause == true || next?.kind == .announced,
                    bottomGap: next?.gapLabel == nil ? 16 : 10
                ) {
                    EmptyView()
                } content: {
                    VStack(alignment: .leading, spacing: 10) {
                        ReportHighlightBox(active: station.id == current) {
                            card(station, isCurrent: station.id == current)
                        }
                        if let next, let gap = next.gapLabel {
                            Text(next.pause ? "\(gap) ohne neue Station" : gap)
                                .font(RatsFont.body(12))
                                .italic(next.pause)
                                .foregroundStyle(RatsColor.muted)
                        }
                    }
                }
            }
        }
    }

    @ViewBuilder
    private func card(_ station: AnswerTimelineData.Station, isCurrent: Bool) -> some View {
        if station.kind == .group {
            VStack(alignment: .leading, spacing: 4) {
                Button {
                    withAnimation(RatsMotion.flow) { openGroups.formSymmetricDifference([station.id]) }
                } label: { text(station, isCurrent: isCurrent) }
                    .buttonStyle(RatsPlainButtonStyle())
                    .accessibilityValue(openGroups.contains(station.id) ? "aufgeklappt" : "zugeklappt")
                if openGroups.contains(station.id) {
                    ForEach(station.members) { member in
                        if let id = member.decisionID {
                            Button { model.navigation.append(.decision(id: id)) } label: { line(member) }
                                .buttonStyle(RatsPlainButtonStyle())
                        } else { line(member) }
                    }
                }
            }
        } else if let id = station.decisionID {
            Button { model.navigation.append(.decision(id: id)) } label: { text(station, isCurrent: isCurrent) }
                .buttonStyle(RatsPlainButtonStyle())
        } else if let url = station.url {
            Link(destination: url) { text(station, isCurrent: isCurrent) }
                .buttonStyle(RatsPlainButtonStyle())
        } else {
            text(station, isCurrent: isCurrent)
        }
    }

    private func text(_ station: AnswerTimelineData.Station, isCurrent: Bool) -> some View {
        VStack(alignment: .leading, spacing: 3) {
            if isCurrent || station.kind == .announced {
                ReportKicker(text: isCurrent ? "Aktueller Stand" : "Angekündigt", color: RatsColor.primary)
            }
            Text(meta(station))
                .font(RatsFont.mono(12))
                .foregroundStyle(RatsColor.muted)
            Text(title(station))
                .font(RatsFont.body(15, weight: .semibold))
                .foregroundStyle(RatsColor.text)
                // Titles of motions run over six lines. Where a tap leads to
                // the decision, three are enough.
                .lineLimit(station.decisionID == nil ? nil : 3)
            if station.outcome != nil || station.detail != nil {
                HStack(alignment: .firstTextBaseline, spacing: 8) {
                    if station.kind == .decision, let outcome = station.outcome { OutcomeBadge(outcome) }
                    if let detail = station.detail, !detail.isEmpty {
                        Text(detail).font(RatsFont.body(13)).foregroundStyle(RatsColor.secondary)
                    }
                }
                .padding(.top, 2)
            }
        }
        .fixedSize(horizontal: false, vertical: true)
        .multilineTextAlignment(.leading)
        .frame(maxWidth: .infinity, alignment: .leading)
        .contentShape(Rectangle())
    }

    private func meta(_ station: AnswerTimelineData.Station) -> String {
        let start = RatsDate.short(station.date) ?? station.date
        let end = station.dateEnd.flatMap { $0 == station.date ? nil : RatsDate.short($0) }
        let committee = station.kind == .group ? nil : station.committee
        return [[start, end].compactMap { $0 }.joined(separator: " – "), committee]
            .compactMap { $0 }
            .filter { !$0.isEmpty }
            .joined(separator: " · ")
    }

    /// The number of the footnote sits at the title, as in the text above.
    private func title(_ station: AnswerTimelineData.Station) -> AttributedString {
        var title = AttributedString(station.title)
        if let id = station.decisionID, let number = numberByID[id] {
            var label = AttributedString(" " + questionCitationLabel(number))
            label.foregroundColor = RatsColor.primary
            title.append(label)
        }
        return title
    }

    private func line(_ member: AnswerTimelineData.Member) -> some View {
        HStack(alignment: .firstTextBaseline, spacing: 8) {
            Text(RatsDate.short(member.date) ?? member.date)
                .font(RatsFont.mono(12)).foregroundStyle(RatsColor.muted)
            Text(member.committee ?? "").font(RatsFont.body(13)).foregroundStyle(RatsColor.secondary)
            Spacer(minLength: 0)
        }
        .frame(minHeight: 34)
        .contentShape(Rectangle())
    }
}

// MARK: - Brief, agenda, amounts, next stations

private struct AnswerBriefBlock: View {
    let rows: [[String: JSONValue]]
    let model: AppModel

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            ForEach(Array(rows.enumerated()), id: \.offset) { offset, item in
                if offset > 0 { Divider().overlay(RatsColor.separator) }
                VStack(alignment: .leading, spacing: 4) {
                    Text(item["name"]?.string ?? "Steckbrief")
                        .font(RatsFont.sourceTitle()).foregroundStyle(RatsColor.text)
                    if let text = item["beschreibung"]?.string, !text.isEmpty {
                        Text(text).font(RatsFont.notice()).foregroundStyle(RatsColor.bodyText).lineSpacing(2)
                    }
                    if let slug = item["slug"]?.string {
                        Button { model.navigation.append(.topic(slug: slug)) } label: {
                            HStack(spacing: 5) {
                                Text("Zum Thema")
                                RatsIcon(.chevronRight, size: 12)
                            }
                            .font(RatsFont.notice(weight: .semibold))
                            .foregroundStyle(RatsColor.primary)
                            .frame(minHeight: 44)
                            .contentShape(Rectangle())
                        }
                        .buttonStyle(RatsPlainButtonStyle())
                        .padding(.vertical, -6)
                    }
                }
            }
        }
    }
}

private struct AnswerAgendaBlock: View {
    let sessions: [[String: JSONValue]]
    let model: AppModel

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            ForEach(Array(sessions.enumerated()), id: \.offset) { offset, item in
                if offset > 0 { Divider().overlay(RatsColor.separator) }
                session(item)
            }
        }
    }

    private func session(_ item: [String: JSONValue]) -> some View {
        let agenda = (item["agenda"]?.array ?? []).compactMap(\.object)
        let total = max(item["n_agenda"]?.int ?? agenda.count, agenda.count)
        let date = [RatsDate.short(item["session_date"]?.string), item["session_time"]?.string.map { "\($0) Uhr" }]
            .compactMap { $0 }.joined(separator: " · ")
        return VStack(alignment: .leading, spacing: 9) {
            VStack(alignment: .leading, spacing: 2) {
                Text(item["committee"]?.string ?? "Sitzung")
                    .font(RatsFont.sourceTitle()).foregroundStyle(RatsColor.text)
                Text(date).font(RatsFont.metadata()).foregroundStyle(RatsColor.muted)
            }
            ForEach(Array(agenda.enumerated()), id: \.offset) { _, row in
                HStack(alignment: .firstTextBaseline, spacing: 10) {
                    Text(row["item_number"]?.string ?? "·")
                        .font(RatsFont.mono(12)).foregroundStyle(RatsColor.muted)
                        .frame(minWidth: 38, alignment: .leading)
                    Text(row["title"]?.string ?? "Tagesordnungspunkt")
                        .font(RatsFont.notice()).foregroundStyle(RatsColor.bodyText)
                        .lineLimit(2)
                }
            }
            if let id = item["ksinr"]?.int {
                Button { model.navigation.append(.sessions(ksinr: id, tops: [])) } label: {
                    HStack(spacing: 5) {
                        Text(total > agenda.count ? "Alle \(total) Punkte" : "Zur Sitzung")
                        RatsIcon(.chevronRight, size: 12)
                    }
                    .font(RatsFont.notice(weight: .semibold))
                    .foregroundStyle(RatsColor.primary)
                    .frame(minHeight: 44)
                    .contentShape(Rectangle())
                }
                .buttonStyle(RatsPlainButtonStyle())
                .padding(.vertical, -8)
            }
        }
    }
}

private struct AnswerMoneyBlock: View {
    let rows: [DecisionSummary]
    let model: AppModel

    var body: some View {
        if let largest = rows.max(by: { ($0.amountEUR ?? 0) < ($1.amountEUR ?? 0) }) {
            let maxValue = max(largest.amountEUR ?? 1, 1)
            VStack(alignment: .leading, spacing: 12) {
                Button { model.navigation.append(.decision(id: largest.id)) } label: {
                    VStack(alignment: .leading, spacing: 3) {
                        Text(euro(largest.amountEUR ?? 0)).font(RatsFont.title(27)).foregroundStyle(RatsColor.text)
                        Text(largest.title).font(RatsFont.notice()).foregroundStyle(RatsColor.secondary).lineLimit(2)
                    }
                    .multilineTextAlignment(.leading)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .contentShape(Rectangle())
                }
                .buttonStyle(RatsPlainButtonStyle())
                if rows.count > 1 {
                    ForEach(rows.sorted { ($0.sessionDate ?? "") < ($1.sessionDate ?? "") }.suffix(5)) { source in
                        Button { model.navigation.append(.decision(id: source.id)) } label: {
                            HStack(spacing: 9) {
                                Text(RatsDate.short(source.sessionDate) ?? "–")
                                    .font(RatsFont.mono(11)).foregroundStyle(RatsColor.secondary)
                                    .frame(width: 92, alignment: .leading)
                                GeometryReader { proxy in
                                    Capsule().fill(RatsColor.primary.opacity(0.10)).overlay(alignment: .leading) {
                                        Capsule().fill(RatsColor.primary)
                                            .frame(width: max(8, proxy.size.width * CGFloat((source.amountEUR ?? 0) / maxValue)))
                                    }
                                }
                                .frame(height: 7)
                                Text(euro(source.amountEUR ?? 0))
                                    .font(RatsFont.body(12, weight: .semibold))
                                    .foregroundStyle(RatsColor.text)
                                    .frame(minWidth: 78, alignment: .trailing)
                            }
                            .contentShape(Rectangle())
                        }
                        .buttonStyle(RatsPlainButtonStyle())
                    }
                }
            }
        }
    }

    private func euro(_ value: Double) -> String {
        let german = Locale(identifier: "de_DE")
        if value >= 1_000_000 {
            return "\((value / 1_000_000).formatted(.number.precision(.fractionLength(1)).locale(german))) Mio. €"
        }
        if value >= 1_000 { return "\(Int(value / 1_000).formatted(.number.locale(german))) Tsd. €" }
        return "\(Int(value).formatted(.number.locale(german))) €"
    }
}

private struct AnswerPlanningBlock: View {
    let rows: [[String: JSONValue]]

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            ForEach(Array(rows.enumerated()), id: \.offset) { _, item in
                EvidenceTextRow(
                    title: item["template_title"]?.string ?? item["template_number"]?.string ?? "Vorlage",
                    detail: item["committee"]?.string,
                    meta: RatsDate.short(item["date"]?.string),
                    symbol: .gitBranch
                )
            }
        }
    }
}

// MARK: - Evidence

private struct AnswerSpeechesBlock: View {
    let rows: [[String: JSONValue]]

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            ForEach(Array(rows.enumerated()), id: \.offset) { _, item in
                let row = EvidenceTextRow(
                    title: item["speaker"]?.string ?? "Ohne Namen",
                    party: item["party"]?.string,
                    detail: item["excerpt"]?.string,
                    meta: [item["art"]?.string?.capitalized, RatsDate.short(item["date"]?.string)]
                        .compactMap { $0 }.joined(separator: " · "),
                    symbol: .messageSquareQuote
                )
                if let url = minutes(item) {
                    Link(destination: url) { row }.buttonStyle(RatsPlainButtonStyle())
                } else { row }
            }
            Text("Ratsprotokolle fassen Beiträge sinngemäß zusammen; sie sind keine Wortprotokolle.")
                .font(RatsFont.body(12)).foregroundStyle(RatsColor.muted)
        }
    }

    private func minutes(_ item: [String: JSONValue]) -> URL? {
        guard let raw = item["minutes_url"]?.string else { return nil }
        return ExterneLinks.beleg(item["minutes_page"]?.int.map { "\(raw)#page=\($0)" } ?? raw)
    }
}

private struct AnswerAttachmentsBlock: View {
    let rows: [[String: JSONValue]]

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            ForEach(Array(rows.enumerated()), id: \.offset) { index, item in
                let row = EvidenceTextRow(
                    title: "[A\(item["nr"]?.int ?? index + 1)] \(item["label"]?.string ?? "Anlage")",
                    detail: item["excerpt"]?.string,
                    meta: item["template_number"]?.string,
                    symbol: .fileText
                )
                if let url = ExterneLinks.beleg(item["url"]?.string) {
                    Link(destination: url) { row }.buttonStyle(RatsPlainButtonStyle())
                } else { row }
            }
        }
    }
}

private struct AnswerPressBlock: View {
    let rows: [[String: JSONValue]]

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            ForEach(Array(rows.enumerated()), id: \.offset) { _, item in
                let row = EvidenceTextRow(
                    title: item["title"]?.string ?? "Mitteilung der Stadt",
                    // Der Anriss aus dem Volltext — ohne ihn war die Karte eine
                    // reine Weiterleitung auf die Stadt-Seite (Tims Befund
                    // 01.09.2026).
                    detail: item["auszug"]?.string,
                    meta: RatsDate.short(item["date"]?.string),
                    symbol: .newspaper
                )
                if let url = ExterneLinks.beleg(item["url"]?.string) {
                    Link(destination: url) { row }.buttonStyle(RatsPlainButtonStyle())
                } else { row }
            }
        }
    }
}

// MARK: - What the parties say

/// Everything the party block needs from the answer — and its identity: a
/// changed request loads again.
struct PartyOpinionsRequest: Codable, Sendable, Hashable {
    let question: String
    let decisionIDs: [Int]
    /// Mit der Kennung der Antwort wandert der Block in deren Server-Kopie
    /// und damit in einen geteilten Link.
    let answerID: String?

    enum CodingKeys: String, CodingKey {
        case question
        case decisionIDs = "decision_ids"
        case answerID = "answer_id"
    }

    init(question: String, answerID: String?, index: QuestionCitationIndex, sources: [DecisionSummary]) {
        self.question = String(question.prefix(300))
        let cited = index.citedSources.map(\.id)
        decisionIDs = cited.isEmpty ? Array(sources.prefix(20).map(\.id)) : cited
        self.answerID = answerID
    }
}

/// Loads the positions of the parties right after the answer. It lives with
/// the answer, not with the row: The row says how many there are before it is
/// opened, and closing it does not start the model call again.
@MainActor @Observable
final class PartyOpinionsLoader {
    private(set) var parties: [PartyOpinion]
    private(set) var withoutSpeeches: [String] = []
    private(set) var trail: [SearchTrailEntry] = []
    private(set) var isRunning: Bool
    private var isLoading = false

    /// With positions at hand nothing is loaded. A shared answer never loads:
    /// It shows what was stored with it.
    init(known: [PartyOpinion] = [], loads: Bool = true) {
        parties = known.count >= 2 ? known : []
        isRunning = loads && known.count < 2
    }

    /// One position alone is no comparison.
    var isEmpty: Bool { !isRunning && parties.count < 2 }

    func load(_ request: PartyOpinionsRequest, model: AppModel) async {
        guard isRunning, !isLoading else { return }
        isLoading = true
        parties = []
        trail = []
        defer { isLoading = false }
        do {
            let stream = try await model.api.makeStreamingRequest(
                "/api/council/party-meinungen/stream", body: request
            )
            for try await event in model.sse.events(for: stream) {
                guard !Task.isCancelled else { return }
                switch event.type {
                case "step":
                    trail = SearchTrail.advanced(trail, by: event)
                case "party":
                    if let party = try? event.fields["party"]?.decoded(PartyOpinion.self),
                       !parties.contains(where: { $0.party == party.party }) {
                        animated(RatsMotion.stage) { self.parties.append(party) }
                    }
                case "done":
                    let decoded = event.fields["parties"]?.array?.compactMap { try? $0.decoded(PartyOpinion.self) }
                    let without = event.fields["without_speeches"]?.array?.compactMap(\.string) ?? []
                    animated(RatsMotion.flow) { self.finish(decoded ?? self.parties, without: without) }
                    return
                default:
                    break
                }
            }
            // The stream ended without a last word: what came counts.
            if !Task.isCancelled { finish(parties) }
        } catch is CancellationError {
            return
        } catch let error as APIError where error.statusCode == 404 || error.statusCode == 405 {
            // Älterer Server ohne Stream-Endpunkt: Rückfall auf JSON.
            let response: PartyOpinionsResponse? = try? await model.api.send("/api/council/party-meinungen", body: request)
            if !Task.isCancelled { finish(response?.parties ?? [], without: response?.withoutContributions ?? []) }
        } catch {
            if !Task.isCancelled { finish(parties) }
        }
    }

    private func finish(_ found: [PartyOpinion], without: [String] = []) {
        parties = found.sorted { ($0.contributions ?? 0) > ($1.contributions ?? 0) }
        withoutSpeeches = without
        isRunning = false
    }

    private func animated(_ animation: Animation, _ change: @escaping () -> Void) {
        withAnimation(UIAccessibility.isReduceMotionEnabled ? nil : animation, change)
    }
}

private struct PartyOpinionsBlock: View {
    let loader: PartyOpinionsLoader

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            if loader.isEmpty {
                Text("Dazu habe ich nichts gefunden.")
                    .font(RatsFont.notice()).foregroundStyle(RatsColor.secondary)
            } else {
                ForEach(loader.parties) { opinion in
                    PartyOpinionDetails(opinion: opinion)
                    if opinion.id != loader.parties.last?.id { Divider().overlay(RatsColor.separator) }
                }
            }
            if loader.isRunning {
                if !loader.parties.isEmpty { Divider().overlay(RatsColor.separator) }
                if loader.trail.isEmpty {
                    RatsInlineLoadingState(
                        message: "Wortbeiträge nach Fraktionen durchsuchen …", animation: .thinking
                    )
                } else {
                    SearchTrailList(entries: loader.trail, isRunning: true)
                }
            } else {
                if !loader.trail.isEmpty {
                    Divider().overlay(RatsColor.separator)
                    SearchTrailDisclosure(entries: loader.trail, isRunning: false, inCard: true)
                }
                if !loader.withoutSpeeches.isEmpty {
                    Text("Ohne zuordenbaren Beitrag: \(loader.withoutSpeeches.joined(separator: ", "))")
                        .font(RatsFont.body(12)).foregroundStyle(RatsColor.muted)
                }
            }
        }
    }
}
