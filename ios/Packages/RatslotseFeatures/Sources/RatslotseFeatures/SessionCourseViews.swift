import RatslotseAPI
import RatslotseDesign
import SwiftUI

// The building blocks of the session page: the course strip, the band of a
// stage, the row of an item. Which of them stands where is decided in
// `SessionDetailView`.

/// The colour of a result on the course: a ring around the sign, a dot in a
/// line. Only ever together with the word (`OutcomeBadge`).
func outcomeColor(_ outcome: String) -> Color {
    switch outcome {
    case "accepted": RatsColor.success
    case "rejected": RatsColor.danger
    case "postponed": RatsColor.warning
    default: RatsColor.secondary
    }
}

/// The sign of an item on the line. Important ones are filled, a result
/// draws the ring — dashed as long as it is only read from the broadcast.
struct CourseMark: View {
    let glyph: RatsGlyph
    var important = false
    var entry: SessionResults.Entry?
    var size: CGFloat = 34

    var body: some View {
        RatsIcon(glyph, size: size * 0.48)
            .foregroundStyle(important ? RatsColor.primaryText : RatsColor.muted)
            .frame(width: size, height: size)
            .background(Circle().fill(important ? RatsColor.primary : RatsColor.card))
            .overlay {
                if let entry {
                    Circle().strokeBorder(outcomeColor(entry.outcome),
                                          style: StrokeStyle(lineWidth: 2, dash: entry.provisional ? [4, 3] : []))
                        .padding(important ? -3 : 0)
                } else if !important {
                    Circle().strokeBorder(RatsColor.primary.opacity(0.35), lineWidth: 1)
                }
            }
            .accessibilityHidden(true)
    }
}

// MARK: - The course

/// The whole session as one line: every stage a light band, every item a buoy
/// on it. A tap leads to the item. Long sessions scroll sideways.
struct CourseStrip: View {
    let page: SessionPageData
    /// The buoy that is open or running: an item number, or
    /// `FollowAlong.closedKey` for the closed part.
    var active: String?
    /// What someone wrote down themselves („Mein Mitschrieb") — only where
    /// neither the minutes nor the broadcast says anything.
    var own: [String: String] = [:]
    let select: (String) -> Void

    var body: some View {
        ScrollViewReader { proxy in
            ScrollView(.horizontal, showsIndicators: false) {
                HStack(alignment: .top, spacing: 5) {
                    anchor
                    ForEach(Array(page.course.stages.enumerated()), id: \.offset) { index, stage in
                        if stage.isClosed {
                            closed(stage)
                        } else {
                            band(stage, index: index)
                        }
                    }
                }
                .padding(.horizontal, 16)
            }
            .onChange(of: active, initial: true) { _, number in
                guard let number else { return }
                withAnimation(RatsMotion.travel) { proxy.scrollTo(Self.buoyID(number), anchor: .center) }
            }
        }
        // The list below says the same, item by item — there in any size;
        // here the numbers of neighbouring buoys would run into each other.
        .dynamicTypeSize(...DynamicTypeSize.xLarge)
        .accessibilityHidden(true)
    }

    private static let lane: CGFloat = 34

    private var line: some View {
        Rectangle().fill(RatsColor.primary.opacity(0.32)).frame(height: 2)
    }

    private var anchor: some View {
        VStack(spacing: 4) {
            Color.clear.frame(height: 14)
            RatsIcon(.anchor, size: 14)
                .foregroundStyle(RatsColor.primaryText)
                .frame(width: 28, height: 28)
                .background(Circle().fill(RatsColor.primary))
                .frame(height: Self.lane)
            Text(page.detail.sessionTime.map { String($0.prefix(5)) } ?? "Start")
                .font(RatsFont.mono(9.5, weight: .semibold))
                .foregroundStyle(RatsColor.text)
        }
        .padding(.vertical, 7)
    }

    private func band(_ stage: SessionCourse.Stage, index: Int) -> some View {
        VStack(alignment: .leading, spacing: 4) {
            Text(name(stage).uppercased())
                .font(RatsFont.mono(9))
                .tracking(0.5)
                .foregroundStyle(RatsColor.muted)
                .lineLimit(1)
                .fixedSize()
                .frame(height: 14)
            HStack(spacing: 0) {
                ForEach(stage.cells, id: \.label) { cell in buoy(cell) }
            }
        }
        .padding(.horizontal, 7)
        .padding(.vertical, 7)
        .background(RatsColor.card.opacity(0.72), in: RoundedRectangle(cornerRadius: 10, style: .continuous))
    }

    /// A single buoy is narrow: there only the short name fits.
    private func name(_ stage: SessionCourse.Stage) -> String {
        if stage.cells.count >= 6 { return stage.name }
        if stage.cells.count >= 4 { return stage.nameMedium ?? stage.nameShort ?? stage.name }
        if let short = stage.nameShort { return short }
        return stage.name.count <= 12 ? stage.name : "Ö \(stage.range.filter { $0.isNumber || $0 == "." })"
    }

