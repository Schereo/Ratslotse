"""The search by matter counts and pages over groups, not over decisions.

A wrong total or a matter that shows up on two pages looks like a normal list,
so nobody would notice.
"""
from datetime import date

import pytest

from council import decision_groups, matters
from council.store import CouncilStore

TODAY = date(2026, 12, 26)

# id, session, position, template, title, outcome, importance
DECISIONS = [
    (1, 10, 1, "26/0396", "Stadionneubau Maastrichter Straße", "accepted", 80),
    (2, 20, 1, "26/0396", "Stadionneubau Maastrichter Straße", "accepted", 90),
    (3, 10, 2, "26/0400", "Radweg Ammerländer Heerstraße", "rejected", 20),
    (4, 20, 2, "26/0400/1", "Radweg Ammerländer Heerstraße", "accepted", 30),
    # A monthly report keeps its number all year and changes only the version.
    (5, 10, 3, "26/0010/1", "Liquiditätsstand", "noted", None),
    (6, 20, 3, "26/0010/2", "Liquiditätsstand", "noted", None),
    # One number, two items on the same evening: two matters.
    (7, 20, 4, "26/0500", "Haushaltssatzung 2027", "accepted", 95),
    (8, 20, 5, "26/0500", "Wirtschaftsplan Eigenbetrieb Hafen 2027", "accepted", 40),
    (9, 10, 4, "26/0500", "Haushaltssatzung 2027", "postponed", 50),
    # Without a number the title alone decides: close by it is the same matter,
    # two years earlier it was about other people.
    (10, 20, 6, "26/0600", "Umbesetzung von Ausschüssen und Gremien", "accepted", None),
    (11, 10, 5, None, "Umbesetzung von Ausschüssen und Gremien", "accepted", None),
    (12, 5, 1, None, "Umbesetzung von Ausschüssen und Gremien", "accepted", None),
]


@pytest.fixture
def grouping(tmp_path):
    store = CouncilStore(str(tmp_path / "council.sqlite"))
    store._conn.executemany(
        "INSERT INTO council_sessions (ksinr, committee, session_date, session_time, location, fetched_at) "
        "VALUES (?, ?, ?, '', '', '2026-12-01')",
        [(5, "Rat", "2024-02-26"), (10, "Ausschuss für Finanzen", "2026-11-04"), (20, "Rat", "2026-11-30")])
    store._conn.executemany(
        "INSERT INTO council_decisions (id, ksinr, position, item_number, template_number, title, outcome, "
        "importance, kind) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'decision')",
        [(i, k, p, str(p), number, title, outcome, imp) for i, k, p, number, title, outcome, imp in DECISIONS])
    store._conn.commit()
    matters.build(store)
    return decision_groups.build(store.decision_group_rows())


def _ids(hit):
    return [s.id for s, _ in hit.stations]


def test_what_belongs_together(grouping):
    total, hits = decision_groups.page(grouping, range(1, 13), narrowed=False, today=TODAY)
    assert sorted(sorted(_ids(h)) for h in hits) == [[1, 2], [3, 4], [5], [6], [7, 9], [8], [10, 11], [12]]
    assert total == 8


@pytest.mark.parametrize("sort", ["date_desc", "date_asc", "importance", "interest", "faction"])
def test_every_matter_is_on_exactly_one_page(grouping, sort):
    leads = []
    for offset in range(0, 8, 2):
        total, hits = decision_groups.page(
            grouping, range(1, 13), narrowed=False, sort=sort, limit=2, offset=offset, today=TODAY)
        assert (total, len(hits)) == (8, 2)
        leads += [h.lead for h in hits]
    assert sorted(leads) == [2, 4, 5, 6, 7, 8, 10, 12]


def test_a_filter_speaks_for_the_station_it_found(grouping):
    """Whoever filters for rejections must not read the later approval as the hit."""
    total, [hit] = decision_groups.page(grouping, [3], narrowed=True, today=TODAY)
    assert (total, hit.lead) == (1, 3)
    assert [(s.id, matched) for s, matched in hit.stations] == [(3, True), (4, False)]
    # The same decision found by a word: the matter counts, and the council decided.
    _, [hit] = decision_groups.page(grouping, [3], narrowed=False, today=TODAY)
    assert [(s.id, matched) for s, matched in hit.stations] == [(4, True), (3, True)]
