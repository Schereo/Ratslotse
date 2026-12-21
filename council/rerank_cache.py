"""Standalone persistent SQLite score cache for cross-encoder reranking.

Intended primarily for batch/cron workloads (such as ``match_topics_decisions.py``)
that re-score largely unchanged ``(model, query, doc_id, clipped_text)`` pairs
on every run. Stored in its own SQLite file (e.g. ``data/rerank_cache.sqlite``)
so ``council.sqlite``, backups, and dev mirrors stay untouched.

All DB operations are fail-open: if the cache file cannot be opened, is corrupt,
or fails on read/write/prune, a single warning is logged and the cache degrades
to empty hits / no-op writes so live scoring never breaks.
"""
from __future__ import annotations

import hashlib
import logging
import sqlite3
import threading
import time
from pathlib import Path

logger = logging.getLogger(__name__)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS rerank_scores (
    model      TEXT NOT NULL,
    query_hash TEXT NOT NULL,
    doc_id     INTEGER NOT NULL,
    text_hash  TEXT NOT NULL,
    score      REAL NOT NULL,
    used_at    INTEGER NOT NULL,
    PRIMARY KEY (model, query_hash, doc_id, text_hash)
);
CREATE INDEX IF NOT EXISTS idx_rerank_used_at ON rerank_scores(used_at);
"""

_CHUNK_SIZE = 400
_TOUCH_INTERVAL_S = 86400


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()


class RerankCache:
    """Thread-safe, fail-open SQLite cache for cross-encoder rerank scores."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self._lock = threading.Lock()
        self._conn: sqlite3.Connection | None = None
        self._warned = False
        self.hits: int = 0
        self.misses: int = 0

        conn: sqlite3.Connection | None = None
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(str(self.path), timeout=30, check_same_thread=False)
            conn.execute("PRAGMA journal_mode=WAL")
            conn.executescript(_SCHEMA)
            self._conn = conn
        except Exception as exc:  # noqa: BLE001 — fail-open cache must never break scoring
            if conn is not None:
                try:
                    conn.close()
                except Exception:  # noqa: BLE001
                    pass
            self._conn = None
            self._warn_once("open", exc)

    def _warn_once(self, action: str, exc: BaseException) -> None:
        if not self._warned:
            self._warned = True
            logger.warning("Rerank cache %s failed (%s): %s — falling back without cache",
                           action, self.path, exc)

    def __enter__(self) -> RerankCache:
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        self.close()

    def close(self) -> None:
        with self._lock:
            conn = self._conn
            self._conn = None
            if conn is not None:
                try:
                    conn.close()
                except Exception as exc:  # noqa: BLE001
                    self._warn_once("close", exc)

    def get_many(self, model: str, query: str, items: list[tuple[int, str]]) -> dict[int, float]:
        """Look up cached scores for ``[(doc_id, clipped_text), ...]``."""
        if not items:
            return {}
        qh = _sha256(query)
        th_by_id: dict[int, str] = {doc_id: _sha256(text) for doc_id, text in items}
        doc_ids = list(th_by_id.keys())

        with self._lock:
            if self._conn is None:
                self.misses += len(doc_ids)
                return {}
            now = int(time.time())
            found: dict[int, float] = {}
            to_touch: list[tuple[int, str, str, int, str]] = []
            try:
                for start in range(0, len(doc_ids), _CHUNK_SIZE):
                    chunk = doc_ids[start:start + _CHUNK_SIZE]
                    placeholders = ",".join("?" for _ in chunk)
                    rows = self._conn.execute(
                        f"SELECT doc_id, text_hash, score, used_at FROM rerank_scores "
                        f"WHERE model = ? AND query_hash = ? AND doc_id IN ({placeholders})",
                        (model, qh, *chunk),
                    ).fetchall()
                    for doc_id, text_hash, score, used_at in rows:
                        if th_by_id.get(doc_id) == text_hash:
                            found[doc_id] = float(score)
                            if now - int(used_at) > _TOUCH_INTERVAL_S:
                                to_touch.append((now, model, qh, doc_id, text_hash))
            except Exception as exc:  # noqa: BLE001 — fail-open on corrupt/unreadable DB
                self._warn_once("read", exc)
                self.misses += len(doc_ids)
                return {}

            if to_touch:
                try:
                    with self._conn:
                        self._conn.executemany(
                            "UPDATE rerank_scores SET used_at = ? "
                            "WHERE model = ? AND query_hash = ? AND doc_id = ? AND text_hash = ?",
                            to_touch,
                        )
                except Exception as exc:  # noqa: BLE001 — keep hits even if touch write fails
                    self._warn_once("touch", exc)

            self.hits += len(found)
            self.misses += len(doc_ids) - len(found)
            return found

    def put_many(self, model: str, query: str, entries: list[tuple[int, str, float]]) -> None:
        """Store newly computed scores ``[(doc_id, clipped_text, score), ...]``."""
        if not entries:
            return
        qh = _sha256(query)
        now = int(time.time())
        rows = [
            (model, qh, int(doc_id), _sha256(text), float(score), now)
            for doc_id, text, score in entries
        ]
        with self._lock:
            if self._conn is None:
                return
            try:
                with self._conn:
                    self._conn.executemany(
                        "INSERT OR REPLACE INTO rerank_scores "
                        "(model, query_hash, doc_id, text_hash, score, used_at) "
                        "VALUES (?, ?, ?, ?, ?, ?)",
                        rows,
                    )
            except Exception as exc:  # noqa: BLE001 — fail-open on write errors
                self._warn_once("write", exc)

    def prune(self, max_age_days: int = 45, max_rows: int = 250_000) -> int:
        """Remove expired entries and trim oldest entries beyond ``max_rows``."""
        with self._lock:
            if self._conn is None:
                return 0
            try:
                cutoff = int(time.time()) - max_age_days * 86400
                cap = max(max_rows, 0)
                deleted = 0
                with self._conn:
                    cur = self._conn.execute(
                        "DELETE FROM rerank_scores WHERE used_at < ?",
                        (cutoff,),
                    )
                    if cur.rowcount > 0:
                        deleted += cur.rowcount
                    row = self._conn.execute("SELECT COUNT(*) FROM rerank_scores").fetchone()
                    total = int(row[0]) if row else 0
                    if total > cap:
                        overflow = total - cap
                        cur2 = self._conn.execute(
                            "DELETE FROM rerank_scores WHERE rowid IN ("
                            "SELECT rowid FROM rerank_scores ORDER BY used_at ASC LIMIT ?)",
                            (overflow,),
                        )
                        if cur2.rowcount > 0:
                            deleted += cur2.rowcount
                return deleted
            except Exception as exc:  # noqa: BLE001 — fail-open on prune errors
                self._warn_once("prune", exc)
                return 0
