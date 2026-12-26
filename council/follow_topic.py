"""What a visitor can follow from one decision: the place, project or
institution it is about — or nothing.

Until 12/2026 the page offered the first keyword it found, and most keywords
are words of the administration: whoever left an address under a development
plan for the old VfB stadium had subscribed to "Bebauungsplan", every
development plan in the city. Of 300 decisions since 2024, 258 offered such a
word, although 100 of them had a place or a project at hand.

The rule lives here, once: the decision endpoint names the topic
(``follow_topic``), the page shows it, and ``POST /api/follow`` accepts
exactly that one (``routers/follow.py``).
"""
from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from typing import Any

from council.topic_intel import looks_generic

#: Names the extraction delivers although they name a kind of thing. Each of
#: them would collect decisions that have nothing to do with each other.
_KINDS_OF_THINGS = frozenset({
    # plans, statutes and laws as a genre
    "abfallwirtschaft", "altenhilferichtlinien", "altpapierentsorgung",
    "asylbewerberleistungsgesetz", "bebauungsplan", "behindertenrechtskonvention",
    "bundesteilhabegesetz", "bundesverkehrswegeplan", "bundesverkehrswegeplan 2025",
    "flächennutzungsplan", "generalentwässerungsplan", "gleichstellungsplan", "haushaltsplan",
    "jahresabschluss", "klimaschutzkonzepte", "landesraumordnungsprogramm", "richtlinie",
    "satzung", "sportförderrichtlinien", "veränderungssperre", "wirtschaftsplan",
    # equipment, buildings and services of which the city has several
    "bbs", "berufsbildende schulen", "bestandstrasse", "bäder", "drehleiter", "dreifeldhalle",
    "effizienzhäuser", "einsatzleitwagen", "friedhöfe", "ganztagsgrundschulen",
    "gerätewagen rüst", "großtagespflege", "grünanlagen",
    "güterverkehrstrasse", "igs", "integrationslotsen", "kindertagesbetreuung",
    "kindertagespflege", "kunstrasenplätze", "migrationsberatungsstellen",
    "obdachlosenunterkunft", "oberschulen", "oldenburger grundschulen",
    "oldenburger kindertagesstätten", "oldenburger museen", "oldenburger schulen",
    "oldenburger straßennamen", "regenrückhaltebecken", "rettungsboot",
    "schienenpersonennahverkehr", "schulbegleitung", "sechsfeldhalle", "sprachförderschulen",
    "stadtkasse", "straßensozialarbeit", "windkraftanlagen", "ökomedien", "öpnv",
    # a street in Osternburg — and any street closed to cars at the school gate
    "schulstraße",
    # the whole city, and places outside it
    "berlin", "bremen", "edewecht", "elsfleth", "hannover", "hude", "nordsee", "nordwestregion",
    "oldenburger innenstadt", "osnabrück", "rastede", "wardenburg", "wiefelstede", "wilhelmshaven",
    # whoever builds, runs or represents for the city: in many papers, the subject of none
    "asuk", "bauordnung und denkmalschutz", "bezirksverband oldenburg", "deutscher städtetag",
    "egh", "eigenbetrieb gebäudewirtschaft und hochbau", "gebäudewirtschaft und hochbau",
    "gebäudewirtschaft und hochbau der stadt oldenburg", "niedersächsischer städtetag",
    "oldenburg objektbetreuung",
})

#: Committees and offices: following one of them is what subscriptions are for.
_BODY_OR_OFFICE = re.compile(
    r"^(ausschuss|amt|stabsstelle|fachdienst) |^betriebsausschuss\b|\w(ausschuss|amt)$", re.IGNORECASE)

#: "Bebauungsplan N-777 G", "Veränderungssperre 96", "M-654 A": exact, but a
#: number nobody outside the town hall knows the place by.
_PLAN_NUMBER = re.compile(
    r"^(vorhabenbezogener )?(bebauungsplan|veränderungssperre|flächennutzungsplanänderung)\b.*\d"
    r"|^[A-Z]-\d", re.IGNORECASE)

def followable(name: str) -> bool:
    """Whether this entity stands for one thing in the city."""
    plain = " ".join(name.split())
    return (2 <= len(plain) <= 80 and not looks_generic(plain)
            and plain.lower() not in _KINDS_OF_THINGS and not _BODY_OR_OFFICE.search(plain))


def _plain(text: str) -> str:
    return text.lower().replace("ß", "ss")


def _position(name: str, text: str) -> int | None:
    """Where ``text`` names it: inflected ("des Aktionsplans"), written apart or
    together ("Startchancenprogramm"), with a few words in between
    ("Bäderbetrieb der Stadt Oldenburg"), without the city ("Stadionplanung"
    for "Stadion Oldenburg") or as the first part of a compound
    ("Fliegerhorstgelände"). Short names only as a word of their own: "Stau"
    is not in "Staulinie"."""
    words = re.findall(r"\w+", _plain(name))
    while len(words) > 1 and words[-1] in ("oldenburg", "stadt", "der"):
        words.pop()
    if not words:
        return None
    stems = [re.escape(re.sub(r"(e[mnrs]?|n|s)$", "", w) if len(w) > 5 else w) for w in words]
    pattern = r"(?<!\w)" + r"\w{0,3}(?:\W+\w+){0,3}?\W*".join(stems)
    found = re.search(pattern if len(name) > 5 else pattern + r"(?!\w)", _plain(text))
    return found.start() if found else None


def topic_of(decision: Mapping[str, Any], entities: Iterable[Mapping[str, Any]]) -> str | None:
    """The one topic this decision offers to follow, or ``None``.

    An entity counts when the title or the short text above the offer names
    it; otherwise it is a side note (the disability council in a paper on
    parking fees). The title goes first — in it whatever is named earliest,
    and of two at the same spot the longer name. In the text a place or
    project goes before an organisation: with a donation that is what the
    money is for, not who gave it. A plan number is the last resort."""
    texts = [str(decision.get(key) or "") for key in ("title", "simple_summary", "summary")]
    offers: list[tuple[int, bool, bool, int, int, str]] = []
    for entity in entities:
        name = str(entity["name"]).strip()
        if not followable(name):
            continue
        for rank, text in enumerate(texts):
            at = _position(name, text)
            if at is not None:
                giver = rank > 0 and entity.get("kind") == "organisation"
                offers.append((rank, bool(_PLAN_NUMBER.search(name)), giver, at, -len(name), name))
                break
    return min(offers)[-1] if offers else None
