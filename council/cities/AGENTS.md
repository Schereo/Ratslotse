# Rules for `council/cities/`

The city store: council documents of other municipalities, held against
Oldenburg. Everything else: [`../AGENTS.md`](../AGENTS.md) and
[`../../AGENTS.md`](../../AGENTS.md).

## One adapter per council information system, not per city

Four vendors serve most German municipalities; cities with the same vendor
answer in the same language, with the same quirks. That is why there is **one
adapter per system**, and every repair benefits all cities on that system —
including those nobody has connected yet. A city may also run a home-grown
system without any vendor — then it still gets only ONE adapter, no special
treatment in the middle.

| File | Lines | Connected | Waiting in the registry |
|---|---:|---|---|
| `adapters/_common.py` | 435 | all | all |
| `adapters/allris4.py` | 226 | Osnabrück, Braunschweig, Potsdam | Leipzig, Bonn, Langenhagen, Peine |
| `adapters/allris4_html.py` | 615 | Wolfsburg | Laatzen, Lüneburg |
| `adapters/allris_classic.py` | 672 | — | Hildesheim |
| `adapters/hannover_sim.py` | 454 | — | Hannover |
| `adapters/session.py` | 164 | Münster, Magdeburg | Köln, Dresden, Wuppertal, Düsseldorf |
| `adapters/rubin.py` | 87 | — | Freiburg, Darmstadt |
| `adapters/oldenburg.py` | 310 | Oldenburg (reads `council.sqlite`) | — |

**An HTML type attribute is the same problem project-wide.** For multi-valued
attributes (`class`) BeautifulSoup returns a list instead of a string; three
HTML-reading dialects each built their own `_attr()`, until Hannover as the
third copy tipped the balance. `attr()` in `_common.py` is the one place for
it — no dialect gets its own any more.

**The same vendor can need THREE adapters.** Besides ALLRIS 4 (with and
without an API) there is the older generation **ALLRIS classic**: static
`.asp` pages, ISO-8859-1, no page state, no OParl. It is the simpler world —
the index is a plain GET (`si010_e.asp?YY=2026&MM=09`, 10 to 18 sessions per
month, history from about 2007), there are no Wicket self-calls and no CDATA.
Measured on Hildesheim (11.09.2026).

Two quirks that exist nowhere else:

- **The template text is IN the page.** Not a single file link hangs off
  Hildesheim's templates; the facts are the page content. Hence
  `fetch_files=False` and the text via `inline_texts` — the same route that
  Oldenburg and more! rubin already use.
- **Every item that was deliberated has an "Auszug"** (`to020.asp?TOLFDNR=…`)
  with verbatim minutes, decision and voting result, already separated per
  item. Measured: **2,075 of 3,728** items have one. That is the "why"
  without cutting up minutes — and at the same time the item's real
  identifier, because the agenda itself assigns none (its `TOLFDNR` is the
  same number on every line).

  Three things about it are not obvious:

  - **The three sections are embedded documents.** ALLRIS inserts them as
    separate `<html>` trees converted from RTF, behind anchors
    (`<a name="allrisWP">`), in the middle of the page. So the raw text is
    cut first and each piece parsed on its own; one parser run over the
    whole loses the boundaries between them.
  - **A section is all three together.** Deliberation, decision and vote —
    that is also what cutting the minutes yields for the other cities. Stored
    separately, the model would read half the story for the "why".
  - **"(offen)" is not a result.** It is ALLRIS's word for "nothing decided
    yet"; recorded as `result_raw` it would claim there was one.

  They are written via `pipeline.inline_sections` — the same
  `protocol_sections` table the cutting fills, just without cutting.
  `split_protocols` would find nothing here: it looks for files with the role
  `protocol`, and Hildesheim has none. They are only fetched within a window
  of **24 months** (`AUSZUG_MONATE`, like `PROTOCOL_MONTHS`) — one excerpt per
  deliberated item since 2007 would be more than 10,000 requests.

**And two traps that only exist here:**

- **The city website is built around ALLRIS.** 105 of the 280 kB of every
  page are navigation, and it links the same `au020.asp` addresses under
  **generic** names: "Der Ortsrat" under the menu item "Achtum / Uppen".
  Unfiltered, these win over the real ones — and 42 of 198 sessions no longer
  find their committee. `_inhalt()` cuts the frame away before anything is
  read; afterwards 175 of 198.
