# Checks and merging

> The short version is in the root [`AGENTS.md`](../../AGENTS.md). This file
> holds the details and the reasons — the "why" you need when a rule seems to
> be in the way.

## Before you push

**One command before every push:**

```bash
python scripts/pruefe.py            # everything CI checks too
python scripts/pruefe.py --schnell  # a short selection for the pre-push check
```

**Browser tests are not included** — they need two running servers and a
browser. CI runs the whole suite (`.github/workflows/e2e.yml`, eight runners,
about five minutes); locally it takes 15–20 minutes serially. **So locally,
run only the files for your own change:**

```bash
cd web/frontend && npx playwright test tests/e2e/12-navigation
```

If another worktree already runs `next dev` on port 3000, this aborts with
"is already used". **Do not kill the other process** — it belongs to another
session; use free ports instead:

```bash
E2E_PORT=3010 E2E_API_PORT=8012 npx playwright test
```

What the browser tests cover, and why a run against an **empty** council
database is part of them, is in
[`web/frontend/AGENTS.md`](../../web/frontend/AGENTS.md).

`pruefe.py` bundles what used to be scattered across `CONTRIBUTING.md` and
three workflow files: the address lint, ruff, the Python type check, the API
contract, the generated frontend types, the changelog fragments, the
generated reference pages of the docs, the test suite, the TypeScript
compiler and the two chart probes. `--liste` lists them, `--nur ruff,vertrag`
picks some.

## The technical docs are checked too

Since 11/2026. Measured on 22.11.2026, the docs knew 24 of 34 feature flags
and 83 of 153 environment variables, named 14 files that had moved, and the
weekly run had 23 steps where the docs described 14. Since then, the lists
that have a source in code (cron jobs, flags, roles, eval runs, workflows)
are generated as pages from it (`python scripts/docs_reference.py`), and
`tests/test_docs_current.py` holds the written pages against the code. Every
feature flag names in its `docs` field where it is explained. What this means
day to day is in [`RECIPES.md`](../../RECIPES.md) under "Updating the technical
docs".

## Python type check: hard gate and ratchet

**pyright does not cover everything yet.** It runs over `kern/` and the
backend core; `council/`, `scripts/` and the routers are still outside. The
reason and the way forward are in
[`pyrightconfig.json`](../../pyrightconfig.json), held in place by
`tests/test_typpruefung.py`. **An entry in `exclude` is a debt, not a
state**: the guard reports as soon as an excluded directory has become clean
on its own.

**The rest is under a ratchet, not unchecked.** If it were merely outside the
gate, there would be no check at all, and a new `x.split()[0]` on a
`str | None` would go unnoticed. The guard therefore counts the findings per
area, and the number **may only go down** — no cleanup is required, but no
regression is tolerated. Measured on 04.09.2026, `council/` updated on
06.10.2026 (limits in `SCHULDEN`):

| Area | Findings | State |
|---|---:|---|
| `kern/` | **0** | hard gate |
| `web/backend/app/` (without routers) | **0** | hard gate |
| `council/` | 183 | ratchet |
| `web/backend/app/routers/` | 111 | ratchet |
| `scripts/` | 44 | ratchet |
| `eval/` | 7 | ratchet |

`council/` had 1,037 findings before `StoreBasis`: almost a thousand of them
came from **one** cause — the store mixins inherited no base class that knows
`self._conn` (see [`council/AGENTS.md`](../../council/AGENTS.md)).

Whoever cleans up enters the new number in `SCHULDEN`
([`scripts/pruefe_typschulden.py`](../../scripts/pruefe_typschulden.py)). The
guard demands this once the gap reaches ten findings, so that no buffer grows
between the number and reality in which new findings could hide unnoticed.
Once an area reaches zero, it belongs in `include`; from then on the hard gate
holds it.

```bash
python scripts/pruefe_typschulden.py --zeigen          # the current state
.venv/bin/pyright --project pyrightconfig.ratsche.json council   # the findings
```

**The numbers have some slack.** pyright resolves types through the
INSTALLED packages, and those are never bit-identical: on 04.09.2026 the
development machine had 194 findings in `council/`, CI had 190. The limit is
the higher value.

## Git hooks

**Turn the hook on** (once per checkout):

```bash
git config core.hooksPath .githooks
```

After that, `--schnell` runs before every `git push` and `lint_adressen.py`
before every commit. In a Claude Code session this happens automatically:
`.claude/settings.json` calls
[`scripts/hooks_einrichten.py`](../../scripts/hooks_einrichten.py) at session
start. If you deliberately do not want the hooks, set
`git config core.hooksPath /dev/null` — an opt-out is left alone. For a
justified one-off exception: `git push --no-verify`.

