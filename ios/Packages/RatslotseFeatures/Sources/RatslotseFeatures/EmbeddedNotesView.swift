import RatslotseAPI
import RatslotseDesign
import SwiftUI
import UIKit
import WebKit

// MARK: - Shared notes, embedded

/// The shared notes in the app — **the one place with a web view**.
///
/// Tim's decision 04.12.2026: shared notes are a live Yjs document edited
/// with TipTap and sealed end to end (`lib/shared-note-*.ts`); there is no
/// native counterpart, and a second implementation would drift from the web
/// in the format. So the app shows the web's own code, built into one page
/// (`web/frontend/embed/notiz`, `npm run embed:notiz` →
/// `Resources/shared-note.html`).
///
/// - The page loads with the **server's address as its origin**: a secure
///   context for WebCrypto, and the live socket reaches the server as on the
///   web. Nothing else comes from the network — CSS and JS are inline.
/// - It has **no session**: every request goes through the app
///   (`EmbeddedNotesBridge.allows` decides which), which adds the token.
/// - The **data key** goes in once, as raw bytes, and becomes a
///   non-extractable key there. It never leaves the device.
/// - Links leave the page: to the app's own pages, or to Safari.
struct EmbeddedNotesView: UIViewRepresentable {
    let model: AppModel
    let config: EmbeddedNotesConfig
    var onEvent: (EmbeddedNotesEvent) -> Void = { _ in }

    @Environment(\.colorScheme) private var colorScheme

    func makeCoordinator() -> Coordinator { Coordinator(model: model, onEvent: onEvent) }

    func makeUIView(context: Context) -> WKWebView {
        let controller = WKUserContentController()
        controller.addScriptMessageHandler(context.coordinator, contentWorld: .page, name: "ratslotse")
        controller.add(context.coordinator, name: "ratslotseEvent")
        var startConfig = config
        startConfig.dark = colorScheme == .dark
        if let data = try? JSONEncoder().encode(startConfig), let json = String(data: data, encoding: .utf8) {
            controller.addUserScript(WKUserScript(source: "window.__RATSLOTSE__ = \(json);",
                                                  injectionTime: .atDocumentStart, forMainFrameOnly: true))
        }
        let configuration = WKWebViewConfiguration()
        configuration.userContentController = controller
        // Nothing of the page stays on the device after the sheet closes.
        configuration.websiteDataStore = .nonPersistent()
        let web = WKWebView(frame: .zero, configuration: configuration)
        web.navigationDelegate = context.coordinator
        web.uiDelegate = context.coordinator
        web.isOpaque = false
        web.backgroundColor = .clear
        web.scrollView.keyboardDismissMode = .interactive
#if DEBUG
        if #available(iOS 16.4, *) { web.isInspectable = true }
#endif
        context.coordinator.origin = model.api.url(forPath: "/")
        if let url = Bundle.main.url(forResource: "shared-note", withExtension: "html"),
           let html = try? String(contentsOf: url, encoding: .utf8) {
            web.loadHTMLString(html, baseURL: context.coordinator.origin)
        }
        return web
    }

    func updateUIView(_ web: WKWebView, context: Context) {
        context.coordinator.onEvent = onEvent
        web.evaluateJavaScript("window.ratslotseTheme && window.ratslotseTheme(\(colorScheme == .dark))")
    }

    static func dismantleUIView(_ web: WKWebView, coordinator: Coordinator) {
        // The controller holds its handlers strongly — let go of the coordinator.
        web.configuration.userContentController.removeAllScriptMessageHandlers()
        web.stopLoading()
    }

