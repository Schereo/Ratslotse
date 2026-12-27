"""Which session does a question mean when it names no day?

``qa.finde_sitzungen`` resolves "am 17.06.2026" and "die letzte Ratssitzung".
People also ask "Worum ging es im Verkehrsausschuss im Dezember 2026?" and
"Was hat der neue Rat in seiner ersten Sitzung entschieden?". Both name one
session just as clearly. Until 24.12.2026 neither was resolved: the similarity
search brought 5 of 23 agenda items, and the answer listed them as if that were
all (``docs/gold-messbuch.md``, "Geld und Sitzungen").

Pure functions on the text and a date, no database:

- :func:`periods_in` — the date ranges a question may mean, best first;
- :func:`first_session_since` — the start of the council term when the
  question asks for its first session.
"""
from __future__ import annotations

import calendar
import re
from datetime import date, timedelta

from council.geld import falte

_MONTHS = {"januar": 1, "februar": 2, "maerz": 3, "april": 4, "mai": 5, "juni": 6,
           "juli": 7, "august": 8, "september": 9, "oktober": 10, "november": 11, "dezember": 12}

#: "Dezember 2026", "Ende September", "Anfang Juni 2025" — on the folded text.
_MONTH = re.compile(r"\b(?:(anfang|mitte|ende) )?(" + "|".join(_MONTHS) + r")s?(?: (\d{4}))?\b")
#: "letzte Woche", "diesen Monat", "im naechsten Monat".
_RELATIVE = re.compile(r"\b(dies|letzt|vergangen|vorig|naechst|kommend)\w* (woche|monat)s?\b")
#: "seit Maerz 2026", "bis Ende Juni", "ab dem naechsten Monat": the edge of a
#: span, not the time of a session. "von … bis …" names two months anyway.
_SPAN_BEFORE = re.compile(r"\b(?:seit|bis|ab|vor|nach|zwischen|von)(?: (?:dem|der|den|zum|zur|diesem|dieser))?\s*$")
#: "am 21. Dezember 2026" is a day; ``qa._datum_in_frage`` reads it.
_DAY_BEFORE = re.compile(r"\b\d{1,2}\s*$")

#: Days of the month for "Anfang", "Mitte", "Ende" — overlapping on purpose:
#: the 11th is "Anfang" for one reader and "Mitte" for the next.
_THIRDS = {"anfang": (1, 12), "mitte": (9, 22), "ende": (19, 31)}

#: Words that name the time of a session and nothing it was about.
TIME_WORDS = frozenset(_MONTHS) | {"maerz", "anfang", "mitte", "ende", "monat", "monats", "woche"}

_FIRST = re.compile(r"\bkonstituierend\w*|\berste\w* (?:\w+ )?(?:\w*sitzung\w*|treffen|zusammenkunft)\b")
_NEW_COUNCIL = r"\bneu\w* (?:gewaehlt\w* )?(?:stadt)?rat(?:s|es)?\b"
_NEW_TERM = re.compile(
    r"\bkonstituierend\w*|" + _NEW_COUNCIL + r"|\bnach der (?:kommunal|rats)?wahl\b|"
    r"\bneu\w* (?:wahl|rats|amts|legislatur)periode\b")
#: "Was hat der neue Rat als Erstes beschlossen?"
_FIRST_THING = re.compile(_NEW_COUNCIL + r".*\bals erstes\b")
_YEAR = re.compile(r"\b(20\d{2})\b")


def _month(year: int, month: int, third: str | None = None) -> tuple[str, str]:
    last = calendar.monthrange(year, month)[1]
    start, end = _THIRDS.get(third or "", (1, 31))
    return date(year, month, start).isoformat(), date(year, month, min(end, last)).isoformat()


def periods_in(question: str, today: date, tense: str = "") -> list[tuple[str, str]]:
    """The date ranges (ISO, both ends included) the question may mean, in the
    order to try them. Empty when it names none, a span, or two of them.

    A month without a year is the closest one in the direction of ``tense``
    ("past", "future" or ""). "Ende September" comes with the whole September
    behind it: a session on the 16th is a better answer than none."""
    text = falte(question)
    months = {(m.group(1), m.group(2), m.group(3)) for m in _MONTH.finditer(text)
              if not _SPAN_BEFORE.search(text[:m.start()]) and not _DAY_BEFORE.search(text[:m.start()])}
    if len(list(_MONTH.finditer(text))) > 1 and len({m[1:] for m in months}) != 1:
        return []
    if months:
        third, name, year = sorted(months, key=str)[0]
        month = _MONTHS[name]
        if year:
            years = [int(year)]
        else:
            years = sorted((today.year - 1, today.year, today.year + 1),
                           key=lambda y: abs((date(y, month, 15) - today).days))
            if tense == "past":
                years = [y for y in years if date(y, month, 1) <= today]
            elif tense == "future":
                years = [y for y in years if _month(y, month)[1] >= today.isoformat()]
        out = []
        for y in years:
            if third:
                out.append(_month(y, month, third))
            out.append(_month(y, month))
        return out
    m = _RELATIVE.search(text)
    if not m or _SPAN_BEFORE.search(text[:m.start()]):
        return []
    step = {"dies": 0, "naechst": 1, "kommend": 1}.get(m.group(1), -1)
    if m.group(2) == "woche":
        monday = today - timedelta(days=today.weekday()) + timedelta(weeks=step)
        return [(monday.isoformat(), (monday + timedelta(days=6)).isoformat())]
    index = today.year * 12 + today.month - 1 + step
    return [_month(index // 12, index % 12 + 1)]


def term_start(on: date) -> date:
    """The first day of the council term ``on`` falls into: 1 November of the
    election years 2001, 2006, … (§ 47 NKomVG: five years, always this day)."""
    year = on.year - (on.year - 2001) % 5
    start = date(year, 11, 1)
    return start if on >= start else date(year - 5, 11, 1)


def first_session_since(question: str, today: date) -> str | None:
    """The start of the term (ISO) when the question asks for the FIRST session
    of a new council or committee, else ``None``. A year in the question picks
    the term it began in; any other year means something else ("die erste
    Sitzung 2025")."""
    text = falte(question)
    if not (_FIRST.search(text) and _NEW_TERM.search(text) or _FIRST_THING.search(text)):
        return None
    # Between the election in September and 1 November "the new council" is
    # the one that has not met yet.
    start = term_start(today + timedelta(days=61) if today.month in (9, 10) else today)
    years = {int(y) for y in _YEAR.findall(text)}
    if years:
        year = min(years)
        if len(years) > 1 or (year - 2001) % 5 or year > start.year:
            return None
        start = date(year, 11, 1)
    return start.isoformat()
