import Foundation
import RatslotseAPI
import RatslotseDesign
import SwiftUI
import UIKit

#if DEBUG
func ratsDebugValue(_ key: String) -> String? {
    if let value = ProcessInfo.processInfo.environment[key] { return value }
    let prefix = key + "="
    if let value = CommandLine.arguments.first(where: { $0.hasPrefix(prefix) }).map({
        String($0.dropFirst(prefix.count))
    }) { return value }
    if let index = CommandLine.arguments.firstIndex(of: "-" + key),
       CommandLine.arguments.indices.contains(index + 1) {
        return CommandLine.arguments[index + 1]
    }
    return nil
}
#else
func ratsDebugValue(_: String) -> String? { nil }
#endif

public struct NativeRootView: View {
    @Bindable private var model: AppModel
    @Environment(\.scenePhase) private var scenePhase
    @Namespace private var zoomNamespace
    /// Lottis Knopf, Blase und Blatt — über dem Stapel, s. `LottiHost`.
    @State private var lotti = LottiPresence()

    public init(model: AppModel) { self.model = model }

    public var body: some View {
        NavigationStack(path: $model.navigation) {
            Group {
                if showsDebugPersonProfile {
                    PublicProfileView(model: model, kind: .person, key: "anne-beispiel")
                } else {
                if model.updateRequired {
                    UpdateRequiredView(notice: model.updateNotice)
                } else {
                    switch model.session {
                    case .loading:
                        LaunchLoadingView()
                    case .loggedOut:
                        if model.onboardingStep == 0 {
                            NativeOnboardingWelcomeView(model: model)
                        } else {
                            WelcomeView(model: model)
                        }
                    case .pending(let user):
                        VerificationPendingView(model: model, user: user)
                    case .disabled(let user):
                        AccountDisabledView(model: model, user: user)
                    case .active:
                        if model.onboardingStep == 0 {
                            NativeOnboardingWelcomeView(model: model)
                        } else if model.onboardingStep != nil {
                            NativeOnboardingFlow(model: model)
                        } else {
                            MainTabsView(model: model, lotti: lotti)
                        }
                    }
                }
                }
            }
            .navigationDestination(for: AppRoute.self) { route in
                RatsRouteScaffold(
                    model: model,
                    title: route.scaffoldTitle(model),
                    lottiInset: LottiPlacement.pageInset(
                        for: route,
                        enabled: showsMainTabs && model.feature("lotti-assistentin"),
                        keyboardVisible: lotti.keyboardVisible)
                ) {
                    RouteDestinationView(model: model, route: route)
                }
                .ratsZoomDestination(RatsZoomID.forRoute(route))
            }
        }
        // AUSSERHALB des Stapels: So liegt der Knopf über jeder geschobenen
        // Seite, nicht nur über der Tab-Ansicht an seiner Wurzel. Und noch
        // innerhalb von Schrift und Farben weiter unten, damit Lottis Blatt
        // sie erbt.
        .lottiHost(model: model, presence: lotti, active: showsMainTabs)
        .environment(\.ratsZoomNamespace, zoomNamespace)
        .sensoryFeedback(.success, trigger: model.actionFeedback)
        // Notizen sperren sich von selbst (`AppModel.notesAutoLock`).
        .onChange(of: scenePhase) { _, phase in model.notesScenePhase(active: phase == .active) }
        .task(id: "\(scenePhase)-\(model.session)") {
            guard scenePhase == .active, case .active = model.session else { return }
            while !Task.isCancelled {
                try? await model.api.sendVoid("/api/today/visit")
                do { try await Task.sleep(for: .seconds(300)) }
                catch { return }
            }
        }
        // Which area the account is in — once per screen that comes on top
        // (`AppModel.reportActivityArea`).
        .task(id: "\(scenePhase)-\(model.activityKey)") {
            guard scenePhase == .active else { return }
            await model.reportActivityArea()
        }
        .font(RatsFont.body())
        .foregroundStyle(RatsColor.text)
        .background(RatsColor.page.ignoresSafeArea())
        .preferredColorScheme(preferredColorScheme)
        .overlay(alignment: .top) {
            if model.isOffline {
                RatsLabel("Offline", .wifiOff)
                    .font(RatsFont.body(11, weight: .semibold))
                    .padding(.horizontal, 10)
                    .padding(.vertical, 5)
                    .background(.ultraThinMaterial)
                    .clipShape(Capsule())
                    .padding(.top, 6)
                    .accessibilityLabel("Keine Internetverbindung")
            }
        }
        .overlay {
            if let badge = model.badgeCelebration {
                BadgeCelebrationOverlay(model: model, badge: badge)
            }
        }
        .animation(.snappy, value: model.badgeCelebration?.id)
        // Eine Einladung zu einer gemeinsamen Notiz (`/notiz-einladung`) —
        // über allem, wie die Anmeldung: Sie führt erst danach an den Punkt.
        .sheet(item: $model.noteInvite) { request in
            NoteInviteSheet(model: model, request: request)
                .ratsLargeSheet()
        }
        .sheet(item: $model.authPresentation) { presentation in
            AuthFlowView(model: model, initial: presentation)
                .ratsLargeSheet()
        }
        .alert("Ratslotse", isPresented: Binding(
            get: { model.alertMessage != nil },
            set: { if !$0 { model.alertMessage = nil } }
        )) {
            Button("OK", role: .cancel) { model.alertMessage = nil }
        } message: {
            Text(model.alertMessage ?? "")
        }
        .task {
#if DEBUG
            if ratsDebugValue("RATSLOTSE_DEBUG_ACTIVE_SESSION") == "1",
               let user = debugActiveUser() {
                model.session = .active(user)
                model.onboardingStep = nil
                // Die Schalter trotzdem vom Server holen (Sichtprobe gegen ein
                // lokales Backend, `RATSLOTSE_API_BASE_URL`).
                if let config: AppConfiguration = try? await model.api.get("/api/app-config") {
                    model.features = Set(config.features)
                }
                model.featuresLoaded = true
            } else {
                await model.bootstrap()
            }
            // Die Schalter kommen sonst aus `bootstrap()`, das die gestellte
            // Sitzung überspringt — ohne sie fehlen alle geschalteten Zeilen
            // im Bild (Mein Viertel, Ideen, Wahlen). Kommagetrennt.
            if let raw = ratsDebugValue("RATSLOTSE_DEBUG_FEATURES") {
                model.features = Set(raw.split(separator: ",").map { $0.trimmingCharacters(in: .whitespaces) })
                // Die Liste steht hier für die Antwort von `/api/app-config` —
                // ohne das wartete ein `/dashboard?lotti=1` ewig auf sie.
                model.featuresLoaded = true
            }
            if ratsDebugValue("RATSLOTSE_DEBUG_BADGES") == "1",
               let snapshot = debugBadgeSnapshot() {
                model.badgeSnapshot = snapshot
            }
            switch ratsDebugValue("RATSLOTSE_DEBUG_AUTH") {
            case "login": model.authPresentation = .login
            case "register": model.authPresentation = .register
            case "forgot": model.authPresentation = .forgotPassword
            case "reset": model.authPresentation = .resetPassword(token: "visual-qa")
            default: break
            }
            if let rawStep = ratsDebugValue("RATSLOTSE_DEBUG_ONBOARDING"),
               let step = Int(rawStep), (0...3).contains(step) {
                model.onboardingStep = step
            }
#else
            await model.bootstrap()
#endif
        }
    }

