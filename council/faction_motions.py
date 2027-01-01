"""Who moved what: the motions of the factions, read from the agendas.

The Ratsinfo names the mover and the day of a motion in the title of its agenda
item: "Winterquartier für obdachlose Menschen … (Gruppe Zukunft Oldenburg vom
16.11.2026) - Beschlussantrag". That is the only place that knows a motion
**before** it has minutes, and it names the mover in the city's own words. The
page "Parteien" lives on it (``web/backend/app/faction_overview.py``).

**Why not from the decisions.** ``council_decisions.factions`` comes from the
minutes, which appear weeks later: seven weeks into the new council it held one
motion where the agendas held twenty (22.12.2026). And it counts rows — a
motion that goes through two committees and the council was three "Anträge" on
the old page.

**What counts as one motion.** Every item of the same matter
(``council_matter_items``) with the same mover and day, no matter how many
bodies it passes. Items without a matter are grouped by the core of their title.

**What does not count:** motions of advisory members and of the administration.
A motion of a single council member counts for the faction the caller names for
that person — or for nobody, if it names none.
"""
from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import Any

from council.agenda_results import RESULT_SUFFIX, outcome_of
from council.matters import titelkern, top_nummer
from council.parties import parties_in_text

_MONTHS = ("januar", "februar", "märz", "april", "mai", "juni", "juli", "august",
           "september", "oktober", "november", "dezember")
#: "17.03.2026", "17. 3.2026", "6. Oktober 2022" and the typo "05.112025".
#: Some titles of 2023 write the year with two digits ("vom 22.05.23").
_DAY = r"(\d{1,2})\.\s?(?:(\d{1,2})\.?\s?|(" + "|".join(_MONTHS) + r")\s+)(20\d{2}|\d{2}(?!\d))"
#: "… (CDU-Fraktion vom 19.11.2026)": the mover in brackets. The closing
#: bracket is missing now and then ("(CDU-Fraktion vom 03.12.2021 - Beschluss").
_IN_BRACKETS = re.compile(r"\(\s*([^()]*?)\s*\bvom\s+" + _DAY, re.IGNORECASE)
#: "Antrag FDP-Fraktion vom 12.11.2026: Ehemaliger Fliegerhorst …"
_IN_FRONT = re.compile(r"^\s*\w*antrag\s+(?:der\s+|des\s+)?([^:()]*?)\s*\bvom\s+" + _DAY + r"\s*:\s*",
                       re.IGNORECASE)
#: What the body is asked to do, behind a dash at the end of the title.
_TASK = re.compile(r"\s+[-–]\s*(?:Beschlussantrag|Berichtsantrag|Antrag|Bericht|Beschluss|"
                   r"Feststellungsbeschluss|mündlicher Bericht|Sachstand)\b[^-–]*$", re.IGNORECASE)
_PERSON = re.compile(r"\bRats(?:herrn?|frau|mitglied)\s+((?:Dr\.\s+|Prof\.\s+)*[A-ZÄÖÜ][\wäöüß-]+"
                     r"(?:\s+[A-ZÄÖÜ][\wäöüß-]+)*)")

#: The Freie Wähler until 2016, not the group "Für Oldenburg" of 2024
#: (``council/parties.py: _NON_PARTY``).
_OTHER_GROUP = re.compile(r"Bürger\s+für\s+Oldenburg", re.IGNORECASE)

#: What the minutes call an amendment. Not in here, though they name a faction
#: as well: "Einzelabstimmung über Position 85 der Änderungsliste … auf Antrag der
#: CDU" (only asks for a separate vote), "Abstimmung über Beschlussvorschlag 1"
#: (the stadium: the proposal itself), motions to adjourn or refer.
_AMENDMENT = re.compile(r"\s*(?:Gemeinsamer?\s+|Modifizierter\s+|Übrige Bestandteile der (?:gemeinsamen )?)?"
                        r"(?:Änderungs|Ergänzungs)(antr[aä]g|liste)", re.IGNORECASE)
#: "Änderungsantrag der Gruppe …: Punkt 3 (…)": one amendment, voted on in parts.
_PART = re.compile(r":\s*Punkt\s+\d+\b.*$", re.IGNORECASE)


