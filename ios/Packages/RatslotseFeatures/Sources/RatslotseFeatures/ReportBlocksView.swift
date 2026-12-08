import RatslotseAPI
import RatslotseDesign
import SwiftUI

/// The deep-research report drawn as blocks (Recherche Plus, `council/report_plan.py`).
///
/// The model chose the form — verdict, key figures, timeline, agenda,
/// positions, table, Verfahrensstand, vote — and this file draws each block in
/// the patterns of DESIGNSPRACHE § 5, the native twin of
/// `web/frontend/components/bericht-bausteine.tsx`. Every text runs through
/// `CitedAnswerText`, so citations, attachment letters and person badges behave
/// as in the Markdown version; the citation numbers come from that version.
///
/// Motion (§ 7), each with a reason, and only once a block is in view — below
/// the fold it would play for nobody: the blocks arrive in reading order;
/// timeline and Verfahrensstand open chronologically with the rail growing to
/// the next station; key figures count up; the current step of a procedure
/// breathes. Reduced motion shows the end state at once.
struct ReportBlocksView: View {
    let blocks: [ReportBlock]
    let context: ReportContext
    /// Everything in its end state, nothing waits or moves — for a picture of
    /// the report (`ImageRenderer` draws one frame and runs no `onAppear`).
    var still = false

    var body: some View {
        VStack(alignment: .leading, spacing: 24) {
            ForEach(blocks) { block in
                ReportSection(block: block, trailing: trailingNote(block)) {
                    content(block)
                }
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .environment(\.reportStill, still)
    }

    @ViewBuilder
    private func content(_ block: ReportBlock) -> some View {
        let d = block.data
        switch block.kind {
        case .answer, .section:
            ReportProse(text: ReportText.plain(d["text"], keepingLines: d["text"]), context: context)
        case .verdict: ReportVerdictBlock(data: d, context: context)
        case .figures: ReportFiguresBlock(data: d, context: context)
        case .timeline: ReportTimelineBlock(data: d, context: context)
        case .agenda: ReportAgendaBlock(data: d, context: context)
        case .positions: ReportPositionsBlock(data: d, context: context)
        case .table: ReportTableBlock(table: ReportTable(data: d), context: context)
        case .nextSteps: ReportNextStepsBlock(data: d, context: context)
        case .procedure: ReportProcedureBlock(data: d, context: context)
        case .vote: ReportVoteBlock(data: d, context: context)
        case .gap:
            HStack(alignment: .top, spacing: 10) {
                RatsIcon(.circleDashed, size: 16).foregroundStyle(RatsColor.muted).padding(.top, 3)
                ReportProse(text: ReportText.plain(d["text"]), context: context,
                            font: RatsFont.notice().italic(), color: RatsColor.muted)
            }
            .padding(.horizontal, 14)
            .padding(.vertical, 10)
            .frame(maxWidth: .infinity, alignment: .leading)
            .overlay(
                RoundedRectangle(cornerRadius: 12, style: .continuous)
                    .stroke(RatsColor.border, style: StrokeStyle(lineWidth: 1, dash: [4, 3]))
            )
        }
    }

    /// What stands at the right end of a heading: an honest count or period (§ 5).
    private func trailingNote(_ block: ReportBlock) -> String {
        switch block.kind {
        case .timeline:
            let dates = ReportText.rows(block.data["stationen"]).map { ReportText.plain($0["datum"]) }
            guard let axis = ReportDates.axis(dates), let first = axis.first, let last = axis.last else { return "" }
            return first.year == last.year ? "\(first.year)" : "\(first.year)–\(last.year)"
        case .agenda:
            return "\(ReportText.rows(block.data["punkte"]).count) Punkte"
        default:
            return ""
        }
    }
}

/// What every text of the report needs to draw its citations: the numbers of
/// the WHOLE report (from its Markdown version), not of the single block.
struct ReportContext {
    let model: AppModel
    let sources: [DecisionSummary]
    let evidence: [String: JSONValue]
    let people: [QuestionPerson]
    let numbering: [Int: Int]
    let attachmentLetters: [Int: String]

    init(answer: String, model: AppModel, sources: [DecisionSummary],
         evidence: [String: JSONValue], people: [QuestionPerson]) {
        self.model = model
        self.sources = sources
        self.evidence = evidence
        self.people = people
        numbering = QuestionCitationIndex(text: answer, sources: sources).numberByID
        let attachmentNumbers = Set(
            (evidence["attachments"]?.array ?? []).enumerated().map { offset, value in
                value.object?["nr"]?.int ?? offset + 1
            }
        )
        attachmentLetters = questionAttachmentLetters(in: answer, attachmentNumbers: attachmentNumbers)
    }
}

private extension ReportText {
    /// Prose keeps its line breaks (paragraphs, lists); everything else is one line.
    static func plain(_ value: JSONValue?, keepingLines raw: JSONValue?) -> String {
        guard let text = raw?.string else { return plain(value) }
        return text.trimmingCharacters(in: .whitespacesAndNewlines)
    }
}

// MARK: - In view

private struct ReportInViewKey: EnvironmentKey {
    static let defaultValue = true
}

private struct ReportStillKey: EnvironmentKey {
    static let defaultValue = false
}

private extension EnvironmentValues {
    /// Is the block in view yet? Its motion starts only then.
    var reportInView: Bool {
        get { self[ReportInViewKey.self] }
        set { self[ReportInViewKey.self] = newValue }
    }

    /// A still picture of the report: end state, no motion.
    var reportStill: Bool {
        get { self[ReportStillKey.self] }
        set { self[ReportStillKey.self] = newValue }
    }
}

/// One block with its heading. Waiting below the fold it is invisible; in
/// view it arrives like a list row — staggered with its siblings at the
/// start, at once when it comes in on a scroll.
private struct ReportSection<Content: View>: View {
    let block: ReportBlock
    let trailing: String
    @ViewBuilder let content: Content
    @State private var seen = false
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @Environment(\.reportStill) private var still

    private var shown: Bool { seen || reduceMotion || still }

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            if !block.title.isEmpty { header }
            content.environment(\.reportInView, shown)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .opacity(shown ? 1 : 0)
        .offset(y: shown ? 0 : 8)
        .background {
            if !shown {
                // Measured against the scroll view around it. GeometryReader
                // with onAppear AND onChange: the first position counts as
                // much as every later one — a block that waited for a change
                // that never came would stay invisible.
                GeometryReader { proxy in
                    let inView = Self.inView(proxy)
                    Color.clear
                        .onAppear { if inView { reveal(initial: true) } }
                        .onChange(of: inView) { _, now in if now { reveal(initial: false) } }
                }
            }
        }
        .accessibilityElement(children: .contain)
    }

    private static func inView(_ proxy: GeometryProxy) -> Bool {
        guard let viewport = proxy.bounds(of: .scrollView(axis: .vertical)) else { return true }
        let frame = proxy.frame(in: .scrollView(axis: .vertical))
        return frame.minY < viewport.height * 0.94 && frame.maxY > 0
    }

    private func reveal(initial: Bool) {
        guard !seen else { return }
        let delay = initial ? Double(min(block.id, RatsMotion.staggerCap)) * RatsMotion.staggerStep : 0
        withAnimation(RatsMotion.stage.delay(delay)) { seen = true }
    }

    private var header: some View {
        HStack(alignment: .center, spacing: 10) {
            if let glyph = Self.glyph(block.kind) {
                RatsIcon(glyph, size: 16)
                    .foregroundStyle(RatsColor.primary)
                    .frame(width: 28, height: 28)
                    .background(RatsColor.primary.opacity(0.10))
                    .clipShape(RoundedRectangle(cornerRadius: 8, style: .continuous))
                    .accessibilityHidden(true)
            }
            Text(block.title)
                .font(RatsFont.title(18))
                .foregroundStyle(RatsColor.text)
                .fixedSize(horizontal: false, vertical: true)
                // The title first, the hairline takes what is left — otherwise
                // the two share the width and the title wraps after two words.
                .layoutPriority(1)
                .accessibilityAddTraits(.isHeader)
            Rectangle().fill(RatsColor.border).frame(height: 1).frame(minWidth: 12)
            if !trailing.isEmpty {
                Text(trailing).font(RatsFont.metadata()).foregroundStyle(RatsColor.muted).fixedSize()
            }
        }
    }

    /// A sign before each heading: the form of the report at a glance.
    private static func glyph(_ kind: ReportBlock.Kind) -> RatsGlyph? {
        switch kind {
        case .figures: .hash
        case .timeline: .history
        case .agenda: .listChecks
        case .positions: .users
        case .table: .table2
        case .nextSteps: .calendarClock
        case .procedure: .route
        case .vote: .vote
        default: nil
        }
    }
}

private extension View {
    /// Data blocks stand on a card of their own (§ 4) — prose stays on the page.
    func reportCard(padding: CGFloat = 14) -> some View {
        self
            .padding(padding)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(RatsColor.card)
            .overlay(RoundedRectangle(cornerRadius: 12, style: .continuous).stroke(RatsColor.border.opacity(0.85), lineWidth: 1))
            .clipShape(RoundedRectangle(cornerRadius: 12, style: .continuous))
            .shadow(color: .black.opacity(0.04), radius: 2, y: 1)
    }

