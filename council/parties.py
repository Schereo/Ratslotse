"""Normalise Oldenburg council faction / group names to real parties.

Grounded in the actual 2021–2026 council (oldenburg.de, NWZ), incl. the mid-term
changes: BSW = the former Die-Linke members (switched 2024), the FDP/Volt group
dissolved into FDP + Volt, the new group "Für Oldenburg" (2024). See the
[[reference_oldenburg_rat]] memory.

``normalize_party`` is a **whitelist**: only recognised factions/groups map to a
canonical label; everything else (administration, advisory boards, NGOs/initiatives
like BUND/NABU/ADFC/Fossil Free, named individuals) returns ``None`` so it is left
out of the party analysis.
"""
from __future__ import annotations

import functools
import re

# Substrings that mark a NON-party row (kept out of the analysis).
_NON_PARTY = (
    "verwaltung", "beratend", "gast", "protokoll", "schriftführ", "oberbürgermeister",
    "baurat", "dezernent", "stadtkämmerer", "beauftragt", "beirat", "vertretung",
    "elternrat", "naturschutz", "nabu", "bund", "adfc", "fossil free", "agenda",
    "ratsfrau", "ratsherr", "prof.", "dr. ", "herr ", "frau ",
    # Rechtsformen: Vereine und Gesellschaften sind nie eine Fraktion. Ohne sie
    # las „Gemeinsam für Oldenburg e.V." als Ratsgruppe „Für Oldenburg" und
    # machte einen Verbandsvertreter zum Gruppenmitglied (Befund 21.08.2026).
    "e.v", "gmbh",
    # Die Freien Wähler der Wahlperioden 2006–2016 („FW Bürger Für Oldenburg“,
    # kurz FW-BFO) sind NICHT die Gruppe „Für Oldenburg“ von 2024. Seit das
    # Archiv 2006 beginnt, zählten 58 Anwesenheiten und rund 150 Wortbeiträge
    # von 2009–2013 für die heutige Gruppe (Bestandsprüfung 06.12.2026). Wie
    # WFO und NPD bleiben sie unerkannt; „Gruppe CDU/FW-BFO“ zählt weiter zur CDU.
    "bürger für oldenburg",
)

# Recognised factions/groups, checked top-to-bottom (most specific first).
# Ratsgruppen wandeln sich über die Wahlperiode (FDP/Volt-Gruppe → getrennt,
# Linke → BSW-Wechsler 2024): die LABELS in den Dokumenten tragen die Zeit —
# ein alter „Gruppe FDP/Volt"-Antrag zählt über parties_for_faction() für
# beide Parteien, neue Anträge nennen nur noch die einzelne Fraktion.
_RULES: list[tuple[tuple[str, ...], str]] = [
    (("grüne", "grünen"), "Grüne"),
    (("bsw",), "BSW"),                       # ex-Die-Linke members (2024)
    # Needles are matched as whole words, so the long forms count on their own.
    (("linke", "linkspartei"), "Die Linke"),  # joint group + solo Linke (→ BSW 2024)
    (("piraten", "piratenpartei"), "Piraten"),  # Piraten after the Linke split
    (("für oldenburg",), "Für Oldenburg"),   # new group (2024)
    # Group of three single seats since 11/2026. Without the rule its motions
    # counted for nobody — in the first weeks of the new council it had moved
    # more than any other faction (22.12.2026).
    (("zukunft oldenburg",), "Zukunft Oldenburg"),
    (("ibo", "live"), "IBO/LiVe"),
    (("afd",), "AfD"),
    (("spd",), "SPD"),
    (("cdu",), "CDU"),
    (("fdp",), "FDP"),
    (("volt",), "Volt"),
]

#: Gruppen, die ein bloßer ZUSAMMENSCHLUSS zweier Parteien sind: Ihre
#: Mitglieder gehören einer der beiden an — „Mitglied der Gruppe FDP/Volt" ist
#: niemand (Tims Befund 21.08.2026). Wo die Zugehörigkeit belegt ist (RIS oder
#: eigene Anwesenheits-Historie), zeigt das Verzeichnis deshalb die Partei.
#: BEWUSST NICHT dabei: „Für Oldenburg" (eigenständige Gruppe aus Parteilosen
#: und einem Piraten — das RIS führt sie selbst nur als Gruppe) und „IBO/LiVe"
#: (zwei Wählergemeinschaften, keine Parteien).
AUFLOESBARE_GRUPPEN = frozenset({"FDP/Volt", "Die Linke/Piraten", "FDP/WFO", "CDU/FW-BFO"})


