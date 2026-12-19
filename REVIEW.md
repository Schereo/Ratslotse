# Review instructions

For whoever reviews a pull request here, human or agent. `/code-review` reads
this file from the default branch.

Failure in this repo means one of three things, and each is always Important:

- **Personal data leaves its place:** a real email address or name in the
  public repo, a title or address in a log, account data in a response
  without `require_permission`. After a push only a history rewrite helps.
- **Someone gets a message they switched off:** anything that sends outside
  `notify.einreihen` bypasses the off switch, quiet hours and the daily limit.
- **A page says something the source does not:** a number without provenance
  or under the wrong year, a rejected or postponed item presented as decided,
  an invented reason for a real council decision.

How to review:

- A claim about behaviour needs a file and a line as evidence.
- If a bug is part of a pattern, say so, so every case gets fixed.
- When `council/store_schema.py` changes, check that `SCHEMA` and
  `_migrate()` both changed. Locally and in CI the database is always fresh,
  so no test sees the difference.
- When a response shape changes, check the contract (`api/openapi.json`,
  `web/frontend/lib/vertrag.ts`) and the hand-written Swift models. The app
  in the store keeps decoding the old shape (`scripts/ios_vertrag.py
  --ausgeliefert`).
- When something becomes visible that prod should not show yet, check for a
  flag from `kern/features.py`. A flag is not a permission check.
- Say at the top if the PR deletes or loosens a guard test, or touches
  `scripts/pruefe.py`, `scripts/merge_wenn_gruen.py`, `.githooks/`,
  `.github/workflows/test.yml` or `.claude/settings.json`.
- A missing test is not a finding by itself: tests are the exception here
  ([`tests/AGENTS.md`](tests/AGENTS.md)). A missing proof is. The PR should
  show how the change was run, and a UI PR a picture.
- Skip lockfiles, generated files (`api/openapi.json`, `lib/api-schema.ts`,
  the generated reference pages of the docs) and anything
  `scripts/pruefe.py` already checks.
- Style and naming are a Nit. Report five of those at most.