    /// Steht die App in ihrer Hauptansicht (Tabs samt Stapel)? Nur dort gibt
    /// es Lotti — nicht in Anmeldung, Einrichtung oder Aktualisieren-Schirm.
    private var showsMainTabs: Bool {
        guard !showsDebugPersonProfile, !model.updateRequired,
              case .active = model.session else { return false }
        return model.onboardingStep == nil
    }

    private var showsDebugPersonProfile: Bool {
#if DEBUG
        ratsDebugValue("RATSLOTSE_DEBUG_MAIN") == "person-detail"
#else
        false
#endif
    }

    private var preferredColorScheme: ColorScheme? {
        switch model.appearance {
        case .system: nil
        case .light: .light
        case .dark: .dark
        }
    }

#if DEBUG
    private func debugActiveUser() -> User? {
        let savesConversations = ratsDebugValue("RATSLOTSE_DEBUG_CONVERSATIONS") == "1" ? 1 : 0
        let role = ratsDebugValue("RATSLOTSE_DEBUG_MAIN") == "admin" ? "admin" : "user"
        let json = #"{"id":1,"email":"visual-qa@ratslotse.de","role":""# + role + #"","status":"active","delivery_channel":"push","email_verified":true,"apple_linked":false,"has_password":false,"access_token":null,"display_name":"Visual QA","saves_conversations":"#
            + String(savesConversations)
            + "}"
        return try? JSONDecoder().decode(User.self, from: Data(json.utf8))
    }

    private func debugBadgeSnapshot() -> BadgeSnapshot? {
        let json = #"{"badges":[{"id":"erste-frage","title":"Erste Frage","hint":"Stell dem Rat deine erste KI-Frage.","earned":true},{"id":"themen-lotse","title":"Themen-Lotse","hint":"Lege dein erstes Thema an.","earned":true},{"id":"quiz-serie","title":"Quiz-Serie ×5","hint":"Spiele das Quiz an 5 Tagen in Folge.","earned":false,"progress":{"current":4,"target":5}},{"id":"kartograf","title":"Kartograf","hint":"Öffne 3 Orte auf der Stadtkarte.","earned":true},{"id":"analyst","title":"Analyst","hint":"Erkunde die Analyse-Seite.","earned":true},{"id":"sitzungsgast","title":"Sitzungsgast","hint":"Klapp eine Tagesordnung auf.","earned":true},{"id":"fruehwarner","title":"Frühwarner","hint":"Aktiviere Push-Mitteilungen.","earned":true},{"id":"kompass","title":"Kompass","hint":"Mach die Lotti-Tour einmal ganz durch.","earned":false}],"earned_count":6,"total":8,"next":{"id":"quiz-serie","title":"Quiz-Serie ×5","hint":"Spiele das Quiz an 5 Tagen in Folge."},"newly_earned":[]}"#
        return try? JSONDecoder().decode(BadgeSnapshot.self, from: Data(json.utf8))
    }
#endif
}

private extension AppRoute {
    /// Die Kopfzeile einer geschobenen Route. Die Navigationsleiste ist
    /// ausgeblendet (s. `RatsRouteScaffold`), ein `.navigationTitle` der
    /// Zielansicht erscheint also nie — „Mein Viertel" stand deshalb bis
    /// 10/2026 als „Ratslotse" über der Karte.
    ///
    /// Die Seiten aus dem Mehr-Menü tragen dieselben Namen wie ihre Zeilen
    /// dort: Bis 10/2026 öffneten sie sich in einem eigenen Stapel im Blatt,
    /// der seine Titel selbst setzte.
    ///
    /// Die Detailseiten nennen hier, WAS sie sind, nicht wovon sie handeln —
    /// der Name steht als Überschrift direkt darunter. Bis 10/2026 standen
    /// Beschluss, Idee, Sitzung und Profile als „Ratslotse" da.
    @MainActor func scaffoldTitle(_ model: AppModel) -> String {
        switch self {
        case .decision: "Beschluss"
        case .agendaItem: "Tagesordnungspunkt"
        case .movement: "Idee aus anderen Städten"
        case .sessions(let ksinr, _): ksinr == nil ? "Sitzungen" : "Sitzung"
        // Without the feature the address shows the session page.
        case .followAlong: model.feature("mitlesen") || !model.featuresLoaded ? "Mitlesen" : "Sitzung"
        case .person: "Person"
        case .topic: "Thema im Rat"
        case .place: "Ort in Oldenburg"
        case .district: "Mein Viertel"
        case .analysis: "Analyse"
        case .ideas: "Ideen aus anderen Städten"
        case .subscriptions: "Ausschuss-Abos"
        case .saved: "Merkliste"
        case .quiz: "Oldenburg-Quiz"
        case .majorities: "Mehrheitsrechner"
        case .sessionFolder: "Sitzungsmappe"
        case .notes: "Meine Notizen"
        default: "Ratslotse"
        }
    }
}

private struct RatsRouteScaffold<Content: View>: View {
    @Bindable var model: AppModel
    let title: String
    /// Unten frei gehaltener Platz für Lottis Knopf (`LottiPlacement`).
    let lottiInset: Double
    @ViewBuilder let content: Content
    @Environment(\.horizontalSizeClass) private var horizontalSizeClass
    @Environment(\.dynamicTypeSize) private var dynamicTypeSize

