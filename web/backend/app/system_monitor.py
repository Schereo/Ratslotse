"""In-process API request telemetry, memory breakdown, and background sampler.

Design constraints:
- Raw ASGI middleware (never ``BaseHTTPMiddleware``) so SSE streams stay
  completely unbuffered.
- Never triggers lazy imports of ``council.embeddings`` / ``fastembed`` /
  ``numpy`` — only inspects modules already present in ``sys.modules``.
- Never records raw URLs, query strings, headers, cookies, or request bodies;
  only Starlette's parameterized route templates (or ``<unmatched>``).
- Disabled automatically during pytest or against ``:memory:`` databases.
"""
from __future__ import annotations

import gc
import logging
import os
import sys
import threading
import time
from bisect import bisect_left
from datetime import datetime
from pathlib import Path
from typing import Any

from kern.maintenance import WartungAktiv
from kern.store import Store
from kern.system_metrics import (
    HostCollectorState,
    collect_host_snapshot,
    read_self_rss_fast_mb,
)

from .config import get_settings

logger = logging.getLogger("ratslotse.web.system_monitor")

_SAMPLE_INTERVAL_S = 60.0
_INITIAL_DELAY_S = 3.0
_SLOW_THRESHOLD_MS = 500.0
_SLOW_SSE_TTFB_MS = 2000.0
_MAX_SLOW_PER_FLUSH = 20
_PRUNE_EVERY_SAMPLES = 60
_WARN_INTERVAL_S = 3600.0
_N_BUCKETS = len(Store.SYSTEM_LATENCY_BUCKETS_MS) + 1
_MIB = 1024.0 * 1024.0

_START_MONO = time.monotonic()

# ---- Request telemetry accumulator (thread-safe) --------------------------- #


class _RouteAgg:
    __slots__ = (
        "count", "status_2xx", "status_4xx", "status_5xx",
        "sum_ms", "max_ms", "sum_cpu_ms", "cpu_count", "sum_bytes_out", "buckets",
    )

    def __init__(self) -> None:
        self.count = 0
        self.status_2xx = 0
        self.status_4xx = 0
        self.status_5xx = 0
        self.sum_ms = 0.0
        self.max_ms = 0.0
        self.sum_cpu_ms = 0.0
        self.cpu_count = 0
        self.sum_bytes_out = 0
        self.buckets = [0] * _N_BUCKETS

    def to_delta(self, hour: str, method: str, route: str) -> dict[str, Any]:
        return {
            "hour": hour,
            "method": method,
            "route": route,
            "count": self.count,
            "status_2xx": self.status_2xx,
            "status_4xx": self.status_4xx,
            "status_5xx": self.status_5xx,
            "sum_ms": round(self.sum_ms, 1),
            "max_ms": round(self.max_ms, 1),
            "sum_cpu_ms": round(self.sum_cpu_ms, 1),
            "cpu_count": self.cpu_count,
            "sum_bytes_out": self.sum_bytes_out,
            "buckets": list(self.buckets),
        }


