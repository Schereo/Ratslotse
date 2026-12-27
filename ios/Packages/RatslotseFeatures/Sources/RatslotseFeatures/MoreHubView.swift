import RatslotseAPI
import RatslotseDesign
import SwiftUI

/// Das Mehr-Menü: ein Blatt mit Zeilen, keine eigene Navigation.
///
/// **Jede Zeile schließt das Blatt und öffnet ihre Seite im Stapel der App.**
/// Bis 10/2026 hatte das Blatt einen eigenen `NavigationStack`: Analyse,
/// Ideen, Abos, Merkliste und Quiz öffneten sich IN ihm. Die Links auf diesen
/// Seiten schieben aber auf den Stapel der App (`model.navigation`) — der lag
/// unter dem Blatt. Ein Tipp auf eine Idee unter „Gerade in Bewegung" öffnete
/// sie deshalb unsichtbar dahinter; zu sehen war sie erst, wenn man das Blatt
/// wegwischte (gefunden beim Drehen der Clips für 3.0.0, die genau diesen Weg
/// zeigen). Und im Blatt gab es keinen Lotti-Knopf.
///
/// Statt jeden Link der fünf Seiten auf zwei Stapel umzustellen, gibt es nur
/// noch einen: Die Seiten sind Routen wie jede andere. Damit gelten dort
/// Zurück-Geste, Kopfzeile, Lotti samt Seitenkontext — und jeder Link führt
/// sichtbar weiter. `tests/test_ios_lotti_blatt.py` hält fest, dass hier kein
/// zweiter Stapel wieder entsteht.
struct MoreHubView: View {
    let model: AppModel
    let openCouncil: (CouncilSection) -> Void
    let openAccount: () -> Void
    let openTour: () -> Void
    @Environment(\.dismiss) private var dismiss
    @Environment(\.horizontalSizeClass) private var horizontalSizeClass
    @Environment(\.openURL) private var openURL
    /// The budget section on the web — the one address the phone's "Mehr"
    /// sheet and the iPad sidebar both open.
    static let haushaltURL = URL(string: "https://ratslotse.de/haushalt")!
    @State private var showsFeedback = ProcessInfo.processInfo.environment["RATSLOTSE_DEBUG_FEEDBACK"] == "1"

    var body: some View {
        VStack(spacing: 0) {
            HStack {
                Text("Mehr entdecken")
                    .font(RatsFont.title(22))
                    .foregroundStyle(RatsColor.text)
                Spacer()
                Button { dismiss() } label: {
                    Text("×")
                        .font(RatsFont.body(23, weight: .medium))
                        .foregroundStyle(RatsColor.bodyText)
                        .frame(width: 38, height: 38)
                        .background(RatsColor.card)
                        .overlay(Circle().stroke(RatsColor.border))
                        .clipShape(Circle())
                }
                .buttonStyle(RatsPressButtonStyle())
                .accessibilityLabel("Mehr schließen")
            }
            .padding(.horizontal, 18)
            .padding(.top, 20)
            .padding(.bottom, 14)
            .background(RatsColor.page)
            Divider().overlay(RatsColor.separator)

            ScrollView {
                VStack(alignment: .leading, spacing: 20) {
                    profileCard
                    if horizontalSizeClass == .regular {
                        HStack(alignment: .top, spacing: 18) {
                            VStack(spacing: 20) {
                                councilGroup
                                if hasTools { toolsGroup }
                            }
                            .frame(maxWidth: .infinity, alignment: .top)
                            personalGroup.frame(maxWidth: .infinity, alignment: .top)
                        }
                        HStack(alignment: .top, spacing: 18) {
                            ratslotseGroup.frame(maxWidth: .infinity, alignment: .top)
                            VStack(spacing: 14) {
                                logoutButton
                                legalFooter
                            }
                            .frame(maxWidth: .infinity, alignment: .top)
                        }
                    } else {
                        councilGroup
                        if hasTools { toolsGroup }
                        personalGroup
                        ratslotseGroup
                        logoutButton
                        legalFooter
                    }
                }
                .frame(maxWidth: horizontalSizeClass == .regular ? 980 : 680, alignment: .leading)
                .padding(.horizontal, 18)
                .padding(.top, 16)
                .padding(.bottom, 30)
            }
            .background(RatsColor.page)
        }
        .presentationDragIndicator(.hidden)
        .sheet(isPresented: $showsFeedback) {
            NativeFeedbackView(model: model)
                .ratsLargeSheet()
        }
#if DEBUG
        // Für die Sichtprobe: eine Zeile „antippen", ohne den Simulator zu
        // steuern — derselbe Weg wie der Finger.
        .onAppear {
            let ziel: AppRoute? = switch ratsDebugValue("RATSLOTSE_DEBUG_MORE_DESTINATION") {
            case "analysis": .analysis
            case "ideas": .ideas
            case "subscriptions": .subscriptions
            case "saved": .saved
            case "quiz": .quiz(area: nil)
            default: nil
            }
            if let ziel {
                Task {
                    try? await Task.sleep(for: .seconds(1))
                    openPage(ziel)
                }
            }
        }
#endif
    }

