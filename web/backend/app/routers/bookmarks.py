"""Persönliche Merkliste für Sitzungen, Tagesordnungspunkte und Beschlüsse."""
from __future__ import annotations

import re
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel

from council import bookmarks as bookmark_logic
from council.store import CouncilStore
from kern.store import Store

from ..antworten import BookmarkEntry, BookmarkList
from ..clients import client_kind
from ..deps import get_council_store, get_store, require_active

router = APIRouter(prefix="/api/bookmarks", tags=["bookmarks"])


class BookmarkIn(BaseModel):
    kind: Literal["session", "agenda_item", "decision"]
    ksinr: int | None = None
    item_number: str | None = None
    decision_id: int | None = None
    #: Bookmark an agenda item and ask for its result in the same call (the
    #: bell on the item page). Only turns the hint on; ``None`` leaves it alone.
    notify_result: bool | None = None


class BookmarkNotificationIn(BaseModel):
    notify_result: bool


def _subtitle(session: dict | None, item_number: str | None = None) -> str:
    if not session:
        return ""
    bits = [session.get("committee") or "", session.get("session_date") or ""]
    if item_number:
        bits.append(str(item_number))
    return " · ".join(x for x in bits if x)


def _existing_agenda_bookmark(rows: list[dict], ksinr: int, item: dict, items: list[dict]) -> dict | None:
    """Denselben TOP trotz geänderter Nummer wiedererkennen.

    Two items with different templates are never the same, whatever their title
    ("Annahme von Zuwendungen durch den Rat" stands on an agenda twice); without
    a template, title and number decide. "DZT 1" is not "Ö 1".

    The number alone only counts while the remembered item stands nowhere else
    on the agenda (``items``): after a new item moved everything down by one,
    "Ö 6" is the neighbour of what was remembered as "Ö 6"."""
    def prefix(nr: str | None) -> str:
        return re.sub(r"[\d.\s]", "", str(nr or "")).upper()

    for row in rows:
        if row.get("kind") not in ("agenda_item", "decision") or row.get("ksinr") != ksinr:
            continue
        if item.get("kvonr") and row.get("kvonr") == item["kvonr"]:
            return row
        if item.get("template_number") and row.get("template_number") == item["template_number"]:
            return row
        if item.get("template_number") and row.get("template_number") \
                and not bookmark_logic.same_template(item["template_number"], row["template_number"]):
            continue
        if bookmark_logic.normalized_title(row.get("title")) == bookmark_logic.normalized_title(item.get("title")):
            return row
        if bookmark_logic.top_number(row.get("item_number")) == bookmark_logic.top_number(item.get("item_number")) \
                and prefix(row.get("item_number")) == prefix(item.get("item_number")) \
                and bookmark_logic.find_agenda_item(row, items) is item:
            return row
    return None


@router.get("")
def list_bookmarks(user: dict = Depends(require_active),
                   ratslotse: Store = Depends(get_store),
                   council: CouncilStore = Depends(get_council_store)) -> BookmarkList:
    out = []
    for row in ratslotse.get_bookmarks(user["id"]):
        # Gemerkte Wahl-Kandidaturen liegen in derselben Tabelle, gehören aber
        # nicht in die Ratsliste: Sie haben weder Sitzung noch Vorlage, und
        # `enrich_bookmark` machte aus ihnen eine leere Zeile. Sie stehen auf
        # der Wahlabend-Seite (`/api/wahlabend/beobachtet`).
        if row.get("kind") == "candidate":
            continue
        entry = bookmark_logic.enrich_bookmark(row, council)
        # Alte Oberpunkt-Merker bleiben sichtbar, lösen aber keine irreführende
        # Ergebnis-Meldung mehr aus. Gelöscht wird nichts ohne Zutun des Kontos.
        if entry.get("is_group") and row.get("notify_result"):
            ratslotse.set_bookmark_result_notification(user["id"], row["id"], False)
            entry["notify_result"] = False
        out.append(entry)
        item, decision = entry.get("agenda_item"), entry.get("decision")
        # Erkannte Nummernverschiebungen und nachträglich entstandene
        # Beschluss-IDs gleich in den Snapshot übernehmen.
        if item or decision:
            ratslotse.update_bookmark_snapshot(
                row["id"],
                item_number=(item or decision or {}).get("item_number"),
                decision_id=(decision or {}).get("id"),
                kvonr=(item or decision or {}).get("kvonr"),
                template_number=(item or decision or {}).get("template_number") or row.get("template_number") or "",
                title=(item or decision or {}).get("title") or row.get("title") or "",
                subtitle=_subtitle(entry.get("session"), (item or decision or {}).get("item_number")),
            )
    return {"bookmarks": out}


