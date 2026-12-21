"""Enriched topic alert mail (N2, "dein Thema kommt auf den Tisch").

Builds the per-item context for ``council.watcher._format_alert`` purely from
stored data — **no LLM calls in the mail path**. Everything here is best effort:
if any lookup fails, ``watcher._format_alert`` falls back to the plain agenda
list so an alert is never lost and the cron never stops.

Layout, top to bottom:
1. One sentence naming the topics, then the session as a calendar tile.
2. With several topics the items stand grouped under them; an item two topics
   share stands once and names the other one.
3. Per item: badge (what happens at this session), number, headline of the card
   text (else the short title) linked to the item page, the card text
   (``agenda_item_social``), at most one explained term per mail, the way
   through the committees, the council's last weighty decision on the project,
   and the strongest dispute when stored arguments pass ``arguments.zeigen``.
4. Reports without a vote come last and short: half of the items in 27 real
   mails were reports, and they stood above the one motion that mattered.
5. Main button and quiet council-info link.
"""
from __future__ import annotations

import html
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import date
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
_TEXT_2 = "#475569"
_GRUEN = "#15803d"
_ROT = "#b91c1c"

_MONATE = (
    "Januar", "Februar", "März", "April", "Mai", "Juni",
    "Juli", "August", "September", "Oktober", "November", "Dezember",
)

_MONATE_KURZ = ("Jan.", "Feb.", "März", "Apr.", "Mai", "Juni",
                "Juli", "Aug.", "Sep.", "Okt.", "Nov.", "Dez.")
_WOCHENTAGE = ("Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag")

# What happens at this session, as the badge says it (``klartext_zeile``).
_ENTSCHEIDUNG = "Wird entschieden"
_BERICHT = "Bericht · keine Abstimmung"
_KENNTNIS = "Zur Kenntnis"

# Earlier stations shown before the rest is only counted.
_MAX_FRUEHER = 3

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

# The share of an amount that already carries its "€" in the same sentence.
_EURO_DAVON_RE = re.compile(
    r"(€[^.!?€]*\bdavon (?:rund |etwa |bis zu )?\d[\d.,]*) (Millionen|Milliarden|Mio\.|Mrd\.)"
    r"(?= (?:aus|für|in|als|über|von|durch)\b)", re.IGNORECASE)
_KURZ_EINHEIT = {"millionen": "Mio.", "mio.": "Mio.", "milliarden": "Mrd.", "mrd.": "Mrd."}
# Amounts in already escaped text, set in bold.
_BETRAG_RE = re.compile(r"(?:\d[\d.,]* (?:oder|bis) )?\d[\d.,]*(?: (?:Mio\.|Mrd\.|Tsd\.))? €")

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
    klartext: str | None = None  # what neither badge nor stations can say
    heute: str | None = None  # what happens at this session, short, for the badge
    # (where, when, state) for ``digest_email.stationen``; empty when this
    # session is the only one.
    stationen: list[tuple[str, str, str]] = field(default_factory=list)
    glossary: tuple[str, str] | None = None  # (term, short_explanation)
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
    # The reader's topics this item belongs to (``watcher._alert_kontext``).
    # Names are user input.
    topics: list[str] = field(default_factory=list)


@dataclass
class MailContext:
    """Resolved context for the whole N2 mail."""
    items: list[ItemContext] = field(default_factory=list)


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
    # "1,735 Mio. € für Investitionen, davon 1,685 Millionen aus Krediten"
    return _EURO_DAVON_RE.sub(lambda m: f"{m[1]} {_KURZ_EINHEIT[m[2].lower()]} €", t)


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


def gremium_kurz(name: str | None) -> str:
    """A committee name for a table row or a subject line.

    ``course.short_committee`` alone drops the word "Ausschuss", which reads
    well on a chip but not in "Verkehr entscheidet am 14. Dezember".
    """
    voll = " ".join((name or "").split())
    kurz = course.short_committee(voll)
    if kurz == "Rat" or " " not in voll:
        return kurz if kurz == "Rat" else voll
    if voll.startswith("Betriebsausschuss"):
        return "Betriebsausschuss " + kurz.removeprefix("Betrieb ")
    if voll.startswith("Ausschuss für Finanzen"):
        return "Finanzausschuss"
    return f"Ausschuss {kurz}" if voll.startswith("Ausschuss für") else voll