    private var councilGroup: some View {
        destinationGroup(
            title: "Im Rat",
            subtitle: "Suchen, einordnen und vor Ort entdecken",
            rows: [
                .action("Suche", "Beschlüsse und Vorlagen finden", .search) { open(.decisions) },
                // „Stadtkarte" stand hier bis 09/2026 — sie ist in „Mein Viertel"
                // aufgegangen (STADTKARTE-PLAN.md, Schritt 6; das Menü nicht bloaten).
            ] + (model.feature("mein-viertel") ? [
                .action("Mein Viertel", "Stadt, Viertel, Vorhaben — auf einer Karte", .map) {
                    dismiss()
                    model.tabletPage = nil
                    model.selectedTab = .today
                    model.navigation = [.district(id: nil)]
                },
            ] : []) + [
                .link("Analyse", "Trends, Parteien, Personen, Finanzen und Ziele", .analysis, .analysis),
            ] + (hasTools ? [] : [budgetRow]) + (model.feature("ideen-anderswo") ? [
                // Hinter der Analyse, wie im Web: Beide stellen dieselbe Frage
                // aus verschiedenen Richtungen.
                .link("Ideen aus anderen Städten", "Was andere Räte beantragt oder beschlossen haben",
                      .lightbulb, .ideas),
            ] : []) + (model.feature("wahlabend") ? [
                // Der dauerhafte Weg zur Wahl-Auswertung (Tims Entscheidung
                // 03.10.2026: Wahlabend und Tippspiel bleiben, aber nicht mehr
                // prominent — die Auswertung soll immer erreichbar sein). Im Web
                // ist es der Reiter „Wahlen" in der Analyse; hier, wie bei den
                // Ideen, eine Zeile dahinter. Die Seiten gibt es nur im Web.
                .action("Wahlen in Oldenburg", "Ratswahl, OB-Wahl und Stichwahl 2026 — Ergebnisse und Rückblick",
                        .landmark) {
                    if let url = URL(string: "https://ratslotse.de/wahlen") { openURL(url) }
                },
            ] : [])
        )
    }

    /// The budget stays on the web (Tim, 04.12.2026: "einfach verlinken") —
    /// twenty pages of charts the app would only copy. Since 12/2026 it needs
    /// no account, so the browser opens it without asking anyone to sign in.
    private var budgetRow: MoreRow {
        .action("Haushalt", "Einnahmen, Ausgaben und Schulden der Stadt", .euro) {
            openURL(MoreHubView.haushaltURL)
        }
    }

    /// Council members get budget and tools side by side, as on the web
    /// (group „Ratsarbeit", 11/2026); everyone else finds the budget under
    /// „Im Rat".
    private var hasTools: Bool { model.user?.can("council_tools") ?? false }

    private var toolsGroup: some View {
        destinationGroup(
            title: "Ratsarbeit",
            subtitle: "Zahlen und Werkzeuge für die Arbeit im Rat",
            rows: [budgetRow] + (model.hasSessionPreparation ? [
                .link("Sitzungsvorbereitung", "Die nächsten Sitzungen deiner Gremien, Punkt für Punkt", .clipboardList, .sessionPreparation),
            ] : []) + [
                .link("Mehrheitsrechner", "Mit wem es im Rat und in den Ausschüssen reicht",
                      .wrench, .majorities),
            ]
        )
    }

    private var personalGroup: some View {
        destinationGroup(
            title: "Für dich",
            subtitle: "Beobachten, merken und spielerisch entdecken",
            rows: [
                .link("Ausschuss-Abos", "Neue und geänderte Tagesordnungen", .subscriptions, .subscriptions),
                .link("Merkliste", "Beschlüsse und Vorgänge wiederfinden", .saved, .saved),
            ] + (model.feature("notizen") && model.user != nil ? [
                .link("Meine Notizen", "Alles, was du dir notiert hast", .squarePen, .notes),
            ] : []) + [
                .link("Oldenburg-Quiz", "Dein Wissen über Stadt und Rat", .quiz, .quiz(area: nil)),
            ]
        )
    }

