"""Focused tests for server resource measurement, storage, middleware, and auth."""
from __future__ import annotations

import asyncio
import sqlite3
import sys
from datetime import datetime, timedelta
from pathlib import Path

WURZEL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WURZEL))
sys.path.insert(0, str(WURZEL / "web" / "backend"))

from kern import system_metrics as sm  # noqa: E402
from kern.alerts import run_guarded  # noqa: E402
from kern.store import Store  # noqa: E402


def test_linux_proc_parsers_and_deltas(tmp_path):
    mem = sm.parse_meminfo(
        "MemTotal:       16384000 kB\n"
        "MemFree:         2048000 kB\n"
        "MemAvailable:    8192000 kB\n"
        "Buffers:          512000 kB\n"
        "Cached:          4096000 kB\n"
        "SReclaimable:    1024000 kB\n"
        "SwapTotal:       2097152 kB\n"
        "SwapFree:        1048576 kB\n"
    )
    assert mem["mem_total_mb"] == 16000.0
    assert mem["mem_available_mb"] == 8000.0
    assert mem["mem_used_mb"] == 8000.0
    assert mem["mem_cached_mb"] == 5000.0
    assert mem["swap_total_mb"] == 2048.0
    assert mem["swap_used_mb"] == 1024.0

    c0 = sm.parse_proc_stat_cpu("cpu  1000 0 200 8000 500 50 50 200 0 0\n")
    c1 = sm.parse_proc_stat_cpu("cpu  1200 0 250 8500 550 50 50 250 0 0\n")
    delta = sm.cpu_delta_pct(c0, c1)
    assert delta["cpu_pct"] == 35.3
    assert delta["iowait_pct"] == 5.9
    assert delta["steal_pct"] == 5.9

    psi = sm.parse_psi(
        "some avg10=1.25 avg60=0.80 avg300=0.10 total=1234\n"
        "full avg10=0.50 avg60=0.25 avg300=0.05 total=567\n"
    )
    assert psi == {"some_avg10": 1.25, "some_avg60": 0.8, "full_avg10": 0.5, "full_avg60": 0.25}

    rollup = sm.parse_smaps_rollup(
        "00400000-fff00000 ---p 00000000 00:00 0 [rollup]\n"
        "Rss:             2097152 kB\n"
        "Pss:             1572864 kB\n"
        "Private_Dirty:   1048576 kB\n"
        "Shared_Clean:     524288 kB\n"
        "Swap:             102400 kB\n"
    )
    assert rollup["rss_mb"] == 2048.0
    assert rollup["pss_mb"] == 1536.0
    assert rollup["private_dirty_mb"] == 1024.0
    assert rollup["swap_mb"] == 100.0

    # comm with spaces and parentheses must not break tick parsing
    stat_line = "1234 (my (weird) proc) S 1 1 1 0 -1 0 0 0 0 0 250 150 0 0 20 0 4 0 1000\n"
    assert sm.read_proc_stat_ticks(stat_line) == (250, 150)

    cg = tmp_path / "cgroup"
    cg.mkdir()
    (cg / "memory.current").write_text(str(3 * 1024 * 1024 * 1024))
    (cg / "memory.max").write_text(str(7 * 1024 * 1024 * 1024))
    (cg / "memory.peak").write_text(str(4 * 1024 * 1024 * 1024))
    (cg / "memory.swap.current").write_text("max\n")
    (cg / "cpu.stat").write_text("usage_usec 500\nnr_periods 120\nnr_throttled 12\n")
    cg_out, curr = sm.read_cgroup_v2(
        cg, prev_cpu={"nr_periods": 20, "nr_throttled": 2}, elapsed_s=10.0,
    )
    assert cg_out["mem_current_mb"] == 3072.0
    assert cg_out["mem_max_mb"] == 7168.0
    assert cg_out["mem_peak_mb"] == 4096.0
    assert cg_out["swap_current_mb"] is None
    assert cg_out["cpu_throttled_pct"] == 10.0
    assert curr is not None and curr["nr_periods"] == 120


