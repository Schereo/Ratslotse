import AVFoundation
import Charts
import MapKit
import RatslotseAPI
import RatslotseDesign
import SwiftUI
import UIKit

private struct ResearchCurrentResponse: Codable, Sendable {
    let job: ResearchSnapshot?
    let remaining: Int?
}

private struct ResearchStartResponse: Codable, Sendable {
    let jobID: String
    let remaining: Int?

    enum CodingKeys: String, CodingKey {
        case jobID = "job_id"
        case remaining
    }
}

private struct ResearchSnapshot: Codable, Sendable {
    let id: String
    let question: String
    let status: String
    let report: String?
    let sources: JSONValue?
}

private struct ResearchFacet: Identifiable {
    let id = UUID()
    let name: String
    var hits: Int?
}

private struct ResearchState {
    var jobID: String?
    var status = "laeuft"
    var phase = "zerlegen"
    var facets: [ResearchFacet] = []
    var eventsSeen = 0
    var partialPossible = false
}

private struct QuestionTurn: Identifiable {
    let id = UUID()
    let question: String
    var answer = ""
    var sources: [DecisionSummary] = []
    var evidence: [String: JSONValue] = [:]
    var suggestions: [String] = []
    var status: String?
    /// Der Suchweg: jeder Schritt der Frage mit seinem Ergebnis (`SearchTrail`).
    var trail: [SearchTrailEntry] = []
    /// Der Strom dieser Frage läuft noch — vom Absenden bis `done`, Abbruch
    /// oder Fehler. Entscheidet, ob der letzte Schritt des Suchwegs sich dreht.
    var isStreaming = false
    /// Asked here and now: the answer is written in front of the reader
    /// (`StreamingAnswer`). A loaded conversation stands there at once.
    var isLive = false
    /// Stopped with the stop button — what came so far stands there at once.
    var stopped = false
    var error: String?
    var research: ResearchState?
    /// The report as blocks (Recherche Plus, `ReportBlocksView`). Empty for
    /// every other answer — then `answer` is drawn as text. Comes from the
    /// stream frame `blocks`, or from `sources.bausteine` of a stored report.
    var blocks: [ReportBlock] = []
    /// Die Kennung der Server-Kopie dieser Antwort — Teilen geht nur über sie.
    var answerID: String?
    /// Die Verbindung riss, während die App im Hintergrund lag. Beim nächsten
    /// Aktivwerden fragt die Ansicht genau einmal von selbst noch einmal.
    var interruptedInBackground = false

    /// Die Paragrafen der Geschäftsordnung, aus denen eine Verfahrensfrage
    /// beantwortet wurde. Aus `evidence` gelesen statt eigens gespeichert —
    /// so kommt sie aus dem Strom, aus einem geladenen Gespräch und aus einer
    /// wiederhergestellten Recherche auf demselben Weg.
    var rulesOfProcedure: RulesOfProcedureCard? {
        RulesOfProcedureCard(sourcesFrame: evidence)
    }
}

struct QuestionPerson: Decodable, Sendable, Hashable {
    let slug: String
    let name: String?
    let vorname: String
    let nachname: String
    let art: String
    let party: String?
    let aktiv: Bool
}

private struct QuestionPeopleEnvelope: Decodable, Sendable {
    let people: [QuestionPerson]
}

private struct QuestionExamplesEnvelope: Decodable, Sendable {
    /// Die kuratierte Top 20 (`council/example_questions.py`), in der
    /// Reihenfolge, in der die App sie durchrotiert. Optional, weil ein Server
    /// vor dem 22.11.2026 das Feld nicht kennt — dann bleiben die gemerkten
    /// oder eingebauten Fragen stehen, statt dass das Decodieren scheitert.
    ///
    /// Bis dahin las die App hier `sessions` und baute daraus „Was hat der
    /// <Ausschuss> am <Datum> beschlossen?" — oft ein Gremium, das kaum jemand
    /// kennt, mit einem Datum von vor zwei Monaten (Tims Befund 22.11.2026).
    let questions: [String]?
}

/// Welche Beispielfragen gerade dran sind: bei jedem Erscheinen die nächsten
/// vier, bis alle einmal da waren. Weiterrücken statt würfeln — Zufall zeigt
/// dieselbe Frage oft zweimal hintereinander und manche lange gar nicht.
/// Dieselbe Regel wie im Web (`lib/qa-zuletzt.ts`). Gemerkt je Gerät, nicht
/// je Konto: Die Liste ist für alle gleich.
@MainActor
struct QuestionExampleRotation {
    private static let questionsKey = "ratslotse.qa.example-questions"
    private static let offsetKey = "ratslotse.qa.example-offset"
    static let shownCount = 4

    let defaults: UserDefaults

    init(defaults: UserDefaults = .standard) { self.defaults = defaults }

    /// Die Liste vom letzten Abruf; leer heißt: noch nie geladen.
    var storedQuestions: [String] { defaults.stringArray(forKey: Self.questionsKey) ?? [] }

    func store(_ questions: [String]) {
        defaults.set(questions, forKey: Self.questionsKey)
    }

    /// Der Ausschnitt für DIESES Erscheinen; rückt den Zähler weiter.
    func next(from questions: [String]) -> [String] {
        let offset = max(0, defaults.integer(forKey: Self.offsetKey))
        defaults.set((offset + Self.shownCount) % 1_000_000, forKey: Self.offsetKey)
        return Self.window(questions, offset: offset, count: Self.shownCount)
    }

    /// `count` Fragen ab `offset`, über das Ende hinweg am Anfang weiter.
    static func window(_ questions: [String], offset: Int, count: Int) -> [String] {
        guard !questions.isEmpty, count > 0 else { return [] }
        let start = ((offset % questions.count) + questions.count) % questions.count
        return (0..<min(count, questions.count)).map { questions[(start + $0) % questions.count] }
    }
}

struct QuestionsView: View {
    let model: AppModel
    @Environment(\.scenePhase) private var scenePhase
    @Environment(\.horizontalSizeClass) private var horizontalSizeClass
    @State private var input = ""
    @State private var turns: [QuestionTurn] = []
    @State private var streamTask: Task<Void, Never>?
    @State private var researchStreamTask: Task<Void, Never>?
    @State private var rateLimitUntil: Date?
    @State private var researchMode = false
    @State private var researchRemaining: Int?
    @State private var showConversations = false
    @State private var isSavingConversationPreference = false
    @State private var conversationPreferenceError: String?
    @State private var personLexicon: [QuestionPerson] = []
    @State private var questionExamples: [String] = Self.fallbackQuestionExamples
    @FocusState private var composerFocused: Bool
    /// Unterkante des Gesprächs und Oberkante des Eingabefelds, beide in
    /// Bildschirmkoordinaten. Liegt das Ende unter dem Eingabefeld, ist die
    /// Leserin hochgescrollt — dann erscheint der Sprung-Pfeil.
    @State private var chatEndY: CGFloat = 0
    @State private var composerTopY: CGFloat = .infinity
    /// Die App lag im Hintergrund, während eine schnelle Frage lief. Reißt
    /// der Stream danach, ist das der Grund — nicht der Server.
    @State private var backgroundedWhileStreaming = false

    private static let chatEndAnchor = "chat-end"

    private var isSending: Bool {
        streamTask != nil || turns.contains { $0.research?.status == "laeuft" }
    }
    private var composerBottomPadding: CGFloat {
        // Die Tab-Leiste kommt seit dem 09.09.2026 als Safe-Area-Rand aus
        // NativeRootView (gemessen, bei Tastatur null) — die früheren 82 pt
        // hier waren der Ersatz dafür. Übrig bleibt der optische Abstand
        // zwischen den beiden Glasflächen.
        horizontalSizeClass == .compact ? 10 : 18
    }
    private var shouldAutoScroll: Bool {
#if DEBUG
        ratsDebugValue("RATSLOTSE_DEBUG_QUESTION_FIXTURE") == nil
#else
        true
#endif
    }
    private var showsJumpToEnd: Bool {
        // 220 pt Toleranz — gut ein Viertel Bildschirm. Mit 40 pt stand der
        // Pfeil schon, sobald die letzte Karte einen Fingerbreit nach oben
        // gewischt war: „gefühlt immer“ (Tim, 09.09.2026). Er soll erst
        // kommen, wenn man wirklich im Gespräch unterwegs ist.
        !turns.isEmpty && chatEndY > composerTopY + 220
    }

    var body: some View {
        GeometryReader { geometry in
            // Die Breite liegt hier bereits rechts neben der iPad-Navigation.
            // 900 pt lassen auf 11"-iPads im Querformat genug Raum für Chat
            // und die feste Belegspalte, ohne die Portraitansicht zu zerquetschen.
            let showsEvidenceSidebar = geometry.size.width >= 900
            let usesCompactWelcome = geometry.size.width < 600 && geometry.size.height < 950

            HStack(spacing: 0) {
                chatColumn(
                    showsEvidenceInline: !showsEvidenceSidebar,
                    usesCompactWelcome: usesCompactWelcome
                )
                    .frame(maxWidth: showsEvidenceSidebar ? 744 : .infinity)

                if showsEvidenceSidebar {
                    Rectangle()
                        .fill(RatsColor.separator)
                        .frame(width: 1)
                        .padding(.vertical, 14)

                    QuestionEvidenceSidebar(turn: turns.last, model: model)
                        .frame(width: 376)
                }
            }
            .frame(maxWidth: showsEvidenceSidebar ? 1_121 : .infinity)
            .frame(maxWidth: .infinity)
        }
        .background(RatsColor.stage)
        .toolbar(.hidden, for: .navigationBar)
        .onAppear {
            if !model.questionPrefill.isEmpty {
                input = model.questionPrefill
                model.questionPrefill = ""
            }
            askPendingQuestionIfNeeded()
#if DEBUG
            if turns.isEmpty,
               let name = ratsDebugValue("RATSLOTSE_DEBUG_QUESTION_FIXTURE"),
               let fixture = debugQuestionFixture(named: name) {
                turns = [fixture]
            }
            // Eine echte Frage ohne Tippen stellen — für die Sichtprobe des
            // Suchwegs gegen ein lokales Backend (`RATSLOTSE_API_BASE_URL`).
            if turns.isEmpty, let question = ratsDebugValue("RATSLOTSE_DEBUG_ASK") {
                ask(question)
            }
            researchMode = ratsDebugValue("RATSLOTSE_DEBUG_RESEARCH_MODE") == "1"
            showConversations = ratsDebugValue("RATSLOTSE_DEBUG_QUESTION_SHEET") == "conversations"
#endif
        }
        .task { await restoreCurrentResearch() }
        // Mit Kennung als Schlüssel: Kommt das Konto erst nach dem Erscheinen
        // der Ansicht aus dem Speicher (Kaltstart direkt auf diesem Tab), läuft
        // die Wiederherstellung noch einmal, statt einmalig ins Leere zu gehen.
        .task(id: model.activeConversationID) { await restoreActiveConversationIfNeeded() }
        .task(id: model.questionShareToken) { await loadPendingSharedAnswer() }
        .onChange(of: model.pendingQuestion) { _, _ in askPendingQuestionIfNeeded() }
        .task { await loadPersonLexicon() }
        .task { await loadQuestionExamples() }
        .onChange(of: scenePhase) { _, phase in
            if phase == .active {
                reconnectRunningResearchIfNeeded()
                resumeInterruptedQuestionIfNeeded()
            } else {
                if streamTask != nil { backgroundedWhileStreaming = true }
                researchStreamTask?.cancel()
                researchStreamTask = nil
            }
        }
        .onDisappear {
            streamTask?.cancel()
            streamTask = nil
            researchStreamTask?.cancel()
            researchStreamTask = nil
        }
        .sheet(isPresented: $showConversations, onDismiss: dismissStrayKeyboard) {
            ConversationsView(
                model: model,
                activeConversationID: model.activeConversationID,
                currentTitle: turns.first?.question,
                currentTurnCount: turns.count,
                onNew: startNewConversation,
                onOpen: loadConversation,
                onDeletedActive: startNewConversation
            )
                .ratsLargeSheet()
        }
    }

    private func chatColumn(showsEvidenceInline: Bool, usesCompactWelcome: Bool) -> some View {
        VStack(spacing: 0) {
            HStack(spacing: 10) {
                VStack(alignment: .leading, spacing: 2) {
                    Text("Frag den Rat")
                        .font(RatsFont.title(24))
                    Text("Antworten mit amtlichen Quellen")
                        .font(RatsFont.body(12))
                        .foregroundStyle(RatsColor.secondary)
                }
                Spacer(minLength: 0)
                if model.conversationSavingPreference == 1 {
                    Button { showConversations = true } label: {
                        Label {
                            Text("Gespräche")
                        } icon: {
                            RatsGlyphView(glyph: .history, color: RatsColor.bodyText)
                                .frame(width: 16, height: 16)
                        }
                        .font(RatsFont.body(12, weight: .semibold))
                        .foregroundStyle(RatsColor.bodyText)
                        .padding(.horizontal, 11)
                        .frame(height: 40)
                        .questionHeaderActionSurface()
                    }
                    .buttonStyle(QuestionHeaderActionButtonStyle())
                    .accessibilityLabel("Chatverlauf öffnen")
                }
                if !turns.isEmpty || model.activeConversationID != nil {
                    Button(action: startNewConversation) {
                        RatsLabel("Neu", .squarePen)
                            .font(RatsFont.body(12, weight: .semibold))
                            .foregroundStyle(RatsColor.bodyText)
                            .padding(.horizontal, 11)
                            .frame(height: 40)
                            .questionHeaderActionSurface()
                    }
                    .buttonStyle(QuestionHeaderActionButtonStyle())
                    .accessibilityLabel("Neuen Chat beginnen")
                }
            }
            .foregroundStyle(RatsColor.text)
            .padding(.horizontal, 18)
            .padding(.top, 16)
            .padding(.bottom, 5)

            ScrollViewReader { proxy in
                ScrollView {
                    // Der äußere VStack ist bewusst nicht lazy: Die Endmarke
                    // darunter muss ihre Lage auch dann melden, wenn sie weit
                    // unter dem sichtbaren Ausschnitt liegt — in einem
                    // LazyVStack gäbe es sie dort gar nicht.
                    VStack(spacing: 0) {
                    LazyVStack(alignment: .leading, spacing: 26) {
                        if turns.isEmpty {
                            if model.conversationSavingPreference == nil {
                                ConversationMemoryConsentCard(
                                    isSaving: isSavingConversationPreference,
                                    error: conversationPreferenceError,
                                    choose: saveConversationPreference
                                )
                                .transition(.opacity.combined(with: .move(edge: .top)))
                            } else {
                                EmptyQuestionsView(
                                    usesCompactLayout: usesCompactWelcome,
                                    examples: questionExamples,
                                    select: askUsingSelectedMode
                                )
                            }
                        }
                        ForEach(turns) { turn in
                            QuestionTurnView(
                                turn: turn,
                                model: model,
                                people: personLexicon,
                                ask: askUsingSelectedMode,
                                editQuestion: editQuestion,
                                stopResearch: stopResearch,
                                requestPartialResearch: requestPartialResearch,
                                reconnectResearch: reconnectResearch,
                                showsEvidenceInline: showsEvidenceInline
                            )
                                .id(turn.id)
                        }
                    }
                    .frame(maxWidth: 780, alignment: .leading)
                    .padding(.horizontal, 18)
                    .padding(.vertical, 24)
                    Color.clear
                        .frame(height: 1)
                        .id(Self.chatEndAnchor)
                        .background {
                            GeometryReader { geometry in
                                Color.clear.onChange(of: geometry.frame(in: .global).minY, initial: true) { _, y in
                                    chatEndY = y
                                }
                            }
                        }
                    }
                }
                // Einmal ins Feld getippt, blieb die Tastatur bis zum Senden
                // stehen — auf dem iPhone blieb vom Gespräch ein Drittel
                // übrig. Ziehen am Gespräch schiebt sie mit weg, ein Tipp
                // daneben ebenso; die Knöpfe im Gespräch reagieren weiter.
                .scrollDismissesKeyboard(.interactively)
                .simultaneousGesture(TapGesture().onEnded { composerFocused = false })
#if DEBUG
                // Visual check without a finger (`simctl` cannot scroll):
                // `RATSLOTSE_DEBUG_SCROLL_END_AFTER=<seconds>` scrolls slowly to
                // the end — what waits below the fold has to arrive on the way.
                .task {
                    guard let raw = ratsDebugValue("RATSLOTSE_DEBUG_SCROLL_END_AFTER"),
                          let delay = Double(raw) else { return }
                    try? await Task.sleep(for: .seconds(delay))
                    withAnimation(.easeInOut(duration: 7)) { proxy.scrollTo(Self.chatEndAnchor, anchor: .bottom) }
                }
#endif
                .overlay(alignment: .bottom) {
                    if showsJumpToEnd {
                        JumpToEndButton { scrollToEnd(proxy) }
                            .padding(.bottom, 10)
                            .transition(.opacity.combined(with: .move(edge: .bottom)))
                    }
                }
                .animation(RatsMotion.flow, value: showsJumpToEnd)
                .onChange(of: turns.count) { _, _ in
                    guard shouldAutoScroll else { return }
                    if let id = turns.last?.id { withAnimation { proxy.scrollTo(id, anchor: .bottom) } }
                }
            }

        }
        .safeAreaInset(edge: .bottom, spacing: 0) {
            VStack(spacing: 7) {
                if let rateLimitUntil, rateLimitUntil > .now {
                    TimelineView(.periodic(from: .now, by: 1)) { context in
                        let seconds = max(1, Int(rateLimitUntil.timeIntervalSince(context.date).rounded(.up)))
                        RatsLabel("Neue Frage in \(seconds) s", .hourglass)
                            .font(RatsFont.body(11, weight: .semibold))
                            .foregroundStyle(RatsColor.warning)
                    }
                }
                RatsQuestionComposer(
                    text: $input,
                    researchMode: $researchMode,
                    focus: $composerFocused,
                    researchRemaining: researchRemaining,
                    isSending: isSending,
                    isEnabled: model.conversationSavingPreference != nil,
                    action: submitOrStop
                )
            }
            .frame(maxWidth: 780)
            .padding(.horizontal, 16)
            .padding(.top, 8)
            .padding(.bottom, composerBottomPadding)
            .frame(maxWidth: .infinity)
            .background {
                GeometryReader { geometry in
                    Color.clear.onChange(of: geometry.frame(in: .global).minY, initial: true) { _, y in
                        composerTopY = y
                    }
                }
            }
        }
    }

