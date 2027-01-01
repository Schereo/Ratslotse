# Recipes: which task touches which files

The [`AGENTS.md`](AGENTS.md) says **which rules** apply. This file says
**where to start** — for the tasks that come up here again and again.

It does not replace any of the layer files; it leads to them. If a recipe and
an `AGENTS.md` contradict each other, the `AGENTS.md` wins.

**Before every push:** `python scripts/pruefe.py` — and after adding a NEW file,
run the full suite once, not just `--schnell`. The pre-push hook only runs the
quick checks, and `tests` is deliberately not among them.

---

## Adding an API endpoint

1. **Response shape** in [`web/backend/app/antworten.py`](web/backend/app/antworten.py).
   A handler with `-> dict` produces "some object" in the contract, and no
   generator derives types from that. Read the two rules there: a missing
   required key is a **500**, an undeclared field is **silently removed**.
2. **Route** in `web/backend/app/routers/…`. Permissions via
   `Depends(require_permission("…"))`, never via a role name.
3. **Regenerate the contract**: `python scripts/openapi_schnitt.py`
4. **Frontend types**: `cd web/frontend && npm run api:typen`
5. **Call it** only via `web/frontend/lib/api.ts` — `api.get/post/put/del`. A bare
   `fetch("/api/…")` points into nothing in the native app, and ESLint rejects it.

**What catches you:** `test_api_vertrag.py` (response shape), `test_frontend_zugriffe.py`
(called paths), `test_ios_vertrag.py` (the shipped app), `pruefe.py --nur vertrag,typen`.

---

## Adding a frontend page

1. Page under `web/frontend/app/(app)/…/page.tsx` — inside `(app)` it inherits
   navigation and sign-in.
2. **Before the first line**, read
   [`web/frontend/DESIGNSPRACHE.md`](web/frontend/DESIGNSPRACHE.md). Add
   deviations there instead of putting them next to it.
3. Response types from `web/frontend/lib/vertrag.ts`, not retyped.
4. Pure logic belongs in `web/frontend/lib/`. It only gets a `*.test.ts` next to
   it where a regression would be expensive (numbers, deadlines, parsers — see
   [`tests/AGENTS.md`](tests/AGENTS.md)).
5. If the page should not be visible to everyone yet: a permission
   (`web/frontend/lib/rechte.ts`) for "who may", a feature flag
   (`web/frontend/lib/features.ts`) for "is it ready?".

**What catches you:** `npx tsc --noEmit`, `npm run lint`, `14-layout.spec.ts`
(the page must not scroll sideways), `npx vitest run`.

**And:** before the merge, send Tim a picture (`SendUserFile`). On `dev` the PR
is then merged once CI is green, without waiting for an OK; against `main` it
waits for his OK (see
[`docs/rules/checks-and-merging.md`](docs/rules/checks-and-merging.md)).

---

## Changing a table or column

1. `CREATE TABLE` in `SCHEMA` — `council/store_schema.py` or `kern/store.py`.
2. **And** the migration in `_migrate()` of the same file. Both, always.
3. For a rename, also the mapping: `TABELLEN_UMBENANNT` or the column lists
   (`_GELD_SPALTEN` & co.).

**The bug lurking here:** whoever only changes the `CREATE TABLE` gets a green
CI (every database is created fresh there) and an `OperationalError` on dev and
prod, where it has grown. A migration pair `("x", "x")` has no effect at all,
and no test fires — hence the guards.

**What catches you:** `test_migration_bestand.py` (against the schema extracts of
dev AND prod, since 09/2026 **with** data rows), `test_schema_gegen_migration.py`,
`test_alte_werte.py` (does a UI still read the old value?).

---

## Adding a cron job

1. Script in `scripts/`; `main()` returns a `dict` with metrics.
2. Hook it into `run_guarded` (`kern/alerts.py`) — otherwise a crash sends no
   mail and leaves no entry in `job_runs`.
3. **Enter the interval in [`kern/jobs.py`](kern/jobs.py).** Whoever changes the
   crontab and forgets this gets a wrongly firing overdue light.
4. Notifications to users ONLY via `notify.einreihen` — anything else bypasses
   the off switch, quiet hours and the daily limit at once.
5. **Docs:** `python scripts/docs_reference.py` rewrites the reference page,
   and the job gets a line with its crontab line under "Geplante Jobs (Cron)" in
   `docs-site/src/content/docs/betrieb.md`.

