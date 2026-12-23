import RatslotseAPI
import RatslotseDesign
import SwiftUI

// MARK: - An invite to a shared note

/// `/notiz-einladung` in the app.
///
/// Drawn natively: who invites, to what, and every state from loading to
/// „gilt nicht mehr" (Tim 04.12.2026 on the first version, a web view with one
/// sentence and a button: „nur so eine riesenweiße Karte"). Only the step that
/// needs the data key runs in the notes page, loaded **hidden**
/// (`EmbeddedNotesView`, mode `invite`); it answers with one event. Afterwards
/// the app goes to the agenda item or decision and opens the note there.
struct NoteInviteSheet: View {
    let model: AppModel
    let request: NoteInviteRequest

    @Environment(\.dismiss) private var dismiss
    @State private var phase: Phase = .loading
    @State private var facts: InviteFacts?
    /// The hidden page runs (one per attempt: `run`).
    @State private var joining = false
    @State private var run = 0
    @State private var key: (dk: Data, keyVersion: Int)?
    @State private var declining = false
    @State private var fehler: String?

    enum Phase: Equatable {
        case loading, ready, waiting, declined, unconfirmed, signedOut, unavailable
        case gone(String)
    }

    var body: some View {
        VStack(spacing: 0) {
            RatsSheetHeader("Einladung", leadingGlyph: .x, leadingAction: { dismiss() })
            ScrollView {
                VStack(alignment: .leading, spacing: 14) {
                    InviteHero(phase: phase, facts: facts, joining: joining, me: model.user?.displayName)
                    if let facts, [.ready, .waiting].contains(phase) {
                        InviteTargetCard(facts: facts)
                    } else if phase == .loading {
                        RatsLoadingState(message: "Einladung wird geöffnet")
                    }
                }
                .padding(18)
            }
            .scrollBounceBehavior(.basedOnSize)
        }
        .background(RatsColor.page.ignoresSafeArea())
        .safeAreaInset(edge: .bottom, spacing: 0) { actions }
        .background { engine }
        // Again once the account or the switches arrive — a link opens the
        // app cold, before either is there.
        .task(id: "\(model.user?.id ?? 0)|\(model.featuresLoaded)|\(model.session == .loading)") { await laden() }
        .task(id: phase == .waiting) { await warten() }
        .sheet(item: Binding(get: { phase == .signedOut ? model.authPresentation : nil },
                             set: { model.authPresentation = $0 })) { presentation in
            AuthFlowView(model: model, initial: presentation).ratsLargeSheet()
        }
    }

    // MARK: Actions

    @ViewBuilder
    private var actions: some View {
        VStack(spacing: 10) {
            if let fehler {
                Text(fehler)
                    .font(RatsFont.body(13))
                    .foregroundStyle(RatsColor.danger)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .fixedSize(horizontal: false, vertical: true)
            }
            switch phase {
            case .loading:
                EmptyView()
            case .signedOut:
                Button { model.authPresentation = .login } label: { wide("Anmelden", glyph: .doorOpen) }
                    .buttonStyle(PrimaryButtonStyle())
            case .ready:
                if let facts {
                    NotesLockGate(model: model, wofuer: "Punkt",
                                  einleitung: "Richte deine Notizen ein, dann bist du dabei.") { dk, keyVersion in
                        joinButtons(facts, dk: dk, keyVersion: keyVersion)
                    }
                }
            case .waiting:
                HStack(spacing: 10) {
                    ProgressView().tint(RatsColor.primary)
                    Text("Wartet auf die Übergabe")
                        .font(RatsFont.body(14, weight: .semibold))
                        .foregroundStyle(RatsColor.text)
                    Spacer(minLength: 0)
                }
                .frame(minHeight: 44)
                Button { dismiss() } label: { wide("Später weitermachen") }
                    .buttonStyle(SecondaryButtonStyle())
            case .gone, .declined, .unconfirmed, .unavailable:
                Button { dismiss() } label: { wide("Schließen") }
                    .buttonStyle(SecondaryButtonStyle())
            }
        }
        .padding(.horizontal, 18)
        .padding(.top, phase == .loading ? 0 : 12)
        .padding(.bottom, 10)
        .background(RatsColor.page.ignoresSafeArea(edges: .bottom))
        .overlay(alignment: .top) {
            if phase != .loading { Rectangle().fill(RatsColor.separator).frame(height: 1) }
        }
    }

