"""The counting rules of the page "Trends" (``council/trends.py``): a wrong
count there looks just as plausible as a right one."""
from __future__ import annotations

from datetime import date

import pytest

from council.trends import lead_and_condition, movement, parse_word, piles, short_title, windows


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


def test_a_decision_that_depends_on_something_says_so():
    assert lead_and_condition("Die Stadt bürgt mit 44,7 Mio. Euro. Damit baut sie. Das gilt erst, wenn die EU zustimmt.") == (
        "Die Stadt bürgt mit 44,7 Mio. Euro.", "Das gilt erst, wenn die EU zustimmt.")
    assert lead_and_condition("Der Plan gilt. Die Arbeiten beginnen erst im Mai.")[1] is None


def test_a_pile_holds_a_matter_once_with_the_councils_word():
    def row(i, title, day, committee, outcome="accepted", interest=50):
        return {"id": i, "kind": "decision", "title": title, "policy_field": "verkehr", "outcome": outcome,
                "importance": 40, "interest": interest, "amount_eur": None, "simple_summary": "Ein Satz.",
                "committee": committee, "session_date": day}
    rows = [row(1, "Neue Busse", "2026-06-01", "Verkehrsausschuss"),
            row(2, "Neue Busse", "2026-06-29", "Rat", "rejected"),
            row(3, "Verlängerung der Veränderungssperre 94 (Nordstraße)", "2026-06-29", "Rat", interest=70),
            row(4, "Verlängerung der Veränderungssperre 95 (Südstraße)", "2026-06-29", "Rat", interest=60),
            row(5, "Jahresabschluss 2025", "2026-06-29", "Rat", interest=90)]
    assert [d["id"] for d in piles(rows, {1: 7, 2: 7})["verkehr"]] == [3, 2]