    init(model: AppModel, title: String = "Ratslotse", lottiInset: Double = 0,
         @ViewBuilder content: () -> Content) {
        self.model = model
        self.title = title
        self.lottiInset = lottiInset
        self.content = content()
    }

    var body: some View {
        Group {
            if horizontalSizeClass == .regular {
                HStack(spacing: 0) {
                    RatsSidebarNavigation(
                        model: model,
                        active: activeDestination,
                        select: select
                    )
                    .frame(width: dynamicTypeSize.isAccessibilitySize ? 280 : 224)
                    Divider().overlay(RatsColor.border)
                    routeContent
                }
            } else {
                routeContent
            }
        }
    }

    private var routeContent: some View {
        VStack(spacing: 0) {
            HStack {
                Button {
                    if !model.navigation.isEmpty { model.navigation.removeLast() }
                } label: {
                    RatsGlyphView(glyph: .back, color: RatsColor.bodyText)
                        .frame(width: 20, height: 20)
                        .frame(width: 38, height: 38)
                        .background(RatsColor.card)
                        .overlay(Circle().stroke(RatsColor.border))
                        .clipShape(Circle())
                }
                .buttonStyle(RatsRouteButtonStyle())
                .accessibilityLabel("Zurück")
                Spacer()
                Text(title)
                    .font(RatsFont.title(17))
                    .foregroundStyle(RatsColor.text)
                    .lineLimit(1)
                    .minimumScaleFactor(0.8)
                Spacer()
                Color.clear.frame(width: 38, height: 38)
            }
            .padding(.horizontal, 18)
            .padding(.vertical, 10)
            .background(RatsColor.page)
            Divider().overlay(RatsColor.separator)
            // Der Knopf schwebt über der Seite; ohne diesen Rand läge ihr
            // letzter Eintrag unter ihm, egal wie weit man scrollt.
            content
                .safeAreaPadding(.bottom, lottiInset)
        }
        .background(RatsColor.page)
        .toolbar(.hidden, for: .navigationBar)
        // Die ausgeblendete Leiste nimmt UIKit die Rand-Geste mit — s.
        // SwipeBack.swift. Ohne das hier gäbe es den Weg zurück nur über den
        // Knopf oben links.
        .ratsSwipeBack()
    }

    private var activeDestination: MainNavigationDestination {
        if let tabletPage = model.tabletPage {
            return MainNavigationDestination(tabletPage)
        }
        return switch model.selectedTab {
        case .today: .today
        case .questions: .questions
        case .council:
            switch model.councilSection {
            case .decisions: .decisions
            case .sessions: .sessions
            case .map: .map
            }
        case .topics: .topics
        case .account: .account
        }
    }

    private func select(_ destination: MainNavigationDestination) {
        navigate(to: destination, model: model)
    }
}

private struct RatsRouteButtonStyle: ButtonStyle {
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .scaleEffect(configuration.isPressed ? 0.94 : 1)
            .opacity(configuration.isPressed ? 0.72 : 1)
            .animation(.easeOut(duration: 0.12), value: configuration.isPressed)
    }
}

private struct LaunchLoadingView: View {
    var body: some View {
        // The exact same full-screen artwork is used by UILaunchScreen.
        // Keeping it here prevents Lotti from changing size while the
        // session is restored. Real in-app loading states animate her.
        //
        // The artwork is a 1400-pt canvas that overflows every screen, and
        // the system launch screen centres it in the FULL window. As the
        // root of a NavigationStack this view is centred in the safe area
        // instead, 14 pt lower on an iPhone 17 (measured 06.09.2026) — a
        // plain `.ignoresSafeArea()` on a ZStack did not change that. The
        // GeometryReader takes the full window and places the image on its
        // centre explicitly, so the hand-over from the launch screen is
        // pixel-identical.
        GeometryReader { geo in
            Image("Splash")
                .renderingMode(.original)
                .accessibilityHidden(true)
                .position(x: geo.size.width / 2, y: geo.size.height / 2)
        }
        .ignoresSafeArea()
        .background(RatsColor.page.ignoresSafeArea())
        .toolbar(.hidden, for: .navigationBar)
    }
}

private struct UpdateRequiredView: View {
    let notice: String?

    var body: some View {
        ZStack {
            RatsColor.page.ignoresSafeArea()
            VStack(spacing: 0) {
                Lotti3DView(scene: .questions)
                    .frame(width: 174, height: 128)
                    .padding(.bottom, -14)
                    .zIndex(1)
                    .accessibilityHidden(true)
                VStack(alignment: .leading, spacing: 14) {
                    MonoKicker("Neue Version verfügbar")
                    Text("Update erforderlich")
                        .font(RatsFont.title(30))
                    Text(notice ?? "Diese Version ist zu alt, um verlässlich mit Ratslotse zu arbeiten.")
                        .font(RatsFont.body(15))
                        .foregroundStyle(RatsColor.bodyText)
                        .lineSpacing(4)
                    Link(destination: URL(string: "https://apps.apple.com/app/id6786553049")!) {
                        RatsLabel("Im App Store aktualisieren", .download)
                            .frame(maxWidth: .infinity)
                    }
                    .buttonStyle(PrimaryButtonStyle())
                    .frame(maxWidth: .infinity)
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                .ratsCard()
            }
            .frame(maxWidth: 480)
            .padding(22)
        }
    }
}

private struct MainTabsView: View {
    @Bindable var model: AppModel
    /// Lottis Zustand. Knopf, Blase und Blatt hängen über dem Stapel
    /// (`LottiHost`); die Tab-Ansicht meldet nur, was sie davon weiß: wie
    /// hoch ihre Leiste ist und ob eines ihrer Blätter offen ist.
    @Bindable var lotti: LottiPresence
    @Environment(\.horizontalSizeClass) private var horizontalSizeClass
    @Environment(\.dynamicTypeSize) private var dynamicTypeSize
    @State private var showsMore = ProcessInfo.processInfo.environment["RATSLOTSE_DEBUG_MORE"] == "1"
    @State private var showsTour = ratsDebugValue("RATSLOTSE_DEBUG_TOUR") == "1"
    @State private var accountReturnTab: AppTab = .today
    /// Solange die Tastatur steht, weicht die Tab-Leiste: Sie stand sonst
    /// zwischen Tastatur und Eingabefeld und nahm dem Gespräch rund 90 pt
    /// (Tim, 09.09.2026). Gehört wird auf die System-Meldungen, nicht auf
    /// einen Fokus — so gilt es für jedes Feld in jedem Tab und auch für
    /// ein Blatt darüber. Die Meldungen hört `LottiHost` ab, für beide.
    private var keyboardVisible: Bool { lotti.keyboardVisible }
    /// Gemessene Höhe der Tab-Leiste. Der `safeAreaInset` mit der Leiste
    /// sitzt außen am TabView, und dessen Seiten erben diesen Bereich NICHT
    /// — auf „Heute“ lag die letzte Karte unter der Leiste, egal wie weit
    /// man scrollte (Tim, 09.09.2026). Deshalb bekommt jede Seite die Höhe
    /// als eigenen Safe-Area-Rand; steht die Tastatur, ist die Leiste weg
    /// und der Rand null.
    @State private var bottomBarHeight: CGFloat = 0

