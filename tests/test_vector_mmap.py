"""Tests for channel vector generations and shared read-only FP32 mmap snapshots."""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import stat
import sys
import time
from pathlib import Path

import numpy as np

WURZEL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WURZEL))
sys.path.insert(0, str(WURZEL / "web" / "backend"))
sys.path.insert(0, str(WURZEL / "scripts"))

import build_vector_mmap  # noqa: E402
from council import embeddings, vector_mmap  # noqa: E402
from council.store import CouncilStore  # noqa: E402


def _unit_vec(seed: str, dim: int = 16) -> np.ndarray:
    buf = bytearray()
    counter = 0
    while len(buf) < dim * 4:
        buf.extend(hashlib.sha256(f"{seed}|{counter}".encode()).digest())
        counter += 1
    raw = np.frombuffer(bytes(buf[: dim * 4]), dtype="<u4").astype("float32")
    v = (raw / np.float32(2**31)) - np.float32(1.0)
    norm = float(np.linalg.norm(v))
    return (v / np.float32(norm if norm > 0 else 1.0)).astype("<f4")


def _reset_caches() -> None:
    embeddings._matrix_cache = None
    embeddings._vorlage_matrix_cache = None
    embeddings._presse_matrix_cache = None
    embeddings._anlage_matrix_cache = None
    embeddings._wb_matrix_cache = None
    embeddings._wb_daten_cache = None
    embeddings._single_cache.clear()
    embeddings._RERANK_CACHE.clear()


def _populate_all_channels(db: Path) -> CouncilStore:
    store = CouncilStore(db)
    with store._conn:
        store._conn.execute(
            "INSERT INTO council_sessions "
            "(ksinr, committee, session_date, session_time, location, fetched_at) "
            "VALUES (100, 'Rat', '2026-06-01', '17:00', 'Rathaus', '2026-06-01T12:00:00'), "
            "(101, 'Finanzausschuss', '2026-09-15', '17:00', 'Rathaus', '2026-09-15T12:00:00')"
        )
        store._conn.executemany(
            "INSERT INTO council_decisions "
            "(id, ksinr, position, kind, item_number, title, summary, template_number, interest) "
            "VALUES (?, ?, ?, 'decision', ?, ?, ?, ?, ?)",
            [
                (1, 100, 1, "1", "Radweg Nadorster Straße", "Ausbau des Radwegs beschlossen.", "2026/001", 80),
                (2, 100, 2, "2", "Schulbau Eversten", "Neubau der Grundschule Eversten.", "2026/002", 75),
                (3, 101, 1, "1", "Stadion Marschweg", "Sanierung der Flutlichtanlage.", "2026/003", 90),
            ],
        )
        store._conn.executemany(
            "INSERT INTO council_templates (kvonr, template_number, title, fetched_at, status, raw_text) "
            "VALUES (?, ?, ?, '2026-06-01T12:00:00', 'ok', ?)",
            [
                (201, "2026/001", "Radweg Nadorster Straße", "Sachverhalt: Der Radweg wird ausgebaut."),
                (202, "2026/002", "Schulbau Eversten", "Sachverhalt: Neubau einer dreizügigen Grundschule."),
            ],
        )
        store._conn.executemany(
            "INSERT INTO council_attachments (document_id, kvonr, label, url, fetched_at, status, raw_text) "
            "VALUES (?, ?, ?, ?, '2026-06-01T12:00:00', 'ok', ?)",
            [
                (301, 201, "Verkehrsgutachten Radweg", "https://example.org/a301.pdf", "Gutachten zum Radweg."),
                (302, 202, "Bodengutachten Grundschule", "https://example.org/a302.pdf", "Bodenprobe Eversten."),
            ],
        )
        store._conn.executemany(
            "INSERT INTO council_press (id, url, news_id, title, date, text, fetched_at) "
            "VALUES (?, ?, ?, ?, ?, ?, '2026-06-10T12:00:00')",
            [
                (401, "https://example.org/pm/401", 401, "Neuer Radweg startet", "2026-06-10", "Bauarbeiten beginnen."),
                (402, "https://example.org/pm/402", 402, "Grundschule Eversten", "2026-07-01", "Spatenstich erfolgt."),
            ],
        )
        store._conn.executemany(
            "INSERT INTO council_speeches (id, ksinr, position, kind, top, speaker, party, text, extracted_at) "
            "VALUES (?, ?, ?, 'speech', ?, ?, ?, ?, '2026-06-02T12:00:00')",
            [
                (501, 100, 1, "Radweg Nadorster Straße", "M. Beispiel", "SPD", "Wir unterstützen den Radweg-Ausbau."),
                (502, 101, 1, "Stadion Marschweg", "A. Muster", "CDU", "Die Flutlichtanlage ist dringend nötig."),
            ],
        )

    store.save_embeddings([
        (1, _unit_vec("dec-1").tobytes()),
        (2, _unit_vec("dec-2").tobytes()),
        (3, _unit_vec("dec-3").tobytes()),
    ])
    store.replace_vorlage_embeddings(
        "2026/001",
        "vh-1",
        [("Radweg Sachverhalt Teil 1", _unit_vec("vor-1-0").tobytes()),
         ("Radweg Begründung Teil 2", _unit_vec("vor-1-1").tobytes())],
    )
    store.replace_vorlage_embeddings(
        "2026/002",
        "vh-2",
        [("Grundschule Eversten Sachverhalt", _unit_vec("vor-2-0").tobytes())],
    )
    store.replace_presse_embeddings(
        401,
        "ph-1",
        [("Neuer Radweg startet im Sommer", _unit_vec("pm-401-0").tobytes())],
    )
    store.replace_presse_embeddings(
        402,
        "ph-2",
        [("Grundschule Eversten Spatenstich", _unit_vec("pm-402-0").tobytes()),
         ("Fertigstellung für 2028 geplant", _unit_vec("pm-402-1").tobytes())],
    )
    store.replace_anlage_embeddings(
        301,
        "ah-1",
        [("Verkehrsgutachten Radweg | Zählung 2026", _unit_vec("anl-301-0").tobytes())],
    )
    store.replace_anlage_embeddings(
        302,
        "ah-2",
        [("Bodengutachten Grundschule | Probe Nord", _unit_vec("anl-302-0").tobytes()),
         ("Bodengutachten Grundschule | Probe Süd", _unit_vec("anl-302-1").tobytes())],
    )
    store.replace_wortbeitrag_embedding(501, "wh-501", _unit_vec("wb-501").tobytes())
    store.replace_wortbeitrag_embedding(502, "wh-502", _unit_vec("wb-502").tobytes())
    return store


