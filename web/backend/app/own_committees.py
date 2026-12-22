"""The committees of the tools area: one's own first.

An account says once which council member it is (or works for); from then on
the committees that person sits in come first, the next session on top. Who
sits where comes from the same rows as the committee pages, the size and the
majority from the same resolution as the calculator — three places that must
not disagree.
"""
from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING

from council.store import CouncilStore

from . import majorities
from .committee_page import known_as, plain_name, seated

if TYPE_CHECKING:
    from .antworten import (
        CommitteeSession, CouncilPersonGroup, CouncilPersonOption, ToolCommittee, ToolCommittees,
    )


def _members(seats: list[dict]) -> list[dict]:
    """Everybody with a vote in the council, the mayor included."""
    return [r for r in seats if r["committee"] == majorities.RAT and r["voting"] and r["kpenr"] is not None]


def person_id(store: CouncilStore, slug: str) -> int | None:
    """The number of the council member with this slug; ``None`` for anybody else."""
    return next((r["kpenr"] for r in _members(store.committee_seats())
                 if store.person_slug(plain_name(r["name"])) == slug), None)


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


def own_committees(store: CouncilStore, chosen: int | None, today: date) -> ToolCommittees:
    seats = store.committee_seats()
    members = _members(seats)
    me = next((r for r in members if r["kpenr"] == chosen), None) if chosen is not None else None
    upcoming: dict[str, CommitteeSession] = {}
    for s in store.upcoming_sessions(limit=200, today=today):
        upcoming.setdefault(s["committee"], {
            "ksinr": s["ksinr"], "session_date": s["session_date"],
            "session_time": s["session_time"] or None, "location": s["location"] or None})
    committees: list[ToolCommittee] = []
    for body in majorities.sizes(seats):
        seat = next((r for r in seated(body.name, body.rows) if r["kpenr"] == chosen), None) if me else None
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
