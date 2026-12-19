# Rules for `tests/`

In this repo the suite is not only regression protection but also the tool
that enforces conventions. General rules: [`../AGENTS.md`](../AGENTS.md).

## Tests are the exception

Since 12/2026, following Orca's example (that team ships every day): **a
change is proven by running it, not by a new test.** The suite stays small and
holds what can break silently and become expensive; everything else is shown
by the running service (Tim's decision, 03.12.2026; by then the suite had
grown to 515 Python files with more than 10,000 cases).

**How to prove a change without a test:**

- Backend: `python scripts/dev.py start`, then call the endpoint — against
  real data from `scripts/lokale_daten.py`, not against three made-up rows.
- UI: a picture of the changed spot (Playwright against the local dev server);
  it goes to Tim anyway.
- Scripts and crons: run them once against the local snapshot, with a small
  limit, and read the output.

What you checked this way goes into the PR — one sentence per check, with its
result.

**Commit a test only where a silent regression is expensive:**

- Parsers and formats: council info pages, protocols, PDF text, LLM JSON, the
  event stream, anything that reads or writes files.
- Data: schema **and** migration, anything that deletes, moves or overwrites
  rows.
- Security and privacy: permissions, sign-in, tokens, escaping, what the error
  collector stores.
- Numbers people rely on: budget, percentages, votes, deadlines and time
  windows.
- Gates in front of users and costs: `notify.einreihen` with quiet hours and
  the daily limit, cost limits of model calls.
- Contracts between the parts: API responses, iOS models.
- **Guards** for project rules (next section) — they are how this repo
  enforces its rules, and they remain explicitly welcome.

Such a test calls the real code with as few mocks as possible, writes its
expectation down as a value (not computed by production code), turns **red
when the fix is reverted**, and is as big as the change: a one-line fix gets
about one case. Prefer one invariant over ten examples. Important paths
through the UI belong in the browser tests
([`../web/frontend/AGENTS.md`](../web/frontend/AGENTS.md)), not in unit tests.

**No tests that …**

- check UI behaviour ("button does X"), copy, translations, CSS classes or
  layout from rendered markup;
- copy constants, defaults, versions, lists or counts
  (`len(REGISTRY) == 50`) — except guards that hold a list against reality;
- only check mock calls, values supplied by the mock, or their own fixture;
- re-implement production logic or use it as the oracle
  (`assert out == build_x(inp)`);
- assert nothing specific (`is not None`, `!= ""`, a bare
  `pytest.raises(Exception)`);
- test the behaviour of third-party libraries (FastAPI, SQLite, React, zod);
- wait on real time or a real network, or measure durations;
- reach into private state — and no production code that exists only for
  tests (exports, switches, back doors).

**Whoever touches a weak test deletes it** instead of updating it. Such a test
usually turns red exactly when it copied some copy or a constant — then
deleting it is the fix.

## Guards instead of pleas in review

If a rule matters enough that breaking it breaks something, it belongs here as
a test and not in a line of prose nobody reads. The pattern is in
`test_api_vertrag.py`: an explicit exception list, one test that holds the
list against reality, and a second one that reports when an entry is no longer
needed.

**An exception list that only grows is broken.** That is why every guard
checks both directions: is something missing, and is something listed that
is no longer needed?

The error message names the command that fixes the problem. A guard that only
says "assert False" costs the next person half an hour.

## The suite touches nothing real

`conftest.py` forces empty keys for mail and LLM and switches off reading
`.env` globally. The reason was measured: a test that removed a key via
`monkeypatch` made room, and the next module import filled it from the
developer's `.env` with a real value — the suite sent real mail locally.

Whoever writes a test that needs a model answer mocks it. A test that is only
green with a network is not a test.

## Database tests run against a fresh database — that is the gap

Locally and in CI every database is created from the schema. On dev and prod
it is created by migration. **A test that only touches the fresh database
never sees migration errors.** Most of the fixes in summer 2026 came down to
exactly that.

Whoever writes a migration therefore checks it against a **grown** state:
create a database in the old schema, migrate, and compare it column by column
with a freshly created one. And migrate twice — a migration that stumbles on
the second run breaks the next deploy.

`test_migration_bestand.py` does this automatically, against the checked-in
schema extracts of dev **and** prod — and since 09/2026 also with **two rows
per table**. The difference was measured: on the empty extract not a single
migration step touches a row; with content, three do. Everything
content-dependent — a value migration onto a target value already taken, a
`NOT NULL` without a default, a move that meets two filled tables — was
unreachable before. Two rows rather than one, because otherwise a duplicate
target value cannot even arise.

## Real data where it is missing

The suite deliberately runs against empty databases — that keeps it fast and
independent. For everything that only shows up with volume (pagination, long
titles, special cases in the holdings) there is the snapshot:
`python scripts/lokale_daten.py hol && python scripts/lokale_daten.py setz`
fetches the council data from dev,
`python scripts/saat_konten.py` adds made-up accounts. Both are described in
[`docs/rules/local-development.md`](../docs/rules/local-development.md).

A test that needs a real database depends on a variable of its **own**
(`RATSLOTSE_MESS_DB`), not on `COUNCIL_DB` — in a test run that always points
at an empty throwaway file, so a condition on it never skipped and broke the
run. `test_testpfade.py` holds that.

## The suite runs in parallel — no module talks across the process

The run uses `pytest -n auto` (in CI and in `scripts/pruefe.py`); every xdist
worker is a separate process and imports a **different** subset of the modules
in a different order. Anything two test modules agree on via a process
variable thus becomes chance.

Until 09/2026 they did exactly that: every backend test module set
`os.environ.setdefault("COUNCIL_DB", …)` to its own tempfile directory on
import. `setdefault` means "take what is already there" — run serially, the
fixed import order decided; run in parallel, chance decided, and a module
wrote its rows into a different file than the one the app read.

That is why **`conftest.py`** sets these values, once per process:
`RATSLOTSE_DB`, `COUNCIL_DB`, `RATSLOTSE_SQLITE` (LLM costs), `CITIES_DB` with
its storage, `WAHLABEND_HISTORY_FILE`, `WEB_JWT_SECRET`, `WEB_ADMIN_EMAIL`,
`COOKIE_SECURE`, `DISABLE_RATE_LIMIT`. A test module no longer sets them —
`test_testpfade.py` reports every new assignment.

**No test opens a database under `data/`.** `conftest.py` replaces
`sqlite3.connect` with a guard that rejects every access to the checkout's
`data/` folder with a `RuntimeError` — except pure reading
(`file:…?mode=ro`) for the measurement tests on the real holdings. Reason
(23.09.2026): without `RATSLOTSE_SQLITE`, `kern/usage.py` falls back to
`data/ratslotse.sqlite`, and every run left eight made-up cost rows there that
showed up in the admin panel under *LLM-Kosten*. When switched on, the guard
immediately found the second case: the AI question opened
`data/cities.sqlite` writable. Because `usage.record` deliberately swallows
errors, `test_keine_echte_db.py` additionally checks the cost path directly.

If a test needs a different value, it uses `monkeypatch.setenv` (reverted
after the test). If it needs its own database, it creates it under `tmp_path`
and plugs it in via `app.dependency_overrides` — not via the environment:
`web/backend/app/main.py` calls `get_settings()` already on import, and
`get_settings` is `lru_cache`d. Changing the variable afterwards only changes
your own view, not the app's.

## No test against its own fixture

When both sides of an interface write their test data themselves, they only
check that they understand themselves. A forgotten field made both frontends
show "0 agenda items" that way, with a green suite on both sides. So check
response shapes against the contract, not against a copy.