def test_process_classification_and_rusage_units(monkeypatch):
    assert sm.classify_process("/app/.venv/bin/uvicorn app.main:app --port 8001", "uvicorn") == ("api", "api-blau")
    assert sm.classify_process("/app/.venv/bin/uvicorn app.main:app --port 8002", "uvicorn") == ("api", "api-gruen")
    assert sm.classify_process("node_modules/.bin/next start --port 3002", "node") == ("frontend", "next-gruen")
    assert sm.classify_process("/app/.venv/bin/python /app/scripts/weekly_enrich.py", "python") == ("cron", "weekly_enrich.py")
    assert sm.classify_process("nginx: worker process", "nginx") == ("proxy", "nginx")

    monkeypatch.setattr(sm.sys, "platform", "linux")
    assert sm._rss_raw_to_mb(102400) == 100.0
    monkeypatch.setattr(sm.sys, "platform", "darwin")
    assert sm._rss_raw_to_mb(100 * 1024 * 1024) == 100.0


def test_store_system_series_histograms_downsampling_and_migration(tmp_path, monkeypatch):
    db = tmp_path / "ratslotse.sqlite"
    # Simulate a legacy job_runs table without max_rss_mb / cpu_s.
    con = sqlite3.connect(db)
    con.execute(
        "CREATE TABLE job_runs ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, job TEXT NOT NULL, started_at TEXT NOT NULL, "
        "finished_at TEXT, status TEXT NOT NULL, duration_s REAL, stats TEXT, error TEXT)"
    )
    con.commit()
    con.close()

    store = Store(db)
    cols = {r[1] for r in store._conn.execute("PRAGMA table_info(job_runs)")}
    assert {"max_rss_mb", "cpu_s"} <= cols

    # Record via run_guarded and verify cron resource columns are populated.
    monkeypatch.setenv("RATSLOTSE_DB", str(db))
    run_guarded("check_council", lambda: {"ok": 1})
    runs = store.job_runs("check_council")
    assert runs[0]["max_rss_mb"] is not None and runs[0]["max_rss_mb"] > 0
    assert runs[0]["cpu_s"] is not None and runs[0]["cpu_s"] >= 0

    now = datetime.utcnow()
    hour = now.strftime("%Y-%m-%dT%H")
    old_ts = (now - timedelta(days=20)).isoformat(timespec="seconds")
    b1 = [0] * (len(Store.SYSTEM_LATENCY_BUCKETS_MS) + 1)
    b1[1] = 2   # <= 25 ms
    b1[5] = 1   # <= 350 ms
    b2 = [0] * (len(Store.SYSTEM_LATENCY_BUCKETS_MS) + 1)
    b2[6] = 1   # <= 500 ms

    store.record_system_sample(
        {"ts": old_ts, "mem_used_mb": 9999.0, "cpu_pct": 99.0, "req_count": 5},
        prune=False,
    )
    store.record_system_sample(
        {
            "ts": (now - timedelta(minutes=2)).isoformat(timespec="seconds"),
            "mem_used_mb": 2000.0,
            "api_rss_mb": 1500.0,
            "api_count": 1,
            "cpu_pct": 12.0,
            "active_crons": ["check_protocols.py"],
            "req_count": 3,
            "detail_json": {"top_processes": [{"label": "api-blau", "rss_mb": 1500.0, "cpu_pct": 10.0}]},
        },
        [{"hour": hour, "method": "GET", "route": "/api/council/decisions", "count": 3,
          "status_2xx": 3, "sum_ms": 280.0, "max_ms": 240.0, "sum_cpu_ms": 90.0, "sum_bytes_out": 3000,
          "buckets": b1}],
        [{"ts": now.isoformat(timespec="seconds"), "method": "POST", "route": "/api/council/ask",
          "status": 200, "duration_ms": 2500.0, "ttfb_ms": 2200.0, "cpu_ms": 300.0,
          "rss_mb": 1500.0, "rss_delta_mb": 4.2, "is_stream": True}],
        prune=False,
    )
    store.record_system_sample(
        {
            "ts": (now - timedelta(minutes=1)).isoformat(timespec="seconds"),
            "mem_used_mb": 6500.0,
            "api_rss_mb": 5200.0,
            "api_count": 2,
            "cpu_pct": 88.0,
            "active_crons": ["weekly_enrich.py"],
            "req_count": 1,
        },
        [{"hour": hour, "method": "GET", "route": "/api/council/decisions", "count": 1,
          "status_2xx": 1, "sum_ms": 480.0, "max_ms": 480.0, "sum_cpu_ms": 50.0, "sum_bytes_out": 1000,
          "buckets": b2}],
        prune=True,
    )

    # Pruned old row must be gone.
    remaining = store._conn.execute("SELECT COUNT(*) FROM system_samples").fetchone()[0]
    assert remaining == 2

    series = store.admin_system_series(hours=24, max_points=1)
    # Downsampling must preserve peak values instead of averaging them away.
    assert len(series["points"]) == 1
    assert series["points"][0]["mem_used_mb"] == 6500.0
    assert series["points"][0]["cpu_pct"] == 88.0
    assert series["points"][0]["api_count"] == 2
    assert set(series["points"][0]["active_crons"]) == {"check_protocols.py", "weekly_enrich.py"}
    assert series["points"][0]["req_count"] == 4
    assert series["summary"]["peak_api_rss_mb"] == 5200.0
    assert series["routes"][0]["count"] == 4
    assert series["routes"][0]["p50_ms"] is not None and series["routes"][0]["p95_ms"] is not None
    assert series["routes"][0]["p95_ms"] >= 350.0
    assert series["routes"][0]["p50_ms"] <= series["routes"][0]["p95_ms"] <= series["routes"][0]["max_ms"]
    assert series["slow_requests"][0]["is_stream"] is True
    assert series["cron_resources"][0]["job"] == "check_council"
    store.close()


