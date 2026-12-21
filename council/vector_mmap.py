"""Shared read-only memory-mapped FP32 embedding snapshots and channel generations.

Each embedding channel (decisions, vorlagen, presse, anlagen, wortbeitraege)
tracks a generation token in ``council_vector_generations``. Live writes bump
the token to a fresh random hex string so process-local caches invalidate
immediately even when row count and max ID stay unchanged (e.g. re-embedding a
single item or switching models).

``build_channel()`` / ``scripts/build_vector_mmap.py`` materialize immutable,
content-addressed FP32 files under ``VECTOR_MMAP_DIR`` and store the
deterministic 16-hex SHA-256 content digest in ``council_vector_generations``.
Prod blue/green workers and the read-only Incus Dev container then ``mmap`` the
exact same immutable files and share physical OS page-cache pages.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import secrets
import sqlite3
import struct
import sys
from collections.abc import Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal, overload

logger = logging.getLogger("ratslotse.vector_mmap")

DEFAULT_EMBED_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"

FLAT_CHANNELS: tuple[str, ...] = ("decisions", "wortbeitraege")
CHUNK_CHANNELS: tuple[str, ...] = ("vorlagen", "presse", "anlagen")
CHANNELS: tuple[str, ...] = ("decisions", "vorlagen", "presse", "anlagen", "wortbeitraege")

_CHANNEL_QUERIES: dict[str, tuple[str, bool]] = {
    "decisions": (
        "SELECT decision_id, vector FROM council_embeddings ORDER BY decision_id",
        False,
    ),
    "wortbeitraege": (
        "SELECT contribution_id, vector FROM council_speeches_embeddings ORDER BY contribution_id",
        False,
    ),
    "vorlagen": (
        "SELECT template_number, chunk_idx, vector FROM council_template_embeddings "
        "ORDER BY template_number, chunk_idx",
        True,
    ),
    "presse": (
        "SELECT press_id, chunk_idx, vector FROM council_press_embeddings "
        "ORDER BY press_id, chunk_idx",
        True,
    ),
    "anlagen": (
        "SELECT document_id, chunk_idx, vector FROM council_anlage_embeddings "
        "ORDER BY document_id, chunk_idx",
        True,
    ),
}

_SAFE_GEN_RE = re.compile(r"^[0-9a-f]{16}$")
_SNAPSHOT_FILE_RE = re.compile(r"^([a-z_]+)\.([0-9a-f]{16})\.(f32|idx\.i32|meta\.json)$")
_BATCH_SIZE = 1024

_CREATE_GENERATIONS_SQL = (
    "CREATE TABLE IF NOT EXISTS council_vector_generations ("
    "channel TEXT PRIMARY KEY, "
    "generation TEXT NOT NULL, "
    "row_count INTEGER NOT NULL, "
    "model TEXT NOT NULL, "
    "updated_at TEXT NOT NULL)"
)

_UPSERT_GENERATION_SQL = (
    "INSERT INTO council_vector_generations "
    "(channel, generation, row_count, model, updated_at) "
    "VALUES (?, ?, ?, ?, ?) "
    "ON CONFLICT(channel) DO UPDATE SET "
    "generation = excluded.generation, "
    "row_count = excluded.row_count, "
    "model = excluded.model, "
    "updated_at = excluded.updated_at"
)


def default_model() -> str:
    """Return the active embedding model name without importing ``council.embeddings``."""
    emb = sys.modules.get("council.embeddings")
    if emb is not None and hasattr(emb, "MODEL"):
        return str(emb.MODEL)
    return os.environ.get("COUNCIL_EMBED_MODEL", DEFAULT_EMBED_MODEL)


def configured_dir() -> Path | None:
    """Return ``VECTOR_MMAP_DIR`` as a ``Path`` when configured, else ``None``."""
    raw = os.environ.get("VECTOR_MMAP_DIR", "").strip()
    return Path(raw) if raw else None


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def bump_generation(
    conn: sqlite3.Connection,
    channel: str,
    row_count: int = -1,
    model: str | None = None,
) -> str:
    """Write a fresh random generation token for ``channel`` inside caller's transaction."""
    if channel not in _CHANNEL_QUERIES:
        raise ValueError(f"Unknown vector channel: {channel!r}")
    gen = secrets.token_hex(8)
    model_name = model if model is not None else default_model()
    conn.execute(_UPSERT_GENERATION_SQL, (channel, gen, int(row_count), model_name, _now_iso()))
    return gen


