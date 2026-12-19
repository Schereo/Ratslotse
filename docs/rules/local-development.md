# Local development

> The short version is in the root [`AGENTS.md`](../../AGENTS.md). This file
> holds the details and the reasons — the "why" you need when a rule seems to
> be in the way.

## Setup

```bash
# Backend (FastAPI) — set up once
python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt \
  -r web/backend/requirements.txt -c constraints.txt

# then start it. The starter picks a free port, wires up the databases from
# data/ and refuses to share a process it does not own. That once cost half an
# hour (02.09.2026): the guessed port was held by a two-week-old server from
# another session, our own never started — and `/api/health` answered anyway.
python scripts/dev.py start     # prints port, PID and the line for the frontend
python scripts/dev.py status
python scripts/dev.py stop      # stops your OWN server, never someone else's

# Frontend (Next.js)
cd web/frontend && npm ci
# Example for backend port 8600; use the port from scripts/dev.py start:
BACKEND_URL=http://127.0.0.1:8600 NEXT_PUBLIC_API_BASE=http://127.0.0.1:8600 npm run dev

# Technical docs (separate terminal in the repo root, Node ≥ 22.23.4)
npm --prefix docs-site ci && npm --prefix docs-site run dev

# Tests (repo root)
.venv/bin/pip install -r requirements-dev.txt -c constraints.txt
.venv/bin/python -m pytest tests/ -q
```

Two SQLite databases live under `data/` (gitignored): `ratslotse.sqlite`
(accounts, topics, conversations) and `council.sqlite` (sessions, decisions).
Both are created locally on the first run.

## Work with real data

Freshly created, both databases are of little use: a list that never sees more
than three entries never gets pagination; a title that is never long only
wraps on the server. Therefore:

```bash
python scripts/lokale_daten.py hol    # council data from dev (~220 MB, ~25 s)
python scripts/lokale_daten.py setz   # put it into data/ of THIS worktree
python scripts/lokale_daten.py hol --voll && python scripts/lokale_daten.py setz --voll
                                      # with embeddings and attachment texts (~1.5 GB):
                                      # needed to measure "Frag den Rat" locally
                                      # (scripts/messstand.py, eval/SCHLEIFE.md)
python scripts/saat_konten.py         # add made-up accounts
```

The snapshot lives in `~/.cache/ratslotse` and is shared by all worktrees;
`setz` makes a separate copy per worktree (on APFS a copy-on-write clone that
only costs space once written to). `stand` says how old it is and warns after
two weeks — testing against old data feels like testing against real data.

**Because the cache is shared, your copy can fall behind.** When another
session fetches a new snapshot, you are missing its fresh tables without any
sign of it. `stand` therefore compares your copy with the snapshot and names
what you are missing. On 02.09.2026 `council_liquidity` had 0 rows locally
while the snapshot had 137 — the obvious conclusion ("the ingest failed")
would have been wrong.

**No cron jobs run on dev — the council data comes from prod every night**
(since 11/2026, `ops-dev-mirror.yml`, logic in `scripts/dev_mirror.py`).
Before that, dev drifted away from prod: on 23.11.2026 it was missing 18 % of
the speeches, every press release since 26.08. and two years of one
committee, and the gold run found 142 instead of 158 of 200 citations on dev —
every measurement on dev was skewed. The mirror empties the user-related
tables while still on prod and leaves the accounts database alone. **If you
enrich something on dev that prod does not have** (a backfill behind a flag),
add the table to `DEV_ONLY_TABLES`; otherwise it is gone the next morning. The
run's report names every table that dev had more rows in and that was lost.
Since then, decision ids are the same on dev and prod.
`ops-council-inventory.yml` puts the holdings of both servers side by side.

**Accounts are built, not fetched.** The real accounts database holds
addresses, tokens and saved conversations; it does not belong on any laptop.
For the same reason the snapshot also drops the user-related tables of the
council database (the same list that account deletion uses), plus embeddings
and full attachment texts — together a good 60 % of the file, and irrelevant
for UI work.

## Dev server config for coding agents

`.claude/launch.json` is **not** checked in — agent tools write their own
ports and backends into it; it is working state. In a new checkout, run
`cp .claude/launch.example.json .claude/launch.json` once; the template holds
the shared entries (`frontend`, `docs`). Until 08/2026 the file was tracked,
which is how session-specific configs sneaked into other people's PRs.

## Where "nwz" still comes from

The package was called `nwz/` until 08/2026 — a leftover from the time when a
newspaper scraper ran here. The content has nothing to do with it, so it is
now called `kern/`.

The database had the same name until 08/2026: `data/nwz.sqlite` with the
variable `NWZ_DB`. It is now **`data/ratslotse.sqlite`** (`RATSLOTSE_DB`; for
cost tracking `RATSLOTSE_SQLITE`). Before the switch, the warning here said a
mistake would mean "the app starts with an empty database" — so the file
**migrates itself** on startup (`kern/store.py::_umzug_von_nwz`): if the new
file is missing and the old one exists, the WAL is checkpointed and the file
renamed. The step is idempotent and may stay until every environment has
started once.

One place still carries the old name: **the systemd units** `nwz-web-api@…` /
`nwz-web-frontend@…` (one per colour since blue/green, `deploy/blaugruen/`) —
renaming them needs root on both VMs and a follow-up in the workflows. (The link to the NWZonline search on decision and agenda item
pages has been gone since 11/2026; it mostly led nowhere.)
