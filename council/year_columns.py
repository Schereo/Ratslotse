"""Table rows of a document text with the year written in front of each value.

The text of a PDF keeps a table as lines: a heading "2025 2026 2026 2027 2028",
thirty lines further down "Zinsaufwand -736.244 -1.748.320 -4.477.243 -2.885.549
-3.979.458". Whoever reads that has to count columns. "Wie viel Zinsen zahlt
der Bäderbetrieb 2027?" got the value of 2028 (24.12.2026), and where only the
place that matches the question reaches the prompt, the heading is not even
there.

Only what can be aligned for certain is touched: the heading is nothing but
years (or dates, or label and year in pairs), and the row ends in exactly as
many numbers as the heading has columns. A number torn apart by the PDF
("54.2 82.817") makes the count wrong, and the row stays as it was.
"""

from __future__ import annotations

import bisect
import re

_YEAR = re.compile(r"(?:(?:\d{1,2}\.){2})?(?:19|20)\d\d")
_NUMBER = re.compile(r"[-+–]?\d{1,3}(?:\.\d{3})+(?:,\d+)?[%€]?|[-+–]?\d+(?:,\d+)?[%€]?|-")
_UNITS = frozenset({"€", "%"})
_WORD = re.compile(r"\S+")
_LETTER = re.compile(r"[A-Za-zÄÖÜäöüß]")
#: Columns with a comparison ("2027 vs. 2026") stand behind the years.
_VERSUS = re.compile(r"\bvs\.?(?=\s|$)")
#: A heading holds for so many lines at most, and not beyond the page.
_REACH = 80
#: Longer lines are text, not a table.
_LINE_MAX = 400


def _bare(token: str) -> str:
    return token.strip("*:()")


def _heading(lines: list[str], i: int) -> list[str] | None:
    """The column names if line ``i`` is a heading of years."""
    tokens = lines[i].split()
    if not 2 <= len(tokens) <= 24:
        return None
    is_year = [bool(_YEAR.fullmatch(_bare(t))) for t in tokens]
    n = sum(is_year)
    if n < 2:
        return None
    years = [_bare(t) for t, y in zip(tokens, is_year, strict=True) if y]
    others = [t for t, y in zip(tokens, is_year, strict=True) if not y]
    if any(c.isdigit() for t in others for c in t):
        return None
    if others and len(tokens) == 2 * n and all(is_year[1::2]):
        # "Ergebnis 2024 Ansatz 2025 Ansatz 2026": a label in front of every year.
        return [f"{_bare(tokens[k + 1])} {tokens[k]}" for k in range(0, len(tokens), 2)]
    # "Bezeichnung 2025 2026 2027": the label of the row, then the years.
    if others and not (n >= 3 and len(others) <= 4 and all(is_year[-n:])):
        return None
    above = lines[i - 1].split() if i and not others else []
    names = above if len(above) == n and all(_LETTER.match(t) for t in above) else None
    out = []
    for k, y in enumerate(years):
        # Two columns of one year need more than the year.
        if years.count(y) > 1:
            y += f" {names[k]}" if names else f" ({years[:k].count(y) + 1}. Spalte)"
        out.append(y)
    return out


def _row(line: str) -> tuple[str, list[str]] | None:
    """Label and values of a row: words, then numbers up to the end."""
    if len(line) > _LINE_MAX:
        return None
    values: list[str] = []
    unit, start = "", len(line)
    for m in reversed(list(_WORD.finditer(line))):
        token = m.group()
        if token in _UNITS and not unit:
            unit = token
            continue
        if unit and token == "-" or not _NUMBER.fullmatch(token):
            break
        values.append(f"{token} {unit}".strip())
        unit, start = "", m.start()
    label = line[:start].rstrip()
    # A year among the values belongs to the label ("Jahresergebnis 2025 334.085"),
    # a digit at the end of the label to a torn number ("2.52 4 11.687").
    if (not values or not _LETTER.search(label) or any(_YEAR.fullmatch(v) for v in values)
            or re.search(r"\d\S*$", label)):
        return None
    return label, values[::-1]


