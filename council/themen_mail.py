"""Enriched topic alert mail (N2, "dein Thema kommt auf den Tisch").

Builds the per-item context for ``council.watcher._format_alert`` purely from
stored data — **no LLM calls in the mail path**. Everything here is best effort:
if any lookup fails, ``watcher._format_alert`` falls back to the plain agenda
list so an alert is never lost and the cron never stops.

Order per matched item:
1. Kicker (number, kind of item, applicant) and title: the plain-language
   headline of the card text, else the short title of the session page;
   linked to the item page when ``punkt-seite`` is on, else to the session
   at that TOP.
2. What it is about (1–2 plain sentences): the card text
   (``agenda_item_social``).
   Summaries that only restate the title are skipped.
3. Plain-language line ("Klartext"): what happens that evening and what comes
   next, derived strictly from ``council.course.item_type``, template ``kind``,
   committee role, ``council_deliberations`` and ``_vorlagen_wege``.
4. Dafür / Dagegen: only when stored arguments pass ``arguments.zeigen``
   (via ``store.item_arguments_view``), showing the single strongest dispute
   with one statement per side (<= 200 chars) and an "Alle Argumente" link.
5. At most one explained glossary term for the whole mail (``kern.glossar``),
   printed in full when <= 220 characters.
6. Main button and quiet council-info link, as before.
"""
from __future__ import annotations

import html
import re
from dataclasses import dataclass, field
from typing import Any

from kern import digest_email, features, glossar

from . import course, outcome_note
from .dringlichkeit import ist_dringlichkeitsantrag
from .ergebnisse import ERGEBNIS_WORT, decision_href, punkt_href, sitzung_href

# The colours and the mono face of the mail shell (kern/digest_email.py).
_BLAU = "#0764a6"
_TEXT = "#0f172a"
_GRAU = "#64748b"
_LINIE = "#e2e8f0"
_MONO = '"SF Mono",SFMono-Regular,Consolas,"Liberation Mono",Menlo,monospace'
_GRUEN = "#15803d"
_ROT = "#b91c1c"

_MONATE = (
    "Januar", "Februar", "März", "April", "Mai", "Juni",
    "Juli", "August", "September", "Oktober", "November", "Dezember",
)

# Max length of a full glossary explanation; longer entries are skipped for
# the next matching term instead of being truncated mid-sentence.
_GLOSSAR_MAX = 220

# Euro formatting: put "€" behind every euro amount.
_EURO_VOR_RE = re.compile(r"(?:€|EUR)\s*(\d[\d.,]*)")
_EURO_MILLIONEN_RE = re.compile(r"(\d[\d.,]*)\s+Millionen\s+(?:Euro|EUR)\b", re.IGNORECASE)
_EURO_MILLIARDEN_RE = re.compile(r"(\d[\d.,]*)\s+Milliarden\s+(?:Euro|EUR)\b", re.IGNORECASE)
_EURO_TAUSEND_RE = re.compile(r"(\d[\d.,]*)\s+Tausend\s+(?:Euro|EUR)\b", re.IGNORECASE)
_EURO_NACH_RE = re.compile(
    r"(\d[\d.,]*(?:\s*(?:Mio\.|Mrd\.|Tsd\.))?)\s*(?:Euro|EUR)\b",
    re.IGNORECASE,
)

# Abbreviations that end with a dot and must NOT trigger a sentence split.
_ABK_ENDE_RE = re.compile(
    r"(?:"
    r"\b(?:Nr|Abs|Art|Mio|Mrd|Tsd|Dr|Prof|Str|Az|gem|vgl|bzw|ca|rd|inkl|ggf|evtl|"
    r"max|min|usw|etc|Hr|Fr|St|Oldb|Co|Ltd|Inc|Anl|Abt|Fa|Kap|Lfd|Pos|Tab|Ziff|"
    r"z|d|u|s|S|Tel|geb|bzgl|insb|i\.d\.R|o\.ä|"
    r"Jan|Feb|Mär|Apr|Jun|Jul|Aug|Sep|Okt|Nov|Dez)"
    r"|\d+"
    r")\.$",
    re.IGNORECASE,
)

# Small German number words normalized to digits for title-restatement checks.
_ZAHLWOERTER: dict[str, str] = {
    "ein": "1", "eine": "1", "einer": "1", "eines": "1", "einem": "1", "einen": "1",
    "erste": "1", "ersten": "1", "erster": "1", "erstes": "1",
    "zwei": "2", "zweite": "2", "zweiten": "2", "zweiter": "2",
    "drei": "3", "dritte": "3", "dritten": "3", "dritter": "3",
    "vier": "4", "vierte": "4", "vierten": "4", "vierter": "4",
    "fuenf": "5", "fuenfte": "5", "fuenften": "5", "fuenfter": "5",
    "sechs": "6", "sechste": "6", "sechsten": "6",
    "sieben": "7", "siebte": "7", "siebten": "7",
    "acht": "8", "achte": "8", "achten": "8",
    "neun": "9", "neunte": "9", "neunten": "9",
    "zehn": "10", "zehnte": "10", "zehnten": "10",
    "elf": "11", "zwoelf": "12",
}