    @MainActor
    final class Coordinator: NSObject, WKScriptMessageHandlerWithReply, WKScriptMessageHandler,
                             WKNavigationDelegate, WKUIDelegate {
        let model: AppModel
        var onEvent: (EmbeddedNotesEvent) -> Void
        var origin: URL?

        init(model: AppModel, onEvent: @escaping (EmbeddedNotesEvent) -> Void) {
            self.model = model
            self.onEvent = onEvent
        }

        // MARK: Requests from the page

        func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage,
                                   replyHandler: @escaping @MainActor @Sendable (Any?, String?) -> Void) {
            guard let body = message.body as? [String: Any],
                  let method = body["method"] as? String, let path = body["path"] as? String else {
                replyHandler(nil, "Ungültige Anfrage.")
                return
            }
            // Geprüft und weitergereicht wird DERSELBE Pfad (`forward`).
            guard let (apiPath, query) = EmbeddedNotesBridge.forward(method: method, path: path) else {
                replyHandler(["status": 403, "body": #"{"detail":"Nicht erlaubt."}"#], nil)
                return
            }
            let binary = body["binary"] as? Bool ?? false
            let payload = (body["body"] as? String).map { Data($0.utf8) }
            let api = model.api
            Task { @MainActor in
                do {
                    let r = try await api.passThrough(method: method, path: apiPath, query: query, body: payload)
                    replyHandler([
                        "status": r.status,
                        "body": binary ? r.body.base64EncodedString() : String(decoding: r.body, as: UTF8.self),
                        "contentType": r.contentType ?? "",
                    ], nil)
                } catch {
                    replyHandler(["status": 0, "body": ""], nil)
                }
            }
        }

        // MARK: Events from the page

        func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage) {
            guard let body = message.body as? [String: Any], let type = body["type"] as? String else { return }
            switch type {
            case "changed":
                onEvent(.changed(notes: body["notes"] as? Int ?? 0, invitations: body["invitations"] as? Int ?? 0))
            case "opened":
                guard let kind = body["target_kind"] as? String, let key = body["target_key"] as? String,
                      let note = body["note_id"] as? String else { return }
                onEvent(.opened(PendingSharedNote(targetKind: kind, targetKey: key, noteID: note)))
            case "accepted":
                onEvent(.accepted)
            case "failed":
                onEvent(.failed(body["message"] as? String ?? "Das hat nicht geklappt."))
            case "share":
                if let raw = body["url"] as? String, let url = URL(string: raw) { teilen(url) }
            case "copy":
                if let text = body["text"] as? String {
                    UIPasteboard.general.string = text
                    model.alertMessage = "Link kopiert."
                }
            default:
                break
            }
        }

        private func teilen(_ url: URL) {
            let sheet = UIActivityViewController(activityItems: [url], applicationActivities: nil)
            guard let top = Self.topController() else { return }
            sheet.popoverPresentationController?.sourceView = top.view
            sheet.popoverPresentationController?.sourceRect = CGRect(x: top.view.bounds.midX, y: top.view.bounds.midY,
                                                                     width: 0, height: 0)
            top.present(sheet, animated: true)
        }

        private static func topController() -> UIViewController? {
            let scene = UIApplication.shared.connectedScenes.compactMap { $0 as? UIWindowScene }
                .first { $0.activationState == .foregroundActive }
            var top = scene?.keyWindow?.rootViewController
            while let next = top?.presentedViewController { top = next }
            return top
        }

        // MARK: Navigation

        /// Only the page itself loads here; every link leaves it — the app's
        /// own pages open in the app, the rest in Safari.
        func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction,
                     decisionHandler: @escaping @MainActor @Sendable (WKNavigationActionPolicy) -> Void) {
            guard let url = action.request.url else { return decisionHandler(.cancel) }
            if action.navigationType == .other, action.targetFrame?.isMainFrame == true,
               url.absoluteString == origin?.absoluteString || url.scheme == "about" {
                return decisionHandler(.allow)
            }
            decisionHandler(.cancel)
            if action.navigationType == .linkActivated { oeffnen(url) }
        }

        func webView(_ webView: WKWebView, createWebViewWith configuration: WKWebViewConfiguration,
                     for action: WKNavigationAction, windowFeatures: WKWindowFeatures) -> WKWebView? {
            if let url = action.request.url { oeffnen(url) }
            return nil
        }

        private func oeffnen(_ url: URL) {
            guard url.scheme == "https" || url.scheme == "http" else { return }
            if let route = model.router.route(for: url), case .web = route {
                UIApplication.shared.open(url)
            } else if let route = model.router.route(for: url) {
                model.handle(route: route)
            }
        }
    }
}

