import Foundation
import MapKit
import RatslotseAPI
import Testing
@testable import Ratslotse
@testable import RatslotseFeatures

@MainActor
@Test func appTargetCanBeConstructed() {
    let app = RatslotseApp()
    #expect(String(describing: type(of: app)) == "RatslotseApp")
}

@MainActor
@Test func everyLottiAnimationHasFramesInTheAppBundle() {
    for animation in LottiAnimation.allCases {
        #expect(
            lottiSpriteFramesAreAvailable(animation),
            "Missing frames for \(animation.rawValue)"
        )
    }
    #expect(LottiAnimation.juggling.sourceFrameCount == 12)
}

@Test func lottiAnimationFrameTimingLoopsPredictably() {
    #expect(lottiSpriteFrameIndex(elapsed: 0, frameCount: 12, fps: 12) == 0)
    #expect(lottiSpriteFrameIndex(elapsed: 0.5, frameCount: 12, fps: 12) == 6)
    #expect(lottiSpriteFrameIndex(elapsed: 1, frameCount: 12, fps: 12) == 0)
}

@Test func bundledOldenburgMapIsValidGeoJSON() throws {
    let url = try #require(Bundle.main.url(forResource: "stadtteile-oldenburg", withExtension: "json"))
    let objects = try MKGeoJSONDecoder().decode(Data(contentsOf: url))
    let features = objects.compactMap { $0 as? MKGeoJSONFeature }
    #expect(features.count == 31)
    #expect(features.allSatisfy { !$0.geometry.isEmpty })
}