def _datum_kurz(iso: str, bezug: str) -> str:
    """``2. Dez.``, with the year only when it is not the session's."""
    try:
        jahr, monat, tag = (int(x) for x in iso[:10].split("-"))
        text = f"{tag}. {_MONATE_KURZ[monat - 1]}"
    except (ValueError, IndexError):
        return iso
    return text if iso[:4] == bezug[:4] else f"{text} {jahr}"


def _kachel(session: Any) -> str:
    """The session as a calendar tile: date, committee, weekday, time, place."""
    iso = str(session.session_date or "")[:10]
    zeit = f"{session.session_time} Uhr" if getattr(session, "session_time", None) else ""
    # "Kulturzentrum PFL, Peterstraße 3, Veranstaltungssaal": house and street.
    ort = ", ".join([t.strip() for t in (getattr(session, "location", "") or "").split(",")][:2])
    try:
        tag = date.fromisoformat(iso)
    except ValueError:
        return f"<p style='margin:0'><b>{_esc(session.committee)}</b>, {_esc(iso)} {_esc(zeit)}</p>"
    wann = _WOCHENTAGE[tag.weekday()] + (f", {zeit}" if zeit else "")
    return digest_email.terminkachel(
        _MONATE_KURZ[tag.month - 1].rstrip(".").upper(), str(tag.day), session.committee, [wann, ort])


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
    later: list[dict],
    this_outcome: str | None,
    next_on_agenda: dict | None = None,
) -> tuple[str | None, str | None, bool]:
    """Build what happens at this session strictly from data.

    Returns ``(heute, ergebnis, has_next)``: ``heute`` is the badge ("Wird
    entschieden"), ``ergebnis`` a sentence when the item already has an
    outcome. Never guesses where data is silent or contradictory. Respects recorded outcomes so a rejected or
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

    entscheidung_spaeter = any(_entscheidet(s) for s in later)

    # When the agenda title suffix (Beschluss vs. Bericht) contradicts the
    # deliberation kind (Kenntnisnahme vs. Entscheidung), stay silent on what
    # happens that evening; the stations still show.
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
                teile.append(_KENNTNIS)
            elif entscheidung_spaeter and not is_rat:
                teile.append("Ausschuss empfiehlt")
            else:
                teile.append(_ENTSCHEIDUNG)
        elif item_type == "preliminary":
            if "vorberat" in delib_low:
                teile.append("Vorberatung" if is_rat else "Ausschuss empfiehlt")
            elif "kenntnis" in delib_low:
                teile.append(_KENNTNIS)
            else:
                teile.append("Vorberatung")
        elif item_type == "report":
            if "entscheid" in delib_low:
                teile.append(_ENTSCHEIDUNG)
            elif "vorberat" in delib_low:
                teile.append("Vorberatung")
            elif (
                "kenntnis" in delib_low
                or (not delib_low and (kind_low.startswith(("bericht", "personalbericht"))
                                       or titel_bericht))
            ):
                teile.append(_BERICHT)
        elif item_type == "motion":
            # Only state what the deliberation data says; never restate the
            # applicant/type from the title, and never say "keine Abstimmung"
            # from an attached Berichtsvorlage's Kenntnisnahme.
            if "entscheid" in delib_low:
                teile.append(_ENTSCHEIDUNG)
            elif "vorberat" in delib_low:
                teile.append("Vorberatung" if is_rat else "Ausschuss empfiehlt")
        else:
            if "entscheid" in delib_low:
                teile.append(_ENTSCHEIDUNG)
            elif "vorberat" in delib_low:
                teile.append("Vorberatung" if is_rat else "Ausschuss empfiehlt")
            elif "kenntnis" in delib_low:
                teile.append(_BERICHT)

    return (teile[0] if teile else None), None, bool(_kommende(later))


def _entscheidet(station: dict) -> bool:
    return "entscheid" in (station.get("result") or "").lower()


def _kommende(later: list[dict]) -> list[dict]:
    """Later stations worth naming: public ones, and whoever decides."""
    return [s for s in later if s.get("is_public") != 0 or _entscheidet(s)]


def stationen_zeilen(
    *, committee: str, session_date: str, heute: str | None,
    earlier: list[dict], later: list[dict],
) -> list[tuple[str, str, str]]:
    """The way through the committees as rows; empty when there is only tonight."""
    kommend = _kommende(later)
    if not earlier and not kommend:
        return []

    def zeile(st: dict, stand: str) -> tuple[str, str, str]:
        name = gremium_kurz(st["committee"])
        if stand == "kommt":
            name += " entscheidet" if _entscheidet(st) else ""
        elif st.get("outcome") in ("postponed", "rejected"):
            name += f" · {ERGEBNIS_WORT[st['outcome']]}"
        elif st.get("outcome") == "accepted" and "vorberat" in (st.get("result") or "").lower():
            name += " · empfohlen"
        return name, _datum_kurz(st["date"], session_date), stand

    zeilen: list[tuple[str, str, str]] = []
    mehr = len(earlier) - _MAX_FRUEHER
    if mehr > 0:
        zeilen.append(("eine Beratung davor" if mehr == 1 else f"{mehr} Beratungen davor", "", "war"))
    zeilen += [zeile(st, "war") for st in earlier[-_MAX_FRUEHER:]]
    zeilen.append((gremium_kurz(committee) + (" entscheidet" if heute == _ENTSCHEIDUNG else ""),
                   _datum_kurz(session_date, session_date), "jetzt"))
    return zeilen + [zeile(st, "kommt") for st in kommend]


def _vertagt_satz(postponed: int, earlier: list[dict]) -> str | None:
    """How often the item was postponed, unless the rows already show each time."""
    sichtbar = sum(1 for s in earlier[-_MAX_FRUEHER:] if s.get("outcome") == "postponed")
    if postponed <= sichtbar:
        return None
    mal = {1: "einmal", 2: "zweimal", 3: "dreimal"}.get(postponed, f"{postponed}-mal")
    return f"War bereits {mal} vertagt."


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
    # Always with the year: up to twelve months back crosses the turn of the year.
    return {"id": d["id"], "text": text, "date": _datum_kurz(str(d.get("date") or ""), ""),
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

        datum = str(session.session_date or "")[:10]
        heute, klartext, has_next = klartext_zeile(
            title=raw_title,
            committee=str(session.committee or ""),
            session_date=datum,
            item_type=typ,
            template_kind=(vorlage or {}).get("kind"),
            this_delib=this_delib,
            later=later,
            this_outcome=this_outcome,
            next_on_agenda=next_on_agenda,
        )
        weg: list[tuple[str, str, str]] = []
        if not this_outcome:
            weg = stationen_zeilen(committee=str(session.committee or ""), session_date=datum,
                                   heute=heute, earlier=earlier, later=later)
            klartext = _vertagt_satz(postponed, earlier)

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
            stationen=weg,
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
        resolved[-1].glossary = _glossar_begriff([_titel(resolved[-1]), summary or ""])

    return MailContext(items=resolved)


def _titel(it: ItemContext) -> str:
    titel = it.headline or it.short_title or it.title
    if it.heute != _BERICHT:
        return titel
    # The badge already says "Bericht"; the official title need not repeat it.
    return re.sub(r"\s+[-–]\s+(?:mündlicher )?Bericht$", "", titel) or titel


def _link(it: ItemContext, groesse: int, gewicht: int) -> str:
    return (f"<a href='{_esc(digest_email.absolut(it.href))}' style='color:{_TEXT};"
            f"text-decoration:none;font-size:{groesse}px;font-weight:{gewicht};line-height:1.3'>"
            f"{digest_email.pfeil(_esc(_titel(it)))}</a>")


def _fett(text: str) -> str:
    """Escape, then set euro amounts in bold — what the eye looks for first."""
    return _BETRAG_RE.sub(lambda m: f"<b style='white-space:nowrap'>{m[0]}</b>", _esc(text))


def _zeile(text_html: str, abstand: int = 8) -> str:
    return (f"<div style='margin-top:{abstand}px;color:{_GRAU};font-size:13px;line-height:1.45'>"
            f"{text_html}</div>")


def _dispute_html(dispute: dict[str, Any], href: str) -> str:
    def _seite(label: str, farbe: str, aussage: dict[str, Any]) -> str:
        wer = f" ({_esc(aussage['party'])})" if aussage.get("party") else ""
        return (
            f"<div style='margin-top:4px'>"
            f"<span style='color:{farbe};font-weight:600'>{label}{wer}:</span> "
            f"{_esc(aussage['text'])}</div>"
        )

    frage = (
        f"<div style='font-weight:600'>{_esc(dispute['question'])}</div>"
        if dispute.get("question") else ""
    )
    return digest_email.kasten(
        f"{frage}"
        f"{_seite('Dafür', _GRUEN, dispute['pro'])}"
        f"{_seite('Dagegen', _ROT, dispute['contra'])}"
        f"<div style='margin-top:5px'><a href='{_esc(digest_email.absolut(href))}' "
        f"style='color:{_BLAU};font-weight:600;text-decoration:none'>Alle Argumente &rarr;</a></div>"
    )


def _entscheidung_html(ld: dict[str, Any]) -> str:
    return digest_email.kasten(
        f"<div style='color:{_TEXT_2}'>Zuletzt im Rat entschieden · {_esc(ld['date'])}</div>"
        f"<a href='{_esc(digest_email.absolut(ld['href']))}' style='color:{_TEXT};text-decoration:none'>"
        f"{_esc(ld['text'])} <span style='color:{_BLAU};font-weight:600;white-space:nowrap'>"
        "Beschluss &rarr;</span></a>"
    )


def _auch_zu(namen: list[str]) -> str:
    """The other topics an item belongs to, besides the one it stands under."""
    if not namen:
        return ""
    # Three or more names turn the line into a list nobody reads.
    if len(namen) >= 3:
        return _zeile(f"Auch zu {len(namen)} weiteren deiner Themen")
    wort = "deinem Thema" if len(namen) == 1 else "deinen Themen"
    return _zeile(f"Auch zu {wort} {_und(namen)}")


def _und(namen: list[str]) -> str:
    return " und ".join(f"<b>{_esc(n)}</b>" for n in namen)


def _abzeichen(it: ItemContext) -> tuple[str, str]:
    """``(badge, line under the title)``: what happens tonight, and whose motion.

    The kind of paper stands in the badge only where the data is silent about
    tonight; otherwise it moves down to the applicant.
    """
    art = "Dringlichkeitsantrag" if ist_dringlichkeitsantrag(it.item_number) else (it.type_label or "")
    # "FDP-Antrag" only repeats the kind; "Herrn" is the case the title used.
    wer = (it.applicant or "").replace(" Herrn ", " Herr ")
    if wer.endswith("-Antrag"):
        wer = ""
    text = it.heute or art
    farbe = {_ENTSCHEIDUNG: "voll", _BERICHT: "grau", _KENNTNIS: "grau"}.get(it.heute or "", "hell")
    unter = " · ".join(t for t in (art if it.heute and "antrag" in art.lower() else "", wer) if t)
    return (digest_email.pille(text, farbe) if text else ""), unter


def _rand(oben: int | None) -> str:
    """Space above an entry; ``None`` = a hairline to the one before."""
    return (f"margin-top:{oben}px" if oben is not None
            else f"margin-top:20px;padding-top:18px;border-top:1px solid {_LINIE}")


def _punkt_html(it: ItemContext, *, oben: int | None, auch: list[str],
                glossar_eintrag: tuple[str, str] | None) -> str:
    """One agenda item in full."""
    pille, unter = _abzeichen(it)
    # "DZT 1" is a number we assign ourselves; nobody can look it up.
    nr = "" if ist_dringlichkeitsantrag(it.item_number) else it.item_number
    teile = [
        "<table role='presentation' cellpadding='0' cellspacing='0' border='0' width='100%' "
        f"style='width:100%'><tr><td>{pille}</td>"
        f"<td align='right' style='font-size:12px;color:{_GRAU};white-space:nowrap'>{_esc(nr)}</td>"
        "</tr></table>",
        f"<div style='margin-top:8px;line-height:1.3'>{_link(it, 18, 700)}</div>",
    ]
    if unter:
        teile.append(_zeile(_esc(unter), 3))
    if it.summary:
        teile.append(
            f"<div style='margin-top:6px;font-size:15px;line-height:1.5'>{_fett(it.summary)}</div>")
    if glossar_eintrag:
        begriff, erklaerung = glossar_eintrag
        teile.append(_zeile(f"<b>{_esc(begriff)}:</b> {_esc(erklaerung)}"))
    if it.klartext:
        teile.append(_zeile(_esc(it.klartext)))
    if it.stationen:
        teile.append(digest_email.stationen(it.stationen))
    if it.last_decision:
        teile.append(_entscheidung_html(it.last_decision))
    if it.dispute:
        teile.append(_dispute_html(it.dispute, it.href))
    teile.append(_auch_zu(auch))
    rand = _rand(oben)
    return f"<div style='{rand}'>{''.join(teile)}</div>"


def _nur_bericht(it: ItemContext) -> bool:
    """A report that ends here: nothing decided, nothing to follow."""
    return it.heute == _BERICHT and not (it.has_next_station or it.dispute or it.last_decision)


def _berichte_html(berichte: list[ItemContext], *, oben: int | None, auch: dict[str, list[str]]) -> str:
    """Reports without a vote: title and one sentence each, under one badge."""
    n = len(berichte)
    rand = _rand(oben)
    kopf = digest_email.pille(_BERICHT if n == 1 else f"{n} Berichte · keine Abstimmung", "grau")
    zeilen = ""
    for it in berichte:
        satz = (_saetze(it.summary or "") or [""])[0]
        zeilen += (
            f"<div style='margin-top:12px;line-height:1.35'>{_link(it, 15, 600)}"
            + (f"<div style='margin-top:3px;font-size:14px;line-height:1.45;color:{_TEXT_2}'>"
               f"{_fett(satz)}</div>" if satz else "")
            + _auch_zu(auch.get(it.item_number, [])) + "</div>"
        )
    return f"<div style='{rand}'>{kopf}{zeilen}</div>"


def gruppieren(items: list[ItemContext]) -> list[tuple[str, list[ItemContext]]]:
    """Items under the reader's topics: ``[(topic, items)]``, each item once.

    An item two topics share goes under the one with more items in this mail,
    so topics that overlap do not fall apart into groups of one. A single
    group without a name when there is nothing to tell apart. Groups that hold
    more than reports come first.
    """
    if len({n for it in items for n in it.topics}) < 2 or len({tuple(it.topics) for it in items}) < 2:
        return [("", items)]
    haeufig = Counter(n for it in items for n in it.topics)
    gruppen: dict[str, list[ItemContext]] = {}
    for it in items:
        gruppen.setdefault(max(it.topics, key=lambda n: haeufig[n], default=""), []).append(it)
    return sorted(gruppen.items(), key=lambda g: all(_nur_bericht(it) for it in g[1]))


def _intro(ctx: MailContext) -> str:
    """Why the mail came: the topics by name, as long as the names stay readable."""
    namen = list(dict.fromkeys(n for it in ctx.items for n in it.topics))
    n = len(ctx.items)
    punkte = "steht ein Punkt" if n == 1 else f"stehen {n} Punkte"
    if len(namen) == 1:
        wem = f"deinem Thema {_und(namen)}"
    elif len(namen) == 2:
        wem = f"deinen Themen {_und(namen)}"
    else:
        wem = f"{len(namen)} deiner Themen" if namen else "deinen Themen"
    return f"Zu {wem} {punkte} auf der Tagesordnung."


def titel(session: Any, ctx: MailContext) -> str:
    """Subject and push title: topic first, then who decides when.

    "entscheidet" only when every topic in the subject has an item that gets
    decided — otherwise it promises a vote to a topic that is only reported on.
    """
    namen = list(dict.fromkeys(n for it in ctx.items for n in it.topics))
    entschieden = {n for it in ctx.items if it.heute == _ENTSCHEIDUNG for n in it.topics}
    was = " und ".join(namen) if len(namen) <= 2 else f"{len(namen)} deiner Themen"
    wer, wann = gremium_kurz(session.committee), _datum(session.session_date)
    if namen and entschieden == set(namen):
        return f"{was}: {wer} entscheidet am {wann}"
    return f"{was or 'Dein Thema'}: am {wann} im {wer}"


def render_body(session: Any, ctx: MailContext) -> str:
    """Render the enriched N2 HTML body without raw newlines (safe for
    ``white-space:pre-wrap`` in standalone mails and bundles)."""
    # Reports are cut to one sentence where they would crowd out the rest;
    # a mail that has nothing but one or two of them shows them in full.
    kurz = [it for it in ctx.items if _nur_bericht(it)]
    if len(kurz) == len(ctx.items) and len(kurz) <= 2:
        kurz = []
    kurz_nr = {it.item_number for it in kurz}

    teile = [digest_email.einzel_absatz(_intro(ctx)), _kachel(session)]
    erklaert = False
    for name, items in gruppieren(ctx.items):
        if name:
            teile.append(digest_email.gruppenkopf(
                name, "1 Punkt" if len(items) == 1 else f"{len(items)} Punkte"))
            auch = {it.item_number: [n for n in it.topics if n != name] for it in items}
        else:
            auch = {}
        # Under a group heading the first item stands closer than under the tile.
        oben = 14 if name else 22
        voll = [it for it in items if it.item_number not in kurz_nr]
        for i, it in enumerate(voll):
            # One explained term per mail, at the first item that uses it.
            eintrag = None if erklaert else it.glossary
            erklaert = erklaert or bool(eintrag)
            teile.append(_punkt_html(it, oben=oben if i == 0 else None, auch=auch.get(it.item_number, []),
                                     glossar_eintrag=eintrag))
        berichte = [it for it in items if it.item_number in kurz_nr]
        if berichte:
            teile.append(_berichte_html(berichte, oben=None if voll else oben, auch=auch))
    teile.append(digest_email.knopf(sitzung_href(int(session.ksinr)), "Ganze Tagesordnung ansehen"))
    teile.append(digest_email.nebenlink(_esc(session.url), "Im Ratsinformationssystem öffnen"))
    return "".join(teile)


def push_kurz(session: Any, item_numbers: list[str], limit: int = 180,
              ctx: MailContext | None = None) -> str:
    """Short plain-text push preview.

    With ``ctx`` the push title already names committee and date, so the text
    only adds the time and the headlines; without it, it says all of it.
    """
    zeit = f"{session.session_time} Uhr" if getattr(session, "session_time", None) else ""
    if ctx is not None:
        # What gets decided first: the preview is cut off after two lines.
        folge = sorted(ctx.items, key=_nur_bericht)
        text = (f"{zeit}: " if zeit else "") + " · ".join(_titel(it) for it in folge)
    else:
        item_map = {i.item_number: i for i in session.agenda_items}
        wann = _datum(session.session_date) + (f", {zeit}" if zeit else "")
        punkte = " · ".join(
            f"TOP {num} — {item_map[num].title if num in item_map else num}"
            for num in item_numbers
        )
        text = f"{session.committee} am {wann}: {punkte}"
    text = " ".join(euro_format(text).split())
    return (text[: limit - 1].rstrip() + "…") if len(text) > limit else text
