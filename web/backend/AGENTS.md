# Rules for `web/backend/`

FastAPI. This layer serves **two** clients, the web frontend and the native
iOS app. Whatever silently changes shape here produces an empty page there.
General rules: [`../../AGENTS.md`](../../AGENTS.md).

## First: fetch real data

An endpoint against an empty database tells you little. Whether a query is
still fast with 8,000 decisions, whether a field really never becomes `null`,
whether the response fits on one page — only the real holdings show that:

```bash
python scripts/lokale_daten.py hol && python scripts/lokale_daten.py setz
python scripts/saat_konten.py
```

Also useful when describing a response shape: whether a field is nullable can
be **measured** on the real data instead of guessed — that is exactly how the
most recent shapes in `antworten.py` came about. More in
[`docs/rules/local-development.md`](../../docs/rules/local-development.md).

## A new endpoint is only done once the contract is right

1. Router under `app/routers/`, registered in `app/main.py` via
   `include_router`. **A second router object in the same file does not
   exist until it has its own `include_router`.**
2. **A return annotation is required**, and it must be a shape from
   `app/antworten.py` — never `-> dict`. Otherwise the contract only says
   "some object", and no client can generate anything from it. A test holds
   that; the exception list has been empty since 09/2026, and a new entry is a
   deliberate decision.
3. **Regenerate and commit along:**
   ```bash
   python scripts/openapi_schnitt.py
   cd web/frontend && npm run api:typen
   ```
   Or simply `python scripts/pruefe.py --schnell`, which reports both.

## Two traps in the response shapes

- **A missing required key is a 500**, not an empty field. Everything optional
  belongs as `NotRequired[...]`, everything nullable as `| None`. A field
  declared as `int` broke every week without an agenda.
- **Undeclared fields are silently REMOVED**, not reported. A forgotten field
  made both frontends show "0 agenda items" — and because the test fixtures on
  both sides set the field themselves, everything stayed green. That is why
  broad `SELECT *` payloads deliberately use `dict[str, Any]` instead of an
  enumeration that loses data at the next `ALTER TABLE`.

Nullable fields must end up in the contract as `type: [T, "null"]`, not as
`anyOf` with null: otherwise the Swift generator **silently drops** them.

Responses without JSON need **both** `response_class=…` and `responses=…` on
the decorator, plus the entry in the exception list of the contract test.

## Protection forgets itself silently

`Depends(require_active)` for "signed in", `require_admin` for admins,
`optional_user` for public pages with a personal extra. A new endpoint that
lacks the dependency is open — and falls through **no** generic net: there
are only endpoint-specific tests, so an accidentally open new endpoint stays
green. When creating one, decide explicitly whether it should be public, and
write the decision into the pull request.

**If the endpoint needs more than "signed in", use a PERMISSION — not a role
name.** Roles and their permissions live in `kern/roles.py`; the check is
built by `require_permission("…")`:

```python
require_tools = require_permission("council_tools")   # module constant next to the router
…
_user: dict = Depends(require_tools),
```

Admin endpoints take `Depends(require_admin)`: it also refuses a session opened
from a mail link. `require_permission("admin")` does not start.

`user["role"] == "admin"` in a router is exactly the mistake this was built
against: since 09/2026 an account carries **several** roles, and every new one
would otherwise have to be added at every check. Whoever secures a whole
section writes the guard for it. (The budget routes carried such a guard
until 12/2026; since the budget is public they stand in the public list of
`tests/test_endpunkt_schutz.py` instead.)

Locked or unconfirmed accounts get **403, not 401** — the iOS app uses that to
tell whether to send the user to sign in or to explain the account state.

## Streams and proxies

The AI question's stream must not pass through **any** `BaseHTTPMiddleware`;
that buffers it. That is why the session extension is raw ASGI. Streaming
responses carry `Cache-Control: no-cache` **and** `X-Accel-Buffering: no`.

## Real IP and rate limits

**Never read `X-Forwarded-For` yourself** — the proxy middleware sets the real
address, and a header you read yourself is a rate-limit bypass. Expensive
signed-in endpoints count per account instead of per IP, because mobile
carriers bundle many devices behind one address.

## Database

Routers go through `Depends(get_store)` / `Depends(get_council_store)`. Raw SQL
in a router exists in four justified places; new ones are not among them.