    @ViewBuilder
    private func buoy(_ cell: SessionCourse.Cell) -> some View {
        if let number = cell.items.first {
            let item = page.item(number)
            let important = item?.important == true && cell.items.count == 1
            let entry = cell.items.count == 1
                ? page.results[number] ?? own[number].map { SessionResults.Entry(own: $0) } : nil
            let isActive = active.map(cell.items.contains) ?? false
            let running = cell.items.contains(where: page.isRunning)
            Button { select(number) } label: {
                VStack(spacing: 4) {
                    ZStack {
                        line
                        if important {
                            CourseMark(glyph: CourseIcon.glyph(item?.icon), important: true, entry: entry, size: 26)
                        } else {
                            Circle().fill(RatsColor.card).frame(width: 13, height: 13)
                                .overlay(Circle().strokeBorder(
                                    entry.map { outcomeColor($0.outcome) } ?? RatsColor.primary.opacity(0.6),
                                    style: StrokeStyle(lineWidth: entry == nil ? 1.5 : 2.5,
                                                       dash: entry?.provisional == true ? [3, 2] : [])))
                        }
                    }
                    .frame(height: Self.lane)
                    .overlay {
                        if isActive || running {
                            Circle().strokeBorder(running ? RatsColor.danger : RatsColor.signal, lineWidth: 2.5)
                                .frame(width: important ? 38 : 24, height: important ? 38 : 24)
                        }
                    }
                    Text(label(cell, important: important || isActive))
                        .font(RatsFont.mono(9.5, weight: important || isActive ? .semibold : .regular))
                        .foregroundStyle(important || isActive ? RatsColor.text : RatsColor.muted)
                        .fixedSize()
                }
                .frame(width: important ? 42 : 29)
                .contentShape(Rectangle())
            }
            .buttonStyle(RatsPlainButtonStyle())
            .id(Self.buoyID(number))
        }
    }

    /// Not the bare number: the row of the agenda carries that one, and the
    /// page scrolls to whichever it finds first.
    private static func buoyID(_ number: String) -> String { "buoy \(number)" }

    /// „8.7"; the shared buoy of the formalities says its range.
    private func label(_ cell: SessionCourse.Cell, important: Bool) -> String {
        LiveStateText.itemKey(cell.label)
    }

    private func closed(_ stage: SessionCourse.Stage) -> some View {
        VStack(spacing: 4) {
            Color.clear.frame(height: 14)
            RatsIcon(.lock, size: 13)
                .foregroundStyle(RatsColor.muted)
                .frame(width: 28, height: 28)
                .overlay(Circle().strokeBorder(RatsColor.muted.opacity(0.6), style: StrokeStyle(lineWidth: 1.2, dash: [3, 2.5])))
                .frame(height: Self.lane)
                .overlay {
                    if active == FollowAlong.closedKey {
                        Circle().strokeBorder(RatsColor.signal, lineWidth: 2.5).frame(width: 38, height: 38)
                    }
                }
            Text(LiveStateText.itemKey(stage.cells.first?.label ?? ""))
                .font(RatsFont.mono(9.5))
                .foregroundStyle(RatsColor.muted)
                .fixedSize()
        }
        .padding(.vertical, 7)
        .padding(.horizontal, 4)
        .id(Self.buoyID(FollowAlong.closedKey))
    }
}

// MARK: - The agenda

/// The head of a stage: stays at the top while its items scroll by.
struct StageBand: View {
    let stage: SessionCourse.Stage
    /// In the narrow column of the iPad: name and number only.
    var compact = false

    var body: some View {
        VStack(alignment: .leading, spacing: 1) {
            HStack(alignment: .firstTextBaseline, spacing: 10) {
                Text(stage.name)
                    .font(RatsFont.title(compact ? 15 : 18))
                    .foregroundStyle(RatsColor.text)
                    .lineLimit(1)
                    .minimumScaleFactor(0.85)
                Spacer(minLength: 0)
                Text(countText)
                    .font(RatsFont.mono(compact ? 10.5 : 11.5))
                    .foregroundStyle(RatsColor.muted)
                    .fixedSize()
            }
            if !compact, let subtitle = stage.subtitle, subtitle != stage.name {
                Text(subtitle)
                    .font(RatsFont.body(12))
                    .foregroundStyle(RatsColor.secondary)
                    .lineLimit(1)
                    .truncationMode(.middle)
            }
        }
        .padding(.vertical, compact ? 8 : 10)
        .frame(maxWidth: .infinity, alignment: .leading)
        // A little wider than the cards, so that their edges stay under it.
        .background(RatsColor.page.padding(.horizontal, -3))
        .accessibilityElement(children: .combine)
        .accessibilityAddTraits(.isHeader)
    }

    private var countText: String {
        let count = stage.isClosed ? stage.count : stage.itemNumbers.count
        if stage.kind == "motions" { return count == 1 ? "1 Antrag" : "\(count) Anträge" }
        return count == 1 ? "1 Punkt" : "\(count) Punkte"
    }
}

/// One item of the agenda. The whole row leads to it; what is not the title
/// stays quiet.
struct AgendaItemRow: View {
    let model: AppModel
    let page: SessionPageData
    let number: String
    /// First and last of their stage: the line does not run beyond them.
    var isFirst = false
    var isLast = false
    var highlighted = false
    var compact = false
    var leads = true
    var openAttachment: (AgendaAttachment) -> Void = { _ in }

    private var item: SessionCourse.Item? { page.item(number) }
    private var row: AgendaItem? { page.agendaItem(number) }
    private var entry: SessionResults.Entry? { page.results[number] }
    private var running: Bool { page.isRunning(number) }
    private var important: Bool { item?.important == true }

