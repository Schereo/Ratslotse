import Foundation

public enum AppTab: String, Codable, Sendable, Hashable {
    case today
    case questions
    case council
    case topics
    case account
}

public enum AppRoute: Sendable, Hashable {
    case tab(AppTab)
    /// „Heute" mit Lottis Blatt darüber (`/dashboard?lotti=1`) — das Ziel von
    /// „Lotti-Chat ausprobieren" auf der Karte „Neu bei Ratslotse", wie im
    /// Web seit #1749. Kommt nie auf den Stapel: `AppModel.handle(route:)`
    /// macht daraus `.tab(.today)` und eine Bitte an `LottiHost`.
    ///
    /// Ein eigener Fall statt eines Parameters an `.tab`: Die ausgelieferte
    /// App kennt ihn nicht und liest den Link weiter als `.tab(.today)` —
    /// sie landet auf Heute, ohne Blatt, aber auch ohne Fehler.
    case assistant
    case verifyEmail(token: String)
    case resetPassword(token: String)
    case question(prefill: String?, share: String?)
    case sharedAnswer(token: String?)
    case decision(id: Int)
    /// Ein Tagesordnungspunkt auf seiner eigenen Seite (`/council/punkt`,
    /// Schalter `punkt-seite`).
    case agendaItem(ksinr: Int, item: String)
    /// Eine Bewegung — dieselbe Idee in mehreren anderen Räten
    /// (`/council/ideen/bewegung?id=`).
    case movement(id: Int)
    /// „Ideen aus anderen Städten" (`/council/ideen`) — die Übersicht, von der
    /// aus die Bewegungen erreichbar sind. Bis 10/2026 fiel die Adresse auf
    /// `.web` und damit aus der App heraus.
    case ideas
    case sessions(ksinr: Int?, tops: [String])
    /// „Mitlesen": the session buoy by buoy while it runs
    /// (`/council/sitzung/mitlesen`, flag `mitlesen`). With `item` it opens
    /// there — the way back to an own transcript.
    case followAlong(ksinr: Int, item: String? = nil)
    case person(slug: String)
    case topic(slug: String)
    case place(id: String)
    /// „Mein Viertel": ohne id die Auswahl der Ortsbereiche, mit id die Tafel,
    /// mit `project` (Web: `?v=`) zusätzlich das Vorhaben geöffnet.
    case district(id: String?, project: Int? = nil)
    case quiz(area: String?)
    /// Die Ausschuss-Abos samt Kalender-Abo — Ziel der Karte „Neu bei
    /// Ratslotse" und der Abo-Meldungen (`/abos`).
    case subscriptions
    case analysis
    /// Die Merkliste (`/bookmarks`). Bis 10/2026 keine Route: Sie stand im
    /// Mehr-Blatt und auf dem iPad als eigene Seite, beides am Stapel
    /// vorbei — und was nicht auf dem Stapel liegt, kennt Lotti nicht.
    ///
    /// **Nur in diese Richtung.** `route(for:)` liest `/bookmarks` absichtlich
    /// nicht: Die Universal-Link-Datei lässt die Adresse nicht in die App,
    /// und nähme sie sie auf, schickte die ausgelieferte App (ohne diesen
    /// Fall) jeden solchen Link gleich wieder ins Web.
    case saved
    /// The majority calculator (`/werkzeuge/mehrheiten`, permission
    /// `council_tools`) — native since 12/2026. The universal-link file does
    /// not claim `/werkzeuge`, so links from outside still open the web; this
    /// case is for the app's own stack (and for Lotti, who explains it).
    case majorities
    /// The session folder (`/werkzeuge/mappe`, permission `council_tools`,
    /// flag `sitzungsmappe`): without a session the choice.
    case sessionFolder(ksinr: Int?)
    /// Joining a shared note (`/notiz-einladung`): by LINK the invite id
    /// (`?i=`) plus the secret from the fragment (`#…`, never sent to any
    /// server), by ADDRESS only the id (`?a=`, from mail or push).
    case noteInvite(id: String?, address: String?, secret: String?)
    /// „Meine Notizen": alle eigenen Notizen auf einen Blick (seit 12/2026,
    /// nur in der App). Keine Adresse, nichts zu teilen — und nichts für
    /// Lotti: Dort steht, was nur das Konto lesen kann.
    case notes
    case admin
    case web(URL)
}

public struct AppRouter: Sendable {
    public let canonicalHost: String

    public init(canonicalHost: String = "ratslotse.de") {
        self.canonicalHost = canonicalHost
    }

