# Rules for `web/frontend/`

Next.js 16 (App Router, Turbopack) with React 19, the web application only.
Until 11/2026 the same code was additionally built as a static export into a
Capacitor shell (Android, never published); some conventions below come from
that time and still apply.

**Required reading before UI work:** [`DESIGNSPRACHE.md`](DESIGNSPRACHE.md).
For charts also: [`components/grafik/README.md`](components/grafik/README.md).
General rules: [`../../AGENTS.md`](../../AGENTS.md).

**The docs for the installed Next version ship with the package:**
`node_modules/next/dist/docs/` (after `npm ci`). Next 16 differs in many places
from what you know from 14 (`params` and `searchParams` are promises,
`middleware.ts` is called `proxy.ts`, `next lint` no longer exists) — read up
there before using a Next API from memory. `next dev` would write the same
hint into an `AGENTS.md` by itself; that is switched off in `next.config.mjs`
(`agentRules: false`), the rules live here.

## First: fetch real data

Building a UI against an empty database means building past the data. A list
that never sees more than three entries never gets pagination. A title that is
never long only wraps on the server. A field that is always `null` locally
goes unnoticed.

```bash
python scripts/lokale_daten.py hol    # council data from dev, ~220 MB, ~25 s
python scripts/lokale_daten.py setz   # into data/ of THIS worktree
python scripts/saat_konten.py         # add made-up accounts
```

After that the holdings are there: about 8,200 decisions, 870 sessions, 42,000
speeches, plus an account with topics and matches. Sign in as
`nutzerin@example.org`, `chef@example.org` (admin section) or
`ratsfrau@example.org` — only she gets the **Werkzeuge**, which depend on the
`council_tools` permission (the budget is public since 12/2026). The password
is `password123` everywhere. `stand` says how old the snapshot is.

The snapshot carries **no** accounts and no personal data; more in
[`docs/rules/local-development.md`](../../docs/rules/local-development.md).

## The backend only via `lib/api.ts`

`api.get/post/put/del` sets the address, sends the session cookie along,
turns validation errors into German sentences, sets a timeout and handles 401
centrally.

**A bare `fetch("/api/…")` is a bug**, even if it works: it bypasses all of
that. Where the wrapper really does not fit (streams), use `apiUrl()` from the
same module. The rule came about because the relative path pointed into
nothing inside the Capacitor shell; it stays because one place for the address
is better than eighty.

Since 09/2026 this is no longer a plea but an ESLint rule
(`no-restricted-syntax` in `eslint.config.mjs`) and thereby part of
`npm run lint` and `pruefe.py`. It hits exactly the mistake — a string or
template literal starting with `/api/` — and leaves `apiUrl(…)` and absolute
URLs alone. It was introduced with **zero** violations in the existing code;
it does not clean up, it holds.

## Take response types from the contract

`lib/api-schema.ts` is generated (`npm run api:typen`), `lib/vertrag.ts` turns
it into usable types: `ApiAntwort<"/council/decision/{decision_id}">` — the
path **without** `/api`, `api.get()` adds that itself.

Retyping a response type in `lib/types.ts` creates a second truth next to the
backend. It goes stale silently, and in every frontend separately. So new
types come from `lib/vertrag.ts`; the remaining hand-written types are
leftover debt, not a model.

## Conventions from the time of the static export

The export is gone; these rules stay:

- `useSearchParams` forces the page into a Suspense boundary; without it
  `next build` aborts while prerendering. Where it is unavoidable, the
  boundary must really be there — otherwise use `window.location` after mount.
- Detail pages work with query parameters instead of dynamic path segments
  (`lib/routes.ts`). Mails, shared links and the iOS app know these addresses;
  changing them would need a redirect for each one.
- Paths are compared via `pfad()` from `lib/utils.ts`, not raw
  (`pathname === "/council"`): a trailing slash once made the exact comparison
  blind.
- A redirect in `next.config.mjs` never replaces updating the internal links.

## Measured traps

- **The dev server builds into a directory of its own.** A `next build` next
  to a running dev server overwrites its chunks; the page then returns a 404
  page for every chunk URL. That looks like a bug in the code and is not. The
  configuration is therefore a function of the phase — do not turn it back
  into an object. (Next 16 now separates dev and build itself, the dev server
  writes to `<distDir>/dev`, here `.next-dev/dev`. Our own separation stays
  because the deploys depend on it.)
- **Turbopack writes no cache to disk**, neither when building nor in the dev
  server (both switches in `next.config.mjs`). After one afternoon the dev
  cache weighed 1.4 GB per worktree and held on to an error that was none —
  even a restarted dev server reported it. Whoever switches the cache on reads
  the reasoning there first.