def _switch_result_hint(store: Store, owner_id: int, row: dict, enabled: bool, client: str) -> dict:
    """Set the hint for the result and count it when it really goes on — not
    when a second tap says the same thing again, and not twice for on, off and
    on again (measurement ``bescheid``)."""
    updated = store.set_bookmark_result_notification(owner_id, row["id"], enabled) or row
    if enabled and not row.get("notify_result"):
        store.record_activity(owner_id, "result_hint", client)
    elif not enabled and row.get("notify_result"):
        store.take_back_activity(owner_id, "result_hint")
    return updated


@router.post("", status_code=status.HTTP_201_CREATED)
def create_bookmark(payload: BookmarkIn,
                    request: Request,
                    user: dict = Depends(require_active),
                    ratslotse: Store = Depends(get_store),
                    council: CouncilStore = Depends(get_council_store)) -> BookmarkEntry:
    owner_id = user["id"]

    if payload.kind == "session":
        if payload.ksinr is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Sitzung fehlt.")
        session = council.get_session(payload.ksinr)
        if not session:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Sitzung nicht gefunden.")
        row = ratslotse.add_bookmark(
            owner_id, kind="session", target_key=f"session:{payload.ksinr}",
            ksinr=payload.ksinr, title=session["committee"], subtitle=_subtitle(session),
        )

    elif payload.kind == "agenda_item":
        if payload.ksinr is None or not (payload.item_number or "").strip():
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Tagesordnungspunkt fehlt.")
        session = council.get_session(payload.ksinr)
        items = council.agenda_items(payload.ksinr)
        item = next((i for i in items
                     if i["item_number"] == payload.item_number), None)
        if not session or not item:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Tagesordnungspunkt nicht gefunden.")
        if not item.get("is_public"):
            raise HTTPException(status.HTTP_400_BAD_REQUEST,
                                "Nichtöffentliche Tagesordnungspunkte können nicht gemerkt werden.")
        if bookmark_logic.has_numbered_children(item, items):
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                "Dieser Oberpunkt fasst mehrere Unterpunkte zusammen. "
                "Bitte merke einen konkreten Unterpunkt.",
            )
        existing = _existing_agenda_bookmark(ratslotse.get_bookmarks(owner_id), payload.ksinr, item, items)
        if existing:
            entry = bookmark_logic.enrich_bookmark(existing, council)
            if payload.notify_result and existing["kind"] == "agenda_item" and not entry.get("decision"):
                entry = bookmark_logic.enrich_bookmark(
                    _switch_result_hint(ratslotse, owner_id, existing, True, client_kind(request)), council)
            return entry
        identity = item.get("kvonr") or item["item_number"]
        target_key = f"agenda_item:{payload.ksinr}:{identity}"
        if any(r["target_key"] == target_key for r in ratslotse.get_bookmarks(owner_id)):
            # Remembered under this number before the agenda moved: that entry
            # stays with its item, this one gets a key of its own.
            target_key += f":{bookmark_logic.normalized_title(item['title'])}"
        row = ratslotse.add_bookmark(
            owner_id, kind="agenda_item", target_key=target_key,
            ksinr=payload.ksinr, item_number=item["item_number"], kvonr=item.get("kvonr"),
            template_number=item.get("template_number") or "", title=item["title"],
            subtitle=_subtitle(session, item["item_number"]),
        )
        if payload.notify_result and not bookmark_logic.enrich_bookmark(row, council).get("decision"):
            row = _switch_result_hint(ratslotse, owner_id, row, True, client_kind(request))

    else:
        if payload.decision_id is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Beschluss fehlt.")
        decision = council.get_decision(payload.decision_id)
        if not decision:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Beschluss nicht gefunden.")
        # Ein früher gemerkter TOP ist inzwischen genau dieser Beschluss: kein
        # zweiter Eintrag, sondern denselben weiterverwenden.
        for existing in ratslotse.get_bookmarks(owner_id):
            resolved = bookmark_logic.resolve_bookmark(existing, council).get("decision")
            if resolved and resolved.get("id") == decision.get("id"):
                return bookmark_logic.enrich_bookmark(existing, council)
        session = council.get_session(decision["ksinr"])
        stable = bookmark_logic.top_number(decision.get("item_number")) or str(decision["id"])
        row = ratslotse.add_bookmark(
            owner_id, kind="decision",
            target_key=f"decision:{decision['ksinr']}:{stable}",
            ksinr=decision["ksinr"], item_number=decision.get("item_number"),
            decision_id=decision["id"], kvonr=decision.get("kvonr"),
            template_number=decision.get("template_number") or "",
            title=decision.get("title") or "Beschluss",
            subtitle=_subtitle(session, decision.get("item_number")),
        )

    # Erst hier, nach dem erfolgreichen Anlegen. Vor der Prüfung gezählt,
    # tickte der Zähler auch bei einem 404 auf einen erfundenen Beschluss —
    # gemessen, nicht vermutet. Am 08.09.2026 stammten alle 18 Lesezeichen aus
    # einem einzigen (dem eigenen) Konto; ob das an der Funktion liegt oder
    # daran, dass sie niemand findet, lässt sich ohne Zähler nicht fragen.
    ratslotse.record_activity(owner_id, "bookmark", client_kind(request))
    return bookmark_logic.enrich_bookmark(row, council)


