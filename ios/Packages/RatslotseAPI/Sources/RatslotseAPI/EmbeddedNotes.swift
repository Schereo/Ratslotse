import Foundation

/// What the embedded shared notes may ask the app to fetch
/// (`EmbeddedNotesView`, `web/frontend/embed/notiz/bridge.ts`).
///
/// The page runs the web's code with the server's address as its origin and
/// no session of its own; every request goes through the app, which adds the
/// bearer token. **Only these paths** — the page shows note content written
/// by other people, and a bridge that fetched anything with the token would
/// be a door for whatever ends up in it.
public enum EmbeddedNotesBridge {
    static let methods: Set<String> = ["GET", "POST", "PUT", "DELETE"]

    /// Is this request one the page may make? `path` is what the page sends
    /// (without `/api`), e.g. `/shared-notes?target_kind=decision&target_key=8525`:
    /// shared notes, their invites, the own key pair — and the page pictures
    /// of documents a note points to, only to read.
    public static func allows(method: String, path: String) -> Bool {
        let m = method.uppercased()
        guard methods.contains(m), path.hasPrefix("/"),
              !path.contains(".."), !path.contains("//"), !path.contains("\\"),
              let parts = URLComponents(string: path), parts.host == nil, parts.scheme == nil
        else { return false }
        let p = parts.path
        if p == "/shared-notes" || p.hasPrefix("/shared-notes/") || p.hasPrefix("/note-invites/") { return true }
        return m == "GET" && p.hasPrefix("/council/documents/")
    }

    /// Splits what the page sends into the API path and its query.
    public static func split(_ path: String) -> (path: String, query: [URLQueryItem]) {
        let parts = URLComponents(string: path)
        return ("/api" + (parts?.path ?? path), parts?.queryItems ?? [])
    }
}

/// An answer handed through unread — status, body and type, for the page to
/// read itself (`APIClient.passThrough`).
public struct PassThroughResponse: Sendable {
    public let status: Int
    public let body: Data
    public let contentType: String?
}

/// How many shared notes and open invitations wait at one target
/// (`GET /api/shared-notes?target_kind=&target_key=`) — only for the line
/// under „Gemeinsame Notizen"; everything else reads the page itself.
public struct SharedNotesSummary: Decodable, Sendable {
    public struct Note: Decodable, Sendable { public let id: String }
    public struct Invitation: Decodable, Sendable {
        public let id: String
        public let alreadyMember: Bool

        enum CodingKeys: String, CodingKey {
            case id
            case alreadyMember = "already_member"
        }
    }

    public let notes: [Note]
    public let invitations: [Invitation]
}