    public func route(for url: URL) -> AppRoute? {
        guard url.host == nil || url.host?.lowercased() == canonicalHost else { return .web(url) }
        let path = normalized(path: url.path)
        let query = URLComponents(url: url, resolvingAgainstBaseURL: false)?.queryItems ?? []
        func value(_ name: String) -> String? {
            query.first(where: { $0.name == name })?.value?.trimmingCharacters(in: .whitespacesAndNewlines)
        }

        switch path {
        // Nur `1` öffnet Lotti — ein `?lotti=` ohne Wert oder mit Unsinn
        // nicht, wie `oeffnenGewuenscht` im Web.
        case "/", "/dashboard": return value("lotti") == "1" ? .assistant : .tab(.today)
        case "/login", "/register": return .tab(.account)
        case "/verify-email":
            guard let token = value("token"), !token.isEmpty else { return .tab(.account) }
            return .verifyEmail(token: token)
        case "/reset-password":
            guard let token = value("token"), !token.isEmpty else { return .tab(.account) }
            return .resetPassword(token: token)
        case "/fragen":
            let prefill = value("q"), share = value("share")
            return prefill == nil && share == nil ? .tab(.questions) : .question(prefill: prefill, share: share)
        case "/g": return .sharedAnswer(token: value("t"))
        case "/topics": return .tab(.topics)
        case "/abos": return .subscriptions
        case "/quiz": return .quiz(area: value("area"))
        case "/council/sitzung":
            // Die eigenständige, ohne Konto lesbare Sitzungs-Seite — Ziel der
            // Teilen-Knöpfe in App und Web. Ein geteilter Link landet damit
            // in der App auf derselben Detailansicht wie ein Tippen in der
            // Liste; `top` hebt den gemeinten Punkt hervor.
            let sitzung = value("ksinr").flatMap(Int.init)
            let punkte = value("top")?.split(separator: ",").map(String.init) ?? []
            return .sessions(ksinr: sitzung, tops: punkte)
        case "/council/sitzung/mitlesen":
            guard let ksinr = value("ksinr").flatMap(Int.init), ksinr > 0 else { return .tab(.council) }
            return .followAlong(ksinr: ksinr)
        case "/council/decision":
            guard let raw = value("id"), let id = Int(raw), id > 0 else { return .tab(.council) }
            return .decision(id: id)
        case "/council/punkt":
            guard let raw = value("ksinr"), let ksinr = Int(raw), ksinr > 0,
                  let top = value("top"), !top.isEmpty else { return .tab(.council) }
            return .agendaItem(ksinr: ksinr, item: top)
        case "/council/ideen": return .ideas
        case "/werkzeuge/mehrheiten": return .majorities
        case "/werkzeuge/mappe":
            return .sessionFolder(ksinr: value("ksinr").flatMap(Int.init).flatMap { $0 > 0 ? $0 : nil })
        case "/notiz-einladung":
            let id = value("i"), address = value("a")
            let secret = url.fragment.flatMap { $0.isEmpty ? nil : $0 }
            guard (id?.isEmpty == false) || (address?.isEmpty == false) else { return .tab(.today) }
            return .noteInvite(id: id, address: address, secret: secret)
        case "/council/neuer-rat":
            // Ausdrücklich ins Web: Die Seite gibt es nur dort. Die
            // Universal-Link-Datei nimmt sie mit `NOT` aus — sonst ginge ein
            // Link erst in die App und von dort gleich wieder hinaus.
            return .web(url)
        case "/council/ideen/bewegung":
            guard let raw = value("id"), let id = Int(raw), id > 0 else { return .tab(.council) }
            return .movement(id: id)
        case "/council/person":
            guard let slug = value("slug"), !slug.isEmpty else { return .tab(.council) }
            return .person(slug: slug)
        case "/council/thema":
            guard let slug = value("slug"), !slug.isEmpty else { return .tab(.council) }
            return .topic(slug: slug)
        case "/council/ort":
            guard let id = value("id"), !id.isEmpty else { return .tab(.council) }
            return .place(id: id)
        case "/viertel":
            // Die alte Adresse der Tafel — steht in Mails und Push und leitet
            // im Web auf /karte?ort= weiter (STADTKARTE-PLAN.md, Schritt 5).
            let id = value("id")
            return .district(id: (id?.isEmpty ?? true) ? nil : id, project: districtProject(value("v")))
        case "/karte":
            // `v` öffnet das Vorhaben — der Link aus Mails, Highlights und
            // dem Teilen. Bis 10/2026 fiel er hier weg, und die App zeigte
            // nur das Viertel.
            let ort = value("ort")
            let id = (ort?.isEmpty ?? true) ? nil : ort
            return .district(id: id, project: id == nil ? nil : districtProject(value("v")))
        case "/council":
            if value("mode") == "fragen" {
                return .question(prefill: value("q"), share: value("share"))
            }
            if value("tab") == "sessions" {
                let ksinr = value("ksinr").flatMap(Int.init)
                let tops = value("top")?.split(separator: ",").map(String.init) ?? []
                return .sessions(ksinr: ksinr, tops: tops)
            }
            if value("tab") == "analysis" { return .analysis }
            return .tab(.council)
        default: return .web(url)
        }
    }

