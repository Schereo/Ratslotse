"""What a table of the deep-research report says beyond its cells.

A table of values over time is hard to read on its own (Tim, 04.12.2026, on
the Hebesätze since 1980): the years in the first column do not step evenly —
four years between two rows, ten between the next two — so a jump looks
bigger or smaller than it is, and nobody sees at a glance where a column is
lowest and highest. This module works that out once, for every client:

- ``abstand``: how far each row lies from the one above („+4 Jahre“), when
  the first column is a time column (years or full dates, in one direction).
- ``delta``: per number column the change from the older to the newer row
  („+70 Pkt.“, „−1,2 Mio. €“), with its direction.
- ``min`` / ``max``: the rows with the lowest and highest value of a column.

It reads the cells as the model wrote them („1.250.000 €“, „57,3 Mio. €“,
„539 %“) and calculates with exactly these values — the change shown between
two rows is the difference of the two numbers one sees. Nothing is rounded.

Not the biggest change: with years missing between the rows, a change per
year cannot be honestly stated.
"""
from __future__ import annotations

import re
from datetime import date
from decimal import Decimal
from typing import Any

#: A cell that is a number with an optional unit: „539 %“, „1.250.000 €“, „−3,7 Mio. €“, „20“.
_NUMBER = re.compile(r"^([+−–-]?)\s*(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d+))?\s*(\D.*)?$")
_YEAR = re.compile(r"^(19|20)\d{2}$")
_DATE = re.compile(r"^(\d{1,2})\.(\d{1,2})\.(\d{4})$")
#: So few rows have no lowest and highest worth marking.
MIN_ROWS = 3


def _cell(value: Any) -> str:
    return " ".join(str(value if value is not None else "").split())


def parse_number(cell: str) -> tuple[Decimal, int, bool, str] | None:
    """A cell as (value, decimals, grouped, unit) — ``None`` if it is no plain number."""
    m = _NUMBER.match(cell)
    if not m:
        return None
    sign, whole, frac, unit = m.groups()
    value = Decimal(whole.replace(".", "") + ("." + frac if frac else ""))
    if sign in ("−", "–", "-"):
        value = -value
    return value, len(frac or ""), "." in whole, (unit or "").strip()


def _format(value: Decimal, decimals: int, grouped: bool) -> str:
    """A German number: decimal comma, thousands dot where the column uses one."""
    text = f"{abs(value):,.{decimals}f}" if grouped or abs(value) >= 10000 else f"{abs(value):.{decimals}f}"
    return text.replace(",", "\x00").replace(".", ",").replace("\x00", ".")


def _delta_text(diff: Decimal, decimals: int, grouped: bool, unit: str) -> str:
    if diff == 0:
        return "±0"
    # A difference of two percentages is counted in points, not in percent.
    einheit = "Pkt." if unit == "%" else unit
    return ("+" if diff > 0 else "−") + _format(diff, decimals, grouped) + (f" {einheit}" if einheit else "")


def _time_points(cells: list[str]) -> list[date] | None:
    """The first column as dates if every cell is a year or a full date."""
    out: list[date] = []
    for c in cells:
        if _YEAR.match(c):
            out.append(date(int(c), 1, 1))
            continue
        m = _DATE.match(c)
        if not m:
            return None
        try:
            out.append(date(int(m.group(3)), int(m.group(2)), int(m.group(1))))
        except ValueError:
            return None
    return out


def _gap_text(a: date, b: date, years_only: bool) -> str:
    """How far two rows lie apart: „+4 Jahre“, „+7 Monate“, „+12 Tage“."""
    days = abs((b - a).days)
    if years_only:
        n = abs(b.year - a.year)
        return f"+{n} Jahr" + ("e" if n != 1 else "")
    if days < 60:
        return f"+{days} Tag" + ("e" if days != 1 else "")
    months = round(days / 30.44)
    if months < 24:
        return f"+{months} Monate"
    years = round(days / 365.25)
    return f"+{years} Jahre"


def analyse(daten: dict) -> dict | None:
    """The reading aids of a table block — ``None`` if it has none to offer.

    ``{"abstand": [None, "+4 Jahre", …], "spalten": [None, {"min": [0],
    "max": [8], "delta": [None, {"text": "+70 Pkt.", "richtung": 1}, …]}, …]}``
    — one entry per row in ``abstand`` and in every ``delta`` (the first is
    ``None``: a row is compared with the one above), one per column in
    ``spalten`` (``None`` for a column that holds no numbers of one unit).
    """
    rows_raw = daten.get("zeilen")
    cols = daten.get("spalten")
    if not isinstance(rows_raw, list) or not isinstance(cols, list):
        return None
    rows = [[_cell(c) for c in r] for r in rows_raw if isinstance(r, list)]
    n, width = len(rows), len(cols)
    if n < 2 or width < 2:
        return None
    column = lambda j: [r[j] if j < len(r) else "" for r in rows]  # noqa: E731

    # The first column as time: all years or all dates, strictly in one direction.
    first = column(0)
    points = _time_points(first)
    ascending = None
    if points and len(set(points)) == n:
        if all(points[i] < points[i + 1] for i in range(n - 1)):
            ascending = True
        elif all(points[i] > points[i + 1] for i in range(n - 1)):
            ascending = False
    years_only = all(_YEAR.match(c) for c in first)
    abstand: list[str | None] = [None] * n
    if ascending is not None and points:
        abstand = [None] + [_gap_text(points[i - 1], points[i], years_only) for i in range(1, n)]

    spalten: list[dict | None] = [None] * width
    for j in range(1, width):
        parsed = [parse_number(c) for c in column(j)]
        if any(p is None for p in parsed):
            continue
        nums = [p for p in parsed if p is not None]
        units = {p[3] for p in nums}
        if len(units) != 1:
            continue
        unit = units.pop()
        values = [p[0] for p in nums]
        decimals = max(p[1] for p in nums)
        grouped = any(p[2] for p in nums)
        eintrag: dict[str, Any] = {"min": [], "max": [], "delta": [None] * n}
        if n >= MIN_ROWS and min(values) != max(values):
            eintrag["min"] = [i for i, v in enumerate(values) if v == min(values)]
            eintrag["max"] = [i for i, v in enumerate(values) if v == max(values)]
        if ascending is not None:
            for i in range(1, n):
                # From the older to the newer row, whichever way the table is sorted.
                diff = values[i] - values[i - 1] if ascending else values[i - 1] - values[i]
                eintrag["delta"][i] = {"text": _delta_text(diff, decimals, grouped, unit),
                                       "richtung": (diff > 0) - (diff < 0)}
        if eintrag["min"] or ascending is not None:
            spalten[j] = eintrag
    if ascending is None and not any(spalten):
        return None
    return {"abstand": abstand, "spalten": spalten}


def enrich(blocks: list[dict]) -> list[dict]:
    """Give every table block its reading aids (``daten.auswertung``), in place.
    The model does not write this field; whatever it put there is replaced."""
    for b in blocks:
        daten = b.get("daten")
        if b.get("typ") != "table" or not isinstance(daten, dict):
            continue
        daten.pop("auswertung", None)
        try:
            auswertung = analyse(daten)
        except (ArithmeticError, ValueError):
            auswertung = None
        if auswertung:
            daten["auswertung"] = auswertung
    return blocks