**The path must be relative, and that is not cosmetic.** Git resolves
`.githooks` against the respective working tree; an **absolute** path, in
contrast, always points at the main checkout. If that checkout is on a branch
that does not know `.githooks/pre-push` yet, Git looks for the file there in
vain and pushes **without a single check** — silently, from every working
directory. Counted on 04.09.2026 across the ten worktrees of this repo:

| `core.hooksPath` | Worktrees | `pre-push` |
|---|---:|---|
| relative (`.githooks`) | 4 | runs |
| absolute, to the main checkout | 5 | **did not run** |
| not set at all | 1 | **did not run** |

This is not a theoretical case: that day a push with two ruff findings went
through, and only CI noticed. The earlier condition ("is any value set?") let
it pass, because a value that is set but has no effect looked like a good
one. The script instead asks whether the hook is **found**, and repairs only
the case that already means `.githooks` and misses it.
`python3 scripts/hooks_einrichten.py --pruefen` tells you where a working
directory stands.

## What Claude Code refuses

`.claude/settings.json` carries a short list of deny rules. They hold in every
permission mode, including sessions that skip all prompts, and they are kept
short on purpose: only what cannot be taken back or would loosen a gate.

| Rule | Why |
|---|---|
| `git clean`, `git restore` | Both discard files that no commit holds. Neither was used in 60 days of sessions (counted 19.12.2026), so the rule costs nothing. Unstage with `git reset -- <file>`. |
| `gh pr merge … --squash` | Merging goes through `scripts/merge_wenn_gruen.py`, which waits for CI and binds the merge to the checked commit. By hand it happened 13 times in those 60 days anyway. The script itself and the release (`--merge`) are not affected. |
| Edits to `scripts/pruefe.py`, `scripts/merge_wenn_gruen.py`, `.githooks/`, `.github/workflows/test.yml` | A session must not loosen the gate it has to pass. |

The rules match the text of a command, so they are a guard against slips,
not a wall: `sh -c 'git clean -fd'` gets through. **To change one of the four
gate files,** remove its line from `.claude/settings.json` in the same pull
request and say so in the PR text; the review looks for exactly that
([`REVIEW.md`](../../REVIEW.md)).

## The layers

**The layers only point downwards**, and since 09/2026
`tests/test_schichten.py` holds that instead of a line of prose:

```
kern  ←  council  ←  app  ←  scripts
                  ↖  eval
```

`kern/` imports from none of the other packages, `council/` only from `kern`,
`web/backend/app/` not from `scripts`. An arrow pointing upwards would be a
cycle, and the resulting error shows up as an `ImportError` when a
**service** starts — not in the test suite, which loads everything at once
anyway. The existing code already followed the order completely; the test
does not clean up, it holds. It also checks the other direction: an allowance
nobody needs is removed.

## One task, one branch, one pull request

Branch from `dev` (feature) or `main` (fix), commit, push, open a PR — the
rules are in [`deployment-and-releases.md`](deployment-and-releases.md).
Changes that do not belong to the task stay out of the commit.

**Merge yourself as soon as CI is green** — with one command, not by hand:

```bash
python scripts/merge_wenn_gruen.py --pr <number>   # waits, checks against the head SHA, merges
```

It checks what a hand-written loop misses: that every check really is
`completed` (`gh pr checks` shows the old state for minutes after a force
push), that any checks ran at all (a PR with a conflict gets none — zero
checks would otherwise look like "all green"), that the workflow runs behind
them are finished too (after `gh run rerun` the restarted check is missing
from the list for a moment, which is how #2415 was merged without a finished
app build), and that the local state is the PR's. Squash merge, then the
branch is deleted. `--trocken` only checks.

This is written down as a command because the rule as text was not enough:
on 02.09.2026, #1000 was merged while the test check was still running.

The **release** stays manual — it is a merge commit, not a squash. With
missing permissions, red checks or conflicts, do not merge; report the
concrete blocker instead.

## UI PRs: the picture first, then the merge

A PR that changes something visible shows Tim a picture of the changed spot
**before** the merge — a crop, not the whole page; light, and dark if it
matters. On `dev` the PR is then merged as soon as CI is green, without
waiting for an OK: testing happens on dev.ratslotse.de anyway before a
release goes to prod, and Tim still sees every change. A UI PR against `main`
(hotfix), however, waits for Tim's OK — it goes straight to prod without any
lead time.

Until 12/2026 every UI PR waited for an explicit OK; several finished PRs sat
for days without anything to check that dev would not have shown anyway
(Tim's decision, 03.12.2026).
