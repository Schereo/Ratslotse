import RatslotseAPI
import RatslotseDesign
import SwiftUI
import UIKit

/// The route of „Mitlesen"; without the flag the agenda of the session.
struct FollowAlongRouteView: View {
    let model: AppModel
    let ksinr: Int
    let item: String?

    var body: some View {
        if !model.featuresLoaded {
            RatsLoadingState(message: "Sitzung wird geladen …")
        } else if model.feature("mitlesen") {
            FollowAlongView(model: model, ksinr: ksinr, item: item)
        } else {
            SessionRouteView(model: model, ksinr: ksinr, tops: item.map { [$0] } ?? [])
        }
    }
}

/// „Mitlesen": the session item by item while it runs (flag `mitlesen`). In
/// the council the page follows the broadcast, in committees one sets the
/// pace — what applies works out `FollowAlong`. On the phone one column with
/// the own transcript right below the title; where there is room, the item on
/// the left and the writing beside it.
struct FollowAlongView: View {
    let model: AppModel
    let ksinr: Int
    /// Opens there instead of where one was — the way back to a transcript.
    let item: String?

    @State private var detail: SessionDetail?
    @State private var error: String?
    @State private var now = Date.now
    @State private var bookmark: FollowAlong.Bookmark
    /// The item pages already loaded, so that paging on does not wait.
    @State private var papers: [String: AgendaItemDetail] = [:]
    @State private var failed: Set<String> = []
    /// What one wrote down oneself, per item — colours the own course.
    @State private var own: [String: String] = [:]
    @State private var talks: [String: AskConversation] = [:]
    /// Someone is writing: the page stays put although the broadcast moves on.
    @State private var typing = false
    /// The keyboard takes half the display: course and paging make room for
    /// what one writes. Not with a keyboard of its own (iPad), hence measured
    /// and not taken from `typing`.
    @State private var keyboardUp = false
    @State private var barHeight: Double = 0
    /// Counts taps on the pencil: the column scrolls to the transcript.
    @State private var writeRequests = 0
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    init(model: AppModel, ksinr: Int, item: String?) {
        self.model = model
        self.ksinr = ksinr
        self.item = item
        _bookmark = State(initialValue: item.map { .init(active: $0, follow: false) } ?? Self.stored(ksinr))
    }

    var body: some View {
        GeometryReader { geometry in
            if let detail {
                let page = SessionPageData(detail: detail, now: now)
                let plan = FollowAlong(course: page.course)
                if plan.steps.isEmpty {
                    RatsEmptyState(title: "Noch keine Tagesordnung",
                                   message: "Sobald die Stadt sie veröffentlicht, kannst du hier mitlesen.",
                                   symbol: .calendarDays)
                        .padding(20)
                } else {
                    content(page, plan, wide: geometry.size.width >= SessionDetailView.splitWidth)
                }
            } else if let error {
                ErrorCard(message: error) { Task { await load() } }.padding(18)
            } else {
                RatsLoadingState(message: "Sitzung wird geladen …").padding(18)
            }
        }
        .background(RatsColor.page)
        .lottiPageTitle(detail.map { "Mitlesen: \(SessionDetailView.lottiTitle($0))" },
                        for: .followAlong(ksinr: ksinr, item: item), model: model)
        .task {
            await load()
            // Measurement `app-mitlesen` (kern/wirkung.py): the denominator.
            await model.reportUiEvent("app_follow_shown")
        }
        .task {
            while !Task.isCancelled {
                try? await Task.sleep(for: .seconds(20))
                now = .now
                if let detail, SessionPageData(detail: detail, now: now).hasNews { await load() }
            }
        }
        .task {
            for await note in NotificationCenter.default.notifications(named: UIResponder.keyboardWillShowNotification) {
                let frame = note.userInfo?[UIResponder.keyboardFrameEndUserInfoKey] as? CGRect
                withAnimation(RatsMotion.flow) { keyboardUp = (frame?.height ?? 0) > 150 }
            }
        }
        .task {
            for await _ in NotificationCenter.default.notifications(named: UIResponder.keyboardWillHideNotification) {
                withAnimation(RatsMotion.flow) { keyboardUp = false }
            }
        }
        .task(id: model.notesKey) { await loadOwn() }
        .onAppear { model.pageBarHeight = barHeight }
        .onDisappear {
            model.pageBarHeight = 0
            UIApplication.shared.isIdleTimerDisabled = false
        }
    }

