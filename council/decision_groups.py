"""The decision search as matters: one entry per template, not one per committee.

A template goes through a committee and then the council, and the search listed
both: 13 templates about the stadium filled 20 cards. This module says which
decisions belong together and pages over the groups — pure functions, the
queries sit in ``CouncilStore`` (``decision_group_rows``,
``matching_decision_ids``).

**What belongs together** is what ``council/matters.py`` already derived
("Grundakte": template number with all its versions, dated motions by title,
sender and date), made narrower in the three places where a reader of a list
would object:

* A **series** shares one number for a year (``matters.SERIES_RE``, monthly
  reports): only the same version of it is one matter.
* A number that **bundles** several items — the budget with the plans of the
  municipal enterprises — splits by title. Told by one session that carries
  the number under two titles.
* An **undated title without a number** ("Aktuelle Situation der
  Corona-Pandemie") is a new report every time. It stays on its own, unless a
  numbered decision with the same title is close by (``NEAR_DAYS``).

Grouping covers the whole holding once (``build``) and is kept per state of
the database; a search then only looks up which groups its hits fall into.
That is why count and paging are right, not just the page in view.
"""
from __future__ import annotations

import sqlite3
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from typing import Any, NamedTuple

from council.matters import SERIES_RE, titelkern, vorlagen_basen

Row = Mapping[str, Any] | sqlite3.Row

_VOTED = ("accepted", "rejected")
_COUNCIL = "Rat"

#: How far a decision without a number may be from a numbered one with the same
#: title and still be the same matter: 16 weeks, the way from committee to
#: council with the summer break in between. Without a limit "Umbesetzung von
#: Ausschüssen und Gremien" was one card with eight decisions from 2013 to 2025,
#: each about other people. Measured 27.12.2026: of 236 such decisions 170 lie
#: within it; the next replacement of 2013 is 119 days away.
NEAR_DAYS = 112


class Station(NamedTuple):
    """One decision, with what sorting and the line on the card need."""
    id: int
    ksinr: int
    committee: str
    session_date: str
    day: int
    position: int
    item_number: str | None
    outcome: str | None
    importance: int | None
    interest: int | None
    factions: str

    @property
    def order(self) -> tuple[int, bool, int, int]:
        """Oldest first; on an evening with both, the council came last."""
        return self.day, self.committee == _COUNCIL, self.ksinr, self.position


class Grouping(NamedTuple):
    #: Every group's stations, oldest first.
    groups: list[tuple[Station, ...]]
    #: decision id → index into ``groups``.
    group_of: dict[int, int]


@dataclass(frozen=True)
class Hit:
    """One group on the page: the station that speaks for it, then the others
    (newest first), each with whether the search itself found it."""
    lead: int
    stations: list[tuple[Station, bool]]


def _day(iso: str | None) -> int:
    try:
        return date.fromisoformat((iso or "")[:10]).toordinal()
    except ValueError:
        return 0


def _base_key(row: Row) -> str:
    """The matter a decision belongs to, or a key of its own."""
    own = f"d:{row['id']}"
    if row["kind"] == "subvote":
        return own  # listed only on request, and then one by one
    number = (row["template_number"] or "").strip()
    bases = vorlagen_basen(number)
    # Decisions of a protocol read since the last rebuild have no matter yet.
    key = row["matter_key"] or (f"v:{bases[0]}" if bases else own)
    if key.startswith("v:"):
        return f"{key}#{number or row['id']}" if SERIES_RE.search(row["title"] or "") else key
    # "t:<title>|<sender>|<date>" is one motion; without a sender the title
    # alone is what comes back every few months.
    return key if key.startswith("t:") and "|" in key else own


def _by_title_only(row: Row, key: str) -> bool:
    """In a numbered matter for its title alone — no number of its own, and no
    sender and date in the title that would make it one motion."""
    return (key.startswith("v:") and not vorlagen_basen(row["template_number"])
            and "|" not in titelkern(row["title"]))


def _title_key(title: str | None) -> str:
    return titelkern(title) or " ".join((title or "").lower().split())