    /// Staggered arrival of a row — only once its block is in view.
    func reportRow(_ index: Int) -> some View { modifier(ReportRowEntrance(index: index)) }

    /// A small part that pops in when its block arrives (§ 7: overshoot only for small parts).
    func reportPop(_ index: Int = 0) -> some View { modifier(ReportPop(index: index)) }
}

private struct ReportRowEntrance: ViewModifier {
    let index: Int
    @Environment(\.reportInView) private var inView
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    func body(content: Content) -> some View {
        let delay = Double(min(max(index, 0), RatsMotion.staggerCap)) * RatsMotion.staggerStep
        content
            .opacity(inView ? 1 : 0)
            .offset(y: inView ? 0 : 8)
            .animation(reduceMotion ? nil : RatsMotion.stage.delay(delay), value: inView)
    }
}

private struct ReportPop: ViewModifier {
    let index: Int
    @Environment(\.reportInView) private var inView
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    func body(content: Content) -> some View {
        content
            .scaleEffect(inView ? 1 : 0.4)
            .opacity(inView ? 1 : 0)
            .animation(reduceMotion ? nil : RatsMotion.backOut.delay(Double(min(index, 8)) * 0.055), value: inView)
    }
}

// MARK: - Shared parts

/// A text with citations — the same renderer as the answer, with the numbers of the whole report.
private struct ReportProse: View {
    let text: String
    let context: ReportContext
    var font: Font = RatsFont.reading()
    var color: Color = RatsColor.bodyText
    var lineSpacing: CGFloat = 6

    var body: some View {
        if !text.isEmpty {
            CitedAnswerText(
                text: text, model: context.model, sources: context.sources, evidence: context.evidence,
                people: context.people, numbering: context.numbering, attachmentLetters: context.attachmentLetters
            )
            .font(font)
            .foregroundStyle(color)
            .lineSpacing(lineSpacing)
            // Takes the height it needs: next to a rail or inside a card a
            // text would otherwise be cut to one line with an ellipsis.
            .fixedSize(horizontal: false, vertical: true)
        }
    }
}

private struct ReportKicker: View {
    let text: String
    var color: Color = RatsColor.muted

    var body: some View {
        Text(text.uppercased())
            .font(RatsFont.mono(10.5, weight: .semibold))
            .tracking(0.7)
            .foregroundStyle(color)
    }
}

private extension ReportTone {
    var ink: Color {
        switch self {
        case .positive: RatsColor.success
        case .negative: RatsColor.danger
        case .mixed: RatsColor.warning
        case .neutral: RatsColor.secondary
        }
    }

    var tint: Color {
        switch self {
        case .positive: RatsColor.successTint
        case .negative: RatsColor.dangerTint
        case .mixed: RatsColor.warningTint
        case .neutral: RatsColor.separator
        }
    }

    /// The sign of a stance; a verdict that is still open carries the hourglass.
    var glyph: RatsGlyph? {
        switch self {
        case .positive: .check
        case .negative: .x
        case .mixed: .contrast
        case .neutral: nil
        }
    }
}

private struct ReportChip: View {
    let text: String
    let tone: ReportTone
    var glyph: RatsGlyph?

    var body: some View {
        HStack(spacing: 4) {
            if let glyph { RatsIcon(glyph, size: 11) }
            Text(text)
        }
        .font(RatsFont.body(12, weight: .semibold))
        .foregroundStyle(tone.ink)
        .padding(.horizontal, 9)
        .padding(.vertical, 4)
        .background(tone.tint)
        .clipShape(Capsule())
    }
}

/// A row that opens a decision — the whole row is the target (44 pt), with a chevron.
private struct ReportDecisionLink<Label: View>: View {
    let decisionID: Int?
    let context: ReportContext
    @ViewBuilder let label: Label

    var body: some View {
        if let decisionID {
            Button {
                context.model.navigation.append(.decision(id: decisionID))
            } label: {
                HStack(alignment: .center, spacing: 8) {
                    label.frame(maxWidth: .infinity, alignment: .leading)
                    RatsIcon(.chevronRight, size: 13).foregroundStyle(RatsColor.muted)
                }
                .contentShape(Rectangle())
            }
            .buttonStyle(RatsPlainButtonStyle())
        } else {
            label.frame(maxWidth: .infinity, alignment: .leading)
        }
    }
}

// MARK: - Verdict

/// The verdict is the headline of the report: a disc with its sign, the word
/// in display type, the sentence below (side by side where there is room).
/// The tone lives in disc and word only — the card stays a card.
private struct ReportVerdictBlock: View {
    let data: [String: JSONValue]
    let context: ReportContext
    @Environment(\.horizontalSizeClass) private var sizeClass

    var body: some View {
        if let verdict = ReportTone.verdict(data["urteil"]) {
            Group {
                if sizeClass == .regular {
                    HStack(alignment: .center, spacing: 16) {
                        badge(verdict)
                        Rectangle().fill(RatsColor.border).frame(width: 1)
                        sentence
                    }
                } else {
                    VStack(alignment: .leading, spacing: 12) {
                        badge(verdict)
                        sentence
                    }
                }
            }
            .reportCard(padding: 16)
        } else {
            sentence
        }
    }

