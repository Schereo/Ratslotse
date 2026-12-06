# Rules for `scripts/`

Cron jobs and ops tools. See also [`README.md`](README.md) and
[`../AGENTS.md`](../AGENTS.md).

## A new job is only done once it is registered

1. Entry point via `run_guarded("<key>", main)` from `kern/alerts.py`. Without
   it the job runs unobserved: no alarm to `ALERT_EMAIL`, no entry in
   `job_runs`, no traceback.
2. An entry in `kern/jobs.py::JOBS` with the same key, plus `label`,
   `description`, `schedule`, `max_age_h`. A job without a registry entry (and
   vice versa) turns `tests/test_jobs.py` red.
3. The schedule itself lives in the crontab on the server, not in the repo —
   `schedule` in `jobs.py` is the copy the overdue light calculates against.
   Letting the two drift apart is the most common mistake.

`main()` returns a `dict` with metrics. Pick numbers that stand out when the
job still runs but no longer finds anything.

## Runs must be repeatable

When in doubt, an ops script gets started twice. Writing runs belong in a
transaction and must be idempotent; a second run may not create duplicates or
undo a correction.

**That applies to notifications too.** Whoever enqueues remembers per
recipient and reason that it happened — a marker with a key that makes the
reason unique (N3: `council_results_sent` per session; N5/N6:
`evening_notices_sent` per session or calendar week; N1/N2: the agenda hash).
Until 10/2026 N5 and N6 had none: a second run on the same evening enqueued
everything again, and the queue delivered it twice. The marker is only set
once `notify.einreihen` returns an id — a reason that is switched off leaves
none.

Whoever writes in bulk builds the dry run first. The ops default in this repo
is report, not execute — whoever flips that says so in the name of the
switch.

## Do not reach into `data/` without asking the store

Direct `sqlite3.connect` calls exist only in a few justified places. New ones
are not among them: going through the store brings schema, migration and
transaction behaviour along.

## What is different on the server

The databases are named differently there than you would think, and `data/`
is **not** overwritten on deploy. A script that opens the wrong file silently
creates it anew and then reports zero hits instead of an error. So take paths
from the configuration; never hard-code them.
