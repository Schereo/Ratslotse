"""The sitemap lists only pages anyone may read (council/store_sitemap.py).

Privacy guard: what the sitemap names, search engines fetch and index. A
non-public agenda item or a topic page about a person must not get there by
a widened query — the robots rules (web/frontend/lib/robots.ts) only keep
crawlers out of what they would otherwise find through links.
"""
from __future__ import annotations

from council import indexnow
from council.store import CouncilStore


def test_only_public_pages_and_no_people(tmp_path):
    cs = CouncilStore(tmp_path / "council.sqlite")
    c = cs._conn
    c.execute("INSERT INTO council_sessions (ksinr, committee, session_date, session_time, location, fetched_at) "
              "VALUES (1, 'Rat', '2025-03-04', '', '', '2025-03-05T10:00:00')")
    c.executemany("INSERT INTO council_agenda_items (ksinr, item_number, title, is_public) VALUES (1, ?, ?, ?)",
                  [("Ö 1", "Radweg", 1), ("N 2", "Grundstücksangelegenheit", 0)])
    c.executemany("INSERT INTO council_decisions (id, ksinr, position, item_number, title, kind) "
                  "VALUES (?, 1, ?, 'Ö 1', 'Radweg', ?)", [(10, 1, "decision"), (11, 2, "subvote")])
    c.executemany("INSERT INTO council_entities (id, slug, name, kind, n) VALUES (?, ?, ?, ?, 1)",
                  [(1, "radweg-x", "Radweg X", "project"), (2, "erika-muster", "Erika Muster", "person")])
    c.executemany("INSERT INTO council_entity_links (entity_id, decision_id) VALUES (?, 10)", [(1,), (2,)])
    c.commit()

    year = cs.sitemap_year(2025, with_items=True)
    assert [i["item_number"] for i in year["items"]] == ["Ö 1"]
    assert [d["id"] for d in year["decisions"]] == [10]
    assert year["sessions"] == [{"ksinr": 1, "lastmod": "2025-03-05"}]
    assert cs.sitemap_year(2025, with_items=False)["items"] == []
    assert [t["slug"] for t in cs.sitemap_topics()] == ["radweg-x"]
    # Session, decision, public item — the sub-vote and the non-public item do not count.
    assert cs.sitemap_years(with_items=True) == [{"year": 2025, "lastmod": "2025-03-05", "pages": 3}]


def test_changes_reported_to_search_engines_are_the_public_pages(tmp_path):
    """IndexNow (council/indexnow.py) pushes addresses to search engines —
    the same boundary as the sitemap, and the same spelling as lib/routes.ts."""
    cs = CouncilStore(tmp_path / "council.sqlite")
    c = cs._conn
    c.execute("INSERT INTO council_sessions (ksinr, committee, session_date, session_time, location, fetched_at) "
              "VALUES (1, 'Rat', '2025-03-04', '', '', '2025-03-05T10:00:00')")
    c.executemany("INSERT INTO council_agenda_items (ksinr, item_number, title, is_public) VALUES (1, ?, ?, ?)",
                  [("Ö 1", "Radweg", 1), ("N 2", "Grundstücksangelegenheit", 0)])
    c.executemany("INSERT INTO council_decisions (id, ksinr, position, item_number, title, kind) "
                  "VALUES (?, 1, ?, 'Ö 1', 'Radweg', ?)", [(10, 1, "decision"), (11, 2, "subvote")])
    c.commit()
    # Fetched, but neither agenda snapshot nor protocol: nothing to report yet.
    assert cs.sitemap_changes("2025-01-01T00:00:00", with_items=True) == []
    cs.save_agenda_snapshot(1, "hash", [])
    changed_at = cs.sitemap_newest_change()

    changes = cs.sitemap_changes("2025-01-01T00:00:00", with_items=True)
    assert changes == [{"ksinr": 1, "changed_at": changed_at, "decisions": [10], "items": ["Ö 1"]}]
    assert indexnow.page_urls(changes[0], "https://ratslotse.de") == [
        "https://ratslotse.de/council/sitzung?ksinr=1",
        "https://ratslotse.de/council/decision?id=10",
        "https://ratslotse.de/council/punkt?ksinr=1&top=%C3%96%201",
    ]
    assert cs.sitemap_changes("2025-01-01T00:00:00", with_items=False)[0]["items"] == []
    # After the mark has moved to this change, the session is not reported again.
    assert cs.sitemap_changes(changed_at, with_items=True) == []
