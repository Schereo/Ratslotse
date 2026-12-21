"""Lightweight host, cgroup, process, disk, and process-rusage sampling.

Pure standard library (zero external dependencies, zero imports from higher
layers). Works natively on Linux via ``/proc`` and ``/sys/fs/cgroup``, and
degrades cleanly on macOS so local development and tests never fail.
"""
from __future__ import annotations

import os
import re
import resource
import shutil
import socket
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

_MIB = 1024.0 * 1024.0
_KIB_TO_MIB = 1024.0
_SCRIPT_RE = re.compile(r"(?:^|[\s/=])scripts/([A-Za-z0-9_.-]+\.py)\b")
_NON_CRON_SCRIPTS = frozenset({"system_diagnose.py"})
_PORT_RE = re.compile(r"--port(?:=|\s+)(\d+)")
_UNIT_API_COLOR_RE = re.compile(r"nwz-web-api@(blau|gruen)\.service")
_UNIT_WEB_COLOR_RE = re.compile(r"nwz-web-frontend@(blau|gruen)\.service")
_COLOR_BY_API_PORT = {"8001": "blau", "8002": "gruen"}
_COLOR_BY_WEB_PORT = {"3001": "blau", "3002": "gruen"}
_CLK_TCK = float(os.sysconf("SC_CLK_TCK")) if hasattr(os, "sysconf") else 100.0
_PAGE_SIZE = float(os.sysconf("SC_PAGE_SIZE")) if hasattr(os, "sysconf") else 4096.0


def _round1(val: float | None) -> float | None:
    return round(val, 1) if val is not None else None


def _round2(val: float | None) -> float | None:
    return round(val, 2) if val is not None else None


def _read_text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def _rss_raw_to_mb(raw: int | float) -> float:
    """Convert ``resource.getrusage().ru_maxrss`` to MiB (bytes on macOS, KiB on Linux)."""
    if sys.platform == "darwin":
        return float(raw) / _MIB
    return float(raw) / _KIB_TO_MIB


def current_rusage() -> tuple[float, float]:
    """Return ``(cpu_seconds_self_plus_children, peak_rss_mb)``."""
    self_ru = resource.getrusage(resource.RUSAGE_SELF)
    child_ru = resource.getrusage(resource.RUSAGE_CHILDREN)
    cpu_s = self_ru.ru_utime + self_ru.ru_stime + child_ru.ru_utime + child_ru.ru_stime
    peak_rss_mb = max(_rss_raw_to_mb(self_ru.ru_maxrss), _rss_raw_to_mb(child_ru.ru_maxrss))
    return (cpu_s, peak_rss_mb)


def rusage_delta(before: tuple[float, float]) -> dict[str, float]:
    """Compute CPU seconds spent and peak RSS (MiB) since ``before``."""
    cpu_after, rss_after = current_rusage()
    return {
        "cpu_s": round(max(0.0, cpu_after - before[0]), 2),
        "max_rss_mb": round(max(before[1], rss_after), 1),
    }


def parse_meminfo(text: str) -> dict[str, float | None]:
    """Parse ``/proc/meminfo`` into MiB fields."""
    raw_kib: dict[str, int] = {}
    for line in text.splitlines():
        parts = line.split()
        if len(parts) < 2 or not parts[0].endswith(":"):
            continue
        try:
            raw_kib[parts[0][:-1]] = int(parts[1])
        except ValueError:
            continue

    def _mb(key: str) -> float | None:
        v = raw_kib.get(key)
        return round(v / _KIB_TO_MIB, 1) if v is not None else None

    total = raw_kib.get("MemTotal")
    avail = raw_kib.get("MemAvailable")
    if avail is None and "MemFree" in raw_kib:
        avail = (
            raw_kib.get("MemFree", 0)
            + raw_kib.get("Buffers", 0)
            + raw_kib.get("Cached", 0)
            + raw_kib.get("SReclaimable", 0)
        )
    used = (total - avail) if (total is not None and avail is not None) else None
    swap_total = raw_kib.get("SwapTotal")
    swap_free = raw_kib.get("SwapFree")
    swap_used = (swap_total - swap_free) if (swap_total is not None and swap_free is not None) else None
    cached_kib = raw_kib.get("Cached")
    if cached_kib is not None and "SReclaimable" in raw_kib:
        cached_kib += raw_kib["SReclaimable"]
    return {
        "mem_total_mb": round(total / _KIB_TO_MIB, 1) if total is not None else None,
        "mem_available_mb": round(avail / _KIB_TO_MIB, 1) if avail is not None else None,
        "mem_used_mb": round(used / _KIB_TO_MIB, 1) if used is not None else None,
        "mem_cached_mb": round(cached_kib / _KIB_TO_MIB, 1) if cached_kib is not None else None,
        "mem_buffers_mb": _mb("Buffers"),
        "swap_total_mb": round(swap_total / _KIB_TO_MIB, 1) if swap_total is not None else None,
        "swap_used_mb": round(swap_used / _KIB_TO_MIB, 1) if swap_used is not None else None,
    }


