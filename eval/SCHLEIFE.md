# The improvement loop for "Frag den Rat" and the Gründliche Recherche

A loop that improves the answer pipeline by itself: read the failures, make
one change, measure, keep or drop, write it down. This file is the routine;
the tools are `eval/gold_urteil.py` (the verdict) and `eval/schleife.py`
(budget and record).

It is a hill climb, not magic. What makes it trustworthy is what it is *not*
allowed to do:

- **It never judges its own change by eye.** Only `gold_urteil.py` says
  "annehmen", and only above the run-to-run noise.
- **It never sees the holdout.** Twelve of the 36 core cases and 73 of the
  265 wide cases carry `"teil": "holdout"`. Changes are derived from the
  other 216; `gold_urteil.py fehlfaelle` prints no holdout case.
- **It never spends past its budget.** Tim approves a sum per loop;
  `schleife.py darf` refuses the measurement that would exceed it.
- **It never merges unread.** An accepted change becomes a pull request
  against `dev`, with the answers of the changed cases read by hand
  (`docs/gold-messbuch.md`, "Benchmarks auch von Hand lesen"). Production
  only gets it with the release Tim cuts.

## The sets

| Set | File | Cases (holdout) | Built how | Measures |
|---|---|---:|---|---|
| core (`--satz kern`) | `eval/cases_deep_gold.json` | 36 (12) | by hand, 15 from real questions | the hard cases: several documents, vague wording, traps that production fell into |
| wide (`--satz breit`) | `eval/cases_gold_breit.json` | 265 (73) | drafted from documents, checked three times (`eval/build_gold_breit.py`); questions worded the way users ask | width — 113 cases on one decision each, across eleven policy fields — and 152 hard cases: a motion's way through the committees, a project's state, a whole meeting, a comparison over years, a follow-up in a conversation, a question resting on a false assumption |
| reader (`--satz nutzer`) | `eval/cases_gold_nutzer.json` | 128 (43) | starting from the question: what a politically interested reader of the local paper asks about city politics. 88 cases by hand; 40 after patterns of real questions (pushback in a conversation, budget in depth, edge cases, typed spellings), drafted by model workers and cross-checked by a second, independent one. Every quote checked against its source; the holdout was read by an independent session | the mix of real usage that the wide set lacks — short questions, mostly without a year, follow-ups, "where do I find …", claims to check, lists, and questions the council papers do not answer. Not part of `--satz alle`, so the 301-case runs of earlier loops stay comparable |

36 cases are too few to tune on: a loop reaches 100 % on 24 cases by learning
those 24 (Tim, 19.12.2026). The wide set is what keeps a change honest — a
rule that helps three core cases and breaks the answer to ordinary decision
questions shows up there.

A wide case is one matter (a template with its decisions since 2022, drawn by
the interest score, spread over the policy fields). A model on the
subscription drafts the question, the facts and one or two false claims from
the decision texts; the draft stays only if every fact's verbatim quote
stands in its source, every date and number of the fact stands in the
sources, and a second model confirms each fact, each false claim and the
question. Of 115 matters 114 became a case; one was taken out by hand because
it names a private person (a bequest).