    private var sentence: some View {
        ReportProse(text: ReportText.plain(data["text"]), context: context)
    }

    private func badge(_ verdict: (label: String, tone: ReportTone)) -> some View {
        HStack(spacing: 12) {
            RatsIcon(verdict.tone.glyph ?? .hourglass, size: 20)
                .foregroundStyle(verdict.tone.ink)
                .frame(width: 40, height: 40)
                .background(verdict.tone.tint)
                .clipShape(Circle())
                .reportPop()
                .accessibilityHidden(true)
            Text(verdict.label)
                .font(RatsFont.title(24))
                .foregroundStyle(verdict.tone == .neutral ? RatsColor.text : verdict.tone.ink)
        }
        .fixedSize()
    }
}

// MARK: - Key figures

private struct ReportFiguresBlock: View {
    let data: [String: JSONValue]
    let context: ReportContext
    @Environment(\.horizontalSizeClass) private var sizeClass

    private var figures: [[String: JSONValue]] { ReportText.rows(data["zahlen"]) }

    var body: some View {
        let n = figures.count
        // „57.339.000 € netto“ does not fit half a phone: then one column there.
        let long = figures.contains { ReportText.plain($0["wert"]).count > 11 }
        let wide = sizeClass == .regular
        Group {
            if n == 1 || (long && !wide) {
                VStack(spacing: 8) { tiles(0..<n, size: n == 1 ? 30 : 24, inRow: false) }
            } else if n == 3 && wide {
                HStack(alignment: .top, spacing: 8) { tiles(0..<3, size: 22) }
                    .fixedSize(horizontal: false, vertical: true)
            } else if n == 3 {
                // One above, two below.
                VStack(spacing: 8) {
                    tiles(0..<1, size: 24, inRow: false)
                    HStack(alignment: .top, spacing: 8) { tiles(1..<3, size: 24) }
                        .fixedSize(horizontal: false, vertical: true)
                }
            } else {
                Grid(horizontalSpacing: 8, verticalSpacing: 8) {
                    ForEach(Array(stride(from: 0, to: n, by: 2)), id: \.self) { start in
                        GridRow { tiles(start..<min(start + 2, n), size: 24) }
                    }
                }
            }
        }
    }

    /// `inRow`: tiles side by side take the height of the tallest of them.
    @ViewBuilder
    private func tiles(_ range: Range<Int>, size: CGFloat, inRow: Bool = true) -> some View {
        ForEach(Array(range), id: \.self) { i in
            ReportFigureTile(figure: figures[i], size: size, fillsHeight: inRow, context: context)
                .reportRow(i)
        }
    }
}

private struct ReportFigureTile: View {
    let figure: [String: JSONValue]
    let size: CGFloat
    var fillsHeight = false
    let context: ReportContext
    @Environment(\.reportInView) private var inView
    @Environment(\.reportStill) private var still

    private static let datedStand = #"^(\d|Januar|Februar|März|April|Mai|Juni|Juli|August|September|Oktober|November|Dezember|Anfang|Mitte|Ende)"#

    var body: some View {
        let value = ReportText.plain(figure["wert"])
        let what = ReportText.plain(figure["was"])
        // „Stand August 2026“ — but a document as the stand („Vorlage 26/0839“) stays as it is.
        let stand = ReportText.plain(figure["stand"])
        let standText = stand.range(of: Self.datedStand, options: .regularExpression) != nil ? "Stand \(stand)" : stand
        let meta = ReportText.withSource(standText, figure["beleg"])
        VStack(alignment: .leading, spacing: 0) {
            Capsule().fill(RatsColor.primary).frame(width: 24, height: 3).padding(.bottom, 10)
            valueView(value)
            if !what.isEmpty {
                Text(what).font(RatsFont.body(14)).foregroundStyle(RatsColor.text)
                    .fixedSize(horizontal: false, vertical: true).padding(.top, 6)
            }
            if !meta.isEmpty {
                ReportProse(text: meta, context: context, font: RatsFont.metadata(), color: RatsColor.muted, lineSpacing: 2)
                    .padding(.top, 4)
            }
        }
        .frame(maxHeight: fillsHeight ? .infinity : nil, alignment: .top)
        .reportCard()
        .accessibilityElement(children: .combine)
    }

    /// The number large, what comes before („rund“) and its unit smaller beside it —
    /// and it counts up to its value in its own format all the way.
    @ViewBuilder
    private func valueView(_ value: String) -> some View {
        if let parts = ReportNumber.parts(value) {
            HStack(alignment: .firstTextBaseline, spacing: 6) {
                if !parts.prefix.isEmpty {
                    Text(parts.prefix).font(RatsFont.title(14, weight: .semibold)).foregroundStyle(RatsColor.muted)
                }
                Group {
                    if still {
                        Text(parts.formatted(parts.value)).monospacedDigit()
                    } else if inView {
                        RatsCountingNumber(parts.value) { parts.formatted($0) }
                    } else {
                        Text(parts.formatted(parts.value)).hidden()
                    }
                }
                .font(RatsFont.title(size))
                .foregroundStyle(RatsColor.text)
                if !parts.suffix.isEmpty {
                    Text(parts.suffix).font(RatsFont.title(16, weight: .semibold)).foregroundStyle(RatsColor.muted)
                        .fixedSize(horizontal: false, vertical: true)
                }
            }
            .accessibilityElement(children: .ignore)
            .accessibilityLabel(value)
        } else {
            Text(value).font(RatsFont.title(20)).foregroundStyle(RatsColor.text)
                .fixedSize(horizontal: false, vertical: true)
        }
    }
}

// MARK: - Rail (timeline and Verfahrensstand)

private enum ReportDot {
    case done, hollow, current, latest, planned
}

/// One station on a rail: an optional date column (where there is room), the
/// dot with the rail down to the next station (grows from the top), the
/// content. The rail is solid behind us and dashed ahead („noch nicht“, § 4).
private struct ReportRailRow<Leading: View, Content: View>: View {
    let index: Int
    let isLast: Bool
    let dot: ReportDot
    var dashed = false
    var bottomGap: CGFloat = 14
    var leadingWidth: CGFloat = 0
    @ViewBuilder let leading: Leading
    @ViewBuilder let content: Content
    @Environment(\.reportInView) private var inView
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    private var railX: CGFloat { leadingWidth > 0 ? leadingWidth + 12 : 0 }
    private var delay: Double { Double(min(index, 15)) * RatsMotion.staggerStep }

    var body: some View {
        HStack(alignment: .top, spacing: 12) {
            if leadingWidth > 0 {
                leading.frame(width: leadingWidth, alignment: .trailing)
            }
            Color.clear.frame(width: 10, height: 10)
            content
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding(.bottom, isLast ? 0 : bottomGap)
        }
        .overlay(alignment: .topLeading) {
            ZStack(alignment: .top) {
                if !isLast {
                    ReportRail(dashed: dashed)
                        .padding(.top, 17)
                        .scaleEffect(y: inView ? 1 : 0, anchor: .top)
                        .animation(reduceMotion ? nil : RatsMotion.travel.delay(delay + 0.09), value: inView)
                }
                ReportDotView(dot: dot).padding(.top, 6)
            }
            .frame(width: 10)
            .frame(maxHeight: .infinity, alignment: .top)
            .offset(x: railX)
            .accessibilityHidden(true)
        }
        .opacity(inView ? 1 : 0)
        .offset(y: inView ? 0 : 8)
        .animation(reduceMotion ? nil : RatsMotion.stage.delay(delay), value: inView)
    }
}

private struct ReportRail: View {
    let dashed: Bool