/// What the page needs to start (`window.__RATSLOTSE__`, `bridge.ts`).
struct EmbeddedNotesConfig: Encodable {
    struct Me: Encodable { let id: Int; let name: String }
    struct Target: Encodable {
        let kind: String
        let key: String
        /// The item's title in the council's system, as in `NoteUpload`.
        var title: String?
        var ownText: String?
        var openNote: String?
        /// Create a note right away — the app showed the empty state itself.
        var create: Create?
    }
    struct Create: Encodable { let withOwnText: Bool }
    struct Invite: Encodable { let id: String?; let secret: String?; let address: String? }

    let mode: String
    let me: Me
    let keyVersion: Int
    /// The data key, base64 — the page imports it as non-extractable and
    /// empties this field.
    let dk: String
    var dark = false
    var rows = 8
    var target: Target?
    var invite: Invite?

    @MainActor
    static func panel(model: AppModel, dk: Data, keyVersion: Int, kind: String, key: String, title: String?,
                      ownText: String?, openNote: String?, create: Create? = nil,
                      rows: Int = 8) -> EmbeddedNotesConfig? {
        guard let user = model.user else { return nil }
        return EmbeddedNotesConfig(mode: "panel", me: Me(id: user.id, name: user.displayName ?? "Ich"),
                                   keyVersion: keyVersion, dk: dk.base64EncodedString(), rows: rows,
                                   target: Target(kind: kind, key: key, title: title, ownText: ownText,
                                                  openNote: openNote, create: create))
    }

    @MainActor
    static func invite(model: AppModel, dk: Data, keyVersion: Int, request: NoteInviteRequest) -> EmbeddedNotesConfig? {
        guard let user = model.user else { return nil }
        return EmbeddedNotesConfig(mode: "invite", me: Me(id: user.id, name: user.displayName ?? "Ich"),
                                   keyVersion: keyVersion, dk: dk.base64EncodedString(),
                                   invite: Invite(id: request.inviteID, secret: request.secret, address: request.address))
    }
}

enum EmbeddedNotesEvent {
    case changed(notes: Int, invitations: Int)
    case opened(PendingSharedNote)
    /// Invite by address accepted; a member still has to hand the note over.
    case accepted
    case failed(String)
}

/// After joining: which shared note to open, and where it belongs.
struct PendingSharedNote: Equatable {
    let targetKind: String
    let targetKey: String
    let noteID: String

    /// The agenda item or decision the note belongs to.
    var route: AppRoute? { Self.route(kind: targetKind, key: targetKey) }

    /// Where a note lives: `decision` + id, or `agenda_item` + `ksinr|item`.
    static func route(kind: String, key: String) -> AppRoute? {
        if kind == "decision" { return Int(key).map { .decision(id: $0) } }
        let parts = key.split(separator: "|", maxSplits: 1).map(String.init)
        guard parts.count == 2, let ksinr = Int(parts[0]) else { return nil }
        // Behind the number (`council/item_place.py`): „ (entfallen)" for an
        // item that is gone — then the session — and „ (2)" for a second note.
        if parts[1].hasSuffix(" (entfallen)") { return .sessions(ksinr: ksinr, tops: []) }
        return .agendaItem(ksinr: ksinr, item: parts[1].components(separatedBy: " (")[0])
    }
}

struct NoteInviteRequest: Identifiable, Equatable {
    let inviteID: String?
    let address: String?
    let secret: String?
    /// For `.sheet(item:)` — the invite, not its secret.
    var id: String { "\(inviteID ?? "")|\(address ?? "")" }
}

// MARK: - The sheet at an agenda item or decision

/// „Gemeinsame Notizen" of one target, opened from „Meine Notiz".
///
/// With nothing there yet, the app draws the start itself — what it is, how
/// it goes, the own note to begin with — and opens the page only with
/// „Anlegen" (`create`). Otherwise the page fills the sheet; the editor gets
/// as many lines as there is room for.
struct SharedNotesSheet: View {
    let model: AppModel
    let dk: Data
    let keyVersion: Int
    let targetKind: String
    let targetKey: String
    var title: String?
    var itemTitle: String?
    var openNote: String?
    var onChanged: (Int, Int) -> Void = { _, _ in }

    @Environment(\.dismiss) private var dismiss
    @State private var ownText: String?
    @State private var leer: Bool?
    @State private var mitText = true
    @State private var create: EmbeddedNotesConfig.Create?

    private var zu: Bool { model.notesKey == nil }