def test_asgi_middleware_records_route_and_does_not_buffer_sse():
    from app import system_monitor

    system_monitor._telemetry.flush()
    received_chunks: list[tuple[str, bytes]] = []

    async def fake_app(scope, receive, send):
        scope["route"] = type("R", (), {"path": "/api/test/{item_id}"})()
        await send({
            "type": "http.response.start",
            "status": 200,
            "headers": [(b"content-type", b"text/event-stream")],
        })
        await send({"type": "http.response.body", "body": b"data: 1\n\n", "more_body": True})
        assert len(received_chunks) == 1, "first SSE chunk must reach client before body ends"
        await send({"type": "http.response.body", "body": b"data: 2\n\n", "more_body": False})

    mw = system_monitor.AnfrageMessung(fake_app)

    async def run():
        async def recv():
            return {"type": "http.request", "body": b"", "more_body": False}

        async def send(msg):
            if msg["type"] == "http.response.body":
                received_chunks.append(("body", msg["body"]))

        scope = {"type": "http", "method": "GET", "path": "/api/test/secret-123", "query_string": b"tok=xyz"}
        await mw(scope, recv, send)

    asyncio.run(run())
    interval, deltas, _ = system_monitor._telemetry.flush()
    assert len(received_chunks) == 2
    assert interval["req_count"] == 1
    assert len(deltas) == 1
    assert deltas[0]["route"] == "/api/test/{item_id}"
    assert "secret-123" not in deltas[0]["route"]


def test_admin_system_endpoint_requires_admin(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from app.config import get_settings
    from app.main import app
    from app.security import create_access_token, hash_password
    from app.session import COOKIE_NAME

    db = tmp_path / "r.sqlite"
    cdb = tmp_path / "c.sqlite"
    monkeypatch.setenv("RATSLOTSE_DB", str(db))
    monkeypatch.setenv("COUNCIL_DB", str(cdb))
    get_settings.cache_clear()

    store = Store(db)
    uid_user = store.create_web_user("u@example.org", hash_password("pw123456"), "user", status="active")
    uid_admin = store.create_web_user("a@example.org", hash_password("pw123456"), "admin", status="active")
    store.close()

    try:
        client = TestClient(app)
        assert client.get("/api/admin/system").status_code == 401
        client.cookies.set(COOKIE_NAME, create_access_token(str(uid_user), 0))
        assert client.get("/api/admin/system").status_code == 403
        client.cookies.set(COOKIE_NAME, create_access_token(str(uid_admin), 0))
        res = client.get("/api/admin/system?hours=24")
        assert res.status_code == 200
        body = res.json()
        assert body["hours"] == 24
        assert "live" in body and "api_internals" in body["live"]
        assert "summary" in body and "points" in body and "routes" in body
        assert "cron_resources" in body
    finally:
        get_settings.cache_clear()