- **An omitted field does not disappear, it wanders into the neighbouring
  field.** `Verfasser:` and `Bearbeiter/-in:` name administrative staff and
  are deliberately not stored. So in the first draft they were not in the
  field list at all — and the value of the field BEFORE them therefore ran on
  until the next known word: every template got "Mitteilungsvorlage
  Verfasser: …" plus names as its kind. A field you do not want still has to
  be in the rule as a **boundary** (`_GRENZEN`).

**What Hildesheim does not have:** the council in its committee list.
`au010.asp` lists committees, advisory boards and supervisory boards, but not
the council itself — its sessions stay without a committee, and that is
right. Inventing a committee to make a number look nicer would be the same
mistake as the invented item identifiers from phase0.

**The same vendor can need two adapters.** ALLRIS 4 has an OParl module;
where it answers, `allris4.py` reads the API. Where it is installed and
answers with HTTP 500 — measured for Laatzen, Lüneburg and Wolfsburg —
`allris4_html.py` reads the same application through its UI. The difference
is the source, not the city, so these are two dialects and not a condition
inside one.

**Three traps were measured when reading HTML**, all on 10.09.2026 on Laatzen:

1. **Find columns via the header row, never by fixed index.** A shifted
   column otherwise silently delivers the wrong value — the "Zuständigkeit"
   ended up as the title.
2. **The field is called `Vorlageart`, not `Vorlagenart`.** One letter, and
   every template of the city has no kind; the comparison then treats them
   all as "other", without an error and without anything standing out.
3. **An invented identifier must stay recognisable as such.** `#top-` is the
   project-wide marker for it (`SYNTHETISCHE_KENNUNG`). An item with
   `TOLFDNR` has a real address and gets it; only formal items without a page
   of their own carry the marker. If it were on all of them,
   `zwillinge_zusammenfuehren` would treat every item of the dialect as
   invented.

**The index is `si018`, not the calendar.** `si010` is a monthly grid: its
cells carry no session identifier, and the month navigation hangs on a page
version the server counts up. `si018` ("Sitzungen Übersicht") is a list whose
paging describes itself — every response names the target for "next".
Measured on 10.09.2026: Wolfsburg 652 sessions in 28 requests, Lüneburg 778 in
33, **without a browser**.

Three quirks, each of which on its own makes the whole index look empty:

- **The page version is read, not set.** Wicket counts it up per session. A
  hard-wired `si018?0-1.0-` only works as long as nothing else was fetched
  before — after the committee request (which fails for Wolfsburg anyway) the
  page was at 6, and the response was empty. Result: "0 sessions" instead of
  652, without an error.
- **The identifier appears in two forms.** Wolfsburg sets Wicket links without
  `href` and identifies them by `id="silink_1003198"`; Laatzen sets real
  `SILFDNR=` addresses in the same table. Whoever only looks for one form
  takes the other city's index for empty.
- **The "next" target is sometimes absolute, sometimes relative.** Wolfsburg
  writes the full address, Lüneburg `./si018?…`.

**Committees come from `gr010`, not from `gr020`.** `gr020` is the page of ONE
committee and answers with HTTP 500 without `GRLFDNR` — in all three measured
cities. The same self-call mechanics as for the index, plus a trap of its
own: **the names are in CDATA.** Whoever parses the AJAX response as HTML
finds not a single `<a>` there and takes the city for committee-less.
Measured: Wolfsburg 43, Lüneburg 66, Laatzen 15.

**And a non-public ATTACHMENT too.** The same sentence comes back with HTTP 200
instead of a PDF file when a template is not public. Unchecked, the page lands
in the file store as `.pdf`, and the text stage reports "invalid pdf header"
on every run anew — errors that look like a parser problem and are really an
access restriction. Measured on Wolfsburg: **444 of 1,798**. `get_file`
therefore rejects whatever comes back as a web page: **a document request
that returns HTML is never the document.**

**Normalising does not delete.** `upsert_batch` creates and updates; an
object the adapter no longer builds stays where it is. After fixing the ghosts
above, the 199 were still in `cities.sqlite` and pushed "templates per
session" down from 3.5 to 2.4 — the metric the plausibility check depends on.
Whoever changes a rule that decides whether an object is created at all has
to clean up the existing stock by hand.