#: A faction swaps its own people in a committee. The council always follows, so
#: these say nothing about whose motions get through.
_OWN_SEATS = re.compile(r"\b(?:ausschuss)?(?:um|neu)besetzung(?:en)?\b|\bneuentsendung\b|\bgrundmandat",
                        re.IGNORECASE)


@dataclass(frozen=True)
class Mover:
    """What a title says about the motion: subject, movers, day."""
    subject: str
    movers: tuple[str, ...]
    day: str


@dataclass
class Station:
    ksinr: int
    committee: str
    day: str
    item_number: str
    #: ``council_decisions.outcome`` values; ``None`` until somebody recorded one.
    outcome: str | None = None
    #: True while the outcome comes from the video, not from the minutes.
    preliminary: bool = False


@dataclass
class Motion:
    title: str
    movers: tuple[str, ...]
    day: str
    matter_id: int | None
    stations: list[Station] = field(default_factory=list)


#: Whom a single council member's motion counts for: ``(surname, day) -> label``.
FactionOf = Callable[[str, str], "str | None"]


def _nobody(_surname: str, _day: str) -> None:
    return None


def surname(name: str) -> str:
    return name.split()[-1].lower() if name.strip() else ""


def faction_lookup(rows: Iterable[tuple[str, str | None, str]]) -> FactionOf:
    """``rows`` say under which label a council member sat on which day
    ``(name, label, day)``. Somebody who changed sides counts for the faction of
    the day; a surname two members with different labels share counts for nobody."""
    seen: dict[str, dict[str, set[str | None]]] = {}
    for name, label, day in rows:
        seen.setdefault(surname(name), {}).setdefault(day[:10], set()).add(label)

    def lookup(who: str, day: str) -> str | None:
        days = seen.get(who, {})
        before = [d for d in days if d <= day]
        if not days:
            return None
        labels = days[max(before) if before else min(days)]
        return next(iter(labels)) if len(labels) == 1 else None
    return lookup


def _iso(m: re.Match[str], at: int) -> str | None:
    day, month, word, year = m.group(at), m.group(at + 1), m.group(at + 2), m.group(at + 3)
    n = int(month) if month else _MONTHS.index(word.lower()) + 1
    if not 1 <= n <= 12 or not 1 <= int(day) <= 31:
        return None
    return f"{year if len(year) == 4 else '20' + year}-{n:02d}-{int(day):02d}"


def read_title(title: str, faction_of: FactionOf = _nobody) -> Mover | None:
    """The motion behind an agenda title, or ``None`` if the title names none.

    ``faction_of``: see :func:`faction_lookup`."""
    text = RESULT_SUFFIX.sub("", " ".join((title or "").split()))
    front = _IN_FRONT.match(text)
    if front:
        who, day, subject = front.group(1), _iso(front, 2), text[front.end():]
    else:
        # The last bracket: "… (Bebauungsplan M-789) (SPD-Fraktion vom …)".
        found = list(_IN_BRACKETS.finditer(text))
        if not found or not found[-1].start():
            return None
        m = found[-1]
        who, day, subject = m.group(1), _iso(m, 2), text[:m.start()]
    if day is None or who.lower().startswith(("beratend", "verwaltung")):
        return None
    movers = parties_in_text(_OTHER_GROUP.sub("", who))
    if not movers:
        labels = (faction_of(surname(p), day) for p in _PERSON.findall(who))
        movers = list(dict.fromkeys(label for label in labels if label))
    subject = _TASK.sub("", subject).strip(" -–:")
    if not movers or not subject:
        return None
    return Mover(subject, tuple(movers), day)


def _plain(title: str) -> str:
    """The words alone: committees set quotes, dashes and line breaks
    ("Digitalisie-rung") differently."""
    return " ".join(re.findall(r"\w+", re.sub(r"(?<=\w)-(?=[a-zäöüß])", "", title).lower()))


def _station_order(s: Station) -> tuple[str, bool]:
    # On a day with both, the council meets after its committee.
    return s.day, s.committee == "Rat"


