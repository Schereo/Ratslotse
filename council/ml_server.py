"""Shared local ML daemon serving fastembed embeddings and reranking over HTTP.

Holds one warm copy of both ONNX models for Prod API, Incus Dev API, and cron
jobs. Requests are serialised through a priority gate (``prod`` > ``dev`` >
``cron``) so background or dev traffic never multiplies concurrent ONNX arenas
or starves production queries.

Start with:
  python -m council.ml_server --unix /run/ratslotse-ml/ml.sock --mode 0660 --preload
"""
from __future__ import annotations

import argparse
import base64
import contextlib
import heapq
import hmac
import http.server
import json
import logging
import os
import signal
import socketserver
import stat
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from council import embeddings
from kern import system_metrics

logger = logging.getLogger("council.ml_server")

MAX_BODY_BYTES = 4 * 1024 * 1024
MAX_TEXTS = 512
DEV_MAX_TEXTS = 256
_CALLER_PRIORITY = {"prod": 0, "dev": 1, "cron": 2}


def _current_rss_mb() -> float | None:
    try:
        data, _ = system_metrics.read_self_metrics()
        rss = data.get("self_rss_mb")
        return float(rss) if rss is not None else None
    except Exception:  # noqa: BLE001 — telemetry must never fail /health
        return None


class _PriorityGate:
    """Single-slot priority gate (lower priority value runs first, FIFO on ties)."""

    def __init__(self) -> None:
        self._cond = threading.Condition()
        self._heap: list[tuple[int, int]] = []
        self._seq = 0
        self._active = False

    @contextlib.contextmanager
    def acquire(self, caller: str) -> Iterator[None]:
        prio = _CALLER_PRIORITY.get((caller or "prod").strip().lower(), 0)
        with self._cond:
            self._seq += 1
            item = (prio, self._seq)
            heapq.heappush(self._heap, item)
            try:
                while self._active or self._heap[0] != item:
                    self._cond.wait()
                heapq.heappop(self._heap)
                self._active = True
            except BaseException:
                if item in self._heap:
                    self._heap.remove(item)
                    heapq.heapify(self._heap)
                self._cond.notify_all()
                raise
        try:
            yield
        finally:
            with self._cond:
                self._active = False
                self._cond.notify_all()

    def stats(self) -> dict[str, int]:
        with self._cond:
            return {"inflight": 1 if self._active else 0, "queued": len(self._heap)}


class _MLServiceState:
    def __init__(self, *, token: str | None = None) -> None:
        self.started_at = time.monotonic()
        self.gate = _PriorityGate()
        self._token_override = token
        self._lock = threading.Lock()
        self.requests = 0
        self.errors = 0

    def expected_token(self) -> str:
        if self._token_override is not None:
            return self._token_override
        return os.environ.get("ML_SERVICE_TOKEN", "").strip()

    def inc_request(self) -> None:
        with self._lock:
            self.requests += 1

    def inc_error(self) -> None:
        with self._lock:
            self.errors += 1

    def health(self) -> dict[str, Any]:
        gate_stats = self.gate.stats()
        with self._lock:
            reqs = self.requests
            errs = self.errors
        return {
            "ok": True,
            "pid": os.getpid(),
            "rss_mb": _current_rss_mb(),
            "embed_loaded": embeddings._model is not None,
            "reranker_loaded": embeddings._reranker is not None,
            "embed_model": embeddings.MODEL,
            "rerank_model": embeddings.RERANK_MODEL,
            "uptime_s": round(time.monotonic() - self.started_at, 1),
            "requests": reqs,
            "errors": errs,
            **gate_stats,
        }


class _BadRequestError(ValueError):
    """Client sent malformed or oversized JSON."""


class _PayloadTooLargeError(ValueError):
    """Client exceeded MAX_BODY_BYTES."""


