import Foundation
import RatslotseAPI
import RatslotseDesign
import SwiftUI

/// Ein kompakter Rückblick, auch nach Monaten: Arten → Gremien → Sitzungen.
struct TodayUpdatesWidget: View {
    let model: AppModel
    let refreshID: Int
    @Environment(\.scenePhase) private var scenePhase
    @State private var state: TodayUpdates?
    @State private var failed = false
    @State private var loading = false
    @State private var requestID = UUID()
    /// Bumped after every mark/restore so expanded committees reload their list.
    @State private var revision = 0
    /// Marked in this window — hidden at once, before the reload arrives.
    @State private var dismissed: Set<String> = []
    @State private var busy = false
    @State private var seenFailed = false

    var body: some View {
        // Beim ersten Besuch NICHT „Neu bei Ratslotse": So heißt die
        // Release-Karte direkt darüber (dieselbe Regel wie im Web).
        RatsWidget(state?.firstVisit == true ? "Dein erster Rückblick" : "Seit deinem letzten Besuch", accent: .buoy, glyph: .history) {
            VStack(alignment: .leading, spacing: 12) {
                if state == nil && !failed {
                    HStack(spacing: 10) {
                        ProgressView()
                        Text("Dein Rückblick wird geladen.").font(RatsFont.notice())
                    }.foregroundStyle(RatsColor.secondary).padding(.vertical, 16)
                }
                if failed {
                    Text("Der Rückblick konnte nicht \(state == nil ? "geladen" : "aktualisiert") werden.")
                        .font(RatsFont.notice()).foregroundStyle(RatsColor.secondary)
                    Button("Erneut versuchen") { Task { await load() } }
                        .frame(minHeight: 44).disabled(loading)
                }
                if let state {
                    Text(state.firstVisit ? "Zum Einstieg: die letzten sieben Tage."
                         : "Seit \(dateLabel(state.since)) – auch außerhalb deiner Themen.")
                        .font(RatsFont.notice()).foregroundStyle(RatsColor.secondary)
                    if state.total > 0 {
                        VStack(spacing: 0) {
                            let kinds = ["agenda", "agenda_change", "protocol"].filter { kind in state.groups.contains { $0.kind == kind } }
                            ForEach(kinds, id: \.self) { kind in
                                if kind != kinds.first { Divider().overlay(RatsColor.separator) }
                                TodayUpdateSection(model: model, window: state, kind: kind, groups: state.groups.filter { $0.kind == kind }, seen: seenAction)
                                    .id("\(state.until)-\(kind)")
                            }
                        }
                    } else if (state.hidden ?? 0) > 0 {
                        Text("Alles gesehen.").font(RatsFont.sourceTitle(weight: .semibold))
                    } else {
                        Text("Keine neuen relevanten Ratsunterlagen in diesem Zeitraum.")
                            .font(RatsFont.sourceTitle(weight: .semibold))
                        Text("Hier erscheinen Tagesordnungen für Sitzungen ab heute und ergänzte Protokolle mit ihren Ergebnissen.")
                            .font(RatsFont.notice()).foregroundStyle(RatsColor.secondary)
                    }
                    if seenFailed {
                        Text("Das hat nicht geklappt. Bitte versuch es noch einmal.")
                            .font(RatsFont.notice()).foregroundStyle(RatsColor.secondary)
                    }
                    footer(state)
                }
            }
        }
        .task(id: "\(refreshID)-\(scenePhase)") {
            guard scenePhase == .active else { return }
            await load()
        }
    }

    /// `nil` while the server does not know the feature yet (`hidden` missing,
    /// e.g. production before the release) — then there are no check buttons.
    private var seenAction: SeenAction? {
        guard state?.hidden != nil else { return nil }
        return SeenAction(busy: busy, revision: revision, dismissed: dismissed) { selection in
            Task { await markSeen(selection) }
        }
    }

