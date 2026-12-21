"""What every council mail needs: German dates and amounts, whole sentences, the
session as a calendar tile.

Shared by the topic mail (``themen_mail``), the agenda and change mail
(``tagesordnung_mail``), the results (``ergebnisse``) and the evening mails
(``abendmeldungen``). The HTML blocks themselves are in ``kern/digest_email.py``;
here is what knows the council. Nothing in this module calls a model.
"""
from __future__ import annotations

import html
import re
from datetime import date
from typing import Any

from kern import digest_email

from . import course
from .scraper import AgendaItem, CouncilSession

MONATE = (
    "Januar", "Februar", "März", "April", "Mai", "Juni",
    "Juli", "August", "September", "Oktober", "November", "Dezember",
)
WOCHENTAGE = ("Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag")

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

def datum(iso: str | None) -> str:
    """``"2026-12-21"`` -> ``"21. Dezember"``."""
    teile = str(iso or "")[:10].split("-")
    if len(teile) != 3:
        return str(iso or "")
    try:
        return f"{int(teile[2])}. {MONATE[int(teile[1]) - 1]}"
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


def saetze(text: str) -> list[str]:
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


def fett(text: str) -> str:
    """Escape, then set euro amounts in bold — what the eye looks for first."""
    return _BETRAG_RE.sub(lambda m: f"<b style='white-space:nowrap'>{m[0]}</b>", html.escape(text))


def rand(oben: int | None) -> str:
    """Space above an entry; ``None`` = a hairline to the one before."""
    return (f"margin-top:{oben}px" if oben is not None
            else "margin-top:20px;padding-top:18px;border-top:1px solid #e2e8f0")


def wochentag_datum(iso: str) -> str:
    """``"Dienstag, 1. Dezember"``."""
    try:
        return f"{WOCHENTAGE[date.fromisoformat(iso[:10]).weekday()]}, {datum(iso)}"
    except ValueError:
        return datum(iso)


def kachel(session: Any) -> str:
    """The session as a calendar tile: date, committee, weekday, time, place."""
    iso = str(session.session_date or "")[:10]
    zeit = f"{session.session_time} Uhr" if getattr(session, "session_time", None) else ""
    # "Kulturzentrum PFL, Peterstraße 3, Veranstaltungssaal": house and street.
    ort = ", ".join([t.strip() for t in (getattr(session, "location", "") or "").split(",")][:2])
    try:
        tag = date.fromisoformat(iso)
    except ValueError:
        return (f"<p style='margin:0'><b>{html.escape(session.committee)}</b>, "
                f"{html.escape(iso)} {html.escape(zeit)}</p>")
    wann = WOCHENTAGE[tag.weekday()] + (f", {zeit}" if zeit else "")
    return digest_email.terminkachel(iso, session.committee, [wann, ort])


def titel_kurz(title: str | None) -> str:
    """The official title without the parts a mail says elsewhere: applicant,
    recorded result, "- Beschluss"."""
    t = " ".join((title or "").split())
    ohne = course.strip_applicant(course.strip_result(t)) or t
    return re.sub(r"\s+[-–]\s+(?:Beschluss(?:fassung)?|(?:mündlicher )?Bericht)$", "", ohne) or ohne


def sitzung_laden(store: Any, ksinr: int) -> CouncilSession | None:
    """A stored session in the shape the scraper delivers."""
    row = store.get_session(ksinr)
    if not row:
        return None
    return CouncilSession(
        ksinr=int(row["ksinr"]),
        committee=str(row["committee"] or ""),
        session_date=str(row["session_date"] or ""),
        session_time=str(row.get("session_time") or ""),
        location=str(row.get("location") or ""),
        agenda_items=[
            AgendaItem(item_number=r["item_number"], title=r["title"],
                       template_number=r.get("template_number") or "", kvonr=r.get("kvonr"),
                       is_public=bool(r.get("is_public", 1)))
            for r in store.agenda_items(ksinr)
        ],
    )
