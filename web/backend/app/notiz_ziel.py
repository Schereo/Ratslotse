"""Wozu eine Notiz gehört, in Worten: Titel, Gremium, Datum.

Notizen und gemeinsame Notizen hängen an einem Tagesordnungspunkt
(``ksinr|nummer``) oder einem Beschluss (``id``). Die Kennung allein sagt
niemandem etwas — eine Einladung und die Übersicht aller Notizen nennen
deshalb den Gegenstand. Das sind öffentliche Ratsdaten; nichtöffentliche
Punkte bleiben ohne Titel.
"""
from __future__ import annotations

from council.store import CouncilStore

from .antworten import NoteTarget


def ziel(council: CouncilStore, target_kind: str, target_key: str) -> NoteTarget | None:
    try:
        if target_kind == "agenda_item":
            ksinr, nr = target_key.split("|", 1)
            p = council.agenda_item_subject(int(ksinr), nr)
        else:
            p = council.get_decision(int(target_key))
    except Exception:  # noqa: BLE001 — ohne Titel bleibt die Notiz trotzdem lesbar
        return None
    if not p or not p.get("title"):
        return None
    return {"title": p["title"], "committee": p.get("committee") or None,
            "session_date": p.get("session_date") or None}
