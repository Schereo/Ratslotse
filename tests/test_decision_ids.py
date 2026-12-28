"""Decision ids are addresses: they survive a new reading of the minutes, and an
id that goes away leads to its successor or to 410 (council/decision_ids.py)."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from council import decision_ids
from council.store import CouncilStore
from kern.store import Store
from web.backend.app.main import app

ROOT = Path(__file__).resolve().parents[1]
KSINR = 4711


def _decision(item, title, template=None, text="Wird beschlossen.", votes=()):
    return {"item_number": item, "title": title, "template_number": template, "official_text": text,
            "outcome": "accepted", "vote": None, "raw_result": None, "factions": [],
            "sub_votes": [{"description": v, "outcome": "rejected"} for v in votes]}


FIRST = [
    _decision("5", "Radweg am Hafen - Bericht", "26/0001"),
    _decision("6.1", "Neue Schule", "26/0002", votes=("Antrag A: größer bauen", "Antrag B: später bauen")),
    _decision("6.2", "Annahme von Zuwendungen", "26/0003"),
    _decision("7", "Ideenwettbewerb Wallkino (FDP-Fraktion vom 10.03.15)"),
]


@pytest.fixture
def store(tmp_path):
    s = CouncilStore(tmp_path / "council.sqlite")
    _session(s)
    yield s
    s.close()


def _session(s):
    with s._conn:
        s._conn.execute(
            "INSERT INTO council_sessions (ksinr, committee, session_date, session_time, location, fetched_at) "
            "VALUES (?, 'Rat', '2026-05-04', '17:00', 'PFL', '2026-05-05')", (KSINR,))


def _save(s, decisions):
    s.save_protocol(KSINR, {"document_id": 1, "url": "https://example.org/p.pdf"}, {}, "Protokoll", 1, "test",
                    decisions, [])
    return {r["title"]: r["id"] for r in s.get_decisions(KSINR)}


def _redirects(s):
    return {r[0]: r[1] for r in s._conn.execute("SELECT old_id, new_id FROM council_decision_redirects")}


def test_the_same_minutes_twice_keep_ids_and_derived_texts(store):
    before = _save(store, FIRST)
    with store._conn:
        store._conn.execute("UPDATE council_decisions SET simple_summary = 'kurz', impact = 40")
        store._conn.execute("INSERT INTO council_goal_links (goal, decision_id) VALUES ('klima', ?)",
                            (before["Neue Schule"],))
    assert _save(store, FIRST) == before and len(before) == 6
    assert _redirects(store) == {}
    rows = store.get_decisions(KSINR)
    assert {(r["simple_summary"], r["impact"]) for r in rows} == {("kurz", 40)}
    assert store._conn.execute("SELECT COUNT(*) FROM council_goal_links").fetchone()[0] == 1


def test_a_reworded_reading_keeps_ids_and_clears_only_what_changed(store):
    before = _save(store, FIRST)
    with store._conn:
        store._conn.execute("UPDATE council_decisions SET simple_summary = 'kurz'")
        store._conn.executemany("INSERT INTO council_goal_links (goal, decision_id) VALUES ('klima', ?)",
                                [(i,) for i in before.values()])
    after = _save(store, [
        _decision("Ö 5", "Radweg am Hafen", "26/0001"),                         # trailer gone
        _decision("8", "Neue Schule", "26/0002", votes=("Antrag B: später bauen",)),   # moved, one vote gone
        _decision("6.2", "Annahme von Zuwendungen", "26/0003"),                 # unchanged
        _decision("9", "Ideenwettbewerb Wallkino"),                             # without who asked
        _decision("10", "Etwas Neues"),
    ])
    assert after["Radweg am Hafen"] == before["Radweg am Hafen - Bericht"]
    assert after["Neue Schule"] == before["Neue Schule"]
    assert after["Antrag B: später bauen"] == before["Antrag B: später bauen"]
    assert after["Ideenwettbewerb Wallkino"] == before["Ideenwettbewerb Wallkino (FDP-Fraktion vom 10.03.15)"]
    assert after["Etwas Neues"] > max(before.values())
    assert _redirects(store) == {before["Antrag A: größer bauen"]: None}
    kept = {r["title"] for r in store.get_decisions(KSINR) if r["simple_summary"]}
    assert kept == {"Neue Schule", "Antrag B: später bauen", "Annahme von Zuwendungen"}
    assert store._conn.execute("SELECT COUNT(*) FROM council_goal_links").fetchone()[0] == 3


def test_an_ambiguous_title_is_never_paired(store):
    before = _save(store, [_decision("5", "Verschiedenes"), _decision("6", "Verschiedenes"),
                           _decision("7", "Annahme von Zuwendungen", "26/0003")])
    ids = [r["id"] for r in store.get_decisions(KSINR)]
    # Two of the same name at other items, and another template under a known title.
    _save(store, [_decision("8", "Verschiedenes"), _decision("9", "Verschiedenes"),
                  _decision("10", "Annahme von Zuwendungen", "26/0009")])
    assert len(before) == 2 and not {r["id"] for r in store.get_decisions(KSINR)} & set(ids)
    assert _redirects(store) == dict.fromkeys(ids)


def test_a_dropped_duplicate_leads_to_the_decision_that_stayed(store):
    _save(store, [_decision("5", "Neue Schule - Bericht", "26/0002"), _decision("9.4", "Neue Schule")])
    stays, dropped = [r["id"] for r in store.get_decisions(KSINR)]
    with store._conn:
        store._conn.execute("INSERT INTO council_daily_finds (day, decision_id, kicker, story, created_at) "
                            "VALUES ('2026-05-05', ?, 'k', 's', 'x')", (dropped,))
        store._conn.execute("INSERT INTO council_entity_scanned (decision_id) VALUES (?)", (dropped,))
    _save(store, [_decision("5", "Neue Schule - Bericht", "26/0002")])
    assert _redirects(store) == {dropped: stays}
    assert store.get_decision(dropped)["id"] == stays
    assert store._conn.execute("SELECT decision_id FROM council_daily_finds").fetchone()[0] == stays
    assert decision_ids.orphans(store._conn) == {}


def test_a_redirect_never_points_at_a_retired_id(store):
    a, b, c = list(_save(store, FIRST).values())[:3]
    with store._conn:
        decision_ids.retire(store._conn, {a: b})
        decision_ids.retire(store._conn, {b: c})
    assert _redirects(store) == {a: c, b: c}
    with store._conn:
        decision_ids.retire(store._conn, {c: None})
    assert _redirects(store) == {a: None, b: None, c: None}


def test_the_budget_row_stays_when_its_decision_goes(store):
    gone = _save(store, FIRST)["Neue Schule"]
    columns = {r[1]: r for r in store._conn.execute("PRAGMA table_info(council_supplementary_approvals)")}
    needed = {n: 1 for n, r in columns.items() if r[3] and r[4] is None and not r[5]} | {"decision_id": gone}
    with store._conn:
        store._conn.execute(f"INSERT INTO council_supplementary_approvals ({', '.join(needed)}) "
                            f"VALUES ({', '.join('?' * len(needed))})", tuple(needed.values()))
        decision_ids.retire(store._conn, {gone: None})
    assert [r[0] for r in store._conn.execute(
        "SELECT decision_id FROM council_supplementary_approvals")] == [None]


# ---- guards ------------------------------------------------------------------

def test_decisions_are_deleted_in_one_place_only():
    found = {str(p.relative_to(ROOT)) for d in ("council", "kern", "scripts", "web/backend")
             for p in (ROOT / d).rglob("*.py")
             if re.search(r"DELETE FROM council_decisions\b", p.read_text())}
    assert found == {"council/decision_ids.py"}, "use decision_ids.retire(conn, {id: successor or None})"


def test_every_column_is_either_read_from_the_minutes_or_derived(store):
    columns = {r[1] for r in store._conn.execute("PRAGMA table_info(council_decisions)")}
    read = set(store._decision_values("decision", *[None] * 12)) | {"id", "ksinr", "position"}
    assert columns - read == set(decision_ids.DERIVED_COLUMNS), (
        "a new column derived from the text belongs in decision_ids.DERIVED_COLUMNS")


# ---- the API -----------------------------------------------------------------

@pytest.fixture
def api():
    from tests.conftest import frische_datenbanken
    frische_datenbanken(os.environ["RATSLOTSE_DB"], os.environ["COUNCIL_DB"])
    council = CouncilStore(os.environ["COUNCIL_DB"])
    _session(council)
    ids = _save(council, FIRST)
    old, gone, new = ids["Radweg am Hafen - Bericht"], ids["Annahme von Zuwendungen"], ids["Neue Schule"]
    with council._conn:
        decision_ids.retire(council._conn, {old: new, gone: None})
    council.close()
    return TestClient(app), old, gone, new


def test_an_old_address_answers_with_the_successor_and_a_gone_one_with_410(api):
    client, old, gone, new = api
    assert client.get(f"/api/council/decision/{old}").json()["decision"]["id"] == new
    assert client.get(f"/api/council/preview/decision/{old}").json()["title"].startswith("Neue Schule")
    for path in ("decision/{}", "preview/decision/{}", "decision/{}/elsewhere"):
        never, removed = (client.get(f"/api/council/{path.format(i)}") for i in (999999, gone))
        assert (never.status_code, removed.status_code) == (404, 410)
        assert never.json() == removed.json()          # one wording


def test_a_shared_answer_follows_its_sources_and_leaves_the_text_alone(api):
    client, old, gone, new = api
    source = {"session_date": "2026-05-04", "committee": "Rat", "outcome": "accepted"}
    answer = f"Beschlossen [{old}], gelesen [{gone}], früher [99999]."
    accounts = Store(os.environ["RATSLOTSE_DB"])
    token = accounts.qa_share_anlegen(1, "Frage?", answer, [
        {"id": new, "title": "Neue Schule", **source}, {"id": old, "title": "Radweg", **source},
        {"id": gone, "title": "Früherer Titel", **source}, {"id": 99999, "title": "Alt", **source}],
        {"timeline": {"stations": [{"kind": "decision", "title": "Früherer Titel", "decision_id": gone,
                                    "members": [{"decision_id": old}]}]},
         "key_facts": {"decision": {"decision_id": old, "title": "Radweg"}, "next": None,
                       "latest": {"kind": "decision", "decision_id": gone, "title": "Früherer Titel"},
                       "amounts": [{"amount_eur": 1.0, "decision_id": gone, "title": "Früherer Titel"}]}})
    accounts.close()
    got = client.get(f"/api/council/qa-share/{token}").json()
    assert got["answer"] == answer
    assert [(s["id"], s["title"], s.get("link_id"), s.get("gone")) for s in got["sources"]] == [
        (new, "Neue Schule", None, None), (old, "Radweg", new, None),
        (gone, decision_ids.GONE_TITLE, None, True), (99999, "Alt", None, True)]
    station = got["timeline"]["stations"][0]
    assert (station["decision_id"], station["members"][0]["decision_id"]) == (None, new)
    assert got["key_facts"] == {"decision": {"decision_id": new, "title": "Radweg"}, "next": None,
                                "latest": None, "amounts": []}
    assert "Früherer Titel" not in json.dumps(got)