    @ViewBuilder
    private func joinButtons(_ facts: InviteFacts, dk: Data, keyVersion: Int) -> some View {
        VStack(spacing: 8) {
            if facts.alreadyMember {
                Button { beigetreten(facts.pending(noteID: facts.noteID)) } label: {
                    wide("Zur Notiz", glyph: .arrowRight)
                }
                .buttonStyle(PrimaryButtonStyle())
            } else {
                Button { beitreten(dk: dk, keyVersion: keyVersion) } label: {
                    HStack(spacing: 8) {
                        if joining {
                            ProgressView().tint(RatsColor.primaryText)
                        } else {
                            RatsIcon(.usersRound, size: 15)
                        }
                        Text(joining ? "Tritt bei …" : "Beitreten")
                    }
                    .frame(maxWidth: .infinity)
                }
                .buttonStyle(PrimaryButtonStyle())
                .disabled(joining || declining)
                #if DEBUG
                // Visual QA without tapping: join right away (`RATSLOTSE_DEBUG_INVITE_JOIN=1`).
                .onAppear {
                    if ratsDebugValue("RATSLOTSE_DEBUG_INVITE_JOIN") != nil, run == 0 {
                        beitreten(dk: dk, keyVersion: keyVersion)
                    }
                }
                #endif
                if facts.byAddress {
                    Button { Task { await ablehnen() } } label: {
                        Text(declining ? "Lehnt ab …" : "Ablehnen")
                            .font(RatsFont.body(14, weight: .semibold))
                            .foregroundStyle(RatsColor.secondary)
                            .frame(maxWidth: .infinity, minHeight: 40)
                    }
                    .buttonStyle(RatsPlainButtonStyle())
                    .disabled(joining || declining)
                }
            }
        }
    }

    private func wide(_ title: String, glyph: RatsGlyph? = nil) -> some View {
        HStack(spacing: 8) {
            if let glyph { RatsIcon(glyph, size: 15) }
            Text(title)
        }
        .frame(maxWidth: .infinity)
    }

    /// The notes page, hidden — it joins with the data key and reports back.
    @ViewBuilder
    private var engine: some View {
        if joining, let key,
           let config = EmbeddedNotesConfig.invite(model: model, dk: key.dk, keyVersion: key.keyVersion,
                                                   request: request) {
            EmbeddedNotesView(model: model, config: config) { event in
                switch event {
                case .opened(let pending):
                    beigetreten(pending)
                case .accepted:
                    joining = false
                    facts?.accepted = true
                    withAnimation(.easeOut(duration: 0.25)) { phase = .waiting }
                case .failed(let message):
                    joining = false
                    fehler = message
                case .changed:
                    break
                }
            }
            .id(run)
            .frame(width: 1, height: 1)
            .opacity(0.01)
            .allowsHitTesting(false)
            .accessibilityHidden(true)
        }
    }

    // MARK: Steps

    private func laden() async {
        #if DEBUG
        if let stand = ratsDebugValue("RATSLOTSE_DEBUG_INVITE") {
            (phase, facts) = InviteFacts.fixture(stand)
            joining = stand == "joining"
            return
        }
        #endif
        guard model.session != .loading, model.featuresLoaded else { phase = .loading; return }
        guard model.user != nil else { phase = .signedOut; return }
        guard model.feature("notizen-teilen") else { phase = .unavailable; return }
        do {
            if let address = request.address {
                guard let id = NoteInviteID.checked(address) else { phase = .gone(Self.unvollstaendig); return }
                let info: NoteInvitation = try await model.api.get("/api/note-invites/address/\(id)")
                facts = InviteFacts(info)
                phase = info.accepted && !info.alreadyMember && info.grant == nil ? .waiting : .ready
            } else {
                guard let id = NoteInviteID.checked(request.inviteID), request.secret?.isEmpty == false else {
                    phase = .gone(Self.unvollstaendig)
                    return
                }
                let info: NoteInviteInfo = try await model.api.get("/api/note-invites/\(id)")
                facts = InviteFacts(info)
                phase = .ready
            }
        } catch let error as APIError where error.statusCode == 403 && request.address == nil {
            phase = .unconfirmed
        } catch let error as APIError where error.statusCode == 404 || error.statusCode == 410 {
            phase = .gone("Lass dich noch einmal einladen.")
        } catch {
            phase = .gone((error as? APIError)?.message ?? "Die Einladung lässt sich gerade nicht laden.")
        }
    }

