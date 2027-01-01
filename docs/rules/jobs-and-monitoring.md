# Cron jobs and monitoring

> The short version is in the root [`AGENTS.md`](../../AGENTS.md). This file
> holds the details and the reasons — the "why" you need when a rule seems to
> be in the way.

## The cron jobs

On the server:

- `backup_db.py` — daily, with encrypted off-site backups via
  `BACKUP_RESTIC_REPO` (or optional legacy rsync mirror via `BACKUP_RSYNC_TARGET`).
- `check_committees.py`, `check_council.py`.
- `check_protocols.py` — protocols → decision classification. It also loads
  full template texts (facts and reasoning for decision pages, the AI question
  and FTS, `council/vorlagen.py`), creates "Lotti erklärt's einfach" summaries
  for new decisions (max. 60 per run) and rates conversation value and impact
  of new decisions (max. 200 each per run, newest first), followed by
  recomputing the "important" score — so fresh decisions carry their scores
  the same day, and the weekly tranches remain the backstop.
- `weekly_enrich.py` — weekly LLM and embedding backfills: entities,
  geocoding, embeddings, topics ↔ decisions, topic area reviews, the existing
  "Einfach erklärt" stock in tranches of 500 newest first, interest scores
  (`rate_interest.py`, tranches of 500), impact scores (`rate_impact.py`,
  tranches of 500 — mixed 50/50 into the "important" value; golden set check:
  `eval_impact.py`) and "Fundstück des Tages" cards
  (`generate_fundstuecke.py`, 21 days ahead).
- `check_vorlage_follows.py` — daily; fetches the consultation sequence of
  every template someone follows and reports new stations or results added
  later (table `vorlage_follows` in `ratslotse.sqlite`).
- `check_presse.py` — daily at 5:15; city sources: RSS sync of press releases
  for the "Aktuelles von der Stadt" block of the AI question including
  immediate embedding, plus running land-use planning consultations from
  oldenburg.planungsbeteiligung.de for deadline banners and AI context.
- `remind_setup.py` — daily; exactly one service mail to accounts that started
  the setup assistant and have not finished it for 48 h.
- `person_lock.py enforce` — daily at 4:50; holds all databases against the
  list of locked people (`docs/rules/objections.md`) and repairs what a new
  import brought back. Nothing to do without `RATSLOTSE_PERSON_LOCKS`.
- `check_wahltermine.py` — daily at 6:15; compares the Votemanager's calendar
  with `kommunalwahl/wahlen/` — reports an election we do not know and an
  election id that has finally appeared or is still missing shortly before
  election day. It creates **nothing**: an election is manual work with a look
  at the official announcement.

All of them run inside `run_guarded` (`kern/alerts.py`): a crash is logged
**and** mailed to `ALERT_EMAIL`/`WEB_ADMIN_EMAIL`. `run_guarded` also records
every run in `job_runs` (duration, status, metrics from the dict returned by
`main()`); the admin panel shows it under *Statistik → Cron-Jobs*. The
expected interval per job lives in **`kern/jobs.py`** — whoever changes the
crontab updates it there, otherwise the overdue light fires wrongly.

## A cron may be paused — with a reason

An entry in `kern/jobs.py` can carry `pausiert: "<why, and how to tell it can
run again>"`. Its silence is then the intended state: no overdue light in the
panel, no mail from `check_herzschlag.py`. Without this field, "cron off"
would mean either "a mail every day" or "delete the entry" — and when it is
switched back on, nobody would notice it is missing. The first use was
`check_cities` (paused 20.09. until 10/2026, about 70 % of the model costs
for a feature that had not shipped yet). **Since 3.0.0 it runs again —
slimmed down:** on weekdays at 10:15 only Oldenburg (without network or
model; this produces "Anderswo" below new decisions), on Sundays at 5 the
whole thing, judgements only on new items, ONE cost limit for the whole run
(`CITIES_MAX_USD`, default $2). The two crontab lines are at the top of
`scripts/check_cities.py`.

## Long cron runs step aside for a deploy

`kern/stopp.py`. The deploy writes `data/.deploy-wartet` before touching
anything; the batch loops look for it at their next boundary, keep what they
have written and stop. Reason: `check_cities.py` ran for fourteen hours on
20.09.2026 and made six deploys in a row fail. Whoever builds a new long loop
passes `stopp` through — and writes **in batches**, not at the end: only then
is stepping aside free. Since 10/2026 `stopp` also carries the **cost
limit**: every stage that calls a model reports its costs via
`stopp.ausgeben(…)`, otherwise the limit does not cap it
(`tests/test_cities_cron_schlank.py` holds the list).