**What catches you:** `tests/test_jobs.py`, and for step 5
`tests/test_docs_current.py`. Careful: `Callable[..., dict]` checks
**nothing**, and a dry run never proves the real run.

---

## Changing a prompt

Only in [`kern/prompts.py`](kern/prompts.py) — as code, visible in the diff.
Since 08/2026 there is deliberately no way to override it in the admin UI.

**Watch out:** the prompt prescribes JSON keys to the model that the parser
reads back. Whoever renames a key renames it in both places.

---

## Adding a role or a permission

One entry in [`kern/roles.py`](kern/roles.py) — nothing more. Checks always go
against a **permission**, never against a role name: backend
`Depends(require_permission("…"))`, web `web/frontend/lib/rechte.ts`, app
`User.can(_:)`.

A new role thus takes effect without a frontend release and without a store
update.

A permission that does not lock a route but makes something **behave
differently** (such as `premium_models`: a larger model for the in-depth
research) is checked by the router itself with
`rollen.permissions_for(user.get("roles"))` — the account dict carries `roles`,
never a `permissions` field. If the effect continues in the background (a job),
the decision belongs in the job row at submission, not in a second lookup of
the account later.

The iOS admin view types its role menu entries by hand (`ADMIN_ROLLEN` in
`AdminView.swift`) — add a new assignable role there; the web panel builds its
checkboxes from `GET /api/admin/roles` and needs nothing.

Afterwards `python scripts/docs_reference.py`: the docs page "Rollen und
Rechte" is generated from the registry.

**What catches you:** `test_rollen.py` — including the question of whether every
route with the permission really requires it.

---

## Shipping something that should not be on yet

* **Visible on dev only?** `process.env.NEXT_PUBLIC_RATSLOTSE_ENV === "dev"`,
  otherwise `notFound()`.
* **Ship to prod, but switchable on its own?** An entry in
  [`kern/features.py`](kern/features.py), `FEATURE_FLAGS` in `.env`, and in the
  frontend `useFeature("…")`.

A flag says "is it ready?", a permission says "who may?". Do not mix them up: a
flag protects nothing, and the backend does not enforce it.

**Every flag names where the technical docs explain the feature** (field
`docs`, form `page` or `page#anchor` under `docs-site/src/content/docs/`). A new
feature therefore means writing a section before the flag goes green. Then run
`python scripts/docs_reference.py`.

**What catches you:** `test_features.py` — a name the registry does not know is
**permanently off** and looks like "not switched on yet". And
`test_docs_current.py`: a flag without a docs location, or with one that does
not exist.

---

## Measuring whether a feature works

Every feature says how we will know it helps (Tim, 07.12.2026). Before the PR:

1. **The question and the target.** Not "is it used?" but what it should
   change, with a threshold and the number before: "more than half say yes
   (before: 12 of 31)".
2. **Count what happens.** A UI action without its own endpoint: a name in
   `UI_EVENTS` (`web/backend/app/routers/feedback.py`) and
   `web/frontend/lib/ui-events.ts`, reported with `reportUiEvent("…")`. Server side:
   `store.record_activity(uid, "…")`. Every name also goes into
   `Store.EREIGNISSE` with a label. Count what was **shown** too — without the
   denominator, the yeses say nothing.
3. **The entry** in [`kern/wirkung.py`](kern/wirkung.py): `frage`, `ziel`,
   `pruefen_am` (four to six weeks after it reaches prod), `trichter`, and
   for an effect outside the funnel an `ergebnis` with its query in
   `Store.WIRKUNG_ERGEBNISSE`. A page needs no query: `seiten=("/route",)`
   counts its views, `crawler_seiten=("kind",)` its machine fetches. A state that only exists today (a share of
   accounts) gets its history by returning it from the heartbeat.
4. **The changelog fragment** gets `wirkung: <key>` — or
   `wirkung: keine — <reason>` for what really cannot be measured (a copy fix,
   a legal text).
5. **Look at it:** Admin → Nutzung → Wirkung, locally against
   `scripts/saat_konten.py`.

**What catches you:** `changelog_schnitt.py --pruefen` (a fragment without
`wirkung:`, an unknown key, a "keine" without a reason), `test_wirkung.py` (a
funnel event that is not in `EREIGNISSE`, an `ergebnis` without a query),
`test_ereignisse.py` (an event nobody writes, or one the UI reports that the
server rejects).

