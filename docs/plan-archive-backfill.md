# Plan: backfill the council archive 2006–2017

Status: proposed (03.12.2026), model choice agreed with Tim the same evening;
waiting for his decisions under "Open questions".

## Why

Our sessions start in January 2018. On 03.12.2026 someone asked Frag den Rat
about a council resolution on the voucher system for refugees from 02/2012
(Rat, 27.02.2012, Vorlage 12/0042/1, "geändert beschlossen"). Ratslotse had no
source, and ChatGPT cited politik-vor-ort.de instead, which goes back to 2006.
Hotfix #2033 makes Frag den Rat say where the archive starts. This plan
closes the gap itself.

**Goal:** sessions 2006–2017 in the archive, carrying the same AI enrichments
as a typical document from 2018–2024. They should not be second-class entries
that only show a title.

## Measured, not estimated

A local run over **February 2012** (12 sessions, 11 with a protocol) went
through every per-document step. The costs come from `llm_usage`, the
provider's own figure. The scripts' internal estimates are about half of that,
so the plan uses the higher number.

| Step | Feature | Sample | Cost | Per unit |
|---|---|---:|---:|---:|
| Protocols → decisions | `minutes_extraction` | 11 protocols → 133 decisions, 0 failed | $0.1517 | $0.0138 / protocol |
| Speeches | `speeches` | 11 protocols → 629 speeches | $0.0560 | $0.0051 / protocol |
| Session sentences | `session_summary` | 11 sessions | $0.0039 | $0.0004 / session |
| Classification | `topic_classification` | 133 | $0.0349 | $0.00026 / decision |
| Goals | `goal_rating` | 133 → 22 links | $0.0052 | $0.00004 / decision |
| "Einfach erklärt" | `simple_summary` | 36 candidates (27 %) | $0.1037 | $0.0029 / candidate |
| Impact | `impact_rating` | 133 | $0.0025 | $0.00002 / decision |
| Interest | `interest_rating` | 125 | $0.0431 | $0.00034 / decision |
| Places | `decision_places` | 125 → 45 assigned | $0.0149 | $0.00012 / decision |
| Entities | `entity_ner` | 80 | $0.0095 | $0.00012 / decision |
| Entity descriptions | `entity_description` | 9 new entities | $0.0056 | $0.0006 / entity |
| Vorlagen | no model | 40 in 28 s, all with text | $0 | — |

Old protocols parse fine. The resolution itself came out as "accepted, by
majority" with its text, and the joint SPD/Grüne amendment is a decision of
its own.

## Model choice (measured 03.12.2026, evening)

The first measurement ran every step on today's models — DeepSeek V4 Pro
does most of the work. Cheaper models were measured on the same February 2012
sample. **Relace was excluded** via `NWZ_OPENROUTER_IGNORE`: by price,
OpenRouter routes DeepSeek there by default, and Relace serves an fp4-quantised
model and charges more per output token. Pro against Pro is the noise floor.

| Step | V4 Flash against Pro | Pro against Pro | Cost Flash / Pro | Choice |
|---|---|---|---:|---|
| Protocols (110 official results from the Ratsinfo) | 94–99 found, 84–88 right (2 runs) | Pro: 96 found, 85 right | $0.021 / $0.152 | **V4 Flash** — within noise |
| Interest | Spearman 0.75, mean 12.8 points apart | 0.78, 10.0 points | $0.004 / $0.043 | **V4 Flash** — within noise |
| "Einfach erklärt" | outcome eval 20/20 (`eval/run_ergebnis_texte.py`) | 20/20 | $0.003 / $0.044 | **V4 Flash** — correct, slightly less plain language |
| Classification (policy field) | 121/133 the same | 129/133 | $0.005 / $0.053 | **V4 Pro** — Flash puts "Ortsfeuerwehr" under administration |

