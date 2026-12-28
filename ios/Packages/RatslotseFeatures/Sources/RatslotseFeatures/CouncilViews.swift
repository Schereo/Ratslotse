import EventKit
import EventKitUI
import Foundation
import QuickLook
import RatslotseAPI
import RatslotseDesign
import SwiftUI

enum CouncilBrowserCacheKey: String, Sendable {
    case decisions
    case sessions
    case map
    case filters
}

struct CouncilFilterSnapshot: Codable, Sendable {
    let committees: [String]
    let fields: [PolicyFieldOption]
    let parties: [PartyOption]
    let districts: [DistrictOption]
}

actor CouncilBrowserCache {
    static let shared = CouncilBrowserCache()

    private let directory: URL
    private let decoder = JSONDecoder()
    private let encoder = JSONEncoder()

    init(directory: URL? = nil) {
        if let directory {
            self.directory = directory
        } else {
            let base = FileManager.default.urls(for: .cachesDirectory, in: .userDomainMask).first
                ?? FileManager.default.temporaryDirectory
            self.directory = base.appendingPathComponent("RatslotseCouncil", isDirectory: true)
        }
    }

    func load<Value: Decodable & Sendable>(_ key: CouncilBrowserCacheKey) -> Value? {
        guard let data = try? Data(contentsOf: fileURL(for: key)) else { return nil }
        return try? decoder.decode(Value.self, from: data)
    }

    func store<Value: Encodable & Sendable>(_ value: Value, for key: CouncilBrowserCacheKey) {
        guard let data = try? encoder.encode(value) else { return }
        try? FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
        try? data.write(to: fileURL(for: key), options: .atomic)
    }

    private func fileURL(for key: CouncilBrowserCacheKey) -> URL {
        directory.appendingPathComponent("\(key.rawValue).json", isDirectory: false)
    }
}

struct CouncilBrowserView: View {
    @Bindable var model: AppModel
    @Environment(\.horizontalSizeClass) private var horizontalSizeClass
    @State private var query = ""
    @State private var outcome = ""
    @State private var committee = ""
    @State private var policyField = ""
    @State private var party = ""
    @State private var district = ""
    @State private var location = ""
    @State private var locationName = ""
    @State private var sort = "date_desc"
    @State private var sessionScope = "upcoming"
    @State private var includeSubvotes = false
    @State private var hasDateFrom = false
    @State private var hasDateTo = false
    @State private var dateFrom = Date()
    @State private var dateTo = Date()
    @State private var page = 0
    @State private var committees: [String] = []
    @State private var fields: [PolicyFieldOption] = []
    @State private var parties: [PartyOption] = []
    @State private var districts: [DistrictOption] = []
    @State private var decisions: [DecisionSummary] = []
    @State private var sessions: [CouncilSession] = []
    @State private var mapPoints: [CouncilMapPoint] = []
    @State private var total = 0
    @State private var isLoading = false
    @State private var error: String?
    @State private var showsFilters = ProcessInfo.processInfo.environment["RATSLOTSE_DEBUG_COUNCIL_FILTER"] == "1"
    @State private var calendarDraft: CalendarDraft?
    @State private var showCalendarSubscription = false

    private let pageSize = 50
    /// Nur der erste Bildschirm läuft gestaffelt ein. Zeilen, die beim
    /// Scrollen nachkommen, stehen sofort — ein Versatz dort läse sich als
    /// Nachhinken, nicht als Auftritt.
    private let staggeredRows = 8

    var body: some View {
        VStack(spacing: 0) {
            HStack(alignment: .center, spacing: 12) {
                VStack(alignment: .leading, spacing: 2) {
                    Text("Im Rat stöbern")
                        .font(RatsFont.title(24))
                    Text("Beschlüsse, Sitzungen und Orte")
                        .font(RatsFont.body(12))
                        .foregroundStyle(RatsColor.secondary)
                }
                Spacer(minLength: 0)
                // Das Kalender-Abo dort, wo man gerade auf Termine schaut —
                // nur im Sitzungen-Abschnitt, neben Beschlüssen wäre es ein
                // Rätsel.
                if model.councilSection == .sessions {
                    Button { showCalendarSubscription = true } label: {
                        RatsGlyphView(glyph: .calendarPlus, color: RatsColor.bodyText)
                            .frame(width: 19, height: 19)
                            .frame(width: 40, height: 40)
                            .background(RatsColor.card)
                            .overlay(Circle().stroke(RatsColor.border))
                            .clipShape(Circle())
                    }
                    .buttonStyle(RatsPlainButtonStyle())
                    .accessibilityLabel("Im Kalender abonnieren")
                    .transition(.scale(scale: 0.8).combined(with: .opacity))
                }
                // Als Route, nicht als eingebettete Ansicht: Nur was auf dem
                // Stapel liegt, bekommt Kopfzeile, Zurück-Geste und Lottis
                // Knopf mit dem richtigen Seitenkontext (bis 10/2026 hätte
                // Lotti hier die Beschlussliste darunter erklärt).
                NavigationLink(value: AppRoute.saved) {
                    RatsGlyphView(glyph: .saved, color: RatsColor.bodyText)
                        .frame(width: 19, height: 19)
                        .frame(width: 40, height: 40)
                        .background(RatsColor.card)
                        .overlay(Circle().stroke(RatsColor.border))
                        .clipShape(Circle())
                }
                .accessibilityLabel("Merkliste")
            }
            .animation(.easeOut(duration: 0.18), value: model.councilSection)
            .sheet(isPresented: $showCalendarSubscription) {
                CalendarSubscriptionSheet(model: model)
            }
            .foregroundStyle(RatsColor.text)
            .padding(.horizontal, 18)
            .padding(.top, 16)
            .padding(.bottom, 4)

            if horizontalSizeClass != .regular {
                RatsSegmentedControl(
                    selection: $model.councilSection,
                    options: CouncilSection.allCases,
                    label: \.rawValue
                )
                .padding(.horizontal, 18)
                .padding(.vertical, 12)
            }

            if model.councilSection != .map {
                councilSearchControls
                    .padding(.horizontal, 13)
                    .frame(height: 44)
                    .background(RatsColor.card)
                    .overlay(RoundedRectangle(cornerRadius: 12).stroke(RatsColor.border))
                    .clipShape(RoundedRectangle(cornerRadius: 12))
                    .padding(.horizontal, 18)
                    .padding(.top, horizontalSizeClass == .regular ? 12 : 0)
                    .padding(.bottom, 10)
            }

            if model.councilSection == .decisions {
                ScrollView(.horizontal, showsIndicators: false) {
                    HStack(spacing: 7) {
                        FilterChip(label: "Alle", selected: outcome.isEmpty) { outcome = "" }
                        FilterChip(label: "Angenommen", selected: outcome == "accepted") { outcome = "accepted" }
                        FilterChip(label: "Abgelehnt", selected: outcome == "rejected") { outcome = "rejected" }
                        FilterChip(label: "Vertagt", selected: outcome == "postponed") { outcome = "postponed" }
                        if !location.isEmpty {
                            FilterChip(label: "Ort: \(locationName.isEmpty ? location : locationName)", selected: true) {
                                location = ""
                                locationName = ""
                                page = 0
                                Task { await load() }
                            }
                        }
                    }
                    .padding(.horizontal, 18)
                    .padding(.bottom, 9)
                }
            }

            if model.councilSection != .map {
                ScrollView(.horizontal, showsIndicators: false) {
                    HStack(spacing: 7) {
                        if model.councilSection == .decisions {
                            CouncilQuickFilterMenu(
                                title: "Thema",
                                glyph: .tag,
                                selection: policyField,
                                options: [CouncilFilterOption(value: "", label: "Alle Themen")]
                                    + fields.map {
                                        CouncilFilterOption(value: $0.key, label: "\($0.label) (\($0.count))")
                                    },
                                onSelect: { value in
                                    policyField = value
                                    reloadFromFirstPage()
                                }
                            )
                        }

                        if model.councilSection == .sessions {
                            FilterChip(label: "Anstehend", selected: sessionScope == "upcoming" && query.isEmpty && committee.isEmpty) {
                                selectSessionScope("upcoming")
                            }
                            FilterChip(label: "Vergangen", selected: sessionScope == "recent" && query.isEmpty && committee.isEmpty) {
                                selectSessionScope("recent")
                            }
                            FilterChip(label: "Alle", selected: sessionScope == "all" && query.isEmpty && committee.isEmpty) {
                                selectSessionScope("all")
                            }
                        }

                        CouncilQuickFilterMenu(
                            title: "Ausschuss",
                            glyph: .committee,
                            selection: committee,
                            options: [CouncilFilterOption(value: "", label: "Alle Ausschüsse")]
                                + committees.map { CouncilFilterOption(value: $0, label: $0) },
                            onSelect: { value in
                                committee = value
                                reloadFromFirstPage()
                            }
                        )

                        if model.councilSection == .decisions {
                            CouncilQuickFilterMenu(
                                title: "Ort",
                                glyph: .location,
                                selection: district,
                                options: [CouncilFilterOption(value: "", label: "Alle Orte")]
                                    + districts.map {
                                        CouncilFilterOption(value: $0.placeID, label: "\($0.name) (\($0.count))")
                                    },
                                onSelect: { value in
                                    district = value
                                    reloadFromFirstPage()
                                }
                            )
                            CouncilQuickFilterMenu(
                                title: "Partei",
                                glyph: .people,
                                selection: party,
                                options: [CouncilFilterOption(value: "", label: "Alle Parteien")]
                                    + parties.map {
                                        CouncilFilterOption(value: $0.key, label: "\($0.label) (\($0.count))")
                                    },
                                onSelect: { value in
                                    party = value
                                    reloadFromFirstPage()
                                }
                            )
                        }

                        if model.councilSection == .decisions {
                            FilterChip(
                                label: advancedFilterCount > 0 ? "Weitere · \(advancedFilterCount)" : "Weitere Filter",
                                selected: advancedFilterCount > 0,
                                action: { showsFilters = true }
                            )
                        }
                    }
                    .padding(.horizontal, 18)
                    .padding(.bottom, 10)
                }
                .accessibilityLabel("Schnellfilter")
            }

            if model.councilSection == .map {
                councilMapStage
            } else {
                ScrollView {
                    LazyVStack(alignment: .leading, spacing: 12) {
                        HStack {
                            MonoKicker(model.councilSection.rawValue, trailing: total > 0 ? "\(total) gefunden" : nil)
                            if isLoading { ProgressView().controlSize(.small) }
                        }
                        if let error, !hasVisibleContent {
                            ErrorCard(message: error) { Task { await load() } }
                        }
                        if model.councilSection == .decisions {
                        ForEach(Array(decisions.enumerated()), id: \.element.id) { index, decision in
                            Button { model.navigation.append(.decision(id: decision.id)) } label: {
                                DecisionRow(decision: decision).ratsCard()
                            }
                            .buttonStyle(RatsPlainButtonStyle())
                            .ratsZoomSource(RatsZoomID.decision(decision.id))
                            .decisionContextMenu(decision, model: model)
                            .ratsStaggered(index, enabled: index < staggeredRows)
                        }
                        } else {
                            ForEach(Array(sessions.enumerated()), id: \.element.id) { index, session in
                                if isFirstSessionInYear(at: index) {
                                    SessionYearDivider(year: sessionYear(session.sessionDate))
                                }
                                if isFirstSessionOnDay(sessions, at: index) {
                                    RatsDayDivider(sessionDayLabel(session.sessionDate), highlighted: isSessionToday(session.sessionDate))
                                        .padding(.top, index == 0 ? 0 : 4)
                                }
                                Group {
                                    if let id = session.ksinr {
                                        Button { model.navigation.append(.sessions(ksinr: id, tops: [])) } label: {
                                            SessionRow(session: session)
                                        }
                                        .buttonStyle(RatsPlainButtonStyle())
                                        .ratsZoomSource(RatsZoomID.session(id))
                                    } else {
                                        SessionRow(session: session)
                                    }
                                }
                                .sessionContextMenu(session, model: model) { requestCalendar(for: session) }
                                .ratsStaggered(index, enabled: index < staggeredRows)
                            }
                        }
                        if total > pageSize {
                            HStack {
                                Button("Zurück") { page -= 1; Task { await load() } }
                                    .disabled(page == 0 || isLoading)
                                Spacer()
                                Text("Seite \(page + 1) von \(max(1, Int(ceil(Double(total) / Double(pageSize)))))")
                                    .font(RatsFont.mono(10)).foregroundStyle(RatsColor.muted)
                                Spacer()
                                Button("Weiter") { page += 1; Task { await load() } }
                                    .disabled((page + 1) * pageSize >= total || isLoading)
                            }
                            .buttonStyle(SecondaryButtonStyle())
                            .padding(.top, 5)
                        }
                    }
                    .frame(maxWidth: 860, alignment: .leading)
                    .padding(18)
                }
                .refreshable { await load() }
            }
        }
        .background(RatsColor.page)
        .navigationTitle("Im Rat stöbern")
        .toolbarTitleDisplayMode(.inline)
        .sheet(item: $calendarDraft) { draft in
            CalendarEditSheet(draft: draft, isPresented: Binding(
                get: { calendarDraft != nil }, set: { if !$0 { calendarDraft = nil } }
            ))
        }
        .onChange(of: model.councilSection) { _, _ in page = 0; Task { await load() } }
        // Ein Beschlussort von der Stadtkarte (Ebene „Themen-Orte") wird zum
        // Filter der Beschluss-Suche — wie `/council?location=…` im Web.
        .onChange(of: model.pendingLocationFilter, initial: true) { _, filter in
            guard let filter else { return }
            model.pendingLocationFilter = nil
            location = filter.slug
            locationName = filter.name
            query = ""
            page = 0
            Task { await load() }
        }
        .onChange(of: outcome) { _, _ in page = 0; Task { await load() } }
        .onChange(of: model.isOffline) { wasOffline, isOffline in
            guard wasOffline && !isOffline else { return }
            Task {
                await loadFilterOptions()
                await load()
            }
        }
        .task {
            if committees.isEmpty { await loadFilterOptions() }
            if decisions.isEmpty && sessions.isEmpty { await load() }
        }
        .sheet(isPresented: $showsFilters) {
            CouncilFilterSheet(
                section: model.councilSection,
                committee: $committee,
                policyField: $policyField,
                party: $party,
                district: $district,
                location: $location,
                locationName: $locationName,
                sort: $sort,
                includeSubvotes: $includeSubvotes,
                hasDateFrom: $hasDateFrom,
                hasDateTo: $hasDateTo,
                dateFrom: $dateFrom,
                dateTo: $dateTo,
                committees: committees,
                fields: fields,
                parties: parties,
                districts: districts,
                clear: clearFilters,
                apply: {
                    showsFilters = false
                    page = 0
                    Task { await load() }
                }
            )
            .ratsLargeSheet()
        }
    }

    private var advancedFilterCount: Int {
        (location.isEmpty ? 0 : 1)
            + (hasDateFrom ? 1 : 0)
            + (hasDateTo ? 1 : 0)
            + (includeSubvotes ? 1 : 0)
            + (sort == "date_desc" ? 0 : 1)
    }

    private var searchPrompt: String {
        switch model.councilSection {
        case .decisions: "Beschlüsse durchsuchen"
        case .sessions: "Sitzungen durchsuchen"
        case .map: "Orte und Themen auf der Karte"
        }
    }

    private var councilSearchControls: some View {
        HStack(spacing: 9) {
            RatsGlyphView(glyph: .search, color: RatsColor.secondary)
                .frame(width: 18, height: 18)
            TextField(
                "",
                text: $query,
                prompt: Text(searchPrompt).foregroundStyle(RatsColor.secondary.opacity(0.82))
            )
                .font(RatsFont.body(14))
                .submitLabel(.search)
                .onSubmit {
                    if model.councilSection != .map { page = 0; Task { await load() } }
                }
            if !query.isEmpty {
                Button {
                    query = ""
                    if model.councilSection != .map { Task { await load() } }
                } label: {
                    RatsIcon(.circleX, size: 16)
                        .foregroundStyle(RatsColor.muted)
                }
                .buttonStyle(RatsPlainButtonStyle())
                .accessibilityLabel("Suche leeren")
            }
        }
    }

    /// Der Abschnitt „Stadtkarte": seit Schritt 6 des Plans dieselbe Karte
    /// wie „Mein Viertel" (`CityMapView`), hier mit der Ebene „Themen-Orte"
    /// an — das war die Karte, die man an dieser Stelle kannte.
    ///
    /// Auf dem Telefon ist die Karte die ganze Bühne — randlos, bis unter die
    /// Tab-Leiste, die Tafel als Schublade darüber (das regelt `CityMapView`
    /// selbst). Bis 09/2026 stand sie hier in einer Karte mit 18 pt Rand und
    /// 72 pt Luft nach unten: ein Fenster, in dem man wenig sah. Auf iPad
    /// bleibt der Rahmen, dort hat sie neben der Sidebar Platz.
    @ViewBuilder
    private var councilMapStage: some View {
        if horizontalSizeClass == .regular {
            CityMapView(model: model, placeID: nil, topicsFirst: true)
                .clipShape(RoundedRectangle(cornerRadius: RatsRadius.card, style: .continuous))
                .overlay {
                    RoundedRectangle(cornerRadius: RatsRadius.card, style: .continuous)
                        .stroke(RatsColor.border, lineWidth: 1)
                }
                .padding(.horizontal, 18)
                .padding(.bottom, 10)
        } else {
            CityMapView(model: model, placeID: nil, topicsFirst: true)
        }
    }

    private func isFirstSessionInYear(at index: Int) -> Bool {
        guard sessions.indices.contains(index) else { return false }
        return index == 0 || sessionYear(sessions[index - 1].sessionDate) != sessionYear(sessions[index].sessionDate)
    }

    /// Aus dem Kontextmenü einer Sitzungskarte in den Kalender — wie auf der
    /// Detailseite, nur ohne den Umweg dorthin.
    private func requestCalendar(for session: CouncilSession) {
        let link = session.ksinr.flatMap { model.router.universalLink(for: .sessions(ksinr: $0, tops: [])) }
        Task {
            if let draft = await sessionCalendarDraft(for: session, link: link) {
                calendarDraft = draft
            } else {
                error = calendarAccessDeniedMessage
            }
        }
    }

    private func clearFilters() {
        committee = ""
        policyField = ""
        party = ""
        district = ""
        location = ""
        locationName = ""
        sort = "date_desc"
        includeSubvotes = false
        hasDateFrom = false
        hasDateTo = false
    }