**A non-public session looks like an error.** ALLRIS answers it with HTTP 200
and a 13,701-byte shell; the only difference from a technical error is the
sentence "Keine Information verfügbar … oder Sie sind nicht berechtigt".
Whoever does not read it builds a ghost per case: a session called "Sitzung",
without a date, without an agenda — and it counts in every metric, as if WE
were missing the data rather than it not being public at all. Measured on
Wolfsburg: **77 of 255**. The refusal is stored anyway (the raw layer records
what the server said); it is sorted out during normalising.

**The same column has a different name per city.** The agenda's result column
is called "Zuständigkeit" in Laatzen and "Beschlussart" in Wolfsburg — and a
fallback to a fixed column number misses there, because the table has six
columns. Measured: **0 of 1,358** deliberations with a result, without an
error and without anything standing out. After the fix, 1,344.

**Without a session cookie the self-call answers with an empty shell.** The
client holds a `requests.Session`, which is enough — but the first request to
`si018` still has to happen.

**And the consultation sequence spans two rows per station** — status,
committee, decision in the first, date and session name in the second.
Whoever reads row by row gets nothing but half stations.

## Hannover: no vendor, a home-grown system — and still only ONE adapter

Hannover (535k inhabitants, the largest city in the comparison) runs none of
the four standard vendors. Its "Sitzungsmanagement" (SIM) is an IBM
Notes/Domino web server, public since 2003, without Wicket or form state —
every page a plain GET. Measured 11.09.2026.

