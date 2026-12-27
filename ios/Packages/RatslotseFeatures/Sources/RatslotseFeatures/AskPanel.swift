import RatslotseAPI
import RatslotseDesign
import SwiftUI

/// The conversation of an `AskPanel`, apart from the panel: where one pages
/// through items („Mitlesen"), the panel goes with its item, and what was
/// asked there waits until one comes back.
@MainActor
@Observable
final class AskConversation {
    var input = ""
    var turns: [QuestionTurn] = []
    var conversationID: Int?
    var streamTask: Task<Void, Never>?
    /// Asked before the choice about storing conversations was made.
    var waiting: (question: String, tapped: Bool)?
    var rateLimitUntil: Date?
    var isTyping = false

    /// Someone is writing or waiting for an answer: the page stays put.
    var isBusy: Bool { isTyping || streamTask != nil }
}

/// „Frag den Rat“ on the page of an agenda item or a decision — the same
/// surface as on the web (`FragTafel` in `components/frag-den-rat-chat.tsx`):
/// a tinted panel with the field first, fitting questions below it and the
/// conversation right here. The question carries the item (`AskScreen`), so
/// the server answers from its documents before it searches the archive.
///
/// One conversation per page. It does not touch the conversation on the
/// question page; stored conversations show up there under „Gespräche“.
struct AskPanel: View {
    let model: AppModel
    /// What the question is about: „zu Ö 6.1 und seinen 5 Unterlagen“.
    let about: String
    let placeholder: String
    let screen: AskScreen
    /// Shown until the server has questions that fit this page.
    let fallbackQuestions: [String]
    var maxSuggestions = 4
    /// Brings a round to the top of the page's scroll view.
    var scroll: (UUID) -> Void = { _ in }

    @State private var talk: AskConversation
    @State private var suggestions: [String] = []
    @State private var people: [QuestionPerson] = []
    @State private var isSavingPreference = false
    @State private var preferenceError: String?
    @FocusState private var focused: Bool

    init(model: AppModel, about: String, placeholder: String, screen: AskScreen, fallbackQuestions: [String],
         maxSuggestions: Int = 4, conversation: AskConversation? = nil, scroll: @escaping (UUID) -> Void = { _ in }) {
        self.model = model
        self.about = about
        self.placeholder = placeholder
        self.screen = screen
        self.fallbackQuestions = fallbackQuestions
        self.maxSuggestions = maxSuggestions
        self.scroll = scroll
        _talk = State(initialValue: conversation ?? AskConversation())
    }

    private var input: String {
        get { talk.input }
        nonmutating set { talk.input = newValue }
    }
    private var turns: [QuestionTurn] {
        get { talk.turns }
        nonmutating set { talk.turns = newValue }
    }
    private var conversationID: Int? {
        get { talk.conversationID }
        nonmutating set { talk.conversationID = newValue }
    }
    private var streamTask: Task<Void, Never>? {
        get { talk.streamTask }
        nonmutating set { talk.streamTask = newValue }
    }
    private var waiting: (question: String, tapped: Bool)? {
        get { talk.waiting }
        nonmutating set { talk.waiting = newValue }
    }
    private var rateLimitUntil: Date? {
        get { talk.rateLimitUntil }
        nonmutating set { talk.rateLimitUntil = newValue }
    }

    private var trimmed: String { input.trimmingCharacters(in: .whitespacesAndNewlines) }
    private var isSending: Bool { streamTask != nil }
    private var canSend: Bool { isSending || trimmed.count >= 4 }

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            VStack(alignment: .leading, spacing: 2) {
                HStack(spacing: 6) {
                    Text("Frag den Rat").font(RatsFont.title(22)).foregroundStyle(RatsColor.text)
                        .accessibilityAddTraits(.isHeader)
                    RatsIcon(.sparkles, size: 14).foregroundStyle(RatsColor.signal)
                        .accessibilityLabel("Antworten entstehen automatisch, prüfe die Quellen")
                }
                Text(about).font(RatsFont.body(14)).foregroundStyle(RatsColor.secondary)
            }

            // Once a conversation runs, the field moves below it: that is
            // where the next question belongs.
            if turns.isEmpty { field }

            if waiting != nil {
                ConversationMemoryConsentCard(
                    isSaving: isSavingPreference, error: preferenceError, choose: savePreference)
            } else if turns.isEmpty {
                QuestionLines(questions: suggestions) { ask($0, tapped: true) }
            }

