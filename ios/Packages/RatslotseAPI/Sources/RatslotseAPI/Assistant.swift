import Foundation

/// Lotti als Assistentin — was die App ihr über den Bildschirm sagt.
///
/// **Warum hier und nicht in `Models.swift`.** Das Gegenstück im Backend ist
/// ein einziger Endpunkt (`POST /api/council/explain`) mit einem eigenen
/// Vertrag (`SSE_ERKLAERUNG`); die Regeln, was mitgehen darf, stehen in
/// `council/assistant.py` und `kern/knowledge.py`. Beisammen ist das
/// nachlesbar, verstreut zwischen zweitausend Zeilen Modellen nicht.
///
/// **Was NICHT mitgeht:** kein Element-Text (die App hat keine
/// `data-erklaer`-Anker und erntet nichts aus der Ansicht), keine Markierung
/// (Textauswahl in SwiftUI-Listen gibt es nicht). Beides ist in v1 bewusst
/// leer — siehe PR 6 im Plan.

/// Die Kennungen aus der Adresse — nie Inhalte.
public struct ExplainRefs: Codable, Sendable, Equatable {
    public var decisionID: Int?
    public var ksinr: Int?
    public var slug: String?
    public var placeID: String?
    public var year: Int?
    public var area: String?
    /// An agenda item of the session `ksinr` („Ö 6.1“) — without it the
    /// server could not tell which of forty items the page shows.
    public var itemNumber: String?

    enum CodingKeys: String, CodingKey {
        case decisionID = "decision_id"
        case ksinr, slug, year, area
        case placeID = "place_id"
        case itemNumber = "item_number"
    }

    public init(decisionID: Int? = nil, ksinr: Int? = nil, slug: String? = nil,
                placeID: String? = nil, year: Int? = nil, area: String? = nil,
                itemNumber: String? = nil) {
        self.decisionID = decisionID
        self.ksinr = ksinr
        self.slug = slug
        self.placeID = placeID
        self.year = year
        self.area = area
        self.itemNumber = itemNumber
    }

    /// Nur die gesetzten Felder gehen über die Leitung: Das Backend prüft
    /// jeden Wert (`ge=1`, Längen), und ein ausdrückliches `null` wäre kein
    /// kürzerer Weg, sondern nur mehr Papier.
    public func encode(to encoder: Encoder) throws {
        var values = encoder.container(keyedBy: CodingKeys.self)
        try values.encodeIfPresent(decisionID, forKey: .decisionID)
        try values.encodeIfPresent(ksinr, forKey: .ksinr)
        try values.encodeIfPresent(slug, forKey: .slug)
        try values.encodeIfPresent(placeID, forKey: .placeID)
        try values.encodeIfPresent(year, forKey: .year)
        try values.encodeIfPresent(area, forKey: .area)
        try values.encodeIfPresent(itemNumber, forKey: .itemNumber)
    }

    public var isEmpty: Bool {
        decisionID == nil && ksinr == nil && slug == nil
            && placeID == nil && year == nil && area == nil && itemNumber == nil
    }
}

/// Der Auftrag an `POST /api/council/explain`.
public struct ExplainRequest: Codable, Sendable {
    public let route: String
    public let pageTitle: String
    public let heading: String
    public let question: String
    public let refs: ExplainRefs
    public let history: [AskRound]
    public let conversationID: Int?

    enum CodingKeys: String, CodingKey {
        case route, heading, question, refs, history
        case pageTitle = "page_title"
        case conversationID = "conversation_id"
    }

    public init(route: String, pageTitle: String = "", heading: String = "",
                question: String = "", refs: ExplainRefs = ExplainRefs(),
                history: [AskRound] = [], conversationID: Int? = nil) {
        self.route = route
        self.pageTitle = pageTitle
        self.heading = heading
        self.question = question
        self.refs = refs
        self.history = history
        self.conversationID = conversationID
    }

