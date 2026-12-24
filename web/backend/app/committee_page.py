"""The page of one committee: who sits in it, what it decided, when it meets.

Until 12/2026 a committee had only a list of its sessions; "who sits in the
traffic committee?" was answered nowhere without an account. The seats come
from the council information system (``council_committee_seats``, the same
rows the majority calculator uses); where that list is demonstrably wrong or
incomplete, the council's own decisions have the last word
(``council/committee_rules.py``).
"""
from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING, Literal

from council import committee_rules
from council.store import CouncilStore

from . import majorities

if TYPE_CHECKING:
    from .antworten import (
        CommitteeAdvisor, CommitteeDecision, CommitteeGroup, CommitteeOthers, CommitteePerson, CommitteeProfile,
        CommitteeSession, CommitteeTopic,
    )

#: How far back "what it decided" and "what it deals with" look.
YEARS_BACK = 2
#: One long session must not fill the list alone.
PER_SESSION = 2
DECISIONS = 5
#: Former name → today's.
RENAMED = committee_rules.RENAMED
_MAYOR_TITLES = ("Oberbürgermeisterin ", "Oberbürgermeister ")


def closed_committees(store: CouncilStore) -> list[str]:
    """Committees with members but without a session in the archive: they
    meet behind closed doors."""
    held = {c["name"] for c in store.archive_committees()}
    return sorted({r["committee"] for r in store.committee_seats()} - held)


def plain_name(name: str) -> str:
    for title in _MAYOR_TITLES:
        name = name.removeprefix(title)
    return name


def seated(name: str, rows: list[dict]) -> list[dict]:
    """The rows without what is left over from the previous term, each with
    its ``office``. A chair counts only if there is exactly one."""
    rule = committee_rules.composition_for(name)
    council = [r for r in rows if r["voting"] and r["kpenr"] is not None and not majorities.is_mayor(r)]
    if rule and name != majorities.RAT and len(council) > rule.council_seats:
        rows = [r for r in rows if committee_rules.LEFT_OVER.get((name, r["name"])) != "member"]

    def office(r: dict) -> Literal["chair", "deputy"] | None:
        role = (r["role"] or "").casefold()
        if name == majorities.RAT:
            chair = committee_rules.COUNCIL_CHAIR
            return "chair" if r["name"] == chair.name else "deputy" if r["name"] in chair.deputies else None
        if "vorsitz" not in role:
            return None
        return "deputy" if role.startswith("stellv") else "chair"

    out = [{**r, "office": office(r)} for r in rows]
    if sum(r["office"] == "chair" for r in out) > 1:
        for r in out:
            if committee_rules.LEFT_OVER.get((name, r["name"])) == "chair":
                r["office"] = None
        if sum(r["office"] == "chair" for r in out) > 1:
            for r in out:
                r["office"] = None if r["office"] == "chair" else r["office"]
    return out


def known_as(f: majorities.Faction) -> str:
    """A party is known by its short name, a group of independents is not."""
    return f.short if f.color_key else f.label


def _groups(store: CouncilStore, rows: list[dict], strengths: dict[str, int]) -> list[CommitteeGroup]:
    groups: dict[str, CommitteeGroup] = {}
    for r in rows:
        if not r["voting"] or r["kpenr"] is None:
            continue
        mayor = majorities.is_mayor(r)
        f = majorities.MAYOR_FACTION if mayor else majorities.faction_for(r["faction"])
        color, dark = majorities.colors(f)
        g = groups.setdefault(f.key, {
            "key": "mayor" if mayor else f.key, "name": known_as(f),
            "color": color, "color_dark": dark, "seats": 0, "members": []})
        name = plain_name(r["name"])
        person: CommitteePerson = {"slug": store.person_slug(name), "name": name, "role": r["office"]}
        g["seats"] += 1
        g["members"].append(person)
    rank = {"chair": 0, "deputy": 1, None: 2}
    for g in groups.values():
        g["members"].sort(key=lambda p: (rank[p["role"]], p["name"].split()[-1].casefold()))
    return sorted(groups.values(), key=lambda g: (
        g["key"] == "mayor", -g["seats"], -strengths.get(g["key"], 0), g["name"].casefold()))


