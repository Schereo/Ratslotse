#!/usr/bin/env python3
"""Standalone CLI for server resource diagnostics and time-series inspection.

Usage:
    python scripts/system_diagnose.py --live
    python scripts/system_diagnose.py --hours 24
    python scripts/system_diagnose.py --live --hours 24 --json
    python scripts/system_diagnose.py --record

No ``run_guarded`` on purpose: this is an on-demand operator tool, not a cron.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

WURZEL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WURZEL))
sys.path.insert(0, str(WURZEL / "web" / "backend"))

from kern.store import Store  # noqa: E402
from kern.system_metrics import HostCollectorState, collect_host_snapshot  # noqa: E402


def _db_path(explicit: str | None) -> Path:
    if explicit:
        return Path(explicit)
    env = os.environ.get("RATSLOTSE_DB")
    if env:
        return Path(env)
    return WURZEL / "data" / "ratslotse.sqlite"


def _fmt_mb(val: float | None) -> str:
    if val is None:
        return "–"
    if val >= 1024.0:
        return f"{val / 1024.0:.2f} GB"
    return f"{val:.1f} MB"


def _collect_live(data_dir: Path, sample_cpu_wait_s: float = 0.0) -> dict[str, Any]:
    state = HostCollectorState()
    snap = collect_host_snapshot(data_dir, state)
    if sample_cpu_wait_s > 0:
        time.sleep(sample_cpu_wait_s)
        snap = collect_host_snapshot(data_dir, state)
    return {"ts": datetime.utcnow().isoformat(timespec="seconds"), **snap}


def _record_sample(db_path: Path, sample_cpu_wait_s: float = 0.5) -> dict[str, Any]:
    from app.system_monitor import build_sample_row, inspect_api_internals

    snap = _collect_live(db_path.parent, sample_cpu_wait_s=sample_cpu_wait_s)
    internals = inspect_api_internals(snap["self"]["self_rss_mb"])
    interval = {"inflight_peak": 0, "sse_peak": 0, "req_count": 0, "req_p95_ms": None}
    row = build_sample_row(snap, internals, interval)
    # Mark CLI snapshots so they never create fake dips in the API self/emb series.
    row["role"] = "cli"
    row["pid"] = None
    for k in (
        "self_rss_mb", "self_pss_mb", "self_private_dirty_mb", "self_swap_mb",
        "self_hwm_mb", "self_open_fds", "self_threads",
        "emb_vectors_mb", "emb_texts_mb", "caches_entries",
        "io_read_mb", "io_write_mb",
    ):
        row[k] = None
    if isinstance(row.get("detail_json"), dict):
        row["detail_json"].pop("api_internals", None)
    store = Store(db_path)
    try:
        store.record_system_sample(row, [], [], prune=False)
    finally:
        store.close()
    return {"recorded": True, "ts": row["ts"], "db": str(db_path), "host": row["host"]}


def _print_live(live: dict[str, Any]) -> None:
    mem = live["mem"]
    cg = live["cgroup"]
    cpu = live["cpu"]
    psi = live["psi"]
    disk = live["disk"]
    procs = live["processes"]
    print(f"=== Live-Diagnose: {live['host']} ({live['platform']}, {live['cpu_count']} Kerne) @ {live['ts']}Z ===")
    print(
        f"Host-RAM:   {_fmt_mb(mem['mem_used_mb'])} / {_fmt_mb(mem['mem_total_mb'])} "
        f"(frei/verfügbar: {_fmt_mb(mem['mem_available_mb'])}, Cache: {_fmt_mb(mem['mem_cached_mb'])}) "
        f"| Swap: {_fmt_mb(mem['swap_used_mb'])} / {_fmt_mb(mem['swap_total_mb'])}"
    )
    if cg["mem_current_mb"] is not None:
        scope_lbl = f" ({cg.get('scope') or '?'}: {cg.get('path') or '/'})"
        print(
            f"Cgroup v2:  {_fmt_mb(cg['mem_current_mb'])} / {_fmt_mb(cg['mem_max_mb'])} "
            f"(Peak: {_fmt_mb(cg['mem_peak_mb'])}) | Swap: {_fmt_mb(cg['swap_current_mb'])} / {_fmt_mb(cg['swap_max_mb'])} "
            f"| Throttle: {cg['cpu_throttled_pct'] if cg['cpu_throttled_pct'] is not None else '–'} %{scope_lbl}"
        )
    dev_cg = live.get("dev_cgroup")
    if dev_cg and dev_cg.get("mem_current_mb") is not None:
        print(
            f"Dev-Cgroup: {_fmt_mb(dev_cg['mem_current_mb'])} / {_fmt_mb(dev_cg['mem_max_mb'])} "
            f"(Peak: {_fmt_mb(dev_cg['mem_peak_mb'])}) | Swap: {_fmt_mb(dev_cg['swap_current_mb'])} ({dev_cg['name']})"
        )
    print(
        f"CPU / Load: {cpu['cpu_pct'] if cpu['cpu_pct'] is not None else '–'} % "
        f"(iowait: {cpu['iowait_pct'] if cpu['iowait_pct'] is not None else '–'} %, "
        f"steal: {cpu['steal_pct'] if cpu['steal_pct'] is not None else '–'} %) "
        f"| Load: {live['load_1m']} / {live['load_5m']} / {live['load_15m']}"
    )
    print(
        f"PSI (10s):  mem some={psi['memory']['some_avg10']} full={psi['memory']['full_avg10']} | "
        f"cpu some={psi['cpu']['some_avg10']} | io some={psi['io']['some_avg10']} full={psi['io']['full_avg10']}"
    )
    print(
        f"Platte:     {disk['disk_used_gb']} / {disk['disk_total_gb']} GB "
        f"({disk['disk_free_pct']} % frei)"
    )
    print(
        f"Gruppen:    API {procs['api_count']}× ({_fmt_mb(procs['api_rss_mb'])} RSS, "
        f"{_fmt_mb(procs['api_pss_mb'])} PSS) | Frontend {procs['frontend_count']}× "
        f"({_fmt_mb(procs['frontend_rss_mb'])}) | Crons {procs['cron_count']}× "
        f"({_fmt_mb(procs['cron_rss_mb'])}) | Dev {procs['dev_count']}× "
        f"({_fmt_mb(procs['dev_rss_mb'])}) | Proxy {_fmt_mb(procs['proxy_rss_mb'])}"
    )
    if procs["active_crons"]:
        print(f"Aktive Crons: {', '.join(procs['active_crons'])}")
    print("\nTop-Prozesse:")
    print(f"  {'PID':>7}  {'Gruppe':<9}  {'Prozess':<26}  {'RSS':>9}  {'PSS':>9}  {'Swap':>8}  {'CPU%':>6}  {'Thr':>3}")
    for p in procs["top_processes"]:
        cpu_str = f"{p['cpu_pct']:.1f}" if p["cpu_pct"] is not None else "–"
        print(
            f"  {p['pid']:>7}  {p['group']:<9}  {p['label'][:26]:<26}  "
            f"{_fmt_mb(p['rss_mb']):>9}  {_fmt_mb(p['pss_mb']):>9}  "
            f"{_fmt_mb(p['swap_mb']):>8}  {cpu_str:>6}  {p['threads']:>3}"
        )
    if live["databases"]:
        print("\nDatenbanken:")
        for db in live["databases"]:
            print(f"  {db['name']:<32}  {db['size_mb']:>8.2f} MB  (WAL {db['wal_mb']:.2f} MB, SHM {db['shm_mb']:.2f} MB)")


def _print_history(hist: dict[str, Any]) -> None:
    s = hist["summary"]
    print(f"\n=== Verlauf (letzte {hist['hours']} Std., {s['sample_count']} Messpunkte) ===")
    print(
        f"Spitzen:    RAM {_fmt_mb(s['peak_mem_used_mb'])} | Cgroup {_fmt_mb(s['peak_cgroup_mem_mb'])} "
        f"| Swap {_fmt_mb(s['peak_swap_used_mb'])} | API {_fmt_mb(s['peak_api_rss_mb'])} "
        f"(max {s['max_api_count'] or 0}×) | Cron {_fmt_mb(s['peak_cron_rss_mb'])}"
    )
    print(
        f"CPU / Last: Ø {s['avg_cpu_pct'] if s['avg_cpu_pct'] is not None else '–'} % | "
        f"Peak {s['peak_cpu_pct'] if s['peak_cpu_pct'] is not None else '–'} % | "
        f"Load-Peak {s['peak_load_1m'] if s['peak_load_1m'] is not None else '–'} | "
        f"Anfragen: {s['total_requests']}"
    )
    if hist["ram_peaks"]:
        print("\nTop RAM-Spitzen:")
        for p in hist["ram_peaks"][:5]:
            crons = f" | Crons: {', '.join(p['active_crons'])}" if p["active_crons"] else ""
            top = f" | Top: {p['top_process']}" if p["top_process"] else ""
            print(f"  {p['ts']}  {_fmt_mb(p['value'])}{crons}{top}")
    if hist["routes"]:
        print("\nTeuerste API-Routen (nach Gesamtzeit):")
        print(f"  {'Meth.':<5}  {'Route':<40}  {'Anfr.':>6}  {'p50':>7}  {'p95':>7}  {'Max':>8}  {'5xx':>4}")
        for r in hist["routes"][:10]:
            p50 = f"{r['p50_ms']:.0f}ms" if r["p50_ms"] is not None else "–"
            p95 = f"{r['p95_ms']:.0f}ms" if r["p95_ms"] is not None else "–"
            print(
                f"  {r['method']:<5}  {r['route'][:40]:<40}  {r['count']:>6}  "
                f"{p50:>7}  {p95:>7}  {r['max_ms']:>6.0f}ms  {r['status_5xx']:>4}"
            )
    if hist["cron_resources"]:
        print("\nCron-Jobs (30 Tage):")
        print(f"  {'Job':<28}  {'Läufe':>5}  {'Ø Dauer':>8}  {'Max Dauer':>9}  {'Max CPU':>8}  {'Max RSS':>9}")
        for c in hist["cron_resources"][:12]:
            avg_d = f"{c['avg_duration_s']:.1f}s" if c["avg_duration_s"] is not None else "–"
            max_d = f"{c['max_duration_s']:.1f}s" if c["max_duration_s"] is not None else "–"
            max_c = f"{c['max_cpu_s']:.1f}s" if c["max_cpu_s"] is not None else "–"
            print(
                f"  {c['job']:<28}  {c['runs']:>5}  {avg_d:>8}  {max_d:>9}  "
                f"{max_c:>8}  {_fmt_mb(c['max_rss_mb']):>9}"
            )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Server-Ressourcen messen und auswerten")
    ap.add_argument("--db", default=None, help="Pfad zu ratslotse.sqlite (Standard: RATSLOTSE_DB)")
    ap.add_argument("--live", action="store_true", help="Aktuellen Live-Snapshot ausgeben")
    ap.add_argument("--hours", type=int, default=0, help="Gespeicherte Zeitreihe der letzten N Stunden auswerten")
    ap.add_argument("--record", action="store_true", help="Einmalig einen Messpunkt in ratslotse.sqlite schreiben")
    ap.add_argument("--cpu-wait", type=float, default=0.5, help="Wartezeit in Sekunden für CPU-Delta bei --live/--record")
    ap.add_argument("--json", action="store_true", help="Maschinenlesbares JSON ausgeben")
    args = ap.parse_args(argv)

    db_path = _db_path(args.db)
    if not args.live and not args.hours and not args.record:
        args.live = True

    out: dict[str, Any] = {}
    if args.record:
        out["record"] = _record_sample(db_path, sample_cpu_wait_s=max(0.0, args.cpu_wait))
    if args.live:
        out["live"] = _collect_live(db_path.parent, sample_cpu_wait_s=max(0.0, args.cpu_wait))
    if args.hours > 0:
        if not db_path.exists():
            out["history"] = {"error": f"Datenbank nicht gefunden: {db_path}"}
        else:
            store = Store(db_path)
            try:
                out["history"] = store.admin_system_series(hours=args.hours)
            finally:
                store.close()

    if args.json:
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0

    if "record" in out:
        r = out["record"]
        print(f"Messpunkt gespeichert: {r['ts']}Z ({r['host']}) → {r['db']}")
    if "live" in out:
        _print_live(out["live"])
    if "history" in out:
        if "error" in out["history"]:
            print(out["history"]["error"], file=sys.stderr)
            return 1
        _print_history(out["history"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