def parse_proc_stat_cpu(text: str) -> tuple[int, ...] | None:
    """Parse the aggregate ``cpu`` line from ``/proc/stat``."""
    for line in text.splitlines():
        if line.startswith("cpu "):
            parts = line.split()[1:]
            try:
                vals = [int(p) for p in parts[:8]]
            except ValueError:
                return None
            while len(vals) < 8:
                vals.append(0)
            return tuple(vals)
    return None


def cpu_delta_pct(
    prev: tuple[int, ...] | None, curr: tuple[int, ...] | None
) -> dict[str, float | None]:
    """Compute CPU utilization percentages from two ``/proc/stat`` snapshots."""
    empty: dict[str, float | None] = {
        "cpu_pct": None,
        "cpu_user_pct": None,
        "cpu_sys_pct": None,
        "iowait_pct": None,
        "steal_pct": None,
    }
    if prev is None or curr is None or len(prev) < 8 or len(curr) < 8:
        return empty
    diffs = [max(0, curr[i] - prev[i]) for i in range(8)]
    total = sum(diffs)
    if total <= 0:
        return empty
    user = diffs[0] + diffs[1]  # user + nice
    system = diffs[2] + diffs[5] + diffs[6]  # system + irq + softirq
    idle = diffs[3]
    iowait = diffs[4]
    steal = diffs[7]
    busy = max(0, total - idle - iowait)
    return {
        "cpu_pct": round(100.0 * busy / total, 1),
        "cpu_user_pct": round(100.0 * user / total, 1),
        "cpu_sys_pct": round(100.0 * system / total, 1),
        "iowait_pct": round(100.0 * iowait / total, 1),
        "steal_pct": round(100.0 * steal / total, 1),
    }


def parse_psi(text: str) -> dict[str, float | None]:
    """Parse Linux Pressure Stall Information (``/proc/pressure/*``)."""
    out: dict[str, float | None] = {
        "some_avg10": None,
        "some_avg60": None,
        "full_avg10": None,
        "full_avg60": None,
    }
    for line in text.splitlines():
        parts = line.strip().split()
        if not parts:
            continue
        kind = parts[0]
        if kind not in ("some", "full"):
            continue
        for token in parts[1:]:
            if "=" not in token:
                continue
            k, v = token.split("=", 1)
            if k in ("avg10", "avg60"):
                try:
                    out[f"{kind}_{k}"] = round(float(v), 2)
                except ValueError:
                    pass
    return out


def parse_smaps_rollup(text: str) -> dict[str, float | None]:
    """Parse ``/proc/<pid>/smaps_rollup`` into MiB values."""
    vals: dict[str, float] = {}
    for line in text.splitlines():
        parts = line.split()
        if len(parts) < 2 or not parts[0].endswith(":"):
            continue
        key = parts[0][:-1]
        if key in ("Rss", "Pss", "Private_Dirty", "Shared_Clean", "Swap"):
            try:
                vals[key] = round(int(parts[1]) / _KIB_TO_MIB, 1)
            except ValueError:
                continue
    return {
        "rss_mb": vals.get("Rss"),
        "pss_mb": vals.get("Pss"),
        "private_dirty_mb": vals.get("Private_Dirty"),
        "shared_clean_mb": vals.get("Shared_Clean"),
        "swap_mb": vals.get("Swap"),
    }


def parse_proc_status(text: str) -> dict[str, float | int | None]:
    """Parse key metrics from ``/proc/<pid>/status``."""
    rss_mb: float | None = None
    hwm_mb: float | None = None
    swap_mb: float | None = None
    threads: int | None = None
    for line in text.splitlines():
        parts = line.split()
        if len(parts) < 2:
            continue
        key = parts[0]
        try:
            if key == "VmRSS:":
                rss_mb = round(int(parts[1]) / _KIB_TO_MIB, 1)
            elif key == "VmHWM:":
                hwm_mb = round(int(parts[1]) / _KIB_TO_MIB, 1)
            elif key == "VmSwap:":
                swap_mb = round(int(parts[1]) / _KIB_TO_MIB, 1)
            elif key == "Threads:":
                threads = int(parts[1])
        except ValueError:
            continue
    return {"rss_mb": rss_mb, "hwm_mb": hwm_mb, "swap_mb": swap_mb, "threads": threads}