class _Telemetry:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.inflight_current = 0
        self.inflight_peak = 0
        self.sse_current = 0
        self.sse_peak = 0
        self._seq = 0
        self._routes: dict[tuple[str, str, str], _RouteAgg] = {}
        self._interval_buckets = [0] * _N_BUCKETS
        self._interval_max_ms = 0.0
        self._interval_req_count = 0
        self._slow: list[dict[str, Any]] = []

    def enter_request(self) -> tuple[int, int]:
        with self._lock:
            self.inflight_current += 1
            self._seq += 1
            if self.inflight_current > self.inflight_peak:
                self.inflight_peak = self.inflight_current
            return (self.inflight_current, self._seq)

    def enter_sse(self) -> None:
        with self._lock:
            self.sse_current += 1
            if self.sse_current > self.sse_peak:
                self.sse_peak = self.sse_current

    def leave_sse(self) -> None:
        with self._lock:
            self.sse_current = max(0, self.sse_current - 1)

    def record_request(
        self,
        *,
        method: str,
        route: str,
        status: int,
        duration_ms: float,
        ttfb_ms: float | None,
        cpu_ms: float,
        bytes_out: int,
        rss_mb: float,
        rss_delta_mb: float,
        is_stream: bool,
        inflight_at_start: int = 2,
        seq_at_start: int = -1,
    ) -> None:
        now = datetime.utcnow()
        hour = now.strftime("%Y-%m-%dT%H")
        b_idx = bisect_left(Store.SYSTEM_LATENCY_BUCKETS_MS, duration_ms)
        with self._lock:
            # Only attribute process-wide CPU/RSS deltas when this non-stream
            # request ran completely alone from entry to exit (and outside warmup).
            isolated = (
                (not is_stream)
                and (not _warmup_active)
                and inflight_at_start == 1
                and self.inflight_current == 1
                and self._seq == seq_at_start
            )
            self.inflight_current = max(0, self.inflight_current - 1)
            self._interval_req_count += 1
            # Keep SSE stream durations out of the interval p95 summary.
            if not is_stream:
                self._interval_buckets[b_idx] += 1
                if duration_ms > self._interval_max_ms:
                    self._interval_max_ms = duration_ms

            key = (hour, method, route)
            agg = self._routes.get(key)
            if agg is None:
                agg = _RouteAgg()
                self._routes[key] = agg
            agg.count += 1
            if 200 <= status < 300:
                agg.status_2xx += 1
            elif 400 <= status < 500:
                agg.status_4xx += 1
            elif status >= 500:
                agg.status_5xx += 1
            agg.sum_ms += duration_ms
            if duration_ms > agg.max_ms:
                agg.max_ms = duration_ms
            if isolated:
                agg.sum_cpu_ms += cpu_ms
                agg.cpu_count += 1
            agg.sum_bytes_out += bytes_out
            agg.buckets[b_idx] += 1

            is_slow = (
                (ttfb_ms is not None and ttfb_ms >= _SLOW_SSE_TTFB_MS)
                if is_stream
                else (duration_ms >= _SLOW_THRESHOLD_MS)
            )
            if is_slow:
                entry = {
                    "ts": now.isoformat(timespec="seconds"),
                    "method": method,
                    "route": route,
                    "status": status,
                    "duration_ms": round(duration_ms, 1),
                    "ttfb_ms": round(ttfb_ms, 1) if ttfb_ms is not None else None,
                    "cpu_ms": round(cpu_ms, 1) if isolated else None,
                    "rss_mb": round(rss_mb, 1),
                    "rss_delta_mb": round(rss_delta_mb, 2) if isolated else None,
                    "is_stream": is_stream,
                }
                if len(self._slow) < _MAX_SLOW_PER_FLUSH:
                    self._slow.append(entry)
                else:
                    min_idx = min(range(len(self._slow)), key=lambda i: float(self._slow[i]["duration_ms"]))
                    if float(entry["duration_ms"]) > float(self._slow[min_idx]["duration_ms"]):
                        self._slow[min_idx] = entry

    def flush(self) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
        with self._lock:
            interval = {
                "inflight_peak": self.inflight_peak,
                "sse_peak": self.sse_peak,
                "req_count": self._interval_req_count,
                "req_p95_ms": Store._histogram_percentile(
                    self._interval_buckets, 0.95, max_ms=self._interval_max_ms
                ),
            }
            deltas = [
                agg.to_delta(hour, method, route)
                for (hour, method, route), agg in self._routes.items()
            ]
            slow = self._slow
            self.inflight_peak = self.inflight_current
            self.sse_peak = self.sse_current
            self._interval_buckets = [0] * _N_BUCKETS
            self._interval_max_ms = 0.0
            self._interval_req_count = 0
            self._routes = {}
            self._slow = []
        return interval, deltas, slow

    def peek_inflight(self) -> dict[str, int]:
        with self._lock:
            return {
                "inflight_current": self.inflight_current,
                "sse_current": self.sse_current,
            }


_telemetry = _Telemetry()