# Stopwords and procedural boilerplate that add no content beyond the title.
_LEERWOERTER: frozenset[str] = frozenset({
    "aber", "alle", "allem", "allen", "aller", "alles", "also", "andere", "anderen",
    "anliegen", "antrag", "antraege", "auch", "aufnahme", "ausschuss", "ausschusses", "beantragt",
    "befasst", "behandelt", "beim", "beraet", "beraten", "beratung", "bereich",
    "bereits", "bericht", "berichte", "berichtet", "berichtsantrag", "berichtsvorlage", "beruecksichtigt",
    "beschluss", "beschlussantrag", "besprochen", "dabei", "dafür", "dafuer", "damit",
    "danach", "dann", "darueber", "dazu", "dein", "deine", "deinem", "diese", "diesem",
    "diesen", "dieser", "dieses", "diskutiert", "dort", "dringlichkeitsantrag", "durch",
    "eigentlich", "eine", "einem", "einen", "einer", "eines", "entwurf", "erfolgt", "erhaelt",
    "etwa", "fachausschuss", "fordert", "forderung", "fraktion", "fraktionen", "fuer",
    "gegen", "geht", "geprueft", "gestellt", "gremium", "grundlage", "gruppe", "haben", "hier", "ihre", "ihrem",
    "ihren", "ihrer", "jahr", "jahre", "kann", "keine", "koennen", "massnahme",
    "massnahmen", "mehr", "muendlicher", "nach", "neue", "neuen", "neuer", "neues",
    "nicht", "noch", "oder", "oldenburg", "oldenburger", "pruefen", "pruefung",
    "punkt", "punkte", "rahmen", "rates", "rund", "schreiben", "sehr", "sein", "seine", "seinem",
    "seinen", "seiner", "sich", "sind", "sitzung", "soll", "sollen", "sowie", "stadt",
    "staedtische", "staedtischen", "steht", "stehen", "stellung", "strasse", "tagesordnung",
    "tagesordnungspunkt", "tagesordnungspunktes",
    "thema", "themen", "ueber", "unter", "verhandelt", "verwaltung", "verwaltungsentwurf",
    "vorgestellt", "vorgelegt", "vorlage", "vorzulegen", "weiter", "weitere", "weiteren",
    "werden", "wieder", "wird", "wurde", "wurden", "zuge", "zusammenhang",
    "abstimmung",
})

_ZAHL_RE = re.compile(r"\b\d+(?:[.,]\d+)*\b")


@dataclass
class ItemContext:
    """Resolved context for one agenda item — also inspected by the probe script."""
    item_number: str
    title: str
    href: str
    summary: str | None = None
    summary_source: str | None = None  # social | None
    klartext: str | None = None  # stations only: where it was, where it goes
    heute: str | None = None  # what happens at this session, short, for the kicker
    # {id, text, date, href}: the council's latest weighty decision on the
    # project or organisation this item belongs to.
    last_decision: dict[str, Any] | None = None
    has_next_station: bool = False
    dispute: dict[str, Any] | None = None  # {question, pro, contra}
    # What the app shows on the session page for this item (``session_course``):
    # the title without applicant and result suffix, the kind of item and the
    # applicant of a motion.
    short_title: str | None = None
    type_label: str | None = None
    applicant: str | None = None
    # The plain-language headline the card text was written for.
    headline: str | None = None
    # The reader's topics this item belongs to — set only when one mail carries
    # several topics (``watcher._format_alert``). Names are user input.
    topics: list[str] = field(default_factory=list)


@dataclass
class MailContext:
    """Resolved context for the whole N2 mail."""
    items: list[ItemContext] = field(default_factory=list)
    glossary: tuple[str, str] | None = None  # (term, short_explanation)


def _esc(text: str | None) -> str:
    return html.escape(str(text or ""), quote=True)


def _datum(iso: str | None) -> str:
    """``"2026-12-21"`` -> ``"21. Dezember"``."""
    teile = str(iso or "")[:10].split("-")
    if len(teile) != 3:
        return str(iso or "")
    try:
        return f"{int(teile[2])}. {_MONATE[int(teile[1]) - 1]}"
    except (ValueError, IndexError):
        return str(iso or "")


def euro_format(text: str) -> str:
    """Put ``€`` behind every euro amount (``50,60 Euro`` -> ``50,60 €``)."""
    t = _EURO_VOR_RE.sub(r"\1 €", text)
    t = _EURO_MILLIONEN_RE.sub(r"\1 Mio. €", t)
    t = _EURO_MILLIARDEN_RE.sub(r"\1 Mrd. €", t)
    t = _EURO_TAUSEND_RE.sub(r"\1 Tsd. €", t)
    t = _EURO_NACH_RE.sub(r"\1 €", t)
    return t


def _saetze(text: str) -> list[str]:
    """Split German prose into sentences without breaking on abbreviations or ordinals."""
    sauber = " ".join((text or "").split())
    if not sauber:
        return []
    teile: list[str] = []
    start = 0
    for m in re.finditer(r"([.!?])\s+(?=[A-ZÄÖÜ0-9„\"(§])", sauber):
        ende = m.start() + 1
        kandidat = sauber[start:ende]
        if m.group(1) == "." and _ABK_ENDE_RE.search(kandidat):
            continue
        teile.append(kandidat.strip())
        start = m.end()
    rest = sauber[start:].strip()
    if rest:
        teile.append(rest)
    return teile