@Test func districtOptionsDecodeWithAndWithoutTheNewDescription() throws {
    let data = Data(#"""
    {
      "districts": [
        {"place_id":"innenstadt","name":"Innenstadt","kind_label":"Stadtteil","count":12,"description":"Oldenburgs Zentrum."},
        {"place_id":"kreyenbrueck","name":"Kreyenbrück","kind_label":"Stadtteil","count":8}
      ]
    }
    """#.utf8)

    let response = try JSONDecoder().decode(DistrictOptions.self, from: data)

    #expect(response.districts.map(\.name) == ["Innenstadt", "Kreyenbrück"])
    #expect(response.districts[0].description == "Oldenburgs Zentrum.")
    #expect(response.districts[1].description == nil)
}

@Test func councilBrowserCacheSurvivesARelaunch() async throws {
    let directory = FileManager.default.temporaryDirectory
        .appendingPathComponent("ratslotse-council-cache-\(UUID().uuidString)", isDirectory: true)
    defer { try? FileManager.default.removeItem(at: directory) }
    let page = try JSONDecoder().decode(SessionPage.self, from: Data(#"""
    {
      "count": 1,
      "total": 49,
      "sessions": [{
        "ksinr": 8101,
        "committee": "Rat der Stadt",
        "session_date": "2026-08-31",
        "session_time": "18:00",
        "location": "Alte Fleiwa",
        "title": "Rat der Stadt",
        "n_items": 13,
        "my_topic_items": []
      }]
    }
    """#.utf8))

    let writer = CouncilBrowserCache(directory: directory)
    await writer.store(page, for: .sessions)

    // A fresh cache instance models the next app process after a relaunch.
    let reader = CouncilBrowserCache(directory: directory)
    let restored: SessionPage? = await reader.load(.sessions)
    #expect(restored?.total == 49)
    #expect(restored?.sessions.first?.committee == "Rat der Stadt")
    #expect(restored?.sessions.first?.itemCount == 13)
}

@Test func webAnalysisLinksStayInsideTheNativeApp() throws {
    let router = AppRouter()

    #expect(router.route(forPath: "/council?tab=analysis") == .analysis)
    let link = try #require(router.universalLink(for: .analysis))
    #expect(link.absoluteString == "https://ratslotse.de/council?tab=analysis")
}

@MainActor
@Test func onboardingProgressSurvivesARelaunch() throws {
    let suiteName = "de.ratslotse.tests.onboarding.\(UUID().uuidString)"
    let defaults = try #require(UserDefaults(suiteName: suiteName))
    defer { defaults.removePersistentDomain(forName: suiteName) }

    let fresh = AppModel(defaults: defaults)
    #expect(fresh.onboardingStep == 0)
    fresh.beginOnboarding()
    #expect(fresh.onboardingStep == 1)
    #expect(fresh.authPresentation == .register)

    let resumed = AppModel(defaults: defaults)
    #expect(resumed.onboardingStep == 1)
    defaults.set(true, forKey: "ratslotse.onboarding.done")
    let completed = AppModel(defaults: defaults)
    #expect(completed.onboardingStep == nil)
}

@MainActor
@Test func lottiNamesTheLoadedPageNotItsKind() {
    let model = AppModel()
    model.navigation = [.decision(id: 7)]
    #expect(model.currentScreenTitle == "Ein Beschluss")

    model.pageTitles[.decision(id: 7)] = "Haushaltsplan 2026"
    #expect(model.currentScreenTitle == "Haushaltsplan 2026")

    // Der Name gehört zu SEINER Seite: Die nächste fällt auf ihre Gattung
    // zurück, bis sie selbst geladen hat.
    model.navigation.append(.movement(id: 3))
    #expect(model.currentScreenTitle == "Eine Idee aus anderen Städten")
}

@MainActor
@Test func incomingRouteLeavesAnAuxiliaryTabletPage() {
    let model = AppModel()
    model.tabletPage = .saved

    model.handle(route: .tab(.questions))

    #expect(model.tabletPage == nil)
    #expect(model.selectedTab == .questions)
}

/// `/dashboard?lotti=1` landet auf Heute — ganz oben, nicht über einer
/// geschobenen Seite — und hinterlässt die Bitte, die `LottiHost` einlöst.
@MainActor
@Test func assistantRouteOpensTodayAndAsksForLotti() {
    let model = AppModel()
    model.selectedTab = .council
    model.navigation = [.decision(id: 42)]

    model.handle(route: .assistant)

    #expect(model.selectedTab == .today)
    #expect(model.navigation.isEmpty)
    #expect(model.lottiRequested)
    #expect(model.currentExplainScreen == ExplainScreen.from(.tab(.today)))
}

@MainActor
@Test func sharedQuestionRouteIsHandedToTheNativeChat() {
    let model = AppModel()

    model.handle(route: .question(prefill: nil, share: "snapshot-token"))

    #expect(model.selectedTab == .questions)
    #expect(model.questionShareToken == "snapshot-token")
    #expect(model.navigation.isEmpty)
}

@MainActor
@Test func publicShareRouteUsesANativeDestination() {
    let model = AppModel()

    model.handle(route: .sharedAnswer(token: "snapshot-token"))

    #expect(model.navigation == [.sharedAnswer(token: "snapshot-token")])
}

@Test func sharedAnswerSnapshotKeepsEveryPublishedContentBlock() throws {
    let data = Data(#"""
    {
      "question": "Was wurde beschlossen?",
      "answer": "Der Rat hat zugestimmt [42].",
      "created": "2026-08-29T08:15:00",
      "sources": [{"id":42,"title":"Sichere Querung","session_date":"2026-08-28","committee":"Rat","outcome":"accepted"}],
      "debates": [{"speaker":"Anna Beispiel","party":"SPD","excerpt":"Wir stimmen zu."}],
      "press_releases": [{"title":"Mitteilung","url":"https://www.oldenburg.de/presse"}],
      "attachments": [{"nr":1,"label":"Lageplan","url":"https://ratsinfo.oldenburg.de/bi/getfile.asp?id=42"}],
      "parties": [
        {"party":"SPD","stance":"dafür","position":"Zustimmung","unanimous":true},
        {"party":"CDU","stance":"dagegen","position":"Ablehnung","unanimous":false}
      ],
      "chart": {"art":"linie","title":"Kosten","unit":"Mio. €","series":[{"year":2026,"value":2.5}]}
    }
    """#.utf8)

    let snapshot = try JSONDecoder().decode(SharedAnswerSnapshot.self, from: data)

    #expect(snapshot.sources.map(\.id) == [42])
    #expect(snapshot.debates.count == 1)
    #expect(snapshot.press.count == 1)
    #expect(snapshot.attachments.count == 1)
    #expect(snapshot.parties.count == 2)
    #expect(snapshot.evidenceFields["chart"] != nil)
    #expect(snapshot.evidenceFields["parties"]?.array?.count == 2)

    let legacy = try JSONDecoder().decode(
        SharedAnswerSnapshot.self,
        from: Data(#"{"question":"Alt","answer":"Antwort","sources":[]}"#.utf8)
    )
    #expect(legacy.evidenceFields.isEmpty)
}

@MainActor
@Test func appearanceSelectionSurvivesARelaunch() throws {
    let suiteName = "de.ratslotse.tests.appearance.\(UUID().uuidString)"
    let defaults = try #require(UserDefaults(suiteName: suiteName))
    defer { defaults.removePersistentDomain(forName: suiteName) }

    let model = AppModel(defaults: defaults)
    #expect(model.appearance == .system)
    model.setAppearance(.dark)

    let relaunched = AppModel(defaults: defaults)
    #expect(relaunched.appearance == .dark)
}

@MainActor
@Test func offlineAccountSnapshotSurvivesWithoutCopyingTheAccessToken() throws {
    let suiteName = "de.ratslotse.tests.offline-account.\(UUID().uuidString)"
    let defaults = try #require(UserDefaults(suiteName: suiteName))
    defer { defaults.removePersistentDomain(forName: suiteName) }
    let user = try JSONDecoder().decode(User.self, from: Data(#"""
    {
      "id": 17,
      "email": "offline@example.org",
      "role": "user",
      "status": "active",
      "delivery_channel": "push",
      "email_verified": true,
      "apple_linked": false,
      "has_password": true,
      "access_token": "must-stay-in-keychain",
      "display_name": "Offline Test",
      "saves_conversations": 1
    }
    """#.utf8))

    AppModel(defaults: defaults).cacheUserForOffline(user)
    let relaunched = AppModel(defaults: defaults)
    let restored = try #require(relaunched.cachedUserForOffline())

    #expect(restored.id == 17)
    #expect(restored.isActive)
    #expect(restored.displayName == "Offline Test")
    #expect(restored.accessToken == nil)
    let raw = try #require(defaults.data(forKey: "ratslotse.account.offline-user"))
    #expect(!String(decoding: raw, as: UTF8.self).contains("must-stay-in-keychain"))
}

@MainActor
@Test func conversationSavingPreferenceComesFromTheAccount() throws {
    let data = try #require(
        """
        {
          "id": 17,
          "email": "test@example.org",
          "role": "user",
          "status": "active",
          "delivery_channel": "email",
          "email_verified": true,
          "apple_linked": false,
          "has_password": true,
          "access_token": null,
          "display_name": "Test",
          "saves_conversations": 0
        }
        """.data(using: .utf8)
    )
    let user = try JSONDecoder().decode(User.self, from: data)
    let model = AppModel()
    model.session = .active(user)

    #expect(model.conversationSavingPreference == 0)
}

@MainActor
@Test func conversationSavingChoiceUsesTheAccountEndpoint() async throws {
    let configuration = URLSessionConfiguration.ephemeral
    configuration.protocolClasses = [ConversationSettingURLProtocol.self]
    let api = APIClient(
        baseURL: try #require(URL(string: "https://native-test.ratslotse.invalid")),
        session: URLSession(configuration: configuration)
    )
    let model = AppModel(api: api)
    ConversationSettingURLProtocol.lastRequest = nil
    ConversationSettingURLProtocol.lastRequestBody = nil

    try await model.setConversationSaving(true)

    #expect(model.conversationSavingPreference == 1)
    #expect(ConversationSettingURLProtocol.lastRequest?.url?.path == "/api/council/conversations/setting")
    #expect(ConversationSettingURLProtocol.lastRequest?.httpMethod == "POST")
    let body = try #require(ConversationSettingURLProtocol.lastRequestBody)
    #expect(try JSONDecoder().decode(ConversationSettingRequest.self, from: body).an)
}

@MainActor
@Test func activeConversationIsScopedToTheSignedInAccount() async throws {
    let suiteName = "de.ratslotse.tests.conversation.\(UUID().uuidString)"
    let defaults = try #require(UserDefaults(suiteName: suiteName))
    defer { defaults.removePersistentDomain(forName: suiteName) }
    let userData = try #require(
        #"{"id":17,"email":"chat@example.org","role":"user","status":"pending","delivery_channel":"email","email_verified":false,"apple_linked":false,"has_password":true,"access_token":null,"display_name":"Chat Test","saves_conversations":1}"#.data(using: .utf8)
    )
    let user = try JSONDecoder().decode(User.self, from: userData)

    let first = AppModel(defaults: defaults)
    first.session = .pending(user)
    first.setActiveConversationID(812)

    let relaunched = AppModel(defaults: defaults)
    try await relaunched.adopt(user: user)
    #expect(relaunched.activeConversationID == 812)

    let disabledData = try #require(
        #"{"id":17,"email":"chat@example.org","role":"user","status":"pending","delivery_channel":"email","email_verified":false,"apple_linked":false,"has_password":true,"access_token":null,"display_name":"Chat Test","saves_conversations":0}"#.data(using: .utf8)
    )
    let disabledUser = try JSONDecoder().decode(User.self, from: disabledData)
    try await relaunched.adopt(user: disabledUser)
    #expect(relaunched.activeConversationID == nil)

    let cleared = AppModel(defaults: defaults)
    try await cleared.adopt(user: user)
    #expect(cleared.activeConversationID == nil)
}

@Test func citedSourcesExcludeUnrelatedSearchHitsAndMapPinsAreDeduplicated() throws {
    let data = Data(
        #"[{"id":20947,"title":"Stadionneubau","committee":"Rat","session_date":"2026-06-01","lat":53.143,"lon":8.214},{"id":42,"title":"Fahrradstraße Haareneschstraße","committee":"Verkehrsausschuss","session_date":"2026-08-20","lat":53.143,"lon":8.214},{"id":43,"title":"Radverkehrsprogramm","committee":"Verkehrsausschuss","session_date":"2026-07-01","lat":53.143,"lon":8.214}]"#.utf8
    )
    let sources = try JSONDecoder().decode([DecisionSummary].self, from: data)
    let index = QuestionCitationIndex(
        text: "Die Fahrradstraße wurde beschlossen [42, 43].",
        sources: sources
    )

    #expect(index.numberByID == [42: 1, 43: 2])
    #expect(index.citedSources.map(\.id) == [42, 43])
    #expect(index.uncitedSources.map(\.id) == [20947])
    #expect(questionMapPins(for: index.citedSources).count == 1)

    let markdown = questionCitationMarkdown(
        text: "Die **Fahrradstraße** ist beschlossen [42].Für diesen Abschnitt gilt Tempo 30 [999].",
        sources: sources
    )
    #expect(markdown.contains("**Fahrradstraße**"))
    #expect(markdown.contains("[①](ratslotse://decision/42). Für"))
    #expect(questionCitationLabel(10) == "⑩")
    #expect(questionCitationLabel(18) == "⑱")
    #expect(questionCitationLabel(21) == "[21]")
    #expect(!markdown.contains("20947"))
    #expect(!markdown.contains("999"))
}

@Test func answerBlocksKeepTheBoundariesTheMarkdownParserSwallows() throws {
    // `AttributedString(markdown:)` erkennt Absätze und Überschriften zwar,
    // wirft ihre Grenzen im Ergebnis aber ersatzlos weg — die Antwort stand
    // als eine Zeile ohne Leerzeichen da (Tims Befund 31.08.2026). Deshalb
    // schneidet die App die Blöcke selbst.
    let blocks = questionAnswerBlocks("""
        Der Aufstellungsbeschluss wurde vertagt [7].

        ## Kosten und Finanzierung

        **Planungskosten**: Der Stadt entstehen Kosten in üblicher Höhe.
        Der Betrag steht noch nicht fest.

        ### Offene Punkte

        - Erschließungskosten offen
        * Sozialquote erneut beraten
        """)

    #expect(blocks.count == 5)
    guard case .paragraph(let intro) = blocks[0] else { Issue.record("Absatz erwartet"); return }
    #expect(intro == "Der Aufstellungsbeschluss wurde vertagt [7].")
    guard case .heading(let head) = blocks[1] else { Issue.record("Kopf erwartet"); return }
    #expect(head == "Kosten und Finanzierung")
    // Zwei Zeilen ohne Leerzeile bleiben EIN Absatz — der Umbruch überlebt,
    // weil je Block nur die Inline-Syntax geparst wird.
    guard case .paragraph(let costs) = blocks[2] else { Issue.record("Absatz erwartet"); return }
    #expect(costs == "**Planungskosten**: Der Stadt entstehen Kosten in üblicher Höhe.\nDer Betrag steht noch nicht fest.")
    guard case .subheading(let sub) = blocks[3] else { Issue.record("Unterkopf erwartet"); return }
    #expect(sub == "Offene Punkte")
    guard case .list(let items) = blocks[4] else { Issue.record("Liste erwartet"); return }
    #expect(items == ["Erschließungskosten offen", "Sozialquote erneut beraten"])

    // Fett am Zeilenanfang ist KEIN Listenpunkt: „*" zählt nur mit
    // Leerzeichen dahinter.
    guard case .paragraph(let bold)? = questionAnswerBlocks("**Einnahmen**: Aus Verkäufen.").first
    else { Issue.record("Absatz erwartet"); return }
    #expect(bold == "**Einnahmen**: Aus Verkäufen.")

    // „#Oldenburg" ist ein Wort, keine Überschrift.
    guard case .paragraph(let hashtag)? = questionAnswerBlocks("#Oldenburg bleibt Thema.").first
    else { Issue.record("Absatz erwartet"); return }
    #expect(hashtag == "#Oldenburg bleibt Thema.")
}

@Test func decisionSummaryUsesTheSharedBackendImportanceScore() throws {
    let data = Data(#"{"id":17,"title":"Haushaltsplan 2026","importance":82}"#.utf8)
    let decision = try JSONDecoder().decode(DecisionSummary.self, from: data)
    #expect(decision.importance == 82)

    let encoded = try JSONEncoder().encode(decision)
    let roundTrip = try JSONDecoder().decode(DecisionSummary.self, from: encoded)
    #expect(roundTrip.importance == 82)
}

@MainActor
@Test func recentlyViewedDecisionsKeepOrderAndDeduplicate() throws {
    let suiteName = "de.ratslotse.tests.recent.\(UUID().uuidString)"
    let defaults = try #require(UserDefaults(suiteName: suiteName))
    defer { defaults.removePersistentDomain(forName: suiteName) }
    let first = try JSONDecoder().decode(
        DecisionSummary.self,
        from: Data(#"{"id":17,"title":"Sichere Schulwege"}"#.utf8)
    )
    let second = try JSONDecoder().decode(
        DecisionSummary.self,
        from: Data(#"{"id":18,"title":"Neue Busspuren"}"#.utf8)
    )

    RecentDecisionStore.track(first, defaults: defaults)
    RecentDecisionStore.track(second, defaults: defaults)
    RecentDecisionStore.track(first, defaults: defaults)

    let loaded = RecentDecisionStore.load(defaults: defaults)
    #expect(loaded.map(\.id) == [17, 18])
}

@Test func decisionDetailKeepsTheWebParityFields() throws {
    let data = Data(#"""
    {
      "decision": {
        "id": 17,
        "title": "Haushaltsplan 2026",
        "simple_summary": "Lotti erklärt den Beschluss.",
        "official_text": "Der amtliche Wortlaut.",
        "parties": ["SPD"],
        "policy_tags": ["Haushalt"],
        "raw_result": "mehrheitlich",
        "protocol_url": "https://example.test/protokoll.pdf"
      },
      "attendance": [{"name":"Erika Beispiel","party":"SPD","role":"member"}],
      "entities": [{"slug":"haushalt-2026","name":"Haushalt 2026"}],
      "present_parties": [],
      "similar": [],
      "plan_image": 44
    }
    """#.utf8)
    let detail = try JSONDecoder().decode(DecisionDetail.self, from: data)

    #expect(detail.decision.simpleSummary == "Lotti erklärt den Beschluss.")
    #expect(detail.decision.officialText == "Der amtliche Wortlaut.")
    #expect(detail.decision.parties == ["SPD"])
    #expect(detail.decision.policyTags == ["Haushalt"])
    #expect(detail.attendance.first?.party == "SPD")
    #expect(detail.entities.first?.slug == "haushalt-2026")
    #expect(detail.planImageID == 44)
}

@Test func personAffiliationChipsFollowDesktopDisambiguationRules() {
    let ulf = QuestionPerson(
        slug: "ulf-prange",
        name: "Ulf Prange",
        vorname: "ulf",
        nachname: "prange",
        art: "council",
        party: "SPD",
        aktiv: true
    )
    let oldUlf = QuestionPerson(
        slug: "ulf-prange-alt",
        name: "Ulf Prange",
        vorname: "ulf",
        nachname: "prange-alt",
        art: "council",
        party: "SPD",
        aktiv: false
    )
    let anna = QuestionPerson(
        slug: "anna-oltmanns",
        name: "Anna Oltmanns",
        vorname: "anna",
        nachname: "oltmanns",
        art: "council",
        party: "Bündnis 90/Die Grünen",
        aktiv: true
    )
    let bernd = QuestionPerson(
        slug: "bernd-oltmanns",
        name: "Bernd Oltmanns",
        vorname: "bernd",
        nachname: "oltmanns",
        art: "blocker",
        party: nil,
        aktiv: false
    )

    let marked = questionPersonBadgeMarkdown(
        text: "Ulf Prange (SPD) sagte es. Prange ergänzte später.",
        people: [ulf, oldUlf]
    )
    #expect(marked.contains("Prange [● SPD](ratslotse://person/ulf-prange) sagte"))
    #expect(marked.components(separatedBy: "ratslotse://person/ulf-prange").count == 2)
    #expect(!marked.contains("(SPD)"))

    let ambiguous = questionPersonBadgeMarkdown(text: "Oltmanns äußerte sich.", people: [anna, bernd])
    #expect(ambiguous == "Oltmanns äußerte sich.")

    let identified = questionPersonBadgeMarkdown(text: "Anna Oltmanns äußerte sich.", people: [anna, bernd])
    #expect(identified.contains("Oltmanns [● Grüne](ratslotse://person/anna-oltmanns)"))
    #expect(questionPersonBadgeLabel(oldUlf) == "ehem.")
}

/// Tims Befund 01.11.2026: „Danke der Nachfrage!" trug das Badge von André
/// Danke. Ein eindeutiger Nachname bekommt es nur noch mit einem Zeichen im
/// Text — dieselbe Regel wie `web/frontend/lib/person-badge.ts`.
@Test func personBadgeNeedsNameSignalForUniqueSurname() {
    let danke = QuestionPerson(
        slug: "andre-danke",
        name: "André Danke",
        vorname: "andré",
        nachname: "danke",
        art: "advisory",
        party: nil,
        aktiv: true
    )
    let streit = QuestionPerson(
        slug: "tim-streit",
        name: "Tim Streit",
        vorname: "tim",
        nachname: "streit",
        art: "city",
        party: nil,
        aktiv: true
    )
    let sprenger = QuestionPerson(
        slug: "robert-sprenger",
        name: "Robert Sprenger",
        vorname: "robert",
        nachname: "sprenger",
        art: "city",
        party: nil,
        aktiv: true
    )
    let people = [danke, streit, sprenger]

    let smallTalk = "Danke der Nachfrage! Laut Protokoll gab es Streit über die Kosten."
    #expect(questionPersonBadgeMarkdown(text: smallTalk, people: people) == smallTalk)

    #expect(questionPersonBadgeMarkdown(text: "Das sagt André Danke.", people: people)
        .contains("Danke [●\u{202F}beratend](ratslotse://person/andre-danke)"))
    #expect(questionPersonBadgeMarkdown(text: "Sprenger sagte, es werde geprüft.", people: people)
        .contains("ratslotse://person/robert-sprenger"))
    #expect(questionPersonBadgeMarkdown(text: "Darauf antwortete Herr Streit.", people: people)
        .contains("ratslotse://person/tim-streit"))
    #expect(questionPersonBadgeMarkdown(text: "Er sagte. Sprenger ist zuständig.", people: people)
        == "Er sagte. Sprenger ist zuständig.")
}

@Test func answerBlocksFollowTheBackend() {
    func content(_ fields: [String: JSONValue]) -> AnswerBlockContent {
        AnswerBlockContent(answer: "", sources: [], fields: fields)
    }
    let speech = JSONValue.array([.object(["speaker": .string("Muster")])])
    let next = JSONValue.array([.object(["date": .string("2026-09-01")])])

    #expect(content(["qtype": .string("thema")]).insights.isEmpty)
    #expect(content(["debates": speech]).insights == [.parties])
    #expect(content(["qtype": .string("person"), "debates": speech]).insights.isEmpty)
    // A chart without a series is none.
    #expect(content(["chart": .object([:])]).insights.isEmpty)

    // The named block stays open. `null` means that none fits — only without
    // the field (older server) the app chooses itself.
    #expect(content(["planning_procedures": next, "debates": speech, "lead_block": .string("parties")]).lead == .parties)
    #expect(content(["planning_procedures": next, "lead_block": .null]).lead == nil)
    #expect(content(["planning_procedures": next]).lead == .outlook)
    #expect(content(["debates": speech]).lead == nil)
    // Named, but not there.
    #expect(content(["planning_procedures": next, "lead_block": .string("timeline")]).lead == nil)
}

/// The fields are read by name from an untyped object: renamed in the backend,
/// the card would silently disappear.
@Test func keyFactsComeFromTheBackendOnce() throws {
    let facts = try JSONDecoder().decode(JSONValue.self, from: Data("""
    {"decision": {"decision_id": 20947, "date": "2026-06-01", "committee": "Rat", "outcome": "accepted",
                  "vote_label": "mehrheitlich", "vote_counts": ["18 Gegenstimmen", "2 Enthaltungen"], "title": "Stadionneubau"},
     "amounts": [{"amount_eur": 57339000.0, "decision_id": 20947, "title": "Stadionneubau"}],
     "latest": {"kind": "press", "date": "2026-10-02", "title": "Neue Arena", "committee": null, "outcome": null,
                "decision_id": null, "url": "https://www.oldenburg.de/presse"},
     "next": {"kind": "announced", "date": "2027-02-22", "title": "Bericht", "committee": "Rat", "outcome": null,
              "decision_id": null, "url": null}}
    """.utf8))
    let source = try JSONDecoder().decode(DecisionSummary.self, from: Data(
        #"{"id": 20947, "title": "Stadionneubau", "amount_eur": 57339000}"#.utf8))
    let timeline = try JSONDecoder().decode(JSONValue.self, from: Data("""
    {"span": "", "count": 2, "stations": [{"date": "2026-06-01", "kind": "decision", "title": "Stadionneubau"},
                                          {"date": "2026-10-02", "kind": "press", "title": "Neue Arena"}]}
    """.utf8))
    func content(_ lead: JSONValue) -> AnswerBlockContent {
        AnswerBlockContent(answer: "Beschlossen [20947].", sources: [source], fields: [
            "qtype": .string("money"), "key_facts": facts, "timeline": timeline, "lead_block": lead,
        ])
    }

    let shown = try #require(content(.null).keyFacts)
    #expect(shown.counts == ["18 Gegenstimmen", "2 Enthaltungen"])
    #expect(shown.amounts.map { AnswerKeyFacts.euro($0.euros) } == ["57,3 Mio. €"])
    #expect(shown.latest?.url != nil)
    #expect(shown.next?.date == "2027-02-22")
    // The only amount already stands in the card.
    #expect(!content(.null).insights.contains(.money))
    // The open timeline shows the press release; the next date it does not know.
    #expect(content(.string("timeline")).keyFacts?.latest == nil)
    #expect(content(.string("timeline")).keyFacts?.next != nil)

    #expect(AnswerKeyFacts.euro(850_000) == "850.000 €")
    #expect(AnswerKeyFacts.euro(2_000_000) == "2 Mio. €")
    #expect(AnswerKeyFacts(.null) == nil)
}

@Test func conversationDatesUseTodayAndYesterday() throws {
    var calendar = Calendar(identifier: .gregorian)
    calendar.timeZone = try #require(TimeZone(identifier: "Europe/Berlin"))
    let parser = ISO8601DateFormatter()
    let now = try #require(parser.date(from: "2026-08-28T12:00:00Z"))

    #expect(conversationDateLabel("2026-08-28T08:30:00", now: now, calendar: calendar) == "Heute")
    #expect(conversationDateLabel("2026-08-27T21:30:00", now: now, calendar: calendar) == "Gestern")
    #expect(conversationDateLabel("2026-08-26T12:00:00", now: now, calendar: calendar) == "26. Aug. 2026")
}

private struct ConversationSettingRequest: Decodable {
    let an: Bool
}

private final class ConversationSettingURLProtocol: URLProtocol {
    static var lastRequest: URLRequest?
    static var lastRequestBody: Data?

    override class func canInit(with request: URLRequest) -> Bool { true }

    override class func canonicalRequest(for request: URLRequest) -> URLRequest { request }

    override func startLoading() {
        Self.lastRequest = request
        Self.lastRequestBody = request.httpBody ?? request.httpBodyStream.flatMap(readAll)
        let response = HTTPURLResponse(
            url: request.url!,
            statusCode: 200,
            httpVersion: nil,
            headerFields: ["Content-Type": "application/json"]
        )!
        client?.urlProtocol(self, didReceive: response, cacheStoragePolicy: .notAllowed)
        client?.urlProtocol(self, didLoad: Data(#"{"saves_conversations":1}"#.utf8))
        client?.urlProtocolDidFinishLoading(self)
    }

    override func stopLoading() {}

    private func readAll(_ stream: InputStream) -> Data? {
        stream.open()
        defer { stream.close() }
        var data = Data()
        var buffer = [UInt8](repeating: 0, count: 1_024)
        while true {
            let count = stream.read(&buffer, maxLength: buffer.count)
            if count < 0 { return nil }
            if count == 0 { return data }
            data.append(contentsOf: buffer[..<count])
        }
    }
}

@MainActor
@Test func nativeFeedbackUsesTheFeedbackEndpoint() async throws {
    let configuration = URLSessionConfiguration.ephemeral
    configuration.protocolClasses = [FeedbackURLProtocol.self]
    let api = APIClient(
        baseURL: try #require(URL(string: "https://native-test.ratslotse.invalid")),
        session: URLSession(configuration: configuration)
    )
    FeedbackURLProtocol.lastRequest = nil
    FeedbackURLProtocol.lastRequestBody = nil

    try await api.sendVoid(
        "/api/feedback",
        body: NativeFeedbackPayload(kind: "bug", message: "Der Knopf reagiert nicht.")
    )

    #expect(FeedbackURLProtocol.lastRequest?.url?.path == "/api/feedback")
    #expect(FeedbackURLProtocol.lastRequest?.httpMethod == "POST")
    let body = try #require(FeedbackURLProtocol.lastRequestBody)
    let payload = try JSONDecoder().decode(NativeFeedbackPayload.self, from: body)
    #expect(payload == NativeFeedbackPayload(kind: "bug", message: "Der Knopf reagiert nicht."))
}

@MainActor
@Test func sharedAnswerReportUsesThePublicModerationEndpoint() async throws {
    let configuration = URLSessionConfiguration.ephemeral
    configuration.protocolClasses = [FeedbackURLProtocol.self]
    let api = APIClient(
        baseURL: try #require(URL(string: "https://native-test.ratslotse.invalid")),
        session: URLSession(configuration: configuration)
    )
    FeedbackURLProtocol.lastRequest = nil
    FeedbackURLProtocol.lastRequestBody = nil

    try await api.sendVoid(
        "/api/council/qa-share/share-token/report",
        body: SharedAnswerReportPayload(reason: "privacy")
    )

    #expect(FeedbackURLProtocol.lastRequest?.url?.path == "/api/council/qa-share/share-token/report")
    #expect(FeedbackURLProtocol.lastRequest?.httpMethod == "POST")
    let body = try #require(FeedbackURLProtocol.lastRequestBody)
    #expect(try JSONDecoder().decode(SharedAnswerReportPayload.self, from: body) ==
        SharedAnswerReportPayload(reason: "privacy"))
}

private final class FeedbackURLProtocol: URLProtocol {
    static var lastRequest: URLRequest?
    static var lastRequestBody: Data?

    override class func canInit(with request: URLRequest) -> Bool { true }

    override class func canonicalRequest(for request: URLRequest) -> URLRequest { request }

    override func startLoading() {
        Self.lastRequest = request
        Self.lastRequestBody = request.httpBody ?? request.httpBodyStream.flatMap(readAll)
        let response = HTTPURLResponse(
            url: request.url!,
            statusCode: 200,
            httpVersion: nil,
            headerFields: ["Content-Type": "application/json"]
        )!
        client?.urlProtocol(self, didReceive: response, cacheStoragePolicy: .notAllowed)
        client?.urlProtocol(self, didLoad: Data(#"{"ok":true}"#.utf8))
        client?.urlProtocolDidFinishLoading(self)
    }

    override func stopLoading() {}

    private func readAll(_ stream: InputStream) -> Data? {
        stream.open()
        defer { stream.close() }
        var data = Data()
        var buffer = [UInt8](repeating: 0, count: 1_024)
        while true {
            let count = stream.read(&buffer, maxLength: buffer.count)
            if count < 0 { return nil }
            if count == 0 { return data }
            data.append(contentsOf: buffer[..<count])
        }
    }
}

@Test func productionPersonProfileDecodesStructuredAffiliation() throws {
    let data = try #require(
        """
        {
          "name": "Tim Ebbeke Harms",
          "party": "Grüne",
          "current_affiliation": {
            "label": "Grüne",
            "kind": "party",
            "parties": ["Grüne"]
          },
          "kind": "council",
          "organisation": null,
          "n_sessions": 136,
          "active_from": "2021-11-22",
          "active_to": "2026-06-16",
          "faction_timeline": [{
            "label": "Grüne", "kind": "party", "parties": ["Grüne"],
            "first": "2021-11-22", "last": "2026-06-16", "n": 136
          }],
          "ris": {
            "kpenr": 17, "name": "Tim Ebbeke Harms", "current_faction": "Grüne",
            "memberships": [{"kgrnr": 2, "committee": "Rat", "role": "Mitglied", "von": "2021-11-01", "bis": null}]
          },
          "committees": [{"committee": "Rat", "n": 39, "chair": true}],
          "recent": [{"ksinr": 4599, "committee": "Kulturausschuss", "session_date": "2026-06-16"}],
          "speeches": [{"kind": "speech", "agenda_item": "TOP 5", "text": "Beitrag", "committee": "Rat", "session_date": "2026-06-16"}],
          "speeches_total": 18,
          "speeches_committees": [{"committee": "Rat", "n": 18}]
        }
        """.data(using: .utf8)
    )

    let profile = try JSONDecoder().decode(PublicPersonProfile.self, from: data)
    #expect(profile.currentAffiliation?.label == "Grüne")
    #expect(profile.currentAffiliation?.kind == "party")
    #expect(profile.nSessions == 136)
    #expect(profile.committees.count == 1)
    #expect(profile.recent.count == 1)
    #expect(profile.factionTimeline.first?.n == 136)
    #expect(profile.ris?.memberships.first?.committee == "Rat")
    #expect(profile.speeches.first?.agendaItem == "TOP 5")
    #expect(profile.speechCount == 18)
}

@Test func administrationPersonProfileDecodesWithoutCouncilMetrics() throws {
    let data = try #require(
        """
        {
          "type": "administration",
          "name": "Jürgen Krogmann",
          "slug": "juergen-krogmann",
          "role": "Oberbürgermeister",
          "aktiv": true,
          "von": "2014",
          "bis": "2026",
          "speeches": [],
          "speeches_total": 0,
          "speeches_committees": []
        }
        """.data(using: .utf8)
    )

    let profile = try JSONDecoder().decode(PublicPersonProfile.self, from: data)
    #expect(profile.type == "administration")
    #expect(profile.roleLabel == "Oberbürgermeister")
    #expect(profile.nSessions == 0)
    #expect(profile.committees.isEmpty)
}

@Test func councilSessionKeepsAgendaCountForNativeCards() throws {
    let data = try #require(
        """
        {
          "ksinr": 8101,
          "committee": "Ausschuss für Allgemeine Angelegenheiten",
          "session_date": "2026-08-31",
          "session_time": "16:00",
          "location": "Kulturzentrum PFL",
          "title": "Ausschuss für Allgemeine Angelegenheiten",
          "n_items": 9,
          "my_topic_items": []
        }
        """.data(using: .utf8)
    )

    let session = try JSONDecoder().decode(CouncilSession.self, from: data)
    #expect(session.itemCount == 9)
    #expect(session.sessionTime == "16:00")
    #expect(session.location == "Kulturzentrum PFL")
}

@Test func personProfileStillDecodesLegacyStringAffiliation() throws {
    let data = try #require(
        """
        {
          "name": "Anne Beispiel",
          "party": null,
          "current_affiliation": "SPD-Fraktion",
          "kind": "council",
          "organisation": null,
          "n_sessions": 1,
          "active_from": null,
          "active_to": null,
          "committees": [],
          "recent": []
        }
        """.data(using: .utf8)
    )

    let profile = try JSONDecoder().decode(PublicPersonProfile.self, from: data)
    #expect(profile.currentAffiliation?.label == "SPD-Fraktion")
}

@Test func nativeQuizCatalogDecodesAllDesktopFilters() throws {
    let data = try #require(
        """
        {
          "electoral_districts": [{
            "key": "3",
            "label": "Wahlbereich 3",
            "districts": ["Eversten", "Bloherfelde"],
            "questions": 27,
            "points": 12
          }],
          "districts": [{
            "key": "Eversten",
            "label": "Eversten",
            "questions": 14,
            "points": 5
          }],
          "topics": [{
            "key": "schulwege",
            "label": "Sichere Schulwege",
            "district": "Kreyenbrück",
            "questions": 9,
            "points": 2
          }],
          "categories": ["history", "places", "people", "council_politics", "estimation"]
        }
        """.data(using: .utf8)
    )

    let catalog = try JSONDecoder().decode(QuizAreas.self, from: data)

    #expect(catalog.electoralDistricts.first?.districts == ["Eversten", "Bloherfelde"])
    #expect(catalog.districts.first?.points == 5)
    #expect(catalog.topics.first?.district == "Kreyenbrück")
    #expect(catalog.categories.count == 5)
}

@Test func nativeOwnQuizCardsDecodeChoiceAndEstimateFields() throws {
    let data = try #require(
        """
        [{
          "id": 41,
          "question": "Wie viele Einwohner hat Oldenburg ungefähr?",
          "options": [],
          "correct_index": 0,
          "district": null,
          "category": "estimation",
          "explanation": "Die Zahl verändert sich laufend.",
          "qtype": "estimate",
          "answer_value": 176000,
          "unit": "Einwohner",
          "range_min": 0,
          "range_max": 350000,
          "practiced": 4,
          "correct_count": 3,
          "created_at": "2026-08-28T12:00:00Z"
        }]
        """.data(using: .utf8)
    )

    let cards = try JSONDecoder().decode([OwnQuizQuestion].self, from: data)
    let card = try #require(cards.first)

    #expect(card.qtype == "estimate")
    #expect(card.answerValue == 176_000)
    #expect(card.rangeMax == 350_000)
    #expect(card.category == "estimation")
}

/// Die Anlagen kommen unter dem Namen, den der SERVER benutzt: `anlagen`.
///
/// Dieser Test stand bis 09/2026 auf `attachments` — und war damit die
/// Bestätigung einer Vermutung, nicht eine Prüfung. Er war aus dem Swift-Modell
/// abgeschrieben, das Modell aus der Luft: Der Endpunkt liefert das Feld seit
/// seiner Einführung (#443) als `anlagen`, die App bekam die Anlagen also nie
/// zu sehen, und dieser grüne Test sagte, alles sei in Ordnung. Genau der Fall,
/// vor dem `tests/CLAUDE.md` warnt — ein Test, der die eigene Attrappe prüft.
///
/// Die Attrappe hier ist deshalb aus `api/openapi.json` (Schema
/// `AgendaItemRow`) abgeschrieben, nicht aus `Models.swift`.
@Test func nativeAgendaItemsDecodeTopAttachmentsAndLegacyPayloads() throws {
    let data = try #require(
        """
        [{
          "item_number": "Ö 7",
          "title": "Sichere Querung an der Cloppenburger Straße",
          "template_number": "26/0412",
          "is_public": 1,
          "summary": "Der Ausschuss berät zwei Varianten.",
          "anlagen": [
            {"label": "Lageplan Querungsstelle", "url": "https://ratsinfo.oldenburg.de/bi/getfile.asp?id=310001"},
            {"label": "Verkehrsgutachten", "url": "https://ratsinfo.oldenburg.de/bi/getfile.asp?id=310002"}
          ]
        }, {
          "item_number": "Ö 8",
          "title": "Mitteilungen",
          "template_number": null,
          "is_public": 1,
          "summary": null
        }]
        """.data(using: .utf8)
    )

    let items = try JSONDecoder().decode([AgendaItem].self, from: data)

    #expect(items.first?.attachments.count == 2)
    #expect(items.first?.attachments.first?.label == "Lageplan Querungsstelle")
    #expect(items.first?.attachments.first?.url.contains("id=310001") == true)
    #expect(items.last?.attachments.isEmpty == true)
}

@Test func nativeSessionDetailDecodesAgendaChangeHistoryAndLegacyResponses() throws {
    let currentData = try #require(
        """
        {
          "ksinr": 42,
          "committee": "Verkehrsausschuss",
          "session_date": "2026-09-03",
          "session_time": "17:00",
          "location": "Alte Fleiwa",
          "agenda_items": [],
          "decisions": [],
          "has_protocol": false,
          "url": "https://ratsinfo.oldenburg.de/bi/si0057.asp?__ksinr=42",
          "agenda_changes": [{
            "changed_at": "2026-08-30T12:15:00+02:00",
            "satz": "Ein TOP wurde ergänzt und eine Anlage aktualisiert.",
            "zeilen": [{
              "art": "new",
              "label": "Ö 7",
              "title": "Sichere Querung an der Cloppenburger Straße",
              "nichtoeffentlich": false,
              "detail": "Neu auf die Tagesordnung gesetzt"
            }, {
              "art": "attachments",
              "label": "Ö 4",
              "title": "Radverkehrskonzept",
              "nichtoeffentlich": 1,
              "detail": "Eine Anlage hinzugefügt",
              "top": "Ö 4",
              "anlagen": [{"label": "Stellungnahme", "url": "https://ratsinfo.oldenburg.de/bi/getfile.asp?id=7&type=do"}]
            }]
          }]
        }
        """.data(using: .utf8)
    )
    let legacyData = try #require(
        """
        {
          "ksinr": 43,
          "committee": "Rat",
          "session_date": "2026-09-07",
          "agenda_items": [],
          "decisions": [],
          "has_protocol": false
        }
        """.data(using: .utf8)
    )

    let current = try JSONDecoder().decode(SessionDetail.self, from: currentData)
    let legacy = try JSONDecoder().decode(SessionDetail.self, from: legacyData)

    #expect(current.agendaChanges?.count == 1)
    #expect(current.agendaChanges?.first?.lines.count == 2)
    #expect(current.agendaChanges?.first?.lines.first?.kind == "new")
    #expect(current.agendaChanges?.first?.lines.first?.title == "Sichere Querung an der Cloppenburger Straße")
    #expect(current.agendaChanges?.first?.lines.last?.isNonPublic == true)
    // Where a line leads (since 12/2026); an older server sends neither field.
    #expect(current.agendaChanges?.first?.lines.last?.top == "Ö 4")
    #expect(current.agendaChanges?.first?.lines.last?.attachments.first?.label == "Stellungnahme")
    #expect(current.agendaChanges?.first?.lines.first?.top == nil)
    #expect(current.agendaChanges?.first?.lines.first?.attachments.isEmpty == true)
    #expect(legacy.agendaChanges == nil)
}
