"""Wozu eine Notiz gehört, in Worten: Titel, Gremium, Datum.

Notizen und gemeinsame Notizen hängen an einem Tagesordnungspunkt
(``ksinr|nummer``) oder einem Beschluss (``id``). Die Kennung allein sagt
niemandem etwas — eine Einladung und die Übersicht aller Notizen nennen
deshalb den Gegenstand. Das sind öffentliche Ratsdaten; nichtöffentliche
Punkte bleiben ohne Titel.
"""
from __future__ import annotations

from council import course
from council.item_place import GONE, follow_notes, identities, place_of
from council.store import CouncilStore
from kern.store import Store

from .antworten import NoteTarget


def place(store: Store, council: CouncilStore, target_kind: str, target_key: str,
          title: str | None) -> tuple[str, dict | None]:
    """Where a note belongs that was written under ``title``, and what makes
    its item recognisable later. Without a title, or when no item carries it,
    the number counts. The notes of the session are in their place then."""
    if target_kind != "agenda_item":
        return target_key, None
    ksinr, nr = target_key.split("|", 1)
    follow_notes(store, council, int(ksinr))
    agenda = identities(council.agenda_items(int(ksinr)))
    # Whitespace collapsed first: `strip_result` runs a pattern over it that
    # takes cubic time on a long run of blanks, and this text is a client's.
    if title := " ".join((title or "").split()):
        flat = {n: {**i, "title": " ".join(i["title"].split())} for n, i in agenda.items()}
        nr = place_of(nr, title, "", flat) or nr
    return f"{ksinr}|{nr}", agenda.get(nr)


def _short(council: CouncilStore, title: str | None) -> str:
    """The title as the page of the item shows it — without „ - Beschluss“,
    the applicant and the result the council information system appends."""
    t = course.strip_result(title)
    return council.short_title(course.strip_applicant(t)) or t


def _gone(council: CouncilStore, target_key: str, title: str) -> NoteTarget:
    s = council.get_session(int(target_key.split("|", 1)[0])) or {}
    return {"title": _short(council, title), "committee": s.get("committee"),
            "session_date": s.get("session_date"), "gone": True}


def ziel(council: CouncilStore, target_kind: str, target_key: str, title: str = "") -> NoteTarget | None:
    """``title``: what the item was called, for one that is gone: its number
    went to another item (``GONE``) or stands on no agenda any more."""
    if GONE in target_key:
        return _gone(council, target_key, title)
    target_key = target_key.partition(" (")[0]
    try:
        if target_kind == "agenda_item":
            ksinr, nr = target_key.split("|", 1)
            p = council.agenda_item_subject(int(ksinr), nr)
        else:
            p = council.get_decision(int(target_key))
    except Exception:  # noqa: BLE001 — ohne Titel bleibt die Notiz trotzdem lesbar
        return None
    if not p or not p.get("title"):
        return _gone(council, target_key, title) if target_kind == "agenda_item" and title else None
    return {"title": _short(council, p["title"]), "committee": p.get("committee") or None,
            "session_date": p.get("session_date") or None}
