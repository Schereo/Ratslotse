"""Reading past sessions of the Ratsinfo again.

**Why.** A session page keeps changing after the evening: the city enters the
result of every item, adds the motions handed out in the room, corrects titles.
Until 12/2026 a session was read while it was ahead and once more when its
minutes came — never again. An audit on 23.12.2026 found what that cost:

- 820 sessions of 2018–2026 had been read before the scraper kept the documents
  of an agenda item, and had none of them — about 2,800 motions, amendments and
  residents' questions that hang only there.
- 1,066 items whose result the Ratsinfo prints had no decision here, because
  the reading of the minutes left them out.

So every day the sessions read longest ago are read again (``REFRESH_LIMIT``;
once through all of them takes about two months), the texts of their new
documents are loaded, and what the minutes left out is filled in from the
printed result (``council/agenda_results.py``).

Nothing here notifies anybody: change mails and topic matches only look at
sessions ahead (``council/watcher.py``, ``scripts/check_committees.py``).

By hand, for many sessions at once: ``scripts/refresh_sessions.py``.
"""
from __future__ import annotations

from datetime import date
from typing import Any

from council import punkt_texte
from council.agenda_results import missing_decisions
from kern.stopp import Stopp

#: Sessions per day. One page a second or two: a minute and a half.
REFRESH_LIMIT = 40


def refresh(store: Any, scraper: Any, *, limit: int = REFRESH_LIMIT, today: date | None = None,
            ksinrs: list[int] | None = None, stopp: Stopp | None = None, texts: bool = True) -> dict[str, int]:
    """Read ``ksinrs`` again, or the ``limit`` past sessions read longest ago."""
    day = (today or date.today()).isoformat()
    stopp = stopp or Stopp()
    out = {"sessions": 0, "decisions": 0, "documents": 0, "texts": 0, "failed": 0, "kept": 0}
    for ksinr in ksinrs if ksinrs is not None else store.sessions_read_longest_ago(day, limit):
        if stopp.grund() is not None:
            break
        try:
            session = scraper.fetch_session(ksinr)
        except Exception as exc:  # noqa: BLE001 — one page must not end the run
            print(f"  Sitzung {ksinr}: {exc!r}", flush=True)
            out["failed"] += 1
            continue
        known = store.agenda_size(ksinr)
        if session is None or len(session.agenda_items) < known["items"] / 2:
            # An empty or cut page is no reason to throw a stored agenda away.
            store.mark_session_read(ksinr)
            out["kept"] += 1
            continue
        store.save_session(session)
        out["sessions"] += 1
        out["documents"] += max(0, store.agenda_size(ksinr)["documents"] - known["documents"])
        out["decisions"] += fill_decisions(store, ksinr)
        if texts:
            out["texts"] += punkt_texte.nachladen(store, ksinr=ksinr)["geladen"]
    return out


def fill_decisions(store: Any, ksinr: int) -> int:
    """Decisions for the items of a session with minutes that have a printed
    result but no decision. Sessions without minutes are
    ``scripts/decisions_from_agenda.py``'s business."""
    if not store.has_protocol(ksinr):
        return 0
    items, decisions = store.items_and_decisions(ksinr)
    return store.add_missing_decisions(ksinr, missing_decisions(items, decisions))
