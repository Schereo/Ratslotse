"""Der Rückblick auf Ergänzungen seit dem letzten sichtbaren Besuch."""
import re
from collections import Counter
from datetime import datetime, UTC
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from council import topic_page
from council.city_topics import bild_key
from council.store import CouncilStore
from kern.store import Store
from ..antworten import TodayTopicHit, TodayTopicHits, TodayUpdates, VisitWindow
from ..deps import get_council_store, get_store, require_active
from .topics import new_topic_decisions

router = APIRouter(prefix="/api/today", tags=["today"])

#: So viele Einträge trägt die erste Seite des Rückblicks: die vier, die er
#: höchstens zeigt, und einer mehr (`components/today/review-list.tsx`).
FIRST_PAGE_LIMIT = 5

#: The short titles are written for search engines and all name the city.
_CITY_PREFIX = re.compile(r"^Oldenburg\s*[:–-]\s+")

UpdateKind = Literal["protocol", "agenda", "agenda_change"]


def _window(store: Store, user_id: int, since: datetime | None, until: datetime | None) -> dict:
    """Das Besuchsfenster — oder das vom Client genannte.

    Folgeseiten und Markierungen bleiben im Fenster, das der Client zeigt,
    selbst wenn ein zweites Gerät inzwischen einen neuen Besuch begonnen hat.
    """
    window = store.visit_window(user_id)
    if (since is None) != (until is None):
        raise HTTPException(422, "Der Zeitraum braucht Anfang und Ende.")
    if since is not None and until is not None:
        if since.tzinfo is None or until.tzinfo is None or since >= until:
            raise HTTPException(422, "Ungültiger Zeitraum.")
        window["since"] = since.astimezone(UTC).isoformat().replace("+00:00", "Z")
        window["until"] = until.astimezone(UTC).isoformat().replace("+00:00", "Z")
    return window


def _first_page(window: dict, user_id: int, store: Store, council: CouncilStore) -> TodayUpdates:
    return TodayUpdates(**window, **council.updates_since(
        window["since"], window["until"], 0, FIRST_PAGE_LIMIT, None, None,
        seen=store.seen_updates(user_id)))


@router.post("/visit")
def visit(user: dict = Depends(require_active), store: Store = Depends(get_store)) -> VisitWindow:
    store.record_visit(user["id"])
    return VisitWindow(**store.visit_window(user["id"]))


@router.post("/visit/updates")
def visit_with_updates(
    user: dict = Depends(require_active),
    store: Store = Depends(get_store),
    council: CouncilStore = Depends(get_council_store),
) -> TodayUpdates:
    """Besuch aufzeichnen und gleich die erste Seite des Rückblicks liefern.

    Dasselbe wie ``POST /visit`` und danach ``GET /updates``, nur in EINEM
    Aufruf: Der Rückblick auf „Heute" wartete sonst eine ganze Netzlaufzeit auf
    den POST, bevor er überhaupt fragen konnte. Die Reihenfolge bleibt dieselbe
    — erst aufzeichnen (das setzt beim ersten Aufruf eines neuen Besuchs
    ``visit_previous_at``), dann das Fenster lesen.

    Ein eigener Pfad statt eines Schalters an ``/visit``: Den einfachen POST
    schickt die Hülle auf jeder Seite und alle fünf Minuten, und nur dieser hier
    braucht die Rats-Datenbank.
    """
    store.record_visit(user["id"])
    return _first_page(store.visit_window(user["id"]), user["id"], store, council)


@router.get("/updates")
def updates(
    offset: int = Query(0, ge=0),
    limit: int = Query(FIRST_PAGE_LIMIT, ge=1, le=50),
    since: datetime | None = None,
    until: datetime | None = None,
    kind: UpdateKind | None = None,
    committee: str | None = Query(None, max_length=300),
    user: dict = Depends(require_active),
    store: Store = Depends(get_store),
    council: CouncilStore = Depends(get_council_store),
) -> TodayUpdates:
    window = _window(store, user["id"], since, until)
    return TodayUpdates(**window, **council.updates_since(
        window["since"], window["until"], offset, limit, kind, committee,
        seen=store.seen_updates(user["id"])))


