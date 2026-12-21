"""Tests for council_embeddings schema migration and hash/model reuse in scripts/embed_decisions.py."""
from __future__ import annotations

import hashlib
import sqlite3
import sys
from pathlib import Path

import numpy as np

WURZEL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WURZEL))
sys.path.insert(0, str(WURZEL / "scripts"))

import embed_decisions  # noqa: E402
from council import embeddings  # noqa: E402
from council.store import CouncilStore  # noqa: E402


def _deterministic_embed(texts: list[str], *, salt: str = "v1") -> np.ndarray:
    """Produce deterministic, L2-normalised 8-dim float32 vectors from text + salt."""
    vecs = np.empty((len(texts), 8), dtype="float32")
    for i, text in enumerate(texts):
        digest = hashlib.sha256(f"{salt}|{text}".encode()).digest()
        raw = np.frombuffer(digest[:32], dtype="<u4").astype("float32")
        # Map to [-1, 1] and normalise so dot products are proper cosines.
        v = (raw / np.float32(2**31)) - np.float32(1.0)
        norm = float(np.linalg.norm(v))
        vecs[i] = v / np.float32(norm if norm > 0 else 1.0)
    return vecs


def _insert_decision(store: CouncilStore, decision_id: int, title: str, summary: str, interest: int = 50) -> None:
    with store._conn:
        store._conn.execute(
            "INSERT INTO council_decisions "
            "(id, ksinr, position, kind, item_number, title, summary, interest) "
            "VALUES (?, 100, ?, 'decision', ?, ?, ?, ?)",
            (decision_id, decision_id, str(decision_id), title, summary, interest),
        )


def test_legacy_council_embeddings_migration(tmp_path):
    """Opening a DB with a legacy 2-column council_embeddings adds text_hash and model."""
    db = tmp_path / "legacy_council.sqlite"
    conn = sqlite3.connect(db)
    try:
        conn.execute(
            "CREATE TABLE council_embeddings ("
            "decision_id INTEGER PRIMARY KEY, "
            "vector BLOB NOT NULL)"
        )
        conn.execute(
            "INSERT INTO council_embeddings (decision_id, vector) VALUES (1, ?)",
            (np.ones(4, dtype="float32").tobytes(),),
        )
        conn.commit()
    finally:
        conn.close()

    store = CouncilStore(db)
    try:
        cols = {r[1] for r in store._conn.execute("PRAGMA table_info(council_embeddings)").fetchall()}
        assert {"decision_id", "vector", "text_hash", "model"} <= cols
        row = store._conn.execute(
            "SELECT decision_id, vector, text_hash, model FROM council_embeddings WHERE decision_id = 1"
        ).fetchone()
        assert row is not None
        assert row["decision_id"] == 1
        assert row["text_hash"] is None
        assert row["model"] is None
    finally:
        store.close()


