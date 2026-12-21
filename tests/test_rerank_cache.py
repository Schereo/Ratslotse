"""Tests for the persistent SQLite rerank score cache (council/rerank_cache.py)."""
from __future__ import annotations

import logging
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

from council import embeddings, topic_intel
from council.rerank_cache import RerankCache
from council.scraper import CouncilSession
from council.store import CouncilStore

ROOT = Path(__file__).resolve().parents[1]


def test_cold_and_warm_rerank_uses_persistent_cache(tmp_path, monkeypatch):
    cache_db = tmp_path / "rerank_cache.sqlite"
    embeddings._RERANK_CACHE.clear()

    score_calls: list[tuple[str, list[str]]] = []

    def fake_score(query: str, texts: list[str]) -> list[float]:
        score_calls.append((query, list(texts)))
        return [round(-1.5 + 0.75 * len(t) / 20.0, 6) for t in texts]

    monkeypatch.setattr(embeddings, "_score", fake_score)

    docs = [
        (10, "Neubau Radweg entlang der Nadorster Straße"),
        (20, "Sanierung Grundschule"),
        (30, "Ausbau Fahrradstraße und Radabstellanlagen"),
    ]

    with RerankCache(cache_db) as rcache, embeddings.use_persistent_rerank_cache(rcache):
        cold = embeddings.rerank("Radverkehr", docs)
        assert len(score_calls) == 1
        assert len(score_calls[0][1]) == 3
        assert (rcache.hits, rcache.misses) == (0, 3)

    # Simulate a fresh process: empty in-process cache and newly opened SQLite cache.
    embeddings._RERANK_CACHE.clear()
    score_calls.clear()

    with RerankCache(cache_db) as rcache, embeddings.use_persistent_rerank_cache(rcache):
        warm = embeddings.rerank("Radverkehr", docs)
        assert score_calls == []
        assert warm == cold
        assert (rcache.hits, rcache.misses) == (3, 0)

    # Non-int IDs (including bool, which is a subclass of int) must not collide with int IDs.
    embeddings._RERANK_CACHE.clear()
    with RerankCache(cache_db) as rcache, embeddings.use_persistent_rerank_cache(rcache):
        mixed = embeddings.rerank("Radverkehr", [
            (10, "Neubau Radweg entlang der Nadorster Straße"),
            ("chunk-1", "Nicht-Integer-ID"),
            (True, "Bool-ID darf nicht int 1 treffen"),
        ])
        assert len(score_calls) == 1
        assert len(score_calls[0][1]) == 2
        assert len(mixed) == 3
        assert rcache.hits == 1


def test_invalidation_on_text_query_model_and_max_chars(tmp_path, monkeypatch):
    cache_db = tmp_path / "rerank_cache.sqlite"
    embeddings._RERANK_CACHE.clear()
    monkeypatch.setattr(embeddings, "RERANK_MODEL", "test-model-v1")

    calls = 0

    def fake_score(query: str, texts: list[str]) -> list[float]:
        nonlocal calls
        calls += len(texts)
        return [float(calls + idx) * 0.1 for idx in range(len(texts))]

    monkeypatch.setattr(embeddings, "_score", fake_score)

    long_text = "Radweg Nadorster Straße: Ausbau und Beleuchtung im Abschnitt Nord"

    with RerankCache(cache_db) as rcache, embeddings.use_persistent_rerank_cache(rcache):
        first = embeddings.rerank("Radverkehr", [(1, long_text)], max_chars=40)
        assert calls == 1

        # Exact same parameters after clearing in-process cache -> cache hit.
        embeddings._RERANK_CACHE.clear()
        again = embeddings.rerank("Radverkehr", [(1, long_text)], max_chars=40)
        assert calls == 1
        assert again == first

        # 1) Modified clipped text -> miss.
        embeddings._RERANK_CACHE.clear()
        embeddings.rerank("Radverkehr", [(1, "Radweg Nadorster Straße: Neubau Süd")], max_chars=40)
        assert calls == 2

        # 2) Modified query -> miss.
        embeddings._RERANK_CACHE.clear()
        embeddings.rerank("Fahrradstraßen", [(1, long_text)], max_chars=40)
        assert calls == 3

        # 3) Modified RERANK_MODEL -> miss.
        embeddings._RERANK_CACHE.clear()
        monkeypatch.setattr(embeddings, "RERANK_MODEL", "test-model-v2")
        embeddings.rerank("Radverkehr", [(1, long_text)], max_chars=40)
        assert calls == 4

        # 4) Modified max_chars changing the clipped text -> miss.
        embeddings._RERANK_CACHE.clear()
        monkeypatch.setattr(embeddings, "RERANK_MODEL", "test-model-v1")
        embeddings.rerank("Radverkehr", [(1, long_text)], max_chars=20)
        assert calls == 5