Also measured for the protocols and dropped: GPT-6 Luna (79 of 95 outcomes
right), Gemini 3.1 Flash Lite, GLM 5.3 Flash and Qwen 3.8 Flash (broken JSON on
2–9 of 11 protocols). A Chinese provider for V4 Flash would save about
$0.20 on the whole run; the China exclusion stays.

Speeches, session sentences and impact stay on GPT-6 Luna, on the flex tier
(half the price at the same quality, `docs/modell-batch-flex.md`). Goals,
entities and their descriptions stay on V4 Pro (not measured with Flash; small
amounts).

## Volume

| | 2006–2017 | Basis |
|---|---:|---|
| Sessions | **1,360** | Ratsinfo calendar, counted per month (70 in 2006, 94–137 per year after that) |
| Protocols | 1,150–1,250 | 11 of 12 in the sample; politik-vor-ort has only 40 % for 2006 |
| Decisions | 10,800–15,100 | 9.4 per protocol today, 12.1 in the sample |
| "Einfach erklärt" candidates | 2,900–4,100 | 27 % of decisions |
| Vorlagen | ≈ 7,200 | 5.3 per session today |
| Attachments | ≈ 8,800, ≈ 140,000 pages | 1.2 per Vorlage, 16 pages each today |

That is 1.2 to 1.6 times today's archive (8,839 decisions 2018–2025).

## Cost

With the model choice above, from the measured per-unit costs:

| Step | Model | Low | High |
|---|---|---:|---:|
| Classification | V4 Pro | $4.3 | $6.0 |
| Speeches | GPT-6 Luna, flex | $2.9 | $3.2 |
| Protocols | V4 Flash | $2.2 | $2.4 |
| Entities | V4 Pro | $1.3 | $1.8 |
| Places | Gemini 3.1 Flash Lite | $1.3 | $1.8 |
| Goals | V4 Pro | $0.4 | $0.6 |
| Interest | V4 Flash | $0.4 | $0.5 |
| "Einfach erklärt" | V4 Flash | $0.2 | $0.3 |
| Session sentences, impact | GPT-6 Luna, flex | $0.3 | $0.4 |
| Entity descriptions, Mein Viertel | V4 Pro, GPT-6 Luna | $2.0 | $3.0 |
| **Sum** | | **$15** | **$20** |
| plus 20 % for retries | | **$18** | **$24** |
| optional: OCR for scanned attachments | Gemini 3.1 Flash Lite | +$3 | +$17 |

**Expect about $20, at most about $40 with full OCR** — against $50–63 with
today's models. "Einfach erklärt" on V4 Pro instead of Flash would add
$4–5. Embeddings (decisions, speeches, attachment chunks), full texts, the
Beratungsfolge, Akten, importance scores and the full-text index cost no model
calls, only CPU time on the server.

OCR range: today 49 of 6,845 attachments went through OCR (908 pages). The
low end assumes the same rate. The high end assumes 5 % of old pages are
scans, at $0.0024 per page (`attachment_ocr`, Gemini Flash Lite).

**Not included, on purpose:** Vorlagen dossiers, Fachwörter, TOP arguments,
TOP summaries, social cards and the Wahlprogramm stances. Today they exist only
for current and upcoming items (dossiers and Fachwörter only for Vorlagen
from 2025/26), so a 2019 document does not have them either.

## Runtime

From the sample (4 workers): protocols ≈ 5 h, speeches ≈ 4 h, Vorlagen
≈ 1.5 h, interest and classification ≈ 3 h, plus embeddings on the CPU.
"Einfach erklärt" took ≈ 7 h on V4 Pro, mostly thinking tokens; V4 Flash
writes about a tenth of the output. **About 15–20 hours in all**, which is two
nights in yearly tranches. Every step works in batches and gets out of the
deploy's way (`kern/stopp.py`).

## Before the first run (code)

1. **Clean old agenda titles.** Old SessionNet pages put the result into the
   title: `… vom 22.12.2011) Beschluss: geändert beschlossen`. The scraper
   should cut it off, and check the result against the Ratsinfo result.
