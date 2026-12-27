import RatslotseAPI
import RatslotseDesign
import SwiftUI

extension AppModel {
    var hasSessionPreparation: Bool { feature("eigene-sitzungen") && (user?.can("council_tools") ?? false) }
}

/// The coming sessions of the committees one sits in, each with the items
/// there is to prepare (`/werkzeuge/sitzungsvorbereitung`, flag
/// `eigene-sitzungen`, permission `council_tools`). A row leads to the page of
/// the item; nothing is told here a second time.
struct SessionPreparationView: View {
    let model: AppModel
    @State private var data: SessionPreparation?
    @State private var error: String?
    @State private var open: Set<Int> = []
    @State private var choosing = false

    var body: some View {
        if !model.featuresLoaded {
            RatsLoadingState(message: "Sitzungen werden geladen …").padding(18)
        } else if !model.hasSessionPreparation {
            RatsEmptyState(title: "Für Ratsmitglieder",
                           message: "Die Sitzungsvorbereitung gehört zu den Werkzeugen für die Ratsarbeit.",
                           symbol: .clipboardList)
                .padding(18)
                .frame(maxWidth: 760, maxHeight: .infinity, alignment: .top)
        } else {
            page
        }
    }

    private var page: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 20) {
                // The bar above already says „Sitzungsvorbereitung".
                NotesBoard(kicker: "Für die Ratsarbeit",
                           title: data.map { $0.person == nil } ?? false ? "Für wen bereitest du vor?" : "Deine nächsten Sitzungen",
                           lotti: .explain) {
                    if let data, !data.people.isEmpty { personMenu(data) }
                }
                if let data {
                    if data.person == nil {
                        note("Wähle dich aus oder das Ratsmitglied, für das du arbeitest. Dann stehen hier die Sitzungen der Gremien.")
                    } else {
                        content(data)
                    }
                } else if let error {
                    ErrorCard(message: error) { Task { await load() } }
                } else {
                    RatsLoadingState(message: "Sitzungen werden geladen …")
                }
            }
            .frame(maxWidth: 980, alignment: .leading)
            .padding(18)
            .frame(maxWidth: .infinity)
        }
        .background(RatsColor.page)
        .refreshable { await load() }
        // Opened by a link at a cold start, the account arrives later.
        .task(id: model.user?.id) { if data == nil { await load() } }
        .lottiPageTitle("Sitzungsvorbereitung", for: .sessionPreparation, model: model)
    }

    private func note(_ text: String) -> some View {
        Text(text)
            .font(RatsFont.body(14.5))
            .foregroundStyle(RatsColor.secondary)
            .fixedSize(horizontal: false, vertical: true)
    }

    // MARK: Whose committees?

    private func personMenu(_ data: SessionPreparation) -> some View {
        let name = data.people.flatMap(\.members).first { $0.slug == data.person }?.name
        return Menu {
            ForEach(data.people) { group in
                Menu(group.name) {
                    ForEach(group.members) { member in
                        Button(member.name) { choose(member.slug) }
                    }
                }
            }
            if data.person != nil {
                Divider()
                Button("Zuordnung aufheben", role: .destructive) { choose(nil) }
            }
        } label: {
            HStack(spacing: 8) {
                VStack(alignment: .leading, spacing: 2) {
                    Text("RATSMITGLIED")
                        .font(RatsFont.mono(9.5))
                        .tracking(0.8)
                        .foregroundStyle(RatsColor.muted)
                    Text(name ?? "Bitte wählen")
                        .font(RatsFont.body(15, weight: .semibold))
                        .foregroundStyle(RatsColor.text)
                        .lineLimit(1)
                }
                Spacer(minLength: 4)
                RatsIcon(.chevronDown, size: 14).foregroundStyle(RatsColor.secondary)
            }
            .padding(.horizontal, 14)
            .padding(.vertical, 10)
            .background(RatsColor.card, in: RoundedRectangle(cornerRadius: 12, style: .continuous))
            .overlay(RoundedRectangle(cornerRadius: 12, style: .continuous).stroke(RatsColor.border))
            .opacity(choosing ? 0.6 : 1)
        }
        .disabled(choosing)
        .frame(maxWidth: 420)
        .accessibilityLabel("Ratsmitglied: \(name ?? "nicht gewählt")")
    }

    private func choose(_ slug: String?) {
        choosing = true
        Task {
            defer { choosing = false }
            do {
                try await model.api.sendVoid("/api/tools/person", method: .put, body: CouncilPersonChoice(slug: slug))
                open = []
                await load()
            } catch { model.alertMessage = error.localizedDescription }
        }
    }

    // MARK: Sessions

    @ViewBuilder
    private func content(_ data: SessionPreparation) -> some View {
        if data.sessions.isEmpty {
            note("Für deine nächsten Sitzungen gibt es noch keine Tagesordnung.")
            if !data.recent.isEmpty {
                MonoKicker("Zuletzt")
                list(data.recent)
            }
        } else {
            list(data.sessions)
        }
        if !data.dates.isEmpty { dates(data.dates) }
    }

    private func list(_ sessions: [PreparationSession]) -> some View {
        VStack(alignment: .leading, spacing: 10) {
            ForEach(sessions) { session in
                PreparationCard(model: model, session: session, isOpen: open.contains(session.ksinr)) {
                    withAnimation(.snappy(duration: 0.25)) {
                        if open.remove(session.ksinr) == nil { open.insert(session.ksinr) }
                    }
                }
            }
        }
    }

    private func dates(_ dates: [PreparationDate]) -> some View {
        VStack(alignment: .leading, spacing: 10) {
            MonoKicker("Noch ohne Tagesordnung")
            VStack(spacing: 0) {
                ForEach(Array(dates.enumerated()), id: \.element.id) { index, date in
                    if index > 0 { Divider().overlay(RatsColor.border) }
                    HStack(alignment: .firstTextBaseline, spacing: 12) {
                        Text(Committee.short(date.committee))
                            .font(RatsFont.body(15))
                            .foregroundStyle(RatsColor.text)
                            .fixedSize(horizontal: false, vertical: true)
                        Spacer(minLength: 0)
                        Text(RatsDate.weekday(date.sessionDate) ?? date.sessionDate)
                            .font(RatsFont.body(14))
                            .foregroundStyle(RatsColor.secondary)
                            .fixedSize()
                    }
                    .padding(.horizontal, 14)
                    .padding(.vertical, 12)
                    .accessibilityElement(children: .combine)
                }
            }
            .background(RatsColor.card, in: RoundedRectangle(cornerRadius: 16, style: .continuous))
            .overlay(RoundedRectangle(cornerRadius: 16, style: .continuous).stroke(RatsColor.border))
        }
    }

    private func load() async {
        do {
            let loaded: SessionPreparation = try await model.api.get("/api/tools/preparation")
            // The next session is open; whoever closed it keeps it closed.
            if data?.person != loaded.person || data == nil, let next = loaded.sessions.first { open = [next.ksinr] }
            data = loaded
            error = nil
        } catch is CancellationError {
        } catch {
            if data == nil { self.error = error.localizedDescription }
        }
    }
}

