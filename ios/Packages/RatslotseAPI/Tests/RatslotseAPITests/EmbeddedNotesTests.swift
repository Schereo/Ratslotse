import Foundation
import Testing
@testable import RatslotseAPI

// The embedded shared notes run note content written by OTHER people; the
// app adds its bearer token to whatever the page asks for. Only the paths of
// shared notes may pass — and the document pictures only to read.

@Test(arguments: [
    ("GET", "/shared-notes?target_kind=decision&target_key=8525"),
    ("POST", "/shared-notes"),
    ("POST", "/shared-notes/abc123/ticket"),
    ("PUT", "/shared-notes/identity"),
    ("DELETE", "/shared-notes/abc123/members/7"),
    ("GET", "/note-invites/xyz"),
    ("POST", "/note-invites/address/xyz/accept"),
    ("GET", "/council/documents/316689/page/3?w=640"),
])
func embeddedNotesMayReachSharedNotes(method: String, path: String) {
    #expect(EmbeddedNotesBridge.allows(method: method, path: path))
}

@Test(arguments: [
    ("GET", "/auth/me"),                        // the account
    ("GET", "/notes"),                          // the PRIVATE notes
    ("DELETE", "/notes/keys"),                  // starting over
    ("POST", "/council/documents/1/page/1"),    // pictures only to read
    ("GET", "/shared-notes/../auth/me"),
    ("GET", "//evil.example/shared-notes"),
    ("GET", "https://evil.example/shared-notes"),
    ("GET", "shared-notes"),
    ("PATCH", "/shared-notes/abc"),
    ("GET", "/shared-notesX"),
    // Kodiert, was der rohe Text nicht verrät: `%2e%2e` ist `..`, `%2F` ist `/`.
    ("GET", "/shared-notes/%2e%2e/auth/me"),
    ("GET", "/shared-notes/%2E%2E%2Fauth%2Fme"),
    ("GET", "/shared-notes/abc%2F..%2F..%2Fauth%2Fme"),
    ("GET", "/shared-notes/./abc"),
    ("GET", "/shared-notes/a/../../notes"),
    ("GET", "/shared-notes/"),
    ("GET", "/shared-notes/ä"),
])
func embeddedNotesMayReachNothingElse(method: String, path: String) {
    #expect(!EmbeddedNotesBridge.allows(method: method, path: path))
}

@Test func embeddedNotesForwardsWhatItChecked() throws {
    let (path, query) = try #require(EmbeddedNotesBridge.forward(
        method: "GET", path: "/shared-notes?target_kind=agenda_item&target_key=4653%7C%C3%96%205"))
    #expect(path == "/api/shared-notes")
    #expect(query.first { $0.name == "target_key" }?.value == "4653|Ö 5")
}

// `/notiz-einladung`: the secret lives in the fragment — it must reach the
// app, and the way back must carry it unchanged.
@Test func noteInviteLinkKeepsItsSecret() throws {
    let url = try #require(URL(string: "https://ratslotse.de/notiz-einladung?i=tooXymJS#c2VjcmV0LXNlY3JldA"))
    let route = AppRouter().route(for: url)
    #expect(route == .noteInvite(id: "tooXymJS", address: nil, secret: "c2VjcmV0LXNlY3JldA"))
    #expect(AppRouter().universalLink(for: try #require(route)) == url)
}

@Test func noteInviteByAddressAndWithoutId() throws {
    let adresse = try #require(URL(string: "https://ratslotse.de/notiz-einladung?a=abc"))
    #expect(AppRouter().route(for: adresse) == .noteInvite(id: nil, address: "abc", secret: nil))
    let leer = try #require(URL(string: "https://ratslotse.de/notiz-einladung"))
    #expect(AppRouter().route(for: leer) == .tab(.today))
}

// The invite id comes from a link and goes into a path the app sends with its
// token (`NoteInviteSheet`): nothing may leave the segment.
@Test func inviteIdStaysInItsSegment() {
    #expect(NoteInviteID.checked("s0R726uIXjOzuVVI6a1mgQ") == "s0R726uIXjOzuVVI6a1mgQ")
    #expect(NoteInviteID.checked("7aa682ef61b2abd4") == "7aa682ef61b2abd4")
    for bad in ["", "..", "a/b", "../auth/me", "%2e%2e", "a?b=1", "a#b", "a b", nil] {
        #expect(NoteInviteID.checked(bad) == nil)
    }
}