2. **`nachlauf_sitzungen.py --bis JJJJ-MM`**, so that one year can run on its own.
3. **Models for the run, not for the crons:** the runner sets
   `COUNCIL_PROTOCOL_MODEL`, `COUNCIL_INTEREST_MODEL` and `COUNCIL_SIMPLE_MODEL`
   to `deepseek/deepseek-v4-flash` and adds `relace` to
   `NWZ_OPENROUTER_IGNORE`, in its own process only. Speeches, session
   sentences and impact call with `_tarif="flex"`. Whether the daily crons
   switch too is a separate decision.
4. **One runner per year:** `scripts/archive_backfill.py --year 2012
   [--trocken]`. It chains the steps below over that year's sessions only.
   A cost cap goes through `stopp.ausgeben`, and it reports counts per step.
   The first run on Prod goes through a workflow (`ops-archive-backfill.yml`,
   input `year`), following the pattern of `ops-stammdaten-backfill.yml`.
5. **No notifications.** Topic matching runs with `--ohne-meldungen`. N3
   result mails only fire for protocols that `check_protocols` itself has just
   parsed, so the runner never calls `melde_ergebnisse`. Topic mails already
   have an age guard (`meldestichtage`). A test on the 2012 sample confirms
   that nothing gets enqueued.
6. **Old committees.** Committees from older terms (e.g. "Ausschuss für
   Stadtgrün, Umwelt und Klima") must not show up as current committees in
   `list_committees` or the committee pages. The filter is: a meeting within
   the last 24 months.
7. **Date floor for "now" features**, depending on the answers below: Mein
   Viertel, Fundstück des Tages, quiz.

## Order per year (newest first, 2017 → 2006)

1. Calendar and agendas (`nachlauf_sitzungen`)
2. Protocols → decisions, attendance (`backfill_protocols --since/--until`)
3. Vorlagen, Beratungsfolge, attachments (network only)
4. Classification, goals, amounts, "Einfach erklärt", impact, interest
5. Speeches, session sentences
6. Places and geocoding, entities and descriptions
7. Embeddings (decisions, speeches, attachment texts and chunks)
8. Relations, topic matching without notifications, importance, Akten,
   full-text index

After each year: compare the session count against the Ratsinfo calendar,
list protocols that failed, run the data checks (`store_pruefung`), compare
cost with the estimate (**stop at 1.5×**), and spot-check a few pages.

## After the last year

- **Gold run on Prod and dev.** With 1.2–1.6× more candidates, older hits may
  push recent ones down in Frag den Rat. Compare against the Gold value
  before the backfill.
- Docs: archive coverage "seit 2006". The MCP description of
  `search_decisions` reads the start from the data instead of a fixed
  "Januar 2018". `llms.txt` too.
- The Frag den Rat hint from #2033 moves to 2006 on its own, because it reads
  `MIN(session_date)`.
- dev receives the data through the nightly mirror. Nothing needs to run
  there.

## Open questions for Tim

1. **Mein Viertel and Fundstück des Tages:** include old decisions? Mein
   Viertel shows current projects, and a 2009 development plan would be noise
   there. A Fundstück from 2009 could be a good find.
2. **OCR:** handle scans as today (only garbled pages, ≈ $3), or read every
   scanned attachment (≈ $17)?
3. **Sessions without a protocol** (more common before 2008): store them with
   their agenda and the Ratsinfo result only, as today? Or derive decision
   rows from the agenda results ("ungeändert beschlossen") without a model,
   which is extra work?
4. **Start year:** the Ratsinfo calendar goes back to at least 2001.
   politik-vor-ort starts at 2006. 2001–2005 would add roughly 500 more
   sessions, ≈ $20–25. That figure is extrapolated from two February
   samples (16 sessions each in 2001 and 2004), not counted.
