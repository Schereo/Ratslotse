"""The page "Parteien": the council of today, faction by faction.

Four questions, each with its own source:

- **Who has moved what?** The motions named in the agendas
  (``council/faction_motions.py``), since the council took office.
- **Where do they disagree?** The election programmes, question by question,
  read by hand (``council/wahlprogramme.py: disputes``).
- **What became of the motions?** The last term, from the same agendas and
  minutes (``faction_motions.result_of``).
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
                                     faction_lookup, result_of)
from council.parties import normalize_party, parties_for_faction
from council.topics import POLICY_FIELDS
from council.store import CouncilStore
from council.wahlprogramme import disputes

from .antworten import (FactionDispute, FactionMember, FactionMotion, FactionOverview, FactionRow,
                        FactionSeats, FactionStation, MotionResults, PreviousFaction, PreviousTerm)
from .majorities import (calculate, colors, faction_for, short_committee)

#: The term began on 1 November 2026, the council constituted itself on the 2nd.
TERM_BEGIN = "2026-11-01"
CONSTITUTED = "2026-11-02"
PREVIOUS_BEGIN, PREVIOUS_END = "2021-11-01", "2026-10-31"
_FOREVER = "9999-12-31"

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


def _motion(m: Motion, key: str, moved_by: Iterable[str] | None = None) -> FactionMotion:
    stations = [cast(FactionStation, {
        "committee": short_committee(s.committee), "date": s.day, "ksinr": s.ksinr,
        "item_number": s.item_number, "outcome": s.outcome, "preliminary": s.preliminary}) for s in m.stations]
    movers = [faction_for(x) for x in (moved_by or m.movers)]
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
                                         "decision": d["decision"], "positions": positions,
                                         "silent": d["silent"]}))
    return out


def _previous_motions(store: CouncilStore) -> dict[str, list[tuple[Motion, list[str]]]]:
    """Party -> its motions of the last term, each with everybody who moved it.
    The number in the table and the list behind it both come from here."""
    lookup = faction_lookup(store.council_labels(PREVIOUS_BEGIN, PREVIOUS_END))
    motions = collect(store.motion_agenda(PREVIOUS_BEGIN, PREVIOUS_END),
                      day_from=PREVIOUS_BEGIN, day_to=PREVIOUS_END, faction_of=lookup)
    out: dict[str, list[tuple[Motion, list[str]]]] = {}
    for m in motions:
        # "DIE LINKE./Piratenpartei": one label, two parties.
        movers = list(dict.fromkeys(p for x in m.movers for p in (parties_for_faction(x) or [normalize_party(x) or x])))
        for p in movers:
            out.setdefault(p, []).append((m, movers))
    _with_outcomes(store, motions)
    return out


def _results(moved: Iterable[tuple[Motion, list[str]]]) -> MotionResults:
    n = Counter(result_of(m) for m, _ in moved)
    return {"accepted": n["accepted"], "noted": n["noted"], "open": n["open"], "rejected": n["rejected"]}


def previous_motions(store: CouncilStore) -> dict[str, list[FactionMotion]]:
    """Faction key -> the motions the table of the last term counts, newest first."""
    by_party = _previous_motions(store)
    return {faction_for(party).key: [_motion(m, faction_for(party).key, movers) for m, movers in rows]
            for party, rows in by_party.items()}


def _previous(store: CouncilStore) -> PreviousTerm:
    by_party = _previous_motions(store)
    fields = store.matter_fields(sorted({m.matter_id for rows in by_party.values()
                                        for m, _ in rows if m.matter_id is not None}))
    amendments = amendment_record(store.council_amendments(PREVIOUS_BEGIN, PREVIOUS_END),
                                  parties_for_faction)
    count = Counter({p: len(rows) for p, rows in by_party.items()})
    topics: dict[str, Counter[str]] = {}
    partners: dict[str, Counter[str]] = {}
    for p, moved in by_party.items():
        for m, movers in moved:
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
            "motions": count[party], "results": _results(by_party.get(party, [])),
            "amendments_accepted": accepted, "amendments_decided": decided,
            "topics": [{"field": k, "label": POLICY_FIELDS[k][0], "count": n}
                       for k, n in topics.get(party, Counter()).most_common(3)],
            "partners": [{"short": faction_for(k).short, "count": n}
                         for k, n in partners.get(party, Counter()).most_common(3)],
        })
    return {"from_date": PREVIOUS_BEGIN, "to_date": PREVIOUS_END,
            "from_year": int(PREVIOUS_BEGIN[:4]), "to_year": int(PREVIOUS_END[:4]), "factions": rows}


def _members(store: CouncilStore, names: Iterable[str]) -> list[FactionMember]:
    clean = (n.removeprefix("Oberbürgermeister ").removeprefix("Oberbürgermeisterin ") for n in names)
    return [{"name": n, "slug": store.person_slug(n)} for n in clean]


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

    rows: list[FactionRow] = [
        {"key": b["key"], "short": b["short"], "label": b["label"], "kind": b["kind"],
         "seats": b["seats"], "color": b["color"], "color_dark": b["color_dark"],
         "parties": b["parties"], "members": _members(store, b["members"]),
         "motions": by_key.get(b["key"], [])}
        for b in blocks if b["kind"] != "external"]
    factions = [r for r in rows if r["kind"] in ("faction", "group")]
    seat_blocks: list[FactionSeats] = [
        {"key": b["key"], "short": b["short"], "seats": b["seats"], "color": b["color"],
         "color_dark": b["color_dark"]} for b in blocks]
    body = council["body"]
    return {
        "votes": body["votes"] if body else 0,
        "majority": body["majority"] if body else 0,
        "faction_count": len(factions),
        "as_of": council["as_of"],
        "since": CONSTITUTED,
        "summary": summary([(r["label"] if r["parties"] else r["short"], len(r["motions"]))
                            for r in factions]),
        "seats": seat_blocks,
        "factions": rows,
        "disputes": _disputes(),
        "previous": _previous(store),
    }