    /// "Alles gesehen" sits at the bottom, not in the header: next to the long
    /// title it would wrap into a second line (Tim, 03.12.2026).
    @ViewBuilder private func footer(_ state: TodayUpdates) -> some View {
        if let hidden = state.hidden, state.total > 0 || hidden > 0 {
            Divider().overlay(RatsColor.separator)
            HStack(spacing: 12) {
                if state.total > 0 {
                    Button { Task { await markSeen(SeenSelection()) } } label: {
                        HStack(spacing: 8) {
                            RatsIcon(.circleCheck, size: 18)
                            Text("Alles gesehen").font(RatsFont.notice(weight: .semibold))
                        }.foregroundStyle(RatsColor.primary).frame(minHeight: 44).contentShape(Rectangle())
                    }.buttonStyle(.plain).disabled(busy)
                }
                Spacer(minLength: 0)
                if hidden > 0 {
                    Button { Task { await restore() } } label: {
                        Text("Wieder einblenden (\(hidden))").font(RatsFont.notice())
                            .foregroundStyle(RatsColor.secondary).frame(minHeight: 44).contentShape(Rectangle())
                    }.buttonStyle(.plain).disabled(busy)
                        .accessibilityLabel(hidden == 1 ? "1 gesehenen Eintrag wieder einblenden" : "\(hidden) gesehene Einträge wieder einblenden")
                }
            }
        }
    }

    private func markSeen(_ selection: SeenSelection) async {
        guard let state, !busy else { return }
        busy = true
        seenFailed = false
        dismissed.formUnion(selection.ids ?? [])
        do {
            let request = SeenRequest(since: state.since, until: state.until, selection: selection)
            let result: TodayUpdates = try await model.api.send("/api/today/updates/seen", body: request, as: TodayUpdates.self)
            apply(result)
            AccessibilityNotification.Announcement("Als gesehen markiert.").post()
        } catch {
            dismissed.subtract(selection.ids ?? [])
            seenFailed = true
        }
        busy = false
    }

    private func restore() async {
        guard let state, !busy else { return }
        busy = true
        seenFailed = false
        do {
            let result: TodayUpdates = try await model.api.sendWithoutBody("/api/today/updates/seen", method: .delete, query: [
                .init(name: "since", value: state.since), .init(name: "until", value: state.until),
            ], as: TodayUpdates.self)
            dismissed = []
            apply(result)
        } catch {
            seenFailed = true
        }
        busy = false
    }

    private func apply(_ result: TodayUpdates) {
        state = result
        revision += 1
    }

    private func load() async {
        let request = UUID()
        requestID = request
        loading = true
        failed = false
        do {
            try await model.api.sendVoid("/api/today/visit")
            let result: TodayUpdates = try await model.api.get("/api/today/updates")
            guard !Task.isCancelled, requestID == request else { return }
            if result.since != state?.since || result.until != state?.until { dismissed = [] }
            state = result
        } catch {
            guard !Task.isCancelled, requestID == request else { return }
            failed = true
        }
        loading = false
    }
}