    private var tabBarClearance: CGFloat {
        horizontalSizeClass == .regular || keyboardVisible ? 0 : bottomBarHeight
    }

    /// Wie hoch Lottis Knopf über der Tab-Leiste baut.
    ///
    /// **Die Seiten brauchen den Abstand, der Knopf nicht.** Er schwebt über
    /// dem Inhalt; ohne diesen Zuschlag lag der letzte Eintrag einer Liste
    /// unter ihm, egal wie weit man scrollte — derselbe Befund wie bei der
    /// Tab-Leiste selbst (Tim, 09.09.2026), nur eine Ebene höher.
    private var lottiClearance: CGFloat {
        LottiPlacement.tabInset(for: model.currentExplainScreen,
                                enabled: model.feature("lotti-assistentin"),
                                keyboardVisible: keyboardVisible)
    }

    /// Der Rand, den jede Seite unten freihält.
    private var seitenAbstand: CGFloat { tabBarClearance + lottiClearance }

    var body: some View {
        Group {
            if horizontalSizeClass == .regular {
                HStack(spacing: 0) {
                    RatsSidebarNavigation(
                        model: model,
                        active: activeDestination,
                        select: select
                    )
                    .frame(width: dynamicTypeSize.isAccessibilitySize ? 280 : 224)
                    Divider().overlay(RatsColor.border)
                    tabContent
                }
            } else {
                tabContent
                    .safeAreaInset(edge: .bottom, spacing: 0) {
                        if !keyboardVisible {
                            RatsBottomNavigation(
                                active: activeDestination,
                                select: select,
                                openMore: { showsMore = true }
                            )
                            .background {
                                GeometryReader { geometry in
                                    Color.clear.onChange(of: geometry.size.height, initial: true) { _, height in
                                        bottomBarHeight = height
                                    }
                                }
                            }
                            .transition(.move(edge: .bottom).combined(with: .opacity))
                        }
                    }
                    .animation(RatsMotion.flow, value: keyboardVisible)
            }
        }
        // Lottis Knopf hängt über dem Stapel (`LottiHost`). Von hier erfährt
        // er die Höhe der Leiste und ob ein Blatt der Tab-Ansicht offen ist —
        // unter dem Mehr-Blatt oder der Tour klopft Lotti nicht an.
        .onChange(of: tabBarClearance, initial: true) { _, hoehe in lotti.tabBarHeight = hoehe }
        .onChange(of: showsMore || showsTour, initial: true) { _, offen in lotti.busy = offen }
        // Ein Blatt, unter dem sich eine Seite öffnet, geht zu. Das Mehr-Blatt
        // öffnet seine Seiten selbst im Stapel und schließt sich dabei; hier
        // geht es um alles andere — einen Push, einen Link von außen. Ohne
        // das läge die Seite unsichtbar dahinter, wie bis 10/2026 jede Idee,
        // die man aus „Mehr" heraus antippte.
        .onChange(of: model.navigation) { _, _ in
            if showsMore { showsMore = false }
        }
        .animation(RatsMotion.flow, value: keyboardVisible)
        .sheet(isPresented: $showsMore) {
            MoreHubView(
                model: model,
                openCouncil: { section in
                    model.navigation.removeAll()
                    model.tabletPage = nil
                    model.councilSection = section
                    model.selectedTab = .council
                },
                openAccount: {
                    if model.selectedTab != .account {
                        accountReturnTab = model.selectedTab
                    }
                    model.navigation.removeAll()
                    model.tabletPage = nil
                    model.selectedTab = .account
                },
                openTour: {
                    showsMore = false
                    DispatchQueue.main.async { showsTour = true }
                }
            )
            .ratsLargeSheet()
        }
        .fullScreenCover(isPresented: $showsTour) {
            GuidedTourView(model: model, open: openTourTarget)
        }
        .onAppear {
            if horizontalSizeClass == .regular { showsMore = false }
#if DEBUG
            // Für die Sichtprobe: das Lotti-Blatt offen, ohne es antippen zu
            // müssen (der Knopf hängt am Feature-Schalter des Servers).
            switch ratsDebugValue("RATSLOTSE_DEBUG_MAIN") {
            case "decision-detail":
                model.selectedTab = .council
                // `RATSLOTSE_DEBUG_DECISION_ID`: einen Beschluss, den es auf dem Ziel gibt.
                model.navigation = [.decision(id: Int(ratsDebugValue("RATSLOTSE_DEBUG_DECISION_ID") ?? "") ?? 1)]
            case "person-detail":
                model.selectedTab = .council
                model.navigation = [.person(slug: "anne-beispiel")]
            case "topic-detail":
                model.selectedTab = .council
                model.navigation = [.topic(slug: "sichere-schulwege")]
            case "place-detail":
                model.selectedTab = .council
                model.navigation = [.place(id: "pferdemarkt")]
            case "district":
                model.selectedTab = .today
                model.navigation = [.district(id: ratsDebugValue("RATSLOTSE_DEBUG_DISTRICT") ?? "eversten")]
            case "district-chooser":
                model.selectedTab = .today
                model.navigation = [.district(id: nil)]
            case "decisions":
                model.navigation.removeAll()
                model.councilSection = .decisions
                model.selectedTab = .council
            case "questions":
                model.navigation.removeAll()
                model.selectedTab = .questions
            case "sessions":
                model.navigation.removeAll()
                model.councilSection = .sessions
                model.selectedTab = .council
            case "session-detail":
                model.councilSection = .sessions
                model.selectedTab = .council
                // Mit hervorgehobenem Punkt: Ein geteilter Link trägt den TOP
                // mit, und die Sichtprobe soll genau diesen Zustand zeigen.
                model.navigation = [.sessions(ksinr: 42, tops: ["Ö 7"])]
            case "map":
                model.navigation.removeAll()
                model.councilSection = .map
                model.selectedTab = .council
            case "topics":
                model.navigation.removeAll()
                model.selectedTab = .topics
            case "account":
                model.navigation.removeAll()
                model.selectedTab = .account
            case "analysis":
                model.navigation.removeAll()
                model.tabletPage = .analysis
            case "admin":
                model.navigation = [.admin]
            case "subscriptions":
                model.navigation.removeAll()
                model.tabletPage = .subscriptions
            case "saved":
                model.navigation.removeAll()
                model.tabletPage = .saved
            case "quiz":
                model.navigation.removeAll()
                if horizontalSizeClass == .regular {
                    model.tabletPage = .quiz
                } else {
                    model.selectedTab = .questions
                    model.navigation.append(.quiz(area: nil))
                }
            default: break
            }
            // Ein Link wie von außen — derselbe Weg wie ein Universal Link
            // (`handle(url:)`), für die Sichtprobe ohne Safari und AASA.
            if let link = ratsDebugValue("RATSLOTSE_DEBUG_OPEN_URL"), let url = URL(string: link) {
                model.handle(url: url)
            }
            // Wie ein Tipp auf eine Karte: Die Seiten werden an den Stapel
            // ANGEHÄNGT (nicht ersetzt, anders als ein Link von außen), und
            // erst, wenn die Seite davor steht. Für die Sichtprobe der Wege
            // „Mehr → Ideen → Bewegung" ohne Simulator-Steuerung; mehrere
            // Pfade mit `|` getrennt.
            // Eine gemeinsame Notiz gleich offen (`kind|key|noteId`) — der Weg,
            // den auch das Beitreten über eine Einladung nimmt.
            if let raw = ratsDebugValue("RATSLOTSE_DEBUG_SHARED_NOTE") {
                let teile = raw.split(separator: "|").map(String.init)
                if teile.count >= 3 {
                    let offen = PendingSharedNote(targetKind: teile[0], targetKey: teile[1..<(teile.count - 1)].joined(separator: "|"),
                                                  noteID: teile[teile.count - 1])
                    Task {
                        try? await Task.sleep(for: .seconds(2))
                        model.pendingSharedNote = offen
                        if let route = offen.route { model.handle(route: route) }
                    }
                }
            }
            // „Meine Notizen" gleich offen (`RATSLOTSE_DEBUG_OPEN_NOTES=1`).
            if ratsDebugValue("RATSLOTSE_DEBUG_OPEN_NOTES") != nil {
                Task {
                    try? await Task.sleep(for: .seconds(2))
                    model.navigation.append(.notes)
                }
            }
            if let raw = ratsDebugValue("RATSLOTSE_DEBUG_PUSH") {
                let routes = raw.split(separator: "|").compactMap { model.router.route(forPath: String($0)) }
                Task {
                    try? await Task.sleep(for: .seconds(3))
                    model.navigation.append(contentsOf: routes)
                }
            }
            // NACH der Screen-Wahl: Das Blatt hält den Bildschirm fest, den
            // es beim Öffnen vorfindet — davor wäre es immer „Heute".
            if let lottiModus = ratsDebugValue("RATSLOTSE_DEBUG_LOTTI") {
                // Der Knopf hängt am Feature-Schalter des Servers; ohne
                // Backend wäre er unsichtbar und die Sichtprobe leer.
                model.features.insert("lotti-assistentin")
                if lottiModus == "anstupser" {
                    // Für die Sichtprobe: die Blase ohne 45 s Lesezeit — aber
                    // NACH dem Screen-Wechsel, der sie sonst gleich wieder
                    // wegnimmt (er ist ja ein Themawechsel).
                    model.features.insert("lotti-anstupser")
                    Task {
                        try? await Task.sleep(for: .seconds(1))
                        lotti.nudgeVisible = true
                    }
                }
                if lottiModus != "knopf" && lottiModus != "anstupser" {
                    lotti.sitzung = LottiSitzung(
                        screen: model.currentExplainScreen ?? ExplainScreen(route: "/dashboard"),
                        title: model.currentScreenTitle,
                        fixture: lottiModus == "fixture"
                    )
                }
            }
#endif
        }
        .onChange(of: horizontalSizeClass) { _, sizeClass in
            if sizeClass == .regular { showsMore = false }
        }
    }

