# Rules for `council/`

Scraper, parsers and the big council store. Only the rules whose violation has
already hidden data or broken a cron once are written here. Everything else:
[`../AGENTS.md`](../AGENTS.md).

## First: fetch real data

Checking parsers and analyses against three made-up rows says nothing about the
real holdings. A snapshot of the council data is one command away:

```bash
python scripts/lokale_daten.py hol && python scripts/lokale_daten.py setz
```

Without accounts, personal data, embeddings or raw attachment texts — but with
everything the analyses read. More in
[`docs/rules/local-development.md`](../docs/rules/local-development.md).

## The council info system: one address, checked fetches

Host, path and page extension live in [`ris.py`](ris.py) and nowhere else.
Addresses are built by `ris.page_url` / `session_url` / `template_url` /
`file_url`; fetching goes through `ris.get(session, "si0057", __ksinr=…)` or
`ris.fetch(session, url)` for stored addresses. Both check the response
(`ris.check`): a 301/308, a foreign host or a page without the SessionNet
marker is a `RisError`, not an empty result. A bare `requests.get` against the
council info system bypasses exactly this check — that is why the move in
11/2026 went unnoticed for days.

`RisError` is deliberately **not** a `requests.RequestException`: that one is
swallowed in several places as "currently unreachable". Whoever builds a new
loop does not catch it along with it.

The document number from `ris.GETFILE_ID` is the identity of an attachment
(agenda hash, attachment diff). The pattern matches old and new file
addresses alike; narrowing it triggers a change notification for every
subscription.

## Schema and migration are TWO places

A fresh database is created from the `SCHEMA` literal, a grown one (dev, prod)
exclusively from `_migrate()`. **Touching only one of the two builds a bug no
test sees** — locally and in CI the database is always fresh.

- **New column:** into `SCHEMA` *and* as `ALTER TABLE … ADD COLUMN` into
  `_migrate()`. The guard must name **the column itself**
  (`if "impact" not in cols:`), not a neighbouring column — otherwise it never
  appears on grown databases.
- **An index on a column added by migration** belongs in `_migrate()`, never
  in `SCHEMA`: the whole schema runs via `executescript` **before** the
  migration, so the index would not find its column yet.
- **Rename:** add the pair to the matching list (`_GELD_SPALTEN`,
  `_STRUKTUR_SPALTEN`, `_REST_SPALTEN`, `_FACH_SPALTEN`). **The OLD name is on
  the left.** If it gets carried along by a search-and-replace, the pair
  becomes `("x", "x")` — silently without effect. A guard stands against
  this; do not rely on it catching every form.
- **Rewriting values** (data, not column names) runs **after** the column
  rename: `_werte_umschreiben` checks for the column and silently returns if
  it still has a different name.
- **Moving a table** (`_tabellen_umbenennen`) is the only migration that runs
  **before** the schema. Otherwise `CREATE TABLE IF NOT EXISTS` creates the
  new table empty, the target name is taken, and the data stays under the old
  name forever.

## Registers you have to keep up to date

| List | When you … | otherwise |
|---|---|---|
| `COUNCIL_USER_OWNED_TABLES` | create an account-bound table | GDPR deletion gap, red test |
| `HERKUNFT_TABELLEN` (`herkunft.py`) | create a table with `herkunft_id` | its sources count as orphaned and are cleaned up |
| `_DOKUMENT_QUELLEN` | ingest a new document source | the source chip falls back to the start page |
| `QUELLEN` / `REIHENFOLGE` / `STELLEN` (`finanzquellen.py`) | add a kind of financial data | detection and display do not know it |
| `QUERY_TYPES`, `RESEARCH_CHANNELS`, `EXTRA_REGELN` (`qa.py`) | add a question type or channel | the model may not choose it |
| `POLICY_FIELDS` (`topics.py`) | add a policy field | the classification does not know it |
| `COMPOSITION` (`committee_rules.py`) | the council changes the size or composition of a committee | the majority calculator uses a wrong threshold — the council info system does not list all voting members |

