"""The page "Personen": the council of today as name plates to regroup.

Until 12/2026 the page was one long list, sorted by sessions attended. That
order said nothing about anyone and put the nine new members last. Here every
question is an arrangement of the same 52 plates: since when, which faction,
which year of birth, elected where, in which committee — and who said what
about a topic.

Three sources, none of them new: the election result (``election/elected.py``),
the committee seats (``committee_page.seated``, so a chair is the same person
here and on the committee's page) and the minutes
(``CouncilStore.speeches_of_person``).

**What the page does not do:** rank people. No number of speeches, no
attendance — both measure the size of a faction and the length of the minutes
more than they measure anyone's work.
"""
from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date

from council import places
from council.parties import classify_faction
from council.store import CouncilStore

from . import majorities
from .antworten import (DirectoryPerson, ElectedCouncil, ElectedMember, MemberDirectory, Roster, RosterCommittee,
                        RosterGroup, RosterMember, RosterOther, RosterSaying, RosterSeat, RosterTopic, RosterView)
from .committee_page import known_as, plain_name, seated

#: Speeches of this many calendar years before the current one count for the topics.
YEARS_BACK = 3
#: A sentence longer than this is not shown whole.
SENTENCE_MAX = 260
_TITLES = {"dr.", "prof.", "med.", "dipl.-ing."}


@dataclass(frozen=True)
class Topic:
    key: str
    label: str
    pattern: re.Pattern[str]


def _topic(key: str, label: str, pattern: str) -> Topic:
    return Topic(key, label, re.compile(pattern))


#: Topics people in Oldenburg ask about and that at least a dozen of today's
#: members have spoken to since 2023 (counted 23.12.2026; swimming pools had 7).
TOPICS: tuple[Topic, ...] = (
    _topic("stadion", "Stadion", r"[Ss]tadion"),
    _topic("radverkehr", "Radverkehr", r"\bRad(?:weg|verkehr|fahr|schnell|spur|stra)"),
    _topic("wohnen", "Wohnen", r"\b(?:Wohnungsbau|Wohnungsgesellschaft|Wohnungsmarkt|Sozialwohn|Sozialquote|"
                               r"[Bb]ezahlbare[nmrs]? Wohn|Mieten\b|Wohnraum)"),
    _topic("innenstadt", "Innenstadt", r"\b(?:Innenstadt|Fußgängerzone)"),
    _topic("schulen", "Schulen", r"\b(?:Schulen?\b|Schul(?:bau|neubau|sanierung|entwicklung|hof|höfe)|Grundschul|"
                                 r"Gesamtschul|Gymnasi|Ganztag)"),
    _topic("fliegerhorst", "Fliegerhorst", r"Fliegerhorst"),
    _topic("kitas", "Kitas", r"\b(?:Kita|Kindertagesst|Krippe)"),
    _topic("baeume", "Bäume", r"\b(?:Baumschutz|Bäume|Baumf|Baumbestand)"),
    _topic("klimaschutz", "Klimaschutz", r"\b(?:Klimaschutz|[Kk]limaneutral|Wärmeplan|Photovoltaik)"),
    _topic("busse", "Busse", r"\b(?:Bus|Busse|Bussen|Busverkehr|Buslinien?|Busspur(?:en)?|ÖPNV|VWG)\b"),
)

_SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-ZÄÖÜ„])")
#: "z. B." breaks after the "z." already, hence every single letter.
_ABBREVIATION = re.compile(r"(?:^|[\s(„])(?:[A-Za-z]|bzw|ca|Nr|Dr|Prof|St|Str|Abs|Art|Mio|Mrd|evtl|ggf|"
                           r"inkl|max|min|sog|vgl|\d{1,2})\.$")


def sentences(text: str) -> list[str]:
    """The sentences of a passage of the minutes; "ca. 30" and "z. B." do not
    end one."""
    out: list[str] = []
    for part in _SENTENCE_END.split(" ".join(text.split())):
        if out and _ABBREVIATION.search(out[-1]):
            out[-1] += f" {part}"
        elif part:
            out.append(part)
    return out