class AnfrageMessung:
    """Raw ASGI middleware tracking latency, CPU time, RSS delta, and concurrency."""

    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return

        inflight_at_start, seq_at_start = _telemetry.enter_request()
        t0 = time.perf_counter()
        cpu0 = time.process_time()
        rss0 = read_self_rss_fast_mb()
        status_code = 500
        bytes_out = 0
        headers_ms: float | None = None
        first_body_ms: float | None = None
        first_data_ms: float | None = None
        is_stream = False
        sse_entered = False

        async def send_wrapper(message: Any) -> None:
            nonlocal status_code, bytes_out, headers_ms, first_body_ms, first_data_ms, is_stream, sse_entered
            mtype = message.get("type")
            if mtype == "http.response.start":
                status_code = int(message.get("status", 500))
                if headers_ms is None:
                    headers_ms = (time.perf_counter() - t0) * 1000.0
                for k, v in message.get("headers") or ():
                    if k.lower() == b"content-type" and b"text/event-stream" in v.lower():
                        is_stream = True
                        if not sse_entered:
                            sse_entered = True
                            _telemetry.enter_sse()
                        break
            elif mtype == "http.response.body":
                body = message.get("body")
                if body:
                    bytes_out += len(body)
                    if is_stream:
                        now_ms = (time.perf_counter() - t0) * 1000.0
                        if first_body_ms is None:
                            first_body_ms = now_ms
                        if first_data_ms is None and b"data:" in body:
                            first_data_ms = now_ms
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            if sse_entered:
                _telemetry.leave_sse()
            duration_ms = (time.perf_counter() - t0) * 1000.0
            cpu_ms = max(0.0, (time.process_time() - cpu0) * 1000.0)
            rss_now = read_self_rss_fast_mb()
            ttfb_ms = (
                (first_data_ms if first_data_ms is not None else (first_body_ms if first_body_ms is not None else headers_ms))
                if is_stream
                else headers_ms
            )
            route_obj = scope.get("route")
            route_path = getattr(route_obj, "path", None)
            route = str(route_path) if route_path else "<unmatched>"
            method = str(scope.get("method") or "GET").upper()
            _telemetry.record_request(
                method=method,
                route=route,
                status=status_code,
                duration_ms=duration_ms,
                ttfb_ms=ttfb_ms,
                cpu_ms=cpu_ms,
                bytes_out=bytes_out,
                rss_mb=rss_now,
                rss_delta_mb=rss_now - rss0,
                is_stream=is_stream,
                inflight_at_start=inflight_at_start,
                seq_at_start=seq_at_start,
            )


# ---- API internals breakdown (zero lazy imports) --------------------------- #

_text_size_cache: dict[str, tuple[object, float, float]] = {}
_text_size_lock = threading.Lock()


def _estimate_list_bytes_mb(key: str, version: object, items: list[Any] | None) -> float:
    """Sum ``sys.getsizeof`` across cached string/id lists once per matrix version."""
    if not items:
        return 0.0
    with _text_size_lock:
        hit = _text_size_cache.get(key)
        if hit is not None and hit[0] == version:
            return hit[1]
    total = sys.getsizeof(items)
    for x in items:
        total += sys.getsizeof(x)
    mb = round(total / _MIB, 2)
    with _text_size_lock:
        _text_size_cache[key] = (version, mb, time.monotonic())
    return mb


def _is_memmap(obj: Any) -> bool:
    if obj is None:
        return False
    np_mod = sys.modules.get("numpy")
    if np_mod is not None:
        mm_cls = getattr(np_mod, "memmap", None)
        if mm_cls is not None:
            return isinstance(obj, mm_cls)
    return type(obj).__name__ == "memmap"


