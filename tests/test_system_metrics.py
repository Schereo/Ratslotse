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
    assert cg_out["scope"] == "container"
    assert cg_out["path"] == "/"
    assert cg_out["mem_current_mb"] == 3072.0
    assert cg_out["mem_max_mb"] == 7168.0
    assert cg_out["mem_peak_mb"] == 4096.0
    assert cg_out["swap_current_mb"] is None
    assert cg_out["cpu_throttled_pct"] == 10.0
    assert curr is not None and curr["nr_periods"] == 120

    # Systemd host VM layout: root has no memory.current; unit sits under slice with memory.max
    api_unit = "nwz-web-api" + "@blau.service"
    host_cg = tmp_path / "host_cgroup"
    slice_dir = host_cg / "system.slice"
    unit_dir = slice_dir / api_unit
    unit_dir.mkdir(parents=True)
    (slice_dir / "memory.max").write_text(str(6 * 1024 * 1024 * 1024))
    (unit_dir / "memory.current").write_text(str(2 * 1024 * 1024 * 1024))
    (unit_dir / "memory.peak").write_text(str(3 * 1024 * 1024 * 1024))
    (unit_dir / "cpu.stat").write_text("usage_usec 900\nnr_periods 50\nnr_throttled 5\n")
    svc_out, svc_curr = sm.read_cgroup_v2(
        host_cg,
        self_cgroup_path=f"/system.slice/{api_unit}",
    )
    assert svc_out["scope"] == "service"
    assert svc_out["path"] == f"/system.slice/{api_unit}"
    assert svc_out["mem_current_mb"] == 2048.0
    assert svc_out["mem_max_mb"] == 6144.0
    assert svc_out["mem_peak_mb"] == 3072.0
    assert svc_curr is not None and svc_curr["nr_throttled"] == 5

    # Incus dev payload container cgroup on host
    dev_dir = host_cg / "lxc.payload.dev"
    dev_dir.mkdir()
    (dev_dir / "memory.current").write_text(str(2 * 1024 * 1024 * 1024))
    (dev_dir / "memory.max").write_text(str(7 * 1024 * 1024 * 1024))
    (dev_dir / "memory.swap.current").write_text(str(256 * 1024 * 1024))
    dev_out = sm.read_dev_cgroup_v2(host_cg)
    assert dev_out is not None
    assert dev_out["name"] == "lxc.payload.dev"
    assert dev_out["mem_current_mb"] == 2048.0
    assert dev_out["mem_max_mb"] == 7168.0
    assert dev_out["swap_current_mb"] == 256.0


def test_process_classification_and_rusage_units(monkeypatch):
    assert sm.classify_process("/app/.venv/bin/uvicorn app.main:app --port 8001", "uvicorn") == ("api", "api-blau")
    assert sm.classify_process("/app/.venv/bin/uvicorn app.main:app --port 8002", "uvicorn") == ("api", "api-gruen")
    assert sm.classify_process("node_modules/.bin/next start --port 3002", "node") == ("frontend", "next-gruen")
    api_unit_blau = "nwz-web-api" + "@blau.service"
    fe_unit_gruen = "nwz-web-frontend" + "@gruen.service"
    fe_unit_blau = "nwz-web-frontend" + "@blau.service"
    # Real `next start` rewrites process title and relies on systemd cgroup for color.
    assert sm.classify_process(
        "next-server (v15.2.0)", "next-server", f"/system.slice/{fe_unit_gruen}"
    ) == ("frontend", "next-gruen")
    # Real crontab forms (relative path after space, python3, and sh -c wrapper must NOT double-count).
    assert sm.classify_process(".venv/bin/python scripts/weekly_enrich.py", "python") == ("cron", "weekly_enrich.py")
    assert sm.classify_process("/app/.venv/bin/python3 scripts/check_protocols.py", "python3") == ("cron", "check_protocols.py")
    assert sm.classify_process(
        "/bin/sh -c cd ~/app && .venv/bin/python scripts/weekly_enrich.py", "sh"
    ) == ("other", "sh")
    # Incus dev container processes must never be counted as Prod api/frontend.
    assert sm.classify_process(
        "/app/.venv/bin/uvicorn app.main:app --port 8001",
        "uvicorn",
        f"/lxc.payload.dev/system.slice/{api_unit_blau}",
    ) == ("dev", "dev:api")
    assert sm.classify_process(
        "next-server (v15.2.0)",
        "next-server",
        f"/lxc.payload.dev/system.slice/{fe_unit_blau}",
    ) == ("dev", "dev:next")
    assert sm.classify_process("nginx: worker process", "nginx") == ("proxy", "nginx")
    assert sm.classify_process(
        "/usr/libexec/incus/incusd --group incus-admin", "incusd", "/system.slice/incus.service"
    ) == ("incus", "incusd")
    assert sm.classify_process(
        "/app/.venv/bin/python -m council.ml_server --unix /run/ratslotse-ml/ml.sock",
        "python",
        "/system.slice/ratslotse-ml.service",
    ) == ("ml", "ratslotse-ml")
    assert sm.classify_process(
        ".venv/bin/python scripts/system_diagnose.py --live", "python"
    ) == ("other", "system_diagnose.py")
    assert sm.parse_proc_cgroup(f"0::/system.slice/{api_unit_blau}\n") == f"/system.slice/{api_unit_blau}"

    monkeypatch.setattr(sm.sys, "platform", "linux")
    assert sm._rss_raw_to_mb(102400) == 100.0
    monkeypatch.setattr(sm.sys, "platform", "darwin")
    assert sm._rss_raw_to_mb(100 * 1024 * 1024) == 100.0


