import SwiftUI
import UIKit
import RatslotseAPI
import RatslotseDesign

/// A streamed answer, revealed evenly (`AnswerPacing`) — in "Frag den Rat"
/// (`QuestionsView`) and in Lotti's sheet (`AssistantSheet`), the same way as
/// on the web (`web/frontend/components/strom-text.tsx`).
///
/// It hands its content the visible text and whether the cursor belongs at
/// its end, and reports through `onWriting` whether the text is still growing:
/// while it is, both views hold back what stands under the answer — otherwise
/// the remaining text would push the blocks that just appeared further down.
struct StreamingAnswer<Content: View>: View {
    let text: String
    /// The text is being written in front of the reader (read once, on appear).
    /// A loaded conversation stands there at once.
    let live: Bool
    /// The stream still delivers.
    let running: Bool
    /// Show everything now: stop, error.
    var immediate = false
    var onWriting: (Bool) -> Void = { _ in }
    /// Called whenever more text becomes visible — Lotti's sheet scrolls along.
    var onGrow: () -> Void = {}
    @ViewBuilder let content: (_ visible: String, _ cursor: Bool) -> Content

    @State private var revealer: AnswerRevealer

    init(text: String, live: Bool, running: Bool, immediate: Bool = false,
         onWriting: @escaping (Bool) -> Void = { _ in }, onGrow: @escaping () -> Void = {},
         @ViewBuilder content: @escaping (_ visible: String, _ cursor: Bool) -> Content) {
        self.text = text
        self.live = live
        self.running = running
        self.immediate = immediate
        self.onWriting = onWriting
        self.onGrow = onGrow
        self.content = content
        _revealer = State(initialValue: AnswerRevealer(text: text, live: live))
    }

    var body: some View {
        let writing = running || revealer.shown < (text as NSString).length
        content(AnswerPacing.safePrefix(text, upTo: revealer.shown, finished: !running), writing)
            .task(id: TaskKey(text: text, running: running, immediate: immediate)) {
                revealer.receive(text, running: running, immediate: immediate)
                var last = ContinuousClock.now
                while !Task.isCancelled, revealer.shown < (text as NSString).length {
                    try? await Task.sleep(for: .milliseconds(16))
                    let now = ContinuousClock.now
                    let dt = min((now - last) / .milliseconds(1), 100) / 1000
                    last = now
                    if revealer.step(text, running: running, seconds: dt) { onGrow() }
                }
            }
            .onChange(of: writing, initial: true) { _, now in onWriting(now) }
            // Replaced mid-writing (a new round in the same place): without
            // this the turn would stay "busy" for good.
            .onDisappear { onWriting(false) }
    }

    private struct TaskKey: Equatable {
        let text: String
        let running: Bool
        let immediate: Bool
    }
}

/// The state behind `StreamingAnswer`: how far the text is revealed and how
/// fast it arrives. Only `shown` is observed, and it only changes when the
/// visible cut changes — one redraw per new word, not per frame.
@MainActor @Observable
final class AnswerRevealer {
    private(set) var shown: Int
    @ObservationIgnored private var position: Double
    @ObservationIgnored private var everRunning = false
    @ObservationIgnored private var inflowStart: (time: ContinuousClock.Instant, length: Int)?
    @ObservationIgnored private var previous: String

    init(text: String, live: Bool) {
        let start = live ? 0 : (text as NSString).length
        shown = start
        position = Double(start)
        previous = text
    }

    /// A new state of the stream. A text that grows without any stream ever
    /// running (a loaded answer), a stop or an error, and an app in the
    /// background show everything at once — revealing what nobody sees would
    /// only hold back the blocks under the answer.
    func receive(_ text: String, running: Bool, immediate: Bool) {
        if running { everRunning = true }
        let old = previous as NSString
        let new = text as NSString
        if !text.hasPrefix(previous) {
            // Restarted (`replace`): continue from the common beginning.
            var i = 0
            while i < old.length, i < new.length, old.character(at: i) == new.character(at: i) { i += 1 }
            position = min(position, Double(i))
            inflowStart = nil
        }
        if new.length > old.length, inflowStart == nil {
            inflowStart = (ContinuousClock.now, old.length)
        }
        previous = text
        let hidden = UIApplication.shared.applicationState == .background
        if immediate || hidden || (!everRunning && !running) {
            position = Double(new.length)
        }
        shown = Int(position)
    }

    /// One frame. Returns whether more text became visible.
    func step(_ text: String, running: Bool, seconds: Double) -> Bool {
        let length = (text as NSString).length
        var inflow = 0.0
        if let start = inflowStart {
            let elapsed = (ContinuousClock.now - start.time) / .milliseconds(1) / 1000
            inflow = Double(length - start.length) / max(elapsed, AnswerPacing.rampSeconds)
        }
        let before = AnswerPacing.safePrefix(text, upTo: Int(position), finished: !running)
        position = min(Double(length), position + AnswerPacing.speed(
            backlog: Double(length) - position, inflow: inflow, running: running) * seconds)
        let after = AnswerPacing.safePrefix(text, upTo: Int(position), finished: !running)
        if after != before || Int(position) >= length {
            shown = Int(position)
            return after != before
        }
        return false
    }
}

/// The cursor at the end of the last line, as on the web: as high as the
/// type, in the primary colour.
func answerCursor() -> AttributedString {
    var cursor = AttributedString("\u{2009}\u{258D}")
    cursor.foregroundColor = RatsColor.primary
    return cursor
}