class SeenIn(BaseModel):
    """Was im Rückblick als gesehen gelten soll.

    Mit ``ids`` genau diese Einträge, sonst alle des Fensters — eingeschränkt
    auf ``kind`` und ``committee``, wenn gesetzt (eine Gremiengruppe).
    """
    since: datetime
    until: datetime
    ids: list[str] | None = Field(None, max_length=200)
    kind: UpdateKind | None = None
    committee: str | None = Field(None, max_length=300)


@router.post("/updates/seen")
def mark_seen(
    body: SeenIn,
    user: dict = Depends(require_active),
    store: Store = Depends(get_store),
    council: CouncilStore = Depends(get_council_store),
) -> TodayUpdates:
    """Einträge aus dem Rückblick wegklicken; Antwort: die neue erste Seite.

    Welche Einträge es gibt und wann sie eingegangen sind, liest der Server
    selbst aus dem Fenster — eine Kennung, die dort nicht vorkommt, bleibt
    folgenlos. Der Eingang wird mitgemerkt, damit eine spätere
    Tagesordnungsänderung derselben Sitzung wieder erscheint.
    """
    window = _window(store, user["id"], body.since, body.until)
    rows = council.updates_since(window["since"], window["until"], 0, None,
                                 body.kind, body.committee)["items"]
    if body.ids is not None:
        wanted = set(body.ids)
        rows = [row for row in rows if row["id"] in wanted]
    store.mark_updates_seen(user["id"], [(row["id"], row["arrived"]) for row in rows],
                            before=store.visit_window(user["id"])["since"])
    return _first_page(window, user["id"], store, council)


@router.delete("/updates/seen")
def unmark_seen(
    since: datetime,
    until: datetime,
    user: dict = Depends(require_active),
    store: Store = Depends(get_store),
    council: CouncilStore = Depends(get_council_store),
) -> TodayUpdates:
    """Alles, was in diesem Fenster weggeklickt wurde, wieder einblenden."""
    window = _window(store, user["id"], since, until)
    rows = council.updates_since(window["since"], window["until"], 0, None)["items"]
    store.unmark_updates_seen(user["id"], [row["id"] for row in rows])
    return _first_page(window, user["id"], store, council)


@router.get("/topic-hits")
def topic_hits(
    offset: int = Query(0, ge=0),
    limit: int = Query(FIRST_PAGE_LIMIT, ge=1, le=50),
    user: dict = Depends(require_active),
    store: Store = Depends(get_store),
    council: CouncilStore = Depends(get_council_store),
) -> TodayTopicHits:
    """New hits for the account's own topics, for the review.

    The same decisions the menu counts (``GET /topics/unread-count``):
    everything since the last look at the topics overview. A matter the
    committee and the council both dealt with is one row. Reading them here
    changes nothing; opening one marks its decisions read
    (``POST /topics/decisions/{id}/seen``), as on the topic cards.
    """
    names = {t.id: t.name for t in store.get_topics(user["id"])}
    new = new_topic_decisions(store, council, user["id"])
    topics_of = {d["id"]: topics for d, topics in new}
    by_id = {d["id"]: d for d, _ in new}
    matters = topic_page.matters(list(by_id.values()), council.matter_by_decision(list(by_id)))
    page = matters[offset:offset + limit]
    short = council.search_titles([m["decision_ids"][-1] for m in page])
    hits: list[TodayTopicHit] = []
    for m in page:
        last = by_id[m["decision_ids"][-1]]
        topics = sorted({t for i in m["decision_ids"] for t in topics_of[i]}, key=lambda t: names[t])
        hits.append(TodayTopicHit(
            id=last["id"], decision_ids=m["decision_ids"],
            title=_CITY_PREFIX.sub("", short.get(last["id"], "")) or m["title"],
            committee=last["committee"], session_date=last["session_date"], outcome=last.get("outcome"),
            policy_field=last.get("policy_field"),
            image_key=next((key for t in topics if (key := bild_key(names[t]))), None),
            topics=[{"id": t, "name": names[t]} for t in topics],
        ))
    return TodayTopicHits(
        total=len(new),
        matter_count=len(matters),
        topic_count=len(names),
        topics=[{"id": t, "name": names[t]}
                for t, _ in Counter(t for topics in topics_of.values() for t in topics).most_common()],
        hits=hits,
    )