    private func reloadFromFirstPage() {
        page = 0
        Task { await load() }
    }

    private func selectSessionScope(_ scope: String) {
        sessionScope = scope
        query = ""
        committee = ""
        reloadFromFirstPage()
    }

    private func load() async {
        isLoading = true
        error = nil
        defer { isLoading = false }
#if DEBUG
        if model.councilSection == .decisions,
           ratsDebugValue("RATSLOTSE_DEBUG_COUNCIL_CARDS") == "1",
           let fixture = Self.debugDecisionPage() {
            decisions = fixture.decisions
            total = fixture.total
            return
        }
        if model.councilSection == .sessions,
           ratsDebugValue("RATSLOTSE_DEBUG_COUNCIL_SESSIONS") == "1",
           let fixture = Self.debugSessionPage() {
            sessions = fixture.sessions
            total = fixture.total
            return
        }
#endif
        await restoreCachedContentIfPossible()
        guard !model.isOffline else { return }
        do {
            if model.councilSection == .decisions {
                let page: DecisionPage = try await model.api.get(
                    "/api/council/decisions",
                    query: [
                        .init(name: "q", value: query),
                        .init(name: "outcome", value: outcome),
                        .init(name: "committee", value: committee),
                        .init(name: "field", value: policyField),
                        .init(name: "party", value: party),
                        .init(name: "district", value: district),
                        .init(name: "location", value: location),
                        .init(name: "sort", value: sort),
                        .init(name: "date_from", value: hasDateFrom ? Self.apiDate.string(from: dateFrom) : ""),
                        .init(name: "date_to", value: hasDateTo ? Self.apiDate.string(from: dateTo) : ""),
                        .init(name: "include_subvotes", value: includeSubvotes ? "true" : "false"),
                        .init(name: "limit", value: String(pageSize)),
                        .init(name: "offset", value: String(page * pageSize)),
                    ]
                )
                decisions = page.decisions
                total = page.total
                if canUseCanonicalCache {
                    await CouncilBrowserCache.shared.store(page, for: .decisions)
                }
            } else if model.councilSection == .sessions {
                // Wie im Web: ohne Suche beginnt die Liste bei den nächsten
                // Terminen (aufsteigend). Suche/Ausschussfilter wechseln in
                // den Gesamtbestand, dessen Treffer das Backend neueste zuerst
                // liefert. So stimmen Reihenfolge und Pagination miteinander.
                let effectiveScope = query.isEmpty && committee.isEmpty ? sessionScope : "all"
                let page: SessionPage = try await model.api.get(
                    "/api/council/sessions",
                    query: [
                        .init(name: "q", value: query),
                        .init(name: "committee", value: committee),
                        .init(name: "scope", value: effectiveScope),
                        .init(name: "limit", value: String(pageSize)),
                        .init(name: "offset", value: String(page * pageSize)),
                    ]
                )
                sessions = page.sessions
                total = page.total
                if canUseCanonicalCache {
                    await CouncilBrowserCache.shared.store(page, for: .sessions)
                }
            } else {
                let response: CouncilMapPoints = try await model.api.get("/api/council/entities-map")
                mapPoints = response.entities
                total = response.entities.count
                await CouncilBrowserCache.shared.store(response, for: .map)
            }
        } catch {
            // Network refreshes are deliberately silent while useful cached
            // content is on screen. The global offline badge communicates the
            // connection state without covering valid council data.
            if !Self.isCancelledRequest(error), !hasVisibleContent {
                self.error = error.localizedDescription
            }
        }
    }

    private var hasVisibleContent: Bool {
        switch model.councilSection {
        case .decisions: !decisions.isEmpty
        case .sessions: !sessions.isEmpty
        case .map: !mapPoints.isEmpty
        }
    }

    private var canUseCanonicalCache: Bool {
        guard page == 0 else { return false }
        switch model.councilSection {
        case .decisions:
            return query.isEmpty && outcome.isEmpty && committee.isEmpty && policyField.isEmpty
                && party.isEmpty && district.isEmpty && location.isEmpty
                && sort == "date_desc" && !includeSubvotes && !hasDateFrom && !hasDateTo
        case .sessions:
            return query.isEmpty && committee.isEmpty && sessionScope == "upcoming"
        case .map:
            return true
        }
    }

    private func restoreCachedContentIfPossible() async {
        guard canUseCanonicalCache else { return }
        switch model.councilSection {
        case .decisions where decisions.isEmpty:
            if let cached: DecisionPage = await CouncilBrowserCache.shared.load(.decisions) {
                decisions = cached.decisions
                total = cached.total
            }
        case .sessions where sessions.isEmpty:
            if let cached: SessionPage = await CouncilBrowserCache.shared.load(.sessions) {
                sessions = cached.sessions
                total = cached.total
            }
        case .map where mapPoints.isEmpty:
            if let cached: CouncilMapPoints = await CouncilBrowserCache.shared.load(.map) {
                mapPoints = cached.entities
                total = cached.entities.count
            }
        default:
            break
        }
    }

    private static func isCancelledRequest(_ error: Error) -> Bool {
        if error is CancellationError { return true }
        return (error as? URLError)?.code == .cancelled
    }


    private func loadFilterOptions() async {
        if committees.isEmpty,
           let cached: CouncilFilterSnapshot = await CouncilBrowserCache.shared.load(.filters) {
            committees = cached.committees
            fields = cached.fields
            parties = cached.parties
            districts = cached.districts
        }
        guard !model.isOffline else { return }
        async let committeeRequest: CommitteeOptions = model.api.get("/api/council/committees")
        async let fieldRequest: PolicyFieldOptions = model.api.get("/api/council/fields")
        async let partyRequest: PartyOptions = model.api.get("/api/council/parties")
        async let districtRequest: DistrictOptions = model.api.get("/api/council/districts")
        if let response = try? await committeeRequest { committees = response.committees }
        if let response = try? await fieldRequest { fields = response.fields }
        if let response = try? await partyRequest { parties = response.parties }
        if let response = try? await districtRequest { districts = response.districts }
        if !committees.isEmpty || !fields.isEmpty || !parties.isEmpty || !districts.isEmpty {
            await CouncilBrowserCache.shared.store(
                CouncilFilterSnapshot(
                    committees: committees,
                    fields: fields,
                    parties: parties,
                    districts: districts
                ),
                for: .filters
            )
        }
    }