- **The deploy builds next to it as well.** The same picture hit the old
  `next start` on the servers: every page unstyled until the restart. The
  deploys therefore build with `NEXT_DIST_DIR=.next-build` (only effective in
  the build phase) and only switch over right before `systemctl restart`;
  `tests/test_pruefe_build_chunks.py` holds the order in both deploy
  workflows.
- **The build's type check also reads `.next/types` — the types of the build
  that is currently serving.** `tsconfig.json` includes all three build
  directories (otherwise Next rewrites it on every run), and Next puts a check
  line per route there. If that does not match the new state — a route deleted
  or moved, a different Next — the build fails on files that are not its own
  (22.11.2026 on dev: "Cannot find module 'next/types.js'"). The deploys
  therefore remove `.next/types` before the build; `next start` does not need
  it. **No `exclude` in the tsconfig for this:** the ordinary build into
  `.next` then no longer checks the page exports at all and still reports
  success. Locally the same picture after switching branches:
  `rm -rf .next/types`.
- **Tailwind's `min-[…]` shorthand is off in this project.** The class is in
  the DOM, but there is no CSS. Use named breakpoints.
- **Measure widths with `getBoundingClientRect()`**, not `clientWidth` — that
  one rounds, and visibly so on exactly the window widths nobody tests.
- **The map tile parameter is called `key`, not `api_key`.** A wrong name
  returns status 200 with a watermark; the error looks like "the key does not
  work". The URL is built in one place, `lib/basemap.ts`.
- **A gate needs its entry points too.** Page locked, but navigation and
  metadata not — then the links stay and lead nowhere. This applies unchanged
  to the permission gate: whoever locks a section locks every anchor pointing
  to it as well.
- **A Suspense boundary hides server-rendered content from crawlers.** React
  streams every boundary larger than 12.8 KB as a placeholder plus a
  `<div hidden>` that a script moves into place — even when the content was
  ready (measured 03.12.2026, Next 16.4 / React 19.3). `loading.tsx` is such
  a boundary. The pages that render for crawlers (decision, session, item,
  topic) therefore have no Suspense of their own, frame themselves
  (`components/page-frame.tsx`), and a guest's full page load goes to their
  twin under `/full-page/…` without `loading.tsx` (`lib/full-page.ts`). A new
  page of that kind needs all three; `lib/full-page.test.ts` holds the list.
  Check with `curl` against `next start`, not `next dev` — dev streams
  differently.