**A second, linked host is deliberately NOT read.** `ris.hannit.de` (ALLRIS
net, run by the city's IT service provider hannIT) carries an explicit block
against automated access (ALTCHA challenge: "Zum Schutz vor automatisierten
Zugriffen"). The same rule as for Göttingen's Cloudflare block: **a deliberate
refusal of automated access is a refusal, not a task** — even if the
technology behind it (a computation puzzle instead of behaviour detection)
could in principle be solved.

**Three kinds of committees, three address patterns**, all as ONE unpaged list
with history from 2003: the council assembly (`Termine.xsp` without
parameters), 33 committees (`?view=Termine&grem=<code>`) and 13 district
councils (`?view=Termine<code>` — no `grem=`, the code is part of the `view`
value itself). Every committee carries its own list address from the page it
was found on instead of a reconstructed pattern — the three address forms are
too different to guess.

**The administrative committee does not publish a single session page.** It is
in none of the three lists and has no code; it only appears as unlinked text
in the consultation sequence of templates. Its deliberations are recorded
anyway (date, result), just without a session or committee reference — what is
not published stays unpublished; it gets no invented detour.

**The consultation sequence links directly to its session where one exists.**
That is the difference from every other HTML dialect here: deliberation and
result can be assigned to a session that way, without matching a title and
without guessing.

**Agenda item pages (`TOPS/…`) are NOT read — deliberately, not out of
convenience.** They only serve as an identifier. Measured: **22 of 25**
checked items of a session carry on their own page the sentence "Die zu diesem
Tagesordnungspunkt vorliegenden Dokumente und Beratungsergebnisse sind
vertraulich und daher nicht zur Veröffentlichung im Internet freigegeben" —
right next to the result the page shows anyway. **None** of the 39 checked
template pages (`DS/…`) carries this sentence; their consultation sequence is
public without restriction. Results therefore come exclusively from there.
Items without a template (formal items, oral reports) stay without a result —
an honest gap, not a guess about a text the page itself calls confidential.

**A way of writing results without a word for approval or rejection:** pure
vote counts like "6 Stimmen dafür, 5 Stimmen dagegen, 0 Enthaltungen".
`model.outcome` knows no numbers; the adapter compares directly here (for >
against → adopted, for < against → rejected, equal → open, no guessing) — and
**only** if the whole result text has exactly this form. A narrative passage
like "... fand bei 4 Ja-Stimmen, 6 Nein-Stimmen ... nicht die erforderliche
2/3-Mehrheit" contains similar numbers but is a procedural question (urgency
of an agenda extension), not a decision on the matter — a partial match would
classify it wrongly.

**"Einstimmig" (unanimous) is Hannover's most common result word — without a
single word for approval next to it.** 64 of about 250 deliberations in a
sample. It is now in `model._OUTCOME_RULES`, because in no measured case did
it stand for a rejection.

**An addition in brackets does not change the committee — except for a real
joint session.** "Ratsversammlung (Sondersitzung)" is the same council
assembly; without a second lookup without the bracket, two of 119 sessions in
a sample did not find their committee. A REAL joint session of several
committees, on the other hand, deliberately stays without a match — assigning
it to one of the committees involved would be invented, the same mistake as
the invented item identifiers from phase0.

**A quirk belongs in the adapter, never in a city condition.** An
`if body_id == "magdeburg"` during normalising means the next Somacos city
runs into the same bug, and nobody knows any more why the line is there.
Whatever all dialects share lives in `_common.py`.

## What goes wrong goes wrong SILENTLY

On 08.09.2026 four bugs sat in the data at the same time. No run crashed, no
test was red, no metric looked suspicious — the data was just wrong:

| Bug | Effect | Now |
|---|---|---|
| ~~Magdeburg's deliberations point to items from a second identifier space~~ | **0 of 700** templates with a result, with 5,982 items that had one | was a misdiagnosis, see below |
| Magdeburg and Münster assign a deliberation identifier more than once | Stations overwrite each other: 575 and 467 lost | `eindeutige_beratungen` |
| ALLRIS backward paging asks sessions for `date` instead of `start` | Every session counts as undated and thus as old, abort after two pages: Osnabrück 137 sessions for 2,864 templates | `_datum_von` |
| "nicht empfohlen" contains "empfohlen" | The opposite of the minutes appeared 275 times | `_ABLEHNUNG_RE` |
| Importing the trial run invented item identifiers | 22,152 items existed twice, a fifth of the holdings | `zwillinge_zusammenfuehren`, migration 7 |

On 10.09.2026 a fifth was added, and it was not in the cities' data but in our
own: **22,152 agenda items existed twice** — a fifth of the holdings, in five
of six cities (Oldenburg, which reads from `council.sqlite`, in not a single
row).

`scripts/cities_import_phase0.py` took the trial run of 07.09. into the raw
store and **invented** an identifier per item while doing so:
`<session>#top-<number>`. No council information system assigns anything like
that — checked against the APIs, all five cities deliver only
`…/agendaitems/<n>`. The real harvest then brought the same items under their
own identifiers, and because `upsert_batch` keys on the identifier, both
stayed: 4,507 in Braunschweig, 9,416 in Magdeburg, 2,788 in Münster, 2,194 in
Osnabrück, 3,247 in Potsdam.

**The insidious part is where it did NOT show.** `stats()` counts rows, and
there were rows; `papers_with_outcome` counts `DISTINCT paper_id` and
therefore stayed correct. All four bands above measure shares *per
template* — they could not fire at all. What was wrong were `agenda_items` and
`agenda_items_with_outcome` in the admin panel (Magdeburg 35,226 instead of
25,810), and the order in which `agenda_items(meeting_id)` returns a session's
items: for the ALLRIS cities the invented row sorted before the real one, and
whoever took the first match — the minutes cutting does — got the row without
a result.

Two places hold this now: `zwillinge_zusammenfuehren` in
[`adapters/_common.py`](adapters/_common.py) (so no new ones arise) and
migration 7 (the 22,152 that were already there). And `pruefung.py` has a
fifth band, `anteil_doppelter_punkte` — before 31 to 53 % per city, after 0.0
to 0.1 %.

**And the first of the four bugs above was none.** "Magdeburg's deliberations
point to a second identifier space" described the same phase0 remnant from the
other side: the *sessions* carried the invented identifiers, the
deliberations the real ones. The repair from back then
(`link_within_meeting`, a title match within the session) was therefore
removed too. Measured, it bound **zero**, and for a structural reason, not by
chance: it only applies when a deliberation names an item its session does not
know — with **one** identifier space that means the session does not deliver
its agenda at all (Magdeburg 29 cases, all 29 with an empty agenda; the four
other cities 0). A title match against an empty agenda has nothing to compare.

What takes its place is a guard instead of a repair:
`test_magdeburg_bindet_ueber_die_kennung_allein` holds that every Somacos
deliberation finds its item via the identifier alone. If it fails, an instance
points into nothing again after all — and then a stopgap gets built that fits
what really goes wrong at that point.

**The session fixture was affected itself.** `magdeburg_meetings.json` carried
invented `#top-` identifiers and a committee link as the session name — it was
reconstructed, not fetched, and therefore proved exactly the bug it was meant
to check. It is now a shortened but unmodified snapshot of the two real
sessions. That is the reason for step 5 in the recipe below, and here it was
missing.

From this follows the rule that is worth the most here: **after every harvest,
check plausibility, do not just look at the numbers.**

```bash
python scripts/cities_backfill.py --pruefen
```

[`pruefung.py`](pruefung.py) holds every city against bands measured from the
holdings (templates per session, share with result, with text, with
deliberation). A finding does not mean "broken" but "look before you use this
city". The same check runs in the weekly cron and writes `implausibel` into
the metrics (`job_runs`), so that a new silent bug gets a number instead of
nothing.

The same call shows the **unknown result vocabulary** per city: the most
frequent `result_raw` texts that `model.outcome` maps to `none`. What appears
often there is either really not a result ("schriftliche Stellungnahme",
"eingebracht") or a gap in the rule — and a gap a thousand times over makes
half of a city's decisions invisible.

## Connecting a new city

0. **Take the host from the city hall's website, never guess.** On 10.09.2026
   Wolfsburg was considered technically unharvestable for an hour — measured
   against `ratsinfo.wolfsburg.de`, a host that **is not even in DNS**. The
   city links from `wolfsburg.de/politik` to `ratsinfob.stadt.wolfsburg.de`,
   without `/public`; everything works there. The same trap for Lüneburg
   (`buergerinfo.stadt.lueneburg.de/public`) — and there the name
   "buergerinfo" even carries Somacos's signature, while ALLRIS 4 is what
   actually runs. **The product is in the page content, not in the domain
   name.**
1. **Entry in [`registry.py`](registry.py)**, `active=False`. ALLRIS 4
   instances often, but by no means always, run under
   `<city>.sitzung-online.de/oparl/system`.
2. **Harvest and normalise**, first with a short window:
   `--run --body <city> --since 2025-01-01 --stage fetch --stage normalize`.
3. **`--pruefen`.** This is the step you must not skip: all four bugs above
   would have shown here. A finding means the dialect does something
   differently than expected — look before harvesting more.
4. **Go through the vocabulary** (same output). Whatever is a result belongs
   in `_OUTCOME_RULES`; whatever is not stays where it is.
5. **Raw objects as a fixture** in `tests/fixtures/cities/<city>_papers.json`
   (shortened, **without people**) and in `STAEDTE` in
   `tests/test_cities_adapters.py`. A self-built example would lack exactly the
   quirks the trial run fails on.
6. Only then `active=True` and fetch the full history.

## The minutes are the only source for the "why"

What another council decided is in the consultation sequence. **Why** it
decided that way is only in the minutes of the session — and those are a PDF
**on the session**, not on the paper (`files.role='protocol'`, `meeting_id`
set, `paper_id` empty).

Rules from measurements of 10.09.2026:

1. **Cut along the agenda that is already there.** `protocol.py` looks for
   *its* heading in the text for each known item. The first draft only looked
   for headings and, in Braunschweig, found decision enumerations ("1. Die
   Verwaltung setzt SAP …") as agenda items. Measured: 5 instead of 7 items,
   with decision sentences as titles. With matching against the agenda:
   **82 %** of items get their section (929 of 1,134, 38 sets of minutes, five
   cities).
2. **The layout is in the text, not in the vendor's name.** Osnabrück and
   Braunschweig both speak ALLRIS 4 and write differently (`Zu 4 Titel`
   versus `4. Titel`); Münster writes `Punkt 4 der Tagesordnung`.
   `detect_layout` decides from the text — a change of vendor changes nothing
   about that.
3. **Every set of minutes contains its agenda twice**, first as a table of
   contents, then as the minutes text. With several occurrences of the same
   number, the **later** one with a matching title wins.
4. **Two traps that both strike invisibly.** Osnabrück has indented its
   numbers by one space since 2024 (`` 3.1. Titel``) — a rule on `^\d` found 0
   of 194 items there, while the same city hit 82 % in 2026. And text
   extraction has a cap: 5 of 38 minutes ran into the 80,000 characters chosen
   for **templates**. What gets cut are the LATER agenda items, and nobody
   misses what was never there — which is why minutes have had caps of their
   own since 09/2026 (`MAX_*_PROTOKOLL`).

**And the rule above all of them:** a model may reproduce what is in the
minutes. It may not infer why a council decided. The `reason` annotator
therefore carries `grounded` — its own statement of whether the section
contains a reason at all. If that is wrong, the card shows an invented reason
for a real council decision; on the test bench this number therefore stands at
**zero**, like the invented citation identifiers for `fit`.

## The five layers and their boundary

`raw_objects` → `papers`/`meetings`/… → `texts` → `annotations` → `neighbors`
and `papers_fts`. Everything is unique on `(…, model)` or
`(annotator, version)`, so that two versions can sit side by side and be
measured.

**Layer 1 carries no opinion.** What a model says about an object lives in
`annotations` — never as a column in `papers`. `tests/test_cities_guards.py`
holds the boundary, and `tests/test_sql_spalten.py` requires queries to be
written as **whole static statements** (composed SQL is skipped and then
checks nothing).

**Derived tables carry none either.** `idea_group_status` and `idea_groups`
(the idea as a whole: cities, timeline, headline) are rewritten by the cluster
step from clusters, check verdicts and results — counting only, no model. The
verdict on Oldenburg per idea lives as `idea_fit` in `annotations`, never as a
column on `idea_groups`.

## Identifiers that must survive a database

Whatever in the city store points to something ELSE needs an identifier that
means the same in every environment. That went wrong twice, both times
silently:

- **Decision citations** were called `oldenburg:decision:<id>` until 10/2026 —
  the row in `council_decisions` of the database in which the verdict was made
  (a dev snapshot). On prod none of the 1,294 resolved; "Oldenburg has this"
  stood there without a citation. Now `oldenburg:decision:<ksinr>:<TOP>[#n]`
  (`evidence.beschluss_kennung`), resolved by `evidence.beschluss_zu` — the old
  form stays readable. If the decision is missing in an environment (the
  minutes were read differently), the template of the item takes over
  (`vorlage_hinter`). The existing stock was re-keyed by
  `scripts/cities_belege_umschluesseln.py` with the mapping
  `beschluss_abbild.json`, built from dev snapshots.
- **Idea groups** were renumbered by size on every run until 10/2026.
  `cluster_check`, `idea_fit` and the address of the idea page hang on the
  number. `clusters.stabile_nummern` passes the number on to the group with
  the largest overlap and never assigns a number under which a verdict still
  sits.

**And the source hash is part of it.** `fit` and `idea_fit` include the
citation identifiers in the hash. Whoever changes the FORM of an identifier
changes every hash — and a full run then judges everything anew (about 12,000
verdicts). That is why there is `nur_hashes` (`fit.run`, `idea_fit.run`):
recompute and take over the hashes without passing a verdict.

## The cron is slim, and that is a decision

Since 10/2026 (`scripts/check_cities.py`): on weekdays only Oldenburg, without
network or model; on Sundays everything. In the cron, `fit` only judges
templates WITHOUT a verdict and those with a newer classification (`schlank`)
— a grown pool of Oldenburg citations does not reopen an old verdict. That is
the difference between $1–2 and a full run every week. Whoever wants to bring
the verdicts up to the new state of the Oldenburg citations does so
explicitly, by hand (`cities_backfill.py --run --stage annotate`).

Every stage that calls a model reports its costs to `stopp.ausgeben(…)`; the
`CITIES_MAX_USD` limit applies to the whole run. A new stage without this
report runs past the limit — `tests/test_cities_cron_schlank.py` holds the
list.

**Counter-motions do not count for the idea.** `rebuild_idea_groups` leaves
members with `stance = against` out of the balance, the timeline and the city
count (unless all of them are against). The direction is therefore asked from
two cities onwards (`STANCE_AB_STAEDTEN`).

## No `sqlite3.connect` outside `store.py`

Not in scripts either. Schema, migration and transaction behaviour come along
via the store. And: **never two processes writing** to `cities.sqlite` at the
same time — the harvest may run in parallel because it writes into its own raw
file per city; everything from `normalize` onwards has exactly one writer.