---

## Cutting a release

The only process that is done by hand and **not** squashed. It is described in
full in [`docs/rules/deployment-and-releases.md`](docs/rules/deployment-and-releases.md).
The things people forget:

1. `python3 scripts/ios_vertrag.py --ausgeliefert` — does it break the app in
   the store?
2. **The runbooks of the PRs riding along.** Every PR that reached `dev` since
   the last release and needs something done by hand on prod carries a
   "Runbook" section in its PR text. The list comes from
   `git log origin/main..origin/dev --merges --first-parent` or the squash
   commits with their PR number; open each PR once and work through the
   runbook **after** the deploy. What is written there is written nowhere else.
3. **Flags on prod: new ones stay off.** A release ships the code, not the
   announcement. A new flag goes on only after Tim has named it, and for a
   major version only once its clips and the mail are ready (24.12.2026: 3.9.0
   went out with nine new flags on, before the card for them existed; they were
   switched off again the same day). What Tim has released goes into
   `FEATURE_FLAGS` of the prod `.env` (comma-separated, see
   `kern/features.py`) — then `cd ~/app && python3 scripts/blaugruen.py neustart`
   (restarts the live colour, `deploy/blaugruen/README.md`): the list is
   read at startup, not per request. Without a restart the flag stays off
   although it is in the file. `curl -s https://ratslotse.de/api/app-config`
   shows what is really on.
4. **crontab on prod.** New jobs from [`kern/jobs.py`](kern/jobs.py) get their
   line, a paused one (field `pausiert`) is switched back on — for
   `check_cities` that is **two** lines (weekdays `--nur-oldenburg`, Sundays
   everything). The overdue light calculates against `kern/jobs.py`: if the
   crontab line is missing, `check_herzschlag` reports the job the next
   morning.
5. **The merge back into `dev` runs by itself** (`sync-main-to-dev.yml`). Only
   if it turns red (conflict), do it by hand — the command is in
   [`docs/rules/deployment-and-releases.md`](docs/rules/deployment-and-releases.md).