def test_vector_generations_schema_and_migration(tmp_path):
    # Fresh DB has council_vector_generations from SCHEMA.
    fresh = CouncilStore(tmp_path / "fresh.sqlite")
    try:
        cols = {
            r[1]
            for r in fresh._conn.execute("PRAGMA table_info(council_vector_generations)").fetchall()
        }
        assert cols == {"channel", "generation", "row_count", "model", "updated_at"}
    finally:
        fresh.close()

    # Legacy DB without council_vector_generations gets it via _migrate() idempotently.
    legacy_db = tmp_path / "legacy.sqlite"
    conn = sqlite3.connect(legacy_db)
    try:
        conn.execute(
            "CREATE TABLE council_embeddings (decision_id INTEGER PRIMARY KEY, vector BLOB NOT NULL)"
        )
        conn.commit()
    finally:
        conn.close()

    for _ in range(2):
        store = CouncilStore(legacy_db)
        try:
            cols = {
                r[1]
                for r in store._conn.execute("PRAGMA table_info(council_vector_generations)").fetchall()
            }
            assert cols == {"channel", "generation", "row_count", "model", "updated_at"}
        finally:
            store.close()


def test_build_mmap_bit_identical_matrices_and_searches(tmp_path, monkeypatch):
    db = tmp_path / "council.sqlite"
    mmap_dir = tmp_path / "vectors"
    store = _populate_all_channels(db)
    try:
        model_name = embeddings.MODEL
        # 1. Load all 5 channels via SQLite streaming (VECTOR_MMAP_DIR unset).
        monkeypatch.delenv("VECTOR_MMAP_DIR", raising=False)
        _reset_caches()
        dec_sql = embeddings._matrix(store)
        vor_sql = embeddings._vorlage_matrix(store)
        pm_sql = embeddings._presse_matrix(store)
        anl_sql = embeddings._anlage_matrix(store)
        wb_sql = embeddings._wb_matrix(store)

        assert not isinstance(dec_sql[1], np.memmap)
        assert not isinstance(vor_sql[2], np.memmap)
        assert not isinstance(pm_sql[2], np.memmap)
        assert not isinstance(anl_sql[2], np.memmap)
        assert not isinstance(wb_sql[1], np.memmap)

        # Deterministic fake embed/rerank to compare all search functions bit-identically.
        def fake_embed(texts: list[str]) -> np.ndarray:
            return np.stack([_unit_vec(f"q|{t}") for t in texts]).astype("float32")

        def fake_rerank(query: str, docs: list[tuple], max_chars: int | None = None) -> list[tuple]:
            scored = []
            for doc_id, text in docs:
                h = int(hashlib.sha256(f"{query}|{doc_id}|{text[:40]}".encode()).hexdigest()[:8], 16)
                scored.append((doc_id, -0.2 + (h % 1000) / 1000.0))
            return sorted(scored, key=lambda x: -x[1])

        monkeypatch.setattr(embeddings, "embed", fake_embed)
        monkeypatch.setattr(embeddings, "rerank", fake_rerank)

        qv = fake_embed(["Radweg Nadorster"])[0]
        res_sql = {
            "search": embeddings.search(store, "Radweg Nadorster", top_k=3, min_score=-1.0),
            "hybrid": embeddings.hybrid_search(store, "Radweg Nadorster", "Radweg Ausbau", top_k=3, pool=3),
            "vorlagen": embeddings.search_vorlagen(store, qv, top_k=3, min_score=-1.0),
            "presse": embeddings.search_presse(store, "Radweg", "Radweg Ausbau", top_k=3, min_score=-1.0),
            "anlagen": embeddings.search_anlagen(store, "Radweg", "Verkehrsgutachten", top_k=3, min_score=-1.0),
            "wb": embeddings.search_wortbeitraege(store, "Radweg", "Radweg Ausbau", top_k=3, min_score=-1.0),
        }

        # 2. Build all 5 mmap snapshots via CLI and verify idempotency + permissions.
        rc = build_vector_mmap.main(["--db", str(db), "--out", str(mmap_dir)])
        assert rc == 0
        second_run = vector_mmap.build_all(db, mmap_dir, model=model_name)
        assert all(r["skipped"] is True for r in second_run)
        for p in mmap_dir.iterdir():
            assert stat.S_IMODE(p.stat().st_mode) == 0o644

        # 3. Enable VECTOR_MMAP_DIR and verify memmap loading + bit-identical arrays & search outputs.
        monkeypatch.setenv("VECTOR_MMAP_DIR", str(mmap_dir))
        _reset_caches()

        dec_mm = embeddings._matrix(store)
        vor_mm = embeddings._vorlage_matrix(store)
        pm_mm = embeddings._presse_matrix(store)
        anl_mm = embeddings._anlage_matrix(store)
        wb_mm = embeddings._wb_matrix(store)

        assert isinstance(dec_mm[1], np.memmap)
        assert isinstance(vor_mm[2], np.memmap) and isinstance(vor_mm[1], np.memmap)
        assert isinstance(pm_mm[2], np.memmap) and isinstance(pm_mm[1], np.memmap)
        assert isinstance(anl_mm[2], np.memmap) and isinstance(anl_mm[1], np.memmap)
        assert isinstance(wb_mm[1], np.memmap)

        assert dec_mm[0] == dec_sql[0] and np.array_equal(dec_mm[1], dec_sql[1])
        assert vor_mm[0] == vor_sql[0] and np.array_equal(vor_mm[1], vor_sql[1]) and np.array_equal(vor_mm[2], vor_sql[2])
        assert pm_mm[0] == pm_sql[0] and np.array_equal(pm_mm[1], pm_sql[1]) and np.array_equal(pm_mm[2], pm_sql[2])
        assert anl_mm[0] == anl_sql[0] and np.array_equal(anl_mm[1], anl_sql[1]) and np.array_equal(anl_mm[2], anl_sql[2])
        assert wb_mm[0] == wb_sql[0] and np.array_equal(wb_mm[1], wb_sql[1])

        # Verify system_monitor reports mmap=True on mapped matrices and mmap=False on wb_daten.
        from app import system_monitor

        internals = system_monitor.inspect_api_internals()
        by_name = {m["name"]: m for m in internals["matrices"]}
        for ch in ("decisions", "vorlagen", "presse", "anlagen", "wortbeitraege"):
            assert by_name[ch]["loaded"] is True
            assert by_name[ch]["mmap"] is True
        assert by_name["wb_daten"]["mmap"] is False

        res_mm = {
            "search": embeddings.search(store, "Radweg Nadorster", top_k=3, min_score=-1.0),
            "hybrid": embeddings.hybrid_search(store, "Radweg Nadorster", "Radweg Ausbau", top_k=3, pool=3),
            "vorlagen": embeddings.search_vorlagen(store, qv, top_k=3, min_score=-1.0),
            "presse": embeddings.search_presse(store, "Radweg", "Radweg Ausbau", top_k=3, min_score=-1.0),
            "anlagen": embeddings.search_anlagen(store, "Radweg", "Verkehrsgutachten", top_k=3, min_score=-1.0),
            "wb": embeddings.search_wortbeitraege(store, "Radweg", "Radweg Ausbau", top_k=3, min_score=-1.0),
        }
        assert res_mm == res_sql
    finally:
        _reset_caches()
        store.close()