    private var profileCard: some View {
        Button {
            openAccount()
            dismiss()
        } label: {
            HStack(spacing: 14) {
                LottiProfileAvatar(accountID: model.user?.id ?? 0)
                VStack(alignment: .leading, spacing: 3) {
                    MonoKicker("Dein Ratslotse")
                    Text(model.user?.displayName ?? "Moin Oldenburg")
                        .font(RatsFont.title(21))
                        .foregroundStyle(RatsColor.text)
                    Text(model.user?.email ?? "Konto und Einstellungen")
                        .font(RatsFont.body(11))
                        .foregroundStyle(RatsColor.secondary)
                        .lineLimit(1)
                }
                Spacer(minLength: 8)
                Text("Konto")
                    .font(RatsFont.body(11, weight: .semibold))
                    .foregroundStyle(RatsColor.primary)
                    .padding(.horizontal, 10)
                    .padding(.vertical, 6)
                    .background(RatsColor.primary.opacity(0.08))
                    .clipShape(Capsule())
            }
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(16)
            .background(RatsColor.card)
            .overlay(RoundedRectangle(cornerRadius: 18, style: .continuous).stroke(RatsColor.primary.opacity(0.20)))
            .clipShape(RoundedRectangle(cornerRadius: 18, style: .continuous))
        }
        .buttonStyle(RatsPressButtonStyle())
        .accessibilityLabel("Konto von \(model.user?.displayName ?? model.user?.email ?? "Ratslotse") öffnen")
    }

    private func destinationGroup(title: String, subtitle: String, rows: [MoreRow]) -> some View {
        VStack(alignment: .leading, spacing: 10) {
            VStack(alignment: .leading, spacing: 2) {
                MonoKicker(title)
                Text(subtitle)
                    .font(RatsFont.body(12))
                    .foregroundStyle(RatsColor.secondary)
            }
            VStack(spacing: 0) {
                ForEach(Array(rows.enumerated()), id: \.offset) { index, row in
                    if let destination = row.destination {
                        Button { openPage(destination) } label: { MoreRowLabel(row: row) }
                            .buttonStyle(RatsPressButtonStyle())
                    } else {
                        Button(action: row.action ?? {}) { MoreRowLabel(row: row) }
                            .buttonStyle(RatsPressButtonStyle())
                    }
                    if index < rows.count - 1 {
                        Divider().overlay(RatsColor.separator).padding(.leading, 58)
                    }
                }
            }
            .padding(.horizontal, 12)
            .background(RatsColor.card)
            .overlay(RoundedRectangle(cornerRadius: 16, style: .continuous).stroke(RatsColor.border))
            .clipShape(RoundedRectangle(cornerRadius: 16, style: .continuous))
        }
    }

    private var ratslotseGroup: some View {
        VStack(alignment: .leading, spacing: 10) {
            MonoKicker("Ratslotse")
            VStack(spacing: 0) {
                Button { openTour() } label: {
                    MoreRowLabel(row: .action("Lotti-Tour", "Alle wichtigen Bereiche in einer Minute", .quiz) {})
                }
                .buttonStyle(RatsPressButtonStyle())
                Divider().overlay(RatsColor.separator).padding(.leading, 58)
                Button { showsFeedback = true } label: {
                    MoreRowLabel(row: .action("Feedback geben", "Was können wir besser machen?", .feedback) {})
                }
                .buttonStyle(RatsPressButtonStyle())
                Divider().overlay(RatsColor.separator).padding(.leading, 58)
                Link(destination: URL(string: "https://ratslotse.de/hilfe")!) {
                    MoreRowLabel(row: .action("Hilfe & Kontakt", "Antworten und Kontaktmöglichkeiten", .help) {})
                }
                .buttonStyle(RatsPressButtonStyle())
            }
            .padding(.horizontal, 12)
            .background(RatsColor.card)
            .overlay(RoundedRectangle(cornerRadius: 16, style: .continuous).stroke(RatsColor.border))
            .clipShape(RoundedRectangle(cornerRadius: 16, style: .continuous))
        }
    }

    private var logoutButton: some View {
        Button {
            Task {
                dismiss()
                await model.logout()
            }
        } label: {
            HStack(spacing: 12) {
                RatsGlyphView(glyph: .logout, color: RatsColor.danger)
                    .frame(width: 20, height: 20)
                Text("Abmelden")
                Spacer()
            }
            .font(RatsFont.body(14, weight: .semibold))
            .foregroundStyle(RatsColor.danger)
            .padding(.horizontal, 16)
            .frame(minHeight: 50)
            .background(RatsColor.dangerTint)
            .overlay(RoundedRectangle(cornerRadius: 14, style: .continuous).stroke(RatsColor.danger.opacity(0.18)))
            .clipShape(RoundedRectangle(cornerRadius: 14, style: .continuous))
        }
        .buttonStyle(RatsPressButtonStyle())
    }

    private var legalFooter: some View {
        HStack(spacing: 7) {
            Link("Impressum", destination: URL(string: "https://ratslotse.de/impressum")!)
            Text("·")
            Link("Datenschutz", destination: URL(string: "https://ratslotse.de/datenschutz")!)
            Text("·")
            Link("Changelog", destination: URL(string: "https://ratslotse.de/changelog")!)
        }
        .font(RatsFont.body(10))
        .foregroundStyle(RatsColor.muted)
        .frame(maxWidth: .infinity)
    }

    private func open(_ section: CouncilSection) {
        dismiss()
        model.navigation.removeAll()
        model.tabletPage = nil
        model.councilSection = section
        model.selectedTab = .council
    }