def read_generation(
    conn: sqlite3.Connection,
    channel: str,
    fallback: tuple[Any, ...],
) -> tuple[Any, ...]:
    """Return ``(generation, model, *fallback)`` when tracked, else ``(*fallback, data_version)``."""
    try:
        row = conn.execute(
            "SELECT generation, model FROM council_vector_generations WHERE channel = ?",
            (channel,),
        ).fetchone()
    except sqlite3.OperationalError as exc:
        if "no such table" not in str(exc).lower():
            raise
        row = None
    if row is not None:
        return (str(row[0]), str(row[1]), *fallback)
    data_version = conn.execute("PRAGMA data_version").fetchone()[0]
    return (*fallback, data_version)


def read_generation_str(
    conn: sqlite3.Connection,
    channel: str,
    fallback: str,
) -> str:
    """String-compatible generation key for ``wortbeitraege_embeddings_version``."""
    try:
        row = conn.execute(
            "SELECT generation FROM council_vector_generations WHERE channel = ?",
            (channel,),
        ).fetchone()
    except sqlite3.OperationalError as exc:
        if "no such table" not in str(exc).lower():
            raise
        row = None
    if row is not None:
        return f"{row[0]}:{fallback}"
    return fallback


def _channel_paths(out_dir: Path, channel: str, generation: str) -> tuple[Path, Path, Path]:
    prefix = f"{channel}.{generation}"
    return (
        out_dir / f"{prefix}.f32",
        out_dir / f"{prefix}.idx.i32",
        out_dir / f"{prefix}.meta.json",
    )


def _snapshot_valid(
    out_dir: Path,
    channel: str,
    generation: str,
    is_chunk: bool,
    rows: int,
    dim: int,
    model_name: str,
) -> bool:
    f32_path, idx_path, meta_path = _channel_paths(out_dir, channel, generation)
    try:
        if not (meta_path.is_file() and f32_path.is_file()):
            return False
        if f32_path.stat().st_size != rows * dim * 4:
            return False
        if is_chunk:
            if not idx_path.is_file() or idx_path.stat().st_size != rows * 4:
                return False
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if not isinstance(meta, dict):
            return False
        ids = meta.get("ids")
        return (
            meta.get("version") == 1
            and meta.get("channel") == channel
            and meta.get("generation") == generation
            and meta.get("model") == model_name
            and int(meta.get("rows", -1)) == rows
            and int(meta.get("dim", -1)) == dim
            and bool(meta.get("chunked")) is is_chunk
            and isinstance(ids, list)
            and len(ids) == rows
        )
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        return False


def _hash_pass(
    conn: sqlite3.Connection,
    channel: str,
    query: str,
    is_chunk: bool,
    model_name: str,
) -> tuple[str, int, int]:
    """Stream channel rows from SQLite and compute the deterministic content digest."""
    hasher = hashlib.sha256()
    hasher.update(f"v1\0{channel}\0{model_name}\0".encode())
    rows = 0
    dim = 0
    cur = conn.cursor()
    cur.row_factory = None  # type: ignore[assignment]
    try:
        cur.execute(query)
        while batch := cur.fetchmany(_BATCH_SIZE):
            for rec in batch:
                if is_chunk:
                    item_id, chunk_idx, blob = rec[0], int(rec[1]), bytes(rec[2])
                    key_bytes = f"{item_id}\0{chunk_idx}\0".encode()
                else:
                    item_id, blob = rec[0], bytes(rec[1])
                    key_bytes = f"{item_id}\0".encode()
                blen = len(blob)
                if blen == 0 or blen % 4 != 0:
                    raise ValueError(f"Invalid float32 vector length {blen} in {channel} (id={item_id!r})")
                row_dim = blen // 4
                if dim == 0:
                    dim = row_dim
                elif row_dim != dim:
                    raise ValueError(
                        f"Inconsistent vector dimension in {channel}: expected {dim}, got {row_dim} (id={item_id!r})"
                    )
                hasher.update(key_bytes)
                hasher.update(struct.pack("<I", blen))
                hasher.update(blob)
                rows += 1
    finally:
        cur.close()
    hasher.update(struct.pack("<QQ", rows, dim))
    return hasher.hexdigest()[:16], rows, dim