def parse_proc_io(text: str) -> dict[str, int]:
    """Parse ``read_bytes`` / ``write_bytes`` from ``/proc/self/io``."""
    out: dict[str, int] = {}
    for line in text.splitlines():
        if line.startswith("read_bytes:"):
            try:
                out["read_bytes"] = int(line.split()[1])
            except (IndexError, ValueError):
                pass
        elif line.startswith("write_bytes:"):
            try:
                out["write_bytes"] = int(line.split()[1])
            except (IndexError, ValueError):
                pass
    return out


def parse_cgroup_cpu_stat(text: str) -> dict[str, int]:
    """Parse integer counters from cgroup v2 ``cpu.stat``."""
    out: dict[str, int] = {}
    for line in text.splitlines():
        parts = line.split()
        if len(parts) == 2:
            try:
                out[parts[0]] = int(parts[1])
            except ValueError:
                continue
    return out


def _parse_cgroup_bytes(text: str | None) -> float | None:
    if text is None:
        return None
    s = text.strip()
    if not s or s == "max":
        return None
    try:
        return round(int(s) / _MIB, 1)
    except ValueError:
        return None


def parse_proc_cgroup(text: str) -> str:
    """Extract the cgroup path from ``/proc/<pid>/cgroup`` (prefers cgroup v2 ``0::``)."""
    fallback = ""
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith("0::"):
            return line[3:].strip()
        if not fallback:
            parts = line.split(":", 2)
            if len(parts) == 3 and parts[2]:
                fallback = parts[2].strip()
    return fallback


def _resolve_self_cgroup_chain(
    root: Path, self_cgroup_path: str | None = None
) -> list[Path]:
    """Return existing directories from the process cgroup up to ``root``."""
    if not root.is_dir():
        return []
    try:
        root_resolved = root.resolve()
    except OSError:
        root_resolved = root

    if self_cgroup_path is None:
        if root == Path("/sys/fs/cgroup"):
            raw = _read_text(Path("/proc/self/cgroup"))
            cg_rel = parse_proc_cgroup(raw) if raw else "/"
        else:
            cg_rel = "/"
    else:
        cg_rel = self_cgroup_path.strip() or "/"

    rel = cg_rel.lstrip("/")
    cand = root / rel if rel else root
    chain: list[Path] = []
    cur = cand
    while True:
        try:
            cur_res = cur.resolve()
            if not cur_res.is_relative_to(root_resolved):
                break
        except OSError:
            break
        if cur.is_dir():
            chain.append(cur)
        if cur == root or cur.parent == cur:
            break
        cur = cur.parent
    if root not in chain:
        chain.append(root)
    return chain


def read_cgroup_v2(
    root: Path = Path("/sys/fs/cgroup"),
    prev_cpu: dict[str, int] | None = None,
    elapsed_s: float = 0.0,
    self_cgroup_path: str | None = None,
) -> tuple[dict[str, Any], dict[str, int] | None]:
    """Read cgroup v2 memory, swap, and CPU throttling stats.

    On Incus/containerized Linux the root itself carries ``memory.current``
    (``scope="container"``). On a systemd host VM ``memory.current`` only exists
    in non-root unit/slice cgroups (``scope="service"``), so we walk from
    ``/proc/self/cgroup`` up to ``root`` and take the tightest numeric limit.
    """
    empty: dict[str, Any] = {
        "scope": None,
        "path": None,
        "mem_current_mb": None,
        "mem_max_mb": None,
        "mem_peak_mb": None,
        "swap_current_mb": None,
        "swap_max_mb": None,
        "cpu_throttled_pct": None,
    }
    chain = _resolve_self_cgroup_chain(root, self_cgroup_path=self_cgroup_path)
    if not chain:
        return empty, None

    cg_mem_dir: Path | None = None
    for d in chain:
        if (d / "memory.current").is_file():
            cg_mem_dir = d
            break
    if cg_mem_dir is None:
        return empty, None

    start_idx = chain.index(cg_mem_dir)
    ancestors = chain[start_idx:]

    scope = "container" if cg_mem_dir == root else "service"
    try:
        rel_str = str(cg_mem_dir.relative_to(root))
        cg_path = "/" if rel_str == "." else f"/{rel_str}"
    except ValueError:
        cg_path = "/"

    mem_current = _parse_cgroup_bytes(_read_text(cg_mem_dir / "memory.current"))
    mem_peak = _parse_cgroup_bytes(_read_text(cg_mem_dir / "memory.peak"))
    swap_current = _parse_cgroup_bytes(_read_text(cg_mem_dir / "memory.swap.current"))

    mem_max_vals = [
        v for d in ancestors if (v := _parse_cgroup_bytes(_read_text(d / "memory.max"))) is not None
    ]
    mem_max = min(mem_max_vals) if mem_max_vals else None

    swap_max_vals = [
        v for d in ancestors if (v := _parse_cgroup_bytes(_read_text(d / "memory.swap.max"))) is not None
    ]
    swap_max = min(swap_max_vals) if swap_max_vals else None

    curr_cpu: dict[str, int] | None = None
    for d in ancestors:
        cpu_stat_txt = _read_text(d / "cpu.stat")
        if cpu_stat_txt:
            parsed = parse_cgroup_cpu_stat(cpu_stat_txt)
            if parsed:
                curr_cpu = parsed
                break

    throttled_pct: float | None = None
    if prev_cpu and curr_cpu and elapsed_s > 0:
        d_nr = curr_cpu.get("nr_periods", 0) - prev_cpu.get("nr_periods", 0)
        d_thr = curr_cpu.get("nr_throttled", 0) - prev_cpu.get("nr_throttled", 0)
        if d_nr > 0 and d_thr >= 0:
            throttled_pct = round(100.0 * d_thr / d_nr, 2)
    return {
        "scope": scope,
        "path": cg_path,
        "mem_current_mb": mem_current,
        "mem_max_mb": mem_max,
        "mem_peak_mb": mem_peak,
        "swap_current_mb": swap_current,
        "swap_max_mb": swap_max,
        "cpu_throttled_pct": throttled_pct,
    }, curr_cpu


