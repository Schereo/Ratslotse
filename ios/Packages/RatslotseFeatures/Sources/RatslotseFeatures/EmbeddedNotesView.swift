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
        var ownText: String?
        var openNote: String?
    }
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
    static func panel(model: AppModel, dk: Data, keyVersion: Int, kind: String, key: String,
                      ownText: String?, openNote: String?) -> EmbeddedNotesConfig? {
        guard let user = model.user else { return nil }
        return EmbeddedNotesConfig(mode: "panel", me: Me(id: user.id, name: user.displayName ?? "Ich"),
                                   keyVersion: keyVersion, dk: dk.base64EncodedString(),
                                   target: Target(kind: kind, key: key, ownText: ownText, openNote: openNote))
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
}

/// After joining: which shared note to open, and where it belongs.
struct PendingSharedNote: Equatable {
    let targetKind: String
    let targetKey: String
    let noteID: String

    /// The agenda item or decision the note belongs to.
    var route: AppRoute? {
        if targetKind == "decision" { return Int(targetKey).map { .decision(id: $0) } }
        let parts = targetKey.split(separator: "|", maxSplits: 1).map(String.init)
        guard parts.count == 2, let ksinr = Int(parts[0]) else { return nil }
        return .agendaItem(ksinr: ksinr, item: parts[1])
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
struct SharedNotesSheet: View {
    let model: AppModel
    let dk: Data
    let keyVersion: Int
    let targetKind: String
    let targetKey: String
    var openNote: String?
    var onChanged: (Int, Int) -> Void = { _, _ in }

    @Environment(\.dismiss) private var dismiss
    @State private var ownText: String?
    @State private var bereit = false

    var body: some View {
        VStack(spacing: 0) {
            RatsSheetHeader("Gemeinsam", leadingTitle: "Fertig", leadingAction: { dismiss() })
            if bereit, let config = EmbeddedNotesConfig.panel(model: model, dk: dk, keyVersion: keyVersion,
                                                               kind: targetKind, key: targetKey,
                                                               ownText: ownText, openNote: openNote) {
                EmbeddedNotesView(model: model, config: config) { event in
                    if case let .changed(notes, invitations) = event { onChanged(notes, invitations) }
                }
            } else {
                ProgressView().tint(RatsColor.primary).frame(maxWidth: .infinity, maxHeight: .infinity)
            }
        }
        .background(RatsColor.card.ignoresSafeArea())
        .task {
            // Die eigene Notiz, für „Mit meiner Notiz beginnen" — entschlüsselt
            // hier, wie im Editor daneben.
            ownText = await eigeneNotiz()
            bereit = true
        }
    }

    private func eigeneNotiz() async -> String? {
        let aad = NotesCrypto.aad(targetKind: targetKind, targetKey: targetKey, kind: "note")
        guard let list: NoteList = try? await model.api.get(
            "/api/notes", query: [URLQueryItem(name: "target_kind", value: targetKind),
                                  URLQueryItem(name: "target_key", value: targetKey)]),
              let n = list.notes.first(where: { $0.kind == "note" }),
              let klar = NotesCrypto.decrypt(iv: n.iv, ciphertext: n.ciphertext, dk: dk, aad: aad),
              let doc = try? JSONDecoder().decode(NoteDocument.self, from: klar) else { return nil }
        return doc.text
    }
}

// MARK: - An invite

/// `/notiz-einladung` in the app: unlock (or set up) the notes, then join
/// in the page; afterwards the app goes to the agenda item or decision and
/// opens the note there.
struct NoteInviteSheet: View {
    let model: AppModel
    let request: NoteInviteRequest

    @Environment(\.dismiss) private var dismiss

    var body: some View {
        VStack(spacing: 0) {
            RatsSheetHeader("Einladung", leadingTitle: "Schließen", leadingAction: { dismiss() })
            ScrollView {
                VStack(alignment: .leading, spacing: 14) {
                    if model.user == nil {
                        Text("Melde dich an, um der Notiz beizutreten. Danach öffnet der Link sie hier.")
                            .font(RatsFont.body(14))
                            .foregroundStyle(RatsColor.secondary)
                    } else if !model.feature("notizen-teilen") {
                        Text("Gemeinsame Notizen sind hier noch nicht freigeschaltet.")
                            .font(RatsFont.body(14))
                            .foregroundStyle(RatsColor.secondary)
                    } else {
                        NotesLockGate(model: model, wofuer: "Punkt") { dk, keyVersion in
                            if let config = EmbeddedNotesConfig.invite(model: model, dk: dk, keyVersion: keyVersion,
                                                                       request: request) {
                                EmbeddedNotesView(model: model, config: config) { event in
                                    guard case .opened(let pending) = event else { return }
                                    beigetreten(pending)
                                }
                                .frame(height: 360)
                            }
                        }
                    }
                }
                .padding(18)
            }
        }
        .background(RatsColor.card.ignoresSafeArea())
    }

    private func beigetreten(_ pending: PendingSharedNote) {
        model.pendingSharedNote = pending
        dismiss()
        if let route = pending.route { model.handle(route: route) }
    }
}