private struct TodayUpdateSection: View {
    let model: AppModel
    let window: TodayUpdates
    let kind: String
    let groups: [TodayUpdateGroup]
    let seen: SeenAction?
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @Environment(\.dynamicTypeSize) private var typeSize
    @State private var expanded = false
    @State private var visible = 4
    @ScaledMetric(relativeTo: .title) private var countWidth: CGFloat = 54
    /// Centre of the first digit of the count — where the section's line runs down.
    @ScaledMetric(relativeTo: .title) private var digitCentre: CGFloat = 8
    /// The committees sit under the section title, not under the count. At
    /// accessibility sizes the count column would leave them no room, so they
    /// only step in a little there.
    private var childIndent: CGFloat { typeSize.isAccessibilitySize ? 14 : countWidth + 12 }
    private var lineInset: CGFloat { typeSize.isAccessibilitySize ? 0 : digitCentre - 1 }
    private var count: Int { groups.reduce(0) { $0 + $1.count } }
    private var firstDate: String { groups.map(\.firstSessionDate).min() ?? "" }
    private var lastDate: String { groups.map(\.lastSessionDate).max() ?? "" }
    private var title: String {
        kind == "protocol" ? "Protokolle & Ergebnisse" : kind == "agenda" ? "Neue Tagesordnungen" : "Tagesordnungen geändert"
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            Button { expanded.toggle() } label: {
                HStack(spacing: 12) {
                    Text("\(count)").font(RatsFont.title(28)).monospacedDigit().foregroundStyle(RatsColor.primary)
                        .frame(minWidth: countWidth, alignment: .leading)
                    VStack(alignment: .leading, spacing: 4) {
                        Text(title).font(RatsFont.sourceTitle(weight: .semibold)).foregroundStyle(RatsColor.text)
                        Text(kind == "protocol" ? "\(groups.count) \(groups.count == 1 ? "Gremium" : "Gremien") · \(dateRange(firstDate, lastDate))"
                             : "Für Sitzungen ab heute · nächster Termin \(dateLabel(firstDate))")
                            .font(RatsFont.metadata()).foregroundStyle(RatsColor.secondary)
                    }.frame(maxWidth: .infinity, alignment: .leading)
                    RatsIcon(.chevronDown, size: 15).rotationEffect(.degrees(expanded ? 180 : 0))
                        .foregroundStyle(RatsColor.secondary).accessibilityHidden(true)
                }.padding(.vertical, 16).contentShape(Rectangle())
            }.buttonStyle(UpdateButtonStyle()).accessibilityValue(expanded ? "Geöffnet" : "Geschlossen")
                .seenButton(seen, SeenSelection(kind: kind), label: "\(title): alle als gesehen markieren")
            if expanded {
                VStack(alignment: .leading, spacing: 0) {
                    ForEach(Array(groups.prefix(visible).enumerated()), id: \.element.committee) { index, group in
                        if index > 0 { Divider().overlay(RatsColor.separator) }
                        TodayUpdateGroupRow(model: model, window: window, group: group, seen: seen)
                    }
                    if visible < groups.count {
                        Button("Weitere Gremien (\(groups.count - visible))") { visible += 4 }
                            .font(RatsFont.notice(weight: .semibold)).frame(minHeight: 44)
                    }
                }
                .padding(.leading, childIndent)
                // The section's own line, from under the count down to its last
                // committee: the rows below read as this section's, not as the
                // start of the next one (Tim, 04.12.2026).
                .overlay(alignment: .leading) {
                    Capsule().fill(RatsColor.primary.opacity(0.3)).frame(width: 2)
                        .padding(.leading, lineInset).padding(.bottom, 4)
                        .accessibilityHidden(true)
                }
                .padding(.bottom, 12).transition(reduceMotion ? .identity : .opacity)
            }
        }
        // An open section is one tinted surface: header and committees together.
        .padding(.horizontal, expanded ? 10 : 0)
        .background {
            if expanded {
                RoundedRectangle(cornerRadius: 14, style: .continuous).fill(RatsColor.primary.opacity(0.05))
            }
        }
        .padding(.horizontal, expanded ? -10 : 0)
        .padding(.vertical, expanded ? 6 : 0)
        .animation(reduceMotion ? nil : .easeInOut(duration: 0.2), value: expanded)
    }
}

private struct TodayUpdateGroupRow: View {
    let model: AppModel
    let window: TodayUpdates
    let group: TodayUpdateGroup
    let seen: SeenAction?
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @State private var expanded = false
    private var noun: String { group.kind == "protocol" ? "Protokolle" : "Sitzungen" }

    var body: some View {
        if group.count == 1 {
            TodayUpdateLink(model: model, item: group.latest, seen: seen)
        } else {
            VStack(alignment: .leading, spacing: 0) {
                Button { expanded.toggle() } label: {
                    HStack(spacing: 12) {
                        VStack(alignment: .leading, spacing: 4) {
                            Text(RatsCommittee.short(group.committee)).font(RatsFont.sourceTitle(weight: .semibold)).foregroundStyle(RatsColor.text)
                            Text("\(group.count) \(group.kind == "protocol" ? "Protokolle" : "Sitzungen") · \(dateRange(group.firstSessionDate, group.lastSessionDate))")
                                .font(RatsFont.metadata()).foregroundStyle(RatsColor.secondary)
                        }.frame(maxWidth: .infinity, alignment: .leading)
                        RatsIcon(.chevronDown, size: 15).rotationEffect(.degrees(expanded ? 180 : 0))
                            .foregroundStyle(RatsColor.secondary).accessibilityHidden(true)
                    }.padding(.vertical, 12).contentShape(Rectangle())
                }.buttonStyle(UpdateButtonStyle()).accessibilityValue(expanded ? "Geöffnet" : "Geschlossen")
                    .accessibilityLabel("\(group.committee), \(group.count) \(noun), \(dateRange(group.firstSessionDate, group.lastSessionDate))")
                    .seenButton(seen, SeenSelection(kind: group.kind, committee: group.committee),
                                label: "\(group.committee): alle \(noun) als gesehen markieren")
                if expanded {
                    TodayGroupEntries(model: model, window: window, group: group, seen: seen)
                        .padding(.leading, 12)
                        .overlay(alignment: .leading) {
                            Rectangle().fill(RatsColor.separator).frame(width: 1).accessibilityHidden(true)
                        }
                        .transition(reduceMotion ? .identity : .opacity)
                }
            }.animation(reduceMotion ? nil : .easeInOut(duration: 0.2), value: expanded)
        }
    }
}