    var body: some View {
        GeometryReader { geo in
            Path { path in
                path.move(to: CGPoint(x: geo.size.width / 2, y: 0))
                path.addLine(to: CGPoint(x: geo.size.width / 2, y: geo.size.height))
            }
            .stroke(dashed ? RatsColor.border : RatsColor.primary.opacity(0.30),
                    style: StrokeStyle(lineWidth: 2, lineCap: .round, dash: dashed ? [3, 4] : []))
        }
        .frame(width: 2)
    }
}

private struct ReportDotView: View {
    let dot: ReportDot
    @State private var pulse = false
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @Environment(\.reportStill) private var still

    var body: some View {
        ZStack {
            if dot == .current || dot == .latest {
                Circle().fill(RatsColor.primary.opacity(0.15)).frame(width: 18, height: 18)
            }
            if dot == .current, !reduceMotion, !still {
                // The current step breathes: a ring runs outward and rests
                // 60 % of its cycle (endless motion needs a pause, § 7).
                Circle().stroke(RatsColor.primary, lineWidth: 2)
                    .frame(width: 10, height: 10)
                    .scaleEffect(pulse ? 2.4 : 1)
                    .opacity(pulse ? 0 : 0.55)
                    .onAppear {
                        withAnimation(.easeOut(duration: 1.3).delay(1.9).repeatForever(autoreverses: false)) { pulse = true }
                    }
            }
            Circle()
                .fill(fill)
                .overlay(Circle().stroke(stroke, lineWidth: 2))
                .frame(width: 10, height: 10)
        }
        .frame(width: 10, height: 10)
    }

    private var fill: Color {
        switch dot {
        case .done, .current, .latest: RatsColor.primary
        case .hollow, .planned: RatsColor.card
        }
    }

    private var stroke: Color {
        switch dot {
        case .done, .current, .latest: RatsColor.primary
        case .hollow: RatsColor.primary.opacity(0.6)
        case .planned: RatsColor.border
        }
    }
}

/// The primary/6 box of the timeline (RG-03): the station that counts now.
private struct ReportHighlightBox<Content: View>: View {
    let active: Bool
    @ViewBuilder let content: Content

    var body: some View {
        if active {
            content
                .padding(.horizontal, 12)
                .padding(.vertical, 9)
                .frame(maxWidth: .infinity, alignment: .leading)
                .background(RatsColor.primary.opacity(0.06))
                .clipShape(RoundedRectangle(cornerRadius: 10, style: .continuous))
                .padding(.top, -5)
        } else {
            content
        }
    }
}

// MARK: - Timeline

private struct ReportTimelineBlock: View {
    let data: [String: JSONValue]
    let context: ReportContext
    @Environment(\.horizontalSizeClass) private var sizeClass

    /// More time between two stations, more rail between them — four steps, not a scale.
    private static let gaps: [CGFloat] = [14, 24, 36, 48]

    var body: some View {
        let rows = ReportText.rows(data["stationen"])
        let dates = rows.map { ReportText.plain($0["datum"]) }
        let axis = ReportDates.axis(dates)
        let wide = sizeClass == .regular
        VStack(alignment: .leading, spacing: 0) {
            ForEach(Array(rows.enumerated()), id: \.offset) { i, row in
                let isLast = i == rows.count - 1
                let point = axis?[i]
                ReportRailRow(
                    index: i, isLast: isLast, dot: isLast ? .latest : .hollow,
                    bottomGap: Self.gaps[point?.gap ?? 0],
                    leadingWidth: wide ? 68 : 0
                ) {
                    dateColumn(point, raw: dates[i])
                } content: {
                    ReportHighlightBox(active: isLast) {
                        VStack(alignment: .leading, spacing: 2) {
                            if isLast {
                                HStack(alignment: .firstTextBaseline, spacing: 8) {
                                    ReportKicker(text: "Zuletzt", color: RatsColor.primary)
                                    let ago = ReportDates.ago(dates[i])
                                    if !ago.isEmpty {
                                        Text(ago).font(RatsFont.mono(11)).foregroundStyle(RatsColor.muted)
                                    }
                                }
                            }
                            if !wide, !dates[i].isEmpty {
                                Text(dates[i]).font(RatsFont.metadata()).foregroundStyle(RatsColor.muted)
                            }
                            ReportProse(text: ReportText.withSource(ReportText.plain(row["text"]), row["beleg"]), context: context)
                        }
                    }
                }
            }
        }
    }

    @ViewBuilder
    private func dateColumn(_ point: ReportDates.Point?, raw: String) -> some View {
        if let point {
            VStack(alignment: .trailing, spacing: 0) {
                Text(point.short).font(RatsFont.metadata()).foregroundStyle(RatsColor.text)
                // The year is set stronger where it changes — the eye finds the years without a heading.
                Text(String(point.year))
                    .font(RatsFont.mono(11, weight: point.newYear ? .semibold : .regular))
                    .foregroundStyle(point.newYear ? RatsColor.text : RatsColor.muted)
            }
            .padding(.top, 2)
        } else {
            Text(raw).font(RatsFont.metadata()).foregroundStyle(RatsColor.muted)
                .multilineTextAlignment(.trailing).padding(.top, 2)
        }
    }
}

// MARK: - Agenda

private struct ReportAgendaBlock: View {
    let data: [String: JSONValue]
    let context: ReportContext

    var body: some View {
        let rows = ReportText.rows(data["punkte"])
        VStack(alignment: .leading, spacing: 0) {
            ForEach(Array(rows.enumerated()), id: \.offset) { i, row in
                if i > 0 { Rectangle().fill(RatsColor.separator).frame(height: 1) }
                VStack(alignment: .leading, spacing: 3) {
                    // The outcomes stand in one column at the right edge: read down it, and the session is told.
                    HStack(alignment: .top, spacing: 12) {
                        Text(ReportText.plain(row["titel"]))
                            .font(RatsFont.body(16, weight: .semibold))
                            .foregroundStyle(RatsColor.text)
                            .fixedSize(horizontal: false, vertical: true)
                            .frame(maxWidth: .infinity, alignment: .leading)
                        VStack(alignment: .trailing, spacing: 3) {
                            if let outcome = ReportOutcome.fromWords(row["ergebnis"]) {
                                OutcomeBadge(outcome)
                            } else if !ReportText.plain(row["ergebnis"]).isEmpty {
                                ReportChip(text: ReportText.plain(row["ergebnis"]), tone: .neutral)
                            }
                            let vote = ReportText.plain(row["abstimmung"])
                            if !vote.isEmpty {
                                Text(vote).font(RatsFont.body(11)).foregroundStyle(RatsColor.muted)
                            }
                        }
                        .frame(maxWidth: 150, alignment: .trailing)
                        .fixedSize(horizontal: true, vertical: false)
                    }
                    ReportProse(text: ReportText.withSource(ReportText.plain(row["text"]), row["beleg"]), context: context)
                }
                .padding(.vertical, 12)
                .padding(.top, i == 0 ? -12 : 0)
                .reportRow(i)
            }
        }
    }
}

// MARK: - Positions

/// Each position a card; the stance is its left edge and a chip with a sign.
private struct ReportPositionsBlock: View {
    let data: [String: JSONValue]
    let context: ReportContext
    @Environment(\.horizontalSizeClass) private var sizeClass

