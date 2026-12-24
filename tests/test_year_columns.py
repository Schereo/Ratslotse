"""The year in front of the values of a table row: a wrong year is a wrong
number in an answer, and nobody sees it (Bäderbetrieb, interest 2027)."""
from __future__ import annotations

import pytest

from council.year_columns import with_years

HEAD = "Wirtschaftsplan\n2025 2026 2026 2027 2028\nIst Hochrechnung Plan Plan Plan\n"


def test_every_value_gets_the_year_of_its_column() -> None:
    text, _ = with_years("Ergebnis\n2025 2026 2027\nZinsaufwand -736.244 -4.477.243 -2.885.549\n", [])
    assert "Zinsaufwand · 2025: -736.244 · 2026: -4.477.243 · 2027: -2.885.549" in text


@pytest.mark.parametrize("row", [
    "Zinsaufwand -736.244 -1.748.320 -4.477.243 -2.885.549",  # one value short
    "Zinsaufwand 54.2 82.817 1.748.320 4.477.243 2.885.549 3.979.458",  # a number torn apart
    "Jahresergebnis 2025 334.085 1.748.320 4.477.243 2.885.549 3.979.458",  # the year belongs to the label
], ids=["short", "torn", "year in the label"])
def test_a_row_that_does_not_fit_stays_as_it_was(row: str) -> None:
    assert row in with_years(HEAD + row + "\n", [])[0]


def test_a_heading_does_not_reach_beyond_its_page_and_marks_move_along() -> None:
    first = "2025 2026 2027\nErträge 1.000 2.000 3.000\n"
    second = "Aufwendungen 4.000 5.000 6.000\n"
    text, marks = with_years(first + second, [0, len(first)])
    assert "Aufwendungen 4.000 5.000 6.000" in text
    assert text[marks[1]:].startswith("Aufwendungen")
