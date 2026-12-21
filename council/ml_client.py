"""Stdlib HTTP client for the shared local ML daemon (Unix socket or TCP).

Allows Prod API, Incus Dev API, and cron scripts to share a single warm copy of
the embedding and reranker ONNX models instead of keeping duplicate ~2 GB model
arenas in every process. Any connection, timeout, auth, or decoding error logs
a rate-limited warning and returns ``None`` so callers fall back seamlessly to
local inference.
"""
from __future__ import annotations

import base64
import hashlib
import http.client
import json
import logging
import os
import socket
import threading
import time
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import urlparse

if TYPE_CHECKING:  # keep numpy lazy for callers that never embed
    import numpy as np

logger = logging.getLogger(__name__)

_WARN_INTERVAL_S = 300.0
_warn_lock = threading.Lock()
_last_warn_ts = 0.0

# Keep every /embed request well below the daemon's Prod (512 / 4 MiB) and
# Dev (256 / 4 MiB) limits so cron batches never trigger 400/413 fallbacks or
# hog the priority gate for seconds at a time.
_EMBED_MAX_TEXTS = 64
_EMBED_MAX_BODY_BYTES = 1_500_000


def _warn_rate_limited(msg: str, *args: object) -> None:
    global _last_warn_ts
    now = time.monotonic()
    should_warn = False
    with _warn_lock:
        if now - _last_warn_ts >= _WARN_INTERVAL_S:
            _last_warn_ts = now
            should_warn = True
    if should_warn:
        logger.warning(msg, *args)
    else:
        logger.debug(msg, *args)


def configured_url() -> str | None:
    """Return ``ML_SERVICE_URL`` if configured and non-empty."""
    raw = os.environ.get("ML_SERVICE_URL", "").strip()
    return raw or None


def _caller() -> str:
    raw = os.environ.get("ML_CALLER", "prod").strip().lower()
    return raw or "prod"