    var body: some View {
        let rows = ReportText.rows(data["positionen"])
        if sizeClass == .regular {
            Grid(horizontalSpacing: 8, verticalSpacing: 8) {
                ForEach(Array(stride(from: 0, to: rows.count, by: 2)), id: \.self) { start in
                    GridRow {
                        ForEach(start..<min(start + 2, rows.count), id: \.self) { i in
                            ReportPositionCard(row: rows[i], context: context)
                                .frame(maxHeight: .infinity, alignment: .top)
                                .reportRow(i)
                        }
                        if start + 1 >= rows.count { Color.clear.gridCellUnsizedAxes([.horizontal, .vertical]) }
                    }
                }
            }
        } else {
            VStack(spacing: 8) {
                ForEach(Array(rows.enumerated()), id: \.offset) { i, row in
                    ReportPositionCard(row: row, context: context).reportRow(i)
                }
            }
        }
    }
}

private struct ReportPositionCard: View {
    let row: [String: JSONValue]
    let context: ReportContext

    var body: some View {
        let who = ReportText.plain(row["wer"])
        let stance = ReportText.plain(row["haltung"])
        let tone = ReportTone.stance(row["haltung"])
        let text = ReportText.plain(row["text"])
        // An id stays a citation in the sentence; a source in words („Ratsprotokoll
        // vom …“) becomes the foot of the card, in mono like every attribution (§ 3).
        let cited = ReportText.isCitation(row["beleg"])
        let source = ReportText.plain(row["beleg"])
        let foot = !cited && !text.lowercased().contains("laut ") ? source : ""
        VStack(alignment: .leading, spacing: 6) {
            HStack(alignment: .firstTextBaseline, spacing: 8) {
                Circle().fill(reportPartyColor(who)).frame(width: 8, height: 8)
                    .alignmentGuide(.firstTextBaseline) { $0[.bottom] - 1 }
                    .accessibilityHidden(true)
                Text(who).font(RatsFont.body(16, weight: .bold)).foregroundStyle(RatsColor.text)
                    .fixedSize(horizontal: false, vertical: true)
                    .frame(maxWidth: .infinity, alignment: .leading)
                if !stance.isEmpty {
                    ReportChip(text: stance, tone: tone, glyph: tone.glyph)
                }
            }
            ReportProse(text: cited ? ReportText.withSource(text, row["beleg"]) : text, context: context,
                        font: RatsFont.body(15), lineSpacing: 5)
            if !foot.isEmpty {
                Text(foot).font(RatsFont.mono(11)).foregroundStyle(RatsColor.muted)
                    .fixedSize(horizontal: false, vertical: true).padding(.top, 2)
            }
        }
        .padding(.leading, 3)
        .reportCard()
        // The stance as a 3-pt edge — a line, never an area (§ 2).
        .overlay(alignment: .leading) {
            Rectangle().fill(tone == .neutral ? RatsColor.border : tone.ink).frame(width: 3)
        }
        .clipShape(RoundedRectangle(cornerRadius: 12, style: .continuous))
    }
}

/// The party's colour as a dot; anyone who is no party (administration, a person) gets a neutral one.
private func reportPartyColor(_ name: String) -> Color {
    let value = name.lowercased()
    let parties = ["spd", "cdu", "grün", "fdp", "link", "volt", "bsw", "afd"]
    return parties.contains(where: value.contains) ? partyChipColor(name) : RatsColor.muted.opacity(0.6)
}

// MARK: - Table

/// A table of values. Where the first column is time, a strip between two
/// rows says how far they lie apart and how each value changed — uneven steps
/// otherwise make a jump look bigger or smaller than it is. Lowest and highest
/// value of a column are marked. All of it is worked out by the server
/// (`council/report_table.py`) and explained in one line below the table.
///
/// Also draws the Markdown table of a quick answer (`CitedAnswerText`): there
/// `richCell` gives each cell its citations and bold, and there is no context.
struct ReportTableBlock: View {
    let table: ReportTable
    let context: ReportContext?
    /// A cell as rich text (row, column) — `nil` draws the plain value.
    var richCell: ((Int, Int) -> AttributedString)?

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            Group {
                if table.columns.count <= 4 {
                    // Fits the width: the headings wrap, the numbers stay whole.
                    grid
                } else {
                    // More columns get 96 pt each and scroll sideways.
                    ScrollView(.horizontal, showsIndicators: false) {
                        grid.frame(width: CGFloat(table.columns.count) * 96)
                    }
                }
            }
            .reportCard(padding: 0)
            if table.hasMarks || table.hasStrips { legend }
            let source = ReportText.plain(table.source)
            if !source.isEmpty, let context {
                ReportProse(
                    text: ReportText.isCitation(table.source) ? ReportText.withSource("Quelle:", table.source) : "Quelle: \(source)",
                    context: context, font: RatsFont.metadata(), color: RatsColor.muted, lineSpacing: 2
                )
            }
        }
    }

    /// The width of a time column, from its longest entry; `nil` for a column of names, which may wrap.
    private var firstWidth: CGFloat? {
        guard table.hasStrips else { return nil }
        let longest = (table.rows.map { $0.first ?? "" } + table.gaps + [table.columns.first ?? ""]).map(\.count).max() ?? 4
        return min(CGFloat(longest) * 6.8 + 16, 112)
    }

    /// Rows as plain stacks, not a `Grid`: the time column has its width, the
    /// other columns share the rest evenly — the same rule in every row, so
    /// the columns line up and the table never grows wider than its card
    /// (a `Grid` with one fixed column laid itself out 120 pt too wide).
    private var grid: some View {
        VStack(alignment: .leading, spacing: 0) {
            HStack(alignment: .center, spacing: 0) {
                ForEach(Array(table.columns.enumerated()), id: \.offset) { j, column in
                    Text(column.uppercased())
                        .font(RatsFont.mono(9, weight: .semibold))
                        .foregroundStyle(RatsColor.muted)
                        .multilineTextAlignment(table.numeric[j] ? .trailing : .leading)
                        .fixedSize(horizontal: false, vertical: true)
                        .cell(trailing: table.numeric[j], vertical: 9, width: j == 0 ? firstWidth : nil)
                }
            }
            .background(RatsColor.stage)
            Rectangle().fill(RatsColor.border).frame(height: 1)
            ForEach(Array(table.rows.enumerated()), id: \.offset) { i, row in
                if table.hasStrip(before: i) {
                    // Between two rows: the distance in time and the change of each value.
                    HStack(alignment: .center, spacing: 0) {
                        ForEach(Array(table.columns.indices), id: \.self) { j in
                            stripCell(row: i, column: j)
                                .cell(trailing: table.numeric[j], vertical: 4, width: j == 0 ? firstWidth : nil)
                        }
                    }
                    .background(RatsColor.stage)
                } else if i > 0 {
                    Rectangle().fill(RatsColor.separator).frame(height: 1)
                }
                HStack(alignment: .firstTextBaseline, spacing: 0) {
                    ForEach(Array(table.columns.indices), id: \.self) { j in
                        valueCell(row[j], row: i, column: j)
                            .cell(trailing: table.numeric[j], vertical: 9, width: j == 0 ? firstWidth : nil)
                    }
                }
            }
        }
    }

    @ViewBuilder
    private func stripCell(row i: Int, column j: Int) -> some View {
        if j == 0 {
            Text(table.gaps[i]).font(RatsFont.mono(11)).foregroundStyle(RatsColor.muted)
        } else if let change = table.analysis[j]?.changes[i] {
            // Direction of a change, no verdict — the colours of the budget's number table.
            Text(change.text)
                .font(RatsFont.mono(11))
                .foregroundStyle(change.direction > 0 ? RatsColor.success : change.direction < 0 ? RatsColor.signalInk : RatsColor.muted)
        } else {
            Text("")
        }
    }

    @ViewBuilder
    private func valueCell(_ text: String, row i: Int, column j: Int) -> some View {
        let isHighest = table.analysis[j]?.highest.contains(i) ?? false
        let isLowest = table.analysis[j]?.lowest.contains(i) ?? false
        let content = richCell?(i, j) ?? AttributedString(text)
        if isHighest || isLowest {
            ReportTableMark(text: content, highest: isHighest)
                // Back in line with the unmarked cells above and below.
                .padding(.trailing, -5)
        } else {
            Text(content)
                .font(RatsFont.body(14, weight: j == 0 ? .semibold : .regular))
                .foregroundStyle(RatsColor.text)
                .monospacedDigit()
        }
    }

    /// What the marks mean, said once — a graphic without its key is a riddle.
    private var legend: some View {
        VStack(alignment: .leading, spacing: 5) {
            if table.hasMarks {
                HStack(spacing: 8) {
                    ReportTableMark(text: AttributedString("größter"), highest: true, small: true)
                    ReportTableMark(text: AttributedString("kleinster"), highest: false, small: true)
                    Text("Wert der Spalte")
                }
            }
            if table.hasStrips {
                Text("Zwischen den Zeilen: Abstand und Veränderung" + (table.usesPoints ? " (Pkt. = Prozentpunkte)" : ""))
                    .fixedSize(horizontal: false, vertical: true)
            }
        }
        .font(RatsFont.body(11))
        .foregroundStyle(RatsColor.muted)
    }
}

