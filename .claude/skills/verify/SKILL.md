---
name: verify
description: Prove a change to Ratslotse by really running it (backend, page, script or parser) and show the output or a picture. Use after a change and before opening or merging a pull request.
---

# Verify a change by running it

In this repo a change is proven by running it, not by a new test (see
[`tests/AGENTS.md`](../../../tests/AGENTS.md)). `scripts/pruefe.py` and CI say
that nothing else broke; this skill is about showing that the change itself
does what it should. The report at the end carries real output or a picture,
never "should work".

## Set up the worktree

Every step below was run in a fresh worktree on 19.12.2026.

- **Use the venv's Python, not `python3`.** In a worktree the venv lives in
  the main checkout, and the system Python is too old for several scripts
  (`lokale_daten.py` fails on import). `scripts/dev.py` and `scripts/pruefe.py`
  find the venv themselves; for everything else:

  ```bash
  PY="$(cd "$(git rev-parse --git-common-dir)/.." && pwd)/.venv/bin/python"
  ```

- **Data and accounts first, then the server.** Started on an empty `data/`,
  the backend creates empty databases, and both commands then refuse with
  "gibt es schon" until you add `--ueberschreiben` and restart.

  ```bash
  $PY scripts/lokale_daten.py setz     # real council data from the shared snapshot (about a minute)
  $PY scripts/saat_konten.py           # chef@ / ratsfrau@ / nutzerin@example.org, password123
  $PY scripts/dev.py start             # free port; prints the address and the line for the frontend
  ```

  `lokale_daten.py stand` says how old the snapshot is; `hol` fetches a new
  one from dev and needs SSH access. Without it (a cloud session, a fresh
  clone) skip the snapshot, work on the empty council database with the
  made-up accounts, and say so in the report.

- **Stop only what you started:** `$PY scripts/dev.py stop`, and the frontend
  by its own PID. A server on another port belongs to another session.

## Run the part that changed

**Backend endpoint.** Call it on the address `dev.py start` printed, once the
way it should work and once the way it must not:

```bash
curl -s -c /tmp/k -H 'content-type: application/json' \
  -d '{"email":"chef@example.org","password":"password123"}' \
  http://127.0.0.1:<port>/api/auth/login
curl -s -b /tmp/k http://127.0.0.1:<port>/api/<your-endpoint>
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:<port>/api/<your-endpoint>   # without the account: 401
```

For a permission, also try the account that lacks it (`nutzerin@example.org`).
`python scripts/rauchprobe.py --basis http://127.0.0.1:<port>` holds the
public endpoints against the contract.

**Page or component.** Start the frontend on a free port and take the picture
Tim gets before the merge: a crop of the changed spot at 390 px, and dark if
colours changed.

```bash
cd web/frontend && npm ci             # once per worktree
BACKEND_URL=http://127.0.0.1:<port> NEXT_PUBLIC_API_BASE=http://127.0.0.1:<port> npx next dev -p 3417 &
npx playwright screenshot --viewport-size=390,844 --wait-for-timeout=3000 \
  http://127.0.0.1:3417/<path> ../../.screenshots/<name>-390.png
npx playwright screenshot --viewport-size=1280,800 --color-scheme=dark --wait-for-timeout=3000 \
  http://127.0.0.1:3417/<path> ../../.screenshots/<name>-dark.png
```

`.screenshots/` is ignored; the pictures go to the pull request. Look at the
picture yourself before you show it: an error page is a picture too. A page
behind a login or a state that needs clicks is taken with a short Playwright
script instead of the one-liner. If the change touches navigation, layout or
`globals.css`, also run `12-navigation` and `14-layout`
([`web/frontend/AGENTS.md`](../../../web/frontend/AGENTS.md)).

**Parser, scraper, analysis.** Run it against the snapshot, not against three
made-up rows, and show numbers before and after: how many rows it reads, how
many it changes, two or three real examples. For `council/cities/`, run
`$PY scripts/cities_backfill.py --pruefen` afterwards.

**Cron job or script.** Run it once by hand against the local databases and
show what it wrote (rows, the `job_runs` entry). A job that sends something
is run with sending off; say how you switched it off.

**Migration.** Run it on the snapshot copy, which is a grown database. A
fresh database only proves `SCHEMA`, not `_migrate()`.

## Try something that should fail

One attempt per change, chosen for what could look fine and still be wrong:
the call without the permission, the empty list, the very long title, the
rejected item, the city without minutes. Show what happened.

## Report

- what you ran, with the command;
- the output or the picture, cut down to the part that proves it;
- what you tried that should fail, and what happened;
- what you did not run, and why (no snapshot, no browser, needs prod).

Then `python scripts/pruefe.py --schnell` before the push, as always.
