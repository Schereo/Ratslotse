# Deployment and releases

> The short version is in the root [`AGENTS.md`](../../AGENTS.md). This file
> holds the details and the reasons — the "why" you need when a rule seems to
> be in the way.

## Branch model

Hosted on a private VPS. Since 08/2026: **`main` is the prod state, `dev` the
integration branch.**

| What | Target | How |
|-----|-------|-----|
| **New feature** | PR with `--base dev` | Squash merge; every push to `dev` deploys to dev.ratslotse.de |
| **Fix/hotfix** | PR with `--base main` | Squash merge; deploys to prod right away. `main` then flows back into `dev` (see below) |
| **Release** | PR `dev` → `main` | **Merge commit, do NOT squash** — otherwise the branches diverge for good. The version cut (changelog + tag) belongs in this PR |

**Before the release: what breaks the app in the store?** It was built
against `main`; after the merge the server answers according to the new
contract. A renamed field reaches the app by no route — for a non-optional
field, decoding aborts and the view stays empty.

```bash
python3 scripts/ios_vertrag.py --ausgeliefert
```

This shows, grouped by view, what aborts and what silently stays empty. If
anything is listed, a new app build has to go to the store **and**
`APP_MIN_BUILD` has to be set to its build number (the app asks
`/api/app-config` before anything else and then shows the update screen
instead of the broken view).

## Deploying to prod

**Only a merged pull request into `main`** triggers the prod deploy
(`.github/workflows/deploy.yml`, trigger `pull_request: types:[closed]` +
`merged == true`) — a direct push to `main` does **not** deploy. The action
builds the docs, rsyncs the code to the server (via SSH ProxyJump, target
hosts as GitHub secrets) and puts the new state into service. `.env`, `data/`
and `.venv/` are not overwritten.

**Two ways since 12/2026** ([`deploy/blaugruen/README.md`](../../deploy/blaugruen/README.md)):
if no file with schema or migrations changed since the deployed commit
(`data/.ausgeliefert`, decided by `scripts/deploy_weg.py` before barrier and
rsync), the deploy goes **blue/green without downtime**, as on dev. Otherwise,
or when in doubt, it runs behind the **maintenance barrier** as before, on the
units of the active colour. Measured over 20.11.–08.12.2026, 44 of 60 deploys
would have gone without downtime. The units are `nwz-web-api@blau|gruen` /
`nwz-web-frontend@blau|gruen`; `python3 scripts/blaugruen.py status` shows
which one is live. After changing `.env` (feature flags, `APP_MIN_BUILD`):
`python3 scripts/blaugruen.py neustart`.

**During the maintenance barrier users see a maintenance page** (since
12/2026). The barrier marker `data/.release-maintenance` stands from before the
rsync to after the migration — measured about two minutes per deploy — and
blocks every database open. The frontend proxy checks the same file and answers
every page with a 503 page "Ratslotse wird gerade gewartet" that reloads itself
once `/api/health` is back ([`web/frontend/lib/wartung.ts`](../../web/frontend/lib/wartung.ts)).
The API answers 503 with `wartung: true` (`web/backend/app/main.py`), and an
already open page reloads into the maintenance page (`lib/api.ts`). `/api` is
deliberately not in the proxy matcher: Next buffers every request body there.

**A smoke test runs after the restart.** `scripts/rauchprobe.py` calls the
endpoints that need no account on the freshly started service and checks
every response against `api/openapi.json` — required fields present, types
matching. The reason: `/api/health` does not touch the database, but a query
on a column that a migration has just removed only throws on the first real
call. Since it was extended, the **signed-in** surface is covered too: the
probe builds itself a token on the server, valid for five minutes, from
`WEB_JWT_SECRET` and the account row of `RAUCHPROBE_KONTO` (default:
`WEB_ADMIN_EMAIL`). Nothing is stored and nothing extra needs setting up. With
it, the probe fetches the council content, the analyses and all 20 budget
layers — nothing personal, nothing that writes, nothing that costs a language
model call; `tests/test_rauchprobe.py` holds that. Without `.env` this part is
skipped instead of failing.