    private static let apiDate: DateFormatter = {
        let formatter = DateFormatter()
        formatter.locale = Locale(identifier: "en_US_POSIX")
        formatter.dateFormat = "yyyy-MM-dd"
        return formatter
    }()

#if DEBUG
    private static func debugDecisionPage() -> DecisionPage? {
        let raw = #"""
        {
          "total": 3,
          "decisions": [
            {
              "id": 1,
              "title": "Haushaltssatzung und Haushaltsplan 2026 (Kernhaushalt) mit der mittelfristigen Ergebnis- und Finanzplanung und dem Investitionsprogramm 2027–2029",
              "summary": "Haushaltssatzung und Haushaltsplan 2026 mit mittelfristiger Planung und Investitionsprogramm beschlossen.",
              "committee": "Rat der Stadt",
              "session_date": "2026-02-09",
              "item_number": "6.5",
              "outcome": "accepted",
              "vote": "majority",
              "no_votes": 20,
              "amount_eur": 12400000,
              "importance": 82,
              "factions": []
            },
            {
              "id": 2,
              "title": "Neue sichere Querung an der Cloppenburger Straße",
              "summary": "Die Planung für eine sicherere Querung wird weitergeführt und mit dem Radverkehr abgestimmt.",
              "committee": "Verkehrsausschuss",
              "session_date": "2026-09-03",
              "item_number": "7",
              "outcome": "accepted",
              "vote": "unanimous",
              "importance": 58,
              "factions": ["Grüne", "SPD"]
            },
            {
              "id": 3,
              "title": "Bebauungsplan 851 – Prüfung der Abwägungsvorschläge",
              "summary": "Der Satzungsbeschluss wird bis zur nächsten Beratung zurückgestellt.",
              "committee": "Ausschuss für Stadtplanung und Bauen",
              "session_date": "2026-08-31",
              "item_number": "4",
              "outcome": "postponed",
              "importance": 41,
              "factions": []
            }
          ]
        }
        """#
        return try? JSONDecoder().decode(DecisionPage.self, from: Data(raw.utf8))
    }

    private static func debugSessionPage() -> SessionPage? {
        let raw = #"""
        {
          "count": 4,
          "total": 4,
          "sessions": [
            {
              "ksinr": 8101,
              "committee": "Ausschuss für Allgemeine Angelegenheiten",
              "session_date": "2026-08-31",
              "session_time": "16:00",
              "location": "Kulturzentrum PFL",
              "title": "Ausschuss für Allgemeine Angelegenheiten",
              "n_items": 9,
              "my_topic_items": []
            },
            {
              "ksinr": 8102,
              "committee": "Rat der Stadt",
              "session_date": "2026-08-31",
              "session_time": "17:00",
              "location": "Alte Fleiwa, Sitzungssaal 1/2",
              "title": "Rat der Stadt",
              "n_items": 13,
              "my_topic_items": [{"item_number":"7","topic_name":"Sichere Schulwege"}]
            },
            {
              "ksinr": 8103,
              "committee": "Ausschuss für Stadtplanung und Bauen",
              "session_date": "2026-09-03",
              "session_time": "18:00",
              "location": "Technisches Rathaus",
              "title": "Ausschuss für Stadtplanung und Bauen",
              "n_items": 7,
              "my_topic_items": []
            },
            {
              "committee": "Verkehrsausschuss",
              "session_date": "2027-01-14",
              "session_time": "17:00",
              "location": "Alte Fleiwa",
              "title": "Verkehrsausschuss",
              "n_items": 0,
              "my_topic_items": []
            }
          ]
        }
        """#
        return try? JSONDecoder().decode(SessionPage.self, from: Data(raw.utf8))
    }
#endif
}

private struct CouncilFilterSheet: View {
    let section: CouncilSection
    @Binding var committee: String
    @Binding var policyField: String
    @Binding var party: String
    @Binding var district: String
    @Binding var location: String
    @Binding var locationName: String
    @Binding var sort: String
    @Binding var includeSubvotes: Bool
    @Binding var hasDateFrom: Bool
    @Binding var hasDateTo: Bool
    @Binding var dateFrom: Date
    @Binding var dateTo: Date
    let committees: [String]
    let fields: [PolicyFieldOption]
    let parties: [PartyOption]
    let districts: [DistrictOption]
    let clear: () -> Void
    let apply: () -> Void

    var body: some View {
        NavigationStack {
            VStack(spacing: 0) {
                RatsSheetHeader(
                    "Filter",
                    leadingTitle: "Zurücksetzen",
                    leadingAction: clear,
                    trailingTitle: "Fertig",
                    trailingAction: apply
                )
                ScrollView {
                    VStack(alignment: .leading, spacing: 18) {
                    RatsModalIntro(
                        kicker: "Rat durchsuchen",
                        title: "Filter & Sortierung",
                        message: "Grenze die Ratsdaten ein, ohne dabei den Überblick zu verlieren.",
                        symbol: .listFilter
                    )

                    RatsSectionPanel("Gremium", detail: "Wähle einen Ausschuss oder sieh alle gemeinsam.", symbol: .landmark) {
                        RatsSettingsRow("Ausschuss", symbol: .users) {
                            CouncilFilterMenu(
                                title: "Ausschuss",
                                selection: $committee,
                                options: [CouncilFilterOption(value: "", label: "Alle Ausschüsse")]
                                    + committees.map { CouncilFilterOption(value: $0, label: $0) }
                            )
                        }
                    }

                    if section == .decisions {
                        RatsSectionPanel("Inhalt", detail: "Themen, Orte und Antragsteller kombinieren.", symbol: .fileSearch) {
                        if !location.isEmpty {
                                HStack(alignment: .center, spacing: 10) {
                                    RatsIcon(.mapPin, size: 11)
                                        .foregroundStyle(RatsColor.signal)
                                    VStack(alignment: .leading, spacing: 2) {
                                        Text("Exakter Beschlussort")
                                            .font(RatsFont.body(11, weight: .semibold))
                                            .foregroundStyle(RatsColor.secondary)
                                        Text(locationName.isEmpty ? location : locationName)
                                            .font(RatsFont.body(14, weight: .semibold))
                                    }
                                    Spacer()
                                    Button {
                                        location = ""
                                        locationName = ""
                                    } label: {
                                        RatsIcon(.x, size: 11)
                                            .frame(width: 28, height: 28)
                                            .background(RatsColor.dangerTint)
                                            .clipShape(Circle())
                                    }
                                    .foregroundStyle(RatsColor.danger)
                                    .accessibilityLabel("Beschlussort-Filter entfernen")
                                }
                                .padding(12)
                                .background(RatsColor.stage)
                                .clipShape(RoundedRectangle(cornerRadius: 10, style: .continuous))
                            }

                            RatsSettingsRow("Themenfeld", symbol: .tag) {
                                CouncilFilterMenu(
                                    title: "Themenfeld",
                                    selection: $policyField,
                                    options: [CouncilFilterOption(value: "", label: "Alle Themenfelder")]
                                        + fields.map {
                                            CouncilFilterOption(value: $0.key, label: "\($0.label) (\($0.count))")
                                        }
                                )
                            }
                            Divider().overlay(RatsColor.separator)
                            RatsSettingsRow("Ortsbezug", symbol: .mapPin) {
                                CouncilFilterMenu(
                                    title: "Ortsbezug",
                                    selection: $district,
                                    options: [CouncilFilterOption(value: "", label: "Alle Orte")]
                                        + districts.map {
                                            CouncilFilterOption(value: $0.placeID, label: "\($0.name) (\($0.count))")
                                        }
                                )
                            }
                            Divider().overlay(RatsColor.separator)
                            RatsSettingsRow("Partei", symbol: .userCog) {
                                CouncilFilterMenu(
                                    title: "Antragsteller-Partei",
                                    selection: $party,
                                    options: [CouncilFilterOption(value: "", label: "Alle Parteien")]
                                        + parties.map {
                                            CouncilFilterOption(value: $0.key, label: "\($0.label) (\($0.count))")
                                        }
                                )
                            }
                            Divider().overlay(RatsColor.separator)
                            RatsSettingsRow("Änderungsanträge einzeln", detail: "Zusätzliche Einzelbeschlüsse anzeigen", symbol: .copy) {
                                Toggle("", isOn: $includeSubvotes)
                                    .labelsHidden()
                                    .tint(RatsColor.primary)
                            }
                        }

                        RatsSectionPanel("Zeitraum", detail: "Aktiviere nur die Grenzen, die du wirklich brauchst.", symbol: .calendarDays) {
                            RatsSettingsRow("Startdatum", symbol: .calendarPlus) {
                                Toggle("", isOn: $hasDateFrom)
                                    .labelsHidden()
                                    .tint(RatsColor.primary)
                            }
                            if hasDateFrom {
                                DatePicker("Von", selection: $dateFrom, displayedComponents: .date)
                                    .font(RatsFont.body(13))
                                    .tint(RatsColor.primary)
                                    .padding(12)
                                    .background(RatsColor.stage)
                                    .clipShape(RoundedRectangle(cornerRadius: 10, style: .continuous))
                            }
                            Divider().overlay(RatsColor.separator)
                            RatsSettingsRow("Enddatum", symbol: .calendarCheck) {
                                Toggle("", isOn: $hasDateTo)
                                    .labelsHidden()
                                    .tint(RatsColor.primary)
                            }
                            if hasDateTo {
                                DatePicker("Bis", selection: $dateTo, displayedComponents: .date)
                                    .font(RatsFont.body(13))
                                    .tint(RatsColor.primary)
                                    .padding(12)
                                    .background(RatsColor.stage)
                                    .clipShape(RoundedRectangle(cornerRadius: 10, style: .continuous))
                            }
                        }

                        RatsSectionPanel("Sortierung", symbol: .arrowUpDown) {
                            RatsSettingsRow("Reihenfolge", symbol: .listOrdered) {
                                CouncilFilterMenu(
                                    title: "Reihenfolge",
                                    selection: $sort,
                                    options: [
                                        CouncilFilterOption(value: "date_desc", label: "Neueste zuerst"),
                                        CouncilFilterOption(value: "date_asc", label: "Älteste zuerst"),
                                        CouncilFilterOption(value: "importance", label: "Wichtigkeit"),
                                        CouncilFilterOption(value: "interest", label: "Persönliche Relevanz"),
                                    ]
                                )
                            }
                        }
                    }

                    Button(action: apply) {
                        RatsLabel("Ergebnisse anzeigen", .check)
                            .frame(maxWidth: .infinity)
                    }
                    .buttonStyle(PrimaryButtonStyle())
                    }
                    .frame(maxWidth: 620, alignment: .leading)
                    .padding(.horizontal, 18)
                    .padding(.vertical, 22)
                }
                .background(RatsColor.page)
            }
            .toolbar(.hidden, for: .navigationBar)
        }
    }
}

private struct CouncilFilterOption: Identifiable {
    let value: String
    let label: String
    var id: String { value }
}

private struct CouncilFilterMenu: View {
    let title: String
    @Binding var selection: String
    let options: [CouncilFilterOption]

    private var selectedLabel: String {
        options.first(where: { $0.value == selection })?.label ?? options.first?.label ?? "Auswählen"
    }

    var body: some View {
        Menu {
            ForEach(options) { option in
                Button {
                    selection = option.value
                } label: {
                    if option.value == selection {
                        RatsLabel(option.label, .check)
                    } else {
                        Text(option.label)
                    }
                }
            }
        } label: {
            HStack(spacing: 5) {
                Text(selectedLabel)
                    .lineLimit(1)
                    .truncationMode(.tail)
                    .minimumScaleFactor(0.78)
                RatsIcon(.chevronsUpDown, size: 9)
            }
            .font(RatsFont.body(13, weight: .semibold))
            .foregroundStyle(RatsColor.primary)
            .frame(width: 170, alignment: .trailing)
            .contentShape(Rectangle())
        }
        .accessibilityLabel(title)
        .accessibilityValue(selectedLabel)
    }
}

private struct CouncilQuickFilterMenu: View {
    let title: String
    let glyph: RatsGlyph
    let selection: String
    let options: [CouncilFilterOption]
    let onSelect: (String) -> Void

    private var selected: Bool { !selection.isEmpty }

    private var selectedLabel: String {
        guard selected else { return title }
        return options.first(where: { $0.value == selection })?.label ?? selection
    }

    var body: some View {
        Menu {
            ForEach(options) { option in
                Button {
                    onSelect(option.value)
                } label: {
                    if option.value == selection {
                        RatsLabel(option.label, .check)
                    } else {
                        Text(option.label)
                    }
                }
            }
        } label: {
            HStack(spacing: 6) {
                RatsGlyphView(glyph: glyph, color: selected ? RatsColor.primary : RatsColor.secondary)
                    .frame(width: 13, height: 13)
                Text(selectedLabel)
                    .lineLimit(1)
                    .truncationMode(.tail)
                RatsGlyphView(glyph: .chevronDown, color: selected ? RatsColor.primary : RatsColor.secondary)
                    .frame(width: 10, height: 10)
            }
            .font(RatsFont.body(12, weight: .semibold))
            .foregroundStyle(selected ? RatsColor.primary : RatsColor.secondary)
            .padding(.horizontal, 11)
            .frame(maxWidth: 190, minHeight: 34)
            .background(selected ? RatsColor.primary.opacity(0.10) : RatsColor.card)
            .overlay(Capsule().stroke(selected ? RatsColor.primary.opacity(0.32) : RatsColor.border))
            .clipShape(Capsule())
            .contentShape(Capsule())
        }
        .accessibilityLabel(title)
        .accessibilityValue(selected ? selectedLabel : "Alle")
    }
}

private struct FilterChip: View {
    let label: String
    let selected: Bool
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            Text(label)
                .font(RatsFont.body(12, weight: .semibold))
                .foregroundStyle(selected ? RatsColor.primaryText : RatsColor.secondary)
                .padding(.horizontal, 11)
                .padding(.vertical, 6)
                .background(selected ? RatsColor.primary : RatsColor.card)
                .overlay(Capsule().stroke(selected ? RatsColor.primary : RatsColor.border))
                .clipShape(Capsule())
        }
        .buttonStyle(RatsPlainButtonStyle())
    }
}

/// Tage statt Datumskacheln: Die Liste gruppiert nach Tag („HEUTE, 4.
/// SEPTEMBER" in Signal-Orange), und jede Sitzung ist dieselbe Hülle wie die
/// Start-Widgets — Uhrzeit plus Gremium in der Kopfleiste, darunter Ort,
/// Punkte zu deinen Themen und die Zahl der übrigen (Designdoc 2c).
private func isFirstSessionOnDay(_ sessions: [CouncilSession], at index: Int) -> Bool {
    guard sessions.indices.contains(index) else { return false }
    return index == 0 || sessions[index - 1].sessionDate.prefix(10) != sessions[index].sessionDate.prefix(10)
}

private func isSessionToday(_ iso: String) -> Bool {
    relativeSessionDayOffset(iso) == 0
}

private func sessionDayLabel(_ iso: String) -> String {
    guard let date = sessionDayFormatter.date(from: String(iso.prefix(10))) else { return iso }
    let german = Locale(identifier: "de_DE")
    let dayAndMonth = date.formatted(.dateTime.locale(german).day().month(.wide))
    let name: String = switch relativeSessionDayOffset(iso) {
    case 0: "Heute"
    case 1: "Morgen"
    default: date.formatted(.dateTime.locale(german).weekday(.wide))
    }
    return "\(name), \(dayAndMonth)"
}

private func relativeSessionDayOffset(_ iso: String) -> Int? {
    guard let date = sessionDayFormatter.date(from: String(iso.prefix(10))) else { return nil }
    let calendar = Calendar.current
    return calendar.dateComponents(
        [.day],
        from: calendar.startOfDay(for: .now),
        to: calendar.startOfDay(for: date)
    ).day
}

private let sessionDayFormatter: DateFormatter = {
    let formatter = DateFormatter()
    formatter.calendar = Calendar(identifier: .gregorian)
    formatter.locale = Locale(identifier: "en_US_POSIX")
    formatter.timeZone = .current
    formatter.dateFormat = "yyyy-MM-dd"
    return formatter
}()

struct SessionRow: View {
    let session: CouncilSession

    var body: some View {
        RatsTimedWidget(
            time: session.sessionTime.map { String($0.prefix(5)) },
            title: committee.short,
            // Unter dem Kurznamen steht, was das Gremium verhandelt — nicht
            // noch einmal der Amtsname (der bleibt im Accessibility-Label).
            subtitle: committee.explains ?? (committee.short == session.committee ? nil : session.committee),
            accent: committee.family.accent,
            glyph: committee.glyph,
            // Die Ratssitzung ist der eine Anker der Liste: Im Monat gibt es
            // genau eine, und sie ist die, um die es geht — auf der
            // Anzeigetafel, nicht dunkel.
            board: Committee.isCouncil(session.committee)
        ) {
            VStack(alignment: .leading, spacing: 10) {
                if cleanLocation != nil || itemCountLabel != nil {
                    HStack(alignment: .center, spacing: 8) {
                        if let cleanLocation {
                            Label {
                                Text(cleanLocation)
                            } icon: {
                                RatsIcon(.mapPin, size: 12)
                            }
                            .font(RatsFont.body(12))
                            .foregroundStyle(RatsColor.secondary)
                            .lineLimit(1)
                            .truncationMode(.tail)
                        }
                        Spacer(minLength: 0)
                        if let itemCountLabel {
                            Text(itemCountLabel)
                                .font(RatsFont.body(11.5, weight: .semibold))
                                .foregroundStyle(RatsColor.primary)
                                .padding(.horizontal, 9)
                                .padding(.vertical, 5)
                                .background(RatsColor.primary.opacity(0.10))
                                .clipShape(Capsule())
                                .fixedSize()
                        }
                    }
                }

                if session.ksinr == nil {
                    Text("Noch keine Tagesordnung veröffentlicht")
                        .font(RatsFont.body(12))
                        .foregroundStyle(RatsColor.secondary)
                        .padding(.horizontal, 11)
                        .padding(.vertical, 9)
                        .frame(maxWidth: .infinity, alignment: .leading)
                        .overlay(
                            RoundedRectangle(cornerRadius: 11, style: .continuous)
                                .strokeBorder(RatsColor.border, style: StrokeStyle(lineWidth: 1, dash: [4, 3]))
                        )
                } else if session.itemCount == 0 {
                    // Eine Sitzung MIT Nummer, aber ohne einen öffentlichen Punkt:
                    // Das Ratsinfo verlinkt erst mit der Tagesordnung — steht sie
                    // da und ist leer, tagt das Gremium nichtöffentlich.
                    Text("Keine öffentlichen Tagesordnungspunkte")
                        .font(RatsFont.body(12))
                        .foregroundStyle(RatsColor.secondary)
                } else if let highlights = session.highlights, !highlights.isEmpty {
                    // Die wichtigsten Punkte, vom Server bewertet wie auf der
                    // Wochenkarte — die Karte sagt, was zählt, nicht nur wie viel.
                    VStack(alignment: .leading, spacing: 7) {
                        ForEach(highlights) { item in
                            WeekAgendaItemRow(item: item, compact: true, featuredKicker: "Wichtiger Punkt")
                        }
                        if remainingCount > 0 {
                            Text("+ \(remainingCount) weitere \(remainingCount == 1 ? "Punkt" : "Punkte")")
                                .font(RatsFont.body(11.5, weight: .semibold))
                                .foregroundStyle(RatsColor.primary)
                                .padding(.leading, 16)
                        }
                    }
                } else if !topicMatches.isEmpty {
                    // Rückfall für Antworten ohne `highlights`: wenigstens die
                    // Treffer zu eigenen Themen.
                    VStack(alignment: .leading, spacing: 7) {
                        ForEach(topicMatches.prefix(2), id: \.number) { match in
                            HStack(alignment: .top, spacing: 9) {
                                Circle()
                                    .fill(RatsColor.signal)
                                    .frame(width: 7, height: 7)
                                    .padding(.top, 5)
                                VStack(alignment: .leading, spacing: 3) {
                                    Text("Zu deinem Thema · \(match.topic)".uppercased())
                                        .font(RatsFont.mono(8.5, weight: .semibold))
                                        .tracking(0.7)
                                        .foregroundStyle(RatsColor.signalInk)
                                        .lineLimit(1)
                                    Text(match.number)
                                        .font(RatsFont.body(13, weight: .bold))
                                        .foregroundStyle(RatsColor.text)
                                }
                            }
                            .padding(.horizontal, 10)
                            .padding(.vertical, 8)
                            .frame(maxWidth: .infinity, alignment: .leading)
                            .background(RatsColor.signal.opacity(0.05))
                            .overlay(
                                RoundedRectangle(cornerRadius: 11, style: .continuous)
                                    .stroke(RatsColor.signal.opacity(0.16))
                            )
                            .clipShape(RoundedRectangle(cornerRadius: 11, style: .continuous))
                        }
                        if remainingCount > 0 {
                            Text("+ \(remainingCount) weitere \(remainingCount == 1 ? "Punkt" : "Punkte")")
                                .font(RatsFont.body(11.5, weight: .semibold))
                                .foregroundStyle(RatsColor.primary)
                                .padding(.leading, 16)
                        }
                    }
                }

                if session.ksinr != nil {
                    HStack {
                        Spacer(minLength: 0)
                        RatsLabel("Tagesordnung", .chevronRight, size: 12)
                            .labelStyle(TrailingIconLabelStyle())
                            .font(RatsFont.body(11.5, weight: .semibold))
                            .foregroundStyle(RatsColor.primary)
                    }
                }
            }
        }
        .contentShape(Rectangle())
        .accessibilityElement(children: .combine)
        .accessibilityLabel(accessibilityLabel)
    }

    private struct TopicMatch {
        let number: String
        let topic: String
    }

    private var topicMatches: [TopicMatch] {
        var seen = Set<String>()
        return (session.myTopicItems ?? []).compactMap { item in
            guard let number = item.object?["item_number"]?.string, seen.insert(number).inserted else { return nil }
            return TopicMatch(number: number, topic: item.object?["topic_name"]?.string ?? "Dein Thema")
        }
    }

    private var remainingCount: Int {
        let shown = session.highlights?.count ?? min(topicMatches.count, 2)
        return max(0, session.itemCount - shown)
    }

    private var committee: Committee.Entry { Committee.entry(session.committee) }

    private var cleanLocation: String? {
        guard let location = session.location?.trimmingCharacters(in: .whitespacesAndNewlines),
              !location.isEmpty else { return nil }
        return location
    }

    private var itemCountLabel: String? {
        guard session.ksinr != nil, session.itemCount > 0 else { return nil }
        return "\(session.itemCount) \(session.itemCount == 1 ? "Punkt" : "Punkte")"
    }

    private var accessibilityLabel: String {
        [
            session.committee,
            RatsDate.weekday(session.sessionDate),
            session.sessionTime.map { "\(String($0.prefix(5))) Uhr" },
            cleanLocation,
            session.ksinr == nil ? "Tagesordnung folgt" : "\(session.itemCount) öffentliche Punkte",
            (session.highlights ?? []).isEmpty ? nil : "Wichtig: " + (session.highlights ?? []).map { $0.shortTitle ?? $0.title }.joined(separator: "; "),
            topicMatches.isEmpty ? nil : "\(topicMatches.count) zu deinen Themen",
        ].compactMap { $0 }.joined(separator: ", ")
    }
}

/// Text zuerst, Zeichen dahinter — für „Tagesordnung ›".
private struct TrailingIconLabelStyle: LabelStyle {
    func makeBody(configuration: Configuration) -> some View {
        HStack(spacing: 3) {
            configuration.title
            configuration.icon
        }
    }
}

private struct SessionYearDivider: View {
    let year: String

    var body: some View {
        HStack(spacing: 12) {
            Text(year)
                .font(RatsFont.mono(11, weight: .semibold))
                .foregroundStyle(RatsColor.secondary)
                .tracking(1.5)
            Rectangle().fill(RatsColor.border).frame(height: 1)
        }
        .accessibilityAddTraits(.isHeader)
    }
}

/// „In anderen Städten" — was andere Räte zu derselben Sache beantragt,
/// beraten oder beschlossen haben. Bis 10/2026 hieß der Block „Anderswo
/// beschlossen"; beschlossen war aber nur gut ein Drittel der Treffer (Review
/// 3.0.0), deshalb steht das Ergebnis an jeder Zeile und nicht im Titel.
///
/// Die Zeilen führen aus dem Haus heraus, ins Ratsinformationssystem der
/// jeweiligen Stadt. Deshalb kein Chevron: Der verspricht eine Detailseite
/// bei uns. Und deshalb ist der Link an die Adresse gebunden — nicht jede
/// Stadt hat eine (Münster liefert über OParl nur die API-Adresse), und eine
/// Zeile, die nichts öffnet, sieht aus wie ein Fehler.
///
/// **Keine Prozentzahl.** Die Nähe ist ein Rechenwert, keine Aussage über
/// Qualität — sie sortiert und bleibt sonst unsichtbar.
struct ElsewhereSection: View {
    let response: ElsewhereResponse

    var body: some View {
        VStack(alignment: .leading, spacing: 13) {
            VStack(alignment: .leading, spacing: 4) {
                MonoKicker("In anderen Städten")
                Text("Ähnliche Vorlagen aus \(response.bodies.formatted(.list(type: .and))), "
                     + "nach Ähnlichkeit der Texte ausgewählt. Nicht jede wurde beschlossen — "
                     + "das Ergebnis steht dabei, wo es bekannt ist.")
                    .font(RatsFont.body(11.5))
                    .foregroundStyle(RatsColor.muted)
                    .fixedSize(horizontal: false, vertical: true)
            }
            ForEach(Array(response.items.enumerated()), id: \.element.id) { index, item in
                if let raw = item.web, let url = URL(string: raw) {
                    Link(destination: url) { ElsewhereRow(item: item, linked: true) }
                        .buttonStyle(RatsPlainButtonStyle())
                } else {
                    ElsewhereRow(item: item, linked: false)
                }
                if index < response.items.count - 1 { Divider() }
            }
        }
        .ratsCard()
    }
}

private struct ElsewhereRow: View {
    let item: ElsewhereItem
    let linked: Bool

    var body: some View {
        HStack(alignment: .top, spacing: 8) {
            VStack(alignment: .leading, spacing: 5) {
                // Die Ergebnis-Marke sitzt fest oben rechts, die Angaben
                // links davon brechen bei Bedarf um. Zwei Versuche vorher
                // gingen schief: Ohne Anker rutschte die Marke unter den
                // Kopf und stand neben dem Titel; mit `lineLimit(1)` fraß
                // die Kürzung das Datum („Beschlussvorlage · 25.0…"), also
                // die nützlichere Hälfte. Beides im Simulator an
                // „Kulturförderung der Stadt Osnabrück" gesehen.
                HStack(alignment: .top, spacing: 6) {
                    RatsLabel(item.bodyName, .building2)
                        .font(RatsFont.body(11.5, weight: .semibold))
                        .foregroundStyle(RatsColor.text)
                        .layoutPriority(1)
                    if !kopfzeile.isEmpty {
                        Text(kopfzeile)
                            .font(RatsFont.mono(10))
                            .foregroundStyle(RatsColor.muted)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                    Spacer(minLength: 0)
                    if let ergebnis = Self.ergebnis[item.outcome] {
                        Text(ergebnis)
                            .font(RatsFont.body(10.5, weight: .medium))
                            .foregroundStyle(RatsColor.secondary)
                            .lineLimit(1)
                            .padding(.horizontal, 6)
                            .padding(.vertical, 2)
                            .background(RatsColor.separator)
                            .clipShape(RoundedRectangle(cornerRadius: 5, style: .continuous))
                            .layoutPriority(1)
                    }
                }
                Text(item.name)
                    .font(RatsFont.body(14, weight: .semibold))
                    .foregroundStyle(RatsColor.text)
                    .multilineTextAlignment(.leading)
                if let summary = item.summary, !summary.isEmpty {
                    Text(summary)
                        .font(RatsFont.body(12))
                        .foregroundStyle(RatsColor.secondary)
                        .lineLimit(2)
                        .multilineTextAlignment(.leading)
                }
                if let originator = item.originator, !originator.isEmpty {
                    Text(originator)
                        .font(RatsFont.body(10.5))
                        .foregroundStyle(RatsColor.muted)
                }
            }
            Spacer(minLength: 0)
            if linked {
                RatsIcon(.externalLink, size: 13)
                    .foregroundStyle(RatsColor.muted.opacity(0.7))
                    .padding(.top, 2)
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .contentShape(Rectangle())
    }

    /// Vorlagenart und Datum — kurz, weil sie neben dem Stadtnamen stehen.
    private var kopfzeile: String {
        [Self.art[item.kind] ?? item.paperTypeRaw, Self.datum(item.date)]
            .compactMap { $0 }.filter { !$0.isEmpty }.joined(separator: " · ")
    }

    /// Kanonische Ergebnisse aus `council/cities/model.py`. `none` steht für
    /// „die Stadt weist keins aus" und bekommt bewusst keine Marke.
    private static let ergebnis: [String: String] = [
        "accepted": "beschlossen", "amended": "geändert beschlossen",
        "rejected": "abgelehnt", "postponed": "vertagt", "noted": "zur Kenntnis",
        "referred": "verwiesen", "withdrawn": "zurückgezogen",
    ]

    private static let art: [String: String] = [
        "motion": "Antrag", "amendment": "Änderungsantrag", "inquiry": "Anfrage",
        "answer": "Antwort", "proposal": "Beschlussvorlage", "report": "Bericht",
        "notice": "Mitteilung", "petition": "Eingabe",
    ]

    private static func datum(_ iso: String?) -> String? {
        guard let iso, iso.count >= 10 else { return nil }
        let teile = iso.prefix(10).split(separator: "-")
        guard teile.count == 3 else { return nil }
        return "\(teile[2]).\(teile[1]).\(teile[0])"
    }
}

struct DecisionDetailView: View {
    let model: AppModel
    let decisionID: Int
    @State private var detail: DecisionDetail?
    @State private var elsewhere: ElsewhereResponse?
    @State private var error: String?
    @State private var bookmarkID: Int?
    @State private var isWorking = false
    @State private var previewAttachment: CouncilAttachment?

    var body: some View {
        ScrollViewReader { proxy in page(proxy) }
    }

    private func page(_ proxy: ScrollViewProxy) -> some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 20) {
                if let detail {
                    let decision = detail.decision
                    DecisionDetailHeader(detail: detail)

                    DecisionActionBar(
                        isBookmarked: bookmarkID != nil,
                        follow: detail.follow,
                        shareLink: model.router.universalLink(for: .decision(id: decisionID)),
                        isWorking: isWorking,
                        toggleBookmark: toggleBookmark,
                        toggleFollow: toggleFollow
                    )

                    if let participation = detail.participation,
                       let roh = participation.url, let url = URL(string: roh) {
                        DecisionParticipationBanner(participation: participation, url: url)
                    }

                    if model.feature("beschluss-chat") {
                        AskPanel(
                            model: model,
                            about: "zu diesem Beschluss",
                            placeholder: "Deine Frage zu diesem Beschluss …",
                            screen: .decision(id: decisionID),
                            fallbackQuestions: [
                                PageQuestions.first,
                                decision.amountEUR != nil ? "Was kostet das?" : nil,
                                decision.vote != nil ? "Wer hat wie abgestimmt?" : nil,
                                detail.template != nil ? "Wie hat die Verwaltung das begründet?" : nil,
                            ].compactMap { $0 },
                            maxSuggestions: 3,
                            scroll: { id in withAnimation(RatsMotion.travel) { proxy.scrollTo(id, anchor: .top) } }
                        )
                    }

                    DecisionDetailPrimaryLayout(detail: detail) { previewAttachment = $0 }

                    if model.feature("notizen") || ratsDebugValue("RATSLOTSE_DEBUG_NOTES") != nil {
                        NoteCard(model: model, targetKind: "decision", targetKey: String(decisionID),
                                 title: decision.title)
                    }

                    let stops = detail.consultations.isEmpty
                        ? detail.templateJourney.map(CouncilConsultationStop.init(journey:))
                        : detail.consultations
                    if !stops.isEmpty {
                        VStack(alignment: .leading, spacing: 13) {
                            MonoKicker("Weg durch die Gremien", trailing: "\(stops.count) Stationen")
                            ForEach(Array(stops.enumerated()), id: \.element.id) { index, stop in
                                HStack(alignment: .top, spacing: 10) {
                                    RatsIcon(stop.future == true ? .clock : .circleCheckBig, size: 16)
                                        .foregroundStyle(stop.future == true ? RatsColor.warning : RatsColor.primary)
                                    VStack(alignment: .leading, spacing: 3) {
                                        Text(stop.committee).font(RatsFont.body(14, weight: .semibold))
                                        Text([stop.date, stop.itemNumber, stop.result].compactMap { $0 }.joined(separator: " · "))
                                            .font(RatsFont.mono(10)).foregroundStyle(RatsColor.muted)
                                    }
                                }
                                if index < stops.count - 1 { Divider().padding(.leading, 30) }
                            }
                        }
                        .ratsCard()
                    }

                    if !detail.presentParties.isEmpty {
                        DecisionPartyCard(title: "Anwesende Fraktionen", parties: detail.presentParties)
                    }

                    if !detail.attendance.isEmpty {
                        DecisionAttendanceCard(attendance: detail.attendance)
                    }

                    if let elsewhere, !elsewhere.items.isEmpty {
                        ElsewhereSection(response: elsewhere)
                    }

                    if !detail.similar.isEmpty {
                        VStack(alignment: .leading, spacing: 13) {
                            MonoKicker("Im Zusammenhang")
                            ForEach(detail.similar) { similar in
                                Button { model.navigation.append(.decision(id: similar.id)) } label: {
                                    DecisionRow(decision: similar)
                                }
                                .buttonStyle(RatsPlainButtonStyle())
                            }
                        }
                        .ratsCard()
                    }

                    if let raw = detail.ratsinfoURL, let url = URL(string: raw) {
                        Link(destination: url) {
                            RatsLabel("Amtliche Quelle im Ratsinfosystem", .externalLink)
                                .frame(maxWidth: .infinity, alignment: .leading)
                        }
                        .font(RatsFont.body(13, weight: .medium))
                    }

                } else if let error {
                    ErrorCard(message: error) { Task { await load() } }
                    #if DEBUG
                    // Sichtprobe der Notiz-Karte ohne Konto und Backend (Prod liefert
                    // den Beschluss ohne Anmeldung nicht).
                    if ratsDebugValue("RATSLOTSE_DEBUG_NOTES") != nil {
                        NoteCard(model: model, targetKind: "decision", targetKey: String(decisionID))
                    }
                    #endif
                } else {
                    RatsLoadingState(message: "Beschluss wird geladen …")
                        .frame(maxWidth: .infinity, minHeight: 260)
                }
            }
            .frame(maxWidth: 1040, alignment: .leading)
            .padding(18)
        }
        .background(RatsColor.page)
        .navigationTitle("Beschluss")
        .lottiPageTitle(detail?.decision.title, for: .decision(id: decisionID), model: model)
        .navigationBarTitleDisplayMode(.inline)
        .task { await load() }
        // Eigener Takt, gebunden an den Schalter: Der kommt aus
        // `/api/app-config` und ist beim ersten Aufbau der Ansicht oft noch
        // nicht da. Ein einmaliger Aufruf im Ladepfad prüfte ihn zu früh und
        // der Abschnitt blieb weg — gemessen im Simulator.
        .task(id: model.feature("andere-staedte")) { await loadElsewhere() }
        .sheet(item: $previewAttachment) { attachment in
            CouncilAttachmentPreview(attachment: attachment)
        }
    }

    private func load() async {
#if DEBUG
        // `RATSLOTSE_DEBUG_DECISION_FILE`: eine echte Antwort als JSON-Datei vom Mac
        // (der Simulator liest Host-Pfade) — für Bilder ohne Anmeldung.
        if let pfad = ratsDebugValue("RATSLOTSE_DEBUG_DECISION_FILE"),
           let daten = FileManager.default.contents(atPath: pfad),
           let echt = try? JSONDecoder().decode(DecisionDetail.self, from: daten) {
            detail = echt
            error = nil
            return
        }
        if ratsDebugValue("RATSLOTSE_DEBUG_DECISION_DETAIL") == "1",
           let fixture = Self.debugDetail() {
            detail = fixture
            error = nil
            return
        }
#endif
        do {
            async let detailRequest: DecisionDetail = model.api.get("/api/council/decision/\(decisionID)")
            if model.user != nil {
                async let bookmarksRequest: BookmarkPage = model.api.get("/api/bookmarks")
                let (loadedDetail, bookmarks) = try await (detailRequest, bookmarksRequest)
                detail = loadedDetail
                RecentDecisionStore.track(loadedDetail.decision)
                // Under an old id the server answers with the successor.
                bookmarkID = bookmarks.bookmarks.first { $0.decision?.id == loadedDetail.decision.id }?.id
            } else {
                let loadedDetail = try await detailRequest
                detail = loadedDetail
                RecentDecisionStore.track(loadedDetail.decision)
            }
            error = nil
        } catch { self.error = error.localizedDescription }
    }

    /// „In anderen Städten" — eigener Aufruf, der still scheitern darf.
    ///
    /// Der Block ist Zugabe, kein Inhalt der Seite: Ein Fehler hier darf
    /// weder die Fehlermeldung der Seite setzen noch das schon geladene
    /// Detail verdrängen. Ohne den Schalter fragen wir gar nicht erst.
    private func loadElsewhere() async {
        guard model.feature("andere-staedte") else { return }
        do {
            // Die Typangabe steht hier ausgeschrieben, weil `scripts/ios_vertrag.py`
            // die Bindung an der Aufrufstelle abliest: `try?` und ein abgeleiteter
            // Typ wären für den Wächter unsichtbar — und genau dann driftet ein
            // Feldname unbemerkt.
            let antwort: ElsewhereResponse = try await model.api.get(
                "/api/council/decision/\(decisionID)/elsewhere")
            elsewhere = antwort
        } catch {
            elsewhere = nil
        }
    }

#if DEBUG
    private static func debugDetail() -> DecisionDetail? {
        let raw = #"""
        {
          "decision": {
            "id": 1,
            "ksinr": 88,
            "kind": "decision",
            "item_number": "6.5",
            "title": "Haushaltssatzung und Haushaltsplan 2026 mit der mittelfristigen Ergebnis- und Finanzplanung",
            "summary": "Der Rat hat den Haushalt für 2026 beschlossen und damit festgelegt, wofür Oldenburg im kommenden Jahr Geld ausgeben darf.",
            "simple_summary": "Der Rat hat den Haushalt für 2026 beschlossen. Darin steht, welche Projekte Oldenburg bezahlen kann und wo die Stadt im kommenden Jahr Schwerpunkte setzt.",
            "official_text": "Die Haushaltssatzung und der Haushaltsplan 2026 werden einschließlich der mittelfristigen Ergebnis- und Finanzplanung sowie des Investitionsprogramms beschlossen.",
            "committee": "Rat der Stadt",
            "session_date": "2026-02-09",
            "outcome": "accepted",
            "vote": "majority",
            "no_votes": 20,
            "abstentions": 2,
            "factions": ["SPD", "Grüne"],
            "parties": ["SPD", "Grüne"],
            "template_number": "26/0456",
            "raw_result": "mehrheitlich bei 20 Gegenstimmen und 2 Enthaltungen",
            "protocol_url": "https://ratslotse.de",
            "policy_field": "finanzen",
            "policy_tags": ["Haushalt", "Investitionen"],
            "amount_eur": 12400000,
            "importance": 82,
            "official_text_exact": true
          },
          "attendance": [
            {"name":"A","party":"SPD","role":"member"},
            {"name":"B","party":"SPD","role":"member"},
            {"name":"C","party":"CDU","role":"member"},
            {"name":"D","party":"Grüne","role":"member"}
          ],
          "entities": [{"slug":"haushalt-2026","name":"Haushalt 2026"}],
          "present_parties": ["SPD", "CDU", "Grüne", "FDP"],
          "ratsinfo_url": "https://ratslotse.de",
          "template_url": "https://ratslotse.de",
          "template": {
            "template_number":"26/0456",
            "title":"Haushaltssatzung und Haushaltsplan 2026",
            "kind":"Beschlussvorlage",
            "document_url":"https://ratslotse.de",
            "excerpt":"Die Verwaltung legt den Entwurf des Haushaltsplans vor. Er bündelt laufende Aufgaben und geplante Investitionen der Stadt.",
            "office":"Amt für Finanzen",
            "climate_impact":"Mehrere Investitionen betreffen energetische Sanierungen und klimafreundliche Mobilität.",
            "financial_impact":"Die vorgesehenen Investitionen sind in der mittelfristigen Finanzplanung berücksichtigt."
          },
          "attachments": [
            {"document_id":77,"label":"Haushaltsplan 2026 – Gesamtfassung","url":"https://ratslotse.de","is_antrag":0,"antragsteller":[],"status":"ok"},
            {"document_id":78,"label":"Änderungsantrag zum Investitionsprogramm","url":"https://ratslotse.de","is_antrag":1,"antragsteller":["SPD","Grüne"],"status":"ok"}
          ],
          "importance_breakdown": {"score":82,"impact_reason":"Der Beschluss betrifft nahezu alle Aufgaben der Stadt und legt den finanziellen Rahmen für das ganze Jahr fest."},
          "deliberation_path": [
            {"date":"2026-01-21","committee":"Finanzen und Beteiligungen","top":"4","result":"empfohlen","ksinr":87,"future":false},
            {"date":"2026-02-09","committee":"Rat der Stadt","top":"6.5","result":"angenommen","ksinr":88,"future":false}
          ],
          "follow":{"kvonr":901,"following":false},
          "similar": [],
          "sub_votes": []
        }
        """#
        return try? JSONDecoder().decode(DecisionDetail.self, from: Data(raw.utf8))
    }
#endif

    private func toggleBookmark() {
        guard model.user != nil else { model.authPresentation = .login; return }
        struct Body: Codable, Sendable { let kind: String; let decision_id: Int }
        Task {
            isWorking = true
            defer { isWorking = false }
            do {
                if let bookmarkID {
                    try await model.api.sendVoid("/api/bookmarks/\(bookmarkID)", method: .delete)
                    self.bookmarkID = nil
                } else {
                    let bookmark: BookmarkEntry = try await model.api.send(
                        "/api/bookmarks", body: Body(kind: "decision", decision_id: decisionID)
                    )
                    bookmarkID = bookmark.id
                }
            } catch { self.error = error.localizedDescription }
        }
    }

    private func toggleFollow(_ follow: FollowStatus) {
        guard model.user != nil else { model.authPresentation = .login; return }
        Task {
            isWorking = true
            defer { isWorking = false }
            do {
                let updated: FollowStatus = try await model.api.sendWithoutBody(
                    "/api/council/template/\(follow.templateID)/follow",
                    method: follow.following ? .delete : .post
                )
                guard let current = detail else { return }
                detail = current.replacing(follow: updated)
            } catch { self.error = error.localizedDescription }
        }
    }
}

/// Die drei Aktionen unter dem Kopf — und die Zeile, die sie auseinanderhält.
///
/// Folgen und Merken sehen nebeneinander aus wie zweimal dasselbe, sind aber
/// zwei verschiedene Dinge: **Merken** ist eine stille Ablage zum
/// Wiederfinden, **Folgen** ein Abo, das sich von selbst meldet, sobald der
/// Vorgang eine Station weiterkommt (`scripts/check_vorlage_follows.py`).
/// Genau so steht es auch im Schema: „`notify_result` ist bewusst getrennt vom
/// Merken: Eine Ablage ist noch kein Benachrichtigungs-Abo."
///
/// Der Unterschied stand nirgends — der eine Knopf trug ein Wort, der andere
/// ein Symbol, und beide dasselbe Grau (Tims Befund 10.09.2026). Deshalb die
/// Zeile darunter: zwei Halbsätze, die sagen, was jeder von beiden tut.
private struct DecisionActionBar: View {
    let isBookmarked: Bool
    let follow: FollowStatus?
    let shareLink: URL?
    let isWorking: Bool
    let toggleBookmark: () -> Void
    let toggleFollow: (FollowStatus) -> Void

    private var explanation: String? {
        guard let follow else {
            return isBookmarked ? nil : "Merken legt den Beschluss auf deine Merkliste — still, zum Wiederfinden."
        }
        return follow.following
            ? "Du bekommst Bescheid, sobald der Vorgang eine Station weiterkommt. Merken legt ihn nur still auf deine Liste."
            : "Folgen meldet dir jede neue Station im Rat. Merken legt den Beschluss nur still auf deine Liste."
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            actions
            if let explanation {
                Text(explanation)
                    .font(RatsFont.body(11))
                    .foregroundStyle(RatsColor.muted)
                    .fixedSize(horizontal: false, vertical: true)
            }
        }
        .frame(maxWidth: 560, alignment: .leading)
        .animation(.snappy(duration: 0.2), value: follow?.following)
    }

    private var actions: some View {
        HStack(spacing: 10) {
            if let follow {
                Button { toggleFollow(follow) } label: {
                    // Symbol und Beschriftung zusammen in der Mitte. Vorher
                    // standen sie links und ein „+" ganz rechts am Rand — bei
                    // 12 pt neben einer 16-pt-Glocke, mit einem Loch dazwischen,
                    // das mit der Titellänge wuchs (Tims Befund 10.09.2026).
                    // 17 pt ist die Größe der beiden Nachbarknöpfe.
                    HStack(spacing: 9) {
                        RatsIcon(follow.following ? .bellRing : .bellDot, size: 17)
                        Text(follow.following ? "Wird verfolgt" : "Vorgang folgen")
                            .font(RatsFont.body(15, weight: .semibold))
                            .lineLimit(1)
                            .minimumScaleFactor(0.85)
                    }
                    .foregroundStyle(follow.following ? RatsColor.primary : RatsColor.primaryText)
                    .padding(.horizontal, 16)
                    .frame(maxWidth: .infinity, minHeight: 50)
                    .background(follow.following ? RatsColor.primary.opacity(0.10) : RatsColor.primary)
                    .overlay {
                        RoundedRectangle(cornerRadius: 15, style: .continuous)
                            .stroke(RatsColor.primary.opacity(follow.following ? 0.28 : 0), lineWidth: 1)
                    }
                    .clipShape(RoundedRectangle(cornerRadius: 15, style: .continuous))
                }
                .buttonStyle(DecisionActionPressStyle())
                .disabled(isWorking)
                .accessibilityHint(follow.following ? "Beendet die Verfolgung dieses Vorgangs" : "Meldet neue Stationen dieses Vorgangs")
            }

            Button(action: toggleBookmark) {
                DecisionUtilityAction(
                    symbol: .bookmark,
                    active: isBookmarked
                )
            }
            .buttonStyle(DecisionActionPressStyle())
            .disabled(isWorking)
            .accessibilityLabel(isBookmarked ? "Aus Merkliste entfernen" : "Beschluss merken")
            .accessibilityValue(isBookmarked ? "Gemerkt" : "Nicht gemerkt")

            if let shareLink {
                ShareLink(item: shareLink) {
                    DecisionUtilityAction(symbol: .share, active: false)
                }
                .buttonStyle(DecisionActionPressStyle())
                .accessibilityLabel("Beschluss teilen")
            }
        }
    }
}

private struct DecisionUtilityAction: View {
    let symbol: RatsGlyph
    let active: Bool

    var body: some View {
        RatsIcon(symbol, size: 17)
            .foregroundStyle(active ? RatsColor.primaryText : RatsColor.primary)
            .frame(width: 50, height: 50)
            .decisionUtilitySurface(active: active)
    }
}

private struct DecisionActionPressStyle: ButtonStyle {
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .scaleEffect(configuration.isPressed ? 0.96 : 1)
            .opacity(configuration.isPressed ? 0.78 : 1)
            .animation(.snappy(duration: 0.16), value: configuration.isPressed)
    }
}

extension View {
    @ViewBuilder
    func councilMapGlassSurface(cornerRadius: CGFloat) -> some View {
        if #available(iOS 26.0, *) {
            self
                .glassEffect(
                    .regular.tint(RatsColor.card.opacity(0.16)),
                    in: .rect(cornerRadius: cornerRadius)
                )
                .overlay {
                    RoundedRectangle(cornerRadius: cornerRadius, style: .continuous)
                        .stroke(.white.opacity(0.38), lineWidth: 0.8)
                }
                .shadow(color: RatsColor.primary.opacity(0.12), radius: 14, y: 5)
        } else {
            self
                .background {
                    ZStack {
                        RoundedRectangle(cornerRadius: cornerRadius, style: .continuous)
                            .fill(.ultraThinMaterial)
                        RoundedRectangle(cornerRadius: cornerRadius, style: .continuous)
                            .fill(RatsColor.card.opacity(0.68))
                    }
                }
                .overlay {
                    RoundedRectangle(cornerRadius: cornerRadius, style: .continuous)
                        .stroke(.white.opacity(0.48), lineWidth: 1)
                }
                .clipShape(RoundedRectangle(cornerRadius: cornerRadius, style: .continuous))
                .shadow(color: RatsColor.primary.opacity(0.10), radius: 12, y: 4)
        }
    }

    @ViewBuilder
    func decisionUtilitySurface(active: Bool) -> some View {
        if #available(iOS 26.0, *) {
            self
                .glassEffect(
                    .regular.tint(active ? RatsColor.primary.opacity(0.72) : RatsColor.card.opacity(0.22)),
                    in: .rect(cornerRadius: 15)
                )
                .overlay {
                    RoundedRectangle(cornerRadius: 15, style: .continuous)
                        .stroke(active ? RatsColor.primary.opacity(0.36) : .white.opacity(0.30), lineWidth: 0.8)
                }
        } else {
            self
                .background(active ? RatsColor.primary : RatsColor.card)
                .overlay {
                    RoundedRectangle(cornerRadius: 15, style: .continuous)
                        .stroke(active ? RatsColor.primary : RatsColor.border, lineWidth: 1)
                }
                .clipShape(RoundedRectangle(cornerRadius: 15, style: .continuous))
        }
    }
}

private struct DecisionDetailPrimaryLayout: View {
    let detail: DecisionDetail
    let preview: (CouncilAttachment) -> Void

    var body: some View {
        ViewThatFits(in: .horizontal) {
            HStack(alignment: .top, spacing: 18) {
                DecisionNarrativeColumn(detail: detail)
                    .frame(minWidth: 440, maxWidth: .infinity, alignment: .topLeading)
                DecisionFactsColumn(detail: detail, preview: preview)
                    .frame(width: 310, alignment: .topLeading)
            }
            VStack(alignment: .leading, spacing: 20) {
                DecisionNarrativeColumn(detail: detail)
                DecisionFactsColumn(detail: detail, preview: preview)
            }
        }
    }
}

private struct DecisionNarrativeColumn: View {
    let detail: DecisionDetail

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            if let summary = detail.decision.simpleSummary ?? detail.decision.summary,
               !summary.isEmpty {
                LottiDecisionSummary(text: summary)
            }
            if let officialText = detail.decision.officialText, !officialText.isEmpty {
                DecisionOfficialText(text: officialText, exact: detail.decision.officialTextExact)
            }
            if let imageID = detail.planImageID {
                DecisionPlanImage(documentID: imageID)
            }
            if detail.templateDossier != nil || detail.proposalDiff?.contains(where: { $0.first != "=" }) == true {
                DecisionFromTemplateCard(dossier: detail.templateDossier, proposalDiff: detail.proposalDiff)
            }
            if !detail.subVotes.isEmpty {
                DecisionSubvotesCard(subVotes: detail.subVotes, amendments: detail.subvoteAmendments)
            }
            if let template = detail.template {
                DecisionTemplateStory(template: template, decisionTitle: detail.decision.title)
            }
        }
    }
}

private struct DecisionFactsColumn: View {
    let detail: DecisionDetail
    let preview: (CouncilAttachment) -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            DecisionGlanceCard(detail: detail)
            DecisionDocumentsCard(detail: detail, preview: preview)
        }
    }
}

private struct DecisionSubvotesCard: View {
    let subVotes: [DecisionSummary]
    var amendments: [Int: AgendaItemDetail.Amendment] = [:]

    var body: some View {
        VStack(alignment: .leading, spacing: 13) {
            MonoKicker("Änderungsanträge & Teilabstimmungen", trailing: "\(subVotes.count)")
            ForEach(subVotes) { subVote in
                VStack(alignment: .leading, spacing: 5) {
                    Text(subVote.title).font(RatsFont.body(14, weight: .semibold))
                    if let outcome = subVote.outcome { OutcomeBadge(outcome) }
                    if !subVote.factions.isEmpty {
                        Text(subVote.factions.joined(separator: " · "))
                            .font(RatsFont.mono(10)).foregroundStyle(RatsColor.muted)
                    }
                    // Was beantragt wurde — aus dem gelesenen Antrag (Plan § 6.3).
                    if let a = amendments[subVote.id] {
                        if let m = a.meaning {
                            Text(m.text).font(RatsFont.body(14)).foregroundStyle(RatsColor.bodyText)
                                .fixedSize(horizontal: false, vertical: true)
                        }
                        if let diff = a.diff, diff.contains(where: { $0.first != "=" }) {
                            Text(wortdiffText(diff)).font(RatsFont.body(14)).fixedSize(horizontal: false, vertical: true)
                        }
                        if let url = URL(string: a.url) {
                            Link(destination: url) {
                                Text("Antrag im Ratsinfo").font(RatsFont.body(12.5, weight: .medium)).foregroundStyle(RatsColor.primary)
                            }
                        }
                    }
                }
                if subVote.id != subVotes.last?.id { Divider() }
            }
        }
        .ratsCard()
    }
}

private struct DecisionTemplateStory: View {
    let template: CouncilTemplate
    let decisionTitle: String

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            RatsLabel("Verlauf & Begründung", .book)
                .font(RatsFont.body(15, weight: .bold))
                .foregroundStyle(RatsColor.text)
            MonoKicker(template.kind ?? "Beschlussvorlage", trailing: template.number)
            if let title = template.title, title != decisionTitle {
                Text(title).font(RatsFont.body(16, weight: .semibold))
            }
            if let excerpt = template.excerpt, !excerpt.isEmpty {
                DecisionTemplateExcerpt(text: excerpt)
            }
            if let department = template.department {
                RatsLabel(department, .building2)
                    .font(RatsFont.body(12))
                    .foregroundStyle(RatsColor.secondary)
            }
            if let climate = template.climateCheck, !climate.isEmpty {
                DecisionDisclosureLine(symbol: .leaf, title: "Klima-Check", text: climate)
            }
            if let finances = template.financialCheck, !finances.isEmpty {
                DecisionDisclosureLine(symbol: .euro, title: "Was kostet das?", text: finances)
            }
        }
        .ratsCard()
    }
}

/// Der Sachverhalt kommt seit 09/2026 ungekürzt vom Server — manche laufen über
/// zehntausend Zeichen. Deshalb erst fünf Zeilen, der Rest auf Tippen (dieselbe
/// Grammatik wie im Web).
private struct DecisionTemplateExcerpt: View {
    let text: String
    @State private var isExpanded = false

    private var isLong: Bool { text.count > 420 }

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            Text(text)
                .font(RatsFont.reading())
                .foregroundStyle(RatsColor.bodyText)
                .lineSpacing(6)
                .lineLimit(isExpanded || !isLong ? nil : 5)
            if isLong {
                Button {
                    withAnimation(.easeOut(duration: 0.2)) { isExpanded.toggle() }
                } label: {
                    HStack(spacing: 4) {
                        Text(isExpanded ? "Weniger anzeigen" : "Mehr anzeigen")
                            .font(RatsFont.body(12.5, weight: .semibold))
                        RatsIcon(.chevronDown, size: 11)
                            .rotationEffect(.degrees(isExpanded ? 180 : 0))
                    }
                    .foregroundStyle(RatsColor.primary)
                }
                .buttonStyle(RatsPlainButtonStyle())
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }
}

private struct DecisionDetailHeader: View {
    let detail: DecisionDetail
    @Environment(\.horizontalSizeClass) private var horizontalSizeClass
    @State private var showsTags = false

    var body: some View {
        let decision = detail.decision
        VStack(alignment: .leading, spacing: 12) {
            HStack(spacing: 8) {
                if let outcome = decision.outcome {
                    DecisionDetailOutcome(outcome: outcome)
                }
                Spacer(minLength: 0)
                if let score = detail.importance?.score, score >= 55 {
                    RatsLabel("\(score)", .flame)
                        .font(RatsFont.body(10, weight: .bold))
                        .foregroundStyle(RatsColor.warning)
                        .padding(.horizontal, 7)
                        .padding(.vertical, 4)
                        .background(RatsColor.warning.opacity(0.12))
                        .clipShape(RoundedRectangle(cornerRadius: 7, style: .continuous))
                        .accessibilityLabel("Wichtigkeit \(score) von 100")
                }
            }

            Text(metadata)
                .font(RatsFont.metadata())
                .foregroundStyle(RatsColor.muted)
                .fixedSize(horizontal: false, vertical: true)

            Text(decision.title)
                .font(RatsFont.title(24))
                .foregroundStyle(RatsColor.text)
                .lineSpacing(1)
                .fixedSize(horizontal: false, vertical: true)

            if !tags.isEmpty {
                if horizontalSizeClass == .compact {
                    Button {
                        showsTags.toggle()
                    } label: {
                        HStack(spacing: 6) {
                            RatsIcon(.tag, size: 13)
                            Text("\(tags.count) \(tags.count == 1 ? "Stichwort" : "Stichwörter")")
                                .font(RatsFont.metadata())
                            RatsIcon(.chevronDown, size: 12)
                                .rotationEffect(.degrees(showsTags ? 180 : 0))
                        }
                        .foregroundStyle(RatsColor.muted)
                        .frame(minHeight: 44)
                    }
                    .buttonStyle(RatsPlainButtonStyle())
                    .accessibilityValue(showsTags ? "Ausgeklappt" : "Eingeklappt")
                    .accessibilityHint(showsTags ? "Stichwörter ausblenden" : "Stichwörter anzeigen")
                }
                if horizontalSizeClass != .compact || showsTags {
                    tagGrid
                }
            }
        }
        .padding(17)
        .background {
            LinearGradient(
                colors: [RatsColor.primary.opacity(0.10), RatsColor.card.opacity(0.94)],
                startPoint: .topLeading,
                endPoint: .bottomTrailing
            )
        }
        .clipShape(RoundedRectangle(cornerRadius: 22, style: .continuous))
        .overlay {
            RoundedRectangle(cornerRadius: 22, style: .continuous)
                .stroke(RatsColor.primary.opacity(0.18), lineWidth: 1)
        }
    }

    private var tagGrid: some View {
        LazyVGrid(
            columns: [GridItem(.adaptive(minimum: 145), spacing: 7)],
            alignment: .leading,
            spacing: 7
        ) {
            ForEach(tags, id: \.self) { tag in
                RatsLabel(tag, .tag)
                    .font(RatsFont.body(10.5, weight: .semibold))
                    .foregroundStyle(RatsColor.primary)
                    .fixedSize(horizontal: false, vertical: true)
                    .padding(.horizontal, 9)
                    .padding(.vertical, 6)
                    .background(RatsColor.primary.opacity(0.08))
                    .clipShape(RoundedRectangle(cornerRadius: 8, style: .continuous))
            }
        }
    }

    private var metadata: String {
        let decision = detail.decision
        let item = decision.itemNumber.map { "TOP \($0)" }
        let template = decision.templateNumber
        return [decision.committee.map(shortCouncilCommittee), RatsDate.short(decision.sessionDate), item, template]
            .compactMap { $0 }
            .joined(separator: " · ")
    }

    private var tags: [String] {
        let decision = detail.decision
        let field = decision.policyField.map {
            $0.replacingOccurrences(of: "_", with: " ").capitalized
        }
        return [field].compactMap { $0 } + decision.policyTags + detail.entities.map(\.name)
    }
}

private struct DecisionDetailOutcome: View {
    let outcome: String

    var body: some View {
        HStack(spacing: 5) {
            Circle().fill(color).frame(width: 7, height: 7)
            Text(label)
                .font(RatsFont.body(10.5, weight: .semibold))
                .foregroundStyle(RatsColor.bodyText)
        }
        .fixedSize()
    }

    private var label: String {
        switch outcome {
        case "accepted": "Angenommen"
        case "rejected": "Abgelehnt"
        case "postponed": "Vertagt"
        case "noted": "Zur Kenntnis"
        default: outcome.replacingOccurrences(of: "_", with: " ").capitalized
        }
    }

    private var color: Color {
        switch outcome {
        case "accepted": RatsColor.success
        case "rejected": RatsColor.danger
        case "postponed": RatsColor.warning
        default: RatsColor.primary
        }
    }
}

private struct LottiDecisionSummary: View {
    let text: String

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            HStack(spacing: 11) {
                Lotti3DView(scene: .explain, animated: false)
                    .frame(width: 72, height: 64)
                VStack(alignment: .leading, spacing: 2) {
                    Text("LOTTI ERKLÄRT'S EINFACH")
                        .font(RatsFont.metadata())
                        .tracking(0.6)
                        .foregroundStyle(RatsColor.signalInk)
                    Text("Das Wichtigste in Kürze")
                        .font(RatsFont.body(16, weight: .bold))
                        .foregroundStyle(RatsColor.text)
                }
            }
            Text(text)
                .font(RatsFont.reading())
                .foregroundStyle(RatsColor.bodyText)
                .lineSpacing(6)
            RatsLabel("Automatische Kurzfassung – verbindlich sind Vorlage und Protokoll.", .sparkles)
                .font(RatsFont.notice())
                .foregroundStyle(RatsColor.muted)
                .fixedSize(horizontal: false, vertical: true)
        }
        .padding(17)
        .background(RatsColor.signal.opacity(0.065))
        .clipShape(RoundedRectangle(cornerRadius: 20, style: .continuous))
        .overlay {
            RoundedRectangle(cornerRadius: 20, style: .continuous)
                .stroke(RatsColor.signal.opacity(0.23), lineWidth: 1)
        }
    }
}

private struct DecisionOfficialText: View {
    let text: String
    let exact: Bool?
    @State private var isExpanded = true

    var body: some View {
        DisclosureGroup(isExpanded: $isExpanded) {
            Text(text)
                .font(RatsFont.reading())
                .foregroundStyle(RatsColor.bodyText)
                .lineSpacing(6)
                .padding(.top, 10)
        } label: {
            Label {
                VStack(alignment: .leading, spacing: 1) {
                    Text(exact == true ? "Amtlicher Wortlaut" : "Beschluss")
                        .font(RatsFont.body(13.5, weight: .semibold))
                        .foregroundStyle(RatsColor.text)
                    Text(exact == false ? "Zusammengefasst aus dem Sitzungsprotokoll" : "Aus dem Sitzungsprotokoll")
                        .font(RatsFont.metadata())
                        .foregroundStyle(RatsColor.muted)
                }
            } icon: {
                RatsIcon(.fileText, size: 16)
                    .foregroundStyle(RatsColor.primary)
            }
        }
        .tint(RatsColor.primary)
        .ratsCard()
    }
}

private struct DecisionGlanceCard: View {
    let detail: DecisionDetail

    var body: some View {
        let decision = detail.decision
        VStack(alignment: .leading, spacing: 0) {
            RatsLabel("Auf einen Blick", .crosshair)
                .font(RatsFont.body(15, weight: .bold))
                .foregroundStyle(RatsColor.text)

            if let amount = decision.amountEUR {
                DecisionGlanceDivider()
                Text("BETRAG").font(RatsFont.mono(9.5)).foregroundStyle(RatsColor.muted)
                Text(formatDecisionAmount(amount))
                    .font(RatsFont.title(25))
                    .foregroundStyle(RatsColor.signal)
                Text("Im Beschlusstext genannt – automatisch erkannt")
                    .font(RatsFont.body(10)).foregroundStyle(RatsColor.muted)
            }

            if hasVote {
                DecisionGlanceDivider()
                Text("ABSTIMMUNG").font(RatsFont.mono(9.5)).foregroundStyle(RatsColor.muted)
                if let vote = decision.vote {
                    Text(voteLabel(vote).capitalized)
                        .font(RatsFont.body(16, weight: .bold))
                        .foregroundStyle(RatsColor.text)
                        .padding(.top, 3)
                }
                HStack(spacing: 7) {
                    if let noVotes = decision.noVotes { Pill(countedVotes(noVotes, outcome: decision.outcome), symbol: .thumbsDown) }
                    if let abstentions = decision.abstentions { Pill("\(abstentions) enthalten", symbol: .minus) }
                }
                if let result = decision.rawResult, !result.isEmpty {
                    Text("„\(result.trimmingCharacters(in: .whitespacesAndNewlines))“")
                        .font(RatsFont.body(11))
                        .italic()
                        .foregroundStyle(RatsColor.secondary)
                        .padding(.top, 5)
                }
            }

            if !decision.parties.isEmpty {
                DecisionGlanceDivider()
                Text(decision.applicantLabel.uppercased()).font(RatsFont.mono(9.5)).foregroundStyle(RatsColor.muted)
                DecisionPartyGrid(parties: decision.parties)
                    .padding(.top, 5)
            }

            if let importance = detail.importance, let score = importance.score {
                DecisionGlanceDivider()
                HStack {
                    Text("WICHTIGKEIT").font(RatsFont.mono(9.5)).foregroundStyle(RatsColor.muted)
                    Spacer()
                    Text("\(score) / 100").font(RatsFont.mono(10)).foregroundStyle(RatsColor.muted)
                }
                ProgressView(value: Double(score), total: 100)
                    .tint(score >= 70 ? RatsColor.warning : RatsColor.primary)
                    .padding(.vertical, 7)
                if let reason = importance.impactReason, !reason.isEmpty {
                    Text(reason)
                        .font(RatsFont.body(12.5))
                        .foregroundStyle(RatsColor.bodyText)
                        .lineSpacing(3)
                }
            }
        }
        .ratsCard()
    }

    private var hasVote: Bool {
        let decision = detail.decision
        return decision.vote != nil || decision.noVotes != nil || decision.abstentions != nil
    }
}

private struct DecisionGlanceDivider: View {
    var body: some View { Divider().padding(.vertical, 13) }
}

private struct DecisionParticipationBanner: View {
    let participation: CouncilParticipation
    let url: URL

    var body: some View {
        Link(destination: url) {
            HStack(alignment: .top, spacing: 11) {
                RatsIcon(.usersRound, size: 20)
                    .foregroundStyle(RatsColor.primary)
                VStack(alignment: .leading, spacing: 4) {
                    Text("Hier kannst du dich beteiligen")
                        .font(RatsFont.body(14, weight: .bold))
                    Text(participation.title ?? "Beteiligungsverfahren")
                        .font(RatsFont.body(13, weight: .medium))
                    Text([participation.step, participation.until.map { "bis \($0)" }].compactMap { $0 }.joined(separator: " · "))
                        .font(RatsFont.body(10.5))
                        .foregroundStyle(RatsColor.secondary)
                }
                Spacer(minLength: 4)
                RatsIcon(.arrowUpRight, size: 16)
            }
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(14)
            .background(RatsColor.primary.opacity(0.08))
            .clipShape(RoundedRectangle(cornerRadius: 16, style: .continuous))
        }
        .buttonStyle(RatsPlainButtonStyle())
    }
}

private struct DecisionDisclosureLine: View {
    let symbol: RatsGlyph
    let title: String
    let text: String
    @State private var isExpanded = false

    var body: some View {
        DisclosureGroup(isExpanded: $isExpanded) {
            Text(text)
                .font(RatsFont.body(12))
                .foregroundStyle(RatsColor.secondary)
                .lineSpacing(3)
                .padding(.top, 6)
        } label: {
            RatsLabel(title, symbol, size: 12.5)
                .font(RatsFont.body(12.5, weight: .semibold))
                .foregroundStyle(RatsColor.text)
        }
        .tint(RatsColor.primary)
        .padding(.top, 5)
    }
}

private struct DecisionDocumentsCard: View {
    let detail: DecisionDetail
    let preview: (CouncilAttachment) -> Void

    var body: some View {
        if hasDocuments {
            VStack(alignment: .leading, spacing: 11) {
                RatsLabel("Dokumente & Anlagen", .copy)
                    .font(RatsFont.body(15, weight: .bold))
                    .foregroundStyle(RatsColor.text)

                if let raw = detail.templateURL, let url = URL(string: raw) {
                    DecisionDocumentLink(title: "Vorlage im Ratsinfosystem", symbol: .fileText, url: url)
                }
                if let raw = detail.template?.documentURL, let url = URL(string: raw) {
                    DecisionDocumentLink(title: "Vorlage als PDF", symbol: .fileDown, url: url)
                }
                if let raw = detail.decision.protocolURL, let url = URL(string: raw) {
                    DecisionDocumentLink(title: "Sitzungsprotokoll", symbol: .fileText, url: url)
                }
                if let raw = detail.ratsinfoURL, let url = URL(string: raw) {
                    DecisionDocumentLink(title: "Amtliche Quelle", symbol: .landmark, url: url)
                }

                if !detail.attachments.isEmpty {
                    Divider()
                    MonoKicker("Anlagen zum Beschluss", trailing: "\(detail.attachments.count)")
                    ForEach(detail.attachments) { attachment in
                        Button { preview(attachment) } label: {
                            HStack(spacing: 9) {
                                RatsIcon(attachment.isMotion == 1 ? .filePlus : .fileText, size: 12.5)
                                    .foregroundStyle(RatsColor.primary)
                                VStack(alignment: .leading, spacing: 2) {
                                    Text(attachment.label)
                                        .font(RatsFont.sourceTitle(weight: .medium))
                                        .fixedSize(horizontal: false, vertical: true)
                                        .multilineTextAlignment(.leading)
                                    if !attachment.applicants.isEmpty {
                                        Text(attachment.applicants.joined(separator: " · "))
                                            .font(RatsFont.metadata())
                                            .foregroundStyle(RatsColor.muted)
                                    }
                                }
                                Spacer(minLength: 5)
                                RatsIcon(.eye, size: 16).foregroundStyle(RatsColor.muted)
                            }
                            .frame(minHeight: 44)
                            .padding(.vertical, 4)
                        }
                        .buttonStyle(RatsPlainButtonStyle())
                    }
                }
            }
            .ratsCard()
        }
    }

    private var hasDocuments: Bool {
        detail.templateURL != nil || detail.template?.documentURL != nil
            || detail.decision.protocolURL != nil || detail.ratsinfoURL != nil
            || !detail.attachments.isEmpty
    }
}

private struct DecisionDocumentLink: View {
    let title: String
    let symbol: RatsGlyph
    let url: URL

    var body: some View {
        Link(destination: url) {
            HStack(spacing: 9) {
                RatsIcon(symbol, size: 14).foregroundStyle(RatsColor.primary)
                Text(title).font(RatsFont.sourceTitle(weight: .medium))
                    .fixedSize(horizontal: false, vertical: true)
                    .multilineTextAlignment(.leading)
                Spacer()
                RatsIcon(.arrowUpRight, size: 12)
            }
            .foregroundStyle(RatsColor.bodyText)
            .frame(minHeight: 44)
        }
    }
}

private struct DecisionAttendanceCard: View {
    let attendance: [CouncilAttendee]

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            MonoKicker("Anwesenheit", trailing: "\(attendance.count)")
            LazyVGrid(columns: [GridItem(.adaptive(minimum: 90), spacing: 7)], alignment: .leading, spacing: 7) {
                ForEach(Array(partyCounts.enumerated()), id: \.offset) { _, entry in
                    PartyChip(party: entry.party, suffix: "\(entry.count)")
                }
            }
        }
        .ratsCard()
    }

    private var partyCounts: [(party: String, count: Int)] {
        let excluded = Set(["administration", "minutes", "guest"])
        let counts = attendance.reduce(into: [String: Int]()) { result, attendee in
            guard !excluded.contains(attendee.role?.lowercased() ?? ""),
                  let party = attendee.party, !party.isEmpty else { return }
            result[party, default: 0] += 1
        }
        return counts.sorted { lhs, rhs in
            lhs.value == rhs.value ? lhs.key < rhs.key : lhs.value > rhs.value
        }.map { (party: $0.key, count: $0.value) }
    }
}

private struct DecisionPartyCard: View {
    let title: String
    let parties: [String]

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            MonoKicker(title, trailing: "\(parties.count)")
            DecisionPartyGrid(parties: parties)
        }
        .ratsCard()
    }
}

private struct DecisionPartyGrid: View {
    let parties: [String]

    var body: some View {
        LazyVGrid(columns: [GridItem(.adaptive(minimum: 82), spacing: 7)], alignment: .leading, spacing: 7) {
            ForEach(parties, id: \.self) { PartyChip(party: $0) }
        }
    }
}

private struct DecisionPlanImage: View {
    let documentID: Int

    var body: some View {
        if let url = URL(string: "https://ratslotse.de/api/council/plan-bild/\(documentID)") {
            Link(destination: url) {
                VStack(alignment: .leading, spacing: 0) {
                    AsyncImage(url: url) { phase in
                        switch phase {
                        case .success(let image):
                            image.resizable().scaledToFit()
                        case .failure:
                            RatsEmptyState(
                                title: "Planzeichnung nicht verfügbar",
                                message: "Das Bild kann gerade nicht geladen werden.",
                                symbol: .map
                            )
                            .padding(14)
                        default:
                            RatsLoadingState(message: "Planzeichnung wird geladen …")
                                .frame(minHeight: 180)
                        }
                    }
                    Text("Planzeichnung aus der Vorlage – antippen für das vollständige Dokument.")
                        .font(RatsFont.body(10.5))
                        .foregroundStyle(RatsColor.muted)
                        .padding(12)
                }
            }
            .buttonStyle(RatsPlainButtonStyle())
            .background(RatsColor.card)
            .clipShape(RoundedRectangle(cornerRadius: 18, style: .continuous))
            .overlay {
                RoundedRectangle(cornerRadius: 18, style: .continuous)
                    .stroke(RatsColor.border, lineWidth: 1)
            }
        }
    }
}

private func formatDecisionAmount(_ value: Double) -> String {
    if value >= 1_000_000 {
        let number = String(format: "%.1f", value / 1_000_000)
            .replacingOccurrences(of: ".", with: ",")
        return "\(number) Mio. €"
    }
    if value >= 1_000 { return "\(Int(value / 1_000)) Tsd. €" }
    return "\(Int(value)) €"
}

private func shortCouncilCommittee(_ name: String) -> String {
    name
        .replacingOccurrences(of: "Ausschuss für ", with: "")
        .replacingOccurrences(of: "Rat der Stadt", with: "Rat")
}

private extension CouncilConsultationStop {
    init(journey: CouncilJourneyStop) {
        self.init(
            date: journey.sessionDate, committee: journey.committee,
            itemNumber: journey.itemNumber, result: nil,
            sessionID: journey.sessionID, future: nil
        )
    }
}

private extension DecisionDetail {
    func replacing(follow: FollowStatus) -> DecisionDetail {
        DecisionDetail(
            decision: decision, attendance: attendance, entities: entities,
            presentParties: presentParties, ratsinfoURL: ratsinfoURL,
            similar: similar, subVotes: subVotes, templateJourney: templateJourney,
            consultations: consultations, templateURL: templateURL, template: template,
            attachments: attachments, participation: participation, importance: importance,
            follow: follow, planImageID: planImageID
        )
    }
}

private struct CouncilAttachmentPreview: View {
    let label: String
    let remoteURLString: String
    @Environment(\.dismiss) private var dismiss
    @State private var localURL: URL?
    @State private var error: String?

    init(attachment: CouncilAttachment) {
        label = attachment.label
        remoteURLString = attachment.url
    }

    init(agendaAttachment: AgendaAttachment) {
        label = agendaAttachment.label
        remoteURLString = agendaAttachment.url
    }

    var body: some View {
        NavigationStack {
            VStack(spacing: 0) {
                RatsSheetHeader(
                    label,
                    trailingTitle: "Fertig",
                    trailingAction: { dismiss() }
                )
                Group {
                    if let localURL {
                        QuickLookPreview(url: localURL)
                    } else if let error {
                        VStack(spacing: 14) {
                            RatsEmptyState(
                                title: "Dokument nicht verfügbar",
                                message: error,
                                symbol: .fileClock
                            )
                            if let url = URL(string: remoteURLString) {
                                Link(destination: url) {
                                    RatsLabel("Im Browser öffnen", .arrowUpRight)
                                        .frame(maxWidth: .infinity)
                                }
                                .buttonStyle(SecondaryButtonStyle())
                            }
                        }
                        .frame(maxWidth: 520)
                        .padding(18)
                    } else {
                        RatsLoadingState(message: "Dokument wird geladen …")
                            .frame(maxWidth: 520)
                            .padding(18)
                    }
                }
                .frame(maxWidth: .infinity, maxHeight: .infinity)
                .background(RatsColor.page)
            }
            .toolbar(.hidden, for: .navigationBar)
        }
        .task { await download() }
    }

    private func download() async {
        guard localURL == nil, let remoteURL = URL(string: remoteURLString) else {
            error = "Die Dokumentadresse ist ungültig."
            return
        }
        do {
            let (temporaryURL, response) = try await URLSession.shared.download(from: remoteURL)
            guard let http = response as? HTTPURLResponse, (200..<300).contains(http.statusCode) else {
                throw URLError(.badServerResponse)
            }
            let suggestedSuffix = response.suggestedFilename
                .map { URL(fileURLWithPath: $0).pathExtension }
                .flatMap { $0.isEmpty ? nil : $0 }
            let remoteSuffix = remoteURL.pathExtension.lowercased()
            let suffix = suggestedSuffix
                ?? (response.mimeType == "application/pdf" || remoteSuffix == "php" || remoteSuffix.isEmpty
                    ? "pdf"
                    : remoteSuffix)
            let destination = FileManager.default.temporaryDirectory
                .appending(path: "ratslotse-\(UUID().uuidString).\(suffix)")
            try FileManager.default.moveItem(at: temporaryURL, to: destination)
            localURL = destination
        } catch {
            self.error = "Die Anlage konnte nicht geladen werden. \(error.localizedDescription)"
        }
    }
}

private struct QuickLookPreview: UIViewControllerRepresentable {
    let url: URL

    func makeCoordinator() -> Coordinator { Coordinator(url: url) }

    func makeUIViewController(context: Context) -> QLPreviewController {
        let controller = QLPreviewController()
        controller.dataSource = context.coordinator
        return controller
    }

    func updateUIViewController(_ uiViewController: QLPreviewController, context: Context) {}

    final class Coordinator: NSObject, QLPreviewControllerDataSource {
        let url: URL
        init(url: URL) { self.url = url }
        func numberOfPreviewItems(in controller: QLPreviewController) -> Int { 1 }
        func previewController(_ controller: QLPreviewController, previewItemAt index: Int) -> QLPreviewItem {
            url as NSURL
        }
    }
}

private enum SavedCouncilFilter: String, CaseIterable, Identifiable {
    case all = "Alle"
    case open = "Offen"
    case decided = "Entschieden"
    case sessions = "Sitzungen"

    var id: String { rawValue }
}

struct SavedCouncilView: View {
    let model: AppModel
    @State private var bookmarks: [BookmarkEntry] = []
    @State private var follows: [FollowEntry] = []
    @State private var search = ""
    @State private var filter: SavedCouncilFilter = .all
    @State private var workingBookmarks: Set<Int> = []
    @State private var isLoading = true
    @State private var error: String?

    var body: some View {
        ScrollView {
            LazyVStack(alignment: .leading, spacing: 14) {
                HStack(alignment: .top, spacing: 12) {
                    VStack(alignment: .leading, spacing: 5) {
                        MonoKicker("Deine Ratsakte")
                        Text("Gespeichert")
                            .font(RatsFont.title(28))
                        Text("Beschlüsse und Vorlagen, die du später wiederfinden möchtest.")
                            .font(RatsFont.body(13))
                            .foregroundStyle(RatsColor.secondary)
                    }
                    Spacer()
                    RatsGlyphView(glyph: .saved, color: RatsColor.primaryText)
                        .frame(width: 20, height: 20)
                        .frame(width: 44, height: 44)
                        .background(RatsColor.primary)
                        .clipShape(RoundedRectangle(cornerRadius: 13, style: .continuous))
                }

                if isLoading {
                    RatsLoadingState(message: "Merkliste wird geladen …")
                } else if bookmarks.isEmpty && follows.isEmpty && error == nil {
                    RatsEmptyState(
                        title: "Noch nichts gespeichert",
                        message: "Gemerkte Beschlüsse und verfolgte Vorlagen erscheinen hier.",
                        symbol: .bookmark
                    )
                }

                if !bookmarks.isEmpty {
                    savedControls
                    if filteredBookmarks.isEmpty {
                        RatsEmptyState(
                            title: "Nichts Passendes gespeichert",
                            message: "Ändere den Filter oder suche mit einem anderen Begriff.",
                            symbol: .search
                        )
                    } else {
                        MonoKicker("Merkliste", trailing: "\(filteredBookmarks.count) von \(bookmarks.count)")
                        ForEach(filteredBookmarks) { bookmark in
                            savedBookmarkCard(bookmark)
                        }
                    }
                }

                if !follows.isEmpty && filter == .all && search.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
                    MonoKicker("Verfolgte Vorgänge", trailing: "\(follows.count)")
                    ForEach(follows) { follow in
                        HStack(alignment: .top, spacing: 10) {
                            VStack(alignment: .leading, spacing: 7) {
                                Text(follow.title?.isEmpty == false ? follow.title! : (follow.templateNumber ?? "Ohne Titel"))
                                    .font(RatsFont.body(15, weight: .semibold))
                                Text("\(follow.templateNumber ?? "—") · \(follow.stationCount) Stationen")
                                    .font(RatsFont.mono(10)).foregroundStyle(RatsColor.muted)
                                if let next = follow.next {
                                    Text("Als Nächstes: \([next.committee, RatsDate.short(next.date)].compactMap { $0 }.joined(separator: " · "))")
                                        .font(RatsFont.body(12)).foregroundStyle(RatsColor.secondary)
                                }
                                if let url = URL(string: follow.url) {
                                    Link(destination: url) {
                                        RatsLabel("Vorlage im Ratsinfosystem", .arrowUpRight)
                                            .font(RatsFont.body(12, weight: .semibold))
                                    }
                                }
                            }
                            .frame(maxWidth: .infinity, alignment: .leading)
                            Menu {
                                Button(role: .destructive) {
                                    removeFollow(follow)
                                } label: { RatsLabel("Nicht mehr folgen", .bellOff) }
                            } label: {
                                RatsIcon(.ellipsis, size: 16)
                                    .foregroundStyle(RatsColor.secondary)
                                    .frame(width: 32, height: 32)
                            }
                            .accessibilityLabel("Vorgang verwalten")
                        }
                        .ratsCard()
                    }
                }
                if let error {
                    if model.user == nil {
                        ErrorCard(message: error, title: "Anmeldung nötig", actionTitle: "Anmelden") {
                            model.authPresentation = .login
                        }
                    } else {
                        ErrorCard(message: error) { Task { await load() } }
                    }
                }
            }
            .frame(maxWidth: 760, alignment: .leading)
            .padding(18)
        }
        .background(RatsColor.page)
        .navigationTitle("Gespeichert")
        .navigationBarTitleDisplayMode(.inline)
        .refreshable { await load() }
        .task { await load() }
    }

    private var savedControls: some View {
        VStack(spacing: 11) {
            HStack(spacing: 9) {
                RatsIcon(.search, size: 13)
                    .foregroundStyle(RatsColor.muted)
                TextField("Merkliste durchsuchen …", text: $search)
                    .font(RatsFont.body(13))
                    .textFieldStyle(.plain)
                    .submitLabel(.search)
                if !search.isEmpty {
                    Button { search = "" } label: {
                        RatsIcon(.circleX, size: 16)
                            .foregroundStyle(RatsColor.muted)
                    }
                    .buttonStyle(RatsPlainButtonStyle())
                    .accessibilityLabel("Suche leeren")
                }
            }
            .padding(.horizontal, 12)
            .frame(minHeight: 42)
            .background(RatsColor.stage)
            .overlay(RoundedRectangle(cornerRadius: 12, style: .continuous).stroke(RatsColor.border))
            .clipShape(RoundedRectangle(cornerRadius: 12, style: .continuous))

            ScrollView(.horizontal, showsIndicators: false) {
                HStack(spacing: 7) {
                    ForEach(SavedCouncilFilter.allCases) { item in
                        Button { filter = item } label: {
                            Text("\(item.rawValue)  \(filterCount(item))")
                                .font(RatsFont.body(11, weight: .semibold))
                                .foregroundStyle(filter == item ? RatsColor.primaryText : RatsColor.bodyText)
                                .padding(.horizontal, 11)
                                .frame(height: 32)
                                .background(filter == item ? RatsColor.primary : RatsColor.card)
                                .overlay(Capsule().stroke(filter == item ? Color.clear : RatsColor.border))
                                .clipShape(Capsule())
                        }
                        .buttonStyle(RatsPlainButtonStyle())
                    }
                }
            }
        }
        .padding(12)
        .background(RatsColor.card)
        .overlay(RoundedRectangle(cornerRadius: 16, style: .continuous).stroke(RatsColor.border))
        .clipShape(RoundedRectangle(cornerRadius: 16, style: .continuous))
    }

    private func savedBookmarkCard(_ bookmark: BookmarkEntry) -> some View {
        VStack(spacing: 0) {
            HStack(alignment: .top, spacing: 10) {
                savedDestination(bookmark)
                Menu {
                    Button(role: .destructive) {
                        removeBookmark(bookmark)
                    } label: { RatsLabel("Aus Merkliste entfernen", .trash2) }
                } label: {
                    RatsIcon(.ellipsis, size: 16)
                        .foregroundStyle(RatsColor.secondary)
                        .frame(width: 32, height: 32)
                }
                .accessibilityLabel("Eintrag verwalten")
            }
            .padding(14)

            if canNotify(bookmark) {
                Divider().overlay(RatsColor.separator)
                HStack(spacing: 10) {
                    RatsIcon(.bell, size: 12.5)
                        .foregroundStyle(RatsColor.primary)
                    VStack(alignment: .leading, spacing: 2) {
                        Text("Beim Ergebnis benachrichtigen")
                            .font(RatsFont.body(12.5, weight: .semibold))
                        Text("Sobald das öffentliche Protokoll verarbeitet ist.")
                            .font(RatsFont.body(10))
                            .foregroundStyle(RatsColor.secondary)
                    }
                    Spacer(minLength: 4)
                    Toggle("", isOn: Binding(
                        get: { bookmark.notifyResult },
                        set: { setNotification(bookmark, enabled: $0) }
                    ))
                    .labelsHidden()
                    .disabled(workingBookmarks.contains(bookmark.id))
                    .accessibilityLabel("Beim Ergebnis benachrichtigen")
                }
                .padding(.horizontal, 14)
                .padding(.vertical, 11)
                .background(RatsColor.stage.opacity(0.75))
            }
        }
        .background(RatsColor.card)
        .overlay(RoundedRectangle(cornerRadius: RatsRadius.card, style: .continuous).stroke(RatsColor.border))
        .clipShape(RoundedRectangle(cornerRadius: RatsRadius.card, style: .continuous))
    }

    @ViewBuilder
    private func savedDestination(_ bookmark: BookmarkEntry) -> some View {
        if let decision = bookmark.decision {
            NavigationLink(value: AppRoute.decision(id: decision.id)) { savedLabel(bookmark) }
        } else if let sessionID = bookmark.sessionID {
            NavigationLink(value: AppRoute.sessions(ksinr: sessionID, tops: bookmark.itemNumber.map { [$0] } ?? [])) {
                savedLabel(bookmark)
            }
        } else if let url = URL(string: bookmark.url) {
            Link(destination: url) { savedLabel(bookmark) }
        } else {
            savedLabel(bookmark)
        }
    }

    private func savedLabel(_ bookmark: BookmarkEntry) -> some View {
        VStack(alignment: .leading, spacing: 5) {
            Text(bookmark.title).font(RatsFont.body(15, weight: .semibold))
            Text(savedSubtitle(bookmark)).font(RatsFont.body(11)).foregroundStyle(RatsColor.secondary)
            if let preview = bookmark.decision?.simpleSummary ?? bookmark.decision?.summary,
               !preview.isEmpty {
                Text(preview)
                    .font(RatsFont.body(12))
                    .foregroundStyle(RatsColor.secondary)
                    .lineLimit(3)
                    .padding(.top, 2)
            }
            Pill(savedStateLabel(bookmark), symbol: bookmark.decision == nil ? .clock : .check)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .contentShape(Rectangle())
    }

    private var filteredBookmarks: [BookmarkEntry] {
        let needle = search.trimmingCharacters(in: .whitespacesAndNewlines).localizedLowercase
        return bookmarks.filter { bookmark in
            if filter != .all && category(bookmark) != filter { return false }
            guard !needle.isEmpty else { return true }
            let haystack = [
                bookmark.title, bookmark.subtitle, bookmark.itemNumber,
                bookmark.session?.committee, bookmark.session?.location,
                bookmark.decision?.simpleSummary, bookmark.decision?.summary,
            ].compactMap { $0 }.joined(separator: " ").localizedLowercase
            return haystack.contains(needle)
        }
    }

    private func category(_ bookmark: BookmarkEntry) -> SavedCouncilFilter? {
        if bookmark.kind == "session" { return .sessions }
        if bookmark.decision != nil { return .decided }
        if bookmark.kind == "agenda_item" { return .open }
        return nil
    }

    private func filterCount(_ item: SavedCouncilFilter) -> Int {
        guard item != .all else { return bookmarks.count }
        return bookmarks.filter { category($0) == item }.count
    }

    private func canNotify(_ bookmark: BookmarkEntry) -> Bool {
        bookmark.kind == "agenda_item" && bookmark.decision == nil && bookmark.state != "group"
    }

    private func savedSubtitle(_ bookmark: BookmarkEntry) -> String {
        if let decision = bookmark.decision {
            return [decision.committee, RatsDate.short(decision.sessionDate), decision.itemNumber]
                .compactMap { $0 }
                .joined(separator: " · ")
        }
        if let session = bookmark.session {
            return [session.committee, RatsDate.short(session.sessionDate), bookmark.itemNumber]
                .compactMap { $0 }
                .joined(separator: " · ")
        }
        return bookmark.subtitle
    }

    private func savedStateLabel(_ bookmark: BookmarkEntry) -> String {
        if let outcome = bookmark.decision?.outcome { return outcome }
        switch bookmark.state {
        case "upcoming", "open": return "bevorstehend"
        case "decided": return "entschieden"
        case "group": return "Sitzung"
        default: return bookmark.state
        }
    }

    private func load() async {
#if DEBUG
        if ProcessInfo.processInfo.environment["RATSLOTSE_DEBUG_SAVED_FIXTURE"] == "1" {
            installDebugSavedFixture()
            return
        }
#endif
        guard model.user != nil else {
            isLoading = false
            error = "Melde dich an, um deine Merkliste zu sehen."
            return
        }
        isLoading = true
        defer { isLoading = false }
        do {
            async let bookmarkRequest: BookmarkPage = model.api.get("/api/bookmarks")
            async let followRequest: FollowPage = model.api.get("/api/council/follows")
            let responses = try await (bookmarkRequest, followRequest)
            bookmarks = responses.0.bookmarks
            follows = responses.1.follows
            error = nil
        } catch { self.error = error.localizedDescription }
    }

#if DEBUG
    private func installDebugSavedFixture() {
        let data = Data(#"""
        {
          "bookmarks": [
            {
              "id": 701,
              "kind": "agenda_item",
              "title": "Sichere Querung an der Cloppenburger Straße",
              "subtitle": "Verkehrsausschuss · TOP 6",
              "state": "upcoming",
              "url": "https://ratsinfo.oldenburg.de/",
              "ksinr": 8801,
              "item_number": "Ö 6",
              "notify_result": true,
              "session": {
                "ksinr": 8801,
                "committee": "Verkehrsausschuss",
                "session_date": "2026-09-03",
                "session_time": "17:00",
                "location": "Alte Fleiwa",
                "title": "Verkehrsausschuss",
                "n_items": 8
              }
            },
            {
              "id": 702,
              "kind": "decision",
              "title": "Neue Busspuren für Oldenburg",
              "subtitle": "Rat · 26. Aug. 2026",
              "state": "decided",
              "url": "https://ratsinfo.oldenburg.de/",
              "notify_result": false,
              "decision": {
                "id": 9201,
                "title": "Neue Busspuren für Oldenburg",
                "simple_summary": "Der Rat schafft die Grundlage für schnellere und verlässlichere Busverbindungen.",
                "committee": "Rat",
                "session_date": "2026-08-26",
                "outcome": "accepted",
                "item_number": "Ö 10"
              }
            },
            {
              "id": 703,
              "kind": "session",
              "title": "Stadtplanung & Bauen",
              "subtitle": "31. Aug. · 18:00 · 9 TOPs",
              "state": "upcoming",
              "url": "https://ratsinfo.oldenburg.de/",
              "ksinr": 8802,
              "notify_result": false,
              "session": {
                "ksinr": 8802,
                "committee": "Stadtplanung & Bauen",
                "session_date": "2026-08-31",
                "session_time": "18:00",
                "location": "Alte Fleiwa",
                "title": "Stadtplanung & Bauen",
                "n_items": 9
              }
            }
          ]
        }
        """#.utf8)
        bookmarks = (try? JSONDecoder().decode(BookmarkPage.self, from: data).bookmarks) ?? []
        follows = []
        error = nil
        isLoading = false
    }
#endif

    private func removeBookmark(_ bookmark: BookmarkEntry) {
        Task {
            do {
                try await model.api.sendVoid("/api/bookmarks/\(bookmark.id)", method: .delete)
                bookmarks.removeAll { $0.id == bookmark.id }
            } catch { self.error = error.localizedDescription }
        }
    }

    private func removeFollow(_ follow: FollowEntry) {
        Task {
            do {
                let _: FollowStatus = try await model.api.sendWithoutBody(
                    "/api/council/template/\(follow.templateID)/follow", method: .delete
                )
                follows.removeAll { $0.id == follow.id }
            } catch { self.error = error.localizedDescription }
        }
    }

    private func setNotification(_ bookmark: BookmarkEntry, enabled: Bool) {
        guard workingBookmarks.insert(bookmark.id).inserted else { return }
        struct Body: Codable, Sendable { let notify_result: Bool }
        Task {
            defer { workingBookmarks.remove(bookmark.id) }
            do {
                let _: JSONValue = try await model.api.send(
                    "/api/bookmarks/\(bookmark.id)/notification",
                    method: .put,
                    body: Body(notify_result: enabled)
                )
                let page: BookmarkPage = try await model.api.get("/api/bookmarks")
                bookmarks = page.bookmarks
            } catch { self.error = error.localizedDescription }
        }
    }
}

struct SessionRouteView: View {
    let model: AppModel
    let ksinr: Int?
    let tops: [String]

    var body: some View {
        if let ksinr { SessionDetailView(model: model, ksinr: ksinr, highlightedTops: Set(tops), route: .sessions(ksinr: ksinr, tops: tops)) }
        else { SessionListView(model: model) }
    }
}

private struct SessionListView: View {
    let model: AppModel
    @State private var sessions: [CouncilSession] = []
    @State private var error: String?
    @State private var isLoading = true
    @State private var calendarDraft: CalendarDraft?
    @State private var showCalendarSubscription = false

    var body: some View {
        ScrollView {
            LazyVStack(alignment: .leading, spacing: 12) {
                HStack(alignment: .top) {
                    VStack(alignment: .leading, spacing: 5) {
                        MonoKicker("Termine im Rathaus")
                        Text("Sitzungen")
                            .font(RatsFont.title(28))
                        Text("Tagesordnungen, Orte und Zeiten auf einen Blick.")
                            .font(RatsFont.body(13))
                            .foregroundStyle(RatsColor.secondary)
                    }
                    Spacer()
                    // Bis 09/2026 nur Zierde; jetzt der Weg zum Kalender-Abo —
                    // dort, wo man gerade auf Termine schaut.
                    Button { showCalendarSubscription = true } label: {
                        RatsGlyphView(glyph: .calendarPlus, color: RatsColor.primaryText)
                            .frame(width: 20, height: 20)
                            .frame(width: 44, height: 44)
                            .background(RatsColor.primary)
                            .clipShape(RoundedRectangle(cornerRadius: 13, style: .continuous))
                    }
                    .buttonStyle(RatsPlainButtonStyle())
                    .accessibilityLabel("Im Kalender abonnieren")
                }
                if isLoading {
                    RatsLoadingState(message: "Sitzungen werden geladen …")
                } else if sessions.isEmpty && error == nil {
                    RatsEmptyState(
                        title: "Keine Sitzungen gefunden",
                        message: "Sobald neue Termine vorliegen, erscheinen sie an dieser Stelle.",
                        symbol: .calendarClock
                    )
                } else {
                    ForEach(Array(sessions.enumerated()), id: \.element.id) { index, session in
                        if isFirstSessionInYear(at: index) {
                            SessionYearDivider(year: sessionYear(session.sessionDate))
                        }
                        if isFirstSessionOnDay(sessions, at: index) {
                            RatsDayDivider(sessionDayLabel(session.sessionDate), highlighted: isSessionToday(session.sessionDate))
                                .padding(.top, index == 0 ? 0 : 4)
                        }
                        Group {
                            if let ksinr = session.ksinr {
                                NavigationLink(value: AppRoute.sessions(ksinr: ksinr, tops: [])) {
                                    SessionRow(session: session)
                                }
                                .buttonStyle(RatsPlainButtonStyle())
                                .ratsZoomSource(RatsZoomID.session(ksinr))
                            } else {
                                SessionRow(session: session)
                            }
                        }
                        .sessionContextMenu(session, model: model) { requestCalendar(for: session) }
                    }
                }
                if let error { ErrorCard(message: error) { Task { await loadSessions() } } }
            }
            .frame(maxWidth: 760, alignment: .leading)
            .padding(18)
        }
        .background(RatsColor.page)
        .navigationTitle("Sitzungen")
        .navigationBarTitleDisplayMode(.inline)
        .sheet(item: $calendarDraft) { draft in
            CalendarEditSheet(draft: draft, isPresented: Binding(
                get: { calendarDraft != nil }, set: { if !$0 { calendarDraft = nil } }
            ))
        }
        .sheet(isPresented: $showCalendarSubscription) {
            CalendarSubscriptionSheet(model: model)
        }
        .task { await loadSessions() }
    }

    private func requestCalendar(for session: CouncilSession) {
        let link = session.ksinr.flatMap { model.router.universalLink(for: .sessions(ksinr: $0, tops: [])) }
        Task {
            if let draft = await sessionCalendarDraft(for: session, link: link) {
                calendarDraft = draft
            } else {
                error = calendarAccessDeniedMessage
            }
        }
    }

    private func loadSessions() async {
        isLoading = true
        defer { isLoading = false }
        do {
            let page: SessionPage = try await model.api.get(
                "/api/council/sessions",
                query: [
                    .init(name: "scope", value: "upcoming"),
                    .init(name: "limit", value: "100"),
                ]
            )
            sessions = page.sessions
            error = nil
        } catch { self.error = error.localizedDescription }
    }

    private func isFirstSessionInYear(at index: Int) -> Bool {
        guard sessions.indices.contains(index) else { return false }
        return index == 0 || sessionYear(sessions[index - 1].sessionDate) != sessionYear(sessions[index].sessionDate)
    }
}

private func sessionYear(_ raw: String) -> String {
    guard raw.count >= 4 else { return "–" }
    return String(raw.prefix(4))
}

private struct SessionDetailView: View {
    let model: AppModel
    let ksinr: Int
    let highlightedTops: Set<String>
    /// Die Route, unter der die Seite geschoben ist — für Lottis Seitennamen.
    let route: AppRoute
    @State private var detail: SessionDetail?

    /// „Rat · Mo., 12. Okt." — das Gremium allein hieße bei jeder Sitzung
    /// desselben Ausschusses gleich.
    static func lottiTitle(_ detail: SessionDetail) -> String {
        [detail.committee, RatsDate.weekday(detail.sessionDate)].compactMap { $0 }.joined(separator: " · ")
    }
    @State private var error: String?
    @State private var calendarDraft: CalendarDraft?
    @State private var previewAttachment: AgendaAttachment?
    @State private var now = Date.now
    /// The item a tap in „Änderungen an der Tagesordnung" jumped to — marked
    /// like an item from a shared link.
    @State private var jumpedTop: String?

    var body: some View {
        ScrollViewReader { proxy in
            ScrollView {
                VStack(alignment: .leading, spacing: 20) {
                    if let detail {
                        VStack(alignment: .leading, spacing: 9) {
                            MonoKicker([RatsDate.weekday(detail.sessionDate), detail.sessionTime].compactMap { $0 }.joined(separator: " · "))
                            Text(detail.committee).font(RatsFont.title(28))
                            if let location = detail.location { RatsLabel(location, .mapPin) }
                            HStack(spacing: 10) {
                                Button { prepareCalendar(detail) } label: {
                                    RatsLabel("In Kalender", .calendarPlus)
                                }
                                .buttonStyle(SecondaryButtonStyle())
                                // Die geteilte Adresse ist die eigenständige
                                // Sitzungs-Seite: Sie liest sich ohne Konto,
                                // die Sitzungsliste nicht (s. AppRoute).
                                if let link = model.router.universalLink(for: .sessions(ksinr: ksinr, tops: [])) {
                                    ShareLink(item: link) {
                                        RatsLabel("Teilen", .share)
                                    }
                                    .buttonStyle(SecondaryButtonStyle())
                                    .accessibilityLabel("Sitzung teilen")
                                }
                            }
                        }
                        if shouldShowAgendaChanges(detail), let changes = detail.agendaChanges {
                            // Each line leads to its item, like on the web: a
                            // tap scrolls there and marks it; new attachments
                            // open the preview. Only public items have a row.
                            AgendaChangesPanel(
                                changes: changes,
                                jumpable: Set(detail.agendaItems.filter { $0.isPublic != 0 }.map(\.itemNumber)),
                                onJump: { top in jump(to: top, proxy: proxy) },
                                openAttachment: { attachment in
                                    Task { await model.reportUiEvent("agenda_change_attachment") }
                                    previewAttachment = attachment
                                }
                            )
                            .ratsCard()
                            // Measurement `aenderungen-verlinkt` (kern/wirkung.py): the denominator.
                            .task { await model.reportUiEvent("agenda_changes_shown") }
                        }
                        agenda(detail)
                        if let raw = detail.url, let url = URL(string: raw) {
                            // Vorher ein nackter blauer Textlink am Seitenfuß:
                            // Er sah nach nichts aus und stand unter der Karte
                            // in der Luft („sieht nicht aus wie ein Button und
                            // ist extrem ugly", Tim 04.09.2026). Als Knopf
                            // trägt er dieselbe Form wie „In Kalender" und
                            // „Teilen" weiter oben — und das Pfeil-Zeichen
                            // sagt, dass es aus der App hinausgeht.
                            Link(destination: url) {
                                HStack(spacing: 7) {
                                    RatsLabel("Im Ratsinfosystem öffnen", .fileText)
                                    RatsIcon(.arrowUpRight, size: 11)
                                }
                                .frame(maxWidth: .infinity)
                            }
                            .buttonStyle(SecondaryButtonStyle())
                            .padding(.top, 2)
                        }
                    } else if let error {
                        ErrorCard(message: error) { Task { await load() } }
                    } else {
                        RatsLoadingState(message: "Sitzung wird geladen …")
                            .frame(maxWidth: .infinity, minHeight: 260)
                    }
                }
                .frame(maxWidth: 760, alignment: .leading)
                .padding(18)
            }
            .onChange(of: detail != nil) { _, loaded in
#if DEBUG
                // Visual QA of the jump without tapping: the Behandlungsart line.
                if loaded, ratsDebugValue("RATSLOTSE_DEBUG_SESSION_CHANGES") == "sprung" {
                    Task {
                        try? await Task.sleep(for: .seconds(1))
                        jump(to: "Ö 9", proxy: proxy)
                    }
                    return
                }
#endif
                guard loaded, let first = highlightedTops.first else { return }
                withAnimation { proxy.scrollTo(first, anchor: .center) }
            }
        }
        .background(RatsColor.page)
        .navigationTitle("Sitzung")
        .lottiPageTitle(detail.map(Self.lottiTitle), for: route, model: model)
        .navigationBarTitleDisplayMode(.inline)
        .task {
            await load()
            await model.reportBadgeEvent("sitzung")
        }
        .task {
            // Solange die Übertragung einen frischen Stand liefert, holt die
            // Tagesordnung ihn alle 20 s nach — der laufende Punkt wandert
            // dann von selbst.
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
        do { detail = try await model.api.get("/api/council/session/\(ksinr)") }
        catch { self.error = error.localizedDescription }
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

    private func agenda(_ detail: SessionDetail) -> some View {
        let publicItems = detail.agendaItems.filter { $0.isPublic != 0 }
        // Der Stand aus der Übertragung, solange er frisch ist: Der laufende
        // Punkt (oder Block) bekommt die rote Marke.
        let liveState = detail.liveState.flatMap { LiveStateText.isFresh($0, now: now) ? $0 : nil }
        let running = LiveStateText.runningKeys(liveState, agendaKeys: publicItems.map { LiveStateText.itemKey($0.itemNumber) })
        return VStack(alignment: .leading, spacing: 0) {
            MonoKicker("Tagesordnung", trailing: "\(publicItems.count) öffentlich")
                .padding(.bottom, 7)

            if let liveState, let topLabel = LiveStateText.topLabel(liveState) {
                // Über der Liste EINMAL, woher die Marke stammt — ehrlich
                // mit Verzug, wie im Web (Ehrlichkeit als Designprinzip).
                Text("Live: \(topLabel) läuft gerade — aus der Übertragung, Stand \(LiveStateText.agoText(liveState, now: now)), unter einer Minute Verzug.")
                    .font(RatsFont.body(11))
                    .foregroundStyle(RatsColor.secondary)
                    .fixedSize(horizontal: false, vertical: true)
                    .padding(.bottom, 9)
            }

            ForEach(Array(publicItems.enumerated()), id: \.element.id) { index, item in
                SessionAgendaRow(
                    item: item,
                    isHighlighted: highlightedTops.contains(item.itemNumber) || jumpedTop == item.itemNumber,
                    isLive: running.contains(LiveStateText.itemKey(item.itemNumber)),
                    // Teilen MIT diesem Punkt: Wer den Link öffnet, landet in
                    // der Sitzung und direkt auf dieser Zeile.
                    shareLink: model.router.universalLink(
                        for: .sessions(ksinr: ksinr, tops: [item.itemNumber])
                    ),
                    openAttachment: { previewAttachment = $0 }
                )
                    .id(item.itemNumber)
                // Die eigene Seite des Punkts (Schalter `punkt-seite`), wie im Web.
                if model.feature("punkt-seite") {
                    Button { model.navigation.append(.agendaItem(ksinr: ksinr, item: item.itemNumber)) } label: {
                        RatsLabel("Zum Punkt", .arrowRight)
                    }
                    .font(RatsFont.body(13, weight: .medium))
                    .foregroundStyle(RatsColor.primary)
                    .frame(minHeight: 44)
                }

                if index < publicItems.count - 1 {
                    Divider()
                        .overlay(RatsColor.separator)
                }
            }
        }
        .ratsCard()
    }

    /// A tap in „Änderungen an der Tagesordnung": scroll to the item and mark it.
    private func jump(to top: String, proxy: ScrollViewProxy) {
        jumpedTop = top
        Task { await model.reportUiEvent("agenda_change_jump") }
        withAnimation { proxy.scrollTo(top, anchor: .center) }
    }

    private func shouldShowAgendaChanges(_ detail: SessionDetail) -> Bool {
        guard detail.agendaChanges?.isEmpty == false else { return false }
        return detail.sessionDate >= Self.apiDayFormatter.string(from: .now)
    }

    private static let apiDayFormatter: DateFormatter = {
        let formatter = DateFormatter()
        formatter.calendar = Calendar(identifier: .gregorian)
        formatter.locale = Locale(identifier: "en_US_POSIX")
        formatter.dateFormat = "yyyy-MM-dd"
        return formatter
    }()

    private func prepareCalendar(_ detail: SessionDetail) {
        Task {
            let store = EKEventStore()
            guard (try? await store.requestFullAccessToEvents()) == true else {
                error = "Kalenderzugriff wurde nicht erlaubt. Du kannst ihn in den Einstellungen freigeben."
                return
            }
            // Oldenburger Ortszeit, nicht die des Geräts (SessionClock).
            let start = SessionClock.start(day: detail.sessionDate, time: detail.sessionTime) ?? .now
            calendarDraft = CalendarDraft(
                title: detail.committee,
                start: start,
                end: start.addingTimeInterval(3 * 3600),
                location: detail.location,
                notes: detail.url
            )
        }
    }
}

private struct AgendaChangesPanel: View {
    let changes: [AgendaChange]
    /// Item numbers that have a row on this page.
    let jumpable: Set<String>
    let onJump: (String) -> Void
    let openAttachment: (AgendaAttachment) -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            HStack(alignment: .top, spacing: 10) {
                RatsGlyphView(glyph: .history, color: RatsColor.warning)
                    .frame(width: 18, height: 18)
                    .frame(width: 34, height: 34)
                    .background(RatsColor.warningTint)
                    .clipShape(RoundedRectangle(cornerRadius: 10, style: .continuous))
                VStack(alignment: .leading, spacing: 2) {
                    Text("Änderungen an der Tagesordnung")
                        .font(RatsFont.body(14, weight: .semibold))
                        .foregroundStyle(RatsColor.text)
                    Text("Neu hinzugefügte, geänderte oder entfernte Punkte")
                        .font(RatsFont.body(11))
                        .foregroundStyle(RatsColor.secondary)
                }
            }

            ForEach(Array(changes.enumerated()), id: \.offset) { index, change in
                if index > 0 { Divider().overlay(RatsColor.separator) }
                VStack(alignment: .leading, spacing: 8) {
                    MonoKicker(
                        index == 0 ? "Zuletzt geändert" : "Davor",
                        trailing: agendaChangeDateLabel(change.changedAt)
                    )
                    ForEach(Array(change.lines.enumerated()), id: \.offset) { _, line in
                        AgendaChangeLineRow(
                            line: line,
                            jumpTarget: line.top.flatMap { jumpable.contains($0) ? $0 : nil },
                            onJump: onJump,
                            openAttachment: openAttachment
                        )
                    }
                }
            }
        }
        .accessibilityElement(children: .contain)
    }
}

private struct AgendaChangeLineRow: View {
    let line: AgendaChangeLine
    /// The item to jump to, if it has a row on this page.
    let jumpTarget: String?
    let onJump: (String) -> Void
    let openAttachment: (AgendaAttachment) -> Void

    var body: some View {
        HStack(alignment: .top, spacing: 9) {
            RoundedRectangle(cornerRadius: 2, style: .continuous)
                .fill(accent)
                .frame(width: 3)
            VStack(alignment: .leading, spacing: 5) {
                if let jumpTarget {
                    Button { onJump(jumpTarget) } label: {
                        HStack(alignment: .top, spacing: 6) {
                            text
                            RatsIcon(.chevronRight, size: 10)
                                .foregroundStyle(RatsColor.muted)
                                .padding(.top, 3)
                        }
                        .contentShape(Rectangle())
                    }
                    .buttonStyle(RatsPlainButtonStyle())
                    .accessibilityElement(children: .combine)
                    .accessibilityHint("Springt zum Punkt in der Tagesordnung")
                } else {
                    text.accessibilityElement(children: .combine)
                }
                ForEach(line.attachments) { attachment in
                    Button { openAttachment(attachment) } label: {
                        HStack(spacing: 6) {
                            RatsIcon(.paperclip, size: 10)
                            Text(attachment.label)
                                .font(RatsFont.body(11, weight: .semibold))
                                .lineLimit(1)
                                .truncationMode(.tail)
                        }
                        .foregroundStyle(RatsColor.primary)
                        .frame(maxWidth: .infinity, minHeight: 28, alignment: .leading)
                        .contentShape(Rectangle())
                    }
                    .buttonStyle(RatsPlainButtonStyle())
                    .accessibilityLabel("Anlage öffnen: \(attachment.label)")
                }
            }
            .frame(maxWidth: .infinity, alignment: .leading)
        }
    }

    private var text: some View {
        VStack(alignment: .leading, spacing: 3) {
            HStack(alignment: .firstTextBaseline, spacing: 6) {
                Text(line.label)
                    .font(RatsFont.body(12.5, weight: .semibold))
                    // Primary like the web: the head says that the line leads somewhere.
                    .foregroundStyle(jumpTarget != nil ? RatsColor.primary : RatsColor.text)
                    .strikethrough(isRemoved, color: RatsColor.muted)
                if line.isNonPublic {
                    Text("nichtöffentlich")
                        .font(RatsFont.mono(8.5, weight: .medium))
                        .foregroundStyle(RatsColor.muted)
                        .padding(.horizontal, 6)
                        .padding(.vertical, 3)
                        .background(RatsColor.stage)
                        .clipShape(Capsule())
                }
            }
            Text(line.title)
                .font(RatsFont.body(12.5))
                .foregroundStyle(isRemoved ? RatsColor.muted : RatsColor.secondary)
                .strikethrough(isRemoved, color: RatsColor.muted)
                .fixedSize(horizontal: false, vertical: true)
                .multilineTextAlignment(.leading)
            if let detail = line.detail, !detail.isEmpty {
                Text(detail)
                    .font(RatsFont.body(10.5))
                    .foregroundStyle(RatsColor.muted)
                    .fixedSize(horizontal: false, vertical: true)
                    .multilineTextAlignment(.leading)
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    private var isRemoved: Bool { line.kind == "removed" }

    private var accent: Color {
        switch line.kind {
        case "new": RatsColor.success
        case "removed": RatsColor.danger
        case "changed", "moved", "template", "attachments": RatsColor.warning
        default: RatsColor.border
        }
    }
}

private func agendaChangeDateLabel(_ raw: String) -> String {
    let date = raw.count >= 10 ? String(raw.prefix(10)) : raw
    return RatsDate.short(date) ?? date
}

private struct FlexibleChips: View {
    let items: [String]
    var body: some View {
        ViewThatFits(in: .horizontal) {
            HStack { ForEach(items, id: \.self) { Pill($0) } }
            VStack(alignment: .leading) { ForEach(items, id: \.self) { Pill($0) } }
        }
    }
}

private struct SessionAgendaRow: View {
    let item: AgendaItem
    let isHighlighted: Bool
    /// Läuft GERADE — nach dem Stand der Übertragung (`LiveStateText.runningKeys`).
    var isLive: Bool = false
    let shareLink: URL?
    let openAttachment: (AgendaAttachment) -> Void

    /// Nummer und Teilen stehen ÜBER dem Text, nicht daneben.
    ///
    /// Vorher war die Zeile dreispaltig: links die TOP-Nummer als gefüllte
    /// Plakette (31 pt Mindestbreite plus Polster), rechts ein 30 pt breiter
    /// Teilen-Knopf, dazu zweimal 12 pt Abstand — auf einem iPhone gingen so
    /// gut 90 pt von rund 340 an zwei Elemente, die niemand liest. Titel und
    /// Kurzfassung, also das Einzige, worum es geht, brachen dafür früher um
    /// („für den Namen des TOPs und die Zusammenfassung relativ wenig Platz",
    /// Tim 04.09.2026).
    ///
    /// Jetzt trägt eine Kopfzeile die Nummer als Mono-Kicker, dahinter die
    /// Vorlage und ganz rechts das Teilen-Zeichen; darunter läuft der Text
    /// über die VOLLE Breite. Das ist zugleich die Anordnung der Web-Ansicht
    /// — dieselbe Sache soll auf beiden Geräten gleich gebaut sein.
    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            HStack(alignment: .firstTextBaseline, spacing: 8) {
                // Die Plakette bleibt — sie kostet hier keine Textbreite mehr,
                // und als nackte graue Ziffer war die Nummer bei 10 pt kaum
                // noch zu lesen („kann man fast gar nicht mehr lesen", Tim).
                Text(item.itemNumber)
                    .font(RatsFont.mono(12, weight: .semibold))
                    .tracking(0.3)
                    .foregroundStyle(RatsColor.primary)
                    .padding(.horizontal, 6)
                    .padding(.vertical, 2)
                    .background(RatsColor.primary.opacity(isHighlighted ? 0.16 : 0.08))
                    .clipShape(RoundedRectangle(cornerRadius: 5, style: .continuous))
                    .fixedSize()
                if let template = item.templateNumber, !template.isEmpty {
                    Text("Vorlage \(template)")
                        .font(RatsFont.mono(11))
                        .foregroundStyle(RatsColor.muted)
                        .lineLimit(1)
                        .truncationMode(.middle)
                }
                Spacer(minLength: 8)
                if let shareLink {
                    ShareLink(item: shareLink) {
                        RatsIcon(.share, size: 13)
                            .foregroundStyle(RatsColor.muted)
                            // 28 pt statt 30, und die Fläche ragt nach oben
                            // aus der Kicker-Zeile heraus, statt eine eigene
                            // Spalte aufzumachen.
                            .frame(width: 28, height: 22)
                            .contentShape(Rectangle())
                    }
                    .buttonStyle(RatsPlainButtonStyle())
                    .accessibilityLabel("Tagesordnungspunkt \(item.itemNumber) teilen")
                }
            }
            .padding(.trailing, -4)

            if isLive {
                // Dieselbe Bauform wie die LIVE-Zeile der Karte, an der
                // Zeile: Dieser Punkt ist gerade dran.
                HStack(spacing: 6) {
                    ZStack {
                        Circle().fill(RatsColor.danger.opacity(0.18)).frame(width: 12, height: 12)
                        Circle().fill(RatsColor.danger).frame(width: 6, height: 6)
                    }
                    .accessibilityHidden(true)
                    Text("LÄUFT GERADE")
                        .font(RatsFont.mono(9, weight: .semibold))
                        .tracking(0.8)
                }
                .foregroundStyle(RatsColor.danger)
            }

            if item.isUrgent {
                // Ein Dringlichkeitsantrag steht nicht in der ursprünglichen
                // Tagesordnung. Ohne die Marke liest er sich wie ein
                // gewöhnlicher Punkt — das Web sagt es seit 08/2026, die App
                // schwieg.
                HStack(spacing: 5) {
                    RatsIcon(.flame, size: 12)
                    Text("Dringlichkeitsantrag")
                        .font(RatsFont.body(12, weight: .semibold))
                }
                .foregroundStyle(RatsColor.signal)
            }

            Text(item.title)
                .font(RatsFont.body(15, weight: .semibold))
                .foregroundStyle(RatsColor.text)
                .fixedSize(horizontal: false, vertical: true)
                .frame(maxWidth: .infinity, alignment: .leading)

            if let summary = item.summary, !summary.isEmpty {
                // „Kurzfassung" sagt, dass hier eine Maschine zusammengefasst
                // hat — dieselbe Ehrlichkeit wie im Web.
                Text(summary)
                    .font(RatsFont.body(13))
                    .foregroundStyle(RatsColor.secondary)
                    .fixedSize(horizontal: false, vertical: true)
                    .frame(maxWidth: .infinity, alignment: .leading)
            }

            if !item.attachments.isEmpty {
                VStack(alignment: .leading, spacing: 4) {
                    ForEach(item.attachments) { attachment in
                        Button { openAttachment(attachment) } label: {
                            HStack(spacing: 6) {
                                RatsIcon(.paperclip, size: 10)
                                Text(attachment.label)
                                    .font(RatsFont.body(11, weight: .semibold))
                                    .lineLimit(1)
                                    .truncationMode(.tail)
                                RatsIcon(.arrowUpRight, size: 8)
                            }
                            .foregroundStyle(RatsColor.primary)
                            .frame(maxWidth: .infinity, alignment: .leading)
                            .contentShape(Rectangle())
                        }
                        .buttonStyle(RatsPlainButtonStyle())
                        .accessibilityLabel("Anlage öffnen: \(attachment.label)")
                    }
                }
                .padding(.top, 2)
            }
        }
        .padding(.horizontal, isHighlighted || isLive ? 10 : 0)
        .padding(.vertical, 13)
        // Läuft gerade: weiche rote Tönung mit Rand — keine dunkle Fläche im
        // hellen Design (Tims Regel), die Marke trägt die Farbe.
        .background(isLive ? RatsColor.danger.opacity(0.06)
                    : isHighlighted ? RatsColor.primary.opacity(0.07) : Color.clear)
        .overlay(
            RoundedRectangle(cornerRadius: 10, style: .continuous)
                .stroke(isLive ? RatsColor.danger.opacity(0.22) : Color.clear)
        )
        .clipShape(RoundedRectangle(cornerRadius: 10, style: .continuous))
        .accessibilityElement(children: .contain)
    }
}

struct CalendarDraft: Identifiable {
    let id = UUID()
    let title: String
    let start: Date
    let end: Date
    let location: String?
    let notes: String?
}

struct CalendarEditSheet: UIViewControllerRepresentable {
    let draft: CalendarDraft
    @Binding var isPresented: Bool

    func makeCoordinator() -> Coordinator { Coordinator(isPresented: $isPresented) }

    func makeUIViewController(context: Context) -> EKEventEditViewController {
        let store = EKEventStore()
        let event = EKEvent(eventStore: store)
        event.title = draft.title
        event.startDate = draft.start
        event.endDate = draft.end
        event.location = draft.location
        event.notes = draft.notes
        event.calendar = store.defaultCalendarForNewEvents
        let controller = EKEventEditViewController()
        controller.eventStore = store
        controller.event = event
        controller.editViewDelegate = context.coordinator
        return controller
    }

    func updateUIViewController(_ uiViewController: EKEventEditViewController, context: Context) {}

    final class Coordinator: NSObject, EKEventEditViewDelegate {
        @Binding var isPresented: Bool
        init(isPresented: Binding<Bool>) { _isPresented = isPresented }
        func eventEditViewController(_ controller: EKEventEditViewController, didCompleteWith action: EKEventEditViewAction) {
            isPresented = false
        }
    }
}