def test_embed_decisions_hash_and_model_reuse(tmp_path, monkeypatch):
    db = tmp_path / "council.sqlite"
    store = CouncilStore(db)
    try:
        _insert_decision(store, 1, "Radweg Nadorster Straße", "Ausbau des Radwegs beschlossen.", interest=80)
        _insert_decision(store, 2, "Schulbau Eversten", "Neubau der Grundschule Eversten.", interest=70)
        _insert_decision(store, 3, "Haushalt 2026", "Verabschiedung des Haushaltsplans.", interest=60)
        _insert_decision(store, 4, "Stadion Marschweg", "Sanierung der Flutlichtanlage.", interest=90)
    finally:
        store.close()

    calls: list[list[str]] = []
    active_model = {"name": "test/model-v1"}

    def fake_embed(texts: list[str]) -> np.ndarray:
        calls.append(list(texts))
        return _deterministic_embed(texts, salt=active_model["name"])

    monkeypatch.setattr(embeddings, "MODEL", active_model["name"])
    monkeypatch.setattr(embeddings, "embed", fake_embed)
    monkeypatch.setattr(embeddings, "embed_vorlagen_missing", lambda *a, **kw: 0)
    monkeypatch.setattr(embeddings, "embed_presse_missing", lambda *a, **kw: 0)
    monkeypatch.setattr(embeddings, "embed_wortbeitraege_missing", lambda *a, **kw: 0)

    # 1st run: embeds all 4 decisions and persists text_hash + model.
    stats1 = embed_decisions.process(db, top_k=2, threshold=-1.0)
    assert stats1["decisions"] == 4
    assert len(calls) == 1
    assert len(calls[0]) == 4

    conn = sqlite3.connect(db)
    try:
        rows1 = conn.execute(
            "SELECT decision_id, vector, text_hash, model FROM council_embeddings ORDER BY decision_id"
        ).fetchall()
        similar1 = conn.execute(
            "SELECT decision_id, neighbor_id, rank, score FROM council_similar "
            "ORDER BY decision_id, rank"
        ).fetchall()
    finally:
        conn.close()
    assert [r[0] for r in rows1] == [1, 2, 3, 4]
    assert all(r[2] and len(r[2]) == 64 for r in rows1)
    assert all(r[3] == "test/model-v1" for r in rows1)
    assert len(similar1) == 4 * 2

    # 2nd run (unchanged): 0 embed calls, identical vectors and council_similar rows.
    calls.clear()
    stats2 = embed_decisions.process(db, top_k=2, threshold=-1.0)
    assert stats2["decisions"] == 4
    assert calls == []

    conn = sqlite3.connect(db)
    try:
        rows2 = conn.execute(
            "SELECT decision_id, vector, text_hash, model FROM council_embeddings ORDER BY decision_id"
        ).fetchall()
        similar2 = conn.execute(
            "SELECT decision_id, neighbor_id, rank, score FROM council_similar "
            "ORDER BY decision_id, rank"
        ).fetchall()
    finally:
        conn.close()
    assert rows2 == rows1
    assert similar2 == similar1

    # 3rd run: modify decision 2, add decision 5, delete decision 4.
    store = CouncilStore(db)
    try:
        with store._conn:
            store._conn.execute(
                "UPDATE council_decisions SET summary = ? WHERE id = 2",
                ("Erweiterter Neubau der Grundschule Eversten mit Mensa.",),
            )
            store._conn.execute("DELETE FROM council_decisions WHERE id = 4")
        _insert_decision(store, 5, "Fernwärme Innenstadt", "Ausbau des Fernwärmenetzes.", interest=75)
    finally:
        store.close()

    calls.clear()
    stats3 = embed_decisions.process(db, top_k=2, threshold=-1.0)
    assert stats3["decisions"] == 4
    assert len(calls) == 1
    assert len(calls[0]) == 2
    assert any("Mensa" in t for t in calls[0])
    assert any("Fernwärme" in t for t in calls[0])

    conn = sqlite3.connect(db)
    try:
        rows3 = {
            r[0]: (r[1], r[2], r[3])
            for r in conn.execute(
                "SELECT decision_id, vector, text_hash, model FROM council_embeddings"
            ).fetchall()
        }
    finally:
        conn.close()
    assert sorted(rows3.keys()) == [1, 2, 3, 5]
    assert 4 not in rows3
    # Unchanged decisions 1 and 3 keep exact same vector + hash + model.
    by_id1 = {r[0]: (r[1], r[2], r[3]) for r in rows1}
    assert rows3[1] == by_id1[1]
    assert rows3[3] == by_id1[3]
    # Modified decision 2 updated both vector and text_hash.
    assert rows3[2][0] != by_id1[2][0]
    assert rows3[2][1] != by_id1[2][1]

    # 4th run: change embeddings.MODEL -> re-embeds all 4 decisions cleanly.
    active_model["name"] = "test/model-v2"
    monkeypatch.setattr(embeddings, "MODEL", "test/model-v2")
    calls.clear()
    stats4 = embed_decisions.process(db, top_k=2, threshold=-1.0)
    assert stats4["decisions"] == 4
    assert len(calls) == 1
    assert len(calls[0]) == 4

    conn = sqlite3.connect(db)
    try:
        rows4 = conn.execute(
            "SELECT decision_id, vector, text_hash, model FROM council_embeddings ORDER BY decision_id"
        ).fetchall()
    finally:
        conn.close()
    assert [r[0] for r in rows4] == [1, 2, 3, 5]
    assert all(r[3] == "test/model-v2" for r in rows4)
    for did, vec, _th, _m in rows4:
        assert vec != rows3[did][0]