If a probe fails, the deploy is red (the services are already running the new
state by then — the message is the alarm, not a rollback). Locally against
your own server: `python3 scripts/rauchprobe.py --basis http://127.0.0.1:8000`.

**The merge back into `dev` runs by itself.** Every push to `main` triggers
`.github/workflows/sync-main-to-dev.yml`, which brings the production state
back into `dev` as a normal merge — measured on 21.09.2026: 15 seconds after
the merge the gap was 0. On a conflict it overwrites nothing; it turns
**red** and makes the manual resolution visible. Only then is there anything
to do:

```bash
git fetch origin && git checkout dev && git merge origin/main && git push origin dev
```

Until 09/2026 this command was listed here as mandatory after every fix. It
does no harm, but by now it only says "Already up to date" — and a rule that
never does anything eventually gets read past on the one occasion it matters.

## Keeping things off prod

**Environment gate:** features that should not (yet) be visible on prod check
`process.env.NEXT_PUBLIC_RATSLOTSE_ENV === "dev"` and otherwise return
`notFound()`. Only the dev build (`deploy-dev.yml`) sets the variable — so the
code can safely ride along with a release to `main`; there the page stays a
404.

**Feature flags (since 09/2026), when the gate is too coarse.** The
environment gate only knows "visible on dev, not on prod". To ship something
to prod and switch it on and off there **individually**, use a flag from
[`kern/features.py`](../../kern/features.py):

```bash
FEATURE_FLAGS=neue-suche      # in .env, then restart the service
FEATURE_FLAGS=*               # all of them — that is how dev is set up
```

