"""Focused tests for the shared local ML daemon, client, priority gate, auth, and fallback."""
from __future__ import annotations

import http.client
import json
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
        unix_srv, created_sock = ml_server.create_server(
            unix_path=sock_path, mode=0o600, token="", allow_unauthenticated=True
        )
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

    tcp_srv, _ = ml_server.create_server(host="127.0.0.1", port=0, token="", allow_unauthenticated=True)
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


def _post(port, path, payload, *, token=None, caller=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    headers = {"Content-Type": "application/json"}
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    if caller is not None:
        headers["X-ML-Caller"] = caller
    try:
        conn.request("POST", path, body=json.dumps(payload).encode("utf-8"), headers=headers)
        resp = conn.getresponse()
        return resp.status, json.loads(resp.read().decode("utf-8"))
    finally:
        conn.close()


def test_caller_comes_from_the_token_not_the_header(monkeypatch):
    """The dev container shares the socket and runs probe deploys of any branch.
    Its token must never buy prod priority or the larger text cap, whatever
    ``X-ML-Caller`` says; the host token may only lower its own priority."""
    monkeypatch.setattr(
        embeddings, "embed_local", lambda texts: np.ones((len(texts), 2), dtype="float32")
    )
    seen: list[str] = []
    original = ml_server._PriorityGate.acquire

    def recording(self, caller):
        seen.append(caller)
        return original(self, caller)

    monkeypatch.setattr(ml_server._PriorityGate, "acquire", recording)
    srv, _ = ml_server.create_server(host="127.0.0.1", port=0, token="host-tok", dev_token="dev-tok")
    thread = _start_server(srv)
    try:
        port = srv.server_address[1]
        one = {"texts": ["x"]}
        assert _post(port, "/embed", one, token="dev-tok", caller="prod")[0] == 200
        assert _post(port, "/embed", one, token="host-tok")[0] == 200
        assert _post(port, "/embed", one, token="host-tok", caller="cron")[0] == 200
        assert _post(port, "/embed", one, token="host-tok", caller="chef")[0] == 200
        assert seen == ["dev", "prod", "cron", "cron"]

        many = {"texts": ["x"] * (ml_server.DEV_MAX_TEXTS + 1)}
        assert _post(port, "/embed", many, token="dev-tok", caller="prod")[0] == 400
        assert _post(port, "/embed", many, token="host-tok")[0] == 200

        assert _post(port, "/embed", one)[0] == 401
        assert _post(port, "/embed", one, token="falsch", caller="prod")[0] == 401
    finally:
        _stop_server(srv, thread)


def test_without_a_token_the_daemon_serves_nothing(monkeypatch):
    """Fail closed: no configured token means 503, not an open socket."""
    monkeypatch.delenv("ML_SERVICE_TOKEN", raising=False)
    monkeypatch.delenv("ML_SERVICE_TOKEN_DEV", raising=False)
    srv, _ = ml_server.create_server(host="127.0.0.1", port=0)
    thread = _start_server(srv)
    try:
        port = srv.server_address[1]
        status, body = _post(port, "/embed", {"texts": ["x"]}, caller="prod")
        assert (status, body) == (503, {"error": "auth_not_configured"})
        assert _post(port, "/rerank", {"query": "q", "texts": ["a"]})[0] == 503
        assert ml_client.remote_health(url=f"http://127.0.0.1:{port}")["auth"] == "missing"
    finally:
        _stop_server(srv, thread)


def test_deploy_and_daemon_agree_on_the_code_stand(tmp_path):
    """The deploy restarts ratslotse-ml only if the code it loaded changed
    (scripts/ml_dienst.py). If both sides hashed differently, it would restart
    on every deploy — or never, and the daemon would keep stale code."""
    sys.path.insert(0, str(WURZEL / "scripts"))
    import ml_dienst

    srv, _ = ml_server.create_server(host="127.0.0.1", port=0, token="t")
    thread = _start_server(srv)
    try:
        health = ml_client.remote_health(url=f"http://127.0.0.1:{srv.server_address[1]}")
    finally:
        _stop_server(srv, thread)

    files = health["code"]["files"]
    assert "council/ml_server.py" in files and "council/embeddings.py" in files
    assert all(f.split("/")[0] in ("council", "kern") for f in files)
    assert ml_dienst.neustart_grund(health, WURZEL) is None

    # Same files, one changed byte: restart.
    for rel in files:
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_bytes((WURZEL / rel).read_bytes())
    assert ml_dienst.neustart_grund(health, tmp_path) is None
    (tmp_path / "council/embeddings.py").write_bytes(b"# geaendert\n")
    assert ml_dienst.neustart_grund(health, tmp_path) == "Code geändert"
    (tmp_path / "council/embeddings.py").unlink()
    assert ml_dienst.neustart_grund(health, tmp_path) == "Code geändert"

    assert ml_dienst.neustart_grund(None, WURZEL) == "antwortet nicht"
    assert ml_dienst.neustart_grund({"ok": True}, WURZEL).startswith("meldet keinen Code-Stand")


def test_daemon_does_not_load_the_store():
    """council/__init__.py loads lazily. Eagerly it pulled the scraper and the
    whole store (~80 files) into the daemon, and every deploy touching council/
    restarted it for code it never runs. Fresh process: this one has loaded all."""
    import subprocess

    out = subprocess.run(
        [sys.executable, "-c",
         "import sys, council.ml_server; "
         "print(' '.join(sorted(m for m in sys.modules if m.split('.')[0] in ('council', 'kern'))))"],
        cwd=WURZEL, capture_output=True, text=True, check=True,
    ).stdout.split()
    assert "council.ml_server" in out
    assert not [m for m in out if m.startswith(("council.store", "council.scraper", "council.geld"))], out


def test_remote_embed_splits_large_batches_by_count(monkeypatch):
    seen_batches: list[int] = []

    def fake_embed_local(texts):
        seen_batches.append(len(texts))
        return np.array(
            [[float(int(t.split("-")[1])), float(len(t)), 0.5, -0.25] for t in texts],
            dtype="float32",
        )

    monkeypatch.setattr(embeddings, "embed_local", fake_embed_local)
    srv, _ = ml_server.create_server(host="127.0.0.1", port=0, token="", allow_unauthenticated=True)
    thread = _start_server(srv)
    try:
        url = f"http://127.0.0.1:{srv.server_address[1]}"
        texts = [f"beschluss-{i}" for i in range(150)]
        got = ml_client.remote_embed(texts, url=url)
        assert got is not None
        assert seen_batches == [64, 64, 22]
        assert got.shape == (150, 4)
        assert got.dtype == np.float32
        expected = np.array(
            [[float(i), float(len(f"beschluss-{i}")), 0.5, -0.25] for i in range(150)],
            dtype="float32",
        )
        assert np.array_equal(got, expected)
    finally:
        _stop_server(srv, thread)


def test_remote_embed_splits_large_utf8_payloads_under_byte_limit(monkeypatch):
    # Each string has 50_000 multibyte UTF-8 characters (> 150 KB encoded), so 20 texts
    # exceed _EMBED_MAX_BODY_BYTES even though 20 < _EMBED_MAX_TEXTS (64).
    texts = [f"{i}-" + ("äöüß🚧" * 10_000) for i in range(20)]
    batches = ml_client._split_embed_batches(texts)
    assert len(batches) > 1
    assert sum(len(b) for b in batches) == len(texts)
    for batch in batches:
        body_bytes = len(json.dumps({"texts": batch}, ensure_ascii=False).encode("utf-8"))
        assert body_bytes <= ml_client._EMBED_MAX_BODY_BYTES

    seen_batches: list[int] = []

    def fake_embed_local(batch):
        seen_batches.append(len(batch))
        return np.array([[float(int(t.split("-", 1)[0])), 1.0] for t in batch], dtype="float32")

    monkeypatch.setattr(embeddings, "embed_local", fake_embed_local)
    srv, _ = ml_server.create_server(host="127.0.0.1", port=0, token="", allow_unauthenticated=True)
    thread = _start_server(srv)
    try:
        url = f"http://127.0.0.1:{srv.server_address[1]}"
        got = ml_client.remote_embed(texts, url=url)
        assert got is not None
        assert len(seen_batches) == len(batches)
        assert got.shape == (len(texts), 2)
        assert got.dtype == np.float32
        expected = np.array([[float(i), 1.0] for i in range(len(texts))], dtype="float32")
        assert np.array_equal(got, expected)
    finally:
        _stop_server(srv, thread)


def test_remote_embed_fails_fast_on_first_batch_error(tmp_path, monkeypatch):
    import http.server

    requests_seen = 0

    class _FailHandler(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            nonlocal requests_seen
            requests_seen += 1
            length = int(self.headers.get("Content-Length", "0"))
            self.rfile.read(length)
            self.send_response(500)
            self.end_headers()
            self.wfile.write(b'{"error":"boom"}')

        def log_message(self, format, *args):
            pass

    fail_srv = http.server.HTTPServer(("127.0.0.1", 0), _FailHandler)
    fail_thread = _start_server(fail_srv)
    try:
        url = f"http://127.0.0.1:{fail_srv.server_address[1]}"
        got = ml_client.remote_embed([f"t-{i}" for i in range(150)], url=url)
        assert got is None
        assert requests_seen == 1
    finally:
        _stop_server(fail_srv, fail_thread)

    # Also verify fail-fast on unreachable Unix socket (only 1 connection attempt).
    attempts = 0
    real_open = ml_client._open_connection

    def counting_open(target, timeout):
        nonlocal attempts
        attempts += 1
        return real_open(target, timeout)

    monkeypatch.setattr(ml_client, "_open_connection", counting_open)
    missing_sock = tmp_path / "unreachable.sock"
    assert ml_client.remote_embed([f"t-{i}" for i in range(150)], url=f"unix://{missing_sock}") is None
    assert attempts == 1


def test_run_guarded_sets_default_ml_caller(monkeypatch):
    from kern import alerts

    observed: list[str | None] = []
    monkeypatch.delenv("ML_CALLER", raising=False)
    alerts.run_guarded("test_ml_caller_default", lambda: observed.append(os.environ.get("ML_CALLER")))
    assert observed == ["cron"]
    assert os.environ.get("ML_CALLER") == "cron"

    observed.clear()
    monkeypatch.setenv("ML_CALLER", "dev")
    alerts.run_guarded("test_ml_caller_explicit", lambda: observed.append(os.environ.get("ML_CALLER")))
    assert observed == ["dev"]
    assert os.environ.get("ML_CALLER") == "dev"