def build(rows: Iterable[Row]) -> Grouping:
    """All decisions, grouped by matter; votes on amendments stay single."""
    members: dict[str, list[tuple[Station, str | None]]] = defaultdict(list)
    by_title_only: dict[str, set[int]] = defaultdict(set)
    for r in rows:
        key = _base_key(r)
        members[key].append((Station(
            r["id"], r["ksinr"], r["committee"] or "", r["session_date"] or "", _day(r["session_date"]),
            r["position"] or 0, r["item_number"], r["outcome"], r["importance"], r["interest"],
            r["factions"] or "[]"), r["title"]))
        if _by_title_only(r, key):
            by_title_only[key].add(r["id"])
    groups: list[tuple[Station, ...]] = []
    group_of: dict[int, int] = {}

    def add(stations: list[Station]) -> None:
        stations.sort(key=lambda s: s.order)
        for s in stations:
            group_of[s.id] = len(groups)
        groups.append(tuple(stations))

    for key, stations in members.items():
        if loose := by_title_only.get(key):
            firm = [s.day for s, _ in stations if s.id not in loose]
            far = {s.id for s, _ in stations if s.id in loose
                   and min((abs(s.day - day) for day in firm), default=NEAR_DAYS + 1) > NEAR_DAYS}
            for s, _ in stations:
                if s.id in far:
                    add([s])
            stations = [(s, title) for s, title in stations if s.id not in far]
        titles: dict[int, set[str]] = defaultdict(set)
        if len(stations) > 1:
            for s, title in stations:
                titles[s.ksinr].add(_title_key(title))
        if any(len(t) > 1 for t in titles.values()):
            by_title: dict[str, list[Station]] = defaultdict(list)
            for s, title in stations:
                by_title[_title_key(title)].append(s)
            for part in by_title.values():
                add(part)
        else:
            add([s for s, _ in stations])
    return Grouping(groups, group_of)


def deciding(stations: tuple[Station, ...] | list[Station]) -> Station:
    """The station that says how the matter stands: the last one — unless it
    only took note of what had been voted on before."""
    last = stations[-1]
    if last.outcome in (*_VOTED, "postponed") or (last.committee == _COUNCIL and last.outcome):
        return last
    for s in reversed(stations[:-1]):
        if s.outcome in _VOTED:
            return s
        if s.outcome == "postponed":
            break
    return last


def _sort_key(sort: str, stations: list[Station], today: int) -> tuple:
    """Same rules as ``CouncilStore.search_decisions``, over the stations that
    count. The date is that of the newest one."""
    newest = stations[-1]
    place = (newest.committee != _COUNCIL, newest.ksinr, newest.position)
    if sort == "date_asc":
        return (newest.day, *place)
    if sort == "importance":
        # Halved after two years, see search_decisions.
        best = max((s.importance / (1.0 + max(0, today - s.day) / 730.0)
                    for s in stations if s.importance is not None), default=None)
        return (best is None, -(best or 0.0), -newest.day, *place)
    if sort == "interest":
        top = max((s.interest for s in stations if s.interest is not None), default=None)
        return (top is None, -(top or 0), -newest.day, *place)
    if sort == "faction":
        # Non-empty factions first: '["…' sorts before '[]'.
        return (min(s.factions for s in stations), -newest.day, *place)
    return (-newest.day, *place)


def page(grouping: Grouping, matched: Iterable[int], *, narrowed: bool, sort: str = "date_desc",
         limit: int = 50, offset: int = 0, today: date | None = None) -> tuple[int, list[Hit]]:
    """``(number of groups, the groups of this page)`` for the decisions a
    search found.

    ``narrowed``: a filter chose among the stations (a committee, a result, a
    period). Then the card speaks for the station the filter let through — a
    list of rejections must not lead to the council's approval — and the
    others follow, marked. Words alone do not choose: whoever types "Stadion"
    means the matter, even if only the committee's text has the word.
    """
    now = (today or date.today()).toordinal()
    found: dict[int, set[int]] = defaultdict(set)
    for i in matched:
        if (group := grouping.group_of.get(i)) is not None:
            found[group].add(i)
    entries: list[tuple[tuple, int]] = []
    for g, ids in found.items():
        stations = grouping.groups[g]
        relevant = [s for s in stations if s.id in ids] if narrowed and len(ids) < len(stations) else list(stations)
        entries.append((_sort_key(sort, relevant, now), g))
    entries.sort()
    hits: list[Hit] = []
    for _, g in entries[offset:offset + limit]:
        ids, stations = found[g], grouping.groups[g]
        relevant = [s for s in stations if s.id in ids] if narrowed else list(stations)
        lead = deciding(relevant)
        rest = sorted((s for s in stations if s.id != lead.id),
                      key=lambda s: (narrowed and s.id not in ids, -s.day, s.committee != _COUNCIL, s.position))
        hits.append(Hit(lead.id, [(lead, True)] + [(s, not narrowed or s.id in ids) for s in rest]))
    return len(entries), hits
