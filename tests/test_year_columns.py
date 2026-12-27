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


def test_grants_get_their_columns():
    from council.year_columns import with_grant_columns

    text = ("Ansatz \n2026 \nAntrag \n2027 \nHaushalt \n2027 \nÄnd.-\nListe \n(Verw. I) \nListe \n-in Euro- \n"
            "360002.001 \nMädchentreff \n116.022 \n145.300 \n135.022 \n10.278 \n"
            "Seite 6 von 9 \n360002.001 \nStadtjugendring \n7.300 \n--------* \n7.300 \n \nSumme THH 11 \n1 \n2 \n3 \n4 \n")
    got, marks = with_grant_columns(text, [text.index("Seite 6")])
    assert ("beantragt für 2027: 145.300 Euro \n· Haushalt 2027: 135.022 Euro \n· zusätzlich laut Änderungsliste "
            "der Verwaltung: 10.278 Euro (zusammen 145.300 Euro, genau wie beantragt)") in got
    assert "beantragt für 2027: kein Antrag \n· Haushalt 2027: 7.300 Euro" in got
    assert got.endswith("Summe THH 11 \n1 \n2 \n3 \n4 \n")  # one number too many: left alone
    assert got[marks[0]:].startswith("Seite 6")