    public init(from decoder: Decoder) throws {
        let values = try decoder.container(keyedBy: CodingKeys.self)
        route = try values.decode(String.self, forKey: .route)
        pageTitle = try values.decodeIfPresent(String.self, forKey: .pageTitle) ?? ""
        heading = try values.decodeIfPresent(String.self, forKey: .heading) ?? ""
        question = try values.decodeIfPresent(String.self, forKey: .question) ?? ""
        refs = try values.decodeIfPresent(ExplainRefs.self, forKey: .refs) ?? ExplainRefs()
        history = try values.decodeIfPresent([AskRound].self, forKey: .history) ?? []
        conversationID = try values.decodeIfPresent(Int.self, forKey: .conversationID)
    }

    public func encode(to encoder: Encoder) throws {
        var values = encoder.container(keyedBy: CodingKeys.self)
        try values.encode(route, forKey: .route)
        try values.encode(pageTitle, forKey: .pageTitle)
        try values.encode(heading, forKey: .heading)
        try values.encode(question, forKey: .question)
        try values.encode(refs, forKey: .refs)
        try values.encode(history, forKey: .history)
        // Wie bei der Frage: `null` heißt „neues Gespräch", ein fehlendes
        // Feld hieße „dieser Client speichert gar nicht".
        try values.encode(conversationID, forKey: .conversationID)
    }
}

/// Die Grenzen einer Frage an Lotti — gespiegelt aus `council.assistant`.
///
/// **Warum hier (Release-Prüfung 03.10.2026).** Länger als 300 Zeichen lehnt
/// der Server mit 422 ab, und die App zeigte dann Pydantics englische Meldung
/// („String should have at most 300 characters"); die Frage war weg. Hier
/// und nicht in der Ansicht, weil dieses Paket ohne Simulator testbar ist.
public enum LottiFrage {
    /// `council.assistant.QUESTION_MAX`.
    public static let maxZeichen = 300
    /// Ab so vielen Zeichen zeigt das Feld den Zähler.
    public static let zaehlerAb = 240

    /// „262/300" nahe der Grenze, sonst `nil`.
    public static func zaehler(_ text: String) -> String? {
        text.count >= zaehlerAb ? "\(text.count)/\(maxZeichen)" : nil
    }

    /// Der Text auf die Grenze gekürzt.
    public static func gekuerzt(_ text: String) -> String {
        text.count > maxZeichen ? String(text.prefix(maxZeichen)) : text
    }

    /// Der Satz für einen abgelehnten Aufruf — nie Pydantics Liste. 429 und
    /// 400 bringen ihren Satz vom Server mit; er ist für Menschen geschrieben.
    public static func fehlerText(_ fehler: APIError) -> String {
        if fehler.statusCode == 422 {
            return "Deine Frage ist zu lang — höchstens \(maxZeichen) Zeichen. "
                + "Sie steht wieder im Eingabefeld."
        }
        return fehler.message
    }
}

/// Der Schluss-Rahmen des Erklär-Stroms (`type = "done"`).
///
/// Handgeschrieben gegen `SSE_ERKLAERUNG`; `scripts/ios_vertrag.py` kommt an
/// einen SSE-Strom nicht heran, deshalb steht die Probe in den Tests des
/// Pakets (`AssistantTests`).
public struct ExplainDone: Codable, Sendable, Equatable {
    /// `deterministic` für die Wege ohne Modell, sonst `explain`.
    public let mode: String
    /// `ratsfrage`, wenn die Frage ins Beschluss-Archiv gehört — sonst nil.
    public let next: String?
    public let glossary: [String]
    public let conversationID: Int?

    enum CodingKeys: String, CodingKey {
        case mode, next, glossary
        case conversationID = "conversation_id"
    }

    public init(mode: String, next: String? = nil, glossary: [String] = [],
                conversationID: Int? = nil) {
        self.mode = mode
        self.next = next
        self.glossary = glossary
        self.conversationID = conversationID
    }

