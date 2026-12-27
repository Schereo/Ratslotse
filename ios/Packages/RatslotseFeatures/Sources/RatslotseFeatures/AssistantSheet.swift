import RatslotseAPI
import RatslotseDesign
import SwiftUI

/// Lotti als Assistentin in der App — der schwebende Knopf und sein Blatt.
///
/// **Dieselbe Regel wie im Web** (`docs/plan-lotti-assistentin.md`): Sie
/// erklärt, was gerade auf dem Bildschirm steht, und sie sucht dabei nicht.
/// Wo die Frage ins Ratsarchiv gehört, sagt sie das und reicht weiter an
/// „Frag den Rat" — den Weg dorthin schlägt der Server vor (`next`), nicht
/// diese Ansicht.
///
/// **Was in v1 fehlt und warum.** Kein markierter Text (Textauswahl in
/// SwiftUI-Listen gibt es nicht) und kein Erklär-Modus (die Abzeichen im Web
/// hängen an `data-erklaer`-Ankern im DOM; in SwiftUI bräuchte jede Ansicht
/// eine eigene Ankerkonvention). Beides ist ein eigener Plan, kein
/// Nebenbei — die Seite selbst erklärt sie vollständig.

// MARK: - Der schwebende Knopf

/// Der Knopf unten rechts, über der Tab-Leiste.
///
/// Er ist **immer** da, nicht nur auf Detailseiten: Das ist der Unterschied
/// zwischen einer Hilfe, die man sucht, und einer, die man findet.
struct LottiFloatingButton: View {
    let open: () -> Void
    /// Abstand zur Tab-Leiste — sie sitzt als `safeAreaInset` außen am
    /// TabView, ein Overlay darüber erbt ihn nicht (derselbe Befund wie bei
    /// den Seiten selbst, NativeRootView).
    var bottomClearance: CGFloat = 0

    var body: some View {
        Button(action: open) {
            LottiSpriteView(animation: .question, animated: false)
                .frame(width: 40, height: 40)
                .padding(6)
                .background(Circle().fill(RatsColor.card))
                .overlay(Circle().stroke(RatsColor.border))
                .shadow(color: .black.opacity(0.18), radius: 10, y: 4)
        }
        .buttonStyle(.plain)
        .accessibilityLabel("Lotti fragen")
        .accessibilityHint("Sie erklärt, was gerade auf dem Bildschirm steht.")
        .padding(.trailing, RatsSpacing.lg)
        .padding(.bottom, bottomClearance + RatsSpacing.md)
    }
}

/// Ein offenes Lotti-Blatt samt dem Bildschirm, zu dem es gehört.
struct LottiSitzung: Identifiable {
    let id = UUID()
    let screen: ExplainScreen
    let title: String
    /// Nur für die Sichtprobe: eine fertige Runde ohne Server.
    var fixture = false
}

// MARK: - Eine Runde im Blatt

struct AssistantTurn: Identifiable {
    let id = UUID()
    let question: String
    var answer: String = ""
    var status: String?
    var error: String?
    /// Gehört die Frage ins Ratsarchiv? Dann steht unter der Antwort der Weg
    /// dorthin — und die Frage wandert mit, sie soll niemand zweimal tippen.
    var leadsToCouncilQuestion = false
    /// Hat der Server gar nicht erst erklärt (`mode: handoff`)? Dann gibt es
    /// keinen Antworttext — und ohne eigenen Satz stand bis 03.10.2026 nur
    /// ein Knopf unter einer leeren Runde.
    var handoff = false
    /// Stopped with the stop button. Without the flag the cancelled stream
    /// would read like a dropped connection ("Die Verbindung riss ab").
    var stopped = false
    /// Asked here and now: Lotti writes it in front of the reader
    /// (`StreamingAnswer`). The fixtures stand there at once.
    var isLive = false
}

// MARK: - Das Blatt