## Sources: no number without provenance

Every financial parser builds a `Herkunft(art=…, probe=…, label=…, url=…)`.
Without a sample it cannot even be built. The key of a provenance record
deliberately contains **no** `fetched_at` — otherwise every run would create a
new record and the table would grow with the number of runs.

Multi-step ingests run inside `transaktion(...)`. If a cron aborts halfway, no
half year of data may be left behind.

**In the prompt block every number sits under its own year.** The model reads
an indented line as a breakdown of the line above — on 23.09.2026 the 2025
debt types ended up under "one year before (2024)" and the 2025 investment
types under "highest value: 2020", and both models reported them for the
wrong year. Therefore: "davon" (of which) only directly under its total, with
the same year, adding up to the total; every indented line with an amount
names its own year. `tests/test_geld_gliederung.py` checks this for every
facet against real numbers; a new facet needs a question in the snapshot there
(the error message names the command).

## A text about a decision knows its outcome

For a **rejected** or postponed item, `official_text` is the proposal, not
what applies. A prompt without `outcome` turns it into a decision ("Property
tax B rises to 490 percent", rejected unanimously). Whoever generates a new
text about decisions passes the outcome along (`outcome_note.note` or
`outcome_note.LABEL`) and adds the text kind to
`tests/test_texte_kennen_ergebnis.py`; `eval/run_ergebnis_texte.py` measures
it against the real model, `scripts/fix_outcome_summaries.py` fixes the
existing stock.

## Two namespaces, the same words

`qa_antwort`, `deep_bericht` and their siblings are **at the same time**
prompt keys in `kern/prompts.py`. A search-and-replace over the bare string
makes `prompts.get(…)` miss, without any test turning red.

The same holds across the language boundary: `qa.py` and
`web/frontend/components/council-qa.tsx` apply **the same** rule to citation
numbers. If you change it here, change it there too — otherwise numbering and
`cited` drift apart.

## Locked people

Every text read from the council and city database comes without the names of
locked people (`kern/person_lock.py`, procedure in
[`../docs/rules/objections.md`](../docs/rules/objections.md)). Two things stay
your job:

- **Writing a stored text back** or comparing it with the document: read it
  inside `store.original_texts()`, otherwise the placeholder replaces the
  name in the city's own text, for good.
- **A new column or table with names or free text:** nothing to do if it is our
  own row. A copy of a city document goes into `ORIGINALS`, pieces and vectors
  of one into `_PIECES` / `_VECTORS_OF` (`person_lock_apply.py`).

## German words in regexes

`\bwort\b` matches almost nothing in German, because compounds shift the
trailing word boundary. Only set the boundary at the end, and never open up
`\w*plan\b` — that matches everything from Bebauungsplan to Stellenplan.

## Where a new query belongs

`CouncilStore` is split into corners, one mixin module each. A new query goes
into the corner whose data it reads:

| File | Contents |
|---|---|
| `council/store.py` | **Core**: decisions, templates, attachments, provenance, search, embeddings |
| `council/store_schema.py` | `SCHEMA`, migration and their vocabularies |
| `council/store_sitzungen.py` | Dates, agendas, committees, weekly preview |
| `council/store_haushalt.py` | Budget pages, read AND write side |
| `council/store_personen.py` | Council members, administration, name forms, attendance |
| `council/store_themen.py` | Entities, aliases, profiles, relations |
| `council/store_orte.py` | Catalogue, geocoding, districts, map points |
| `council/store_wortbeitraege.py` | Speeches and videos |
| `council/store_trends.py` | Raw rows for the page "Trends" (rules in `council/trends.py`, shapes in `web/backend/app/trends_page.py`) |
| `council/store_akten.py` | Base files and files (phase 1+2): raw data for assembly (`council/matters.py`), entities and mentions, queries |
| `council/store_pruefung.py` | The standing data checks (rules in `council/datenpruefung.py`, called by the heartbeat) |
| `council/store_simple_summary.py` | The short versions: what they are written from, which are missing (written in `council/simple_summary.py`) |
| `council/store_quiz.py` | The quiz queries |
| `council/store_rueckmeldungen.py` | Thumbs and reasons for the AI question, released answers for the admin panel |
| `council/store_presse.py` | Press releases and consultations |
| `council/store_fundstuecke.py` | Finds, reviews, social text |
| `council/store_unterlagen.py` | Document profiles and the documents of an item across all stations |
| `council/store_viertel.py` | "Mein Viertel": projects per district, read AND write side |
| `council/store_plaene.py` | The city's plans: raw data for the assignment and the page queries (register in `council/plans.py`) |
| `council/store_bplan.py` | Outlines of development plans (`council_bplan_outlines`), read AND write side |
| `council/store_schulen.py` | School statistics: write side (read in `council/geld/schools.py`) |
| `council/store_search.py` | The filter behind the decision search: list, count and groups by matter |
| `council/store_sitemap.py` | Which public council pages exist per year, and when they changed |
| `council/geld/*.py` | One facet of the AI question each |
| `council/store_helfer.py` | The few functions several corners need |
| `council/store_basis.py` | What every mixin of `CouncilStore` expects |

All of them end up in the same `CouncilStore` via mixins; nothing changes at
the call sites: `store.get_haushalt(...)` keeps its name everywhere.

`store_helfer.py` exists because a mixin in its own file cannot import
anything from `store.py` — that would be a cycle. Whatever several corners
need and none owns moves there.

**`store_basis.py`: every mixin inherits `StoreBasis`.** A mixin uses
`self._conn` without ever creating the connection — it is created in
`CouncilStore.__init__`. Obvious to a human, an access into thin air for a
tool: **1,007 of 1,309** type check findings came from this one cause, which
is why `council/` was outside the check. `StoreBasis` writes down the common
denominator and is **empty at runtime** — its whole body sits under
`TYPE_CHECKING`, no attribute and no method is created. Whoever builds a new
mixin writes `class XMixin(StoreBasis):`; `tests/test_store_basis.py` holds
both.

**A constant belongs to its user, not in `store.py`.** 44 class attributes
sat on `CouncilStore` that exactly one mixin each read — 443 lines nobody
looked for there. They now live in their mixin (they stay reachable through
inheritance; nothing changes at the call sites). The same test reports when
one lands there again.

**The roots must hit BOTH sides.** The first budget cut started only from the
endpoints — 55 `save_*` methods therefore stayed behind in the core although
they are needed nowhere else. So the roots include the endpoints **and** the
corner's ingest modules and scripts.

Each corner is cut along its **call cone**, not by a name pattern: what the
corner's endpoints call on `store`, plus what those methods in turn call on
`self` — minus the general helpers that the corner uses but does not own. For
the places these were six decision helpers (`_decision_where`,
`search_decisions`, …); measured, none of the moved methods calls them, so
the boundary really runs in between.

**A new query of a domain corner belongs in that corner's module**, not in
the middle. `tests/test_store_groesse.py` holds the number of methods in
`CouncilStore`; it may shrink, not grow. If a query really belongs in the
middle, the number is raised there — with one sentence why.

**Schema and migrations belong to the database as a whole**, not to a domain
corner. Since 09/2026 they still live in a file of their own
(`store_schema.py`) — `_migrate` alone was 2,458 lines, a quarter of the store
in one method. That is not a corner but the same thing in its own file; the
order of the steps is unchanged.

**Guards that read source code read `council/store*.py` — all of them.** Four
tests searched the fixed file `store.py`; after the move they found 39
instead of 84 migration pairs and were still green until the count test
fired.