    @ViewBuilder
    private var tabContent: some View {
        if usesDebugSavedLayout {
            SavedCouncilView(model: model)
                .toolbar(.hidden, for: .navigationBar)
        } else if horizontalSizeClass == .regular, let tabletPage = model.tabletPage {
            tabletContent(tabletPage)
                .toolbar(.hidden, for: .navigationBar)
        } else {
            TabView(selection: $model.selectedTab) {
                TodayView(model: model)
                    .tag(AppTab.today)
                    .toolbar(.hidden, for: .tabBar)
                    .safeAreaPadding(.bottom, seitenAbstand)
                QuestionsView(model: model)
                    .tag(AppTab.questions)
                    .toolbar(.hidden, for: .tabBar)
                    .safeAreaPadding(.bottom, seitenAbstand)
                CouncilBrowserView(model: model)
                    .tag(AppTab.council)
                    .toolbar(.hidden, for: .tabBar)
                    .safeAreaPadding(.bottom, seitenAbstand)
                TopicsView(model: model)
                    .tag(AppTab.topics)
                    .toolbar(.hidden, for: .tabBar)
                    .safeAreaPadding(.bottom, seitenAbstand)
                AccountView(model: model) {
                    model.selectedTab = accountReturnTab
                    showsMore = true
                }
                    .tag(AppTab.account)
                    .toolbar(.hidden, for: .tabBar)
                    .safeAreaPadding(.bottom, seitenAbstand)
            }
            .toolbar(.hidden, for: .tabBar)
        }
    }

    private var usesDebugSavedLayout: Bool {
#if DEBUG
        horizontalSizeClass == .compact && ratsDebugValue("RATSLOTSE_DEBUG_MAIN") == "saved"
#else
        false
#endif
    }

    @ViewBuilder
    private func tabletContent(_ page: TabletPage) -> some View {
        switch page {
        case .analysis: CouncilInsightsView(model: model)
        case .subscriptions: CommitteeSubscriptionsView(model: model)
        case .saved: SavedCouncilView(model: model)
        case .quiz: QuizView(model: model, area: nil)
        }
    }