    public init(from decoder: Decoder) throws {
        let values = try decoder.container(keyedBy: CodingKeys.self)
        // Jedes Feld gehärtet: Ein Schluss-Rahmen, der am fehlenden `mode`
        // scheitert, nähme der Antwort ihr Ende — der Text stünde da, und das
        // Fenster drehte weiter an der Tipp-Anzeige.
        mode = try values.decodeIfPresent(String.self, forKey: .mode) ?? "explain"
        next = try values.decodeIfPresent(String.self, forKey: .next)
        glossary = try values.decodeIfPresent([String].self, forKey: .glossary) ?? []
        conversationID = try values.decodeIfPresent(Int.self, forKey: .conversationID)
    }

    /// Gehört die Frage ins Ratsarchiv? Dann bietet das Fenster den Weg an.
    public var leadsToCouncilQuestion: Bool { next == "ratsfrage" }
}

/// The two curated starter questions for an empty Lotti chat
/// (`GET /api/council/assistant/starters?route=`). No model call on the
/// server — the questions live in `kern/knowledge.py`, so web and app show
/// the same ones. A page without starters (or without the permission for
/// it) answers with an empty list, never with an error.
public struct AssistantStarters: Decodable, Sendable, Equatable {
    public let starters: [String]

    public init(starters: [String]) {
        self.starters = starters
    }
}

// MARK: - Der Bildschirm als Web-Route

/// Was die App gerade zeigt, in der Sprache des Backends.
///
/// **Keine zweite Tabelle.** Welche Web-Adresse zu einem Screen gehört, weiß
/// `AppRouter.universalLink(for:)` bereits — dieselbe Abbildung, die das
/// Teilen benutzt. Hier wird sie nur zerlegt: Pfad (plus `tab`, das
/// `kern/knowledge.py` als Teil der Route führt) und die Kennungen. Eine
/// eigene Liste liefe binnen eines Releases auseinander, und zwar lautlos.
public struct ExplainScreen: Sendable, Equatable {
    public let route: String
    public let refs: ExplainRefs
    public let heading: String

    public init(route: String, refs: ExplainRefs = ExplainRefs(), heading: String = "") {
        self.route = route
        self.refs = refs
        self.heading = heading
    }

    /// Der Bildschirm zu einer App-Route — nil, wenn es zu ihr keine
    /// erklärbare Seite gibt (Konto, Admin, eine fremde Web-Adresse).
    public static func from(_ route: AppRoute, heading: String = "",
                            router: AppRouter = AppRouter()) -> ExplainScreen? {
        switch route {
        // Dieselbe Sperre wie im Web (`kern/knowledge.OHNE_ERKLAERUNG`):
        // Dort stehen eigene Kontodaten, die nicht in einen Prompt gehören.
        // Eine Einladung trägt im Anker das Geheimnis zur Notiz — nie in
        // einen Prompt.
        case .tab(.account), .admin, .web, .noteInvite, .notes:
            return nil
        default:
            break
        }
        guard let url = router.universalLink(for: route),
              let parts = URLComponents(url: url, resolvingAgainstBaseURL: false)
        else { return nil }

        func query(_ name: String) -> String? {
            parts.queryItems?.first(where: { $0.name == name })?.value
        }

        var pfad = parts.path
        // `/council?tab=…` sind im Backend eigene Seiten mit eigenem Wissen —
        // die Liste der Beschlüsse erklärt etwas anderes als die Auswertung.
        if pfad == "/council", let tab = query("tab") { pfad = "/council?tab=\(tab)" }

        var refs = ExplainRefs()
        refs.decisionID = query("id").flatMap(Int.init)
        refs.ksinr = query("ksinr").flatMap(Int.init)
        refs.slug = query("slug")
        // Auf `/council/ort` ist `id` ein Kürzel, kein Zähler — dieselbe
        // Falle wie im Web (`refsAus` in `lib/assistentin.ts`).
        if pfad == "/council/ort" {
            refs.placeID = query("id")
            refs.decisionID = nil
        }
        // Wie die Kartenseite ihre Kennung nennt, steht in `universalLink` —
        // hier wird es nicht ein zweites Mal getippt. (Es ist auch das
        // einzige deutsche Wort in dieser Abbildung; `pruefe_alte_werte.py`
        // sähe es sonst ohne seinen Zusammenhang.)
        if pfad == "/karte" { refs.placeID = parts.queryItems?.first?.value }
        refs.area = query("area")
        return ExplainScreen(route: pfad, refs: refs, heading: heading)
    }
}