    /// Eine Seite aus dem Menü: Blatt zu, Seite im Stapel der App auf.
    ///
    /// Das Menü erreicht man nur von der Wurzel (die Tab-Leiste steht nur
    /// dort), der Stapel ist also leer; die Seite kommt obenauf, und „Zurück"
    /// führt auf den Tab, von dem man kam.
    private func openPage(_ route: AppRoute) {
        dismiss()
        model.tabletPage = nil
        model.navigation.append(route)
    }
}

struct NativeFeedbackPayload: Codable, Sendable, Equatable {
    let kind: String
    let message: String
}

private enum NativeFeedbackKind: String, CaseIterable, Identifiable {
    case feature
    case bug
    case other

    var id: String { rawValue }

    var label: String {
        switch self {
        case .feature: "Idee"
        case .bug: "Fehler"
        case .other: "Sonstiges"
        }
    }

    var symbol: RatsGlyph {
        switch self {
        case .feature: .sparkles
        case .bug: .bug
        case .other: .messagesSquare
        }
    }
}

private struct NativeFeedbackView: View {
    let model: AppModel
    @Environment(\.dismiss) private var dismiss
    @State private var kind: NativeFeedbackKind = .feature
    @State private var message = ""
    @State private var isSending = false
    @State private var didSend = false
    @State private var error: String?

    private var trimmedMessage: String {
        message.trimmingCharacters(in: .whitespacesAndNewlines)
    }

    var body: some View {
        NavigationStack {
            VStack(spacing: 0) {
                RatsSheetHeader("Feedback", leadingTitle: "Schließen", leadingAction: { dismiss() })
                ScrollView {
                    VStack(alignment: .leading, spacing: 18) {
                        if didSend {
                            successView
                        } else {
                            form
                        }
                    }
                    .frame(maxWidth: 680, alignment: .leading)
                    .padding(.horizontal, 18)
                    .padding(.vertical, 22)
                    .frame(maxWidth: .infinity)
                }
                .scrollDismissesKeyboard(.interactively)
                .background(RatsColor.page)
            }
            .toolbar(.hidden, for: .navigationBar)
        }
    }

    private var form: some View {
        VStack(alignment: .leading, spacing: 18) {
            RatsModalIntro(
                kicker: "Direkt an Ratslotse",
                title: "Was können wir besser machen?",
                message: "Ideen, Fehler und Dinge, die dich stören – deine Nachricht landet direkt bei uns.",
                symbol: .messageCircleMore
            )

            RatsSectionPanel("Worum geht es?", detail: "Wähle die passendste Kategorie.", symbol: .tag) {
                HStack(spacing: 8) {
                    ForEach(NativeFeedbackKind.allCases) { entry in
                        Button { kind = entry } label: {
                            VStack(spacing: 6) {
                                RatsIcon(entry.symbol, size: 11)
                                Text(entry.label)
                                    .font(RatsFont.body(11, weight: .semibold))
                                    .lineLimit(1)
                            }
                            .foregroundStyle(kind == entry ? RatsColor.primaryText : RatsColor.text)
                            .frame(maxWidth: .infinity, minHeight: 62)
                            .background(kind == entry ? RatsColor.primary : RatsColor.stage)
                            .overlay(
                                RoundedRectangle(cornerRadius: 12, style: .continuous)
                                    .stroke(kind == entry ? RatsColor.primary : RatsColor.border)
                            )
                            .clipShape(RoundedRectangle(cornerRadius: 12, style: .continuous))
                        }
                        .buttonStyle(RatsPressButtonStyle())
                        .accessibilityAddTraits(kind == entry ? .isSelected : [])
                    }
                }
            }

            RatsSectionPanel("Deine Nachricht", detail: "Je konkreter, desto leichter können wir es verbessern.", symbol: .alignLeft) {
                VStack(alignment: .leading, spacing: 8) {
                    TextField(
                        "Was fehlt, was funktioniert nicht oder was wäre hilfreich?",
                        text: $message,
                        axis: .vertical
                    )
                    .font(RatsFont.body(15))
                    .lineLimit(5...10)
                    .textFieldStyle(.plain)
                    .padding(12)
                    .frame(minHeight: 138, alignment: .topLeading)
                    .background(RatsColor.stage)
                    .overlay(
                        RoundedRectangle(cornerRadius: 12, style: .continuous)
                            .stroke(RatsColor.border)
                    )
                    .clipShape(RoundedRectangle(cornerRadius: 12, style: .continuous))
                    .onChange(of: message) { _, value in
                        if value.count > 4_000 { message = String(value.prefix(4_000)) }
                    }

                    HStack(alignment: .firstTextBaseline) {
                        Text("Antworten können wir an deine Konto-Adresse schicken.")
                            .font(RatsFont.body(10.5))
                            .foregroundStyle(RatsColor.secondary)
                        Spacer(minLength: 8)
                        Text("\(message.count) / 4000")
                            .font(RatsFont.mono(9))
                            .foregroundStyle(RatsColor.muted)
                    }
                }
            }

            if let error {
                ErrorCard(message: error) { Task { await send() } }
            }

            Button { Task { await send() } } label: {
                HStack(spacing: 8) {
                    if isSending { ProgressView().tint(RatsColor.primaryText) }
                    else { RatsIcon(.send, size: 16) }
                    Text(isSending ? "Wird gesendet …" : "Feedback senden")
                }
                .frame(maxWidth: .infinity)
            }
            .buttonStyle(PrimaryButtonStyle())
            .disabled(isSending || trimmedMessage.count < 3)
            .opacity(isSending || trimmedMessage.count < 3 ? 0.5 : 1)
        }
    }