    private var activeDestination: MainNavigationDestination {
        if horizontalSizeClass == .regular, let tabletPage = model.tabletPage {
            return MainNavigationDestination(tabletPage)
        }
        return switch model.selectedTab {
        case .today: .today
        case .questions: .questions
        case .council:
            switch model.councilSection {
            case .decisions: .decisions
            case .sessions: .sessions
            case .map: .map
            }
        case .topics: .topics
        case .account: .account
        }
    }

    private func select(_ destination: MainNavigationDestination) {
        navigate(to: destination, model: model) { showsMore = true }
    }

    private func openTourTarget(_ target: GuidedTourTarget) {
        switch target {
        case .questions: select(.questions)
        case .decisions: select(.decisions)
        case .analysis:
            if horizontalSizeClass == .regular { select(.analysis) }
            else {
                model.navigation.append(.analysis)
            }
        case .map: select(.map)
        case .topics: select(.topics)
        }
    }
}

private enum MainNavigationDestination: Identifiable {
    case today
    case questions
    case decisions
    case sessions
    case map
    case topics
    case analysis
    case subscriptions
    case saved
    case quiz
    case account
    case more

    static let phoneCases: [Self] = [.today, .questions, .sessions, .topics, .more]
    static let tabletCouncilCases: [Self] = [.today, .questions, .decisions, .sessions, .map, .analysis]
    static let tabletPersonalCases: [Self] = [.topics, .subscriptions, .saved, .quiz]

    init(_ page: TabletPage) {
        switch page {
        case .analysis: self = .analysis
        case .subscriptions: self = .subscriptions
        case .saved: self = .saved
        case .quiz: self = .quiz
        }
    }

    var id: String { label }

    var label: String {
        switch self {
        case .today: "Start"
        case .questions: "Fragen"
        case .decisions: "Beschlüsse"
        case .sessions: "Sitzungen"
        // Bis 09/2026 „Stadtkarte" — seit Schritt 6 des Karten-Plans ist der
        // Rats-Abschnitt .map die vereinte Karte, und die heißt überall
        // „Mein Viertel" (Tim: das Menü nicht bloaten, ein Eintrag).
        case .map: "Mein Viertel"
        case .topics: "Themen"
        case .analysis: "Analyse"
        case .subscriptions: "Abos"
        case .saved: "Merkliste"
        case .quiz: "Quiz"
        case .account: "Konto"
        case .more: "Mehr"
        }
    }

    var glyph: RatsGlyph {
        switch self {
        case .today: .home
        case .questions: .ask
        case .decisions: .decisions
        case .sessions: .calendar
        case .map: .mapPin
        case .topics: .topics
        case .analysis: .analysis
        case .subscriptions: .subscriptions
        case .saved: .saved
        case .quiz: .quiz
        case .account: .profile
        case .more: .more
        }
    }
}

@MainActor
private func navigate(
    to destination: MainNavigationDestination,
    model: AppModel,
    openMore: () -> Void = {}
) {
    model.navigation.removeAll()
    switch destination {
    case .today:
        model.tabletPage = nil
        model.selectedTab = .today
    case .questions:
        model.tabletPage = nil
        model.selectedTab = .questions
    case .decisions:
        model.tabletPage = nil
        model.councilSection = .decisions
        model.selectedTab = .council
    case .sessions:
        model.tabletPage = nil
        model.councilSection = .sessions
        model.selectedTab = .council
    case .map:
        model.tabletPage = nil
        model.councilSection = .map
        model.selectedTab = .council
    case .topics:
        model.tabletPage = nil
        model.selectedTab = .topics
    case .analysis: model.tabletPage = .analysis
    case .subscriptions: model.tabletPage = .subscriptions
    case .saved: model.tabletPage = .saved
    case .quiz: model.tabletPage = .quiz
    case .account:
        model.tabletPage = nil
        model.selectedTab = .account
    case .more: openMore()
    }
}

private struct RatsSidebarNavigation: View {
    let model: AppModel
    let active: MainNavigationDestination
    let select: (MainNavigationDestination) -> Void
    @Environment(\.openURL) private var openURL

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            HStack(spacing: 9) {
                Lotti3DView(scene: .wave, animated: false)
                    .frame(width: 64, height: 56)
                    .accessibilityHidden(true)
                VStack(alignment: .leading, spacing: 2) {
                    Text("Ratslotse")
                        .font(RatsFont.title(21, weight: .heavy))
                        .foregroundStyle(RatsColor.text)
                        .lineLimit(1)
                        .minimumScaleFactor(0.8)
                    Text("OLDENBURGS RAT")
                        .font(RatsFont.mono(8.5, weight: .semibold))
                        .tracking(1.1)
                        .foregroundStyle(RatsColor.secondary)
                }
            }
            .padding(.horizontal, 16)
            .padding(.top, 12)
            .padding(.bottom, 15)

            // Scrolls where it does not fit: above the keyboard, in a small
            // window, with large type. Fixed, it was taller than the space
            // left and pushed the whole page up behind the status bar.
            ScrollView {
                VStack(alignment: .leading, spacing: 0) {
                    MonoKicker("Bereiche")
                        .padding(.horizontal, 17)
                        .padding(.bottom, 7)

                    VStack(spacing: 4) {
                        ForEach(MainNavigationDestination.tabletCouncilCases) { destination in
                            sidebarButton(destination)
                        }
                        // Not a destination: the budget opens on the web, like the
                        // row in the phone's "Mehr" sheet (`MoreHubView.haushaltURL`).
                        sidebarLink("Haushalt", .euro) { openURL(MoreHubView.haushaltURL) }
                        if model.user?.can("council_tools") ?? false {
                            if model.hasSessionFolder {
                                sidebarRouteButton("Sitzungsmappe", .folderOpen, route: .sessionFolder(ksinr: nil))
                            }
                            sidebarRouteButton("Mehrheitsrechner", .wrench, route: .majorities)
                        }
                    }
                    .padding(.horizontal, 10)

                    MonoKicker("Für dich")
                        .padding(.horizontal, 17)
                        .padding(.top, 13)
                        .padding(.bottom, 7)

                    VStack(spacing: 4) {
                        ForEach(MainNavigationDestination.tabletPersonalCases) { destination in
                            sidebarButton(destination)
                        }
                        if model.feature("notizen") && model.user != nil {
                            sidebarRouteButton("Meine Notizen", .squarePen, route: .notes)
                        }
                    }
                    .padding(.horizontal, 10)
                }
                .padding(.bottom, 14)
            }
            .scrollIndicators(.hidden)
            .scrollBounceBehavior(.basedOnSize)