def _write_snapshot_pass(
    conn: sqlite3.Connection,
    channel: str,
    query: str,
    is_chunk: bool,
    out_dir: Path,
    model_name: str,
) -> tuple[str, int, int]:
    """Stream channel rows directly to temp files, fsync, chmod 0644, and atomically replace."""
    nonce = f"{os.getpid()}.{secrets.token_hex(4)}"
    tmp_f32 = out_dir / f".tmp.{channel}.{nonce}.f32"
    tmp_idx = out_dir / f".tmp.{channel}.{nonce}.idx.i32" if is_chunk else None
    tmp_meta = out_dir / f".tmp.{channel}.{nonce}.meta.json"

    hasher = hashlib.sha256()
    hasher.update(f"v1\0{channel}\0{model_name}\0".encode())
    ids: list[Any] = []
    rows = 0
    dim = 0

    try:
        cur = conn.cursor()
        cur.row_factory = None  # type: ignore[assignment]
        f_idx = open(tmp_idx, "wb") if tmp_idx is not None else None
        try:
            with open(tmp_f32, "wb") as f_vec:
                cur.execute(query)
                while batch := cur.fetchmany(_BATCH_SIZE):
                    for rec in batch:
                        if is_chunk:
                            item_id, chunk_idx, blob = rec[0], int(rec[1]), bytes(rec[2])
                            key_bytes = f"{item_id}\0{chunk_idx}\0".encode()
                            if f_idx is not None:
                                f_idx.write(struct.pack("<i", chunk_idx))
                        else:
                            item_id, blob = rec[0], bytes(rec[1])
                            key_bytes = f"{item_id}\0".encode()
                        blen = len(blob)
                        if blen == 0 or blen % 4 != 0:
                            raise ValueError(
                                f"Invalid float32 vector length {blen} in {channel} (id={item_id!r})"
                            )
                        row_dim = blen // 4
                        if dim == 0:
                            dim = row_dim
                        elif row_dim != dim:
                            raise ValueError(
                                f"Inconsistent vector dimension in {channel}: "
                                f"expected {dim}, got {row_dim} (id={item_id!r})"
                            )
                        f_vec.write(blob)
                        hasher.update(key_bytes)
                        hasher.update(struct.pack("<I", blen))
                        hasher.update(blob)
                        ids.append(item_id)
                        rows += 1
                f_vec.flush()
                os.fsync(f_vec.fileno())
            if f_idx is not None:
                f_idx.flush()
                os.fsync(f_idx.fileno())
        finally:
            cur.close()
            if f_idx is not None:
                f_idx.close()

        hasher.update(struct.pack("<QQ", rows, dim))
        if rows == 0:
            tmp_f32.unlink(missing_ok=True)
            if tmp_idx is not None:
                tmp_idx.unlink(missing_ok=True)
            digest = hashlib.sha256(f"empty|{channel}|{model_name}".encode()).hexdigest()
            return f"empty-{digest[:10]}", 0, 0

        gen = hasher.hexdigest()[:16]
        f32_path, idx_path, meta_path = _channel_paths(out_dir, channel, gen)

        os.chmod(tmp_f32, 0o644)
        os.replace(tmp_f32, f32_path)
        if tmp_idx is not None:
            os.chmod(tmp_idx, 0o644)
            os.replace(tmp_idx, idx_path)

        meta = {
            "version": 1,
            "channel": channel,
            "generation": gen,
            "model": model_name,
            "rows": rows,
            "dim": dim,
            "dtype": "<f4",
            "chunked": is_chunk,
            "ids": ids,
        }
        with open(tmp_meta, "w", encoding="utf-8") as f_meta:
            json.dump(meta, f_meta, separators=(",", ":"), ensure_ascii=False)
            f_meta.flush()
            os.fsync(f_meta.fileno())
        os.chmod(tmp_meta, 0o644)
        os.replace(tmp_meta, meta_path)
        return gen, rows, dim
    except Exception:
        tmp_f32.unlink(missing_ok=True)
        if tmp_idx is not None:
            tmp_idx.unlink(missing_ok=True)
        tmp_meta.unlink(missing_ok=True)
        raise