def saying(text: str, pattern: re.Pattern[str]) -> str | None:
    """The sentence of a speech that names the topic — the first that fits,
    else the shortest one, cut at a word."""
    hits = [s for s in sentences(text) if pattern.search(s)]
    if not hits:
        return None
    fits = next((s for s in hits if len(s) <= SENTENCE_MAX), None)
    if fits:
        return fits
    long = min(hits, key=len)
    cut = long[:SENTENCE_MAX].rsplit(" ", 1)[0].rstrip(" ,;:–-")
    return f"{cut} …" if pattern.search(cut) else None


def _surname(name: str) -> str:
    return name.split()[-1]


def _sort_key(name: str) -> tuple[str, str]:
    fold = str.maketrans({"ä": "a", "ö": "o", "ü": "u", "ß": "s"})
    return _surname(name).casefold().translate(fold), name.casefold()


def plates(names: Iterable[str]) -> dict[str, str]:
    """What stands on each plate: the surname, with an initial where two share one."""
    names = list(names)
    shared = {s for s, n in Counter(_surname(n) for n in names).items() if n > 1}

    def plate(name: str) -> str:
        last = _surname(name)
        if last not in shared:
            return last
        first = next((w for w in name.split() if w.casefold() not in _TITLES), last)
        return f"{first[0]}. {last}"
    return {n: plate(n) for n in names}


def _years(m: ElectedMember, term_start: str) -> str:
    """"2001–2006, 2011–2013, seit 2025"."""
    if not m["council_years"]:
        return f"seit {term_start[:4]}"
    parts = []
    for y in m["council_years"]:
        if y["last"] is None:
            parts.append(f"seit {y['first']}")
        else:
            parts.append(str(y["first"]) if y["first"] == y["last"] else f"{y['first']}–{y['last']}")
    if m["council_years"][-1]["last"] is not None:
        parts.append(f"seit {term_start[:4]}")
    return ", ".join(parts)


def _listed(parts: list[str]) -> str:
    return " und ".join([", ".join(parts[:-1]), parts[-1]] if len(parts) > 1 else parts)


def _group(key: str, label: str, members: list[RosterMember], note: str | None = None,
           place_ids: list[str] | None = None) -> RosterGroup:
    return {"key": key, "label": label, "note": note, "place_ids": place_ids or [],
            "slugs": [m["slug"] for m in members]}


