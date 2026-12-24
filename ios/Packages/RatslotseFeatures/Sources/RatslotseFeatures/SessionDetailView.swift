import EventKit
import RatslotseAPI
import RatslotseDesign
import SwiftUI

/// One session. On the phone the agenda is one page: the head on the board
/// with the course, what matters, then the items stage by stage. Where there
/// is room (iPad in landscape) the agenda stands on the left and the chosen
/// item beside it, like mail — preparing a session means going through forty
/// items, and going back to the list for each of them is not reading.
struct SessionDetailView: View {
    let model: AppModel
    let ksinr: Int
    /// Items a shared link or a notification points to.
    let tops: [String]
    /// The route the page was pushed with — for Lotti's page name.
    let route: AppRoute
    @State private var detail: SessionDetail?
    @State private var error: String?
    @State private var calendarDraft: CalendarDraft?
    @State private var previewAttachment: AgendaAttachment?
    @State private var now = Date.now
    /// The item beside the agenda; `nil` is the overview.
    @State private var selected: String?
    /// The item a tap on the course or in „Änderungen an der Tagesordnung"
    /// jumped to — marked like one from a shared link.
    @State private var jumped: String?

    /// From here on agenda and item fit side by side.
    static let splitWidth: CGFloat = 860
    private static let listTitle = "Tagesordnung"

    init(model: AppModel, ksinr: Int, tops: [String], route: AppRoute, selected: String? = nil) {
        self.model = model
        self.ksinr = ksinr
        self.tops = tops
        self.route = route
        _selected = State(initialValue: selected)
    }

    /// „Rat · Mo., 12. Okt." — the committee alone would be called the same
    /// for each of its sessions.
    static func lottiTitle(_ detail: SessionDetail) -> String {
        [detail.committee, RatsDate.weekday(detail.sessionDate)].compactMap { $0 }.joined(separator: " · ")
    }

    var body: some View {
        GeometryReader { geometry in
            if let detail {
                let page = SessionPageData(detail: detail, now: now)
                if geometry.size.width >= Self.splitWidth, itemPages {
                    split(page, width: geometry.size.width)
                } else if let selected, itemPages {
                    // Turned upright with an item open: the item stays.
                    narrowItem(selected)
                } else {
                    single(page)
                }
            } else {
                ScrollView {
                    Group {
                        if let error {
                            ErrorCard(message: error) { Task { await load() } }
                        } else {
                            RatsLoadingState(message: "Sitzung wird geladen …")
                        }
                    }
                    .frame(maxWidth: 760, minHeight: 260)
                    .padding(18)
                    .frame(maxWidth: .infinity)
                }
            }
        }
        .background(RatsColor.page)
        .navigationTitle("Sitzung")
        .lottiPageTitle(detail.map(Self.lottiTitle), for: route, model: model)
        .navigationBarTitleDisplayMode(.inline)
        .task {
            await load()
            await model.reportBadgeEvent("sitzung")
            // Measurement `app-sitzung` (kern/wirkung.py): the denominator.
            await model.reportUiEvent("app_session_shown")
        }
        .task {
            // While the broadcast delivers a fresh state, the agenda fetches it
            // every 20 s — the running item then moves on by itself.
            while !Task.isCancelled {
                let live = detail?.liveState.map { LiveStateText.isFresh($0, now: .now) } ?? false
                try? await Task.sleep(for: .seconds(live ? 20 : 60))
                now = .now
                if let state = detail?.liveState, LiveStateText.isFresh(state, now: now) { await load() }
            }
        }
        .sheet(item: $calendarDraft) { draft in CalendarEditSheet(draft: draft, isPresented: Binding(
            get: { calendarDraft != nil }, set: { if !$0 { calendarDraft = nil } }
        )) }
        .sheet(item: $previewAttachment) { attachment in
            CouncilAttachmentPreview(agendaAttachment: attachment)
        }
    }

    /// Items have pages of their own (flag `punkt-seite`); without it the
    /// agenda is the page, and a row carries its documents itself.
    private var itemPages: Bool { model.feature("punkt-seite") }