def _headers(extra: dict[str, str] | None = None) -> dict[str, str]:
    headers: dict[str, str] = {"X-ML-Caller": _caller()}
    token = os.environ.get("ML_SERVICE_TOKEN", "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if extra:
        headers.update(extra)
    return headers


class _UnixHTTPConnection(http.client.HTTPConnection):
    """HTTP/1.1 connection over an ``AF_UNIX`` stream socket."""

    def __init__(self, socket_path: str, timeout: float = 30.0) -> None:
        super().__init__("localhost", timeout=timeout)
        self._socket_path = socket_path

    def connect(self) -> None:
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.settimeout(self.timeout)
        try:
            sock.connect(self._socket_path)
        except BaseException:
            sock.close()
            raise
        self.sock = sock


def _open_connection(url: str, timeout: float) -> tuple[http.client.HTTPConnection, str]:
    parsed = urlparse(url)
    scheme = parsed.scheme.lower()
    if scheme == "unix":
        socket_path = parsed.path
        if not socket_path:
            raise ValueError(f"Ungültige Unix-Socket-URL ohne Pfad: {url!r}")
        return _UnixHTTPConnection(socket_path, timeout=timeout), ""
    if scheme == "http":
        host = parsed.hostname or "127.0.0.1"
        port = parsed.port or 80
        prefix = parsed.path.rstrip("/")
        return http.client.HTTPConnection(host, port=port, timeout=timeout), prefix
    if scheme == "https":
        host = parsed.hostname or "127.0.0.1"
        port = parsed.port or 443
        prefix = parsed.path.rstrip("/")
        return http.client.HTTPSConnection(host, port=port, timeout=timeout), prefix
    raise ValueError(f"Nicht unterstütztes ML_SERVICE_URL-Schema: {scheme!r}")


def _request_json(
    method: str,
    path: str,
    *,
    payload: dict[str, Any] | None = None,
    timeout: float,
    url: str | None = None,
) -> dict[str, Any] | None:
    target = url if url is not None else configured_url()
    if not target:
        return None
    conn: http.client.HTTPConnection | None = None
    try:
        conn, prefix = _open_connection(target, timeout=timeout)
        body: bytes | None = None
        extra: dict[str, str] | None = None
        if payload is not None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            extra = {"Content-Type": "application/json"}
        conn.request(method, f"{prefix}{path}", body=body, headers=_headers(extra))
        resp = conn.getresponse()
        raw = resp.read()
        if resp.status != 200:
            snippet = raw[:200].decode("utf-8", errors="replace")
            _warn_rate_limited(
                "ML-Dienst %s %s antwortete mit HTTP %d (%s); lokaler Fallback aktiv.",
                method,
                path,
                resp.status,
                snippet,
            )
            return None
        data = json.loads(raw.decode("utf-8"))
        if not isinstance(data, dict):
            _warn_rate_limited(
                "ML-Dienst %s %s lieferte kein JSON-Objekt; lokaler Fallback aktiv.",
                method,
                path,
            )
            return None
        return data
    except (OSError, ValueError, http.client.HTTPException) as exc:
        _warn_rate_limited(
            "ML-Dienst %s %s nicht erreichbar (%s); lokaler Fallback aktiv.",
            method,
            path,
            exc,
        )
        return None
    finally:
        if conn is not None:
            try:
                conn.close()
            except OSError:
                pass


def _split_embed_batches(
    texts: list[str],
    max_texts: int = _EMBED_MAX_TEXTS,
    max_body_bytes: int = _EMBED_MAX_BODY_BYTES,
) -> list[list[str]]:
    """Split ``texts`` into batches bounded by count and UTF-8 JSON body size.

    The exact UTF-8 byte length of ``json.dumps({"texts": batch}, ensure_ascii=False)``
    with Python's default separators ``(", ", ": ")`` is
    ``13 + sum(item_bytes) + 2 * (len(batch) - 1)`` (13 bytes for ``{"texts": []}``
    plus 2 bytes ``", "`` between consecutive items). If a single string alone
    exceeds ``max_body_bytes``, it is placed in its own single-element batch so
    the server/fallback handles it cleanly.
    """
    if not texts:
        return []
    limit_count = max(1, int(max_texts))
    wrapper_bytes = 13  # len(b'{"texts": []}')
    sep_bytes = 2       # len(b', ')

    batches: list[list[str]] = []
    current: list[str] = []
    current_bytes = wrapper_bytes
    for text in texts:
        item_bytes = len(json.dumps(text, ensure_ascii=False).encode("utf-8"))
        if current and (
            len(current) >= limit_count
            or current_bytes + sep_bytes + item_bytes > max_body_bytes
        ):
            batches.append(current)
            current = [text]
            current_bytes = wrapper_bytes + item_bytes
        elif not current:
            current = [text]
            current_bytes = wrapper_bytes + item_bytes
        else:
            current.append(text)
            current_bytes += sep_bytes + item_bytes
    if current:
        batches.append(current)
    return batches


def remote_embed(
    texts: list[str],
    *,
    timeout: float = 30.0,
    url: str | None = None,
) -> np.ndarray | None:
    """Request L2-normalised ``float32`` embeddings from the ML daemon."""
    if not texts:
        import numpy as np

        return np.zeros((0, 0), dtype="float32")
    batches = _split_embed_batches(list(texts))
    out: np.ndarray | None = None
    expected_dim: int | None = None
    offset = 0
    for batch in batches:
        data = _request_json(
            "POST",
            "/embed",
            payload={"texts": batch},
            timeout=timeout,
            url=url,
        )
        if data is None:
            return None
        count = data.get("count")
        dim = data.get("dim")
        encoded = data.get("vectors_b64")
        if (
            not isinstance(count, int)
            or isinstance(count, bool)
            or not isinstance(dim, int)
            or isinstance(dim, bool)
            or not isinstance(encoded, str)
            or count != len(batch)
            or dim <= 0
        ):
            _warn_rate_limited(
                "ML-Dienst /embed lieferte ungültige Form (count=%r, dim=%r, erwartet=%d); lokaler Fallback aktiv.",
                count,
                dim,
                len(batch),
            )
            return None
        if expected_dim is None:
            expected_dim = dim
        elif dim != expected_dim:
            _warn_rate_limited(
                "ML-Dienst /embed lieferte inkonsistente Dimension (%d != %d); lokaler Fallback aktiv.",
                dim,
                expected_dim,
            )
            return None
        try:
            raw = base64.b64decode(encoded, validate=True)
        except ValueError as exc:
            _warn_rate_limited("ML-Dienst /embed lieferte ungültiges Base64 (%s); lokaler Fallback aktiv.", exc)
            return None
        expected_bytes = count * dim * 4
        if len(raw) != expected_bytes:
            _warn_rate_limited(
                "ML-Dienst /embed Byte-Länge stimmt nicht (%d != %d); lokaler Fallback aktiv.",
                len(raw),
                expected_bytes,
            )
            return None
        import numpy as np

        if out is None:
            out = np.empty((len(texts), dim), dtype="<f4")
        out[offset : offset + count] = np.frombuffer(raw, dtype="<f4").reshape(count, dim)
        offset += count
    return out


def remote_rerank(
    query: str,
    texts: list[str],
    *,
    batch_size: int = 16,
    timeout: float = 45.0,
    url: str | None = None,
) -> list[float] | None:
    """Request cross-encoder rerank scores from the ML daemon."""
    if not texts:
        return []
    data = _request_json(
        "POST",
        "/rerank",
        payload={"query": query, "texts": list(texts), "batch_size": int(batch_size)},
        timeout=timeout,
        url=url,
    )
    if data is None:
        return None
    scores_raw = data.get("scores")
    if not isinstance(scores_raw, list) or len(scores_raw) != len(texts):
        _warn_rate_limited(
            "ML-Dienst /rerank lieferte falsche Länge (%r != %d); lokaler Fallback aktiv.",
            len(scores_raw) if isinstance(scores_raw, list) else None,
            len(texts),
        )
        return None
    try:
        return [float(s) for s in scores_raw]
    except (TypeError, ValueError) as exc:
        _warn_rate_limited("ML-Dienst /rerank lieferte ungültige Scores (%s); lokaler Fallback aktiv.", exc)
        return None


def remote_health(*, timeout: float = 1.5, url: str | None = None) -> dict[str, Any] | None:
    """Read ``GET /health`` from the ML daemon, or ``None`` if unreachable."""
    return _request_json("GET", "/health", timeout=timeout, url=url)


# --- Code-Stand --------------------------------------------------------------
# The daemon runs for days and keeps the code it was started with. It reports
# in /health which repo files it loaded and one hash over them; the deploy
# (scripts/ml_dienst.py) hashes the same files on disk and restarts the
# service only if they differ. Both sides use these two functions, so they
# cannot drift apart.

_MISSING = b"<fehlt>"


def file_digest(path: Path) -> bytes:
    """SHA-256 of a file; a missing file has its own marker, so deleting a
    module counts as a change."""
    try:
        return hashlib.sha256(path.read_bytes()).digest()
    except OSError:
        return _MISSING


def combine_digests(digests: Mapping[str, bytes]) -> str:
    """One hash over ``{relative path: file digest}``, independent of order."""
    h = hashlib.sha256()
    for rel in sorted(digests):
        h.update(rel.encode("utf-8") + b"\0" + digests[rel])
    return h.hexdigest()


def code_fingerprint(files: Iterable[str], root: Path) -> str:
    """Hash over the given repo files (paths relative to ``root``) as they are
    on disk now."""
    return combine_digests({rel: file_digest(root / rel) for rel in set(files)})