            ForEach(turns) { turn in
                QuestionTurnView(
                    turn: turn, model: model, people: people,
                    ask: { ask($0, tapped: true) },
                    editQuestion: { input = $0; focused = true },
                    stopResearch: { _ in }, requestPartialResearch: { _ in }, reconnectResearch: { _ in },
                    showsEvidenceInline: true,
                    isLatest: turn.id == turns.last?.id,
                    onPage: true
                )
                .id(turn.id)
                if turn.id != turns.last?.id {
                    Rectangle().fill(RatsColor.boardBorder).frame(height: 1)
                }
            }

            if !turns.isEmpty {
                field
                if let until = rateLimitUntil, until > .now {
                    TimelineView(.periodic(from: .now, by: 1)) { context in
                        Text("Neue Frage in \(max(1, Int(until.timeIntervalSince(context.date).rounded(.up)))) s")
                            .font(RatsFont.body(12)).foregroundStyle(RatsColor.secondary)
                    }
                }
            }
        }
        .padding(16)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(RatsColor.board)
        .clipShape(RoundedRectangle(cornerRadius: 20, style: .continuous))
        .overlay(RoundedRectangle(cornerRadius: 20, style: .continuous).stroke(RatsColor.boardBorder, lineWidth: 1))
        // Not cancelled on `onDisappear`: that also fires when a source is
        // opened, and the answer would be cut off on the way back.
        .task { await loadSuggestions() }
        .onChange(of: focused) { _, now in talk.isTyping = now }
        .onDisappear { talk.isTyping = false }
#if DEBUG
        // A real question without tapping, for the visual check against a
        // local backend (`RATSLOTSE_API_BASE_URL`); several with `|` between.
        .task {
            guard turns.isEmpty, let raw = ratsDebugValue("RATSLOTSE_DEBUG_ASK_HERE") else { return }
            for question in raw.split(separator: "|").map(String.init) {
                while isSending { try? await Task.sleep(for: .milliseconds(300)) }
                ask(question, tapped: false)
            }
        }