    var body: some View {
        VStack(spacing: 0) {
            RatsSheetHeader("Gemeinsam", leadingTitle: "Fertig", leadingAction: { dismiss() })
            if let title { context(title) }
            if leer == true && create == nil {
                start
            } else if leer == false || create != nil {
                GeometryReader { geo in
                    if let config = EmbeddedNotesConfig.panel(
                        model: model, dk: dk, keyVersion: keyVersion, kind: targetKind, key: targetKey,
                        title: itemTitle, ownText: ownText, openNote: openNote, create: create,
                        rows: max(8, Int((geo.size.height - 200) / 26))) {
                        EmbeddedNotesView(model: model, config: config) { event in
                            if case let .changed(notes, invitations) = event { onChanged(notes, invitations) }
                        }
                    }
                }
                .background(RatsColor.card)
            } else {
                RatsLoadingState(message: "Gemeinsame Notizen werden geladen")
                    .padding(18)
                Spacer(minLength: 0)
            }
        }
        // Locked by itself after five minutes: covered, not closed — what was
        // written without a network is still only in there.
        .opacity(zu ? 0 : 1)
        .accessibilityHidden(zu)
        .overlay(alignment: .top) {
            if zu {
                VStack(spacing: 0) {
                    RatsSheetHeader("Gemeinsam", leadingTitle: "Fertig", leadingAction: { dismiss() })
                    NotesLockGate(model: model, wofuer: targetKind == "decision" ? "Beschluss" : "Punkt") { _, _ in EmptyView() }
                        .padding(18)
                }
            }
        }
        .onChange(of: model.notesKeyVersion) { _, now in
            // Set up anew elsewhere: this key opens nothing any more.
            if let now, now != keyVersion { dismiss() }
        }
        .background(RatsColor.page.ignoresSafeArea())
        .task {
            // Die eigene Notiz, für „Mit meiner Notiz beginnen" — entschlüsselt
            // hier, wie im Editor daneben.
            async let eigene = eigeneNotiz()
            async let gibt = gibtEsSchon()
            ownText = await eigene
            mitText = !(ownText ?? "").trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
            leer = !(await gibt)
        }
    }

    /// What the notes belong to, in one line under the header.
    private func context(_ title: String) -> some View {
        HStack(spacing: 10) {
            RatsIcon(targetKind == "decision" ? .badgeCheck : .listOrdered, size: 13)
                .foregroundStyle(RatsColor.primary)
                .frame(width: 30, height: 30)
                .background(RatsColor.primary.opacity(0.08), in: RoundedRectangle(cornerRadius: 9, style: .continuous))
            Text(title)
                .font(RatsFont.body(13, weight: .semibold))
                .foregroundStyle(RatsColor.bodyText)
                .lineLimit(2)
            Spacer(minLength: 0)
        }
        .padding(.horizontal, 18)
        .padding(.vertical, 10)
        .background(RatsColor.page)
        .overlay(alignment: .bottom) { Rectangle().fill(RatsColor.separator).frame(height: 1) }
        .accessibilityElement(children: .combine)
    }

    // MARK: Nothing there yet