def _gc_old_generations(
    out_dir: Path,
    channel: str,
    active_gen: str,
    keep_generations: int,
) -> None:
    """Remove older snapshot files for ``channel`` beyond ``keep_generations``."""
    keep = max(1, int(keep_generations))
    by_gen: dict[str, list[Path]] = {}
    try:
        entries = list(out_dir.iterdir())
    except OSError:
        return
    for entry in entries:
        m = _SNAPSHOT_FILE_RE.match(entry.name)
        if m is None or m.group(1) != channel:
            continue
        by_gen.setdefault(m.group(2), []).append(entry)

    others: list[tuple[float, str]] = []
    for gen, files in by_gen.items():
        if gen == active_gen:
            continue
        mtime = 0.0
        for p in files:
            try:
                mtime = max(mtime, p.stat().st_mtime)
            except OSError:
                pass
        others.append((mtime, gen))

    others.sort(reverse=True)
    for _mtime, gen in others[max(0, keep - 1):]:
        for p in by_gen.get(gen, ()):
            try:
                p.unlink(missing_ok=True)
            except OSError:
                logger.debug("Could not remove old snapshot file %s", p, exc_info=True)


def _sync_generation_row(
    conn: sqlite3.Connection,
    channel: str,
    generation: str,
    rows: int,
    model_name: str,
) -> None:
    cur_row = conn.execute(
        "SELECT generation, row_count, model FROM council_vector_generations WHERE channel = ?",
        (channel,),
    ).fetchone()
    if (
        cur_row is not None
        and str(cur_row[0]) == generation
        and int(cur_row[1]) == rows
        and str(cur_row[2]) == model_name
    ):
        return
    with conn:
        conn.execute(_UPSERT_GENERATION_SQL, (channel, generation, rows, model_name, _now_iso()))


def build_channel(
    conn: sqlite3.Connection,
    channel: str,
    out_dir: Path,
    *,
    model: str | None = None,
    keep_generations: int = 2,
) -> dict[str, Any]:
    """Build or verify the immutable mmap snapshot for one embedding channel."""
    if channel not in _CHANNEL_QUERIES:
        raise ValueError(f"Unknown vector channel: {channel!r}")
    query, is_chunk = _CHANNEL_QUERIES[channel]
    model_name = model if model is not None else default_model()
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    with conn:
        conn.execute(_CREATE_GENERATIONS_SQL)

    gen, rows, dim = _hash_pass(conn, channel, query, is_chunk, model_name)
    if rows == 0:
        digest = hashlib.sha256(f"empty|{channel}|{model_name}".encode()).hexdigest()
        empty_gen = f"empty-{digest[:10]}"
        _sync_generation_row(conn, channel, empty_gen, 0, model_name)
        _gc_old_generations(out_dir, channel, empty_gen, keep_generations)
        return {
            "channel": channel,
            "rows": 0,
            "dim": 0,
            "generation": empty_gen,
            "skipped": False,
            "bytes": 0,
        }

    if _snapshot_valid(out_dir, channel, gen, is_chunk, rows, dim, model_name):
        _sync_generation_row(conn, channel, gen, rows, model_name)
        _gc_old_generations(out_dir, channel, gen, keep_generations)
        return {
            "channel": channel,
            "rows": rows,
            "dim": dim,
            "generation": gen,
            "skipped": True,
            "bytes": rows * dim * 4,
        }

    final_gen, final_rows, final_dim = _write_snapshot_pass(
        conn, channel, query, is_chunk, out_dir, model_name
    )
    _sync_generation_row(conn, channel, final_gen, final_rows, model_name)
    _gc_old_generations(out_dir, channel, final_gen, keep_generations)
    return {
        "channel": channel,
        "rows": final_rows,
        "dim": final_dim,
        "generation": final_gen,
        "skipped": False,
        "bytes": final_rows * final_dim * 4,
    }


def build_all(
    db_path: Path,
    out_dir: Path,
    *,
    model: str | None = None,
    channels: Sequence[str] | None = None,
    keep_generations: int = 2,
) -> list[dict[str, Any]]:
    """Build or verify mmap snapshots for ``channels`` (default: all 5 channels)."""
    selected = tuple(channels) if channels is not None else CHANNELS
    for ch in selected:
        if ch not in _CHANNEL_QUERIES:
            raise ValueError(f"Unknown vector channel: {ch!r}")
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), timeout=30.0)
    try:
        return [
            build_channel(
                conn,
                ch,
                out_dir,
                model=model,
                keep_generations=keep_generations,
            )
            for ch in selected
        ]
    finally:
        conn.close()