/// One session: the head opens and closes it, below stand its items — or, while
/// closed, the names of the important ones.
private struct PreparationCard: View {
    let model: AppModel
    let session: PreparationSession
    let isOpen: Bool
    let toggle: () -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            Button(action: toggle) { head }
                .buttonStyle(RatsPlainButtonStyle())
                .accessibilityValue(isOpen ? "Geöffnet" : "Geschlossen")
                .accessibilityHint(isOpen ? "Schließt die Punkte" : "Zeigt die Punkte")
            if isOpen {
                Divider().overlay(RatsColor.border)
                PreparationItems(model: model, ksinr: session.ksinr)
            } else if !session.highlights.isEmpty {
                Divider().overlay(RatsColor.border)
                highlights
            }
        }
        .background(RatsColor.card)
        .clipShape(RoundedRectangle(cornerRadius: 16, style: .continuous))
        .overlay(RoundedRectangle(cornerRadius: 16, style: .continuous).stroke(RatsColor.border))
    }

    private var head: some View {
        HStack(spacing: 14) {
            if let asset = CommitteeCopy.imageAssetName(session.committee) {
                Image(asset).resizable().scaledToFill().scaleEffect(1.1)
                    .frame(width: 60, height: 60)
                    .clipShape(RoundedRectangle(cornerRadius: 13, style: .continuous))
                    .accessibilityHidden(true)
            } else {
                RatsIcon(Committee.glyph(session.committee), size: 22)
                    .foregroundStyle(RatsColor.primary)
                    .frame(width: 60, height: 60)
                    .background(RatsColor.primary.opacity(0.1), in: RoundedRectangle(cornerRadius: 13, style: .continuous))
            }
            VStack(alignment: .leading, spacing: 3) {
                Text(Committee.short(session.committee))
                    .font(RatsFont.body(16.5, weight: .semibold))
                    .foregroundStyle(RatsColor.text)
                    .fixedSize(horizontal: false, vertical: true)
                Text([RatsDate.weekday(session.sessionDate), session.sessionTime.map { "\($0.prefix(5)) Uhr" }]
                    .compactMap { $0 }.joined(separator: " · "))
                    .font(RatsFont.body(14))
                    .foregroundStyle(RatsColor.secondary)
                Text([session.items == 1 ? "1 Punkt" : "\(session.items) Punkte", role].compactMap { $0 }.joined(separator: " · "))
                    .font(RatsFont.body(14))
                    .foregroundStyle(RatsColor.secondary)
            }
            .multilineTextAlignment(.leading)
            Spacer(minLength: 0)
            RatsIcon(.chevronDown, size: 15)
                .foregroundStyle(RatsColor.muted)
                .rotationEffect(.degrees(isOpen ? 180 : 0))
        }
        .padding(12)
        .contentShape(Rectangle())
        .accessibilityElement(children: .combine)
    }

    private var role: String? {
        switch session.office {
        case "chair": "Vorsitz"
        case "deputy": "stellv. Vorsitz"
        default: session.voting ? nil : "beratend"
        }
    }

    private var highlights: some View {
        VStack(alignment: .leading, spacing: 6) {
            ForEach(session.highlights, id: \.self) { title in
                HStack(alignment: .firstTextBaseline, spacing: 8) {
                    RatsIcon(.star, size: 12)
                        .foregroundStyle(RatsColor.signal)
                        .accessibilityLabel("Wichtig")
                    Text(title)
                        .font(RatsFont.body(14))
                        .foregroundStyle(RatsColor.bodyText)
                        .lineLimit(2)
                }
                .accessibilityElement(children: .combine)
            }
        }
        .padding(14)
        .frame(maxWidth: .infinity, alignment: .leading)
    }
}