    private static let unvollstaendig = "Der Link ist unvollständig. Lass ihn dir noch einmal schicken."

    private func beitreten(dk: Data, keyVersion: Int) {
        fehler = nil
        key = (dk, keyVersion)
        run += 1
        joining = true
    }

    /// Accepted by address: ask again until a member has handed the note
    /// over, then join — as the web page does (every 4 s, after 15 min every 30 s).
    private func warten() async {
        guard phase == .waiting, let id = NoteInviteID.checked(request.address) else { return }
        var asked = 0
        while true {
            try? await Task.sleep(for: .seconds(asked < 225 ? 4 : 30))
            asked += 1
            guard !Task.isCancelled, phase == .waiting, !joining else { return }
            let info: NoteInvitation
            do {
                info = try await model.api.get("/api/note-invites/address/\(id)")
            } catch let e as APIError where e.statusCode == 404 || e.statusCode == 410 {
                phase = .gone("Lass dich noch einmal einladen.")
                return
            } catch { continue }
            facts = InviteFacts(info)
            if info.alreadyMember, let facts {
                beigetreten(facts.pending(noteID: info.noteID))
                return
            }
            // Open again (started over on another device), or handed over
            // while the notes are locked here: the lock and the button.
            if info.accepted && info.grant == nil { continue }
            // Before the phase changes: that ends this task, and with it a
            // request still on its way.
            let k = info.accepted ? await keyVersion() : nil
            phase = .ready
            if let k, let dk = model.notesKey(version: k) { beitreten(dk: dk, keyVersion: k) }
            return
        }
    }

    private func keyVersion() async -> Int? {
        if let key { return key.keyVersion }
        let state: NoteKeysState? = try? await model.api.get("/api/notes/keys")
        return state?.keys?.keyVersion
    }

    private func ablehnen() async {
        guard let id = NoteInviteID.checked(request.address) else { return }
        declining = true
        defer { declining = false }
        do {
            try await model.api.sendVoid("/api/note-invites/address/\(id)/decline", method: .post)
            withAnimation(.easeOut(duration: 0.25)) { phase = .declined }
        } catch {
            fehler = (error as? APIError)?.message ?? "Das hat nicht geklappt."
        }
    }

    private func beigetreten(_ pending: PendingSharedNote) {
        joining = false
        model.pendingSharedNote = pending
        dismiss()
        if let route = pending.route { model.handle(route: route) }
    }
}

// MARK: - What the invite says

struct InviteFacts: Equatable {
    let inviter: String
    let targetKind: String
    let targetKey: String
    let title: String?
    let expiresAt: String
    let noteID: String
    let alreadyMember: Bool
    var accepted: Bool
    let byAddress: Bool

    init(_ i: NoteInviteInfo) {
        inviter = i.inviterName
        targetKind = i.targetKind
        targetKey = i.targetKey
        title = i.targetTitle
        expiresAt = i.expiresAt
        noteID = i.noteID
        alreadyMember = i.alreadyMember
        accepted = false
        byAddress = false
    }

    init(_ i: NoteInvitation) {
        inviter = i.inviterName
        targetKind = i.targetKind
        targetKey = i.targetKey
        title = i.targetTitle
        expiresAt = i.expiresAt
        noteID = i.noteID
        alreadyMember = i.alreadyMember
        accepted = i.accepted
        byAddress = true
    }

    init(inviter: String, targetKind: String, targetKey: String, title: String?, expiresAt: String,
         alreadyMember: Bool = false, accepted: Bool = false, byAddress: Bool = false) {
        self.inviter = inviter
        self.targetKind = targetKind
        self.targetKey = targetKey
        self.title = title
        self.expiresAt = expiresAt
        noteID = "fixture"
        self.alreadyMember = alreadyMember
        self.accepted = accepted
        self.byAddress = byAddress
    }

    func pending(noteID: String) -> PendingSharedNote {
        PendingSharedNote(targetKind: targetKind, targetKey: targetKey, noteID: noteID)
    }