# Display order (current / most active first), then historical.
CANONICAL_ORDER = [
    "Grüne", "SPD", "CDU", "BSW", "FDP", "Für Oldenburg", "Volt", "AfD",
    "Die Linke", "Zukunft Oldenburg", "Piraten", "IBO/LiVe",
]


# Beide Zuordnungen sind reine Funktionen über eine Handvoll Labels — aber
# `list_members` rief sie je Aufruf 27.000- bzw. 34.000-mal (gemessen
# 09.10.2026, 190–270 ms reine Python-Zeit unter dem GIL, auf JEDER
# Personenseite). Der Zwischenspeicher macht daraus Nachschlagen.
@functools.lru_cache(maxsize=4096)
def normalize_party(raw: str | None) -> str | None:
    """Canonical party/group label, or None for non-parties / unknown."""
    if not raw:
        return None
    low = raw.strip().lower()
    if not low or any(x in low for x in _NON_PARTY):
        return None
    for needles, label in _RULES:
        if any(n in low for n in needles):
            return label
    return None  # unknown → not a recognised party


def order_key(party: str) -> tuple[int, str]:
    """Sort key putting the well-known parties first, then alphabetical."""
    return (CANONICAL_ORDER.index(party) if party in CANONICAL_ORDER else len(CANONICAL_ORDER), party)


# Bekannte Oldenburger Rats-GRUPPEN: ein Zusammenschluss mehrerer Parteien bzw.
# Parteiloser, der zu klein für eine eigene Fraktion ist. Im Protokoll trägt ein
# Gruppen-Mitglied den GRUPPENNAMEN als Anwesenheits-Label („FDP/Volt", „Für
# Oldenburg") — NICHT seine Einzelpartei. `normalize_party` kollabiert das auf
# eine Partei (→ „FDP/Volt" wird „FDP"), was Mitglieder falsch zuordnet. Ein „/"
# allein taugt nicht als Signal („Bündnis 90/Die Grünen" ist eine Partei) — daher
# kuratiert (es sind nur eine Handvoll Gruppen je Wahlperiode).
# (needles: ALLE müssen im Label vorkommen) → (Anzeigename, Mitglieds-Parteien)
_GROUPS: list[tuple[tuple[str, ...], str, tuple[str, ...]]] = [
    (("fdp", "volt"), "FDP/Volt", ("FDP", "Volt")),                 # bis 2025, dann getrennt
    # Ratsgruppe der Wahlperiode bis 2021 (Norrenbrock, Dr. Schreier). Ohne
    # diesen Eintrag las das Verzeichnis beide als „parteilos", obwohl sie im
    # Plenum sitzen (Tims Befund 21.08.2026). Das Label steht ausschließlich in
    # Anwesenheitslisten und Wortbeiträgen, nie in Beschlüssen — die
    # Antrags-Auswertung ändert sich dadurch nicht.
    # Davor, 2011–2016, saßen WFO und FDP in einer Fraktion, die Freien Wähler
    # mit der CDU in einer Gruppe. Ohne die beiden Zeilen stand ein FDP-Mitglied
    # als „WFO-LKR" im Verzeichnis und die Freie Wählerin als CDU (12/2026).
    (("fdp", "wfo"), "FDP/WFO", ("FDP", "WFO")),
    (("cdu", "bfo"), "CDU/FW-BFO", ("CDU", "FW-BFO")),
    (("wfo",), "WFO-LKR", ("WFO", "LKR")),
    (("linke", "piraten"), "Die Linke/Piraten", ("Die Linke", "Piraten")),
    (("für oldenburg",), "Für Oldenburg", ("parteilos", "Piraten")),  # Finke (parteilos) + Sander (Piraten)
    (("ibo", "live"), "IBO/LiVe", ("IBO", "LiVe")),
    # Since 11/2026: Wilkens (Bürger Bündnis), Butzin (Echt Oldenburg), Wittfoot (Piraten).
    (("zukunft oldenburg",), "Zukunft Oldenburg", ("Bürger Bündnis", "Echt Oldenburg", "Piraten")),
]


