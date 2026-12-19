# The improvement loop for "Frag den Rat" and the Gründliche Recherche

A loop that improves the answer pipeline by itself: read the failures, make
one change, measure, keep or drop, write it down. This file is the routine;
the tools are `eval/gold_urteil.py` (the verdict) and `eval/schleife.py`
(budget and record).

It is a hill climb, not magic. What makes it trustworthy is what it is *not*
allowed to do:

- **It never judges its own change by eye.** Only `gold_urteil.py` says
  "annehmen", and only above the run-to-run noise.
- **It never sees the holdout.** Twelve of the 36 gold cases carry
  `"teil": "holdout"`. Changes are derived from the other 24;
  `gold_urteil.py fehlfaelle` prints no holdout case.
- **It never spends past its budget.** Tim approves a sum per loop;
  `schleife.py darf` refuses the measurement that would exceed it.
- **It never merges unread.** An accepted change becomes a pull request
  against `dev`, with the answers of the changed cases read by hand
  (`docs/gold-messbuch.md`, "Benchmarks auch von Hand lesen"). Production
  only gets it with the release Tim cuts.

## What counts as better

In this order (`gold_urteil.py`, module docstring):

1. No more forbidden claims than before — in either part.
2. Nothing clearly worse: context recall, core facts, coverage, reading value
   — optimisation part and holdout.
3. At least one of them clearly better in the optimisation part.

"Clearly" is two standard errors of the paired difference per case. Single
cases swing by up to 30 points between two runs of the same code (the same
question gave 62 %, 38 % and 100 % on 19.12.2026), so **every side is
measured twice**. With 24 cases and two runs per side the loop can read gains
of roughly 7 to 10 points in coverage, not less.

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
python scripts/messstand.py ask  --label <name> [--nur id,id] [--ohne-richter]   # Frag den Rat
python scripts/messstand.py deep --label <name> [--nur id,id]                    # Recherche
```

`messstand.py` starts the backend of this worktree, switches all feature flags
on (as on dev — a plain local backend runs with none and found 7 of 22
evidence items where dev finds 15), refuses a copy without embeddings and
signs the token. Checked on 19.12.2026 on the nine cases from real questions:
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

The local key pays for these runs. Measured on 19.12.2026: an answer of
"Frag den Rat" costs 0.3 ct, the fact judge (Claude Opus) 2.5 ct per case, a
research report with judge about 7 ct. One full run of "Frag den Rat" over the
36 cases is therefore about 1 $ with the judge and about 0.11 $ without
(`--ohne-richter`: context recall only). A first round with two runs per side
costs about 4 $ with the judge and 0.45 $ without; later rounds reuse the
baseline and cost half. Start with the cheap measure when the change only
touches the search.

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
