"""Deploy-Readiness-Probe: `/api/ready`, Warmup-Schutz und Blau/Grün-Gate."""
from __future__ import annotations

import sys
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest

_BACKEND = Path(__file__).resolve().parents[1] / "web" / "backend"
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))

from fastapi.testclient import TestClient  # noqa: E402

from app import main as main_mod  # noqa: E402
from app import system_monitor  # noqa: E402
from council.store import CouncilStore  # noqa: E402
from kern.store import Store  # noqa: E402
from scripts import blaugruen  # noqa: E402


@pytest.fixture
def isolated_ready(tmp_path, monkeypatch):
    """Point `/api/ready` at fresh tmp_path DBs and clean embedding/ML state."""
    ratslotse_db = str(tmp_path / "ratslotse.sqlite")
    council_db = str(tmp_path / "council.sqlite")
    Store(ratslotse_db, einmal=True).close()
    CouncilStore(council_db, einmal=True).close()

    base = main_mod.get_settings()
    fake_settings = SimpleNamespace(
        ratslotse_db=ratslotse_db,
        council_db=council_db,
        cookie_secure=base.cookie_secure,
    )
    monkeypatch.setattr(main_mod, "get_settings", lambda: fake_settings)
    monkeypatch.delenv("ML_SERVICE_URL", raising=False)

    emb = sys.modules.get("council.embeddings")
    if emb is not None:
        monkeypatch.setattr(emb, "_model", None)
        monkeypatch.setattr(emb, "_reranker", None)

    system_monitor.notify_warmup_started()
    yield TestClient(main_mod.app), fake_settings
    system_monitor.notify_warmup_done()


def test_ready_returns_503_warming_before_warmup_done(isolated_ready):
    client, _ = isolated_ready
    resp = client.get("/api/ready")
    assert resp.status_code == 503
    assert resp.json() == {
        "status": "warming",
        "warmup_done": False,
        "ml_ready": False,
        "local_fallback_loaded": False,
    }


def test_ready_returns_200_after_clean_warmup_without_ml_service(isolated_ready):
    client, _ = isolated_ready
    system_monitor.record_warmup_result(
        ok=True,
        ml_ready=True,
        local_fallback_loaded=False,
    )
    resp = client.get("/api/ready")
    assert resp.status_code == 200
    assert resp.json() == {
        "status": "ready",
        "warmup_done": True,
        "ml_ready": True,
        "local_fallback_loaded": False,
    }


def test_ready_returns_200_when_ml_service_configured_and_healthy(isolated_ready, monkeypatch):
    client, _ = isolated_ready
    monkeypatch.setenv("ML_SERVICE_URL", "unix:///run/ratslotse-ml.sock")
    system_monitor.record_warmup_result(
        ok=True,
        ml_ready=True,
        local_fallback_loaded=False,
    )
    resp = client.get("/api/ready")
    assert resp.status_code == 200
    assert resp.json() == {
        "status": "ready",
        "warmup_done": True,
        "ml_ready": True,
        "local_fallback_loaded": False,
    }


def test_ready_returns_503_degraded_when_ml_configured_and_local_fallback_loaded(
    isolated_ready, monkeypatch
):
    client, _ = isolated_ready
    monkeypatch.setenv("ML_SERVICE_URL", "unix:///run/ratslotse-ml.sock")
    system_monitor.record_warmup_result(
        ok=True,
        ml_ready=True,
        local_fallback_loaded=True,
    )
    resp = client.get("/api/ready")
    assert resp.status_code == 503
    assert resp.json() == {
        "status": "degraded",
        "warmup_done": True,
        "ml_ready": True,
        "local_fallback_loaded": True,
    }


def test_ready_detects_live_local_fallback_loaded_after_warmup(isolated_ready, monkeypatch):
    client, _ = isolated_ready
    monkeypatch.setenv("ML_SERVICE_URL", "unix:///run/ratslotse-ml.sock")
    system_monitor.record_warmup_result(
        ok=True,
        ml_ready=True,
        local_fallback_loaded=False,
    )
    import council.embeddings as emb

    monkeypatch.setattr(emb, "_model", object())
    resp = client.get("/api/ready")
    assert resp.status_code == 503
    assert resp.json() == {
        "status": "degraded",
        "warmup_done": True,
        "ml_ready": True,
        "local_fallback_loaded": True,
    }


def test_ready_returns_503_degraded_when_warmup_failed_without_leaking_error(isolated_ready):
    client, _ = isolated_ready
    system_monitor.record_warmup_result(
        ok=False,
        ml_ready=False,
        local_fallback_loaded=False,
        error="RuntimeError",
    )
    resp = client.get("/api/ready")
    assert resp.status_code == 503
    body = resp.json()
    assert body == {
        "status": "degraded",
        "warmup_done": True,
        "ml_ready": False,
        "local_fallback_loaded": False,
    }
    assert set(body) == {"status", "warmup_done", "ml_ready", "local_fallback_loaded"}