def _make_handler(state: _MLServiceState) -> type[http.server.BaseHTTPRequestHandler]:
    class _Handler(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def address_string(self) -> str:
            if not self.client_address or not isinstance(self.client_address, tuple):
                return "unix"
            return str(self.client_address[0])

        def log_message(self, format: str, *args: object) -> None:
            logger.debug("%s - " + format, self.address_string(), *args)

        def _send_json(self, status: int, payload: dict[str, Any]) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(body)

        def _check_auth(self) -> bool:
            expected = state.expected_token()
            if not expected:
                return True
            auth = (self.headers.get("Authorization") or "").strip()
            prefix = "Bearer "
            if not auth.startswith(prefix):
                return False
            supplied = auth[len(prefix):].strip()
            return hmac.compare_digest(supplied, expected)

        def _caller(self) -> str:
            raw = (self.headers.get("X-ML-Caller") or "prod").strip().lower()
            return raw if raw in _CALLER_PRIORITY else "prod"

        def _read_json_body(self) -> dict[str, Any]:
            raw_len = self.headers.get("Content-Length")
            if raw_len is None:
                raise _BadRequestError("Content-Length fehlt.")
            try:
                length = int(raw_len)
            except ValueError as exc:
                raise _BadRequestError("Ungültige Content-Length.") from exc
            if length < 0:
                raise _BadRequestError("Negative Content-Length.")
            if length > MAX_BODY_BYTES:
                raise _PayloadTooLargeError(f"Body überschreitet {MAX_BODY_BYTES} Bytes.")
            raw = self.rfile.read(length)
            if len(raw) != length:
                raise _BadRequestError("Anfrage-Body unvollständig.")
            try:
                data = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise _BadRequestError("Ungültiges JSON.") from exc
            if not isinstance(data, dict):
                raise _BadRequestError("JSON-Objekt erwartet.")
            return data

        def do_GET(self) -> None:
            path = self.path.split("?", 1)[0]
            if path == "/health":
                self._send_json(200, state.health())
                return
            self._send_json(404, {"error": "not_found"})

        def do_POST(self) -> None:
            path = self.path.split("?", 1)[0]
            if path not in ("/embed", "/rerank"):
                self._send_json(404, {"error": "not_found"})
                return
            if not self._check_auth():
                self._send_json(401, {"error": "unauthorized"})
                return
            state.inc_request()
            caller = self._caller()
            max_texts = DEV_MAX_TEXTS if caller == "dev" else MAX_TEXTS
            try:
                data = self._read_json_body()
                if path == "/embed":
                    self._handle_embed(data, caller, max_texts)
                else:
                    self._handle_rerank(data, caller, max_texts)
            except _PayloadTooLargeError as exc:
                self._send_json(413, {"error": str(exc)})
            except _BadRequestError as exc:
                self._send_json(400, {"error": str(exc)})
            except Exception:  # noqa: BLE001 — log cleanly, never leak internals
                state.inc_error()
                logger.exception("Fehler bei %s (caller=%s)", path, caller)
                self._send_json(500, {"error": "internal_error"})

        def _handle_embed(self, data: dict[str, Any], caller: str, max_texts: int) -> None:
            texts = data.get("texts")
            if not isinstance(texts, list) or not texts:
                raise _BadRequestError("texts muss eine nicht-leere Liste sein.")
            if len(texts) > max_texts:
                raise _BadRequestError(f"Zu viele Texte ({len(texts)} > {max_texts}).")
            if not all(isinstance(t, str) for t in texts):
                raise _BadRequestError("Alle Einträge in texts müssen Zeichenketten sein.")
            import numpy as np

            # Always call embed_local directly so a stray ML_SERVICE_URL never recurses.
            with state.gate.acquire(caller):
                vecs = embeddings.embed_local(texts)
            arr = np.asarray(vecs, dtype="<f4")
            count, dim = arr.shape
            encoded = base64.b64encode(arr.tobytes()).decode("ascii")
            self._send_json(200, {"dim": int(dim), "count": int(count), "vectors_b64": encoded})

        def _handle_rerank(self, data: dict[str, Any], caller: str, max_texts: int) -> None:
            query = data.get("query")
            texts = data.get("texts")
            if not isinstance(query, str):
                raise _BadRequestError("query muss eine Zeichenkette sein.")
            if not isinstance(texts, list):
                raise _BadRequestError("texts muss eine Liste sein.")
            if len(texts) > max_texts:
                raise _BadRequestError(f"Zu viele Texte ({len(texts)} > {max_texts}).")
            if not all(isinstance(t, str) for t in texts):
                raise _BadRequestError("Alle Einträge in texts müssen Zeichenketten sein.")
            raw_bs = data.get("batch_size", embeddings.RERANK_BATCH)
            if isinstance(raw_bs, bool) or not isinstance(raw_bs, int):
                raise _BadRequestError("batch_size muss eine ganze Zahl sein.")
            batch_size = max(1, min(64, raw_bs))
            if not texts:
                self._send_json(200, {"scores": []})
                return
            # Always call score_local directly so a stray ML_SERVICE_URL never recurses.
            with state.gate.acquire(caller):
                scores = embeddings.score_local(query, texts, batch_size=batch_size)
            self._send_json(200, {"scores": [float(s) for s in scores]})

    return _Handler


class ThreadingUnixHTTPServer(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True
    allow_reuse_address = True


class ThreadingTCPHTTPServer(http.server.ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def _prepare_unix_socket_path(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() or path.is_symlink():
        st = path.lstat()
        if stat.S_ISSOCK(st.st_mode):
            path.unlink()
        else:
            raise RuntimeError(f"Pfad existiert und ist kein Unix-Socket: {path}")


def create_server(
    *,
    unix_path: str | Path | None = None,
    mode: int = 0o660,
    host: str = "127.0.0.1",
    port: int = 0,
    token: str | None = None,
) -> tuple[socketserver.BaseServer, Path | None]:
    """Construct a bound Unix-socket or TCP ML HTTP server."""
    state = _MLServiceState(token=token)
    handler = _make_handler(state)
    if unix_path is not None:
        sock_path = Path(unix_path)
        _prepare_unix_socket_path(sock_path)
        server: socketserver.BaseServer = ThreadingUnixHTTPServer(str(sock_path), handler)
        os.chmod(sock_path, mode)
        return server, sock_path
    server = ThreadingTCPHTTPServer((host, port), handler)
    return server, None


def preload_models() -> None:
    """Warm up both ONNX models before serving requests."""
    t0 = time.monotonic()
    logger.info("Lade Embedding- und Reranker-Modelle vor...")
    embeddings.embed_local(["warmup"])
    embeddings.score_local("warmup", ["warmup"])
    logger.info("Modelle vorgeladen in %.1f s (RSS: %s MB).", time.monotonic() - t0, _current_rss_mb())


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Shared local ML daemon for Ratslotse.")
    parser.add_argument("--unix", dest="unix_path", default=None, help="Unix-Socket-Pfad (z. B. /run/ratslotse-ml/ml.sock)")
    parser.add_argument("--mode", default="0660", help="Oktale Dateirechte für den Unix-Socket (Default: 0660)")
    parser.add_argument("--host", default="127.0.0.1", help="TCP-Host (nur ohne --unix)")
    parser.add_argument("--port", type=int, default=0, help="TCP-Port (nur ohne --unix)")
    parser.add_argument("--preload", action="store_true", help="Beide Modelle vor dem Start laden und aufwärmen")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    args = _parse_args(argv)
    if not args.unix_path and not args.port:
        raise SystemExit("Bitte entweder --unix <pfad> oder --port <nummer> angeben.")
    mode = int(args.mode, 8)
    if args.preload:
        preload_models()
    server, sock_path = create_server(
        unix_path=args.unix_path,
        mode=mode,
        host=args.host,
        port=args.port,
    )
    stop_started = threading.Event()

    def _request_shutdown(signum: int, _frame: object) -> None:
        if stop_started.is_set():
            return
        stop_started.set()
        logger.info("Signal %d empfangen, beende ML-Dienst.", signum)
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, _request_shutdown)
    signal.signal(signal.SIGINT, _request_shutdown)
    if sock_path is not None:
        logger.info("ML-Dienst hört auf unix://%s (mode %04o).", sock_path, mode)
    else:
        addr = server.server_address
        bound_port = addr[1] if isinstance(addr, tuple) else args.port
        logger.info("ML-Dienst hört auf http://%s:%d.", args.host, bound_port)
    try:
        server.serve_forever()
    finally:
        server.server_close()
        if sock_path is not None:
            with contextlib.suppress(OSError):
                sock_path.unlink(missing_ok=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