def _kuerze_text(text: str, max_saetze: int = 2, max_zeichen: int = 260) -> str:
    """Keep 1–2 sentences within ``max_zeichen``; never cut mid-word."""
    saetze = _saetze(text)
    if not saetze:
        return ""
    gewaehlt: list[str] = []
    laenge = 0
    for s in saetze[:max_saetze]:
        neu = laenge + (1 if gewaehlt else 0) + len(s)
        if gewaehlt and neu > max_zeichen:
            break
        gewaehlt.append(s)
        laenge = neu
    ergebnis = " ".join(gewaehlt)
    if len(ergebnis) <= max_zeichen:
        return ergebnis
    schnitt = ergebnis[: max_zeichen - 1]
    if " " in schnitt:
        schnitt = schnitt.rsplit(" ", 1)[0]
    return schnitt.rstrip(" ,;:–—-") + "…"


def _falte(text: str) -> str:
    t = (text or "").lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        t = t.replace(a, b)
    return t


def _inhaltstokens(text: str) -> list[str]:
    rohe: list[str] = re.findall(r"[a-z0-9]+", _falte(text))
    out: list[str] = []
    for tok in rohe:
        norm = _ZAHLWOERTER.get(tok, tok)
        if norm.isdigit() or (len(norm) >= 4 and norm not in _LEERWOERTER):
            out.append(norm)
    return out


def wiederholt_nur_titel(title: str, text: str) -> bool:
    """True when ``text`` only paraphrases ``title`` without adding facts."""
    if not (text or "").strip():
        return True
    # Any new number (amount, count, date, percentage) not in the title is real info.
    titel_zahlen = set(_ZAHL_RE.findall(_falte(title))) | {
        _ZAHLWOERTER[w] for w in re.findall(r"[a-z]+", _falte(title)) if w in _ZAHLWOERTER
    }
    text_zahlen = set(_ZAHL_RE.findall(_falte(text)))
    if any(z not in titel_zahlen and len(z) >= 2 for z in text_zahlen):
        return False

    titel_tokens = _inhaltstokens(course.strip_result(title))
    text_tokens = _inhaltstokens(text)
    if not text_tokens:
        return True

    def abgedeckt(w: str) -> bool:
        for t in titel_tokens:
            if w == t or (len(w) >= 4 and (w in t or t in w)):
                return True
            if len(w) >= 5 and len(t) >= 5 and w[:5] == t[:5]:
                return True
        return False

    neu = [w for w in text_tokens if not abgedeckt(w)]
    if len(neu) <= 1:
        return True
    return len(neu) <= 2 and (len(neu) / len(text_tokens)) < 0.25


def item_href(ksinr: int, item_number: str, *, own_page: bool = True,
              punkt_seite_on: bool | None = None) -> str:
    """Link target for one agenda item — gated on the ``punkt-seite`` flag."""
    an = features.an("punkt-seite") if punkt_seite_on is None else punkt_seite_on
    if an and own_page:
        return punkt_href(ksinr, item_number)
    return sitzung_href(ksinr, [item_number])


def _im_gremium(committee: str) -> str:
    name = " ".join((committee or "").split())
    if not name:
        return "im Gremium"
    if ", " in name:
        teile = [t.strip() for t in name.split(", ") if t.strip()]
        if len(teile) == 2:
            return f"im {teile[0]} und {teile[1]}"
    return f"im {name}"


def _stationen_trennen(
    session_ksinr: int,
    session_date: str,
    session_committee: str,
    beratungen: list[dict],
    journey: list[dict],
) -> tuple[str | None, list[dict], list[dict]]:
    """Combine ``council_deliberations`` and ``_vorlagen_wege`` into
    ``(this_deliberation, earlier_stations, later_stations)``."""
    # Index outcomes from _vorlagen_wege by ksinr and (date, committee).
    outcome_by_ksinr: dict[int, str] = {}
    outcome_by_dc: dict[tuple[str, str], str] = {}
    for j in journey:
        o = j.get("outcome")
        if o:
            if j.get("ksinr"):
                outcome_by_ksinr[int(j["ksinr"])] = o
            if j.get("session_date") and j.get("committee"):
                outcome_by_dc[(j["session_date"], j["committee"])] = o

    # Merge deliberations (authoritative for planned future stations and result)
    # with any journey rows missing from deliberations.
    merged: list[dict] = []
    seen_keys: set[tuple[str, str]] = set()
    for b in beratungen:
        d = (b.get("date") or "")[:10]
        c = (b.get("committee") or "").strip()
        if not d or not c:
            continue
        k = b.get("ksinr")
        outcome = (outcome_by_ksinr.get(int(k)) if k else None) or outcome_by_dc.get((d, c))
        merged.append({
            "date": d,
            "committee": c,
            "result": b.get("result"),
            "ksinr": int(k) if k else None,
            "is_public": b.get("is_public"),
            "outcome": outcome,
        })
        seen_keys.add((d, c))
    for j in journey:
        d = (j.get("session_date") or "")[:10]
        c = (j.get("committee") or "").strip()
        if not d or not c or (d, c) in seen_keys:
            continue
        merged.append({
            "date": d,
            "committee": c,
            "result": None,
            "ksinr": int(j["ksinr"]) if j.get("ksinr") else None,
            "is_public": 1,
            "outcome": j.get("outcome"),
        })
        seen_keys.add((d, c))

    this_short = course.short_committee(session_committee)
    this_delib: str | None = None
    earlier: list[dict] = []
    later: list[dict] = []

    def _same_day_order(comm: str) -> int:
        short = course.short_committee(comm)
        if short == "Rat":
            return 2
        if short == "Verwaltungsausschuss":
            return 1
        return 0

    this_ord = _same_day_order(session_committee)
    for st in merged:
        is_this = (
            (st["ksinr"] is not None and st["ksinr"] == session_ksinr)
            or (st["date"] == session_date and course.short_committee(st["committee"]) == this_short)
        )
        if is_this:
            if st["result"]:
                this_delib = st["result"]
            continue
        if st["date"] > session_date:
            later.append(st)
        elif st["date"] < session_date:
            earlier.append(st)
        else:
            st_ord = _same_day_order(st["committee"])
            if st_ord > this_ord:
                later.append(st)
            elif st_ord < this_ord:
                earlier.append(st)
            # Same-day peer committee with equal rank: ambiguous order, skip.

    earlier.sort(key=lambda s: (s["date"], _same_day_order(s["committee"])))
    later.sort(key=lambda s: (s["date"], _same_day_order(s["committee"])))
    return this_delib, earlier, later