    private var start: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 14) {
                NotesBoard(kicker: "Gemeinsame Notiz", title: "Zusammen schreiben", lotti: .idea) {
                    Text("Lade andere ein und schreibt live an einer Notiz. Nur ihr könnt sie lesen.")
                        .font(RatsFont.body(14))
                        .foregroundStyle(RatsColor.bodyText)
                        .lineSpacing(2)
                        .fixedSize(horizontal: false, vertical: true)
                }
                SharedNoteSteps()
                if let ownText, !ownText.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
                    ownNote(ownText)
                }
            }
            .padding(18)
        }
        .scrollBounceBehavior(.basedOnSize)
        .safeAreaInset(edge: .bottom, spacing: 0) {
            Button {
                withAnimation(.easeOut(duration: 0.2)) { create = .init(withOwnText: mitText) }
            } label: {
                HStack(spacing: 8) {
                    RatsIcon(.plus, size: 15)
                    Text("Gemeinsame Notiz anlegen")
                }
                .frame(maxWidth: .infinity)
            }
            .buttonStyle(PrimaryButtonStyle())
            .padding(.horizontal, 18)
            .padding(.top, 12)
            .padding(.bottom, 10)
            .background(RatsColor.page.ignoresSafeArea(edges: .bottom))
            .overlay(alignment: .top) { Rectangle().fill(RatsColor.separator).frame(height: 1) }
        }
    }

    /// The own note as the first page — shown, so the choice is not blind.
    private func ownNote(_ text: String) -> some View {
        Button { mitText.toggle() } label: {
            VStack(alignment: .leading, spacing: 10) {
                HStack(spacing: 10) {
                    RatsIcon(mitText ? .circleCheck : .circle, size: 18)
                        .foregroundStyle(mitText ? RatsColor.primary : RatsColor.muted)
                    Text("Mit meiner Notiz beginnen")
                        .font(RatsFont.body(15, weight: .semibold))
                        .foregroundStyle(RatsColor.text)
                    Spacer(minLength: 0)
                }
                Text(text)
                    .font(RatsFont.body(13))
                    .foregroundStyle(RatsColor.secondary)
                    .lineSpacing(2)
                    .lineLimit(4)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .padding(12)
                    .background(RatsColor.stage, in: RoundedRectangle(cornerRadius: 10, style: .continuous))
                    .overlay(alignment: .leading) {
                        Rectangle().fill(RatsColor.primary.opacity(mitText ? 0.6 : 0.2)).frame(width: 3)
                            .clipShape(RoundedRectangle(cornerRadius: 1.5))
                    }
            }
            .ratsCard()
            .contentShape(Rectangle())
        }
        .buttonStyle(RatsPlainButtonStyle())
        .accessibilityAddTraits(mitText ? .isSelected : [])
    }

    private var query: [URLQueryItem] {
        [URLQueryItem(name: "target_kind", value: targetKind), URLQueryItem(name: "target_key", value: targetKey),
         URLQueryItem(name: "title", value: itemTitle)].filter { $0.value != nil }
    }

    private func gibtEsSchon() async -> Bool {
        #if DEBUG
        if ratsDebugValue("RATSLOTSE_DEBUG_SHARED_EMPTY") != nil { return false }
        #endif
        if openNote != nil { return true }
        guard let summary: SharedNotesSummary = try? await model.api.get("/api/shared-notes", query: query) else {
            return true
        }
        return !summary.notes.isEmpty || summary.invitations.contains { !$0.alreadyMember }
    }

    private func eigeneNotiz() async -> String? {
        #if DEBUG
        if let text = ratsDebugValue("RATSLOTSE_DEBUG_SHARED_EMPTY"), !text.isEmpty, text != "1" { return text }
        #endif
        guard let list: NoteList = try? await model.api.get("/api/notes", query: query) else { return nil }
        return list.notes.first { $0.kind == NoteDraft.note }?.document(dk: dk, asked: (targetKind, targetKey))?.text
    }
}

/// How it goes, in three marks on a line: create, invite, write live.
private struct SharedNoteSteps: View {
    private let steps: [(RatsGlyph, String)] = [
        (.squarePen, "Anlegen"),
        (.share, "Einladen"),
        (.usersRound, "Live schreiben"),
    ]

    var body: some View {
        HStack(alignment: .top, spacing: 0) {
            ForEach(Array(steps.enumerated()), id: \.offset) { index, step in
                VStack(spacing: 8) {
                    ZStack {
                        if index > 0 {
                            Rectangle().fill(RatsColor.border).frame(height: 1.5)
                                .offset(x: -50).frame(width: 60)
                        }
                        RatsIcon(step.0, size: 16)
                            .foregroundStyle(index == 0 ? RatsColor.primaryText : RatsColor.primary)
                            .frame(width: 40, height: 40)
                            .background(Circle().fill(index == 0 ? RatsColor.primary : RatsColor.primary.opacity(0.09)))
                    }
                    Text(step.1)
                        .font(RatsFont.body(12, weight: .semibold))
                        .foregroundStyle(RatsColor.bodyText)
                        .lineLimit(1)
                        .minimumScaleFactor(0.85)
                }
                .frame(maxWidth: .infinity)
            }
        }
        .padding(.vertical, 4)
        .ratsCard()
        .accessibilityElement(children: .ignore)
        .accessibilityLabel("Anlegen, einladen, live zusammen schreiben")
    }
}