## Web errors collect themselves

Since 09/2026. A cron crash always reported itself by mail and was recorded
in `job_runs`; a 500 in a request went to `journalctl` and nowhere else. Now
[`kern/fehler.py`](../../kern/fehler.py) records every unhandled exception —
**grouped** by exception type, last line in our own code and route, with a
counter instead of a thousand lines. The **first** occurrence is mailed to
`ALERT_EMAIL`, further ones are only counted (otherwise an outage floods the
inbox). Visible in the admin panel under *Fehler*, with a 30-day history;
ticking one off means "handled", and a reappearance reopens it by itself.

The same list takes reports from the **browser**
([`web/frontend/lib/fehler-melden.ts`](../../web/frontend/lib/fehler-melden.ts)
→ open endpoint `POST /api/client-errors`, always answers 200, throttled).
They answer the same question — "what is broken?" — and need the same
treatment.

**What is NOT stored**, and that is the more important part: no request
bodies, no headers, no cookies, no raw path (`/api/council/decision/8525`
becomes `…/{n}`), no variable values from the traceback, and from the browser
additionally no query string, no account and no user agent. Addresses, tokens
and long identifiers in the error text are masked. Whoever adds a field
answers first whether it can carry anything personal —
`tests/test_fehlersammler.py` and `web/frontend/lib/fehler-melden.test.ts`
hold the list.

## The heartbeat: a job that never starts does not crash either

`run_guarded` reports crashes; a job that stays silent was, until 09/2026,
only visible as a light in the admin panel — and whoever does not look will
not notice for months that the protocols are no longer fetched.
`scripts/check_herzschlag.py` checks all jobs once a day against their
interval from [`kern/jobs.py`](../../kern/jobs.py) and reports what is
missing. The light in the panel uses the same rule (`jobs.zustand`) — two
versions would inevitably drift apart.

The same run looks at **free disk space**. When the disk fills up, SQLite
writes fail with "attempt to write a readonly database" — that looks like an
application bug, and you search at the wrong end.

**What it does NOT catch:** if the cron daemon dies as a WHOLE, the heartbeat
dies with it. It notices that ONE job is silent, not that all are. That would
need a check from outside the machine; it does not belong in the repo but on
a second machine.

## Does a feature work? Every feature gets a measurement

Built fast, checked rarely: the question about e-mail notifications in the
setup assistant ran for three months before a hand analysis showed that 19 of
31 new accounts said no or clicked past it. Tim's rule since 07.12.2026: **every
feature we build gets a measurement of whether it makes sense.**

- **The registry** is [`kern/wirkung.py`](../../kern/wirkung.py). An entry
  names the question the feature should answer ("do accounts with topics get
  notifications?", not "is it used?"), a target with a threshold, a review
  date, and the numbers: funnels of events from `Store.EREIGNISSE` (counted
  per account, internal accounts excluded) and, where the effect is not in a
  funnel, a result query in `Store.WIRKUNG_ERGEBNISSE`. A feature that is a
  page names it in `seiten` (views with and without an account from
  `page_views`); one that machines read names its page kind in
  `crawler_seiten` (fetches and days with a fetch from `bot_hits` — feed
  readers count there as the group `feed` since 12/2026).
- **Where you see it:** Admin → Nutzung → **Wirkung**
  (`GET /api/admin/stats/wirkung`). Every share stands next to its base and
  the same span before; no base is "–", never 0 %.
- **Who looks:** the heartbeat mails the numbers on the review date and
  weekly afterwards until the entry is decided. Decided means: it works
  (entry out), it needs a change (new review date, the decision in
  `geprueft`), or it does not work (feature out, entry out).
- **A number that only exists today** (a state, not an event) gets its
  history from the heartbeat: it returns the value, and `job_runs` keeps it
  day by day (`stumme_konten` is the first one).
- **Enforced at the changelog:** every fragment of `hinzugefuegt` or
  `geaendert` names `wirkung: <key>` or `wirkung: keine — <reason>`.
  `changelog_schnitt.py --pruefen` (pruefe.py, pre-push) rejects one without;
  fragments older than the rule are listed in `changelog.d/_ohne_wirkung.txt`,
  which the release cut shortens by itself.

The recipe is in [`RECIPES.md`](../../RECIPES.md) under "Measuring whether a
feature works".