def _inspect_matrix(
    name: str,
    cache_obj: tuple[Any, ...] | None,
    *,
    has_texts: bool,
) -> dict[str, Any]:
    if not cache_obj:
        return {
            "name": name,
            "loaded": False,
            "mmap": False,
            "rows": 0,
            "vectors_mb": 0.0,
            "texts_mb": 0.0,
            "ids_mb": 0.0,
        }
    version = cache_obj[0]
    ids = cache_obj[1] if len(cache_obj) > 1 else []
    raw_third = cache_obj[2] if (has_texts and len(cache_obj) > 2) else None
    is_chunk_idx = raw_third is not None and hasattr(raw_third, "nbytes")
    texts = None if is_chunk_idx else raw_third
    mat = cache_obj[3] if (has_texts and len(cache_obj) > 3) else (cache_obj[2] if len(cache_obj) > 2 else None)
    rows = len(ids) if hasattr(ids, "__len__") else 0
    vec_bytes = int(getattr(mat, "nbytes", 0) or 0)
    ids_mb = _estimate_list_bytes_mb(f"{name}:ids", version, ids if isinstance(ids, list) else None)
    if is_chunk_idx and raw_third is not None:
        ids_mb = round(ids_mb + int(raw_third.nbytes) / _MIB, 2)
    texts_mb = _estimate_list_bytes_mb(f"{name}:texts", version, texts if isinstance(texts, list) else None)
    return {
        "name": name,
        "loaded": True,
        "mmap": _is_memmap(mat),
        "rows": rows,
        "vectors_mb": round(vec_bytes / _MIB, 2),
        "texts_mb": texts_mb,
        "ids_mb": ids_mb,
    }


