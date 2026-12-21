"""Change-detection skip for daily derived rebuilds in ``scripts/check_protocols.py``."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from council import matters
from council import protocol_rebuild_state as prs
from council.store import CouncilStore
from scripts import check_protocols


def _seed_store(db_path: Path) -> CouncilStore:
    """Create a realistic minimal council database with session, decisions,
    subvote, template, deliberation, agenda item, entity, press, and speech."""
    store = CouncilStore(db_path)
    conn = store._conn
    with conn:
        conn.execute(
            "INSERT INTO council_sessions "
            "(ksinr, committee, session_date, session_time, location, fetched_at) "
            "VALUES (1001, 'Rat', '2026-06-01', '17:00', 'Rathaus', '2026-06-02T08:00:00')"
        )
        conn.execute(
            "INSERT INTO council_templates "
            "(kvonr, template_number, title, kind, raw_text, fetched_at, status) "
            "VALUES (5001, '26/0100', 'Neubau Radweg Nord', 'Beschlussvorlage', "
            "'Ausfuehrlicher Sachverhalt zum Radweg Nord.', '2026-06-01T10:00:00', 'ok')"
        )
        conn.execute(
            "INSERT INTO council_decisions "
            "(id, ksinr, position, kind, item_number, title, official_text, outcome, "
            "vote, template_number, kvonr, summary, amount_eur, impact, interest) "
            "VALUES (1, 1001, 1, 'decision', '5.1', 'Neubau Radweg Nord', "
            "'Der Rat beschliesst den Neubau des Radwegs.', 'accepted', 'unanimous', "
            "'26/0100', 5001, 'Radweg Nord beschlossen.', 250000.0, 60, 50)"
        )
        conn.execute(
            "INSERT INTO council_decisions "
            "(id, ksinr, position, kind, parent_item, item_number, title, outcome, vote) "
            "VALUES (2, 1001, 2, 'subvote', '5.1', '5.1a', 'Aenderungsantrag Beleuchtung', "
            "'rejected', 'majority')"
        )
        conn.execute(
            "INSERT INTO council_deliberations "
            "(id, kvonr, date, committee, top, is_public, result, ksinr, fetched_at) "
            "VALUES (1, 5001, '2026-05-20', 'Verkehrsausschuss', '4', 1, 'Vorberatung', "
            "1001, '2026-06-01T10:00:00')"
        )
        conn.execute(
            "INSERT INTO council_agenda_items "
            "(id, ksinr, item_number, title, template_number, kvonr, is_public) "
            "VALUES (1, 1001, '5.1', 'Neubau Radweg Nord', '26/0100', 5001, 1)"
        )
        conn.execute(
            "INSERT INTO council_entities (id, slug, name, kind, n) "
            "VALUES (1, 'radweg-nord', 'Radweg Nord', 'project', 2)"
        )
        conn.execute(
            "INSERT INTO council_entity_links (entity_id, decision_id) VALUES (1, 1)"
        )
        conn.execute(
            "INSERT INTO council_press (id, url, title, date, text, fetched_at) "
            "VALUES (1, 'https://example.org/pm/1', 'Radweg Nord startet', '2026-06-02', "
            "'Die Stadt baut den Radweg Nord aus.', '2026-06-02T09:00:00')"
        )
        conn.execute(
            "INSERT INTO council_speeches "
            "(id, ksinr, position, kind, top, speaker, party, text, extracted_at) "
            "VALUES (1, 1001, 1, 'speech', '5.1', 'A. Beispiel', 'SPD', "
            "'Wir begruessen den Radweg Nord.', '2026-06-02T09:00:00')"
        )
    return store


def _install_spies(
    monkeypatch: pytest.MonkeyPatch,
    store: CouncilStore,
) -> dict[str, int]:
    """Wrap the three real builders with call counters."""
    calls = {"importance": 0, "fts": 0, "matters": 0}
    orig_imp = store.backfill_importance
    orig_fts = store.rebuild_fts
    orig_matters = matters.build

    def spy_imp(*args: Any, **kwargs: Any) -> int:
        calls["importance"] += 1
        return orig_imp(*args, **kwargs)

    def spy_fts(*args: Any, **kwargs: Any) -> int:
        calls["fts"] += 1
        return orig_fts(*args, **kwargs)

    def spy_matters(*args: Any, **kwargs: Any) -> dict[str, Any]:
        calls["matters"] += 1
        return orig_matters(*args, **kwargs)

    monkeypatch.setattr(store, "backfill_importance", spy_imp)
    monkeypatch.setattr(store, "rebuild_fts", spy_fts)
    monkeypatch.setattr(matters, "build", spy_matters)
    return calls


def _meta_rows(store: CouncilStore) -> dict[str, str]:
    return {
        str(r[0]): str(r[1])
        for r in store._conn.execute("SELECT key, fingerprint FROM council_build_meta").fetchall()
    }


def test_first_pass_builds_all_and_second_unchanged_pass_skips_all(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    store = _seed_store(tmp_path / "council.sqlite")
    try:
        calls = _install_spies(monkeypatch, store)
        fehler1: list[str] = []
        wichtig1, akten1 = check_protocols._rebuild_derived(store, fehler1)

        assert fehler1 == []
        assert calls == {"importance": 1, "fts": 1, "matters": 1}
        assert wichtig1 == 2
        assert akten1["akten"] > 0
        meta = _meta_rows(store)
        assert set(meta) == {"importance", "fts", "matters"}
        assert meta["importance"] == prs.importance_fingerprint(store._conn)
        assert meta["fts"] == prs.fts_fingerprint(store._conn)
        assert meta["matters"] == prs.matters_fingerprint(store._conn)

        capsys.readouterr()  # clear first-pass output

        fehler2: list[str] = []
        wichtig2, akten2 = check_protocols._rebuild_derived(store, fehler2)
        out = capsys.readouterr().out

        assert fehler2 == []
        assert calls == {"importance": 1, "fts": 1, "matters": 1}
        assert wichtig2 == wichtig1 == 2
        assert akten2 == {"akten": akten1["akten"]}
        assert "Wichtig-Score: unverändert — übersprungen" in out
        assert "FTS: unverändert — übersprungen" in out
        assert "Grundakten: unverändert — übersprungen" in out
    finally:
        store.close()


def test_mutations_invalidate_only_affected_builders(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store = _seed_store(tmp_path / "council.sqlite")
    conn = store._conn
    try:
        calls = _install_spies(monkeypatch, store)
        check_protocols._rebuild_derived(store, [])
        assert calls == {"importance": 1, "fts": 1, "matters": 1}

        def run_delta() -> dict[str, int]:
            before = dict(calls)
            fehler: list[str] = []
            check_protocols._rebuild_derived(store, fehler)
            assert fehler == []
            return {k: calls[k] - before[k] for k in calls}

        # 1. Updating council_decisions.impact -> importance only
        fp_before = (
            prs.importance_fingerprint(conn),
            prs.fts_fingerprint(conn),
            prs.matters_fingerprint(conn),
        )
        with conn:
            conn.execute("UPDATE council_decisions SET impact = 90 WHERE id = 1")
        assert prs.importance_fingerprint(conn) != fp_before[0]
        assert prs.fts_fingerprint(conn) == fp_before[1]
        assert prs.matters_fingerprint(conn) == fp_before[2]
        assert run_delta() == {"importance": 1, "fts": 0, "matters": 0}

        # 2. Updating council_templates.raw_text -> fts & matters (not importance)
        fp_before = (
            prs.importance_fingerprint(conn),
            prs.fts_fingerprint(conn),
            prs.matters_fingerprint(conn),
        )
        with conn:
            conn.execute(
                "UPDATE council_templates SET raw_text = 'Geaenderter Sachverhalt mit mehr Text.' "
                "WHERE kvonr = 5001"
            )
        assert prs.importance_fingerprint(conn) == fp_before[0]
        assert prs.fts_fingerprint(conn) != fp_before[1]
        assert prs.matters_fingerprint(conn) != fp_before[2]
        assert run_delta() == {"importance": 0, "fts": 1, "matters": 1}

        # 3. Inserting a council_attachments motion -> fts only
        fp_before = (
            prs.importance_fingerprint(conn),
            prs.fts_fingerprint(conn),
            prs.matters_fingerprint(conn),
        )
        with conn:
            conn.execute(
                "INSERT INTO council_attachments "
                "(document_id, kvonr, label, url, is_motion, raw_text, fetched_at, status) "
                "VALUES (9001, 5001, 'Antrag Gruene', 'https://example.org/a/9001', 1, "
                "'Aenderungsantrag fuer breiteren Radweg.', '2026-06-03T10:00:00', 'ok')"
            )
        assert prs.importance_fingerprint(conn) == fp_before[0]
        assert prs.fts_fingerprint(conn) != fp_before[1]
        assert prs.matters_fingerprint(conn) == fp_before[2]
        assert run_delta() == {"importance": 0, "fts": 1, "matters": 0}

        # 4. Inserting a council_speeches row -> matters only
        fp_before = (
            prs.importance_fingerprint(conn),
            prs.fts_fingerprint(conn),
            prs.matters_fingerprint(conn),
        )
        with conn:
            conn.execute(
                "INSERT INTO council_speeches "
                "(id, ksinr, position, kind, top, speaker, party, text, extracted_at) "
                "VALUES (2, 1001, 2, 'speech', '5.1', 'B. Beispiel', 'CDU', "
                "'Zweiter Redebeitrag zum Radweg Nord.', '2026-06-03T11:00:00')"
            )
        assert prs.importance_fingerprint(conn) == fp_before[0]
        assert prs.fts_fingerprint(conn) == fp_before[1]
        assert prs.matters_fingerprint(conn) != fp_before[2]
        assert run_delta() == {"importance": 0, "fts": 0, "matters": 1}

        # 5. Inserting a council_agenda_items row -> matters only
        fp_before = (
            prs.importance_fingerprint(conn),
            prs.fts_fingerprint(conn),
            prs.matters_fingerprint(conn),
        )
        with conn:
            conn.execute(
                "INSERT INTO council_agenda_items "
                "(id, ksinr, item_number, title, is_public) "
                "VALUES (2, 1001, '6.1', 'Neuer Tagesordnungspunkt Bruecke', 1)"
            )
        assert prs.importance_fingerprint(conn) == fp_before[0]
        assert prs.fts_fingerprint(conn) == fp_before[1]
        assert prs.matters_fingerprint(conn) != fp_before[2]
        assert run_delta() == {"importance": 0, "fts": 0, "matters": 1}

        # 6. Clearing council_decisions_fts -> forces fts rebuild despite matching fingerprint
        fp_fts = prs.fts_fingerprint(conn)
        with conn:
            conn.execute("DELETE FROM council_decisions_fts")
        assert prs.fts_fingerprint(conn) == fp_fts
        assert run_delta() == {"importance": 0, "fts": 1, "matters": 0}
        assert prs.count_fts_rows(conn) == prs.count_main_decisions(conn) == 1

        # 7. Clearing council_matters -> forces matters rebuild despite matching fingerprint
        with conn:
            conn.execute("DELETE FROM council_matters")
        assert prs.count_matters(conn) == 0
        assert run_delta() == {"importance": 0, "fts": 0, "matters": 1}
        assert prs.count_matters(conn) > 0

        # 8. Setting importance = NULL -> forces importance rebuild only
        with conn:
            conn.execute("UPDATE council_decisions SET importance = NULL WHERE id = 1")
        assert run_delta() == {"importance": 1, "fts": 0, "matters": 0}
        assert prs.count_missing_importance(conn) == 0
    finally:
        store.close()


def test_failed_builders_do_not_mark_rebuilt(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store = _seed_store(tmp_path / "council.sqlite")
    try:
        def boom(*_args: Any, **_kwargs: Any) -> Any:
            raise RuntimeError("boom")

        monkeypatch.setattr(store, "backfill_importance", boom)
        monkeypatch.setattr(store, "rebuild_fts", boom)
        monkeypatch.setattr(matters, "build", boom)

        fehler: list[str] = []
        wichtig, akten = check_protocols._rebuild_derived(store, fehler)

        assert "Wichtig-Score" in fehler
        assert "Volltextindex" in fehler
        assert wichtig == 0
        assert akten == {"akten": 0}
        assert _meta_rows(store) == {}

        # Aborted matters.build must also not persist a fingerprint.
        monkeypatch.setattr(matters, "build", lambda _s: {"abgebrochen": True})
        fehler2: list[str] = []
        check_protocols._rebuild_derived(store, fehler2)
        assert "matters" not in _meta_rows(store)
    finally:
        store.close()


def test_missing_meta_table_falls_back_to_rebuilding(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store = _seed_store(tmp_path / "council.sqlite")
    try:
        with store._conn:
            store._conn.execute("DROP TABLE council_build_meta")
        calls = _install_spies(monkeypatch, store)
        fehler: list[str] = []
        wichtig, akten = check_protocols._rebuild_derived(store, fehler)

        assert fehler == []
        assert calls == {"importance": 1, "fts": 1, "matters": 1}
        assert wichtig == 2
        assert akten["akten"] > 0
    finally:
        store.close()