/// The highest value of a column on a primary tint with an arrow up, the lowest outlined with an arrow down.
private struct ReportTableMark: View {
    let text: AttributedString
    let highest: Bool
    var small = false

    var body: some View {
        HStack(spacing: 3) {
            RatsIcon(highest ? .arrowUp : .arrowDown, size: 11)
            Text(text).monospacedDigit()
        }
        .font(RatsFont.body(small ? 11 : 14, weight: highest ? .semibold : .medium))
        .foregroundStyle(highest ? RatsColor.primary : RatsColor.text)
        .padding(.horizontal, 5)
        .padding(.vertical, 2)
        .background(highest ? RatsColor.primary.opacity(0.10) : RatsColor.card)
        .overlay(RoundedRectangle(cornerRadius: 6).stroke(highest ? .clear : RatsColor.border, lineWidth: 1))
        .clipShape(RoundedRectangle(cornerRadius: 6))
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(small ? String(text.characters) : "\(highest ? "größter" : "kleinster") Wert: \(String(text.characters))")
    }
}

private extension View {
    /// A table cell. `width`: a time column is as wide as its longest entry
    /// („2025“, „+10 Jahre“) and leaves the rest to the number columns —
    /// shared evenly, „GEWERBESTEUER“ broke in the middle of the word.
    @ViewBuilder
    func cell(trailing: Bool, vertical: CGFloat, width: CGFloat? = nil) -> some View {
        let padded = self.padding(.horizontal, 7).padding(.vertical, vertical)
        if let width {
            padded.frame(width: width, alignment: .leading)
        } else {
            padded.frame(maxWidth: .infinity, alignment: trailing ? .trailing : .leading)
        }
    }
}

// MARK: - Next steps

/// A date as a leaf of a wall calendar; without a date a dashed leaf („noch nicht“, § 4).
private struct ReportCalendarLeaf: View {
    let date: String

    var body: some View {
        if let leaf = ReportDates.leaf(date) {
            VStack(spacing: 0) {
                Text((leaf.year == ReportDates.currentYear() ? leaf.month : "\(leaf.month) \(leaf.year % 100)").uppercased())
                    .font(RatsFont.mono(10, weight: .semibold))
                    .tracking(0.6)
                    .foregroundStyle(RatsColor.primary)
                    .frame(maxWidth: .infinity)
                    .padding(.vertical, 2)
                    .background(RatsColor.primary.opacity(0.10))
                Text("\(leaf.day)")
                    .font(RatsFont.title(19))
                    .foregroundStyle(RatsColor.text)
                    .frame(maxWidth: .infinity, maxHeight: .infinity)
            }
            .frame(width: 46, height: 54)
            .background(RatsColor.card)
            .overlay(RoundedRectangle(cornerRadius: 9, style: .continuous).stroke(RatsColor.border.opacity(0.85)))
            .clipShape(RoundedRectangle(cornerRadius: 9, style: .continuous))
            .shadow(color: .black.opacity(0.04), radius: 2, y: 1)
            .reportPop()
        } else {
            RatsIcon(.hourglass, size: 16)
                .foregroundStyle(RatsColor.muted)
                .frame(width: 46, height: 54)
                .overlay(
                    RoundedRectangle(cornerRadius: 9, style: .continuous)
                        .stroke(RatsColor.border, style: StrokeStyle(lineWidth: 1, dash: [4, 3]))
                )
        }
    }
}

private struct ReportNextStepsBlock: View {
    let data: [String: JSONValue]
    let context: ReportContext

    var body: some View {
        let rows = ReportText.rows(data["punkte"])
        VStack(alignment: .leading, spacing: 12) {
            ForEach(Array(rows.enumerated()), id: \.offset) { i, row in
                let date = ReportText.plain(row["datum"])
                let ahead = ReportDates.ahead(date)
                HStack(alignment: .top, spacing: 12) {
                    ReportCalendarLeaf(date: date).accessibilityHidden(true)
                    VStack(alignment: .leading, spacing: 2) {
                        if ReportDates.leaf(date) == nil {
                            Text(date.isEmpty ? "ohne Termin" : date).font(RatsFont.metadata()).foregroundStyle(RatsColor.muted)
                        } else if !ahead.isEmpty {
                            Text(ahead).font(RatsFont.body(12, weight: .semibold)).foregroundStyle(RatsColor.primary)
                        }
                        ReportProse(text: ReportText.withSource(ReportText.plain(row["text"]), row["beleg"]), context: context)
                    }
                    .frame(maxWidth: .infinity, alignment: .leading)
                }
                .reportRow(i)
                .accessibilityElement(children: .combine)
                .accessibilityLabel(ReportDates.leaf(date) == nil ? "" : "\(date) \(ahead)")
            }
        }
    }
}

