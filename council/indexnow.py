"""IndexNow: tell search engines which council pages changed.

**Why.** Bing — and the AI searches that read its index — otherwise learns of
a new decision when it next fetches the sitemap, days later. IndexNow
(https://www.indexnow.org) takes a list of changed addresses and passes it on
to every participating search engine.

**No account.** Ownership is proven by a key file on the own host: the key
from ``INDEXNOW_KEY`` answers at ``https://ratslotse.de/<key>.txt``
(``/api/council/indexnow-key/…`` behind a rewrite in ``next.config.mjs``).
The search engine fetches that file before it believes a submission.

**Off without a key** — on dev, locally and in CI nothing is ever sent. The
key belongs in the ``.env`` of prod only: dev pages are closed to every
crawler.

**What counts as changed.** The same two events the sitemap's ``lastmod``
follows (``council/store_sitemap.py``): a protocol was read (decisions
appear) or the agenda changed. With a protocol the pages of the people it
names change too: their speeches and sessions. The mark of the last submission is kept in
``council_ingest_marks`` and only moves once the search engine accepted the
list. The very first run submits nothing and just sets the mark, and so does
a run that finds more than one request holds (a re-read of the archive, as
on 03.12.2026 with 1,207 sessions): the stock is the sitemap's job, IndexNow
is for news, and a flood is what the protocol answers with 429.

A failure never breaks the cron that called — the pages are in the sitemap
either way. It shows as a warning in the log and as a metric of the run.
"""
from __future__ import annotations

import logging
import os
import re
from urllib.parse import quote, urlsplit

import requests

from kern import features

log = logging.getLogger(__name__)

ENDPOINT = "https://api.indexnow.org/indexnow"
#: IndexNow takes at most 10,000 addresses per request; more than that in one
#: run is a backfill, not news (see above).
MAX_PER_REQUEST = 10_000
MARK = "indexnow"

#: The format the protocol asks for: 8–128 characters, letters, digits, dashes.
_KEY = re.compile(r"[A-Za-z0-9-]{8,128}")
#: What `encodeURIComponent` leaves alone beyond Python's default — the item
#: addresses must read exactly like the ones in the sitemap (lib/routes.ts).
_JS_SAFE = "!*'()"


def key() -> str:
    """The key from ``INDEXNOW_KEY``; empty (= off) when unset or malformed."""
    value = os.environ.get("INDEXNOW_KEY", "").strip()
    return value if _KEY.fullmatch(value) else ""


def _site() -> str:
    return os.environ.get("APP_BASE_URL", "https://ratslotse.de").rstrip("/")


def page_urls(change: dict, site: str) -> list[str]:
    """The public pages of one changed session, as in the sitemap."""
    ksinr = change["ksinr"]
    return [
        f"{site}/council/sitzung?ksinr={ksinr}",
        *(f"{site}/council/decision?id={i}" for i in change["decisions"]),
        *(f"{site}/council/punkt?ksinr={ksinr}&top={quote(n, safe=_JS_SAFE)}" for n in change["items"]),
    ]


def person_urls(store, since: str, site: str) -> list[str]:
    """The person pages that changed: those meant for search engines, of
    people named in a protocol read after ``since``."""
    changed = {slug for slug, at in store.person_changes().items() if at > since}
    return [f"{site}/council/person?slug={quote(s, safe=_JS_SAFE)}"
            for s in store.public_people() if s in changed] if changed else []


def submit(urls: list[str], *, site: str, key: str) -> int:
    """One request to IndexNow; returns the HTTP status (200/202 = accepted)."""
    host = urlsplit(site).netloc
    res = requests.post(
        ENDPOINT,
        json={"host": host, "key": key, "keyLocation": f"{site}/{key}.txt", "urlList": urls},
        headers={"Content-Type": "application/json; charset=utf-8"},
        timeout=20,
    )
    return res.status_code


def report(store) -> dict:
    """Submit the pages that changed since the last run. For the crons: the
    returned metrics go into ``job_runs``; never raises."""
    k = key()
    if not k:
        return {}
    try:
        return _report(store, k)
    except Exception as exc:  # noqa: BLE001 — the calling cron's work is done; this must not fail it
        log.warning("IndexNow: %s: %s", type(exc).__name__, exc)
        return {"IndexNow gemeldet": 0, "IndexNow Fehler": type(exc).__name__}


def _report(store, k: str) -> dict:
    mark = (store.ingest_marke(MARK) or {}).get("summary") or ""
    if not mark:
        store.setze_ingest_marke(MARK, 0, True, store.sitemap_newest_change())
        return {"IndexNow gemeldet": 0}
    changes = store.sitemap_changes(mark, with_items=features.an("punkt-seite"))
    site = _site()
    if not changes:
        return {"IndexNow gemeldet": 0}
    urls = [u for c in changes for u in page_urls(c, site)] + person_urls(store, mark, site)
    newest = changes[-1]["changed_at"]
    if len(urls) > MAX_PER_REQUEST:
        store.setze_ingest_marke(MARK, 0, True, newest)
        return {"IndexNow gemeldet": 0, "IndexNow übersprungen": len(urls)}
    status = submit(urls, site=site, key=k)
    if status not in (200, 202):
        # 403: key file not reachable or wrong; 422: an address is not on
        # this host; 429: too many. The mark stays, the next run retries.
        log.warning("IndexNow: Status %s für %d Adressen — nicht gemeldet", status, len(urls))
        return {"IndexNow gemeldet": 0, "IndexNow Status": status}
    store.setze_ingest_marke(MARK, len(urls), True, newest)
    return {"IndexNow gemeldet": len(urls)}