    var body: some View {
        HStack(alignment: .top, spacing: compact ? 10 : 12) {
            CourseMark(glyph: CourseIcon.glyph(item?.icon), important: important, entry: entry, size: markSize)
            VStack(alignment: .leading, spacing: compact ? 3 : 5) {
                head
                Text(item?.shortTitle ?? row?.title ?? number)
                    .font(RatsFont.body(compact ? 14 : 16, weight: leads ? .semibold : .medium))
                    .foregroundStyle(RatsColor.text)
                    .lineLimit(compact ? 2 : nil)
                    .fixedSize(horizontal: false, vertical: true)
                if let applicant = item?.applicant { applicantLine(applicant) }
                if !compact {
                    summary
                    chips
                    if let foot = page.footnote(number, countsDocuments: leads) {
                        Text(foot)
                            .font(RatsFont.body(12))
                            .foregroundStyle(RatsColor.muted)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                    if !leads { attachments }
                }
                result
            }
            .frame(maxWidth: .infinity, alignment: .leading)
            if leads, !compact {
                RatsIcon(.chevronRight, size: 14)
                    .foregroundStyle(RatsColor.muted.opacity(0.8))
                    .padding(.top, 3)
                    .accessibilityHidden(true)
            }
        }
        .multilineTextAlignment(.leading)
        .fixedSize(horizontal: false, vertical: true)
        .padding(inset)
        .background { StageLine(inset: inset, markSize: markSize, isFirst: isFirst, isLast: isLast) }
        .background { ground }
        .contentShape(Rectangle())
    }

    private var markSize: CGFloat { compact ? 28 : 36 }

    private var inset: CGFloat { compact ? 10 : 14 }

    private var ground: some View {
        Group {
            if running { RatsColor.danger.opacity(0.07) }
            else if highlighted { RatsColor.primary.opacity(0.10) }
            else { Color.clear }
        }
    }

    private var head: some View {
        HStack(spacing: 6) {
            Text(number)
                .font(RatsFont.mono(compact ? 11.5 : 13, weight: .semibold))
                .foregroundStyle(RatsColor.primary)
                .fixedSize()
            if !compact, let kind = item?.typeLabel, leads {
                Text(kind)
                    .font(RatsFont.body(12.5))
                    .foregroundStyle(RatsColor.secondary)
                    .lineLimit(1)
            }
            if important { tag("Wichtig", RatsColor.primary, filled: true) }
            if row?.isUrgent == true { tag("Dringlich", RatsColor.signalInk) }
            if running { tag("Läuft gerade", RatsColor.danger) }
            if !compact, let postponed = item?.postponed, postponed > 0, entry == nil {
                tag(postponed == 1 ? "Schon vertagt" : "\(postponed)-mal vertagt", RatsColor.warning)
            }
        }
    }

    private func tag(_ text: String, _ color: Color, filled: Bool = false) -> some View {
        ItemTag(text: text, color: color, filled: filled)
    }

    private func applicantLine(_ applicant: String) -> some View {
        HStack(alignment: .firstTextBaseline, spacing: 6) {
            Circle().fill(partyChipColor(applicant)).frame(width: 7, height: 7).offset(y: -1)
            Text(applicant)
                .font(RatsFont.body(compact ? 12 : 13, weight: .medium))
                .foregroundStyle(RatsColor.secondary)
                .lineLimit(compact ? 1 : 2)
        }
    }

    @ViewBuilder
    private var summary: some View {
        let outcome = page.outcomeText(number)
        if let text = outcome ?? row?.summary, !text.isEmpty {
            Text(text)
                .font(RatsFont.body(14))
                .foregroundStyle(RatsColor.bodyText)
                .lineLimit(leads && outcome == nil ? 3 : nil)
                .fixedSize(horizontal: false, vertical: true)
        }
    }

    @ViewBuilder
    private var chips: some View {
        // The server leaves both empty while their flags are off (#2437); an
        // older server still sends them.
        let labels = [model.feature("aenderungsantraege") ? item?.amendmentsLabel : nil,
                      model.feature("aus-den-unterlagen") ? item?.costLabel : nil].compactMap { $0 }
        if !labels.isEmpty {
            VStack(alignment: .leading, spacing: 4) {
                ForEach(labels, id: \.self) { label in
                    Text(label)
                        .font(RatsFont.body(12, weight: .medium))
                        .foregroundStyle(RatsColor.bodyText)
                        .padding(.horizontal, 8)
                        .padding(.vertical, 4)
                        .background(RatsColor.stage, in: RoundedRectangle(cornerRadius: 7, style: .continuous))
                        .overlay(RoundedRectangle(cornerRadius: 7, style: .continuous).stroke(RatsColor.border))
                }
            }
        }
    }

    @ViewBuilder
    private var result: some View {
        if let entry {
            if compact {
                HStack(spacing: 6) {
                    Circle().fill(outcomeColor(entry.outcome)).frame(width: 7, height: 7)
                    Text(OutcomeBadge.label(for: entry.outcome))
                        .font(RatsFont.body(12, weight: .medium))
                        .foregroundStyle(outcomeColor(entry.outcome))
                    if entry.provisional {
                        Text("· vorläufig")
                            .font(RatsFont.body(12))
                            .foregroundStyle(RatsColor.secondary)
                    }
                }
            } else {
                ResultLine(outcome: entry.outcome, vote: entry.vote, provisional: entry.provisional)
                    .padding(.top, 2)
            }
        }
    }

    @ViewBuilder
    private var attachments: some View {
        if let files = row?.attachments, !files.isEmpty {
            VStack(alignment: .leading, spacing: 0) {
                ForEach(files) { file in
                    Button { openAttachment(file) } label: {
                        HStack(spacing: 7) {
                            RatsIcon(.paperclip, size: 12)
                            Text(file.label)
                                .font(RatsFont.body(13, weight: .medium))
                                .lineLimit(2)
                        }
                        .foregroundStyle(RatsColor.primary)
                        .frame(maxWidth: .infinity, minHeight: 34, alignment: .leading)
                        .contentShape(Rectangle())
                    }
                    .buttonStyle(RatsPlainButtonStyle())
                    .accessibilityLabel("Anlage öffnen: \(file.label)")
                }
            }
        }
    }
}

/// The result with the vote, and „vorläufig" as long as it is only read from
/// the broadcast. With large type the vote goes below the badge.
struct ResultLine: View {
    let outcome: String
    let vote: String?
    let provisional: Bool