// MARK: - Verfahrensstand

/// Verfahrensstand — filled by the server from the database. Done stations on
/// a solid rail, the current one in the primary/6 box with a breathing dot,
/// what lies ahead dashed with the distance in days. A station with a
/// decision opens it.
private struct ReportProcedureBlock: View {
    let data: [String: JSONValue]
    let context: ReportContext

    var body: some View {
        let (stations, current) = ReportProcedureStation.list(data)
        let isPlan = data["art"]?.string == "bplan"
        let next = stations.first { $0.status == .planned }
        let note: String = isPlan
            ? (current.map { "Schritt \($0 + 1) von \(stations.count)" } ?? "abgeschlossen")
            : next.map { "nächste Beratung \(ReportDates.ahead($0.date))".trimmingCharacters(in: .whitespaces) } ?? ""
        VStack(alignment: .leading, spacing: 0) {
            ViewThatFits(in: .horizontal) {
                HStack(alignment: .center, spacing: 10) {
                    ReportKicker(text: ReportText.plain(data["kennung"]))
                    Spacer(minLength: 8)
                    ReportStepBoxes(stations: stations, current: current)
                    if !note.isEmpty { Text(note).font(RatsFont.mono(11)).foregroundStyle(RatsColor.muted).fixedSize() }
                }
                VStack(alignment: .leading, spacing: 6) {
                    ReportKicker(text: ReportText.plain(data["kennung"]))
                    HStack(spacing: 10) {
                        ReportStepBoxes(stations: stations, current: current)
                        if !note.isEmpty { Text(note).font(RatsFont.mono(11)).foregroundStyle(RatsColor.muted) }
                    }
                }
            }
            let title = ReportText.plain(data["titel"])
            if !title.isEmpty {
                Text(title).font(RatsFont.body(16, weight: .semibold)).foregroundStyle(RatsColor.text)
                    .lineLimit(2).fixedSize(horizontal: false, vertical: true).padding(.top, 5)
            }
            let office = ReportText.plain(data["amt"])
            if !office.isEmpty {
                Text("Federführend: \(office)").font(RatsFont.body(13)).foregroundStyle(RatsColor.muted)
                    .fixedSize(horizontal: false, vertical: true).padding(.top, 1)
            }
            VStack(alignment: .leading, spacing: 0) {
                ForEach(stations) { station in
                    let past = current == nil || station.id < (current ?? 0)
                    let now = station.id == current
                    ReportRailRow(
                        index: station.id, isLast: station.id == stations.count - 1,
                        dot: now ? .current : past && station.status == .done ? .done : past ? .hollow : .planned,
                        dashed: !past
                    ) {
                        EmptyView()
                    } content: {
                        ReportHighlightBox(active: now) {
                            VStack(alignment: .leading, spacing: 2) {
                                if now {
                                    ReportKicker(text: station.status == .running ? "Läuft gerade" : "Als Nächstes",
                                                 color: RatsColor.primary)
                                }
                                ReportDecisionLink(decisionID: station.decisionID, context: context) {
                                    ReportStationContent(station: station)
                                }
                            }
                        }
                    }
                }
            }
            .padding(.top, 14)
        }
        .reportCard(padding: 16)
    }
}

/// One small box per step (the boxes of „Maßnahmen“, § 5): where the procedure stands, before reading a word.
private struct ReportStepBoxes: View {
    let stations: [ReportProcedureStation]
    let current: Int?

    var body: some View {
        HStack(spacing: 4) {
            ForEach(stations) { station in
                let past = current == nil || station.id < (current ?? 0)
                box(now: station.id == current, past: past, done: station.status == .done)
                    .frame(width: 10, height: 10)
                    .reportPop(station.id)
            }
        }
        .accessibilityHidden(true)
    }

    @ViewBuilder
    private func box(now: Bool, past: Bool, done: Bool) -> some View {
        let shape = RoundedRectangle(cornerRadius: 3, style: .continuous)
        if now {
            shape.fill(RatsColor.card)
                .overlay(shape.stroke(RatsColor.primary, lineWidth: 1.5))
                .background(shape.fill(RatsColor.primary.opacity(0.25)).padding(-2))
        } else if past && done {
            shape.fill(RatsColor.primary)
        } else if past {
            shape.fill(RatsColor.primary.opacity(0.15)).overlay(shape.stroke(RatsColor.primary.opacity(0.4), lineWidth: 1))
        } else {
            shape.stroke(RatsColor.muted.opacity(0.5), style: StrokeStyle(lineWidth: 1, dash: [2, 2]))
        }
    }
}

private struct ReportStationContent: View {
    let station: ReportProcedureStation

    private static let statusText: [ReportProcedureStation.Status: String] = [
        .protocolPending: "Protokoll steht noch aus",
        .noResult: "kein Ergebnis verzeichnet",
        .pending: "steht aus",
    ]

    var body: some View {
        let ahead = station.status == .planned ? ReportDates.ahead(station.date) : ""
        let extra = [
            !station.body.isEmpty && station.body != station.step ? station.body : "",
            station.status == .planned ? station.kind : "",
            Self.statusText[station.status] ?? "",
            station.isPublic == false ? "nicht öffentlich" : "",
        ].filter { !$0.isEmpty }.joined(separator: " · ")
        VStack(alignment: .leading, spacing: 3) {
            if !station.date.isEmpty {
                HStack(alignment: .firstTextBaseline, spacing: 8) {
                    Text(ReportDates.german(station.date)).font(RatsFont.metadata()).foregroundStyle(RatsColor.muted)
                    if !ahead.isEmpty {
                        Text(ahead).font(RatsFont.body(12, weight: .semibold)).foregroundStyle(RatsColor.primary)
                    }
                }
            }
            Text(station.step).font(RatsFont.body(16, weight: .semibold)).foregroundStyle(RatsColor.text)
                .fixedSize(horizontal: false, vertical: true)
            if station.outcome != nil || !station.vote.isEmpty {
                HStack(spacing: 8) {
                    if let outcome = station.outcome { OutcomeBadge(outcome) }
                    if !station.vote.isEmpty {
                        Text(station.vote).font(RatsFont.body(13)).foregroundStyle(RatsColor.muted)
                    }
                }
            }
            if !extra.isEmpty {
                Text(extra).font(RatsFont.body(13)).foregroundStyle(RatsColor.muted)
                    .fixedSize(horizontal: false, vertical: true)
            }
            if !station.windowFrom.isEmpty, !station.windowTo.isEmpty {
                if station.status == .running {
                    // The band carries the dates on its axis; the sentence names what it shows.
                    let ends = ReportDates.ahead(station.windowTo)
                    (Text("Öffentliche Beteiligung läuft").foregroundStyle(RatsColor.text)
                        + Text(ends.isEmpty ? "" : " · endet \(ends)").foregroundStyle(RatsColor.primary).fontWeight(.semibold))
                        .font(RatsFont.body(13))
                        .fixedSize(horizontal: false, vertical: true)
                        .padding(.top, 4)
                        .accessibilityLabel("Öffentliche Beteiligung läuft vom \(ReportDates.german(station.windowFrom)) bis \(ReportDates.german(station.windowTo))\(ends.isEmpty ? "" : ", endet \(ends)")")
                    ReportWindowBand(from: station.windowFrom, to: station.windowTo)
                } else {
                    Text("Öffentliche Beteiligung \(ReportDates.german(station.windowFrom)) bis \(ReportDates.german(station.windowTo))")
                        .font(RatsFont.body(13)).foregroundStyle(RatsColor.text).padding(.top, 4)
                }
            }
        }
    }
}