def read_dev_cgroup_v2(root: Path = Path("/sys/fs/cgroup")) -> dict[str, Any] | None:
    """Read Incus/LXC payload container memory usage from the host cgroup tree."""
    if not root.is_dir():
        return None
    try:
        dirs = sorted(
            d for d in root.iterdir()
            if d.is_dir() and d.name.startswith("lxc.payload.") and (d / "memory.current").is_file()
        )
    except OSError:
        return None
    if not dirs:
        return None
    names: list[str] = []
    mem_curr_vals: list[float] = []
    mem_max_vals: list[float] = []
    mem_peak_vals: list[float] = []
    swap_curr_vals: list[float] = []
    for d in dirs:
        mc = _parse_cgroup_bytes(_read_text(d / "memory.current"))
        if mc is None:
            continue
        names.append(d.name)
        mem_curr_vals.append(mc)
        if (mm := _parse_cgroup_bytes(_read_text(d / "memory.max"))) is not None:
            mem_max_vals.append(mm)
        if (mp := _parse_cgroup_bytes(_read_text(d / "memory.peak"))) is not None:
            mem_peak_vals.append(mp)
        if (sc := _parse_cgroup_bytes(_read_text(d / "memory.swap.current"))) is not None:
            swap_curr_vals.append(sc)
    if not mem_curr_vals:
        return None
    return {
        "name": ", ".join(names),
        "mem_current_mb": round(sum(mem_curr_vals), 1),
        "mem_max_mb": round(sum(mem_max_vals), 1) if mem_max_vals else None,
        "mem_peak_mb": round(sum(mem_peak_vals), 1) if mem_peak_vals else None,
        "swap_current_mb": round(sum(swap_curr_vals), 1) if swap_curr_vals else None,
    }


def read_proc_stat_ticks(text: str) -> tuple[int, int] | None:
    """Return ``(utime_ticks, stime_ticks)`` from ``/proc/<pid>/stat``."""
    end = text.rfind(")")
    if end == -1:
        return None
    fields = text[end + 2:].split()
    # After ') ': field 0=state, ..., 11=utime, 12=stime
    if len(fields) < 13:
        return None
    try:
        return (int(fields[11]), int(fields[12]))
    except ValueError:
        return None