    var body: some View {
        ViewThatFits(in: .horizontal) {
            HStack(spacing: 6) { badge; note.lineLimit(1) }
            VStack(alignment: .leading, spacing: 4) { badge; note }
        }
    }

    private var badge: some View { OutcomeBadge(outcome).fixedSize() }

    @ViewBuilder
    private var note: some View {
        let words = [vote.map(voteLabel), provisional ? "vorläufig" : nil].compactMap { $0 }
        if !words.isEmpty {
            Text(words.joined(separator: " · "))
                .font(RatsFont.body(12.5))
                .foregroundStyle(RatsColor.secondary)
        }
    }
}

/// „Wichtig", „Dringlich", „Läuft gerade" beside the number of an item.
struct ItemTag: View {
    let text: String
    let color: Color
    var filled = false

    var body: some View {
        Text(text)
            .font(RatsFont.body(11, weight: .semibold))
            .foregroundStyle(filled ? RatsColor.primaryText : color)
            .padding(.horizontal, 7)
            .padding(.vertical, 2.5)
            .background(filled ? color : color.opacity(0.1), in: Capsule())
            .fixedSize()
    }
}

/// The line the items of a stage hang on, from sign to sign — drawn row by
/// row, so that it runs through whatever height a row has.
struct StageLine: View {
    let inset: CGFloat
    let markSize: CGFloat
    let isFirst: Bool
    let isLast: Bool

    var body: some View {
        GeometryReader { geometry in
            let middle = inset + markSize / 2
            let top = isFirst ? middle : 0
            let bottom = isLast ? middle : geometry.size.height
            Rectangle()
                .fill(RatsColor.primary.opacity(0.22))
                .frame(width: 2, height: max(0, bottom - top))
                .offset(x: middle - 1, y: top)
        }
        .accessibilityHidden(true)
    }
}

/// „Ö 1–3 · Formalien": quorum, agenda, minutes — one row that opens.
struct FormalitiesRow: View {
    let page: SessionPageData
    let cell: SessionCourse.Cell
    var isFirst = true
    var isLast = false
    var compact = false
    let openAttachment: (AgendaAttachment) -> Void
    @State private var open = false

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            Button {
                withAnimation(RatsMotion.flow) { open.toggle() }
            } label: {
                HStack(alignment: .top, spacing: compact ? 10 : 12) {
                    CourseMark(glyph: .listChecks, size: compact ? 28 : 36)
                    VStack(alignment: .leading, spacing: 3) {
                        Text(cell.label)
                            .font(RatsFont.mono(compact ? 11.5 : 13, weight: .semibold))
                            .foregroundStyle(RatsColor.primary)
                        Text(cell.title ?? "Formalien")
                            .font(RatsFont.body(compact ? 14 : 16, weight: .medium))
                            .foregroundStyle(RatsColor.text)
                    }
                    Spacer(minLength: 0)
                    RatsIcon(.chevronDown, size: 14)
                        .foregroundStyle(RatsColor.muted)
                        .rotationEffect(.degrees(open ? 180 : 0))
                        .padding(.top, 3)
                }
                .contentShape(Rectangle())
            }
            .buttonStyle(RatsPlainButtonStyle())
            .accessibilityHint(open ? "Klappt die Punkte zu" : "Zeigt die einzelnen Punkte")
            if open {
                VStack(alignment: .leading, spacing: 8) {
                    ForEach(cell.items, id: \.self) { number in
                        VStack(alignment: .leading, spacing: 0) {
                            HStack(alignment: .firstTextBaseline, spacing: 8) {
                                Text(number)
                                    .font(RatsFont.mono(11.5))
                                    .foregroundStyle(RatsColor.muted)
                                    .frame(width: 34, alignment: .leading)
                                Text(page.item(number)?.shortTitle ?? number)
                                    .font(RatsFont.body(14))
                                    .foregroundStyle(RatsColor.bodyText)
                                    .fixedSize(horizontal: false, vertical: true)
                            }
                            ForEach(page.agendaItem(number)?.attachments ?? []) { file in
                                Button { openAttachment(file) } label: {
                                    RatsLabel(file.label, .paperclip, size: 12)
                                        .font(RatsFont.body(13, weight: .medium))
                                        .foregroundStyle(RatsColor.primary)
                                        .lineLimit(1)
                                        .frame(minHeight: 36)
                                }
                                .buttonStyle(RatsPlainButtonStyle())
                                .padding(.leading, 42)
                            }
                        }
                    }
                }
                .padding(.top, 10)
                .padding(.leading, compact ? 38 : 48)
            }
        }
        .padding(compact ? 10 : 14)
        .background { StageLine(inset: compact ? 10 : 14, markSize: compact ? 28 : 36, isFirst: isFirst, isLast: isLast) }
    }
}