@router.put("/{bookmark_id}/notification")
def set_notification(bookmark_id: int, payload: BookmarkNotificationIn,
                     request: Request,
                     user: dict = Depends(require_active),
                     ratslotse: Store = Depends(get_store),
                     council: CouncilStore = Depends(get_council_store)) -> BookmarkEntry:
    row = ratslotse.get_bookmark_for_owner(user["id"], bookmark_id)
    if not row:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Merkeintrag nicht gefunden.")
    if row["kind"] != "agenda_item":
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            "Ergebnis-Hinweise gibt es nur für Tagesordnungspunkte.")
    entry = bookmark_logic.enrich_bookmark(row, council)
    if payload.notify_result and entry.get("is_group"):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Dieser Oberpunkt hat kein eigenes Ergebnis. Bitte merke einen konkreten Unterpunkt.",
        )
    if payload.notify_result and entry.get("decision"):
        raise HTTPException(status.HTTP_409_CONFLICT, "Das Ergebnis liegt bereits vor.")
    updated = _switch_result_hint(ratslotse, user["id"], row, payload.notify_result, client_kind(request))
    return bookmark_logic.enrich_bookmark(updated, council)


@router.delete("/{bookmark_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_bookmark(bookmark_id: int, user: dict = Depends(require_active),
                    ratslotse: Store = Depends(get_store)) -> None:
    row = ratslotse.get_bookmark_for_owner(user["id"], bookmark_id)
    if not ratslotse.delete_bookmark(user["id"], bookmark_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Merkeintrag nicht gefunden.")
    if row and row["notify_result"] and not row["result_notified_at"]:
        ratslotse.take_back_activity(user["id"], "result_hint")  # the hint goes with it