            Button { select(.account) } label: {
                HStack(spacing: 10) {
                    LottiProfileAvatar(
                        accountID: model.user?.id ?? 0,
                        size: 38,
                        isSelected: isActive(.account)
                    )
                    VStack(alignment: .leading, spacing: 2) {
                        Text(model.user?.displayName ?? "Mein Konto")
                            .font(RatsFont.body(12.5, weight: .semibold))
                            .foregroundStyle(RatsColor.text)
                            .lineLimit(1)
                        Text(model.user?.email ?? "Einstellungen")
                            .font(RatsFont.body(9.5))
                            .foregroundStyle(RatsColor.secondary)
                            .lineLimit(1)
                    }
                    Spacer(minLength: 0)
                }
                .padding(10)
                .background(isActive(.account) ? RatsColor.primary.opacity(0.08) : RatsColor.stage)
                .overlay(RoundedRectangle(cornerRadius: 14).stroke(isActive(.account) ? RatsColor.primary.opacity(0.22) : RatsColor.border))
                .clipShape(RoundedRectangle(cornerRadius: 14, style: .continuous))
            }
            .buttonStyle(RatsNavigationButtonStyle())
            .padding(.horizontal, 10)
            .padding(.bottom, 12)
        }
        .background(RatsColor.card.ignoresSafeArea())
    }

    /// A sidebar row for a page on the stack (no tab of its own) — same shape
    /// as a destination; marked while that page is on top.
    /// „Meine Notizen" and the tools lie on top of a section. Then only they
    /// are lit, not the section underneath as well.
    private func isActive(_ destination: MainNavigationDestination) -> Bool {
        switch model.navigation.last {
        case .notes, .majorities, .sessionFolder: false
        // Opened from the start page, from a mail or by a link: its own entry,
        // not the section it happens to lie on.
        case .district: destination == .map
        case .analysis: destination == .analysis
        case .subscriptions: destination == .subscriptions
        case .saved: destination == .saved
        case .quiz: destination == .quiz
        default: active == destination
        }
    }

    private func sidebarRouteButton(_ label: String, _ glyph: RatsGlyph, route: AppRoute) -> some View {
        // One entry for the choice and for every folder.
        let on = if case .sessionFolder = route, case .sessionFolder = model.navigation.last { true } else { model.navigation.last == route }
        return Button {
            model.tabletPage = nil
            model.navigation = [route]
        } label: {
            HStack(spacing: 11) {
                RatsGlyphView(glyph: glyph, color: on ? RatsColor.primaryText : RatsColor.secondary)
                    .frame(width: 20, height: 20)
                    .frame(width: 34, height: 34)
                    .background(on ? RatsColor.primary : RatsColor.stage)
                    .clipShape(RoundedRectangle(cornerRadius: 10, style: .continuous))
                Text(label)
                    .font(RatsFont.body(13.5, weight: on ? .semibold : .medium))
                    .foregroundStyle(on ? RatsColor.text : RatsColor.bodyText)
                    .lineLimit(1)
                    .minimumScaleFactor(0.8)
                Spacer(minLength: 0)
            }
            .padding(.horizontal, 8)
            .frame(minHeight: 45)
            .background(on ? RatsColor.primary.opacity(0.08) : Color.clear)
            .clipShape(RoundedRectangle(cornerRadius: 12, style: .continuous))
            .contentShape(Rectangle())
        }
        .buttonStyle(RatsNavigationButtonStyle())
        .accessibilityLabel(label)
        .accessibilityAddTraits(on ? .isSelected : [])
    }

    /// A sidebar row that leaves the app — same shape as a destination, with
    /// the arrow that says so.
    private func sidebarLink(_ label: String, _ glyph: RatsGlyph,
                             action: @escaping () -> Void) -> some View {
        Button(action: action) {
            HStack(spacing: 11) {
                RatsGlyphView(glyph: glyph, color: RatsColor.secondary)
                    .frame(width: 20, height: 20)
                    .frame(width: 34, height: 34)
                    .background(RatsColor.stage)
                    .clipShape(RoundedRectangle(cornerRadius: 10, style: .continuous))
                Text(label)
                    .font(RatsFont.body(13.5, weight: .medium))
                    .foregroundStyle(RatsColor.bodyText)
                    .lineLimit(1)
                    .minimumScaleFactor(0.8)
                Spacer(minLength: 0)
                RatsIcon(.arrowUpRight, size: 13)
                    .foregroundStyle(RatsColor.muted)
            }
            .padding(.horizontal, 8)
            .frame(minHeight: 45)
            .contentShape(Rectangle())
        }
        .buttonStyle(RatsNavigationButtonStyle())
        .accessibilityLabel(label)
        .accessibilityHint("Öffnet die Seite im Browser.")
    }

    private func sidebarButton(_ destination: MainNavigationDestination) -> some View {
        Button { select(destination) } label: {
            HStack(spacing: 11) {
                RatsGlyphView(
                    glyph: destination.glyph,
                    color: isActive(destination) ? RatsColor.primaryText : RatsColor.secondary
                )
                .frame(width: 20, height: 20)
                .frame(width: 34, height: 34)
                .background(isActive(destination) ? RatsColor.primary : RatsColor.stage)
                .clipShape(RoundedRectangle(cornerRadius: 10, style: .continuous))
                Text(destination.label)
                    .font(RatsFont.body(13.5, weight: isActive(destination) ? .semibold : .medium))
                    .foregroundStyle(isActive(destination) ? RatsColor.text : RatsColor.bodyText)
                    .lineLimit(1)
                    .minimumScaleFactor(0.8)
                Spacer(minLength: 0)
                if isActive(destination) {
                    Circle().fill(RatsColor.signal).frame(width: 6, height: 6)
                }
            }
            .padding(.horizontal, 8)
            .frame(minHeight: 45)
            .background(isActive(destination) ? RatsColor.primary.opacity(0.08) : Color.clear)
            .clipShape(RoundedRectangle(cornerRadius: 12, style: .continuous))
            .contentShape(Rectangle())
        }
        .buttonStyle(RatsNavigationButtonStyle())
        .accessibilityLabel(destination.label)
        .accessibilityAddTraits(isActive(destination) ? .isSelected : [])
    }
}