    // MARK: Phone

    private func single(_ page: SessionPageData) -> some View {
        // Read here, not in the lazy rows: those are not drawn again when
        // only this changes.
        let marked = jumped
        return ScrollViewReader { proxy in
            ScrollView {
                LazyVStack(alignment: .leading, spacing: 0, pinnedViews: [.sectionHeaders]) {
                    overview(page, open: { jump(to: $0, page: page, proxy: proxy) }, openImportant: { number in
                        if let target = target(number, page: page) { follow(target) }
                        else { jump(to: number, page: page, proxy: proxy) }
                    })
                        .padding(.bottom, 14)
                    if !page.course.stages.isEmpty { agendaTitle(page) }
                    ForEach(Array(page.course.stages.enumerated()), id: \.offset) { _, stage in
                        Section {
                            stageRows(stage, page: page, marked: marked)
                                .padding(.bottom, 16)
                        } header: {
                            // Without course data there is one stage, and it
                            // is called like the list.
                            if stage.name != Self.listTitle { StageBand(stage: stage) }
                        }
                    }
                    SessionFooter(page: page, model: model)
                        .padding(.top, 6)
                }
                .frame(maxWidth: 760, alignment: .leading)
                .padding(18)
                .frame(maxWidth: .infinity)
            }
            .onAppear { arrive(page, proxy: proxy) }
        }
    }

    private func agendaTitle(_ page: SessionPageData) -> some View {
        VStack(alignment: .leading, spacing: 4) {
            Text(Self.listTitle)
                .font(RatsFont.title(24))
                .foregroundStyle(RatsColor.text)
                .accessibilityAddTraits(.isHeader)
            if let note = resultNote(page) {
                Text(note)
                    .font(RatsFont.body(13))
                    .foregroundStyle(RatsColor.secondary)
                    .fixedSize(horizontal: false, vertical: true)
            }
        }
        .padding(.top, 6)
        .padding(.bottom, page.course.stages.first?.name == Self.listTitle ? 12 : 4)
    }

    /// Once per page: where the results come from.
    private func resultNote(_ page: SessionPageData) -> String? {
        page.results.hasProvisional
            ? "Vorläufige Ergebnisse aus der Übertragung, ohne Gewähr. Das amtliche Protokoll folgt."
            : nil
    }

    @ViewBuilder
    private func stageRows(_ stage: SessionCourse.Stage, page: SessionPageData, marked: String?) -> some View {
        if stage.isClosed {
            ClosedStageCard(stage: stage)
        } else {
            VStack(spacing: 0) {
                ForEach(Array(stage.cells.enumerated()), id: \.offset) { index, cell in
                    if index > 0 { Divider().overlay(RatsColor.separator).padding(.leading, 62) }
                    if cell.items.count > 1 {
                        FormalitiesRow(page: page, cell: cell, isFirst: index == 0, isLast: index == stage.cells.count - 1) {
                            previewAttachment = $0
                        }
                            .id(cell.items[0])
                    } else if let number = cell.items.first {
                        row(number, page: page, isFirst: index == 0, isLast: index == stage.cells.count - 1,
                            marked: number == marked)
                    }
                }
            }
            .background(RatsColor.card)
            .clipShape(RoundedRectangle(cornerRadius: 16, style: .continuous))
            .overlay(RoundedRectangle(cornerRadius: 16, style: .continuous).stroke(RatsColor.border))
        }
    }

    @ViewBuilder
    private func row(_ number: String, page: SessionPageData, isFirst: Bool, isLast: Bool, marked: Bool) -> some View {
        let target = target(number, page: page)
        let content = AgendaItemRow(
            page: page, number: number, isFirst: isFirst, isLast: isLast,
            highlighted: marked, leads: target != nil,
            openAttachment: { previewAttachment = $0 })
        Group {
            if let target {
                Button { follow(target) } label: { content }
                    .buttonStyle(RatsPlainButtonStyle())
                    .accessibilityHint("Öffnet den Punkt")
            } else {
                content.accessibilityElement(children: .contain)
            }
        }
        .contextMenu {
            if let link = model.router.universalLink(for: .sessions(ksinr: ksinr, tops: [number])) {
                ShareLink(item: link) { RatsLabel("Punkt teilen", .share) }
            }
        }
        .id(number)
    }