def with_years(text: str, marks: list[int]) -> tuple[str, list[int]]:
    """``text`` with the year in front of the values of its table rows.
    ``marks`` are positions in it (page borders), returned for the new text."""
    lines = text.split("\n")
    borders = sorted(marks)
    out, new_marks = [], list(borders)
    columns: list[str] | None = None
    extra, reach, before_rows = 0, 0, False
    position, page = 0, 0
    for i, line in enumerate(lines):
        passed = bisect.bisect_right(borders, position)
        if passed != page:
            page, columns = passed, None
        if found := _heading(lines, i):
            columns, extra, reach, before_rows = found, 0, _REACH, True
        elif columns:
            row = _row(line)
            if row and len(row[1]) == len(columns) + extra:
                before_rows = False
                label, values = row
                named = [f"{c}: {v}" for c, v in zip(columns, values, strict=False)]
                if extra:
                    named.append(f"weitere Spalten: {' '.join(values[len(columns):])}")
                line = " · ".join([label, *named])
                for k in range(passed, len(borders)):
                    new_marks[k] += len(line) - len(lines[i])
            elif before_rows:
                extra += len(_VERSUS.findall(line))
            reach -= 1
            if reach <= 0:
                columns = None
        out.append(line)
        position += len(lines[i]) + 1
    return "\n".join(out), new_marks


# ---- grants to third parties ------------------------------------------------

#: "Zuweisungen und Zuschüsse an Dritte" in the notes to a sub-budget: one
#: value per line, the heading once on top. "Kriegt das Mädchenhaus, was es
#: beantragt hat?" stood in the prompt as "116.022 145.300 135.022 10.278" and
#: was answered with "nichts gefunden" (24.12.2026).
_GRANTS = re.compile(r"Ansatz\s+(20\d\d)\s+Antrag\s+(20\d\d)\s+Haushalt\s+(20\d\d)"
                     r"(\s+Änd\.-?\s*Liste\s+\(Verw\. I\))?")
_NO_MOTION = re.compile(r"-+\*|-{4,}|ohne")
_AMOUNT = re.compile(rf"\d{{1,3}}(?:\.\d{{3}})*|{_NO_MOTION.pattern}")
#: More text than this without a row: the table is over.
_GRANT_LABEL_MAX = 400


def with_grant_columns(text: str, marks: list[int]) -> tuple[str, list[int]]:
    """The same for the grants: every amount gets its column in front. A row
    counts only with exactly the number of amounts the heading has columns."""
    inserts: list[tuple[int, int, str]] = []  # start, end, new text
    for table in _GRANTS.finditer(text):
        columns = [f"Ansatz {table[1]}", f"beantragt für {table[2]}", f"Haushalt {table[3]}"]
        more = ["zusätzlich laut Änderungsliste der Verwaltung"] if table[4] else []
        run: list[re.Match[str]] = []
        last = table.end()
        for token in _WORD.finditer(text, table.end()):
            if _AMOUNT.fullmatch(token.group()):
                run.append(token)
                continue
            if run:
                if len(run) in (len(columns), len(columns + more)):
                    for name, amount in zip(columns + more, run, strict=False):
                        value = "kein Antrag" if _NO_MOTION.fullmatch(amount.group()) else f"{amount.group()} Euro"
                        inserts.append((*amount.span(), f"· {name}: {value}"))
                    if len(run) > len(columns):
                        # The list comes on top of the draft: in ten of eleven rows
                        # of 2027 both together are exactly what was applied for.
                        draft, listed = (int(a.group().replace(".", "")) if a.group()[0].isdigit() else 0
                                         for a in run[2:4])
                        total = f"{draft + listed:,}".replace(",", ".")
                        start, end, cell = inserts[-1]
                        exact = ", genau wie beantragt" if total == run[1].group() else ""
                        inserts[-1] = (start, end, f"{cell} (zusammen {total} Euro{exact})")
                    last = token.start()
                run = []
            if token.start() - last > _GRANT_LABEL_MAX or _GRANTS.match(text, token.start()):
                break
    out, at, new_marks = [], 0, sorted(marks)
    borders = list(new_marks)
    for start, end, new in inserts:
        out += [text[at:start], new]
        at = end
        for k in range(bisect.bisect_right(borders, start), len(borders)):
            new_marks[k] += len(new) - (end - start)
    return "".join([*out, text[at:]]), new_marks
