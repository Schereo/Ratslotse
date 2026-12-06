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

    /// What may stand in a path the page sends: note and invite ids are hex
    /// or base64url, document ids and pages digits. Everything else — above
    /// all `%`, which `URLComponents` would decode into `/` or `..` AFTER a
    /// check on the raw string — is refused.
    private static let pathCharacters = CharacterSet(
        charactersIn: "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_.~/")

    /// The page's request, checked: the path exactly as it will be forwarded
    /// (`/api` + path), and its query. `nil` for anything outside the
    /// allowlist. **The string that is checked is the string that is sent** —
    /// a check on one form and forwarding another (raw vs. decoded) is how an
    /// allowlist gets walked around.
    static func parse(method: String, path raw: String) -> (path: String, query: [URLQueryItem])? {
        let m = method.uppercased()
        guard methods.contains(m) else { return nil }
        let teile = raw.split(separator: "?", maxSplits: 1, omittingEmptySubsequences: false)
        let path = String(teile[0])
        guard path.hasPrefix("/"),
              path.unicodeScalars.allSatisfy({ pathCharacters.contains($0) }) else { return nil }
        // Keine leeren, `.`- oder `..`-Stücke: Sie lösten sich unterwegs auf.
        let stuecke = path.split(separator: "/", omittingEmptySubsequences: false).dropFirst()
        guard !stuecke.contains(where: { $0.isEmpty || $0 == "." || $0 == ".." }) else { return nil }
        let erlaubt = path == "/shared-notes" || path.hasPrefix("/shared-notes/")
            || path.hasPrefix("/note-invites/")
            || (m == "GET" && path.hasPrefix("/council/documents/"))
        guard erlaubt else { return nil }
        let query = teile.count > 1 ? (URLComponents(string: "?" + teile[1])?.queryItems ?? []) : []
        return ("/api" + path, query)
    }

    /// Is this request one the page may make? `path` is what the page sends
    /// (without `/api`), e.g. `/shared-notes?target_kind=decision&target_key=8525`:
    /// shared notes, their invites, the own key pair — and the page pictures
    /// of documents a note points to, only to read.
    public static func allows(method: String, path: String) -> Bool {
        parse(method: method, path: path) != nil
    }

    /// The checked request, ready to forward; `nil` if it is not allowed.
    public static func forward(method: String, path: String) -> (path: String, query: [URLQueryItem])? {
        parse(method: method, path: path)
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

// MARK: - Invites, read by the app itself

/// What an invite says about itself — who invites to what. The app draws the
/// invite natively from this (`NoteInviteSheet`); only joining needs the
/// data key and happens in the page.
///
/// By LINK: `GET /api/note-invites/{id}` (`NoteInviteInfo` in the contract).
public struct NoteInviteInfo: Decodable, Sendable, Equatable {
    public let inviteID: String
    public let inviterName: String
    public let targetKind: String
    public let targetKey: String
    public let targetTitle: String?
    public let alreadyMember: Bool
    public let noteID: String
    public let expiresAt: String

    enum CodingKeys: String, CodingKey {
        case inviteID = "invite_id"
        case inviterName = "inviter_name"
        case targetKind = "target_kind"
        case targetKey = "target_key"
        case targetTitle = "target_title"
        case alreadyMember = "already_member"
        case noteID = "note_id"
        case expiresAt = "expires_at"
    }
}

/// By ADDRESS: `GET /api/note-invites/address/{id}` (`NoteInvitation`).
/// `accepted` without `grant`: waiting until a member hands the note over.
public struct NoteInvitation: Decodable, Sendable, Equatable {
    /// Only whether it is there — opening it is the page's business.
    public struct Grant: Decodable, Sendable, Equatable {
        public let epk: String
        public let iv: String
        public let ct: String
    }

    public let id: String
    public let inviterName: String
    public let targetKind: String
    public let targetKey: String
    public let targetTitle: String?
    public let alreadyMember: Bool
    public let accepted: Bool
    public let noteID: String
    public let expiresAt: String
    public let grant: Grant?

    enum CodingKeys: String, CodingKey {
        case id, accepted, grant
        case inviterName = "inviter_name"
        case targetKind = "target_kind"
        case targetKey = "target_key"
        case targetTitle = "target_title"
        case alreadyMember = "already_member"
        case noteID = "note_id"
        case expiresAt = "expires_at"
    }
}

public enum NoteInviteID {
    /// An invite id from a link, safe to put into a path: base64url or hex,
    /// nothing that could leave the segment. `nil` otherwise.
    public static func checked(_ raw: String?) -> String? {
        guard let raw, !raw.isEmpty, raw.count <= 128,
              raw.unicodeScalars.allSatisfy({ CharacterSet(charactersIn:
                  "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_").contains($0) })
        else { return nil }
        return raw
    }
}

/// All shared notes of the account, for „Meine Notizen"
/// (`GET /api/shared-notes` without a filter): what they belong to and who
/// writes along. The content is only in the live document.
public struct SharedNotesListing: Decodable, Sendable {
    public struct Member: Decodable, Sendable, Equatable {
        public let userID: Int
        public let displayName: String

        enum CodingKeys: String, CodingKey {
            case userID = "user_id"
            case displayName = "display_name"
        }
    }

    public struct Note: Decodable, Sendable, Equatable, Identifiable {
        public let id: String
        public let targetKind: String
        public let targetKey: String
        public let members: [Member]
        public let updatedAt: String
        public let target: NoteTarget?

        enum CodingKeys: String, CodingKey {
            case id, members, target
            case targetKind = "target_kind"
            case targetKey = "target_key"
            case updatedAt = "updated_at"
        }
    }

    public let notes: [Note]
}