    /// Zweite Sicherung gegen die Geister-Tastatur: Was nach dem Blatt noch
    /// Erstantwortender ist, gibt ab — das Gespräch fokussiert danach nichts.
    private func dismissStrayKeyboard() {
        composerFocused = false
        UIApplication.shared.sendAction(#selector(UIResponder.resignFirstResponder), to: nil, from: nil, for: nil)
    }

    private func scrollToEnd(_ proxy: ScrollViewProxy) {
        withAnimation(RatsMotion.travel) { proxy.scrollTo(Self.chatEndAnchor, anchor: .bottom) }
    }

    /// Von der Heute-Seite abgeschickt: sofort fragen, nicht erst ins Feld
    /// legen. Läuft in `onAppear` UND bei Änderung, weil die Ansicht im
    /// TabView schon leben kann, wenn die Frage gesetzt wird.
    private func askPendingQuestionIfNeeded() {
        guard let question = model.pendingQuestion else { return }
        model.pendingQuestion = nil
        guard model.conversationSavingPreference != nil else {
            input = question
            return
        }
        ask(question)
    }

    /// Lange drücken auf die eigene Frage → „Bearbeiten“: Der Text steht
    /// wieder im Feld, die Tastatur kommt — zum schnellen Umformulieren.
    private func editQuestion(_ question: String) {
        input = question
        composerFocused = true
    }

    /// Riss die schnelle Frage, weil die App im Hintergrund lag, wird sie
    /// beim Zurückkommen genau einmal von selbst neu gestellt. Sonst stünde
    /// dort „Noch einmal versuchen“ für etwas, das die Leserin gar nicht
    /// verursacht hat — die Frage lief ja, als sie kurz die App wechselte.
    private func resumeInterruptedQuestionIfNeeded() {
        guard streamTask == nil,
              let last = turns.last, last.interruptedInBackground, last.research == nil
        else { return }
        if let rateLimitUntil, rateLimitUntil > .now { return }
        turns.removeLast()
        ask(last.question)
    }

    private func loadPersonLexicon() async {
        guard personLexicon.isEmpty else { return }
        guard let response: QuestionPeopleEnvelope = try? await model.api.get("/api/council/people-directory") else {
            return
        }
        personLexicon = response.people
    }

    private func loadQuestionExamples() async {
        // Vor dem ersten `await`: Der neue Ausschnitt steht, bevor die Ansicht
        // gezeichnet ist, und tauscht nicht danach den Text.
        let rotation = QuestionExampleRotation()
        let stored = rotation.storedQuestions
        questionExamples = rotation.next(from: stored.isEmpty ? Self.fallbackQuestionExamples : stored)

        guard let response: QuestionExamplesEnvelope = try? await model.api.get("/api/council/qa-beispiele"),
              let questions = response.questions?.filter({ !$0.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty }),
              !questions.isEmpty
        else { return }
        rotation.store(questions)
        // Nur beim allerersten Mal sofort einwechseln — danach steht die
        // gemerkte Liste schon da, und die neue gilt ab dem nächsten Erscheinen.
        if stored.isEmpty {
            questionExamples = QuestionExampleRotation.window(
                questions, offset: 0, count: QuestionExampleRotation.shownCount)
        }
    }

    /// Nur bis zum allerersten Abruf (und ohne Netz): die ersten vier der
    /// Top 20 vom Server. Danach zählt die gemerkte Liste.
    private static let fallbackQuestionExamples = [
        "Was kostet der Neubau des Stadions?",
        "Was tut die Stadt für bezahlbaren Wohnraum?",
        "Was wurde zur Wärmeplanung beschlossen?",
        "Wie ist der Stand bei der Cäcilienbrücke?",
    ]

    private func submitOrStop() {
        if streamTask != nil {
            streamTask?.cancel()
            streamTask = nil
            if let last = turns.indices.last {
                turns[last].status = "Abgebrochen – deine Frage bleibt erhalten."
                turns[last].isStreaming = false
                turns[last].stopped = true
            }
            return
        }
        if let running = turns.last(where: { $0.research?.status == "laeuft" }) {
            stopResearch(running.id)
            return
        }
        askUsingSelectedMode(input)
    }

    private func askUsingSelectedMode(_ raw: String) {
        guard model.conversationSavingPreference != nil else {
            conversationPreferenceError = "Bitte wähle zuerst, ob Gespräche gespeichert werden sollen."
            return
        }
        if researchMode { askResearch(raw) }
        else { ask(raw) }
    }

    private func saveConversationPreference(_ enabled: Bool) {
        guard !isSavingConversationPreference else { return }
        isSavingConversationPreference = true
        conversationPreferenceError = nil
        Task {
            defer { isSavingConversationPreference = false }
            do {
                try await model.setConversationSaving(enabled)
            } catch {
                conversationPreferenceError = "Deine Wahl konnte nicht gespeichert werden. Bitte versuche es noch einmal."
            }
        }
    }

    private func startNewConversation() {
        streamTask?.cancel()
        streamTask = nil
        researchStreamTask?.cancel()
        researchStreamTask = nil
        turns.removeAll()
        input = ""
        rateLimitUntil = nil
        model.setActiveConversationID(nil)
    }

    private func loadConversation(_ id: Int, payload: JSONValue) {
        streamTask?.cancel()
        streamTask = nil
        researchStreamTask?.cancel()
        researchStreamTask = nil
        let restored = (payload.object?["turns"]?.array ?? []).compactMap { value -> QuestionTurn? in
            guard let fields = value.object else { return nil }
            let question = fields["question"]?.string ?? ""
            guard !question.isEmpty else { return nil }
            let answer = fields["answer"]?.string ?? ""
            let evidence = fields["sources"]?.object ?? [:]
            let sources = evidence["sources"]?.array?.compactMap {
                try? $0.decoded(DecisionSummary.self)
            } ?? []
            var research = evidence["research"]?.bool == true
                ? ResearchState(status: "fertig")
                : nil
            research?.jobID = evidence["deep_job_id"]?.string
            return QuestionTurn(
                question: question,
                answer: answer,
                sources: sources,
                evidence: evidence,
                research: research,
                blocks: ReportBlock.visible(from: evidence["bausteine"]),
                answerID: evidence["answer_id"]?.string
            )
        }
        turns = restored
        model.setActiveConversationID(id)
    }

    private func restoreActiveConversationIfNeeded() async {
        guard model.conversationSavingPreference == 1,
              model.questionShareToken == nil,
              turns.isEmpty,
              let id = model.activeConversationID
        else { return }
        do {
            let payload: JSONValue = try await model.api.get("/api/council/conversations/\(id)")
            guard turns.isEmpty else { return }
            loadConversation(id, payload: payload)
        } catch let error as APIError where error.statusCode == 404 || error.isUnauthorized {
            model.setActiveConversationID(nil)
        } catch {
            // Offline bleibt die Referenz erhalten; beim nächsten Öffnen kann
            // das Gespräch wiederhergestellt werden.
        }
    }

    private func loadPendingSharedAnswer() async {
        guard let token = model.questionShareToken?.trimmingCharacters(in: .whitespacesAndNewlines),
              !token.isEmpty, token.count <= 64 else { return }
        do {
            let snapshot: SharedAnswerSnapshot = try await model.api.get("/api/council/qa-share/\(token)")
            startNewConversation()
            turns = [QuestionTurn(
                question: snapshot.question,
                answer: snapshot.answer,
                sources: snapshot.allSources,
                evidence: snapshot.evidenceFields,
                research: snapshot.blocks.isEmpty ? nil : ResearchState(status: "fertig"),
                blocks: snapshot.blocks
            )]
            model.questionShareToken = nil
        } catch {
            model.questionShareToken = nil
            model.alertMessage = "Die geteilte Antwort konnte nicht geladen werden. Der Link ist möglicherweise abgelaufen oder gelöscht."
        }
    }

    private func ask(_ raw: String) {
        let question = raw.trimmingCharacters(in: .whitespacesAndNewlines)
        guard question.count >= 4 else { return }
        if let rateLimitUntil, rateLimitUntil > .now { return }
        input = ""
        composerFocused = false
        backgroundedWhileStreaming = false
        Task { await model.reportBadgeEvent("frage") }
        let history = turns.suffix(4).map {
            AskRound(question: $0.question, answer: String($0.answer.prefix(600)))
        }
        turns.append(QuestionTurn(question: question, status: "Beschlüsse durchsuchen …", isStreaming: true, isLive: true))
        let index = turns.count - 1
        // Wer während der Antwort kurz die App wechselt, bekommt sie trotzdem:
        // iOS friert die App sonst nach wenigen Sekunden ein, der Socket stirbt
        // mit, und beim Zurückkommen stand „Noch einmal versuchen“. Die
        // Schonfrist hält den Prozess für die üblichen ~30 s am Leben, die
        // eine Antwort braucht.
        let grace = BackgroundGrace(name: "ratslotse.frage")
        streamTask = Task {
            defer {
                streamTask = nil
                grace.end()
                if turns.indices.contains(index) { turns[index].isStreaming = false }
            }
            do {
                let request = try await model.api.makeStreamingRequest(
                    "/api/council/ask",
                    body: AskRequest(
                        question: question,
                        history: history,
                        conversationID: model.activeConversationID
                    )
                )
                for try await event in model.sse.events(for: request) {
                    guard !Task.isCancelled, turns.indices.contains(index) else { break }
                    switch event.type {
                    case "step":
                        turns[index].status = progressText(event.step)
                        turns[index].trail = SearchTrail.advanced(turns[index].trail, by: event)
                    case "sources":
                        turns[index].evidence = event.fields
                        turns[index].sources = event.fields["sources"]?.array?.compactMap {
                            try? $0.decoded(DecisionSummary.self)
                        } ?? []
                        turns[index].status = "Antwort formulieren …"
                    case "token":
                        turns[index].status = nil
                        turns[index].answer += event.text ?? ""
                    case "replace":
                        turns[index].status = nil
                        turns[index].answer = event.text ?? turns[index].answer
                    case "suggestions": turns[index].suggestions = event.suggestions
                    case "abbruch":
                        turns[index].status = "Die Verbindung brach ab. Die bisherige Antwort bleibt sichtbar."
                        input = question
                    case "error": throw APIError(statusCode: 0, message: event.text ?? "Die Antwort ist abgebrochen.", retryAfter: nil)
                    case "done":
                        turns[index].status = nil
                        turns[index].answerID = event.answerID
                        // The reading aids of the answer's tables come after
                        // the text (`report_table.analyse_answer`).
                        if let analysis = event.fields["table_analysis"], analysis.array != nil {
                            turns[index].evidence["table_analysis"] = analysis
                        }
                        if let conversationID = event.conversationID {
                            model.setActiveConversationID(conversationID)
                        }
                    default: break
                    }
                }
            } catch is CancellationError {
                input = question
            } catch let error as APIError {
                turns[index].error = error.message
                turns[index].status = nil
                input = question
                if let retry = error.retryAfter { rateLimitUntil = .now.addingTimeInterval(retry) }
            } catch {
                turns[index].status = nil
                input = question
                if backgroundedWhileStreaming || scenePhase != .active {
                    turns[index].interruptedInBackground = true
                    turns[index].error = "Die Verbindung riss ab, während die App im Hintergrund lag. Sobald du zurück bist, fragt Ratslotse von selbst noch einmal."
                } else {
                    turns[index].error = error.localizedDescription
                }
            }
        }
    }

    private func askResearch(_ raw: String) {
        let question = raw.trimmingCharacters(in: .whitespacesAndNewlines)
        guard question.count >= 4, researchRemaining != 0 else { return }
        input = ""
        composerFocused = false
        researchMode = false
        let turn = QuestionTurn(
            question: question,
            status: nil,
            isLive: true,
            research: ResearchState()
        )
        turns.append(turn)
        startResearch(turn.id)
    }

    private func startResearch(_ turnID: UUID) {
        researchStreamTask?.cancel()
        researchStreamTask = Task {
            defer { researchStreamTask = nil }
            guard let index = turns.firstIndex(where: { $0.id == turnID }) else { return }
            let question = turns[index].question
            do {
                let response: ResearchStartResponse = try await model.api.send(
                    "/api/council/deep-research",
                    body: DeepResearchRequest(
                        question: question,
                        conversationID: model.activeConversationID
                    )
                )
                guard let current = turns.firstIndex(where: { $0.id == turnID }) else { return }
                turns[current].research?.jobID = response.jobID
                researchRemaining = response.remaining
                model.hasRecoverableResearch = true
                await streamResearch(turnID: turnID, jobID: response.jobID)
            } catch is CancellationError {
                return
            } catch let apiError as APIError where apiError.statusCode == 429 {
                researchRemaining = 0
                researchMode = false
                if let current = turns.firstIndex(where: { $0.id == turnID }) {
                    turns[current].research?.status = "fehler"
                    turns[current].error = "Deine Recherchen für heute sind aufgebraucht. Ab Mitternacht kannst du wieder gründlich recherchieren; schnelle Fragen bleiben verfügbar."
                }
            } catch {
                if let current = turns.firstIndex(where: { $0.id == turnID }) {
                    turns[current].research?.status = "fehler"
                    turns[current].error = error.localizedDescription
                }
            }
        }
    }

    private func streamResearch(turnID: UUID, jobID: String) async {
        var retryDelay = 1.0
        while !Task.isCancelled {
            guard
                let index = turns.firstIndex(where: { $0.id == turnID }),
                turns[index].research?.status == "laeuft"
            else { return }
            let eventsSeen = turns[index].research?.eventsSeen ?? 0
            do {
                let request = try await model.api.makeStreamingRequest(
                    "/api/council/deep-research/\(jobID)/events",
                    query: [.init(name: "ab", value: String(eventsSeen))]
                )
                for try await event in model.sse.events(for: request) {
                    guard !Task.isCancelled else { return }
                    guard let current = turns.firstIndex(where: { $0.id == turnID }) else { return }
                    turns[current].research?.eventsSeen += 1
                    applyResearch(event: event, to: turnID)
                    if turns[current].research?.status != "laeuft" { return }
                    retryDelay = 1
                }
                try await Task.sleep(for: .seconds(1))
            } catch let apiError as APIError where apiError.statusCode == 410 {
                await loadResearchSnapshot(turnID: turnID, jobID: jobID)
                return
            } catch is CancellationError {
                return
            } catch {
                if let current = turns.firstIndex(where: { $0.id == turnID }) {
                    turns[current].error = "Verbindung unterbrochen – Ratslotse verbindet sich erneut."
                }
                try? await Task.sleep(for: .seconds(retryDelay))
                retryDelay = min(8, retryDelay * 2)
            }
        }
    }

    private func applyResearch(event: SSEEvent, to turnID: UUID) {
        guard let index = turns.firstIndex(where: { $0.id == turnID }) else { return }
        switch event.type {
        case "phase":
            turns[index].research?.phase = event.fields["phase"]?.string ?? turns[index].research?.phase ?? "zerlegen"
        case "facets":
            turns[index].research?.facets = event.fields["facets"]?.array?.compactMap(\.string).map {
                ResearchFacet(name: $0)
            } ?? []
            turns[index].research?.phase = "suchen"
        case "facette":
            let name = event.fields["name"]?.string
            if let facetIndex = turns[index].research?.facets.firstIndex(where: { $0.name == name }) {
                turns[index].research?.facets[facetIndex].hits = event.fields["treffer"]?.int
            }
        case "sources":
            turns[index].evidence = event.fields
            turns[index].sources = event.fields["sources"]?.array?.compactMap {
                try? $0.decoded(DecisionSummary.self)
            } ?? []
            turns[index].error = nil
        case "blocks":
            turns[index].blocks = ReportBlock.visible(from: event.fields["blocks"])
        case "token":
            turns[index].answer += event.text ?? ""
            turns[index].error = nil
        case "replace":
            // The server starts the report over as plain text (the report from
            // blocks failed half-way): the blocks no longer match it.
            turns[index].answer = event.text ?? turns[index].answer
            turns[index].blocks = []
            turns[index].error = nil
        case "gestoppt":
            turns[index].research?.status = "gestoppt"
            turns[index].research?.partialPossible = event.fields["partial_report_possible"]?.bool ?? false
        case "fehler":
            turns[index].research?.status = "fehler"
            turns[index].error = "Die Recherche ist abgebrochen. Der Versuch zählt nicht gegen dein Kontingent."
        case "done":
            let jobID = turns[index].research?.jobID
            turns[index].research?.status = "fertig"
            turns[index].error = nil
            model.hasRecoverableResearch = false
            if let conversationID = event.conversationID {
                model.setActiveConversationID(conversationID)
            }
            if let jobID {
                Task { try? await model.api.sendVoid("/api/council/deep-research/\(jobID)/seen") }
            }
        default:
            break
        }
    }

    private func stopResearch(_ turnID: UUID) {
        Task {
            guard
                let index = turns.firstIndex(where: { $0.id == turnID }),
                let jobID = turns[index].research?.jobID
            else { return }
            do {
                let response: JSONValue = try await model.api.sendWithoutBody(
                    "/api/council/deep-research/\(jobID)/stop"
                )
                guard let current = turns.firstIndex(where: { $0.id == turnID }) else { return }
                turns[current].research?.status = "gestoppt"
                turns[current].research?.partialPossible = response.object?["partial_report_possible"]?.bool ?? false
                researchStreamTask?.cancel()
                researchStreamTask = nil
            } catch {
                if let current = turns.firstIndex(where: { $0.id == turnID }) {
                    turns[current].error = "Die Recherche konnte nicht abgebrochen werden und läuft weiter."
                }
            }
        }
    }

    private func requestPartialResearch(_ turnID: UUID) {
        Task {
            guard
                let index = turns.firstIndex(where: { $0.id == turnID }),
                let jobID = turns[index].research?.jobID
            else { return }
            do {
                let _: JSONValue = try await model.api.sendWithoutBody(
                    "/api/council/deep-research/\(jobID)/partial-report"
                )
                guard let current = turns.firstIndex(where: { $0.id == turnID }) else { return }
                turns[current].research?.status = "laeuft"
                turns[current].research?.phase = "schreiben"
                turns[current].error = nil
                reconnectResearch(turnID)
            } catch {
                if let current = turns.firstIndex(where: { $0.id == turnID }) {
                    turns[current].error = error.localizedDescription
                }
            }
        }
    }

    private func reconnectResearch(_ turnID: UUID) {
        guard let index = turns.firstIndex(where: { $0.id == turnID }) else { return }
        guard let jobID = turns[index].research?.jobID else {
            guard researchRemaining != 0 else { return }
            startResearch(turnID)
            return
        }
        turns[index].research?.status = "laeuft"
        turns[index].error = nil
        researchStreamTask?.cancel()
        researchStreamTask = Task {
            defer { researchStreamTask = nil }
            await streamResearch(turnID: turnID, jobID: jobID)
        }
    }

    private func restoreCurrentResearch() async {
        do {
            let current: ResearchCurrentResponse = try await model.api.get("/api/council/deep-research/current")
            researchRemaining = current.remaining
            guard let snapshot = current.job else { return }

            let turnID: UUID
            if let existing = turns.first(where: { $0.research?.jobID == snapshot.id }) {
                turnID = existing.id
            } else {
                let turn = QuestionTurn(
                    question: snapshot.question,
                    status: nil,
                    research: ResearchState(jobID: snapshot.id, status: snapshot.status)
                )
                turns.append(turn)
                turnID = turn.id
            }
            applyResearch(snapshot: snapshot, to: turnID)
            if snapshot.status == "laeuft" { reconnectResearch(turnID) }
            else if snapshot.report == nil { await loadResearchSnapshot(turnID: turnID, jobID: snapshot.id) }
        } catch {
            // The questions screen remains fully usable if restoring a server job fails.
        }
    }

    private func loadResearchSnapshot(turnID: UUID, jobID: String) async {
        do {
            let snapshot: ResearchSnapshot = try await model.api.get("/api/council/deep-research/\(jobID)")
            applyResearch(snapshot: snapshot, to: turnID)
        } catch {
            if let index = turns.firstIndex(where: { $0.id == turnID }) {
                turns[index].research?.status = "fehler"
                turns[index].error = error.localizedDescription
            }
        }
    }

    private func applyResearch(snapshot: ResearchSnapshot, to turnID: UUID) {
        guard let index = turns.firstIndex(where: { $0.id == turnID }) else { return }
        turns[index].research?.jobID = snapshot.id
        turns[index].research?.status = snapshot.status == "teilbericht" ? "fertig" : snapshot.status
        turns[index].answer = snapshot.report ?? turns[index].answer
        if let root = snapshot.sources?.object {
            turns[index].evidence = root
            turns[index].sources = root["sources"]?.array?.compactMap {
                try? $0.decoded(DecisionSummary.self)
            } ?? []
            turns[index].blocks = ReportBlock.visible(from: root["bausteine"])
        }
        model.hasRecoverableResearch = snapshot.status == "laeuft" || snapshot.report != nil
    }

    private func reconnectRunningResearchIfNeeded() {
        guard researchStreamTask == nil,
              let running = turns.last(where: { $0.research?.status == "laeuft" })
        else { return }
        reconnectResearch(running.id)
    }

    private func progressText(_ step: String?) -> String {
        switch step {
        case "expand": "Frage einordnen …"
        case "retrieve": "Protokolle querlesen …"
        case "rerank": "Die besten Belege auswählen …"
        default: "Im Rat nachsehen …"
        }
    }

#if DEBUG
    /// `1` ist die Sichtprobe aller Antwort-Bausteine; `geschaeftsordnung`
    /// eine Verfahrensfrage, die die Geschäftsordnung allein beantwortet, und
    /// `geschaeftsordnung-alt` die Frage nach dem Ganzen mit Verzeichnis und
    /// einer Fassung, deren Wahlperiode vorbei ist.
    private func debugQuestionFixture(named name: String) -> QuestionTurn? {
        switch name {
        case "1": debugQuestionFixture()
        case "bausteine": debugReportFixture()
        case "geschaeftsordnung": debugRulesOfProcedureFixture(overview: false)
        case "geschaeftsordnung-alt": debugRulesOfProcedureFixture(overview: true)
        default: nil
        }
    }

    /// A report from blocks for the visual check, read from a file:
    /// `RATSLOTSE_DEBUG_REPORT_FILE=<path>` with `{"frage": …, "frames": […]}` —
    /// the stream frames of a deep research (`blocks`, `sources`, `token`).
    /// The simulator reads the Mac's file system, so a recorded or replayed
    /// report can be shown without a backend. Without the file: nothing.
    private func debugReportFixture() -> QuestionTurn? {
        guard let path = ratsDebugValue("RATSLOTSE_DEBUG_REPORT_FILE"),
              let data = FileManager.default.contents(atPath: path),
              let root = try? JSONDecoder().decode(JSONValue.self, from: data).object else { return nil }
        var turn = QuestionTurn(question: root["frage"]?.string ?? "", research: ResearchState(status: "fertig"))
        for frame in root["frames"]?.array ?? [] {
            guard let fields = frame.object else { continue }
            switch fields["type"]?.string {
            case "sources":
                turn.evidence = fields
                turn.sources = fields["sources"]?.array?.compactMap { try? $0.decoded(DecisionSummary.self) } ?? []
            case "blocks": turn.blocks = ReportBlock.visible(from: fields["blocks"])
            case "token": turn.answer += fields["text"]?.string ?? ""
            default: break
            }
        }
        // `RATSLOTSE_DEBUG_REPORT_KINDS=procedure,figures`: only these blocks —
        // the phone shows a third of a screen between header and composer.
        if let kinds = ratsDebugValue("RATSLOTSE_DEBUG_REPORT_KINDS"), !kinds.isEmpty {
            let wanted = Set(kinds.split(separator: ",").map(String.init))
            turn.blocks = turn.blocks.filter { wanted.contains($0.kind.rawValue) }
        }
        // `RATSLOTSE_DEBUG_REPORT_EXPORT=<file.png>`: the whole report as one
        // picture, in its end state (`RATSLOTSE_DEBUG_REPORT_WIDTH`, default 370 pt).
        if let target = ratsDebugValue("RATSLOTSE_DEBUG_REPORT_EXPORT") {
            let width = Double(ratsDebugValue("RATSLOTSE_DEBUG_REPORT_WIDTH") ?? "") ?? 370
            let dark = ratsDebugValue("RATSLOTSE_DEBUG_REPORT_DARK") == "1"
            let renderer = ImageRenderer(content:
                ReportBlocksView(
                    blocks: turn.blocks,
                    context: ReportContext(answer: turn.answer, model: model, sources: turn.sources,
                                           evidence: turn.evidence, people: []),
                    still: true
                )
                .frame(width: width)
                .padding(16)
                .background(RatsColor.page)
                .environment(\.colorScheme, dark ? .dark : .light)
                .environment(\.horizontalSizeClass, width > 600 ? .regular : .compact)
            )
            // A long report is too tall for one image at 3x — then smaller.
            for scale in [3.0, 2.0, 1.0] {
                renderer.scale = scale
                if let png = renderer.uiImage?.pngData() {
                    try? png.write(to: URL(fileURLWithPath: target))
                    break
                }
            }
        }
        return turn
    }

    private func debugRulesOfProcedureFixture(overview: Bool) -> QuestionTurn {
        let evidence: [String: JSONValue] = [
            "qtype": .string("topic"),
            "sources": .array([]),
            "evidence_level": .string("solide"),
            "rules_of_procedure": RulesOfProcedureDebugFixture.card(overview: overview),
        ]
        if overview {
            return QuestionTurn(
                question: "Was steht in der Geschäftsordnung des Rates?",
                answer: """
                    Die Geschäftsordnung regelt, wie Rat, Verwaltungsausschuss und Ratsausschüsse arbeiten: Einberufung und Tagesordnung, Öffentlichkeit, Redeordnung, Abstimmungen und die Einwohnerfragestunde.

                    Eine Ratssitzung läuft in der Regel in fester Reihenfolge ab — von der Feststellung der Beschlussfähigkeit bis zu Anfragen und Anregungen; der Rat kann die Reihenfolge ändern (§ 9). Jedes Ratsmitglied darf je Wortmeldung bis zu fünf Minuten reden (§ 15).

                    Diese Fassung galt für die Wahlperiode 2021–2026; die Geschäftsordnung des neuen Rates liegt hier noch nicht vor.
                    """,
                evidence: evidence,
                suggestions: ["Wie läuft die Einwohnerfragestunde ab?"]
            )
        }
        return QuestionTurn(
            question: "Wie lange darf ein Ratsmitglied im Rat reden?",
            answer: """
                Im Rat darf jedes Ratsmitglied **bis zu fünf Minuten je Wortmeldung** reden, soweit der Rat keine Ausnahme zulässt (§ 15 der Geschäftsordnung).

                Zu einem Beratungsgegenstand spricht jedes Ratsmitglied grundsätzlich nur einmal. Ausgenommen sind Anträge zur Geschäftsordnung und Wortmeldungen des Oberbürgermeisters; die oder der Ratsvorsitzende kann im Einzelfall mehr zulassen, bei Widerspruch entscheidet der Rat (§ 15).

                In den Ratsausschüssen gilt die Regel vom einmaligen Rederecht nicht (§ 32).
                """,
            evidence: evidence,
            suggestions: ["Wer erteilt im Rat das Wort?", "Was ist ein Antrag zur Geschäftsordnung?"]
        )
    }

    private func debugQuestionFixture() -> QuestionTurn? {
        let raw = #"""
        {
          "source": {
            "id": 20947,
            "title": "Neue Busspuren für Oldenburg",
            "committee": "Rat der Stadt",
            "session_date": "2026-08-26",
            "item_number": "Ö 10",
            "outcome": "accepted",
            "summary": "Zwei Busspuren sollen den Nahverkehr schneller und verlässlicher machen.",
            "amount_eur": 8900000,
            "vote": "majority",
            "no_votes": 4,
            "abstentions": 2,
            "factions": ["SPD", "GRÜNE"],
            "lat": 53.143,
            "lon": 8.214
          },
          "other_source": {
            "id": 30001,
            "title": "Stadionneubau an der Maastrichter Straße",
            "committee": "Rat der Stadt",
            "session_date": "2026-07-01",
            "outcome": "accepted",
            "lat": 53.151,
            "lon": 8.229
          },
          "evidence": {
            "sources": [],
            "steckbriefe": [{
              "name": "Verkehrswende Oldenburg",
              "slug": "verkehrswende",
              "beschreibung": "Beschlüsse zu Bus, Radverkehr und klimafreundlicher Mobilität."
            }],
            "sessions": [{
              "ksinr": 8001,
              "committee": "Rat der Stadt",
              "session_date": "2026-08-26",
              "session_time": "18:00",
              "agenda": [{"item_number": "Ö 10", "title": "Neue Busspuren für Oldenburg"}]
            }],
            "attachments": [{
              "nr": 1,
              "label": "Übersichtskarte der Busspuren",
              "template_number": "26/0801",
              "excerpt": "Geplante Abschnitte am Innenstadtring.",
              "url": "https://example.org/karte.pdf"
            }],
            "press_releases": [{
              "title": "Stadt stellt Maßnahmen für einen schnelleren Busverkehr vor",
              "date": "2026-08-27",
              "url": "https://example.org/presse",
              "auszug": "Die Stadt Oldenburg beginnt im Frühjahr mit dem Bau zweier Busspuren am Innenstadtring. Während der Bauzeit bleibt je eine Fahrspur je Richtung befahrbar; die Buslinien 302 und 306 werden zeitweise umgeleitet."
            }],
            "parteien": [{
              "party": "Bündnis 90/Die Grünen",
              "haltung": "dafür",
              "position": "Die Fraktion trägt beide Busspuren mit und verweist auf stabilere Anschlüsse im Umweltverbund.",
              "einig": true,
              "beitraege": 4,
              "kernaussage": {"text": "Wer den Bus schneller macht, entlastet die Straße für alle anderen.", "speaker": "Mara Beispiel", "date": "2026-08-26"}
            }, {
              "party": "BSW",
              "haltung": "dagegen",
              "position": "Die Fraktion hält die Kosten je Kilometer für zu hoch und fordert einen Vergleich mit anderen Städten.",
              "einig": false,
              "beitraege": 2,
              "kernaussage": {"text": "Acht Millionen für zwei Kilometer Busspur muss man den Leuten erst einmal erklären.", "speaker": "Jonas Muster", "date": "2026-08-26"}
            }],
            "debates": [{
              "speaker": "Mara Beispiel",
              "party": "Bündnis 90/Die Grünen",
              "art": "Wortbeitrag",
              "date": "2026-08-26",
              "excerpt": "Die Busspuren sollen Anschlüsse stabilisieren und den Umweltverbund stärken."
            }, {
              "speaker": "Jonas Muster",
              "party": "BSW",
              "art": "Rede",
              "date": "2026-08-26",
              "excerpt": "Die Kosten je Kilometer Busspur seien im Vergleich zu anderen Städten zu hoch angesetzt."
            }, {
              "speaker": "Herr Beispielhaft",
              "art": "Rede",
              "date": "2026-08-26",
              "excerpt": "Die Verwaltung verweist auf die Förderkulisse des Landes; ohne sie trüge die Stadt den vollen Betrag."
            }],
            "planning_procedures": [{
              "template_title": "Umsetzung der Busspuren",
              "committee": "Verkehrsausschuss",
              "date": "2026-11-12"
            }],
            "chart": {
              "title": "Vorgesehene Investitionen",
              "unit": "Mio. €",
              "note": "Planwerte aus der Beschlussvorlage.",
              "series": [
                {"year": 2026, "value": 2.1},
                {"year": 2027, "value": 4.3},
                {"year": 2028, "value": 2.5}
              ]
            }
          }
        }
        """#
        guard
            let data = raw.data(using: .utf8),
            let root = try? JSONDecoder().decode(JSONValue.self, from: data),
            let object = root.object,
            let sourceValue = object["source"],
            let source = try? sourceValue.decoded(DecisionSummary.self),
            let otherSourceValue = object["other_source"],
            let otherSource = try? otherSourceValue.decoded(DecisionSummary.self),
            let evidence = object["evidence"]?.object
        else { return nil }
        return QuestionTurn(
            question: "Was bringen die neuen Busspuren?",
            answer: """
                Ulf Prange (SPD) erläuterte den Beschluss: Der Rat hat **zwei neue Busspuren** und bessere Ampelvorrangschaltungen beschlossen. Dafür sind 8,9 Millionen Euro vorgesehen [20947].Für diesen Abschnitt sind kürzere und verlässlichere Fahrzeiten das Ziel.

                ## Kosten und Finanzierung

                **Planungskosten**: Der Stadt Oldenburg entstehen Planungskosten für die Bauleitplanung in üblicher Höhe [20947].

                **Einnahmen**: Demgegenüber stehen zu erwartende Einnahmen aus Grundstücksverkäufen [30001].

                ### Offene Punkte

                - Die Höhe der Erschließungskosten steht noch nicht fest.
                - Die Sozialquote wird im Ausschuss erneut beraten [20947].
                """,
            sources: [source, otherSource],
            evidence: evidence,
            suggestions: ["Wann beginnt der Bau?", "Welche Linien profitieren?"],
            status: nil,
            error: nil
        )
    }
#endif
}

private struct EmptyQuestionsView: View {
    let usesCompactLayout: Bool
    let examples: [String]
    let select: (String) -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: usesCompactLayout ? 12 : 18) {
            if usesCompactLayout {
                HStack(spacing: 14) {
                    Lotti3DView(scene: .questions)
                        .frame(width: 124, height: 104)
                        .accessibilityHidden(true)

                    welcomeTitle
                        .frame(maxWidth: .infinity, alignment: .leading)
                }
            } else {
                Lotti3DView(scene: .questions)
                    .frame(maxWidth: .infinity)
                    .frame(height: 164)
                    .accessibilityHidden(true)
                welcomeTitle
            }

            Text("Ratslotse sucht in Beschlüssen, Vorlagen und Debatten. Die Quellen stehen direkt an der Antwort.")
                .foregroundStyle(RatsColor.secondary)
                .lineSpacing(3)
            ForEach(Array(examples.enumerated()), id: \.element) { index, example in
                Button { select(example) } label: {
                    HStack {
                        Text(example).multilineTextAlignment(.leading)
                        Spacer()
                        RatsIcon(.arrowRight, size: 16)
                    }
                    .font(RatsFont.body(14, weight: .medium))
                    .padding(.horizontal, 13)
                    .padding(.vertical, usesCompactLayout ? 10 : 13)
                    .background(RatsColor.card)
                    .overlay(RoundedRectangle(cornerRadius: 11).stroke(RatsColor.primary.opacity(0.24)))
                    .clipShape(RoundedRectangle(cornerRadius: 11))
                }
                .buttonStyle(RatsPlainButtonStyle())
                .ratsStaggered(index + 1)
            }
        }
        .padding(.top, usesCompactLayout ? 4 : 30)
    }

    private var welcomeTitle: some View {
        Text("Frag, wie du sprechen würdest.")
            .font(RatsFont.title(usesCompactLayout ? 24 : 26))
            .fixedSize(horizontal: false, vertical: true)
    }
}

/// Die Einwilligung, einmal gebaut und an zwei Stellen benutzt: im
/// Ratsgespräch und in Lottis Blatt. Im Web ist das seit PR 7 dieselbe
/// Komponente (`components/gespraeche-einwilligung.tsx`) — zwei Fassungen
/// desselben Rechtstexts liefen unweigerlich auseinander.
struct ConversationMemoryConsentCard: View {
    let isSaving: Bool
    let error: String?
    let choose: (Bool) -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            Lotti3DView(scene: .wave, animated: false)
                .frame(width: 62, height: 62)
                .accessibilityHidden(true)

            VStack(alignment: .leading, spacing: 10) {
                MonoKicker("Einmal kurz")
                Text("Soll Lotti sich deine Gespräche merken?")
                    .font(RatsFont.title(19))
                    .foregroundStyle(RatsColor.text)
                Text("Wenn du möchtest, speichert Ratslotse deine Verläufe im Konto. Dann findest du sie auf all deinen Geräten unter „Gespräche“. Ohne Speicherung bleibt ein Gespräch nur geöffnet, bis du es schließt.")
                    .font(RatsFont.notice())
                    .foregroundStyle(RatsColor.secondary)
                    .lineSpacing(2)

                ViewThatFits(in: .horizontal) {
                    HStack(spacing: 8) { choiceButtons }
                    VStack(spacing: 8) { choiceButtons }
                }

                Divider().overlay(RatsColor.separator)

                Label {
                    Text("KI-Hinweis: Frage und passende Ratsauszüge werden über OpenRouter extern verarbeitet; eine Drittlandverarbeitung ist möglich. Antworten können Fehler enthalten – prüfe wichtige Angaben an den Quellen und gib keine personenbezogenen oder sensiblen Daten ein.")
                } icon: {
                    RatsIcon(.sparkles, size: 10)
                        .foregroundStyle(RatsColor.signal)
                }
                .font(RatsFont.notice())
                .foregroundStyle(RatsColor.muted)
                .lineSpacing(2)

                Link("Datenschutz zur KI-Verarbeitung", destination: URL(string: "https://ratslotse.de/datenschutz")!)
                    .font(RatsFont.notice(weight: .semibold))
                    .foregroundStyle(RatsColor.primary)

                Text("Mit einer Auswahl erlaubst du die beschriebene Übermittlung an OpenRouter. Ohne diese Verarbeitung kann „Frag den Rat“ keine Antwort erzeugen. Ob Lotti den Verlauf zusätzlich in deinem Konto speichert, entscheidest du mit den beiden Optionen getrennt davon.")
                    .font(RatsFont.notice())
                    .foregroundStyle(RatsColor.muted)
                    .lineSpacing(2)

                if let error {
                    RatsLabel(error, .triangleAlert)
                        .font(RatsFont.notice(weight: .medium))
                        .foregroundStyle(RatsColor.danger)
                }
            }
            .frame(maxWidth: .infinity, alignment: .leading)
        }
        .padding(16)
        .background(RatsColor.card)
        .overlay {
            RoundedRectangle(cornerRadius: 16, style: .continuous)
                .stroke(RatsColor.primary.opacity(0.24), lineWidth: 1)
        }
        .clipShape(RoundedRectangle(cornerRadius: 16, style: .continuous))
        .shadow(color: RatsColor.primary.opacity(0.07), radius: 14, y: 6)
        .animation(.snappy(duration: 0.22), value: isSaving)
    }

    @ViewBuilder
    private var choiceButtons: some View {
        Button { choose(true) } label: {
            RatsLabel(isSaving ? "Wird gespeichert …" : "KI nutzen & merken", .check)
                .frame(maxWidth: .infinity)
        }
        .buttonStyle(PrimaryButtonStyle())
        .disabled(isSaving)

        Button { choose(false) } label: {
            RatsLabel("KI nutzen, nicht merken", .x)
                .frame(maxWidth: .infinity)
        }
        .buttonStyle(SecondaryButtonStyle())
        .disabled(isSaving)
    }
}

/// Schwebt über dem Eingabefeld, sobald das Gesprächsende unter der Kante
/// liegt. Absichtlich mittig und nicht am Rand: Im Web schwebten zwei
/// Pfeile genau über dem Senden-Knopf, und Tim hat sie dort 08/2026
/// rausgeworfen. Hier trifft der Daumen die Pille, nie den Pfeil daneben.
private struct JumpToEndButton: View {
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            HStack(spacing: 6) {
                RatsIcon(.chevronDown, size: 13)
                Text("Zum Ende")
            }
            .font(RatsFont.body(12, weight: .semibold))
            .foregroundStyle(RatsColor.bodyText)
            .padding(.horizontal, 13)
            .frame(height: 36)
            .questionHeaderActionSurface()
            .shadow(color: .black.opacity(0.10), radius: 10, y: 4)
        }
        .buttonStyle(QuestionHeaderActionButtonStyle())
        .accessibilityLabel("Zum Ende des Gesprächs springen")
    }
}

/// Hält die App am Leben, während eine Antwort noch läuft und die Leserin
/// kurz woanders ist. iOS gewährt dafür rund 30 Sekunden; läuft die Frist
/// ab, endet die Aufgabe sauber — der Stream-Fehler danach erklärt sich dann
/// über `interruptedInBackground`.
@MainActor
private final class BackgroundGrace {
    private var identifier: UIBackgroundTaskIdentifier = .invalid

    init(name: String) {
        identifier = UIApplication.shared.beginBackgroundTask(withName: name) { [weak self] in
            MainActor.assumeIsolated { self?.end() }
        }
    }

    func end() {
        guard identifier != .invalid else { return }
        UIApplication.shared.endBackgroundTask(identifier)
        identifier = .invalid
    }
}

private struct RatsQuestionComposer: View {
    @Binding var text: String
    @Binding var researchMode: Bool
    var focus: FocusState<Bool>.Binding
    let researchRemaining: Int?
    let isSending: Bool
    let isEnabled: Bool
    let action: () -> Void

    private var trimmedText: String {
        text.trimmingCharacters(in: .whitespacesAndNewlines)
    }

    private var researchUnavailable: Bool {
        researchRemaining == 0 && !researchMode
    }

    var body: some View {
        VStack(spacing: 0) {
            HStack(spacing: 9) {
                TextField(
                    researchMode ? "Was soll gründlich untersucht werden?" : "Was möchtest du über den Rat wissen?",
                    text: $text,
                    axis: .vertical
                )
                .font(RatsFont.body())
                .lineLimit(1...4)
                .focused(focus)
                .submitLabel(.send)
                .onSubmit(action)
                .disabled(!isEnabled)

                Button(action: action) {
                    RatsIcon(isSending ? .square : .arrowUp, size: 15)
                        .foregroundStyle(RatsColor.primaryText)
                        .frame(width: 40, height: 40)
                        .background(
                            RatsColor.primary.opacity((trimmedText.count < 4 && !isSending) || !isEnabled ? 0.35 : 1)
                        )
                        .clipShape(RoundedRectangle(cornerRadius: 12, style: .continuous))
                        .shadow(color: RatsColor.primary.opacity(isSending ? 0 : 0.2), radius: 8, y: 3)
                }
                .buttonStyle(RatsPlainButtonStyle())
                .disabled((trimmedText.count < 4 && !isSending) || !isEnabled)
                .accessibilityLabel(isSending ? "Vorgang abbrechen" : "Frage senden")
            }
            .padding(.horizontal, 12)
            .padding(.top, 9)
            .padding(.bottom, 5)

            HStack(spacing: 8) {
                Toggle(isOn: $researchMode) {
                    HStack(spacing: 7) {
                        RatsGlyphView(
                            glyph: .research,
                            color: researchMode ? RatsColor.primary : RatsColor.secondary
                        )
                        .frame(width: 16, height: 16)
                        Text(researchUnavailable ? "Heute ausgeschöpft" : "Gründlich recherchieren")
                            .font(RatsFont.body(12, weight: .semibold))
                    }
                }
                .toggleStyle(ResearchPillToggleStyle())
                .disabled(researchUnavailable || isSending || !isEnabled)

                if researchMode {
                    Text(researchRemaining.map { "~30 Sek. · noch \($0) heute" } ?? "dauert etwa 30 Sek.")
                        .font(RatsFont.body(10))
                        .foregroundStyle(RatsColor.muted)
                        .lineLimit(1)
                        .transition(.opacity.combined(with: .move(edge: .leading)))
                }
                Spacer(minLength: 0)
            }
            .padding(.horizontal, 9)
            .padding(.bottom, 8)
        }
        .floatingComposerSurface(isActive: researchMode)
        .animation(.snappy(duration: 0.24), value: researchMode)
    }
}

private extension View {
    @ViewBuilder
    func questionHeaderActionSurface() -> some View {
        if #available(iOS 26.0, *) {
            self
                .glassEffect(
                    .regular.tint(RatsColor.card.opacity(0.14)),
                    in: .capsule
                )
                .overlay {
                    Capsule()
                        .stroke(.white.opacity(0.32), lineWidth: 0.8)
                }
        } else {
            self
                .background {
                    ZStack {
                        Capsule().fill(.ultraThinMaterial)
                        Capsule().fill(RatsColor.card.opacity(0.72))
                    }
                }
                .overlay {
                    Capsule()
                        .stroke(RatsColor.border.opacity(0.86), lineWidth: 0.9)
                }
                .clipShape(Capsule())
        }
    }

    @ViewBuilder
    func floatingComposerSurface(isActive: Bool) -> some View {
        if #available(iOS 26.0, *) {
            self
                .glassEffect(
                    .regular.tint(RatsColor.card.opacity(0.18)),
                    in: .rect(cornerRadius: 18)
                )
                .overlay {
                    RoundedRectangle(cornerRadius: 18, style: .continuous)
                        .stroke(
                            isActive ? RatsColor.primary.opacity(0.42) : .white.opacity(0.34),
                            lineWidth: 0.8
                        )
                }
                .shadow(color: RatsColor.primary.opacity(0.14), radius: 20, y: 9)
        } else {
            self
                .background {
                    ZStack {
                        RoundedRectangle(cornerRadius: 18, style: .continuous)
                            .fill(.ultraThinMaterial)
                        RoundedRectangle(cornerRadius: 18, style: .continuous)
                            .fill(RatsColor.card.opacity(0.70))
                    }
                }
                .overlay {
                    RoundedRectangle(cornerRadius: 18, style: .continuous)
                        .stroke(
                            isActive ? RatsColor.primary.opacity(0.42) : .white.opacity(0.50),
                            lineWidth: 0.9
                        )
                }
                .clipShape(RoundedRectangle(cornerRadius: 18, style: .continuous))
                .shadow(color: RatsColor.primary.opacity(0.12), radius: 18, y: 8)
        }
    }
}

private struct QuestionHeaderActionButtonStyle: ButtonStyle {
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .scaleEffect(configuration.isPressed ? 0.96 : 1)
            .opacity(configuration.isPressed ? 0.72 : 1)
            .animation(.easeOut(duration: 0.12), value: configuration.isPressed)
    }
}

private struct ResearchPillToggleStyle: ToggleStyle {
    func makeBody(configuration: Configuration) -> some View {
        Button {
            withAnimation(.snappy(duration: 0.24)) { configuration.isOn.toggle() }
        } label: {
            HStack(spacing: 7) {
                configuration.label
                RatsIcon(configuration.isOn ? .x : .plus, size: 9)
            }
            .foregroundStyle(configuration.isOn ? RatsColor.primary : RatsColor.secondary)
            .padding(.horizontal, 11)
            .frame(minHeight: 34)
            .background(configuration.isOn ? RatsColor.primary.opacity(0.10) : RatsColor.stage)
            .overlay(
                Capsule().stroke(
                    configuration.isOn ? RatsColor.primary.opacity(0.5) : RatsColor.border,
                    lineWidth: 1
                )
            )
            .clipShape(Capsule())
            .contentShape(Capsule())
        }
        .buttonStyle(RatsPlainButtonStyle())
        .accessibilityValue(configuration.isOn ? "Ein" : "Aus")
    }
}

private struct ResearchProgressCard: View {
    let state: ResearchState
    let stop: () -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 13) {
            HStack(spacing: 12) {
                Lotti3DView(scene: .reading)
                    .frame(width: 54, height: 54)
                    .accessibilityHidden(true)
                VStack(alignment: .leading, spacing: 3) {
                    Text(phaseLabel)
                        .font(RatsFont.body(14, weight: .semibold))
                    Text("Du kannst die App zwischendurch schließen.")
                        .font(RatsFont.body(11))
                        .foregroundStyle(RatsColor.secondary)
                }
                Spacer(minLength: 0)
            }

            ProgressView(value: progress)
                .tint(RatsColor.primary)

            if !state.facets.isEmpty {
                VStack(alignment: .leading, spacing: 8) {
                    ForEach(state.facets) { facet in
                        HStack(spacing: 8) {
                            RatsIcon(facet.hits == nil ? .circleDashed : .circleCheckBig, size: 12)
                                .foregroundStyle(facet.hits == nil ? RatsColor.muted : RatsColor.success)
                            Text(facet.name)
                                .font(RatsFont.body(12, weight: .medium))
                            Spacer(minLength: 0)
                            if let hits = facet.hits {
                                Text("\(hits) Treffer")
                                    .font(RatsFont.mono(9))
                                    .foregroundStyle(RatsColor.muted)
                            }
                        }
                    }
                }
            }

            Button("Recherche abbrechen", role: .destructive, action: stop)
                .font(RatsFont.body(12, weight: .semibold))
        }
        .ratsCard()
    }

    private var phaseLabel: String {
        switch state.phase {
        case "zerlegen": "Frage in Facetten zerlegen …"
        case "suchen": "Passende Beschlüsse durchsuchen …"
        case "lesen": "Ratsunterlagen lesen …"
        default: "Bericht schreiben …"
        }
    }

    private var progress: Double {
        switch state.phase {
        case "zerlegen": 0.08
        case "suchen":
            state.facets.isEmpty
                ? 0.2
                : 0.1 + Double(state.facets.filter { $0.hits != nil }.count) / Double(state.facets.count) * 0.45
        case "lesen": 0.62
        default: 0.82
        }
    }
}

private struct ResearchStoppedCard: View {
    let state: ResearchState
    let requestPartial: () -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 9) {
            Text("Recherche abgebrochen")
                .font(RatsFont.body(14, weight: .semibold))
            Text(
                state.partialPossible
                    ? "Aus den bereits gelesenen Facetten kann Ratslotse noch einen Teilbericht schreiben."
                    : "Für einen belastbaren Teilbericht war noch nicht genug Material vorhanden."
            )
            .font(RatsFont.body(12))
            .foregroundStyle(RatsColor.secondary)
            if state.partialPossible {
                Button("Teilbericht schreiben", action: requestPartial)
                    .buttonStyle(PrimaryButtonStyle())
            }
        }
        .ratsCard()
    }
}

private struct QuestionTurnView: View {
    let turn: QuestionTurn
    let model: AppModel
    let people: [QuestionPerson]
    let ask: (String) -> Void
    let editQuestion: (String) -> Void
    let stopResearch: (UUID) -> Void
    let requestPartialResearch: (UUID) -> Void
    let reconnectResearch: (UUID) -> Void
    let showsEvidenceInline: Bool
    /// The answer text is still growing (`StreamingAnswer`). Until it stands,
    /// what belongs under it waits — as on the web, otherwise the rest of the
    /// text would push the blocks that just appeared further down.
    @State private var writing = false

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            VStack(alignment: .trailing, spacing: 5) {
                Text(turn.question)
                    .font(RatsFont.body(15, weight: .medium))
                    .padding(.horizontal, 14)
                    .padding(.vertical, 10)
                    .background(RatsColor.primary.opacity(0.08))
                    .overlay(RoundedRectangle(cornerRadius: 14).stroke(RatsColor.primary.opacity(0.18)))
                    .clipShape(RoundedRectangle(cornerRadius: 14))
                    // Lange drücken: dieselbe Frage noch einmal, abgewandelt
                    // oder kopiert — wer Antworten vergleicht, tippt sie
                    // sonst dreimal ab.
                    .contextMenu {
                        Button { ask(turn.question) } label: { RatsLabel("Noch einmal fragen", .rotateCcw) }
                        Button { editQuestion(turn.question) } label: { RatsLabel("Frage bearbeiten", .pencil) }
                        Button { UIPasteboard.general.string = turn.question } label: { RatsLabel("Frage kopieren", .copy) }
                    }
                if turn.research != nil {
                    HStack(spacing: 5) {
                        RatsGlyphView(glyph: .research, color: RatsColor.primary)
                            .frame(width: 13, height: 13)
                        Text("Gründliche Recherche")
                    }
                    .font(RatsFont.body(10, weight: .medium))
                    .foregroundStyle(RatsColor.secondary)
                }
            }
            .frame(maxWidth: .infinity, alignment: .trailing)

            if let research = turn.research, research.status == "laeuft" {
                ResearchProgressCard(state: research) { stopResearch(turn.id) }
            }
            if let research = turn.research, research.status == "gestoppt" {
                ResearchStoppedCard(state: research) {
                    requestPartialResearch(turn.id)
                }
            }

            if let status = turn.status {
                if turn.isStreaming, turn.answer.isEmpty, !turn.trail.isEmpty {
                    // Der Suchweg statt der einen Zeile: was gesucht wird und
                    // was dabei herauskam.
                    HStack(alignment: .top, spacing: 9) {
                        LottiSpriteView(animation: .thinking)
                            .frame(width: 38, height: 38)
                        SearchTrailList(entries: turn.trail, isRunning: true)
                            .padding(.top, 3)
                    }
                } else {
                    HStack(spacing: 9) {
                        LottiSpriteView(animation: .thinking)
                            .frame(width: 38, height: 38)
                        Text(status).font(RatsFont.body(13)).foregroundStyle(RatsColor.secondary)
                    }
                }
            }
            // Wie die Antwort zustande kam — zugeklappt, sobald sie schreibt.
            if !turn.answer.isEmpty, turn.research == nil, !turn.trail.isEmpty {
                SearchTrailDisclosure(entries: turn.trail, isRunning: turn.isStreaming)
            }
            if !turn.blocks.isEmpty {
                // Recherche Plus: the report as blocks. Its citation numbers
                // come from `turn.answer`, the Markdown version of the same report.
                ReportBlocksView(
                    blocks: turn.blocks,
                    context: ReportContext(
                        answer: turn.answer, model: model, sources: turn.sources,
                        evidence: turn.evidence, people: people
                    )
                )
            } else if !turn.answer.isEmpty {
                StreamingAnswer(
                    text: turn.answer,
                    live: turn.isLive,
                    running: turn.isStreaming || turn.research?.status == "laeuft",
                    immediate: turn.stopped || turn.error != nil || turn.research?.status == "gestoppt",
                    onWriting: { writing = $0 }
                ) { visible, cursor in
                    CitedAnswerText(
                        text: visible,
                        model: model,
                        sources: turn.sources,
                        evidence: turn.evidence,
                        people: people,
                        cursor: cursor
                    )
                }
                    .font(RatsFont.reading())
                    .foregroundStyle(RatsColor.bodyText)
                    .lineSpacing(6)
            }
            if !turn.answer.isEmpty, !holding {
                QuestionTypeInsight(turn: turn, model: model)
                    .ratsStaggered(0, enabled: turn.isLive)
            }
            if let error = turn.error {
                ErrorCard(message: error) {
                    if turn.research != nil { reconnectResearch(turn.id) }
                    else { ask(turn.question) }
                }
            }
            // Für eine Verfahrensfrage IST die Geschäftsordnung der Beleg —
            // deshalb vor den Beschlüssen, die nur Beispiele sind.
            if showsEvidenceInline, let rules = turn.rulesOfProcedure {
                RulesOfProcedureCardView(card: rules)
            }
            if showsEvidenceInline, !turn.sources.isEmpty {
                QuestionSourcesCard(turn: turn, model: model, collapsible: true)
            }
            if evidenceVisibility.showsPartyOpinions {
                PartyOpinionsView(turn: turn, model: model)
            }
            if !holding {
                CouncilEvidenceBlocks(
                    fields: turn.evidence,
                    model: model,
                    placement: showsEvidenceInline ? .all : .answer
                )
                .ratsStaggered(1, enabled: turn.isLive)
                if !mapPins.isEmpty {
                    QuestionEvidenceMap(pins: mapPins, collapsible: showsEvidenceInline)
                        .ratsStaggered(2, enabled: turn.isLive)
                }
                if !turn.suggestions.isEmpty {
                    ScrollView(.horizontal, showsIndicators: false) {
                        HStack(spacing: 8) {
                            ForEach(turn.suggestions, id: \.self) { suggestion in
                                Button { ask(suggestion) } label: { Pill(suggestion, symbol: .cornerDownRight) }
                                    .buttonStyle(RatsPlainButtonStyle())
                            }
                        }
                    }
                    .ratsStaggered(3, enabled: turn.isLive)
                }
                if !turn.answer.isEmpty {
                    QuestionAnswerActions(turn: turn, model: model)
                        .ratsStaggered(4, enabled: turn.isLive)
                }
            }
        }
    }

    /// Busy as on the web (`beschaeftigt`): the stream runs, or its text is
    /// still being revealed.
    private var holding: Bool {
        writing || turn.isStreaming || turn.research?.status == "laeuft"
    }

    private var mapPins: [QuestionMapPin] {
        questionMapPins(for: citationIndex.citedSources)
    }

    private var citationIndex: QuestionCitationIndex {
        QuestionCitationIndex(text: turn.answer, sources: turn.sources)
    }

    private var evidenceVisibility: QuestionEvidenceAvailability {
        QuestionEvidenceAvailability(fields: turn.evidence)
    }
}

struct QuestionCitationIndex {
    let numberByID: [Int: Int]
    let citedSources: [DecisionSummary]
    let uncitedSources: [DecisionSummary]

    init(text: String, sources: [DecisionSummary]) {
        var seenSources = Set<Int>()
        let uniqueSources = sources.filter { seenSources.insert($0.id).inserted }
        let validIDs = Set(uniqueSources.map(\.id))
        var orderedIDs: [Int] = []
        var seenIDs = Set<Int>()
        for id in questionCitationIDs(in: text) where validIDs.contains(id) && seenIDs.insert(id).inserted {
            orderedIDs.append(id)
        }
        let numbers = Dictionary(uniqueKeysWithValues: orderedIDs.enumerated().map { ($0.element, $0.offset + 1) })
        numberByID = numbers
        let sourcesByID = Dictionary(uniqueKeysWithValues: uniqueSources.map { ($0.id, $0) })
        citedSources = orderedIDs.compactMap { sourcesByID[$0] }
        uncitedSources = uniqueSources.filter { numbers[$0.id] == nil }
    }
}

struct QuestionEvidenceAvailability {
    let showsPartyOpinions: Bool
    let showsDebates: Bool
    let showsPress: Bool
    let showsAttachments: Bool
    let showsPlanning: Bool
    let showsBriefs: Bool
    let showsChart: Bool
    let showsSessions: Bool

    init(fields: [String: JSONValue] = [:]) {
        let type = fields["qtype"]?.string?.lowercased() ?? ""
        let debates = fields["debates"]?.array ?? []
        let parties = fields["parties"]?.array ?? []

        // Dieselbe Zuständigkeit wie im Web: Der validierte Rechercheplan im
        // Backend schaltet diese Kanäle einzeln frei. Die Oberfläche zeigt nur
        // die tatsächlich gelieferten Ergebnisse und erfindet keine zweite,
        // abweichende Stichwort-Heuristik.
        showsDebates = !debates.isEmpty
        showsPartyOpinions = type != "person" && (parties.count >= 2 || showsDebates)
        showsPress = !(fields["press_releases"]?.array ?? []).isEmpty
        showsAttachments = !(fields["attachments"]?.array ?? []).isEmpty
        showsPlanning = !(fields["planning_procedures"]?.array ?? []).isEmpty
        showsBriefs = !(fields["steckbriefe"]?.array ?? []).isEmpty
        showsChart = fields["chart"] != nil
        showsSessions = !(fields["sessions"]?.array ?? []).isEmpty
    }
}

func questionCitationIDs(in text: String) -> [Int] {
    guard let regex = try? NSRegularExpression(pattern: #"\[\d[^\]\n]{0,160}\]"#) else { return [] }
    let ns = text as NSString
    return regex.matches(in: text, range: NSRange(location: 0, length: ns.length)).flatMap { match -> [Int] in
        let marker = ns.substring(with: match.range)
        let inner = String(marker.dropFirst().dropLast())
        if inner.range(of: #"^[\d,\s]+$"#, options: .regularExpression) != nil {
            guard let digits = try? NSRegularExpression(pattern: #"\d+"#) else { return [] }
            let innerNS = inner as NSString
            return digits.matches(in: inner, range: NSRange(location: 0, length: innerNS.length)).compactMap {
                Int(innerNS.substring(with: $0.range))
            }
        }
        guard let first = try? NSRegularExpression(pattern: #"^\s*(\d+)"#),
              let match = first.firstMatch(in: inner, range: NSRange(location: 0, length: (inner as NSString).length))
        else { return [] }
        return [Int((inner as NSString).substring(with: match.range(at: 1)))].compactMap { $0 }
    }
}

/// The letters of the cited attachments, in the order of their first mention.
/// The report from blocks numbers over the WHOLE report: each block is its
/// own text, and counted per block every attachment would be „a“ again.
func questionAttachmentLetters(in text: String, attachmentNumbers: Set<Int>) -> [Int: String] {
    guard let regex = try? NSRegularExpression(pattern: #"\[A(\d{1,2})\]"#) else { return [:] }
    let ns = text as NSString
    var letters: [Int: String] = [:]
    for match in regex.matches(in: text, range: NSRange(location: 0, length: ns.length)) {
        guard let number = Int(ns.substring(with: match.range(at: 1))),
              attachmentNumbers.contains(number), letters[number] == nil else { continue }
        let scalar = UnicodeScalar(97 + letters.count) ?? UnicodeScalar(97)!
        letters[number] = String(Character(scalar))
    }
    return letters
}

/// `numbering` and `attachmentLetters` fix the citation numbers from outside —
/// for a text that is one part of a larger one (a block of the report).
func questionCitationMarkdown(
    text: String,
    sources: [DecisionSummary],
    attachmentNumbers: Set<Int> = [],
    numbering: [Int: Int]? = nil,
    attachmentLetters presetLetters: [Int: String]? = nil
) -> String {
    let normalized = text.replacingOccurrences(
        of: #"(\[(?:A\d{1,2}|\d[^\]\n]{0,160})\])([.!?])(?=\p{Lu})"#,
        with: "$1$2 ",
        options: .regularExpression
    )
    guard let regex = try? NSRegularExpression(
        pattern: #"\[(?:A\d{1,2}|\d[^\]\n]{0,160})\]"#
    ) else { return normalized }
    let ns = normalized as NSString
    let numberByID = numbering ?? QuestionCitationIndex(text: normalized, sources: sources).numberByID
    var attachmentLetters: [Int: String] = presetLetters ?? [:]
    var result = ""
    var cursor = 0
    for match in regex.matches(in: normalized, range: NSRange(location: 0, length: ns.length)) {
        guard match.range.location >= cursor else { continue }
        result += ns.substring(with: NSRange(location: cursor, length: match.range.location - cursor))
        let marker = ns.substring(with: match.range)
        if marker.hasPrefix("[A"), let number = Int(marker.dropFirst(2).dropLast()),
           attachmentNumbers.contains(number) {
            let scalar = UnicodeScalar(97 + attachmentLetters.count) ?? UnicodeScalar(97)!
            let letter = attachmentLetters[number] ?? String(Character(scalar))
            attachmentLetters[number] = letter
            result += "[\(letter)](ratslotse://attachment/\(number))"
        } else {
            let links = questionCitationIDs(in: marker).compactMap { id -> String? in
                guard let number = numberByID[id] else { return nil }
                return "[\(questionCitationLabel(number))](ratslotse://decision/\(id))"
            }
            result += links.joined(separator: " ")
        }
        cursor = NSMaxRange(match.range)
    }
    if cursor < ns.length {
        result += ns.substring(from: cursor)
    }
    return result
}

func questionCitationLabel(_ number: Int) -> String {
    let circled = [
        "①", "②", "③", "④", "⑤", "⑥", "⑦", "⑧", "⑨", "⑩",
        "⑪", "⑫", "⑬", "⑭", "⑮", "⑯", "⑰", "⑱", "⑲", "⑳",
    ]
    guard circled.indices.contains(number - 1) else { return "[\(number)]" }
    return circled[number - 1]
}

private struct QuestionTypeInsight: View {
    let turn: QuestionTurn
    let model: AppModel

    private var type: String { turn.evidence["qtype"]?.string?.lowercased() ?? "" }
    private var cited: [DecisionSummary] {
        QuestionCitationIndex(text: turn.answer, sources: turn.sources).citedSources
    }

    @ViewBuilder var body: some View {
        switch type {
        case "history": timeline
        case "money": money
        case "party": party
        default: EmptyView()
        }
    }

    @ViewBuilder private var timeline: some View {
        let rows = cited.filter { $0.sessionDate != nil }.sorted { ($0.sessionDate ?? "") < ($1.sessionDate ?? "") }
        if rows.count >= 2, Set(rows.compactMap(\.sessionDate)).count >= 2 {
            VStack(alignment: .leading, spacing: 0) {
                MonoKicker("Wie es sich entwickelt hat").padding(.bottom, 12)
                ForEach(Array(rows.enumerated()), id: \.element.id) { offset, source in
                    Button { model.navigation.append(.decision(id: source.id)) } label: {
                        HStack(alignment: .top, spacing: 12) {
                            VStack(spacing: 0) {
                                Circle().fill(offset == rows.count - 1 ? RatsColor.primary : RatsColor.card)
                                    .overlay(Circle().stroke(RatsColor.primary, lineWidth: 2)).frame(width: 12, height: 12)
                                if offset < rows.count - 1 { Rectangle().fill(RatsColor.primary.opacity(0.24)).frame(width: 2, height: 54) }
                            }
                            VStack(alignment: .leading, spacing: 4) {
                                if offset == rows.count - 1 { MonoKicker("Aktueller Stand") }
                                Text([RatsDate.short(source.sessionDate), source.committee].compactMap { $0 }.joined(separator: " · "))
                                    .font(RatsFont.mono(9)).foregroundStyle(RatsColor.secondary)
                                Text(source.title).font(RatsFont.body(12.5, weight: .semibold)).foregroundStyle(RatsColor.text).lineLimit(3)
                            }
                            Spacer(minLength: 4)
                            RatsIcon(.chevronRight, size: 12).foregroundStyle(RatsColor.muted)
                        }.contentShape(Rectangle())
                    }.buttonStyle(RatsPlainButtonStyle())
                }
            }.ratsCard()
        }
    }

    @ViewBuilder private var money: some View {
        let rows = cited.filter { ($0.amountEUR ?? 0) > 0 }
        if let largest = rows.max(by: { ($0.amountEUR ?? 0) < ($1.amountEUR ?? 0) }) {
            let maxValue = max(largest.amountEUR ?? 1, 1)
            VStack(alignment: .leading, spacing: 12) {
                MonoKicker("Aus den zitierten Beschlüssen")
                Button { model.navigation.append(.decision(id: largest.id)) } label: {
                    VStack(alignment: .leading, spacing: 3) {
                        Text(euro(largest.amountEUR ?? 0)).font(RatsFont.title(27)).foregroundStyle(RatsColor.text)
                        Text(largest.title).font(RatsFont.body(11.5)).foregroundStyle(RatsColor.secondary).lineLimit(2)
                    }
                }.buttonStyle(RatsPlainButtonStyle())
                if rows.count > 1 {
                    ForEach(rows.sorted { ($0.sessionDate ?? "") < ($1.sessionDate ?? "") }.suffix(5)) { source in
                        Button { model.navigation.append(.decision(id: source.id)) } label: {
                            HStack(spacing: 9) {
                                Text(RatsDate.short(source.sessionDate) ?? "–").font(RatsFont.mono(9)).foregroundStyle(RatsColor.secondary).frame(width: 58, alignment: .leading)
                                GeometryReader { proxy in
                                    Capsule().fill(RatsColor.primary.opacity(0.10)).overlay(alignment: .leading) {
                                        Capsule().fill(RatsColor.primary).frame(width: max(8, proxy.size.width * CGFloat((source.amountEUR ?? 0) / maxValue)))
                                    }
                                }.frame(height: 7)
                                Text(euro(source.amountEUR ?? 0)).font(RatsFont.body(10.5, weight: .semibold)).frame(minWidth: 74, alignment: .trailing)
                            }
                        }.buttonStyle(RatsPlainButtonStyle())
                    }
                }
            }.ratsCard()
        }
    }

    @ViewBuilder private var party: some View {
        let counts = Dictionary(grouping: turn.sources.flatMap(\.factions), by: { $0 }).mapValues(\.count)
        if let dominant = counts.max(by: { $0.value < $1.value }) {
            HStack(spacing: 10) {
                Circle().fill(RatsColor.signal).frame(width: 9, height: 9)
                Text("Anträge der \(dominant.key)-Fraktion zu diesem Thema: **\(dominant.value)**").font(RatsFont.body(12.5))
                Spacer(minLength: 0)
            }.ratsCard()
        }
    }

    private func euro(_ value: Double) -> String {
        if value >= 1_000_000 { return String(format: "%.1f Mio. €", value / 1_000_000).replacingOccurrences(of: ".", with: ",") }
        if value >= 1_000 { return "\(Int(value / 1_000).formatted(.number.locale(Locale(identifier: "de_DE")))) Tsd. €" }
        return "\(Int(value).formatted(.number.locale(Locale(identifier: "de_DE")))) €"
    }
}

private struct QuestionSourcesCard: View {
    let turn: QuestionTurn
    let model: AppModel
    /// Im Gespräch auf dem iPhone zeigt die Karte zuerst nur ihre Kopfzeile
    /// mit den Zahlen; die Liste kommt auf Tipp (Tims Wunsch 09.09.2026:
    /// Quellen und Karte drückten den Antworttext aus dem Bild). In der
    /// iPad-Belegspalte und der geteilten Antwort bleibt sie offen.
    var collapsible = false
    @State private var isExpanded: Bool
    @State private var showsSearchResults = false

    init(turn: QuestionTurn, model: AppModel, collapsible: Bool = false) {
        self.turn = turn
        self.model = model
        self.collapsible = collapsible
        _isExpanded = State(initialValue: !collapsible)
    }

    private var index: QuestionCitationIndex {
        QuestionCitationIndex(text: turn.answer, sources: turn.sources)
    }

    private var summary: String {
        "\(index.citedSources.count) zitiert · \(index.citedSources.count + index.uncitedSources.count) gefunden"
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            if collapsible {
                CollapsibleKicker(
                    title: "Amtliche Quellen",
                    trailing: summary,
                    isExpanded: $isExpanded,
                    accessibilityHint: "Quellenliste"
                )
            } else {
                MonoKicker("Amtliche Quellen", trailing: summary)
            }

            if isExpanded, index.citedSources.isEmpty {
                Text("Die Suche hat Ratsunterlagen gefunden, aber die Antwort zitiert noch keine davon direkt.")
                    .font(RatsFont.notice())
                    .foregroundStyle(RatsColor.secondary)
                    .lineSpacing(2)
            } else if isExpanded {
                ForEach(Array(index.citedSources.enumerated()), id: \.element.id) { position, source in
                    Button { model.navigation.append(.decision(id: source.id)) } label: {
                        SourceRow(
                            number: index.numberByID[source.id] ?? position + 1,
                            title: source.title,
                            meta: questionSourceMeta(source)
                        )
                    }
                    .buttonStyle(RatsPlainButtonStyle())
                    if position < index.citedSources.count - 1 {
                        Divider().overlay(RatsColor.separator)
                    }
                }
            }

            if isExpanded, !index.uncitedSources.isEmpty {
                DisclosureGroup(isExpanded: $showsSearchResults) {
                    VStack(spacing: 10) {
                        Text("Diese Unterlagen wurden gefunden, im Antworttext aber nicht als Beleg verwendet.")
                            .font(RatsFont.notice())
                            .foregroundStyle(RatsColor.muted)
                            .frame(maxWidth: .infinity, alignment: .leading)
                        ForEach(Array(index.uncitedSources.enumerated()), id: \.element.id) { position, source in
                            Button { model.navigation.append(.decision(id: source.id)) } label: {
                                UncitedQuestionSourceRow(source: source)
                            }
                            .buttonStyle(RatsPlainButtonStyle())
                            if position < index.uncitedSources.count - 1 {
                                Divider().overlay(RatsColor.separator)
                            }
                        }
                    }
                    .padding(.top, 10)
                } label: {
                    Text("\(index.uncitedSources.count) weitere Suchtreffer")
                        .font(RatsFont.body(12, weight: .semibold))
                        .foregroundStyle(RatsColor.secondary)
                }
            }
        }
        .ratsCard()
    }
}

private struct UncitedQuestionSourceRow: View {
    let source: DecisionSummary

    var body: some View {
        HStack(alignment: .top, spacing: 10) {
            Circle()
                .fill(RatsColor.border)
                .frame(width: 6, height: 6)
            VStack(alignment: .leading, spacing: 5) {
                Text(source.title)
                    .font(RatsFont.sourceTitle(weight: .medium))
                    .foregroundStyle(RatsColor.text)
                    .fixedSize(horizontal: false, vertical: true)
                Text(questionSourceMeta(source))
                    .font(RatsFont.metadata())
                    .foregroundStyle(RatsColor.muted)
            }
            .fixedSize(horizontal: false, vertical: true)
            .frame(maxWidth: .infinity, alignment: .leading)
            RatsIcon(.chevronRight, size: 12)
                .foregroundStyle(RatsColor.muted)
        }
        .multilineTextAlignment(.leading)
        .frame(minHeight: 44)
        .contentShape(Rectangle())
    }
}

private func questionSourceMeta(_ source: DecisionSummary) -> String {
    let type: String = {
        let kind = source.kind?.lowercased() ?? ""
        if kind.contains("official_text") || source.outcome != nil { return "Beschluss" }
        if kind.contains("vorlage") || source.templateNumber != nil { return "Vorlage" }
        return "Ratsunterlage"
    }()
    return [type, source.committee, RatsDate.short(source.sessionDate)]
        .compactMap { value in
            guard let value, !value.isEmpty else { return nil }
            return value
        }
        .joined(separator: " · ")
}

struct QuestionMapPin: Identifiable {
    let id: Int
    let name: String
    let coordinate: CLLocationCoordinate2D
}

private struct QuestionEvidenceMap: View {
    let pins: [QuestionMapPin]
    var collapsible = false
    @State private var isExpanded: Bool

    init(pins: [QuestionMapPin], collapsible: Bool = false) {
        self.pins = pins
        self.collapsible = collapsible
        _isExpanded = State(initialValue: !collapsible)
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            if collapsible {
                CollapsibleKicker(
                    title: "Orte aus zitierten Quellen",
                    trailing: "\(pins.count)",
                    isExpanded: $isExpanded,
                    accessibilityHint: "Karte"
                )
            } else {
                MonoKicker("Orte aus zitierten Quellen", trailing: "\(pins.count)")
            }
            if isExpanded {
                Map(initialPosition: .region(questionMapRegion(for: pins))) {
                    ForEach(pins) { pin in
                        Marker(pin.name, coordinate: pin.coordinate).tint(RatsColor.signal)
                    }
                }
                .frame(height: 190)
                .clipShape(RoundedRectangle(cornerRadius: 11))
                .accessibilityLabel("Karte der in der Antwort genannten Orte")
            }
        }
        .ratsCard()
    }
}

/// Kopfzeile einer Karte, die sich auf Tipp öffnet: derselbe Mono-Kicker wie
/// überall, dazu der Chevron als Zustand. Die ganze Zeile ist die
/// Trefferfläche — nicht nur der Pfeil.
private struct CollapsibleKicker: View {
    let title: String
    let trailing: String
    @Binding var isExpanded: Bool
    let accessibilityHint: String

    var body: some View {
        Button {
            withAnimation(RatsMotion.flow) { isExpanded.toggle() }
        } label: {
            HStack(alignment: .firstTextBaseline, spacing: 8) {
                Text(title.uppercased())
                Spacer(minLength: 8)
                Text(trailing)
                RatsIcon(.chevronRight, size: 14)
                    .foregroundStyle(RatsColor.text)
                    .rotationEffect(.degrees(isExpanded ? 90 : 0))
                    .alignmentGuide(.firstTextBaseline) { $0[VerticalAlignment.center] + 5 }
            }
            .font(RatsFont.mono())
            .tracking(1.05)
            .foregroundStyle(RatsColor.muted)
            .contentShape(Rectangle())
        }
        .buttonStyle(RatsPlainButtonStyle())
        .accessibilityLabel("\(title): \(trailing)")
        .accessibilityHint(isExpanded ? "\(accessibilityHint) einklappen" : "\(accessibilityHint) aufklappen")
    }
}

func questionMapPins(for sources: [DecisionSummary]) -> [QuestionMapPin] {
    var seen = Set<String>()
    return sources.compactMap { source in
        guard let latitude = source.latitude, let longitude = source.longitude else { return nil }
        let key = String(format: "%.4f,%.4f", latitude, longitude)
        guard seen.insert(key).inserted else { return nil }
        return QuestionMapPin(
            id: source.id,
            name: source.placeName ?? source.title,
            coordinate: CLLocationCoordinate2D(latitude: latitude, longitude: longitude)
        )
    }
}

private func questionMapRegion(for pins: [QuestionMapPin]) -> MKCoordinateRegion {
    let latitudes = pins.map(\.coordinate.latitude)
    let longitudes = pins.map(\.coordinate.longitude)
    let center = CLLocationCoordinate2D(
        latitude: latitudes.reduce(0, +) / Double(max(1, latitudes.count)),
        longitude: longitudes.reduce(0, +) / Double(max(1, longitudes.count))
    )
    let latitudeDelta = max(0.018, (latitudes.max() ?? center.latitude) - (latitudes.min() ?? center.latitude) + 0.012)
    let longitudeDelta = max(0.018, (longitudes.max() ?? center.longitude) - (longitudes.min() ?? center.longitude) + 0.012)
    return MKCoordinateRegion(
        center: center,
        span: MKCoordinateSpan(latitudeDelta: latitudeDelta, longitudeDelta: longitudeDelta)
    )
}

private struct QuestionEvidenceSidebar: View {
    let turn: QuestionTurn?
    let model: AppModel

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 16) {
                HStack(spacing: 11) {
                    RatsGlyphView(glyph: .analysis, color: RatsColor.primary)
                        .frame(width: 19, height: 19)
                        .frame(width: 38, height: 38)
                        .background(RatsColor.primary.opacity(0.09))
                        .clipShape(RoundedRectangle(cornerRadius: 11, style: .continuous))
                        .accessibilityHidden(true)
                    VStack(alignment: .leading, spacing: 1) {
                        Text("Quellen & Belege")
                            .font(RatsFont.title(19))
                            .foregroundStyle(RatsColor.text)
                        Text("Direkt neben deiner Antwort")
                            .font(RatsFont.body(11.5))
                            .foregroundStyle(RatsColor.secondary)
                    }
                }

                if let turn {
                    evidence(for: turn)
                } else {
                    emptyState
                }
            }
            .padding(.horizontal, 18)
            .padding(.top, 18)
            .padding(.bottom, 28)
        }
        .scrollIndicators(.hidden)
        .background(RatsColor.card.opacity(0.42))
    }

    @ViewBuilder
    private func evidence(for turn: QuestionTurn) -> some View {
        Text(turn.question)
            .font(RatsFont.body(13, weight: .semibold))
            .foregroundStyle(RatsColor.bodyText)
            .lineLimit(3)
            .padding(.bottom, 2)

        if turn.status != nil || turn.research?.status == "laeuft" {
            RatsLoadingState(message: "Belege werden zusammengestellt …")
        }

        let rules = turn.rulesOfProcedure
        if let rules {
            RulesOfProcedureCardView(card: rules)
        }
        if !turn.sources.isEmpty {
            QuestionSourcesCard(turn: turn, model: model)
        }
        CouncilEvidenceBlocks(fields: turn.evidence, model: model, placement: .sources)

        if turn.status == nil,
           turn.research?.status != "laeuft",
           turn.sources.isEmpty,
           rules == nil,
           !hasSourceEvidence(turn.evidence) {
            VStack(alignment: .leading, spacing: 8) {
                MonoKicker("Beleglage")
                Text(turn.answer.isEmpty ? "Stell links eine Frage – passende Ratsunterlagen erscheinen dann hier." : "Zu dieser Antwort wurden keine zusätzlichen Ratsunterlagen gefunden.")
                    .font(RatsFont.body(12.5))
                    .foregroundStyle(RatsColor.secondary)
                    .lineSpacing(2)
            }
            .padding(14)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(RatsColor.card)
            .overlay(RoundedRectangle(cornerRadius: 13, style: .continuous).stroke(RatsColor.border))
            .clipShape(RoundedRectangle(cornerRadius: 13, style: .continuous))
        }
    }

    private var emptyState: some View {
        VStack(spacing: 9) {
            Lotti3DView(scene: .reading, animated: false)
                .frame(width: 116, height: 100)
            Text("Lotti legt die Unterlagen bereit")
                .font(RatsFont.body(14, weight: .semibold))
                .foregroundStyle(RatsColor.text)
            Text("Sobald du links eine Frage stellst, bleiben Quellen, Sitzungen und weitere Belege hier beim Lesen sichtbar.")
                .font(RatsFont.body(12))
                .foregroundStyle(RatsColor.secondary)
                .multilineTextAlignment(.center)
                .lineSpacing(2)
        }
        .frame(maxWidth: .infinity)
        .padding(.horizontal, 12)
        .padding(.vertical, 28)
    }

    private func hasSourceEvidence(_ fields: [String: JSONValue]) -> Bool {
        ["attachments", "press_releases", "debates"].contains {
            !(fields[$0]?.array ?? []).isEmpty
        }
    }
}

struct PartyCoreStatement: Codable, Sendable {
    let text: String
    let speaker: String?
    let date: String?

    enum CodingKeys: String, CodingKey {
        case text
        case speaker = "speaker"
        case date = "date"
    }

    var jsonValue: JSONValue {
        var fields: [String: JSONValue] = ["text": .string(text)]
        if let speaker { fields["speaker"] = .string(speaker) }
        if let date { fields["date"] = .string(date) }
        return .object(fields)
    }
}

struct PartyOpinion: Codable, Sendable, Identifiable {
    var id: String { party }
    let party: String
    let stance: String?
    let position: String
    let united: Bool?
    let hint: String?
    let coreStatement: PartyCoreStatement?
    let contributions: Int?

    enum CodingKeys: String, CodingKey {
        case position
        case party = "party"
        case stance = "stance"
        case united = "unanimous"
        case hint = "note"
        case coreStatement = "kernaussage"
        case contributions = "contributions"
    }

    var jsonValue: JSONValue {
        var fields: [String: JSONValue] = [
            "party": .string(party),
            "position": .string(position),
        ]
        if let stance { fields["stance"] = .string(stance) }
        if let united { fields["unanimous"] = .bool(united) }
        if let hint { fields["note"] = .string(hint) }
        if let coreStatement { fields["kernaussage"] = coreStatement.jsonValue }
        if let contributions { fields["contributions"] = .number(Double(contributions)) }
        return .object(fields)
    }
}

private struct PartyOpinionsResponse: Codable, Sendable {
    let parties: [PartyOpinion]
    let withoutContributions: [String]

    enum CodingKeys: String, CodingKey {
        case parties = "parties"
        case withoutContributions = "without_speeches"
    }
}

/// A shared answer (`GET /api/council/qa-share/{token}`). Since 12/2026 it
/// carries the whole answer — everything the conversation shows under it
/// (Tim, 08.12.2026). The fields beyond the typed ones go into `extra` and
/// from there into `evidenceFields`, so the shared answer is drawn by the same
/// building blocks as a live one; older shares simply lack them.
struct SharedAnswerSnapshot: Decodable, Sendable {
    let question: String
    let answer: String
    let sources: [DecisionSummary]
    let created: String?
    let debates: [JSONValue]
    let press: [JSONValue]
    let attachments: [JSONValue]
    let parties: [PartyOpinion]
    let chart: JSONValue?
    /// The other fields: `qtype`, `evidence_level`, `sessions`,
    /// `planning_procedures`, `steckbriefe`, `rules_of_procedure`,
    /// `table_analysis`, `bausteine`, `more_sources` …
    let extra: [String: JSONValue]

    enum CodingKeys: String, CodingKey {
        case question, answer, sources
        case created
        case debates = "debates"
        case press = "press_releases"
        case attachments = "attachments"
        case parties = "parties"
        case chart = "chart"
    }

    init(from decoder: Decoder) throws {
        let values = try decoder.container(keyedBy: CodingKeys.self)
        question = try values.decode(String.self, forKey: .question)
        answer = try values.decode(String.self, forKey: .answer)
        sources = try values.decodeIfPresent([DecisionSummary].self, forKey: .sources) ?? []
        created = try values.decodeIfPresent(String.self, forKey: .created)
        debates = try values.decodeIfPresent([JSONValue].self, forKey: .debates) ?? []
        press = try values.decodeIfPresent([JSONValue].self, forKey: .press) ?? []
        attachments = try values.decodeIfPresent([JSONValue].self, forKey: .attachments) ?? []
        parties = try values.decodeIfPresent([PartyOpinion].self, forKey: .parties) ?? []
        chart = try values.decodeIfPresent(JSONValue.self, forKey: .chart)
        let typed: Set<String> = ["question", "answer", "sources", "created", "debates",
                                  "press_releases", "attachments", "parties", "chart"]
        extra = ((try? JSONValue(from: decoder))?.object ?? [:])
            .filter { !typed.contains($0.key) && $0.value != .null }
    }

    /// The cited sources and, after them, the other hits („N weitere").
    var allSources: [DecisionSummary] {
        sources + (extra["more_sources"]?.array ?? []).compactMap { try? $0.decoded(DecisionSummary.self) }
    }

    /// A shared research report: its blocks (Recherche Plus).
    var blocks: [ReportBlock] { ReportBlock.visible(from: extra["bausteine"]) }

    var evidenceFields: [String: JSONValue] {
        var fields: [String: JSONValue] = extra
        if !debates.isEmpty { fields["debates"] = .array(debates) }
        if !press.isEmpty { fields["press_releases"] = .array(press) }
        if !attachments.isEmpty { fields["attachments"] = .array(attachments) }
        if !parties.isEmpty { fields["parties"] = .array(parties.map(\.jsonValue)) }
        if let chart { fields["chart"] = chart }
        return fields
    }
}

struct SharedAnswerReportPayload: Codable, Sendable, Equatable {
    let reason: String
}

private struct PartyOpinionsView: View {
    let turn: QuestionTurn
    let model: AppModel
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @State private var response: PartyOpinionsResponse?
    @State private var streamedParties: [PartyOpinion] = []
    @State private var trail: [SearchTrailEntry] = []
    @State private var isLoading = false
    @State private var error: String?
    /// Offen, sobald es etwas zu lesen gibt. Im Web stehen die verdichteten
    /// Fraktions-Positionen offen da; in der App lagen sie hinter einem
    /// Deckel, der nicht verriet, dass dahinter die Parteimeinungen stehen —
    /// Tim hielt den Baustein deshalb für gar nicht gebaut (01.09.2026).
    @State private var isExpanded = true

    @ViewBuilder
    var body: some View {
        Group {
            if error != nil {
                EmptyView()
            } else if !isStreamingLive, displayedParties.count < 2 {
                EmptyView()
            } else {
                DisclosureGroup(isExpanded: $isExpanded) {
                    VStack(alignment: .leading, spacing: 12) {
                        if !displayedParties.isEmpty {
                            ForEach(displayedParties) { opinion in
                                PartyOpinionDetails(opinion: opinion)
                                    .transition(reduceMotion
                                        ? .identity
                                        : .opacity.combined(with: .move(edge: .bottom)))
                                if opinion.id != displayedParties.last?.id {
                                    Divider().overlay(RatsColor.separator)
                                }
                            }
                        }

                        if isStreamingLive {
                            if !displayedParties.isEmpty {
                                Divider().overlay(RatsColor.separator)
                            }
                            if !trail.isEmpty {
                                SearchTrailList(entries: trail, isRunning: true)
                            } else {
                                RatsInlineLoadingState(
                                    message: "Wortbeiträge nach Fraktionen durchsuchen …",
                                    animation: .thinking
                                )
                            }
                        } else {
                            if !trail.isEmpty {
                                Divider().overlay(RatsColor.separator)
                                SearchTrailDisclosure(entries: trail, isRunning: false, inCard: true)
                            }
                            if !displayedWithout.isEmpty {
                                Text("Ohne zuordenbaren Beitrag: \(displayedWithout.joined(separator: ", "))")
                                    .font(RatsFont.body(11)).foregroundStyle(RatsColor.muted)
                            }
                        }
                    }
                    .padding(.top, 10)
                } label: {
                    MonoKicker("Fraktionen", trailing: trailingLabel)
                }
                .padding(14)
                .background(RatsColor.card)
                .overlay(RoundedRectangle(cornerRadius: 12).stroke(RatsColor.border))
                .clipShape(RoundedRectangle(cornerRadius: 12))
            }
        }
        .task(id: turn.id) {
            await load()
        }
    }

    private func load() async {
        // Mit der Kennung der Antwort wandert der Block in deren Server-Kopie
        // und damit in einen geteilten Link.
        struct Body: Codable, Sendable {
            let question: String
            let decision_ids: [Int]
            let answer_id: String?
        }
        let citedIDs = QuestionCitationIndex(text: turn.answer, sources: turn.sources)
            .citedSources
            .map(\.id)
        let decisionIDs = citedIDs.isEmpty
            ? Array(turn.sources.prefix(20).map(\.id))
            : citedIDs
        guard snapshotParties.count < 2, response == nil, !isLoading else { return }
        error = nil
        streamedParties = []
        trail = []
        isLoading = true
        defer { isLoading = false }
        let body = Body(
            question: String(turn.question.prefix(300)),
            decision_ids: decisionIDs,
            answer_id: turn.answerID
        )
        do {
            let request = try await model.api.makeStreamingRequest(
                "/api/council/party-meinungen/stream",
                body: body
            )
            var finished = false
            for try await event in model.sse.events(for: request) {
                guard !Task.isCancelled else { return }
                switch event.type {
                case "step":
                    trail = SearchTrail.advanced(trail, by: event)
                case "party":
                    if let party = try? event.fields["party"]?.decoded(PartyOpinion.self),
                       !streamedParties.contains(where: { $0.party == party.party }) {
                        withAnimation(reduceMotion ? nil : RatsMotion.stage) {
                            streamedParties.append(party)
                        }
                    }
                case "done":
                    finished = true
                    let decoded = event.fields["parties"]?.array?.compactMap {
                        try? $0.decoded(PartyOpinion.self)
                    } ?? streamedParties
                    let sorted = decoded.sorted { ($0.contributions ?? 0) > ($1.contributions ?? 0) }
                    let without = event.fields["without_speeches"]?.array?.compactMap(\.string) ?? []
                    withAnimation(reduceMotion ? nil : RatsMotion.flow) {
                        response = PartyOpinionsResponse(parties: sorted, withoutContributions: without)
                    }
                default:
                    break
                }
            }
            if !finished, !Task.isCancelled {
                let salvaged = streamedParties.count >= 2
                    ? streamedParties.sorted { ($0.contributions ?? 0) > ($1.contributions ?? 0) }
                    : []
                response = PartyOpinionsResponse(parties: salvaged, withoutContributions: [])
            }
        } catch is CancellationError {
            return
        } catch let apiError as APIError where apiError.statusCode == 404 || apiError.statusCode == 405 {
            // Älterer Server ohne Stream-Endpunkt: Rückfall auf JSON.
            do {
                response = try await model.api.send("/api/council/party-meinungen", body: body)
            } catch {
                self.error = error.localizedDescription
            }
        } catch {
            if streamedParties.count >= 2 {
                let sorted = streamedParties.sorted { ($0.contributions ?? 0) > ($1.contributions ?? 0) }
                response = PartyOpinionsResponse(parties: sorted, withoutContributions: [])
            } else {
                self.error = error.localizedDescription
            }
        }
    }

    private var snapshotParties: [PartyOpinion] {
        (turn.evidence["parties"]?.array ?? []).compactMap { try? $0.decoded(PartyOpinion.self) }
    }

    private var isStreamingLive: Bool {
        snapshotParties.count < 2 && response == nil && error == nil
    }

    private var displayedParties: [PartyOpinion] {
        if snapshotParties.count >= 2 { return snapshotParties }
        if let response { return response.parties }
        return streamedParties
    }

    private var displayedWithout: [String] {
        snapshotParties.count >= 2 ? [] : (response?.withoutContributions ?? [])
    }

    private var trailingLabel: String? {
        if !isStreamingLive {
            return displayedParties.isEmpty ? nil : "\(displayedParties.count)"
        }
        return streamedParties.isEmpty ? "lädt …" : "\(streamedParties.count) · weitere folgen …"
    }
}

struct SharedAnswerView: View {
    let model: AppModel
    let token: String?

    @State private var snapshot: SharedAnswerSnapshot?
    @State private var people: [QuestionPerson] = []
    @State private var isLoading = true
    @State private var error: String?
    @State private var showsReportOptions = false
    @State private var isReporting = false

    var body: some View {
        ScrollView {
            LazyVStack(alignment: .leading, spacing: 16) {
                HStack(alignment: .center, spacing: 13) {
                    Lotti3DView(scene: .reading, animated: false)
                        .frame(width: 92, height: 78)
                        .accessibilityHidden(true)
                    VStack(alignment: .leading, spacing: 3) {
                        MonoKicker("Geteiltes Ratsgespräch")
                        Text("Antwort von Lotti")
                            .font(RatsFont.title(27))
                        Text("Der gespeicherte Stand wird unverändert aus dem öffentlichen Share geladen.")
                            .font(RatsFont.body(12))
                            .foregroundStyle(RatsColor.secondary)
                    }
                }
                .padding(16)
                .frame(maxWidth: .infinity, alignment: .leading)
                .background(RatsColor.primary.opacity(0.07))
                .clipShape(RoundedRectangle(cornerRadius: 18, style: .continuous))

                if isLoading {
                    RatsLoadingState(message: "Geteilte Antwort wird geladen …")
                } else if let error {
                    ErrorCard(message: error) { Task { await load() } }
                    ownQuestionButton
                } else if let snapshot {
                    sharedContent(snapshot)
                }
            }
            .frame(maxWidth: 760, alignment: .leading)
            .padding(18)
            .frame(maxWidth: .infinity)
        }
        .background(RatsColor.stage)
        .navigationTitle("Geteilte Antwort")
        .navigationBarTitleDisplayMode(.inline)
        .task(id: token) { await load() }
        .confirmationDialog(
            "Warum möchtest du diesen Inhalt melden?",
            isPresented: $showsReportOptions,
            titleVisibility: .visible
        ) {
            reportButton("Unangemessener Inhalt", reason: "inappropriate")
            reportButton("Irreführende oder falsche Antwort", reason: "misleading")
            reportButton("Privatsphäre / persönliche Daten", reason: "privacy")
            reportButton("Anderer Grund", reason: "other")
            Button("Abbrechen", role: .cancel) {}
        } message: {
            Text("Die Meldung geht an das Ratslotse-Team und kann zur Entfernung des öffentlichen Links führen.")
        }
    }

    @ViewBuilder
    private func sharedContent(_ snapshot: SharedAnswerSnapshot) -> some View {
        Text(snapshot.question)
            .font(RatsFont.body(15, weight: .medium))
            .padding(.horizontal, 14)
            .padding(.vertical, 10)
            .frame(maxWidth: .infinity, alignment: .trailing)
            .background(RatsColor.primary.opacity(0.08))
            .overlay(RoundedRectangle(cornerRadius: 14).stroke(RatsColor.primary.opacity(0.18)))
            .clipShape(RoundedRectangle(cornerRadius: 14))

        // The same order as a live answer (`QuestionTurnView`).
        if !snapshot.blocks.isEmpty {
            ReportBlocksView(
                blocks: snapshot.blocks,
                context: ReportContext(answer: snapshot.answer, model: model, sources: snapshot.allSources,
                                       evidence: snapshot.evidenceFields, people: people)
            )
        } else {
            CitedAnswerText(
                text: snapshot.answer,
                model: model,
                sources: snapshot.allSources,
                evidence: snapshot.evidenceFields,
                people: people
            )
            .font(RatsFont.reading())
            .foregroundStyle(RatsColor.bodyText)
            .lineSpacing(6)
        }

        QuestionTypeInsight(turn: turn(from: snapshot), model: model)

        if let rules = turn(from: snapshot).rulesOfProcedure {
            RulesOfProcedureCardView(card: rules)
        }

        if !snapshot.allSources.isEmpty {
            QuestionSourcesCard(turn: turn(from: snapshot), model: model)
        }

        if snapshot.parties.count >= 2 {
            SharedPartyOpinionsCard(parties: snapshot.parties)
        }

        CouncilEvidenceBlocks(fields: snapshot.evidenceFields, model: model)

        let pins = questionMapPins(for: QuestionCitationIndex(text: snapshot.answer, sources: snapshot.allSources).citedSources)
        if !pins.isEmpty {
            QuestionEvidenceMap(pins: pins, collapsible: true)
        }

        HStack(spacing: 10) {
            ownQuestionButton
            if let url = shareURL {
                ShareLink(item: url) {
                    RatsLabel("Weitergeben", .share)
                        .font(RatsFont.body(12.5, weight: .semibold))
                        .frame(minHeight: 44)
                        .padding(.horizontal, 14)
                        .background(RatsColor.card)
                        .overlay(Capsule().stroke(RatsColor.border))
                        .clipShape(Capsule())
                }
                .buttonStyle(RatsPlainButtonStyle())
            }
        }

        Text(footer(snapshot))
            .font(RatsFont.body(10.5))
            .foregroundStyle(RatsColor.muted)
            .lineSpacing(2)

        Button {
            showsReportOptions = true
        } label: {
            RatsLabel(isReporting ? "Meldung wird gesendet …" : "Inhalt melden", .messageCircleWarning)
                .font(RatsFont.body(11.5, weight: .semibold))
                .foregroundStyle(RatsColor.secondary)
        }
        .buttonStyle(RatsPlainButtonStyle())
        .disabled(isReporting)
    }

    private var ownQuestionButton: some View {
        Button {
            guard let token, !token.isEmpty else {
                model.authPresentation = .login
                return
            }
            if case .active = model.session {
                model.questionShareToken = snapshot == nil ? nil : token
                model.selectedTab = .questions
                model.navigation.removeAll()
            } else {
                model.authPresentation = .login
            }
        } label: {
            RatsLabel(questionButtonLabel, .sparkles)
                .font(RatsFont.body(12.5, weight: .semibold))
                .foregroundStyle(RatsColor.primaryText)
                .frame(minHeight: 44)
                .padding(.horizontal, 14)
                .background(RatsColor.primary)
                .clipShape(Capsule())
        }
        .buttonStyle(RatsPlainButtonStyle())
    }

    private var isActive: Bool {
        if case .active = model.session { true } else { false }
    }

    private var questionButtonLabel: String {
        if !isActive { return "Ratslotse ausprobieren" }
        return snapshot == nil ? "Eigene Frage stellen" : "Im Chat weiterfragen"
    }

    private var shareURL: URL? {
        guard let token, !token.isEmpty else { return nil }
        return model.router.universalLink(for: .sharedAnswer(token: token))
    }

    private func reportButton(_ title: String, reason: String) -> some View {
        Button(title) { Task { await report(reason: reason) } }
    }

    private func report(reason: String) async {
        guard let token, !token.isEmpty, !isReporting else { return }
        isReporting = true
        defer { isReporting = false }
        do {
            try await model.api.sendVoid(
                "/api/council/qa-share/\(token)/report",
                body: SharedAnswerReportPayload(reason: reason)
            )
            model.alertMessage = "Danke. Wir prüfen den geteilten Inhalt zeitnah."
        } catch {
            model.alertMessage = "Die Meldung konnte nicht gesendet werden. Bitte versuche es später erneut oder nutze Hilfe & Kontakt."
        }
    }

    private func turn(from snapshot: SharedAnswerSnapshot) -> QuestionTurn {
        QuestionTurn(
            question: snapshot.question,
            answer: snapshot.answer,
            sources: snapshot.allSources,
            evidence: snapshot.evidenceFields,
            blocks: snapshot.blocks
        )
    }

    private func footer(_ snapshot: SharedAnswerSnapshot) -> String {
        let date = RatsDate.short(snapshot.created) ?? snapshot.created ?? "dem geteilten Stand"
        return "Automatische Antwort von „Frag den Rat“, geteilt am \(date). Maßgeblich bleiben die verlinkten amtlichen Quellen."
    }

    private func load() async {
        guard let token = token?.trimmingCharacters(in: .whitespacesAndNewlines),
              !token.isEmpty, token.count <= 64 else {
            isLoading = false
            snapshot = nil
            error = "Diese geteilte Antwort gibt es nicht mehr. Der Link ist unvollständig, abgelaufen oder wurde gelöscht."
            return
        }
        isLoading = true
        error = nil
        defer { isLoading = false }
        do {
            async let snapshotRequest: SharedAnswerSnapshot = model.api.get("/api/council/qa-share/\(token)")
            async let peopleRequest: QuestionPeopleEnvelope? = try? model.api.get("/api/council/people-directory")
            let loaded = try await snapshotRequest
            snapshot = loaded
            people = await peopleRequest?.people ?? []
        } catch let apiError as APIError where apiError.statusCode == 404 {
            snapshot = nil
            error = "Diese geteilte Antwort gibt es nicht mehr. Der Link ist abgelaufen oder wurde gelöscht."
        } catch {
            snapshot = nil
            self.error = "Die geteilte Antwort konnte nicht vollständig geladen werden. Prüfe deine Verbindung und versuche es erneut."
        }
    }
}

private struct SharedPartyOpinionsCard: View {
    let parties: [PartyOpinion]

    var body: some View {
        DisclosureGroup {
            VStack(alignment: .leading, spacing: 12) {
                ForEach(parties) { opinion in
                    PartyOpinionDetails(opinion: opinion)
                    if opinion.id != parties.last?.id { Divider().overlay(RatsColor.separator) }
                }
            }
            .padding(.top, 10)
        } label: {
            MonoKicker("Fraktionen", trailing: "\(parties.count)")
        }
        .ratsCard()
    }
}

private struct PartyOpinionDetails: View {
    let opinion: PartyOpinion

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            // Die Fraktion trägt ihre Farbe, wie im Web und wie in den
            // Sprecher-Zeilen der Debatten — vorher war die ganze Liste grau
            // und blau und die Fraktionen nur am Namen zu unterscheiden
            // (Tims Wunsch 01.09.2026).
            HStack(alignment: .firstTextBaseline, spacing: 7) {
                PartyChip(party: opinion.party)
                if let stance = opinion.stance { Pill(stance.capitalized) }
                Spacer(minLength: 4)
                if let count = opinion.contributions, count > 0 {
                    Text(count == 1 ? "1 Beitrag" : "\(count) Beiträge")
                        .font(RatsFont.mono(9))
                        .foregroundStyle(RatsColor.muted)
                        .fixedSize()
                }
            }
            Text(opinion.position)
                .font(RatsFont.body(13))
                .foregroundStyle(RatsColor.secondary)
            if let statement = opinion.coreStatement, !statement.text.isEmpty {
                VStack(alignment: .leading, spacing: 3) {
                    Text("„\(statement.text)“")
                        .font(RatsFont.body(12, weight: .medium))
                        .foregroundStyle(RatsColor.bodyText)
                    Text([statement.speaker, RatsDate.short(statement.date)].compactMap { $0 }.joined(separator: " · "))
                        .font(RatsFont.mono(9))
                        .foregroundStyle(RatsColor.muted)
                }
                .padding(10)
                .frame(maxWidth: .infinity, alignment: .leading)
                .background(RatsColor.stage)
                .clipShape(RoundedRectangle(cornerRadius: 9, style: .continuous))
            }
            if let hint = opinion.hint, !hint.isEmpty {
                Text(hint).font(RatsFont.body(11)).foregroundStyle(RatsColor.muted)
            } else if opinion.united == false {
                Text("Innerhalb der Fraktion gab es unterschiedliche Beiträge.")
                    .font(RatsFont.body(11))
                    .foregroundStyle(RatsColor.muted)
            }
        }
    }
}

private struct QuestionAnswerActions: View {
    let turn: QuestionTurn
    let model: AppModel
    @StateObject private var speaker = AnswerSpeaker()
    @State private var rating: String?
    @State private var askReason = false
    @State private var shareItem: SharedAnswer?
    @State private var isSharing = false

    /// Ein Symbol allein ist 16 pt groß — als Tippfläche gut ein Drittel
    /// dessen, was Apple verlangt (44 pt). Wer danebentippt, hält den Knopf
    /// für kaputt; genau so „funktionierte" die Bewertung nicht (Tims Befund
    /// 10.09.2026). Die Fläche wächst, das Symbol bleibt.
    private func tapTarget<Inhalt: View>(@ViewBuilder _ inhalt: () -> Inhalt) -> some View {
        inhalt()
            .frame(width: 34, height: 34)
            .contentShape(Rectangle())
    }

    var body: some View {
        HStack(spacing: 0) {
            // Nach der Bewertung steht hier der Dank: Die Zeile war ohnehin
            // Beiwerk, und ein eigener Streifen für zwei Wörter wäre zu viel.
            Text(rating == nil ? attribution : "Danke für die Rückmeldung!")
                .foregroundStyle(rating == nil ? RatsColor.muted : RatsColor.primary)
                .font(RatsFont.notice())
                .fixedSize(horizontal: false, vertical: true)
            Spacer(minLength: 8)
            Button {
                speaker.toggle(text: turn.answer)
            } label: {
                tapTarget {
                    RatsIcon(speaker.isSpeaking ? .square : .volume2, size: 16)
                        .foregroundStyle(speaker.isSpeaking ? RatsColor.primary : RatsColor.muted)
                }
            }
            .accessibilityLabel(speaker.isSpeaking ? "Vorlesen stoppen" : "Antwort vorlesen")

            // Beide Daumen bleiben anklickbar — wer sich vertippt, muss die
            // Bewertung ändern können (Tims Befund, so hält es auch das Web).
            // Der nicht gewählte tritt nur zurück, statt zu erstarren.
            Button { rate("up") } label: {
                tapTarget {
                    RatsIcon(.thumbsUp, size: 16)
                        .foregroundStyle(rating == "up" ? RatsColor.primary : RatsColor.muted)
                        .opacity(rating == "down" ? 0.4 : 1)
                }
            }
            .accessibilityLabel("Antwort war hilfreich")
            .accessibilityAddTraits(rating == "up" ? [.isSelected] : [])

            Button { rate("down") } label: {
                tapTarget {
                    RatsIcon(.thumbsDown, size: 16)
                        .foregroundStyle(rating == "down" ? RatsColor.signal : RatsColor.muted)
                        .opacity(rating == "up" ? 0.4 : 1)
                }
            }
            .accessibilityLabel("Antwort war nicht hilfreich")
            .accessibilityAddTraits(rating == "down" ? [.isSelected] : [])

            Button { Task { await createShare() } } label: {
                tapTarget {
                    if isSharing { ProgressView().controlSize(.mini) }
                    else { RatsIcon(.share, size: 13) }
                }
            }
            .disabled(isSharing)
            .accessibilityLabel("Antwort als Link teilen")
        }
        .font(RatsFont.body(11))
        .foregroundStyle(RatsColor.muted)
        .animation(.snappy(duration: 0.2), value: rating)
        .animation(.snappy(duration: 0.2), value: speaker.isSpeaking)
        .sheet(item: $shareItem) { item in
            ActivityView(items: [item.url])
        }
        .sheet(isPresented: $askReason) {
            AnswerFeedbackReasonSheet { reason in send(rating: "down", reason: reason) }
        }
        .onDisappear { speaker.stop() }
    }

    /// Woraus die Antwort stammt. Antwortet die Geschäftsordnung allein — die
    /// Karte ist da, zitiert ist kein Beschluss —, wäre „aus Ratsunterlagen"
    /// falsch: Gelesen wurde ein Dokument der Stadt (wie im Web).
    private var attribution: String {
        let onlyRules = turn.rulesOfProcedure != nil
            && QuestionCitationIndex(text: turn.answer, sources: turn.sources).citedSources.isEmpty
        return onlyRules
            ? "Aus der Geschäftsordnung des Rates zusammengefasst"
            : "Aus Ratsunterlagen zusammengefasst"
    }

    /// Der Daumen zählt sofort — auch wenn der Grund nie kommt. Beim Daumen
    /// runter fragt danach ein Blatt nach dem Grund; die Grund-Zeile ersetzt
    /// beim Auswerten den nackten Daumen (gleiche Frage, jüngerer Zeitstempel).
    private func rate(_ value: String) {
        guard rating != value else { return }
        rating = value
        send(rating: value, reason: nil)
        if value == "down" { askReason = true }
    }

    private func send(rating value: String, reason: String?) {
        struct Body: Codable, Sendable {
            let question: String
            let answer_excerpt: String?
            let rating: String
            let reason: String?
        }
        Task {
            try? await model.api.sendVoid(
                "/api/council/qa-feedback",
                body: Body(
                    question: String(turn.question.prefix(300)),
                    answer_excerpt: String(turn.answer.prefix(500)),
                    rating: value,
                    reason: reason
                )
            )
        }
    }

    /// Teilen schickt nur noch die KENNUNG — den Inhalt nimmt der Server aus
    /// seiner eigenen Kopie. Vorher ließ sich unter ratslotse.de beliebiger
    /// Text als Antwort von „Frag den Rat“ veröffentlichen (zweite
    /// Sicherheitsprüfung 10/2026, F3).
    private func createShare() async {
        struct Body: Codable, Sendable {
            let answer_id: String?
            let deep_job_id: String?
        }
        struct Response: Codable, Sendable { let token: String }

        let jobID = turn.research?.jobID
        guard jobID != nil || turn.answerID != nil else {
            model.alertMessage = "Diese Antwort lässt sich nicht teilen. Stell die Frage bitte neu."
            return
        }
        isSharing = true
        defer { isSharing = false }
        do {
            let response: Response = try await model.api.send(
                "/api/council/qa-share",
                body: Body(answer_id: jobID == nil ? turn.answerID : nil, deep_job_id: jobID)
            )
            guard let url = URL(string: "https://ratslotse.de/g?t=\(response.token)") else { return }
            shareItem = SharedAnswer(url: url)
        } catch {
            model.alertMessage = error.localizedDescription
        }
    }
}

/// „Antwort vorlesen" — `AVSpeechSynthesizer` mit der Audio-Sitzung, ohne die
/// er stumm bleibt.
///
/// Ohne eigene Kategorie spricht iOS in `.soloAmbient`, und die **gehorcht dem
/// Klingelschalter**: Wer sein Telefon auf lautlos stehen hat — die meisten —
/// drückte auf den Lautsprecher, sah das Symbol umspringen und hörte nichts.
/// Kein Fehler, keine Meldung, nichts zu suchen (Tims Befund 10.09.2026).
/// `.playback` ist die Kategorie für Inhalt, den man ABSICHTLICH hört; sie
/// ignoriert den Schalter. `.spokenAudio` sagt dem System, dass es gesprochenes
/// Wort ist (Podcast-Verhalten statt Musik), `.duckOthers` dreht laufende Musik
/// leiser, statt sie abzuwürgen.
///
/// Am Ende wird die Sitzung wieder abgegeben — sonst bleibt fremde Musik
/// dauerhaft heruntergeregelt, auch wenn hier längst niemand mehr spricht.
private final class AnswerSpeaker: NSObject, ObservableObject, AVSpeechSynthesizerDelegate, @unchecked Sendable {
    @Published private(set) var isSpeaking = false
    private let synthesizer = AVSpeechSynthesizer()

    override init() {
        super.init()
        synthesizer.delegate = self
    }

    func toggle(text: String) {
        if synthesizer.isSpeaking {
            stop()
            return
        }
        let cleaned = text
            .replacingOccurrences(of: #"\[(\d+|A\d+)\]"#, with: "", options: .regularExpression)
            .replacingOccurrences(of: #"[*_#`]"#, with: "", options: .regularExpression)
        guard !cleaned.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else { return }
        beginAudioSession()
        let utterance = AVSpeechUtterance(string: cleaned)
        utterance.voice = AVSpeechSynthesisVoice(language: "de-DE")
        utterance.rate = AVSpeechUtteranceDefaultSpeechRate * 0.92
        isSpeaking = true
        synthesizer.speak(utterance)
    }

    func stop() {
        synthesizer.stopSpeaking(at: .immediate)
        isSpeaking = false
        endAudioSession()
    }

    private func beginAudioSession() {
        let session = AVAudioSession.sharedInstance()
        try? session.setCategory(.playback, mode: .spokenAudio, options: [.duckOthers])
        try? session.setActive(true)
    }

    private func endAudioSession() {
        try? AVAudioSession.sharedInstance().setActive(false, options: [.notifyOthersOnDeactivation])
    }

    func speechSynthesizer(_ synthesizer: AVSpeechSynthesizer, didFinish utterance: AVSpeechUtterance) {
        isSpeaking = false
        endAudioSession()
    }

    func speechSynthesizer(_ synthesizer: AVSpeechSynthesizer, didCancel utterance: AVSpeechUtterance) {
        isSpeaking = false
        endAudioSession()
    }
}

/// Nach dem Daumen runter: „Was war falsch?" — optional.
///
/// Der Daumen selbst ist schon gezählt, wenn dieses Blatt aufgeht; wer es
/// zumacht, hat trotzdem bewertet. Deshalb steht dort ein × und kein
/// „Abbrechen" — es gibt nichts abzubrechen. Der Grund ist das, was die
/// Bewertung auswertbar macht: Ein nackter Daumen sagt nur, DASS etwas nicht
/// stimmte.
///
/// Das Feld hält von Anfang an fünf Zeilen offen (`reservesSpace`), statt aus
/// einer Zeile zu wachsen — ein einzeiliges Feld fragt nach einem Stichwort,
/// und Stichworte kann man nicht auswerten.
private struct AnswerFeedbackReasonSheet: View {
    let send: (String) -> Void
    @State private var reason = ""
    @Environment(\.dismiss) private var dismiss
    @FocusState private var focused: Bool

    /// Dieselbe Grenze wie im Backend (`QaFeedbackBody.reason`) und im Web.
    private static let maxZeichen = 500

    private var getrimmt: String {
        reason.trimmingCharacters(in: .whitespacesAndNewlines)
    }

    var body: some View {
        VStack(spacing: 0) {
            RatsSheetHeader(
                "Rückmeldung",
                leadingGlyph: .x,
                leadingAction: { dismiss() },
                trailingTitle: "Senden",
                trailingAction: getrimmt.isEmpty ? nil : {
                    send(String(getrimmt.prefix(Self.maxZeichen)))
                    dismiss()
                }
            )
            // „Senden" taucht auf, sobald es etwas zu senden gibt. Ein von
            // Anfang an sichtbarer, toter Knopf sähe aus, als wäre das Blatt
            // kaputt; deshalb blendet der Platz ein statt zu erstarren.
            .animation(.easeOut(duration: 0.16), value: getrimmt.isEmpty)
            // Der Kopf trägt selbst nur 10 pt nach oben — das reicht in einem
            // Blatt ohne Griff. Hier liegt der Ziehgriff darüber, und Titel
            // wie Knöpfe stießen fast an ihn (Tims Befund 10.09.2026).
            .padding(.top, 12)

            ScrollView {
                VStack(alignment: .leading, spacing: 16) {
                    VStack(alignment: .leading, spacing: 7) {
                        Text("Was hat gefehlt?")
                            .font(RatsFont.title(21))
                            .foregroundStyle(RatsColor.text)
                        Text("Dein Daumen ist schon gezählt. Was falsch oder unvollständig war, hilft uns, die Auskunft zu verbessern — freiwillig.")
                            .font(RatsFont.body(13))
                            .foregroundStyle(RatsColor.secondary)
                            .fixedSize(horizontal: false, vertical: true)
                    }

                    VStack(alignment: .trailing, spacing: 6) {
                        TextField(
                            "Zum Beispiel: falsches Datum, ein Beschluss fehlt, Frage nicht verstanden …",
                            text: $reason,
                            axis: .vertical
                        )
                        .lineLimit(5, reservesSpace: true)
                        .font(RatsFont.body(15))
                        .foregroundStyle(RatsColor.text)
                        .focused($focused)
                        .padding(.horizontal, 13)
                        .padding(.vertical, 11)
                        .frame(maxWidth: .infinity, alignment: .topLeading)
                        .background(RatsColor.stage)
                        .overlay(
                            RoundedRectangle(cornerRadius: 12, style: .continuous)
                                .stroke(focused ? RatsColor.primary.opacity(0.55) : RatsColor.border,
                                        lineWidth: focused ? 1.5 : 1)
                        )
                        .clipShape(RoundedRectangle(cornerRadius: 12, style: .continuous))
                        .animation(.easeOut(duration: 0.14), value: focused)
                        .onChange(of: reason) { _, neu in
                            if neu.count > Self.maxZeichen { reason = String(neu.prefix(Self.maxZeichen)) }
                        }

                        // Erst ab der zweiten Hälfte — vorher zählt niemand mit,
                        // und eine Zahl, die nur dasteht, ist Beiwerk.
                        if reason.count > Self.maxZeichen / 2 {
                            Text("\(reason.count)/\(Self.maxZeichen)")
                                .font(RatsFont.mono(10))
                                .foregroundStyle(reason.count >= Self.maxZeichen
                                                 ? RatsColor.signal : RatsColor.muted)
                                .transition(.opacity)
                        }
                    }
                    .animation(.easeOut(duration: 0.14), value: reason.count > Self.maxZeichen / 2)

                    Text("Wir speichern deine Frage, einen Auszug der Antwort und diesen Text — sonst nichts.")
                        .font(RatsFont.body(11))
                        .foregroundStyle(RatsColor.muted)
                        .fixedSize(horizontal: false, vertical: true)
                }
                .padding(18)
                .frame(maxWidth: 560, alignment: .leading)
            }
            .scrollBounceBehavior(.basedOnSize)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(RatsColor.page)
        // 372 pt trägt Kopf, Frage, fünf Zeilen Feld und die Datenzeile ohne
        // Leerlauf darunter; „groß" bleibt für eine lange Begründung offen.
        .presentationDetents([.height(372), .large])
        .presentationDragIndicator(.visible)
        // Erst wenn das Blatt steht — ein Fokus im selben Takt wie die
        // Präsentation setzt die Tastatur nicht, das Feld bleibt kalt.
        .task {
            try? await Task.sleep(for: .milliseconds(350))
            focused = true
        }
    }
}

private struct SharedAnswer: Identifiable {
    let id = UUID()
    let url: URL
}

private struct ActivityView: UIViewControllerRepresentable {
    let items: [Any]

    func makeUIViewController(context: Context) -> UIActivityViewController {
        UIActivityViewController(activityItems: items, applicationActivities: nil)
    }

    func updateUIViewController(_ controller: UIActivityViewController, context: Context) {}
}

enum CouncilEvidencePlacement {
    case all
    case answer
    case sources
}

struct CouncilEvidenceBlocks: View {
    let fields: [String: JSONValue]
    let model: AppModel
    var placement: CouncilEvidencePlacement = .all

    private var visibility: QuestionEvidenceAvailability {
        QuestionEvidenceAvailability(fields: fields)
    }
    private var attachments: [[String: JSONValue]] {
        visibility.showsAttachments ? objects("attachments") : []
    }
    private var press: [[String: JSONValue]] {
        visibility.showsPress ? objects("press_releases") : []
    }
    private var debates: [[String: JSONValue]] {
        visibility.showsDebates ? objects("debates") : []
    }
    private var sessions: [[String: JSONValue]] {
        let rows = objects("sessions")
        return visibility.showsSessions ? rows : []
    }
    private var planning: [[String: JSONValue]] {
        visibility.showsPlanning ? objects("planning_procedures") : []
    }
    private var briefs: [[String: JSONValue]] {
        visibility.showsBriefs ? objects("steckbriefe") : []
    }
    private var includesAnswerInsights: Bool { placement != .sources }
    private var includesSourceEvidence: Bool { placement != .answer }

    @ViewBuilder
    var body: some View {
        if includesAnswerInsights, fields["evidence_level"]?.string == "duenn" {
            RatsLabel(
                "Dünne Beschlusslage – die Antwort stützt sich nur auf wenige passende Ratsunterlagen.",
                .searchX, size: 12
            )
            .font(RatsFont.body(12))
            .foregroundStyle(RatsColor.warning)
            .padding(11)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(RatsColor.warningTint)
            .clipShape(RoundedRectangle(cornerRadius: 10))
        }

        if includesAnswerInsights, !briefs.isEmpty {
            VStack(alignment: .leading, spacing: 10) {
                MonoKicker("Worum es geht")
                ForEach(Array(briefs.enumerated()), id: \.offset) { _, item in
                    let name = item["name"]?.string ?? "Steckbrief"
                    if let slug = item["slug"]?.string {
                        Button { model.navigation.append(.topic(slug: slug)) } label: {
                            EvidenceTextRow(
                                title: name,
                                detail: item["beschreibung"]?.string,
                                meta: "Steckbrief",
                                symbol: .info
                            )
                        }
                        .buttonStyle(RatsPlainButtonStyle())
                    } else {
                        EvidenceTextRow(
                            title: name,
                            detail: item["beschreibung"]?.string,
                            meta: "Steckbrief",
                            symbol: .info
                        )
                    }
                }
            }
            .ratsCard()
        }

        if includesAnswerInsights, !sessions.isEmpty {
            DisclosureGroup {
                VStack(alignment: .leading, spacing: 12) {
                    ForEach(Array(sessions.enumerated()), id: \.offset) { _, item in
                        let title = item["committee"]?.string ?? "Sitzung"
                        let date = [item["session_date"]?.string, item["session_time"]?.string]
                            .compactMap { $0 }.joined(separator: " · ")
                        VStack(alignment: .leading, spacing: 7) {
                            HStack {
                                VStack(alignment: .leading, spacing: 2) {
                                    Text(title).font(RatsFont.body(13, weight: .semibold))
                                    Text(date).font(RatsFont.mono(9)).foregroundStyle(RatsColor.muted)
                                }
                                Spacer()
                                if let id = item["ksinr"]?.int {
                                    Button("Öffnen") {
                                        model.navigation.append(.sessions(ksinr: id, tops: []))
                                    }
                                    .font(RatsFont.body(11, weight: .semibold))
                                }
                            }
                            ForEach(Array((item["agenda"]?.array ?? []).prefix(6).enumerated()), id: \.offset) { _, row in
                                if let agenda = row.object {
                                    Text("\(agenda["item_number"]?.string ?? "·")  \(agenda["title"]?.string ?? "Tagesordnungspunkt")")
                                        .font(RatsFont.body(11.5))
                                        .foregroundStyle(RatsColor.secondary)
                                        .lineLimit(2)
                                }
                            }
                        }
                        if item != sessions.last { Divider().overlay(RatsColor.separator) }
                    }
                }
                .padding(.top, 10)
            } label: {
                MonoKicker("Tagesordnungen", trailing: "\(sessions.count)")
            }
            .ratsCard()
        }

        if includesSourceEvidence, !attachments.isEmpty {
            DisclosureGroup {
                VStack(alignment: .leading, spacing: 11) {
                    ForEach(Array(attachments.enumerated()), id: \.offset) { index, item in
                        let number = item["nr"]?.int ?? index + 1
                        let title = item["label"]?.string ?? "Anlage"
                        let row = EvidenceTextRow(
                            title: "[A\(number)] \(title)",
                            detail: item["excerpt"]?.string,
                            meta: item["template_number"]?.string,
                            symbol: .fileText
                        )
                        if let url = ExterneLinks.beleg(item["url"]?.string) {
                            Link(destination: url) { row }.buttonStyle(RatsPlainButtonStyle())
                        } else { row }
                    }
                }
                .padding(.top, 10)
            } label: {
                MonoKicker("Anlagen & Gutachten", trailing: "\(attachments.count)")
            }
            .ratsCard()
        }

        if includesSourceEvidence, !press.isEmpty {
            DisclosureGroup {
                VStack(alignment: .leading, spacing: 10) {
                    ForEach(Array(press.enumerated()), id: \.offset) { _, item in
                        let row = EvidenceTextRow(
                            title: item["title"]?.string ?? "Mitteilung der Stadt",
                            // Der Anriss aus dem Volltext — ohne ihn war die
                            // Karte eine reine Weiterleitung auf die
                            // Stadt-Seite (Tims Befund 01.09.2026).
                            detail: item["auszug"]?.string,
                            meta: RatsDate.short(item["date"]?.string),
                            symbol: .newspaper
                        )
                        if let url = ExterneLinks.beleg(item["url"]?.string) {
                            Link(destination: url) { row }.buttonStyle(RatsPlainButtonStyle())
                        } else { row }
                    }
                }
                .padding(.top, 10)
            } label: {
                MonoKicker("Aktuelles von der Stadt", trailing: "extern")
            }
            .ratsCard()
        }

        if includesSourceEvidence, !debates.isEmpty {
            DisclosureGroup {
                VStack(alignment: .leading, spacing: 12) {
                    ForEach(Array(debates.enumerated()), id: \.offset) { _, item in
                        let speaker = item["speaker"]?.string ?? "Ohne Namen"
                        let party = item["party"]?.string
                        let kind = item["art"]?.string?.capitalized
                        let row = EvidenceTextRow(
                            title: speaker,
                            party: party,
                            detail: item["excerpt"]?.string,
                            meta: [kind, RatsDate.short(item["date"]?.string)].compactMap { $0 }.joined(separator: " · "),
                            symbol: .messageSquareQuote
                        )
                        if let url = debateURL(item) { Link(destination: url) { row }.buttonStyle(RatsPlainButtonStyle()) }
                        else { row }
                    }
                    Text("Ratsprotokolle fassen Beiträge sinngemäß zusammen; sie sind keine Wortprotokolle.")
                        .font(RatsFont.body(10.5)).foregroundStyle(RatsColor.muted)
                }
                .padding(.top, 10)
            } label: {
                MonoKicker("Aus den Ratsdebatten", trailing: "\(debates.count)")
            }
            .ratsCard()
        }

        if includesAnswerInsights, !planning.isEmpty {
            DisclosureGroup {
                VStack(alignment: .leading, spacing: 10) {
                    ForEach(Array(planning.enumerated()), id: \.offset) { _, item in
                        EvidenceTextRow(
                            title: item["template_title"]?.string ?? item["template_number"]?.string ?? "Vorlage",
                            detail: item["committee"]?.string,
                            meta: RatsDate.short(item["date"]?.string),
                            symbol: .gitBranch
                        )
                    }
                }
                .padding(.top, 10)
            } label: {
                MonoKicker("Wie es weitergeht", trailing: "\(planning.count) Stationen")
            }
            .ratsCard()
        }

        if includesAnswerInsights,
           visibility.showsChart,
           let chart = EvidenceChartData(fields["chart"]) {
            EvidenceInteractiveChart(chart: chart)
        }
    }

    private func objects(_ key: String) -> [[String: JSONValue]] {
        fields[key]?.array?.compactMap(\.object) ?? []
    }

    private func debateURL(_ item: [String: JSONValue]) -> URL? {
        guard let raw = item["minutes_url"]?.string else { return nil }
        if let page = item["minutes_page"]?.int {
            return ExterneLinks.beleg("\(raw)#page=\(page)")
        }
        return ExterneLinks.beleg(raw)
    }
}

private struct EvidenceTextRow: View {
    let title: String
    /// Die Fraktion der Zeile — sie steht als Chip neben dem Namen. Bewusst
    /// die Angabe DIESER Zeile und kein Nachschlagen im Personen-Lexikon:
    /// Die Zugehörigkeit gilt je Sitzungsdatum, das Lexikon kennt nur die
    /// heutige. Verwaltungsleute („Herr Böke") tragen keine und bekommen
    /// deshalb auch keinen Chip.
    var party: String?
    let detail: String?
    let meta: String?
    let symbol: RatsGlyph

    var body: some View {
        HStack(alignment: .top, spacing: 9) {
            RatsIcon(symbol, size: 13)
                .foregroundStyle(RatsColor.primary)
                .frame(width: 22)
            VStack(alignment: .leading, spacing: 3) {
                if let party, !party.isEmpty {
                    HStack(alignment: .firstTextBaseline, spacing: 7) {
                        Text(title).font(RatsFont.sourceTitle()).foregroundStyle(RatsColor.text)
                        PartyChip(party: party, label: questionPartyAbbreviation(party))
                            .fixedSize()
                    }
                } else {
                    Text(title).font(RatsFont.sourceTitle()).foregroundStyle(RatsColor.text)
                }
                if let detail, !detail.isEmpty {
                    Text(detail).font(RatsFont.notice()).foregroundStyle(RatsColor.secondary).lineLimit(5)
                }
                if let meta, !meta.isEmpty { Text(meta).font(RatsFont.metadata()).foregroundStyle(RatsColor.muted) }
            }
            .fixedSize(horizontal: false, vertical: true)
            Spacer(minLength: 0)
        }
        .multilineTextAlignment(.leading)
        .contentShape(Rectangle())
    }
}

private struct EvidenceChartData {
    struct Point: Identifiable {
        let id: Int
        let label: String
        let value: Double
    }

    let title: String
    let unit: String
    let note: String?
    let source: String?
    let decimals: Int
    let points: [Point]

    init?(_ value: JSONValue?) {
        guard let root = value?.object else { return nil }
        let rows = root["series"]?.array ?? []
        var parsed: [Point] = []
        parsed.reserveCapacity(rows.count)
        for (index, row) in rows.enumerated() {
            guard let fields = row.object else { continue }
            var number: Double?
            for key in ["value", "value", "amount"] {
                if case .number(let found)? = fields[key] {
                    number = found
                    break
                }
            }
            guard let number else { continue }
            let label: String
            if let explicit = fields["label"]?.string {
                label = explicit
            } else if let year = fields["year"]?.int {
                label = String(year)
            } else if let date = fields["date"]?.string {
                label = date
            } else {
                label = "\(index + 1)"
            }
            parsed.append(Point(id: index, label: label, value: number))
        }
        points = parsed
        guard points.count >= 2 else { return nil }
        title = root["title"]?.string ?? "Entwicklung"
        unit = root["unit"]?.string ?? "Wert"
        note = root["note"]?.string
        source = root["source"]?.string
        decimals = max(0, min(3, root["nachkomma"]?.int ?? 0))
    }

    func formatted(_ value: Double) -> String {
        let formatter = NumberFormatter()
        formatter.locale = Locale(identifier: "de_DE")
        formatter.minimumFractionDigits = decimals
        formatter.maximumFractionDigits = decimals
        return "\(formatter.string(from: NSNumber(value: value)) ?? String(value)) \(unit)"
    }
}

private struct EvidenceInteractiveChart: View {
    let chart: EvidenceChartData
    @State private var selectedLabel: String?
    @State private var showsTable = false

    private var selected: EvidenceChartData.Point? {
        selectedLabel.flatMap { label in chart.points.first(where: { $0.label == label }) }
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            HStack(alignment: .firstTextBaseline) {
                VStack(alignment: .leading, spacing: 3) {
                    MonoKicker("Zahlen aus der Stadt")
                    Text(chart.title).font(RatsFont.body(15, weight: .semibold))
                }
                Spacer()
                if let selected {
                    VStack(alignment: .trailing, spacing: 1) {
                        Text(selected.label).font(RatsFont.mono(9)).foregroundStyle(RatsColor.secondary)
                        Text(chart.formatted(selected.value)).font(RatsFont.body(12, weight: .bold)).foregroundStyle(RatsColor.primary)
                    }
                    .transition(.opacity)
                }
            }

            Chart(chart.points) { point in
                AreaMark(
                    x: .value("Zeit", point.label),
                    y: .value(chart.unit, point.value)
                )
                .foregroundStyle(
                    LinearGradient(
                        colors: [RatsColor.primary.opacity(0.22), RatsColor.primary.opacity(0.02)],
                        startPoint: .top,
                        endPoint: .bottom
                    )
                )
                LineMark(
                    x: .value("Zeit", point.label),
                    y: .value(chart.unit, point.value)
                )
                .foregroundStyle(RatsColor.primary)
                .lineStyle(.init(lineWidth: 2.5, lineCap: .round, lineJoin: .round))
                PointMark(
                    x: .value("Zeit", point.label),
                    y: .value(chart.unit, point.value)
                )
                .symbolSize(selectedLabel == point.label ? 80 : 34)
                .foregroundStyle(selectedLabel == point.label ? RatsColor.signal : RatsColor.primary)
                if selectedLabel == point.label {
                    RuleMark(x: .value("Auswahl", point.label))
                        .foregroundStyle(RatsColor.signal.opacity(0.55))
                        .lineStyle(.init(lineWidth: 1, dash: [4, 4]))
                }
            }
            .frame(height: 190)
            .chartYAxisLabel(chart.unit)
            .chartXSelection(value: $selectedLabel)
            .accessibilityLabel("Interaktive Zeitreihe: \(chart.title)")
            .accessibilityHint("Wische über das Diagramm, um einzelne Werte abzulesen.")

            Text("Tippe oder wische über die Grafik, um Werte abzulesen.")
                .font(RatsFont.body(10.5))
                .foregroundStyle(RatsColor.muted)

            if let note = chart.note { Text(note).font(RatsFont.body(10.5)).foregroundStyle(RatsColor.muted) }

            DisclosureGroup(isExpanded: $showsTable) {
                VStack(spacing: 0) {
                    ForEach(Array(chart.points.enumerated()), id: \.element.id) { offset, point in
                        HStack {
                            Text(point.label).font(RatsFont.mono(10)).foregroundStyle(RatsColor.secondary)
                            Spacer()
                            Text(chart.formatted(point.value)).font(RatsFont.body(11.5, weight: .semibold))
                        }
                        .padding(.vertical, 7)
                        if offset < chart.points.count - 1 { Divider().overlay(RatsColor.separator) }
                    }
                }
                .padding(.top, 7)
            } label: {
                Text("Wertetabelle")
                    .font(RatsFont.body(11.5, weight: .semibold))
                    .foregroundStyle(RatsColor.primary)
            }

            if let source = chart.source, !source.isEmpty {
                Text("\(source) – die Reihe kommt aus der Ratslotse-Datenbank, nicht aus der KI-Antwort.")
                    .font(RatsFont.body(10))
                    .foregroundStyle(RatsColor.muted)
                    .padding(.top, 8)
                    .overlay(alignment: .top) { Divider().overlay(RatsColor.separator) }
            }
        }
        .ratsCard()
        .onAppear { selectedLabel = chart.points.last?.label }
    }
}

func questionPersonBadgeLabel(_ person: QuestionPerson) -> String {
    if !person.aktiv { return "ehem." }
    switch person.art {
    case "city": return "Stadt"
    case "participation": return "Aufsicht"
    case "advisory": return "beratend"
    default: return questionPartyAbbreviation(person.party)
    }
}

// Steht ein Nachname ALS NAME da — oder ist er nur ein Wort? „Danke der
// Nachfrage" bekam das Badge von André Danke, „gab es Streit" das von Tim
// Streit (Tims Befund 01.11.2026). Begründung und Messung stehen in
// `web/frontend/lib/person-badge.ts`; die Listen hier sind dieselben, und
// `tests/test_personen_badge_gleich.py` hält sie gleich.

let questionNameTitles = ["herr", "herrn", "frau", "dr", "prof"]

let questionNameOfficeEndings = [
    "ratsmitglied", "ratsherr", "ratsherrn", "ratsfrau", "mitglied",
    "buergermeister", "buergermeisterin", "stadtrat", "stadtraetin",
    "stadtbaurat", "stadtbauraetin", "kaemmerer", "kaemmerin",
    "beigeordnete", "beigeordneter", "dezernent", "dezernentin",
    "vorsitzende", "vorsitzender", "vertreter", "vertreterin",
    "sprecher", "sprecherin", "redner", "rednerin",
    "leiter", "leiterin", "einwohner", "einwohnerin",
]

let questionNameVerbs = [
    "sagte", "sprach", "betonte", "kritisierte", "verwies", "erklaerte",
    "forderte", "beantragte", "bezeichnete", "aeusserte", "ergaenzte", "wandte",
    "schlug", "begruesste", "erwartete", "unterstuetzte", "fragte", "antwortete",
    "meinte", "warnte", "mahnte", "entgegnete", "widersprach", "plaedierte",
    "berichtete", "regte", "lehnte", "stimmte", "kuendigte", "wuenschte",
    "bemaengelte", "bedauerte", "lobte", "bat", "raeumte", "monierte",
    "sicherte", "schilderte", "nannte", "verlangte", "wies", "beklagte",
    "bekraeftigte", "erinnerte", "appellierte", "versprach", "bestaetigte",
    "begruendete", "vertrat",
]

let questionNameParticles = ["van", "von", "de", "ter", "ten"]

private func questionIsOffice(_ word: String) -> Bool {
    questionNameOfficeEndings.contains { word.hasSuffix($0) }
}

/// Ein Verb aus der Liste, auch im Plural („kritisierten", „baten").
private func questionIsSpeechVerb(_ word: String) -> Bool {
    questionNameVerbs.contains(word)
        || (word.hasSuffix("n") && questionNameVerbs.contains(String(word.dropLast())))
        || (word.hasSuffix("en") && questionNameVerbs.contains(String(word.dropLast(2))))
}

/// Das Wort direkt vor `position` — nur wenn dazwischen nichts als Leerraum
/// steht. Ein Satzzeichen trennt („sagte. Krogmann"); einzige Ausnahme ist
/// der Abkürzungspunkt („Dr. Baak").
private func questionWordBefore(_ text: NSString, _ position: Int) -> (word: String, start: Int)? {
    let head = text.substring(to: position) as NSString
    guard let regex = try? NSRegularExpression(pattern: #"([A-Za-zÄÖÜäöüßÀ-ÿ-]+)(\.?)\s+$"#),
          let match = regex.firstMatch(in: head as String, range: NSRange(location: 0, length: head.length))
    else { return nil }
    let word = questionFoldedName(head.substring(with: match.range(at: 1)))
    if match.range(at: 2).length > 0 && !questionNameTitles.contains(word) { return nil }
    return (word, match.range.location)
}

func questionHasNameSignal(_ text: NSString, _ range: NSRange, firstName: String?) -> Bool {
    var before = questionWordBefore(text, range.location)
    if let current = before, questionNameParticles.contains(current.word) {
        before = questionWordBefore(text, current.start)
    }
    if let before {
        var given = Set((firstName ?? "").split(whereSeparator: { $0 == " " || $0 == "-" }).map(String.init))
        if let firstName, !firstName.isEmpty { given.insert(firstName) }
        if given.contains(before.word) { return true }
        if questionNameTitles.contains(before.word) || questionIsOffice(before.word) { return true }
        if questionIsSpeechVerb(before.word) { return true }
        // „sprach sich Prange für … aus"
        if before.word == "sich",
           let further = questionWordBefore(text, before.start),
           questionIsSpeechVerb(further.word) {
            return true
        }
    }
    let tail = text.substring(from: NSMaxRange(range)) as NSString
    let tailRange = NSRange(location: 0, length: tail.length)
    if let afterRegex = try? NSRegularExpression(pattern: #"^\s+([A-Za-zÄÖÜäöüß]+)"#),
       let after = afterRegex.firstMatch(in: tail as String, range: tailRange),
       questionIsSpeechVerb(questionFoldedName(tail.substring(with: after.range(at: 1)))) {
        return true
    }
    guard let bracketRegex = try? NSRegularExpression(pattern: #"^\s*\(([^()]{2,60})\)"#),
          let bracket = bracketRegex.firstMatch(in: tail as String, range: tailRange)
    else { return false }
    return questionPartyAbbreviation(tail.substring(with: bracket.range(at: 1))) != "Rat"
}

func questionPersonBadgeMarkdown(text: String, people: [QuestionPerson]) -> String {
    guard !people.isEmpty,
          let wordRegex = try? NSRegularExpression(pattern: #"[A-ZÄÖÜ][A-Za-zÄÖÜäöüß-]{2,}"#)
    else { return text }

    let candidatesByLastName = Dictionary(grouping: people.filter { $0.nachname.count >= 3 }) {
        questionFoldedName($0.nachname)
    }
    let source = text as NSString
    let matches = wordRegex.matches(in: text, range: NSRange(location: 0, length: source.length))
    var seen = Set<String>()
    var cursor = 0
    var output = ""

    for match in matches where match.range.location >= cursor {
        let word = source.substring(with: match.range)
        guard let candidates = candidatesByLastName[questionFoldedName(word)] else { continue }

        let person: QuestionPerson?
        if candidates.count == 1 {
            // Ein eindeutiger Nachname ist noch kein Name — s. questionHasNameSignal.
            person = questionHasNameSignal(source, match.range, firstName: candidates[0].vorname)
                ? candidates[0] : nil
        } else {
            let previousMatches = wordRegex.matches(
                in: text,
                range: NSRange(location: 0, length: match.range.location)
            )
            if let previous = previousMatches.last {
                let gapStart = NSMaxRange(previous.range)
                let gap = source.substring(with: NSRange(location: gapStart, length: match.range.location - gapStart))
                let disallowedGap = CharacterSet.whitespacesAndNewlines
                    .union(CharacterSet(charactersIn: "*_"))
                    .inverted
                let previousWord = source.substring(with: previous.range)
                let byFirstName = gap.rangeOfCharacter(from: disallowedGap) == nil
                    ? candidates.filter { questionFoldedName($0.vorname) == questionFoldedName(previousWord) }
                    : []
                person = byFirstName.count == 1 ? byFirstName[0] : nil
            } else {
                person = nil
            }
        }

        guard let person, person.name != nil, person.art != "blocker", !seen.contains(person.slug) else {
            continue
        }
        seen.insert(person.slug)

        var end = NSMaxRange(match.range)
        output += source.substring(with: NSRange(location: cursor, length: end - cursor))
        output += " [●\u{202F}\(questionPersonBadgeLabel(person))](ratslotse://person/\(person.slug))"

        let remainder = source.substring(from: end)
        if let bracketRegex = try? NSRegularExpression(pattern: #"^\s*\(([^()]{2,40})\)"#),
           let bracket = bracketRegex.firstMatch(
               in: remainder,
               range: NSRange(location: 0, length: (remainder as NSString).length)
           ),
           bracket.numberOfRanges == 2 {
            let content = (remainder as NSString).substring(with: bracket.range(at: 1))
            if questionIsMatchingPartyParenthesis(content, person.party) {
                end += NSMaxRange(bracket.range)
            }
        }
        cursor = end
    }

    guard cursor > 0 else { return text }
    output += source.substring(from: cursor)
    return output
}

private func questionFoldedName(_ value: String) -> String {
    value.lowercased()
        .replacingOccurrences(of: "ä", with: "ae")
        .replacingOccurrences(of: "ö", with: "oe")
        .replacingOccurrences(of: "ü", with: "ue")
        .replacingOccurrences(of: "ß", with: "ss")
}

private func questionPartyAbbreviation(_ party: String?) -> String {
    guard let party else { return "Rat" }
    let value = party.lowercased()
    if value.contains("grün") { return "Grüne" }
    if value.contains("linke") { return "Linke" }
    if value.contains("spd") { return "SPD" }
    if value.contains("cdu") { return "CDU" }
    if value.contains("bsw") { return "BSW" }
    if value.contains("afd") { return "AfD" }
    if value == "volt" { return "Volt" }
    if value == "fdp" { return "FDP" }
    if value.contains("fdp/volt") { return "FDP/Volt" }
    if value.contains("für oldenburg") { return "FO" }
    if value.contains("piraten") { return "Piraten" }
    return "Rat"
}

private func questionIsMatchingPartyParenthesis(_ content: String, _ party: String?) -> Bool {
    guard party != nil else { return false }
    let normalized = questionFoldedName(content)
        .replacingOccurrences(of: #"[^a-z0-9 ]+"#, with: " ", options: .regularExpression)
        .replacingOccurrences(of: #"\s+"#, with: " ", options: .regularExpression)
        .trimmingCharacters(in: .whitespaces)
    let known: Set<String> = [
        "spd", "cdu", "fdp", "volt", "afd", "bsw", "linke", "die linke",
        "gruene", "die gruenen", "buendnis 90 die gruenen", "buendnis90 die gruenen",
        "fuer oldenburg", "fdp volt", "piraten", "die partei",
    ]
    return known.contains(normalized) && questionPartyAbbreviation(content) == questionPartyAbbreviation(party)
}

private func questionPersonBadgeColor(_ person: QuestionPerson) -> Color {
    if !person.aktiv { return RatsColor.muted }
    switch person.art {
    case "city": return RatsColor.primary
    case "participation", "advisory": return RatsColor.secondary
    default: break
    }
    let party = person.party?.lowercased() ?? ""
    if party.contains("grün") { return Color(red: 0.24, green: 0.56, blue: 0.16) }
    if party.contains("linke") { return Color(red: 0.90, green: 0.00, blue: 0.49) }
    if party.contains("spd") { return Color(red: 0.89, green: 0.00, blue: 0.06) }
    if party.contains("cdu") { return RatsColor.text }
    if party.contains("bsw") { return Color(red: 0.49, green: 0.15, blue: 0.31) }
    if party.contains("afd") { return Color(red: 0.00, green: 0.52, blue: 0.74) }
    if party == "volt" { return Color(red: 0.31, green: 0.14, blue: 0.47) }
    if party == "fdp" { return Color(red: 0.61, green: 0.45, blue: 0.00) }
    return RatsColor.secondary
}

/// Eine Zeilengruppe der Antwort: „## "-Kopf, tiefere Raute als Unterkopf,
/// „- "-Liste, „|"-Tabelle oder Fließtext.
enum AnswerBlock {
    case heading(String)
    case subheading(String)
    case list([String])
    case table([String])
    case paragraph(String)
}

/// A Markdown table of the answer (flag `antwort-tabellen`): head and rows,
/// every row as wide as the head. Cut exactly like the web
/// (`lib/antwort-tabelle.ts`) and the server (`report_table.markdown_tables`)
/// — the i-th table takes the i-th analysis. Streaming-safe: a half-written
/// separator counts from its first dash, a short row is padded.
func questionAnswerTable(_ lines: [String]) -> (head: [String], rows: [[String]])? {
    func isSeparator(_ line: String) -> Bool {
        line.contains("-") && line.range(of: #"^[|:\-\s]+$"#, options: .regularExpression) != nil
    }
    func cells(_ line: String) -> [String] {
        var t = Substring(line.trimmingCharacters(in: .whitespaces))
        if t.hasPrefix("|") { t = t.dropFirst() }
        if t.hasSuffix("|") { t = t.dropLast() }
        return t.split(separator: "|", omittingEmptySubsequences: false)
            .map { $0.trimmingCharacters(in: .whitespaces) }
    }
    let real = lines.map { $0.trimmingCharacters(in: .whitespaces) }.filter { !$0.isEmpty }
    guard let first = real.first, !isSeparator(first) else { return nil }
    let head = cells(first)
    let rows = real.dropFirst().filter { !isSeparator($0) }.map { line -> [String] in
        let row = cells(line)
        return row.count >= head.count
            ? Array(row.prefix(head.count))
            : row + Array(repeating: "", count: head.count - row.count)
    }
    return (head, rows)
}

/// A table cell as the reader sees its value — without citation and person
/// links and bold; what the number columns and the server's analysis read.
func questionTablePlain(_ cell: String) -> String {
    cell.replacingOccurrences(of: #"\s*\[[^\]]*\]\(ratslotse://[^)]*\)"#, with: "", options: .regularExpression)
        .replacingOccurrences(of: "**", with: "")
        .trimmingCharacters(in: .whitespaces)
}

/// „## " → 2, „### " → 3 … — nur MIT Leerzeichen dahinter, damit ein
/// „#Oldenburg" im Fließtext keine Überschrift wird.
private func questionHeadingLevel(_ line: String) -> Int? {
    var level = 0
    var index = line.startIndex
    while index < line.endIndex, line[index] == "#", level < 6 {
        level += 1
        index = line.index(after: index)
    }
    guard level > 0, index < line.endIndex, line[index] == " " else { return nil }
    return level
}

/// Listenzeile: „- " laut Prompt, „* " liefern die Modelle im langen Bericht
/// trotzdem gelegentlich. Das Leerzeichen ist die Bedingung — sonst risse
/// „**Planungskosten**: …" als Listenpunkt auf.
private func questionListItem(_ line: String) -> String? {
    guard let first = line.first, first == "-" || first == "*" else { return nil }
    let rest = line.dropFirst()
    guard rest.first == " " else { return nil }
    return rest.trimmingCharacters(in: .whitespaces)
}

/// Zerlegt den Antworttext in Blöcke — dieselbe Zeilenerkennung wie
/// `AntwortText` im Web (`web/frontend/components/qa-bausteine.tsx`); wer die
/// eine ändert, zieht die andere nach.
///
/// Nötig, weil die App den Text sonst als EINEN `AttributedString` setzt und
/// dabei jede Blockgrenze verliert (siehe `CitedAnswerText.styled`).
func questionAnswerBlocks(_ text: String) -> [AnswerBlock] {
    var blocks: [AnswerBlock] = []
    var paragraph: [String] = []
    var list: [String] = []

    func flushParagraph() {
        let joined = paragraph.joined(separator: "\n")
        if !joined.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
            blocks.append(.paragraph(joined))
        }
        paragraph = []
    }
    func flushList() {
        if !list.isEmpty { blocks.append(.list(list)) }
        list = []
    }

    var table: [String] = []
    func flushTable() {
        if !table.isEmpty { blocks.append(.table(table)) }
        table = []
    }

    for rawLine in text.components(separatedBy: "\n") {
        let line = rawLine.trimmingCharacters(in: .whitespaces)
        // Every line starting with „|" belongs to the same table.
        if line.hasPrefix("|") {
            flushParagraph()
            flushList()
            table.append(line)
            continue
        }
        flushTable()
        if line.isEmpty {
            flushParagraph()
            flushList()
            continue
        }
        if let level = questionHeadingLevel(line) {
            flushParagraph()
            flushList()
            let body = String(line.dropFirst(level)).trimmingCharacters(in: .whitespaces)
            blocks.append(level <= 2 ? .heading(body) : .subheading(body))
            continue
        }
        if let item = questionListItem(line) {
            flushParagraph()
            list.append(item)
            continue
        }
        flushList()
        paragraph.append(line)
    }
    flushParagraph()
    flushList()
    flushTable()
    return blocks
}

struct CitedAnswerText: View {
    let text: String
    let model: AppModel
    var sources: [DecisionSummary] = []
    var evidence: [String: JSONValue] = [:]
    var people: [QuestionPerson] = []
    /// Citation numbers and attachment letters fixed from outside: a block of
    /// the report from blocks carries the numbers of the whole report.
    var numbering: [Int: Int]?
    var attachmentLetters: [Int: String]?
    /// The answer is still being written: the cursor stands at the end of
    /// its last line, and every new block fades in (`StreamingAnswer`).
    var cursor = false

    var body: some View {
        let blocks = self.blocks
        let tableOrdinals = Self.tableOrdinals(blocks)
        VStack(alignment: .leading, spacing: 0) {
            ForEach(Array(blocks.enumerated()), id: \.offset) { index, block in
                blockView(block, tableOrdinal: tableOrdinals[index], last: cursor && index == blocks.count - 1)
                    .padding(.top, index == 0 ? 0 : topPadding(block))
                    .ratsStaggered(0, enabled: cursor)
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
            .environment(\.openURL, OpenURLAction { url in
                guard url.scheme == "ratslotse" else {
                    return ExterneLinks.imAntworttextErlaubt(url) ? .systemAction : .discarded
                }
                if url.host == "decision", let id = Int(url.lastPathComponent) {
                    model.navigation.append(.decision(id: id))
                    return .handled
                }
                if url.host == "attachment", let number = Int(url.lastPathComponent),
                   let target = attachmentURL(number: number) {
                    UIApplication.shared.open(target)
                    return .handled
                }
                if url.host == "person" {
                    model.navigation.append(.person(slug: url.lastPathComponent))
                    return .handled
                }
                return .discarded
            })
    }

    /// Die Blöcke der Antwort. Belege und Personen-Badges werden VOR dem
    /// Schnitt gesetzt: Beide zählen die erste Nennung über den ganzen Text,
    /// blockweise bekäme jeder Absatz sein eigenes Badge.
    private var blocks: [AnswerBlock] {
        questionAnswerBlocks(questionPersonBadgeMarkdown(text: citationMarkdown, people: people))
    }

    private func tableAnalysis(_ ordinal: Int?) -> JSONValue? {
        guard let ordinal, let all = evidence["table_analysis"]?.array, all.indices.contains(ordinal) else { return nil }
        return all[ordinal]
    }

    /// Block index → which table of the answer it is (0, 1, …).
    private static func tableOrdinals(_ blocks: [AnswerBlock]) -> [Int: Int] {
        var out: [Int: Int] = [:]
        for (index, block) in blocks.enumerated() {
            if case .table = block { out[index] = out.count }
        }
        return out
    }

    @ViewBuilder
    private func blockView(_ block: AnswerBlock, tableOrdinal: Int?, last: Bool) -> some View {
        let end = last ? answerCursor() : AttributedString()
        switch block {
        case .table(let lines):
            if let parsed = questionAnswerTable(lines) {
                let plainRows = parsed.rows.map { $0.map(questionTablePlain) }
                let data: [String: JSONValue] = [
                    "spalten": .array(parsed.head.map { .string(questionTablePlain($0)) }),
                    "zeilen": .array(plainRows.map { .array($0.map { .string($0) }) }),
                    // The server's reading aids for this table — dropped by
                    // `ReportTable` while the rows are still arriving.
                    "auswertung": tableAnalysis(tableOrdinal) ?? .null,
                ]
                ReportTableBlock(table: ReportTable(data: data), context: nil) { i, j in
                    styled(parsed.rows[i][j])
                }
                .lineSpacing(2)
                // As wide as its columns need: two columns across an iPad
                // left a hole between year and value.
                .frame(maxWidth: CGFloat(parsed.head.count) * 170 + 60, alignment: .leading)
                if last { Text(end) }
            }
        case .heading(let line):
            Text(styled(line) + end).font(RatsFont.reading(weight: .bold))
        case .subheading(let line):
            Text(styled(line) + end).font(RatsFont.reading(weight: .semibold))
        case .paragraph(let line):
            Text(styled(line) + end)
        case .list(let items):
            VStack(alignment: .leading, spacing: 5) {
                ForEach(Array(items.enumerated()), id: \.offset) { i, item in
                    HStack(alignment: .top, spacing: 8) {
                        Circle()
                            .fill(RatsColor.primary.opacity(0.55))
                            .frame(width: 4, height: 4)
                            .padding(.top, 8)
                        Text(styled(item) + (i == items.count - 1 ? end : AttributedString()))
                            .frame(maxWidth: .infinity, alignment: .leading)
                    }
                    .ratsStaggered(0, enabled: cursor)
                }
            }
        }
    }

    /// Luft ÜBER einem Block — Überschriften bekommen mehr, damit der
    /// Abschnitt sichtbar neu ansetzt.
    private func topPadding(_ block: AnswerBlock) -> CGFloat {
        switch block {
        case .heading: return 16
        case .subheading: return 12
        case .table: return 10
        case .list, .paragraph: return 7
        }
    }

    /// Inline-Markdown eines Blocks: Fett, Belege- und Personen-Links.
    ///
    /// `.inlineOnlyPreservingWhitespace` ist Absicht. Der Vorgabewert `.full`
    /// erkennt Blöcke zwar, wirft ihre Grenzen im Ergebnis aber ERSATZLOS
    /// weg — „… vertagt [7].\n\n## Kosten und Finanzierung\n\n**Planungs-
    /// kosten**: …" wurde zu einer einzigen Zeile ohne Leerzeichen zwischen
    /// den Absätzen (Tims Befund 31.08.2026), und die Überschrift stand
    /// unformatiert mittendrin. Geschnitten wird deshalb in
    /// `questionAnswerBlocks`, hier läuft nur noch die Inline-Syntax.
    private func styled(_ markdown: String) -> AttributedString {
        let options = AttributedString.MarkdownParsingOptions(
            interpretedSyntax: .inlineOnlyPreservingWhitespace
        )
        var output = (try? AttributedString(markdown: markdown, options: options))
            ?? AttributedString(markdown)
        for run in output.runs {
            guard let link = run.link, link.scheme == "ratslotse" else { continue }
            output[run.range].foregroundColor = RatsColor.primary
            if link.host == "decision" {
                output[run.range].font = .system(size: 12, weight: .semibold, design: .rounded)
                output[run.range].baselineOffset = 1
            } else if link.host == "person" {
                output[run.range].font = .system(size: 10, weight: .semibold, design: .rounded)
                output[run.range].baselineOffset = 1
                if let person = people.first(where: { $0.slug == link.lastPathComponent }) {
                    output[run.range].foregroundColor = questionPersonBadgeColor(person)
                }
            } else {
                output[run.range].font = RatsFont.body(10, weight: .bold)
            }
        }
        return output
    }

    private var citationMarkdown: String {
        let attachmentNumbers = Set(
            (evidence["attachments"]?.array ?? []).enumerated().map { offset, value in
                value.object?["nr"]?.int ?? offset + 1
            }
        )
        return questionCitationMarkdown(
            text: text,
            sources: sources,
            attachmentNumbers: attachmentNumbers,
            numbering: numbering,
            attachmentLetters: attachmentLetters
        )
    }

    private func attachmentURL(number: Int) -> URL? {
        let rows = evidence["attachments"]?.array?.compactMap(\.object) ?? []
        return ExterneLinks.beleg(rows.first(where: { $0["nr"]?.int == number })?["url"]?.string)
    }
}