private struct TodayGroupEntries: View {
    let model: AppModel
    let window: TodayUpdates
    let group: TodayUpdateGroup
    let seen: SeenAction?
    @State private var items: [TodayUpdate] = []
    @State private var total = 0
    @State private var loading = true
    @State private var failed = false
    @AccessibilityFocusState private var focusedUpdate: String?

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            if loading && items.isEmpty {
                HStack { ProgressView(); Text("Sitzungen werden geladen.").font(RatsFont.notice()) }.padding(.vertical, 12)
            }
            if failed {
                Text("Die Sitzungen konnten nicht geladen werden.").font(RatsFont.notice()).foregroundStyle(RatsColor.secondary)
                Button("Erneut versuchen") { Task { await load() } }.frame(minHeight: 44).disabled(loading)
            }
            let shown = items.filter { !(seen?.dismissed.contains($0.id) ?? false) }
            ForEach(shown) { item in
                TodayUpdateLink(model: model, item: item, inGroup: true, seen: seen)
                    .accessibilityFocused($focusedUpdate, equals: item.id)
                if item.id != shown.last?.id { Divider().overlay(RatsColor.separator) }
            }
            if items.count < total {
                Button(loading ? "Wird geladen …" : "Weitere Sitzungen (\(total - items.count))") { Task { await load() } }
                    .font(RatsFont.notice(weight: .semibold)).frame(minHeight: 44).disabled(loading)
            }
        }
        .task { await load() }
        // After a mark/restore: the same entries again from the top, without
        // what was taken out — in one swap, no spinner.
        .onChange(of: seen?.revision) { Task { await load(reset: true) } }
    }

    private func load(reset: Bool = false) async {
        loading = true
        failed = false
        do {
            let result: TodayUpdates = try await model.api.get("/api/today/updates", query: [
                .init(name: "since", value: window.since), .init(name: "until", value: window.until),
                .init(name: "kind", value: group.kind), .init(name: "committee", value: group.committee),
                .init(name: "offset", value: "\(reset ? 0 : items.count)"),
                .init(name: "limit", value: "\(reset ? min(max(items.count, 3), 50) : 3)"),
            ])
            guard !Task.isCancelled else { return }
            let firstNew = items.isEmpty || reset ? nil : result.items.first?.id
            items = reset ? result.items : items + result.items
            total = result.total
            if let firstNew { focusedUpdate = firstNew }
        } catch {
            guard !Task.isCancelled else { return }
            failed = true
        }
        loading = false
    }
}

private struct TodayUpdateLink: View {
    let model: AppModel
    let item: TodayUpdate
    var inGroup = false
    var seen: SeenAction?
    var body: some View {
        Button { model.navigation.append(.sessions(ksinr: item.ksinr, tops: [])) } label: {
            HStack(spacing: 12) {
                VStack(alignment: .leading, spacing: 4) {
                    Text(inGroup ? "Sitzung vom \(dateLabel(item.sessionDate))" : RatsCommittee.short(item.committee))
                        .font(RatsFont.sourceTitle(weight: .semibold)).foregroundStyle(RatsColor.text)
                    Text((inGroup ? "Ergänzt am \(dateLabel(item.arrived))" : "Sitzung vom \(dateLabel(item.sessionDate))") +
                         (item.kind == "protocol" && item.decisionCount > 0 ? " · \(item.decisionCount) \(item.decisionCount == 1 ? "Ergebnis" : "Ergebnisse")" : ""))
                        .font(RatsFont.metadata()).foregroundStyle(RatsColor.secondary)
                }.frame(maxWidth: .infinity, alignment: .leading)
                RatsIcon(.chevronRight, size: 15).foregroundStyle(RatsColor.secondary).accessibilityHidden(true)
            }.padding(.vertical, 12).contentShape(Rectangle())
        }.buttonStyle(UpdateButtonStyle())
            .accessibilityLabel("\(item.committee). Sitzung vom \(dateLabel(item.sessionDate)). \(item.decisionCount > 0 ? "\(item.decisionCount) Ergebnisse. " : "")Bei Ratslotse ergänzt am \(dateLabel(item.arrived)).")
            .accessibilityHint("Öffnet die Sitzung mit ihren Unterlagen.")
            .seenButton(seen, SeenSelection(ids: [item.id]),
                        label: "\(item.committee), Sitzung vom \(dateLabel(item.sessionDate)) als gesehen markieren")
    }
}