/// Lotti's sheet, built as a chat (12/2026).
///
/// **Why the shapes matter.** Until 12/2026 the question sat on `stage`
/// (one shade off the page) and Lotti's answer stood as loose text next to a
/// 28-pt sprite, with outlined form buttons underneath — Tim: "doesn't look
/// like a chat". A chat is recognised by its shapes, not its words: filled
/// bubble on the right for the reader, a card bubble with Lotti's face on
/// the left, typing dots while she works, suggestion chips above a rounded
/// composer. The same vocabulary as the web window (`assistentin/panel.tsx`)
/// and every help chat people know.
struct AssistantSheet: View {
    @Bindable var model: AppModel
    /// Was der Bildschirm zeigt, in der Sprache des Backends. Ermittelt beim
    /// Öffnen und festgehalten: Wer im Blatt weiterfragt, fragt weiter zu der
    /// Seite, von der er kam.
    let screen: ExplainScreen
    let title: String
    var fixture = false

    @Environment(\.dismiss) private var dismiss
    @State private var turns: [AssistantTurn] = []
    @State private var input = ""
    @State private var streaming: Task<Void, Never>?
    /// The round whose answer is still being revealed — its chips wait, as on
    /// the web (`schreibtKey` in `assistentin/panel.tsx`).
    @State private var schreibt: UUID?
    /// Counts every word that became visible: the conversation scrolls along
    /// with what is shown, not with what arrived.
    @State private var gewachsen = 0
    @State private var einwilligungLaeuft = false
    @State private var einwilligungFehler: String?
    /// The page's two curated starter questions (empty until loaded, and on
    /// pages without any) — the same ones the web window shows.
    @State private var starters: [String] = []
    @FocusState private var composerFocused: Bool

    /// What the chip "Was sehe ich hier?" shows as the reader's bubble. The
    /// request itself stays empty: the server reads an empty question as
    /// "explain the screen", exactly as before.
    private static let seitenFrage = "Was sehe ich hier?"
    private static let ende = "lotti-ende"
    /// Width of the avatar column — chips under an answer start where the
    /// bubble starts, not under Lotti's face.
    private static let avatarSpalte: CGFloat = 32