    /// The target of a notification. `/bookmarks` counts here: results of
    /// saved items open the app's own list instead of Safari.
    public func route(forPath path: String) -> AppRoute? {
        if path == "/bookmarks" { return .saved }
        guard let url = URL(string: path, relativeTo: URL(string: "https://\(canonicalHost)"))?.absoluteURL else {
            return nil
        }
        return route(for: url)
    }

    public func universalLink(for route: AppRoute) -> URL? {
        var components = URLComponents()
        components.scheme = "https"
        components.host = canonicalHost
        switch route {
        case .tab(.today): components.path = "/dashboard"
        case .tab(.questions): components.path = "/fragen"
        case .tab(.council): components.path = "/council"
        case .tab(.topics): components.path = "/topics"
        case .tab(.account): return nil
        case .assistant:
            components.path = "/dashboard"; components.queryItems = [.init(name: "lotti", value: "1")]
        case .verifyEmail(let token):
            components.path = "/verify-email"; components.queryItems = [.init(name: "token", value: token)]
        case .resetPassword(let token):
            components.path = "/reset-password"; components.queryItems = [.init(name: "token", value: token)]
        case let .question(prefill, share):
            components.path = "/fragen"
            components.queryItems = [URLQueryItem(name: "q", value: prefill), .init(name: "share", value: share)]
                .filter { $0.value != nil }
        case .sharedAnswer(let token):
            components.path = "/g"; components.queryItems = [.init(name: "t", value: token)]
        case .decision(let id):
            components.path = "/council/decision"; components.queryItems = [.init(name: "id", value: String(id))]
        case let .agendaItem(ksinr, item):
            components.path = "/council/punkt"
            components.queryItems = [.init(name: "ksinr", value: String(ksinr)), .init(name: "top", value: item)]
        case .movement(let id):
            components.path = "/council/ideen/bewegung"; components.queryItems = [.init(name: "id", value: String(id))]
        case .ideas: components.path = "/council/ideen"
        case let .sessions(ksinr, tops):
            // Geteilt wird die eigenständige Sitzungs-Seite, nicht die Liste:
            // Sie ist ohne Konto lesbar, `/council?tab=sessions` nicht (die
            // ältere Adresse bleibt oben lesbar, sie steht in Mails und Push).
            // Ohne Sitzung bleibt es bei der Liste — eine Sitzungs-Seite ohne
            // Sitzung gibt es nicht.
            guard let ksinr else {
                components.path = "/council"
                components.queryItems = [.init(name: "tab", value: "sessions")]
                break
            }
            components.path = "/council/sitzung"
            components.queryItems = [.init(name: "ksinr", value: String(ksinr))]
            if !tops.isEmpty { components.queryItems?.append(.init(name: "top", value: tops.joined(separator: ","))) }
        case let .followAlong(ksinr, _):
            components.path = "/council/sitzung/mitlesen"
            components.queryItems = [.init(name: "ksinr", value: String(ksinr))]
        case .person(let slug):
            components.path = "/council/person"; components.queryItems = [.init(name: "slug", value: slug)]
        case .topic(let slug):
            components.path = "/council/thema"; components.queryItems = [.init(name: "slug", value: slug)]
        case .place(let id):
            components.path = "/council/ort"; components.queryItems = [.init(name: "id", value: id)]
        case let .district(id, project):
            // Geteilt wird die neue Adresse; /viertel bleibt nur als Einstieg.
            components.path = "/karte"
            if let id {
                components.queryItems = [.init(name: "ort", value: id)]
                if let project { components.queryItems?.append(.init(name: "v", value: String(project))) }
            }
        case .quiz(let area):
            components.path = "/quiz"; components.queryItems = [.init(name: "area", value: area)]
        case .subscriptions: components.path = "/abos"
        case .analysis:
            components.path = "/council"; components.queryItems = [.init(name: "tab", value: "analysis")]
        case .saved: components.path = "/bookmarks"
        case .majorities: components.path = "/werkzeuge/mehrheiten"
        case .sessionFolder(let ksinr):
            components.path = "/werkzeuge/mappe"
            if let ksinr { components.queryItems = [.init(name: "ksinr", value: String(ksinr))] }
        case let .noteInvite(id, address, secret):
            components.path = "/notiz-einladung"
            components.queryItems = [URLQueryItem(name: "i", value: id), URLQueryItem(name: "a", value: address)]
                .filter { $0.value != nil }
            components.fragment = secret
        case .admin, .notes: return nil
        case .web(let url): return url
        }
        return components.url
    }

    private func districtProject(_ raw: String?) -> Int? {
        guard let raw, let id = Int(raw), id > 0 else { return nil }
        return id
    }

    private func normalized(path: String) -> String {
        guard path.count > 1, path.hasSuffix("/") else { return path.isEmpty ? "/" : path }
        return String(path.dropLast())
    }
}
