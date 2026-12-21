import Foundation
import Testing
@testable import RatslotseAPI

/// The same promises as the web (`web/frontend/lib/glatter-text.test.ts`):
/// nothing is lost, nothing is invented, half markup stays back.
private let answer = [
    "Der Rat hat den **Bebauungsplan 123** am 12. Mai beschlossen [4711, 4712].",
    "",
    "## Abstimmung",
    "",
    "- **SPD** und *Grüne* dafür [4711]",
    "- CDU dagegen [A2]",
    "",
    "| Jahr | Betrag |",
    "| --- | --- |",
    "| 2025 | 1,2 Mio. € |",
].joined(separator: "\n")

private func streaming(_ s: String) -> String {
    AnswerPacing.safePrefix(s, upTo: (s as NSString).length, finished: false)
}

@Test func finishedTextComesBackWhole() {
    #expect(AnswerPacing.safePrefix(answer, upTo: (answer as NSString).length, finished: true) == answer)
}

@Test func everyPointOfTheStreamShowsOnlyAPrefix() {
    let ns = answer as NSString
    for i in 0...ns.length {
        let part = ns.substring(to: i)
        #expect(answer.hasPrefix(AnswerPacing.safePrefix(part, upTo: i, finished: false)))
    }
}

@Test func halfWordsAndOpenMarkupStayBack() {
    #expect(streaming("Der Rat hat den Bebau") == "Der Rat hat den")
    #expect(streaming("Der Rat hat den **Bebauungsplan ") == "Der Rat hat den")
    #expect(streaming("Er wurde *knapp ") == "Er wurde")
    #expect(streaming("am 12. Mai beschlossen [4711, ") == "am 12. Mai beschlossen")
    #expect(streaming("CDU dagegen [A") == "CDU dagegen")
    #expect(streaming("Vorab:\n\n## ") == "Vorab:")
    #expect(streaming("| Jahr | Betrag |\n| --- | --- |\n| 2025 | 1,2 ") == "| Jahr | Betrag |\n| --- | --- |")
}

@Test func starsAndBracketsThatAreNoMarkupStay() {
    #expect(streaming("alle Mitarbeiter*innen der Stadt ") == "alle Mitarbeiter*innen der Stadt")
    #expect(streaming("das Amt [siehe unten] und ") == "das Amt [siehe unten] und")
}

@Test func speedCatchesUpAndDrainsAfterTheEnd() {
    // Running: at least 85 % of the inflow, the backlog within 0.45 s.
    #expect(AnswerPacing.speed(backlog: 90, inflow: 600, running: true) == 510)
    #expect(AnswerPacing.speed(backlog: 450, inflow: 600, running: true) == 1000)
    // Ended: the rest within a quarter second.
    #expect(AnswerPacing.speed(backlog: 250, inflow: 600, running: false) == 1000)
}