    var body: some View {
        NavigationStack {
            ScrollViewReader { proxy in
                ScrollView {
                    VStack(alignment: .leading, spacing: RatsSpacing.md) {
                        begruessung
                        if model.conversationSavingPreference == nil {
                            // **Derselbe Satz wie im Ratsgespräch, vor der
                            // ersten Frage.** Ohne ihn stünde der Hinweis
                            // auf die externe Verarbeitung in der App
                            // nirgends — das Web zeigt ihn seit PR 7 an
                            // genau dieser Stelle.
                            ConversationMemoryConsentCard(
                                isSaving: einwilligungLaeuft,
                                error: einwilligungFehler,
                                choose: einwilligen
                            )
                        }
                        ForEach(turns) { turn in
                            runde(turn).id(turn.id)
                        }
                        Color.clear.frame(height: 1).id(Self.ende)
                    }
                    .padding(.horizontal, RatsSpacing.md)
                    .padding(.top, RatsSpacing.md)
                    .padding(.bottom, RatsSpacing.sm)
                }
                // Like every messenger: the newest message sits right above
                // the composer, and dragging the conversation puts the
                // keyboard away.
                .defaultScrollAnchor(.bottom)
                .scrollDismissesKeyboard(.interactively)
                .modifier(HarteKopfkante())
                .safeAreaInset(edge: .bottom, spacing: 0) { unterkante }
                .onChange(of: turns.count) { _, _ in zumEnde(proxy) }
                .onChange(of: gewachsen) { _, _ in zumEnde(proxy) }
                // The chips arrive once the text stands.
                .onChange(of: schreibt) { _, _ in zumEnde(proxy) }
                .onChange(of: composerFocused) { _, fokus in
                    if fokus { zumEnde(proxy) }
                }
            }
            .background(RatsColor.page)
            .navigationBarTitleDisplayMode(.inline)
            // Deckend statt durchsichtig: Bei großer Schrift (AX-XL) lief
            // Lottis Text beim Scrollen unter die Kopfzeile und stand dort
            // halb lesbar hinter „Fertig" (Review 10/2026).
            .toolbarBackground(RatsColor.page, for: .navigationBar)
            .toolbarBackground(.visible, for: .navigationBar)
            .toolbar {
                ToolbarItem(placement: .principal) { kopf }
                ToolbarItem(placement: .cancellationAction) {
                    Button("Fertig") { dismiss() }
                }
            }
        }
        .task {
            // **Auch die App zählt das Öffnen.** Ohne diesen Ruf misst die
            // Auswertung im Admin-Panel nur den Browser, und „wird es
            // angenommen?" hätte für die halbe Nutzerschaft keine Antwort.
            await model.reportAssistantEvent("open")
        }
        .task { await startfragenLaden() }
        .onAppear {
#if DEBUG
            // A real question without typing — to look at the answer as it
            // is written, against a local backend (`RATSLOTSE_API_BASE_URL`).
            if turns.isEmpty, let echt = ratsDebugValue("RATSLOTSE_DEBUG_LOTTI_FRAGE") {
                frage(echt)
                return
            }
            guard fixture, turns.isEmpty else { return }
            // The empty chat with the fixture's starter chips — the live
            // starters need a signed-in account the visual QA doesn't have.
            if ProcessInfo.processInfo.environment["RATSLOTSE_DEBUG_LOTTI_LEER"] == "1" { return }
            turns = [AssistantTurn(
                question: "Was heißt Tilgung?",
                // Die häufigste Antwort überhaupt: eine geprüfte Erklärung
                // aus dem Glossar, und sie beginnt mit Fettung.
                answer: "**Tilgung** — der Teil einer Rate, mit dem die Stadt "
                    + "ihre Schulden wirklich abbaut. Der Rest sind Zinsen."
            ), AssistantTurn(
                question: "Was haben andere Städte zur Grundsteuer C beschlossen?",
                leadsToCouncilQuestion: true,
                handoff: true
            ), AssistantTurn(
                question: "Was bedeutet die Rate-Treppe?",
                answer: """
                Die Rate-Treppe zeigt, wie viel die Stadt in den nächsten \
                Jahren für alte Kredite zurückzahlen muss. Jede Stufe ist ein \
                Jahr; je höher sie steht, desto mehr Geld ist in diesem Jahr \
                schon vergeben.

                Die Zahlen stammen aus dem Jahresabschluss 2024 — was danach \
                aufgenommen wurde, steht noch nicht darin.
                """,
                leadsToCouncilQuestion: true
            )]
            // The typing state can't be reached without a server; this
            // switch leaves a turn waiting so the dots can be looked at.
            if ProcessInfo.processInfo.environment["RATSLOTSE_DEBUG_LOTTI_TIPPT"] == "1" {
                turns.append(AssistantTurn(question: "Und wer hat das beschlossen?",
                                           status: "Lotti liest die Seite …"))
            }
#endif
        }
        .onDisappear { streaming?.cancel() }
    }

    // MARK: Kopf

    /// Lotti's face and name where a messenger puts the contact — and the
    /// page she talks about underneath (until 12/2026 a loose line
    /// "Du bist auf: …" above the conversation).
    private var kopf: some View {
        HStack(spacing: RatsSpacing.sm) {
            LottiSpriteView(animation: .rest, animated: false)
                .frame(width: 24, height: 24)
                .padding(4)
                .background(Circle().fill(RatsColor.stage))
                .overlay(Circle().stroke(RatsColor.border))
                .accessibilityHidden(true)
            VStack(alignment: .leading, spacing: 0) {
                Text("Lotti")
                    .font(RatsFont.body(16, weight: .semibold))
                    .foregroundStyle(RatsColor.text)
                Text("Du bist auf: \(title)")
                    .font(RatsFont.body(11))
                    .foregroundStyle(RatsColor.muted)
                    .lineLimit(1)
            }
        }
        .accessibilityElement(children: .combine)
    }

    // MARK: Nachrichten

    /// Lotti's greeting — her first message, not a caption above the chat.
    private var begruessung: some View {
        lottiZeile(.wave, animated: turns.isEmpty) {
            Text("Moin! Ich erkläre dir, was du hier gerade siehst. Frag einfach los.")
                .font(.callout)
                .foregroundStyle(RatsColor.text)
                .fixedSize(horizontal: false, vertical: true)
        }
    }