    /// Where a row leads: its own page, else the decision from the minutes.
    /// Announcements and question time lead nowhere and do not look like it.
    private func target(_ number: String, page: SessionPageData) -> AppRoute? {
        if itemPages, page.item(number)?.ownPage == true { return .agendaItem(ksinr: ksinr, item: number) }
        return page.results[number]?.decisionID.map { .decision(id: $0) }
    }

    private func follow(_ target: AppRoute) {
        reportItemOpened()
        model.navigation.append(target)
    }

    private func reportItemOpened() {
        Task { await model.reportUiEvent("app_session_item") }
    }

    // MARK: iPad

    private func split(_ page: SessionPageData, width: CGFloat) -> some View {
        HStack(spacing: 0) {
            agendaColumn(page)
                .frame(width: min(400, max(320, width * 0.36)))
            Divider().overlay(RatsColor.border)
            Group {
                if let selected {
                    AgendaItemDetailView(model: model, ksinr: ksinr, itemNumber: selected)
                        .id(selected)
                } else {
                    ScrollView {
                        VStack(alignment: .leading, spacing: 18) {
                            overview(page, open: choose, openImportant: choose)
                            if let note = resultNote(page) {
                                Text(note)
                                    .font(RatsFont.body(13))
                                    .foregroundStyle(RatsColor.secondary)
                                    .fixedSize(horizontal: false, vertical: true)
                            }
                            SessionFooter(page: page, model: model)
                        }
                        .frame(maxWidth: 820, alignment: .leading)
                        .padding(22)
                        .frame(maxWidth: .infinity)
                    }
                }
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity)
        }
        .onAppear { arrive(page, proxy: nil) }
    }

    private func agendaColumn(_ page: SessionPageData) -> some View {
        ScrollViewReader { proxy in
            ScrollView {
                LazyVStack(alignment: .leading, spacing: 0, pinnedViews: [.sectionHeaders]) {
                    overviewRow(page)
                    ForEach(Array(page.course.stages.enumerated()), id: \.offset) { _, stage in
                        Section {
                            if stage.isClosed {
                                Text(stage.range)
                                    .font(RatsFont.mono(12))
                                    .foregroundStyle(RatsColor.muted)
                                    .padding(.horizontal, 10)
                                    .padding(.bottom, 14)
                            } else {
                                ForEach(Array(stage.cells.enumerated()), id: \.element.items.first) { index, cell in
                                    if cell.items.count > 1 {
                                        FormalitiesRow(page: page, cell: cell, isFirst: index == 0, isLast: index == stage.cells.count - 1,
                                                       compact: true) { previewAttachment = $0 }
                                    } else if let number = cell.items.first {
                                        chooser(number, page: page, isFirst: index == 0, isLast: index == stage.cells.count - 1)
                                    }
                                }
                            }
                        } header: {
                            StageBand(stage: stage, compact: true).padding(.horizontal, 10)
                        }
                    }
                }
                .padding(.horizontal, 10)
                .padding(.vertical, 12)
            }
            .onChange(of: selected, initial: true) { _, number in
                guard let number else { return }
                withAnimation(RatsMotion.travel) { proxy.scrollTo(String?.some(number)) }
            }
        }
        .background(RatsColor.page)
    }