/// The closed part: how many items there are, and why their titles are sealed.
struct ClosedStageCard: View {
    let stage: SessionCourse.Stage

    var body: some View {
        HStack(alignment: .top, spacing: 12) {
            RatsIcon(.lock, size: 16)
                .foregroundStyle(RatsColor.muted)
                .frame(width: 36, height: 36)
                .overlay(Circle().strokeBorder(RatsColor.muted.opacity(0.55), style: StrokeStyle(lineWidth: 1.2, dash: [4, 3])))
                .accessibilityHidden(true)
            VStack(alignment: .leading, spacing: 4) {
                Text(stage.range)
                    .font(RatsFont.mono(13, weight: .semibold))
                    .foregroundStyle(RatsColor.secondary)
                Text("Hinter verschlossenen Türen wird beraten, wenn das öffentliche Wohl oder berechtigte Interessen Einzelner es verlangen, zum Beispiel bei Grundstücken, Personal oder Verträgen.")
                    .font(RatsFont.body(14))
                    .foregroundStyle(RatsColor.secondary)
                    .fixedSize(horizontal: false, vertical: true)
            }
        }
        .padding(14)
        .frame(maxWidth: .infinity, alignment: .leading)
        .overlay(RoundedRectangle(cornerRadius: 16, style: .continuous)
            .strokeBorder(RatsColor.border, style: StrokeStyle(lineWidth: 1.2, dash: [5, 4])))
    }
}

/// A card of „Wichtig in dieser Sitzung": what the item is and why it matters.
struct ImportantItemCard: View {
    let page: SessionPageData
    let number: String
    @Environment(\.dynamicTypeSize) private var typeSize

    var body: some View {
        let item = page.item(number)
        let entry = page.results[number]
        VStack(alignment: .leading, spacing: 9) {
            HStack(alignment: typeSize.isAccessibilitySize ? .top : .center, spacing: 8) {
                CourseMark(glyph: CourseIcon.glyph(item?.icon), important: true, size: 28)
                // The card is too narrow for one line with „vorläufig", with
                // large type even for the number and the result.
                let word = entry.map { OutcomeBadge.label(for: $0.outcome) } ?? item?.typeLabel
                VStack(alignment: .leading, spacing: 1) {
                    Text([number, word].compactMap { $0 }.joined(separator: typeSize.isAccessibilitySize ? "\n" : " · "))
                        .foregroundStyle(entry.map { outcomeColor($0.outcome) } ?? RatsColor.muted)
                    if entry?.provisional == true {
                        Text("vorläufig").foregroundStyle(RatsColor.muted)
                    }
                }
                .font(RatsFont.mono(11.5))
                .fixedSize(horizontal: false, vertical: true)
                Spacer(minLength: 0)
                RatsIcon(.chevronRight, size: 13).foregroundStyle(RatsColor.muted)
            }
            Text(item?.shortTitle ?? number)
                .font(RatsFont.body(16, weight: .semibold))
                .foregroundStyle(RatsColor.text)
                .lineLimit(typeSize.isAccessibilitySize ? 6 : 3)
                .fixedSize(horizontal: false, vertical: true)
            if let text = page.outcomeText(number) ?? item?.importantReason ?? page.agendaItem(number)?.summary {
                Text(text)
                    .font(RatsFont.body(14))
                    .foregroundStyle(RatsColor.secondary)
                    .lineLimit(5)
            }
            Spacer(minLength: 0)
        }
        .multilineTextAlignment(.leading)
        .padding(15)
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
        .background(RatsColor.card)
        .overlay(RoundedRectangle(cornerRadius: 16, style: .continuous).stroke(RatsColor.border))
        .clipShape(RoundedRectangle(cornerRadius: 16, style: .continuous))
        .contentShape(Rectangle())
        .accessibilityElement(children: .combine)
    }
}

