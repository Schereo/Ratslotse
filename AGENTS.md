# Ratslotse

Ratslotse opens up public council information from Oldenburg: as a
[web application](https://ratslotse.de) and a native iOS app, with research,
source references and notifications by email or app push.

> This file is the **map** of the project rules for contributors and coding
> agents: one or two sentences per rule and a link to the details.
> `CLAUDE.md` is a symlink to it, in every subdirectory as well — Claude Code,
> Codex and other agents read the same file. Whoever changes a rule changes it
> here or in the linked detail file.
> Start here as a human: [CONTRIBUTING.md](CONTRIBUTING.md). Technical docs:
> [ratslotse.de/docs](https://ratslotse.de/docs) (source in `docs-site/`).
> User-facing text (UI, mails, changelog) stays German; code and developer
> docs are English.

## Repo layout

| Path | Contents |
|------|--------|
| `council/` | Council scraper (SessionNet, address in `council/ris.py`), protocol parsing, LLM classification, watcher |
| `kern/` | Shared infrastructure: LLM client (`llm.py`), SQLite store (`store.py`), email, push, prompts |
| `scripts/` | Cron jobs and ops tools (`check_*.py`, `weekly_enrich.py`, `backup_db.py`, …) |
| `web/backend/` | FastAPI backend (uvicorn) |
| `web/frontend/` | Next.js frontend; **design language: `web/frontend/DESIGNSPRACHE.md`** |
| `ios/` | Native SwiftUI app for iPhone and iPad |
| `docs-site/` | Astro Starlight technical docs |
| `docs/rules/` | The details behind this map (see "Where to find what" below) |
| `changelog.d/` | Changelog fragments: one file per PR, collected at the version cut |
| `eval/` | Eval harness for LLM quality |
| `kommunalwahl/` | Election programme comparison, candidate register and reference data for election night; start with `kommunalwahl/README.md` |
| `docs/archiv/` | Historical plans; no current instructions |

## Where to find what

| File | What it covers |
|---|---|
| [`web/frontend/DESIGNSPRACHE.md`](web/frontend/DESIGNSPRACHE.md) | **Design language** — colours, type, spacing, building blocks, interaction, anti-patterns; required reading before any UI work |
| [`docs/rules/local-development.md`](docs/rules/local-development.md) | Running locally, real data, the nightly dev mirror, `launch.json`, where "nwz" comes from |
| [`docs/rules/checks-and-merging.md`](docs/rules/checks-and-merging.md) | `pruefe.py`, browser tests, docs checks, type ratchet, hooks, layers, merging, pictures for UI PRs |
| [`docs/rules/deployment-and-releases.md`](docs/rules/deployment-and-releases.md) | Branch model, release, app contract, deploy, smoke test, feature flags, dev environment, secrets, changelog |
| [`docs/rules/configuration.md`](docs/rules/configuration.md) | The `.env` variables |
| [`docs/rules/accounts-and-permissions.md`](docs/rules/accounts-and-permissions.md) | First admin, roles and permissions, disposable addresses, rejected sign-ups |
| [`docs/rules/jobs-and-monitoring.md`](docs/rules/jobs-and-monitoring.md) | The crons, paused jobs, deploy step-aside, error collector, heartbeat |
| [`docs/rules/objections.md`](docs/rules/objections.md) | A person objects to their data: procedure, checklist, reply template, how the lock works |
| [`docs/rules/code-conventions.md`](docs/rules/code-conventions.md) | Design language, no real addresses in the repo, prompts as code, `notify.einreihen`, council info address, fastembed |
| [`RECIPES.md`](RECIPES.md) | Step-by-step recipes: endpoint, page, column, cron, role, flag, release — and which guard catches which mistake |
| [`.claude/skills/verify/SKILL.md`](.claude/skills/verify/SKILL.md) | Proving a change by running it: data and accounts, endpoint, picture, script — and what the report shows |
| [`REVIEW.md`](REVIEW.md) | What a review looks for first, and what it skips |

**Rules per layer.** Every larger directory has its own `AGENTS.md` (with
`CLAUDE.md` as a symlink) holding the rules that apply exactly there; it is
read along as soon as you work there:

| File | What it covers |
|---|---|
| [`council/AGENTS.md`](council/AGENTS.md) | Scraper, parsers, stores: schema **and** migration, keeping the registers up to date |
| [`council/cities/AGENTS.md`](council/cities/AGENTS.md) | City store: one adapter per council information system, plausibility check after every harvest |
| [`kern/AGENTS.md`](kern/AGENTS.md) | Notifications only via `notify.einreihen`, LLM calls, cron intervals |
| [`web/backend/AGENTS.md`](web/backend/AGENTS.md) | New endpoints: response shape in `antworten.py`, regenerate the contract |
| [`web/frontend/AGENTS.md`](web/frontend/AGENTS.md) | Backend only via `lib/api.ts`, types from `lib/vertrag.ts`, design language, browser tests |
| [`ios/AGENTS.md`](ios/AGENTS.md) | Regenerating with XcodeGen, hand-written models, decoding traps |
| [`scripts/AGENTS.md`](scripts/AGENTS.md) | Cron jobs: `run_guarded`, interval in `kern/jobs.py`, metrics |
| [`tests/AGENTS.md`](tests/AGENTS.md) | When to write a test at all (rarely), guard tests, how to build one |

## Workflow

1. **One task, one branch, one pull request.** Feature: branch from `dev`, PR
   with `--base dev`. Fix: branch from `main`, PR with `--base main`. Changes
   that do not belong to the task stay out of the commit.
2. **Before pushing:** `python scripts/pruefe.py` (short: `--schnell`) — checks
   the same as CI. Locally run only the browser test files for your own
   change. If someone else's server is already running, **never** kill the
   process; use free ports instead (`E2E_PORT=3010 E2E_API_PORT=8012`).
3. **Hooks:** `git config core.hooksPath .githooks` — the path must be
   **relative**, otherwise `pre-push` silently does not run in worktrees. In
   Claude Code, `scripts/hooks_einrichten.py` does this at startup.
4. **UI PRs:** Tim gets a picture of the changed spot before the merge. On
   `dev` the PR is then merged without waiting for an OK; a UI PR against
   `main` waits for Tim's OK.
5. **Merge** with `python scripts/merge_wenn_gruen.py --pr <number>` once CI is
   green — never by hand (in Claude Code a deny rule blocks the squash by
   hand). With red checks, conflicts or missing permissions, do not merge;
   report the blocker.
6. **The release** `dev` → `main` is manual: a merge commit, **not** a squash;
   run `python3 scripts/ios_vertrag.py --ausgeliefert` first. The steps are in
   [`RECIPES.md`](RECIPES.md) under "Cutting a release". A workflow merges
   `main` back into `dev` by itself.

Details and reasons:
[`docs/rules/checks-and-merging.md`](docs/rules/checks-and-merging.md),
[`docs/rules/deployment-and-releases.md`](docs/rules/deployment-and-releases.md).

## Fixed rules

- **Changelog:** every user-relevant PR adds `changelog.d/<slug>.md` —
  frontmatter `kategorie: hinzugefuegt | geaendert | behoben`, then a German
  entry starting with a bold core sentence, **no heading, no PR number**.
  Behind a flag, add `schalter: <key>`; a new or changed feature adds
  `wirkung: <key>` (see below).
  → [deployment-and-releases](docs/rules/deployment-and-releases.md#changelog)
- **No real email addresses in the repo** — use `example.org`; the repo is
  public (`scripts/lint_adressen.py`). → [code-conventions](docs/rules/code-conventions.md)
- **No word about a locked person** — no name, no detail of a case, not in
  tests, commits or PRs either. → [objections](docs/rules/objections.md)
- **Layers only point downwards:** `kern ← council ← app ← scripts`, plus
  `eval`; `tests/test_schichten.py` holds the allowed arrows.
- **Type check:** `kern/` and the backend core are a hard gate; `council/`,
  the routers, `scripts/` and `eval/` are under a ratchet — the number of
  findings may only go down. → [checks-and-merging](docs/rules/checks-and-merging.md)
- **Whatever should not be on in prod yet** goes behind a flag from
  `kern/features.py` (frontend: `useFeature`); on dev all flags are on. A flag
  is not a permission check and carries `fertig_wenn` and `docs`.
  → [deployment-and-releases](docs/rules/deployment-and-releases.md)
- **Check permissions, never role names:** `require_permission("…")`,
  `lib/rechte.ts`, `User.can(_:)`. Roles are defined only in `kern/roles.py`.
  → [accounts-and-permissions](docs/rules/accounts-and-permissions.md)
- **Notifications only via `notify.einreihen`** — otherwise they bypass the
  off switch, quiet hours and the daily limit.
- **Crons** run inside `run_guarded`; whoever changes the crontab updates the
  interval in `kern/jobs.py`. Long loops pass `stopp` through and write in
  batches. → [jobs-and-monitoring](docs/rules/jobs-and-monitoring.md),
  [`scripts/AGENTS.md`](scripts/AGENTS.md)
- **Every feature says how we know it works:** an entry in `kern/wirkung.py`
  (question, target, review date, counters) and `wirkung: <key>` in its
  changelog fragment — or `wirkung: keine — <reason>`. Admin → Nutzung →
  Wirkung shows it; the heartbeat mails the numbers on the review date.
  → [jobs-and-monitoring](docs/rules/jobs-and-monitoring.md#does-a-feature-work-every-feature-gets-a-measurement),
  [`RECIPES.md`](RECIPES.md)
- **Prompts** are code in `kern/prompts.py`, not database content.
- **Council info addresses** only via `council/ris.py` (`ris.page_url`,
  `ris.get`, …) or `web/frontend/lib/ris.ts`; **map tiles** only via
  `web/frontend/lib/basemap.ts`.
- **Before UI work** read the design language:
  [`web/frontend/DESIGNSPRACHE.md`](web/frontend/DESIGNSPRACHE.md).
- **The technical docs are checked too:** lists with a source in code are
  generated by `python scripts/docs_reference.py`;
  `tests/test_docs_current.py` holds the written pages against the code.
- **Whatever only dev enriches** belongs in `DEV_ONLY_TABLES` — otherwise the
  nightly mirror deletes it. → [local-development](docs/rules/local-development.md)
- **Tests are the exception.** A change is proven by running it — the running
  service, a picture, a script against real data. A test is only added where
  a silent regression is expensive (parsers, migrations, permissions and
  privacy, numbers, notification gates, contracts), and as a guard for
  project rules. No tests on copy, constants, mock calls or UI behaviour;
  whoever touches a weak test deletes it. → [`tests/AGENTS.md`](tests/AGENTS.md)
- **The database is `data/ratslotse.sqlite`** (`RATSLOTSE_DB`); "nwz" in
  variable and unit names is a legacy name.

## Running locally

```bash
python scripts/lokale_daten.py hol && python scripts/lokale_daten.py setz   # real council data
python scripts/saat_konten.py        # made-up accounts
python scripts/dev.py start          # backend on a free port; prints the line for the frontend
.venv/bin/python -m pytest tests/ -q
```

Setup, frontend and docs server:
[`docs/rules/local-development.md`](docs/rules/local-development.md).