6. **Ask before every cut: is this a major version?** If the release carries
   something big behind new flags, Tim decides between x.0.0 with card, clips
   and mail, and a smaller version with these flags off. Their changelog
   entries then stay out as well (`--freigeben` names only what goes on).

   **Only for a major version (x.0.0): the "Neu bei Ratslotse" card** — a
   `Release(…)` in [`kern/releases.py`](kern/releases.py), in the same commit
   as the version cut (Tim's decision 21.09.2026; until then it applied to
   every minor version and was skipped five times in a row). A draft from the
   fragments: `scripts/changelog_schnitt.py x.0.0 --highlights`. At most four
   highlights, each with a target in the app, **only big features** — fixes
   belong in the changelog. **The title is a name, not a half-sentence:**
   "Das Teilen-Update", named after the main feature (Tim's wish 08.09.2026;
   `test_releases.py` holds 40 characters). Sending happens later by hand in
   the admin panel under *Neuigkeiten*; minor and patch versions get no entry
   at all. **Name `schalter=(…)`** for what the card announces: until all of
   those are on in prod, it stays invisible there. If the app shows fewer
   highlights than the web (`only`), it gets its own line: `teaser_native`.

   **One clip per highlight in which you see the feature being used** — the
   pointer moves there, the click is marked, the picture zooms in on the spot
   (Tim's wish 08.09.2026: „dass es angeklickt wird, dass man das halt sehen
   kann, wie es funktioniert"). The clips come from **scripts as code**, so the
   next edition does not have to do the same work by hand again:

   ```bash
   python scripts/release_clips.py skeleton 2.3.0   # script skeleton from the registry
   #   → fill in web/frontend/release-clips/2.3.0.mjs: goto, begin, click, look, pause
   python scripts/release_clips.py web 2.3.0        # records, cuts, stores MP4 + WebP
   python scripts/release_clips.py check 2.3.0      # registry ↔ scripts, both directions; no video flickers
   ```

   **Sound comes by itself** (since 4.0.0): `web` and `ios` write the times of
   clicks, page changes and typing to `release-clips/<version>/<name>.json`
   and lay music and effects from `scripts/clip_sound.py` under the picture.
   Set `sound=True` on the `Media`, otherwise the player shows no button to
   switch it off; `check` holds both against each other. After a change to
   `clip_sound.py` run `python scripts/release_clips.py ton <version>`: it
   replaces the sound without a new recording. The effects are recordings in
   `scripts/clip_sounds/` (sources and licences in its `QUELLEN.md`).

   Prerequisite: frontend and backend run locally with real data. A script is a
   short scene on the `stage` (`web/frontend/scripts/release-clip.mjs`): setup —
   open the page, establish the state, if need be `page.route` for a staged
   response —, then `begin()` (everything before it is cut away), then one
   `click(…)` per beat; `look(…)` zooms without a tap, for anything that opens
   on hover already. **Whatever is staged is noted in the script** (2.2.0: the
   AI answer, and that the council session is currently running — agenda,
   terms and explanations are real). Always light, all browser clips of an
   edition in the same frame (980 px wide, 16:9 at the top — the tab bar at the
   bottom stays out). Either **all** highlights of an edition have a medium or
   none — `test_releases.py` reports the gap, `test_release_clips.py` a video
   without a script and a script without a video.

   **Since 3.0.0 Remotion frames the recording** (`web/clips/`, once
   `npm ci --prefix web/clips`). The reason was Tim's finding of 07.10.2026: the
   clips started in the middle, zoomed in too far, and you could not see how to
   get there in the first place. If a script carries `titel`, `weg` and `app`,
   the result is: an intro with the way there ("So kommst du hin"), the
   recording in a browser window with address bar and sidebar (1280×800, zoom
   at most 1.25×), **one short note per `say("…")`** (about 30
   characters at most) right next to the place of the next click, field or
   magnifier (`bei(ziel)` puts it somewhere else, `{stumm: true}` leaves out a
   click on the way), a **magnifier** (`lupe(ziel)`)
   instead of zooming in for whatever should be read, and an outro with the way
   in the browser (the way in the app joins it once `APP_IN_STORE` in
   `scripts/release_clips.py` is on: nobody should look for an app that is not
   out yet). `ohne(async () => …)` cuts out loading
   time until no grey placeholder is left; where the waiting belongs to the
   story, an answer being written, `raffe(async () => …, {auf, an})` keeps it as
   a time lapse with the badge „Vorgespult“, otherwise it looks as if nobody
   ever had to wait. `vorwaermen` calls the pages once before recording (otherwise the dev
   server compiles in the middle of the clip). Each clip also gets a title
   image without text (`<name>-titel.webp`) for the card's tile. A note pops up
   when pointer and camera have arrived, and the click waits until it has been
   read: `place_notes` lets the picture stand still for that (0.7 s plus 15
   characters a second, never under 1.8 s), `check` holds the finished clips
   against it. **First think
   about what should be understood, then shoot:** the 3.0.0 script writes the
   benefit and the aha moment per feature at the top.

   **A separate version for phones** (`media_narrow`, script `<name>-mobil`
   with `mobil: true`): on a phone, the 16:9 desktop clip stood 340 px wide in
   the player, the subtitles ~11 px high. The phone version is recorded at
   390×844 with touch, at double resolution and cut edge-to-edge in portrait
   (`HochClip`) — without a phone frame, which would have halved the content
   again. The player takes it below 640 px and turns its footer into the
   button row.

   **Clicks are seen before they happen (since 27.12.2026).** `click()` shows the
   press 0.4 s before the real one (`VORLAUF`, in the app clips `REACTION`):
   spotlight, pointer or fingertip, ring (`web/clips/src/Klick.tsx`) and the
   click sound are over when the page changes. Before, the ring lay on the new
   page, over something nobody had clicked. The subtitle moves to the top when
   a target would lie under it; better scroll so that it does not have to.

   **The strongest picture comes first (since 27.12.2026).** `opener(target)`
   marks the moment in the script; its next 1.2 s also stand at the very
   beginning, before the title (`OPENER` in `web/clips/src/Bausteine.tsx` and in
   `release_clips.py`; for the app `ios … --opener SECOND`). Before, a clip
   showed a line of text and then the start page, and what it is about came
   after ten to twenty seconds. The page must stand still for that long. The
   still (`<name>.webp`) is then the opener's first picture, so that nothing
   flashes when the player starts. `cover()` marks the moment for the tile's
   picture; `titelbild: <second>` still works, but is wrong after the next
   recording. `slide(row, …)` lets a sideways row glide, for „nine topics“ of
   which only five fit.

   **Recording and pointer (since 11/2026).** Tim's finding on 3.0.0: the clips
   „zucken, flackern manchmal, und die Maus bewegt sich hakelig“. Three causes,
   three answers:

   - *Jerking:* recording used a `page.screenshot` loop with 12–17 irregular
     frames per second. Now it uses Chrome's screencast at **real** 2× density —
     Playwright's headless shell with `--force-device-scale-factor=2` and
     window size instead of viewport size; that yields about 60 frames per
     second. With only emulated pixel density (deviceScaleFactor) the
     screencast stays at CSS pixels; that was the measurement of 08.09.2026.
   - *Jerky mouse:* the pointer was part of the page, and the recording caught
     it at individual points. Now the recorder writes down its path
     (`pointer`, `presses` in the manifest), and Remotion draws it into every
     frame (`web/clips/src/Zeiger.tsx`) — on the curve the real mouse also
     travels. Hover states therefore still appear where it is.
   - *Flicker:* at the transition from the recording to the final frame there
     was an empty frame when the length was uneven; on top of that came single
     broken frames (white, half black, tiled). `release_clips.py` now checks
     the recording and the finished video for frames that differ from both
     neighbours while those two match, re-renders if needed and otherwise
     gives up; `release_clips.py check <version>` holds the same for all videos
     of the card.

   Playwright's `recordVideo` stays out: it loses 0.5–0.9 s on a page change
   (08.09.2026) — hence our own screencast with timestamps.

   **For the app, the same scenes from the app** (`media_ios`, Tim's wish
   07.09.2026): whoever reads on an iPhone should see the iPhone. Recorded in
   the simulator against the local backend, **the whole phone, nothing
   cropped** — a cropped screen no longer looks like an iPhone:

   ```bash
   xcodebuild -project ios/Ratslotse.xcodeproj -scheme Ratslotse \
     -destination 'platform=iOS Simulator,id=<UDID>' -derivedDataPath <scratch> build
   xcrun simctl install <UDID> <scratch>/Build/Products/Debug-iphonesimulator/Ratslotse.app
   SIMCTL_CHILD_RATSLOTSE_API_BASE_URL=http://127.0.0.1:<port> \
   SIMCTL_CHILD_RATSLOTSE_DEBUG_ACCESS_TOKEN=<token> \
     xcrun simctl launch <UDID> de.ratslotse.dev
   xcrun simctl io <UDID> screenshot bild.png
   ```

   Four things that cost time:

   * `RATSLOTSE_DEBUG_ROUTE` is a **deep link**, not an app screen: `/abos`
     lands in the web view. Native screens are tapped.
   * **Switching to light only works via Mehr → Konto → Erscheinungsbild**;
     `simctl ui appearance` has no effect on the app.
   * Launching from Safari leaves "◀ Safari" in the status bar; quit Safari
     before recording and set `simctl status_bar … override`.
   * The live card needs a running session: move `council_sessions` to today
     and put a row into `council_live_state` — **revert afterwards**.

   **The app recordings are portrait and uncut** (`aspect` = screen ratio, Tim's
   requirement 07.09.2026): a phone screen in a 16:9 box would stand as a thin
   strip between two empty areas, and one cropped at top and bottom no longer
   looks like an iPhone. The stage builds its frame from the field; all media
   of an edition share one.

   **What the simulator CANNOT do:** its share sheet only offers "Erinnerungen"
   — no messenger registers as a target (Messages is installed but offers no
   share extension in the simulator). Whoever wants to show the "send it to
   someone" path films those seconds on a real iPhone.

   The simulator has no pointer, and `xcrun simctl io <UDID> recordVideo`
   writes practically **only on frame changes**, with timestamps that do not
   match the frames. Hence **one recording per beat**: start recording, tap,
   let it run for three seconds, stop; note the tap point in raw pixels. A tap
   right after a swipe gets swallowed — wait in between. Assembling, zooming
   and storing is then done by:

   ```bash
   python scripts/release_clips.py ios 2.3.0 teilen --segment blaettern.mov \
     --segment teilen.mov:1068:1203 --segment erinnerungen.mov:204:1956 --segment haken.mov:1092:330
   # without X:Y = a piece without a tap (scrolling); --focus X:Y = closing look without a tap
   # --ort 6+2.3:172:517:883:831 = the note of piece 6 stands there 2.3 s in, not at its tap
   ```

   It finds the first frame change in every recording (the reaction to the
   tap), cuts around it, joins the pieces at identical stills, freezes the end
   and writes `teilen-ios.mp4` plus a still. Zoom and tap marker come from
   `scripts/highlight_clip.py` (`--beat SECOND:X:Y`, for phone clips zoom 1.5,
   short hold — the punchline lies outside the crop and becomes visible when
   zooming back out).

   **A share clip needs a target.** The simulator has no messenger, and on a
   real iPhone the share sheet would show your own contacts — both are ruled
   out. What works: the **Erinnerungen** (Reminders) app. Its share extension is
   present in the simulator, visibly opens another app and shows the Ratslotse
   link as a new reminder; a tap on the check mark leads back. So four beats
   (scrolling, sharing, "Erinnerungen", check mark), each as its own
   recording, then cut together — the seams lie on identical stills and are
   not noticeable.

   **Since 3.0.0 Remotion also cuts the app clips** (edge-to-edge in portrait
   like the phone version for the web, `HochClip`): `--schritt` per piece gives
   the subtitle, an empty `--schritt ""` keeps the previous one, and a piece
   without a tap and without movement becomes a three-second still (for
   reading an answer). Five things that hold you up while shooting:

   * A fresh account lands in the setup assistant. Before launch:
     `simctl spawn <UDID> defaults write de.ratslotse.dev ratslotse.onboarding.done -bool true`.
   * `SIMCTL_CHILD_RATSLOTSE_DEBUG_ROUTE='/council/decision?id=…'` opens native
     pages directly (decision, "Mehr" targets) — you do not have to tap your
     way there every time.
   * Text comes in via paste, and iOS asks „Einsetzen erlauben?“ every time.
     Paste the text BEFORE the piece; the piece starts with the tap on
     „Senden“.
   * Two taps in quick succession: the second falls into the first one's
     animation and fizzles. Every tap is its own piece.
   * The app loads images and clips from ratslotse.de — locally, new media in
     the card stay black until they have shipped.

   All or nothing here too: if one highlight lacks the app version, the app
   gets the web pictures for the whole edition. And a feature that does not
   exist in the app at all (2.2.0: the glossary) gets `only="web"` — only what
   you can also find on your own device is announced.

---

## Looking into an error a user reported

| Step | File |
|---|---|
| See the list | Admin panel → *Fehler* (`GET /api/admin/errors`) |
| Where it comes from | Column *Herkunft*: `server` = unhandled exception, `browser` = reported by the frontend |
| What is stored | `kern/fehler.py` — and `tests/test_fehlersammler.py` for what is not |
| Done | Tick in the row (`POST /api/admin/errors/{id}/resolve`); if it shows up again, it jumps back to open |

**What catches you:** `tests/test_fehlersammler.py` (what is stored and what is
not, grouping, "only the first report"), `tests/test_endpunkt_schutz.py` (the
open endpoint is listed with a reason in `OEFFENTLICH`),
`web/frontend/lib/fehler-melden.test.ts` (no query, no cookie, cap per page).

## Updating the technical docs

The docs under `docs-site/` have two kinds of pages:

* **Generated** ones under `referenz/` — cron jobs, feature flags, roles, eval
  runs, workflows. Never change them by hand:
  `python scripts/docs_reference.py` writes them from the registries.
* **Written** ones — everything else. Whoever changes behaviour changes the
  paragraph about it in the same pull request. Which page explains a feature is
  noted at the flag (`kern/features.py`, field `docs`).

A **new environment variable** gets a line in the matching table under
"Umgebungsvariablen" in `betrieb.md` (variable, purpose, default). A **new
page** gets an entry in the sidebar (`docs-site/astro.config.mjs`). Links
within the docs start with `/docs/`.

**What catches you:** `tests/test_docs_current.py` holds everything that can be
checked without judgement: paths, symbols, models, API routes and environment
variables (with defaults) that the docs name, against the code; every variable
the code reads, against the docs; cron jobs, steps of the weekly run and MCP
tools; links, anchors and the sidebar. Before pushing,
`python scripts/pruefe.py --nur doku` runs as well. Whether a paragraph is
still **true**, no test sees — that stays manual work in the pull request.

---

## When a guard fires

It names the command that fixes the problem in its message. If it does not,
that is a bug in the guard and should be fixed — "assert False" costs the next
person half an hour.

**A red guard is almost never too strict.** The rules here all exist because of
an outage they once failed to prevent; the comments name it. Read it before you
extend the exception list.