// MARK: - Wo Lotti von selbst anklopfen darf

extension ExplainScreen {
    /// Die Screens, auf denen der Anstupser erscheinen darf.
    ///
    /// **Die dritte Kopie derselben Liste** — nach `kern/knowledge.py`
    /// (`PageKnowledge.nudge`, die Wahrheit) und
    /// `web/frontend/lib/anstupser-seiten.ts`. Ein Abruf nur für die Frage
    /// „darf ich hier?" wäre ein Netzaufruf je Screen für eine Antwort, die
    /// sich nie ändert; der Anstupser entscheidet ja gerade, BEVOR irgendein
    /// Endpunkt gerufen wird.
    ///
    /// Auseinanderlaufen kann sie trotzdem nicht:
    /// `tests/test_anstupser_seiten.py` hält alle drei gegeneinander.
    public static let nudgeRoutes: Set<String> = [
        "/council/decision",
        "/council/ideen",
        "/council/ideen/bewegung",
        "/council/ort",
        "/council/person",
        "/council/sitzung",
        "/council/thema",
        "/council?tab=analysis",
        "/council?tab=decisions",
        "/council?tab=sessions",
        "/council?tab=themen",
        "/haushalt",
        "/haushalt/bereich",
        "/haushalt/einnahmen",
        "/haushalt/investitionen",
        "/haushalt/konzern",
        "/haushalt/mitreden",
        "/haushalt/personal",
        "/haushalt/pflicht",
        "/haushalt/plan-ist",
        "/haushalt/produkte",
        "/haushalt/pruefung",
        "/haushalt/schulden",
        "/haushalt/steuer",
        "/haushalt/vergleich",
        "/karte",
    ]

    /// Darf auf diesem Screen angeklopft werden?
    public var allowsNudge: Bool { Self.nudgeRoutes.contains(route) }
}

// MARK: - Wo der Knopf steht

/// Wo Lottis Knopf steht und wie viel Platz eine Seite für ihn frei hält —
/// ohne Oberfläche, damit es ohne Simulator geprüft werden kann.
///
/// **Der Knopf gehört über den Stapel, nicht in die Tab-Ansicht.** Bis 10/2026
/// hing er an der Wurzel des Navigations-Stapels. Jede geschobene Seite —
/// Beschluss, Sitzung, Person, Thema, Ort, Bewegung, Mein Viertel — legte
/// sich darüber, und Lotti war genau dort unerreichbar, wo es am meisten zu
/// erklären gibt (gefunden beim Drehen der Clips für 3.0.0). Seitdem liegt er
/// über dem Stapel; diese Regeln sagen, wo genau.
public enum LottiPlacement {
    /// Wie viel Platz eine Seite unten frei hält, damit ihr letzter Eintrag
    /// nicht unter dem Knopf liegt.
    public static let pageInset: Double = 58

    /// Abstand des Knopfs zum unteren Rand.
    ///
    /// Die Tab-Leiste steht nur auf der Wurzel; eine geschobene Seite
    /// verdeckt sie. Ein Knopf, der über einer Leiste schwebt, die es nicht
    /// gibt, stünde mitten im Inhalt. Bei offener Tastatur ist die Leiste
    /// ohnehin weggeräumt.
    ///
    /// `pageBarHeight`: a pushed page with a bar of its own at the bottom
    /// („Mitlesen") — the button floats above that one.
    public static func bottomClearance(stackDepth: Int, tabBarHeight: Double, pageBarHeight: Double = 0,
                                       keyboardVisible: Bool) -> Double {
        guard !keyboardVisible else { return 0 }
        return stackDepth == 0 ? tabBarHeight : pageBarHeight
    }

