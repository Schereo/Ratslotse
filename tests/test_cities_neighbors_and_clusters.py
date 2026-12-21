"""Inkrementelle Nachbarschaften, Schema-Migration 12 und blockweises Clustering.

Prüft Parität (Kante für Kante, Reihenfolge für Reihenfolge) zwischen dem
inkrementellen Modus und dem Vollneuaufbau sowie zwischen blockweisem und
vollständigem Clustering.
"""
from __future__ import annotations

import sqlite3

import numpy as np
import pytest

from council.cities import clusters, index
from council.cities.model import Batch, File, FileRole, Paper
from council.cities.schema import MIGRATIONS, SCHEMA_VERSION
from council.cities.store import CitiesStore

MODELL = "test-mini"


def _norm(v: np.ndarray) -> np.ndarray:
    arr = np.asarray(v, dtype=np.float32)
    n = float(np.linalg.norm(arr))
    return arr / n if n > 0.0 else arr


def _all_neighbors(store: CitiesStore, model: str = MODELL) -> dict[str, list[tuple[str, str, float]]]:
    rows = store._conn.execute(
        "SELECT a_id, b_kind, b_id, score FROM neighbors "
        "WHERE model=? AND a_kind='paper' "
        "ORDER BY a_id, score DESC, b_id ASC",
        (model,),
    ).fetchall()
    out: dict[str, list[tuple[str, str, float]]] = {}
    for r in rows:
        out.setdefault(r["a_id"], []).append((r["b_kind"], r["b_id"], float(r["score"])))
    return out


def _seed_store(tmp_path, n_per_city: int = 12, dim: int = 16, seed: int = 7) -> tuple[CitiesStore, np.random.Generator]:
    rng = np.random.default_rng(seed)
    store = CitiesStore(tmp_path / "cities.sqlite")
    cities = ("oldenburg", "osnabrueck", "muenster")
    centres = [_norm(rng.normal(size=dim)) for _ in range(4)]

    papers: list[Paper] = []
    vecs: list[tuple[str, bytes]] = []
    for ci, city in enumerate(cities):
        for k in range(n_per_city):
            pid = f"{city[:2]}:p:{k:03d}"
            papers.append(Paper(pid, city, f"Vorlage {city} {k}"))
            base = centres[(k + ci) % len(centres)]
            v = _norm(base + 0.25 * rng.normal(size=dim))
            vecs.append((pid, v.tobytes()))
    store.upsert_batch(Batch(papers=papers))
    with store.transaction():
        for pid, blob in vecs:
            store.put_object_embedding("paper", pid, MODELL, f"h:{pid}", blob)
    return store, rng


def _assert_incremental_matches_full(
    store: CitiesStore,
    monkeypatch: pytest.MonkeyPatch,
    *,
    top_k: int = 8,
    min_score: float = 0.55,
    cross_body_only: bool = True,
) -> None:
    calls = {"update": 0, "replace": 0}
    orig_update = store.update_neighbor_state
    orig_replace = store.replace_neighbor_state

    def spy_update(*args, **kwargs):
        calls["update"] += 1
        return orig_update(*args, **kwargs)

    def spy_replace(*args, **kwargs):
        calls["replace"] += 1
        return orig_replace(*args, **kwargs)

    monkeypatch.setattr(store, "update_neighbor_state", spy_update)
    monkeypatch.setattr(store, "replace_neighbor_state", spy_replace)

    inc_n = index.build_neighbors(
        store, MODELL, top_k=top_k, min_score=min_score, cross_body_only=cross_body_only,
    )
    assert calls["update"] == 1 and calls["replace"] == 0, "erwartet wurde Modus 1 (inkrementell)"
    inc_edges = _all_neighbors(store, MODELL)
    assert inc_n == sum(len(v) for v in inc_edges.values())

    # Marker entfernen → erzwingt Modus 2 (Vollneuaufbau) als Referenz.
    store.meta_delete(f"neighbors_complete:{MODELL}")
    full_n = index.build_neighbors(
        store, MODELL, top_k=top_k, min_score=min_score, cross_body_only=cross_body_only,
    )
    assert calls["replace"] == 1, "erwartet wurde Modus 2 (Vollneuaufbau)"
    full_edges = _all_neighbors(store, MODELL)

    assert inc_n == full_n
    assert set(inc_edges) == set(full_edges)
    for a_id in sorted(full_edges):
        inc_list = inc_edges[a_id]
        full_list = full_edges[a_id]
        assert [(bk, bid) for bk, bid, _ in inc_list] == [(bk, bid) for bk, bid, _ in full_list], (
            f"Abweichung bei {a_id}: inkrementell={inc_list} vs voll={full_list}"
        )
        for (_, _, s1), (_, _, s2) in zip(inc_list, full_list):
            assert s1 == pytest.approx(s2, abs=1e-5)