#: Wählergemeinschaften früherer Räte, die allein standen. Nur für Personen:
#: ``normalize_party`` kennt sie weiter nicht, die Auswertung der Anträge auch
#: nicht. Verglichen wird das ganze Label — „FW Bürger Für Oldenburg" ist
#: nicht die Gruppe „Für Oldenburg" von 2024.
_VOTER_LISTS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(fraktion\s+)?(freie wähler|fw)\W*(bfo|bürger für oldenburg)"), "FW-BFO"),
    (re.compile(r"wfo(-fraktion)?"), "WFO"),
    # 2006/07, bevor aus ihr die WFO wurde — nicht die Freien Wähler von 2009.
    (re.compile(r"bfo(-fraktion)?"), "BFO"),
)


def classify_faction(raw: str | None) -> dict:
    """Ordnet ein Anwesenheits-Label ein — Partei, (Rats-)Gruppe oder parteilos —
    und hält Gruppen als Gruppen fest, statt sie auf eine Partei zu kollabieren.

    Rückgabe:
    - ``kind``: ``"party"`` | ``"group"`` | ``"independent"`` | ``"unknown"``
    - ``label``: Anzeigename (``"SPD"``, ``"FDP/Volt"``, ``"Für Oldenburg"``, ``"parteilos"``)
    - ``parties``: kanonische Mitglieds-Parteien (Partei → sich selbst; Gruppe →
      ihre Parteien; sonst leer)
    - ``group``: Gruppenname oder ``None``
    """
    kind, label, parties, group = _faction(raw)
    # Jedes Mal ein frisches dict samt Liste: Aufrufer dürfen es verändern,
    # der Zwischenspeicher darunter hält nur unveränderliche Tupel.
    return {"kind": kind, "label": label, "parties": list(parties), "group": group}


@functools.lru_cache(maxsize=4096)
def _faction(raw: str | None) -> tuple[str, str, tuple[str, ...], str | None]:
    if raw is None or not raw.strip():
        return ("independent", "parteilos", (), None)
    low = raw.strip().lower()
    for pattern, name in _VOTER_LISTS:
        if pattern.fullmatch(low):
            return ("party", name, (name,), None)
    if any(x in low for x in _NON_PARTY):
        return ("unknown", raw.strip(), (), None)
    for needles, name, members in _GROUPS:
        if all(n in low for n in needles):
            return ("group", name, tuple(members), name)
    p = normalize_party(raw)
    if p:
        return ("party", p, (p,), None)
    return ("unknown", raw.strip(), (), None)


def faction_label(raw: str | None) -> str | None:
    """Gruppen-bewusstes Anzeige-Label einer Person (Gruppenname statt kollabierter
    Einzelpartei). ``None`` für Verwaltung/Unbekanntes."""
    c = classify_faction(raw)
    return c["label"] if c["kind"] in ("party", "group", "independent") else None


def parties_for_faction(raw: str | None) -> list[str]:
    """Alle Parteien hinter einem Fraktions-/Gruppen-Label eines Antrags:
    „Gruppe FDP/Volt" → ["FDP", "Volt"] (der Antrag zählt für beide),
    „SPD-Fraktion" → ["SPD"]. Non-Partei-Labels (Verwaltung, Beiräte,
    Initiativen …) → leere Liste. Für ANTRÄGE gedacht — bei Personen
    (Anwesenheit) bleibt ``normalize_party`` richtig, denn eine Person gehört
    genau einer Fraktion an."""
    if not raw:
        return []
    low = raw.strip().lower()
    if not low or any(x in low for x in _NON_PARTY):
        return []
    return parties_in_text(raw)


def parties_in_text(text: str | None) -> list[str]:
    """Every recognised party mentioned in a free-text snippet (Anlagen-Label wie
    "Antrag SPD CDU Grüne FDP" oder erste PDF-Seite), in canonical order, deduped.

    Unlike ``normalize_party`` (whole-string, one label) this scans token-wise with
    word boundaries — "Begrünung" must NOT count as "Grüne". Non-party context is
    not filtered here; callers use this on Antrag documents where a party mention
    means authorship."""
    return list(_parties_in(text.lower())) if text else []


# "wfo"/"lkr" style tuples: any needle counts on its own.
_WORDS = [(re.compile(rf"(?<![a-zäöüß])(?:{'|'.join(map(re.escape, needles))})(?![a-zäöüß])"), label)
          for needles, label in _RULES]


@functools.lru_cache(maxsize=4096)
def _parties_in(low: str) -> tuple[str, ...]:
    return tuple(sorted({label for word, label in _WORDS if word.search(low)}, key=order_key))