def inspect_api_internals(self_rss_mb: float | None = None) -> dict[str, Any]:
    """Inspect loaded ONNX models, embedding matrices, Python caches, and runtime."""
    emb = sys.modules.get("council.embeddings")
    embed_loaded = bool(emb is not None and getattr(emb, "_model", None) is not None)
    rerank_loaded = bool(emb is not None and getattr(emb, "_reranker", None) is not None)
    embed_name = str(getattr(emb, "MODEL", "")) if emb is not None else None
    rerank_name = str(getattr(emb, "RERANK_MODEL", "")) if emb is not None else None

    matrices: list[dict[str, Any]] = []
    if emb is not None:
        matrices.append(_inspect_matrix("decisions", getattr(emb, "_matrix_cache", None), has_texts=False))
        matrices.append(_inspect_matrix("vorlagen", getattr(emb, "_vorlage_matrix_cache", None), has_texts=True))
        matrices.append(_inspect_matrix("presse", getattr(emb, "_presse_matrix_cache", None), has_texts=True))
        matrices.append(_inspect_matrix("anlagen", getattr(emb, "_anlage_matrix_cache", None), has_texts=True))
        matrices.append(_inspect_matrix("wortbeitraege", getattr(emb, "_wb_matrix_cache", None), has_texts=False))
        wb_daten = getattr(emb, "_wb_daten_cache", None)
        if wb_daten and len(wb_daten) > 1:
            nbytes = int(getattr(wb_daten[1], "nbytes", 0) or 0)
            size = int(getattr(wb_daten[1], "size", 0) or 0)
            matrices.append({
                "name": "wb_daten",
                "loaded": True,
                "mmap": _is_memmap(wb_daten[1]),
                "rows": size,
                "vectors_mb": round(nbytes / _MIB, 2),
                "texts_mb": 0.0,
                "ids_mb": 0.0,
            })
        else:
            matrices.append({
                "name": "wb_daten",
                "loaded": False,
                "mmap": False,
                "rows": 0,
                "vectors_mb": 0.0,
                "texts_mb": 0.0,
                "ids_mb": 0.0,
            })

    emb_vectors_mb = round(sum(float(m["vectors_mb"]) for m in matrices), 2)
    emb_texts_mb = round(sum(float(m["texts_mb"]) for m in matrices), 2)
    emb_ids_mb = round(sum(float(m["ids_mb"]) for m in matrices), 2)

    caches: list[dict[str, Any]] = []
    total_cache_entries = 0
    if emb is not None:
        rc_n = len(getattr(emb, "_RERANK_CACHE", {}) or {})
        sc_n = len(getattr(emb, "_single_cache", {}) or {})
        caches.append({"name": "embeddings.rerank", "entries": rc_n})
        caches.append({"name": "embeddings.single_query", "entries": sc_n})
        total_cache_entries += rc_n + sc_n

    qa = sys.modules.get("council.qa")
    if qa is not None:
        ex_n = len(getattr(qa, "_EXPAND_CACHE", {}) or {})
        an_n = len(getattr(qa, "_ANALYSE_CACHE", {}) or {})
        caches.append({"name": "qa.expand", "entries": ex_n})
        caches.append({"name": "qa.analyse", "entries": an_n})
        total_cache_entries += ex_n + an_n

    rc_mod = sys.modules.get("app.response_cache")
    response_cache_watchers = 0
    if rc_mod is not None:
        lock = getattr(rc_mod, "_lock", None)
        entries_map = getattr(rc_mod, "_entries", {}) or {}
        watchers_map = getattr(rc_mod, "_watchers", {}) or {}
        if lock is not None:
            with lock:
                rc_counts = {str(k): len(v) for k, v in entries_map.items()}
                response_cache_watchers = len(watchers_map)
        else:
            rc_counts = {str(k): len(v) for k, v in entries_map.items()}
            response_cache_watchers = len(watchers_map)
        rc_total = sum(rc_counts.values())
        caches.append({"name": "response_cache.total", "entries": rc_total})
        total_cache_entries += rc_total
        for k, v in sorted(rc_counts.items(), key=lambda item: item[1], reverse=True)[:10]:
            caches.append({"name": f"response_cache.{k}", "entries": v})

    dr_mod = sys.modules.get("app.deepresearch")
    deep_jobs = 0
    if dr_mod is not None and hasattr(dr_mod, "laufende_ids"):
        try:
            deep_jobs = len(dr_mod.laufende_ids())
        except Exception:  # noqa: BLE001 — telemetry only
            deep_jobs = 0

    inflight = _telemetry.peek_inflight()
    accounted_mb = emb_vectors_mb + emb_texts_mb + emb_ids_mb
    unaccounted_mb = round(max(0.0, self_rss_mb - accounted_mb), 1) if self_rss_mb is not None else None
    port = os.environ.get("API_PORT", "").strip()
    color = "blau" if port == "8001" else ("gruen" if port == "8002" else "standalone")
    gc_counts = list(gc.get_count())
    allocated_blocks: int | None = None
    if hasattr(sys, "getallocatedblocks"):
        try:
            allocated_blocks = int(sys.getallocatedblocks())
        except Exception:  # noqa: BLE001
            allocated_blocks = None

    return {
        "color": color,
        "uptime_s": round(max(0.0, time.monotonic() - _START_MONO), 1),
        "embed_model_loaded": embed_loaded,
        "embed_model_name": embed_name,
        "rerank_model_loaded": rerank_loaded,
        "rerank_model_name": rerank_name,
        "emb_vectors_mb": emb_vectors_mb,
        "emb_texts_mb": emb_texts_mb,
        "emb_ids_mb": emb_ids_mb,
        "unaccounted_native_mb": unaccounted_mb,
        "matrices": matrices,
        "caches": caches,
        "caches_entries": total_cache_entries,
        "response_cache_watchers": response_cache_watchers,
        "deep_jobs_running": deep_jobs,
        "inflight_current": inflight["inflight_current"],
        "sse_current": inflight["sse_current"],
        "gc_counts": gc_counts,
        "allocated_blocks": allocated_blocks,
    }


def _should_store_detail(sample_count: int, snapshot: dict[str, Any]) -> bool:
    """Persist ``detail_json`` periodically and whenever a notable event is active."""
    if sample_count % 5 == 1:
        return True
    procs = snapshot["processes"]
    if procs.get("cron_count", 0) > 0 or procs.get("api_count", 0) > 1:
        return True
    cpu = snapshot["cpu"]
    if (cpu.get("cpu_pct") or 0.0) >= 40.0:
        return True
    mem = snapshot["mem"]
    mem_used = mem.get("mem_used_mb")
    mem_total = mem.get("mem_total_mb")
    if mem_used is not None and mem_total and mem_used / mem_total >= 0.65:
        return True
    if (mem.get("swap_used_mb") or 0.0) >= 256.0:
        return True
    return False


