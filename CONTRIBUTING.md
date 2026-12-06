# Contributing to Ratslotse

You can help with code, documentation, clearer texts and bug reports. Discuss
larger changes in an issue first, so that goal and scope are clear. Small fixes
can come directly as a pull request.

## Local setup

You need Git, Python 3.12 and Node.js 22 or later. For the native app, the
prerequisites in the [iOS guide](ios/README.md) apply as well. The following
commands start in the root of your cloned repository.

```bash
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt -r web/backend/requirements.txt \
  -r requirements-dev.txt -c constraints.txt
npm --prefix web/frontend ci
git config core.hooksPath .githooks
```

Start the backend in the root:

```bash
.venv/bin/python scripts/dev.py start
```

The starter picks a free port and prints the matching frontend command. Run it
in a second terminal under `web/frontend/` and also set `BACKEND_URL` to the same
backend address. Example for port 8600:

```bash
cd web/frontend
BACKEND_URL=http://127.0.0.1:8600 NEXT_PUBLIC_API_BASE=http://127.0.0.1:8600 npm run dev
```

Use the port that was actually printed. With
`.venv/bin/python scripts/dev.py status` and `stop` you can check and stop your
own backend process.

Local data lives under `data/` and is not checked in. A fresh installation
contains no council data. Notes on sample data and optional credentials are in
[Local development](docs/rules/local-development.md). AI answers, email and
push need the respective service credentials.

## Choosing the right branch

| Change | Branch from and PR target | Merge |
| --- | --- | --- |
| New feature | `dev` | Squash |
| Bug fix or correction of the published documentation | `main` | Squash; `main` then flows back into `dev` |
| Release | `dev` → `main` | Merge commit |

Use a separate branch for every task. Do not include unrelated changes in your
commit.

A merged PR into `main` triggers the production deploy. Pushes to `dev` update
the preview at dev.ratslotse.de. Details are in the
[project rules](docs/rules/deployment-and-releases.md).

## Checking your changes

```bash
.venv/bin/python scripts/pruefe.py
```

The check run bundles Python and frontend tests, linters, type checks, the API
contract and changelog checks, among other things. `--liste` shows the current
selection, `--schnell` runs a shorter one. Missing tools are reported as
skipped; that does not replace a successful check.

Depending on the change, add:

- Frontend build: `npm --prefix web/frontend run build`.
- Browser tests: in `web/frontend/` with `npx playwright test`; if ports are
  taken, for example `E2E_PORT=3010 E2E_API_PORT=8012 npx playwright test`.
- Documentation: `npm --prefix docs-site ci` and
  `npm --prefix docs-site run build`.
- iOS: the tests and builds from [ios/README.md](ios/README.md).

Prove a change by running it; add a test only where a silent regression would
be expensive (see [`tests/AGENTS.md`](tests/AGENTS.md)).

The hooks run the address lint before commits and the quick check selection
before pushes. All required CI checks must pass on the current PR state before
merging.

## Preparing the pull request

Describe the problem, the change and the checks you ran. Link a related issue
if there is one. Changes to the application's behaviour need a fragment under
`changelog.d/<slug>.md`:

```markdown
---
kategorie: behoben
---

**Kurze Beschreibung der Änderung.** Erkläre, was sich für Nutzer*innen ändert.
```

The possible categories are `hinzugefuegt`, `geaendert` and `behoben`. No
headings or PR numbers in the fragment; the version cut adds the number. The
entry itself is German, because the changelog page is. Pure documentation and
repository maintenance needs no product entry.

## Language and project rules

UI texts, mails, the changelog and the technical docs under `docs-site/` are
German: concrete, understandable and without needless marketing language. Use
technical terms where they explain something, and describe limitations as
clearly as features. Code, the repository docs (`AGENTS.md`, `docs/rules/`,
`RECIPES.md`, this file) and commit-level developer notes are English. In code,
follow the conventions of the respective module.

The [project rules](AGENTS.md) and the `AGENTS.md` in the affected subdirectory
hold the technical requirements. The [recipes](RECIPES.md) help you find the
relevant files.

Credentials, private server addresses and personal test data do not belong in
the repository. Use `example.org` for example addresses.

## Collaboration and licence

The [code of conduct](CODE_OF_CONDUCT.md) applies. Security vulnerabilities are
reported via the [confidential reporting channel](SECURITY.md). Contributions
are published under the [AGPL-3.0](LICENSE).