    private func runde(_ turn: AssistantTurn) -> some View {
        VStack(alignment: .leading, spacing: RatsSpacing.sm) {
            eigeneBlase(turn.question.isEmpty ? Self.seitenFrage : turn.question)
            if !turn.answer.isEmpty {
                lottiZeile {
                    VStack(alignment: .leading, spacing: RatsSpacing.xs) {
                        StreamingAnswer(
                            text: turn.answer,
                            live: turn.isLive,
                            running: streaming != nil && turn.id == turns.last?.id,
                            immediate: turn.stopped || turn.error != nil,
                            onWriting: { laeuft in
                                if laeuft { schreibt = turn.id } else if schreibt == turn.id { schreibt = nil }
                            },
                            onGrow: { gewachsen &+= 1 }
                        ) { sichtbar, marke in
                            LottiAnswerText(text: sichtbar, cursor: marke)
                        }
                        if turn.stopped {
                            Text("Abgebrochen — die Antwort ist unvollständig.")
                                .font(.footnote)
                                .foregroundStyle(RatsColor.muted)
                        }
                    }
                }
            } else if let status = turn.status {
                lottiZeile(.thinking, animated: true) { LottiTippt(text: status) }
            } else if turn.stopped {
                lottiZeile {
                    Text("Abgebrochen.").font(.callout).foregroundStyle(RatsColor.muted)
                }
            }
            if turn.handoff && turn.answer.isEmpty && turn.error == nil {
                // **Wie im Web: ein Satz statt einer leeren Runde** (Release-
                // Prüfung 03.10.2026). Der Server hat entschieden, dass die
                // Frage ins Archiv gehört, und gar nicht erst erklärt.
                lottiZeile(.question) {
                    LottiAnswerText(text: "Das steht nicht auf dieser Seite — die Antwort "
                        + "liegt in den Ratsbeschlüssen. Tipp unten, dann frage ich dort "
                        + "für dich nach.")
                }
            }
            if let fehler = turn.error {
                lottiZeile(.sad) {
                    Text(fehler)
                        .font(.callout)
                        .foregroundStyle(RatsColor.danger)
                        .fixedSize(horizontal: false, vertical: true)
                }
            }
            if (turn.leadsToCouncilQuestion || turn.error != nil) && schreibt != turn.id {
                HStack(spacing: RatsSpacing.sm) {
                    if turn.leadsToCouncilQuestion {
                        chip(turn.handoff ? "Im Ratsarchiv fragen" : "Im Ratsarchiv nachsehen",
                             .search) { insArchiv(turn.question) }
                    }
                    // Ein Fehler braucht einen Ausweg (Designsprache § 6) —
                    // derselbe Chip wie im Web.
                    if turn.error != nil {
                        chip("Nochmal fragen", .rotateCcw) { frage(turn.question) }
                            .disabled(streaming != nil || !darfFragen)
                    }
                }
                .padding(.leading, Self.avatarSpalte + RatsSpacing.sm)
                .ratsStaggered(0, enabled: turn.isLive)
            }
        }
    }

    /// The reader's message: filled, on the right, tail bottom right.
    private func eigeneBlase(_ text: String) -> some View {
        HStack(spacing: 0) {
            Spacer(minLength: 52)
            Text(text)
                .font(.callout)
                .foregroundStyle(RatsColor.primaryText)
                .multilineTextAlignment(.leading)
                .fixedSize(horizontal: false, vertical: true)
                .padding(.horizontal, 14)
                .padding(.vertical, 10)
                .background(RatsColor.primary, in: Self.eigeneForm)
                .textSelection(.enabled)
        }
        .accessibilityElement(children: .combine)
        .accessibilityLabel("Du: \(text)")
    }

    /// Lotti's message: her face at the foot of a card bubble on the left —
    /// the sprite shows her mood (explaining, thinking, sad on an error).
    private func lottiZeile<Inhalt: View>(
        _ regung: LottiAnimation = .explain,
        animated: Bool = false,
        @ViewBuilder _ inhalt: () -> Inhalt
    ) -> some View {
        HStack(alignment: .bottom, spacing: RatsSpacing.sm) {
            LottiSpriteView(animation: regung, animated: animated)
                .frame(width: Self.avatarSpalte, height: Self.avatarSpalte)
                .accessibilityHidden(true)
            inhalt()
                .padding(.horizontal, 14)
                .padding(.vertical, 10)
                .background(RatsColor.card, in: Self.lottiForm)
                .overlay(Self.lottiForm.stroke(RatsColor.border))
            Spacer(minLength: 24)
        }
    }