private struct RatsBottomNavigation: View {
    let active: MainNavigationDestination
    let select: (MainNavigationDestination) -> Void
    let openMore: () -> Void

    @Namespace private var selectionAnimation

    var body: some View {
        navigationItems
            .padding(6)
            .frame(maxWidth: 430)
            .bottomNavigationGlassSurface()
            .padding(.horizontal, 12)
            .padding(.top, 7)
            .padding(.bottom, 4)
            .frame(maxWidth: .infinity)
    }

    private var navigationItems: some View {
        HStack(spacing: 2) {
            ForEach(MainNavigationDestination.phoneCases) { destination in
                Button {
                    withAnimation(.snappy(duration: 0.28, extraBounce: 0.08)) {
                        if destination == .more { openMore() }
                        else { select(destination) }
                    }
                } label: {
                    VStack(spacing: 3) {
                        RatsGlyphView(
                            glyph: destination.glyph,
                            color: active == destination ? RatsColor.primary : RatsColor.secondary
                        )
                        .frame(width: 20, height: 20)

                        Text(destination.label)
                            .font(RatsFont.body(9.5, weight: active == destination ? .semibold : .medium))
                            .foregroundStyle(active == destination ? RatsColor.primary : RatsColor.secondary)
                            .lineLimit(1)
                    }
                    .frame(maxWidth: .infinity, minHeight: 48)
                    .background {
                        if active == destination {
                            RoundedRectangle(cornerRadius: 17, style: .continuous)
                                .fill(RatsColor.primary.opacity(0.10))
                                .overlay {
                                    RoundedRectangle(cornerRadius: 17, style: .continuous)
                                        .stroke(.white.opacity(0.32), lineWidth: 0.75)
                                }
                                .matchedGeometryEffect(id: "active-navigation", in: selectionAnimation)
                        }
                    }
                    .contentShape(Rectangle())
                }
                .buttonStyle(RatsNavigationButtonStyle())
                .accessibilityLabel(destination.label)
                .accessibilityAddTraits(active == destination ? .isSelected : [])
            }
        }
    }
}

private extension View {
    @ViewBuilder
    func bottomNavigationGlassSurface() -> some View {
        if #available(iOS 26.0, *) {
            self
                .glassEffect(
                    .regular.tint(RatsColor.card.opacity(0.16)),
                    in: .rect(cornerRadius: 27)
                )
                .overlay {
                    RoundedRectangle(cornerRadius: 27, style: .continuous)
                        .stroke(.white.opacity(0.30), lineWidth: 0.75)
                }
                .shadow(color: RatsColor.primary.opacity(0.13), radius: 18, y: 8)
        } else {
            self
                .background {
                    ZStack {
                        RoundedRectangle(cornerRadius: 27, style: .continuous)
                            .fill(.ultraThinMaterial)
                        RoundedRectangle(cornerRadius: 27, style: .continuous)
                            .fill(RatsColor.card.opacity(0.62))
                    }
                }
                .overlay {
                    RoundedRectangle(cornerRadius: 27, style: .continuous)
                        .stroke(.white.opacity(0.44), lineWidth: 1)
                }
                .shadow(color: RatsColor.primary.opacity(0.11), radius: 16, y: 7)
        }
    }
}

private struct RatsNavigationButtonStyle: ButtonStyle {
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .scaleEffect(configuration.isPressed ? 0.94 : 1)
            .opacity(configuration.isPressed ? 0.72 : 1)
            .animation(.easeOut(duration: 0.12), value: configuration.isPressed)
    }
}

struct RouteDestinationView: View {
    let model: AppModel
    let route: AppRoute

    @ViewBuilder
    var body: some View {
        switch route {
        case .decision(let id): DecisionDetailView(model: model, decisionID: id)
        case let .agendaItem(ksinr, item): AgendaItemRouteView(model: model, ksinr: ksinr, itemNumber: item)
        case .movement(let id): MovementDetailView(model: model, clusterID: id)
        case .ideas:
            // Derselbe Schalter wie im Mehr-Menü; ohne ihn ist die Seite im
            // Web ein 404, hier ein ehrlicher Leerzustand.
            if model.feature("ideen-anderswo") {
                IdeasView(model: model)
            } else if !model.featuresLoaded {
                RatsLoadingState(message: "Ideen werden geladen …")
            } else {
                RatsEmptyState(
                    title: "Noch nicht freigeschaltet",
                    message: "Die Ideen aus anderen Städten sind in der App noch nicht da.",
                    symbol: .lightbulb
                )
                .padding(20)
            }
        case let .sessions(ksinr, tops): SessionRouteView(model: model, ksinr: ksinr, tops: tops)
        case let .followAlong(ksinr, item): FollowAlongRouteView(model: model, ksinr: ksinr, item: item)
        case .person(let slug): PublicProfileView(model: model, kind: .person, key: slug)
        case .topic(let slug): PublicProfileView(model: model, kind: .topic, key: slug)
        case .place(let id): PublicProfileView(model: model, kind: .place, key: id)
        case let .district(id, project):
            // Der Schalter gilt auch für Links: Bis 10/2026 öffnete
            // `/karte?ort=` die Karte auch dort, wo „Mein Viertel" aus ist —
            // im Web ist die Seite dann ein 404.
            if model.feature("mein-viertel") {
                CityMapView(model: model, placeID: id, projectID: project)
            } else if !model.featuresLoaded {
                RatsLoadingState(message: "Mein Viertel wird geladen …")
            } else {
                RatsEmptyState(
                    title: "Mein Viertel ist noch nicht da",
                    message: "Diese Ansicht ist in der App noch nicht freigeschaltet.",
                    symbol: .mapPin
                )
                .padding(20)
            }
        case .quiz(let area): QuizView(model: model, area: area)
        case .subscriptions: CommitteeSubscriptionsView(model: model)
        case .analysis: CouncilInsightsView(model: model)
        case .saved: SavedCouncilView(model: model)
        case .admin: AdminView(model: model)
        case .majorities: MajorityCalculatorView(model: model)
        case .sessionFolder(let ksinr): SessionFolderRouteView(model: model, ksinr: ksinr)
        case .notes: NotesOverviewView(model: model)
        case .sharedAnswer(let token): SharedAnswerView(model: model, token: token)
        case .web(let url): ExternalWebView(url: url)
        default: EmptyView()
        }
    }
}