def test_generation_bump_invalidates_same_count_and_gc_keeps_two(tmp_path, monkeypatch):
    db = tmp_path / "council.sqlite"
    mmap_dir = tmp_path / "vectors"
    store = _populate_all_channels(db)
    try:
        monkeypatch.setenv("VECTOR_MMAP_DIR", str(mmap_dir))
        _reset_caches()

        r1 = vector_mmap.build_channel(store._conn, "decisions", mmap_dir, keep_generations=2)
        gen1 = r1["generation"]
        assert r1["skipped"] is False
        ids1, mat1 = embeddings._matrix(store)
        assert isinstance(mat1, np.memmap)
        assert ids1 == [1, 2, 3]
        old_vec2 = mat1[1].copy()

        # Modify ONLY vector for decision_id=2 (same row count=3 and same max_id=3!).
        new_vec2 = _unit_vec("dec-2-updated")
        store.save_embeddings([
            (1, _unit_vec("dec-1").tobytes()),
            (2, new_vec2.tobytes()),
            (3, _unit_vec("dec-3").tobytes()),
        ])
        # Immediately invalidates cache and falls back to live SQLite (no stale mmap data!).
        ids_live, mat_live = embeddings._matrix(store)
        assert not isinstance(mat_live, np.memmap)
        assert ids_live == [1, 2, 3]
        assert np.array_equal(mat_live[1], new_vec2)
        assert not np.array_equal(mat_live[1], old_vec2)

        # Build generation 2 -> gen1 file stays intact on disk (keep_generations=2).
        time.sleep(0.02)
        r2 = vector_mmap.build_channel(store._conn, "decisions", mmap_dir, keep_generations=2)
        gen2 = r2["generation"]
        assert gen2 != gen1
        assert (mmap_dir / f"decisions.{gen1}.f32").is_file()
        assert (mmap_dir / f"decisions.{gen2}.f32").is_file()

        ids2, mat2 = embeddings._matrix(store)
        assert isinstance(mat2, np.memmap)
        assert np.array_equal(mat2[1], new_vec2)

        # Build generation 3 -> GC removes gen1 while keeping gen2 and active gen3.
        time.sleep(0.02)
        vec2_v3 = _unit_vec("dec-2-v3")
        store.save_embeddings([
            (1, _unit_vec("dec-1").tobytes()),
            (2, vec2_v3.tobytes()),
            (3, _unit_vec("dec-3").tobytes()),
        ])
        r3 = vector_mmap.build_channel(store._conn, "decisions", mmap_dir, keep_generations=2)
        gen3 = r3["generation"]
        assert gen3 not in (gen1, gen2)
        assert not (mmap_dir / f"decisions.{gen1}.f32").exists()
        assert not (mmap_dir / f"decisions.{gen1}.meta.json").exists()
        assert (mmap_dir / f"decisions.{gen2}.f32").is_file()
        assert (mmap_dir / f"decisions.{gen3}.f32").is_file()

        # Also verify wortbeitraege single-vector update changes version string & reloads.
        rw1 = vector_mmap.build_channel(store._conn, "wortbeitraege", mmap_dir, keep_generations=2)
        ver_before = store.wortbeitraege_embeddings_version()
        _, wb_mm = embeddings._wb_matrix(store)
        assert isinstance(wb_mm, np.memmap)
        new_wb = _unit_vec("wb-501-updated")
        store.replace_wortbeitrag_embedding(501, "wh-501-v2", new_wb.tobytes())
        ver_after = store.wortbeitraege_embeddings_version()
        assert ver_after != ver_before
        assert isinstance(ver_after, str)
        wb_ids, wb_live = embeddings._wb_matrix(store)
        assert not isinstance(wb_live, np.memmap)
        assert wb_ids == [501, 502]
        assert np.array_equal(wb_live[0], new_wb)
        assert rw1["generation"] != ""
    finally:
        _reset_caches()
        store.close()


