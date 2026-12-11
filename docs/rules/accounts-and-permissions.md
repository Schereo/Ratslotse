# Accounts and permissions

> The short version is in the root [`AGENTS.md`](../../AGENTS.md). This file
> holds the details and the reasons — the "why" you need when a rule seems to
> be in the way.

## Setting up the first admin

Registration assigns **no** roles (neither to `WEB_ADMIN_EMAIL` nor to the
first account of an empty table) — otherwise the deployment would belong to
whoever types the address into the form first. The address from
`WEB_ADMIN_EMAIL` becomes admin **once it has confirmed its email**, and only
as long as there is no admin at all (an account that was deliberately demoted
or locked does not win its rights back this way). Without `RESEND_API_KEY`
there is no confirmation link — then run once on the server after
registering: `.venv/bin/python scripts/grant_admin.py <address>` (it only
promotes an **existing** account). Both cases appear as a WARNING in the log
(`journalctl -u 'nwz-web-api@*'`).

## Roles and permissions

Since 09/2026 an account carries **several** roles (table `web_user_roles`);
which roles exist and what they may do is defined in exactly one place —
[`kern/roles.py`](../../kern/roles.py). Checks always go against a
**permission**, never against a role name: in the backend via
`Depends(require_permission("…"))`, on the web via `lib/rechte.ts`, in the app
via `User.can(_:)`. A new role is therefore one entry in the registry —
without a frontend release and without an app update in the store.

There are five permissions today (the budget section has none since 12/2026 —
it is public like decisions and sessions, even without an account; until then
it hung on `budget`, and the *Fachpublikum* role carried nothing else and went
with it):

- `mandate` — notifications complete out of the box;
- `premium_models` — the in-depth research writes its report with the larger
  model from `COUNCIL_DEEP_PLUS_MODEL` (default GPT-6 Sol);
- `mcp` — keys for the MCP server;
- `council_tools` — the *Werkzeuge* section under `/werkzeuge` (since
  11/2026, held by the council member role and, since 12/2026, by
  *Fraktionsmitarbeit* — the same permissions under a name that does not
  claim a council seat; the committee seats for the
  majority calculator come from `council/committee_seats.py` in the weekly
  run);
- `admin`.

*Recherche Plus* (since 09/2026) carries only `premium_models` and is granted
**in addition** to another role; the permission is checked when the job is
submitted and recorded in `deep_research_jobs.model`/`premium`, the daily
quota stays the same. Admins inherit it like every permission.

Roles are granted in the admin panel under *Web-Nutzer*innen*; on the command
line, `scripts/grant_admin.py` adds the admin role without touching the
others. `web_users.role` next to it is only a derived display value for the
shipped iOS app — **never** the basis of a permission check.

## Disposable addresses get no mail

Since 09/2026, silently since 11/2026. Detected by domain via
`kern/disposable_email_domains.txt` (public list, CC0, ~10,000 entries; logic
in `kern/disposable_email.py`). Reason: accounts with keyboard-mash names on
94an.com, airhemp.com and (23.11.2026) kranove.com that had dutifully clicked
the confirmation link — confirmation does not keep disposable inboxes out.

**Sign-ups are no longer rejected** (Tim's decision, 24.11.2026): the account
is created like any other, but `kern.email.send_email` drops every mail to a
disposable address, so the account stays unconfirmed — and whoever created it
does not learn which check applied. The block sits at **sending**, not at
registration, because "forgot password" confirms the address as well. The
admin panel marks such accounts (*Wegwerf-Adresse*, computed live).

**The heartbeat updates the list weekly by itself** (into `data/`; the newer
version wins) — it stood still from 09 to 11/2026, and that is exactly how
kranove.com got through. The repo file is updated with
`scripts/update_disposable_domains.py --schreiben`; `PROTECTED_DOMAINS`
protects real providers (and Apple's "Hide My Email") from a wrong entry in
the list.

## Rejected sign-ups are counted

Since 09/2026. `page_views` counts who came; `signup_rejections` counts who
did not get through — per day and reason, without address, domain or network
address. Visible in the admin panel under *Statistik → Registrierungen*;
`scripts/check_herzschlag.py` reports a wave by mail. The reason: the FYI mail
to the admins depends on **confirmation** — a thousand accounts that never
click a link would not trigger a single mail without the heartbeat.

## Rate limits and the proxy

The reverse proxy sets `X-Forwarded-For` itself (this prevents bypassing the
rate limit by spoofing XFF).