    private func overviewRow(_ page: SessionPageData) -> some View {
        Button { selected = nil } label: {
            HStack(spacing: 10) {
                RatsIcon(Committee.glyph(page.detail.committee), size: 15)
                    .foregroundStyle(selected == nil ? RatsColor.primaryText : RatsColor.primary)
                    .frame(width: 32, height: 32)
                    .background(selected == nil ? RatsColor.primary : RatsColor.primary.opacity(0.1),
                                in: RoundedRectangle(cornerRadius: 9, style: .continuous))
                VStack(alignment: .leading, spacing: 1) {
                    Text("Überblick").font(RatsFont.body(15, weight: .semibold)).foregroundStyle(RatsColor.text)
                    Text(Self.lottiTitle(page.detail))
                        .font(RatsFont.body(12)).foregroundStyle(RatsColor.secondary).lineLimit(1)
                }
                Spacer(minLength: 0)
            }
            .padding(10)
            .background(selected == nil ? RatsColor.primary.opacity(0.1) : Color.clear,
                        in: RoundedRectangle(cornerRadius: 12, style: .continuous))
            .contentShape(Rectangle())
        }
        .buttonStyle(RatsPlainButtonStyle())
        .accessibilityAddTraits(selected == nil ? .isSelected : [])
    }

    private func chooser(_ number: String, page: SessionPageData, isFirst: Bool, isLast: Bool) -> some View {
        Button { choose(number) } label: {
            AgendaItemRow(page: page, number: number, isFirst: isFirst, isLast: isLast,
                          highlighted: selected == number, compact: true)
                .clipShape(RoundedRectangle(cornerRadius: 12, style: .continuous))
        }
        .buttonStyle(RatsPlainButtonStyle())
        .accessibilityAddTraits(selected == number ? .isSelected : [])
    }

    private func choose(_ number: String) {
        if selected != number { reportItemOpened() }
        selected = number
    }

    private func narrowItem(_ number: String) -> some View {
        VStack(spacing: 0) {
            Button { selected = nil } label: {
                HStack(spacing: 6) {
                    RatsIcon(.listOrdered, size: 14)
                    Text("Ganze Tagesordnung").font(RatsFont.body(14, weight: .medium))
                    Spacer(minLength: 0)
                }
                .foregroundStyle(RatsColor.primary)
                .padding(.horizontal, 20)
                .frame(minHeight: 44)
                .contentShape(Rectangle())
            }
            .buttonStyle(RatsPlainButtonStyle())
            Divider().overlay(RatsColor.separator)
            AgendaItemDetailView(model: model, ksinr: ksinr, itemNumber: number).id(number)
        }
    }

    // MARK: Overview

    @ViewBuilder
    private func overview(_ page: SessionPageData, open: @escaping (String) -> Void,
                          openImportant: @escaping (String) -> Void) -> some View {
        VStack(alignment: .leading, spacing: 18) {
            SessionHead(page: page, model: model, prepareCalendar: { prepareCalendar(page.detail) }, select: open)
            if let number = page.running, let state = page.liveState {
                RunningItemCard(page: page, number: number, state: state, now: now, open: openImportant)
            }
            if !page.important.isEmpty {
                ImportantItems(page: page, open: openImportant)
            }
            if showsChanges(page), let changes = page.detail.agendaChanges {
                // Each line leads to its item, like on the web; new
                // attachments open the preview.
                AgendaChangesPanel(
                    changes: changes,
                    jumpable: Set(page.itemNumbers),
                    onJump: { top in
                        Task { await model.reportUiEvent("agenda_change_jump") }
                        open(top)
                    },
                    openAttachment: { attachment in
                        Task { await model.reportUiEvent("agenda_change_attachment") }
                        previewAttachment = attachment
                    }
                )
                .ratsCard()
                // Measurement `aenderungen-verlinkt` (kern/wirkung.py): the denominator.
                .task { await model.reportUiEvent("agenda_changes_shown") }
            }
        }
    }

    private func showsChanges(_ page: SessionPageData) -> Bool {
        page.detail.agendaChanges?.isEmpty == false
            && page.detail.sessionDate.prefix(10) >= SessionPageData.isoDay(now)
    }