    private static let eigeneForm = UnevenRoundedRectangle(
        topLeadingRadius: 18, bottomLeadingRadius: 18,
        bottomTrailingRadius: 5, topTrailingRadius: 18, style: .continuous)
    private static let lottiForm = UnevenRoundedRectangle(
        topLeadingRadius: 18, bottomLeadingRadius: 5,
        bottomTrailingRadius: 18, topTrailingRadius: 18, style: .continuous)

    /// A suggestion as a chip — 32 pt to look at, 44 pt to hit.
    private func chip(_ titel: String, _ glyph: RatsGlyph? = nil,
                      action: @escaping () -> Void) -> some View {
        Button(action: action) {
            HStack(spacing: 6) {
                if let glyph { RatsIcon(glyph, size: 13) }
                Text(titel).multilineTextAlignment(.leading)
            }
            .font(RatsFont.body(13.5, weight: .semibold))
            .foregroundStyle(RatsColor.primary)
            .padding(.horizontal, 13)
            .padding(.vertical, 7)
            .background(RatsColor.primary.opacity(0.07), in: Capsule())
            .overlay(Capsule().stroke(RatsColor.primary.opacity(0.24)))
            .frame(minHeight: 44)
            .contentShape(Rectangle())
        }
        .buttonStyle(RatsPlainButtonStyle())
    }

    private func zumEnde(_ proxy: ScrollViewProxy) {
        withAnimation(RatsMotion.flow) { proxy.scrollTo(Self.ende, anchor: .bottom) }
    }

    /// Die Frage wandert MIT — und wird dort sofort gestellt
    /// (`pendingQuestion`, wie von der Heute-Seite), statt erst im Feld zu
    /// liegen: Sie noch einmal abzuschicken wäre der Preis dafür, dass Lotti
    /// sie nicht beantworten kann.
    private func insArchiv(_ frage: String) {
        dismiss()
        model.navigation.removeAll()
        // On the iPad, Analyse, Abos, Merkliste and Quiz lie over the tabs.
        model.tabletPage = nil
        model.selectedTab = .questions
        model.pendingQuestion = frage
    }

    // MARK: Unterkante

    /// Ohne beantwortete Einwilligung bleibt alles gesperrt — die Karte
    /// darüber sagt, warum.
    private var darfFragen: Bool { model.conversationSavingPreference != nil }

    private var kannSenden: Bool {
        !input.trimmed.isEmpty && darfFragen && streaming == nil
    }

    /// Suggestions (only in an empty chat) and the composer, docked above
    /// the keyboard.
    private var unterkante: some View {
        VStack(alignment: .trailing, spacing: 0) {
            if turns.isEmpty && darfFragen {
                // Stacked on the right like quick replies: they are things
                // the READER could say. The page's own two first, then
                // "Was sehe ich hier?" — the one that always works.
                VStack(alignment: .trailing, spacing: 0) {
                    ForEach(starters, id: \.self) { frage in
                        chip(frage) { self.frage(frage) }
                    }
                    chip(Self.seitenFrage, .sparkles) { frage("") }
                }
                .padding(.horizontal, RatsSpacing.md)
                .transition(.opacity)
            }
            composer
        }
        .frame(maxWidth: .infinity, alignment: .trailing)
        .background(RatsColor.page)
        .animation(RatsMotion.flow, value: turns.isEmpty)
        .animation(RatsMotion.flow, value: starters)
    }

