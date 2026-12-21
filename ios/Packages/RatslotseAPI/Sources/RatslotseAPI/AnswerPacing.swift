import Foundation

/// Reveals a streamed answer evenly instead of in bursts — the same rules as
/// the web (`web/frontend/lib/glatter-text.ts`), so the app writes the way
/// "Frag den Rat" and Lotti's window do there.
///
/// **Why.** The model does not deliver word by word but in bursts: measured on
/// 21.12.2026 (GPT-6 Luna via OpenRouter) 50–260 characters at once, then
/// 100–350 ms of nothing. Appending each burst as it comes shows half a
/// sentence, a pause, another half sentence — the answer "stumbles in" (Tim).
/// On top, half markup flashed up (`**FDP` with asterisks, `[12` before the
/// citation chip, half a table row) and a moment later became something else.
///
/// **How.** `speed` reveals at a little under the mean inflow and catches up
/// when the backlog grows; `safePrefix` shows only up to the last word
/// boundary and markup only once it is complete. Once the stream has ended
/// the rest runs out quickly, and the finished text always comes back whole.
///
/// Offsets are UTF-16 units (`NSString`), like the regular expressions here.
/// Cuts only ever land on whitespace or before an ASCII marker, never inside
/// a surrogate pair.
public enum AnswerPacing {
    /// Never slower than this (characters per second) — otherwise the start crawls.
    public static let minimumSpeed = 80.0
    /// How far the display may trail what arrived while the stream runs.
    public static let trailingSeconds = 0.45
    /// After the end: the rest is (nearly) there within this time.
    public static let drainSeconds = 0.25
    /// The mean inflow is computed over at least this span — the first burst alone would be "infinite".
    public static let rampSeconds = 0.5
    /// Share of the mean inflow revealed at least. Just below the mean on
    /// purpose: revealing exactly at the mean catches up with the stream
    /// before each longer pause of the model and then stands still (simulated
    /// on the bursts of 21.12.: up to 150 ms). At 85 % a cushion of about a
    /// third of a second bridges the pauses (longest gap 50 ms).
    public static let inflowShare = 0.85
    /// Markup that stays open longer than this is probably none — show it.
    public static let holdLimit = 200

    /// Characters per second for the next step.
    public static func speed(backlog: Double, inflow: Double, running: Bool) -> Double {
        max(minimumSpeed, inflowShare * inflow, backlog / (running ? trailingSeconds : drainSeconds))
    }

    /// The part of `text[0, upTo)` that may be shown now.
    ///
    /// While something is outstanding (`finished` false or `upTo` before the
    /// end) it ends at a word boundary and before any markup whose end is
    /// still missing: `**bold`, `*italic`, a citation `[12` or `[A3`, a table
    /// row without its line end, and a line that so far is only `#`, `-` or
    /// `|`. When everything is there the text comes back unchanged.
    public static func safePrefix(_ text: String, upTo: Int, finished: Bool) -> String {
        let ns = text as NSString
        let length = ns.length
        if upTo >= length && finished { return text }
        var end = max(0, min(upTo, length))

        // Word boundary: a word not yet followed by whitespace may go on.
        if end > 0 && !(end < length && isWhitespace(ns.character(at: end))) {
            var i = end - 1
            while i >= 0 && !isWhitespace(ns.character(at: i)) { i -= 1 }
            end = max(i, 0)
        }

        let blockStart: Int = {
            let r = ns.range(of: "\n\n", options: .backwards, range: NSRange(location: 0, length: end))
            if r.location == NSNotFound { return 0 }
            var s = NSMaxRange(r)
            while s < end && ns.character(at: s) == 0x0A { s += 1 }
            return s
        }()
        let block = ns.substring(with: NSRange(location: blockStart, length: end - blockStart)) as NSString

        // Bold: an odd number of `**` in the paragraph means the last one is open.
        let boldCount = block.components(separatedBy: "**").count - 1
        if boldCount % 2 == 1 {
            let i = block.range(of: "**", options: .backwards).location
            if block.length - i <= holdLimit { end = blockStart + i }
        }
        // Italic: only in the last line, like the web renderer (`lib/kursiv.ts`).
        let lineStart = lineStartBefore(ns, end)
        if let italic = openItalic(ns.substring(with: NSRange(location: lineStart, length: end - lineStart))),
           end - (lineStart + italic) <= holdLimit {
            end = lineStart + italic
        }
        // Citation: `[` followed by a digit or `A` (or nothing yet) and no `]`.
        if end > 0 {
            let bracket = ns.range(of: "[", options: .backwards, range: NSRange(location: 0, length: end)).location
            if bracket != NSNotFound, bracket >= blockStart, end - bracket <= holdLimit,
               ns.range(of: "]", options: [], range: NSRange(location: bracket, length: end - bracket)).location == NSNotFound {
                let next = bracket + 1 < end ? ns.character(at: bracket + 1) : nil
                if next == nil || isDigit(next!) || next! == 0x41 /* A */ { end = bracket }
            }
        }
        // Line start: a table row only with its line end; a heading or list
        // marker only with its first word.
        let line = lineStartBefore(ns, end)
        let rest = ns.substring(with: NSRange(location: line, length: end - line))
        let lineComplete = (end < length && ns.character(at: end) == 0x0A) || (finished && end >= length)
        let trimmed = rest.trimmingCharacters(in: .whitespaces)
        if (trimmed.hasPrefix("|") && !lineComplete)
            || rest.range(of: #"^\s*(#{1,6}|[-*]|\|)?\s*$"#, options: .regularExpression) != nil {
            end = line
        }
        var out = ns.substring(to: end)
        while let last = out.unicodeScalars.last, CharacterSet.whitespacesAndNewlines.contains(last) {
            out.unicodeScalars.removeLast()
        }
        return out
    }

    /// Where an `*italic` starts whose closing star is still missing — or nil.
    /// The same rule as the web (`offenesKursiv`): append the missing star on
    /// trial; if it closes an italic run, that run was open.
    static func openItalic(_ line: String) -> Int? {
        var probe = line
        while let last = probe.unicodeScalars.last, CharacterSet.whitespacesAndNewlines.contains(last) {
            probe.unicodeScalars.removeLast()
        }
        let candidate = (probe + "*") as NSString
        let probeLength = (probe as NSString).length
        var start: Int?
        for match in italicPattern.matches(in: candidate as String, range: NSRange(location: 0, length: candidate.length)) {
            if NSMaxRange(match.range) == probeLength + 1 {
                start = match.range.location + match.range(at: 1).length
            }
        }
        return start
    }

    /// The web's rule (`lib/kursiv.ts`): the opening star at the start or after
    /// a non-word character, the closing one before a non-word character or
    /// the end, no space directly inside.
    private static let italicPattern = try! NSRegularExpression(
        pattern: #"(^|[^\p{L}\p{N}*])\*(?=\S)([^*\n]*?\S)\*(?=$|[^\p{L}\p{N}*])"#
    )

    private static func lineStartBefore(_ ns: NSString, _ end: Int) -> Int {
        guard end > 0 else { return 0 }
        let r = ns.range(of: "\n", options: .backwards, range: NSRange(location: 0, length: end))
        return r.location == NSNotFound ? 0 : r.location + 1
    }

    private static func isWhitespace(_ c: unichar) -> Bool {
        c == 0x20 || c == 0x0A || c == 0x09 || c == 0x0D || c == 0xA0
    }

    private static func isDigit(_ c: unichar) -> Bool { c >= 0x30 && c <= 0x39 }
}