def test_prune_removes_expired_and_trims_overflow(tmp_path):
    cache_db = tmp_path / "rerank_cache.sqlite"
    now = int(time.time())

    with RerankCache(cache_db) as rcache:
        rcache.put_many("m", "q", [
            (1, "expired-1", 0.1),
            (2, "expired-2", 0.2),
            (3, "old-keep-overflow", 0.3),
            (4, "newer-1", 0.4),
            (5, "newer-2", 0.5),
            (6, "newest", 0.6),
        ])
        assert rcache._conn is not None
        with rcache._conn:
            # 1 and 2 expired (> 45 days old); 3..6 fresh with increasing timestamps.
            rcache._conn.execute("UPDATE rerank_scores SET used_at = ? WHERE doc_id = 1", (now - 60 * 86400,))
            rcache._conn.execute("UPDATE rerank_scores SET used_at = ? WHERE doc_id = 2", (now - 50 * 86400,))
            rcache._conn.execute("UPDATE rerank_scores SET used_at = ? WHERE doc_id = 3", (now - 10 * 86400,))
            rcache._conn.execute("UPDATE rerank_scores SET used_at = ? WHERE doc_id = 4", (now - 5 * 86400,))
            rcache._conn.execute("UPDATE rerank_scores SET used_at = ? WHERE doc_id = 5", (now - 2 * 86400,))
            rcache._conn.execute("UPDATE rerank_scores SET used_at = ? WHERE doc_id = 6", (now - 100,))

        # Touch behavior: doc 4 (> 1 day old) gets refreshed on hit; doc 6 (< 1 day old) stays untouched.
        hits = rcache.get_many("m", "q", [(4, "newer-1"), (6, "newest")])
        assert hits == {4: 0.4, 6: 0.6}
        ts4 = rcache._conn.execute("SELECT used_at FROM rerank_scores WHERE doc_id = 4").fetchone()[0]
        ts6 = rcache._conn.execute("SELECT used_at FROM rerank_scores WHERE doc_id = 6").fetchone()[0]
        assert ts4 >= now
        assert ts6 == now - 100

        # Prune: deletes doc 1 & 2 (expired) and doc 3 (oldest over max_rows=3).
        deleted = rcache.prune(max_age_days=45, max_rows=3)
        assert deleted == 3

        remaining = {
            r[0] for r in rcache._conn.execute("SELECT doc_id FROM rerank_scores").fetchall()
        }
        assert remaining == {4, 5, 6}


def test_fail_open_on_corrupt_or_unwritable_cache(tmp_path, monkeypatch, caplog):
    embeddings._RERANK_CACHE.clear()
    monkeypatch.setattr(embeddings, "_score", lambda q, texts: [0.42 for _ in texts])

    # Corrupt file containing non-SQLite garbage.
    corrupt_db = tmp_path / "corrupt.sqlite"
    corrupt_db.write_bytes(b"not a valid sqlite database header" * 16)

    with caplog.at_level(logging.WARNING, logger="council.rerank_cache"):
        with RerankCache(corrupt_db) as rcache, embeddings.use_persistent_rerank_cache(rcache):
            out = embeddings.rerank("Radverkehr", [(1, "Radweg"), (2, "Schule")])
            assert out == [(1, 0.42), (2, 0.42)]
            assert rcache.prune() == 0
    assert any("Rerank cache" in r.getMessage() for r in caplog.records)

    # Unwritable path (parent is an existing regular file).
    embeddings._RERANK_CACHE.clear()
    blocker = tmp_path / "file_blocker"
    blocker.write_text("x", encoding="utf-8")
    unwritable_db = blocker / "rerank_cache.sqlite"

    with RerankCache(unwritable_db) as rcache, embeddings.use_persistent_rerank_cache(rcache):
        out = embeddings.rerank("Radverkehr", [(1, "Radweg")])
        assert out == [(1, 0.42)]


