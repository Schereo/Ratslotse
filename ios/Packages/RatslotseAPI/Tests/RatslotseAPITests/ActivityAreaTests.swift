import Foundation
import Testing
@testable import RatslotseAPI

private let router = AppRouter()

/// Every path here is a page pattern the server knows
/// (`kern/activity_areas.py`); a path it does not know is dropped without an
/// error, and the account's day shows no area. Ids and slugs stay on the
/// device.
@Test(arguments: [
    (AppRoute.tab(.today), "/dashboard"),
    (.tab(.questions), "/fragen"),
    (.tab(.council), "/council"),
    (.tab(.topics), "/topics"),
    (.tab(.account), "/account"),
    (.assistant, "/dashboard"),
    (.question(prefill: "Was wird gebaut?", share: nil), "/fragen"),
    (.decision(id: 42), "/council/decision"),
    (.agendaItem(ksinr: 123, item: "Ö 6"), "/council/punkt"),
    (.movement(id: 14), "/council/ideen/bewegung"),
    (.ideas, "/council/ideen"),
    (.sessions(ksinr: nil, tops: []), "/council?tab=sessions"),
    (.sessions(ksinr: 123, tops: ["Ö 6"]), "/council/sitzung"),
    (.followAlong(ksinr: 123, item: "Ö 6"), "/council/sitzung/mitlesen"),
    (.person(slug: "anna-muster"), "/council/person"),
    (.topic(slug: "radverkehr"), "/council/thema"),
    (.place(id: "stadtteil:eversten"), "/council/ort"),
    (.district(id: "kreyenbrueck", project: 94), "/karte"),
    (.quiz(area: "council"), "/quiz"),
    (.subscriptions, "/abos"),
    (.analysis, "/council?tab=analysis"),
    (.saved, "/bookmarks"),
    (.majorities, "/werkzeuge/mehrheiten"),
    (.sessionFolder(ksinr: nil), "/werkzeuge/mappe"),
    (.sessionFolder(ksinr: 123), "/werkzeuge/mappe"),
    (.notes, "/notizen"),
    (.admin, "/admin"),
])
func screensReportTheirPagePattern(route: AppRoute, expected: String) {
    #expect(router.activityPath(for: route) == expected)
}

/// A sheet, a foreign address and the way in are no area.
@Test func screensWithoutAPageReportNothing() throws {
    let foreign = try #require(URL(string: "https://example.org/x"))
    for route in [AppRoute.web(foreign), .noteInvite(id: "a", address: nil, secret: "s"),
                  .verifyEmail(token: "t"), .resetPassword(token: "t"), .sharedAnswer(token: "t")] {
        #expect(router.activityPath(for: route) == nil)
    }
}

@Test(arguments: [
    ("https://ratslotse.de/council/punkt?ksinr=1&top=1&von=n1_tagesordnung", "n1_tagesordnung"),
    ("https://ratslotse.de/dashboard?von=%20n6_woche%20", "n6_woche"),
])
func mailLinksNameTheirKind(input: String, expected: String) throws {
    #expect(router.mailOrigin(of: try #require(URL(string: input))) == expected)
}

@Test(arguments: [
    "https://ratslotse.de/dashboard",
    "https://ratslotse.de/dashboard?von=",
    // The server takes at most 40 characters and would refuse the report.
    "https://ratslotse.de/dashboard?von=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    "https://example.org/dashboard?von=n6_woche",
])
func otherLinksNameNoMail(input: String) throws {
    #expect(router.mailOrigin(of: try #require(URL(string: input))) == nil)
}