/// The items of an open session, drawn as on the session page. Loaded with the
/// card: a session nobody opens is not fetched.
private struct PreparationItems: View {
    let model: AppModel
    let ksinr: Int
    @State private var page: SessionPageData?
    @State private var error: String?

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            if let page {
                let numbers = page.itemNumbers.filter { page.item($0)?.ownPage == true }
                ForEach(numbers, id: \.self) { number in
                    Button { model.navigation.append(.agendaItem(ksinr: ksinr, item: number)) } label: {
                        AgendaItemRow(model: model, page: page, number: number,
                                      isFirst: number == numbers.first, isLast: number == numbers.last,
                                      compact: true, compactLines: 3)
                    }
                    .buttonStyle(RatsPlainButtonStyle())
                    .accessibilityHint("Öffnet den Punkt")
                }
                Divider().overlay(RatsColor.border)
                Button { model.navigation.append(.sessions(ksinr: ksinr, tops: [])) } label: {
                    HStack(spacing: 6) {
                        Text("Ganze Tagesordnung").font(RatsFont.body(14.5, weight: .semibold))
                        RatsIcon(.chevronRight, size: 13)
                    }
                    .foregroundStyle(RatsColor.primary)
                    .frame(maxWidth: .infinity, minHeight: 48)
                    .contentShape(Rectangle())
                }
                .buttonStyle(RatsPlainButtonStyle())
            } else if let error {
                ErrorCard(message: error) { Task { await load() } }.padding(12)
            } else {
                RatsLoadingState(message: "Punkte werden geladen …").padding(12)
            }
        }
        .task(id: ksinr) { if page == nil { await load() } }
    }

    private func load() async {
        do {
            let detail: SessionDetail = try await model.api.get("/api/council/session/\(ksinr)")
            page = SessionPageData(detail: detail, now: Date())
            error = nil
        } catch is CancellationError {
        } catch { self.error = error.localizedDescription }
    }
}