    private var composer: some View {
        HStack(alignment: .bottom, spacing: RatsSpacing.sm) {
            HStack(alignment: .lastTextBaseline, spacing: RatsSpacing.xs) {
                TextField("Frag Lotti zu dieser Seite …", text: $input, axis: .vertical)
                    .font(.callout)
                    .lineLimit(1...5)
                    .focused($composerFocused)
                    .submitLabel(.send)
                    .disabled(!darfFragen)
                    .onSubmit { if kannSenden { frage(input) } }
                    // Dieselbe Grenze wie der Server — sonst 422 (s. `LottiFrage`).
                    .onChange(of: input) { _, neu in
                        let kurz = LottiFrage.gekuerzt(neu)
                        if kurz != neu { input = kurz }
                    }
                if let zaehler = LottiFrage.zaehler(input) {
                    Text(zaehler)
                        .font(.caption2.monospacedDigit())
                        .foregroundStyle(input.count >= LottiFrage.maxZeichen
                                         ? RatsColor.signal : RatsColor.muted)
                        .accessibilityLabel("\(input.count) von \(LottiFrage.maxZeichen) Zeichen")
                }
            }
            .padding(.horizontal, 14)
            .padding(.vertical, 10)
            .frame(minHeight: 42)
            .background(RatsColor.card, in: RoundedRectangle(cornerRadius: 21, style: .continuous))
            .overlay(
                RoundedRectangle(cornerRadius: 21, style: .continuous)
                    .stroke(composerFocused ? RatsColor.primary.opacity(0.5) : RatsColor.border)
            )
            sendeKnopf
        }
        .padding(.horizontal, RatsSpacing.md)
        .padding(.vertical, RatsSpacing.sm)
    }

    /// Send while idle, stop while Lotti is writing — like the web window.
    @ViewBuilder
    private var sendeKnopf: some View {
        if streaming != nil {
            Button(action: stoppen) {
                RatsIcon(.square, size: 13)
                    .foregroundStyle(RatsColor.text)
                    .frame(width: 42, height: 42)
                    .background(RatsColor.card, in: Circle())
                    .overlay(Circle().stroke(RatsColor.border))
            }
            .buttonStyle(RatsPlainButtonStyle())
            .accessibilityLabel("Antwort stoppen")
        } else {
            Button { frage(input) } label: {
                RatsIcon(.arrowUp, size: 18)
                    .foregroundStyle(RatsColor.primaryText)
                    .frame(width: 42, height: 42)
                    // Leer ist leer: Ein voll deckender Knopf sieht aus, als
                    // ließe sich etwas abschicken.
                    .background(RatsColor.primary.opacity(kannSenden ? 1 : 0.35), in: Circle())
            }
            .buttonStyle(RatsPlainButtonStyle())
            .disabled(!kannSenden)
            .accessibilityLabel("Fragen")
        }
    }

    // MARK: Startfragen

    private func startfragenLaden() async {
#if DEBUG
        if fixture {
            starters = ["Was heißt Tilgung?", "Wie viele Schulden hat die Stadt?"]
            return
        }
#endif
        let antwort: AssistantStarters? = try? await model.api.get(
            "/api/council/assistant/starters",
            query: [URLQueryItem(name: "route", value: screen.route)]
        )
        // Höchstens zwei, wie im Web — mehr Chips wären eine Liste.
        starters = Array((antwort?.starters ?? []).prefix(2))
    }

    // MARK: Die Einwilligung

    private func einwilligen(_ ja: Bool) {
        guard !einwilligungLaeuft else { return }
        einwilligungLaeuft = true
        einwilligungFehler = nil
        Task {
            defer { einwilligungLaeuft = false }
            do {
                try await model.setConversationSaving(ja)
            } catch {
                einwilligungFehler = "Das konnte gerade nicht gespeichert werden."
            }
        }
    }

    // MARK: Die Frage

    /// Stops Lotti mid-answer. What she wrote so far stays, marked as cut off.
    private func stoppen() {
        guard streaming != nil, let letzte = turns.indices.last else { return }
        turns[letzte].stopped = true
        turns[letzte].status = nil
        streaming?.cancel()
    }