    private var successView: some View {
        VStack(alignment: .leading, spacing: 18) {
            Lotti3DView(scene: .celebrate)
                .frame(maxWidth: .infinity)
                .frame(height: 188)
                .accessibilityHidden(true)
            RatsModalIntro(
                kicker: "Danke dir",
                title: "Ist angekommen!",
                message: "Dein Feedback wurde gespeichert. Wir schauen es uns an und melden uns bei Rückfragen über deine Konto-Adresse.",
                symbol: .check
            )
            Button("Fertig") { dismiss() }
                .buttonStyle(PrimaryButtonStyle())
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    private func send() async {
        guard trimmedMessage.count >= 3, !isSending else { return }
        isSending = true
        error = nil
        defer { isSending = false }
        do {
            try await model.api.sendVoid(
                "/api/feedback",
                body: NativeFeedbackPayload(kind: kind.rawValue, message: trimmedMessage)
            )
            withAnimation(.easeInOut(duration: 0.22)) { didSend = true }
        } catch {
            self.error = error.localizedDescription
        }
    }
}

private struct MoreRow {
    let title: String
    let detail: String
    let glyph: RatsGlyph
    /// Die Seite, die die Zeile im Stapel der App öffnet.
    let destination: AppRoute?
    let action: (() -> Void)?

    static func link(
        _ title: String,
        _ detail: String,
        _ glyph: RatsGlyph,
        _ destination: AppRoute
    ) -> MoreRow {
        MoreRow(title: title, detail: detail, glyph: glyph, destination: destination, action: nil)
    }

    static func action(
        _ title: String,
        _ detail: String,
        _ glyph: RatsGlyph,
        _ action: @escaping () -> Void
    ) -> MoreRow {
        MoreRow(title: title, detail: detail, glyph: glyph, destination: nil, action: action)
    }
}

private struct MoreRowLabel: View {
    let row: MoreRow

    var body: some View {
        HStack(spacing: 12) {
            RatsGlyphView(glyph: row.glyph)
                .frame(width: 21, height: 21)
                .frame(width: 34, height: 34)
                .background(RatsColor.primary.opacity(0.08))
                .clipShape(RoundedRectangle(cornerRadius: 10, style: .continuous))
            VStack(alignment: .leading, spacing: 2) {
                Text(row.title)
                    .font(RatsFont.body(14, weight: .semibold))
                    .foregroundStyle(RatsColor.text)
                Text(row.detail)
                    .font(RatsFont.body(10.5))
                    .foregroundStyle(RatsColor.secondary)
                    .lineLimit(2)
            }
            Spacer(minLength: 8)
            Text("›")
                .font(RatsFont.body(22))
                .foregroundStyle(RatsColor.muted)
        }
        .frame(maxWidth: .infinity, minHeight: 58, alignment: .leading)
        .contentShape(Rectangle())
    }
}

private struct RatsPressButtonStyle: ButtonStyle {
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .scaleEffect(configuration.isPressed ? 0.985 : 1)
            .opacity(configuration.isPressed ? 0.76 : 1)
            .animation(.easeOut(duration: 0.12), value: configuration.isPressed)
    }
}

private struct SubscriptionEnvelope: Decodable, Sendable {
    let subscriptions: [String]
}

/// „Im Kalender abonnieren" — die Karte des Kalender-Abos.
///
/// Sie steht auf der Anzeigetafel (`board`), weil sie das eine Besondere der
/// Abo-Seite ist: Alles andere dort sind Schalter, das hier ist ein Weg nach
/// draußen. Und genau davor hatte Tim Bedenken (05.09.2026): Wer den Kalender
/// hat, kommt vielleicht nie wieder. Der Text sagt deshalb, was der Termin
/// mitbringt — die wichtigsten Punkte und den Link zur Tagesordnung — statt
/// nur „Sitzung, Ort, Zeit". Der Feed hält das Versprechen (`kern/calendar_feed.py`).
///
/// `subscriptionCount` kommt vom Elternteil, wenn es die Abos gerade selbst
/// kennt; dann folgt der Satz unter den Knöpfen jedem Schalter sofort, statt
/// erst dem nächsten Laden.
///
/// `collapsible`: Einmal groß, danach eine Zeile (Tim, 06.09.2026 — „nimmt
/// immer extrem viel Platz weg"). Beim ersten Besuch der Abo-Seite steht die
/// Karte ganz da; ab dem zweiten nur noch als schmale Zeile, die sich per
/// Tipp wieder öffnet. Gemerkt wird das je Gerät (`UserDefaults`), nicht im
/// Konto — es ist eine Sehgewohnheit, kein Zustand.
struct CalendarSubscriptionCard: View {
    let model: AppModel
    var subscriptionCount: Int? = nil
    var collapsible: Bool = false
    @State private var subscription: CalendarSubscription?
    @State private var error: String?
    @State private var isRotating = false
    @State private var askRotate = false
    @State private var copiedPulse = 0
    @State private var expanded = true
    /// Ob die Auf/Zu-Entscheidung für diese Anzeige schon gefallen ist —
    /// `onAppear` feuert in einer LazyVStack beim Zurückscrollen erneut und
    /// klappte die Karte sonst unter der Hand zu.
    @State private var decided = false
    @AppStorage("calendar_card_seen") private var seen = false
    @Environment(\.openURL) private var openURL