def test_store_system_series_histograms_downsampling_and_migration(tmp_path, monkeypatch):
    # Verify idempotent migration on legacy tables missing max_rss_mb/cpu_s, dev_rss_mb, and cpu_count.
    legacy_db = tmp_path / "legacy.sqlite"
    con = sqlite3.connect(legacy_db)
    con.execute(
        "CREATE TABLE job_runs ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, job TEXT NOT NULL, started_at TEXT NOT NULL, "
        "finished_at TEXT, status TEXT NOT NULL, duration_s REAL, stats TEXT, error TEXT)"
    )
    con.execute(
        "CREATE TABLE system_samples ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, host TEXT, role TEXT, pid INTEGER)"
    )
    con.execute(
        "CREATE TABLE request_metrics_hourly ("
        "hour TEXT NOT NULL, method TEXT NOT NULL, route TEXT NOT NULL, "
        "count INTEGER NOT NULL DEFAULT 0, status_2xx INTEGER NOT NULL DEFAULT 0, "
        "status_4xx INTEGER NOT NULL DEFAULT 0, status_5xx INTEGER NOT NULL DEFAULT 0, "
        "sum_ms REAL NOT NULL DEFAULT 0, max_ms REAL NOT NULL DEFAULT 0, "
        "sum_cpu_ms REAL NOT NULL DEFAULT 0, sum_bytes_out INTEGER NOT NULL DEFAULT 0, "
        "buckets TEXT NOT NULL, PRIMARY KEY (hour, method, route))"
    )
    con.commit()
    con.close()

    legacy_store = Store(legacy_db)
    assert {"max_rss_mb", "cpu_s"} <= {r[1] for r in legacy_store._conn.execute("PRAGMA table_info(job_runs)")}
    assert "dev_rss_mb" in {r[1] for r in legacy_store._conn.execute("PRAGMA table_info(system_samples)")}
    assert "cpu_count" in {r[1] for r in legacy_store._conn.execute("PRAGMA table_info(request_metrics_hourly)")}
    legacy_store.close()

    db = tmp_path / "ratslotse.sqlite"
    store = Store(db)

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
    b_overflow = [0] * (len(Store.SYSTEM_LATENCY_BUCKETS_MS) + 1)
    b_overflow[-1] = 1  # > 45000 ms

    store.record_system_sample(
        {"ts": old_ts, "mem_used_mb": 9999.0, "cpu_pct": 99.0, "req_count": 5},
        prune=False,
    )
    store.record_system_sample(
        {
            "ts": (now - timedelta(minutes=25)).isoformat(timespec="seconds"),
            "mem_used_mb": 5800.0,
            "api_rss_mb": 1500.0,
            "dev_rss_mb": 1100.0,
            "api_count": 1,
            "cpu_pct": 12.0,
            "active_crons": ["check_protocols.py"],
            "req_count": 3,
            "detail_json": {"top_processes": [{"label": "api-blau", "rss_mb": 1500.0, "cpu_pct": 10.0}]},
        },
        [{"hour": hour, "method": "GET", "route": "/api/council/decisions", "count": 3,
          "status_2xx": 3, "sum_ms": 280.0, "max_ms": 240.0, "sum_cpu_ms": 0.0, "cpu_count": 0,
          "sum_bytes_out": 3000, "buckets": b1}],
        [{"ts": now.isoformat(timespec="seconds"), "method": "POST", "route": "/api/council/ask",
          "status": 200, "duration_ms": 2500.0, "ttfb_ms": 2200.0, "cpu_ms": None,
          "rss_mb": 1500.0, "rss_delta_mb": None, "is_stream": True}],
        prune=False,
    )
    store.record_system_sample(
        {
            "ts": (now - timedelta(minutes=3)).isoformat(timespec="seconds"),
            "mem_used_mb": 6400.0,
            "api_rss_mb": 4900.0,
            "dev_rss_mb": 1200.0,
            "api_count": 2,
            "cpu_pct": 85.0,
            "active_crons": ["weekly_enrich.py"],
            "req_count": 1,
            "detail_json": {"top_processes": [{"label": "weekly_enrich.py", "rss_mb": 3000.0, "cpu_pct": 80.0}]},
        },
        [{"hour": hour, "method": "POST", "route": "/api/council/ask", "count": 1,
          "status_2xx": 1, "sum_ms": 62000.0, "max_ms": 62000.0, "sum_cpu_ms": 0.0, "cpu_count": 0,
          "sum_bytes_out": 5000, "buckets": b_overflow}],
        prune=False,
    )
    store.record_system_sample(
        {
            "ts": (now - timedelta(minutes=1)).isoformat(timespec="seconds"),
            "mem_used_mb": 6500.0,
            "api_rss_mb": 5200.0,
            "dev_rss_mb": 1250.0,
            "api_count": 2,
            "cpu_pct": 88.0,
            "active_crons": ["weekly_enrich.py"],
            "req_count": 1,
            # No detail_json on the exact peak minute; must fall back to the sample 2 min earlier.
            "detail_json": None,
        },
        [{"hour": hour, "method": "GET", "route": "/api/council/decisions", "count": 1,
          "status_2xx": 1, "sum_ms": 480.0, "max_ms": 480.0, "sum_cpu_ms": 50.0, "cpu_count": 1,
          "sum_bytes_out": 1000, "buckets": b2}],
        prune=True,
    )

    # Pruned old row must be gone.
    remaining = store._conn.execute("SELECT COUNT(*) FROM system_samples").fetchone()[0]
    assert remaining == 3

    series = store.admin_system_series(hours=24, max_points=1)
    # Downsampling must preserve peak values instead of averaging them away.
    assert len(series["points"]) == 1
    assert series["points"][0]["mem_used_mb"] == 6500.0
    assert series["points"][0]["dev_rss_mb"] == 1250.0
    assert series["points"][0]["cpu_pct"] == 88.0
    assert series["points"][0]["api_count"] == 2
    assert set(series["points"][0]["active_crons"]) == {"check_protocols.py", "weekly_enrich.py"}
    assert series["points"][0]["req_count"] == 5
    assert series["summary"]["peak_api_rss_mb"] == 5200.0
    assert series["summary"]["peak_dev_rss_mb"] == 1250.0

    # Peaks within 15 min collapse into one; missing detail_json falls back within +-10 min.
    assert len(series["ram_peaks"]) == 2
    assert series["ram_peaks"][0]["value"] == 6500.0
    assert series["ram_peaks"][0]["top_process"] == "weekly_enrich.py (3000 MB)"
    assert series["ram_peaks"][1]["value"] == 5800.0

    by_route = {r["route"]: r for r in series["routes"]}
    dec = by_route["/api/council/decisions"]
    assert dec["count"] == 4
    assert dec["avg_cpu_ms"] == 50.0
    assert dec["p95_ms"] is not None and dec["p95_ms"] >= 350.0
    assert dec["p50_ms"] <= dec["p95_ms"] <= dec["max_ms"]
    ask = by_route["/api/council/ask"]
    assert ask["avg_cpu_ms"] is None
    assert ask["p95_ms"] == 62000.0

    assert series["slow_requests"][0]["is_stream"] is True
    assert series["cron_resources"][0]["job"] == "check_council"
    store.close()