**On dev all flags are on** (`FEATURE_FLAGS=*`, Tim's decision 07.09.2026):
what is merged is visible there without every PR adding an entry to the VM's
`.env`. A flag thus only controls what is already visible on **prod** — the
list stays explicit there.

In the frontend: `useFeature("neue-suche")` from `lib/features.ts`. The list
comes via `/api/app-config` — **deliberately not** via `NEXT_PUBLIC_…`: that
is compiled in at BUILD time, so flipping a flag would need a rebuild and a
deploy, which is exactly what the flag is meant to avoid (the same trap as
with the CARTO key, see below).

**A new flag is off on prod until Tim releases it by name** (24.12.2026). A
release alone does not switch anything on: big features go on together with
their card, clips and mail ([`RECIPES.md`](../../RECIPES.md), "Cutting a
release", steps 3 and 6).

**A flag is not a permission check.** It says whether something is *ready*,
not *who* may see it — that is what permissions are for, and the backend
enforces them. **And a flag is a debt:** every entry names under
`fertig_wenn` how to tell that it can go; `tests/test_features.py` reports a
flag nobody reads any more and a use that is missing from the registry (a
typo there is permanently OFF and looks like "not switched on yet").

## Secrets, review on request, map tiles

**GitHub secrets:** `SSH_PRIVATE_KEY` (deploy key), `VPS_HOST`,
`VPS_DEV_HOST`, `VPS_PROXY_HOST`, `VPS_PROXY_USER`, `VPS_USER`,
`VPS_SSH_PORT`, `VPS_KNOWN_HOSTS` (host keys of the three machines; without
them every SSH step aborts, instructions in `docs-site/…/betrieb.md`),
`ANTHROPIC_API_KEY` (for `docs-review.yml`), `CLAUDE_CODE_OAUTH_TOKEN` (for
`claude.yml`, see below), `CARTO_API_KEY` (map tiles, see below). The deploy
key is only handed to `.github/actions/ssh` and `.github/actions/ssh-config`.

**Code review on request:** `@claude` in a PR comment, a review or on a line
starts [`claude.yml`](../../.github/workflows/claude.yml) — without a mention
nothing runs. It is paid from Tim's Claude subscription instead of the API;
the token comes from `claude setup-token` and lasts one year. Claude may only
read and comment, and only accounts with write access can trigger it: the
repo is public, otherwise anyone could use up the subscription.

**Map tiles need a key.** Since 08/2026 CARTO burns an "API KEY REQUIRED"
watermark into every tile fetched without a key — the map keeps working but
looks broken. Both deploy workflows pass `CARTO_API_KEY` as
`NEXT_PUBLIC_CARTO_API_KEY` into `npm run build`; the URL is built in one
place, [`web/frontend/lib/basemap.ts`](../../web/frontend/lib/basemap.ts) —
**never write a tile URL directly into a component**. Two traps: the
parameter is called `key`, not `api_key` — a wrong name returns status 200
with the watermark, so the error looks like "the key does not work". And
because `NEXT_PUBLIC_` is compiled in at **build time**, a new key only takes
effect after a rebuild, not after a mere service restart. Locally the key
belongs in `web/frontend/.env.local` (gitignored) — never in the repo, which
is public.

## The dev environment (dev.ratslotse.de)

Its own environment next to prod, with its own databases and secrets (no mail
sending, no crons). Since 12/2026 it is a system container (Incus) on the prod
VM with its own network address and fixed limits (7 GB of memory, 2 GB of
the VM's swap); "dev VM" in these docs means that container. **No basic auth since 17.10.2026** — it got in the way of MCP
access (basic auth and bearer tokens both want the `Authorization` header),
and sign-in happens via an account anyway. Two things keep dev closed since
then: `SIGNUP_REQUIRES_APPROVAL=1` in `.env` (new accounts start as
`disabled` and are unlocked in the admin panel under *Web-Nutzer*innen* —
without mail sending they would otherwise be active immediately, on the dev
LLM key) and **no indexing**: `robots.ts` blocks everything in the dev build,
and Caddy additionally sends `X-Robots-Tag: noindex`. **Every push to the
`dev` branch** deploys there (`.github/workflows/deploy-dev.yml`, without a
test gate — the tests run on every PR). The runner builds the frontend (since
12/2026 — `next build` needed about 6 GB on the VM) and copies it over; the
dev VM pulls via `git fetch` + `reset --hard`, installs the backend
dependencies, unpacks the build after checking it belongs to that commit and
switches over **blue/green** (since 12/2026, [`deploy/blaugruen/README.md`](../../deploy/blaugruen/README.md)):
the new state starts as the second colour next to the running one, is
smoke-tested, an nginx switch on the VM flips `:3000` and `127.0.0.1:8000` over,
and only then does the old colour stop — no gap between stop and start any
more. The units are `nwz-web-api@blau|gruen` / `nwz-web-frontend@blau|gruen`;
`python3 scripts/blaugruen.py status` shows which one is live. Prod takes the
same path when no schema file changed (see above). **No force push to `dev`** —
since the switch the branch carries shared history.

**There is no second instance any more.** From 09 to 11/2026 the same VM ran
feature.ratslotse.de (branch `feature`, its own databases) and next to it a
database viewer at db.dev.ratslotse.de. Neither had been used for weeks, and
both were taken down on 15.11.2026. What should not be visible on prod yet
sits behind a feature flag (see above); on dev everything is on anyway.

## Changelog

Every user-relevant PR adds **one file**: `changelog.d/<slug>.md` —
frontmatter `kategorie: hinzugefuegt | geaendert | behoben`, below it the
entry in the usual style (German, starting with a bold core sentence),
**without a PR number**:

```markdown
---
kategorie: hinzugefuegt
wirkung: zustellweg-frage
---

**Kernsatz fett.** Dann der Fließtext.
```

**`wirkung:` is required for `hinzugefuegt` and `geaendert`** (since
07.12.2026): a key from `kern/wirkung.py`, or `keine — <reason>` when there is
really nothing to measure. `--pruefen` rejects a fragment without it; fragments
from before the rule are listed in `changelog.d/_ohne_wirkung.txt`, and the
cut removes the names it ships. Why and how:
[jobs-and-monitoring](jobs-and-monitoring.md#does-a-feature-work-every-feature-gets-a-measurement).

**A feature behind a flag** carries `schalter: <key>[, …]` in the
frontmatter. The cut leaves such a fragment in place until a version releases
the flag (`changelog_schnitt.py x.y.z --freigeben <key>,…`), and the
changelog page hides it outside dev. Otherwise the public changelog would
describe something that is off on prod. An entry that is only about the native
app carries `schalter: app-oeffentlich` until the app is in the App Store.

**No heading in a fragment.** The text is merged into *one* list item; a
`### …` in it ends up mid-sentence. `--pruefen` has rejected that since
09/2026 — before that, #816 appeared in the changelog as "- ### Kurzfassungen:
… Die Tragweite-Gründe …". Several paragraphs are fine; they are joined into
one running text.

One fragment per PR means two parallel branches never touch the same file, so
merges no longer collide in the changelog — and nobody has to guess the PR
number (it does not even exist yet while you write). Entries written directly
under `## [Unreleased]` remain valid; both ways coexist, and the cut handles
both.

**Version cut** (belongs in the release PR):
`.venv/bin/python scripts/changelog_schnitt.py x.y.z [--trocken]` — attaches
to each fragment the PR number of the squash commit that created it, sorts it
into its section under `## [x.y.z] – <date>`, deletes the fragments, updates
the compare links at the end of the file and sets the **app version**
(`MARKETING_VERSION` in `ios/`) to the same number. Then — **after the
release PR has been merged** — set the annotated git tag `vx.y.z`, push it and
create the GitHub release from it:

```bash
git tag -a vx.y.z -m "Ratslotse x.y.z" && git push origin vx.y.z
.venv/bin/python scripts/changelog_schnitt.py x.y.z --release --titel "vx.y.z — …"
```

**A major version also gets a card.** "Neu bei Ratslotse" shows users what is
new the next time they open the app, and goes out as mail and push at the
press of a button. The text is curated as code in
[`kern/releases.py`](../../kern/releases.py) and belongs in the same commit
as the cut; `changelog_schnitt.py x.y.0 --highlights` proposes a draft from
the fragments. **Only the big things** — at most four, each with a target in
the app; minor and patch versions get no card at all
(`tests/test_releases.py` holds that). **Until 09/2026 the card was meant for
every minor version** — that did not hold up: 2.3.0 to 2.7.0 all went out
without one, because curating is manual work and the clips need a round of
their own. Tim's decision, 21.09.2026: rather four cards a year that someone
actually made than a rule that is broken twenty times. `2.2.0` stays as
legacy (`KARTE_BESTAND` in `kern/releases.py`) — the card was live on prod,
and the list is a history. The title is a **name after the main feature**
("Das Teilen-Update"), not a half-sentence. Every highlight comes with a
**short clip** that shows the feature in use — from a script in
`web/frontend/release-clips/<version>.mjs`, recorded and cut by
`scripts/release_clips.py` and, since 3.0.0, framed with Remotion
(`web/clips/`: intro with the way to the feature, a short note per step beside the
place where something happens, up long enough to be read, a magnifier instead of zoom; since 4.0.0 with music and effects from
`scripts/clip_sound.py`; stored in
`web/frontend/public/neuigkeiten/<version>/`, always light; 16:9 in the
browser, the whole phone in the app) — the card is a stage to flip through,
not a bullet list. Sending is manual, in the admin panel under *Neuigkeiten*,
a few days after the deploy: shipping and announcing are two decisions.

**The card depends on its flags** (`Release.schalter`, since 10/2026). It
only appears, and can only be sent, once every feature it announces is on.
Reason: the 3.0.0 card was finished on dev when 2.11.0 was only meant to
bring code to prod, and `pending_for` would have shown it to every account
although Lotti, Mein Viertel and the ideas were off there.

The second command above was manual until 09/2026 and therefore failed three
times: v1.14.0, v1.15.0 and v2.0.0 were tags on GitHub without a release
being made from them — the releases page showed v1.13.2 as "Latest" for
weeks. A tag alone only appears there under "Tags". `--release` takes the
finished section from `CHANGELOG.md`, checks the tag and duplicates, and
shortens a year that is too long (GitHub: 125,000 characters) to the core
sentences plus a link instead of failing. The page ratslotse.de/changelog
renders `CHANGELOG.md` **plus** the open fragments at build time (they appear
there under "Unreleased") — for readers nothing changes.