def klartext_zeile(
    *,
    title: str,
    committee: str,
    session_date: str,
    item_type: str,
    template_kind: str | None,
    this_delib: str | None,
    earlier: list[dict],
    later: list[dict],
    postponed: int,
    this_outcome: str | None,
    next_on_agenda: dict | None = None,
) -> tuple[str | None, str | None, bool]:
    """Build what happens tonight and the stations line strictly from data.

    Returns ``(heute, stationen, has_next_station)``: ``heute`` is a short
    label for the kicker ("Wird entschieden"), ``stationen`` the sentence
    about where the item was before and goes next. Never guesses where data is
    silent or contradictory. Respects recorded outcomes so a rejected or
    postponed item is never presented as decided.
    """
    is_rat = course.short_committee(committee) == "Rat"
    delib_low = (this_delib or "").lower()
    kind_low = (template_kind or "").lower()
    titel_sauber = course.strip_result(title)

    # 0. Outcome already recorded for THIS session (e.g. re-rendered past session
    # or title updated with "Beschluss: zurückgestellt/abgelehnt").
    if this_outcome:
        wort = ERGEBNIS_WORT.get(this_outcome)
        saetze: list[str] = []
        if this_outcome == "rejected":
            saetze.append("Wurde bereits abgelehnt.")
        elif this_outcome == "postponed":
            saetze.append("Wurde vertagt, noch nicht entschieden.")
        elif this_outcome == "settled":
            saetze.append("Gilt als behandelt, kein inhaltlicher Beschluss.")
        elif this_outcome == "no_decision":
            saetze.append("Ohne Beschluss geblieben.")
        elif this_outcome == "noted":
            saetze.append("Wurde zur Kenntnis genommen.")
        elif wort:
            saetze.append(f"Bereits {wort}.")
        if next_on_agenda and next_on_agenda.get("session_date"):
            saetze.append(f"Steht am {_datum(next_on_agenda['session_date'])} wieder auf der Tagesordnung.")
            return None, " ".join(saetze), True
        return None, (" ".join(saetze) or None), False

    # Filter later stations: keep deciding stations or public stations.
    entscheidung_spaeter = next(
        (s for s in later if "entscheid" in (s.get("result") or "").lower()),
        None,
    )
    naechste_oeff = next((s for s in later if s.get("is_public") != 0), None)
    naechste = entscheidung_spaeter or naechste_oeff

    # When the agenda title suffix (Beschluss vs. Bericht) contradicts the
    # deliberation kind (Kenntnisnahme vs. Entscheidung), stay silent on what
    # happens that evening and keep only the station sentence.
    titel_beschluss = bool(course.DECISION_SUFFIX_RE.search(titel_sauber))
    titel_bericht = bool(course.REPORT_SUFFIX_RE.search(titel_sauber))
    widerspruch = (
        (titel_beschluss and "kenntnis" in delib_low)
        or (titel_bericht and "entscheid" in delib_low)
        or (not delib_low and titel_beschluss and kind_low.startswith(("bericht", "personalbericht")))
        or (not delib_low and titel_bericht and kind_low.startswith("beschluss"))
    )

    teile: list[str] = []

    # A. What happens this evening — derived from item_type + deliberation + kind.
    if not widerspruch:
        if item_type == "decision":
            if "vorberat" in delib_low:
                teile.append("Vorberatung" if is_rat else "Ausschuss empfiehlt")
            elif "kenntnis" in delib_low:
                teile.append("Zur Kenntnis")
            elif entscheidung_spaeter and not is_rat:
                teile.append("Ausschuss empfiehlt")
            else:
                teile.append("Wird entschieden")
        elif item_type == "preliminary":
            if "vorberat" in delib_low:
                teile.append("Vorberatung" if is_rat else "Ausschuss empfiehlt")
            elif "kenntnis" in delib_low:
                teile.append("Zur Kenntnis")
            else:
                teile.append("Vorberatung")
        elif item_type == "report":
            if "entscheid" in delib_low:
                teile.append("Wird entschieden")
            elif "vorberat" in delib_low:
                teile.append("Vorberatung")
            elif (
                "kenntnis" in delib_low
                or (not delib_low and (kind_low.startswith(("bericht", "personalbericht"))
                                       or titel_bericht))
            ):
                teile.append("Bericht · keine Abstimmung")
        elif item_type == "motion":
            # Only state what the deliberation data says; never restate the
            # applicant/type from the title, and never say "keine Abstimmung"
            # from an attached Berichtsvorlage's Kenntnisnahme.
            if "entscheid" in delib_low:
                teile.append("Wird entschieden")
            elif "vorberat" in delib_low:
                teile.append("Vorberatung" if is_rat else "Ausschuss empfiehlt")
        else:
            if "entscheid" in delib_low:
                teile.append("Wird entschieden")
            elif "vorberat" in delib_low:
                teile.append("Vorberatung" if is_rat else "Ausschuss empfiehlt")
            elif "kenntnis" in delib_low:
                teile.append("Bericht · keine Abstimmung")

    heute = teile[0] if teile else None
    teile = []

    # B. What comes next (later station).
    has_next = False
    if naechste:
        has_next = True
        wo = _im_gremium(naechste["committee"])
        selber_tag = naechste["date"] == session_date
        if naechste is entscheidung_spaeter:
            if selber_tag:
                teile.append(f"Entschieden wird noch am selben Tag {wo}.")
            else:
                teile.append(f"Entschieden wird {wo} am {_datum(naechste['date'])}.")
        else:
            if selber_tag:
                teile.append(f"Steht am selben Tag auch {wo} auf der Tagesordnung.")
            else:
                teile.append(f"Weiter geht es {wo} am {_datum(naechste['date'])}.")

    # C. Postponed history or earlier station (when no later station crowds the line).
    if postponed > 0:
        vertagt_st = [s for s in earlier if s.get("outcome") == "postponed"]
        mal = {1: "einmal", 2: "zweimal", 3: "dreimal"}.get(postponed, f"{postponed}-mal")
        if postponed == 1 and vertagt_st:
            teile.append(f"War am {_datum(vertagt_st[-1]['date'])} bereits vertagt.")
        else:
            teile.append(f"War bereits {mal} vertagt.")
    elif earlier and not has_next:
        letzte = earlier[-1]
        wo = _im_gremium(letzte["committee"])
        selber_tag = letzte["date"] == session_date
        o = letzte.get("outcome")
        if o == "postponed":
            teile.append(f"Am {_datum(letzte['date'])} {wo} vertagt.")
        elif o == "rejected":
            teile.append(f"Am {_datum(letzte['date'])} {wo} abgelehnt.")
        elif o == "accepted" and "vorberat" in (letzte.get("result") or "").lower():
            teile.append(f"Am {_datum(letzte['date'])} {wo} empfohlen.")
        elif "vorberat" in (letzte.get("result") or "").lower():
            vorb = [s for s in earlier if "vorberat" in (s.get("result") or "").lower()]
            if len(vorb) >= 2:
                teile.append(f"Vorberaten in {len(vorb)} Ausschüssen, zuletzt am {_datum(vorb[-1]['date'])}.")
            elif selber_tag:
                teile.append(f"Zuvor am selben Tag {wo} vorberaten.")
            else:
                teile.append(f"Vorberaten {wo} am {_datum(letzte['date'])}.")
        else:
            if selber_tag:
                teile.append(f"Zuvor am selben Tag {wo}.")
            else:
                teile.append(f"Zuvor {wo} am {_datum(letzte['date'])}.")

    return heute, (" ".join(teile) or None), has_next


