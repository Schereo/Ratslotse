"""The preparation page of the tools area: what is coming up in one's own
committees, session by session.

It writes no text and repeats none: it lists the sessions, says how much there
is to prepare and names the items that matter. The items themselves come from
the session (``/api/council/session/{ksinr}``), what is known about each stands
on its own page — one place per content (Tim, 27.12.2026).
"""
from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING

from council.store import CouncilStore

from . import own_committees

if TYPE_CHECKING:
    from .antworten import PreparationDate, PreparationSession, SessionPreparation

#: While no agenda is out the page shows the latest sessions instead: at most
#: this many, one per committee, found among the last ``RECENT_POOL``.
RECENT, RECENT_POOL = 4, 60
#: How many items a closed session names.
HIGHLIGHTS = 3


def build(store: CouncilStore, user: dict, today: date) -> SessionPreparation:
    found = own_committees.own_committees(store, user, today)
    own = {c["name"]: c for c in found["committees"] if c["own"]}

    def session(s: dict) -> PreparationSession | None:
        # The rules of the page itself decide what is worth preparing.
        course = store.session_course(s["ksinr"])
        if not course:
            return None
        items = [course["items"][nr] for stage in course["stages"] for cell in stage["cells"]
                 for nr in cell["items"] if nr in course["items"]]
        pages = [i for i in items if i["own_page"]]
        seat = own[s["committee"]]
        return {
            "ksinr": s["ksinr"], "committee": s["committee"], "session_date": s["session_date"],
            "session_time": (s["session_time"] or "").strip() or None,
            "location": (s["location"] or "").strip() or None,
            "office": seat["office"], "voting": seat["voting"],
            "items": len(pages), "other_items": course["public_count"] - len(pages), "closed_items": course["closed_count"],
            "highlights": [i["short_title"] for i in pages if i["important"]][:HIGHLIGHTS],
        }

    coming = [s for s in store.upcoming_sessions(limit=200, today=today) if s["committee"] in own]
    sessions = [p for s in coming if s["ksinr"] and s["n_items"] and (p := session(s))]
    dates: dict[str, PreparationDate] = {}
    for s in coming:
        if not s["n_items"]:
            dates.setdefault(s["committee"], {
                "ksinr": s["ksinr"], "committee": s["committee"], "session_date": s["session_date"],
                "session_time": (s["session_time"] or "").strip() or None})
    recent: dict[str, PreparationSession] = {}
    if not sessions:
        for s in store.recent_sessions(limit=RECENT_POOL, today=today):
            if len(recent) == RECENT:
                break
            if s["committee"] in own and s["committee"] not in recent and s["n_items"] and (p := session(s)):
                recent[s["committee"]] = p
    return {"person": found["person"], "people": found["people"],
            "sessions": sessions, "dates": list(dates.values()), "recent": list(recent.values())}