# --------------------------------------------------------------- Migration 12

def test_migration_11_zu_12_und_frische_db_sind_gleich(tmp_path):
    fresh_path = tmp_path / "fresh.sqlite"
    fresh = CitiesStore(fresh_path)
    fresh_cols = {
        r[1] for r in fresh._conn.execute("PRAGMA table_info(neighbor_vector_state)")
    }
    fresh_indexes = {
        r[0] for r in fresh._conn.execute(
            "SELECT name FROM sqlite_master WHERE type='index' AND tbl_name='neighbors'")
    }
    assert fresh.meta_get("schema_version") == str(SCHEMA_VERSION) == "12"
    assert fresh_cols == {"model", "object_id", "body_id", "vector_hash"}
    assert "idx_neighbors_b" in fresh_indexes
    fresh.close()

    # Gewachsene DB auf Stand 11 simulieren (ohne Tabelle/Index aus Migration 12)
    # und Migration 12 direkt ausführen — prüft MIGRATIONS[12] unabhängig von SCHEMA.
    mig_path = tmp_path / "v11.sqlite"
    s = CitiesStore(mig_path)
    s.close()
    conn = sqlite3.connect(mig_path)
    with conn:
        conn.execute("DROP INDEX idx_neighbors_b")
        conn.execute("DROP TABLE neighbor_vector_state")
        conn.execute("UPDATE meta SET value='11' WHERE key='schema_version'")
    mig12_sql = dict(MIGRATIONS)[12]
    with conn:
        conn.executescript(mig12_sql)
        conn.execute("UPDATE meta SET value='12' WHERE key='schema_version'")
    mig_cols = {r[1] for r in conn.execute("PRAGMA table_info(neighbor_vector_state)")}
    mig_indexes = {
        r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='index' AND tbl_name='neighbors'")
    }
    conn.close()
    assert mig_cols == fresh_cols
    assert mig_indexes == fresh_indexes

    # Zweites Öffnen über CitiesStore bleibt folgenlos und hält Stand 12.
    reopened = CitiesStore(mig_path)
    assert reopened.meta_get("schema_version") == "12"
    reopened.close()


# ------------------------------------------------------------- Modus 0 (Skip)

def test_modus_0_ueberspringt_unveraenderten_bestand(tmp_path, monkeypatch):
    store, _rng = _seed_store(tmp_path)
    try:
        n1 = index.build_neighbors(store, MODELL, top_k=8, min_score=0.55)
        assert n1 > 0
        before_ts = {
            (r["a_id"], r["b_id"]): r["computed_at"]
            for r in store._conn.execute("SELECT a_id, b_id, computed_at FROM neighbors WHERE model=?", (MODELL,))
        }

        def verboten(*args, **kwargs):
            raise AssertionError("Modus 0 darf keine Nachbarn neu schreiben")

        monkeypatch.setattr(store, "replace_neighbors_batch", verboten)
        monkeypatch.setattr(store, "replace_neighbors", verboten)
        monkeypatch.setattr(store, "replace_neighbor_state", verboten)
        monkeypatch.setattr(store, "update_neighbor_state", verboten)

        n2 = index.build_neighbors(store, MODELL, top_k=8, min_score=0.55)
        assert n2 == n1
        after_ts = {
            (r["a_id"], r["b_id"]): r["computed_at"]
            for r in store._conn.execute("SELECT a_id, b_id, computed_at FROM neighbors WHERE model=?", (MODELL,))
        }
        assert after_ts == before_ts
    finally:
        store.close()


# --------------------------------------------------------- Modus 1 vs Modus 2

def test_inkrementell_ein_und_fuenf_neue_papiere(tmp_path, monkeypatch):
    store, rng = _seed_store(tmp_path, n_per_city=15, seed=11)
    try:
        assert index.build_neighbors(store, MODELL, top_k=8, min_score=0.55) > 0

        # 1 neues Papier
        store.upsert_batch(Batch(papers=[Paper("ol:p:new0", "oldenburg", "Neu 0")]))
        v0 = _norm(rng.normal(size=16))
        store.put_object_embedding("paper", "ol:p:new0", MODELL, "h:new0", v0.tobytes())
        _assert_incremental_matches_full(store, monkeypatch, top_k=8, min_score=0.55)

        # 5 neue Papiere über verschiedene Städte
        cities = ("oldenburg", "osnabrueck", "muenster", "osnabrueck", "oldenburg")
        store.upsert_batch(Batch(papers=[
            Paper(f"x:new:{i}", cities[i], f"Neu {i}") for i in range(5)
        ]))
        for i in range(5):
            vi = _norm(rng.normal(size=16))
            store.put_object_embedding("paper", f"x:new:{i}", MODELL, f"h:x{i}", vi.tobytes())
        _assert_incremental_matches_full(store, monkeypatch, top_k=8, min_score=0.55)
    finally:
        store.close()