def test_corrupt_missing_or_mismatched_mmap_falls_back_to_sqlite(tmp_path, monkeypatch):
    db = tmp_path / "council.sqlite"
    mmap_dir = tmp_path / "vectors"
    store = _populate_all_channels(db)
    try:
        monkeypatch.setenv("VECTOR_MMAP_DIR", str(mmap_dir))
        res_dec = vector_mmap.build_channel(store._conn, "decisions", mmap_dir)
        res_vor = vector_mmap.build_channel(store._conn, "vorlagen", mmap_dir)

        # 1. Truncated .f32 file -> transparent fallback to SQLite streaming.
        f32_dec = mmap_dir / f"decisions.{res_dec['generation']}.f32"
        f32_dec.write_bytes(f32_dec.read_bytes()[:-4])
        _reset_caches()
        ids, mat = embeddings._matrix(store)
        assert not isinstance(mat, np.memmap)
        assert ids == [1, 2, 3]
        assert mat.shape == (3, 16)

        # 2. Truncated .idx.i32 file -> transparent fallback for chunk channel.
        idx_vor = mmap_dir / f"vorlagen.{res_vor['generation']}.idx.i32"
        idx_vor.write_bytes(idx_vor.read_bytes()[:-2])
        _reset_caches()
        vnrs, vidxs, vmat = embeddings._vorlage_matrix(store)
        assert not isinstance(vmat, np.memmap)
        assert vnrs == ["2026/001", "2026/001", "2026/002"]
        assert list(vidxs) == [0, 1, 0]

        # 3. Missing .meta.json -> fallback.
        meta_vor = mmap_dir / f"vorlagen.{res_vor['generation']}.meta.json"
        meta_vor.unlink()
        _reset_caches()
        vnrs2, _, vmat2 = embeddings._vorlage_matrix(store)
        assert not isinstance(vmat2, np.memmap)
        assert len(vnrs2) == 3

        # 4. Wrong model in meta.json -> fallback.
        res_pm = vector_mmap.build_channel(store._conn, "presse", mmap_dir)
        meta_pm = mmap_dir / f"presse.{res_pm['generation']}.meta.json"
        meta = json.loads(meta_pm.read_text(encoding="utf-8"))
        meta["model"] = "other/model"
        meta_pm.write_text(json.dumps(meta), encoding="utf-8")
        _reset_caches()
        pids, _, pmat = embeddings._presse_matrix(store)
        assert not isinstance(pmat, np.memmap)
        assert pids == [401, 402, 402]

        # 5. Mismatched generation token -> load_channel returns None.
        assert (
            vector_mmap.load_channel(
                "presse",
                ("deadbeefdeadbeef", embeddings.MODEL, 3),
                model=embeddings.MODEL,
            )
            is None
        )
    finally:
        _reset_caches()
        store.close()


def test_prefault_on_memmap_and_edge_cases(tmp_path):
    # Create a multi-page (> 16 KiB) read-only memmap and verify prefault leaves bytes intact.
    arr = np.arange(5000, dtype="<f4").reshape(250, 20)
    path = tmp_path / "big.f32"
    path.write_bytes(arr.tobytes())
    mm = np.memmap(path, dtype="<f4", mode="r", shape=(250, 20))
    vector_mmap.prefault(mm)
    assert np.array_equal(mm, arr)

    # Empty memmap, regular ndarray, and None must be safe no-ops.
    empty_path = tmp_path / "empty.f32"
    empty_path.write_bytes(b"")
    vector_mmap.prefault(np.zeros((0, 0), dtype="float32"))
    vector_mmap.prefault(None)
    assert os.path.exists(empty_path)