    var body: some View {
        Group {
            if collapsible && !expanded {
                collapsedRow
            } else {
                fullCard
            }
        }
        .onAppear {
            guard collapsible, !decided else { return }
            decided = true
            expanded = !seen
            seen = true
        }
    }

    /// Die schmale Fassung: ein Streifen auf der Anzeigetafel, der sagt, dass
    /// es das Abo gibt, und sich öffnet.
    private var collapsedRow: some View {
        Button {
            withAnimation(.easeOut(duration: 0.26)) { expanded = true }
        } label: {
            HStack(spacing: 10) {
                RatsIcon(.calendarPlus, size: 15)
                    .foregroundStyle(RatsColor.primary)
                // Kein Zusatztext: Auf dem iPhone brach der Titel sonst um,
                // und die Nennung der Kalender-Apps wurde abgeschnitten.
                Text("Im Kalender abonnieren")
                    .font(RatsFont.body(14, weight: .semibold))
                    .foregroundStyle(RatsColor.text)
                    .lineLimit(1)
                Spacer(minLength: 8)
                RatsIcon(.chevronDown, size: 14)
                    .foregroundStyle(RatsColor.secondary)
            }
            .padding(.horizontal, 14)
            .padding(.vertical, 12)
            .background(RatsColor.board)
            .overlay(RoundedRectangle(cornerRadius: 16, style: .continuous).stroke(RatsColor.boardBorder))
            .clipShape(RoundedRectangle(cornerRadius: 16, style: .continuous))
        }
        .buttonStyle(RatsPlainButtonStyle())
        .accessibilityLabel("Kalender-Abo anzeigen")
    }

    private var fullCard: some View {
        RatsWidget("Im Kalender abonnieren", accent: .harbor, glyph: .calendarPlus, board: true, trailing: {
            if collapsible {
                Button {
                    withAnimation(.easeOut(duration: 0.26)) { expanded = false }
                } label: {
                    RatsIcon(.chevronDown, size: 15)
                        .rotationEffect(.degrees(180))
                        .foregroundStyle(RatsColor.secondary)
                        .frame(width: 32, height: 32)
                }
                .buttonStyle(RatsPlainButtonStyle())
                .accessibilityLabel("Kalender-Abo einklappen")
            }
        }) {
            VStack(alignment: .leading, spacing: 12) {
                Text("Deine Sitzungen in Apple Kalender, Google oder Outlook – jeder Termin mit den wichtigsten Punkten der Tagesordnung und dem Link zu Vorlagen und Ergebnis auf Ratslotse.")
                    .font(RatsFont.body(13))
                    .foregroundStyle(RatsColor.bodyText)
                    .lineSpacing(2)
                    .fixedSize(horizontal: false, vertical: true)

                if let subscription {
                    // EINE starke Handlung; Kopieren und Erneuern sind leise
                    // Textknöpfe darunter. Zwei gleich schwere Knöpfe nebeneinander
                    // brachen auf dem iPhone in zwei Zeilen um.
                    Button {
                        if let url = URL(string: subscription.webcalURL) { openURL(url) }
                    } label: {
                        RatsLabel("Kalender abonnieren", .calendarPlus)
                            .frame(maxWidth: .infinity)
                    }
                    .buttonStyle(PrimaryButtonStyle())

                    Text(scopeText(subscription) + " Aktualisiert sich alle paar Stunden von selbst.")
                        .font(RatsFont.body(12))
                        .foregroundStyle(RatsColor.secondary)
                        .lineSpacing(2)
                        .fixedSize(horizontal: false, vertical: true)

                    HStack(spacing: 14) {
                        Button {
                            UIPasteboard.general.string = subscription.url
                            copiedPulse += 1
                            model.actionFeedback += 1
                        } label: {
                            RatsLabel("Link kopieren", .copy, size: 14)
                        }
                        Button {
                            askRotate = true
                        } label: {
                            RatsLabel("Neue Adresse", .rotateCcw, size: 14)
                        }
                        .disabled(isRotating)
                    }
                    .font(RatsFont.body(12.5, weight: .semibold))
                    .foregroundStyle(RatsColor.primary)
                    .buttonStyle(RatsPlainButtonStyle())
                } else if let error {
                    ErrorCard(message: error) { Task { await load() } }
                } else {
                    RatsLoadingState(message: "Kalender-Adresse wird geholt …")
                }
            }
        }
        .sensoryFeedback(.success, trigger: copiedPulse)
        .confirmationDialog(
            "Neue Kalender-Adresse?",
            isPresented: $askRotate, titleVisibility: .visible
        ) {
            Button("Neue Adresse erzeugen", role: .destructive) { Task { await rotate() } }
            Button("Abbrechen", role: .cancel) {}
        } message: {
            Text("Die bisherige Adresse hört auf zu funktionieren – jeder Kalender, der sie abonniert hat, bekommt dann keine Termine mehr. Danach einmal neu abonnieren.")
        }
        .task { await load() }
    }