def test_inkrementell_vektor_steigt_auf_und_faellt_ab(tmp_path, monkeypatch):
    store, _rng = _seed_store(tmp_path, n_per_city=14, seed=21)
    try:
        assert index.build_neighbors(store, MODELL, top_k=8, min_score=0.55) > 0

        # Ziel-Vektor von ol:p:000 auslesen und os:p:013 exakt darauf setzen (steigt in Top-K ein).
        row = store._conn.execute(
            "SELECT vector FROM object_embeddings WHERE object_id='ol:p:000' AND model=?", (MODELL,)
        ).fetchone()
        target_vec = np.frombuffer(row["vector"], dtype=np.float32).copy()
        store.put_object_embedding("paper", "os:p:013", MODELL, "h:up", target_vec.tobytes())
        _assert_incremental_matches_full(store, monkeypatch, top_k=8, min_score=0.55)

        # Jetzt os:p:013 in die entgegengesetzte Richtung drehen (fällt aus Top-K heraus,
        # ehemaliger Rang 9 rückt nach).
        neg_vec = (-target_vec).astype(np.float32)
        store.put_object_embedding("paper", "os:p:013", MODELL, "h:down", neg_vec.tobytes())
        _assert_incremental_matches_full(store, monkeypatch, top_k=8, min_score=0.55)
    finally:
        store.close()


def test_inkrementell_stadtwechsel_kippt_beide_richtungen(tmp_path, monkeypatch):
    store, _rng = _seed_store(tmp_path, n_per_city=12, seed=31)
    try:
        assert index.build_neighbors(store, MODELL, top_k=8, min_score=0.55) > 0

        # os:p:001 wechselt von osnabrueck nach oldenburg:
        # - fällt bei Oldenburger Papieren raus (jetzt gleiche Stadt, Rang 9 rückt nach)
        # - kommt bei Osnabrücker Papieren rein (jetzt fremde Stadt)
        with store._conn:
            store._conn.execute("UPDATE papers SET body_id='oldenburg' WHERE id='os:p:001'")
        _assert_incremental_matches_full(store, monkeypatch, top_k=8, min_score=0.55)
    finally:
        store.close()


def test_inkrementell_loeschen_entfernt_quelle_und_rueckt_rang_9_nach(tmp_path, monkeypatch):
    store, _rng = _seed_store(tmp_path, n_per_city=12, seed=41)
    try:
        assert index.build_neighbors(store, MODELL, top_k=8, min_score=0.55) > 0
        # Ein Papier löschen, auf das mindestens ein anderes Papier zeigt.
        ref_row = store._conn.execute(
            "SELECT b_id FROM neighbors WHERE model=? AND a_kind='paper' LIMIT 1", (MODELL,)
        ).fetchone()
        assert ref_row is not None
        victim = ref_row["b_id"]
        with store._conn:
            store._conn.execute("DELETE FROM object_embeddings WHERE object_id=? AND model=?", (victim, MODELL))
            store._conn.execute("DELETE FROM papers WHERE id=?", (victim,))

        _assert_incremental_matches_full(store, monkeypatch, top_k=8, min_score=0.55)
        assert victim not in _all_neighbors(store, MODELL)
        assert not store.neighbors_referencing(MODELL, "paper", [victim])
    finally:
        store.close()