**The questions are worded the way users ask.** The drafts asked like a file
("Was hat der Stadtrat 2023 zum Jobticket beschlossen?"). Read against the
questions stored in production (`docs/gold-messbuch.md`, "Wie echte Nutzer
fragen"), all 113 were rewritten by hand: short, everyday words instead of
the title, often no year, some typed in lower case or half remembered. The
drafted question stays as the first entry of `varianten`. Measured with the
same judge, the rewrite costs 15 points of coverage (62 % → 47 %) and five
passes (96 → 91 of 113) — that is the room the plain questions were hiding.

**Hard cases** (`"art"` in the case, `ziehen --art …` in the builder) are the
shapes real questions have and one decision per question does not:

| `art` | Sources | Asks | Core facts |
|---|---|---|---|
| `antrag` | a faction's motion in every committee it went through | what became of it | what the motion wanted, and the last word on it |
| `stand` | the decisions of one district project | how things stand | what holds after the latest decision |
| `sitzung` | the decisions of one committee meeting | what was decided that day | the one or two main decisions |
| `vergleich` | the same yearly matter in two or three years | how it changed | one figure per year |
| `folge` | one matter, plus the turn before (`verlauf`) | a follow-up that does not name the matter | the one answer |
| `irrtum` | one matter | a question resting on one false assumption | the correction; repeating the assumption is the forbidden claim |

What a follow-up asks for and which assumption is false are drawn per case
(`FOLLOW`, `WRONG` in the builder): left to itself the drafting model asks
"woher kam das Geld?" and assumes "abgelehnt" almost every time. The turn
before a follow-up is part of the case (`verlauf`), so the case measures the
second answer, not the first.

Every wide case passes on its core facts (point rule): the drafts list every
detail of the decision text, and a short correct answer must not fail for
leaving out which budget line covers an extra payment. The hard cases
started on the full rule (60 % coverage on top); the first baseline failed
seven good answers with it — they told what became of a motion or a project
and left out the wording of the decision. A hard case keeps few core facts
(`limit_core`), because each one alone fails the case. Coverage stays the
graded measure next to the pass count.

The last word must be the last word. Two cases had a committee's vote as
their core fact where the council decided days later under a title that the
bundle did not catch; the answer was right and the case was not. The builder
now adds every decision on the same template, and whoever reads a draft
checks for a later decision.

Whoever rewrites a question checks that it still names what the core fact
answers. Five rewritten questions had lost their anchor: without the year
"Was kostet ein Bewohnerparkausweis?" is answered — correctly — from the
decision that replaced the one in the case.

The log (`docs/gold-messbuch.md`) keeps its series on the core set. A run of
the wide set or of both is marked as not comparable with it.

To grow the wide set: `python eval/build_gold_breit.py ziehen --n <more>
[--art …]`, `entwerfen [--art …]`, read them (`zeigen`), `schreiben`. Matters
that already have a case are skipped; the holdout hangs on the case id, so no
case changes sides. A draft thrown out by hand gets a record with
`"verworfen"` in the work folder (`~/.cache/ratslotse/gold-breit/entwurf/`) —
otherwise the next `schreiben` brings it back, as it did with the bequest
case; `schreiben` and a test now refuse cases on bequests and donations.

## What counts as better

In this order (`gold_urteil.py`, module docstring):

1. No more forbidden claims than before — in either part.
2. Nothing clearly worse: context recall, core facts, coverage, reading value
   — optimisation part and holdout.
3. At least one of them clearly better in the optimisation part.

"Clearly" is two standard errors of the paired difference per case. Single
cases swing by up to 30 points between two runs of the same code (the same
question gave 62 %, 38 % and 100 % on 19.12.2026), so **every side is
measured twice**. With the 24 core cases alone and two runs per side the loop
can read gains of roughly 7 to 10 points in coverage, not less; with the wide
set added (216 cases in the optimisation part) less than half of that.

Reading value (`eval/lesewert.py`) is the measure for *how* an answer reads —
answer first, structure, length. Coverage alone rewards length.

## The measuring stand

The gold runs need embeddings and attachment texts. A worktree measures its
own code against a full local copy of the council database:

```bash
python scripts/lokale_daten.py hol --voll      # once, ~1.5 GB, without user tables
python scripts/lokale_daten.py setz --voll     # into data/ of THIS worktree
python scripts/saat_konten.py                  # made-up accounts for the token
python scripts/messstand.py stand              # ready?
python scripts/messstand.py ask  --label <name> [--satz kern|breit|alle] [--nur id,id] [--ohne-richter] [--parallel 4]
python scripts/messstand.py deep --label <name> [--nur id,id]                    # Recherche
```

`messstand.py` starts the backend of this worktree, switches all feature flags
on (as on dev — a plain local backend runs with none and found 7 of 22
evidence items where dev finds 15), refuses a copy without embeddings and
signs the token. It also starts the backend with `COUNCIL_QA_CACHE=0`: the
service remembers the question analysis per process, and two runs against
one server would otherwise share one routing draw. Checked on 19.12.2026 on the nine cases from real questions:
context recall 15 of 22 locally, 15 and 14 of 22 on dev.

Baseline and candidate are two worktrees (or two commits measured one after
the other) on the **same** copy — never one side local and one on a server:
dev and production hold different data.

**Not on dev.** dev is a container with 5 GB; the service takes about 2.5 of
them and a deploy peaks at 4.6. On 19.12.2026 a research run there met two
deploys: both deploys failed and the container was gone for twenty minutes.
`ops-gold.yml` stays for the occasional run of "Frag den Rat" on a server
(the service answers, the runner is light); the research path and every loop
measure locally.

Local runs write a run card into `eval/runs/<benchmark>/`. Commit the cards
of an accepted round with its pull request; delete the others.

`--parallel` asks several cases at once (the measuring account is exempt from
the rate limit). It saves waiting, not work: the reranker runs on the CPU, and
measured on 19.12.2026 three servers on one notebook answered about ten cases
a minute together, however the runs were spread. A pair of runs over all 301
cases takes a good hour; a worktree per side lets both sides run at once.

The local key pays for these runs. Measured on 19.12.2026: an answer of
"Frag den Rat" costs 0.35 ct (1.04 $ for a run over all 301 cases), the fact judge (Claude Opus) 2.5 ct per case, a
research report with judge about 7 ct. One full run of "Frag den Rat" over the
36 cases is therefore about 1 $ with the judge and about 0.11 $ without
(`--ohne-richter`: context recall only). A first round with two runs per side
costs about 4 $ with the judge and 0.45 $ without; later rounds reuse the
baseline and cost half. Start with the cheap measure when the change only
touches the search.

### The judge on the subscription

The judge is most of that bill. `--richter abo` sends it through the
Antigravity CLI (`agy -p`, `scripts/abo_richter.py`) on the account signed in
on this machine — a flat subscription with a weekly quota, nothing per call:

```bash
python scripts/messstand.py ask --label <name> --richter abo                      # Claude Opus 5.5
python scripts/messstand.py ask --label <name> --richter abo:gemini-4-neon-high   # another model
python scripts/abo_richter.py modelle                                             # models and quota
python scripts/abo_richter.py eichen --modell <model> <result files>              # against stored verdicts
```

Calibrated on 19.12.2026 on 27 stored answers (108 required facts, 63
forbidden claims) against the verdicts of the paid judge:

| Judge | Facts judged the same | Claims differing | Pass/fail flips | Per answer | Quota |
|---|---:|---:|---:|---:|---|
| Claude Opus 5.5 (`claude-opus-5-5-medium`) | 106 of 108 | 2 | 2 of 27 | 12 s | about 650 verdicts a week |
| Gemini Neon (`gemini-4-neon-high`) | 100 of 108 | 3 | 3 of 27 | 47 s | more than 2,500 a week |

Read by hand: two of the Opus differences and three of the Neon ones come
from a fact that was tightened after the stored run — there the new verdict
is the right one. Of the other eight Neon differences Opus was clearly right
in five, among them two core facts of hand-checked failures that Neon let
pass (stadium: no committee named; night culture: post attributed to the
budget draft); four were borderline; Neon was clearly right in none. So the
default is Opus, the same model as the paid judge. Neon is the fallback when
the weekly quota is used up — as a different instrument: **never compare a
run of one judge with a run of the other**, the result file names its judge.

**The wide set is judged by Gemini Neon** (`--richter
abo:gemini-4-neon-medium`). All 301 cases, twice per side, are 1,204 verdicts —
more than the Opus quota of a week, and the five-hour window of the Claude
pool ran dry on 19.12.2026 in the middle of building cases. Measured on the
113 baseline answers of the wide set: Opus passes 101, Neon medium 96 and, in
a second pass over the same answers, 97 (of 488 facts 98.4 % judged the same
both times, four stricter, four milder; none of 226 claims differed); Neon
high passes 96 and takes 37 s per answer instead of 17. Neon medium is a
stable and somewhat stricter instrument — good enough for a set that is
compared with itself. The rule above holds without exception: baseline and
candidate under the same judge.

It runs only on a machine where someone has signed in (`agy login`), never on
the server, and only public council data and our own gold facts go through
it — no prompt with user input.

## One round

1. **Budget.** `python eval/schleife.py darf <loop> --kosten <estimate>`.
   Exit 1 means: stop and ask Tim.
2. **Baseline** (first round only, or after an accepted change): two runs of
   the current `dev`.
3. **Failures.** `python eval/gold_urteil.py fehlfaelle <baseline files>`.
   Read the worst cases: which facts are missed, and why — *nicht gefunden*
   (search), *abgeschnitten* (prompt cut), *weggelassen* (the model had it and
   left it out). Read the answers themselves, not only the numbers.
4. **One hypothesis, one change.** A cause that explains several failures, and
   the smallest change that addresses it. Not a fix for one case: a rule that
   names a case's street or person is overfitting by construction.
   Several narrow changes may share a round when each alone would stay under
   the noise (three to five cases of 216 are less than two points). Then say
   which cases each one is meant for and read exactly those afterwards — the
   verdict is on the bundle, the attribution is by hand.
5. **Candidate.** Two runs of the changed code on the same data copy.
6. **Verdict.**
   `python eval/schleife.py runde <loop> --aenderung "…" --zweig <branch> --basis … --kandidat … [--lesewert]`
   - *annehmen* → read the changed answers by hand, open the pull request
     with the ledger, enter the runs in `docs/gold-messbuch.md`. The candidate
     runs become the next baseline.
   - *verwerfen* → drop the branch. The round stays in the ledger.
   - *nicht lesbar* → one more pair of runs if the budget allows, otherwise
     drop it. A change that needs a third pair to show up is too small to
     matter.
7. **Stop** when the budget is used, after three rounds without an accepted
   change, or when the failures left have no common cause.

## What the loop may change

Prompts (`kern/prompts.py`), the search and context assembly
(`council/qa.py` and neighbours), the report plan. Not: the gold cases, the
judges, the acceptance rule, the holdout marking — a loop that edits its own
yardstick always wins. A case that turns out to be wrong is reported to Tim
and fixed outside the loop.

## The outer loop

New failures come from production: thumbs down and stored questions become
gold cases, reworded and without anything personal
(`docs/gold-messbuch.md`, "Fälle aus echten Fragen"). That step is manual and
read-only on production.