    private func scopeText(_ abo: CalendarSubscription) -> String {
        let n = subscriptionCount ?? abo.subscribedCommittees
        if n == 0 {
            return "Ohne Ausschuss-Abo landen alle Sitzungen im Kalender. Abonniere unten Gremien, dann nur deren Termine – plus jede Sitzung, die eines deiner Themen berührt."
        }
        return "Im Kalender: die Sitzungen deiner \(n == 1 ? "abonnierten Gremiums" : "\(n) abonnierten Gremien") – plus jede Sitzung, die eines deiner Themen berührt, mit Erinnerung am Vorabend."
    }

    private func load() async {
        do {
            subscription = try await model.api.get("/api/calendar/subscription")
            error = nil
        } catch { self.error = error.localizedDescription }
    }

    private func rotate() async {
        isRotating = true
        defer { isRotating = false }
        do {
            subscription = try await model.api.sendWithoutBody("/api/calendar/subscription/rotate")
            model.actionFeedback += 1
        } catch { self.error = error.localizedDescription }
    }
}

/// Die Karte als Blatt — aus der Sitzungsliste heraus, wo der Kalender
/// gedanklich hingehört, ohne den Weg über „Mehr → Ausschuss-Abos".
struct CalendarSubscriptionSheet: View {
    let model: AppModel
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: 16) {
                    CalendarSubscriptionCard(model: model)
                    Text("Welche Sitzungen drin sind, bestimmen deine Ausschuss-Abos und Themen – beides unter „Mehr“.")
                        .font(RatsFont.body(12))
                        .foregroundStyle(RatsColor.secondary)
                        .padding(.horizontal, 4)
                }
                .frame(maxWidth: 700, alignment: .leading)
                .padding(18)
                .frame(maxWidth: .infinity)
            }
            .background(RatsColor.page)
            .navigationTitle("Kalender-Abo")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .confirmationAction) {
                    Button("Fertig") { dismiss() }
                }
            }
        }
        .presentationDetents([.medium, .large])
        .presentationDragIndicator(.visible)
    }
}

struct CommitteeSubscriptionsView: View {
    let model: AppModel
    @State private var committees: [CommitteeDetail] = []
    @State private var subscriptions: Set<String> = []
    @State private var working: Set<String> = []
    @State private var isLoading = true
    @State private var error: String?

    var body: some View {
        ScrollView {
            LazyVStack(alignment: .leading, spacing: 16) {
                VStack(alignment: .leading, spacing: 5) {
                    MonoKicker("Deine Frühwarnung")
                    Text("Ausschuss-Abos")
                        .font(RatsFont.title(28))
                    Text("Ratslotse meldet neue Tagesordnungen – und Änderungen, die danach noch dazukommen.")
                        .font(RatsFont.body(13))
                        .foregroundStyle(RatsColor.secondary)
                        .lineSpacing(2)
                }

                CalendarSubscriptionCard(model: model, subscriptionCount: isLoading ? nil : subscriptions.count, collapsible: true)

                if isLoading {
                    RatsLoadingState(message: "Gremien werden geladen …")
                } else {
                    MonoKicker(
                        "Gremien",
                        trailing: "\(subscriptions.count) von \(committees.count) abonniert"
                    )
                    committeeList(committees)
                }
                if let error { ErrorCard(message: error) { Task { await load() } } }

                VStack(alignment: .leading, spacing: 8) {
                    Text("Nur ein bestimmtes Anliegen verfolgen?")
                        .font(RatsFont.body(14, weight: .semibold))
                    Text("Lege dafür ein Thema an. Ratslotse durchsucht jede neue Sitzung danach – auch ohne Ausschuss-Abo.")
                        .font(RatsFont.body(12))
                        .foregroundStyle(RatsColor.secondary)
                }
                .ratsCard()
            }
            .frame(maxWidth: 700, alignment: .leading)
            .padding(18)
            .frame(maxWidth: .infinity)
        }
        .background(RatsColor.page)
        .navigationTitle("Ausschuss-Abos")
        .navigationBarTitleDisplayMode(.inline)
        .refreshable { await load() }
        .task { await load() }
    }