def test_ready_returns_503_degraded_when_db_check_fails(isolated_ready, monkeypatch, tmp_path):
    client, fake_settings = isolated_ready
    system_monitor.record_warmup_result(
        ok=True,
        ml_ready=True,
        local_fallback_loaded=False,
    )
    # Directory path cannot be opened as a SQLite file.
    broken_dir = tmp_path / "not-a-db"
    broken_dir.mkdir()
    monkeypatch.setattr(fake_settings, "ratslotse_db", str(broken_dir))

    resp = client.get("/api/ready")
    assert resp.status_code == 503
    assert resp.json() == {
        "status": "degraded",
        "warmup_done": True,
        "ml_ready": False,
        "local_fallback_loaded": False,
    }


def test_warm_models_skips_local_fallback_when_configured_ml_unavailable(
    isolated_ready, monkeypatch
):
    """When ML_SERVICE_URL is set and remote_health never becomes ok, warmup
    must NOT invoke hybrid_search/rerank (which would load 2 GB local models)."""
    client, _ = isolated_ready
    monkeypatch.setenv("ML_SERVICE_URL", "unix:///run/ratslotse-ml.sock")

    from council import embeddings as emb
    from council import ml_client

    health_calls = 0
    hybrid_calls = 0
    rerank_calls = 0

    def fake_remote_health(**_kwargs):
        nonlocal health_calls
        health_calls += 1
        return None

    def fail_hybrid(*_args, **_kwargs):
        nonlocal hybrid_calls
        hybrid_calls += 1
        raise AssertionError("hybrid_search must not be called when ML daemon is down")

    def fail_rerank(*_args, **_kwargs):
        nonlocal rerank_calls
        rerank_calls += 1
        raise AssertionError("rerank must not be called when ML daemon is down")

    monkeypatch.setattr(ml_client, "remote_health", fake_remote_health)
    monkeypatch.setattr(emb, "hybrid_search", fail_hybrid)
    monkeypatch.setattr(emb, "rerank", fail_rerank)
    monkeypatch.setattr(main_mod.time, "sleep", lambda _s: None)

    started: list[threading.Thread] = []
    real_thread = threading.Thread

    def capture_thread(*args, **kwargs):
        t = real_thread(*args, **kwargs)
        started.append(t)
        return t

    monkeypatch.setattr(threading, "Thread", capture_thread)
    main_mod._warm_models()
    assert len(started) == 1
    started[0].join(timeout=5)
    assert not started[0].is_alive()

    assert health_calls == 5
    assert hybrid_calls == 0
    assert rerank_calls == 0

    ws = system_monitor.warmup_status()
    assert ws["warmup_done"] is True
    assert ws["ok"] is False
    assert ws["ml_ready"] is False
    assert ws["local_fallback_loaded"] is False
    assert ws["error"] == "ml_unavailable"

    resp = client.get("/api/ready")
    assert resp.status_code == 503
    assert resp.json()["status"] == "degraded"


def test_blaugruen_deploy_rejects_new_color_when_ready_stays_503(tmp_path, monkeypatch, capsys):
    frontend_dir = tmp_path / "frontend"
    frontend_dir.mkdir()
    build_dir = tmp_path / ".next-build"
    build_dir.mkdir()

    farben = {
        "blau": blaugruen.Farbe("blau", 8001, 3001, ".next-blau"),
        "gruen": blaugruen.Farbe("gruen", 8002, 3002, ".next-gruen"),
    }
    dienste_calls: list[tuple[str, str]] = []
    umschalten_calls: list[str] = []
    warte_urls: list[str] = []

    monkeypatch.setattr(blaugruen, "FRONTEND", frontend_dir)
    monkeypatch.setattr(blaugruen, "aktive_farbe", lambda: "blau")
    monkeypatch.setattr(blaugruen, "farbe", lambda name: farben[name])
    monkeypatch.setattr(blaugruen, "dienste", lambda aktion, f: dienste_calls.append((aktion, f.name)))
    monkeypatch.setattr(blaugruen, "zeige_status", lambda _e: None)
    monkeypatch.setattr(blaugruen, "umschalten", lambda name: (umschalten_calls.append(name), True)[1])

    def fake_warte_auf(url: str, _sekunden: int, _einheit: str | None = None) -> bool:
        warte_urls.append(url)
        return url.endswith("/api/health")

    def fake_abruf(url: str, _zeitlimit: float = 5, _kopf=None):
        assert url.endswith("/api/ready")
        return 503, {"content-type": "application/json"}, b'{"status":"degraded","warmup_done":true}'

    monkeypatch.setattr(blaugruen, "warte_auf", fake_warte_auf)
    monkeypatch.setattr(blaugruen, "abruf", fake_abruf)

    rc = blaugruen.deploy(build_dir, auslauf_s=0)
    out = capsys.readouterr().out

    assert rc == 1
    assert warte_urls == [
        "http://127.0.0.1:8002/api/health",
        "http://127.0.0.1:8002/api/ready",
    ]
    assert ("start", "gruen") in dienste_calls
    assert dienste_calls[-1] == ("stop", "gruen")
    assert umschalten_calls == []
    assert "/api/ready HTTP 503" in out
    assert "degraded" in out