/// While the session runs: the item the broadcast is at, and who speaks.
struct RunningItemCard: View {
    let page: SessionPageData
    let number: String
    let state: LiveState
    let now: Date
    let open: (String) -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            MonoKicker("Läuft gerade", trailing: "Übertragung \(LiveStateText.agoText(state, now: now))")
            Button { open(number) } label: {
                HStack(alignment: .top, spacing: 14) {
                    CourseMark(glyph: CourseIcon.glyph(page.item(number)?.icon), size: 34)
                        .overlay(Circle().strokeBorder(RatsColor.danger, lineWidth: 2.5).padding(-3))
                    VStack(alignment: .leading, spacing: 4) {
                        Text(number)
                            .font(RatsFont.mono(12, weight: .semibold))
                            .foregroundStyle(RatsColor.danger)
                        Text(page.item(number)?.shortTitle ?? state.itemTitle ?? number)
                            .font(RatsFont.body(17, weight: .semibold))
                            .foregroundStyle(RatsColor.text)
                        if let speaker = LiveStateText.speakerText(state) {
                            Text(speaker)
                                .font(RatsFont.body(14))
                                .foregroundStyle(RatsColor.secondary)
                        }
                    }
                    .fixedSize(horizontal: false, vertical: true)
                    Spacer(minLength: 0)
                    RatsIcon(.chevronRight, size: 14).foregroundStyle(RatsColor.muted).padding(.top, 3)
                }
                .multilineTextAlignment(.leading)
                .padding(16)
                .background(RatsColor.card)
                .clipShape(RoundedRectangle(cornerRadius: 16, style: .continuous))
                .overlay(RoundedRectangle(cornerRadius: 16, style: .continuous).stroke(RatsColor.danger.opacity(0.35)))
                .contentShape(Rectangle())
                .accessibilityElement(children: .combine)
            }
            .buttonStyle(RatsPlainButtonStyle())
            .accessibilityHint("Öffnet den Punkt")
        }
    }
}

/// The same across the full width of the iPad.
struct ImportantItemRow: View {
    let page: SessionPageData
    let number: String

    var body: some View {
        let item = page.item(number)
        let entry = page.results[number]
        HStack(alignment: .top, spacing: 14) {
            CourseMark(glyph: CourseIcon.glyph(item?.icon), important: true, size: 34)
            VStack(alignment: .leading, spacing: 4) {
                Text([number, entry.map { OutcomeBadge.label(for: $0.outcome) } ?? item?.typeLabel,
                      entry?.provisional == true ? "vorläufig" : nil]
                    .compactMap { $0 }.joined(separator: " · "))
                    .font(RatsFont.mono(12))
                    .foregroundStyle(entry.map { outcomeColor($0.outcome) } ?? RatsColor.muted)
                Text(item?.shortTitle ?? number)
                    .font(RatsFont.body(17, weight: .semibold))
                    .foregroundStyle(RatsColor.text)
                if let text = page.outcomeText(number) ?? item?.importantReason ?? page.agendaItem(number)?.summary {
                    Text(text)
                        .font(RatsFont.body(14.5))
                        .foregroundStyle(RatsColor.secondary)
                        .lineSpacing(1.5)
                }
            }
            .fixedSize(horizontal: false, vertical: true)
            Spacer(minLength: 0)
            RatsIcon(.chevronRight, size: 14).foregroundStyle(RatsColor.muted).padding(.top, 3)
        }
        .multilineTextAlignment(.leading)
        .padding(16)
        .contentShape(Rectangle())
        .accessibilityElement(children: .combine)
    }
}

// MARK: - Head and foot

/// The head on the board: when, who, where, Lotti's sentence about the
/// session, the course, and what one does with a date.
struct SessionHead: View {
    let page: SessionPageData
    let model: AppModel
    let prepareCalendar: () -> Void
    let select: (String) -> Void
    @Environment(\.dynamicTypeSize) private var typeSize
    @Environment(\.horizontalSizeClass) private var sizeClass

    /// On the phone Lotti stands beside the title and speaks downwards: a
    /// bubble next to it would be a narrow column of eight lines.
    private var speaksDown: Bool { sizeClass != .regular }
    /// While it runs, and on its day already before it starts.
    private var follows: Bool {
        guard model.feature("mitlesen"), page.detail.course != nil else { return false }
        return page.phase == .live
            || (page.phase == .before && page.detail.sessionDate.prefix(10) == SessionPageData.isoDay(page.now))
    }
    private var showsLotti: Bool { page.course.summary != nil && !typeSize.isAccessibilitySize }
    /// With large type the buttons stand below each other.
    private var buttonRow: AnyLayout {
        typeSize.isAccessibilitySize ? AnyLayout(VStackLayout(spacing: 10)) : AnyLayout(HStackLayout(spacing: 10))
    }
    /// To prepare from, until the minutes are there.
    private var folder: Bool { model.hasSessionFolder && page.phase != .minutes && !page.itemNumbers.isEmpty }
    /// Before the meeting it is what one comes for, afterwards one of three.
    private var folderLeads: Bool { folder && page.phase != .past }