#endif
    }

    private var field: some View {
        HStack(spacing: 8) {
            TextField("", text: Bindable(talk).input,
                      prompt: Text(turns.isEmpty ? placeholder : "Nachfragen …").foregroundStyle(RatsColor.muted),
                      axis: .vertical)
                .font(RatsFont.body(16))
                .foregroundStyle(RatsColor.text)
                .lineLimit(1...4)
                .focused($focused)
                .submitLabel(.send)
                .onSubmit(submit)
                .accessibilityLabel(placeholder)
            Button(action: submitOrStop) {
                RatsIcon(isSending ? .square : .arrowUp, size: 15)
                    .foregroundStyle(RatsColor.primaryText)
                    .frame(width: 40, height: 40)
                    .background(RatsColor.primary.opacity(canSend ? 1 : 0.35))
                    .clipShape(RoundedRectangle(cornerRadius: 12, style: .continuous))
            }
            .buttonStyle(RatsPlainButtonStyle())
            .disabled(!canSend)
            .accessibilityLabel(isSending ? "Antwort abbrechen" : "Frage senden")
        }
        .padding(.leading, 14)
        .padding(.trailing, 6)
        .padding(.vertical, 6)
        .background(RatsColor.card)
        .clipShape(RoundedRectangle(cornerRadius: 16, style: .continuous))
        .overlay(
            RoundedRectangle(cornerRadius: 16, style: .continuous)
                .stroke(focused ? RatsColor.primary.opacity(0.5) : RatsColor.boardBorder, lineWidth: 1)
        )
        .animation(RatsMotion.flow, value: focused)
    }

    // MARK: Asking

    private func submit() { ask(input, tapped: false) }

    private func submitOrStop() {
        guard isSending else { return submit() }
        streamTask?.cancel()
        streamTask = nil
        if let last = turns.indices.last {
            turns[last].status = nil
            turns[last].isStreaming = false
            turns[last].stopped = true
        }
    }

    private func ask(_ raw: String, tapped: Bool) {
        let question = raw.trimmingCharacters(in: .whitespacesAndNewlines)
        guard question.count >= 4, !isSending else { return }
        if let rateLimitUntil, rateLimitUntil > .now { return }
        guard model.conversationSavingPreference != nil else {
            waiting = (question, tapped)
            // A tapped question stands in the field while the choice is open.
            input = question
            focused = false
            return
        }
        input = ""
        focused = false
        Task { await model.reportBadgeEvent("frage") }
        // „Noch einmal versuchen“ replaces the failed round.
        turns.removeAll { $0.error != nil && $0.question == question && $0.answer.isEmpty }
        let answered = turns.filter { $0.error == nil && !$0.answer.isEmpty }
        let request = AskRequest(
            question: question,
            history: answered.suffix(4).map {
                AskRound(question: $0.question, answer: $0.answer)
            },
            conversationID: conversationID,
            screen: screen,
            previousAnswer: answered.last.map { String($0.answer.prefix(8000)) },
            fromSuggestion: tapped
        )
        for i in turns.indices { turns[i].suggestions = [] }
        let turn = QuestionTurn(question: question, status: "Unterlagen lesen …", isStreaming: true, isLive: true)
        turns.append(turn)
        let grace = BackgroundGrace(name: "ratslotse.frage-am-punkt")
        streamTask = Task {
            defer {
                streamTask = nil
                grace.end()
                update(turn.id) { $0.isStreaming = false }
            }
            // The new round exists only after this redraw.
            try? await Task.sleep(for: .milliseconds(80))
            scroll(turn.id)
            do {
                let stream = try await model.api.makeStreamingRequest("/api/council/ask", body: request)
                for try await event in model.sse.events(for: stream) {
                    guard !Task.isCancelled, let i = turns.firstIndex(where: { $0.id == turn.id }) else { break }
                    try turns[i].apply(event)
                    if event.type == "done", event.conversationID != nil || event.conversationIsGone {
                        conversationID = event.conversationID
                    }
                }
            } catch is CancellationError {
                // Stopped by the reader; what came so far stands there.
            } catch let error as APIError {
                fail(turn.id, error.message)
                if let retry = error.retryAfter { rateLimitUntil = .now.addingTimeInterval(retry) }
            } catch {
                guard !Task.isCancelled else { return }
                fail(turn.id, "Die Verbindung riss ab.")
            }
        }
    }

    private func update(_ id: UUID, _ change: (inout QuestionTurn) -> Void) {
        guard let i = turns.firstIndex(where: { $0.id == id }) else { return }
        change(&turns[i])
    }

    private func fail(_ id: UUID, _ message: String) {
        update(id) {
            $0.status = nil
            $0.error = message
        }
    }

    // MARK: Loading

    private func loadSuggestions() async {
        guard suggestions.isEmpty else { return }
        suggestions = PageQuestions.mixed([], fallback: fallbackQuestions, max: maxSuggestions)
        async let directory: QuestionPeopleEnvelope? = try? model.api.get("/api/council/people-directory")
        var query: [URLQueryItem] = []
        if let id = screen.refs.decisionID { query.append(URLQueryItem(name: "decision_id", value: String(id))) }
        if let ksinr = screen.refs.ksinr { query.append(URLQueryItem(name: "ksinr", value: String(ksinr))) }
        if let nr = screen.refs.itemNumber { query.append(URLQueryItem(name: "nr", value: nr)) }
        if model.feature("vorschlagsfragen") {
            do {
                let fitting: PageQuestions = try await model.api.get("/api/council/page-questions", query: query)
                suggestions = PageQuestions.mixed(fitting.questions, fallback: fallbackQuestions, max: maxSuggestions)
            } catch {
                // The page's own questions stay.
            }
        }
        people = await directory?.people ?? []
    }

    private func savePreference(_ enabled: Bool) {
        guard !isSavingPreference else { return }
        isSavingPreference = true
        preferenceError = nil
        Task {
            defer { isSavingPreference = false }
            do {
                try await model.setConversationSaving(enabled)
                if let waiting {
                    self.waiting = nil
                    ask(waiting.question, tapped: waiting.tapped)
                }
            } catch {
                preferenceError = "Deine Wahl konnte nicht gespeichert werden. Bitte versuche es noch einmal."
            }
        }
    }
}

/// Whole questions, one per line: a row to scroll sideways would cut them off
/// on a phone.
struct QuestionLines: View {
    let questions: [String]
    let ask: (String) -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            ForEach(questions, id: \.self) { question in
                Button { ask(question) } label: {
                    HStack(alignment: .firstTextBaseline, spacing: 8) {
                        RatsIcon(.cornerDownRight, size: 13)
                        Text(question)
                            .font(RatsFont.body(15, weight: .medium))
                            .multilineTextAlignment(.leading)
                            .frame(maxWidth: .infinity, alignment: .leading)
                    }
                    .foregroundStyle(RatsColor.primary)
                    .padding(.vertical, 10)
                    .frame(minHeight: 44)
                    .contentShape(Rectangle())
                }
                .buttonStyle(RatsPlainButtonStyle())
                if question != questions.last {
                    Rectangle().fill(RatsColor.boardBorder).frame(height: 1).padding(.leading, 21)
                }
            }
        }
    }
}
