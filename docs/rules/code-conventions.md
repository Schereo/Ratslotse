# Code conventions

> The short version is in the root [`AGENTS.md`](../../AGENTS.md). This file
> holds the details and the reasons — the "why" you need when a rule seems to
> be in the way.

## Design language — read it before any UI work

[`web/frontend/DESIGNSPRACHE.md`](../../web/frontend/DESIGNSPRACHE.md) covers
colours, typography, spacing, recurring building blocks, the interaction
grammar and anti-patterns, distilled from the design artboards. Whoever builds
a new screen or component builds against this file; deviations are added
there, not quietly put next to it.

## No real email addresses in the repo

The repo is public; the address of a real person does not belong there — not
even "just as an example" in a docstring. For examples and test fixtures use
`example.org` (RFC 2606, it can belong to nobody). `scripts/lint_adressen.py`
checks this in CI; locally before every commit once
`git config core.hooksPath .githooks` is set.

**If it is only noticed after the push, a revert is not enough** — the
address stays reachable through the old commit. Then only a history rewrite
helps (`git filter-repo --replace-text`, force push of all branches and tags)
**plus** a request to GitHub support to purge the objects and the affected PR
views — without that second step it stays public. The rewrite also removes
all GPG signatures and changes every commit hash. Exactly this happened on
12.08.2026; the effort is the reason for this section.

## Prompts are code

Prompts live in `kern/prompts.py` — as code, not as database content. Whoever
changes one changes it there: visible in the PR, with diff and history. The
option to override them in the admin UI was removed in 08/2026 (Tim's
decision) — a prompt changed off the cuff was too easy to change and its
effect too hard to judge. A side effect: the prompts prescribe JSON keys to
the model that the parser reads back; an override would have silently broken
every rename.

## Notifications only via `notify.einreihen`

Users choose per account `email` / `push` / `both` / `off`
(`web_users.delivery_channel`). Mail goes through Resend (`kern/email.py`),
push through APNs/FCM (`kern/push.py`); without `RESEND_API_KEY` mail is
skipped silently. `off` takes effect in `kern.notify.gewuenscht()`, i.e.
**before** the queue — whoever builds a new reason to notify must send it via
`notify.einreihen`, otherwise it bypasses the off switch, quiet hours and the
daily limit all at once.

## The council information system has ONE address

Since 11/2026: [`council/ris.py`](../../council/ris.py), for the frontend
`web/frontend/lib/ris.ts`. The city once moved from `buergerinfo.oldenburg.de`
to `ratsinfo.oldenburg.de/bi` (`.php` → `.asp`); the old host redirected
every address to the start page, the parsers found nothing there, and
"nothing found" was not an error — `Termine im Kalender: 0`, run after run,
without an alarm. Three rules since then:

- Whoever needs a council info address builds it with `ris.page_url` /
  `session_url` / `template_url` / `file_url` and fetches it with `ris.get` /
  `ris.fetch` (`tests/test_ris_adresse.py` reports every second place).
- A permanent move (301/308), a foreign host, a page without the SessionNet
  marker or a calendar that stays empty for over four months raises
  `ris.RisError` — the cron crashes, and `run_guarded` sends a mail on the
  first run.
- `check_herzschlag.py` checks daily from the outside (`ris.probe`): does the
  council info answer as expected, and are the sessions it links for the
  month in our holdings?

**On the next move:** update `HOST` / `BASE` / `EXT` in `ris.py` and
`lib/ris.ts`, add the old host to `FORMER_HOSTS` and rewrite the holdings with
a new marker in `_ratsinfo_adressen_umziehen` — and `ris.GETFILE_ID` must
match old and new file addresses alike, otherwise every attachment looks
"new" and every subscription gets a change notification.

## "Similar decisions" stay out of `requirements.txt`

`scripts/embed_decisions.py` computes semantic neighbours with **fastembed**
(ONNX, no torch) — deliberately **not** in `requirements.txt`, so that the
deploy and the web service stay untouched.
