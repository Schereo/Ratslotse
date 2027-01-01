import Foundation
import Testing
@testable import RatslotseAPI

/// The same table as on the web (`lib/mitlesen.test.ts`): following the
/// broadcast wrongly would take someone's item away while they write.
private let plan = FollowAlong(course: SessionCourse(
    stages: [
        .init(kind: "start", name: "Zum Start", nameMedium: nil, nameShort: nil, subtitle: nil, range: "Ö 1 – Ö 4", count: 4,
              cells: [.init(label: "Ö 1–3", title: "Formalien", items: ["Ö 1", "Ö 2", "Ö 3"]),
                      .init(label: "Ö 4", title: nil, items: ["Ö 4"])]),
        .init(kind: "section", name: "Beschlüsse", nameMedium: nil, nameShort: nil, subtitle: nil, range: "Ö 5 – Ö 8", count: 4,
              cells: ["Ö 5", "Ö 6", "Ö 7", "Ö 8"].map { .init(label: $0, title: nil, items: [$0]) }),
        .init(kind: "closed", name: "Nichtöffentlicher Teil", nameMedium: nil, nameShort: nil, subtitle: nil, range: "N 9 – N 10",
              count: 2, cells: [.init(label: "N 9–10", title: nil, items: [])]),
    ]))

@Test func stepsAreTheBuoys() {
    #expect(plan.steps.map(\.label) == ["Ö 1–3", "Ö 4", "Ö 5", "Ö 6", "Ö 7", "Ö 8", "N 9–10"])
    #expect(plan.steps.last?.isClosed == true)
    #expect(plan.index(of: "Ö 2") == 0)
    #expect(plan.steps[0].item == nil)
}

@Test func followsTheBroadcastUntilOnePagesOn() {
    let start = plan.place(.init(), broadcast: "Ö 6", over: false)
    #expect(start == .init(index: 3, source: .broadcast, broadcastIndex: 3))

    let away = plan.move(to: 5, from: start)
    #expect(away == .init(active: "Ö 8", follow: false))
    #expect(plan.place(away, broadcast: "Ö 7", over: false) == .init(index: 5, source: .paused, broadcastIndex: 4))

    let paused = plan.place(away, broadcast: "Ö 7", over: false)
    #expect(plan.move(to: 4, from: paused) == .init(active: "Ö 7", follow: true))
}

/// The broadcast falls silent or ends: one stays at the item it was at.
@Test func staysWhenTheBroadcastEnds() throws {
    let place = plan.place(.init(), broadcast: "Ö 6", over: false)
    let kept = try #require(plan.followed(place))
    #expect(plan.place(kept, broadcast: nil, over: false) == .init(index: 3, source: .own, broadcastIndex: nil))
    #expect(plan.place(kept, broadcast: "Ö 8", over: true) == .init(index: 3, source: .over, broadcastIndex: nil))
}
