"""The counting rules of the page "Trends" (``council/trends.py``): a wrong
count there looks just as plausible as a right one."""
from __future__ import annotations

from datetime import date

import pytest

from council.trends import movement, parse_word, short_title, windows


def test_windows_are_half_years_without_gap_or_overlap():
    spans = windows(date(2026, 12, 22))
    assert spans[-1] == ("2026-06-22", "2026-12-22")
    assert spans[-3] == ("2025-06-22", "2025-12-22")
    assert all(a[1] == b[0] for a, b in zip(spans, spans[1:]))


@pytest.mark.parametrize(("counts", "sessions", "sign"), [
    ([0, 1, 0, 0, 9], [40] * 5, 1),
    ([9, 8, 9, 9, 2], [40] * 5, -1),
    # Many last autumn as well: the season, not a trend.
    ([1, 1, 9, 1, 9], [40] * 5, 0),
    # Half as often, but in half as many sessions (summer, election).
    ([8, 8, 8, 8, 4], [40, 40, 40, 40, 20], 0),
])
def test_movement_beats_both_the_usual_and_the_same_months_last_year(counts, sessions, sign):
    by = movement([0] * 5 + counts, [40] * 5 + sessions)
    assert (by > 0) - (by < 0) == sign


@pytest.mark.parametrize(("word", "text", "found"), [
    ("Flüchtlinge", "Unterbringung von Flüchtlingen", ["Flüchtlingen"]),
    ("Baum", "Baumaßnahme am Wall, Schutz alter Bäume", ["Bäume"]),
    ("Bus", "Buslinie 315, Buschhagenweg", ["Buslinie"]),
    ("Rad", "Gerade im Radio: der Radweg", ["Radweg"]),
])
def test_a_word_counts_its_forms_and_compounds_but_no_lookalikes(word, text, found):
    parsed = parse_word(word)
    assert parsed is not None
    assert parsed.forms(text) == found


def test_what_is_no_word_is_not_searched():
    assert [parse_word(w) for w in ("", "a", "der", "%%%", "x" * 41)] == [None] * 5


def test_short_title_keeps_the_subject():
    assert short_title("Bebauungsplan N-777 G (Fliegerhorst) mit örtlichen Bauvorschriften "
                       "- Satzungsbeschluss") == "Bebauungsplan N-777 G (Fliegerhorst)"
