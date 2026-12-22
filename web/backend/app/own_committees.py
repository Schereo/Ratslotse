"""The committees of the tools area: one's own first.

An account belongs to a council member: recognised by name or address, set by
an admin, or chosen by the account itself (faction staff choose whom they work
for). The committees that person sits in come first, the next session on top.
Who sits where comes from the same rows as the committee pages, the size and
the majority from the same resolution as the calculator — three places that
must not disagree.
"""
from __future__ import annotations

import re
import unicodedata
from datetime import date
from typing import TYPE_CHECKING

from fastapi import HTTPException

from council.store import CouncilStore

from . import majorities
from .committee_page import known_as, plain_name, seated

if TYPE_CHECKING:
    from .antworten import (
        AdminCouncilLink, CommitteeSession, CouncilPersonGroup, CouncilPersonOption, ToolCommittee, ToolCommittees,
    )


def _members(seats: list[dict]) -> list[dict]:
    """Everybody with a vote in the council, the mayor included."""
    return [r for r in seats if r["committee"] == majorities.RAT and r["voting"] and r["kpenr"] is not None]


def person_id(store: CouncilStore, slug: str | None) -> int:
    """What to store for a choice: the member's number, :data:`NOBODY` for
    ``None``; 404 for anybody who is not in the council."""
    if not slug:
        return NOBODY
    for r in _members(store.committee_seats()):
        if store.person_slug(plain_name(r["name"])) == slug:
            return r["kpenr"]
    raise HTTPException(status_code=404, detail="Dieses Ratsmitglied gibt es nicht.")


#: ``web_users.council_person_id``: ``NULL`` = nobody has decided, so the
#: account is recognised by name; this value = deliberately nobody.
NOBODY = 0
_TITLES = {"dr", "prof", "med"}


_UMLAUTS = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"})


def _words(text: str) -> list[str]:
    """„Dr. René Müller-Groß" → rene, mueller, gross — the way addresses are written."""
    low = unicodedata.normalize("NFC", text).lower().translate(_UMLAUTS)
    plain = unicodedata.normalize("NFKD", low).encode("ascii", "ignore").decode()
    return [w for w in re.findall("[a-z]+", plain) if w not in _TITLES]


def recognise(members: list[dict], display_name: str | None, email: str) -> dict | None:
    """The council member behind an account — only if first AND last name are
    there, in the display name or in the part of the address before the @,
    and only if exactly one member fits. A first name alone is a guess."""
    shown = _words(display_name or "")
    local = "".join(_words(email.split("@")[0]))
    fits = []
    for r in members:
        first = _words(plain_name(r["name"]))[0]
        last = _words(r["name"].split()[-1])
        by_name = first in shown and all(w in shown for w in last)
        by_address = "".join(last) in local and (first in local or first in shown)
        if by_name or by_address:
            fits.append(r)
    return fits[0] if len(fits) == 1 else None


def _linked(members: list[dict], user: dict) -> tuple[dict | None, bool]:
    """The member this account belongs to, and whether only its name said so."""
    stored = user.get("council_person_id")
    if stored is None:
        return recognise(members, user.get("display_name"), user["email"]), True
    return next((r for r in members if r["kpenr"] == stored), None), False


def admin_link(store: CouncilStore, user: dict) -> AdminCouncilLink:
    me, recognised = _linked(_members(store.committee_seats()), user)
    return {"person": store.person_slug(plain_name(me["name"])) if me else None,
            "recognised": recognised and me is not None}


def _people(store: CouncilStore, members: list[dict]) -> list[CouncilPersonGroup]:
    """The largest faction first, inside it by last name; the mayor at the end."""
    groups: dict[str, list[CouncilPersonOption]] = {}
    mayor = majorities.MAYOR_FACTION.label
    for r in members:
        name = plain_name(r["name"])
        group = mayor if majorities.is_mayor(r) else known_as(majorities.faction_for(r["faction"]))
        groups.setdefault(group, []).append({"slug": store.person_slug(name), "name": name})
    for people in groups.values():
        people.sort(key=lambda p: p["name"].split()[-1].casefold())
    return [{"name": name, "members": people} for name, people in sorted(
        groups.items(), key=lambda g: (g[0] == mayor, -len(g[1]), g[0].casefold()))]


def own_committees(store: CouncilStore, user: dict, today: date) -> ToolCommittees:
    seats = store.committee_seats()
    members = _members(seats)
    me, _ = _linked(members, user)
    upcoming: dict[str, CommitteeSession] = {}
    for s in store.upcoming_sessions(limit=200, today=today):
        upcoming.setdefault(s["committee"], {
            "ksinr": s["ksinr"], "session_date": s["session_date"],
            "session_time": s["session_time"] or None, "location": s["location"] or None})
    committees: list[ToolCommittee] = []
    for body in majorities.sizes(seats):
        seat = next((r for r in seated(body.name, body.rows) if r["kpenr"] == me["kpenr"]), None) if me else None
        committees.append({
            "key": body.key, "name": body.name, "votes": body.votes, "majority": body.majority,
            "own": seat is not None,
            "office": seat["office"] if seat else None,
            "voting": bool(seat and seat["voting"]),
            "next_session": upcoming.get(body.name)})

    def order(c: ToolCommittee) -> tuple[bool, str]:
        # The others keep the calculator's order; ``sorted`` is stable.
        session = c["next_session"]
        return (not c["own"], (session["session_date"] if session else "9999") if c["own"] else "")

    return {
        "person": store.person_slug(plain_name(me["name"])) if me else None,
        "people": _people(store, members),
        "committees": sorted(committees, key=order),
    }