def test_inkrementell_exakter_gleichstand_an_rang_8_und_schwelle(tmp_path, monkeypatch):
    store = CitiesStore(tmp_path / "cities.sqlite")
    try:
        # Ein Oldenburger Papier auf e0 = [1, 0, 0, 0]
        # 10 Osnabrücker Papiere mit exakt gleichem Skalarprodukt 0.80 (Gleichstand auf Rang 8)
        # plus 2 Osnabrücker Papiere exakt auf min_score = 0.55.
        papers = [Paper("ol:0", "oldenburg", "Basis")]
        vecs: list[tuple[str, np.ndarray]] = [("ol:0", np.array([1.0, 0.0, 0.0, 0.0], dtype=np.float32))]

        y80 = float(np.sqrt(1.0 - 0.80 * 0.80))
        for i in range(10):
            pid = f"os:t:{i:02d}"
            papers.append(Paper(pid, "osnabrueck", f"Tie {i}"))
            # Identisches Skalarprodukt 0.80 mit ol:0
            v = np.array([0.80, y80, 0.0, 0.0], dtype=np.float32)
            vecs.append((pid, v))

        y55 = float(np.sqrt(1.0 - 0.55 * 0.55))
        papers.append(Paper("os:edge:01", "osnabrueck", "Kante 1"))
        vecs.append(("os:edge:01", np.array([0.55, 0.0, y55, 0.0], dtype=np.float32)))

        store.upsert_batch(Batch(papers=papers))
        for pid, v in vecs:
            store.put_object_embedding("paper", pid, MODELL, f"h:{pid}", v.tobytes())

        index.build_neighbors(store, MODELL, top_k=8, min_score=0.55)

        # Neues Papier genau im Gleichstand 0.80 mit kleinerer ID (sortiert vor os:t:07!)
        # und ein weiteres genau auf min_score = 0.55.
        store.upsert_batch(Batch(papers=[
            Paper("os:a:00", "osnabrueck", "Tie-Sieger"),
            Paper("os:edge:00", "osnabrueck", "Kante 0"),
        ]))
        store.put_object_embedding(
            "paper", "os:a:00", MODELL, "h:a00",
            np.array([0.80, 0.0, 0.0, y80], dtype=np.float32).tobytes(),
        )
        store.put_object_embedding(
            "paper", "os:edge:00", MODELL, "h:e00",
            np.array([0.55, 0.0, 0.0, y55], dtype=np.float32).tobytes(),
        )
        _assert_incremental_matches_full(store, monkeypatch, top_k=8, min_score=0.55)

        # Prüfen, dass os:a:00 tatsächlich den Gleichstand gewinnt (lexikografisch vor os:t:*).
        ol_bids = [b_id for _bk, b_id, _sc in _all_neighbors(store, MODELL)["ol:0"]]
        assert ol_bids[0] == "os:a:00"
        assert len(ol_bids) == 8
    finally:
        store.close()


def test_absturz_und_parameterwechsel_loesen_vollneuaufbau_aus(tmp_path, monkeypatch):
    store, _rng = _seed_store(tmp_path, n_per_city=8, seed=51)
    try:
        n_init = index.build_neighbors(store, MODELL, top_k=8, min_score=0.55)
        assert n_init > 0

        # 1) Absturz-Erholung: Marker weg und eine Nachbarschaft kaputt → Modus 2 repariert alles.
        store.meta_delete(f"neighbors_complete:{MODELL}")
        victim_src = next(iter(_all_neighbors(store, MODELL)))
        store.delete_neighbors_for_sources(MODELL, "paper", [victim_src])
        assert store.neighbor_count(MODELL) < n_init

        n_repaired = index.build_neighbors(store, MODELL, top_k=8, min_score=0.55)
        assert n_repaired == n_init
        assert store.meta_get(f"neighbors_complete:{MODELL}") is not None

        # 2) Parameterwechsel: top_k 8 → 4 erzwingt Modus 2.
        calls = {"replace": 0}
        orig_replace = store.replace_neighbor_state
        monkeypatch.setattr(
            store, "replace_neighbor_state",
            lambda *a, **k: (calls.__setitem__("replace", calls["replace"] + 1), orig_replace(*a, **k))[1],
        )
        n_k4 = index.build_neighbors(store, MODELL, top_k=4, min_score=0.55)
        assert calls["replace"] == 1
        assert n_k4 <= n_init
        assert all(len(v) <= 4 for v in _all_neighbors(store, MODELL).values())

        # 3) Parameterwechsel: min_score 0.55 → 0.85 erzwingt Modus 2.
        n_s85 = index.build_neighbors(store, MODELL, top_k=4, min_score=0.85)
        assert calls["replace"] == 2
        assert n_s85 <= n_k4
        assert all(sc >= 0.85 for rows in _all_neighbors(store, MODELL).values() for _, _, sc in rows)
    finally:
        store.close()