def build_sample_row(
    snapshot: dict[str, Any],
    internals: dict[str, Any],
    interval: dict[str, Any],
    *,
    include_detail: bool = True,
) -> dict[str, Any]:
    """Flatten host snapshot, API internals, and request interval into one DB row."""
    mem = snapshot["mem"]
    cg = snapshot["cgroup"]
    cpu = snapshot["cpu"]
    psi = snapshot["psi"]
    disk = snapshot["disk"]
    self_m = snapshot["self"]
    procs = snapshot["processes"]
    detail = {
        "top_processes": procs["top_processes"],
        "databases": snapshot["databases"],
        "api_internals": {
            "embed_model_loaded": internals["embed_model_loaded"],
            "rerank_model_loaded": internals["rerank_model_loaded"],
            "emb_ids_mb": internals["emb_ids_mb"],
            "unaccounted_native_mb": internals["unaccounted_native_mb"],
            "response_cache_watchers": internals["response_cache_watchers"],
            "matrices": internals["matrices"],
        },
    }
    return {
        "ts": datetime.utcnow().isoformat(timespec="seconds"),
        "host": snapshot["host"],
        "role": internals["color"],
        "pid": snapshot["pid"],
        "mem_total_mb": mem["mem_total_mb"],
        "mem_used_mb": mem["mem_used_mb"],
        "mem_available_mb": mem["mem_available_mb"],
        "mem_cached_mb": mem["mem_cached_mb"],
        "swap_total_mb": mem["swap_total_mb"],
        "swap_used_mb": mem["swap_used_mb"],
        "cgroup_mem_mb": cg["mem_current_mb"],
        "cgroup_mem_max_mb": cg["mem_max_mb"],
        "cgroup_swap_mb": cg["swap_current_mb"],
        "cpu_pct": cpu["cpu_pct"],
        "cpu_user_pct": cpu["cpu_user_pct"],
        "cpu_sys_pct": cpu["cpu_sys_pct"],
        "iowait_pct": cpu["iowait_pct"],
        "steal_pct": cpu["steal_pct"],
        "load_1m": snapshot["load_1m"],
        "load_5m": snapshot["load_5m"],
        "load_15m": snapshot["load_15m"],
        "psi_mem_some": psi["memory"]["some_avg10"],
        "psi_mem_full": psi["memory"]["full_avg10"],
        "psi_cpu_some": psi["cpu"]["some_avg10"],
        "psi_io_some": psi["io"]["some_avg10"],
        "psi_io_full": psi["io"]["full_avg10"],
        "disk_used_gb": disk["disk_used_gb"],
        "disk_total_gb": disk["disk_total_gb"],
        "disk_free_pct": disk["disk_free_pct"],
        "api_rss_mb": procs["api_rss_mb"],
        "api_pss_mb": procs["api_pss_mb"],
        "api_count": procs["api_count"],
        "frontend_rss_mb": procs["frontend_rss_mb"],
        "frontend_count": procs["frontend_count"],
        "cron_rss_mb": procs["cron_rss_mb"],
        "cron_count": procs["cron_count"],
        "active_crons": procs["active_crons"],
        "dev_rss_mb": procs["dev_rss_mb"],
        "self_rss_mb": self_m["self_rss_mb"],
        "self_pss_mb": self_m["self_pss_mb"],
        "self_private_dirty_mb": self_m["self_private_dirty_mb"],
        "self_swap_mb": self_m["self_swap_mb"],
        "self_hwm_mb": self_m["self_hwm_mb"],
        "self_open_fds": self_m["self_open_fds"],
        "self_threads": self_m["self_threads"],
        "emb_vectors_mb": internals["emb_vectors_mb"],
        "emb_texts_mb": internals["emb_texts_mb"],
        "caches_entries": internals["caches_entries"],
        "inflight_peak": interval["inflight_peak"],
        "sse_peak": interval["sse_peak"],
        "req_count": interval["req_count"],
        "req_p95_ms": interval["req_p95_ms"],
        "io_read_mb": self_m["io_read_mb"],
        "io_write_mb": self_m["io_write_mb"],
        "detail_json": detail if include_detail else None,
    }