    private var folderButton: some View {
        Button { model.navigation.append(.sessionFolder(ksinr: page.detail.ksinr)) } label: {
            RatsLabel("Mappe", .folderOpen).frame(maxWidth: .infinity)
        }
        .accessibilityLabel("Sitzungsmappe")
        .accessibilityHint("Die ganze Sitzung als ein Dokument")
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            VStack(alignment: .leading, spacing: 6) {
                kicker
                // „Angelegenheiten" needs the whole width of the phone; Lotti
                // then stands one line lower.
                if hasLongWord { title }
                HStack(alignment: hasLongWord ? .top : .bottom, spacing: 8) {
                    VStack(alignment: .leading, spacing: 6) {
                        if !hasLongWord { title }
                        location
                    }
                    .frame(maxWidth: .infinity, alignment: .leading)
                    if speaksDown, showsLotti {
                        LottiSpriteView(animation: .explain)
                            .frame(width: 66, height: 66)
                            .accessibilityHidden(true)
                    }
                }
                if let summary = page.course.summary { sentence(summary).padding(.top, speaksDown ? 2 : 8) }
            }
            .padding(.horizontal, 18)

            if follows || folderLeads {
                buttonRow {
                    if follows {
                        Button { model.navigation.append(.followAlong(ksinr: page.detail.ksinr)) } label: {
                            RatsLabel("Mitlesen", .notebookPen).frame(maxWidth: .infinity)
                        }
                        .buttonStyle(PrimaryButtonStyle())
                        .accessibilityHint("Geht die Sitzung Punkt für Punkt mit")
                        if folderLeads { folderButton.buttonStyle(SecondaryButtonStyle()) }
                    } else {
                        folderButton.buttonStyle(PrimaryButtonStyle())
                    }
                }
                .frame(maxWidth: 480)
                .padding(.horizontal, 18)
            }
            actions.padding(.horizontal, 18)

            if page.course.stages.count > 1 || page.itemNumbers.count > 3 {
                VStack(alignment: .leading, spacing: 8) {
                    Rectangle().fill(RatsColor.boardBorder).frame(height: 1).padding(.horizontal, 18)
                    MonoKicker("Kurs der Sitzung", trailing: sizeClass == .regular ? page.counts : "\(page.course.publicCount) öffentlich").padding(.horizontal, 18)
                    CourseStrip(page: page, active: page.running,
                                select: select)
                }
            }
        }
        .padding(.vertical, 18)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(RatsColor.board)
        .clipShape(RoundedRectangle(cornerRadius: 20, style: .continuous))
        .overlay(RoundedRectangle(cornerRadius: 20, style: .continuous).stroke(RatsColor.boardBorder))
    }

    private var kicker: some View {
        HStack(spacing: 8) {
            Text(page.kicker.uppercased())
                .font(RatsFont.mono(11.5))
                .tracking(0.5)
                .foregroundStyle(RatsColor.muted)
                .fixedSize(horizontal: false, vertical: true)
            if page.phase == .live {
                Text("LIVE")
                    .font(RatsFont.mono(10, weight: .semibold))
                    .foregroundStyle(.white)
                    .padding(.horizontal, 7)
                    .padding(.vertical, 3)
                    .background(RatsColor.signalInk, in: Capsule())
            }
        }
    }

    private var title: some View {
        Text(Committee.short(page.detail.committee))
            .font(RatsFont.title(32))
            .foregroundStyle(RatsColor.text)
            .fixedSize(horizontal: false, vertical: true)
            .accessibilityLabel(page.detail.committee)
            .accessibilityAddTraits(.isHeader)
    }

    private var hasLongWord: Bool {
        Committee.short(page.detail.committee).split(separator: " ").contains { $0.count > 12 }
    }

    @ViewBuilder private var location: some View {
        if let location = page.detail.location, !location.isEmpty {
            Text(location)
                .font(RatsFont.body(14))
                .foregroundStyle(RatsColor.bodyText)
                .fixedSize(horizontal: false, vertical: true)
        }
    }

    private func sentence(_ text: String) -> some View {
        HStack(alignment: .top, spacing: 8) {
            if !speaksDown, showsLotti {
                LottiSpriteView(animation: .explain)
                    .frame(width: 54, height: 54)
                    .accessibilityHidden(true)
            }
            Text(text)
                .font(RatsFont.body(15))
                .foregroundStyle(RatsColor.bodyText)
                .lineSpacing(2)
                .fixedSize(horizontal: false, vertical: true)
                .padding(.horizontal, 14)
                .padding(.vertical, 11)
                .frame(maxWidth: .infinity, alignment: .leading)
                .background {
                    ZStack(alignment: speaksDown ? .topTrailing : .topLeading) {
                        Rectangle().fill(RatsColor.card).frame(width: 12, height: 12)
                            .rotationEffect(.degrees(45))
                            .offset(x: speaksDown ? -28 : -5, y: speaksDown ? -5 : 20)
                            .opacity(showsLotti ? 1 : 0)
                        RoundedRectangle(cornerRadius: 15, style: .continuous).fill(RatsColor.card)
                    }
                }
        }
    }

    private var actions: some View {
        // Three words side by side break in the middle on the phone.
        let crowded = speaksDown && !typeSize.isAccessibilitySize && (folder && !folderLeads || page.phase == .before && !follows)
        return buttonRow {
            if folder, !folderLeads { folderButton.buttonStyle(SecondaryButtonStyle()) }
            if page.phase == .before, !follows {
                Button(action: prepareCalendar) { RatsLabel("Kalender", .calendarPlus).frame(maxWidth: .infinity) }
                    .buttonStyle(SecondaryButtonStyle())
                    .accessibilityLabel("In den Kalender")
            }
            // The shared address is the page that reads without an account.
            if let link = model.router.universalLink(for: .sessions(ksinr: page.detail.ksinr, tops: [])) {
                ShareLink(item: link) {
                    if crowded {
                        RatsIcon(.share, size: 17)
                    } else {
                        RatsLabel("Teilen", .share).frame(maxWidth: .infinity)
                    }
                }
                .buttonStyle(SecondaryButtonStyle())
                .accessibilityLabel("Sitzung teilen")
            }
            if let raw = page.detail.url, let url = URL(string: raw) {
                Link(destination: url) {
                    HStack(spacing: 6) {
                        Text("Ratsinfo")
                        RatsIcon(.externalLink, size: 13)
                    }
                    .frame(maxWidth: .infinity)
                }
                .buttonStyle(SecondaryButtonStyle())
                .accessibilityLabel("Im Ratsinfosystem öffnen")
            }
        }
        .frame(maxWidth: 480)
    }
}

