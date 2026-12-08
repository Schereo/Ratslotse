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
#: The unit starts with a letter or a sign — „12.01.2027“, „2024/25“ or
#: „18:00“ are no number „12“ with the unit „.01.2027“.
_NUMBER = re.compile(r"^([+−–-]?)\s*(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d+))?\s*([%€$°²³A-Za-zÄÖÜäöüß].*)?$")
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


# --- Tables in the quick answer („Frag den Rat“, flag ``antwort-tabellen``) ---
#
# There the model writes a Markdown table into the answer text instead of a
# table block. Web (``lib/antwort-tabelle.ts``) and app
# (``QuestionsView.swift``, ``questionAnswerTable``) cut it the same way as
# this code, so the i-th analysis belongs to the i-th table they draw; both
# still check row and column counts and drop an analysis that does not fit.

#: A citation in the answer text: „[123]“, „[123, 456]“, „[A2]“.
_CITATION = re.compile(r"\s*\[(?:A\d{1,2}|\d[^\]\n]{0,160})\]")
_SEPARATOR = re.compile(r"[|:\-\s]+")


def _md_cells(line: str) -> list[str]:
    t = line.strip()
    if t.startswith("|"):
        t = t[1:]
    if t.endswith("|"):
        t = t[:-1]
    return [c.strip() for c in t.split("|")]


def _md_separator(line: str) -> bool:
    t = line.strip()
    return "-" in t and _SEPARATOR.fullmatch(t) is not None


def _md_table(lines: list[str]) -> dict | None:
    """One block of table lines → ``{"spalten", "zeilen"}``, every row as wide as the head."""
    real = [z.strip() for z in lines if z.strip()]
    if not real or _md_separator(real[0]):
        return None
    head = _md_cells(real[0])
    width = len(head)
    rows = []
    for z in real[1:]:
        if _md_separator(z):
            continue
        r = _md_cells(z)
        rows.append(r[:width] if len(r) >= width else r + [""] * (width - len(r)))
    return {"spalten": head, "zeilen": rows}


def markdown_tables(text: str) -> list[dict | None]:
    """The Markdown tables of an answer in reading order. A table is a run of
    lines starting with „|“ inside one paragraph block; ``None`` stands for a
    run that is no table (it starts with its separator line)."""
    out: list[dict | None] = []
    for block in re.split(r"\n{2,}", text or ""):
        run: list[str] = []
        for line in block.split("\n") + [""]:
            if line.strip().startswith("|"):
                run.append(line)
            elif run:
                out.append(_md_table(run))
                run = []
    return out


def _plain(cell: str) -> str:
    """A cell as the reader sees its value: without citations and bold."""
    return _CITATION.sub("", cell).replace("**", "").strip()


def analyse_answer(text: str) -> list[dict | None] | None:
    """The reading aids of every Markdown table in an answer, in reading order
    (``None`` for a table without any) — ``None`` if no table has one."""
    out: list[dict | None] = []
    for table in markdown_tables(text):
        result = None
        if table:
            try:
                result = analyse({"spalten": [_plain(c) for c in table["spalten"]],
                                  "zeilen": [[_plain(c) for c in r] for r in table["zeilen"]]})
            except (ArithmeticError, ValueError):
                result = None
        out.append(result)
    return out if any(out) else None
