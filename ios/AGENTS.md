# Rules for `ios/`

Native SwiftUI app. It is the client the backend test suite does **not**
reach — an interface change only shows up here in the simulator, or not until
the store. See also [`README.md`](README.md) and
[`../AGENTS.md`](../AGENTS.md).

## A field name does NOT change here by itself

Web and backend share a generated type; the app types its `struct`s and
`CodingKeys` by hand. A rename in the backend therefore reaches it by no
route — it keeps reading the old name, gets nothing and uses its default.
That is exactly how a 0 sat under every topic on prod for months after #826.

Before **every** change to a model and after every merge from `dev`:

```bash
python scripts/ios_vertrag.py
```

It works out the binding from the call site (path and target type are on the
same line) and holds every `struct` against the schema it has to decode. What
may stay open is listed with reasons in `tests/test_ios_vertrag.py`; the list
may shrink, not grow.

Three things this catches that the simulator does NOT:

- a field the contract does not know — the app reads into thin air,
- a non-optional field the contract may omit — `JSONDecoder` throws, and the
  page stays empty instead of wrong,
- a type that does not match (`Int` against a string key) — also an abort.

## A new file means: regenerate

The project is generated from `project.yml` via XcodeGen; **the `.xcodeproj`
is checked in anyway**, so it can be opened without XcodeGen. After every new
file under `RatslotseApp/` or `Resources/` and after every change to
`project.yml`:

```bash
xcodegen generate --spec ios/project.yml
```

and commit the result along. The `sources` entries are directories — whoever
forgets this only has the file locally. **CI does not notice**, because it
generates on its own before the build.

Files inside the packages under `Packages/` do not need this.

## Package boundaries

| Package | Contents | Dependencies |
|---|---|---|
| `RatslotseAPI` | Client, models, SSE, keychain, routing | none, so testable without a simulator |
| `RatslotseDesign` | Tokens and building blocks | none |
| `RatslotseFeatures` | All screens, `AppModel` | both |
| `RatslotseApp/` | Life cycle, push, entitlements | — |

No SwiftUI in `RatslotseAPI`. That is why its tests run in seconds.

## The models are hand-written — and that is the weak spot

`Models.swift` maps field names per struct via `CodingKeys`; the decoder
converts nothing automatically. A rename in the backend therefore hits exactly
the structs that carry the old name, in one of two ways depending on the
struct:

- **Hardened** (`decodeIfPresent` with a default): the field silently becomes
  `nil`, the UI stays empty. No error, no message.
- **Strict** (`decode`): decoding of the **whole** response fails. The client
  replaces every decoding error with "Die Antwort des Servers hat ein
  unerwartetes Format" — without saying which key was missing.

Hence: **whoever touches a field in the backend touches `Models.swift` too.**
The contract `api/openapi.json` is the reference; the recorded responses under
`Packages/RatslotseAPI/Tests/RatslotseAPITests/Fixtures/` are the sample.

A field the app has to send actively as `null` must be written with `encode`,
not `encodeIfPresent` — otherwise the feature switches itself off unnoticed.

## CI only runs on changes under `ios/`

A pure backend change does **not** trigger the iOS tests. Whoever changes an
interface checks the app by hand or updates the fixtures.

## Before an upload

Increase `CURRENT_PROJECT_VERSION` in `project.yml` **and regenerate**. Bundle
IDs come from the xcconfig files, not from the project.

`MARKETING_VERSION`, on the other hand, nobody touches by hand: the version cut
updates it (`scripts/changelog_schnitt.py x.y.z`), and
`tests/test_app_version.py` holds it against the latest version in the
changelog — in **both** files, because the checked-in `.xcodeproj` carries the
value along. On 04.09.2026 it said 2.0.0 while 2.1.0 was out; only someone
looking for an error report against the wrong version would have noticed.

## The one web view: shared notes

Shared notes are the web's own code (`web/frontend/embed/notiz`), bundled into
`Resources/shared-note.html` and shown by `EmbeddedNotesView` — Tim's decision
of 04.12.2026, because a native Yjs/TipTap would drift from the web's format.

- **Whoever changes the notes code on the web rebuilds the page:**
  `cd web/frontend && npm run embed:notiz`, and commits the page together with
  `embed/notiz/bundle.lock.json`. `tests/test_embed_notiz.py` names that command
  when a source file or a bundled package changed without it.
- **The page has no session.** It asks the app for every request; which paths
  may pass is `EmbeddedNotesBridge.allows` (shared notes, invites, document
  pictures to read) — tested in `EmbeddedNotesTests`, because the page shows
  content other people wrote.
- **The data key enters once** as raw bytes and becomes a non-extractable
  WebCrypto key; it never goes to the network.
- **An invite is drawn natively** (`NoteInviteSheet`): who invites, to what,
  every state. Only joining runs in the page, loaded hidden (mode `invite`),
  which answers with one event (`opened`, `accepted`, `failed`). Likewise the
  empty state of „Gemeinsam" is native; „Anlegen" opens the page with
  `create`, and the page creates the note right away.
- Visual QA without tapping: `RATSLOTSE_DEBUG_NOTES_KEY=<base64>` (open
  notes), `RATSLOTSE_DEBUG_SHARED_NOTE=kind|key|noteId` (open a shared note the
  way joining an invite does), `RATSLOTSE_DEBUG_OPEN_URL=https://ratslotse.de/notiz-einladung?i=…#…`,
  `RATSLOTSE_DEBUG_INVITE_JOIN=1` (join right away, against a real backend),
  `RATSLOTSE_DEBUG_INVITE=link|address|member|waiting|gone|declined|unconfirmed|signedOut`
  (every state of the invite without a backend), `RATSLOTSE_DEBUG_SHARED_EMPTY=<own note text>`
  (the empty state of „Gemeinsam").

## Own notes: Face ID, no lock button

The data key is remembered **only behind Face ID / the device code**
(`NoteKeyVault`, `.userPresence`); keys stored openly before 12/2026 move
there on the next start. The app forgets the key after five minutes in the
background (`AppModel.notesAutoLock`) — there is no „Sperren" button. „Meine
Notizen" (`NotesOverviewView`, route `.notes`, no web address) lists all
notes; access (passkeys, emergency code, the passphrase only without
passkey support) lives in the settings (`NotesManagementView`).
Visual QA: `RATSLOTSE_DEBUG_OPEN_NOTES=1`, `RATSLOTSE_DEBUG_NOTES_SECTION=schutz`,
`RATSLOTSE_DEBUG_NOTES_ON_DEVICE=1` (closed, key on the device),
`RATSLOTSE_DEBUG_NOTE_LOCK=1` (what the small lock below an open note says). Face ID in
the simulator: `xcrun simctl spawn <UDID> notifyutil -s com.apple.BiometricKit.enrollmentChanged 1`
and `… notifyutil -p com.apple.BiometricKit.enrollmentChanged`.