    var isDecision: Bool { targetKind == "decision" }
    var kindLabel: String { isDecision ? "Beschluss" : "Tagesordnungspunkt" }
    var kindGlyph: RatsGlyph { isDecision ? .badgeCheck : .listOrdered }

    #if DEBUG
    /// Visual QA without an invite (`RATSLOTSE_DEBUG_INVITE=link|address|member|joining|waiting|gone|declined|unconfirmed|signedOut`).
    static func fixture(_ stand: String) -> (NoteInviteSheet.Phase, InviteFacts?) {
        let f = InviteFacts(
            inviter: "Ratsfrau Meyer", targetKind: "agenda_item", targetKey: "5120|Ö 7",
            title: "Neugestaltung des Schlossplatzes: Ergebnisse der Bürgerbeteiligung und weiteres Vorgehen",
            expiresAt: "2026-12-11T18:00:00", alreadyMember: stand == "member",
            accepted: stand == "waiting", byAddress: stand == "address" || stand == "waiting")
        switch stand {
        case "waiting": return (.waiting, f)
        case "gone": return (.gone("Lass dich noch einmal einladen."), nil)
        case "declined": return (.declined, f)
        case "unconfirmed": return (.unconfirmed, nil)
        case "signedOut": return (.signedOut, nil)
        case "loading": return (.loading, nil)
        default: return (.ready, f)
        }
    }
    #endif
}

// MARK: - The head: who invites, Lotti, one sentence

private struct InviteHero: View {
    let phase: NoteInviteSheet.Phase
    let facts: InviteFacts?
    let joining: Bool
    let me: String?

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            HStack(alignment: .bottom, spacing: 12) {
                if let facts, [.ready, .waiting].contains(phase) {
                    InviteAvatars(inviter: facts.inviter, me: me, joined: facts.alreadyMember)
                } else {
                    RatsIcon(glyph, size: 20)
                        .foregroundStyle(RatsColor.primary)
                        .frame(width: 52, height: 52)
                        .background(RatsColor.card)
                        .overlay(Circle().stroke(RatsColor.boardBorder))
                        .clipShape(Circle())
                        .accessibilityHidden(true)
                }
                Spacer(minLength: 0)
                LottiSpriteView(animation: lotti)
                    .frame(width: 104, height: 104)
                    .padding(.vertical, -14)
                    .padding(.trailing, -6)
                    .accessibilityHidden(true)
            }
            VStack(alignment: .leading, spacing: 6) {
                Text("Gemeinsame Notiz".uppercased())
                    .font(RatsFont.mono(9, weight: .semibold))
                    .tracking(1)
                    .foregroundStyle(RatsColor.signalInk)
                Text(title)
                    .font(RatsFont.title(26))
                    .foregroundStyle(RatsColor.text)
                    .fixedSize(horizontal: false, vertical: true)
                Text(message)
                    .font(RatsFont.body(14))
                    .foregroundStyle(RatsColor.bodyText)
                    .lineSpacing(2)
                    .fixedSize(horizontal: false, vertical: true)
            }
            .accessibilityElement(children: .combine)
        }
        .padding(18)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(RatsColor.board)
        .overlay(RoundedRectangle(cornerRadius: RatsRadius.panel, style: .continuous).stroke(RatsColor.boardBorder))
        .clipShape(RoundedRectangle(cornerRadius: RatsRadius.panel, style: .continuous))
        .animation(.easeOut(duration: 0.25), value: phase)
    }

    /// Each pose belongs to a state (Designsprache § 1): waving at the
    /// invite, juggling while it works, waiting for the handover.
    private var lotti: LottiAnimation {
        if joining { return .juggling }
        switch phase {
        case .loading: return .juggling
        case .ready, .signedOut: return facts?.alreadyMember == true ? .like : .wave
        case .waiting: return .waiting
        case .declined: return .bow
        case .unconfirmed: return .question
        case .gone, .unavailable: return .sad
        }
    }

    private var glyph: RatsGlyph {
        switch phase {
        case .signedOut: .doorOpen
        case .unconfirmed: .mailWarning
        case .gone, .declined, .unavailable: .circleX
        default: .usersRound
        }
    }

    private var title: String {
        switch phase {
        case .loading: "Einen Moment"
        case .signedOut: "Du bist eingeladen"
        case .unavailable: "Noch nicht freigeschaltet"
        case .unconfirmed: "Erst die E-Mail bestätigen"
        case .gone: "Gilt nicht mehr"
        case .declined: "Abgelehnt"
        case .waiting: "Angenommen"
        case .ready:
            facts?.alreadyMember == true ? "Du bist schon dabei" : "\(facts?.inviter ?? "Jemand") lädt dich ein"
        }
    }

    private var message: String {
        switch phase {
        case .loading: "Die Einladung wird geöffnet."
        case .signedOut: "Melde dich an, dann geht es hier weiter."
        case .unavailable: "Gemeinsame Notizen kommen bald in die App."
        case .unconfirmed: "Danach geht es hier weiter."
        case .gone(let why): why
        case .declined: "Die Einladung ist weg."
        case .waiting: "Sobald jemand aus der Notiz online ist, bist du dabei."
        case .ready:
            facts?.alreadyMember == true
                ? "Die Notiz liegt am \(facts?.kindLabel ?? "Punkt")."
                : "Ihr schreibt gemeinsam an einer Notiz, live."
        }
    }
}