/// What a check button takes out of the review — single entries, a committee
/// group, a whole kind or (all empty) everything. The server resolves it
/// against the window.
private struct SeenSelection: Sendable {
    var ids: [String]?
    var kind: String?
    var committee: String?
}

private struct SeenRequest: Encodable, Sendable {
    let since: String
    let until: String
    let ids: [String]?
    let kind: String?
    let committee: String?
    init(since: String, until: String, selection: SeenSelection) {
        self.since = since
        self.until = until
        ids = selection.ids
        kind = selection.kind
        committee = selection.committee
    }
}

/// Handed down to every row that can be checked off.
private struct SeenAction {
    let busy: Bool
    let revision: Int
    let dismissed: Set<String>
    let mark: (SeenSelection) -> Void
}

private extension View {
    /// The row, plus a ringed check on its right. A ring, not a bare check, so
    /// it never reads as a second chevron next to the row's own (Tim, 03.12.2026).
    @ViewBuilder func seenButton(_ seen: SeenAction?, _ selection: SeenSelection, label: String) -> some View {
        if let seen {
            HStack(spacing: 4) {
                self
                Button { seen.mark(selection) } label: {
                    RatsIcon(.circleCheck, size: 20).foregroundStyle(RatsColor.secondary)
                        .frame(width: 44, height: 44).contentShape(Circle())
                }.buttonStyle(.plain).disabled(seen.busy).accessibilityLabel(label)
            }
        } else {
            self
        }
    }
}

private struct UpdateButtonStyle: ButtonStyle {
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    func makeBody(configuration: Configuration) -> some View {
        configuration.label.background(RatsColor.primary.opacity(configuration.isPressed ? 0.045 : 0))
            .clipShape(RoundedRectangle(cornerRadius: 8))
            .scaleEffect(configuration.isPressed && !reduceMotion ? 0.99 : 1)
            .animation(reduceMotion ? nil : .easeOut(duration: 0.16), value: configuration.isPressed)
    }
}

private func dateLabel(_ value: String) -> String { RatsDate.short(value) ?? value }
private func dateRange(_ first: String, _ last: String) -> String {
    first == last ? dateLabel(first) : "\(dateLabel(first)) – \(dateLabel(last))"
}

private struct TodayUpdates: Decodable, Sendable {
    let since: String
    let until: String
    let firstVisit: Bool
    let total: Int
    /// Checked off in this window. Optional: production only knows it after
    /// the release, and without it there are no check buttons.
    let hidden: Int?
    let counts: [String: Int]
    let items: [TodayUpdate]
    let groups: [TodayUpdateGroup]
    enum CodingKeys: String, CodingKey {
        case since, until, total, hidden, counts, items, groups
        case firstVisit = "first_visit"
    }
}
private struct TodayUpdateGroup: Decodable, Sendable {
    let kind: String
    let committee: String
    let count: Int
    let firstSessionDate: String
    let lastSessionDate: String
    let latest: TodayUpdate
    enum CodingKeys: String, CodingKey {
        case kind, committee, count, latest
        case firstSessionDate = "first_session_date"
        case lastSessionDate = "last_session_date"
    }
}
private struct TodayUpdate: Decodable, Sendable, Identifiable {
    let id: String
    let kind: String
    let ksinr: Int
    let arrived: String
    let committee: String
    let sessionDate: String
    let decisionCount: Int
    enum CodingKeys: String, CodingKey {
        case id, kind, ksinr, arrived, committee
        case sessionDate = "session_date"
        case decisionCount = "decision_count"
    }
}