def classify_process(cmdline: str, comm: str, cgroup_path: str = "") -> tuple[str, str]:
    """Classify a running process into ``(group, label)``.

    Container processes (Incus/LXC payload cgroup) are separated as ``dev``
    before matching ``api`` / ``frontend`` / ``cron`` so they never inflate
    host Prod totals.
    """
    cmd = (cmdline or "").strip()
    c = (comm or "").strip()
    low = cmd.lower()
    comm_low = c.lower()
    cg = cgroup_path or ""
    cg_low = cg.lower()

    if "lxc.payload." in cg_low or "/lxc/" in cg_low:
        if "uvicorn" in low and "app.main:app" in low:
            return ("dev", "dev:api")
        if "next-server" in comm_low or "next-server" in low or "node_modules/.bin/next" in low:
            return ("dev", "dev:next")
        return ("dev", f"dev:{(c or 'proc')[:24]}")

    if "uvicorn" in low and "app.main:app" in low:
        m = _PORT_RE.search(cmd)
        if m and m.group(1) in _COLOR_BY_API_PORT:
            return ("api", f"api-{_COLOR_BY_API_PORT[m.group(1)]}")
        mu = _UNIT_API_COLOR_RE.search(cg)
        if mu:
            return ("api", f"api-{mu.group(1)}")
        return ("api", "api")

    if "next-server" in comm_low or "next-server" in low or "node_modules/.bin/next" in low:
        m = _PORT_RE.search(cmd)
        if m and m.group(1) in _COLOR_BY_WEB_PORT:
            return ("frontend", f"next-{_COLOR_BY_WEB_PORT[m.group(1)]}")
        mu = _UNIT_WEB_COLOR_RE.search(cg)
        if mu:
            return ("frontend", f"next-{mu.group(1)}")
        return ("frontend", "next")

    if "council.ml_server" in low:
        return ("ml", "ratslotse-ml")

    if comm_low.startswith("python") and "scripts/" in cmd:
        ms = _SCRIPT_RE.search(cmd)
        if ms:
            if ms.group(1) in _NON_CRON_SCRIPTS:
                return ("other", ms.group(1))
            return ("cron", ms.group(1))

    if comm_low in ("nginx", "caddy"):
        return ("proxy", comm_low)

    if "incus" in comm_low or "lxc" in comm_low:
        return ("incus", comm_low[:24] or "incus")

    return ("other", (c or cmd.split()[0] if cmd else "unknown")[:32])


def open_fd_count() -> int | None:
    """Count open file descriptors in the current process."""
    for fd_dir in ("/proc/self/fd", "/dev/fd"):
        p = Path(fd_dir)
        if p.is_dir():
            try:
                return len(os.listdir(p))
            except OSError:
                continue
    return None


def _current_self_rss_mb_fallback() -> float:
    """Best-effort current RSS on non-Linux systems via ``ps`` or ``resource``."""
    if sys.platform == "linux":
        statm = _read_text(Path("/proc/self/statm"))
        if statm:
            parts = statm.split()
            if len(parts) >= 2:
                try:
                    return round(int(parts[1]) * _PAGE_SIZE / _MIB, 1)
                except ValueError:
                    pass
    _, peak_mb = current_rusage()
    return round(peak_mb, 1)


def read_self_rss_fast_mb() -> float:
    """Cheap current RSS read for request-level deltas (microseconds on Linux)."""
    if sys.platform == "linux":
        statm = _read_text(Path("/proc/self/statm"))
        if statm:
            parts = statm.split()
            if len(parts) >= 2:
                try:
                    return int(parts[1]) * _PAGE_SIZE / _MIB
                except ValueError:
                    pass
    return current_rusage()[1]


def read_self_metrics(
    prev_io: dict[str, int] | None = None,
) -> tuple[dict[str, float | int | None], dict[str, int] | None]:
    """Read memory, threads, FDs, and I/O delta for the current API process."""
    out: dict[str, float | int | None] = {
        "self_rss_mb": None,
        "self_pss_mb": None,
        "self_private_dirty_mb": None,
        "self_swap_mb": None,
        "self_hwm_mb": None,
        "self_open_fds": open_fd_count(),
        "self_threads": threading.active_count(),
        "io_read_mb": None,
        "io_write_mb": None,
    }
    curr_io: dict[str, int] | None = None
    if Path("/proc/self").is_dir():
        rollup_txt = _read_text(Path("/proc/self/smaps_rollup"))
        if rollup_txt:
            rollup = parse_smaps_rollup(rollup_txt)
            out["self_rss_mb"] = rollup["rss_mb"]
            out["self_pss_mb"] = rollup["pss_mb"]
            out["self_private_dirty_mb"] = rollup["private_dirty_mb"]
            out["self_swap_mb"] = rollup["swap_mb"]
        status_txt = _read_text(Path("/proc/self/status"))
        if status_txt:
            st = parse_proc_status(status_txt)
            if out["self_rss_mb"] is None:
                out["self_rss_mb"] = st["rss_mb"]
            if out["self_swap_mb"] is None:
                out["self_swap_mb"] = st["swap_mb"]
            out["self_hwm_mb"] = st["hwm_mb"]
            if st["threads"] is not None:
                out["self_threads"] = st["threads"]
        io_txt = _read_text(Path("/proc/self/io"))
        if io_txt:
            curr_io = parse_proc_io(io_txt)
            if prev_io:
                dr = curr_io.get("read_bytes", 0) - prev_io.get("read_bytes", 0)
                dw = curr_io.get("write_bytes", 0) - prev_io.get("write_bytes", 0)
                if dr >= 0:
                    out["io_read_mb"] = round(dr / _MIB, 2)
                if dw >= 0:
                    out["io_write_mb"] = round(dw / _MIB, 2)
    else:
        _, peak_mb = current_rusage()
        out["self_rss_mb"] = round(peak_mb, 1)
        out["self_hwm_mb"] = round(peak_mb, 1)
    return out, curr_io