def _waehle_aussage(aussagen: list[dict]) -> dict | None:
    """Pick the single best statement on one side: prefer named faction, then speech."""
    if not aussagen:
        return None
    best = sorted(
        enumerate(aussagen),
        key=lambda pair: (
            0 if pair[1].get("party") else 1,
            0 if (pair[1].get("source") or {}).get("kind") == "speech" else 1,
            pair[0],
        ),
    )[0][1]
    text = euro_format(" ".join(str(best.get("text") or "").split()))
    if not text:
        return None
    if len(text) > 200:
        text = _kuerze_text(text, max_saetze=2, max_zeichen=200)
    return {"party": best.get("party"), "text": text}


def _staerkster_streitpunkt(args_view: dict | None) -> dict[str, Any] | None:
    """Return the one strongest dispute from ``store.item_arguments_view``, or ``None``."""
    if not args_view or not args_view.get("show_arguments"):
        return None
    issues = [
        iss for iss in (args_view.get("issues") or [])
        if iss.get("pro") and iss.get("contra")
    ]
    if issues:
        # Strongest dispute = most statements across both sides; ties keep first.
        best_idx = max(
            range(len(issues)),
            key=lambda i: (len(issues[i]["pro"]) + len(issues[i]["contra"]), -i),
        )
        iss = issues[best_idx]
        pro = _waehle_aussage(iss["pro"])
        contra = _waehle_aussage(iss["contra"])
        if pro and contra:
            q = euro_format(" ".join(str(iss.get("question") or "").split()))
            return {"question": q or None, "pro": pro, "contra": contra}
    further = args_view.get("further") or {}
    if further.get("pro") and further.get("contra"):
        pro = _waehle_aussage(further["pro"])
        contra = _waehle_aussage(further["contra"])
        if pro and contra:
            return {"question": None, "pro": pro, "contra": contra}
    return None