def collect(items: Iterable[dict[str, Any]], *, day_from: str, day_to: str,
            faction_of: FactionOf = _nobody) -> list[Motion]:
    """The motions dated within the window, newest first. ``items`` are rows of
    :meth:`CouncilStore.motion_agenda`."""
    found: dict[tuple[Any, ...], Motion] = {}
    for r in items:
        t = read_title(r["title"], faction_of)
        if t is None or not day_from <= t.day <= day_to:
            continue
        same = r["matter_id"] if r["matter_id"] is not None else titelkern(r["title"]) or r["title"]
        motion = found.setdefault((same, t.day, t.movers),
                                  Motion(t.subject, t.movers, t.day, r["matter_id"]))
        printed = RESULT_SUFFIX.search(r["title"] or "")
        motion.stations.append(Station(
            int(r["ksinr"]), r["committee"], r["session_date"], r["item_number"],
            outcome_of(printed.group("result")) if printed else None))
    # A motion without a template often gets one file per session: the same
    # movers, day and subject are the same motion all the same.
    merged: dict[tuple[Any, ...], Motion] = {}
    for m in found.values():
        first = merged.setdefault((m.day, m.movers, _plain(m.title)), m)
        if first is not m:
            first.stations += m.stations
            first.matter_id = m.matter_id if first.matter_id is None else first.matter_id
    for m in merged.values():
        m.stations.sort(key=_station_order)
    return sorted(merged.values(), key=lambda m: (m.day, m.title), reverse=True)


def add_outcomes(motions: list[Motion], recorded: Iterable[dict[str, Any]],
                 from_video: Iterable[dict[str, Any]]) -> None:
    """Fill in how each station ended: the minutes first, then what the agenda
    prints, then — marked as preliminary — what the video shows."""
    minutes = {(r["ksinr"], top_nummer(r["item_number"])): r["outcome"] for r in recorded}
    video = {(r["ksinr"], top_nummer(r["item_number"])): r["outcome"] for r in from_video}
    for m in motions:
        for s in m.stations:
            at = (s.ksinr, top_nummer(s.item_number))
            if s.outcome and minutes.get(at) == "no_decision":
                continue  # The minutes hold no vote; the agenda says it was heard or put off.
            if minutes.get(at):
                s.outcome = minutes[at]
            elif s.outcome is None and video.get(at):
                # The agenda has one word for both: "zurückgestellt/abgesetzt".
                s.outcome = "postponed" if video[at] == "removed" else video[at]
                s.preliminary = True


def result_of(motion: Motion) -> str | None:
    """How a motion ended: ``accepted``, ``rejected``, ``noted`` or ``open`` —
    ``None`` for a faction's own seats, which are no contest.

    What the council decided stands, also when a committee hears a report on it
    later. Otherwise the last station counts: a motion the committee accepted and
    the council then adjourned is open. ``noted`` is mostly what was asked for: a
    motion for a report is done once the report has been given."""
    if _OWN_SEATS.search(motion.title):
        return None
    decided = [s.outcome for s in motion.stations if s.committee == "Rat" and s.outcome in ("accepted", "rejected")]
    last = decided[-1] if decided else motion.stations[-1].outcome
    return last if last in ("accepted", "rejected", "noted") else "open"


def amendment_record(votes: Iterable[dict[str, Any]],
                     parties_of: Callable[[str], list[str]]) -> dict[str, tuple[int, int]]:
    """Per faction: ``(accepted, decided)`` amendments of the council.

    Counted are amendments, not votes: a faction's list of budget changes is
    voted on up to four times a year (Erfolgsplan, Vermögensplan, Ergebnis-,
    Finanzhaushalt) and counts once per budget; an amendment voted on point by
    point counts once, as accepted if any point went through. A joint amendment
    counts for everyone who moved it."""
    single: dict[tuple[Any, ...], tuple[frozenset[str], bool]] = {}
    for v in votes:
        title = v["title"] or ""
        named = _AMENDMENT.match(title)
        movers = frozenset(q for label in v["factions"] for q in parties_of(label))
        if v["outcome"] not in ("accepted", "rejected") or not named or not movers:
            continue
        key: tuple[Any, ...] = (v["ksinr"], movers)
        if named.group(1).lower() != "liste":
            key += (v["parent_item"], _PART.sub("", title))
        before = single.get(key, (movers, False))[1]
        single[key] = movers, before or v["outcome"] == "accepted"
    out: dict[str, tuple[int, int]] = {}
    for movers, accepted in single.values():
        for p in movers:
            yes, all_ = out.get(p, (0, 0))
            out[p] = yes + accepted, all_ + 1
    return out