    /// In two steps: the list builds its stages only when they come into
    /// view, and the row of a stage that is not built yet cannot be found.
    private func jump(to number: String, page: SessionPageData, proxy: ScrollViewProxy) {
        jumped = number
        guard let stage = page.course.stages.firstIndex(where: { $0.itemNumbers.contains(number) }) else { return }
        // A folded item („Ö 1–3 Formalien") stands under the first one's number.
        let row = page.course.stages[stage].cells.first { $0.items.contains(number) }?.items.first ?? number
        withAnimation(RatsMotion.travel) { proxy.scrollTo(stage, anchor: .top) }
        Task {
            try? await Task.sleep(for: .milliseconds(350))
            withAnimation(RatsMotion.travel) { proxy.scrollTo(row, anchor: .center) }
        }
    }

    /// A shared link names its item: on the phone the page scrolls there, on
    /// the iPad the item is open.
    private func arrive(_ page: SessionPageData, proxy: ScrollViewProxy?) {
        var wanted = tops.first
#if DEBUG
        // Visual QA of the jump without tapping: the Behandlungsart line.
        if ratsDebugValue("RATSLOTSE_DEBUG_SESSION_CHANGES") == "sprung" { wanted = "Ö 9" }
#endif
        guard jumped == nil, let number = wanted, page.itemNumbers.contains(number) else { return }
        jumped = number
        if let proxy {
            Task {
                try? await Task.sleep(for: .milliseconds(350))
                jump(to: number, page: page, proxy: proxy)
            }
        } else if selected == nil {
            selected = number
        }
    }