def test_embed_objects_liest_volltext_nur_ohne_annotation(tmp_path, monkeypatch):
    store = CitiesStore(tmp_path / "cities.sqlite")
    try:
        store.upsert_batch(Batch(
            papers=[
                Paper("ol:p:1", "oldenburg", "Mit Annotation"),
                Paper("ol:p:2", "oldenburg", "Ohne Annotation"),
            ],
            files=[
                File("ol:f:1", "oldenburg", FileRole.MAIN, paper_id="ol:p:1"),
                File("ol:f:2", "oldenburg", FileRole.MAIN, paper_id="ol:p:2"),
            ],
        ))
        store.put_text("ol:f:1", "council", "1", "Text 1", 1, "ok")
        store.put_text("ol:f:2", "council", "1", "Text 2", 1, "ok")
        store.put_annotation(
            "paper", "ol:p:1", "classify", "2",
            {"summary": "Kurz.", "instrument": "Ding"}, "h1",
        )

        gelesen: list[str] = []
        orig_text = store.text_for_paper

        def spy_text(paper_id: str, *args, **kwargs):
            gelesen.append(paper_id)
            return orig_text(paper_id, *args, **kwargs)

        monkeypatch.setattr(store, "text_for_paper", spy_text)
        monkeypatch.setattr(
            index, "_embed",
            lambda texte: np.ones((len(texte), 4), dtype=np.float32),
        )

        assert index.embed_objects(store, MODELL) == 2
        assert gelesen == ["ol:p:2"]
    finally:
        store.close()


# --------------------------------------------------------- Blockweises Clustering

def test_gruppen_blockweise_ist_identisch_zu_vollmatrix():
    rng = np.random.default_rng(123)
    dim = 24
    n = 600
    # Mischung aus dichten Clustern, Ketten und isolierten Punkten.
    vecs: list[np.ndarray] = []
    # 15 dichte Cluster à 20 Vektoren (300)
    for _ in range(15):
        c = _norm(rng.normal(size=dim))
        for _ in range(20):
            vecs.append(_norm(c + 0.18 * rng.normal(size=dim)))
    # 5 Ketten à 20 Vektoren (100)
    for _ in range(5):
        a = _norm(rng.normal(size=dim))
        b = _norm(rng.normal(size=dim))
        for t in np.linspace(0.0, 1.0, 20):
            vecs.append(_norm((1.0 - t) * a + t * b))
    # 200 Zufallsvektoren
    for _ in range(200):
        vecs.append(_norm(rng.normal(size=dim)))

    matrix = np.vstack(vecs).astype(np.float32)
    assert matrix.shape == (n, dim)
    naehe = matrix @ matrix.T

    for thr in (0.78, 0.86, 0.92):
        ref = clusters._gruppen(naehe, thr)
        for bs in (64, 256):
            got = clusters._gruppen_blockweise(matrix, thr, block_size=bs)
            assert got == ref, f"Abweichung bei thr={thr}, block_size={bs}"


def test_gleiche_ideen_vereinen_blockweise_ueber_256_gruppen():
    rng = np.random.default_rng(77)
    dim = 16
    n_groups = 310  # > 256, erzwingt mehrere Blöcke
    centres = [_norm(rng.normal(size=dim)) for _ in range(40)]

    vecs: list[np.ndarray] = []
    gruppen: list[list[int]] = []
    instrumente: list[str] = []
    idx = 0
    for g in range(n_groups):
        c = centres[g % len(centres)]
        label = f"instrument {g % 25}"
        members: list[int] = []
        for _ in range(2):
            vecs.append(_norm(c + 0.08 * rng.normal(size=dim)))
            instrumente.append(label)
            members.append(idx)
            idx += 1
        gruppen.append(members)

    matrix = np.vstack(vecs).astype(np.float32)

    # Referenz mit voller m @ m.T Matrix
    mitten = []
    typisch = []
    menge = []
    for g in gruppen:
        mitte = matrix[g].mean(axis=0)
        mitte = mitte / (float(np.linalg.norm(mitte)) or 1.0)
        mitten.append(mitte)
        bester = max(g, key=lambda i: float(matrix[i] @ mitte))
        typisch.append(instrumente[bester])
        menge.append({instrumente[i] for i in g if instrumente[i]})
    m = np.vstack(mitten)
    naehe = m @ m.T
    eltern = list(range(len(gruppen)))

    def wurzel(x: int) -> int:
        while eltern[x] != x:
            eltern[x] = eltern[eltern[x]]
            x = eltern[x]
        return x

    for a in range(len(gruppen)):
        for b in np.nonzero(naehe[a, a + 1:] >= clusters.VEREINEN_AB)[0]:
            b = a + 1 + int(b)
            if (typisch[a] and typisch[a] in menge[b]) or (typisch[b] and typisch[b] in menge[a]):
                wa, wb = wurzel(a), wurzel(b)
                if wa != wb:
                    eltern[wb] = wa
    ref_map: dict[int, list[int]] = {}
    for gi, g in enumerate(gruppen):
        ref_map.setdefault(wurzel(gi), []).extend(g)
    ref = [sorted(g) for g in ref_map.values()]

    got = clusters.gleiche_ideen_vereinen(gruppen, matrix, instrumente)
    assert got == ref
    assert len(got) < len(gruppen)