def _decisions(store: CouncilStore, names: list[str], since: str) -> list[CommitteeDecision]:
    out: list[CommitteeDecision] = []
    seen: set[str] = set()
    per_session: dict[int, int] = {}
    for r in store.committee_decisions(names, since=since):
        title = store.short_title(r["title"])
        if title in seen or per_session.get(r["ksinr"], 0) >= PER_SESSION:
            continue
        seen.add(title)
        per_session[r["ksinr"]] = per_session.get(r["ksinr"], 0) + 1
        out.append({"id": r["id"], "title": title, "outcome": r["outcome"], "session_date": r["session_date"]})
    return out[:DECISIONS]


def _note(rule: committee_rules.Composition | None) -> str | None:
    if rule is None or not rule.conditional:
        return None
    who = " und ".join(label for label, _ in rule.conditional)
    return f"{rule.conditional_when} stimmen außerdem {who} mit."


def committee_detail(store: CouncilStore, name: str, today: date) -> CommitteeProfile | None:
    """``None`` for a committee we neither have sessions nor members of."""
    seats = store.committee_seats()
    rows = [r for r in seats if r["committee"] == name]
    if not rows and name not in {c["name"] for c in store.archive_committees()}:
        return None
    rows = seated(name, rows)
    strengths: dict[str, int] = {}
    for r in seats:
        if r["committee"] == majorities.RAT and r["voting"] and not majorities.is_mayor(r):
            key = majorities.faction_for(r["faction"]).key
            strengths[key] = strengths.get(key, 0) + 1
    groups = _groups(store, rows, strengths)
    rule = committee_rules.composition_for(name) if rows else None
    others: list[CommitteeOthers] = [{"label": label, "seats": n} for label, n in rule.others] if rule else []
    former = next((old for old, new in RENAMED.items() if new == name), None)
    names = [name, former] if former else [name]
    since = today.replace(year=today.year - YEARS_BACK, day=min(today.day, 28)).isoformat()
    upcoming = next((s for s in store.upcoming_sessions(limit=200, today=today) if s["committee"] == name), None)
    kgrnr = next((r["kgrnr"] for r in rows if r["kgrnr"]), None)
    next_session: CommitteeSession | None = {
        "ksinr": upcoming["ksinr"], "session_date": upcoming["session_date"],
        "session_time": upcoming["session_time"] or None, "location": upcoming["location"] or None,
    } if upcoming else None
    advisory: list[CommitteeAdvisor] = [
        {"slug": store.person_slug(r["name"]), "name": r["name"],
         "faction": known_as(majorities.faction_for(r["faction"])) if r["faction"] else None}
        for r in rows if not r["voting"] and r["kpenr"] is not None]
    topics: list[CommitteeTopic] = [
        {"slug": t["slug"], "name": t["name"], "sessions": t["sessions"]}
        for t in store.committee_topics(names, since=since)]
    in_council = sum(g["seats"] for g in groups if g["key"] != "mayor")
    return {
        "name": name,
        "votes": sum(g["seats"] for g in groups) + sum(o["seats"] for o in others),
        "council_seats": in_council,
        "groups": groups,
        "advisory": advisory,
        "others": others,
        "note": _note(rule),
        "next_session": next_session,
        "decisions": _decisions(store, names, since),
        "topics": topics,
        "former_name": former,
        "later_name": RENAMED.get(name),
        "source_url": (majorities.RIS_GREMIUM.format(kgrnr=kgrnr) if kgrnr else majorities.RIS_GREMIEN) if rows else None,
        "as_of": max((r["fetched_at"] for r in rows if r["fetched_at"]), default=None),
    }
