#!/usr/bin/env python3
"""Compute semantic nearest-neighbour links between council decisions.

Embeds every decision (fastembed, offline) and stores each decision's top-K most
similar decisions in ``council_similar`` so the web app can show "Ähnliche
Beschlüsse". fastembed is intentionally NOT in requirements — install it just for
this run so the deploy pipeline stays untouched::

    pip install fastembed
    python scripts/embed_decisions.py
    python scripts/embed_decisions.py --top-k 6 --threshold 0.45
"""
from __future__ import annotations

import argparse
import hashlib
import os
import sys
from collections import Counter
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / ".env")

from council import embeddings, vector_mmap  # noqa: E402
from council.store import CouncilStore  # noqa: E402

COUNCIL_DB = ROOT / "data" / "council.sqlite"


def process(db: Path, top_k: int = 6, threshold: float = 0.45, batch: int = 256) -> dict:
    import numpy as np

    store = CouncilStore(db)
    changed_channels: list[str] = []
    model = embeddings.MODEL
    try:
        rows = sorted(store.decisions_for_embedding(), key=lambda r: int(r["id"]))
        ids = [int(r["id"]) for r in rows]
        texts = [str(r["text"]) for r in rows]
        n = len(ids)
        if n == 0:
            return {"decisions": 0, "links": 0, "vorlagen_chunks": 0}

        interest_by_id = {
            int(r[0]): r[1]
            for r in store._conn.execute(
                "SELECT id, interest FROM council_decisions WHERE interest IS NOT NULL"
            ).fetchall()
        }

        hashes = [hashlib.sha256(t.encode("utf-8", "replace")).hexdigest() for t in texts]

        emb_cols = {
            r[1] for r in store._conn.execute("PRAGMA table_info(council_embeddings)").fetchall()
        }
        has_meta = {"text_hash", "model"} <= emb_cols
        existing: dict[int, tuple[bytes | None, str | None, str | None]] = {}
        if has_meta:
            for row in store._conn.execute(
                "SELECT decision_id, vector, text_hash, model FROM council_embeddings"
            ).fetchall():
                existing[int(row[0])] = (
                    bytes(row[1]) if row[1] is not None else None,
                    row[2],
                    row[3],
                )
        else:
            for row in store._conn.execute(
                "SELECT decision_id, vector FROM council_embeddings"
            ).fetchall():
                existing[int(row[0])] = (
                    bytes(row[1]) if row[1] is not None else None,
                    None,
                    None,
                )

        reused_candidates: dict[int, np.ndarray] = {}
        for idx, (did, th) in enumerate(zip(ids, hashes)):
            entry = existing.get(did)
            if entry is None:
                continue
            vec_bytes, stored_hash, stored_model = entry
            if (
                stored_hash == th
                and stored_model == model
                and vec_bytes is not None
                and len(vec_bytes) > 0
                and len(vec_bytes) % 4 == 0
            ):
                reused_candidates[idx] = np.frombuffer(vec_bytes, dtype="float32")

        reused: dict[int, np.ndarray] = {}
        reused_dim: int | None = None
        if reused_candidates:
            dim_counts = Counter(int(v.shape[0]) for v in reused_candidates.values())
            reused_dim = dim_counts.most_common(1)[0][0]
            for idx, vec in reused_candidates.items():
                if int(vec.shape[0]) == reused_dim:
                    reused[idx] = vec

        missing_indices = [i for i in range(n) if i not in reused]
        print(
            f"Embedding {n} decisions ({len(missing_indices)} neu/geändert, "
            f"{n - len(missing_indices)} wiederverwendet)…",
            flush=True,
        )

        missing_vecs: np.ndarray | None = None
        if missing_indices:
            missing_vecs = np.asarray(
                embeddings.embed([texts[i] for i in missing_indices]),
                dtype="float32",
            )
            if (
                missing_vecs.ndim != 2
                or missing_vecs.shape[0] != len(missing_indices)
                or missing_vecs.shape[1] <= 0
            ):
                raise ValueError(f"Unexpected embedding matrix shape: {missing_vecs.shape}")
            if reused_dim is not None and int(missing_vecs.shape[1]) != reused_dim:
                reused.clear()
                missing_indices = list(range(n))
                missing_vecs = np.asarray(embeddings.embed(texts), dtype="float32")
                if missing_vecs.ndim != 2 or missing_vecs.shape[0] != n or missing_vecs.shape[1] <= 0:
                    raise ValueError(f"Unexpected embedding matrix shape: {missing_vecs.shape}")
            dim = int(missing_vecs.shape[1])
        else:
            assert reused_dim is not None
            dim = reused_dim

        vecs = np.empty((n, dim), dtype="float32")
        for idx, vec in reused.items():
            vecs[idx] = vec
        if missing_indices and missing_vecs is not None:
            for pos, idx in enumerate(missing_indices):
                vecs[idx] = missing_vecs[pos]

        out: list[tuple] = []
        if n > 1 and top_k > 0:
            k = min(top_k, n - 1)
            for start in range(0, n, batch):
                block = vecs[start:start + batch] @ vecs.T  # (b, n)
                for bi, row in enumerate(block):
                    i = start + bi
                    row[i] = -1.0  # exclude self
                    if k < n - 1:
                        idx = np.argpartition(-row, k)[:k]
                    else:
                        idx = np.array([j for j in range(n) if j != i], dtype=np.intp)
                    idx = idx[np.argsort(-row[idx])]
                    # RL-U15: bei praktisch gleicher Ähnlichkeit (±0.01) gewinnt der
                    # interessantere Nachbar — reine Zweitsortierung, Cosine bleibt Chef.
                    idx = sorted(idx, key=lambda j: (-round(float(row[j]), 2),
                                                     -(interest_by_id.get(int(ids[j])) or 0)))
                    rank = 0
                    for j in idx:
                        s = float(row[j])
                        if s < threshold:
                            break
                        out.append((ids[i], int(ids[j]), rank, s))
                        rank += 1
                print(f"  {min(start + batch, n)}/{n}", flush=True)

        store.set_similar(out)
        # Store/update only changed or new vectors to keep WAL writes minimal,
        # and remove vectors for decisions that no longer exist.
        id_set = set(ids)
        stale_ids = sorted(existing.keys() - id_set)
        upserts = [
            (ids[i], vecs[i].tobytes(), hashes[i], model)
            for i in missing_indices
        ]
        if upserts or stale_ids:
            with store._conn:
                if upserts:
                    if has_meta:
                        store._conn.executemany(
                            "INSERT INTO council_embeddings (decision_id, vector, text_hash, model) "
                            "VALUES (?, ?, ?, ?) "
                            "ON CONFLICT(decision_id) DO UPDATE SET "
                            "vector = excluded.vector, text_hash = excluded.text_hash, model = excluded.model",
                            upserts,
                        )
                    else:
                        store._conn.executemany(
                            "INSERT OR REPLACE INTO council_embeddings (decision_id, vector) VALUES (?, ?)",
                            [(did, vec) for did, vec, _, _ in upserts],
                        )
                if stale_ids:
                    store._conn.executemany(
                        "DELETE FROM council_embeddings WHERE decision_id = ?",
                        [(did,) for did in stale_ids],
                    )
                vector_mmap.bump_generation(store._conn, "decisions", n, model)
            changed_channels.append("decisions")

        # Vorlagen-Chunk-Index für die Hybrid-Suche: Sachverhalt/Begründung je
        # Vorlage in ~4 Fenstern embedden (auch aktuelle Vorlagen ohne Beschluss).
        # Hash-idempotent — nach dem ersten Volllauf embeddet jeder weitere nur
        # neue/geänderte Vorlagen.
        n_chunks = embeddings.embed_vorlagen_missing(store, batch=batch, progress=True)
        if n_chunks > 0:
            changed_channels.append("vorlagen")

        # Presse-Chunks als Wochen-Backstop (der tägliche check_presse embeddet
        # Neues sofort; hier wird nachgeholt, was dort ohne fastembed liegen blieb).
        n_presse = embeddings.embed_presse_missing(store)
        if n_presse > 0:
            changed_channels.append("presse")
        n_wb = embeddings.embed_wortbeitraege_missing(store)
        if n_wb > 0:
            changed_channels.append("wortbeitraege")

        stats = {"decisions": n, "links": len(out), "vorlagen_chunks": n_chunks,
                 "presse_chunks": n_presse, "wortbeitraege": n_wb}
    finally:
        store.close()
    if changed_channels:
        vector_mmap.refresh_if_configured(db, channels=changed_channels, model=model)
    return stats


def main() -> int:
    os.environ.setdefault("ML_CALLER", "cron")
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--db", type=Path, default=COUNCIL_DB)
    ap.add_argument("--top-k", type=int, default=6)
    ap.add_argument("--threshold", type=float, default=0.45)
    args = ap.parse_args()

    stats = process(args.db, args.top_k, args.threshold)
    print(f"\n=== done: {stats['links']} links for {stats['decisions']} decisions, "
          f"{stats['vorlagen_chunks']} neue Vorlagen-Chunks ===")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