    private func frage(_ roh: String) {
        guard streaming == nil else { return }
        // Ohne beantwortete Einwilligung wird nicht gefragt — dieselbe Regel
        // wie im Ratsgespräch und im Web.
        guard model.conversationSavingPreference != nil else { return }
        let frage = roh.trimmed
        input = ""
        composerFocused = false
        // Die letzten drei Runden als Gedächtnis — mehr nicht: Das Blatt ist
        // ein Gespräch über EINE Seite, kein Protokoll.
        let verlauf = turns.suffix(3).map {
            AskRound(question: $0.question, answer: $0.answer)
        }
        turns.append(AssistantTurn(question: frage, status: "Lotti liest die Seite …", isLive: true))
        let index = turns.count - 1
        streaming = Task {
            defer { streaming = nil }
            /// Stopped on purpose — then no error sentence, whatever the
            /// cancelled request throws (CancellationError or URLError).
            @MainActor func gestoppt() -> Bool { !turns.indices.contains(index) || turns[index].stopped }
            do {
                let request = try await model.api.makeStreamingRequest(
                    "/api/council/explain",
                    body: ExplainRequest(
                        route: screen.route,
                        pageTitle: title,
                        heading: screen.heading,
                        question: frage,
                        refs: screen.refs,
                        history: verlauf,
                        conversationID: model.lottiConversationID
                    )
                )
                for try await event in model.sse.events(for: request) {
                    guard !Task.isCancelled, !gestoppt() else { break }
                    switch event.type {
                    case "step":
                        turns[index].status = event.step == "answer"
                            ? "Lotti formuliert …" : "Lotti liest die Seite …"
                    case "token":
                        turns[index].status = nil
                        turns[index].answer += event.text ?? ""
                    case "replace":
                        turns[index].status = nil
                        turns[index].answer = event.text ?? turns[index].answer
                    case "error":
                        // Der Server schickt den Satz als `message`, nicht als
                        // `text` — bis 03.10.2026 stand deshalb immer der Ersatz da.
                        throw APIError(statusCode: 0,
                                       message: event.fields["message"]?.string ?? event.text
                                           ?? "Die Erklärung ist abgebrochen.",
                                       retryAfter: nil)
                    case "done":
                        turns[index].status = nil
                        let done = try? event.decodedDone()
                        turns[index].leadsToCouncilQuestion = done?.leadsToCouncilQuestion ?? false
                        turns[index].handoff = done?.mode == "handoff"
                        // In LOTTIS Gespräch, nicht ins Ratsgespräch: Die
                        // beiden tragen im Konto verschiedene Arten.
                        if event.conversationID != nil || event.conversationIsGone {
                            model.lottiConversationID = event.conversationID
                        }
                    default: break
                    }
                }
            } catch is CancellationError {
                // Blatt zu oder gestoppt — nichts zu melden.
            } catch let fehler as APIError {
                guard !gestoppt() else { return }
                turns[index].status = nil
                turns[index].error = LottiFrage.fehlerText(fehler)
                // Abgelehnt (zu lang, Kontingent) heißt nicht: Frage weg.
                if (400..<500).contains(fehler.statusCode), input.isEmpty { input = frage }
            } catch {
                guard !gestoppt() else { return }
                turns[index].status = nil
                turns[index].error = "Die Verbindung riss ab. Frag es gern noch einmal."
            }
        }
    }
}

extension SSEEvent {
    /// Der Schluss-Rahmen als Modell — `mode`, `next`, `glossary`.
    func decodedDone() throws -> ExplainDone {
        try JSONDecoder().decode(ExplainDone.self, from: JSONEncoder().encode(fields))
    }
}

private extension String {
    var trimmed: String { trimmingCharacters(in: .whitespacesAndNewlines) }
}

/// Lottis Antwort mit ihren Absätzen und ihrer Fettung.
///
/// **Ein einziger `Text` reicht nicht**, und das ist keine Feinheit: Die
/// Antworten ohne Modell beginnen mit `**Begriff** — …` und `**Titel**`, und
/// als roher String standen dort Sternchen. Ein `AttributedString` über den
/// ganzen Text löst das nur halb — SwiftUI setzt ihn in EINE Zeile und
/// verliert dabei jede Blockgrenze („… vergeben.Die Zahlen …", gemessen im
/// Simulator am 21.09.2026). Deshalb dieselbe Zerlegung wie im Ratsgespräch
/// (`questionAnswerBlocks`); wer sie ändert, ändert beide Flächen zugleich.
struct LottiAnswerText: View {
    let text: String
    /// Still being written: the cursor stands at the end of the last line,
    /// and every new paragraph fades in (`StreamingAnswer`).
    var cursor = false