    // MARK: The page

    @ViewBuilder
    private func content(_ page: SessionPageData, _ plan: FollowAlong, wide: Bool) -> some View {
        let place = place(page, plan)
        let step = plan.steps[place.index]
        VStack(spacing: 0) {
            head(page, plan, place, compact: keyboardUp)
            // The last step without an item leaves the side column empty.
            if wide, step.item != nil || place.index < plan.steps.count - 1 {
                HStack(alignment: .top, spacing: 0) {
                    column(step) { stepBody(step, page: page, plan: plan, place: place, writing: false) }
                    Divider().overlay(RatsColor.border)
                    column(step) { side(step, page: page, plan: plan, place: place) }
                        .frame(width: 400)
                }
            } else {
                column(step) { stepBody(step, page: page, plan: plan, place: place, writing: true) }
            }
        }
        .safeAreaInset(edge: .bottom, spacing: 0) {
            if !keyboardUp {
                bar(plan, place, wide: wide, writes: !wide && step.item.map { writes($0, page: page) } == true)
            }
        }
        .task(id: step.key) { await loadPapers(from: place.index, plan) }
        // What the page followed is kept, so that it stays there when the
        // broadcast ends.
        .onChange(of: place, initial: true) { _, place in
            if let followed = plan.followed(place), followed != bookmark { keep(followed) }
        }
        .onChange(of: place.broadcastIndex) { _, running in
            guard place.source == .broadcast, let running else { return }
            AccessibilityNotification.Announcement("Jetzt dran: \(plan.steps[running].label), \(plan.steps[running].title)").post()
        }
        // The display stays on while the session runs: nobody taps for ten
        // minutes while someone speaks.
        .onChange(of: page.phase == .live, initial: true) { _, live in
            UIApplication.shared.isIdleTimerDisabled = live
        }
    }

    private func place(_ page: SessionPageData, _ plan: FollowAlong) -> FollowAlong.Place {
        plan.place(bookmark, broadcast: page.running, over: page.detail.liveState?.finished == true)
    }

    /// A column of its own per step: the next one starts at its top.
    private func column(_ step: FollowAlong.Step, @ViewBuilder _ content: @escaping () -> some View) -> some View {
        ScrollViewReader { proxy in
            ScrollView {
                VStack(alignment: .leading, spacing: 18) { content() }
                    .frame(maxWidth: 760, alignment: .leading)
                    .padding(.horizontal, 20)
                    .padding(.top, 18)
                    // Lotti's button floats above the bar (`LottiPlacement`).
                    .padding(.bottom, 18 + LottiPlacement.pageInset)
                    .frame(maxWidth: .infinity)
            }
            .scrollDismissesKeyboard(.interactively)
            .onChange(of: writeRequests) { _, _ in
                withAnimation(RatsMotion.travel) { proxy.scrollTo(Self.writingID, anchor: .top) }
            }
            .environment(\.followScroll) { id in
                withAnimation(RatsMotion.travel) { proxy.scrollTo(id, anchor: .top) }
            }
        }
        .id(step.key)
        .transition(.opacity)
        .frame(maxWidth: .infinity)
    }

    // MARK: Head

