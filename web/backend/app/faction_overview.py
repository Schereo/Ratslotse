"""The page "Parteien": the council of today, faction by faction.

Three questions, each with its own source:

- **Who has moved what?** The motions named in the agendas
  (``council/faction_motions.py``), since the council took office.
- **Where do they disagree?** The election programmes, question by question,
  read by hand (``council/wahlprogramme.py: disputes``).
- **Whose amendments did the council accept?** The council's votes on
  amendments in the last term; the new council has not voted on enough yet.

Seats, names and colours come from ``majorities`` so that this page and the
majority calculator never name a faction differently.

**What the page does not say:** how a faction votes. The minutes record that
only in exceptional cases.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from datetime import date
from itertools import groupby
from typing import cast

from council.faction_motions import (Motion, add_outcomes, amendment_record, collect,
                                     faction_lookup)
from council.parties import normalize_party, parties_for_faction
from council.topics import POLICY_FIELDS
from council.store import CouncilStore
from council.wahlprogramme import disputes

from .antworten import (FactionDispute, FactionMember, FactionMotion, FactionOverview, FactionRow,
                        FactionSeats, FactionStation, PreviousFaction, PreviousTerm)
from .majorities import (Faction, calculate, colors, faction_for, short_committee)

#: The term began on 1 November 2026, the council constituted itself on the 2nd.
TERM_BEGIN = "2026-11-01"
CONSTITUTED = "2026-11-02"
PREVIOUS_BEGIN, PREVIOUS_END = "2021-11-01", "2026-10-31"
_FOREVER = "9999-12-31"

#: Everybody without a faction shares one row.
INDEPENDENT = "ohne-fraktion"

_NUMBERS = ("null", "eine", "zwei", "drei", "vier", "fünf", "sechs", "sieben", "acht", "neun",
            "zehn", "elf", "zwölf")


def _number(n: int) -> str:
    return _NUMBERS[n] if n < len(_NUMBERS) else str(n)


def _listed(parts: list[str]) -> str:
    return " und ".join([", ".join(parts[:-1]), parts[-1]] if len(parts) > 1 else parts)


def summary(counts: list[tuple[str, int]]) -> str | None:
    """One sentence on who moved how much. ``counts``: ``(short name, motions)``."""
    if not counts:
        return None
    active = sorted((c for c in counts if c[1]), key=lambda c: -c[1])
    since = date.fromisoformat(CONSTITUTED)
    start = f"Seit dem {since.day}. November"
    if not active:
        return f"{start} hat noch keine Fraktion oder Gruppe einen eigenen Antrag gestellt."
    verb = "hat" if len(active) == 1 else "haben"
    text = (f"{start} {verb} {_number(len(active))} von {_number(len(counts))} Fraktionen und "
            f"Gruppen eigene Anträge gestellt.")
    # The top three — but never cut through a tie.
    top: list[tuple[str, int]] = []
    for _, same in groupby(active, key=lambda c: c[1]):
        rank = list(same)
        if len(top) + len(rank) > 3:
            break
        top += rank
    if top and len(top) < len(active):
        text += f" Die meisten: {_listed([f'{name} ({n})' for name, n in top])}."
    return text


def _motion(m: Motion, key: str) -> FactionMotion:
    stations = [cast(FactionStation, {
        "committee": short_committee(s.committee), "date": s.day, "ksinr": s.ksinr,
        "item_number": s.item_number, "outcome": s.outcome, "preliminary": s.preliminary}) for s in m.stations]
    movers = [faction_for(x) for x in m.movers]
    return {"title": m.title, "date": m.day,
            "joint_with": [f.short for f in movers if f.key != key], "stations": stations}


def _with_outcomes(store: CouncilStore, motions: list[Motion]) -> list[Motion]:
    ksinrs = sorted({s.ksinr for m in motions for s in m.stations})
    if ksinrs:
        add_outcomes(motions, *store.recorded_outcomes(ksinrs))
    return motions


def _disputes() -> list[FactionDispute]:
    out: list[FactionDispute] = []
    for d in disputes():
        positions = []
        for p in d["positions"]:
            f = faction_for(p["label"])
            color, color_dark = colors(f)
            positions.append({"key": f.key, "short": f.short, "color": color, "color_dark": color_dark,
                              "stance": p["stance"], "quote": p["quote"], "page": p["page"],
                              "url": p["program_url"]})
        out.append(cast(FactionDispute, {"key": d["key"], "question": d["question"],
                                         "positions": positions, "silent": d["silent"]}))
    return out


def _previous(store: CouncilStore) -> PreviousTerm:
    lookup = faction_lookup(store.council_labels(PREVIOUS_BEGIN, PREVIOUS_END))
    motions = collect(store.motion_agenda(PREVIOUS_BEGIN, PREVIOUS_END),
                      day_from=PREVIOUS_BEGIN, day_to=PREVIOUS_END, faction_of=lookup)
    fields = store.matter_fields(sorted({m.matter_id for m in motions if m.matter_id is not None}))
    amendments = amendment_record(store.council_amendments(PREVIOUS_BEGIN, PREVIOUS_END),
                                  parties_for_faction)
    count: Counter[str] = Counter()
    topics: dict[str, Counter[str]] = {}
    partners: dict[str, Counter[str]] = {}
    for m in motions:
        # "DIE LINKE./Piratenpartei": one label, two parties.
        movers = list(dict.fromkeys(p for x in m.movers for p in (parties_for_faction(x) or [normalize_party(x) or x])))
        for p in movers:
            count[p] += 1
            field = fields.get(m.matter_id) if m.matter_id is not None else None
            if field and field != "sonstiges":
                topics.setdefault(p, Counter())[field] += 1
            partners.setdefault(p, Counter()).update(q for q in movers if q != p)
    rows: list[PreviousFaction] = []
    for party in sorted({*count, *amendments}, key=lambda p: (-count[p], p)):
        f = faction_for(party)
        color, color_dark = colors(f)
        accepted, decided = amendments.get(party, (0, 0))
        rows.append({
            "key": f.key, "short": f.short, "label": f.label, "color": color, "color_dark": color_dark,
            "party": party, "motions": count[party],
            "decision_count": store.count_decisions(party=party, date_from=PREVIOUS_BEGIN,
                                                    date_to=PREVIOUS_END),
            "amendments_accepted": accepted, "amendments_decided": decided,
            "topics": [{"field": k, "label": POLICY_FIELDS[k][0], "count": n}
                       for k, n in topics.get(party, Counter()).most_common(3)],
            "partners": [{"short": faction_for(k).short, "count": n}
                         for k, n in partners.get(party, Counter()).most_common(3)],
        })
    return {"from_date": PREVIOUS_BEGIN, "to_date": PREVIOUS_END,
            "from_year": int(PREVIOUS_BEGIN[:4]), "to_year": int(PREVIOUS_END[:4]), "factions": rows}


def _members(store: CouncilStore, names: Iterable[str], note: str | None = None) -> list[FactionMember]:
    clean = (n.removeprefix("Oberbürgermeister ").removeprefix("Oberbürgermeisterin ") for n in names)
    return [{"name": n, "slug": store.person_slug(n), "note": note} for n in clean]


def build(store: CouncilStore) -> FactionOverview:
    seats = store.committee_seats()
    council = calculate(seats, "rat", [], [])
    blocks = council["blocks"]
    lookup = faction_lookup((r["name"], r["faction"], CONSTITUTED)
                            for r in seats if r["committee"] == "Rat" and r["faction"])
    motions = _with_outcomes(store, collect(
        store.motion_agenda(TERM_BEGIN, _FOREVER), day_from=TERM_BEGIN, day_to=_FOREVER,
        faction_of=lookup))
    by_key: dict[str, list[FactionMotion]] = {}
    for m in motions:
        for key in dict.fromkeys(faction_for(x).key for x in m.movers):
            by_key.setdefault(key, []).append(_motion(m, key))

    rows: list[FactionRow] = []
    alone = [b for b in blocks if b["kind"] in ("single", "mayor")]
    for b in blocks:
        if b["kind"] in ("faction", "group"):
            rows.append({"key": b["key"], "short": b["short"], "label": b["label"], "seats": b["seats"],
                         "color": b["color"], "color_dark": b["color_dark"], "independent": False,
                         "parties": b["parties"], "members": _members(store, b["members"]),
                         "motions": by_key.get(b["key"], [])})
    factions = len(rows)
    if alone:
        neutral = Faction(INDEPENDENT, "ohne Fraktion", "Ohne Fraktion")
        own = [m for b in alone for m in by_key.get(b["key"], [])]
        rows.append({"key": neutral.key, "short": neutral.short, "label": neutral.label,
                     "seats": sum(b["seats"] for b in alone),
                     "color": neutral.color, "color_dark": neutral.color_dark, "independent": True,
                     "parties": [],
                     "members": [x for b in alone for x in _members(store, b["members"], b["label"])],
                     "motions": sorted(own, key=lambda m: m["date"], reverse=True)})
    seat_blocks: list[FactionSeats] = [
        {"key": b["key"], "short": b["short"], "seats": b["seats"], "color": b["color"],
         "color_dark": b["color_dark"]} for b in blocks]
    body = council["body"]
    return {
        "votes": body["votes"] if body else 0,
        "majority": body["majority"] if body else 0,
        "faction_count": factions,
        "as_of": council["as_of"],
        "since": CONSTITUTED,
        "summary": summary([(r["label"] if r["parties"] else r["short"], len(r["motions"])) for r in rows if not r["independent"]]),
        "seats": seat_blocks,
        "factions": rows,
        "disputes": _disputes(),
        "previous": _previous(store),
    }