    var body: some View {
        let blocks = questionAnswerBlocks(text)
        VStack(alignment: .leading, spacing: RatsSpacing.sm) {
            ForEach(Array(blocks.enumerated()), id: \.offset) { index, block in
                let letzter = cursor && index == blocks.count - 1
                Group {
                    switch block {
                    case .heading(let s), .subheading(let s):
                        // Überschriften verbietet der Prompt — käme doch eine,
                        // ist sie ein normaler Satz und keine Zwischenzeile.
                        absatz(s, marke: letzter)
                    case .paragraph(let s):
                        absatz(s, marke: letzter)
                    case .table(let zeilen):
                        // Lotti schreibt keine Tabellen (nur „Frag den Rat“ mit
                        // `tables`); käme doch eine, steht jede Zeile als Satz da
                        // („Jahr: 2025, Wert: 539 %“) statt roher Striche.
                        if let tabelle = questionAnswerTable(zeilen) {
                            ForEach(Array(tabelle.rows.enumerated()), id: \.offset) { i, zeile in
                                absatz(zip(tabelle.head, zeile).map { "\($0): \($1)" }.joined(separator: ", "),
                                       marke: letzter && i == tabelle.rows.count - 1)
                            }
                        }
                    case .list(let zeilen):
                        VStack(alignment: .leading, spacing: RatsSpacing.xs) {
                            ForEach(Array(zeilen.enumerated()), id: \.offset) { i, zeile in
                                HStack(alignment: .firstTextBaseline, spacing: RatsSpacing.xs) {
                                    Text("·").foregroundStyle(RatsColor.muted)
                                    absatz(zeile, marke: letzter && i == zeilen.count - 1)
                                }
                                .ratsStaggered(0, enabled: cursor)
                            }
                        }
                    }
                }
                .ratsStaggered(0, enabled: cursor)
            }
        }
    }

    private func absatz(_ s: String, marke: Bool = false) -> some View {
        Text(marke ? inline(s) + answerCursor() : inline(s))
            .font(.callout)
            .foregroundStyle(RatsColor.text)
            .textSelection(.enabled)
            .fixedSize(horizontal: false, vertical: true)
    }

    /// Inline-Markdown EINES Blocks. Scheitert das Parsen — ein halber Strom
    /// trägt ein offenes `**` —, bleibt der rohe Text; lesbar ist er allemal.
    private func inline(_ s: String) -> AttributedString {
        // Lottis Text ist Modellausgabe über fremde Dokumente — ein Link darin
        // geht nur auf die Stadt oder auf Ratslotse (s. `ExterneLinks`).
        ExterneLinks.bereinigt((try? AttributedString(
            markdown: s,
            options: .init(interpretedSyntax: .inlineOnlyPreservingWhitespace,
                           failurePolicy: .returnPartiallyParsedIfPossible)
        )) ?? AttributedString(s))
    }
}

/// Lotti is typing: three dots in a wave, plus the step the server reports.
///
/// The words stay next to the dots, as in the web window: "Lotti liest die
/// Seite" explains a second of waiting, three dots alone do not. With
/// Reduce Motion the dots stand still.
struct LottiTippt: View {
    let text: String
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    var body: some View {
        HStack(spacing: RatsSpacing.sm) {
            TimelineView(.animation(minimumInterval: 1 / 30, paused: reduceMotion)) { context in
                let t = context.date.timeIntervalSinceReferenceDate
                HStack(spacing: 4) {
                    ForEach(0..<3, id: \.self) { i in
                        let welle = reduceMotion ? 0.6 : Self.welle(t, punkt: i)
                        Circle()
                            .fill(RatsColor.signal)
                            .frame(width: 7, height: 7)
                            .opacity(0.35 + 0.65 * welle)
                            .offset(y: -2.5 * welle)
                    }
                }
                .frame(height: 12)
            }
            Text(text)
                .font(.footnote)
                .foregroundStyle(RatsColor.muted)
        }
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(text)
    }

    /// 0…1 per dot, staggered so three equal dots become a wave.
    static func welle(_ t: TimeInterval, punkt: Int) -> Double {
        max(0, sin(2 * .pi * (t * 1.4 - Double(punkt) * 0.16)))
    }
}

/// Ab iOS 26 legt das System eine weiche, halb durchsichtige Kante unter die
/// Kopfzeile — Text scheint dort durch, bei AX-XL ganze Zeilen. Die harte
/// Kante schneidet sauber ab; vor iOS 26 reicht `toolbarBackground`.
private struct HarteKopfkante: ViewModifier {
    func body(content: Content) -> some View {
        if #available(iOS 26.0, *) {
            content.scrollEdgeEffectStyle(.hard, for: .top)
        } else {
            content
        }
    }
}