def _glossar_begriff(texte: list[str]) -> tuple[str, str] | None:
    """Find at most one specialist term across titles and displayed summaries.

    Prints the full explanation from ``kern/glossar.py`` without truncation;
    entries longer than ``_GLOSSAR_MAX`` are skipped for the next match.
    """
    gesamt = " ".join(t for t in texte if t)
    if not gesamt:
        return None
    for treffer in glossar.finde(gesamt, max_n=12):
        begriff = treffer["begriff"]
        if begriff in glossar.ALLTAG or begriff in glossar.MEHRDEUTIG:
            continue
        stichwoerter = glossar.BRAUCHT_UMFELD.get(begriff)
        if stichwoerter:
            gefaltet = gesamt.lower()
            if not any(w in gefaltet for w in stichwoerter):
                continue
        erklaerung = euro_format(" ".join(str(treffer["erklaerung"] or "").split()))
        if erklaerung and len(erklaerung) <= _GLOSSAR_MAX:
            return begriff, erklaerung
    return None


def _letzte_entscheidung(d: dict | None, gezeigt: set[int]) -> dict[str, Any] | None:
    """Shape the store row for the mail; ``None`` if this mail already shows it."""
    if not d or d["id"] in gezeigt:
        return None
    gezeigt.add(d["id"])
    saetze = _saetze(d.get("simple_summary") or "")
    if saetze:
        text = euro_format(saetze[0])
    else:
        titel = course.strip_result(d.get("title") or "") or (d.get("title") or "")
        text = f"{titel}: {ERGEBNIS_WORT.get(d.get('outcome') or '', 'entschieden')}."
    jahr = str(d.get("date") or "")[:4]
    return {"id": d["id"], "text": text, "date": f"{_datum(d.get('date'))} {jahr}".strip(),
            "href": decision_href(int(d["id"]))}


def _kurzfassung_waehlen(
    *,
    title: str,
    social: str | None,
    this_outcome: str | None,
) -> tuple[str | None, str | None]:
    """Pick the best usable summary in priority order:
    the card text (``agenda_item_social``), or nothing.

    Skips any text that only restates the title. Returns ``(text, source)``.
    """
    def _bereit(text: str, quelle: str) -> tuple[str, str]:
        sauber = euro_format(text)
        if this_outcome in outcome_note.NOT_ADOPTED:
            sauber = outcome_note.as_proposal(this_outcome, sauber)
        return sauber, quelle

    # Not ``agenda_item_summaries``: that sentence knows only the title, and it
    # is keyed by item number — after a renumbered agenda it described the
    # neighbouring item (4705 Ö 12.1: "Bolzplatz" under the allowance statute).
    kandidat = _kuerze_text(social or "", max_saetze=2, max_zeichen=260)
    if kandidat and not wiederholt_nur_titel(title, kandidat):
        return _bereit(kandidat, "social")

    # Not the proposed decision either: "Die Satzung … wird in der beigefügten
    # Fassung beschlossen" is the title again in official prose. No sentence
    # is better than that one.
    return None, None


