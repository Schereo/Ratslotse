"""Focused tests for the shared local ML daemon, client, priority gate, auth, and fallback."""
from __future__ import annotations

import os
import sys
import tempfile
import threading
import time
from pathlib import Path

import numpy as np

WURZEL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WURZEL))

from council import embeddings, ml_client, ml_server  # noqa: E402


def _start_server(server):
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return thread


def _stop_server(server, thread, sock_path=None):
    server.shutdown()
    thread.join(timeout=5)
    server.server_close()
    if sock_path is not None:
        sock_path.unlink(missing_ok=True)


def test_ml_unix_and_tcp_roundtrip(monkeypatch):
    def fake_embed_local(texts):
        return np.array([[float(len(t)), 0.25, -0.5] for t in texts], dtype="float32")

    def fake_score_local(query, texts, batch_size=16):
        return [float(len(query) + i) + 0.125 * batch_size for i in range(len(texts))]

    monkeypatch.setattr(embeddings, "embed_local", fake_embed_local)
    monkeypatch.setattr(embeddings, "score_local", fake_score_local)

    # Use a short path under /tmp so macOS stays within the 104-byte AF_UNIX limit.
    with tempfile.TemporaryDirectory(prefix="rml-", dir="/tmp") as sock_dir:
        sock_path = Path(sock_dir) / "ml.sock"
        unix_srv, created_sock = ml_server.create_server(unix_path=sock_path, mode=0o600, token="")
        unix_thread = _start_server(unix_srv)
        try:
            unix_url = f"unix://{created_sock}"
            health = ml_client.remote_health(url=unix_url)
            assert health is not None and health["ok"] is True
            assert health["pid"] == os.getpid()

            texts = ["alpha", "beta-gamma"]
            expected = fake_embed_local(texts)
            got = ml_client.remote_embed(texts, url=unix_url)
            assert got is not None
            assert got.dtype == np.float32
            assert np.array_equal(got, expected)

            scores = ml_client.remote_rerank("frage", ["a", "b", "c"], batch_size=8, url=unix_url)
            assert scores == [6.0, 7.0, 8.0]
            assert ml_client.remote_rerank("frage", [], url=unix_url) == []
        finally:
            _stop_server(unix_srv, unix_thread, created_sock)

    tcp_srv, _ = ml_server.create_server(host="127.0.0.1", port=0, token="")
    tcp_thread = _start_server(tcp_srv)
    try:
        port = tcp_srv.server_address[1]
        tcp_url = f"http://127.0.0.1:{port}"
        assert ml_client.remote_health(url=tcp_url)["ok"] is True
        got = ml_client.remote_embed(["eins"], url=tcp_url)
        assert got is not None and np.array_equal(got, fake_embed_local(["eins"]))
    finally:
        _stop_server(tcp_srv, tcp_thread)


def test_priority_gate_runs_prod_before_dev():
    gate = ml_server._PriorityGate()
    order: list[str] = []
    blocker_entered = threading.Event()
    release_blocker = threading.Event()
    dev_waiting = threading.Event()

    def hold():
        with gate.acquire("cron"):
            blocker_entered.set()
            release_blocker.wait(timeout=5)

    def worker(name: str, caller: str, started: threading.Event | None = None):
        if started is not None:
            started.set()
        with gate.acquire(caller):
            order.append(name)

    t_hold = threading.Thread(target=hold)
    t_hold.start()
    assert blocker_entered.wait(timeout=5)

    t_dev = threading.Thread(target=worker, args=("dev", "dev", dev_waiting))
    t_dev.start()
    assert dev_waiting.wait(timeout=5)
    # Wait briefly until dev is queued behind the active holder.
    deadline = time.monotonic() + 2.0
    while gate.stats()["queued"] < 1 and time.monotonic() < deadline:
        time.sleep(0.01)

    t_prod = threading.Thread(target=worker, args=("prod", "prod"))
    t_prod.start()
    deadline = time.monotonic() + 2.0
    while gate.stats()["queued"] < 2 and time.monotonic() < deadline:
        time.sleep(0.01)

    release_blocker.set()
    for t in (t_hold, t_dev, t_prod):
        t.join(timeout=5)

    assert order == ["prod", "dev"]
    assert gate.stats() == {"inflight": 0, "queued": 0}


def test_ml_auth_and_unreachable_fallback(tmp_path, monkeypatch):
    def fake_embed_local(texts):
        return np.array([[1.0, 2.0] for _ in texts], dtype="float32")

    def fake_score_local(query, texts, batch_size=16):
        return [0.5 for _ in texts]

    monkeypatch.setattr(embeddings, "embed_local", fake_embed_local)
    monkeypatch.setattr(embeddings, "score_local", fake_score_local)
    embeddings._single_cache.clear()

    srv, _ = ml_server.create_server(host="127.0.0.1", port=0, token="geheim-token")
    thread = _start_server(srv)
    try:
        url = f"http://127.0.0.1:{srv.server_address[1]}"
        # /health stays open even when a token is configured.
        assert ml_client.remote_health(url=url)["ok"] is True

        monkeypatch.setenv("ML_SERVICE_URL", url)
        monkeypatch.delenv("ML_SERVICE_TOKEN", raising=False)
        assert ml_client.remote_embed(["x"], url=url) is None

        monkeypatch.setenv("ML_SERVICE_TOKEN", "geheim-token")
        got = ml_client.remote_embed(["x"], url=url)
        assert got is not None and np.array_equal(got, fake_embed_local(["x"]))
    finally:
        _stop_server(srv, thread)

    # Unreachable Unix socket falls back cleanly to local embed_local / score_local.
    missing_sock = tmp_path / "does-not-exist.sock"
    monkeypatch.setenv("ML_SERVICE_URL", f"unix://{missing_sock}")
    monkeypatch.delenv("ML_SERVICE_TOKEN", raising=False)
    embeddings._single_cache.clear()
    fallback_vec = embeddings.embed(["fallback-test"])
    assert np.array_equal(fallback_vec, fake_embed_local(["fallback-test"]))
    assert embeddings._score("q", ["a", "b"]) == [0.5, 0.5]