def test_topic_intel_treffer_succeeds_with_100pct_persistent_cache_hits(tmp_path, monkeypatch):
    store = CouncilStore(tmp_path / "council.sqlite")
    cache_db = tmp_path / "rerank_cache.sqlite"
    try:
        store.save_session(CouncilSession(1, "Rat", "2026-06-01", "17:00", "Ratssaal"))
        with store._conn:
            store._insert_decision(
                1, 0, "decision", None, "Ö 1", "Ausbau Radweg Nadorster Straße",
                "Der Rat beschließt den Ausbau des Radwegs.", "accepted",
                None, None, None, [], None, None, None,
            )
            store._insert_decision(
                1, 1, "decision", None, "Ö 2", "Fahrradstraße am Pferdemarkt",
                "Umwidmung zur Fahrradstraße beschlossen.", "accepted",
                None, None, None, [], None, None, None,
            )
            store._insert_decision(
                1, 2, "decision", None, "Ö 3", "Jahresabschluss Feuerwehr",
                "Bericht über Fahrzeuge und Ausrüstung.", "accepted",
                None, None, None, [], None, None, None,
            )

        rows = store._conn.execute("SELECT id, title FROM council_decisions ORDER BY id").fetchall()
        id_by_title = {r["title"]: int(r["id"]) for r in rows}

        v_bike = np.array([1.0, 0.0, 0.0], dtype="float32")
        v_fire = np.array([0.8, 0.6, 0.0], dtype="float32")
        store.save_embeddings([
            (id_by_title["Ausbau Radweg Nadorster Straße"], v_bike.tobytes()),
            (id_by_title["Fahrradstraße am Pferdemarkt"], v_bike.tobytes()),
            (id_by_title["Jahresabschluss Feuerwehr"], v_fire.tobytes()),
        ])

        embeddings._matrix_cache = None
        embeddings._single_cache.clear()
        embeddings._RERANK_CACHE.clear()
        monkeypatch.setattr(
            embeddings,
            "embed",
            lambda texts: np.tile(v_bike, (len(texts), 1)).astype("float32"),
        )

        score_calls = 0

        def fake_score(query: str, texts: list[str]) -> list[float]:
            nonlocal score_calls
            score_calls += 1
            return [0.8 if ("Radweg" in t or "Fahrrad" in t) else -2.5 for t in texts]

        monkeypatch.setattr(embeddings, "_score", fake_score)

        # Cold pass populates the persistent cache.
        with RerankCache(cache_db) as rcache, embeddings.use_persistent_rerank_cache(rcache):
            cold_hits, cold_capped, cold_cand = topic_intel.treffer(
                store, "Radverkehr", "Radverkehr. Neue Radwege und Fahrradstraßen."
            )
            assert score_calls == 1
            assert cold_capped is False
            assert cold_cand == 3
            assert {did for did, _ in cold_hits} == {
                id_by_title["Ausbau Radweg Nadorster Straße"],
                id_by_title["Fahrradstraße am Pferdemarkt"],
            }

        # Warm pass: clear in-process cache and forbid any _score call.
        embeddings._RERANK_CACHE.clear()

        def must_not_score(query: str, texts: list[str]) -> list[float]:
            raise AssertionError("_score must not be called on 100% cache hit")

        monkeypatch.setattr(embeddings, "_score", must_not_score)

        with RerankCache(cache_db) as rcache, embeddings.use_persistent_rerank_cache(rcache):
            zeiten: dict = {}
            ranked = embeddings.hybrid_search(
                store, "Radverkehr", "Radverkehr. Neue Radwege und Fahrradstraßen.",
                top_k=10, pool=10, timings=zeiten,
            )
            assert "rerank_ms" in zeiten
            assert len(ranked) == 3

            # Clear in-process cache again so topic_intel.treffer itself hits SQLite 100%.
            embeddings._RERANK_CACHE.clear()
            warm_hits, warm_capped, warm_cand = topic_intel.treffer(
                store, "Radverkehr", "Radverkehr. Neue Radwege und Fahrradstraßen."
            )
            assert warm_hits == cold_hits
            assert warm_capped == cold_capped
            assert warm_cand == cold_cand
            assert rcache.hits == 6
            assert rcache.misses == 0
    finally:
        embeddings._matrix_cache = None
        store.close()


def test_embeddings_does_not_import_sqlite_or_rerank_cache():
    """Importing council.embeddings must stay lightweight for the ML daemon."""
    out = subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys, council.embeddings; "
            "print(' '.join(sorted(m for m in sys.modules "
            "if m in ('sqlite3', 'council.rerank_cache') or m.startswith('council.store'))))",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    assert out == "", f"unexpected imports by council.embeddings: {out}"


def test_sqlite_schema_exists(tmp_path):
    cache_db = tmp_path / "schema.sqlite"
    with RerankCache(cache_db):
        pass
    conn = sqlite3.connect(str(cache_db))
    try:
        cols = [r[1] for r in conn.execute("PRAGMA table_info(rerank_scores)").fetchall()]
        assert cols == ["model", "query_hash", "doc_id", "text_hash", "score", "used_at"]
    finally:
        conn.close()