/// The window of a public participation as a band (the grammar of the
/// Zeitband, § 5): one tone from start to end, today a 1.5-pt stroke in signal
/// orange — a marker, no fill. With its axis: start and end under the ends,
/// „heute“ above the stroke — a bar with a line in it says nothing by itself.
private struct ReportWindowBand: View {
    let from: String
    let to: String

    var body: some View {
        let position = ReportDates.windowPosition(from: from, to: to)
        VStack(alignment: .leading, spacing: 5) {
            GeometryReader { geo in
                ZStack(alignment: .topLeading) {
                    Capsule()
                        .fill(RatsColor.primary.opacity(0.20))
                        .overlay(Capsule().stroke(RatsColor.primary.opacity(0.45), lineWidth: 1))
                        .frame(height: 8)
                        .offset(y: 16)
                    if let position {
                        let x = geo.size.width * position
                        Capsule().fill(RatsColor.signal).frame(width: 1.5, height: 16).offset(x: x - 0.75, y: 12)
                        Text("heute")
                            .font(RatsFont.mono(10.5, weight: .semibold))
                            .foregroundStyle(RatsColor.signalInk)
                            .fixedSize()
                            // Centred on the stroke, but kept inside the band's width.
                            .position(x: min(max(x, 18), max(geo.size.width - 18, 18)), y: 6)
                    }
                }
            }
            .frame(height: 28)
            HStack {
                Text("Beginn \(ReportDates.german(from))")
                Spacer(minLength: 8)
                Text("Ende \(ReportDates.german(to))")
            }
            .font(RatsFont.mono(10.5))
            .foregroundStyle(RatsColor.muted)
        }
        .frame(maxWidth: 300)
        .accessibilityHidden(true)
    }
}

// MARK: - Vote

/// Abstimmung as text, never as a graphic (§ 8) — like the vote tile of the Eckdaten.
private struct ReportVoteBlock: View {
    let data: [String: JSONValue]
    let context: ReportContext

    var body: some View {
        let kind = ReportText.plain(data["abstimmung"])
        let counts = (data["zaehlung"]?.array ?? []).map { ReportText.plain($0) }.filter { !$0.isEmpty }
        let applicants = (data["antrag_von"]?.array ?? []).map { ReportText.plain($0) }.filter { !$0.isEmpty }
        let parts = ReportText.rows(data["teilabstimmungen"])
        let meta = [ReportText.plain(data["gremium"]), ReportDates.german(ReportText.plain(data["datum"]))]
            .filter { !$0.isEmpty }.joined(separator: " · ")
        VStack(alignment: .leading, spacing: 0) {
            ReportKicker(text: meta)
            ReportFlow(spacing: 8) {
                if let outcome = ReportOutcome.code(data["ergebnis"]) { OutcomeBadge(outcome).reportPop() }
                if !kind.isEmpty {
                    Text(kind.prefix(1).uppercased() + kind.dropFirst())
                        .font(RatsFont.title(24)).foregroundStyle(RatsColor.text)
                }
                ForEach(counts, id: \.self) { count in
                    ReportChip(text: count, tone: count.lowercased().contains("gegen") ? .negative : .neutral)
                }
            }
            .padding(.top, 8)
            ReportProse(text: ReportText.withSource(ReportText.plain(data["titel"]), data["beleg"]), context: context)
                .padding(.top, 8)
            if !applicants.isEmpty {
                Text("Antrag: \(applicants.joined(separator: ", "))")
                    .font(RatsFont.body(13)).foregroundStyle(RatsColor.muted).padding(.top, 2)
            }
            if !parts.isEmpty {
                Rectangle().fill(RatsColor.separator).frame(height: 1).padding(.top, 14)
                ReportKicker(text: "Im selben Tagesordnungspunkt").padding(.top, 11)
                VStack(alignment: .leading, spacing: 0) {
                    ForEach(Array(parts.enumerated()), id: \.offset) { i, part in
                        ReportDecisionLink(decisionID: part["beschluss"]?.int, context: context) {
                            VStack(alignment: .leading, spacing: 4) {
                                Text(ReportText.plain(part["titel"]))
                                    .font(RatsFont.body(14)).foregroundStyle(RatsColor.text)
                                    .multilineTextAlignment(.leading)
                                    .fixedSize(horizontal: false, vertical: true)
                                HStack(spacing: 8) {
                                    if let outcome = ReportOutcome.code(part["ergebnis"]) { OutcomeBadge(outcome) }
                                    let vote = ReportText.plain(part["abstimmung"])
                                    if !vote.isEmpty {
                                        Text(vote).font(RatsFont.body(12)).foregroundStyle(RatsColor.muted)
                                    }
                                }
                            }
                            .padding(.vertical, 8)
                            .frame(minHeight: 44)
                        }
                        .reportRow(i)
                    }
                }
                .padding(.top, 2)
            }
        }
        .reportCard(padding: 16)
    }
}

/// Lays its parts out in a line and wraps them — badge, word and counts of a vote.
private struct ReportFlow: Layout {
    var spacing: CGFloat = 8

    func sizeThatFits(proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGSize {
        arrange(width: proposal.width ?? .infinity, subviews: subviews).size
    }

    func placeSubviews(in bounds: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) {
        let result = arrange(width: bounds.width, subviews: subviews)
        for (index, origin) in result.origins.enumerated() {
            subviews[index].place(at: CGPoint(x: bounds.minX + origin.x, y: bounds.minY + origin.y),
                                  proposal: .unspecified)
        }
    }

    private func arrange(width: CGFloat, subviews: Subviews) -> (origins: [CGPoint], size: CGSize) {
        var origins: [CGPoint] = []
        var x: CGFloat = 0, y: CGFloat = 0, lineHeight: CGFloat = 0, maxX: CGFloat = 0
        var line: [(index: Int, height: CGFloat)] = []
        func closeLine() {
            // Centre the parts of a line on its height: the badge next to the large word.
            for item in line { origins[item.index].y = y + (lineHeight - item.height) / 2 }
            line = []
        }
        for (index, subview) in subviews.enumerated() {
            let size = subview.sizeThatFits(.unspecified)
            if x > 0, x + size.width > width {
                closeLine()
                x = 0
                y += lineHeight + spacing
                lineHeight = 0
            }
            origins.append(CGPoint(x: x, y: y))
            line.append((index, size.height))
            lineHeight = max(lineHeight, size.height)
            x += size.width + spacing
            maxX = max(maxX, x - spacing)
        }
        closeLine()
        return (origins, CGSize(width: maxX, height: y + lineHeight))
    }
}