def _by_term(members: list[RosterMember], term_start: str) -> RosterView:
    current = int(term_start[:4])

    def term(m: RosterMember) -> int:
        return current - ((current - m["since"] + 4) // 5) * 5
    groups = []
    for t in sorted({term(m) for m in members}, reverse=True):
        # Within a term by year: whoever moved up later stands further back.
        inside = sorted((m for m in members if term(m) == t), key=lambda m: (m["since"], _sort_key(m["name"])))
        groups.append(_group(str(t), "Neu dabei" if t == current else f"{t}–{t + 5}", inside,
                             f"seit November {current}" if t == current else None))
    new = sum(term(m) == current for m in members)
    first = min(m["since"] for m in members)
    longest = [m["name"] for m in members if m["since"] == first]
    text = f"{new} von {len(members)} sitzen zum ersten Mal im Rat." if new else ""
    if first < current:
        verb = "kennt ihn" if len(longest) == 1 else "kennen ihn"
        text += f" Am längsten {verb} {_listed(longest)}, seit {first}."
    return {"key": "since", "sentence": text.strip(), "groups": groups}


def _by_faction(members: list[RosterMember]) -> RosterView:
    size = Counter(m["faction"] for m in members)
    order = sorted(size, key=lambda f: (-size[f], f.casefold()))
    groups = [_group(majorities.slug(f), f, [m for m in members if m["faction"] == f]) for f in order]
    top = [f"{f} ({size[f]})" for f in order if size[f] >= size[order[min(1, len(order) - 1)]]]
    alone = sum(n == 1 for n in size.values())
    text = f"Die meisten Sitze haben {_listed(top)}." if len(top) > 1 else f"Die meisten Sitze: {top[0]}."
    if alone:
        text += f" {alone} {'Mitglied gehört' if alone == 1 else 'Mitglieder gehören'} keiner Fraktion an."
    return {"key": "faction", "sentence": text, "groups": groups}


def _by_birth(members: list[RosterMember]) -> RosterView:
    known = [(m, m["born"]) for m in members if m["born"] is not None]
    groups = []
    for d in sorted({b // 10 * 10 for _, b in known}, reverse=True):
        inside = [m for m, _ in sorted(((m, b) for m, b in known if b // 10 * 10 == d),
                                       key=lambda x: (-x[1], _sort_key(x[0]["name"])))]
        groups.append(_group(str(d), f"{d}er" if d >= 2000 else f"{d % 100}er", inside))
    if unknown := [m for m in members if m["born"] is None]:
        groups.append(_group("unknown", "Ohne Angabe", unknown))
    text = ""
    if known:
        years = sorted((b for _, b in known), reverse=True)
        middle = years[(len(years) - 1) // 2]
        text = (f"Jahrgang {years[-1]} bis {years[0]}. "
                f"{sum(y >= middle for y in years)} von {len(years)} sind {middle} oder später geboren.")
    return {"key": "born", "sentence": text, "groups": groups}


def _by_area(members: list[RosterMember]) -> RosterView:
    in_area: dict[int, list[str]] = {}
    for p in places.primary_places():
        for n in p.electoral_districts:
            in_area.setdefault(n, []).append(p.id)
    groups = []
    for n in sorted({m["area"] for m in members}):
        inside = [m for m in members if m["area"] == n]
        groups.append(_group(str(n), inside[0]["area_name"], inside, f"Wahlbereich {inside[0]['area_roman']}",
                             in_area.get(n, [])))
    return {"key": "area", "sentence": "Wer in welchem Teil der Stadt gewählt wurde.", "groups": groups}


def _committees(store: CouncilStore, slugs: set[str]) -> tuple[list[RosterCommittee], dict[str, list[RosterSeat]]]:
    """Every committee with its members, and every member's committees."""
    rows: dict[str, list[dict]] = {}
    for r in store.committee_seats():
        rows.setdefault(r["committee"], []).append(r)
    out: list[RosterCommittee] = []
    seats: dict[str, list[RosterSeat]] = {}
    for name in sorted(rows, key=lambda n: majorities.short_committee(n).casefold()):
        voting: list[tuple[str, str]] = []
        advisory: list[tuple[str, str]] = []
        chair: str | None = None
        for r in seated(name, rows[name]):
            if r["kpenr"] is None:
                continue
            slug = store.person_slug(plain_name(r["name"]))
            if r["office"] == "chair":
                chair = r["name"]
            if slug not in slugs:
                continue
            (voting if r["voting"] else advisory).append((plain_name(r["name"]), slug))
            # Everybody here sits in the council; only its chair is worth a line.
            if name != majorities.RAT or r["office"]:
                seats.setdefault(slug, []).append(
                    {"committee": name, "office": r["office"], "votes": bool(r["voting"])})
        if name == majorities.RAT:
            continue
        chair_slug = store.person_slug(plain_name(chair)) if chair else None
        # Whoever chairs it stands first.
        voting.sort(key=lambda p: (p[1] != chair_slug, _sort_key(p[0])))
        advisory.sort(key=lambda p: _sort_key(p[0]))
        verb = "stimmt" if len(voting) == 1 else "stimmen"
        text = f"{len(voting)} {'Ratsmitglied' if len(voting) == 1 else 'Ratsmitglieder'} {verb} hier ab"
        text += f", den Vorsitz hat {chair}." if chair else "."
        out.append({"name": name, "sentence": text, "voting": [s for _, s in voting],
                    "advisory": [s for _, s in advisory], "chair": chair_slug if chair_slug in slugs else None})
    rank = {"chair": 0, "deputy": 1, None: 2}
    for own in seats.values():
        own.sort(key=lambda s: (not s["votes"], rank[s["office"]], majorities.short_committee(s["committee"]).casefold()))
    return out, seats


def _others(directory: MemberDirectory, listed: list[dict], sitting: set[str],
            slug_of: Callable[[str], str]) -> list[RosterOther]:
    """Everybody with a page who has no seat today: earlier members,
    advisory committee members, the administration."""
    forms = {m["slug"]: m.get("formen") or [] for m in listed}
    out: list[RosterOther] = []
    officials = {p["slug"] for p in directory["administration"]}
    for p in sorted(directory["administration"], key=lambda p: (not p["active"], _sort_key(p["name"]))):
        out.append({"slug": p["slug"], "name": p["name"], "kind": "administration",
                    "note": p["role"] if p["active"] or not p["years"] else f"{p['role']}, {p['years']}",
                    "forms": forms.get(p["slug"], [])})

    def note(*parts: str | None) -> str | None:
        return " · ".join(p for p in parts if p) or None

    def last_year(p: DirectoryPerson) -> str:
        return (p["years"] or "")[-4:]
    former = [p for p in directory["former"] if p["slug"] not in officials and slug_of(p["slug"]) not in sitting]
    for q in sorted(sorted(former, key=lambda q: _sort_key(q["name"])), key=last_year, reverse=True):
        out.append({"slug": q["slug"], "name": q["name"], "kind": "former", "note": note(q["party"], q["years"]),
                    "forms": forms.get(q["slug"], [])})
    advisory = [m for m in listed if m.get("art") == "advisory" and m["slug"] not in officials
                and slug_of(m["slug"]) not in sitting]
    for m in sorted(sorted(advisory, key=lambda m: _sort_key(m["name"])),
                    key=lambda m: str(m.get("last") or "")[:4], reverse=True):
        first, last = str(m.get("first") or "")[:4], str(m.get("last") or "")[:4]
        out.append({"slug": m["slug"], "name": m["name"], "kind": "advisory",
                    "note": note(m.get("organisation"), first if first == last else f"{first}–{last}"),
                    "forms": m.get("formen") or []})
    return out


def factions(store: CouncilStore, elected: list[ElectedMember]) -> dict[str, majorities.Faction]:
    """The faction of each member today: as the council info system has it,
    otherwise the list they were elected on."""
    labels = {store.person_slug(r["name"]): r["faction"] for r in store.committee_seats()
              if r["committee"] == majorities.RAT and r["voting"] and r["kpenr"] is not None}
    return {m["slug"]: majorities.faction_for(labels.get(m["slug"]) or m["list_short"]) for m in elected}


def build(store: CouncilStore, elected: ElectedCouncil | None, directory: MemberDirectory,
          listed: list[dict], today: date) -> Roster:
    """``elected`` counts only once its term has begun; before that (and
    without an election) the page has its directory, but no plates."""
    seats_of: dict[str, list[RosterSeat]] = {}
    committees: list[RosterCommittee] = []
    members: list[RosterMember] = []
    views: list[RosterView] = []
    term_start = elected["term_start"] if elected and elected["term_start"] <= today.isoformat() else None
    if elected and term_start:
        slugs = {m["slug"] for m in elected["members"]}
        committees, seats_of = _committees(store, slugs)
        faction_of = factions(store, elected["members"])
        plate = plates(m["name"] for m in elected["members"])
        for m in sorted(elected["members"], key=lambda m: _sort_key(m["name"])):
            faction = faction_of[m["slug"]]
            color, dark = majorities.colors(faction)
            members.append({
                "slug": m["slug"], "name": m["name"], "plate": plate[m["name"]], "faction": known_as(faction),
                "color": color, "color_dark": dark,
                "list": m["list_short"], "occupation": m["occupation"], "born": m["born"],
                "area": m["area"], "area_roman": m["area_roman"], "area_name": m["area_name"],
                "since": m["council_years"][0]["first"] if m["council_years"] else int(term_start[:4]),
                "years": _years(m, term_start), "seats": seats_of.get(m["slug"], []),
            })
        if members:
            views = [_by_term(members, term_start), _by_faction(members), _by_birth(members), _by_area(members)]
    return {
        "term_start": term_start,
        "members": members,
        "views": views,
        "committees": committees,
        "topics": [{"key": t.key, "label": t.label} for t in TOPICS] if members else [],
        "others": _others(directory, listed, {m["slug"] for m in members}, store.person_slug),
    }


def since_year(today: date) -> int:
    return today.year - YEARS_BACK


def seat_then(label: str | None, today: str) -> str | None:
    """For whom somebody sat when they spoke, if it is not today's faction. The
    quotes stand under the faction of today; "the CDU had supported it" must
    not read as the words of the group its speaker founded later."""
    if label and "beschäftigtenvertret" in label.lower():
        return "für die Beschäftigten"
    then = classify_faction(label)
    if then["kind"] not in ("party", "group"):
        return None
    now = classify_faction(today)["parties"] or [today]
    if set(now) & {then["label"], *then["parties"]}:
        return None
    return known_as(majorities.faction_for(then["label"]))


def sayings(store: CouncilStore, members: list[tuple[str, str]], faction_of: dict[str, majorities.Faction],
            today: date) -> dict[str, list[RosterSaying]]:
    """Per topic one sentence of each member (``(slug, name)``), newest first.
    All topics at once: the attribution of a speech to a person costs the same
    for one as for ten.

    The latest speech at an item that is itself about the topic; only without
    one, the latest that mentions it. By date alone, a remark on the tree
    by-law in the stadium debate stood for what someone thinks about trees."""
    speeches = [w for w in store.speeches_since(f"{since_year(today)}-01-01")
                if any(t.pattern.search(w["text"]) for t in TOPICS)]
    for w, item in zip(speeches, store.items_of(speeches)):
        w["item"] = item
    out: dict[str, list[RosterSaying]] = {t.key: [] for t in TOPICS}
    order: dict[tuple[str, str], tuple[str, int]] = {}
    for slug, name in members:
        own = store.speeches_of_person(name, among=speeches)
        for t in TOPICS:
            hits = ((w, s) for w in own if (s := saying(w["text"], t.pattern)))
            best = min(hits, key=lambda h: not t.pattern.search(h[0]["item"]["title"]), default=None)
            if best is None:
                continue
            w, text = best
            order[t.key, slug] = (w["session_date"], w["id"])
            out[t.key].append({"slug": slug, "text": text, "date": w["session_date"], "committee": w["committee"],
                               "ksinr": w["ksinr"], "decision_id": w["item"]["decision_id"],
                               "title": w["item"]["title"], "seat_then": None})
    listed = {(k, store.person_slug(r["name"])): r["party"]
              for k, rows in store.attendance_of(s["ksinr"] for found in out.values() for s in found).items() for r in rows}
    for s in (s for found in out.values() for s in found):
        s["seat_then"] = seat_then(listed.get((s["ksinr"], s["slug"])), known_as(faction_of[s["slug"]]))
    for key, found in out.items():
        found.sort(key=lambda s: order[key, s["slug"]], reverse=True)
    return out


def topic(key: str, all_sayings: dict[str, list[RosterSaying]], today: date) -> RosterTopic | None:
    t = next((t for t in TOPICS if t.key == key), None)
    if t is None:
        return None
    hits = all_sayings.get(key, [])
    n = len(hits)
    who = "hat ein heutiges Ratsmitglied" if n == 1 else f"haben {n} der heutigen Ratsmitglieder"
    text = (f"Seit {since_year(today)} {who} laut Protokoll darüber gesprochen."
            if n else f"Seit {since_year(today)} steht dazu nichts von heutigen Ratsmitgliedern in den Protokollen.")
    return {"key": t.key, "label": t.label, "sentence": text, "sayings": hits}