def kontext_laden(
    session: Any,
    item_numbers: list[str],
    store: Any,
    *,
    punkt_seite_on: bool | None = None,
) -> MailContext:
    """Gather all stored context for the matched items of one session.

    Never invokes an LLM. Each lookup degrades cleanly when data is missing.
    """
    ksinr = int(session.ksinr)
    item_map = {i.item_number: i for i in session.agenda_items}

    social_map: dict[str, str] = {}
    headline_map: dict[str, str] = {}
    kurs_items: dict[str, dict] = {}
    decision_outcomes: dict[str, str] = {}

    if store is not None:
        try:
            social_map = store.agenda_social_texts(ksinr) or {}
        except Exception:  # noqa: BLE001
            social_map = {}
        try:
            headline_map = store.agenda_social_headlines(ksinr) or {}
        except Exception:  # noqa: BLE001
            headline_map = {}
        try:
            kurs = store.session_course(ksinr)
            kurs_items = (kurs or {}).get("items") or {}
        except Exception:  # noqa: BLE001
            kurs_items = {}
        try:
            for d in store.get_decisions(ksinr) or []:
                if d.get("kind") == "subvote" or not d.get("outcome"):
                    continue
                for teil in str(d.get("item_number") or "").split("/"):
                    nr_norm = re.sub(r"^\D+", "", teil).strip()
                    if nr_norm:
                        decision_outcomes.setdefault(nr_norm, str(d["outcome"]))
        except Exception:  # noqa: BLE001
            decision_outcomes = {}

    resolved: list[ItemContext] = []
    glossar_texte: list[str] = []
    gezeigt: set[int] = set()  # a decision is told once per mail

    for num in item_numbers:
        item = item_map.get(num)
        raw_title = (item.title if item else num) or num
        clean_title = course.strip_result(raw_title) or raw_title
        tn = ((getattr(item, "template_number", None) or "").strip() if item else "") or None
        kvonr = getattr(item, "kvonr", None) if item else None

        vorlage: dict | None = None
        beratungen: list[dict] = []
        if store is not None:
            try:
                if tn:
                    vorlage = store.get_vorlage_by_nr(tn)
                if vorlage is None and kvonr:
                    vorlage = store.get_vorlage(int(kvonr))
            except Exception:  # noqa: BLE001
                vorlage = None
            ziel_kvonr = (vorlage or {}).get("kvonr") or kvonr
            if ziel_kvonr:
                try:
                    beratungen = store.get_beratungen(int(ziel_kvonr)) or []
                except Exception:  # noqa: BLE001
                    beratungen = []

        ci = kurs_items.get(num) or {}
        journey = list(ci.get("journey") or [])
        if not journey and store is not None and tn:
            try:
                journey = store._vorlagen_wege([tn]).get(tn, [])
            except Exception:  # noqa: BLE001
                journey = []

        nr_blank = re.sub(r"^\D+", "", num or "").strip()
        this_outcome = decision_outcomes.get(nr_blank) or course.outcome_from_title(raw_title)

        this_delib, earlier, later = _stationen_trennen(
            ksinr, str(session.session_date or "")[:10], str(session.committee or ""),
            beratungen, journey,
        )

        # Item type: reuse session_course's item_type, else compute directly.
        if ci.get("type"):
            typ = str(ci["type"])
            postponed = int(ci.get("postponed") or 0)
            own_page = bool(ci.get("own_page", True))
            next_on_agenda = ci.get("next_on_agenda")
            short_title = ci.get("short_title")
            type_label = ci.get("type_label")
            applicant = ci.get("applicant")
        else:
            antrag = ist_dringlichkeitsantrag(num) or course.is_motion(clean_title)
            typ = course.item_type(
                raw_title, (vorlage or {}).get("kind"), this_delib, motion=antrag,
            )
            postponed = 0
            own_page = typ not in course.FRAME_TYPES
            next_on_agenda = None
            short_title = course.strip_applicant(clean_title) or clean_title
            type_label = course.TYPE_LABELS.get(typ)
            applicant = course.applicant(raw_title) if antrag else None

        href = item_href(ksinr, num, own_page=own_page, punkt_seite_on=punkt_seite_on)

        summary, summary_source = _kurzfassung_waehlen(
            title=clean_title,
            social=social_map.get(num),
            this_outcome=this_outcome,
        )

        heute, klartext, has_next = klartext_zeile(
            title=raw_title,
            committee=str(session.committee or ""),
            session_date=str(session.session_date or "")[:10],
            item_type=typ,
            template_kind=(vorlage or {}).get("kind"),
            this_delib=this_delib,
            earlier=earlier,
            later=later,
            postponed=postponed,
            this_outcome=this_outcome,
            next_on_agenda=next_on_agenda,
        )

        letzte = None
        ziel = (vorlage or {}).get("kvonr") or kvonr
        if store is not None and ziel:
            try:
                letzte = _letzte_entscheidung(
                    store.last_council_decision_for_template(
                        int(ziel), str(session.session_date or "")[:10]),
                    gezeigt,
                )
            except Exception:  # noqa: BLE001
                letzte = None

        dispute = None
        if store is not None:
            try:
                args_view = store.item_arguments_view(ksinr, num)
                dispute = _staerkster_streitpunkt(args_view)
            except Exception:  # noqa: BLE001
                dispute = None

        resolved.append(ItemContext(
            item_number=num,
            title=raw_title,
            href=href,
            summary=summary,
            summary_source=summary_source,
            klartext=klartext,
            heute=heute,
            last_decision=letzte,
            has_next_station=has_next,
            dispute=dispute,
            short_title=short_title or clean_title,
            type_label=type_label,
            applicant=applicant,
            headline=euro_format(" ".join(headline_map.get(num, "").split())) or None,
        ))
        # Only what the reader sees: a term from the official title that the
        # headline replaced would be explained without appearing in the mail.
        glossar_texte.append(resolved[-1].headline or resolved[-1].short_title or clean_title)
        if summary:
            glossar_texte.append(summary)

    return MailContext(items=resolved, glossary=_glossar_begriff(glossar_texte))


def _dispute_html(dispute: dict[str, Any], href: str) -> str:
    def _seite(label: str, farbe: str, aussage: dict[str, Any]) -> str:
        wer = f" ({_esc(aussage['party'])})" if aussage.get("party") else ""
        return (
            f"<div style='margin-top:4px'>"
            f"<span style='color:{farbe};font-weight:600'>{label}{wer}:</span> "
            f"{_esc(aussage['text'])}</div>"
        )

    frage = (
        f"<div style='font-weight:600;margin-bottom:2px'>{_esc(dispute['question'])}</div>"
        if dispute.get("question") else ""
    )
    mehr = (
        f"<div style='margin-top:5px'>"
        f"<a href='{_esc(digest_email.absolut(href))}' "
        f"style='color:{_BLAU};text-decoration:underline;font-size:13px'>Alle Argumente</a></div>"
    )
    return (
        f"<div style='margin-top:12px;padding-left:12px;border-left:2px solid {_LINIE};"
        f"font-size:13px;line-height:1.45'>"
        f"{frage}"
        f"{_seite('Dafür', _GRUEN, dispute['pro'])}"
        f"{_seite('Dagegen', _ROT, dispute['contra'])}"
        f"{mehr}</div>"
    )


def _kicker(it: ItemContext) -> str:
    """The quiet line above the title: what happens at this session, in plain
    words, then the item number.

    A Dringlichkeitsantrag is named for what
    it is; "DZT 1" is a number we assign ourselves.
    """
    dringlich = ist_dringlichkeitsantrag(it.item_number)
    # "FDP-Antrag" only repeats the kind; "Herrn" is the case the title used.
    wer = (it.applicant or "").replace(" Herrn ", " Herr ")
    if wer.endswith("-Antrag"):
        wer = ""
    if dringlich:
        teile = ["Dringlichkeitsantrag", wer, it.heute or ""]
    elif wer:
        teile = [it.type_label or "", wer, it.heute or "", it.item_number]
    else:
        # What happens tonight says more than the kind of paper; the kind
        # stands in where the data is silent about tonight.
        teile = [it.heute or it.type_label or "", it.item_number]
    return " · ".join(t for t in teile if t)