def _read_proc_cmdline(pid_dir: Path) -> str:
    try:
        raw = (pid_dir / "cmdline").read_bytes()
    except OSError:
        return ""
    if not raw:
        return ""
    return raw.replace(b"\x00", b" ").decode("utf-8", errors="replace").strip()


def scan_processes(
    prev_proc_cpu: dict[int, tuple[int, int]] | None = None,
    elapsed_s: float = 0.0,
    top_n: int = 15,
) -> tuple[dict[str, Any], dict[int, tuple[int, int]]]:
    """Scan running processes and aggregate RAM/CPU by group.

    Returns ``(summary_and_top, curr_proc_cpu_ticks)``.
    """
    groups = {
        "api_rss_mb": 0.0,
        "api_pss_mb": 0.0,
        "api_count": 0,
        "frontend_rss_mb": 0.0,
        "frontend_count": 0,
        "cron_rss_mb": 0.0,
        "cron_count": 0,
        "dev_rss_mb": 0.0,
        "dev_count": 0,
        "proxy_rss_mb": 0.0,
        "other_rss_mb": 0.0,
    }
    active_crons: list[str] = []
    procs: list[dict[str, Any]] = []
    curr_ticks: dict[int, tuple[int, int]] = {}
    has_any_pss = False
    proc_root = Path("/proc")

    if not proc_root.is_dir():
        rss_mb = _current_self_rss_mb_fallback()
        cmd = " ".join(sys.argv)
        grp, lbl = classify_process(cmd, Path(sys.executable).name)
        if grp == "api":
            groups["api_rss_mb"] = rss_mb
            groups["api_count"] = 1
        elif grp == "cron":
            groups["cron_rss_mb"] = rss_mb
            groups["cron_count"] = 1
            active_crons.append(lbl)
        else:
            groups["other_rss_mb"] = rss_mb
        procs.append({
            "pid": os.getpid(),
            "group": grp,
            "label": lbl,
            "rss_mb": rss_mb,
            "pss_mb": None,
            "swap_mb": None,
            "cpu_pct": None,
            "threads": threading.active_count(),
        })
        return {
            **groups,
            "api_pss_mb": None,
            "active_crons": active_crons,
            "top_processes": procs,
        }, curr_ticks

    for entry in proc_root.iterdir():
        name = entry.name
        if not name.isdigit():
            continue
        pid = int(name)
        status_txt = _read_text(entry / "status")
        if not status_txt:
            continue
        st = parse_proc_status(status_txt)
        rss_raw = st["rss_mb"]
        rss_mb = float(rss_raw) if rss_raw is not None else 0.0
        swap_raw = st["swap_mb"]
        swap_mb = float(swap_raw) if swap_raw is not None else None
        threads_raw = st["threads"]
        threads = int(threads_raw) if threads_raw is not None else 1

        comm = (_read_text(entry / "comm") or "").strip()
        cmdline = _read_proc_cmdline(entry)
        cg_txt = _read_text(entry / "cgroup")
        cgroup_path = parse_proc_cgroup(cg_txt) if cg_txt else ""
        group, label = classify_process(cmdline, comm, cgroup_path)

        # Only read smaps_rollup for host relevant groups or notable non-dev
        # processes (> 25 MiB); Incus dev PIDs run under foreign UIDs (EACCES).
        pss_mb: float | None = None
        if group != "dev" and (group in ("api", "frontend", "cron", "proxy", "ml") or rss_mb >= 25.0):
            rollup_txt = _read_text(entry / "smaps_rollup")
            if rollup_txt:
                rollup = parse_smaps_rollup(rollup_txt)
                if rollup["pss_mb"] is not None:
                    pss_mb = rollup["pss_mb"]
                if rollup["rss_mb"] is not None:
                    rss_mb = rollup["rss_mb"]
                if rollup["swap_mb"] is not None:
                    swap_mb = rollup["swap_mb"]

        cpu_pct: float | None = None
        stat_txt = _read_text(entry / "stat")
        if stat_txt:
            ticks = read_proc_stat_ticks(stat_txt)
            if ticks is not None:
                curr_ticks[pid] = ticks
                if prev_proc_cpu and pid in prev_proc_cpu and elapsed_s > 0:
                    d_ticks = (ticks[0] - prev_proc_cpu[pid][0]) + (ticks[1] - prev_proc_cpu[pid][1])
                    if d_ticks >= 0:
                        cpu_pct = round(100.0 * (d_ticks / _CLK_TCK) / elapsed_s, 1)

        if group == "api":
            groups["api_rss_mb"] += rss_mb
            groups["api_count"] += 1
            if pss_mb is not None:
                groups["api_pss_mb"] += pss_mb
                has_any_pss = True
        elif group == "frontend":
            groups["frontend_rss_mb"] += rss_mb
            groups["frontend_count"] += 1
        elif group == "cron":
            groups["cron_rss_mb"] += rss_mb
            groups["cron_count"] += 1
            if label not in active_crons:
                active_crons.append(label)
        elif group == "dev":
            groups["dev_rss_mb"] += rss_mb
            groups["dev_count"] += 1
        elif group == "proxy":
            groups["proxy_rss_mb"] += rss_mb
        else:
            groups["other_rss_mb"] += rss_mb

        procs.append({
            "pid": pid,
            "group": group,
            "label": label,
            "rss_mb": round(rss_mb, 1),
            "pss_mb": round(pss_mb, 1) if pss_mb is not None else None,
            "swap_mb": round(swap_mb, 1) if swap_mb is not None else None,
            "cpu_pct": cpu_pct,
            "threads": threads,
        })

    # Keep top by RSS plus any high-CPU process that might otherwise be missed.
    by_rss = sorted(procs, key=lambda p: p["rss_mb"], reverse=True)[:top_n]
    seen_pids = {p["pid"] for p in by_rss}
    by_cpu = sorted(
        (p for p in procs if p["cpu_pct"] is not None and p["pid"] not in seen_pids),
        key=lambda p: float(p["cpu_pct"] or 0.0),
        reverse=True,
    )[:3]
    top = by_rss + [p for p in by_cpu if float(p["cpu_pct"] or 0.0) >= 5.0]

    return {
        "api_rss_mb": round(groups["api_rss_mb"], 1),
        "api_pss_mb": round(groups["api_pss_mb"], 1) if has_any_pss else None,
        "api_count": int(groups["api_count"]),
        "frontend_rss_mb": round(groups["frontend_rss_mb"], 1),
        "frontend_count": int(groups["frontend_count"]),
        "cron_rss_mb": round(groups["cron_rss_mb"], 1),
        "cron_count": int(groups["cron_count"]),
        "dev_rss_mb": round(groups["dev_rss_mb"], 1),
        "dev_count": int(groups["dev_count"]),
        "proxy_rss_mb": round(groups["proxy_rss_mb"], 1),
        "other_rss_mb": round(groups["other_rss_mb"], 1),
        "active_crons": sorted(active_crons),
        "top_processes": top[:top_n],
    }, curr_ticks


