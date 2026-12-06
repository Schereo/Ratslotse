# Rules for `kern/`

Shared infrastructure: accounts store, notifications, LLM client, prompts, cron
frame. What breaks here breaks everywhere. General rules:
[`../AGENTS.md`](../AGENTS.md).

## Notifications go ONLY through `notify.einreihen`

Calling `store.enqueue_notification` directly bypasses the account's off
switch, quiet hours and the daily limit in one go. A new reason to notify
needs four things together:

1. A constant `N…` **and** an entry in `NOTIFY_DEFAULTS` — if it is missing,
   the reason counts as wanted and goes out unasked.
2. An entry in `NOTIFY_LABELS`, otherwise the switch is missing in the
   settings.
3. `url` is required and must be an **app path** (`/…`). An external council
   info address makes the tap silently do nothing.
4. Optionally `NOTIFY_PARENT` (sub-option) and `TERMINGEBUNDEN` (its own
   daily pot).

An empty recipient list means **nothing** went out. `sent_at` must not be set
then, otherwise a notification silently disappears for good during a
delivery outage.

## LLM calls

- Always via `llm.chat_complete` / `chat_stream`, never a client of your own.
  Auth, retry, the GDPR provider routing and cost tracking hang off them.
- Pass `_feature="…"`. Without it there is no cost tracking, and a name
  without a counterpart in the admin frontend turns a test red. A **new**
  name also belongs as a stage in a pipeline in `benchmarks.py` — otherwise
  it is missing from the benchmark section of the admin panel
  (`tests/test_benchmarks.py`).
- **A new model means an entry in `MODEL_PARAMS`.** Reasoning models without
  a token floor sporadically return an empty answer
  (`finish_reason='length'`), and without an error.
- A content filter hit skips **one record**, not the run.
- **Batch jobs call with `_geduld=True, _ersatz=llm.ersatz_fuer(MODEL)`.** The
  client's four quick attempts (2–8 s) do not survive a rate-limit wave lasting
  minutes — OpenRouter's shared OpenAI access reports Luna that way, as a 200
  without `choices`. With patience, the call waits 30/90/180 s, then the
  measured fallback model takes over (`ERSATZ` in `llm.py`, golden set
  measurement in the comment). **Never inside a web request** — that must not
  hang for minutes.
- **Long extractions use `llm.ersatz_fuer(MODEL, lange_ausgabe=True)`.** That
  leaves out fallback models with a high token floor (DeepSeek, 24k): with
  long outputs the floor pays for the thinking in full; a fallback run on
  09.11.2026 cost $0.78 without a result. Documented exception for the motion
  excerpts (`docs/plan-vorlagen-aufbereiten.md`, question 10). **The dossier
  runs without any fallback:** the fallback model missed the quality gate there
  (83 % against 85 % required facts), so it waits for the next run. A fallback
  that does not hold the gate is worse than none.
- **`_tarif="flex"` halves the price at the same quality**, measured on the
  impact golden set in `docs/modell-batch-flex.md`. The tier only applies to
  features without `zdr_pflicht`, because flex endpoints have no ZDR.
  Otherwise `FlexNichtErlaubt` is raised, and the call does **not** silently
  fall back to the normal tier. If the provider refuses, the call continues on
  the normal tier. OpenRouter's batch interface is deliberately not wired up:
  it costs the same as flex, takes minutes to hours, cannot be cancelled and
  does not accept `ignore` in the routing.
- **`RATSLOTSE_LLM_TARIF` is a measurement switch, not a setting.** The model
  test bench (`eval/pruefstand.py --tarif flex`) sets it in the subprocess of
  a measurement run; `chat_complete` takes it as the default for `_tarif`. An
  explicit `_tarif` wins, and for ZDR features it raises `FlexNichtErlaubt`
  just like the parameter. It never belongs in a `.env` — there it would
  switch every feature at once.
- **New model? Test bench first:** `python eval/pruefstand.py --modell <id>
  --laeufe 2`, then `bericht` (`docs/modell-pruefstand.md`).

## Prompts are code

They live in `prompts.py::DEFAULTS` and are fetched via `prompts.get(key)` or
`prompts.render(key, **kwargs)`. Curly braces meant literally (JSON examples)
are doubled as `{{` and `}}`.

A database override silently kills every rename: the model keeps returning
the old name, the extraction stays empty, and there is no error. So before a
restructuring, check whether overrides exist.

## Cron jobs

Every script runs via `alerts.run_guarded("<key>", main)`. Without that frame
there is no alarm, no traceback and no `job_runs` entry — the job can be
silently dead for months. The key must match the entry in `jobs.py::JOBS`
**exactly**; `schedule` and `max_age_h` live there too. Whoever changes the
crontab on the server updates it here, otherwise the overdue light fires
wrongly.

`main()` returns a `dict` — it ends up as metrics in `job_runs` and in the
admin panel. A metric that is permanently 0 is an outage, not a state.

## Schema and migration

The same rule as in [`../council/AGENTS.md`](../council/AGENTS.md): column
into `SCHEMA` **and** into `_migrate()`, the guard names the column itself (an
AST guard enforces that here), rename first, values afterwards. A new
account-bound table belongs in `USER_OWNED_TABLES`.
