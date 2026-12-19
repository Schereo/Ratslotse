import Foundation

/// What the app reports to `POST /api/activity/page`, so that an account's day
/// in the admin panel says which areas it used — the same coarse count the web
/// sends (`web/frontend/lib/aufrufe-melden.ts`, `kern/activity_areas.py`).
///
/// Until 12/2026 the app reported nothing: an account that only used the app
/// showed minutes, but no area. Only a web path pattern leaves the device — no
/// id, no slug, no search text; the server maps it to an area and drops what
/// it does not know.
public extension AppRouter {
    /// The web path whose area stands for this screen — `nil` where a screen
    /// is no page of its own (a sheet, a foreign address, the way in).
    func activityPath(for route: AppRoute) -> String? {
        switch route {
        // No universal link, but an area on the server.
        case .tab(.account): return "/account"
        case .notes: return "/notizen"
        case .admin: return "/admin"
        case .web, .noteInvite, .verifyEmail, .resetPassword, .sharedAnswer: return nil
        default: break
        }
        guard let url = universalLink(for: route),
              let parts = URLComponents(url: url, resolvingAgainstBaseURL: false)
        else { return nil }
        // `/council?tab=…` are pages of their own on the server
        // (`kern/seitenaufrufe.COUNCIL_TABS`); every other query stays here.
        if parts.path == "/council",
           let tab = parts.queryItems?.first(where: { $0.name == "tab" })?.value {
            return "/council?tab=\(tab)"
        }
        return parts.path
    }

    /// The kind of mail a link came from: our mails append `?von=<anlass>` to
    /// every link (`kern/mail_links.py`). `nil` for a foreign host, a missing
    /// or an overlong value — the server accepts at most 40 characters and
    /// would refuse the whole report.
    func mailOrigin(of url: URL) -> String? {
        guard url.host?.lowercased() == canonicalHost,
              let value = URLComponents(url: url, resolvingAgainstBaseURL: false)?
                .queryItems?.first(where: { $0.name == "von" })?.value?
                .trimmingCharacters(in: .whitespacesAndNewlines),
              !value.isEmpty, value.count <= 40
        else { return nil }
        return value
    }
}