- **The budget pages render on the server too, differently** (12/2026).
  Their data sits in dozens of components, not in one view, so the server
  loads the first wave of addresses of each page (`lib/haushalt-ssr.ts`,
  measured by recording a guest's first load) and puts them into the query
  cache as `[SSR_SEED, path]`; `useFetch` and `usePreload` take them from
  there (`components/haushalt/server-seite.tsx`). No twin is needed — no
  `loading.tsx` sits above them — but no Suspense either, and nothing that
  differs between server and browser during render: `new Date()` with
  milliseconds put the "today" line of the budget timeline a few thousandths
  of a pixel off and broke hydration. If a page changes an address, the list
  goes stale silently: that component then fetches in the browser again and
  is missing for crawlers only — re-record after larger changes.
  **The answers do not travel in the RSC payload** (19.12.2026): as props
  they sat in the HTML a second time, as escaped JSON — 61 of 102 KB gzip on
  the overview. Lighthouse charges the whole document to the first paint;
  the six heaviest pages stood at FCP 1.4–1.5 s and tipped between 99 and
  100. Now the server render takes them from a per-request store
  (`lib/haushalt-saat.ts`), and the browser loads them in one preloaded
  request from `/haushalt-daten` and waits for it before hydrating
  (`components/haushalt/saat.tsx`). Measure Lighthouse locally through HTTP/2
  (as on prod), not against plain `next start`: over HTTP/1.1 every
  stylesheet costs its own connection, and FCP comes out 0.5 s too slow.

## Shared notes also run in the app

`embed/notiz` bundles the shared notes (`components/notiz/shared-note.tsx`,
`gemeinsam-teile.tsx`, `lib/shared-note-*.ts`, TipTap, Yjs) into one page for
the iOS app (`ios/Resources/shared-note.html`, Tim's decision 04.12.2026).
Three modules are swapped there (`embed/notiz/shims/`): `@/lib/api` and
`@/lib/page-image` go through the app, which holds the token; `next/dynamic`
has no Next around it.

**Changing that code means rebuilding:** `npm run embed:notiz`, then commit
the page and `embed/notiz/bundle.lock.json` along. `tests/test_embed_notiz.py`
fails with that command otherwise — the app would ship the old notes.

## Check permissions, not roles

`user.role === "admin"` appeared in six places until 09/2026. An account now
carries **several** roles, and every new one would have needed all six — the
forgotten place does not report itself, it lets someone in or locks them out.
That is why every check goes through [`lib/rechte.ts`](lib/rechte.ts):

```ts
import { darfAdmin, darfWerkzeuge, hatRecht } from "@/lib/rechte";
```

The permissions come as `user.permissions` from the contract; which role
carries which only the server knows (`kern/roles.py`). A new role thus takes
effect without a frontend release. **A role name in the frontend is a step
backwards** — in a dropdown, too: the admin panel builds its own from
`GET /admin/roles`.

Two things depend on this:

- **Wait for `loading` before locking.** `useAuth()` only knows the
  permissions after `/auth/me`; a `notFound()` before that hits every
  authorised person on the first visit and on every reload.
- **The gate in the frontend is courtesy, not protection.** The lock sits at
  the endpoints. A section whose pages are gated but whose routes are open is
  open.

## What the checks do NOT see

`tsc --noEmit` catches type errors, nothing else: no CSS class, no layout, no
`next build`. The two chart probes recompute scales and tile geometry,
because both errors were type-correct. A picture before the merge replaces
none of these checks — and none of them replaces the picture.

## Tests for `lib/`: only where a regression is expensive

The rule from [`../../tests/AGENTS.md`](../../tests/AGENTS.md) applies: changes
are proven by running them, and a test is only added where a silent
regression is expensive. `npx vitest run` runs via `pruefe.py` and CI; test
files live **next to** their module: `lib/live.ts` → `lib/live.test.ts`.

**What can belong here:** calculations people rely on (percentages, euros,
scales), time windows and deadlines, addresses and deep links, parsers (event
stream, splitting text). The edge case is one line here; in a browser test it
often cannot be produced at all ("16:29 versus 16:30" in the live window would
need a staged system clock).

**What does NOT belong here:** formatting for display, copy, constants — and
components. A test that renders JSX usually ends up checking its own fixture
(see [`../../tests/AGENTS.md`](../../tests/AGENTS.md)) and needs a DOM
emulation that has to be updated with every React version. Flows through the
UI are checked by the browser tests (`npx playwright test`).

**vitest 5 (since 11/2026) behaves differently from older examples in three
places.** The call history of every mock is cleared before each test
(`clearMocks` is on by default): a module-level `vi.fn()` carries no calls over
from the previous test. `vi.mock(…)` and `vi.hoisted(…)` sit at the top level
of the file, otherwise the run aborts instead of warning. And an
`expect(p).rejects…` without `await` fails the test. Node ≥ 22.12 is required.
vite only enters the tree as a peer of vitest — Next builds with Turbopack and
does not need it. The configuration is called `vitest.config.mts`; why `.mts`
and why the pool is pinned there is explained in the file.

**Browser storage without jsdom.** `lib/__testhilfen/speicher.ts` provides a
`localStorage`/`sessionStorage` stand-in including a "locked" switch — the
real case in a private window. Loading a whole DOM emulation for that costs
seconds per run.

**Do not pin tests to the output of the locale database.**
`toLocaleDateString` returns "Mi." or "Mi" depending on the ICU version. A
test on the exact spelling breaks with the next Node upgrade without anyone
having made a mistake — check the promise (which day, how long), not the
characters.

## Browser tests: what they cover and how to run them

```bash
npx playwright test tests/e2e/09-konto    # one file — the normal case locally
E2E_PORT=3010 E2E_API_PORT=8012 npx playwright test tests/e2e/09-konto   # on free ports
npx playwright test $(node tests/shard-specs.mjs 2 8)   # exactly what part 2 of CI runs
npx playwright test                       # everything — 15–20 minutes locally, see below
```

**A new browser test only for an important path** — one whose breakage locks
users out, loses data or takes away the main function (sign-in, account, Frag
den Rat, setting up notifications, opening a decision and a session,
navigation) — and for the accessibility check. Anything else a change shows is
proven by the picture. An existing spec that only checks that a text or
element is there, and turns red on an intended change, is deleted instead of
updated.

**Locally only the files for your change; CI runs the whole suite.** Serially
on one machine it takes 15–20 minutes (measured 22.11.2026: 19 min for 426
tests), in CI on eight runners about five. Whoever starts everything locally
"to be safe" waits four times as long for the same result. Locally, run the
spec files that check the changed area — plus `12-navigation` and `14-layout`
as soon as the shell (navigation, layout, `globals.css`) is touched. For
anything that brings new tests, run once against the empty database (see
below).

**In CI the suite runs on eight runners**, distributed by measured duration
per file (`tests/shard-specs.mjs`, numbers in `tests/e2e-durations.json`, see
`e2e.yml`). Each brings its own backend on its own throwaway database, so the
parts share nothing. A new spec file runs along automatically — without an
entry, with medium weight. If the parts visibly drift apart:
`python scripts/e2e_durations.py --write` pulls the durations from the latest
green run.

**What does NOT work locally: starting several parts at once.** Different
ports are not enough — all `next dev` processes of a worktree share **the same
`.next-dev/`**. Since Next 16 the second one does not even start:

```
⨯ Another next dev server is already running.
- Local:        http://localhost:3410
- PID:          39577
```

That also applies to a dev server still running from working on a page:
Playwright starts its own (`npm run dev -- --port …`) and fails because of it.
Stop your OWN one first (the PID is in the message). Up to Next 15 both
started and broke each other's webpack cache. The result looked like a real
finding and was none: 21 failures across four simultaneous parts, the same
suite serially 140/140 green, each part green on its own (measured
07.09.2026). Whoever really wants to measure the parts in parallel needs one
worktree each — or skips it and measures them one after another.

**The ports are configurable, and you really need that.** This repo is worked
on in several `git worktree`s at once, and there is almost always a `next dev`
on 3000 already. Playwright then aborts with "is already used" — and the
obvious way out, killing the other process, hits another session's work. Ask
`lsof -ti :3000` first, then take a free port.

**The council database is EMPTY in CI.** Locally `tests/start-backend.sh`
pulls the snapshot from `~/.cache/ratslotse`; in CI there is none. A test that
points at a specific decision is therefore blind there — either it mocks its
data (`page.route`) or it checks a promise that holds in both cases ("the page
offers a game OR says there is none right now"). **Run your new specs once
against empty before pushing:**

```bash
mkdir -p /tmp/leer && XDG_CACHE_HOME=/tmp/leer npx playwright test tests/e2e/<your-spec>
```

That is exactly how the only test that was green only with data was found.

**The main paths and where they are covered** (a selection; every spec is in
`tests/e2e/`):

| File | What it covers |
|---|---|
| `01-auth` | Register, sign in, sign out, password visibility |
| `02-dashboard` | "Heute" |
| `03-oeffentlich` | What works WITHOUT an account — and what does not |
| `04-council` | Decisions, sessions, filters, shared session |
| `05-topics` | Own topics |
| `06-visual-pages` | Screenshots of all main pages, mobile and desktop |
| `07-qa-feedback` | Thumbs on the AI answer |
| `08-haushalt` | All 15 budget pages, with and without an account (public since 12/2026) |
| `09-konto` | Display name, password, appearance, deletion, sign-out |
| `10-merkliste-abos` | Watch list (groups, search, removal) and committee subscriptions |
| `11-quiz-admin` | Quiz and the admin boundary (three accounts, three permission sets) |
| `12-navigation` | Every navigation item, the active state, deep links |
| `13-einrichtung` | The assistant — which all the others deliberately skip |
| `14-layout` | No page scrolls sideways (390 px and 320 px); the answer with the party block stubbed at 375 and 320 px |
| `36-barrierefreiheit` | axe (WCAG 2.2 AA + best practices) on all main pages, light and dark, **zero findings**; focus never under a fixed bar (390 px) |

**Accessibility: exceptions sit on the element.** Whatever deliberately does
not fit (the budget bar is as narrow as its amount) carries
`data-a11y-ausnahme="<rule>"`; the reason is in
`tests/e2e/a11y-ausnahmen.json`; `tests/test_a11y_ausnahmen.py` holds both
directions. No switching off a rule for a whole page — a new finding next to
it would slip through.

**The assistant is the special case.** `einrichtungUeberspringen()` switches it
off via the server, because its surface (`fixed inset-0`) catches every click:
the sign-out button is visible behind it AND unreachable. Whoever tests the
assistant itself does NOT call the helper — and needs a **fresh** account per
test, because an account that has been set up never sees it again.

## Layout invariants instead of pixel comparison

`14-layout.spec.ts` checks **one** promise, on every page: the page does not
scroll sideways. On a phone that is the most common layout bug — a wide
table, a long word without a break opportunity, one `min-w` too many — and on
a desktop it never shows.

**Why no pixel comparison.** It reports every intended change as an error and
gets clicked away after the third time. What is design belongs in front of
Tim's eyes (a picture before the merge, see
[`docs/rules/checks-and-merging.md`](../../docs/rules/checks-and-merging.md));
what is mechanics belongs in a test that only fires on a real break.

**An element MAY overflow** if it or an ancestor scrolls itself — that is
exactly how wide tables should be built (`overflow-x: auto`). The test takes
that into account; it only reports what pushes the WINDOW.

**A known finding goes in as `test.fail()`**, not into a list nobody reads:
the test reports as soon as someone fixes it, and then the marker comes out.
That is how the start page sat in there until 10/2026 (14 px too wide at
320 px); since the review it and five more pages fit the width and are
explicitly checked at 320 px.