def refresh_if_configured(
    db_path: Path,
    *,
    channels: Sequence[str] | None = None,
    model: str | None = None,
) -> list[dict[str, Any]] | None:
    """Best-effort cron hook to refresh mmap snapshots when ``VECTOR_MMAP_DIR`` is writable."""
    out_dir = configured_dir()
    if out_dir is None:
        return None
    try:
        if out_dir.exists() and not os.access(out_dir, os.W_OK):
            logger.debug("VECTOR_MMAP_DIR %s is not writable; skipping refresh", out_dir)
            return None
        return build_all(Path(db_path), out_dir, model=model, channels=channels)
    except Exception:  # noqa: BLE001 — cron hook must never fail the caller
        logger.warning("vector_mmap refresh failed for %s", channels or CHANNELS, exc_info=True)
        return None


def _parse_version(version: Any) -> tuple[str | None, int | None]:
    if isinstance(version, tuple) and len(version) >= 2 and isinstance(version[0], str):
        count = version[2] if (len(version) >= 3 and isinstance(version[2], int)) else None
        return version[0], count
    if isinstance(version, str) and ":" in version:
        gen, rest = version.split(":", 1)
        count_part = rest.split("-", 1)[0]
        try:
            return gen, int(count_part)
        except ValueError:
            return gen, None
    return None, None


@overload
def load_channel(
    channel: Literal["decisions", "wortbeitraege"],
    version: Any,
    *,
    expected_count: int | None = None,
    model: str | None = None,
) -> tuple[list[Any], Any] | None: ...


@overload
def load_channel(
    channel: Literal["vorlagen", "presse", "anlagen"],
    version: Any,
    *,
    expected_count: int | None = None,
    model: str | None = None,
) -> tuple[list[Any], Any, Any] | None: ...


@overload
def load_channel(
    channel: str,
    version: Any,
    *,
    expected_count: int | None = None,
    model: str | None = None,
) -> tuple[Any, ...] | None: ...


def load_channel(
    channel: str,
    version: Any,
    *,
    expected_count: int | None = None,
    model: str | None = None,
) -> tuple[Any, ...] | None:
    """Open a validated read-only ``np.memmap`` snapshot for ``channel``, or return ``None``."""
    out_dir = configured_dir()
    if out_dir is None or channel not in _CHANNEL_QUERIES:
        return None
    generation, parsed_count = _parse_version(version)
    if generation is None or not _SAFE_GEN_RE.match(generation):
        return None
    count = expected_count if expected_count is not None else parsed_count
    if count is not None and count <= 0:
        return None
    model_name = model if model is not None else default_model()
    _, is_chunk = _CHANNEL_QUERIES[channel]
    f32_path, idx_path, meta_path = _channel_paths(out_dir, channel, generation)
    if not meta_path.is_file():
        return None

    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if not isinstance(meta, dict):
            return None
        if (
            meta.get("version") != 1
            or meta.get("channel") != channel
            or meta.get("generation") != generation
            or meta.get("model") != model_name
            or bool(meta.get("chunked")) is not is_chunk
        ):
            return None
        rows = int(meta["rows"])
        dim = int(meta["dim"])
        if rows <= 0 or dim <= 0:
            return None
        if count is not None and rows != count:
            return None
        ids = meta.get("ids")
        if not isinstance(ids, list) or len(ids) != rows:
            return None
        if not f32_path.is_file() or f32_path.stat().st_size != rows * dim * 4:
            return None
        if is_chunk and (not idx_path.is_file() or idx_path.stat().st_size != rows * 4):
            return None

        import numpy as np

        mat = np.memmap(f32_path, dtype="<f4", mode="r", shape=(rows, dim))
        if is_chunk:
            chunk_idxs = np.memmap(idx_path, dtype="<i4", mode="r", shape=(rows,))
            return ids, chunk_idxs, mat
        return ids, mat
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        logger.debug("vector_mmap fallback for %s (%s): %s", channel, generation, exc)
        return None


def prefault(mat: Any) -> None:
    """Touch one byte per 4 KiB page of a ``np.memmap`` to fault shared pages in during warmup."""
    if mat is None or type(mat).__name__ != "memmap":
        return
    try:
        import numpy as np

        if not isinstance(mat, np.memmap) or mat.size == 0:
            return
        raw = mat.ravel().view(np.uint8)
        if raw.size > 0:
            _ = int(raw[::4096].sum(dtype=np.uint64)) + int(raw[-1])
    except Exception:  # noqa: BLE001 — warmup optimization only
        logger.debug("vector_mmap prefault skipped", exc_info=True)