    private func head(_ page: SessionPageData, _ plan: FollowAlong, _ place: FollowAlong.Place, compact: Bool) -> some View {
        let step = plan.steps[place.index]
        return VStack(alignment: .leading, spacing: 4) {
            HStack(alignment: .firstTextBaseline, spacing: 10) {
                Text(SessionDetailView.lottiTitle(page.detail).uppercased())
                    .font(RatsFont.mono(11))
                    .tracking(0.4)
                    .foregroundStyle(RatsColor.muted)
                    .lineLimit(1)
                    .minimumScaleFactor(0.8)
                Spacer(minLength: 0)
                Text("\(place.index + 1) von \(plan.steps.count)")
                    .font(RatsFont.mono(11, weight: .semibold))
                    .monospacedDigit()
                    .foregroundStyle(RatsColor.secondary)
                    .fixedSize()
                    .accessibilityLabel("Punkt \(place.index + 1) von \(plan.steps.count)")
            }
            .padding(.horizontal, 20)
            if !compact {
                CourseStrip(page: page, active: step.items.first ?? step.key, own: model.notesKey == nil ? [:] : own) { number in
                    if let target = plan.index(of: number) { go(to: target, plan, place) }
                }
            }
            let status = status(page, plan, place)
            if status != nil || compact {
                HStack(spacing: 12) {
                    if let status { status }
                    Spacer(minLength: 0)
                    if compact {
                        Button("Fertig") {
                            UIApplication.shared.sendAction(#selector(UIResponder.resignFirstResponder), to: nil, from: nil, for: nil)
                        }
                        .font(RatsFont.body(15, weight: .semibold))
                        .foregroundStyle(RatsColor.primary)
                        .frame(minHeight: 36)
                    }
                }
                .padding(.horizontal, 20)
            }
        }
        .padding(.top, 10)
        .padding(.bottom, 10)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(RatsColor.board)
        .overlay(alignment: .bottom) { Rectangle().fill(RatsColor.boardBorder).frame(height: 1) }
    }

    private func status(_ page: SessionPageData, _ plan: FollowAlong, _ place: FollowAlong.Place) -> AnyView? {
        switch place.source {
        case .broadcast:
            let ago = page.liveState.map { LiveStateText.agoText($0, now: now) } ?? ""
            return AnyView(HStack(spacing: 7) {
                Circle().fill(RatsColor.danger).frame(width: 7, height: 7)
                Text("Folgt der Übertragung" + (ago.isEmpty ? "" : ", Stand \(ago)"))
                    .font(RatsFont.body(13))
                    .foregroundStyle(RatsColor.bodyText)
            })
        case .paused:
            guard let running = place.broadcastIndex else { return nil }
            return AnyView(Button { go(to: running, plan, place) } label: {
                HStack(spacing: 7) {
                    Circle().fill(RatsColor.danger).frame(width: 7, height: 7)
                    Text("Zur Übertragung: \(plan.steps[running].label)")
                    RatsIcon(.arrowRight, size: 12)
                }
                .font(RatsFont.body(13.5, weight: .semibold))
                .foregroundStyle(RatsColor.primary)
                .padding(.horizontal, 13)
                .frame(minHeight: 36)
                .background(RatsColor.card, in: Capsule())
                .overlay(Capsule().strokeBorder(RatsColor.boardBorder))
                // Bigger to hit than to see.
                .padding(.vertical, 4)
                .contentShape(Rectangle())
            }
            .buttonStyle(RatsPlainButtonStyle()))
        case .over:
            return AnyView(Text("Die Sitzung ist vorbei.")
                .font(RatsFont.body(13)).foregroundStyle(RatsColor.bodyText))
        case .own:
            // Once, at the start; after that one knows.
            guard place.index == 0, page.phase == .live || page.phase == .before else { return nil }
            return AnyView(Text("Blättere mit, wenn die Sitzung weitergeht.")
                .font(RatsFont.body(13)).foregroundStyle(RatsColor.bodyText))
        }
    }

    // MARK: The item

    @ViewBuilder
    private func stepBody(_ step: FollowAlong.Step, page: SessionPageData, plan: FollowAlong,
                          place: FollowAlong.Place, writing: Bool) -> some View {
        let stage = page.course.stages[step.stage]
        VStack(alignment: .leading, spacing: 12) {
            Text("Etappe \(step.stage + 1) von \(page.course.stages.count) · \(step.stageName)")
                .font(RatsFont.body(13.5))
                .foregroundStyle(RatsColor.secondary)
                .fixedSize(horizontal: false, vertical: true)
            if step.isClosed {
                Text("Nichtöffentlicher Teil").font(RatsFont.title(28)).foregroundStyle(RatsColor.text)
                    .accessibilityAddTraits(.isHeader)
                ClosedStageCard(stage: stage)
            } else if let number = step.item {
                FollowItemHead(page: page, number: number, papers: papers[number],
                               speaker: place.source == .broadcast ? page.liveState.flatMap(LiveStateText.speakerText) : nil,
                               brief: writing)
            } else {
                formalities(step, page: page)
            }
        }
        if let number = step.item {
            if writing { writingCard(number, page: page).id(Self.writingID) }
            if let detail = papers[number] {
                AgendaItemPapers(model: model, detail: detail)
                if writing { ask(detail) }
            } else if failed.contains(number) {
                ErrorCard(message: "Die Unterlagen lassen sich gerade nicht laden.") {
                    Task { await loadPapers(from: place.index, plan) }
                }
            } else if page.item(number)?.formality != true {
                RatsLoadingState(message: "Unterlagen werden geladen …")
            }
        }
    }

    private func formalities(_ step: FollowAlong.Step, page: SessionPageData) -> some View {
        VStack(alignment: .leading, spacing: 12) {
            Text(step.label).font(RatsFont.title(38)).foregroundStyle(RatsColor.primary)
            Text(step.title).font(RatsFont.title(25)).foregroundStyle(RatsColor.text)
                .accessibilityAddTraits(.isHeader)
            VStack(alignment: .leading, spacing: 10) {
                ForEach(step.items, id: \.self) { number in
                    HStack(alignment: .firstTextBaseline, spacing: 12) {
                        Text(number).font(RatsFont.mono(12.5)).foregroundStyle(RatsColor.muted)
                            .frame(minWidth: 38, alignment: .leading)
                        Text(page.item(number)?.shortTitle ?? number)
                            .font(RatsFont.body(16)).foregroundStyle(RatsColor.bodyText)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                }
            }
        }
    }

    // MARK: Beside it

    @ViewBuilder
    private func side(_ step: FollowAlong.Step, page: SessionPageData, plan: FollowAlong, place: FollowAlong.Place) -> some View {
        if let number = step.item {
            writingCard(number, page: page, fieldHeight: 190)
            if let detail = papers[number] { ask(detail) }
        }
        upNext(plan, place)
    }

    private static let writingID = "writing"

    /// Writing needs the notes; formalities have nothing to write down.
    private func writes(_ number: String, page: SessionPageData) -> Bool {
        model.feature("notizen") && page.item(number)?.formality != true
    }

    @ViewBuilder
    private func writingCard(_ number: String, page: SessionPageData, fieldHeight: CGFloat = 110) -> some View {
        if writes(number, page: page) {
            if model.feature("mitschrieb") {
                TranscriptCard(model: model, ksinr: ksinr, itemNumber: number, fieldHeight: fieldHeight, typing: { typing = $0 }) { outcome in
                    if own[number] != outcome { own[number] = outcome }
                }
            } else {
                NoteCard(model: model, targetKind: "agenda_item", targetKey: "\(ksinr)|\(number)", wofuer: "Punkt",
                         title: page.item(number)?.shortTitle)
            }
        }
    }

    private func ask(_ detail: AgendaItemDetail) -> some View {
        FollowAsk(model: model, detail: detail, talk: talk(detail.item.itemNumber))
    }

    private func talk(_ number: String) -> AskConversation {
        if let talk = talks[number] { return talk }
        let talk = AskConversation()
        // Not while the view is being drawn.
        Task { if talks[number] == nil { talks[number] = talk } }
        return talk
    }

    @ViewBuilder
    private func upNext(_ plan: FollowAlong, _ place: FollowAlong.Place) -> some View {
        let next = Array(plan.steps.indices.dropFirst(place.index + 1).prefix(3))
        if !next.isEmpty {
            VStack(alignment: .leading, spacing: 4) {
                MonoKicker("Als Nächstes").padding(.bottom, 4)
                ForEach(next, id: \.self) { index in
                    if index != next.first { Divider().overlay(RatsColor.separator) }
                    Button { go(to: index, plan, place) } label: {
                        HStack(alignment: .firstTextBaseline, spacing: 12) {
                            Text(plan.steps[index].label)
                                .font(RatsFont.mono(12.5, weight: .semibold))
                                .foregroundStyle(RatsColor.primary)
                                .frame(minWidth: 48, alignment: .leading)
                            Text(plan.steps[index].title)
                                .font(RatsFont.body(14.5))
                                .foregroundStyle(RatsColor.text)
                                .lineLimit(2)
                            Spacer(minLength: 0)
                        }
                        .multilineTextAlignment(.leading)
                        .padding(.vertical, 8)
                        .contentShape(Rectangle())
                    }
                    .buttonStyle(RatsPlainButtonStyle())
                }
            }
            .padding(.horizontal, 4)
        }
    }

    // MARK: Back and on

    private func bar(_ plan: FollowAlong, _ place: FollowAlong.Place, wide: Bool, writes: Bool) -> some View {
        HStack(spacing: 10) {
            if place.index > 0 {
                let previous = plan.steps[place.index - 1]
                Button { go(to: place.index - 1, plan, place) } label: {
                    HStack(spacing: 8) {
                        RatsGlyphView(glyph: .back, color: RatsColor.text).frame(width: 18, height: 18)
                        if wide { Text(previous.label).font(RatsFont.body(15, weight: .semibold)) }
                    }
                    .foregroundStyle(RatsColor.text)
                    .frame(minWidth: 52, minHeight: 52)
                    .padding(.horizontal, wide ? 16 : 0)
                    .background(RatsColor.card, in: RoundedRectangle(cornerRadius: 14, style: .continuous))
                    .overlay(RoundedRectangle(cornerRadius: 14, style: .continuous).strokeBorder(RatsColor.border))
                }
                .buttonStyle(RatsPlainButtonStyle())
                .accessibilityLabel("Zurück zu \(previous.label), \(previous.title)")
            }
            if writes {
                // On the phone the title may push the transcript off the
                // display; from here it is one tap.
                Button { writeRequests += 1 } label: {
                    RatsIcon(.notebookPen, size: 18)
                        .foregroundStyle(RatsColor.primary)
                        .frame(width: 52, height: 52)
                        .background(RatsColor.primary.opacity(0.1), in: RoundedRectangle(cornerRadius: 14, style: .continuous))
                }
                .buttonStyle(RatsPlainButtonStyle())
                .accessibilityLabel("Zum Mitschrieb")
            }
            if wide || place.index == plan.steps.count - 1 { Spacer(minLength: 0) }
            if place.index < plan.steps.count - 1 {
                let next = plan.steps[place.index + 1]
                Button { go(to: place.index + 1, plan, place) } label: {
                    HStack(spacing: 12) {
                        VStack(alignment: .leading, spacing: 1) {
                            Text("Weiter").font(RatsFont.body(12)).opacity(0.85)
                            Text("\(next.label) · \(next.title)")
                                .font(RatsFont.body(15, weight: .semibold))
                                .lineLimit(1)
                        }
                        Spacer(minLength: 0)
                        RatsIcon(.arrowRight, size: 16)
                    }
                    .foregroundStyle(RatsColor.primaryText)
                    .padding(.horizontal, 16)
                    .frame(maxWidth: wide ? 480 : .infinity, minHeight: 52)
                    .background(RatsColor.primary, in: RoundedRectangle(cornerRadius: 14, style: .continuous))
                }
                .buttonStyle(RatsPlainButtonStyle())
                .accessibilityLabel("Weiter zu \(next.label), \(next.title)")
            }
        }
        .padding(.horizontal, 16)
        .padding(.vertical, 10)
        .frame(maxWidth: .infinity)
        .background(RatsColor.card)
        .overlay(alignment: .top) { Rectangle().fill(RatsColor.border).frame(height: 1) }
        .onGeometryChange(for: Double.self) { $0.size.height } action: { height in
            barHeight = height
            model.pageBarHeight = height
        }
    }

    private func go(to index: Int, _ plan: FollowAlong, _ place: FollowAlong.Place) {
        withAnimation(reduceMotion ? nil : RatsMotion.flow) { keep(plan.move(to: index, from: place)) }
    }

    // MARK: Keeping and loading

    private static func key(_ ksinr: Int) -> String { "ratslotse.mitlesen.\(ksinr)" }

    private static func stored(_ ksinr: Int) -> FollowAlong.Bookmark {
        UserDefaults.standard.data(forKey: key(ksinr))
            .flatMap { try? JSONDecoder().decode(FollowAlong.Bookmark.self, from: $0) } ?? .init()
    }

    private func keep(_ new: FollowAlong.Bookmark) {
        bookmark = new
        if let data = try? JSONEncoder().encode(new) { UserDefaults.standard.set(data, forKey: Self.key(ksinr)) }
    }

    private func load() async {
        do {
            var fresh: SessionDetail
#if DEBUG
            if ratsDebugValue("RATSLOTSE_DEBUG_SESSION_LIVE") == "1", let fixture = SessionDetailView.debugSessionLive(now: .now) {
                fresh = fixture
            } else {
                fresh = try await model.api.get("/api/council/session/\(ksinr)")
            }
#else
            fresh = try await model.api.get("/api/council/session/\(ksinr)")
#endif
            now = .now
            stayPut(before: fresh)
            detail = fresh
            error = nil
        } catch {
            // A session on screen does not give way to a missing connection.
            if detail == nil { self.error = error.localizedDescription }
        }
    }

    /// Whoever is writing or waiting for an answer stays at their item when
    /// the broadcast moves on; „Zur Übertragung" brings them back later.
    private func stayPut(before fresh: SessionDetail) {
        guard let detail else { return }
        let page = SessionPageData(detail: detail, now: now)
        let plan = FollowAlong(course: page.course)
        guard plan.steps.indices.contains(place(page, plan).index) else { return }
        let here = plan.steps[place(page, plan).index]
        let busy = typing || (here.item.flatMap { talks[$0]?.isBusy } ?? false)
        guard busy else { return }
        let next = SessionPageData(detail: fresh, now: now)
        let nextPlan = FollowAlong(course: next.course)
        let nextPlace = place(next, nextPlan)
        guard nextPlan.steps.indices.contains(nextPlace.index), nextPlan.steps[nextPlace.index].key != here.key else { return }
        keep(.init(active: here.key, follow: false))
    }

    /// The item on screen first, then the two after it: in a hall with a weak
    /// connection the next one should already be there.
    private func loadPapers(from index: Int, _ plan: FollowAlong) async {
        for step in plan.steps.dropFirst(index).prefix(3) {
            guard let number = step.item, papers[number] == nil, !Task.isCancelled else { continue }
            do {
                papers[number] = try await model.api.get("/api/council/session/\(ksinr)/item",
                                                         query: [URLQueryItem(name: "nr", value: number)])
                failed.remove(number)
            } catch {
                guard !Task.isCancelled else { return }
                failed.insert(number)
            }
        }
    }

    /// The outcomes from the own transcripts, once the notes are open.
    private func loadOwn() async {
        // Locked again (`AppModel.notesAutoLock`): what was read with the key goes with it.
        guard model.feature("mitschrieb"), let key = model.notesKey else { return own = [:] }
        guard let list: NoteList = try? await model.api.get(
            "/api/notes", query: [URLQueryItem(name: "target_kind", value: "agenda_item")]),
            model.notesKey == key else { return }
        let prefix = "\(ksinr)|"
        for note in list.notes where note.kind == NoteDraft.transcript && note.targetKey.hasPrefix(prefix) {
            let aad = NotesCrypto.aad(targetKind: note.targetKind, targetKey: note.targetKey, kind: note.kind)
            guard let plain = NotesCrypto.decrypt(iv: note.iv, ciphertext: note.ciphertext, dk: key, aad: aad),
                  let document = try? JSONDecoder().decode(NoteDocument.self, from: plain) else { continue }
            own[String(note.targetKey.dropFirst(prefix.count))] = document.outcome
        }
    }
}

/// Number, kind, title, applicant, why it matters, the short text — the item
/// that is up, readable across a table.
private struct FollowItemHead: View {
    let page: SessionPageData
    let number: String
    let papers: AgendaItemDetail?
    /// Who has the floor right now, from the broadcast.
    let speaker: String?
    /// On the phone the transcript follows right below: the tag says that it
    /// matters, the short text what it is about — one of the two is enough.
    let brief: Bool

    var body: some View {
        let item = page.item(number)
        let short = [papers?.item.socialText, papers?.item.summary, page.agendaItem(number)?.summary]
            .compactMap { $0 }.first { !$0.isEmpty }
        let entry = page.results[number]
        VStack(alignment: .leading, spacing: 10) {
            HStack(alignment: .firstTextBaseline, spacing: 10) {
                Text(number).font(RatsFont.title(38)).foregroundStyle(RatsColor.primary)
                    .fixedSize()
                if let kind = item?.typeLabel {
                    Text(kind).font(RatsFont.body(14)).foregroundStyle(RatsColor.secondary).lineLimit(1)
                }
                if item?.important == true { ItemTag(text: "Wichtig", color: RatsColor.primary, filled: true) }
                if page.agendaItem(number)?.isUrgent == true { ItemTag(text: "Dringlich", color: RatsColor.signalInk) }
            }
            .accessibilityElement(children: .combine)
            Text(item?.shortTitle ?? number)
                .font(RatsFont.title(brief ? 23 : 25))
                .foregroundStyle(RatsColor.text)
                .fixedSize(horizontal: false, vertical: true)
                .accessibilityAddTraits(.isHeader)
            if let applicant = item?.applicant {
                HStack(alignment: .firstTextBaseline, spacing: 7) {
                    Circle().fill(partyChipColor(applicant)).frame(width: 8, height: 8).offset(y: -1)
                    Text(applicant).font(RatsFont.body(15, weight: .medium)).foregroundStyle(RatsColor.secondary)
                }
            }
            if let speaker {
                HStack(spacing: 8) {
                    RatsIcon(.megaphone, size: 14).foregroundStyle(RatsColor.danger)
                    Text(speaker).font(RatsFont.body(15, weight: .medium)).foregroundStyle(RatsColor.text)
                }
            }
            if let entry {
                HStack(spacing: 8) {
                    OutcomeBadge(entry.outcome).fixedSize()
                    let note = [entry.vote.map(voteLabel), entry.provisional ? "vorläufig" : nil].compactMap { $0 }
                    if !note.isEmpty {
                        Text(note.joined(separator: " · ")).font(RatsFont.body(13)).foregroundStyle(RatsColor.secondary)
                    }
                }
            }
            if item?.important == true, let reason = item?.importantReason, !brief || short == nil {
                (Text("Wichtig: ").bold().foregroundColor(RatsColor.primary) + Text(reason))
                    .font(RatsFont.body(15)).foregroundStyle(RatsColor.bodyText)
                    .fixedSize(horizontal: false, vertical: true)
            }
            if let short {
                Text(short)
                    .font(RatsFont.body(16.5))
                    .foregroundStyle(RatsColor.bodyText)
                    .lineSpacing(2.5)
                    .fixedSize(horizontal: false, vertical: true)
            }
        }
    }
}

/// „Frag den Rat" to the item that is up; scrolls within its own column.
private struct FollowAsk: View {
    let model: AppModel
    let detail: AgendaItemDetail
    let talk: AskConversation
    @Environment(\.followScroll) private var scroll

    var body: some View {
        AskPanel(
            model: model,
            about: AgendaItemDetailView.askAbout(detail),
            placeholder: "Deine Frage zu diesem Punkt …",
            screen: .agendaItem(ksinr: detail.ksinr, itemNumber: detail.item.itemNumber),
            fallbackQuestions: AgendaItemDetailView.askFallback(detail),
            maxSuggestions: 3,
            conversation: talk,
            scroll: scroll
        )
    }
}

private struct FollowScrollKey: EnvironmentKey {
    static let defaultValue: @MainActor @Sendable (UUID) -> Void = { _ in }
}

private extension EnvironmentValues {
    var followScroll: @MainActor @Sendable (UUID) -> Void {
        get { self[FollowScrollKey.self] }
        set { self[FollowScrollKey.self] = newValue }
    }
}