def _punkt_html(it: ItemContext) -> str:
    """One agenda item: kicker, short title, what it is about, what happens."""
    # The number never breaks across lines ("Ö" / "15.5").
    nr = _esc(it.item_number)
    kicker = _esc(_kicker(it)).replace(nr, f"<span style='white-space:nowrap'>{nr}</span>")
    bloecke = [
        f"<div style='font-family:{_MONO};font-size:11px;letter-spacing:.08em;"
        f"text-transform:uppercase;color:{_GRAU}'>{kicker}</div>",
        f"<div style='margin-top:5px'><a href='{_esc(digest_email.absolut(it.href))}' "
        f"style='color:{_TEXT};text-decoration:none;font-size:17px;font-weight:700;"
        f"line-height:1.3'>{_esc(it.headline or it.short_title or it.title)}</a></div>",
    ]
    if it.summary:
        bloecke.append(
            f"<div style='margin-top:6px;font-size:15px;line-height:1.5'>{_esc(it.summary)}</div>")
    if it.klartext:
        bloecke.append(
            f"<div style='margin-top:8px;color:{_GRAU};font-size:13px;line-height:1.45'>"
            f"{_esc(it.klartext)}</div>")
    if it.last_decision:
        ld = it.last_decision
        bloecke.append(
            f"<div style='margin-top:12px;padding-left:12px;border-left:2px solid {_LINIE};"
            f"font-size:13px;line-height:1.45'>"
            f"<div style='font-weight:600;margin-bottom:2px'>"
            f"Zuletzt im Rat entschieden, {_esc(ld['date'])}</div>"
            f"<a href='{_esc(digest_email.absolut(ld['href']))}' "
            f"style='color:{_TEXT};text-decoration:underline'>{_esc(ld['text'])}</a></div>")
    if it.dispute:
        bloecke.append(_dispute_html(it.dispute, it.href))
    if it.topics:
        # Three or more names turn the line into a list nobody reads.
        if len(it.topics) >= 3:
            zeile = f"{len(it.topics)} deiner Themen"
        else:
            wort = "Dein Thema" if len(it.topics) == 1 else "Deine Themen"
            zeile = f"{wort}: {_esc(', '.join(it.topics))}"
        bloecke.append(
            f"<div style='margin-top:8px;color:{_GRAU};font-size:13px;line-height:1.45'>"
            f"{zeile}</div>")
    return (f"<div style='margin-top:18px;padding-top:16px;border-top:1px solid {_LINIE}'>"
            f"{''.join(bloecke)}</div>")


def render_body(session: Any, ctx: MailContext) -> str:
    """Render the enriched N2 HTML body without raw newlines (safe for
    ``white-space:pre-wrap`` in standalone mails and bundles).

    One block per item instead of a bullet list: with a sentence and a status
    line under each title, bullets made three text sizes hang off one indent.
    The title is the short one from the session page, the kind of item stands
    in the kicker above it — the long official title repeated both.
    """
    wann = _datum(session.session_date)
    if getattr(session, "session_time", None):
        wann += f", {_esc(session.session_time)} Uhr"
    # One sentence before the session line: the mail otherwise opens with a
    # committee name and a date and never says why it came.
    n = len(ctx.items)
    intro = ("Zu deinen Themen steht ein Punkt auf der Tagesordnung:" if n == 1
             else f"Zu deinen Themen stehen {n} Punkte auf der Tagesordnung:")
    kopf = (
        f"{digest_email.einzel_absatz(intro)}"
        f"<p style='margin:0'><b>{_esc(session.committee)}</b>, {wann}</p>"
    )

    glossar_block = ""
    if ctx.glossary:
        begriff, erklaerung = ctx.glossary
        glossar_block = (
            f"<div style='margin-top:18px;padding-top:14px;border-top:1px solid {_LINIE};"
            f"color:{_GRAU};font-size:13px;line-height:1.45'>"
            f"<b>{_esc(begriff)}:</b> {_esc(erklaerung)}</div>"
        )

    return (
        kopf
        + "".join(_punkt_html(it) for it in ctx.items)
        + glossar_block
        + digest_email.knopf(sitzung_href(int(session.ksinr)), "Tagesordnung ansehen")
        + digest_email.nebenlink(_esc(session.url), "Im Ratsinformationssystem öffnen")
    )


def push_kurz(session: Any, item_numbers: list[str], limit: int = 180) -> str:
    """Short plain-text push preview — stays as compact as before enrichment."""
    item_map = {i.item_number: i for i in session.agenda_items}
    wann = _datum(session.session_date)
    if getattr(session, "session_time", None):
        wann += f", {session.session_time} Uhr"
    punkte = " · ".join(
        f"TOP {num} — {item_map[num].title if num in item_map else num}"
        for num in item_numbers
    )
    text = euro_format(f"{session.committee} am {wann}: {punkte}")
    text = " ".join(text.split())
    return (text[: limit - 1].rstrip() + "…") if len(text) > limit else text