    private func committeeList(_ entries: [CommitteeDetail]) -> some View {
        VStack(spacing: 0) {
            ForEach(Array(entries.enumerated()), id: \.element.id) { index, committee in
                HStack(alignment: .center, spacing: 12) {
                    RatsGlyphView(glyph: .subscriptions)
                        .frame(width: 21, height: 21)
                        .frame(width: 38, height: 38)
                        .background(RatsColor.primary.opacity(0.08))
                        .clipShape(RoundedRectangle(cornerRadius: 11, style: .continuous))
                    VStack(alignment: .leading, spacing: 3) {
                        Text(committeeLabel(committee.name))
                            .font(RatsFont.body(14, weight: .semibold))
                        Text(committeeDetail(committee))
                            .font(RatsFont.body(10.5))
                            .foregroundStyle(RatsColor.secondary)
                            .lineLimit(3)
                    }
                    Spacer(minLength: 8)
                    Button {
                        toggle(committee.name)
                    } label: {
                        if working.contains(committee.name) {
                            ProgressView().tint(subscriptions.contains(committee.name) ? RatsColor.primary : RatsColor.primaryText)
                        } else {
                            Text(subscriptions.contains(committee.name) ? "Abonniert" : "Abonnieren")
                        }
                    }
                    .font(RatsFont.body(11, weight: .semibold))
                    .foregroundStyle(subscriptions.contains(committee.name) ? RatsColor.primary : RatsColor.primaryText)
                    .padding(.horizontal, 11)
                    .frame(minWidth: 84, minHeight: 34)
                    .background(subscriptions.contains(committee.name) ? RatsColor.primary.opacity(0.08) : RatsColor.primary)
                    .overlay(Capsule().stroke(RatsColor.primary.opacity(0.22)))
                    .clipShape(Capsule())
                    .disabled(working.contains(committee.name))
                }
                .padding(.vertical, 11)
                if index < entries.count - 1 {
                    Divider().overlay(RatsColor.separator).padding(.leading, 50)
                }
            }
        }
        .padding(.horizontal, 13)
        .background(RatsColor.card)
        .overlay(RoundedRectangle(cornerRadius: 16, style: .continuous).stroke(RatsColor.border))
        .clipShape(RoundedRectangle(cornerRadius: 16, style: .continuous))
    }

    private func load() async {
        isLoading = true
        defer { isLoading = false }
        do {
            async let committeeRequest: CommitteeOptions = model.api.get("/api/council/committees")
            async let subscriptionRequest: SubscriptionEnvelope = model.api.get("/api/subscriptions")
            let (options, current) = try await (committeeRequest, subscriptionRequest)
            let details = options.details ?? []
            committees = options.committees.map { name in
                details.first(where: { $0.name == name })
                    ?? CommitteeDetail.fallback(name: name)
            }
            subscriptions = Set(current.subscriptions)
            error = nil
        } catch { self.error = error.localizedDescription }
    }

    private func toggle(_ name: String) {
        let wasSubscribed = subscriptions.contains(name)
        struct Body: Codable, Sendable { let committee_name: String }
        working.insert(name)
        Task {
            defer { working.remove(name) }
            do {
                try await model.api.sendVoid(
                    "/api/subscriptions",
                    method: wasSubscribed ? .delete : .post,
                    body: Body(committee_name: name)
                )
                if wasSubscribed { subscriptions.remove(name) }
                else { subscriptions.insert(name) }
            } catch { self.error = error.localizedDescription }
        }
    }

    private func committeeLabel(_ name: String) -> String {
        name
            .replacingOccurrences(of: "Verkehrsausschuss", with: "Verkehr")
            .replacingOccurrences(of: "Sozialausschuss", with: "Soziales")
            .replacingOccurrences(of: "Kulturausschuss", with: "Kultur")
    }

    private func committeeDetail(_ committee: CommitteeDetail) -> String {
        let descriptions = [
            "Verkehrsausschuss": "Radwege, Straßen, Bus & Bahn und Parken",
            "Sozialausschuss": "Wohnen, Pflege, Teilhabe und soziale Angebote",
            "Kulturausschuss": "Museen, Theater, Bibliotheken und freie Szene",
        ]
        let date = RatsDate.weekday(committee.nextDate)
        let next = [date, committee.nextTime].compactMap { $0 }.joined(separator: " · ")
        return [descriptions[committee.name], next.isEmpty ? nil : "Nächster Termin: \(next)"]
            .compactMap { $0 }
            .joined(separator: " · ")
    }
}

private extension CommitteeDetail {
    static func fallback(name: String) -> CommitteeDetail {
        CommitteeDetail(name: name, nextDate: nil, nextTime: nil, decisionsYear: 0)
    }
}
