import Foundation
import Testing
@testable import RatslotseAPI

private func decode<T: Decodable>(_ type: T.Type, _ json: String) throws -> T {
    try JSONDecoder().decode(T.self, from: Data(json.utf8))
}

private func video(_ number: String, _ outcome: String) throws -> SessionVideoResult {
    try decode(SessionVideoResult.self, #"{"item_number":"\#(number)","outcome":"\#(outcome)","vote":null}"#)
}

/// „DZT 1" is an urgent motion, „Ö 1" the quorum: shortened to the same key,
/// the motion's result would hang on the quorum.
@Test func provisionalResultStaysWithItsItem() throws {
    let results = SessionResults(decisions: [], videoResults: [
        try video("DZT 1", "rejected"), try video("8.7", "accepted"), try video("Ö 9.1", "noted"),
    ], hasProtocol: false)

    #expect(results["Ö 1"] == nil)
    #expect(results["DZT 1"]?.outcome == "rejected")
    #expect(results["Ö 8.7"]?.outcome == "accepted")
    #expect(results["Ö 9.1"]?.provisional == true)
    #expect(results.hasProvisional)
}

/// Once the minutes are there, nothing read from the broadcast is shown.
@Test func minutesReplaceTheBroadcast() throws {
    let results = SessionResults(decisions: [], videoResults: [try video("8.7", "accepted")], hasProtocol: true)

    #expect(results["Ö 8.7"] == nil)
    #expect(!results.hasProvisional)
}

/// An answer without `course` (an older server): one stage with the public
/// items; the closed ones are only counted.
@Test func agendaWithoutCourseBecomesOneStage() throws {
    let agenda = try decode([AgendaItem].self, #"""
    [{"item_number":"Ö 1","title":"Feststellung der Beschlussfähigkeit","is_public":1,"anlagen":[]},
     {"item_number":"Ö 2","title":"Radverkehrskonzept","is_public":1,"anlagen":[]},
     {"item_number":"N 3","title":"gesperrte Information","is_public":0,"anlagen":[]}]
    """#)
    let course = SessionCourse(plain: agenda)

    #expect(course.stages.count == 1)
    #expect(course.stages.first?.itemNumbers == ["Ö 1", "Ö 2"])
    #expect(course.publicCount == 2)
    #expect(course.closedCount == 1)
    #expect(course.items["Ö 2"]?.shortTitle == "Radverkehrskonzept")
}