    /// Steht der schwebende Knopf auf diesem Screen?
    ///
    /// Überall, wo Lotti etwas erklären kann — außer in „Frag den Rat“ (Tims
    /// Befund 04.12.2026): Dort schwebte er zwischen Eingabefeld und
    /// Tab-Leiste über dem Gespräch, auf der einen Seite, die selbst schon
    /// das Fragen ist. Eine Seite, die aus dem Gespräch geschoben wird (ein
    /// Beschluss), hat ihre eigene Route und behält ihn. Wer Lotti dort
    /// trotzdem will, bekommt sie über einen Link (`LottiRequest`) — der
    /// Bildschirm bleibt erklärbar, nur der Knopf und sein Anklopfen fehlen.
    public static func showsButton(on screen: ExplainScreen?) -> Bool {
        guard let screen else { return false }
        return screen.route != "/fragen"
    }

    /// Der Rand, den eine geschobene Seite für den Knopf frei hält — nur wo er
    /// auch steht: Lotti eingeschaltet, Tastatur zu und eine Seite, zu der es
    /// etwas zu erklären gibt (`ExplainScreen.from`; Admin und fremde
    /// Adressen nicht).
    public static func pageInset(for route: AppRoute, enabled: Bool,
                                 keyboardVisible: Bool) -> Double {
        // „Mitlesen" has a bar of its own at the bottom, and the button floats
        // above it: the page keeps the space inside, above its bar.
        if case .followAlong = route { return 0 }
        return enabled && !keyboardVisible && showsButton(on: ExplainScreen.from(route)) ? pageInset : 0
    }

    /// Derselbe Rand für die Seite eines Tabs (über der Tab-Leiste).
    ///
    /// **Wo kein Knopf steht, bleibt auch kein Platz für ihn.** Nach dem
    /// Ausblenden in „Frag den Rat“ blieb der Rand zuerst stehen: 58 pt
    /// zwischen Eingabefeld und Tab-Leiste, durch die das Gespräch schien
    /// (Tims Befund 04.12.2026). Knopf und Rand fragen deshalb dieselbe
    /// Regel — `showsButton`.
    public static func tabInset(for screen: ExplainScreen?, enabled: Bool,
                                keyboardVisible: Bool) -> Double {
        enabled && !keyboardVisible && showsButton(on: screen) ? pageInset : 0
    }
}

// MARK: - Ein Link, der Lotti öffnet

/// Was aus der Bitte eines Links auf `/dashboard?lotti=1` wird
/// (`AppRoute.assistant`) — ohne Oberfläche, wie `LottiPlacement`.
///
/// Im Web greift der Parameter, sobald das Fenster gehen darf, und bis dahin
/// bleibt er stehen (#1749). Hier dasselbe, nur dass die App keine Adresse
/// hat, an der er stehen bliebe: Die Bitte wartet in `AppModel`.
public enum LottiRequest {
    public enum Outcome: Sendable, Equatable {
        /// Noch nicht zu entscheiden: Der Schalter ist unbekannt (der Link
        /// kam beim Kaltstart vor `/api/app-config`), Anmeldung oder
        /// Einrichtung laufen, das Mehr-Blatt oder die Tour liegen obenauf.
        case wait
        case open
        /// Schalter aus — dann bleibt es bei Heute, wie in der ausgelieferten
        /// App. Oder man steht inzwischen woanders: Ein Blatt zu „Heute" über
        /// einer anderen Seite erklärte die falsche Sache.
        case drop
    }

    public static func outcome(featuresLoaded: Bool, enabled: Bool, mainView: Bool,
                               busy: Bool, screen: ExplainScreen?) -> Outcome {
        guard featuresLoaded else { return .wait }
        guard enabled else { return .drop }
        guard mainView, !busy else { return .wait }
        return screen == ExplainScreen.from(.tab(.today)) ? .open : .drop
    }
}