/// „Wichtig in dieser Sitzung": cards to swipe on the phone; where there is
/// room, one card with a line per item — three narrow columns would break
/// „Bäderbetriebsgesellschaft" in the middle of the word.
struct ImportantItems: View {
    let page: SessionPageData
    let open: (String) -> Void
    @Environment(\.horizontalSizeClass) private var sizeClass

    var body: some View {
        let numbers = page.important
        VStack(alignment: .leading, spacing: 10) {
            MonoKicker("Wichtig in dieser Sitzung", trailing: "\(numbers.count) von \(page.course.substantiveCount)")
            if sizeClass == .regular {
                VStack(spacing: 0) {
                    ForEach(numbers, id: \.self) { number in
                        if number != numbers.first { Divider().overlay(RatsColor.separator).padding(.leading, 64) }
                        Button { open(number) } label: { ImportantItemRow(page: page, number: number) }
                            .buttonStyle(RatsPlainButtonStyle())
                            .accessibilityHint("Öffnet den Punkt")
                    }
                }
                .background(RatsColor.card)
                .clipShape(RoundedRectangle(cornerRadius: 16, style: .continuous))
                .overlay(RoundedRectangle(cornerRadius: 16, style: .continuous).stroke(RatsColor.border))
            } else if numbers.count == 1 {
                card(numbers[0])
            } else {
                ScrollView(.horizontal, showsIndicators: false) {
                    HStack(alignment: .top, spacing: 10) {
                        ForEach(numbers, id: \.self) { number in
                            card(number).containerRelativeFrame(.horizontal) { width, _ in min(300, width * 0.8) }
                        }
                    }
                    .fixedSize(horizontal: false, vertical: true)
                    .scrollTargetLayout()
                }
                .scrollTargetBehavior(.viewAligned)
                .scrollClipDisabled()
            }
        }
    }

    private func card(_ number: String) -> some View {
        Button { open(number) } label: { ImportantItemCard(page: page, number: number) }
            .buttonStyle(RatsPlainButtonStyle())
            .accessibilityHint("Öffnet den Punkt")
    }
}

/// „Wie es weitergeht": the next session of the committee and when the
/// minutes are likely to come.
struct SessionFooter: View {
    let page: SessionPageData
    let model: AppModel

    var body: some View {
        if !rows.isEmpty {
            VStack(alignment: .leading, spacing: 12) {
                MonoKicker("Wie es weitergeht")
                ForEach(rows) { row in
                    if let ksinr = row.ksinr {
                        Button { model.navigation.append(.sessions(ksinr: ksinr, tops: [])) } label: { line(row) }
                            .buttonStyle(RatsPlainButtonStyle())
                    } else {
                        line(row)
                    }
                }
            }
            .ratsCard()
        }
    }

    private struct Row: Identifiable {
        let id: String
        let glyph: RatsGlyph
        let text: String
        var ksinr: Int?
    }

    private var rows: [Row] {
        var out: [Row] = []
        let time = { (raw: String?) in raw.map { ", \($0.prefix(5)) Uhr" } ?? "" }
        // Before the minutes the next date belongs to a flag, as on the web.
        let showsNext = page.phase == .minutes || model.feature("sitzung-vorbereitung")
        if showsNext, let next = page.course.nextSession {
            out.append(Row(id: "Nächste Sitzung", glyph: .calendarDays,
                           text: (RatsDate.short(next.sessionDate) ?? next.sessionDate) + time(next.sessionTime),
                           ksinr: next.ksinr))
        } else if showsNext, let next = page.course.nextScheduled {
            out.append(Row(id: "Nächste Sitzung", glyph: .calendarDays,
                           text: (RatsDate.short(next.sessionDate) ?? next.sessionDate) + time(next.sessionTime)))
        }
        if page.phase != .before, page.phase != .minutes, let estimate = page.course.protocolEstimate {
            let when = page.roughlyIn(estimate.expected).map { "Voraussichtlich \($0)" } ?? "Steht noch aus"
            out.append(Row(id: "Protokoll", glyph: .fileClock, text: when))
        }
        return out
    }

    private func line(_ row: Row) -> some View {
        HStack(spacing: 12) {
            RatsIcon(row.glyph, size: 16)
                .foregroundStyle(RatsColor.primary)
                .frame(width: 34, height: 34)
                .background(RatsColor.primary.opacity(0.1), in: RoundedRectangle(cornerRadius: 9, style: .continuous))
            VStack(alignment: .leading, spacing: 1) {
                Text(row.id).font(RatsFont.body(14, weight: .semibold)).foregroundStyle(RatsColor.text)
                Text(row.text).font(RatsFont.body(13.5)).foregroundStyle(RatsColor.secondary)
            }
            Spacer(minLength: 0)
            if row.ksinr != nil { RatsIcon(.chevronRight, size: 13).foregroundStyle(RatsColor.muted) }
        }
        .contentShape(Rectangle())
    }
}