def test_asgi_middleware_records_route_stream_ttfb_and_keeps_slowest():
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
        await asyncio.sleep(0.025)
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
    # Streams must stay out of the interval p95 summary.
    assert interval["req_p95_ms"] is None
    assert len(deltas) == 1
    assert deltas[0]["route"] == "/api/test/{item_id}"
    assert "secret-123" not in deltas[0]["route"]
    # Solo CPU must not be recorded for streams.
    assert deltas[0]["cpu_count"] == 0

    # Verify stream TTFB measures time to first `data:` chunk, not header send time.
    system_monitor._telemetry.flush()
    async def slow_stream_app(scope, receive, send):
        scope["route"] = type("R", (), {"path": "/api/stream"})()
        await send({"type": "http.response.start", "status": 200, "headers": [(b"content-type", b"text/event-stream")]})
        await asyncio.sleep(0.03)
        await send({"type": "http.response.body", "body": b"data: first\n\n", "more_body": False})

    orig_thresh = system_monitor._SLOW_SSE_TTFB_MS
    system_monitor._SLOW_SSE_TTFB_MS = 10.0
    try:
        async def run_slow():
            async def recv():
                return {"type": "http.request", "body": b"", "more_body": False}

            async def send(msg):
                pass

            await system_monitor.AnfrageMessung(slow_stream_app)(
                {"type": "http", "method": "POST", "path": "/api/stream"}, recv, send
            )

        asyncio.run(run_slow())
        _, _, slow = system_monitor._telemetry.flush()
        assert len(slow) == 1
        assert slow[0]["ttfb_ms"] is not None and slow[0]["ttfb_ms"] >= 20.0
        assert slow[0]["cpu_ms"] is None and slow[0]["rss_delta_mb"] is None
    finally:
        system_monitor._SLOW_SSE_TTFB_MS = orig_thresh

    # Slow-request cap keeps the slowest 20 entries, not the first 20.
    for i in range(25):
        s_in, seq_in = system_monitor._telemetry.enter_request()
        system_monitor._telemetry.record_request(
            method="GET", route="/api/slow", status=302 if i == 0 else 200,
            duration_ms=600.0 + i * 100.0, ttfb_ms=10.0, cpu_ms=5.0,
            bytes_out=100, rss_mb=100.0, rss_delta_mb=0.0, is_stream=False,
            inflight_at_start=s_in, seq_at_start=seq_in,
        )
    _, d_slow, kept = system_monitor._telemetry.flush()
    assert len(kept) == system_monitor._MAX_SLOW_PER_FLUSH
    assert min(x["duration_ms"] for x in kept) == 1100.0
    assert max(x["duration_ms"] for x in kept) == 3000.0
    # 302 must not count toward status_2xx.
    assert d_slow[0]["status_2xx"] == 24

    # Solo CPU must NOT be recorded while background model warmup is active.
    system_monitor.notify_warmup_started()
    try:
        s_in, seq_in = system_monitor._telemetry.enter_request()
        system_monitor._telemetry.record_request(
            method="GET", route="/api/health", status=200,
            duration_ms=100.0, ttfb_ms=100.0, cpu_ms=500.0,
            bytes_out=10, rss_mb=100.0, rss_delta_mb=5.0, is_stream=False,
            inflight_at_start=s_in, seq_at_start=seq_in,
        )
        _, d_warm, _ = system_monitor._telemetry.flush()
        assert d_warm[0]["cpu_count"] == 0
    finally:
        system_monitor.notify_warmup_done()
    s_in, seq_in = system_monitor._telemetry.enter_request()
    system_monitor._telemetry.record_request(
        method="GET", route="/api/health", status=200,
        duration_ms=10.0, ttfb_ms=10.0, cpu_ms=1.0,
        bytes_out=10, rss_mb=100.0, rss_delta_mb=0.0, is_stream=False,
        inflight_at_start=s_in, seq_at_start=seq_in,
    )
    _, d_post, _ = system_monitor._telemetry.flush()
    assert d_post[0]["cpu_count"] == 1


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