    private func load() async {
#if DEBUG
        if ["1", "sprung"].contains(ratsDebugValue("RATSLOTSE_DEBUG_SESSION_CHANGES")),
           let fixture = Self.debugSessionWithChanges() {
            detail = fixture
            error = nil
            return
        }
        if ratsDebugValue("RATSLOTSE_DEBUG_SESSION_LIVE") == "1",
           let fixture = Self.debugSessionLive(now: now) {
            detail = fixture
            error = nil
            return
        }
#endif
        do {
            detail = try await model.api.get("/api/council/session/\(ksinr)")
            error = nil
        } catch { self.error = error.localizedDescription }
    }

#if DEBUG
    private static func debugSessionWithChanges() -> SessionDetail? {
        let raw = #"""
        {
          "ksinr": 42,
          "committee": "Verkehrsausschuss",
          "session_date": "2099-09-03",
          "session_time": "17:00",
          "location": "Alte Fleiwa, Industriestraße 1d, Sitzungssaal 1/2",
          "agenda_items": [
            {"item_number":"Ö 4","title":"Radverkehrskonzept für Oldenburg","is_public":1,"summary":"Der Ausschuss berät die nächsten Schritte für sichere Radverbindungen.","template_number":"25/0412","anlagen":[{"label":"Antrag der Fraktion (PDF)","url":"https://ratslotse.de"}]},
            {"item_number":"Ö 7","title":"Sichere Querung an der Cloppenburger Straße","is_public":1,"summary":null,"dringlich":true,"anlagen":[]},
            {"item_number":"Ö 9","title":"Tempo 30 vor allen Grundschulen (SPD-Fraktion vom 01.08.2026) - Bericht","is_public":1,"summary":null,"anlagen":[]}
          ],
          "decisions": [],
          "has_protocol": false,
          "url": "https://ratslotse.de",
          "agenda_changes": [{
            "changed_at": "2026-08-30T12:15:00+02:00",
            "satz": "Ein Punkt ist neu, bei einem Punkt hat sich die Behandlungsart geändert und die Anlagen zu einem Punkt haben sich geändert.",
            "zeilen": [
              {"art":"new","label":"Neu · TOP Ö 7","title":"Sichere Querung an der Cloppenburger Straße","nichtoeffentlich":false,"detail":null,"top":"Ö 7","anlagen":[]},
              {"art":"changed","label":"Behandlungsart geändert · TOP Ö 9","title":"Tempo 30 vor allen Grundschulen (SPD-Fraktion vom 01.08.2026)","nichtoeffentlich":false,"detail":"Beschlussantrag → Bericht","top":"Ö 9","anlagen":[]},
              {"art":"attachments","label":"Neue Anlage · TOP Ö 4","title":"Radverkehrskonzept für Oldenburg","nichtoeffentlich":false,"detail":null,"top":"Ö 4","anlagen":[{"label":"Antrag der Fraktion (PDF)","url":"https://ratslotse.de"}]}
            ]
          }, {
            "changed_at": "2026-08-28T09:30:00+02:00",
            "satz": "Ein Punkt wurde entfernt.",
            "zeilen": [
              {"art":"removed","label":"Entfernt · TOP Ö 3","title":"Bericht der Verwaltung","nichtoeffentlich":false,"detail":null,"top":null,"anlagen":[]}
            ]
          }]
        }
        """#
        return try? JSONDecoder().decode(SessionDetail.self, from: Data(raw.utf8))
    }

    /// Eine laufende Ratssitzung mit Übertragungsstand: TOP 9.3 läuft, eine
    /// Rednerin hat das Wort — für Screenshots der Hervorhebung.
    private static func debugSessionLive(now: Date) -> SessionDetail? {
        let iso = ISO8601DateFormatter()
        let raw = #"""
        {
          "ksinr": 4702,
          "committee": "Rat",
          "session_date": "2099-09-07",
          "session_time": "18:00",
          "location": "Kulturzentrum PFL, Peterstraße 3, Vortragssaal",
          "agenda_items": [
            {"item_number":"Ö 9","title":"Anträge der Fraktionen","is_public":1,"anlagen":[]},
            {"item_number":"Ö 9.1","title":"Antrag: Nachtbuslinie für Eversten und Bloherfelde","is_public":1,"summary":"Die SPD-Fraktion beantragt eine Nachtbuslinie am Wochenende.","anlagen":[]},
            {"item_number":"Ö 9.2","title":"Antrag: Trinkwasserspender in der Innenstadt","is_public":1,"anlagen":[]},
            {"item_number":"Ö 9.3","title":"Radverkehrskonzept: Achse Alexanderstraße","is_public":1,"summary":"Der Rat entscheidet über den ersten Bauabschnitt der Radachse zwischen Pferdemarkt und Ofenerdiek.","template_number":"26/0412","anlagen":[]},
            {"item_number":"Ö 9.4","title":"Veränderungssperre Nr. 118 – Alexandersfeld","is_public":1,"anlagen":[]},
            {"item_number":"Ö 10","title":"Anfragen und Anregungen","is_public":1,"anlagen":[]}
          ],
          "decisions": [],
          "has_protocol": false,
          "url": "https://ratslotse.de",
          "live_state": {
            "item_number": "9.3", "item_title": "Radverkehrskonzept: Achse Alexanderstraße", "block_start": null,
            "phase": "aussprache", "speaker": "Susanne Drügemöller", "party": "Bündnis 90/Die Grünen",
            "since": "\#(iso.string(from: now.addingTimeInterval(-9 * 60)))",
            "as_of": "\#(iso.string(from: now.addingTimeInterval(-2 * 60)))",
            "updated_at": "\#(iso.string(from: now.addingTimeInterval(-100)))",
            "finished": false
          }
        }
        """#
        return try? JSONDecoder().decode(SessionDetail.self, from: Data(raw.utf8))
    }
#endif

    private func prepareCalendar(_ detail: SessionDetail) {
        Task {
            let store = EKEventStore()
            guard (try? await store.requestFullAccessToEvents()) == true else {
                model.alertMessage = calendarAccessDeniedMessage
                return
            }
            // Oldenburger Ortszeit, nicht die des Geräts (SessionClock).
            let start = SessionClock.start(day: detail.sessionDate, time: detail.sessionTime) ?? .now
            calendarDraft = CalendarDraft(
                title: Committee.short(detail.committee),
                start: start,
                end: start.addingTimeInterval(3 * 3600),
                location: detail.location,
                notes: model.router.universalLink(for: .sessions(ksinr: ksinr, tops: []))?.absoluteString ?? detail.url
            )
        }
    }
}