/// Two circles: who invites, and you — dashed until you are in
/// (Designsprache § 4: gestrichelt = noch nicht fertig).
private struct InviteAvatars: View {
    let inviter: String
    let me: String?
    let joined: Bool

    var body: some View {
        HStack(spacing: -12) {
            Text(Self.initials(inviter))
                .font(RatsFont.title(19))
                .foregroundStyle(RatsColor.primaryText)
                .frame(width: 52, height: 52)
                .background(Circle().fill(RatsColor.primary))
                .overlay(Circle().stroke(RatsColor.board, lineWidth: 3))
                .zIndex(1)
            Text(me.map(Self.initials) ?? "Du")
                .font(RatsFont.title(17))
                .foregroundStyle(RatsColor.primary)
                .frame(width: 52, height: 52)
                .background(Circle().fill(RatsColor.card))
                .overlay(
                    Circle().strokeBorder(RatsColor.primary.opacity(joined ? 0.5 : 0.45),
                                          style: StrokeStyle(lineWidth: 1.5, dash: joined ? [] : [4, 3]))
                )
        }
        .accessibilityElement()
        .accessibilityLabel("\(inviter) und du")
    }

    static func initials(_ name: String) -> String {
        let teile = name.split(separator: " ").filter { $0.first?.isLetter == true }
        let zeichen = teile.count >= 2 ? [teile.first!, teile.last!] : Array(teile.prefix(1))
        let s = zeichen.compactMap(\.first).map { String($0).uppercased() }.joined()
        return s.isEmpty ? "?" : s
    }
}

// MARK: - What it is about

private struct InviteTargetCard: View {
    let facts: InviteFacts

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            HStack(spacing: 7) {
                RatsIcon(facts.kindGlyph, size: 12)
                Text(facts.kindLabel.uppercased())
                    .font(RatsFont.mono(9, weight: .semibold))
                    .tracking(0.9)
            }
            .foregroundStyle(RatsColor.primary)
            Text(facts.title ?? "Ohne Titel")
                .font(RatsFont.title(19, weight: .semibold))
                .foregroundStyle(RatsColor.text)
                .lineSpacing(1)
                .lineLimit(5)
                .fixedSize(horizontal: false, vertical: true)
            Rectangle().fill(RatsColor.separator).frame(height: 1)
            ViewThatFits(in: .horizontal) {
                HStack(spacing: 16) { factRows }
                VStack(alignment: .leading, spacing: 8) { factRows }
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .ratsCard()
        .accessibilityElement(children: .combine)
    }

    @ViewBuilder
    private var factRows: some View {
        fact(.lock, "Nur für Eingeladene")
        if let bis = RatsDate.short(facts.expiresAt) {
            fact(.clock, "Gilt bis \(bis)")
        }
    }

    private func fact(_ glyph: RatsGlyph, _ text: String) -> some View {
        HStack(spacing: 6) {
            RatsIcon(glyph, size: 12)
                .foregroundStyle(RatsColor.muted)
            Text(text)
                .font(RatsFont.body(12, weight: .medium))
                .foregroundStyle(RatsColor.secondary)
                .lineLimit(1)
        }
    }
}