# ---- Background sampler ---------------------------------------------------- #


class _SystemSampler:
    def __init__(self) -> None:
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._thread: threading.Thread | None = None
        self._state = HostCollectorState()
        self._state_lock = threading.Lock()
        self._sample_count = 0
        self._last_warn_ts: dict[str, float] = {}
        self._last_cpu: tuple[float, dict[str, float | None]] | None = None
        self._peak_window_start = time.monotonic()
        self._peak_mem_mb = 0.0
        self._peak_cpu_pct = 0.0

    def _log_error(self, kind: str, msg: str) -> None:
        now = time.monotonic()
        if now - self._last_warn_ts.get(kind, 0.0) >= _WARN_INTERVAL_S:
            self._last_warn_ts[kind] = now
            logger.warning(msg, exc_info=True)
        else:
            logger.debug(msg, exc_info=True)

    def recent_cpu(self, max_age_s: float = 90.0) -> dict[str, float | None] | None:
        cached = self._last_cpu
        if cached is None:
            return None
        ts, cpu = cached
        if (time.monotonic() - ts) <= max_age_s and cpu.get("cpu_pct") is not None:
            return dict(cpu)
        return None

    def start(self) -> None:
        if "PYTEST_CURRENT_TEST" in os.environ:
            return
        db_path = str(get_settings().ratslotse_db)
        if db_path == ":memory:":
            return
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        self._wake.clear()
        self._thread = threading.Thread(target=self._run, name="system-sampler", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()
        t = self._thread
        if t is not None and t.is_alive():
            t.join(timeout=2.0)
        self.flush_final()

    def notify_warmup_done(self) -> None:
        """Trigger an immediate post-warmup sample so baseline RAM is captured."""
        self._wake.set()

    def flush_final(self) -> None:
        """Persist any buffered route telemetry on graceful shutdown."""
        if "PYTEST_CURRENT_TEST" in os.environ:
            return
        db_path = Path(get_settings().ratslotse_db)
        if str(db_path) == ":memory:":
            return
        _, deltas, slow = _telemetry.flush()
        if not deltas and not slow:
            return
        try:
            store = Store(db_path, einmal=True)
            try:
                store.record_system_sample(None, deltas, slow, prune=False)
            finally:
                store.close()
        except WartungAktiv:
            pass
        except Exception:  # noqa: BLE001 — telemetry must never block shutdown
            self._log_error("shutdown", "system telemetry shutdown flush skipped")

    def sample_once(self) -> None:
        settings = get_settings()
        db_path = Path(settings.ratslotse_db)
        if str(db_path) == ":memory:":
            return
        data_dir = db_path.parent
        # Flush request telemetry before and independently of host /proc sampling.
        interval, deltas, slow = _telemetry.flush()
        self._sample_count += 1
        prune = (self._sample_count % _PRUNE_EVERY_SAMPLES) == 1
        row: dict[str, Any] | None = None
        try:
            with self._state_lock:
                snapshot = collect_host_snapshot(data_dir, self._state)
            if snapshot["cpu"].get("cpu_pct") is not None:
                self._last_cpu = (time.monotonic(), dict(snapshot["cpu"]))
            now_mono = time.monotonic()
            if now_mono - self._peak_window_start >= 86400.0:
                self._peak_window_start = now_mono
                self._peak_mem_mb = 0.0
                self._peak_cpu_pct = 0.0
            mem_used = float(snapshot["mem"].get("mem_used_mb") or 0.0)
            cpu_pct = float(snapshot["cpu"].get("cpu_pct") or 0.0)
            is_new_peak = False
            if mem_used > self._peak_mem_mb:
                self._peak_mem_mb = mem_used
                is_new_peak = True
            if cpu_pct > self._peak_cpu_pct:
                self._peak_cpu_pct = cpu_pct
                is_new_peak = True
            internals = inspect_api_internals(snapshot["self"]["self_rss_mb"])
            include_detail = _should_store_detail(self._sample_count, snapshot) or is_new_peak
            row = build_sample_row(snapshot, internals, interval, include_detail=include_detail)
        except Exception:  # noqa: BLE001 — still persist route telemetry below
            self._log_error("collect", "system host snapshot failed")

        if row is None and not deltas and not slow:
            return
        try:
            store = Store(db_path, einmal=True)
            try:
                store.record_system_sample(row, deltas, slow, prune=prune)
            finally:
                store.close()
        except WartungAktiv:
            pass
        except Exception:  # noqa: BLE001 — telemetry must never crash the API
            self._log_error("write", "system sample write skipped")

    def _run(self) -> None:
        # Short initial delay so uvicorn binds immediately before first /proc scan.
        self._wake.wait(timeout=_INITIAL_DELAY_S)
        while not self._stop.is_set():
            self._wake.clear()
            try:
                self.sample_once()
            except Exception:  # noqa: BLE001 — never kill the sampler thread
                self._log_error("loop", "system sample loop failed")
            self._wake.wait(timeout=_SAMPLE_INTERVAL_S)


_sampler = _SystemSampler()
_live_state = HostCollectorState()
_live_lock = threading.Lock()
_warmup_active = False
_warmup_lock = threading.Lock()
_warmup_state: dict[str, Any] = {
    "warmup_done": False,
    "ok": False,
    "ml_ready": False,
    "local_fallback_loaded": False,
    "error": None,
}


def start() -> None:
    _sampler.start()


def stop() -> None:
    _sampler.stop()


def notify_warmup_started() -> None:
    """Mark background model warmup active so Solo-CPU ignores warmup threads."""
    global _warmup_active
    _warmup_active = True
    with _warmup_lock:
        _warmup_state.update(
            {
                "warmup_done": False,
                "ok": False,
                "ml_ready": False,
                "local_fallback_loaded": False,
                "error": None,
            }
        )


def record_warmup_result(
    *,
    ok: bool,
    ml_ready: bool,
    local_fallback_loaded: bool,
    error: str | None = None,
) -> None:
    """Record the outcome of the background startup warmup for ``/api/ready``."""
    with _warmup_lock:
        _warmup_state.update(
            {
                "warmup_done": True,
                "ok": bool(ok),
                "ml_ready": bool(ml_ready),
                "local_fallback_loaded": bool(local_fallback_loaded),
                "error": error,
            }
        )


def warmup_status() -> dict[str, Any]:
    """Return a thread-safe shallow copy of the startup warmup state."""
    with _warmup_lock:
        return dict(_warmup_state)


def notify_warmup_done() -> None:
    global _warmup_active
    _warmup_active = False
    _sampler.notify_warmup_done()


def live_snapshot(data_dir: Path) -> dict[str, Any]:
    """Collect an immediate live host + API internals snapshot for the admin UI."""
    recent = _sampler.recent_cpu()
    with _live_lock:
        snapshot = collect_host_snapshot(data_dir, _live_state)
        if snapshot["cpu"].get("cpu_pct") is None:
            if recent is not None:
                snapshot["cpu"] = recent
            elif "PYTEST_CURRENT_TEST" not in os.environ and sys.platform == "linux":
                time.sleep(0.15)
                snapshot = collect_host_snapshot(data_dir, _live_state)
    internals = inspect_api_internals(snapshot["self"]["self_rss_mb"])
    return {
        "ts": datetime.utcnow().isoformat(timespec="seconds"),
        "host": snapshot["host"],
        "platform": snapshot["platform"],
        "cpu_count": snapshot["cpu_count"],
        "load_1m": snapshot["load_1m"],
        "load_5m": snapshot["load_5m"],
        "load_15m": snapshot["load_15m"],
        "mem": snapshot["mem"],
        "cgroup": snapshot["cgroup"],
        "dev_cgroup": snapshot["dev_cgroup"],
        "cpu": snapshot["cpu"],
        "psi": snapshot["psi"],
        "disk": snapshot["disk"],
        "databases": snapshot["databases"],
        "self": snapshot["self"],
        "processes": snapshot["processes"],
        "api_internals": internals,
    }