def collect_disk_and_dbs(data_dir: Path) -> tuple[dict[str, float | None], list[dict[str, Any]]]:
    """Measure filesystem space and all SQLite (+WAL/+SHM) file sizes under ``data_dir``."""
    disk: dict[str, float | None] = {
        "disk_total_gb": None,
        "disk_used_gb": None,
        "disk_free_pct": None,
    }
    target = data_dir if data_dir.exists() else data_dir.parent
    if target.exists():
        try:
            usage = shutil.disk_usage(target)
            gib = 1024.0 ** 3
            disk = {
                "disk_total_gb": round(usage.total / gib, 2),
                "disk_used_gb": round(usage.used / gib, 2),
                "disk_free_pct": round(100.0 * usage.free / usage.total, 1) if usage.total > 0 else None,
            }
        except OSError:
            pass

    dbs: list[dict[str, Any]] = []
    if data_dir.is_dir():
        for sqlite_file in sorted(data_dir.glob("*.sqlite")):
            try:
                size_mb = sqlite_file.stat().st_size / _MIB
            except OSError:
                continue
            wal_path = Path(f"{sqlite_file}-wal")
            shm_path = Path(f"{sqlite_file}-shm")
            try:
                wal_mb = wal_path.stat().st_size / _MIB if wal_path.exists() else 0.0
            except OSError:
                wal_mb = 0.0
            try:
                shm_mb = shm_path.stat().st_size / _MIB if shm_path.exists() else 0.0
            except OSError:
                shm_mb = 0.0
            dbs.append({
                "name": sqlite_file.name,
                "size_mb": round(size_mb, 2),
                "wal_mb": round(wal_mb, 2),
                "shm_mb": round(shm_mb, 2),
            })
        backup_dir = data_dir / "backups"
        if backup_dir.is_dir():
            total_bytes = 0
            for p in backup_dir.rglob("*"):
                if p.is_file():
                    try:
                        total_bytes += p.stat().st_size
                    except OSError:
                        continue
            dbs.append({
                "name": "backups/",
                "size_mb": round(total_bytes / _MIB, 2),
                "wal_mb": 0.0,
                "shm_mb": 0.0,
            })
    return disk, dbs


def _loadavg() -> tuple[float | None, float | None, float | None]:
    try:
        l1, l5, l15 = os.getloadavg()
        return (round(l1, 2), round(l5, 2), round(l15, 2))
    except (OSError, AttributeError):
        return (None, None, None)


def _host_role() -> str:
    port = os.environ.get("API_PORT", "").strip()
    if port in _COLOR_BY_API_PORT:
        return _COLOR_BY_API_PORT[port]
    return "standalone"


@dataclass
class HostCollectorState:
    """Mutable delta state kept between consecutive snapshots."""

    last_ts: float = 0.0
    prev_cpu: tuple[int, ...] | None = None
    prev_cgroup_cpu: dict[str, int] | None = None
    prev_proc_cpu: dict[int, tuple[int, int]] = field(default_factory=dict)
    prev_self_io: dict[str, int] | None = None


def collect_host_snapshot(
    data_dir: Path,
    state: HostCollectorState | None = None,
) -> dict[str, Any]:
    """Collect a full host + cgroup + process + disk snapshot."""
    now = time.monotonic()
    elapsed_s = (now - state.last_ts) if (state and state.last_ts > 0) else 0.0

    meminfo_txt = _read_text(Path("/proc/meminfo"))
    mem = parse_meminfo(meminfo_txt) if meminfo_txt else {
        "mem_total_mb": None,
        "mem_available_mb": None,
        "mem_used_mb": None,
        "mem_cached_mb": None,
        "mem_buffers_mb": None,
        "swap_total_mb": None,
        "swap_used_mb": None,
    }

    stat_txt = _read_text(Path("/proc/stat"))
    curr_cpu = parse_proc_stat_cpu(stat_txt) if stat_txt else None
    cpu = cpu_delta_pct(state.prev_cpu if state else None, curr_cpu)

    psi_mem_txt = _read_text(Path("/proc/pressure/memory"))
    psi_cpu_txt = _read_text(Path("/proc/pressure/cpu"))
    psi_io_txt = _read_text(Path("/proc/pressure/io"))
    psi_mem = parse_psi(psi_mem_txt) if psi_mem_txt else parse_psi("")
    psi_cpu = parse_psi(psi_cpu_txt) if psi_cpu_txt else parse_psi("")
    psi_io = parse_psi(psi_io_txt) if psi_io_txt else parse_psi("")

    cg, curr_cg_cpu = read_cgroup_v2(
        prev_cpu=state.prev_cgroup_cpu if state else None,
        elapsed_s=elapsed_s,
    )
    dev_cg = read_dev_cgroup_v2()
    self_metrics, curr_io = read_self_metrics(
        prev_io=state.prev_self_io if state else None,
    )
    proc_info, curr_proc_cpu = scan_processes(
        prev_proc_cpu=state.prev_proc_cpu if state else None,
        elapsed_s=elapsed_s,
    )
    disk, dbs = collect_disk_and_dbs(data_dir)
    l1, l5, l15 = _loadavg()

    if state is not None:
        state.last_ts = now
        state.prev_cpu = curr_cpu
        state.prev_cgroup_cpu = curr_cg_cpu
        state.prev_proc_cpu = curr_proc_cpu
        state.prev_self_io = curr_io

    return {
        "host": socket.gethostname(),
        "role": _host_role(),
        "pid": os.getpid(),
        "cpu_count": os.cpu_count() or 1,
        "platform": sys.platform,
        "mem": mem,
        "cgroup": cg,
        "dev_cgroup": dev_cg,
        "cpu": cpu,
        "load_1m": l1,
        "load_5m": l5,
        "load_15m": l15,
        "psi": {
            "memory": psi_mem,
            "cpu": psi_cpu,
            "io": psi_io,
        },
        "disk": disk,
        "databases": dbs,
        "self": self_metrics,
        "processes": proc_info,
    }
